# Three-Phase Motor Protection Simulator

A C11 controller distinguishes a 40 A motor start from a stalled rotor. Python drives eight simulated disturbances, reads 21 registers over a virtual Modbus RTU link and displays the trip history in a local browser.

[Explore the interactive motor replay](https://saadsubhani15.github.io/projects/motor-protection.html) · [Read the validation results](docs/VALIDATION.md)

![Simulated speed and current during a running jam](docs/jam.svg)

The drive reaches its running threshold in 440 ms during a normal start. A blocked start trips at 250 ms. A jam imposed after the motor reaches speed trips 70 ms after the load changes. [See the sample-by-sample explanation](docs/VALIDATION.md).

## Run locally

Use Python 3.9 or newer and GCC or Clang on PATH. The Python code uses only the standard library. In the project folder run

```powershell
python run.py --live
```

The command compiles the C sources, runs 163 checks, builds the replay pages and opens the local dashboard. Keep the terminal open. If the browser stays closed, open the printed loopback URL. Press Ctrl+C before rebuilding. Use `python3` on systems where that is the Python launcher.

* For a quick look without a compiler, open [docs/index.html](docs/index.html) locally in a browser. It contains recorded simulation data.
* For verification only, run `python run.py`. The [validation record](docs/VALIDATION.md) explains the experiments.
* To reopen the dashboard after a full build, run `python live.py`.

## Reproduce a jam

1. Click **Start**. Wait for **Running** and approximately 1,500 rpm.
2. Select **Shaft jam** and click **Inject fault**. Switch to **Last trip** to inspect the six-second history. The frozen snapshot shows 40 A at the trip while the live current falls to zero.
3. Open **Modbus RTU** for the request and response bytes. **Export CSV** saves the event log.
4. Click **Remove**, then **Reset latch**. The drive remains off until a fresh start.
5. With the shaft stationary, inject the jam before starting. Compare the blocked-start time with the running-jam time.

## How the pieces fit

| Layer | Implementation | What it does |
| :--- | :--- | :--- |
| Simulated drive | [simulator.c](simulator.c) | Updates shaft speed and applies faults to synthetic current and voltage readings |
| Protection | [rotor.c](rotor.c), [phases.c](phases.c), [protection.c](protection.c), [thermal.c](thermal.c) | Evaluates independent timers, retains winding heat and latches all first-tick causes |
| Communication | [bus.py](bus.py), [register map](REGISTERS.md) | Exchanges FC03 reads and FC06 writes, checks CRC-16 and reports protocol exceptions |
| Monitoring | [live.py](live.py), [dashboard.js](dashboard.js) | Displays telemetry, saves snapshots and journals events to CSV |
| Experiments | [rotor](ROTOR.md), [thermal](THERMAL.md), [three-phase](PHASE6.md) | Replays reproducible conditions and compares simulations with expected results |

The eight inputs are shaft jam, loss of phase A current, undervoltage, overvoltage, voltage imbalance, current imbalance, overcurrent and sustained thermal load. Applying a jam before starting exercises blocked-start detection.

## Engineering limits

Each step represents 10 ms of model time. The browser refreshes approximately five times per second. Use simulated timestamps for timing comparisons. The model uses synthetic RMS readings, a linear torque-speed curve and a single thermal state. A forced sensor reading need not change torque. The RTU frames travel through local process pipes. The project has no physical serial link, calibrated motor or tested breaker. Its illustrative settings must not be used for equipment protection.

## Rebuilding the public case study

After running the suite, use `python docs/build_case.py` to regenerate the embedded traces and SVG from rotor.csv. The static case study does not start a server. The workflow in .github/workflows/checks.yml runs the suite on Linux and Windows when configured in GitHub Actions.
