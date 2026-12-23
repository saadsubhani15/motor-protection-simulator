"""Refresh the offline replay and SVG from the runner's rotor.csv output."""
from pathlib import Path
import csv
import json
HERE = Path(__file__).resolve().parent
traces = {}
with (HERE.parent / "rotor.csv").open(newline="") as f:
    for row in csv.DictReader(f):
        traces.setdefault(row["scenario"], []).append(
            [int(row[k]) for k in ("end_ms","rpm","current_ma","lock_ms","mode","first")])
assert list(traces) == ["Normal start", "Blocked start", "Running jam"]
assert all(len(trace)==250 for trace in traces.values())
jam = traces["Running jam"]
def path(rows, key, scale, base, height):
    return " ".join(f'{("M" if j==0 else "L")}{76+row[0]*.31:.1f},{base-height*row[key]/scale:.1f}' for j,row in enumerate(rows))
def svg(rows):
    grid = ''.join(f'<path d="M{76+t*.31} 76V360" stroke="#2b384b"/><text x="{76+t*.31}" y="390" text-anchor="middle">{t}</text>' for t in range(0,2501,500))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 430" role="img" aria-label="Shaft speed falls from 1500 rpm as current rises to 40 amperes. The controller trips at 1570 milliseconds.">
<rect width="900" height="430" rx="16" fill="#101924"/>
<g font-family="system-ui,sans-serif" fill="#aec1d6" font-size="16">
<text x="34" y="44" font-weight="600" fill="#f1f6ff" font-size="24">Running jam</text>
<text x="850" y="44" text-anchor="end" font-size="19" fill="#fac58d">70 ms to trip</text>
{grid}
<path d="M76 192H851M76 360H851" stroke="#40546b"/>
<text x="62" y="111" text-anchor="end">1500</text><text x="62" y="191" text-anchor="end">0</text>
<text x="62" y="271" text-anchor="end">40</text><text x="62" y="359" text-anchor="end">0</text>
<text x="90" y="87" fill="#71dec3">Shaft speed (rpm)</text>
<text x="90" y="243" fill="#91bcff">Current (A)</text>
<path d="{path(rows,1,1500,192,88)}" stroke="#71dec3" stroke-width="4" fill="none"/>
<path d="{path(rows,2,40000,360,95)}" stroke="#91bcff" stroke-width="4" fill="none"/>
<path d="M541 77V360M562.7 77V360" stroke="#fac58d" stroke-width="2" stroke-dasharray="4 5"/>
<text x="577" y="106" fill="#fac58d">Trip at 1,570 ms</text>
<text x="460" y="417" text-anchor="middle">Simulation time (ms)</text></g></svg>'''
(HERE/"jam.svg").write_text(svg(jam),encoding="utf-8")
template=(HERE/"case.template").read_text(encoding="utf-8")
(HERE/"index.html").write_text(template.replace("/*RUNS*/[]", json.dumps(list(traces.values()),separators=(",",":"))).replace("<!--CHART-->",svg(jam)),encoding="utf-8")
