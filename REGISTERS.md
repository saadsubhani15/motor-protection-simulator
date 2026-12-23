# Virtual Modbus RTU interface

Unit 1 accepts function 03 (read contiguous holding registers) and 06 (write one register). Addresses below are zero-based. Each register is an unsigned 16-bit word, most significant byte first. CRC-16/MODBUS is appended low byte first. A well-formed FC06 response echoes its request. Command acceptance is separate from the next controller tick and any successful reset.

| Offset | Access | Value |
| ---: | --- | --- |
| 0 | Read | Drive mode, 0 off, 1 starting, 2 running, 3 tripped |
| 1 | Read | Latched fault mask |
| 2 | Read | First-trip fault mask, simultaneous causes combined |
| 3 | Read | Shaft speed in rpm |
| 4 to 6 | Read | A, B, C current in mA |
| 7 to 9 | Read | AB, BC, CA voltage in tenths of a volt |
| 10 | Read | Winding estimate in hundredths of a degree Celsius |
| 11 to 12 | Read | Voltage and current imbalance in hundredths of a percent |
| 13 | Read | Stall timer in ms |
| 14 | Read | Missing phase mask, A=1, B=2, C=4 |
| 15 | Read | Power applied during the last interval, 0 or 1 |
| 16 to 17 | Read | 32-bit count of 10 ms ticks, high word then low word |
| 18 | Read | Overcurrent timer in ms |
| 19 | Read/write | 0 stop, 1 start, 2 momentary reset. Readback is the current run request. |
| 20 | Read/write | 0 normal, 1 shaft jam, 2 phase A loss, 3 undervoltage, 4 overvoltage, 5 voltage imbalance, 6 current imbalance, 7 overcurrent, 8 thermal load |

Fault bits are 1 OC, 2 UV, 4 thermal, 8 blocked start, 16 jam, 32 start timeout, 64 voltage imbalance, 128 current imbalance, 256 phase loss and 512 overvoltage.

The poll for all 21 registers is 01 03 00 00 00 15 84 05. The reply starts with 01 03 2A and contains 42 data bytes plus CRC. Unsupported functions in eight-byte requests return exception 01, invalid addresses return 02 and illegal values return 03. Requests with the wrong unit, length or CRC receive no RTU response. Broadcast is unsupported.

This is a protocol subset over private subprocess pipes. A one-byte envelope gives frame length. A zero request length advances the simulation clock, and a zero reply length represents silence. These envelope bytes are outside Modbus and omitted from the dashboard. No physical serial port, RS-485 bus arbitration, interframe timing, retry policy or industrial certification is implemented.

References include the [Modbus application protocol](https://www.modbus.org/docs/Modbus_Application_Protocol_V1_1b3.pdf) and [Modbus serial line guide](https://www.modbus.org/docs/Modbus_over_serial_line_V1.pdf).
