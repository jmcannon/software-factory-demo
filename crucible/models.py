"""Dataclasses for every entity. Times are float days relative to DEMO_TODAY (0 = today, -31 = 31 days ago)."""
from dataclasses import dataclass, field
from datetime import datetime

DEMO_TODAY = datetime(2026, 12, 10, 9, 0)
FATES = ["clean", "reworked", "perf_regression", "reverted", "incident"]  # best to worst
BAD = {"reworked", "perf_regression", "reverted", "incident"}


@dataclass
class Service:
    id: str
    tier: str                    # critical / standard / low
    team: str
    deps: list
    p95: float                   # baseline p95 latency (ms)
    kpi: str                     # business KPI name
    kpi_base: float
    traffic: float               # share of request traffic
    kind: str = "service"        # or "library"


@dataclass
class Author:
    id: str
    name: str
    kind: str                    # agent / human
    color: str
    model: str = ""
    specialty: str = ""
    cost_per_1k: float = 0.0


@dataclass
class Finding:
    file: str
    line: int
    severity: str                # low / medium / high
    message: str
    dismissed_by: str = ""


@dataclass
class EvalResult:
    evaluator: str
    status: str                  # pass / warn / fail
    score: float                 # 0..1, higher is safer
    signal: float                # contribution to the risk logit
    findings: list
    duration_s: float
    cost: float
    detail: dict = field(default_factory=dict)


@dataclass
class GateDecision:
    p_bad: float
    band: tuple
    decision: str                # auto_merge / human_review / block
    rule: str
    explanation: str
    version: str
    raw_logit: float = 0.0


@dataclass
class KpiDelta:
    metric: str
    delta: float
    lo: float
    hi: float
    unit: str
    good_when: str               # "down" or "up"

    @property
    def significant(self):
        return self.lo > 0 or self.hi < 0


@dataclass
class Fate:
    label: str
    days_to_label: float
    incident: str = ""
    kpis: list = field(default_factory=list)

    def observed(self, merged, today=0.0):
        """What we know as of `today`: the label once it has happened, otherwise 'pending'."""
        return self.label if merged + self.days_to_label <= today else "pending"


@dataclass
class Change:
    id: str
    title: str
    author: str
    services: list
    affected: list               # services plus their dependents
    tier: str
    area: str
    files: list
    added: int
    removed: int
    coverage_delta: float
    complexity_delta: float
    created: float
    merged: float
    true_risk: float             # hidden: never sent to the UI
    latent: dict                 # hidden: feature logit and unobservable risk
    tokens: int = 0
    gen_cost: float = 0.0
    trust: int = -1              # author's trust level at merge (-1 for humans)
    evals: list = field(default_factory=list)
    gate: GateDecision = None
    deployment: dict = None
    fate: Fate = None
    blocked_by: str = ""         # rule that blocked an earlier attempt, e.g. REG-097
    stage: str = ""              # for in-flight changes on the factory floor

    @property
    def lines(self):
        return self.added + self.removed

    @property
    def eval_cost(self):
        return sum(e.cost for e in self.evals)


@dataclass
class Incident:
    id: str
    sev: int
    service: str
    opened: float
    resolved: float
    change: str
    summary: str
    area: str


@dataclass
class RegressionEval:
    id: str
    incident: str
    service: str
    area: str
    description: str
    trace: list
    created_by: str
    created: float
    runs: list = field(default_factory=list)   # (change_id, passed)


@dataclass
class TrustEvent:
    author: str
    service: str
    from_level: int
    to_level: int
    day: float
    reason: str
    evidence: dict
