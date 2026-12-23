# Motor protection | Phase 6

Extract to a new folder. In PowerShell, open the folder containing run.py. With Python 3.9+ and GCC or Clang on PATH, run:

    python run.py
    Start-Process .\demo.html

The runner compiles all C programs and runs 120 checks. No external Python packages are required. On Linux or macOS use python3 run.py. For immediate viewing, open the included demo.html offline. The other links open the previous rotor, thermal and electrical experiments. The template files are generator inputs.

## Try this first

Choose Phase A loss. At 270 ms the loss timer is at 70 ms. At 280 ms it reaches 80 ms and the first cause latches. At 290 ms all three motor currents are zero. The recorded phase A flag is retained. With the run command removed, a fresh reset clears the latch at 800 ms. The separate run command returns for the interval ending at 910 ms.

Choose Simultaneous faults next. The current disturbance starts at 200 ms and the voltage disturbance starts at 230 ms. Their 180 ms and 150 ms delays expire on the same 380 ms sample. The first mask is 128 + 64 = 192.

## Inputs and decisions

The six synthetic traces supply source-side line-to-line RMS voltages AB, BC, CA, motor-side RMS currents A, B, C and a prescribed speed to the C supervisor. Values are in mV, mA and rpm. In these traces the shaft speed is supplied as 1500 rpm to isolate the electrical tests. Rotor dynamics are demonstrated separately in rotor.html. A trip opens an ideal disconnect for the next interval. A trip row therefore still contains the triggering current.

Imbalance is 100 times the maximum absolute deviation from the three-value mean divided by that mean. When all readings are zero the reported imbalance is defined as zero. Both voltage and current comparisons use scaled integer arithmetic so a value exactly at pickup does not trigger imbalance.

| Check | Illustrative qualification | Continuous delay | Mask |
| :--- | :--- | ---: | ---: |
| Voltage imbalance | Above 3% | 150 ms | 64 |
| Current imbalance | Above 15% with no phase missing | 180 ms | 128 |
| Suspected current phase loss | Same channel at or below 10% of maximum current | 80 ms | 256 |
| Overvoltage | Highest line voltage above 440 V | 120 ms | 512 |

Current imbalance and loss require at least one channel at 2 A or above. Each missing phase has its own consecutive timer. Phase loss takes precedence over current imbalance. The loss mask identifies A = 1, B = 2, C = 4. A low current reading cannot distinguish an open line from a failed sensor. A disconnected motor cannot demonstrate that the source of a prior current fault has been repaired.

The earlier OC and UV logic receives the highest current and lowest line voltage. Thermal input is the quadratic mean of the three currents, rounded to mA, to preserve the balanced winding model. The supervisor still uses startup and running modes. Acknowledgement requires a fresh reset with run low, the earlier electrical and thermal conditions, no more than 420 V on any pair, and at most 2% voltage imbalance. If currents are measurable, imbalance must also be at most 10%. In this replay run low forces current to zero. Reset clears the record and does not command a restart.

## Files and checks

* phases.c and phases.h implement the new channels. rotor.c merges simultaneous causes before calling protection.c. phase_replay.c is the terminal adapter.
* threephase.py generates the input scenarios and checks exact trip times, equality boundaries, interrupted faults, phase identification and reset behaviour. run.py retains the earlier 80 checks.
* phases.csv contains the 600 new samples, including separate timers and first-fault codes. See ROTOR.md and THERMAL.md for previous experiments.
* To test a different voltage spread, change only the Voltage imbalance entry in the cases dictionary in threephase.py to s(400,v=(388000,400000,412000)). Rerun the runner. The 3% boundary should remain clear. Restore the original entry after the experiment.

## Scope and references

These are fictional settings for a software exercise. No physical equipment was tested. The model consumes scripted RMS signals, without waveform sampling, phasor estimation, sequence analysis or a three-phase electromagnetic plant. Do not use it for equipment protection. The voltage metric follows the US Department of Energy motor systems guidance. Current phase loss is inferred using this project's own heuristic.

* [DOE motor systems guidance on voltage unbalance](https://www.energy.gov/sites/prod/files/2014/04/f15/eliminate_voltage_unbalanced_motor_systemts7.pdf)
* [Schneider Electric overview of motor protection functions](https://productinfo.se.com/tesys_t_user_guides/viewer?docidentity=D-SE-0063333&extension=xml&lang=en&manualidentity=D-SE-0063613)
