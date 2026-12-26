import json,unittest
from monstera.contracts import canonical,digest
from monstera.fixture_semantic_checkpoint import capture,restore,state_payload,compare_verified_suffix
import test_reconciliation as fixtures
class CheckpointTests(unittest.TestCase):
    setUp=fixtures.ReconciliationTests.setUp
    batch=fixtures.ReconciliationTests.batch
    f=fixtures.ReconciliationTests.f
    def test_verified_suffix_manual_match_void(self):
        a,=self.batch();f=self.f(a,action_ref=False);self.l.import_fill(f,105)
        data,receipt=capture(self.l)
        self.assertEqual(state_payload(restore(data,receipt)),state_payload(self.l.state()))
        self.l.review(f.ref,"FIXTURE_MATCH","match",a.ref,"FIXTURE_REVIEWED_EXCEPTION",106)
        self.assertEqual(compare_verified_suffix(self.l,data,receipt)["suffix"],1)
        self.l.void(f.ref,"FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",107)
        self.assertEqual(compare_verified_suffix(self.l,data,receipt)["suffix"],2)
    def test_checkpoint_tamper_and_wrong_head(self):
        data,receipt=capture(self.l);body=json.loads(data);body["state"]["opening"]="2.00";forged=canonical(body).encode()
        with self.assertRaises(ValueError):restore(forged,receipt)
        with self.assertRaises(ValueError):compare_verified_suffix(self.l,data,{**receipt,"source_head":"0"*64})
        with self.assertRaises(ValueError):restore(data+b" ",receipt)
    def test_backdated_confirmed_fill(self):
        a,=self.batch();self.l.import_fill(self.f(a,"FIXTURE_LATE",2,executed=106),110)
        data,receipt=capture(self.l)
        self.l.import_fill(self.f(a,"FIXTURE_EARLY",2,executed=103),111)
        self.assertEqual(compare_verified_suffix(self.l,data,receipt)["suffix"],1)

import test_durable_scale_allocation as durable
from decimal import Decimal as D
from monstera.allocation import Policy
class DurableCheckpointTests(unittest.TestCase):
    setUp=durable.DurableScaleAllocation.setUp
    obs=durable.DurableScaleAllocation.obs
    intent=durable.DurableScaleAllocation.intent
    plan=durable.DurableScaleAllocation.plan
    cond=durable.DurableScaleAllocation.cond
    fill=durable.DurableScaleAllocation.fill
    scale=durable.DurableScaleAllocation.scale
    def test_scaled_allocation_round_trip_with_live_links_and_late_correction(self):
        obs=self.obs();a=self.intent(obs,value=D(90),risk=D(4))
        b=self.intent(obs,"FIXTURE_OTHER","FIXTURE_B","FIXTURE_Y",D(90),D(5))
        pa=self.plan(a,"single",D(90));pb=self.plan(b,"single",D(90),"FIXTURE_PLAN_B")
        p=Policy("opportunity_based")
        acts=self.l.allocate_scaled_batch(self.r,obs,101,((pa.sha256,a,self.cond(obs),80,50),(pb.sha256,b,self.cond(obs),40,50)),(),p,p.sha256,{"FIXTURE_X":D(2),"FIXTURE_Y":D(2)})
        self.l.import_fill(self.fill(acts[0],"FIXTURE_FILL_0",acts[0].quantity,103),104)
        data,receipt=capture(self.l)
        self.assertEqual(state_payload(restore(data,receipt)),state_payload(self.l.state()))
        self.l.import_fill(self.fill(acts[1],"FIXTURE_FILL_1",acts[1].quantity,103),105)
        self.l.void("FIXTURE_FILL_0","FIXTURE_VOID","FIXTURE_MANUAL_CORRECTION",106)
        self.assertEqual(compare_verified_suffix(self.l,data,receipt)["suffix"],2)
    def test_partial_scale_resume_preserves_exact_consumption(self):
        o=self.obs();i=self.intent(o);p=self.plan(i);a,=self.scale(p,i,o)
        self.l.import_fill(self.fill(a,"FIXTURE_FILL_1",5,102),103)
        data,receipt=capture(self.l)
        self.l.import_fill(self.fill(a,"FIXTURE_FILL_2",7,103),105)
        self.assertEqual(compare_verified_suffix(self.l,data,receipt)["suffix"],1)
