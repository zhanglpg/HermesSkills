#!/usr/bin/env python3
"""Summarise macOS sleep/wake history from `pmset -g log`.

Usage:
    python3 power_log_summary.py [--hours 24] [--gaps]

Prints, for the window: event counts, a wake-reason tally, churn intervals
(Sleep -> DarkWake pairs that repeat within two minutes), long gaps with the
event that ended them, and the last few events. Read-only; standard library
only. Run `pmset -g custom` yourself for the timers and `pmset -g assertions`
for whoever is holding the machine awake.
"""

import argparse
import collections
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta

# In `pmset -g log` the event token sits right after the timestamp; the details
# follow a tab. Anchoring on a tab before the event name matches nothing.
# The `(?!Requests)` guard keeps "Wake Requests" rows out of the Wake count.
EVENT = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \+\d{4}\s+"
    r"(Sleep|Wake|DarkWake)\s+(?!Requests\b)(.*)$"
)


def classify_wake(detail):
    if "USB_WAKEUP" in detail or "USB2_wake" in detail or "USB2WakeEvent" in detail:
        return "USB (hub/dock/display)"
    if "HID Activity" in detail:
        return "HID input (keyboard/mouse)"
    if "wifibt" in detail or "Bluetooth" in detail:
        return "Bluetooth / WiFi chip"
    if "rtc/" in detail or "Maintenance" in detail or "SleepService" in detail:
        return "timer / RTC"
    if "UserActivity" in detail:
        return "user activity / power button"
    if "SMC" in detail:
        return "SMC"
    return "other"


def classify_sleep(detail):
    for label in ("Idle Sleep", "Maintenance Sleep", "Sleep Service Back to Sleep"):
        if label in detail:
            return label
    return "sleep"


def load_events():
    try:
        log = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, timeout=180, check=False).stdout
    except Exception as exc:  # pragma: no cover - environment dependent
        sys.exit(f"could not read pmset log: {exc}")
    events = []
    for line in log.splitlines():
        match = EVENT.match(line)
        if match:
            events.append(
                (datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S"), match.group(2), match.group(3).strip())
            )
    return events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24.0, help="window length in hours (default 24; 0 = all events)")
    ap.add_argument("--gaps", action="store_true", help="also list gaps > 10 minutes")
    args = ap.parse_args()

    events = load_events()
    if not events:
        sys.exit("no sleep/wake events found in pmset log")
    end = events[-1][0]
    start = events[0][0] if args.hours <= 0 else end - timedelta(hours=args.hours)
    window = [e for e in events if e[0] >= start]
    if not window:
        sys.exit("no events in the requested window")

    print(f"window {start:%Y-%m-%d %H:%M} .. {end:%Y-%m-%d %H:%M}  ({len(window)} events)")
    counts = collections.Counter(kind for _, kind, _ in window)
    print("counts: " + "  ".join(f"{k}={counts.get(k, 0)}" for k in ("Sleep", "DarkWake", "Wake")))
    full = sum(1 for _, kind, detail in window if kind == "Wake" or "FullWake" in detail)
    print(f"full wakes (display on): {full}")

    reasons = collections.Counter()
    for _, kind, detail in window:
        if kind == "Wake":
            reasons[classify_wake(detail)] += 1
    print("\nwake reasons:")
    for reason, n in reasons.most_common():
        print(f"  {reason:34s} {n:5d}")

    sleeps = collections.Counter(classify_sleep(d) for _, k, d in window if k == "Sleep")
    if sleeps:
        print("\nsleep causes:")
        for cause, n in sleeps.most_common():
            print(f"  {cause:34s} {n:5d}")

    # churn: a Sleep followed by a DarkWake within two minutes, repeatedly
    intervals = []
    for (t1, k1, _), (t2, k2, _) in zip(window, window[1:]):
        if k1 == "Sleep" and k2 == "DarkWake":
            delta = (t2 - t1).total_seconds()
            if delta <= 120:
                intervals.append(delta)
    if intervals:
        med = statistics.median(intervals)
        print(f"\nchurn: {len(intervals)} sleep->darkwake pairs within 2 min, median {med:.0f}s between them")
        if len(intervals) > 20:
            print("  (a device is waking the machine and the idle timer puts it back to sleep)")

    if args.gaps:
        print("\ngaps > 10 min, with the event that ended them:")
        for (t1, k1, _), (t2, k2, d2) in zip(window, window[1:]):
            mins = (t2 - t1).total_seconds() / 60
            if mins > 10:
                print(f"  {t1:%m-%d %H:%M} {k1:9s} -> {t2:%m-%d %H:%M} {k2:9s} {mins:6.1f} min | {d2[:78]}")

    print("\nlast 12 events:")
    for t, kind, detail in window[-12:]:
        print(f"  {t:%m-%d %H:%M:%S} {kind:9s} {detail[:96]}")

    if reasons.get("HID input (keyboard/mouse)", 0) == 0:
        print("\nnote: no HID-input wake in this window - input devices never woke the machine.")


if __name__ == "__main__":
    main()
