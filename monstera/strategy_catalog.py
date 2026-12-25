"""Offline Lab-to-Trader package contract and immutable rejection catalog.

There is deliberately NO real package approval, promotion, activation, model
execution, broker integration or order route. Fixture data only. Hashes bind
identity and components; they do not substitute for signed provenance.
"""
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path
import calendar, hashlib, json, re, sqlite3

from .contracts import Horizon, canonical, digest
from .forecast_research import ACTIVE, INTERVALS
from .journal import Journal
from .ledger import rows, append

MODE = "FICTIONAL_PACKAGE_REVIEW"
POLICY = "fixture-catalog-v1"
COMPATIBILITY = "offline-cash-equity-contract-v1"
# Demonstration thresholds for contract tests, NOT real strategy acceptance
# criteria. No fictional result can qualify, even if every toy check passes.
MIN_SAMPLES = {"intraday": 60, "swing": 18, "short_term": 8, "long_term": 3}
BENCHMARKS = {"intraday": "fixture-intraday-passive", "swing": "fixture-swing-passive",
    "short_term": "fixture-short-passive", "long_term": "fixture-long-passive"}
HEX = re.compile(r"[a-f0-9]{64}")
IDENT = re.compile(r"FIXTURE_[A-Z0-9_]{1,40}")
MAX_BYTES = 64_000
NOTICE = "Fictional review only; no approved strategy, promotion, signals or trading."
PACKAGE_FIELDS = {"schema","mode","compatibility","strategy_id","profile","horizon",
    "version","parent","created","expires","implementation_sha256","model","model_sha256",
    "config","config_sha256","evidence","evidence_sha256","package_sha256"}
REVIEW_FIELDS = {"package_sha256","version","as_of","reference","implementation_sha256",
    "decision","approval_granted","promotion_allowed","reasons","policy","intent"}


def exact(obj, fields):
    if not isinstance(obj,dict) or set(obj)!=set(fields):
        raise ValueError("unexpected contract fields")


def hash_ok(x):
    return isinstance(x,str) and HEX.fullmatch(x) is not None


def identity(x):
    if not isinstance(x,str) or not IDENT.fullmatch(x):
        raise ValueError("bounded fictional identifier required")
    return x


