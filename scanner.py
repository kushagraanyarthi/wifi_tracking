import random, math, re, subprocess, sys
from dataclasses import dataclass
from typing import List

@dataclass
class AccessPoint:
    ssid: str
    bssid: str
    rssi: int
    channel: int = 0
    frequency: float = 2.4


# ---------------------------------------------------------------------------
# Real scanner  (Windows netsh, with fallback attempts for other platforms)
# ---------------------------------------------------------------------------

def _signal_pct_to_rssi(pct: int) -> int:
    """Convert Windows signal percentage to approximate dBm."""
    pct = max(0, min(100, pct))
    # Windows formula: Quality = 2 * (dBm + 100), capped 0-100
    return int(pct / 2 - 100)


def _scan_windows_netsh() -> List[AccessPoint]:
    """Parse `netsh wlan show networks mode=bssid` output."""
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "networks", "mode=bssid"],
            capture_output=True, text=True, timeout=8,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        )
        output = result.stdout
    except Exception:
        return []

    aps: List[AccessPoint] = []
    current_ssid = ""
    current_bssid = ""
    current_signal = 50
    current_channel = 0
    current_band = "2.4"

    for line in output.splitlines():
        line = line.strip()

        m = re.match(r"^SSID\s+\d+\s*:\s*(.*)$", line)
        if m:
            current_ssid = m.group(1).strip()
            continue

        m = re.match(r"^BSSID\s+\d+\s*:\s*([0-9a-fA-F:]{17})", line)
        if m:
            # Save the previous BSSID entry if we have one
            if current_bssid:
                freq = 5.0 if current_band.startswith("5") else 2.4
                aps.append(AccessPoint(
                    ssid=current_ssid,
                    bssid=current_bssid.upper(),
                    rssi=_signal_pct_to_rssi(current_signal),
                    channel=current_channel,
                    frequency=freq,
                ))
            current_bssid = m.group(1).strip()
            current_signal = 50
            current_channel = 0
            current_band = "2.4"
            continue

        m = re.match(r"^Signal\s*:\s*(\d+)%", line)
        if m:
            current_signal = int(m.group(1))
            continue

        m = re.match(r"^Channel\s*:\s*(\d+)", line)
        if m:
            current_channel = int(m.group(1))
            continue

        m = re.match(r"^Band\s*:\s*([\d.]+)\s*GHz", line)
        if m:
            current_band = m.group(1)
            continue
        # Alternate key: "Radio type" contains 802.11a/ac/ax → 5 GHz hint
        if re.search(r"802\.11\s*[an]", line, re.IGNORECASE):
            current_band = "5"

    # Flush last entry
    if current_bssid:
        freq = 5.0 if current_band.startswith("5") else 2.4
        aps.append(AccessPoint(
            ssid=current_ssid,
            bssid=current_bssid.upper(),
            rssi=_signal_pct_to_rssi(current_signal),
            channel=current_channel,
            frequency=freq,
        ))

    return aps


def _scan_linux_iwlist() -> List[AccessPoint]:
    """Fallback: parse `iwlist scan` on Linux."""
    try:
        result = subprocess.run(
            ["iwlist", "scan"],
            capture_output=True, text=True, timeout=10
        )
        output = result.stdout
    except Exception:
        return []

    aps: List[AccessPoint] = []
    ssid, bssid, rssi, channel, freq = "", "", -80, 0, 2.4
    for line in output.splitlines():
        line = line.strip()
        m = re.search(r"Cell \d+ - Address: ([0-9A-Fa-f:]{17})", line)
        if m:
            if bssid:
                aps.append(AccessPoint(ssid=ssid, bssid=bssid.upper(),
                                       rssi=rssi, channel=channel, frequency=freq))
            bssid = m.group(1); ssid = ""; rssi = -80; channel = 0; freq = 2.4
        m = re.search(r'ESSID:"(.*?)"', line)
        if m: ssid = m.group(1)
        m = re.search(r"Signal level=(-?\d+)\s*dBm", line)
        if m: rssi = int(m.group(1))
        m = re.search(r"Channel[=:](\d+)", line)
        if m: channel = int(m.group(1))
        m = re.search(r"Frequency:([\d.]+)", line)
        if m: freq = float(m.group(1))
    if bssid:
        aps.append(AccessPoint(ssid=ssid, bssid=bssid.upper(),
                               rssi=rssi, channel=channel, frequency=freq))
    return aps


def scan_wifi() -> List[AccessPoint]:
    """
    Scan real WiFi networks.
    - Windows: uses `netsh wlan show networks mode=bssid`
    - Linux:   falls back to `iwlist scan`
    Returns an empty list (never raises) if scanning fails.
    """
    if sys.platform == "win32":
        return _scan_windows_netsh()
    else:
        return _scan_linux_iwlist()


# ---------------------------------------------------------------------------
# Simulator  (unchanged logic, kept for --no-live / demo / training modes)
# ---------------------------------------------------------------------------

class RSSISimulator:
    _BASE_PROFILES = [
        {"ssid": "HomeNet_5G",   "bssid": "AA:BB:CC:11:22:33", "base": -45, "chan": 36},
        {"ssid": "Neighbor_2G",  "bssid": "AA:BB:CC:44:55:66", "base": -65, "chan": 6},
        {"ssid": "OfficeRouter", "bssid": "AA:BB:CC:77:88:99", "base": -72, "chan": 11},
        {"ssid": "GuestNet",     "bssid": "AA:BB:CC:AA:BB:CC", "base": -80, "chan": 1},
    ]

    def __init__(self, person_present=False, seed=None):
        self.person_present = person_present
        self._rng = random.Random(seed)
        self._t = 0
        # Start with all 4 profiles active
        self._active = {p["bssid"]: True for p in self._BASE_PROFILES}
        self._state  = {p["bssid"]: float(p["base"]) for p in self._BASE_PROFILES}
        # Timers so APs can randomly appear/disappear (simulates turning hotspot on/off)
        self._toggle_countdown = {p["bssid"]: self._rng.randint(15, 40)
                                   for p in self._BASE_PROFILES}

    def scan(self) -> List[AccessPoint]:
        self._t += 1
        aps = []
        for p in self._BASE_PROFILES:
            b = p["bssid"]

            # --- Dynamic AP toggling: APs randomly drop/reappear ---
            self._toggle_countdown[b] -= 1
            if self._toggle_countdown[b] <= 0:
                self._active[b] = not self._active[b]
                # Stay in the new state for a random duration
                self._toggle_countdown[b] = self._rng.randint(10, 35)

            if not self._active[b]:
                continue  # AP is currently "off" — not in scan results

            # RSSI random walk
            self._state[b] += (0.15 * (p["base"] - self._state[b])
                                + self._rng.gauss(0, 1.8))
            rssi = self._state[b]

            if self.person_present:
                if self._rng.random() < 0.35:
                    rssi += self._rng.uniform(-8, 8)
                rssi += 1.5 * math.sin(
                    2 * math.pi * self._t / 12 + self._rng.uniform(0, 6.28)
                )

            aps.append(AccessPoint(
                ssid=p["ssid"],
                bssid=b,
                rssi=int(round(rssi)),
                channel=p["chan"],
                frequency=5.0 if p["chan"] > 14 else 2.4,
            ))
        return aps
