# Validation record

The same C and Python source passed the full suite on Windows (Python 3.13.2, GCC 14.2) and in a separate Linux build (Python 3.12.16, GCC 14.2). The [console record](validation.txt) is from the Linux run. Source, scripted inputs and expected values are included. Run `python run.py` to reproduce the checks. The dashboard is optional for testing.

| Group | Checks | Representative failure caught |
| :--- | ---: | :--- |
| Electrical | 30 | A held reset clears a fault, or a simultaneous trip loses a cause |
| Thermal | 20 | The temperature estimate drops to ambient on reset |
| Rotor | 30 | A normal start trips, or a stall timer survives an interruption |
| Three-phase | 40 | Gaps on different phases combine into a false phase loss |
| Live interface | 43 | A bad CRC changes state, a trip snapshot is lost, or an event disappears from the log |

These are deterministic checks, not independent field trials or a coverage percentage.

## Why the jam takes 70 ms

The drive runs at nominal load for 1,500 ms. The simulated brake then adds 250 N·m of resisting torque. Each row combines current at interval start with speed at interval end. The speed and current thresholds must both qualify for six consecutive 10 ms intervals. The last column shows the elapsed timer retained at the trip.

| Time (ms) | Speed (rpm) | Current (A) | Timer (ms) | First cause |
| ---: | ---: | ---: | ---: | :--- |
| 1500 | 1499 | 8.013 | 0 | None |
| 1510 | 545 | 8.013 | 0 | None |
| 1520 | 0 | 28.384 | 10 | None |
| 1560 | 0 | 40.000 | 50 | None |
| 1570 | 0 | 40.000 | 60 | Jam |
| 1580 | 0 | 0.000 | 60 | Jam |

The first interval after the load change fails the pickup conditions. The 60 ms qualifying timer then expires at 1,570 ms. The model cuts current on the next interval. The elapsed 70 ms is simulated time and excludes any physical switching dynamics.

## Thermal check

For a constant-current segment the reference solves the first-order heat balance analytically. The C controller uses forward Euler every 10 ms. The maximum absolute difference in the 21,000-sample protected replay was 0.003066 °C. In that experiment the cutoff occurred after 83.18 s from 25 °C and after 55.12 s from 62.36 °C. The second load started at 125 s, so the second trip was at 180.12 s. This measures numerical agreement with an assumed equation. It does not bound errors for real windings.

## Scope

A live Windows run demonstrated the dashboard and the 163 checks. The Linux run independently exercised the event log, RTU frame exchange and HTTP endpoints. The workflow configuration is included for future runs. Physical sensors, a contactor, RS-485 timing, networked controllers and industrial protection certification are outside this project.
