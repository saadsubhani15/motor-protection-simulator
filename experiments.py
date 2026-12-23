"""Phase 4 checks. Independent closed-form reference for the specified example."""
import csv
import json
import math

TH = 4


def analytical(rows):
    """Exact constant-input solution, recomputed only at current changes."""
    t0, initial, last = 0, 25.0, None
    exact = initial
    for r in rows:
        if r["current_ma"] != last:
            initial, last, t0 = exact, r["current_ma"], r["end_ms"] - 10
            target = 25.0 + (last / 1000.0)**2
        exact = target + (initial - target) * math.exp(-(r["end_ms"] - t0) / 60000)
        r["exact_c"] = exact
        r["error_c"] = abs(exact - r["temperature_c"])
    return max(r["error_c"] for r in rows)


def thermal_experiments(root, s, replay):
    checks = []

    def check(name, ok):
        if not ok:
            raise AssertionError(name)
        print("PASS", name)
        checks.append(name)

    # See how temperature evolves if power is deliberately left on in simulation.
    cold = replay(s(1000, 0))
    check("Idle stays at ambient", all(r["temperature_c"] == 25 for r in cold))
    load8 = replay(s(210000, 8000))
    check("8 A stays clear", all(r["faults"] == 0 and r["temperature_c"] < 89 for r in load8))
    check("8 A exact curve", analytical(load8) < 0.003)
    load10 = replay(s(210000, 10000))
    check("10 A exact curve", analytical(load10) < 0.004)
    check("I squared scaling", abs((load10[0]["temperature_c"]-25) /
                                   (load8[0]["temperature_c"]-25) - 1.5625) < 1e-6)
    check("One time constant", abs(load10[5999]["temperature_c"] -
                                   (25 + 100 * (1 - math.exp(-1)))) < 0.004)
    mixed = replay(s(84000, 10000) + s(200, 14000, 350000))[-1]
    check("Thermal first with UV and OC later", mixed["faults"] == 7 and mixed["first"] == TH)
    mixed = replay(s(200, 10000, 350000) + s(84000, 10000))[-1]
    check("UV first stays recorded", mixed["first"] == 2 and mixed["faults"] == 6)

    # The early press begins at the interval ending at 90 s and persists through 115 s.
    # The reset at 120 s and new current command at 125 s are separate events.
    schedule = (s(85000, 10000) + s(4990, 0) + s(25010, 0, reset=1)
                + s(4990, 0) + s(10, 0, reset=1) + s(5000, 0) + s(85000, 10000))
    rows = replay(schedule, disconnect=True)
    worst = analytical(rows)
    check("Full heating and cooling curve", worst < 0.004)
    trips = [r for i, r in enumerate(rows) if r["tripped"] and not rows[i-1]["tripped"]]
    check("Two thermal trips only", len(trips) == 2 and all(r["faults"] in (0, TH) for r in rows))
    t1, t2 = [r["end_ms"] for r in trips]
    check("Cold trip within one tick of closed form", abs(t1 - 60000*math.log(4)) <= 10)
    check("Threshold crossed on first trip", rows[t1//10-2]["temperature_c"] < 100 <= trips[0]["temperature_c"])
    check("Next sample current cut", all(rows[t//10]["current_ma"] == 0 for t in [t1,t2]))
    check("Hot reset rejected", rows[8999]["faults"] == TH and rows[8999]["temperature_c"] > 70)
    check("Held reset after cooling", rows[11499]["faults"] == TH and rows[11499]["temperature_c"] < 70)
    check("New press clears latch", rows[11998]["faults"] == TH and
          rows[11999]["faults"] == rows[11999]["first"] == 0)
    check("Reset preserves heat", 25 < rows[11999]["temperature_c"] < 70 and
          abs(rows[11999]["temperature_c"] - rows[11998]["temperature_c"]) < .01)
    warm = rows[12499]["temperature_c"]
    warm_time = t2 - 125000
    check("Warm trip earlier", 0 < warm_time < t1)
    check("Warm trip within one tick", abs(warm_time - 60000 * math.log((125-warm)/25)) <= 10)
    check("No overcurrent pickup", all(r["high_ms"] == 0 for r in rows))

    print(f"Cold trip {t1/1000:.2f} s | Warm trip {warm_time/1000:.2f} s from {warm:.2f} C")
    print(f"Peak absolute temperature error on {len(rows)} replay samples: {worst:.6f} C")
    with (root / "thermal.csv").open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # Embed the C samples for offline inspection. Curve points use 0.1 s spacing.
    data = [[round(r["temperature_c"], 5), r["current_ma"]//1000, r["faults"], r["reset"],
             round(r["error_c"], 7)] for r in rows]
    curves = [[round(r["temperature_c"], 5) for r in trace[9::10]] for trace in (rows, load8, load10)]
    payload = dict(samples=data, curves=curves, cold=t1//10, hot=t2//10, error=round(worst,6))
    template = (root / "thermal.template.html").read_text(encoding="utf-8")
    html = template.replace("/*REPLAY*/null", json.dumps(payload, separators=(",", ":")))
    (root / "thermal.html").write_text(html, encoding="utf-8")
    return len(checks)
