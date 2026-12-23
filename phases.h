#ifndef PHASES_H
#define PHASES_H
#include "rotor.h"

/* Example settings for synthetic sensor data. Percentages are whole numbers. */
enum {
    V_LIMIT = 3, V_CLEAR = 2, V_DELAY = 150,
    I_LIMIT = 15, I_CLEAR = 10, I_DELAY = 180,
    I_GATE_MA = 2000, LOSS_PERCENT = 10, LOSS_DELAY = 80,
    OV_MV = 440000, OV_CLEAR_MV = 420000, OV_DELAY = 120
};

typedef struct {
    Drive drive;
    int v_ms, i_ms, loss_ms, ov_ms;
    double v_percent, i_percent;
    int missing_ms[3];
    int loss_mask;  /* A = 1, B = 2, C = 4. Capture at the loss trip. */
} PhaseRelay;

/* Call after request_power(). Voltages are source-side line RMS AB, BC, CA.
   Currents are motor-side line RMS A, B, C. Input validation is in the adapter. */
void phase_step(PhaseRelay *p, const int v[3], const int i[3], int rpm, bool reset);
#endif
