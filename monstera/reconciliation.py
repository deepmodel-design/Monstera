"""Separate durable fictional reconciliation ledger; no broker, actual fills or orders."""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP
from pathlib import Path
import json,sqlite3
from .contracts import Horizon,canonical,digest
from .trader_risk import Pool,Lot,ProfileRegistry,ident,amount,hash_ok
from .central_risk import Intent,Observation,CrisisState,FIXTURE_VERSIONS,evaluate,tick
from .journal import Journal
from .ledger import rows,append
from .scale_book import ScaleBook
from .scaling import Plan,Conditions
from .allocation import Candidate,Policy,allocation,risk_for
from .fixture_accounting_book import AccountingBook,fill_key
MODE="FICTIONAL_RECONCILIATION"
CENTS=D(".01")
UNIT=D(".00000001")
REASONS={"FIXTURE_DUPLICATE_SOURCE","FIXTURE_WRONG_RECORD","FIXTURE_MANUAL_CORRECTION","FIXTURE_REVIEWED_EXCEPTION"}

def money(v,positive=False):
    amount(v,positive=positive)
    if v!=v.quantize(CENTS):raise ValueError("fixture currency cents required")

def qty(n):
    if type(n) is not int or not 0<n<=10**7:raise ValueError("positive whole fictional units required")

def exact(p,keys):
    if type(p) is not dict or set(p)!=set(keys):raise ValueError("exact fictional event schema required")

def unpack(value,cls,decimals=(),horizon=False,tuples=()):
    exact(value,cls.__dataclass_fields__)
    p=dict(value)
    for k in decimals:
        if not isinstance(p[k],str) or len(p[k])>32:raise ValueError("bounded decimal string required")
        p[k]=D(p[k])
    if horizon:p["horizon"]=Horizon(p["horizon"])
    for k in tuples:
        if not isinstance(p[k],list):raise ValueError("exact list required")
        p[k]=tuple(p[k])
    return cls(**p)

def decode_intent(p):
    return unpack(p,Intent,("adv","value","risk"),True)

def decode_crisis(p):
    return unpack(p,CrisisState,tuples=("review_refs",))


@dataclass(frozen=True,slots=True)
class Action:
    ref:str
    intent:Intent
    quantity:int
    quote:D
    created_at:int
    source_sha256:str

    def __post_init__(self):
        ident(self.ref);qty(self.quantity);money(self.quote,True);tick(self.created_at)
        if type(self.intent) is not Intent or self.created_at>self.intent.expires or not hash_ok(self.source_sha256):
            raise ValueError("invalid fictional action")
        if self.quantity*self.quote>self.intent.value:raise ValueError("quantity exceeds fixture intent")

    @classmethod
    def parse(cls,p):
        exact(p,cls.__dataclass_fields__)
        return cls(p["ref"],decode_intent(p["intent"]),p["quantity"],D(p["quote"]),p["created_at"],p["source_sha256"])


@dataclass(frozen=True,slots=True)
class Fill:
    ref:str
    action_ref:str|None
    symbol:str
    strategy:str
    version:int
    horizon:Horizon
    direction:str
    quantity:int
    price:D
    fees:D
    executed_at:int

    def __post_init__(self):
        for key in (self.ref,self.symbol,self.strategy):ident(key)
        if self.action_ref is not None:ident(self.action_ref)
        if type(self.version) is not int or (self.strategy,self.version,self.horizon) not in FIXTURE_VERSIONS:
            raise ValueError("unknown fictional strategy")
        if not isinstance(self.horizon,Horizon) or self.direction not in ("increase","reduce"):raise ValueError("cash equity fixture only")
        qty(self.quantity);money(self.price,True);money(self.fees);tick(self.executed_at)
        if self.direction=="reduce" and self.fees>=self.quantity*self.price:raise ValueError("fees exhaust proceeds")

    @classmethod
    def parse(cls,p):return unpack(p,cls,("price","fees"),True)


