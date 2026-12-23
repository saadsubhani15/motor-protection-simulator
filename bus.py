"""Local Modbus RTU client. The one-byte simulator envelope is outside each frame."""
from pathlib import Path
import os
import shutil
import struct
import subprocess

ROOT = Path(__file__).resolve().parent
EXE = ROOT / ("simulator.exe" if os.name == "nt" else "simulator")


def build_simulator():
    compiler = shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        raise SystemExit("Install GCC or Clang and add it to PATH.")
    subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-pedantic", "-O2",
                    "simulator.c", "phases.c", "rotor.c", "protection.c", "thermal.c",
                    "-lm", "-o", str(EXE)], cwd=ROOT, check=True)


def crc(data):
    value = 0xffff
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0xa001 if value & 1 else 0)
    return value


def frame(fn, address, value, unit=1):
    body = struct.pack(">BBHH", unit, fn, address, value)
    return body + struct.pack("<H", crc(body))


class Bus:
    def __init__(self):
        self.child = subprocess.Popen([str(EXE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.count = 0
        self.read_pair = self.write_pair = None

    def close(self):
        self.child.stdin.close()
        self.child.wait(timeout=3)
        self.child.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def exchange(self, data, ticks=0):
        if not 1 <= len(data) <= 255 or not 0 <= ticks <= 60000:
            raise ValueError("Invalid simulator envelope")
        self.child.stdin.write(bytes(ticks)+bytes([len(data)])+data)
        self.child.stdin.flush()
        size = self.child.stdout.read(1)
        if not size:
            raise RuntimeError("C simulator exited unexpectedly")
        reply = self.child.stdout.read(size[0])
        if len(reply) != size[0] or (reply and crc(reply)):
            raise RuntimeError("Invalid reply length or CRC")
        self.count += 1
        return reply

    def poll(self, ticks=1):
        req = frame(3,0,21)
        res = self.exchange(req,ticks)
        if len(res)!=47 or res[:3]!=bytes([1,3,42]):
            raise RuntimeError("Unexpected holding register response")
        self.read_pair = (req.hex(" "),res.hex(" "))
        return list(struct.unpack(">21H", res[3:-2]))

    def write(self, address, value):
        req = frame(6,address,value)
        res = self.exchange(req)
        self.write_pair = (req.hex(" "),res.hex(" "))
        if res != req:
            raise ValueError("Command refused. Stop and clear the latched fault before restarting.")
