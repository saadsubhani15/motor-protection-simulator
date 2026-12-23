#ifndef THERMAL_H
#define THERMAL_H
/* Illustrative constants for a single lumped winding. No hardware calibration. */
#define AMBIENT_C       25.0
#define WINDING_OHM      1.0
#define R_TH_K_PER_W     1.0
#define C_TH_J_PER_K    60.0
#define TRIP_C         100.0
#define RESET_C         70.0

/* Track rise above ambient so Relay r = {0} starts at room temperature. */
double thermal_step(double rise_c, int current_ma);
#endif
