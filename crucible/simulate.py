"""Seeded world generator: 180 days of history from SEED, plus the scripted hero storyline on top."""
import math
import random
from pathlib import Path

import yaml

from . import calibration, regression, trust
from .evals import postmerge, premerge
from .models import Author, Change, Fate, Finding, Incident, RegressionEval, Service

SEED = 42
CONFIG = yaml.safe_load((Path(__file__).resolve().parent.parent / "factory.yaml").read_text())
TIER_RANK = {"low": 0, "standard": 1, "critical": 2}
V2_CUTOVER = -90

SERVICES = [
    Service("checkout-api", "critical", "Checkout", ["payments-svc", "shared-http-client"], 180, "conversion", 3.2, 0.30),
    Service("payments-svc", "critical", "Payments", ["shared-http-client"], 120, "auth_success", 97.5, 0.25),
    Service("search-svc", "standard", "Discovery", [], 90, "click_through", 18.0, 0.20),
    Service("web-frontend", "standard", "Web", ["checkout-api", "search-svc"], 250, "conversion", 3.2, 0.20),
    Service("notifications", "low", "Platform", [], 60, "delivery_rate", 99.1, 0.05),
    Service("shared-http-client", "critical", "Platform", [], 0, "", 0, 0.0, kind="library"),  # tier = its dependents'
]
AREAS = {
    "checkout-api": ["cart", "pricing", "tax", "session"],
    "payments-svc": ["ledger", "refunds", "capture", "webhooks"],
    "search-svc": ["cache", "ranking", "indexing", "query-parser"],
    "web-frontend": ["checkout-ui", "nav", "a11y", "bundle"],
    "notifications": ["email", "push", "templates"],
    "shared-http-client": ["timeouts", "pooling", "tls"],
}
AGENTS = [
    Author("agent:atlas", "Atlas", "agent", "#338ced", "frontier-large", "Refactors", 0.012),
    Author("agent:forge", "Forge", "agent", "#e76624", "frontier-large", "Backend features", 0.015),
    Author("agent:quill", "Quill", "agent", "#00a888", "frontier-medium", "Front-end", 0.006),
    Author("agent:patch", "Patch", "agent", "#d28e05", "fast-small", "Dependency and security bumps", 0.002),
]
HUMANS = ["Priya Raman", "Dana Whitfield", "Marcus Lee", "Sofia Alvarez", "Tom Becker", "Aiko Tanaka",
          "Omar Haddad", "Grace Kim", "Luca Romano", "Nina Petrova", "Sam Okafor", "Elena Ruiz"]
ALL = {s.id: 1 for s in SERVICES}
# author -> (pick weight, service weights, log-lines mean, base skill, title verbs)
PROFILE = {
    "agent:atlas": (0.42, {**ALL, "notifications": 0.5}, 5.0, -0.15, ["Refactor", "Extract", "Simplify", "Consolidate"]),
    "agent:forge": (0.25, {"payments-svc": 4, "checkout-api": 3, "search-svc": 2, "notifications": 1}, 4.6, 0.0, ["Add", "Implement", "Support"]),
    "agent:quill": (0.20, {"web-frontend": 8, "checkout-api": 1, "search-svc": 1}, 4.3, 0.05, ["Polish", "Rework", "Update"]),
    "agent:patch": (0.13, ALL, 2.6, 0.9, ["Bump"]),
    "human": (0, {**ALL, "shared-http-client": 0.4}, 4.2, 0.1, ["Fix", "Add", "Improve", "Tune", "Clean up"]),
}
SKILL_BONUS = {("agent:forge", "payments-svc"): 1.0, ("agent:atlas", "payments-svc"): 0.5}
NOUNS = ["handling", "validation", "client", "module", "flow", "config", "error paths", "metrics"]
WORDS = ["handler", "service", "client", "models", "utils", "config", "api", "worker", "store", "views"]
EXT = {"web-frontend": "tsx", "search-svc": "go", "notifications": "ts"}
LIBS = ["requests", "protobuf", "grpcio", "react", "lodash", "openssl", "jackson-databind", "urllib3"]
BAD_MIX = {"reworked": 0.36, "perf_regression": 0.27, "reverted": 0.23, "incident": 0.14}
BAD_DAYS = {"reworked": (2, 14), "perf_regression": (0.1, 5), "reverted": (0.05, 7), "incident": (0.05, 12)}
B0 = -2.25


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def affected(services):
    """Grid services a change can break: a library change lands on everything that depends on it."""
    out = []
    for s in services:
        out += [d.id for d in SERVICES if s in d.deps and d.kind == "service"] if s == "shared-http-client" else [s]
    return sorted(set(out))