def accounting(opening,confirmed,actions):
    """Rebuild cash and attributed lots from explicit confirmed fictional evidence.
    FIFO is not guessed: a reduction explicitly identifies its designated lot.
    Cost basis uses cents-conserving proportional allocation of opening fees.
    """
    cash=opening;lots={};fees=D(0);realized=D(0);peak=opening;per_strategy={}
    for f,ref in sorted(confirmed,key=lambda x:(x[0].executed_at,x[0].direction=="reduce",x[0].ref)):
        a=actions[ref];i=a.intent;gross=f.quantity*f.price
        fees+=f.fees
        attribution=f"{f.strategy}:v{f.version}:{f.horizon.value}"
        x=per_strategy.setdefault(attribution,{"fees":D(0),"realized":D(0)})
        x["fees"]+=f.fees
        if f.direction=="increase":
            cash-=gross+f.fees
            if cash<0:raise ValueError("fixture cash deficit")
            risk=min(gross,(i.risk/i.value*gross).quantize(UNIT,rounding=ROUND_UP))
            lots[f.ref]={"quantity":f.quantity,"price":f.price,"basis":gross+f.fees,
                "risk":risk,"intent":i}
        else:
            lot=lots.get(i.lot_id)
            if lot is None or f.quantity>lot["quantity"]:raise ValueError("fixture reduction exceeds designated holding")
            original=lot["intent"]
            if (original.symbol,original.strategy,original.version,original.horizon)!=(f.symbol,f.strategy,f.version,f.horizon):
                raise ValueError("fixture reduction attribution mismatch")
            n=lot["quantity"]
            basis=lot["basis"] if f.quantity==n else (lot["basis"]*D(f.quantity)/n).quantize(CENTS,rounding=ROUND_DOWN)
            cash+=gross-f.fees
            gain=gross-f.fees-basis;realized+=gain;x["realized"]+=gain
            lot["quantity"]-=f.quantity;lot["basis"]-=basis
            if lot["quantity"]==0:del lots[i.lot_id]
            else:lot["risk"]=(lot["risk"]*D(lot["quantity"])/n).quantize(UNIT,rounding=ROUND_UP)
        mark=sum((v["price"]*v["quantity"] for v in lots.values()),D(0))
        peak=max(peak,cash+mark)
    holdings=[];risk_lots=[]
    for key,v in sorted(lots.items()):
        i=v["intent"];mark=v["quantity"]*v["price"];unrealized=mark-v["basis"]
        holdings.append({"lot_id":key,"symbol":i.symbol,"strategy":i.strategy,"version":i.version,"horizon":i.horizon,
                         "quantity":v["quantity"],"mark":mark,"basis":v["basis"],"unrealized":unrealized})
        x=per_strategy[f"{i.strategy}:v{i.version}:{i.horizon.value}"];x["unrealized"]=x.get("unrealized",D(0))+unrealized
        risk_lots.append(Lot(key,i.symbol,i.sector,i.group,i.strategy,i.version,i.horizon,mark,min(mark,v["risk"]),i.adv))
    pool=Pool(cash,peak,tuple(risk_lots))
    unrealized=sum((h["unrealized"] for h in holdings),D(0))
    if pool.nav!=opening+realized+unrealized:raise ValueError("fixture NAV reconciliation failure")
    return {"cash":cash,"nav":pool.nav,"realized":realized,"unrealized":unrealized,"fees":fees,
        "holdings":holdings,"attribution":dict(sorted(per_strategy.items())),"pool":pool}


