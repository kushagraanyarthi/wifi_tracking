import os, time, collections, joblib
import numpy as np
from config import MODEL_PATH, FEATURE_NAMES_PATH, SCAN_INTERVAL_SEC, WINDOW_SIZE, LABEL_NAMES
from scanner import scan_wifi, RSSISimulator
from features import _features_for_signal


def _bar(prob, w=30):
    f = int(round(prob * w))
    return chr(9608) * f + chr(9617) * (w - f)


class RealTimeMonitor:
    def __init__(self, use_simulator=False, sim_person=False, smoothing=3):
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError("Model not found. Run: python main.py train")
        self.pipe = joblib.load(MODEL_PATH)
        self.use_simulator = use_simulator
        self.sim = RSSISimulator(person_present=sim_person) if use_simulator else None
        self.smoothing = smoothing
        self._buf  = collections.deque(maxlen=WINDOW_SIZE)
        self._hist = collections.deque(maxlen=smoothing)

        # Load saved feature names (written by trainer).
        # This is the authoritative list — monitor always builds vectors against it,
        # padding 0.0 for any AP/feature not visible in the current scan window.
        if os.path.exists(FEATURE_NAMES_PATH):
            self._fnames = joblib.load(FEATURE_NAMES_PATH)
        else:
            # Fallback: try to read from the classifier (older models)
            try:
                self._fnames = list(self.pipe.named_steps["clf"].feature_names_in_)
            except Exception:
                self._fnames = []

        if not self._fnames:
            print(
                "[Monitor] WARNING: No feature names found. "
                "Re-run `python main.py train` to save them."
            )

    # ------------------------------------------------------------------
    def _scan(self):
        if self.use_simulator:
            return self.sim.scan()
        return scan_wifi()

    # ------------------------------------------------------------------
    def _features(self):
        """
        Build a feature vector from the current buffer.
        If _fnames is known, the vector is ALWAYS exactly len(_fnames) long,
        with 0.0 substituted for any AP that isn't visible right now.
        This handles the common case where the live scan sees fewer APs than
        the training set contained.
        """
        # Collect per-AP RSSI time series from the buffer
        keys = set()
        for s in self._buf:
            keys.update(k for k in s if k.startswith("rssi_"))

        row = {}
        for key in sorted(keys):
            sig = np.array([s.get(key, np.nan) for s in self._buf], dtype=float)
            nm  = np.isnan(sig)
            if nm.all():
                continue
            sig[nm] = np.nanmean(sig)
            tag = key.replace("rssi_", "")
            for fn, val in _features_for_signal(sig).items():
                row[tag + "__" + fn] = val

        stds = [v for k, v in row.items() if k.endswith("__std")]
        rngs = [v for k, v in row.items() if k.endswith("__range")]
        row["agg__mean_std"]  = float(np.mean(stds)) if stds else 0.0
        row["agg__max_range"] = float(np.max(rngs))  if rngs else 0.0

        if self._fnames:
            # Pad / align to training feature order; missing features → 0.0
            arr = np.array([row.get(f, 0.0) for f in self._fnames], dtype=np.float32)
        else:
            arr = np.array(list(row.values()), dtype=np.float32)

        return arr.reshape(1, -1)

    # ------------------------------------------------------------------
    def run(self, duration=60, interval=SCAN_INTERVAL_SEC):
        mode_label = "SIMULATOR" if self.use_simulator else "LIVE (netsh)"
        print("\n" + "=" * 60)
        print(f"  WiFi Human Presence Monitor — {mode_label}  (Ctrl+C to stop)")
        print("=" * 60 + "\n")

        end_t = time.time() + duration if duration > 0 else float("inf")
        last_ap_count = -1

        try:
            while time.time() < end_t:
                t0  = time.time()
                aps = self._scan()
                ap_count = len(aps)

                # Print a notice whenever the AP count changes
                if ap_count != last_ap_count:
                    if last_ap_count >= 0:
                        print(
                            f"\r  [AP count changed: {last_ap_count} → {ap_count}]"
                            + " " * 30
                        )
                    last_ap_count = ap_count

                # Add this scan to the rolling buffer
                s = {"timestamp": t0}
                for ap in aps:
                    s["rssi_" + ap.bssid.replace(":", "_")] = ap.rssi
                self._buf.append(s)

                if len(self._buf) == WINDOW_SIZE:
                    X    = self._features()
                    pred = int(self.pipe.predict(X)[0])
                    self._hist.append(pred)
                    sm   = int(collections.Counter(self._hist).most_common(1)[0][0])
                    try:
                        conf = float(self.pipe.predict_proba(X)[0][sm])
                    except Exception:
                        conf = 1.0
                    icon = "[NO PERSON]" if sm == 0 else "[PERSON!]  "
                    bar  = _bar(conf)
                    print(
                        f"\r  {icon}  Conf:[{bar}] {round(conf * 100, 1)}%"
                        f"  APs:{ap_count}  ",
                        end="", flush=True,
                    )
                else:
                    need = WINDOW_SIZE - len(self._buf)
                    print(
                        f"\r  [Buffering... {need} more scans | APs seen: {ap_count}]  ",
                        end="", flush=True,
                    )

                sl = interval - (time.time() - t0)
                if sl > 0:
                    time.sleep(sl)

        except KeyboardInterrupt:
            print("\n\n[Monitor] Stopped.")
        print()
