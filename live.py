"""Local live dashboard. python live.py builds a fresh C process and opens a browser."""
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import csv
import json
import threading
import time
import webbrowser

from bus import Bus, ROOT, build_simulator

SCENARIOS = ["Normal", "Shaft jam", "Phase A loss", "Undervoltage", "Overvoltage",
             "Voltage imbalance", "Current imbalance", "Overcurrent", "Thermal load"]
FAULTS = ["Overcurrent","Undervoltage","Thermal","Blocked start","Jam","Start timeout",
          "Voltage imbalance","Current imbalance","Phase loss","Overvoltage"]
MODES = ["Off", "Starting", "Running", "Tripped"]
FILES = {"demo.html","rotor.html","thermal.html","electrical.html","phases.csv",
         "rotor.csv","thermal.csv","electrical.csv","dashboard.js","dashboard.css"}


def causes(bits):
    return " + ".join(name for i,name in enumerate(FAULTS) if bits & (1 << i)) or "None"


class Session:
    def __init__(self, bus, folder):
        self.bus = bus
        self.lock = threading.Lock()
        self.speed = 1
        self.rows = deque(maxlen=600)
        self.events = deque(maxlen=100)
        self.trip = []
        self.error = ""
        self.r = bus.poll(0)
        self.last_input = 0
        self.injection_ms = None
        folder.mkdir(exist_ok=True)
        self.log = folder / datetime.now(timezone.utc).strftime("events_%Y%m%dT%H%M%S_%fZ.csv")
        with self.log.open("x",newline="",encoding="utf-8") as f:
            csv.writer(f).writerow(["utc","sim_ms","event","mode","injection","latched","first",
                                    "rpm","ia_ma","ib_ma","ic_ma","vab_v","vbc_v","vca_v","temp_c","delay_ms"])
        self.record("Session started")

    @property
    def ms(self):
        return ((self.r[16]<<16)+self.r[17])*10

    def record(self, event, delay=None):
        r=self.r
        row=[datetime.now(timezone.utc).isoformat(timespec="milliseconds"), self.ms, event,
             MODES[r[0]],SCENARIOS[self.last_input],causes(r[1]),causes(r[2]),r[3],*r[4:7],
             *(x/10 for x in r[7:10]),r[10]/100,delay]
        self.events.appendleft(row)
        with self.log.open("a",newline="",encoding="utf-8") as f:
            csv.writer(f).writerow(row)

    def tick(self):
        before=self.r
        self.r=r=self.bus.poll()
        self.rows.append([self.ms,r[3],*r[4:7],r[10],r[1]])
        if r[1] != before[1]:
            if not r[1]:
                self.record("Reset accepted")
            elif not before[1]:
                self.trip=list(self.rows)
                delay=None if self.injection_ms is None else self.ms-self.injection_ms
                self.record("Trip: "+causes(r[1]),delay)
            else:
                self.record("Added: "+causes(r[1] & ~before[1]))
        elif r[0]!=before[0]:
            self.record(MODES[r[0]])

    def action(self, key, value):
        if type(value) is not int:
            raise ValueError("Expected an integer")
        if key=="speed" and value in (1,10):
            self.speed=value
            self.record(f"Clock set to {value}x")
            return
        if key=="inject" and 0<=value<len(SCENARIOS):
            self.bus.write(20,value)
            self.last_input=value
            self.injection_ms=self.ms if value else None
            self.record("Applied: "+SCENARIOS[value] if value else "Injection removed")
            self.tick()
            return
        if key!="drive" or value not in (0,1,2):
            raise ValueError("Unknown control")
        if value==2 and self.last_input:
            raise ValueError("Remove the injection before resetting.")
        if value==2 and not self.r[1]:
            raise ValueError("No latched fault to reset.")
        if value==1 and self.r[1]:
            raise ValueError("Reset the latch before starting.")
        if value==1 and self.r[19]:
            raise ValueError("Drive is already on.")
        if value==1 and self.last_input:
            self.injection_ms=self.ms
        self.bus.write(19,value)
        self.record(["Stop requested","Start requested","Reset requested"][value])
        self.tick()
        if value==2:
            if self.r[1]:
                self.record("Reset refused")
                raise ValueError("Reset refused. For a thermal trip, wait until the winding cools to 70 °C.")
            self.tick()  # release the reset pulse

    def state(self):
        return dict(r=self.r,ms=self.ms,speed=self.speed,rows=list(self.rows),events=list(self.events),
                    trip=self.trip,read=self.bus.read_pair,write=self.bus.write_pair,
                    count=self.bus.count,mode=MODES[self.r[0]],first=causes(self.r[2]),
                    faults=causes(self.r[1]),scenario=SCENARIOS[self.last_input],error=self.error)

    def loop(self,stop):
        target=time.monotonic()
        try:
            while not stop.is_set():
                with self.lock:
                    for _ in range(self.speed):
                        self.tick()
                target+=.01
                now=time.monotonic()
                if target < now-.1:
                    target=now
                stop.wait(max(0,target-now))
        except Exception as exc:
            self.error=str(exc)
            print("Simulation stopped:",exc,flush=True)


def server_for(session, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def send(self,body,mime="application/json",code=200):
            if not isinstance(body,bytes):
                body=json.dumps(body,separators=(",",":")).encode()
            self.send_response(code)
            self.send_header("Content-Type",mime+"; charset=utf-8")
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def allowed(self):
            host="127.0.0.1:"+str(self.server.server_port)
            return self.headers.get("Host")==host and self.headers.get("Origin","http://"+host)=="http://"+host

        def do_GET(self):
            if not self.allowed():
                return self.send({},code=403)
            if self.path=="/state":
                with session.lock:
                    body=session.state()
                return self.send(body)
            if self.path=="/events.csv":
                with session.lock:
                    body=session.log.read_bytes()
                return self.send(body,"text/csv")
            name=self.path[1:]
            if self.path=="/" or name in FILES:
                file=ROOT/(name or "dashboard.html")
                mime={".html":"text/html",".js":"text/javascript",".csv":"text/csv",".css":"text/css"}
                return self.send(file.read_bytes(),mime[file.suffix])
            self.send({},code=404)

        def do_POST(self):
            if self.path!="/control" or not self.allowed() or self.headers.get_content_type()!="application/json":
                return self.send({},code=403)
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 1<=n<=200:
                    raise ValueError("Invalid message")
                req=json.loads(self.rfile.read(n))
                with session.lock:
                    session.action(req["key"],req["value"])
                self.send({"ok":True})
            except (KeyError,TypeError,ValueError) as exc:
                self.send({"error":str(exc)},code=400)
    return ThreadingHTTPServer(("127.0.0.1",port), Handler)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--no-browser",action="store_true")
    args=ap.parse_args()
    build_simulator()
    serve(args.no_browser)


def serve(no_browser=False):
    with Bus() as bus:
        session=Session(bus,ROOT/"logs")
        stop=threading.Event()
        with server_for(session) as server:
            url=f"http://127.0.0.1:{server.server_port}/"
            thread=threading.Thread(target=session.loop,args=(stop,),daemon=True)
            thread.start()
            print("Local simulator:",url,"\nEvent log:",session.log,"\nPress Ctrl+C to exit.",flush=True)
            try:
                if not no_browser:
                    webbrowser.open(url)
                server.serve_forever(poll_interval=.1)
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()
                thread.join()


if __name__=="__main__":
    main()
