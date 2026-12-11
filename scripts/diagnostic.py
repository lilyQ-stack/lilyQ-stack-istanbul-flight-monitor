import datetime as dt
import json, subprocess, time, sys
from pathlib import Path
from zoneinfo import ZoneInfo

now = dt.datetime.now(ZoneInfo("Asia/Shanghai"))
today = now.date()
# One variable at a time, bounded sample; no fallback on access restriction.
cases = [
 ("HGH","IST",14,8,"CN","CNY"),
 ("HGH","IST",14,None,"CN","CNY"),
 ("HGH","IST",7,8,"CN","CNY"),
 ("NKG","IST",14,8,"CN","CNY"),
 ("NKG","IST",14,None,"CN","CNY"),
 ("PVG","IST",14,8,"CN","CNY"),
 ("PVG","SAW",14,8,"CN","CNY"),
 ("HGH","IST",14,8,"US","CNY"),
]
lcc = {"AK","D7","FD","XJ","TR","9C","PC","VF","FZ","G9","6E","QZ","Z2","I5","U2","FR","W6","W9","VJ","5J","JQ","3K","SL","XY","F3","J9","H9"}
records, candidates = [], []
halt = False
def classify(p):
    raw = (p.stdout+" "+p.stderr).lower()
    if any(s in raw for s in ('bot check','verifying...', 'captcha','consent/blocked','access denied','searchrejectederror','http 429','http 403')):
        return "access_restricted_or_suspected", None
    try:
        data=json.loads(p.stdout)
    except (ValueError, TypeError):
        return "parse_error", None
    if not isinstance(data,dict) or p.returncode or data.get("success") is not True:
        return "source_error", data
    flights=data.get("flights")
    if not isinstance(flights,list) or data.get("count") != len(flights):
        return "schema_error", data
    return ("nonempty" if flights else "empty_unconfirmed"), data

for a,b,offset,stay,country,currency in cases:
    d=today+dt.timedelta(days=offset)
    r=d+dt.timedelta(days=stay) if stay else None
    row=dict(origin=a,destination=b,departure=str(d),return_date=str(r) if r else None,country=country,currency=currency,engine="fli",version="0.11.1",checked_at=dt.datetime.now(dt.timezone.utc).isoformat())
    if halt:
        row["status"]="skipped_source_restricted"
        records.append(row)
        continue
    cmd=["fli","flights",a,b,str(d),"--currency",currency,"--country",country,"--format","json"]
    if r: cmd+=["--return",str(r),"--top-n","3"]
    try:
        p=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
        status,data=classify(p)
        row.update(status=status,stdout=p.stdout,stderr=p.stderr,exit_code=p.returncode)
        if status=="access_restricted_or_suspected": halt=True
        if status=="nonempty" and r:
            for f in data["flights"]:
                try:
                    legs=f["outbound"]["legs"]+f["return"]["legs"]
                    if not f["outbound"]["legs"] or not f["return"]["legs"]: continue
                    if (legs[0]["departure_airport"]["code"],f["outbound"]["legs"][-1]["arrival_airport"]["code"],f["return"]["legs"][0]["departure_airport"]["code"],legs[-1]["arrival_airport"]["code"]) != (a,b,b,a): continue
                    codes=[l["airline"]["code"] for l in legs]
                    if any(c in lcc for c in codes): continue
                    if not isinstance(f["price"],(int,float)) or f["price"]<=0 or f["currency"]!=currency: continue
                    candidates.append(dict(query=row["departure"]+"/"+row["return_date"],origin=a,destination=b,marketing_codes=codes,price=f["price"],currency=currency,classification="reference_only_operating_carriers_and_fees_unverified",flight=f))
                except (KeyError,TypeError,IndexError): continue
    except subprocess.TimeoutExpired:
        row["status"]="timeout"
    except Exception as e:
        row.update(status="collector_error",error=repr(e))
    records.append(row)
    print(a,b,stay,row["status"],flush=True)
    if not halt: time.sleep(30)
path=Path("data/diagnostic")/str(today)/now.strftime("%H%M%S")
path.mkdir(parents=True,exist_ok=True)
(path/"raw.json").write_text(json.dumps(records,ensure_ascii=False,indent=2))
(path/"summary.json").write_text(json.dumps({"scope":"diagnostic only; no verified fares","counts":{s:sum(x["status"]==s for x in records) for s in sorted({x["status"] for x in records})},"candidates":candidates},ensure_ascii=False,indent=2))
