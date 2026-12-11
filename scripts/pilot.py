import datetime as dt
import json, subprocess, sys, time, traceback
from pathlib import Path
from zoneinfo import ZoneInfo
from importlib.metadata import version

today = dt.datetime.now(ZoneInfo("Asia/Shanghai")).date()
out = today + dt.timedelta(days=14)
back = out + dt.timedelta(days=8)
records = []
for origin in ("PVG", "HGH", "NKG"):
    for dest in ("IST", "SAW"):
        for engine in ("fli", "fast-flights"):
            row = dict(origin=origin, destination=dest, departure=str(out), return_date=str(back), engine=engine, checked_at=dt.datetime.now(dt.timezone.utc).isoformat(), classification="unverified_reference", status="error")
            try:
                row["version"] = version("flights" if engine=="fli" else "fast-flights")
                if engine == "fli":
                    cmd = ["fli","flights",origin,dest,str(out),"--return",str(back),"--top-n","3","--currency","CNY","--country","CN","--format","json"]
                else:
                    cmd = [sys.executable,"-c", """import sys
from fast_flights import FlightQuery, Passengers, create_query, get_flights
a,b,d,r=sys.argv[1:]
q=create_query(flights=[FlightQuery(date=d,from_airport=a,to_airport=b),FlightQuery(date=r,from_airport=b,to_airport=a)],seat="economy",trip="round-trip",passengers=Passengers(adults=1),currency="CNY")
print(repr(get_flights(q)))
""",origin,dest,str(out),str(back)]
                p = subprocess.run(cmd,capture_output=True,text=True,timeout=90)
                row.update(exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,status="response_received" if p.returncode==0 and p.stdout.strip() else "error")
            except Exception:
                row["error"]=traceback.format_exc()
            records.append(row)
            print(origin,dest,engine,row["status"],flush=True)
            time.sleep(3)
path=Path("data/pilot") / str(today)
path.mkdir(parents=True,exist_ok=True)
(path/"results.json").write_text(json.dumps({"date":str(today),"scope":"pilot only; no verified fares; raw responses require review","records":records},ensure_ascii=False,indent=2))
