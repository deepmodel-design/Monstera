"""Fictional one-account arithmetic stream, not a persisted Ledger or trading simulation."""
from dataclasses import replace
from decimal import Decimal as D
import json,resource,time,argparse
from monstera.central_risk import Intent,FIXTURE_VERSIONS
from monstera.contracts import Horizon
from monstera.reconciliation import Action,Fill
from monstera.fixture_accounting_book import AccountingBook

def run(n):
    opening=D(1_000_000);book=AccountingBook(opening);start=time.monotonic()
    h=Horizon.SWING;strategy="FIXTURE_A";version=1
    it=Intent("FIXTURE_BASE",strategy,version,h,"FIXTURE_X","FIXTURE_SEC","FIXTURE_GROUP",
        D(50000),"increase",D(40),D(2),"a"*64,FIXTURE_VERSIONS[(strategy,version,h)],"b"*64,140)
    for k in range(n):
        at=1000+3*k;i=replace(it,ref=f"FIXTURE_I_{k}",expires=at+3)
        a=Action(f"FIXTURE_B_{k}",i,2,D(10),at,"c"*64)
        f=Fill(f"FIXTURE_F_{k}",a.ref,i.symbol,strategy,version,h,"increase",2,D(10),D(".11"),at)
        p=D(11) if k%2 else D(9)
        j=replace(i,ref=f"FIXTURE_R_{k}",direction="reduce",lot_id=f.ref,value=D(22),risk=D(0))
        b=Action(f"FIXTURE_S_{k}",j,2,p,at+1,"d"*64)
        g=Fill(f"FIXTURE_G_{k}",b.ref,i.symbol,strategy,version,h,"reduce",2,p,D(".07"),at+1)
        book.add(f,a);book.add(g,b)
    s=book.snapshot();expected=opening-D(".18")*n+(D(-2) if n%2 else D(0))
    assert book.count==2*n and s["cash"]==s["nav"]==expected and s["realized"]==expected-opening
    assert s["fees"]==D(".18")*n and s["unrealized"]==0 and not s["holdings"] and not book.lots
    return {"scope":"one-account typed incremental arithmetic; no persistence, no actual source authorization, no strategy performance",
      "completed_dummy_round_trips":n,"typed_legs":book.count,"opening":str(opening),"ending":str(s["nav"]),
      "fees":str(s["fees"]),"realized":str(s["realized"]),"elapsed_s":round(time.monotonic()-start,3),
      "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"independent_arithmetic_check":"PASS"}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--round-trips",type=int,default=1000000);a=p.parse_args()
    print(json.dumps(run(a.round_trips),indent=2))
