"""Fixture-only, precommitted case review and bounded correction journal.

No model invocation, real data, orders or promotion. The two role labels are
test doubles, not proof of independent real AI reasoning. Only opaque synthetic
artifact fingerprints enter this journal.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
import json
import re
from .contracts import Horizon, aware, canonical, digest
from .journal import Journal, GENESIS
from .forecast_research import ACTIVE, dataset, fit_and_forecast
from .runner import lease

POLICY = "fictional-review-v1:ceil10%-separate-routine-and-reject-pools:max2-attempts"
CHECKS = ("source", "chronology", "quality", "risk")
STAGES = ("primary-1", "sol-1", "primary-2", "sol-2")

class Disposition(StrEnum):
    FINAL = "final_candidate"
    ROUTINE = "routine_success"
    UNCERTAIN = "uncertain"
    FALSE_REJECT = "potential_false_reject"
    REJECT = "ordinary_reject"

MANDATORY = {Disposition.FINAL, Disposition.UNCERTAIN, Disposition.FALSE_REJECT}

def sha(x):
    if not isinstance(x, str) or re.fullmatch("[a-f0-9]{64}", x) is None:
        raise ValueError("exact SHA-256 fingerprint required")
    return x

def time_value(x):
    if not isinstance(x, str):
        raise ValueError("timestamp string required")
    t = datetime.fromisoformat(x)
    aware(t)
    return t

def plain(obj):
    return json.loads(canonical(obj))

def exact(row, keys):
    if type(row) is not dict or set(row) != set(keys):
        raise ValueError("unexpected review fields")

@dataclass(frozen=True, slots=True)
class Case:
    profile: str
    target: str
    horizon: Horizon
    model_version: str
    evidence: str
    issued: datetime
    deadline: datetime
    objective: tuple[bool, ...]
    priority: str = "routine"

    def __post_init__(self):
        if self.profile not in ACTIVE or not isinstance(self.horizon, Horizon):
            raise ValueError("active profile and horizon required")
        if not isinstance(self.target, str) or not re.fullmatch(r"FIXTURE_[A-Z0-9]{1,20}", self.target):
            raise PermissionError("fictional target only")
        if not isinstance(self.model_version, str) or not re.fullmatch(r"(?:fixture|ridge)-[a-z0-9-]{1,64}", self.model_version):
            raise ValueError("fixture model version required")
        sha(self.evidence)
        aware(self.issued)
        aware(self.deadline)
        bound = timedelta(minutes=10 if self.horizon == Horizon.INTRADAY else 120)
        if not timedelta(0) < self.deadline-self.issued <= bound:
            raise ValueError("invalid horizon deadline")
        if type(self.objective) is not tuple or len(self.objective) != len(CHECKS) or any(type(b) is not bool for b in self.objective):
            raise ValueError("all typed objective checks required")
        if self.priority not in ("routine","candidate","uncertain","potential_false_reject"):
            raise ValueError("invalid objective-derived review priority")

    @property
    def key(self):
        return digest((self.profile, self.target, self.horizon))

    @property
    def fingerprint(self):
        return digest(self)

    @property
    def vetoes(self):
        return [n for n,b in zip(CHECKS,self.objective) if not b]

    @classmethod
    def parse(cls, row):
        exact(row, ("profile","target","horizon","model_version","evidence","issued","deadline","objective","priority"))
        if type(row["objective"]) is not list:
            raise ValueError("objective check list required")
        return cls(row["profile"],row["target"],Horizon(row["horizon"]),row["model_version"],row["evidence"],
                   time_value(row["issued"]),time_value(row["deadline"]),tuple(row["objective"]),row["priority"])

@dataclass(frozen=True, slots=True)
class Primary:
    case: str
    case_digest: str
    attempt: int
    prior_review: str | None
    artifact: str
    disposition: Disposition
    at: datetime
    role: str = "fixture-luna"

    def __post_init__(self):
        for x in (self.case,self.case_digest,self.artifact): sha(x)
        if self.prior_review is not None: sha(self.prior_review)
        if type(self.attempt) is not int or self.attempt not in (1,2) or self.role != "fixture-luna" or not isinstance(self.disposition,Disposition):
            raise ValueError("invalid fictional primary")
        aware(self.at)

    @property
    def fingerprint(self):
        return digest(self)

    @classmethod
    def parse(cls,row):
        exact(row,("case","case_digest","attempt","prior_review","artifact","disposition","at","role"))
        return cls(row["case"],row["case_digest"],row["attempt"],row["prior_review"],row["artifact"],
                   Disposition(row["disposition"]),time_value(row["at"]),row["role"])

@dataclass(frozen=True, slots=True)
class Review:
    case: str
    primary_digest: str
    artifact: str
    agree: bool
    at: datetime
    role: str = "fixture-sol"

    def __post_init__(self):
        for x in (self.case,self.primary_digest,self.artifact): sha(x)
        if type(self.agree) is not bool or self.role != "fixture-sol":
            raise ValueError("invalid fictional reviewer")
        aware(self.at)

    @property
    def fingerprint(self):
        return digest(self)

    @classmethod
    def parse(cls,row):
        exact(row,("case","primary_digest","artifact","agree","at","role"))
        return cls(row["case"],row["primary_digest"],row["artifact"],row["agree"],time_value(row["at"]),row["role"])

def roster(cases, seed):
    sha(seed)
    if not isinstance(cases,(tuple,list)) or not cases or any(type(c) is not Case for c in cases):
        raise ValueError("complete typed fictional roster required")
    if len({c.key for c in cases}) != len(cases):
        raise ValueError("duplicate profile/target/horizon")
    return {"policy":POLICY,"seed":seed,"checks":list(CHECKS),
            "cases":[plain(c) for c in sorted(cases,key=lambda c:c.key)]}

def index_records(rows, parser):
    if type(rows) is not list:
        raise ValueError("phase requires list")
    parsed = [parser(row) for row in rows]
    result = {item.case:item for item in parsed}
    if len(result) != len(parsed):
        raise ValueError("duplicate case result")
    if rows != [plain(result[k]) for k in sorted(result)]:
        raise ValueError("noncanonical phase records")
    return result

class State:
    def __init__(self, spec):
        exact(spec,("policy","seed","checks","cases"))
        if type(spec["cases"]) is not list:
            raise ValueError("invalid roster")
        cases = [Case.parse(r) for r in spec["cases"]]
        if spec != roster(cases,spec["seed"]):
            raise ValueError("noncanonical or unknown precommit policy")
        self.spec = spec
        self.cases = {c.key:c for c in cases}
        self.history = {}
        self.p = {}
        self.r = {}
        self.required = {}
        self.pool_counts = []
        self.issues = {}

    def _primary_issue(self, k, p, attempt):
        c = self.cases[k]
        if p.case_digest != c.fingerprint:
            return "case_digest_mismatch"
        if p.attempt != attempt:
            return "attempt_mismatch"
        if not c.issued <= p.at <= c.deadline:
            return "outside_case_deadline"
        if attempt == 1:
            return "unexpected_prior_review" if p.prior_review is not None else None
        prior = self.r[1].get(k)
        first = self.p[1][k]
        if prior is None or p.prior_review != prior.fingerprint:
            return "prior_review_digest_mismatch"
        if p.at <= prior.at:
            return "correction_not_after_review"
        if p.artifact in (first.artifact,prior.artifact):
            return "reused_artifact"
        return None

    def _review_issue(self,k,r,attempt):
        p = self.p[attempt].get(k)
        if p is None:
            return "no_valid_primary"
        if r.primary_digest != p.fingerprint:
            return "primary_digest_mismatch"
        if not p.at <= r.at <= self.cases[k].deadline:
            return "outside_review_deadline"
        if r.artifact == p.artifact or (attempt==2 and r.artifact in (self.p[1][k].artifact,self.r[1][k].artifact)):
            return "reused_artifact"
        return None

    def _select(self):
        selected = {k:"roster:"+c.priority for k,c in self.cases.items() if c.priority!="routine"}
        for k,p in self.p[1].items():
            if p.disposition in MANDATORY:
                selected.setdefault(k,"mandatory:"+p.disposition.value)
        pools = {}
        for k,p in self.p[1].items():
            if k not in selected and p.disposition in (Disposition.ROUTINE,Disposition.REJECT):
                c = self.cases[k]
                pools.setdefault((c.profile,c.horizon,p.disposition),[]).append(k)
        for (profile,horizon,kind),keys in sorted(pools.items()):
            ordered = sorted(keys,key=lambda k:(digest((self.spec["seed"],profile,horizon,kind,k)),k))
            n = (len(keys)+9)//10
            selected.update({k:"sample:"+kind.value for k in ordered[:n]})
            self.pool_counts.append({"profile":profile,"horizon":horizon,"pool":kind,"size":len(keys),"required":n})
        return selected

    def advance(self, stage, rows):
        if len(self.history)>=len(STAGES) or stage != STAGES[len(self.history)]:
            raise ValueError("phase out of order")
        attempt = int(stage[-1])
        if stage.startswith("primary"):
            records = index_records(rows,Primary.parse)
            expected = set(self.cases) if attempt==1 else {k for k,r in self.r[1].items() if not r.agree}
            if not set(records) <= expected:
                raise ValueError("foreign or unexpected primary result")
            issues = {k:self._primary_issue(k,p,attempt) for k,p in records.items()}
            valid = {k:p for k,p in records.items() if issues[k] is None}
            self.p[attempt] = valid
            self.required[attempt] = self._select() if attempt==1 else {k:"corrected" for k in expected}
        else:
            records = index_records(rows,Review.parse)
            expected = set(self.required[attempt])
            if not set(records) <= expected:
                raise ValueError("foreign or unexpected reviewer result")
            issues = {k:self._review_issue(k,r,attempt) for k,r in records.items()}
            valid = {k:r for k,r in records.items() if issues[k] is None}
            self.r[attempt] = valid
        self.issues[stage] = {k:issues.get(k,"missing_required_result") for k in expected if k not in valid}
        self.history[stage] = rows

    def summary(self):
        done = len(self.history)==len(STAGES)
        by_case = []
        submitted = {s:{row["case"] for row in self.history.get(s,[])} for s in STAGES}
        for k,c in sorted(self.cases.items()):
            p1 = self.p.get(1,{}).get(k)
            r1 = self.r.get(1,{}).get(k)
            p2 = self.p.get(2,{}).get(k)
            r2 = self.r.get(2,{}).get(k)
            reasons = [self.required[a][k] for a in (1,2) if k in self.required.get(a,{})]
            final = p2 if p2 else p1
            if not done: status = "pending"
            elif c.vetoes: status = "objective_veto"
            elif p1 is None: status = "missing_or_invalid_primary"
            elif k in self.required[1] and r1 is None: status = "missing_or_invalid_review"
            elif r1 is not None and not r1.agree:
                if p2 is None: status = "missing_or_invalid_correction"
                elif r2 is None: status = "missing_or_invalid_rereview"
                elif not r2.agree: status = "unresolved_after_two_attempts"
                else: status = self._agreed(p2, True)
            else: status = self._agreed(p1,r1 is not None)
            by_case.append({"case":k,"profile":c.profile,"target":c.target,"horizon":c.horizon,"status":status,
              "objective_vetoes":c.vetoes,"review_reasons":reasons,"final_disposition":final.disposition if final else None,
              "primary_attempts":sum(k in submitted[s] for s in ("primary-1","primary-2")),
              "valid_primary":sum(k in self.p.get(a,{}) for a in (1,2)),
              "valid_review":sum(k in self.r.get(a,{}) for a in (1,2)),
              "phase_issues":{s:self.issues[s][k] for s in self.history if k in self.issues[s]},
              "phase_findings":{s:("valid" if k in (self.p if s.startswith("primary") else self.r).get(int(s[-1]),{})
                else "invalid" if k in submitted[s] else "not_submitted") for s in self.history}})
        return {"mode":"FICTIONAL_REVIEW_PROTOCOL","actual_data":False,"model_calls":0,"promotion_allowed":False,
          "policy":POLICY,"roster_digest":digest(self.spec),"phase":len(self.history),"complete":done,
          "cases":len(by_case),"required_reviews":sum(len(v) for v in self.required.values()),
          "valid_reviews":sum(len(v) for v in self.r.values()),"pools":self.pool_counts,"results":by_case,
          "fixture_reviewed_candidates":sum(x["status"]=="fixture_candidate_reviewed" for x in by_case),
          "real_approvals":0}

    @staticmethod
    def _agreed(p, reviewed):
        if p.disposition==Disposition.FINAL:
            return "fixture_candidate_reviewed" if reviewed else "missing_or_invalid_review"
        if p.disposition in (Disposition.UNCERTAIN,Disposition.FALSE_REJECT):
            return "unresolved_uncertainty"
        return "fixture_routine" if p.disposition==Disposition.ROUTINE else "fixture_rejected"

class Cycle:
    """One sealed roster per private fixture journal. Replay all phases before use."""
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root/"fixture-review.sqlite3"

    def _read(self,j):
        if not j.verify():
            raise ValueError("review journal integrity failure")
        rows = list(j.db.execute("SELECT kind,payload,hash FROM journal ORDER BY seq"))
        if not rows:
            return None, GENESIS
        if rows[0][0]!="roster":
            raise ValueError("review roster missing")
        state = State(json.loads(rows[0][1]))
        for kind,payload,_ in rows[1:]:
            state.advance(kind,json.loads(payload))
        return state,rows[-1][2]

    def begin(self,cases,seed):
        spec = roster(cases,seed)
        self.root.mkdir(parents=True,exist_ok=True)
        with lease(self.root/"fixture-review.lock"):
            j = Journal(self.path)
            try:
                state,head = self._read(j)
                if state is None:
                    j.append("roster",spec,expected_prev=head)
                elif spec!=state.spec:
                    raise ValueError("different sealed roster or policy")
            finally: j.close()

    def commit(self,stage,results):
        if stage not in STAGES:
            raise ValueError("unknown review phase")
        cls = Primary if stage.startswith("primary") else Review
        if not isinstance(results,(list,tuple)) or any(type(x) is not cls for x in results):
            raise ValueError("typed fictional review results required")
        rows = [plain(x) for x in sorted(results,key=lambda x:x.case)]
        with lease(self.root/"fixture-review.lock"):
            j = Journal(self.path)
            try:
                state,head = self._read(j)
                if state is None: raise ValueError("review roster not sealed")
                if stage in state.history:
                    if state.history[stage]!=rows: raise ValueError("immutable review phase")
                    return
                state.advance(stage,rows)
                j.append(stage,rows,expected_prev=head)
            finally: j.close()

    def state(self):
        if not self.path.is_file(): raise ValueError("review journal missing")
        with lease(self.root/"fixture-review.lock"):
            j = Journal(self.path)
            try:
                state,_ = self._read(j)
                if state is None: raise ValueError("review roster not sealed")
                return state
            finally: j.close()

def run_fixture(root, target_count=3):
    """Fit the existing toy model, seal a complete roster, exercise role doubles.

    Separately labelled QA cases provide the routine, uncertainty and correction
    paths even when the fitted shortlist contains none. Never change a forecast
    or call a provider; all candidate counts remain fictional.
    """
    if type(target_count) is not int or not 1<=target_count<=20:
        raise ValueError("bounded fictional research universe 1–20")
    cases = []
    labels = {}
    for h in Horizon:
        for i in range(target_count):
            hist,current,_ = dataset(f"FIXTURE_R{i:03d}",h)
            for profile in ACTIVE:
                f,m = fit_and_forecast(profile,hist,current)
                quality = m["shortlisted"]  # entire predeclared numerical gate, including direction
                c = Case(profile,f.target,h,f.model_version,digest((f,m)),f.issued,
                         f.issued+timedelta(minutes=10 if h==Horizon.INTRADAY else 120),
                         (True,True,quality,True),"candidate" if m["shortlisted"] else "routine")
                cases.append(c)
                labels[c.key] = Disposition.FINAL if m["shortlisted"] else Disposition.REJECT
        for profile in ACTIVE:
            # Explicit QA fixtures, not numerical model results.
            for i,kind in enumerate((Disposition.ROUTINE,Disposition.UNCERTAIN,Disposition.FALSE_REJECT)):
                c = Case(profile,f"FIXTURE_QA{i}",h,"fixture-review-qa",digest((profile,h,kind,"qa")),current.issued,
                         current.issued+timedelta(minutes=10 if h==Horizon.INTRADAY else 120),(True,True,True,True),kind.value if kind!=Disposition.ROUTINE else "routine")
                cases.append(c)
                labels[c.key] = kind
    cycle=Cycle(root)
    cycle.begin(cases,digest(("fixture","precommitted-seed",target_count)))
    initial = [Primary(c.key,c.fingerprint,1,None,digest(("primary",c.key,1)),
                       labels[c.key],c.issued+timedelta(seconds=60)) for c in cases]
    cycle.commit("primary-1",initial)
    state=cycle.state()
    first = [Review(k,state.p[1][k].fingerprint,digest(("sol",k,1)),
                    state.p[1][k].disposition!=Disposition.FALSE_REJECT,
                    state.p[1][k].at+timedelta(seconds=60)) for k in state.required[1]]
    cycle.commit("sol-1",first)
    state=cycle.state()
    corrected = [Primary(k,state.cases[k].fingerprint,2,r.fingerprint,digest(("primary",k,2)),
                         Disposition.UNCERTAIN,r.at+timedelta(seconds=60))
                 for k,r in state.r[1].items() if not r.agree]
    cycle.commit("primary-2",corrected)
    state=cycle.state()
    second = [Review(k,state.p[2][k].fingerprint,digest(("sol",k,2)),False,p.at+timedelta(seconds=60))
              for k,p in state.p[2].items()]
    cycle.commit("sol-2",second)
    return cycle.state().summary()
