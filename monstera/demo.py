"""Synthetic demonstration: equal capital, isolated histories, no actual signals."""
from datetime import datetime, timedelta, timezone
from dataclasses import replace
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from .contracts import *
from .profiles import LeagueConfig,presets
from .state import ProfileState,Snapshot
from .decision import *
from .access import Use,Rights

NOW=datetime(2026,12,24,4,0,tzinfo=timezone.utc)
def config(**changes):
    base=LeagueConfig(presets(),D("1000000"),NOW,time_allocations=(
      (Horizon.INTRADAY,D(0)),(Horizon.SWING,D(".20")),(Horizon.SHORT,D(".30")),(Horizon.LONG,D(".50"))),
      enabled_paper_horizons=frozenset({Horizon.SWING,Horizon.SHORT,Horizon.LONG}),limits_confirmed=True,kill_switch=False)
    return replace(base,**changes)
def sample(profile_id="bheema",at=NOW,horizon=Horizon.SWING):
    e=Evidence("synthetic fixture","fixture:example",at,at,at,"a"*64,"fixture",True)
    ins=Instrument("INE000A01001","DEMO","NSE","Synthetic","EQ",at,True,True,True,frozenset(),True)
    q=Quote(ins.isin,ins.exchange,D("100"),D("99.90"),D("100.10"),at,e)
    i=ProfileIdea(profile_id,Idea(ins,horizon,Action.ENTRY,at,at+timedelta(hours=1),10,D("99"),D("101"),D("94"),D("125"),profile_id+":baseline",Stage.NOT_READY,("synthetic pro",),("synthetic bear",),(e,)))
    liq=Liquidity(ins.isin,at,D("60000000"),D("65000000"),6,True)
    cost=Cost(D(".50"),D(".20"),D("10"),True)
    rights={"fixture":Rights("fixture","synthetic",frozenset({Use.PAPER}),True)}
    reports=tuple(ProfileReport(profile_id,i.id,AgentReport(a,True,"synthetic", (e,))) for a in sorted(REQUIRED))
    return i,q,liq,cost,at,rights,reports
def run(root=None):
    if root is None:
        with TemporaryDirectory() as tmp: return run(tmp)
    cfg=config();results=[]
    for p in cfg.profiles:
        st=ProfileState(root,cfg,p.id)
        try:
            i,q,l,c,n,rights,reports=sample(p.id)
            r=evaluate(i,q,st,l,c,n,rights,reports)
            if i.id not in st.disposed: st.record_assessment(i.id,r)
            results.append({"profile":p.id,"start":cfg.start,"capital":st.snapshot.nav,"style":p.style,"strategy_design":p.strategy,"assessment":r,"journal_valid":st.journal.verify()})
        finally:st.close()
    return {"notice":"SYNTHETIC ONLY, no actual stocks, trading or forecast. Limits illustrative. No models trained. All NOT READY.","profiles":results,"live_alerts":False}
