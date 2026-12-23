# Phase 5 | Motor startup and locked rotor simulation

Extract this ZIP to a new folder. In PowerShell, open that folder and run:

    python run.py
    Start-Process .\rotor.html

Python 3.9+ and GCC or Clang on PATH are sufficient. The run builds the C code, runs 30 electrical, 20 thermal and 30 rotor checks and rewrites the reports. To inspect the saved results without building, open rotor.html directly. The two links on top open the previous experiments. Files ending in .template.html are generator inputs.

## What the three traces show

| Case | C result | Why |
| :--- | :--- | :--- |
| Normal start | Running at 440 ms | Speed reaches 1350 rpm and current falls toward 8 A |
| Blocked start | Trip at 250 ms | Current stays at 40 A with zero shaft speed |
| Running jam | Fault at 1500 ms, trip at 1570 ms | The brake stalls the rotor. Six consecutive readings meet the running jam criteria |

Click the timeline or use the arrow keys on the slider. Each point is the end of one 10 ms interval. rotor.csv holds all 750 rows. Current and torque describe the start of an interval, and speed and latch state describe its end. The simulated disconnect cuts current in the next interval. A nonzero current at the trip marker is expected.

## Controller

Read request_power() and supervise() in rotor.c. A rising run command enters STARTING. The normal 12 A overcurrent threshold would trip our successful start after 100 ms. Instead STARTING uses a separate 45 A pickup with the same 100 ms delay. The 12 A threshold resumes on the interval after attaining 1350 rpm. UV and the thermal model remain active. If the simulated drive fails to reach 1350 rpm within 1 s, the controller records a timeout. Reaching speed on that last tick succeeds.

At or above 24 A and at or below 150 rpm the stall timer counts consecutive 10 ms samples. A gap clears it. During startup, 250 ms is needed for a blocked-start trip. Once running, a jam needs 60 ms. The jam scenario adds 250 N m of opposing load after 1500 ms. The first qualifying interval ends at 1520 ms, the sixth at 1570 ms. The 60 ms timer and 70 ms delay from load application measure different things.

Mode codes are 0 off, 1 starting, 2 running and 3 tripped. Fault masks are 1 overcurrent, 2 undervoltage, 4 thermal, 8 blocked start, 16 running jam and 32 start timeout. All causes on the first trip tick are retained in first. Run must be low for a fresh reset press to work. Previous electrical and thermal reset conditions still apply. Reset returns to OFF. A new run edge is required.

## Model and checks

plant.c integrates J dω/dt = electromagnetic torque − load torque − Bω using forward Euler, a 10 ms interval, J = 0.025 kg m² and B = 0.020 N m s/rad. The synthetic motor has a 5 N m baseline load and a linear torque-speed curve with 25 N m starting torque, selected to settle at 1500 rpm. Speed cannot reverse. The simplified current estimate is 8 + 32(1 − rpm / 1500) A when energized. Only the plant receives the brake setting. The relay observes the resulting current and shaft speed.

For a normal start the continuous solution is 1500(1 − exp(−t/τ)) rpm, τ = J × (1500 × 2π / 60) / 20 seconds. mechanical.py compares each numerical startup sample with this expression and checks for less than 16 rpm peak error. Additional tests inject measurements directly to check timing boundaries, simultaneous faults, reset and restart. The older runs use the normal overcurrent setting without a start command. See THERMAL.md for their model.

All values are fictional simulation parameters. No physical tests were performed. The linear speed-current relationship omits voltage dependence, electromagnetic transients, slip physics and sensor noise. The brake is an idealized opposing torque. A real machine may behave very differently. Do not use these settings or this code to protect equipment.
