"""Simulated three-phase RMS injection. Build and run with python run.py."""
import csv
import io
import json
import os
import shutil
import subprocess

V, I, LOSS, OV = 64, 128, 256, 512
BAL = (400000,)*3
LOAD = (8000,)*3
SKEW = (380000, 400000, 420000)
UNEQUAL = (10000, 8000, 6000)
OPEN = (0, 8000, 8000)
HIGH = (450000,)*3


def part(ms, v=BAL, i=LOAD, run=1, reset=0, rpm=1500):
    if ms <= 0 or ms % 10:
        raise ValueError("Supply a positive multiple of 10 ms")
    return [(run, reset, rpm, *v, *i)]*(ms//10)


def phase_tests(root):
    cc = shutil.which("gcc") or shutil.which("clang")
    exe = root / ("phase_replay.exe" if os.name == "nt" else "phase_replay")
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-pedantic", "phase_replay.c",
                    "phases.c", "rotor.c", "protection.c", "thermal.c", "-lm", "-o", str(exe)],
                   check=True, cwd=root)

    def replay(samples):
        text = "".join(" ".join(map(str, item)) + "\n" for item in samples)
        result = subprocess.run([str(exe)], input=text, text=True, capture_output=True, check=True)
        rows = [{k: float(v) if "." in v else int(v) for k, v in row.items()}
                for row in csv.DictReader(io.StringIO(result.stdout))]
        if len(rows) != len(samples) or any(r["end_ms"] != n*10 for n,r in enumerate(rows,1)):
            raise AssertionError("Invalid replay length or timestamps")
        return rows

    s = part
    vi = s(150, v=SKEW)
    ci = s(180, i=UNEQUAL)
    lost = s(80, i=OPEN)
    ov = s(120, v=HIGH)
    ok = s(10,run=0,reset=1)
    # Each test checks every fault transition and any specified final measurements.
    tests = [
        ("Balanced supply",s(500),[],dict(v_pct=0,i_pct=0)),
        ("All currents zero",s(500,i=(0,)*3),[],dict(loss_ms=0,i_pct=0)),
        ("Total voltage loss is UV",s(200,v=(0,)*3),[(200,2)],dict(v_pct=0)),
        ("Low-current gate",s(300,i=(0,1999,1999)),[],dict(loss_ms=0)),
        ("Current gate endpoint",s(80,i=(0,2000,2000)),[(80,LOSS)],dict(loss_mask=1)),
        ("Voltage imbalance boundary",s(200,v=(388000,400000,412000)),[],dict(v_pct=3)),
        ("Voltage imbalance just above",s(150,v=(387999,400000,412001)),[(150,V)],{}),
        ("Voltage pickup delay",vi,[(150,V)],dict(v_pct=5,v_ms=150)),
        ("Brief sag",vi[:-1]+s(10),[],dict(v_ms=0)),
        ("Interrupted voltage timer",vi[:-1]+s(10)+vi[:-1],[],dict(v_ms=140)),
        ("Current imbalance boundary",s(200,i=(6800,8000,9200)),[],dict(i_pct=15)),
        ("Current imbalance just above",s(180,i=(6799,8000,9201)),[(180,I)],{}),
        ("Current pickup delay",ci,[(180,I)],dict(i_pct=25,i_ms=180)),
        ("Interrupted current timer",ci[:-1]+s(10)+ci[:-1],[],dict(i_ms=170)),
        ("Missing A",lost,[(80,LOSS)],dict(loss_mask=1,i_ms=0)),
        ("Missing B",s(80,i=(8000,0,8000)),[(80,LOSS)],dict(loss_mask=2)),
        ("Missing C",s(80,i=(8000,8000,0)),[(80,LOSS)],dict(loss_mask=4)),
        ("Two missing phases",s(80,i=(0,0,8000)),[(80,LOSS)],dict(loss_mask=3)),
        ("Changing phase does not combine times",lost[:-1]+s(70,i=(8000,0,8000)),[],dict(loss_ms=70)),
        ("Loss threshold inclusive",s(80,i=(800,8000,8000)),[(80,LOSS)],dict(loss_mask=1)),
        ("Loss threshold plus one",s(80,i=(801,8000,8000)),[],dict(loss_ms=0)),
        ("Transient interruption",lost[:-1]+s(10),[],dict(loss_ms=0)),
        ("Loss survives disconnect",lost+s(300),[(80,LOSS)],dict(loss_mask=1,a_ma=0,b_ma=0,c_ma=0)),
        ("OV boundary",s(200,v=(440000,)*3),[],dict(ov_ms=0)),
        ("OV pickup delay",s(120,v=(440001,)*3),[(120,OV)],dict(ov_ms=120)),
        ("Temporary overvoltage",ov[:-1]+s(10),[],dict(ov_ms=0)),
        ("Worst line OC",s(10)+s(100,i=(12001,8000,8000)),[(110,1)],dict(first=1)),
        ("Balanced UV",s(200,v=(350000,)*3),[(200,2)],dict(first=2)),
        ("UV and imbalance",s(200,v=(350000,400000,400000)),[(150,V),(200,V|2)],dict(first=V)),
        ("Simultaneous V and I",s(30,i=UNEQUAL)+s(150,v=SKEW,i=UNEQUAL),[(180,V|I)],dict(first=V|I)),
        ("OV before imbalance",s(150,v=(450000,400000,400000)),[(120,OV),(150,OV|V)],dict(first=OV)),
        ("No reset with run high",lost+s(10,reset=1),[(80,LOSS)],dict(mode=3)),
        ("Reject held reset",lost+s(10,reset=1)+ok,[(80,LOSS)],dict(mode=3)),
        ("Reset clears loss flags",lost+ok,[(80,LOSS),(90,0)],dict(loss_ms=0,loss_mask=0,mode=0,first=0)),
        ("Reject OV recovery above 420 V",ov+s(10,v=(420001,)*3,run=0,reset=1),[(120,OV)],{}),
        ("OV clears at 420 V",ov+s(10,v=(420000,)*3,run=0,reset=1),[(120,OV),(130,0)],{}),
        ("Reject residual voltage imbalance",vi+s(10,v=(390000,400000,410000),run=0,reset=1),[(150,V)],{}),
        ("Voltage clears at two percent",vi+s(10,v=(392000,400000,408000),run=0,reset=1),[(150,V),(160,0)],{}),
        ("Fault repeats on new run",lost+ok+lost,[(80,LOSS),(90,0),(170,LOSS)],dict(first=LOSS)),
        ("Startup and phase loss tie",s(170,i=(40000,)*3,rpm=0)+s(80,i=(0,40000,40000),rpm=0),
         [(250,LOSS|8)],dict(first=LOSS|8)),
    ]
    for name, samples, expected, fields in tests:
        rows = replay(samples)
        changes, prev = [], 0
        for r in rows:
            if r["faults"] != prev:
                changes.append((r["end_ms"],r["faults"]))
                prev = r["faults"]
        got = {key: rows[-1][key] for key in fields}
        if changes != expected or got != fields:
            raise AssertionError(f"{name}: {changes} {got}, expected {expected} {fields}")
        print("PASS", name)

    # First sample of each disturbance ends at 210 ms.
    cases = {
        "Balanced": s(400),
        "Voltage imbalance": s(400,v=SKEW),
        "Current imbalance": s(400,i=UNEQUAL),
        "Phase A loss": s(400,i=OPEN),
        "Overvoltage": s(400,v=HIGH),
        "Simultaneous faults": s(30,i=UNEQUAL)+s(370,v=SKEW,i=UNEQUAL),
    }
    data = {k: replay(s(200) + fault + s(100) + s(90,run=0) + ok + s(100,run=0) + s(100))
            for k,fault in cases.items()}
    with (root/"phases.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream,fieldnames=["scenario", *data["Balanced"][0]])
        writer.writeheader()
        for name, rows in data.items():
            writer.writerows(dict(scenario=name,**r) for r in rows)
    html=(root/"phases.template.html").read_text(encoding="utf-8")
    (root/"demo.html").write_text(html.replace("/*DATA*/null",json.dumps(data)),encoding="utf-8")
    return len(tests)
