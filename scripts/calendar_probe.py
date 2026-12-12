import datetime as dt,json,sys,time
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0,sys.argv[1])
from rpc_transport import fetch_calendar,parse_calendar_response
now=dt.datetime.now(ZoneInfo("Asia/Shanghai"))
start=now.date()+dt.timedelta(days=1)
end=start+dt.timedelta(days=29)
rows=[]
halt=False
for a,b in [("PVG","IST"),("HGH","IST"),("NKG","IST"),("PVG","SAW"),("HGH","SAW"),("NKG","SAW")]:
    row=dict(origin=a,destination=b,from_date=str(start),to_date=str(end),currency="CNY",trip_type="one_way",checked_at=dt.datetime.now(dt.timezone.utc).isoformat())
    if halt: row["status"]="skipped_restricted"
    else:
        try:
            raw=fetch_calendar(a,b,str(start),str(end),currency="CNY",mode="any")
            row["raw"]=raw
            prices=parse_calendar_response(raw)
            row["prices"]=prices
            row["status"]="nonempty" if any(p is not None for _,p in prices) else "empty_unconfirmed"
        except Exception as e:
            row["error"]=str(e)
            msg=str(e).lower()
            halt=any(x in msg for x in ("403","429","rejection","captcha","forbidden","access denied","verifying"))
            row["status"]="restricted_or_suspected" if halt else "source_error"
        print(a,b,row["status"],row.get("error",""),flush=True)
        if not halt: time.sleep(30)
    rows.append(row)
path=Path("data/calendar_probe")/str(now.date())/now.strftime("%H%M%S")
path.mkdir(parents=True,exist_ok=True)
(path/"results.json").write_text(json.dumps({"scope":"one-way date screening only, not verified round-trip prices","records":rows},ensure_ascii=False,indent=2))
