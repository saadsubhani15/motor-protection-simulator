/* Phase 5. One row commands one interval. Only the simulated plant sees the
   brake load. The relay receives current, speed, voltage and button levels. */
#include "rotor.h"
#include "thermal.h"
#include <stdio.h>
#include <string.h>

#define NOMINAL_RAD_S (1500.0 * 6.283185307179586 / 60.0)
#define INERTIA 0.025
#define DRAG 0.020
#define LOAD 5.0

int main(int argc, char **argv)
{
    bool injected = argc == 2 && strcmp(argv[1], "inject") == 0;
    if (argc != 1 && !injected) return 2;
    Drive d = {0};
    double omega = 0.0;
    char line[160];
    int elapsed = 0;
    puts("end_ms,mode,powered,current_ma,voltage_mv,rpm,lock_ms,oc_ms,faults,first,temperature_c,torque_nm,load_nm");
    while (fgets(line, sizeof line, stdin)) {
        int run, reset, brake, mv, ma, rpm;
        char extra;
        if (sscanf(line,"%d %d %d %d %d %d %c",&run,&reset,&brake,&mv,&ma,&rpm,&extra)!=6 ||
            (run!=0 && run!=1) || (reset!=0 && reset!=1) || brake<0 || mv<0 || ma<0 || rpm<0)
            return 2;
        const bool on = request_power(&d, run!=0);
        const double ratio = omega / NOMINAL_RAD_S;
        const double load = LOAD + brake;
        const double torque = on ? 25.0 - (20.0 - DRAG * NOMINAL_RAD_S) * ratio : 0;
        if (!injected) {
            /* Approximate current at interval start and speed at interval end.
               Steady torque balances 5 Nm plus viscous drag at 1500 rpm. */
            ma = on ? (int)(8000 + 32000 * (1 - ratio) + 0.5) : 0;
            omega += (STEP_MS / 1000.0) * (torque - load - DRAG * omega) / INERTIA;
            if (omega < 0) omega = 0; /* Resisting load never drives in reverse. */
            rpm = (int)(1500 * omega / NOMINAL_RAD_S + 0.5);
        }
        supervise(&d, ma, mv, rpm, reset!=0);
        elapsed += STEP_MS;
        printf("%d,%d,%d,%d,%d,%d,%d,%d,%u,%u,%.6f,%.3f,%.3f\n",
               elapsed,d.mode,on,ma,mv,rpm,d.lock_ms,d.relay.high_ms,
               d.relay.faults,d.relay.first,AMBIENT_C+d.relay.rise_c,torque,load);
    }
    return ferror(stdin)?1:0;
}
