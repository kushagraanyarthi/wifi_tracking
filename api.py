"""
WiFi Presence Detection — FastAPI backend
Run: uvicorn api:app --reload --port 8000
"""

from __future__ import annotations

import asyncio
import collections
import json
import os
import sys
import threading
import time
from typing import Any

import joblib
import numpy as np
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    MODEL_PATH, FEATURE_NAMES_PATH, SCAN_INTERVAL_SEC,
    WINDOW_SIZE, LABEL_NAMES, DATA_DIR, LOG_DIR,
)
from scanner import scan_wifi, RSSISimulator, AccessPoint
from features import _features_for_signal

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
@asynccontextmanager
async def _lifespan(app: FastAPI):
    asyncio.create_task(_broadcaster())
    yield

app = FastAPI(title="WiFi Presence API", version="1.0.0", lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Shared state  (one background scan thread, all WS clients read from it)
# ---------------------------------------------------------------------------
_lock = threading.Lock()

_state: dict[str, Any] = {
    "running":        False,
    "use_simulator":  False,
    "sim_person":     False,
    "smoothing":      3,
    # latest prediction snapshot
    "prediction":     None,   # 0 or 1
    "label":          "—",
    "confidence":     0.0,
    "ap_count":       0,
    "buffer_fill":    0,      # 0-WINDOW_SIZE
    "aps":            [],     # list of {ssid, bssid, rssi, channel, freq}
    "timestamp":      0.0,
    # training / collection
    "train_status":   "idle",   # idle | running | done | error
    "train_msg":      "",
    "collect_status": "idle",
    "collect_msg":    "",
    "collect_progress": 0,      # 0-100 percentage
}

_log_buffer: collections.deque = collections.deque(maxlen=200)
_ws_clients: set[WebSocket] = set()
_scan_thread: threading.Thread | None = None

# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------
def _log(msg: str):
    entry = {"t": round(time.time(), 2), "msg": msg}
    _log_buffer.append(entry)


# ---------------------------------------------------------------------------
# Background scan loop
# ---------------------------------------------------------------------------
def _load_model():
    if not os.path.exists(MODEL_PATH):
        raise FileNotFoundError("Model not found. Train first.")
    pipe = joblib.load(MODEL_PATH)
    fnames = joblib.load(FEATURE_NAMES_PATH) if os.path.exists(FEATURE_NAMES_PATH) else []
    return pipe, fnames


def _build_features(buf: list, fnames: list) -> np.ndarray:
    keys: set[str] = set()
    for s in buf:
        keys.update(k for k in s if k.startswith("rssi_"))
    row: dict[str, float] = {}
    for key in sorted(keys):
        sig = np.array([s.get(key, np.nan) for s in buf], dtype=float)
        nm = np.isnan(sig)
        if nm.all():
            continue
        sig[nm] = np.nanmean(sig)
        tag = key.replace("rssi_", "")
        for fn, val in _features_for_signal(sig).items():
            row[f"{tag}__{fn}"] = val
    stds = [v for k, v in row.items() if k.endswith("__std")]
    rngs = [v for k, v in row.items() if k.endswith("__range")]
    row["agg__mean_std"]  = float(np.mean(stds)) if stds else 0.0
    row["agg__max_range"] = float(np.max(rngs))  if rngs else 0.0
    if fnames:
        arr = np.array([row.get(f, 0.0) for f in fnames], dtype=np.float32)
    else:
        arr = np.array(list(row.values()), dtype=np.float32)
    return arr.reshape(1, -1)


def _scan_loop():
    _log("Scan loop starting…")
    try:
        pipe, fnames = _load_model()
    except Exception as e:
        _log(f"[ERROR] {e}")
        with _lock:
            _state["running"] = False
        return

    with _lock:
        use_sim = _state["use_simulator"]
        sim_person = _state["sim_person"]
        smoothing = _state["smoothing"]

    sim = RSSISimulator(person_present=sim_person) if use_sim else None
    buf: collections.deque = collections.deque(maxlen=WINDOW_SIZE)
    hist: collections.deque = collections.deque(maxlen=smoothing)
    interval = SCAN_INTERVAL_SEC

    _log(f"Mode: {'simulator' if use_sim else 'live netsh'}  smoothing={smoothing}")

    while True:
        with _lock:
            if not _state["running"]:
                break

        t0 = time.time()

        # Scan
        try:
            aps: list[AccessPoint] = sim.scan() if sim else scan_wifi()
        except Exception as exc:
            _log(f"[SCAN ERROR] {exc}")
            aps = []

        ap_count = len(aps)
        s: dict[str, Any] = {"timestamp": t0}
        for ap in aps:
            s[f"rssi_{ap.bssid.replace(':', '_')}"] = ap.rssi
        buf.append(s)

        prediction = None
        label = "—"
        confidence = 0.0

        if len(buf) == WINDOW_SIZE:
            try:
                X = _build_features(list(buf), fnames)
                raw_pred = int(pipe.predict(X)[0])
                hist.append(raw_pred)
                sm = int(collections.Counter(hist).most_common(1)[0][0])
                try:
                    conf = float(pipe.predict_proba(X)[0][sm])
                except Exception:
                    conf = 1.0
                prediction = sm
                label = LABEL_NAMES.get(sm, "?")
                confidence = conf
                _log(
                    f"{'👤 PERSON' if sm == 1 else '  empty '} "
                    f"conf={round(conf*100,1)}%  APs={ap_count}"
                )
            except Exception as exc:
                _log(f"[PREDICT ERROR] {exc}")

        with _lock:
            _state["prediction"]   = prediction
            _state["label"]        = label
            _state["confidence"]   = round(confidence, 4)
            _state["ap_count"]     = ap_count
            _state["buffer_fill"]  = len(buf)
            _state["timestamp"]    = round(t0, 2)
            _state["aps"] = [
                {
                    "ssid":    ap.ssid,
                    "bssid":   ap.bssid,
                    "rssi":    ap.rssi,
                    "channel": ap.channel,
                    "freq":    ap.frequency,
                }
                for ap in aps
            ]

        sl = interval - (time.time() - t0)
        if sl > 0:
            time.sleep(sl)

    _log("Scan loop stopped.")


# ---------------------------------------------------------------------------
# WebSocket broadcaster  (single async task pushes to all connected clients)
# ---------------------------------------------------------------------------
async def _broadcaster():
    """Runs inside the uvicorn event loop — pushes state to all WS clients."""
    while True:
        await asyncio.sleep(0.6)
        if not _ws_clients:
            continue
        with _lock:
            snap = dict(_state)
        snap["logs"] = list(_log_buffer)[-50:]
        payload = json.dumps(snap)
        dead: set[WebSocket] = set()
        for ws in list(_ws_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.add(ws)
        _ws_clients.difference_update(dead)


# broadcaster started via lifespan above


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------
@app.get("/status")
def get_status():
    with _lock:
        return dict(_state)


@app.post("/monitor/start")
def start_monitor(use_simulator: bool = False, sim_person: bool = False, smoothing: int = 3):
    global _scan_thread
    with _lock:
        if _state["running"]:
            return {"ok": False, "detail": "Already running"}
        _state["running"]       = True
        _state["use_simulator"] = use_simulator
        _state["sim_person"]    = sim_person
        _state["smoothing"]     = smoothing
    _log(f"Monitor start requested  sim={use_simulator}")
    _scan_thread = threading.Thread(target=_scan_loop, daemon=True)
    _scan_thread.start()
    return {"ok": True}


@app.post("/monitor/stop")
def stop_monitor():
    with _lock:
        _state["running"] = False
    _log("Monitor stop requested")
    return {"ok": True}


@app.get("/logs")
def get_logs(n: int = 100):
    return list(_log_buffer)[-n:]


# ---------------------------------------------------------------------------
# Training endpoint
# ---------------------------------------------------------------------------
def _run_training(model_type: str):
    with _lock:
        _state["train_status"] = "running"
        _state["train_msg"]    = "Loading data…"
    _log("Training started")
    try:
        from features import load_csv_files, extract_features
        from trainer import train as do_train

        df = load_csv_files()
        _log(f"Loaded {len(df)} samples")

        with _lock:
            _state["train_msg"] = f"Extracting features from {len(df)} samples…"

        X, y, fn = extract_features(df)
        _log(f"Extracted {X.shape[0]} windows × {X.shape[1]} features")

        with _lock:
            _state["train_msg"] = f"Training on {X.shape[0]} windows…"

        do_train(X, y, fn, model_type=model_type, plot=True)
        _log(f"Training complete — {X.shape[0]} windows × {X.shape[1]} features")

        with _lock:
            _state["train_status"] = "done"
            _state["train_msg"]    = (
                f"Done — {X.shape[0]} windows, {X.shape[1]} features"
            )
    except Exception as exc:
        _log(f"[TRAIN ERROR] {exc}")
        with _lock:
            _state["train_status"] = "error"
            _state["train_msg"]    = str(exc)


@app.post("/train")
def train_model(model_type: str = "rf", background_tasks: BackgroundTasks = None):
    with _lock:
        if _state["train_status"] == "running":
            return {"ok": False, "detail": "Training already in progress"}
    background_tasks.add_task(_run_training, model_type)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Data collection endpoint
# ---------------------------------------------------------------------------
def _run_collection(label: int, duration: int, use_simulator: bool):
    with _lock:
        _state["collect_status"]   = "running"
        _state["collect_msg"]      = f"Collecting {'No Person' if label==0 else 'Person Present'} for {duration}s…"
        _state["collect_progress"] = 0

    _log(f"Collection started  label={label}  dur={duration}s  sim={use_simulator}")

    try:
        import csv, datetime
        from config import LABEL_NAMES as LN
        os.makedirs(DATA_DIR, exist_ok=True)
        lstr  = LN[label].replace(" ", "_")
        ts    = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = os.path.join(DATA_DIR, f"{lstr}_{ts}.csv")
        sim   = RSSISimulator(person_present=(label == 1)) if use_simulator else None

        rows: list[dict] = []
        end_t = time.time() + duration
        step  = 0

        while time.time() < end_t:
            t0 = time.time()
            aps = sim.scan() if sim else scan_wifi()
            row: dict[str, Any] = {"timestamp": time.time(), "label": label}
            for ap in aps:
                row[f"rssi_{ap.bssid.replace(':', '_')}"] = ap.rssi
            rows.append(row)
            step += 1
            elapsed  = duration - (end_t - time.time())
            progress = int(min(100, elapsed / duration * 100))
            with _lock:
                _state["collect_progress"] = progress
                _state["collect_msg"] = (
                    f"{'No Person' if label==0 else 'Person Present'} — "
                    f"{round(elapsed)}/{duration}s  APs:{len(aps)}"
                )
            sl = SCAN_INTERVAL_SEC - (time.time() - t0)
            if sl > 0:
                time.sleep(sl)

        # Write CSV
        seen: dict[str, None] = {}
        for r in rows:
            for k in r:
                if k not in seen:
                    seen[k] = None
        fieldnames = list(seen.keys())
        for r in rows:
            for f in fieldnames:
                r.setdefault(f, None)
        with open(fname, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

        _log(f"Saved {len(rows)} samples → {os.path.basename(fname)}")
        with _lock:
            _state["collect_status"]   = "done"
            _state["collect_progress"] = 100
            _state["collect_msg"]      = f"Saved {len(rows)} samples → {os.path.basename(fname)}"

    except Exception as exc:
        _log(f"[COLLECT ERROR] {exc}")
        with _lock:
            _state["collect_status"] = "error"
            _state["collect_msg"]    = str(exc)


@app.post("/collect")
def collect_data(
    label: int = 0,
    duration: int = 30,
    use_simulator: bool = False,
    background_tasks: BackgroundTasks = None,
):
    if label not in (0, 1):
        return JSONResponse(status_code=400, content={"detail": "label must be 0 or 1"})
    with _lock:
        if _state["collect_status"] == "running":
            return {"ok": False, "detail": "Collection already in progress"}
    background_tasks.add_task(_run_collection, label, duration, use_simulator)
    return {"ok": True}


@app.get("/collect/status")
def collect_status():
    with _lock:
        return {
            "status":   _state["collect_status"],
            "msg":      _state["collect_msg"],
            "progress": _state["collect_progress"],
        }


# ---------------------------------------------------------------------------
# Logs plot images
# ---------------------------------------------------------------------------
@app.get("/logs/images")
def list_log_images():
    if not os.path.exists(LOG_DIR):
        return []
    return [
        f for f in os.listdir(LOG_DIR)
        if f.endswith(".png")
    ]


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    _ws_clients.add(ws)
    _log("WebSocket client connected")
    try:
        while True:
            await ws.receive_text()   # keep alive / accept pings
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(ws)
        _log("WebSocket client disconnected")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=False)
