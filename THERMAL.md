# Phase 4 | Motor thermal protection

Start with the question from Phase 3. Can a steady 10 A cause a thermal trip if the overcurrent threshold is 12 A? In this example it can. The answer depends on the equilibrium temperature, the initial temperature and the duration.

## Run

Extract into a new directory. Open PowerShell in the directory containing run.py. With Python 3.9 or later and GCC or Clang on PATH, run:

    python run.py
    Start-Process .\thermal.html

On Linux or macOS run python3 run.py and open thermal.html in a browser. The two saved HTML reports also work offline before compilation. The .template.html files are inputs to the report generator. No extra packages are required.

The script runs 30 electrical and 20 thermal checks. It recreates thermal.html and thermal.csv for the 210 s thermal experiment, plus electrical.html and electrical.csv for the original one-second electrical replay. Do not edit generated files to change the simulation.

## Read the traces

* Select Cold trip at 83.18 s. The blue 8 A trace approaches 89 °C. The dashed 10 A trace would approach 125 °C with no cutoff. The protected run is disconnected at the end of the trip interval, so the next sample has zero current.
* Select Too hot at 90 s. A reset at 91.94 °C fails. At 115 s the temperature is below 70 °C, yet the button is still held.
* At 120 s a fresh press clears the latch. It leaves the estimated temperature near 65.60 °C. The simulated demand stays at zero for five more seconds.
* The second 10 A interval starts at 125 s from about 62.36 °C. The trip at 180.12 s is 55.12 s into the second run. A timestamp and a duration answer different questions.

The slider moves in 10 ms steps. Each reported current applies over the preceding interval. Each latch and temperature value is the result at the end of that interval. Curves are drawn every 100 ms. The CSV contains every 10 ms sample. The peak error is for the complete protected run, including cooling.

## How to read the code

1. thermal.h defines a fictional equivalent winding with electrical resistance 1 ohm, thermal resistance 1 K/W, thermal capacitance 60 J/K and ambient temperature 25 °C. The thermal trip and reset limits are 100 °C and 70 °C.
2. thermal.c stores the rise above ambient. For a constant current I, generated heat per second is I²R. Heat leaves at a rate of rise / Rth. Divide their difference by Cth to get the rate of temperature change. Forward Euler adds that rate times 0.010 s on each tick.
3. protection.c updates temperature on every tick. A thermal trip sets the TH flag (value 4) alongside OC (1) and UV (2). Read the condition cool_enough. A latched thermal trip additionally requires T <= 70 °C. Every reset still requires a fresh press, current <= 10 A and voltage >= 380 V. The code never zeroes the winding temperature on reset.
4. replay.c either passes through supplied measurements, as in Phase 3, or forces zero applied current while tripped for the thermal experiment. It represents an ideal simulated disconnect. The test profile determines the later demand.
5. experiments.py checks the C output against the continuous solution for each constant-current segment. For the same input history, T(t) = T_inf + (T_start - T_inf) exp(-t/tau), with tau = Rth Cth and T_inf = T_ambient + I²R Rth. The comparison checks numerical accuracy, not physical validity.

## Your next experiment

Predict whether 9 A will reach 100 °C from 25 °C, and how long it will take. Use t = tau ln((T_inf - T_start) / (T_inf - T_trip)) when T_start < T_trip < T_inf. Then run this separate experiment in PowerShell after building the project:

    python -c "from run import replay,segment; rows=replay(segment(210000,9000),disconnect=True); print(next((r['end_ms']/1000 for r in rows if r['tripped']), 'No trip during replay'))"

Repeat at 8 A. Compare predictions with the first trip time in seconds. The checks in experiments.py intentionally specify the original reference parameters, so leave those unchanged for this exercise.

## Scope

This simulation has one thermal state, fixed resistance, fixed cooling, no ambient changes and only lumped copper losses. It omits magnetic losses, motor speed, cooling airflow, sensor dynamics, real switching behaviour and temperature-dependent material properties. The effective resistance represents the whole simulated loss at the supplied RMS current. These settings do not describe any specific machine. Do not use this teaching example to operate or protect equipment.
