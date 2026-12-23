"""Compile, check trip sequences, then export the actual C replay. No dependencies."""
import csv
from live_tests import live_tests
from experiments import thermal_experiments
from mechanical import mechanical
from threephase import phase_tests
import io
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent
EXE = ROOT / ("replay.exe" if os.name == "nt" else "replay")
STEP = 10
OC, UV, BOTH = 1, 2, 3


def build():
    compiler = shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        raise SystemExit("GCC or Clang is required on PATH.")
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-pedantic",
                    "protection.c", "thermal.c", "replay.c", "-o", str(EXE)], check=True, cwd=ROOT)


def segment(ms, ma=8000, mv=400000, reset=0):
    if ms <= 0 or ms % STEP:
        raise ValueError("Duration must be a positive multiple of 10 ms.")
    return [(ma, mv, reset)] * (ms // STEP)


def replay(samples, disconnect=False):
    data = "".join(f"{ma} {mv} {button}\n" for ma, mv, button in samples)
    cmd = [str(EXE)] + (["disconnect"] if disconnect else [])
    result = subprocess.run(cmd, input=data, text=True, capture_output=True, check=True)
    rows = [{k: float(v) if k == "temperature_c" else int(v) for k, v in r.items()} for r in csv.DictReader(io.StringIO(result.stdout))]
    if len(rows) != len(samples):
        raise AssertionError("Missing output samples")
    previous_trip = False
    for tick, (r, sample) in enumerate(zip(rows, samples), 1):
        if disconnect and previous_trip:
            sample = (0, sample[1], sample[2])
        previous_trip = r["tripped"]
        if r["end_ms"] != STEP*tick or (r["current_ma"], r["voltage_mv"], r["reset"]) != sample:
            raise AssertionError(f"Mismatch on input {tick}")
        if r["tripped"] != int(bool(r["faults"])):
            raise AssertionError(f"Trip output disagrees with fault flags on tick {tick}")
    return rows


def demo_samples():
    return (segment(100)
            + segment(220, 14000, 350000)             # OC at 200 ms, UV at 300 ms
            + segment(20, 8000, 370000)
            + segment(10, 8000, 370000, 1)           # reset rejected
            + segment(50, 8000, 400000, 1)           # still held
            + segment(40) + segment(10, reset=1)     # release, then reset at 450 ms
            + segment(150)
            + segment(100, 8000, 350000)             # UV gets a 100 ms head start
            + segment(120, 14000, 350000)            # both mature at 800 ms
            + segment(80) + segment(10, reset=1) + segment(90))


def tests():
    s = segment
    spike = s(90, 14000)
    oc = s(100, 14000)
    uv = s(200, mv=350000)
    both = s(200, 14000, 350000)
    tie = s(100, mv=350000) + s(100, 14000, 350000)
    ok = s(10, 10000, 380000, 1)
    # Each expected transition is (end_ms, all latched causes, first causes).
    # A final timer pair, where present, is (overcurrent, undervoltage) in ms.
    o, u = (100, OC, OC), (200, UV, UV)
    b = [o, (200, BOTH, OC)]
    cases = [
        ("Normal load", s(500), [], (0, 0)),
        ("Exactly 12 A", s(200, 12000), [], (0, 0)),
        ("90 ms spike", spike, [], (90, 0)),
        ("100 ms just above pickup", s(100, 12001), [o], (100, 0)),
        ("Interrupted spikes", spike + s(10, 12000) + spike, [], (90, 0)),
        ("OC stays latched", oc + s(500, 0), [o], (100, 0)),
        ("Reject above 10 A", oc + s(10, 10001, reset=1), [o], (100, 0)),
        ("Allow at 10 A", oc + s(10, 10000, reset=1), [o, (110, 0, 0)], (0, 0)),
        ("Held reset", s(100, 14000, reset=1) + s(50, reset=1), [o], (100, 0)),
        ("Release and retrip", oc + s(10, 14000, reset=1) + s(10, reset=1)
         + s(10) + ok + oc, [o, (140, 0, 0), (240, OC, OC)], (100, 0)),
        ("Nominal voltage", s(300), [], (0, 0)),
        ("First low sample", s(10, mv=359999), [], (0, 10)),
        ("No early UV trip", s(190, mv=350000), [], (0, 190)),
        ("UV on sample 20", uv, [u], (0, 200)),
        ("Exactly 360 V", uv[:-1] + s(10, mv=360000), [], (0, 0)),
        ("Reset cannot mask UV", uv[:-1] + s(10, mv=350000, reset=1), [u], (0, 200)),
        ("UV timer stays capped", uv*4, [u], (0, 200)),
        ("Recovery alone", uv + s(100), [u], (0, 200)),
        ("Reject at 379.999 V", uv + s(10, mv=379999, reset=1), [u], (0, 200)),
        ("Accept at 380 V", uv + ok, [u, (210, 0, 0)], (0, 0)),
        ("OC then UV", both, b, (100, 200)),
        ("UV then OC", uv + oc, [u, (300, BOTH, UV)], (100, 200)),
        ("Same tick", tie, [(200, BOTH, BOTH)], (100, 200)),
        ("OC interruption leaves UV running", s(90, 14000, 350000)
         + s(110, 8000, 350000), [u], (0, 200)),
        ("UV interruption leaves OC running", s(90, 14000, 350000)
         + s(10, 14000), [o], (100, 0)),
        ("UV blocks OC reset", oc + s(10, mv=379999, reset=1), [o], (100, 0)),
        ("OC blocks UV reset", uv + s(10, 10001, reset=1), [u], (0, 200)),
        ("Both clear together", both + ok, b + [(210, 0, 0)], (0, 0)),
        ("Rejected press stays consumed", both + s(10, mv=370000, reset=1)
         + s(50, reset=1), b, (100, 200)),
        ("New episode changes first cause", both + ok + uv,
         b + [(210, 0, 0), (410, UV, UV)], (0, 200)),
    ]
    for name, samples, expected, timers in cases:
        rows = replay(samples)
        changes, prev = [], (0, 0)
        for r in rows:
            pair = r["faults"], r["first"]
            if pair != prev:
                changes.append((r["end_ms"], *pair))
                prev = pair
        actual = rows[-1]["high_ms"], rows[-1]["low_ms"]
        if changes != expected or actual != timers:
            raise AssertionError(f"{name}: expected {expected}, {timers}, got {changes}, {actual}")
        print("PASS", name)
    return len(cases)


def demo():
    rows = replay(demo_samples())
    with (ROOT / "electrical.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    template = (ROOT / "report.template.html").read_text(encoding="utf-8")
    (ROOT / "electrical.html").write_text(template.replace("/*DATA*/[]", json.dumps(rows)), encoding="utf-8")



if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Verify the simulator and optionally open the live bench.")
    parser.add_argument("--live", action="store_true", help="Open the dashboard after verification")
    args = parser.parse_args()
    build()
    count = tests()
    added = thermal_experiments(ROOT, segment, replay)
    demo()
    rotor_count = mechanical(ROOT)
    phases = phase_tests(ROOT)
    live_count = live_tests()
    total = count + added + rotor_count + phases + live_count
    print(f"{total}/{total} passed ({count} electrical, {added} thermal, {rotor_count} rotor, {phases} three-phase, {live_count} live)")
    if args.live:
        from live import serve
        serve()
    else:
        print("Run python live.py for the live dashboard. Saved replays start at demo.html.")
