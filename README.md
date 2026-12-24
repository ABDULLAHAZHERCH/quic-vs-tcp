# QUIC vs. TCP Wireless Testbed

An empirical comparison of **TCP** (OS kernel, port `4434`) and **QUIC** (`aioquic` over UDP, port `4433`) across real-world 2.4 GHz Wi-Fi conditions, including channel contention, room-to-room roaming, Wi-Fi reconnects, and vertical handoffs to 4G USB tethering.

## Testbed Setup

- **Server (Stationary):** Mid-2011 27-inch iMac (macOS Monterey, IP `192.168.10.9`) running `server.py` to serve a ~100 MB test file (`testfile.bin`) over both TCP and QUIC with a self-signed TLS certificate (`cert.pem`, `key.pem`).
- **Mobile Client:** HP EliteBook x360 1030 G2 (Windows 11) running `client.py`, logging instantaneous goodput (Mbps) and total bytes received every 0.5 seconds to CSV files.
- **Network & Interference:** 2.4 GHz home Wi-Fi router and a Samsung Galaxy A17 (used for 4K YouTube contention and 4G USB tethering).
- **Analysis:** `plots.py` processes all 26 CSV logs using `pandas` and `matplotlib` to generate summary metrics and 300 DPI PNG plots.

## Experiment Scenarios

1. **Baseline (`baseline`):** Stationary client 2–3 meters from the router on clean 2.4 GHz Wi-Fi (3 runs per protocol).
2. **Contended (`contended`):** Same stationary setup while another device streams 4K YouTube on the same 2.4 GHz Wi-Fi network (3 runs per protocol).
3. **Weak-Signal Roaming (`roam`):** Started 2–3 meters from the router, then walked into another room behind walls at ~5 seconds (3 runs per protocol).
4. **Same-Router Reconnect (`reconnect`):** Toggled Wi-Fi off for ~3 seconds at ~5 seconds, then turned it back on (3 runs per protocol).
5. **Vertical Handoff (`handoff`):** Toggled Wi-Fi off mid-transfer while 4G USB tethering was active (1 run per protocol).

## Results Summary

| Scenario | Protocol | Runs | Mean Goodput (Mbps) | Max Goodput (Mbps) | Mean Total (MB) | Mean Stall (s) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| Baseline | QUIC | 3 | 36.37 | 56.42 | 102.81 | 0.00 |
| Baseline | TCP | 3 | 70.82 | 96.43 | 102.44 | 0.00 |
| Contended | QUIC | 3 | 24.08 | 44.30 | 104.02 | 0.00 |
| Contended | TCP | 3 | 66.07 | 92.30 | 103.53 | 0.00 |
| Handoff | QUIC | 1 | 20.25 | 26.76 | 17.86 | 0.00 |
| Handoff | TCP | 1 | 60.29 | 72.62 | 30.91 | 0.00 |
| Reconnect | QUIC | 3 | 23.54 | 50.90 | 104.01 | 10.45 |
| Reconnect | TCP | 3 | 85.75 | 96.21 | 71.44 | 0.00 |
| Roam | QUIC | 3 | 23.34 | 52.98 | 83.62 | 21.44 |
| Roam | TCP | 3 | 53.28 | 97.54 | 102.59 | 15.63 |

## Key Findings

- **Raw Throughput (Baseline):** Kernel-level TCP averaged **70.82 Mbps**, roughly twice as fast as user-space Python QUIC (`aioquic`) at **36.37 Mbps**.
- **Channel Contention:** Under competing 4K streaming traffic, TCP dropped ~6.7% (`70.82` -> `66.07 Mbps`), while QUIC dropped ~33.8% (`36.37` -> `24.08 Mbps`).
- **Same-Router Reconnect:** When Wi-Fi was toggled off and back on, **TCP aborted early** (averaging `71.44 MB` transferred with a `0.00s` logged stall because the socket died instead of pausing). **QUIC survived**, paused for `10.45s`, resumed on the same session, and completed the full transfer (`104.01 MB`).
- **Weak-Signal Roaming:** TCP completed the transfer (`102.59 MB`, `15.63s` stall), while QUIC averaged `83.62 MB` transferred with a `21.44s` stall.
- **Vertical Handoff (Wi-Fi to 4G):** Both protocols terminated early (`30.91 MB` TCP, `17.86 MB` QUIC). On the server side, TCP immediately raised `BrokenPipeError: [Errno 32] Broken pipe` on `await writer.drain()`, while QUIC waited briefly before timing out because the private LAN IP (`192.168.10.9`) is unreachable over carrier 4G without tunneling or port forwarding.

## Generated Plots (`plots/`)

- `1_goodput_comparison_bar.png` — Mean goodput comparison with standard-deviation bars
- `2_timeline_baseline.png` — Goodput over time (clean 2.4 GHz Wi-Fi)
- `2_timeline_contended.png` — Goodput over time (with 4K YouTube contention)
- `2_timeline_roam.png` — Goodput over time (room-to-room roaming)
- `2_timeline_reconnect.png` — Goodput over time (Wi-Fi off/on reconnect)
- `2_timeline_handoff.png` — Goodput over time (Wi-Fi to 4G USB tethering)
- `3_reconnect_stall_comparison.png` — Detected stall/freeze duration comparison
- `4_goodput_cdf.png` — Empirical CDF of instantaneous goodput across all runs

## How to Run

### 1. Start the Server
```bash
python3 server.py
```

### 2. Run a Client Trial
```bash
python client.py <tcp|quic> <server_ip> <scenario_runX>
```

Example:
```bash
python client.py tcp 192.168.10.9 baseline_run1
python client.py quic 192.168.10.9 baseline_run1
```

### 3. Generate Plots and Summary Table
```bash
python plots.py
```
