/* One local simulated motor. The pipe carries frame envelopes, not serial timing. */
#include "phases.h"
#include "thermal.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

enum { UNIT = 1, NREG = 21, COMMAND = 19, INJECT = 20 };
enum { NORMAL, JAM_LOAD, OPEN_A, SAG, SURGE, V_SKEW, I_SKEW, EXCESS, WARM };
static PhaseRelay motor;
static uint16_t reg[NREG];
static double omega;
static bool run, reset;
static uint32_t ticks;

static void advance(void)
{
    Drive *d = &motor.drive;
    const bool on = request_power(d, run);
    const int fault = reg[INJECT];
    /* Same mechanical model as the standalone plant replay. */
    const double nominal = 1500.0 * 6.283185307179586 / 60.0;
    const double ratio = omega / nominal;
    const double torque = on ? 25.0 - (20.0 - .02 * nominal) * ratio : 0;
    const double load = fault == JAM_LOAD ? 255.0 : 5.0;
    omega += (STEP_MS / 1000.0) * (torque - load - .02 * omega) / .025;
    if (omega < 0) omega = 0;
    const int rpm = (int)(1500 * omega / nominal + .5);
    int v[3] = {400000,400000,400000};
    int ma = on ? (int)(8000 + 32000*(1-ratio) + .5) : 0;
    int i[3] = {ma,ma,ma};
    if (fault == SAG || fault == SURGE)
        v[0] = v[1] = v[2] = fault == SAG ? 350000 : 450000;
    if (fault == V_SKEW) { v[0] = 380000; v[2] = 420000; }
    if (on) {
        if (fault == OPEN_A) i[0] = 0;
        if (fault == I_SKEW) { i[0] = ma * 5/4; i[2] = ma * 3/4; }
        if (fault == EXCESS && ma < 14000) i[0] = i[1] = i[2] = 14000;
        if (fault == WARM && ma < 10000) i[0] = i[1] = i[2] = 10000;
    }
    phase_step(&motor,v,i,rpm,reset);
    reset = false;
    if (d->relay.faults) run = false;
    ++ticks;
    reg[0] = d->mode;
    reg[1] = d->relay.faults;
    reg[2] = d->relay.first;
    reg[3] = rpm;
    for (int k=0;k<3;k++) {
        reg[4+k] = i[k];       /* mA */
        reg[7+k] = v[k]/100;   /* 0.1 V */
    }
    reg[10] = (uint16_t)((AMBIENT_C+d->relay.rise_c)*100+.5);
    reg[11] = (uint16_t)(motor.v_percent*100+.5);
    reg[12] = (uint16_t)(motor.i_percent*100+.5);
    reg[13] = d->lock_ms;
    reg[14] = motor.loss_mask;
    reg[15] = on;
    reg[16] = ticks >> 16;
    reg[17] = ticks & 0xffff;
    reg[18] = d->relay.high_ms;
    reg[COMMAND] = run;
}

static uint16_t crc16(const unsigned char *p, size_t n)
{
    uint16_t crc = 0xffff;
    for (size_t j=0; j<n; ++j) {
        crc ^= p[j];
        for (int bit=0; bit<8; ++bit)
            crc = (crc & 1) ? ((crc >> 1) ^ 0xa001) : (crc >> 1);
    }
    return crc;
}

static size_t seal(unsigned char *out, size_t n)
{
    uint16_t crc=crc16(out,n);
    out[n]=(unsigned char)crc;
    out[n+1]=(unsigned char)(crc>>8);
    return n+2;
}

static size_t exception(unsigned char *out, int code)
{
    out[1] |= 0x80;
    out[2]=(unsigned char)code;
    return seal(out,3);
}

static size_t reply(const unsigned char *in, size_t n, unsigned char *out)
{
    if (n != 8 || in[0] != UNIT || crc16(in,n) != 0) return 0;
    out[0]=UNIT;
    out[1]=in[1];
    const unsigned addr = 256u*in[2] + in[3];
    const unsigned value = 256u*in[4] + in[5];
    if (in[1] == 3) {
        if (value == 0 || value > 125) return exception(out,3);
        if (addr+value > NREG) return exception(out,2);
        out[2]=(unsigned char)(2*value);
        for (unsigned k=0;k<value;k++) {
            out[3+2*k]=(unsigned char)(reg[addr+k]>>8);
            out[4+2*k]=(unsigned char)reg[addr+k];
        }
        return seal(out,3+2*value);
    }
    if (in[1] != 6) return exception(out,1);
    if (addr == COMMAND) {
        if (value > 2) return exception(out,3);
        if (value == 1 && motor.drive.relay.faults) return exception(out,3);
        if (value == 2 && run) return exception(out,3);
        run = value == 1;
        reset = value == 2;
        reg[COMMAND] = run;
    } else if (addr == INJECT) {
        if (value > WARM) return exception(out,3);
        reg[INJECT] = (uint16_t)value;
    } else return exception(out,2);
    memcpy(out,in,8);
    return 8;
}

int main(void)
{
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    reg[7]=reg[8]=reg[9]=4000;
    reg[10]=(uint16_t)(AMBIENT_C*100);
    unsigned char req[256],res[256];
    int n;
    /* 0 advances the private simulator clock. Otherwise read n RTU bytes. */
    while ((n=getchar()) != EOF) {
        if (n == 0) { advance(); continue; }
        if (fread(req,1,(size_t)n,stdin) != (size_t)n) return 2;
        size_t len = reply(req,(size_t)n,res);
        if (putchar((int)len)==EOF || fwrite(res,1,len,stdout)!=len || fflush(stdout)==EOF)
            return 3;
    }
    return ferror(stdin)?1:0;
}
