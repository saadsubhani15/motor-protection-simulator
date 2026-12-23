#include "rotor.h"

bool request_power(Drive *d, bool run)
{
    bool rising = run && !d->last_command;
    d->last_command = run;
    if (d->relay.faults != NONE) return false;
    if (!run) {
        d->mode = OFF;
        d->start_ms = d->lock_ms = 0;
    } else if (rising && d->mode == OFF) {
        d->mode = STARTING;
    }
    return d->mode == STARTING || d->mode == RUNNING;
}

void supervise(Drive *d, int ma, int mv, int rpm, bool reset)
{
    supervise_channels(d, ma, mv, rpm, reset, NONE, true, ma);
}

void supervise_channels(Drive *d, int ma, int mv, int rpm, bool reset,
                        unsigned extra, bool phase_reset_ok, int heat_ma)
{
    const bool starting = d->mode == STARTING;
    const int pickup = starting ? START_OC_MA : OC_PICKUP_MA;

    if (starting || d->mode == RUNNING) {
        if (rpm <= LOW_RPM && ma >= LOCK_MA) d->lock_ms += STEP_MS;
        else d->lock_ms = 0;

        if (starting) {
            d->start_ms += STEP_MS;
            if (rpm >= RUN_RPM) {
                d->mode = RUNNING;
                d->lock_ms = 0;
            } else if (d->lock_ms >= BLOCK_MS) {
                extra |= BLOCKED;
            } else if (d->start_ms >= START_LIMIT_MS) {
                extra |= START_TIMEOUT;
            }
        } else if (d->lock_ms >= JAM_MS) {
            extra |= JAM;
        }
    }

    /* Preserve OC, UV, thermal integration, and first-cause ties from Phase 4.
       Reset is rejected while the run command is asserted. */
    protection_tick(&d->relay, ma, mv, reset, pickup, extra,
                    !d->last_command && phase_reset_ok, heat_ma);
    if (d->relay.faults != NONE) {
        d->mode = TRIPPED;
    } else if (d->mode == TRIPPED) {
        d->mode = OFF;
        d->start_ms = d->lock_ms = 0;
    }
}
