#ifndef PROTECTION_H
#define PROTECTION_H
#include <stdbool.h>

/* Simulated RMS readings in milliamps and millivolts. Exercise values only. */
enum {
    STEP_MS = 10,
    OC_PICKUP_MA = 12000, OC_DELAY_MS = 100, OC_RESET_MA = 10000,
    UV_PICKUP_MV = 360000, UV_DELAY_MS = 200, UV_RESET_MV = 380000
};

enum { NONE = 0, OC = 1, UV = 2, TH = 4, BLOCKED = 8, JAM = 16, START_TIMEOUT = 32,
       V_IMBAL = 64, I_IMBAL = 128, PHASE_LOSS = 256, OVERVOLT = 512 };

typedef struct {
    double rise_c;        /* Temperature above ambient, retained through reset */
    int high_ms;
    int low_ms;
    unsigned faults;       /* All causes latched since the last accepted reset */
    unsigned first;        /* Cause(s) on the first trip tick of this episode */
    bool was_pressed;
} Relay;

/* Start with Relay relay = {0}. Call once per complete interval. */
void step(Relay *relay, int current_ma, int voltage_mv, bool pressed);
/* Extended entry for the drive. All causes are recorded on the same tick. */
void protection_tick(Relay *r, int ma, int mv, bool pressed,
                     int pickup_ma, unsigned extra_faults, bool allow_reset, int heat_ma);
#endif
