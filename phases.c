#include "phases.h"
#include <math.h>
#include <stdint.h>

typedef struct {
    int min, max;
    int64_t sum, dev3;
} Stats;

static Stats stats(const int values[3])
{
    Stats s = {values[0], values[0], 0, 0};
    for (int k = 0; k < 3; ++k) {
        if (values[k] > s.max) s.max = values[k];
        if (values[k] < s.min) s.min = values[k];
        s.sum += values[k];
    }
    /* Three times the largest absolute deviation from the mean.
       Scaling by three avoids rounding near an exact trip boundary. */
    int64_t above = 3LL*s.max - s.sum, below = s.sum - 3LL*s.min;
    s.dev3 = above > below ? above : below;
    return s;
}

static double percent(Stats s)
{
    return s.sum ? 100.0*s.dev3/s.sum : 0.0;
}

static bool exceeds(Stats s, int limit)
{
    return 100*s.dev3 > limit*s.sum;
}

static unsigned qualify(unsigned latched, unsigned flag, int *ms, bool active, int delay)
{
    if (latched & flag) return NONE;
    *ms = active ? *ms + STEP_MS : 0;
    return *ms >= delay ? flag : NONE;
}

void phase_step(PhaseRelay *p, const int v[3], const int i[3], int rpm, bool reset)
{
    Stats volts = stats(v), amps = stats(i);
    p->v_percent = percent(volts);
    p->i_percent = percent(amps);
    unsigned prior = p->drive.relay.faults;
    const bool loaded = amps.max >= I_GATE_MA;
    int missing = 0;
    double square_sum = 0;
    for (int k = 0; k < 3; ++k) {
        if (loaded && 100LL*i[k] <= (int64_t)LOSS_PERCENT*amps.max)
            missing |= 1 << k;
        square_sum += (double)i[k]*i[k];
    }
    /* The Phase 4 resistance is an equivalent whole-motor parameter.
       RMS across channels preserves the original balanced copper losses. */
    const int heat_ma = (int)(sqrt(square_sum/3.0) + 0.5);
    unsigned flags = qualify(prior, V_IMBAL, &p->v_ms, exceeds(volts, V_LIMIT), V_DELAY);
    flags |= qualify(prior, I_IMBAL, &p->i_ms,
                     loaded && !missing && exceeds(amps, I_LIMIT), I_DELAY);
    /* Require the same phase to be missing continuously. */
    if (!(prior & PHASE_LOSS)) {
        p->loss_ms = 0;
        for (int k = 0; k < 3; ++k) {
            int bit = 1 << k;
            int ms = (missing & bit) ? p->missing_ms[k] + STEP_MS : 0;
            p->missing_ms[k] = ms;
            if (ms > p->loss_ms) p->loss_ms = ms;
            if (ms >= LOSS_DELAY) {
                flags |= PHASE_LOSS;
                p->loss_mask |= bit;
            }
        }
    }
    flags |= qualify(prior, OVERVOLT, &p->ov_ms, volts.max > OV_MV, OV_DELAY);


    bool recovered = volts.max <= OV_CLEAR_MV && !exceeds(volts,V_CLEAR) &&
                     (!loaded || !exceeds(amps,I_CLEAR));
    supervise_channels(&p->drive, amps.max, volts.min, rpm, reset, flags, recovered, heat_ma);
    if (prior && !p->drive.relay.faults) {
        for (int k=0; k<3; ++k) p->missing_ms[k]=0;
        p->loss_mask = p->v_ms = p->i_ms = p->loss_ms = p->ov_ms = 0;
    }
}
