"""Mechanical scenarios and controller boundary tests. Time is in milliseconds."""
import csv
import io
import json
import math
import os
import shutil
import subprocess

OFF, STARTING, RUNNING, TRIPPED = range(4)
BLOCKED, JAM, TIMEOUT = 8, 16, 32


def section(ms, brake=0, run=1, reset=0, mv=400000, ma=0, rpm=0):
    if ms <= 0 or ms % 10:
        raise ValueError("Use whole 10 ms intervals.")
    return [(run, reset, brake, mv, ma, rpm)] * (ms // 10)


def mechanical(root):
    cc = shutil.which("gcc") or shutil.which("clang")
    exe = root / ("plant.exe" if os.name == "nt" else "plant")
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-pedantic", "plant.c",
                    "rotor.c", "protection.c", "thermal.c", "-o", str(exe)],
                   check=True, cwd=root)

    def simulate(samples, inject=False):
        cmd = [str(exe)] + (["inject"] if inject else [])
        raw = "".join(" ".join(map(str, row)) + "\n" for row in samples)
        out = subprocess.run(cmd, input=raw, text=True, capture_output=True, check=True)
        rows = [{k: float(v) if "." in v else int(v) for k, v in r.items()}
                for r in csv.DictReader(io.StringIO(out.stdout))]
        if len(rows) != len(samples) or any(r["end_ms"] != i*10 for i,r in enumerate(rows,1)):
            raise AssertionError("Replay sampling mismatch")
        return rows

    s = section
    normal = simulate(s(2500))
    blocked = simulate(s(2500, brake=250))
    jam = simulate(s(1500) + s(1000, brake=250))
    checks = []

    def check(label, result):
        if not result:
            raise AssertionError(label)
        print("PASS", label)
        checks.append(label)

    def first(rows, field, value):
        return next((r["end_ms"] for r in rows if r[field] == value), None)

    check("Same initial current", normal[0]["current_ma"] == blocked[0]["current_ma"] == 40000)
    check("No startup nuisance trip", all(not r["faults"] for r in normal))
    check("Reached run threshold", first(normal,"mode",RUNNING) == 440)
    check("Settles at 1500 rpm and 8 A", normal[-1]["rpm"] == 1500 and normal[-1]["current_ma"] == 8000)
    tau = 0.025*(1500*2*math.pi/60)/20
    peak = max(abs(r["rpm"]-1500*(1-math.exp(-r["end_ms"]/1000/tau))) for r in normal)
    check("Startup against continuous solution", peak < 16)
    check("Blocked shaft stays still", all(r["rpm"] == 0 for r in blocked))
    check("Blocked start at 250 ms", first(blocked,"mode",TRIPPED) == 250 and blocked[24]["first"] == BLOCKED)
    check("Disconnect on next interval", all(r["current_ma"] == 0 for r in blocked[25:]))
    check("Thermal model active on startup", blocked[24]["temperature_c"] > 31 > blocked[0]["temperature_c"])
    check("Winding cools after trip", blocked[-1]["temperature_c"] < blocked[24]["temperature_c"])
    check("Jam starts from running", jam[149]["mode"] == RUNNING and jam[149]["rpm"] > 1490)
    check("Jam identification and delay", first(jam,"mode",TRIPPED) == 1570 and jam[156]["first"] == JAM)
    check("Jam isolates drive", jam[157]["powered"] == 0 and jam[157]["current_ma"] == 0)
    check("UV remains active during start", simulate(s(200,mv=350000))[-1]["first"] == 2)
    retry = simulate(s(250,250) + s(10,reset=1) + s(10,run=0,reset=1)
                     + s(10,run=0) + s(10,run=0,reset=1) + s(500))
    check("Run command blocks reset", retry[25]["faults"] == BLOCKED)
    check("Holding button cannot clear", retry[26]["faults"] == BLOCKED)
    check("New press clears to off", retry[28]["mode"] == OFF and not retry[28]["powered"])
    check("Fresh start after reset", retry[-1]["mode"] == RUNNING and retry[-1]["first"] == 0)

    # Isolated sensor inputs separate relay boundaries from shaft dynamics.
    def test(data):
        return simulate(data, inject=True)[-1]
    base = s(10, ma=8000, rpm=1500)
    low = s(10, ma=24000, rpm=150)
    check("Exact lock thresholds", test(low*25)["first"] == BLOCKED)
    check("One rpm above limit", test(s(250, ma=24000, rpm=151))["lock_ms"] == 0)
    check("One mA below limit", test(s(250, ma=23999, rpm=150))["lock_ms"] == 0)
    check("Interrupted lock count", test(low*24 + s(10, rpm=151) + low*24)["lock_ms"] == 240)
    check("No early jam", test(base + low*5)["faults"] == 0)
    check("Sixth jam tick", test(base + low*6)["first"] == JAM)
    check("Independent OC at speed", test(base + s(100, ma=14000, rpm=1450))["first"] == 1)
    check("High startup OC retained", test(s(100, ma=45001, rpm=300))["first"] == 1)
    check("Timeout below run speed", test(s(1000, ma=16000, rpm=1349))["first"] == TIMEOUT)
    check("Speed reached on deadline", test(s(990, rpm=1349) + s(10, rpm=1350))["mode"] == RUNNING)
    check("UV and block tie", test(low*5 + s(200, ma=24000, rpm=150, mv=350000))["first"] == 10)
    check("Stop clears start timing", test(low*24 + s(10, run=0) + low)["lock_ms"] == 10)
    traces = {"Normal start": normal, "Blocked start": blocked, "Running jam": jam}
    with (root / "rotor.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["scenario", *normal[0]])
        writer.writeheader()
        for label, rows in traces.items():
            writer.writerows(dict(scenario=label, **r) for r in rows)
    template = (root / "rotor.template.html").read_text(encoding="utf-8")
    (root / "rotor.html").write_text(template.replace("/*DATA*/null", json.dumps(traces)),encoding="utf-8")
    print(f"Startup error against continuous solution: {peak:.2f} rpm peak")
    print("Run at 440 ms | Blocked trip at 250 ms | Jam at 1500 ms, trip at 1570 ms")
    return len(checks)
