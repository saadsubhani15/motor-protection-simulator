#include "protection.h"
#include "thermal.h"

/* Each channel owns its timer. Returning here leaves the other channel free
   to process the very same sample. A latched timer stays at its delay. */
static void check_current(Relay *r, int current_ma, int pickup_ma)
{
    if (r->faults & OC) return;
    if (current_ma <= pickup_ma) {
        r->high_ms = 0;
        return;
    }
    r->high_ms += STEP_MS;
    if (r->high_ms >= OC_DELAY_MS) {
        r->high_ms = OC_DELAY_MS;
        r->faults |= OC;
    }
}

static void check_voltage(Relay *r, int voltage_mv)
{
    if (r->faults & UV) return;
    if (voltage_mv >= UV_PICKUP_MV) {
        r->low_ms = 0;
        return;
    }
    r->low_ms += STEP_MS;
    if (r->low_ms >= UV_DELAY_MS) {
        r->low_ms = UV_DELAY_MS;
        r->faults |= UV;
    }
}

void protection_tick(Relay *r, int current_ma, int voltage_mv, bool pressed,
                     int pickup_ma, unsigned extra_faults, bool allow_reset, int heat_ma)
{
    const bool new_press = pressed && !r->was_pressed;
    r->was_pressed = pressed;

    /* Temperature evolves on EVERY tick, including cooldown and manual reset. */
    r->rise_c = thermal_step(r->rise_c, heat_ma);
    const double temperature_c = AMBIENT_C + r->rise_c;
    const bool cool_enough = !(r->faults & TH) || temperature_c <= RESET_C;

    /* Acknowledge the entire episode together. A rejected press is consumed. */
    if (allow_reset && !extra_faults && r->faults != NONE && new_press &&
        current_ma <= OC_RESET_MA && voltage_mv >= UV_RESET_MV &&
        cool_enough && temperature_c < TRIP_C) {
        r->faults = NONE;
        r->first = NONE;
        r->high_ms = 0;
        r->low_ms = 0;
        return;
    }

    r->faults |= extra_faults;
    check_current(r, current_ma, pickup_ma);
    check_voltage(r, voltage_mv);

    if (temperature_c >= TRIP_C) r->faults |= TH;

    /* Record after all checks so a tie is not decided by function order. */
    if (r->first == NONE && r->faults != NONE) {
        r->first = r->faults;
    }
}

/* Previous electrical and thermal experiments use the normal OC pickup. */
void step(Relay *r, int current_ma, int voltage_mv, bool pressed)
{
    protection_tick(r, current_ma, voltage_mv, pressed, OC_PICKUP_MA, NONE, true, current_ma);
}
