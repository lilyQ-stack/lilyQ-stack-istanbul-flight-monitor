import sys, json, time, datetime as dt, subprocess
from pathlib import Path
from zoneinfo import ZoneInfo

# Instrument installed library without changing its request or parsing logic.
if len(sys.argv)>1 and sys.argv[1]=="child":
    from fli.search.flights import SearchFlights, _RowCountTracker
    import runpy
    original=SearchFlights._fetch_flights
    record=_RowCountTracker.record
    def traced(self, filters, **kw):
        stage="outbound" if kw.get("capture_session") else "return_expansion"
        print("STAGE_BEGIN",stage,file=sys.stderr,flush=True)
        try:
            result=original(self,filters,**kw)
            print("STAGE_END",stage,len(result or []),file=sys.stderr,flush=True)
            return result
        except Exception as e:
            print("STAGE_ERROR",stage,type(e).__name__,str(e),file=sys.stderr,flush=True)
            raise
    def tracked(self,n):
        print("DECODED_BEFORE_FILTER",n,file=sys.stderr,flush=True)
        return record(self,n)
    SearchFlights._fetch_flights=traced
    _RowCountTracker.record=tracked
    import shutil
    sys.argv=[shutil.which("fli")]+sys.argv[2:]
    runpy.run_path(sys.argv[0],run_name="__main__")
    sys.exit()
now=dt.datetime.now(ZoneInfo("Asia/Shanghai"))
d="2026-12-25"
r="2027-01-02"
cases=[("IST","HGH",r,None,1),("IST","NKG",r,None,1),("HGH","IST",d,r,1),("NKG","IST",d,r,1),("PVG","IST",d,r,1)]
rows=[]
halt=False
for a,b,date,ret,n in cases:
    row=dict(origin=a,destination=b,departure=date,return_date=ret,top_n=n,checked_at=dt.datetime.now(dt.timezone.utc).isoformat())
    if halt:
        row["status"]="skipped_restricted"
    else:
        cmd=[sys.executable,__file__,"child","flights",a,b,date,"--currency","CNY","--country","CN","--format","json"]
        if ret: cmd+=["--return",ret,"--top-n",str(n)]
        try:
            p=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
            row.update(stdout=p.stdout,stderr=p.stderr,exit_code=p.returncode)
            raw=(p.stdout+p.stderr).lower()
            if any(x in raw for x in ("bot check","verifying...","captcha","consent/blocked","access denied","http 429","http 403","searchrejectederror")):
                halt=True
                row["status"]="restricted_or_suspected"
            else:
                data=json.loads(p.stdout)
                row["status"]="source_error" if p.returncode or not data.get("success") else ("nonempty" if data.get("flights") else "empty_unconfirmed")
                row["count"]=data.get("count")
        except Exception as e:
            row.update(status="diagnostic_error",error=repr(e))
        print(a,b,row["status"],row.get("stderr","")[:3000],flush=True)
        if not halt: time.sleep(30)
    rows.append(row)
# Offline audit of round two; no additional network request.
prior=json.loads(Path("data/diagnostic/2026-12-11/154620/raw.json").read_text())
audit=[]
lcc={"AK","D7","FD","XJ","TR","9C","PC","VF","FZ","G9","6E","QZ","Z2","I5","U2","FR","W6","W9","VJ","5J","JQ","3K","SL","XY","F3","J9","H9"}
for x in prior:
    if not x.get("return_date") or x["status"]!="nonempty": continue
    for i,f in enumerate(json.loads(x["stdout"])["flights"]):
        legs=f["outbound"]["legs"]+f["return"]["legs"]
        codes=[l["airline"]["code"] for l in legs]
        excluded=sorted(set(codes)&lcc)
        audit.append(dict(origin=x["origin"],destination=x["destination"],index=i,price=f["price"],codes=codes,excluded_codes=excluded,status="excluded_known_marketing_lcc" if excluded else "reference_only"))
path=Path("data/stage_probe")/str(now.date())/now.strftime("%H%M%S")
path.mkdir(parents=True,exist_ok=True)
(path/"results.json").write_text(json.dumps(dict(records=rows,offline_audit=audit,scope="diagnostic only; no verified fares"),ensure_ascii=False,indent=2))
