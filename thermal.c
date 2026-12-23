#include "thermal.h"
#include "protection.h"

double thermal_step(double rise_c, int current_ma)
{
    /* Forward Euler. Units are A, s, W and degrees C above ambient. */
    const double amps = current_ma / 1000.0;
    const double dt_s = STEP_MS / 1000.0;
    const double copper_w = amps * amps * WINDING_OHM;
    const double cooling_w = rise_c / R_TH_K_PER_W;
    const double rate_c_per_s = (copper_w - cooling_w) / C_TH_J_PER_K;
    return rise_c + dt_s * rate_c_per_s;
}
