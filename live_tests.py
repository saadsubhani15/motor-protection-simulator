"""Deterministic frame, scenario, event and localhost interface checks."""
import csv
import http.client
import json
from pathlib import Path
import tempfile
import threading

from bus import build_simulator,Bus,crc,frame
from live import Session,server_for


def live_tests():
    build_simulator()
    passed=[]
    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        passed.append(name)
        print("PASS",name)

    with Bus() as b:
        check("CRC reference", crc(b"123456789")==0x4b37)
        check("FC03 known request",frame(3,0,10)==bytes.fromhex("01 03 00 00 00 0a c5 cd"))
        check("FC06 known request",frame(6,1,3,17)==bytes.fromhex("11 06 00 01 00 03 9a 9b"))
        check("Initial read",b.poll(0)[7:11]==[4000,4000,4000,2500])
        check("Read last address",b.exchange(frame(3,20,1))[:5]==bytes([1,3,2,0,0]))
        check("Wrong unit silent",b.exchange(frame(3,0,1,2))==b"")
        corrupt=bytearray(frame(6,19,1))
        corrupt[5]^=2
        check("Bad CRC ignored",b.exchange(corrupt)==b"" and b.poll()[19]==0)
        check("Truncated request silent",b.exchange(frame(3,0,1)[:7])==b"")
        for label,fn,addr,count,code in [
            ("Unsupported function",4,0,1,1),("Read crosses range",3,20,2,2),
            ("Zero count",3,0,0,3),("Excess count",3,0,126,3),
            ("Read-only status",6,1,1,2),("Bad input id",6,20,9,3),
            ("Bad command",6,19,3,3)]:
            check(label,b.exchange(frame(fn,addr,count))[:3]==bytes([1,fn|128,code]))
        check("Write echo",b.exchange(frame(6,19,1))==frame(6,19,1))
        check("Supervisor reaches run",b.poll(150)[0]==2)
        check("Refuse reset during run",b.exchange(frame(6,19,2))[2]==3)
        b.write(19,0)
        check("Stop removes current",b.poll()[4:7]==[0]*3)
        check("32-bit tick rollover",b.poll(60000)[16]==0 and b.poll(6000)[16]==1)

    for value,code,delay in [(1,16,7),(2,256,8),(3,2,20),(4,512,12),
                             (5,64,15),(6,128,18),(7,1,10),(8,4,8016)]:
        with Bus() as b:
            b.write(19,1)
            b.poll(150)
            b.write(20,value)
            prev=b.poll(delay-1)
            trip=b.poll()
            check(f"Input {value} cause and timing",
                  prev[1]==0 and trip[1]==trip[2]==code and b.poll()[4:7]==[0,0,0])
            if value==8:
                b.write(20,0)
                b.write(19,2)
                check("Hot reset rejected",b.poll()[1]==4)
                b.poll(3200)
                b.write(19,2)
                cool=b.poll()
                check("Cool reset preserves heat",cool[1]==0 and 2500<cool[10]<=7000)
    with Bus() as b:
        b.write(20,1)
        b.write(19,1)
        check("Shaft blocked before start",b.poll(24)[1]==0 and b.poll()[2]==8)
        check("Latch inhibits start",b.exchange(frame(6,19,1))[2]==3)

    with tempfile.TemporaryDirectory() as d, Bus() as b:
        session=Session(b,Path(d))
        session.action("drive",1)
        for _ in range(149):
            session.tick()
        session.action("inject",1)
        for _ in range(20):
            session.tick()
        check("Trip snapshot",session.trip[-1][:3]==[1570,0,40000] and session.r[4]==0)
        check("Time to trip in journal",session.events[0][-1]==70)
        session.action("inject",0)
        session.action("drive",2)
        check("Clear keeps capture",session.r[0]==0 and session.trip[-1][-1]==16)
        with session.log.open(newline="",encoding="utf-8") as f:
            journal=list(csv.DictReader(f))
        check("Persistent event record",any(r["event"]=="Trip: Jam" and r["delay_ms"]=="70" for r in journal))

        with server_for(session) as server:
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True)
            thread.start()
            def request(path,params=None):
                con=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=4)
                try:
                    if params is None:
                        con.request("GET",path)
                    else:
                        con.request("POST",path,json.dumps(params),{"Content-Type":"application/json"})
                    res=con.getresponse()
                    return res.status,res.read()
                finally:
                    con.close()
            try:
                check("Dashboard served",b"Live motor bench" in request("/")[1])
                check("Control through localhost",request("/control",{"key":"drive","value":1})[0]==200)
                check("State through localhost",json.loads(request("/state")[1])["mode"]=="Starting")
                check("Event CSV download",b"Trip: Jam" in request("/events.csv")[1])
                check("Unknown control rejected",request("/control",{"key":"speed","value":0})[0]==400)
                check("Clock selection",request("/control",{"key":"speed","value":10})[0]==200 and session.speed==10)
                check("Replay assets",all(request("/"+f)[0]==200 for f in
                      ("demo.html","rotor.html","thermal.html","electrical.html","dashboard.css","dashboard.js")))
            finally:
                server.shutdown()
                thread.join()
    return len(passed)


if __name__=="__main__":
    print(f"{live_tests()} live checks passed")