class State:
    def __init__(self):
        self.opening=None;self.at=0;self.crisis=CrisisState();self.actions={};self.dispositions={}
        self.sources=set();self.intents=set();self.imports={};self.applied={};self.exceptions={};self.voided=set();self.review_refs=set();self.scale=ScaleBook();self.allocation_reports=[];self._accounting_cache=None;self._action_cache=None

    def _book(self):
        if self.opening is None:raise ValueError("fixture ledger not initialized")
        if self._accounting_cache is None or self._accounting_cache.count!=len(self.applied):
            self._accounting_cache=AccountingBook.rebuild(self.opening,((self.imports[k],v) for k,v in self.applied.items()),self.actions)
        return self._accounting_cache

    def snapshot(self):
        return self._book().snapshot()

    def enable_internal_action_index(self):
        """Only for a journal-owned State that never exposes mutable maps.
        Rebuild derived counts from verified evidence; do not serialize this cache.
        Legacy Ledger and external callers keep the reference implementation.
        """
        used={}
        for k,ref in self.applied.items():used[ref]=used.get(ref,0)+self.imports[k].quantity
        self._action_cache={"used":used,"order":{r:i for i,r in enumerate(self.actions)},"open":set()}
        for ref in self.actions:self._refresh_action_index(ref)

    def _refresh_action_index(self,ref):
        c=self._action_cache
        if c is None:return
        if ref not in c["order"]:c["order"][ref]=len(c["order"])
        if self.status_for(ref) in ("pending","accepted","partial"):c["open"].add(ref)
        else:c["open"].discard(ref)

    def _update_used_index(self,ref,delta):
        c=self._action_cache
        if c is None:return
        n=c["used"].get(ref,0)+delta
        if n<0:raise ValueError("derived fixture quantity underflow")
        if n:c["used"][ref]=n
        else:c["used"].pop(ref,None)
        self._refresh_action_index(ref)

    def used(self,ref):
        if self._action_cache is not None:return self._action_cache["used"].get(ref,0)
        return sum(self.imports[k].quantity for k,v in self.applied.items() if v==ref)

    def status_for(self,ref):
        a=self.actions[ref];n=self.used(ref);d=self.dispositions.get(ref,"pending")
        if n==a.quantity:return "filled"
        if d in ("skipped","missed","expired"):return "partial_"+d if n else d
        if self.at>a.intent.expires:return "partial_expired" if n else "expired"
        if n:return "partial"
        return d

    def open_actions(self):
        c=self._action_cache
        if c is None:return [ref for ref in self.actions if self.status_for(ref) in ("pending","accepted","partial")]
        for ref in tuple(c["open"]):self._refresh_action_index(ref)
        return sorted(c["open"],key=c["order"].__getitem__)

    def try_match(self,f,ref):
        a=self.actions.get(ref)
        if a is None:return "unmatched_action"
        i=a.intent
        if (f.symbol,f.strategy,f.version,f.horizon,f.direction)!=(i.symbol,i.strategy,i.version,i.horizon,i.direction):
            return "action_attribution_mismatch"
        if not a.created_at<=f.executed_at<=i.expires:return "execution_outside_action_window"
        if self.dispositions.get(ref)=="skipped":return "action_skipped"
        if self.used(ref)+f.quantity>a.quantity:return "quantity_exceeds_action"
        # No guessed slippage tolerances: different price is a reconciliation exception.
        # An explicit future correction can separately document a reviewed fixture.
        if f.price!=a.quote:return "price_differs_from_fixture_quote"
        scale_issue=self.scale.issue(f,ref)
        if scale_issue:return scale_issue
        try:
            book=self._book()
            if book.tail is None or fill_key(f)>book.tail:
                book.add(f,a)
            else:
                # Backdated evidence may alter historical peak or cash validity.
                book=AccountingBook.rebuild(self.opening,tuple((self.imports[k],v) for k,v in self.applied.items())+((f,ref),),self.actions)
            book.snapshot()  # preserve all existing conservation gates
        except ValueError:
            # Discard any tentative cache; the authoritative applied map is unchanged.
            self._accounting_cache=None
            return "accounting_discrepancy"
        self._accounting_cache=book
        self.applied[f.ref]=ref
        self.scale.consume(f,ref,a)
        self._update_used_index(ref,f.quantity)
        return None

    def apply(self,kind,p):
        if self.opening is None and kind!="fixture_open":raise ValueError("opening event required")
        if kind=="fixture_open":
            exact(p,("mode","opening","at"))
            if p["mode"]!=MODE or self.opening is not None:raise ValueError("foreign or repeated opening")
            self.opening=D(p["opening"]);money(self.opening,True);tick(p["at"]);self.at=p["at"];return
        tick(p["at"])
        if p["at"]<self.at:raise ValueError("ledger time moved backwards")
        self.at=p["at"]
        if kind=="fixture_clock":
            exact(p,("at",))
            return
        if kind=="fixture_batch":
            fields=("at","source","source_sha256","intents","prices","actions","crisis","previous_crisis_sha256","observation")
            exact(p,fields+("integration",) if "integration" in p else fields)
            if p["previous_crisis_sha256"]!=digest(self.crisis):raise ValueError("crisis state changed")
            obs=unpack(p["observation"],Observation,("broad_loss","volatility_multiple","liquidity_fraction"))
            if obs.at<=self.crisis.at:raise ValueError("replayed observation")
            source=p["source"];source_hash=digest(source)
            if (source_hash!=p["source_sha256"] or source_hash in self.sources or source.get("mode")!="FICTIONAL_CENTRAL_RISK"
                or source.get("live_approved") is not False or source.get("actual_data") is not False or source.get("orders")!=[]):
                raise ValueError("invalid source report")
            intents=tuple(decode_intent(x) for x in p["intents"])
            if (digest(tuple(sorted(intents,key=lambda i:i.ref)))!=source["intents_sha256"]
                or len({i.ref for i in intents})!=len(intents)
                or any(i.ref in self.intents for i in intents)):raise ValueError("duplicate or mismatched signal source")
            if (source["pool_sha256"]!=digest(self.snapshot()["pool"]) or
                source["observation_sha256"]!=digest(obs)):raise ValueError("pool or observation changed since source")
            c=decode_crisis(p["crisis"])
            if canonical(c)!=canonical(source["crisis"]) or c.at<self.crisis.at or c.at>p["at"]:
                raise ValueError("invalid crisis state")
            # Old immutable journals had no quote-capacity field. For new reports,
            # verify the exact quantity/quote binding before trusting the action.
            if "reduction_capacity" in source:
                caps=quoted_reduction_capacity(self.snapshot(),intents,p["prices"])
                if not caps or canonical(caps)!=canonical(source["reduction_capacity"]):
                    raise ValueError("reduction capacity differs from confirmed holdings and quote")
            expected=derive_actions(source,intents,p["prices"],p["at"])
            if canonical(expected)!=canonical(p["actions"]):raise ValueError("action mismatch")
            extra_refs=set();links={};prepared_by_action={}
            integration=p.get("integration")
            if integration is not None:
                kind_i=integration.get("kind")
                if kind_i=="scale":
                    exact(integration,("kind","plan_sha256","original_intent","conditions","preview_sha256"))
                    link_key=integration["plan_sha256"]
                    original=decode_intent(integration["original_intent"])
                    conditions=unpack(integration["conditions"],Conditions)
                    prepared=self.scale.prepare(link_key,original,self.snapshot()["pool"],obs,p["at"],conditions)
                    if prepared["preview_sha256"]!=integration["preview_sha256"] or intents!=(prepared["proposed"],):
                        raise ValueError("scale preview or central input mismatch")
                    if len(expected)>1:raise ValueError("one linked action per preview")
                    if expected:
                        links[expected[0].ref]=link_key;prepared_by_action[expected[0].ref]=prepared
                elif kind_i in ("allocation","scaled_allocation"):
                    extra_refs=validate_allocation_integration(integration,source,intents)
                    if extra_refs & self.intents:raise ValueError("reused allocation candidate reference")
                    if kind_i=="scaled_allocation":
                        by_ref={};plan_keys=set()
                        for spec in integration["scale_specs"]:
                            exact(spec,("plan_sha256","original_intent","conditions","preview_sha256"))
                            k=spec["plan_sha256"]
                            if k in plan_keys:raise ValueError("duplicate scaling plan in batch")
                            plan_keys.add(k)
                            pv=self.scale.prepare(k,decode_intent(spec["original_intent"]),self.snapshot()["pool"],obs,p["at"],unpack(spec["conditions"],Conditions))
                            if pv["preview_sha256"]!=spec["preview_sha256"]:raise ValueError("scaled allocation preview mismatch")
                            i=pv["proposed"]
                            if i.ref in by_ref or i.direction!="increase":raise ValueError("invalid scaled allocation candidate")
                            by_ref[i.ref]=(k,pv)
                        candidates={x["intent"]["ref"]:decode_intent(x["intent"]) for x in integration["candidates"]}
                        if set(by_ref)!=set(candidates) or any(pv["proposed"]!=candidates[ref] for ref,(k,pv) in by_ref.items()):
                            raise ValueError("allocation candidates differ from scale previews")
                        for a in expected:
                            if a.intent.ref in by_ref:
                                k,pv=by_ref[a.intent.ref]
                                links[a.ref]=k;prepared_by_action[a.ref]=pv
                else:raise ValueError("unknown fixture integration")
            self.scale.ensure_linked(expected,links)
            if any(a.intent.direction=="increase" for a in expected) and (self.exceptions or self.open_actions() or self.scale.review_required or any(not x["closed"] for x in self.scale.links.values())):
                raise PermissionError("unreconciled or open actions block new risk")
            if any(a.ref in self.actions for a in expected):raise ValueError("duplicate action")
            # Conservative cash reservation including illustrative costs, not sale proceeds.
            if sum((a.quantity*a.quote*D("1.002") for a in expected if a.intent.direction=="increase"),D(0))>self.snapshot()["cash"]:
                raise ValueError("gross fixture batch exceeds cash")
            # Aggregate reduction reservations against exact recorded lots.
            holdings={h["lot_id"]:h["quantity"] for h in self.snapshot()["holdings"]}
            reserved={}
            for a in list(expected)+[self.actions[r] for r in self.open_actions()]:
                if a.intent.direction=="reduce":
                    k=a.intent.lot_id;reserved[k]=reserved.get(k,0)+a.quantity-self.used(a.ref)
            if any(v>holdings.get(k,0) for k,v in reserved.items()):raise ValueError("reduction reservation exceeds held units")
            for a in expected:
                if a.ref in links:self.scale.link(links[a.ref],prepared_by_action[a.ref],a,source)
            if integration is not None and integration["kind"] in ("allocation","scaled_allocation"):
                self.allocation_reports.append({"sha256":integration["report_sha256"],"source_sha256":source_hash,"report":integration["report"]})
            self.actions.update({a.ref:a for a in expected});self.sources.add(source_hash);self.intents.update(i.ref for i in intents);self.intents.update(extra_refs);self.crisis=c
            for a in expected:self._refresh_action_index(a.ref)
        elif kind=="fixture_scale_plan":
            exact(p,("at","plan","plan_sha256"))
            plan=unpack(p["plan"],Plan,("total",),True)
            if plan.sha256!=p["plan_sha256"]:raise ValueError("plan digest mismatch")
            if self.open_actions():raise PermissionError("reconcile existing actions before registering plan")
            self.scale.register(plan)
        elif kind=="fixture_scale_close":
            exact(p,("at","action_ref","reference","reason"))
            if p["reason"] not in REASONS or self.exceptions:raise PermissionError("review unresolved evidence before scale closure")
            self.scale.close(p["action_ref"],p["reference"],self.status_for(p["action_ref"]))
        elif kind=="fixture_scale_retire":
            exact(p,("at","plan_sha256","reference","reason"))
            if p["reason"] not in REASONS or self.exceptions:raise PermissionError("review unresolved evidence before retirement")
            self.scale.retire(p["plan_sha256"],p["reference"])
        elif kind=="fixture_disposition":
            exact(p,("at","ref","status"))
            ref=p["ref"];a=self.actions.get(ref);status=p["status"]
            if a is None or self.status_for(ref) not in ("pending","accepted","partial","expired","partial_expired"):
                raise ValueError("action not available for disposition")
            if status not in ("accepted","skipped","expired","missed"):raise ValueError("invalid disposition")
            if ref in self.dispositions and self.dispositions[ref] in ("skipped","expired","missed"):raise ValueError("terminal disposition")
            if status in ("expired","missed") and p["at"]<=a.intent.expires:raise ValueError("action has not expired")
            if status=="accepted" and p["at"]>a.intent.expires:raise ValueError("expired action cannot be accepted")
            if status=="skipped" and self.used(ref):raise ValueError("already partially filled")
            self.dispositions[ref]=status
            self._refresh_action_index(ref)
        elif kind=="fixture_import":
            exact(p,("at","fill"))
            f=Fill.parse(p["fill"])
            if f.executed_at>p["at"]:raise ValueError("future fixture fill")
            if f.ref in self.imports:
                if f==self.imports[f.ref]:raise ValueError("duplicate import event")
                key=digest(f)
                if key in self.exceptions or key in self.review_refs:raise ValueError("duplicate conflict event")
                self.exceptions[key]={"kind":"conflicting_fill_identity","fill_ref":f.ref,"candidate":f}
            else:
                self.imports[f.ref]=f
                issue=self.try_match(f,f.action_ref)
                if issue:self.exceptions[f.ref]={"kind":issue,"fill_ref":f.ref}
        elif kind=="fixture_review":
            exact(p,("at","exception","reference","decision","action_ref","reason"))
            key=p["exception"];ref=p["reference"];ident(ref)
            if ref in self.review_refs or key not in self.exceptions or p["reason"] not in REASONS:raise ValueError("invalid fixture review")
            e=self.exceptions[key];f=self.imports[e["fill_ref"]]
            if p["decision"]=="match":
                if key!=f.ref or f.ref in self.applied or f.ref in self.voided:raise ValueError("conflict cannot be silently rematched")
                issue=self.try_match(f,p["action_ref"])
                if issue:raise ValueError(issue)
            elif p["decision"]=="dismiss":
                if p["action_ref"] is not None:raise ValueError("dismissal cannot assign action")
                # Preserve dismissed evidence and leave any first valid fill intact.
            else:raise ValueError("invalid review decision")
            del self.exceptions[key];self.review_refs.update((ref,key))
        elif kind=="fixture_void":
            exact(p,("at","fill_ref","reference","reason"))
            ref=p["fill_ref"];ident(p["reference"])
            if ref not in self.applied or p["reference"] in self.review_refs or p["reason"] not in REASONS:
                raise ValueError("invalid correction")
            tentative=tuple((self.imports[k],a) for k,a in self.applied.items() if k!=ref)
            book=AccountingBook.rebuild(self.opening,tentative,self.actions)
            book.snapshot()
            self._accounting_cache=book
            action_ref=self.applied[ref]
            del self.applied[ref];self.voided.add(ref);self.review_refs.add(p["reference"]);self.scale.void(ref)
            self._update_used_index(action_ref,-self.imports[ref].quantity)
        else:raise ValueError("foreign reconciliation event")


