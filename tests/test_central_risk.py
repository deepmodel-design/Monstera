from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
import json, subprocess, sys, tempfile, unittest

from monstera.central_risk import (CrisisState, Observation, Intent, evaluate, advance_crisis, demo_inputs)
from monstera.trader_risk import ProfileRegistry, Pool, Lot, proposal, fixture_answers
from monstera.contracts import digest, Horizon


class CentralRiskTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.registry=ProfileRegistry(self.root/"risk")
        self.pool,self.obs,self.intents=demo_inputs(self.registry)
        self.buy,self.sell=self.intents

    def ev(self, intents=None, obs=None, pool=None, now=101, state=None, review=None):
        return evaluate(self.registry,pool or self.pool,obs or self.obs,now,state or CrisisState(),
            self.intents if intents is None else intents,review=review)

    def refresh(self,obs,intents=None):
        return tuple(replace(i,observation_sha256=digest(obs),expires=obs.at+40)
            for i in (self.intents if intents is None else intents))

    def test_netting_attribution_conservation_and_permutation(self):
        r=self.ev(); self.assertEqual(r,self.ev(tuple(reversed(self.intents))))
        self.assertEqual(r["conflicts"][0]["offset"],D(20))
        a,b=r["accepted_fixture_intents"]
        self.assertEqual((a["gross"],a["unmatched"],b["gross"],b["unmatched"]),(D(30),D(10),D(20),D(0)))
        self.assertEqual(a["strategy"],"FIXTURE_B"); self.assertEqual(b["strategy"],"FIXTURE_A")
        self.assertFalse(r["allocation_or_fill_created"]); self.assertEqual(r["orders"],[])
        self.assertEqual(r["real_approved_strategies"],0); self.assertFalse(r["live_approved"])

    def test_protective_reduction_never_netted(self):
        r=self.ev((self.buy,replace(self.sell,protective=True)))
        self.assertEqual(r["conflicts"],[]); self.assertEqual(r["rejections"][0]["reasons"],["protective_reduction_priority"])
        self.assertEqual(r["accepted_fixture_intents"][0]["unmatched"],D(20))

    def test_stale_future_incomplete_unreconciled_and_mismatch(self):
        for obs,now in ((self.obs,161),(self.obs,99),
            (replace(self.obs,complete=False),101),(replace(self.obs,reconciled=False),101),
            (replace(self.obs,pool_sha256="0"*64),101)):
            r=self.ev(self.refresh(obs),obs,now=now)
            self.assertEqual(r["accepted_fixture_intents"],[]); self.assertEqual(len(r["rejections"]),2)
            self.assertFalse(r["forced_liquidation"])

    def test_expired_or_far_future_and_wrong_profile(self):
        r=self.ev((replace(self.buy,expires=100),
            replace(self.sell,profile_sha256="0"*64,expires=1000)))
        self.assertEqual(len(r["rejections"]),2)
        self.assertEqual(r["accepted_fixture_intents"],[])

    def test_no_fixture_selection_and_profile_switch(self):
        empty=ProfileRegistry(self.root/"empty")
        r=evaluate(empty,self.pool,self.obs,101,CrisisState(),self.intents)
        self.assertEqual(len(r["rejections"]),2)
        p=proposal(fixture_answers(2),"moderate",2,self.buy.profile_sha256)
        key=self.registry.submit(p); self.registry.select_fixture(key,2,"FIXTURE_SECOND")
        self.assertEqual(len(self.ev()["rejections"]),2)

    def test_unknown_version_and_digest_cannot_pass(self):
        r=self.ev((replace(self.buy,version=2),replace(self.sell,strategy_sha256="a"*64)))
        self.assertEqual(len(r["rejections"]),2)
        self.assertTrue(all("unknown_fixture_strategy_version" in x["reasons"] for x in r["rejections"]))

    def test_duplicate_reference_rejected(self):
        with self.assertRaises(ValueError):self.ev((self.buy,self.buy))

    def test_sell_cannot_exceed_held_or_sell_other_strategy(self):
        r=self.ev((self.sell,replace(self.sell,ref="FIXTURE_SECOND_SELL",value=D(40))))
        self.assertEqual(len(r["rejections"]),2); self.assertEqual(r["accepted_fixture_intents"],[])
        r=self.ev((replace(self.sell,strategy=self.buy.strategy),))
        self.assertIn("unowned_or_wrongly_attributed_lot",r["rejections"][0]["reasons"])

    def test_unrelated_holding_never_sellable(self):
        outside=replace(self.pool.lots[0],lot_id="FIXTURE_OUTSIDE",designated=False)
        pool=Pool(self.pool.cash,self.pool.peak_nav,self.pool.lots+(outside,))
        obs=replace(self.obs,pool_sha256=digest(pool))
        r=self.ev(self.refresh(obs,(replace(self.sell,lot_id=outside.lot_id),)),obs,pool)
        self.assertEqual(r["accepted_fixture_intents"],[])

    def test_conflicting_stock_metadata(self):
        r=self.ev((replace(self.buy,group="FIXTURE_WRONG"),self.sell))
        self.assertEqual(len(r["rejections"]),2)

    def test_gross_concentration_veto_no_sale_credit(self):
        r=self.ev((replace(self.buy,value=D(100)),replace(self.sell,value=D(50))))
        self.assertEqual(r["rejections"][0]["reasons"],["aggregate_portfolio_veto"])
        self.assertEqual(r["accepted_fixture_intents"][0]["unmatched"],D(50))

    def test_aggregate_same_stock_two_buys_veto(self):
        r=self.ev((replace(self.buy,value=D(40)),replace(self.buy,ref="FIXTURE_OTHER",value=D(40))))
        self.assertEqual(len(r["rejections"]),2)

    def test_trade_risk_veto(self):
        self.assertEqual(self.ev((replace(self.buy,risk=D(13)),))["rejections"][0]["reasons"],["trade_risk_limit"])

    def test_split_trade_risk_cannot_bypass_cap(self):
        r=self.ev((replace(self.buy,risk=D(7)),replace(self.buy,ref="FIXTURE_SPLIT",risk=D(7))))
        self.assertEqual(len(r["rejections"]),2)
        self.assertTrue(all(x["reasons"]==["aggregate_trade_risk_limit"] for x in r["rejections"]))

    def test_gross_cash_no_leverage(self):
        r=self.ev((replace(self.buy,value=D(960)),self.sell))
        self.assertEqual(r["rejections"][0]["reasons"],["insufficient_uncommitted_cash"])

    def test_market_shock_and_review_recovery(self):
        shock=replace(self.obs,broad_loss=D(".08"))
        r=self.ev(self.refresh(shock),shock)
        self.assertEqual(r["crisis"].phase,"paused")
        self.assertEqual(r["accepted_fixture_intents"][0]["direction"],"reduce")
        state=r["crisis"]
        for at in (102,104):
            calm=replace(self.obs,at=at)
            state,_=advance_crisis(state,calm,self.pool,at,review="FIXTURE_EARLY")
            self.assertEqual(state.phase,"review")
        replay,_=advance_crisis(state,calm,self.pool,105,review="FIXTURE_EARLY")
        self.assertEqual(replay,state)
        calm=replace(self.obs,at=106)
        state,_=advance_crisis(state,calm,self.pool,106,review="FIXTURE_REVIEW_1")
        self.assertEqual(state.phase,"restricted")
        calm=replace(self.obs,at=108)
        state,_=advance_crisis(state,calm,self.pool,108)
        self.assertEqual(state.phase,"restricted")
        with self.assertRaises(ValueError):advance_crisis(state,replace(calm,at=110),self.pool,110,"FIXTURE_REVIEW_1")
        state,_=advance_crisis(state,replace(calm,at=110),self.pool,110,"FIXTURE_REVIEW_2")
        self.assertEqual(state.phase,"normal")

    def test_drawdown_latches_even_when_market_calm(self):
        pool=replace(self.pool,peak_nav=D(1400))
        obs=replace(self.obs,pool_sha256=digest(pool))
        r=self.ev(self.refresh(obs),obs,pool)
        self.assertIn("drawdown_risk_pause",r["observation_issues"])
        self.assertEqual(r["crisis"].phase,"paused")
        calm=replace(self.obs,at=110)
        next_r=self.ev(self.refresh(calm),calm,now=111,state=r["crisis"])
        self.assertEqual(next_r["crisis"].phase,"review")

    def test_volatility_and_liquidity_trigger_independently(self):
        for obs in (replace(self.obs,volatility_multiple=D(3)),replace(self.obs,liquidity_fraction=D(".3"))):
            r=self.ev(self.refresh(obs),obs)
            self.assertEqual(r["crisis"].phase,"paused")

    def test_crisis_replay_blocks_even_sells(self):
        r=self.ev(state=CrisisState(at=100))
        self.assertEqual(r["accepted_fixture_intents"],[])
        self.assertIn("replayed_observation",r["observation_issues"])

    def test_restricted_budget_and_recovery_stress(self):
        pool=Pool(D(150),D(1000),tuple(Lot(f"FIXTURE_LOT_{n}",f"FIXTURE_S_{n}",f"FIXTURE_SECTOR_{n}",
            f"FIXTURE_GROUP_{n}",f"FIXTURE_STRATEGY_{n}",1,(Horizon.SWING if n%2 else Horizon.INTRADAY),D(85),D(1),D(50000)) for n in range(10)))
        # Use a previously distinct, restricted observation and a harmless buy
        # whose value exceeds the reduced available cash budget.
        obs=replace(self.obs,pool_sha256=digest(pool))
        r=self.ev(self.refresh(obs,(self.buy,)),obs,pool,state=CrisisState(98,"restricted"))
        self.assertEqual(r["rejections"][0]["reasons"],["restricted_recovery_budget"])
        obs=replace(self.obs,broad_loss=D(".08"))
        r=self.ev(self.refresh(obs),obs,state=CrisisState(98,"restricted"))
        self.assertEqual(r["crisis"].phase,"paused")

    def test_cli_entry(self):
        out=subprocess.check_output([sys.executable,"-m","monstera.cli","central-risk-fixture","--state-dir",str(self.root/"cli")])
        result=json.loads(out)
        self.assertEqual(result["normal"]["conflicts"][0]["offset"],"20")
        self.assertEqual(result["shock"]["crisis"]["phase"],"paused")
        self.assertEqual(result["shock"]["orders"],[])

    def test_no_negative_or_real_identifiers(self):
        with self.assertRaises(ValueError):replace(self.buy,value=D(-1))
        with self.assertRaises(ValueError):replace(self.buy,symbol="RELIANCE")
        with self.assertRaises(ValueError):replace(self.buy,direction="short")
        with self.assertRaises(ValueError):replace(self.buy,risk=D(0))
