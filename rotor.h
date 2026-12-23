#ifndef ROTOR_H
#define ROTOR_H
#include "protection.h"

/* Example settings for the synthetic plant only. */
enum {
    START_OC_MA = 45000, RUN_RPM = 1350, LOW_RPM = 150,
    LOCK_MA = 24000, BLOCK_MS = 250, JAM_MS = 60, START_LIMIT_MS = 1000
};
typedef enum { OFF, STARTING, RUNNING, TRIPPED } Mode;
typedef struct {
    Relay relay;
    Mode mode;
    int start_ms, lock_ms;
    bool last_command;
} Drive;

/* A fresh run command is required after a reset. */
bool request_power(Drive *d, bool run);
void supervise(Drive *d, int ma, int mv, int rpm, bool reset);
void supervise_channels(Drive *d, int ma, int mv, int rpm, bool reset,
                        unsigned extra, bool phase_reset_ok, int heat_ma);
#endif