def quoted_reduction_capacity(snapshot, intents, prices):
    """Bind only held, correctly attributed lots to the current fixture quote.
    Missing quotes do not grant additional capacity. Replay recomputes this
    map from the confirmed state before accepting the source.
    """
    holdings={h["lot_id"]:h for h in snapshot["holdings"]}
    caps={}
    for i in intents:
        if i.direction!="reduce" or i.symbol not in prices:continue
        h=holdings.get(i.lot_id)
        if h is None or (h["symbol"],h["strategy"],h["version"],h["horizon"])!=(i.symbol,i.strategy,i.version,i.horizon):continue
        quote=D(prices[i.symbol]);money(quote,True)
        caps[i.lot_id]={"quantity":h["quantity"],"quote":quote}
    return caps


def derive_actions(source,intents,prices,now):
    """Convert accepted unmatched marked value to fixture units, never an order."""
    by_ref={i.ref:i for i in intents};out=[]
    accepted=[r for r in source["accepted_fixture_intents"] if D(str(r["unmatched"]))>0]
    if set(prices)!={r["symbol"] for r in accepted}:raise ValueError("exact fixture quote coverage required")
    for row in accepted:
        i=by_ref.get(row["ref"])
        if i is None or (row["strategy"],row["version"],row["horizon"],row["symbol"],row["direction"],row["lot_id"],row["strategy_sha256"])!=(
            i.strategy,i.version,i.horizon,i.symbol,i.direction,i.lot_id,i.strategy_sha256):
            raise ValueError("invalid source attribution")
        quote=D(prices[i.symbol]);money(quote,True)
        unmatched=D(str(row["unmatched"]));gross=D(str(row["gross"]))
        if not 0<unmatched<=gross<=i.value or now>i.expires:raise ValueError("invalid unmatched source amount")
        n=int(unmatched//quote)
        if n:
            ref="FIXTURE_ACTION_"+digest((source["intents_sha256"],i.ref))[:24].upper()
            out.append(Action(ref,i,n,quote,now,digest(source)))
    return tuple(sorted(out,key=lambda a:a.ref))


def validate_allocation_integration(integration,source,intents):
    exact(integration,("kind","report","report_sha256","candidates","reductions")+(("scale_specs",) if integration["kind"]=="scaled_allocation" else ()))
    report=integration["report"]
    if (digest(report)!=integration["report_sha256"] or report.get("mode")!="FICTIONAL_ALLOCATION"
        or report.get("actual_data") is not False or report.get("live_approved") is not False
        or report.get("orders")!=[] or report.get("fills")!=[] or canonical(report["central"])!=canonical(source)
        or canonical(report["central_inputs"])!=canonical(intents)):
        raise ValueError("invalid allocation source report")
    candidates=[]
    for c in integration["candidates"]:
        exact(c,("intent","observation_sha256","opportunity","regime_fit"))
        candidates.append(Candidate(decode_intent(c["intent"]),c["observation_sha256"],c["opportunity"],c["regime_fit"]))
    reductions=tuple(decode_intent(i) for i in integration["reductions"])
    policy=unpack(report["policy"],Policy,("fee_rate","cycle_budget_fraction"))
    if policy.sha256!=report["policy_sha256"]:raise ValueError("allocation policy digest mismatch")
    if report["input_sha256"]!=digest((tuple(sorted(candidates,key=lambda c:c.intent.ref)),tuple(sorted(reductions,key=lambda i:i.ref)))):
        raise ValueError("allocation originals mismatch")
    original={c.intent.ref:c.intent for c in candidates}
    if len(original)!=len(candidates) or set(original)&{i.ref for i in reductions}:raise ValueError("duplicate allocation originals")
    detail={x["ref"]:x for x in report["candidates"]}
    if set(detail)!=set(original) or len(detail)!=len(report["candidates"]):raise ValueError("allocation detail mismatch")
    admitted={r["ref"] for r in source["accepted_fixture_intents"]}
    seen={i.ref:i for i in intents}
    if not set(seen)<=set(original)|{i.ref for i in reductions}:raise ValueError("foreign central allocation input")
    total=D(0)
    for ref,i in original.items():
        v=D(detail[ref]["allocated_fixture"])
        total+=v
        if not 0<=v<=i.value or D(detail[ref]["requested"])!=i.value or D(detail[ref]["unallocated"])!=i.value-v:raise ValueError("allocation value mismatch")
        if v and (ref not in admitted or seen[ref].value!=v or seen[ref].risk!=risk_for(i,v) or D(detail[ref]["risk"])!=seen[ref].risk or any(getattr(seen[ref],k)!=getattr(i,k) for k in Intent.__dataclass_fields__ if k not in ("value","risk"))):
            raise ValueError("allocated amount not bound to central input")
        if not v and ref in admitted:raise ValueError("unallocated source admitted")
    if total!=D(report["gross_increase"]):raise ValueError("allocation gross total mismatch")
    if any(seen.get(i.ref)!=i for i in reductions):raise ValueError("allocation reduction mismatch")
    return set(original)|{i.ref for i in reductions}


def build_fixture_batch(snapshot,at,crisis,duplicate_intent,registry,obs,now,intents,prices,
                        review=None,integration=None,expected_source=None):
    """Shared existing fictional central-risk admission; caller must bind exact source state on commit."""
    pool=snapshot["pool"]
    if now<at:raise ValueError("ledger time moved backwards")
    for k,v in prices.items():ident(k);money(v,True)
    caps=quoted_reduction_capacity(snapshot,intents,prices)
    source=evaluate(registry,pool,obs,now,crisis,intents,review=review,reduction_capacity=caps)
    if expected_source is not None and canonical(source)!=canonical(expected_source):raise ValueError("central recomputation mismatch")
    if "replayed_observation" in source["observation_issues"]:raise ValueError("fresh source required")
    if duplicate_intent:raise ValueError("duplicate signal source")
    normalized={k:str(v) for k,v in prices.items()}
    actions=derive_actions(source,intents,normalized,now)
    payload={"at":now,"source":source,"source_sha256":digest(source),"intents":intents,
             "prices":normalized,"actions":actions,"crisis":source["crisis"],
             "previous_crisis_sha256":digest(crisis),"observation":obs}
    if integration is not None:payload["integration"]=integration
    return payload,actions


class Ledger:
    def __init__(self,root):self.path=Path(root)/"fixture-reconciliation.sqlite3"

    def _read(self,j):
        events=rows(j);s=State()
        for _,k,p,_ in events:s.apply(k,p)
        return events,s

    def _open(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        return Journal(self.path)

    def _event(self,kind,p,*,idempotent=False):
        j=self._open()
        try:
            events,s=self._read(j);p=json.loads(canonical(p))
            if idempotent and any(k==kind and v==p for _,k,v,_ in events):return False
            s.apply(kind,p);append(j,kind,p,events);return True
        finally:j.close()

    def init(self,opening,at=0):
        money(opening,True)
        return self._event("fixture_open",{"mode":MODE,"opening":opening,"at":at},idempotent=True)

    def inspect(self):
        if not self.path.is_file():raise ValueError("fixture ledger missing")
        j=Journal.__new__(Journal);j.db=sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)
        try:
            j.db.execute("BEGIN")
            return self._read(j)
        finally:j.close()

    def state(self):return self.inspect()[1]

    def _batch(self,registry,obs,now,intents,prices,review=None,integration=None,expected_source=None):
        s=self.state()
        payload,actions=build_fixture_batch(s.snapshot(),s.at,s.crisis,any(i.ref in s.intents for i in intents),
            registry,obs,now,intents,prices,review,integration,expected_source)
        self._event("fixture_batch",payload)
        return actions

    def batch(self,registry,obs,now,intents,prices,review=None):
        return self._batch(registry,obs,now,intents,prices,review)

    def register_plan(self,registry,plan,now):
        if type(plan) is not Plan:raise ValueError("fixture Plan required")
        active=registry.status()["fixture_selected"]
        if not active or active["profile_sha256"]!=plan.profile_sha256:raise PermissionError("profile not selected")
        return self._event("fixture_scale_plan",{"at":now,"plan":plan,"plan_sha256":plan.sha256},idempotent=True)

    def scale_batch(self,registry,plan_sha256,intent,obs,now,conditions,prices,review=None):
        s=self.state();p=s.scale.prepare(plan_sha256,intent,s.snapshot()["pool"],obs,now,conditions)
        return self._batch(registry,obs,now,(p["proposed"],),prices,review,
            {"kind":"scale","plan_sha256":plan_sha256,"original_intent":intent,"conditions":conditions,
             "preview_sha256":p["preview_sha256"]})

    def close_scale(self,action_ref,reference,reason,now):
        return self._event("fixture_scale_close",{"at":now,"action_ref":action_ref,"reference":reference,"reason":reason},idempotent=True)

    def retire_scale(self,key,reference,reason,now):
        return self._event("fixture_scale_retire",{"at":now,"plan_sha256":key,"reference":reference,"reason":reason},idempotent=True)

    def allocate_batch(self,registry,obs,now,candidates,reductions,policy,policy_sha256,prices,review=None):
        s=self.state()
        r=allocation(registry,s.snapshot()["pool"],obs,now,s.crisis,candidates,reductions,policy,policy_sha256,review=review,
            reduction_capacity=quoted_reduction_capacity(s.snapshot(),reductions,prices))
        integration={"kind":"allocation","report":r,"report_sha256":digest(r),"candidates":candidates,"reductions":reductions}
        return self._batch(registry,obs,now,r["central_inputs"],prices,review,integration,r["central"])

    def allocate_scaled_batch(self,registry,obs,now,requests,reductions,policy,policy_sha256,prices,review=None):
        """One atomic fixture batch, each increase sized by both an exact plan and an allocation policy."""
        s=self.state();specs=[];candidates=[]
        if not isinstance(requests,tuple) or not requests:raise ValueError("typed scale requests required")
        for key,intent,conditions,opportunity,regime_fit in requests:
            p=s.scale.prepare(key,intent,s.snapshot()["pool"],obs,now,conditions)
            candidates.append(Candidate(p["proposed"],digest(obs),opportunity,regime_fit))
            specs.append({"plan_sha256":key,"original_intent":intent,"conditions":conditions,"preview_sha256":p["preview_sha256"]})
        candidates=tuple(candidates)
        r=allocation(registry,s.snapshot()["pool"],obs,now,s.crisis,candidates,reductions,policy,policy_sha256,review=review,
            reduction_capacity=quoted_reduction_capacity(s.snapshot(),reductions,prices))
        integration={"kind":"scaled_allocation","report":r,"report_sha256":digest(r),"candidates":candidates,
                     "reductions":reductions,"scale_specs":specs}
        return self._batch(registry,obs,now,r["central_inputs"],prices,review,integration,r["central"])

    def advance_clock(self,now):
        return self._event("fixture_clock",{"at":now},idempotent=True)

    def disposition(self,ref,status,now):
        return self._event("fixture_disposition",{"at":now,"ref":ref,"status":status},idempotent=True)

    def import_fill(self,f,now):
        if type(f) is not Fill:raise ValueError("typed fictional import only")
        s=self.state()
        if s.imports.get(f.ref)==f:return False
        if digest(f) in s.exceptions or digest(f) in s.review_refs:return False
        return self._event("fixture_import",{"at":now,"fill":f})

    def review(self,key,ref,decision,action_ref,reason,now):
        return self._event("fixture_review",{"at":now,"exception":key,"reference":ref,"decision":decision,
                    "action_ref":action_ref,"reason":reason},idempotent=True)

    def void(self,fill_ref,ref,reason,now):
        return self._event("fixture_void",{"at":now,"fill_ref":fill_ref,"reference":ref,"reason":reason},idempotent=True)

    def status(self):
        return describe(*self.inspect())


def describe(events,s):
    """Single read-only projection of an already verified fixture replay."""
    snap=s.snapshot()
    gates=[]
    if s.exceptions:gates.append("unresolved_reconciliation")
    if s.scale.review_required:gates.append("scale_plan_review_required")
    if any(not x["closed"] for x in s.scale.links.values()):gates.append("unclosed_scale_action")
    if s.open_actions():gates.append("pending_fixture_action")
    if s.crisis.phase not in ("normal","restricted"):gates.append("crisis_veto")
    if not s.crisis.at or s.at-s.crisis.at>60:gates.append("fresh_observation_required")
    return {"mode":MODE,"actual_data":False,"live_approved":False,"orders":[],"real_approved_strategies":0,
        "at":s.at,"crisis":s.crisis,"model_actions":[{"action":a,"status":s.status_for(k),"confirmed_quantity":s.used(k)}
            for k,a in sorted(s.actions.items())],
        "confirmed_fictional_fills":[{"fill":s.imports[k],"action_ref":a} for k,a in sorted(s.applied.items())],
        "exceptions":s.exceptions,"voided":sorted(s.voided),"import_count":len(s.imports),
        "fixture_new_risk_blocked":bool(gates),"fixture_gate_reasons":gates,
        "event_count":len(events),"journal_head":events[-1][3],"scale":s.scale.report(),"allocation_reports":s.allocation_reports,
        "review_history":[{"seq":n,"kind":k,"event":p,"hash":h} for n,k,p,h in events
            if k in ("fixture_review","fixture_void","fixture_scale_close","fixture_scale_retire")],
        "real_risk_increase_allowed":False,"accounting":snap}

def run_fixture(root):
    from .trader_risk import proposal,fixture_answers
    registry=ProfileRegistry(Path(root)/"profiles")
    p=proposal(fixture_answers(),"very_high");key=registry.submit(p)
    registry.select_fixture(key,1,"FIXTURE_RECON_SELECTION")
    l=Ledger(root);l.init(D(1000))
    if l.state().actions:return l.status()
    pool=l.state().snapshot()["pool"]
    obs=Observation(100,digest(pool),True,True,D(".01"),D(1),D(".95"))
    i=Intent("FIXTURE_RECON_INTENT","FIXTURE_A",1,Horizon.SWING,"FIXTURE_X","FIXTURE_SEC",
        "FIXTURE_GROUP",D(50000),"increase",D(40),D(2),key,FIXTURE_VERSIONS[("FIXTURE_A",1,Horizon.SWING)],
        digest(obs),140)
    a,=l.batch(registry,obs,101,(i,),{"FIXTURE_X":D(10)})
    l.disposition(a.ref,"accepted",102)
    f=Fill("FIXTURE_FILL_1",a.ref,i.symbol,i.strategy,i.version,i.horizon,i.direction,2,D(10),D(".10"),103)
    l.import_fill(f,200);l.import_fill(f,201)  # delayed duplicate, not re-applied
    return Ledger(root).status()


def integrated_fixture(root):
    """Rehearse two independent plan previews, joint sizing and explicit delayed
    synthetic fills. Reopen returns existing durable state without inventing fills.
    """
    from .trader_risk import proposal,fixture_answers
    registry=ProfileRegistry(Path(root)/"profiles")
    p=proposal(fixture_answers(),"very_high");key=registry.submit(p)
    registry.select_fixture(key,1,"FIXTURE_RECON_SELECTION")
    l=Ledger(root);l.init(D(1000))
    if l.state().actions or l.state().scale.plans:return l.status()
    obs=Observation(100,digest(l.state().snapshot()["pool"]),True,True,D(".01"),D(1),D(".95"))
    requests=[]
    for k,h,symbol,opportunity in (("A",Horizon.SWING,"FIXTURE_X",80),("B",Horizon.INTRADAY,"FIXTURE_Y",40)):
        sid=f"FIXTURE_{k}"
        hsh=FIXTURE_VERSIONS[(sid,1,h)]
        i=Intent(f"FIXTURE_INTEGRATED_{k}",sid,1,h,symbol,"FIXTURE_SEC","FIXTURE_GROUP",
            D(50000),"increase",D(90),D(4),key,hsh,digest(obs),140)
        plan=Plan(f"FIXTURE_PLAN_{k}",sid,1,h,hsh,key,symbol,"single",D(90))
        l.register_plan(registry,plan,1)
        requests.append((plan.sha256,i,Conditions(digest(obs),True,True,True,"flat",False),opportunity,50))
    policy=Policy("opportunity_based")
    actions=l.allocate_scaled_batch(registry,obs,101,tuple(requests),(),policy,policy.sha256,
                                    {"FIXTURE_X":D(2),"FIXTURE_Y":D(2)})
    for n,a in enumerate(actions):
        i=a.intent
        f=Fill(f"FIXTURE_INTEGRATED_FILL_{n}",a.ref,i.symbol,i.strategy,i.version,i.horizon,i.direction,
               a.quantity,a.quote,D(".10"),103)
        l.import_fill(f,200+n);l.import_fill(f,202+n)
    return Ledger(root).status()
