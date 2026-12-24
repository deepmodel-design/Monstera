"""A deliberately synthetic multi-exchange point-in-time fixture."""
from datetime import datetime,date,timedelta,time
from decimal import Decimal as D
from .universe import *
from .feed import *
from .access import Rights,Use

def fixture_universe():
    at=datetime(2026,12,24,9,30,tzinfo=IST)
    rights={"fixture":Rights("fixture","synthetic",frozenset({Use.RESEARCH,Use.PAPER}),True)}
    def ev(t,tag="master",available=None):
        return Evidence("Synthetic "+tag,"fixture:"+tag,t,available or t,available or t,digest([tag,t]),"fixture",True)
    records=[];masters=[];restrictions=[];sessions=[];bars=[]
    start=datetime(2026,6,24,0,tzinfo=IST)
    for ex in ("NSE","BSE"):
        for j in range((at.date()-start.date()).days+1):
            day=start.date()+timedelta(days=j); t=datetime.combine(day,time(0),IST)
            o=datetime.combine(day,time(9,15),IST);c=datetime.combine(day,time(15,30),IST)
            closed=day.weekday()>=5
            sessions.append(Session(ex,day,None if closed else o,None if closed else c,ev(start,"calendar")))
            if not closed and c<at:
                for isin,turnover in (("INE000A01001","70000000" if ex=="NSE" else "60000000"),("INE000A01002","100000"),("INE000A01003","80000000")):
                    bars.append(DailyLiquidity(isin,ex,day,D(turnover),500,ev(c,"completed-liquidity")))
        for i,(isin,symbol,main,listed) in enumerate((("INE000A01001","ALPHA",True,True),("INE000A01002","THIN",True,True),("INE000A01003","BLOCKED",True,True),("INE000A01004","SME",False,True),("INE000A01005","DELIST",True,True))):
            tok=(100 if ex=="NSE" else 200)+i
            records.append(SecurityRecord(isin,ex,symbol,"Synthetic sector","EQ" if ex=="NSE" else "A",tok,start,ev(start),listed,main,True))
        # Historical symbol rename and delisting are kept, not purged.
        r=next(x for x in records if x.exchange==ex and x.symbol=="ALPHA")
        changed=datetime(2026,12,10,0,tzinfo=IST)
        from dataclasses import replace
        records.append(replace(r,symbol="ALPHA_NEW",effective_at=changed,evidence=ev(changed,"rename")))
        r=next(x for x in records if x.exchange==ex and x.symbol=="DELIST")
        end=datetime(2026,12,15,0,tzinfo=IST)
        records.append(replace(r,listed=False,token=None,effective_at=end,evidence=ev(end,"delist")))
        today=at.replace(hour=8,minute=0)
        masters.append(MasterSnapshot(ex,at.date(),today,ev(today),True,frozenset({"INE000A01001","INE000A01002","INE000A01003","INE000A01004"})))
        restrictions.append(RestrictionSnapshot(ex,at.date(),today,ev(today,"surveillance"),True,(("INE000A01003",frozenset({"ASM"})),) if ex=="NSE" else ()))
    return Universe(tuple(records),tuple(masters),tuple(restrictions),Calendar(tuple(sessions)),rights),at,tuple(bars)

def run():
    u,at,bars=fixture_universe()
    result=screen(u,("NSE","BSE"),at,bars)
    plan=plan_subscriptions(result["eligible"])
    r=result["eligible"][0]
    url=quote_url(r.instrument.exchange,r.instrument.symbol)
    raw={"status":"success","data":{r.instrument.exchange+":"+r.instrument.symbol:{"instrument_token":r.token,"timestamp":"2026-12-24 09:30:00","last_trade_time":"2026-12-24 09:29:59","last_price":100,"depth":{"buy":[{"price":99.95,"quantity":100}],"sell":[{"price":100.05,"quantity":100}]}}}}
    transport=FixtureTransport(u.rights["fixture"],{url:raw})
    quote=parse_quote(transport.get(url),u,r.instrument.exchange,r.instrument.symbol,at,at,"fixture")
    return {"notice":"SYNTHETIC ONLY. No network, actual stock, signal or order.", "universe":result,"plan":plan,"quote":quote,
            "retained_historical_delisting":u.historical("NSE","INE000A01005",datetime(2026,12,1,tzinfo=IST))}