def make_change(rng, cid, author, day, merged, skill, prof, services=None, area=None):
    w = prof[1]
    services = services or [rng.choices(list(w), list(w.values()))[0]]
    if len(services) == 1 and rng.random() < 0.15:
        services.append(rng.choice([s for s in w if s not in services]))
    aff = affected(services)
    tier = max((s.tier for s in SERVICES if s.id in aff), key=TIER_RANK.get)
    area = area or rng.choice(AREAS[services[0]])
    patch = author.id == "agent:patch"
    lines = max(3, int(rng.lognormvariate(prof[2], 0.8)))
    added = int(lines * rng.uniform(0.45, 0.85))
    cov = 0.0 if patch else round(rng.gauss(0.3, 1.8), 1)
    cx = round(rng.gauss(0, 0.5) if patch else rng.gauss(-1.5 if author.id == "agent:atlas" else 1.5, 3.5), 1)
    zf = 0.6 * math.log1p(lines / 40) + 0.45 * (len(aff) - 1) + 0.35 * (tier == "critical") - 0.08 * cov + 0.05 * cx
    zh = rng.gauss(0, 0.75)
    verb = rng.choice(prof[4])
    title = (f"Bump {rng.choice(LIBS)} to {rng.randint(1, 9)}.{rng.randint(0, 30)}.{rng.randint(0, 9)} in {services[0]}" if patch
             else f"{verb} {area} {rng.choice(NOUNS)}")
    files = sorted({f"{services[0]}/{area}/{rng.choice(WORDS)}.{EXT.get(services[0], 'py')}" for _ in range(min(8, 1 + lines // 80))})
    tokens = int(lines * rng.uniform(300, 900) + rng.uniform(5e3, 2e4)) if author.kind == "agent" else int(rng.uniform(0, 15e3))
    rate = author.cost_per_1k or 0.004
    return Change(cid, title, author.id, services, aff, tier, area, files, added, lines - added, cov, cx,
                  round(merged - (rng.lognormvariate(-1.6, 0.6) if author.kind == "agent" else rng.lognormvariate(-0.2, 0.7)), 3),
                  round(merged, 3), sigmoid(B0 + zf - skill + zh), {"zf": zf, "zh": zh, "skill": skill},
                  tokens, round(tokens / 1000 * rate, 3))


def sample_fate(c, rng):
    if rng.random() >= c.true_risk:
        return Fate("clean", 30.0)
    w = dict(BAD_MIX, incident=BAD_MIX["incident"] * (1.4 if c.tier == "critical" else 1))
    label = rng.choices(list(w), list(w.values()))[0]
    return Fate(label, round(rng.uniform(*BAD_DAYS[label]), 2))


class World:
    def __init__(self, seed=SEED):
        rng = self.rng = random.Random(seed)
        self.seed, self.cfg = seed, CONFIG
        self.services = {s.id: s for s in SERVICES}
        humans = [Author(f"u:{n.split()[0].lower()}", n, "human", "#64748b") for i, n in enumerate(HUMANS)]
        self.authors = {a.id: a for a in AGENTS + humans}
        self.human_names = [a.name for a in humans]
        self.human_skill = {h.id: rng.gauss(0.1, 0.15) for h in humans}
        self.flaky = [{"name": f"{s}::{rng.choice(WORDS)}_{k}_test", "service": s, "flake": round(rng.uniform(0.05, 0.4), 2)}
                      for k in range(40) for s in [rng.choice(list(AREAS)[:5])]]
        self.changes = self._history()
        self.incidents, self.regs = [], []
        self._fates_and_incidents()
        self._heroes()
        self.changes.sort(key=lambda c: c.merged)
        self.by_id = {c.id: c for c in self.changes}
        self.inc_by_id = {i.id: i for i in self.incidents}
        self.trust_events, self.levels = trust.replay(self)
        self.inflight = self._inflight()
        self.hero = self._hero_live()
        for c in self.changes + self.inflight + [self.hero]:
            c.trust = trust.trust_for(self, c, c.merged)
            c.evals = premerge.run(c, self, random.Random(f"{seed}-{c.id}"))
        premerge.center(self)
        self.platt = calibration.fit(self)
        for c in self.changes + self.inflight + [self.hero]:
            premerge.gate(c, self)
            self.by_id[c.id] = c
            if c.gate.decision == "human_review" and c.merged < 0:   # reviewers saw the warnings and merged anyway
                rv = random.Random(f"{seed}-rv-{c.id}").choice([a.name for a in humans if a.id != c.author])
                for f in (f for e in c.evals for f in e.findings):
                    f.dismissed_by = rv
        self._hero_overrides()
        for c in self.changes:
            postmerge.deploy(c, self, random.Random(f"{seed}-d-{c.id}"))
        regression.record_runs(self)
        self.kpi_series = postmerge.kpi_series(self)

    def band(self, p):
        return calibration.band(self, p)

    # ---- random history -------------------------------------------------------------------
    def _history(self):
        rng, out = self.rng, []
        humans = [a for a in self.authors.values() if a.kind == "human"]
        for d in range(-180, 0):
            prog = (d + 180) / 180
            for _ in range(max(1, round(rng.gauss(5.8, 1.7)))):
                if rng.random() < 0.35 + 0.35 * prog:
                    a = rng.choices(AGENTS, [PROFILE[x.id][0] for x in AGENTS])[0]
                    prof, skill = PROFILE[a.id], PROFILE[a.id][3] + 0.45 * prog
                else:
                    a = rng.choice(humans)
                    prof, skill = PROFILE["human"], self.human_skill[a.id]
                c = make_change(rng, "", a, d, d + rng.uniform(0.02, 0.97), skill, prof)
                bonus = max(SKILL_BONUS.get((a.id, s), 0) for s in c.affected)
                c.true_risk = sigmoid(B0 + c.latent["zf"] - skill - bonus + c.latent["zh"])
                c.latent["skill"] = skill + bonus
                out.append(c)
        out.sort(key=lambda c: c.created)
        num = 4317
        for c in reversed(out):                       # PR numbers count down from today, skipping hero IDs
            while num in (4127, 4203):
                num -= 1
            c.id, num = f"PR-{num}", num - 1
        return out

    def _fates_and_incidents(self):
        rng, regs = self.rng, {}
        humans = [a.name for a in self.authors.values() if a.kind == "human"]
        for c in self.changes:
            c.fate = sample_fate(c, rng)
            if rng.random() < 0.015:
                c.blocked_by = "security_severity >= high"
            if c.fate.label != "incident":
                continue
            svc = rng.choice(c.affected)
            reg = regs.get((svc, c.area))
            if reg and reg.created < c.created:      # an earlier incident's eval catches this one pre-merge
                c.blocked_by, c.fate = reg, Fate("clean", 30.0) if rng.random() < 0.7 else Fate("reworked", round(rng.uniform(2, 14), 2))
                continue
            sev = rng.choices([1, 2, 3], [0.1, 0.35, 0.55])[0]
            opened = c.merged + c.fate.days_to_label
            if opened > -0.01:                        # hasn't happened yet as of today
                continue
            inc = Incident("", sev, svc, opened, opened + rng.lognormvariate([-3.0, -2.2, -1.4][sev - 1], 0.5), c.id,
                           regression.summary(svc, c.area), c.area)
            c.fate.incident = inc
            self.incidents.append(inc)
            if rng.random() < 0.75 and opened + 3 < 0:
                reg = regression.make(inc, rng.choice(humans), opened + rng.uniform(1, 3))
                if (svc, c.area) not in regs or reg.created < regs[svc, c.area].created:
                    regs[svc, c.area] = reg
                self.regs.append(reg)

    # ---- hero storyline ------------------------------------------------------------------
    def _heroes(self):
        A, rng = self.authors, random.Random(f"{self.seed}-hero")
        c = make_change(rng, "PR-4127", A["agent:forge"], -31, -31.40, 0.6, PROFILE["agent:forge"], ["payments-svc"], "retry")
        c.title, c.added, c.removed, c.coverage_delta, c.complexity_delta = "Add retry logic for payment capture", 118, 24, 1.2, 3.0
        c.files = ["payments-svc/capture/retry.py", "payments-svc/capture/capture_client.py", "payments-svc/tests/test_retry.py"]
        c.created, c.true_risk = -31.62, 0.3
        inc = Incident("INC-2291", 2, "payments-svc", -30.99, -30.99 + 47 / 1440, "PR-4127",
                       "Duplicate charges on payment capture retries", "retry")
        c.fate = Fate("incident", round(inc.opened - c.merged, 3), inc)
        reg = regression.make(inc, "Dana Whitfield", -29.0)
        reg.id = "REG-118"
        d = make_change(rng, "PR-4203", A["agent:atlas"], -12, -12.2, 0.2, PROFILE["agent:atlas"], ["search-svc"], "ttl")
        d.title, d.created = "Refactor search result cache layer", -12.6
        d.files = ["search-svc/cache/ttl.go", "search-svc/cache/store.go", "search-svc/cache/store_test.go"]
        inc2 = Incident("INC-2340", 3, "search-svc", -9.1, -8.85, "PR-4203", "Stale results served to tenants with custom cache TTLs", "ttl")
        d.fate = Fate("incident", round(inc2.opened - d.merged, 3), inc2)
        self.changes += [c, d]
        self.incidents += [inc, inc2]
        self.regs.append(reg)
        # number incidents and regression evals around the hero anchors
        anchors = [(-200, 1880), (-31, 2291), (-9.1, 2340), (0, 2362)]
        last = 0
        for i in sorted(self.incidents, key=lambda i: i.opened):
            if not i.id:
                (d0, n0), (d1, n1) = next((a, b) for a, b in zip(anchors, anchors[1:]) if i.opened <= b[0])
                last = max(last + 1, round(n0 + (n1 - n0) * (i.opened - d0) / (d1 - d0)))
                last += last in (2291, 2340)
                i.id = f"INC-{last}"
            last = max(last, int(i.id[4:]))
        self.regs.sort(key=lambda r: r.created)
        h = self.regs.index(reg)
        for k, r in enumerate(self.regs):
            r.id = f"REG-{118 + k - h}"
        for x in self.changes:
            if isinstance(x.blocked_by, RegressionEval):
                x.blocked_by = x.blocked_by.id
            if x.fate.incident:
                x.fate.incident = x.fate.incident.id
        for r in self.regs:
            r.incident = r.incident.id if isinstance(r.incident, Incident) else r.incident

    def _inflight(self):
        rng, out = random.Random(f"{self.seed}-floor"), []
        humans = [a for a in self.authors.values() if a.kind == "human"]
        for k in range(60):
            a = rng.choices(AGENTS, [PROFILE[x.id][0] for x in AGENTS])[0] if rng.random() < 0.7 else rng.choice(humans)
            prof = PROFILE[a.id if a.kind == "agent" else "human"]
            c = make_change(rng, f"PR-{4319 + k}", a, 0, -0.01, prof[3] + 0.45 if a.kind == "agent" else 0.1, prof)
            c.fate = Fate("clean", 30.0)
            out.append(c)
        return out

    def _hero_live(self):
        rng = random.Random(f"{self.seed}-hero-live")
        c = make_change(rng, "PR-4318", self.authors["agent:atlas"], 0, -0.005, 0.2, PROFILE["agent:atlas"], ["shared-http-client"], "retry")
        c.title, c.added, c.removed, c.coverage_delta, c.complexity_delta, c.created = \
            "Refactor shared-http-client retry defaults", 212, 148, 0.4, -2.5, -0.02
        c.files = ["shared-http-client/retry_policy.py", "shared-http-client/client.py", "shared-http-client/tests/test_retry_policy.py"]
        c.fate = Fate("clean", 30.0)
        return c

    def _fit(self, c, p, pinned=None):
        """Pin the story's signals, then shift the rest evenly so the gate's own formula lands on the scripted P(bad)."""
        a, b = self.platt
        for e in c.evals:
            e.signal = (pinned or {}).get(e.evaluator, 0.0 if e.evaluator == "regression" else e.signal)
        free = [e for e in c.evals if e.evaluator not in (pinned or {}) and e.evaluator != "regression"]
        shift = ((math.log(p / (1 - p)) - b) / a - premerge.logit(c, self)) / len(free)
        for e in c.evals:
            e.signal = round(e.signal + shift * (e in free), 3)
            e.score = round(premerge.sigmoid(1.2 - 1.8 * e.signal), 2) if e.status != "skip" else 1.0
        premerge.gate(c, self, p_override=p)

    def _hero_overrides(self):
        """The storyline's fixed outcomes: everything else on screen is computed."""
        for cid, p, pinned in (("PR-4127", 0.04, {}), ("PR-4318", 0.14, {"blast": 0.85, "similarity": 0.9})):
            c = self.by_id.get(cid) or self.hero
            for e in c.evals:
                e.status, e.findings = ("warn", e.findings) if e.evaluator in pinned else ("pass" if e.status != "skip" else "skip", [])
            self._fit(c, p, pinned)
        sim = next(e for e in self.hero.evals if e.evaluator == "similarity")
        sim.status, sim.score = "warn", 0.38
        sim.findings = [Finding("shared-http-client/retry_policy.py", 1, "high", "Closest past change PR-4127 (retry logic, payments-svc) ended in INC-2291")]
        d = self.by_id["PR-4203"]
        llm = next(e for e in d.evals if e.evaluator == "llm_review")
        llm.status, llm.score = "warn", 0.41
        llm.findings = [Finding("search-svc/cache/ttl.go", 88, "high", "Cache TTL ignores tenant overrides: the global default is applied to every tenant", "Marcus Lee")]
        self._fit(d, 0.18, {"llm_review": 0.8})


_WORLD = None


def get_world(reset=False):
    global _WORLD
    if _WORLD is None or reset:
        _WORLD = World(SEED)
    return _WORLD