def day(x):
    if not isinstance(x,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",x):
        raise ValueError("ISO calendar date required")
    return date.fromisoformat(x)


def count(x, maximum=100_000):
    if type(x) is not int or not 0<=x<=maximum:
        raise ValueError("bounded integer count required")
    return x


def value(x):
    if not isinstance(x,str) or len(x)>32 or not re.fullmatch(r"-?\d+(?:\.\d{1,12})?",x):
        raise ValueError("bounded decimal string required")
    n=D(x)
    if abs(n)>100:raise ValueError("decimal exceeds fixture scope")
    return n


def local_implementation_sha256():
    # This is the contract implementation, not a validated executable model.
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def validate(package):
    exact(package,PACKAGE_FIELDS)
    if (type(package["schema"]) is not int or package["schema"]!=1 or package["mode"]!=MODE
        or package["compatibility"]!=COMPATIBILITY):
        raise PermissionError("only fictional compatible packages supported")
    identity(package["strategy_id"])
    profile=package["profile"];h=Horizon(package["horizon"])
    if profile not in ACTIVE:raise ValueError("active independent profile required")
    version=count(package["version"],1000)
    if version<1 or (package["parent"] is not None and not hash_ok(package["parent"])):
        raise ValueError("invalid version lineage")
    if (version==1)!=(package["parent"] is None):raise ValueError("parent/version mismatch")
    created=day(package["created"]);expires=day(package["expires"])
    if created>=expires or expires-created>timedelta(days=366):raise ValueError("invalid validity window")
    for k in ("implementation_sha256","model_sha256","config_sha256","evidence_sha256","package_sha256"):
        if not hash_ok(package[k]):raise ValueError("invalid digest")
    model=package["model"]
    exact(model,{"kind","weights"})
    if model["kind"]!="fixture-linear-contract" or not isinstance(model["weights"],list) or len(model["weights"])!=4:
        raise ValueError("only bounded non-executable fixture model descriptors")
    for v in model["weights"]:value(v)
    config=package["config"]
    exact(config,{"asset_class","horizon","intervals","leverage","shorting","external_ai","order_execution","central_risk_veto_required"})
    if (config["asset_class"]!="cash_equity" or config["horizon"]!=h.value
        or config["intervals"]!=list(INTERVALS[h]) or config["central_risk_veto_required"] is not True or any(config[k] is not False for k in ("leverage","shorting","external_ai","order_execution"))):
        raise PermissionError("configuration outside fixture cash-equity boundary")
    e=package["evidence"]
    exact(e,{"synthetic","plan_sha256","evaluator_sha256","cost_model_sha256","benchmark",
         "training_end","calibration_end","holdout_end","prospective_start","prospective_end",
         "independent_observations","training_n","calibration_n","holdout_n","prospective_n",
         "net_after_cost_tax","benchmark_excess","risk_adjusted_excess","stress_net","risk_breaches","challenger_trials","rejected_trials",
         "disjoint_holdout","independent_evaluator","multiple_testing_control","allocation_blend_validated"})
    if e["synthetic"] is not True:raise PermissionError("real evidence is unsupported")
    if e["benchmark"]!=BENCHMARKS[h.value]:raise ValueError("wrong horizon benchmark")
    for k in ("plan_sha256","evaluator_sha256","cost_model_sha256"):
        if not hash_ok(e[k]):raise ValueError("invalid evidence reference")
    dates=[day(e[k]) for k in ("training_end","calibration_end","holdout_end","prospective_start","prospective_end")]
    if not dates[0]<dates[1]<dates[2]<dates[3]<=dates[4]<=created:
        raise ValueError("overlapping or future evidence chronology")
    for k in ("independent_observations","training_n","calibration_n","holdout_n","prospective_n",
              "risk_breaches","challenger_trials","rejected_trials"):count(e[k])
    if e["independent_observations"]>e["prospective_n"] or e["rejected_trials"]>e["challenger_trials"]:
        raise ValueError("inconsistent evidence counts")
    for k in ("net_after_cost_tax","benchmark_excess","risk_adjusted_excess","stress_net"):value(e[k])
    for k in ("disjoint_holdout","independent_evaluator","multiple_testing_control","allocation_blend_validated"):
        if type(e[k]) is not bool:raise ValueError("explicit fixture validation flags required")
    for name in ("model","config","evidence"):
        if package[name+"_sha256"]!=digest(package[name]):
            raise ValueError("component digest mismatch")
    if package["package_sha256"]!=digest({k:v for k,v in package.items() if k!="package_sha256"}):
        raise ValueError("package identity mismatch")
    if len(canonical(package).encode())>MAX_BYTES:raise ValueError("oversized package")
    return package


def three_months(start):
    year,month=divmod(start.year*12+start.month-1+3,12)
    month+=1
    return date(year,month,min(start.day,calendar.monthrange(year,month)[1]))


def evaluate(package, as_of, implementation_sha256, superseded=False):
    p=validate(package);e=p["evidence"];now=day(as_of)
    if not hash_ok(implementation_sha256):raise ValueError("invalid local implementation reference")
    reasons=["FICTIONAL_EVIDENCE_NOT_ELIGIBLE","REAL_VALIDATION_AND_OWNER_AUTH_UNAVAILABLE"]
    if superseded:reasons.append("SUPERSEDED_VERSION")
    if p["implementation_sha256"]!=implementation_sha256:reasons.append("IMPLEMENTATION_MISMATCH")
    if now<day(p["created"]):reasons.append("NOT_YET_ISSUED")
    if now>=day(p["expires"]):reasons.append("EXPIRED_PACKAGE")
    if day(e["prospective_end"])<three_months(day(e["prospective_start"])):
        reasons.append("PROSPECTIVE_WINDOW_TOO_SHORT")
    if e["independent_observations"]<MIN_SAMPLES[p["horizon"]]:
        reasons.append("INSUFFICIENT_INDEPENDENT_OBSERVATIONS")
    if min(e["training_n"],e["calibration_n"],e["holdout_n"])<1:reasons.append("MISSING_HISTORICAL_FOLD")
    if value(e["net_after_cost_tax"])<=0:reasons.append("NONPOSITIVE_NET")
    if value(e["benchmark_excess"])<=0:reasons.append("NO_BENCHMARK_EXCESS")
    if value(e["risk_adjusted_excess"])<=0:reasons.append("NO_RISK_ADJUSTED_EXCESS")
    if value(e["stress_net"])<0:reasons.append("STRESS_LOSS")
    if e["risk_breaches"]>0:reasons.append("RISK_BREACH")
    if e["challenger_trials"]<1:reasons.append("NO_CHALLENGER_EVIDENCE")
    for field,reason in (("disjoint_holdout","HOLDOUT_NOT_VERIFIED"),("independent_evaluator","NO_INDEPENDENT_EVALUATOR"),
                        ("multiple_testing_control","NO_MULTIPLE_TEST_CONTROL"),("allocation_blend_validated","BLEND_NOT_VALIDATED")):
        if not e[field]:reasons.append(reason)
    return reasons


def seal(package):
    """Create a digest-bound fixture package; never infer owner approval."""
    p={k:v for k,v in package.items() if k!="package_sha256"}
    for name in ("model","config","evidence"):
        p[name+"_sha256"]=digest(p[name])
    p["package_sha256"]=digest(p)
    return validate(p)


def fixture(profile="bheema",horizon=Horizon.SWING,version=1,parent=None):
    h=Horizon(horizon)
    # Explicit illustrative deficient evidence, not measured strategy performance.
    return seal({"schema":1,"mode":MODE,"compatibility":COMPATIBILITY,
        "strategy_id":"FIXTURE_LINEAR","profile":profile,"horizon":h.value,
        "version":version,"parent":parent,"created":"2026-01-05","expires":"2026-07-05",
        "implementation_sha256":local_implementation_sha256(),
        "model":{"kind":"fixture-linear-contract","weights":["0.1","0.2","0.3","0.4"]},
        "config":{"asset_class":"cash_equity","horizon":h.value,"intervals":list(INTERVALS[h]),
            "leverage":False,"shorting":False,"external_ai":False,"order_execution":False,"central_risk_veto_required":True},
        "evidence":{"synthetic":True,"plan_sha256":digest(("fixture-plan",h.value)),
            "evaluator_sha256":digest("fixture-evaluator"),"cost_model_sha256":digest(("fixture-cost",h.value)),
            "benchmark":BENCHMARKS[h.value],"training_end":"2025-06-01","calibration_end":"2025-08-01",
            "holdout_end":"2025-10-01","prospective_start":"2025-10-02","prospective_end":"2025-10-03",
            "independent_observations":0,"training_n":18,"calibration_n":12,"holdout_n":12,"prospective_n":0,
            "net_after_cost_tax":"0","benchmark_excess":"0","risk_adjusted_excess":"0","stress_net":"0","risk_breaches":0,
            "challenger_trials":0,"rejected_trials":0,"disjoint_holdout":False,"independent_evaluator":False,
            "multiple_testing_control":False,"allocation_blend_validated":False}})


class Catalog:
    """Separate append-only fixture registry. The default ready list is empty."""
    def __init__(self, root):
        self.path=Path(root)/"fixture-strategy-catalog.sqlite3"

    def _load(self,j):
        old=rows(j);packages={};lineage={};reviews=[];seen=set()
        for _,kind,event,_ in old:
            if kind=="package_registered":
                p=validate(event);key=p["package_sha256"]
                ident=(p["profile"],p["horizon"],p["strategy_id"])
                latest=lineage.get(ident)
                if key in packages or (latest is None and p["version"]!=1):
                    raise ValueError("invalid package registry lineage")
                if latest and (p["parent"]!=latest["package_sha256"] or p["version"]!=latest["version"]+1 or day(p["created"])<day(latest["created"])):
                    raise ValueError("invalid version succession")
                packages[key]=p;lineage[ident]=p
            elif kind=="approval_review_denied":
                exact(event,REVIEW_FIELDS)
                key=event["package_sha256"];p=packages.get(key)
                ref=identity(event["reference"])
                if (p is None or event["version"]!=p["version"] or type(event["version"]) is not int
                    or ref in seen or event["policy"]!=POLICY or event["intent"]!="FICTIONAL_APPROVAL_REHEARSAL"
                    or event["decision"]!="DENIED" or event["approval_granted"] is not False
                    or event["promotion_allowed"] is not False
                    or event["reasons"]!=evaluate(p,event["as_of"],event["implementation_sha256"],
                        lineage[(p["profile"],p["horizon"],p["strategy_id"])]["package_sha256"]!=key)):
                    raise ValueError("invalid approval rejection record")
                seen.add(ref);reviews.append(event)
            else:raise ValueError("foreign journal event")
        return old,packages,lineage,reviews,seen

    def _write(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        return Journal(self.path)

    def register(self,p):
        p=validate(json.loads(canonical(p)))
        if p["implementation_sha256"]!=local_implementation_sha256():
            raise ValueError("not compatible with current reviewed contract")
        j=self._write()
        try:
            old,packages,lineage,_,_=self._load(j)
            key=p["package_sha256"]
            if key in packages:return key
            latest=lineage.get((p["profile"],p["horizon"],p["strategy_id"]))
            if latest is None:
                if p["version"]!=1:raise ValueError("missing first package")
            elif (p["version"]!=latest["version"]+1 or p["parent"]!=latest["package_sha256"]
                  or day(p["created"])<day(latest["created"])):
                raise ValueError("prior version remains immutable; explicit successor required")
            append(j,"package_registered",p,old)
            return key
        finally:j.close()

    def review(self,key,version,as_of,reference):
        if not hash_ok(key) or type(version) is not int:raise ValueError("exact package and version required")
        identity(reference);day(as_of)
        if not self.path.is_file():raise ValueError("package not registered")
        j=self._write()
        try:
            old,packages,lineage,reviews,seen=self._load(j);p=packages.get(key)
            if p is None or p["version"]!=version:raise ValueError("unknown or mismatched version")
            if reference in seen:
                existing=next(x for x in reviews if x["reference"]==reference)
                if (existing["package_sha256"],existing["version"],existing["as_of"])!=(key,version,as_of):
                    raise ValueError("approval reference already used")
                return existing
            implementation=local_implementation_sha256()
            superseded=lineage[(p["profile"],p["horizon"],p["strategy_id"])]["package_sha256"]!=key
            event={"package_sha256":key,"version":version,"as_of":as_of,"reference":reference,
                "implementation_sha256":implementation,"decision":"DENIED","approval_granted":False,
                "promotion_allowed":False,"reasons":evaluate(p,as_of,implementation,superseded),
                "policy":POLICY,"intent":"FICTIONAL_APPROVAL_REHEARSAL"}
            append(j,"approval_review_denied",event,old)
            return event
        finally:j.close()

    def status(self,details=False):
        # Opening the catalog view never creates or changes its journal.
        result={"mode":MODE,"actual_data":False,"notice":NOTICE,"ready_for_approval":[],
            "approved":[],"registered":0,"refused_reviews":0}
        if not self.path.is_file():
            if details:result.update({"research_packages":[],"review_history":[]})
            return result
        j=Journal.__new__(Journal)
        j.db=sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True)
        try:
            j.db.execute("BEGIN")
            _,packages,_,reviews,_=self._load(j)
        finally:j.close()
        result.update(registered=len(packages),refused_reviews=len(reviews))
        if details:
            result.update(research_packages=[{k:p[k] for k in ("package_sha256","profile","horizon","strategy_id","version","parent","expires")} for p in packages.values()],
                          review_history=reviews)
        return result


def run_fixture(root):
    c=Catalog(root)
    for profile in ACTIVE:
        for h in Horizon:
            p=fixture(profile,h)
            key=c.register(p)
            c.review(key,1,"2026-01-05",f"FIXTURE_{profile.upper()}_{h.value.upper()}")
    return c.status(details=True)
