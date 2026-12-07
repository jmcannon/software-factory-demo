"""Pre-merge evaluators, the risk score and the gate decision.

Each evaluator turns what it can see of a change into a risk signal (logit units, centred on the fleet average).
The gate sums the signals, maps them through the active calibration (v1 or v2) and applies factory.yaml.
"""
import math
import random

from ..models import EvalResult, Finding, GateDecision

B_GATE = -1.35        # raw intercept: logit of the historical bad rate
V1 = (2.4, -0.6)      # gate v1: hand-tuned, overconfident slope and offset
THRESH = {"tests": 0.55, "static": 0.4, "security": 0.4, "blast": 0.7, "llm_review": 0.6, "regression": 9, "similarity": 0.75}
TEMPLATES = {
    "tests": [("low", "Failures in tests with known flake history; weighted down by (1 - flake rate)")],
    "static": [("medium", "Cyclomatic complexity of the changed function rose above 15"), ("low", "Type widened to Any on a public signature")],
    "security": [("medium", "User input reaches a query builder without parameterization"), ("low", "Request headers written to debug log")],
    "blast": [("medium", "Change reaches critical-tier services through shared dependencies")],
    "llm_review": [("high", "Retry loop has no upper bound on total elapsed time"), ("medium", "Error path swallows the exception without emitting a metric"),
                   ("medium", "New branch is not covered by any test"), ("high", "Config default changes behaviour for existing callers")],
    "similarity": [("medium", "Most similar past changes skew toward rework or revert")],
}


def sigmoid(x):
    return 1 / (1 + math.exp(-x))


def _signals(c, w, rng):
    zf, zh, skill = c.latent["zf"], c.latent["zh"], c.latent["skill"]
    size = math.log1p(c.lines / 40)
    fails = [t for t in w.flaky if t["service"] in c.affected and rng.random() < t["flake"] * 0.3]
    weighted = sum(1 - t["flake"] for t in fails)        # flake-aware: a 40%-flaky failure counts 0.6
    dependents = [s for s in w.services.values() if set(s.deps) & set(c.services)]
    traffic = sum(w.services[s].traffic for s in c.affected)
    sec = rng.choices(["", "low", "medium"], [0.93 - 0.02 * size, 0.05, 0.02 + 0.02 * size])[0]
    return {
        "tests": (0.15 * zf - 0.05 * c.coverage_delta + 0.25 * weighted + rng.gauss(0, 0.25),
                  {"failed": [[t["name"], t["flake"]] for t in fails], "weighted": round(weighted, 2), "unweighted": len(fails)}),
        "static": (0.05 * c.complexity_delta + 0.2 * size + rng.gauss(0, 0.2), {"complexity_delta": c.complexity_delta}),
        "security": ({"": 0, "low": 0.25, "medium": 0.7}[sec], {"max_severity": sec or "none"}),
        "blast": (0.25 * len(dependents) + 0.4 * (c.tier == "critical") + 0.8 * traffic,
                  {"dependents": [s.id for s in dependents], "traffic_share": round(traffic, 2), "tier": c.tier}),
        "llm_review": (0.3 * zf + 0.6 * zh - 0.4 * skill + rng.gauss(0, 0.35), {}),
        "regression": (0.0, {}),
        "similarity": (0.25 * zf + 0.35 * zh + rng.gauss(0, 0.4), {}),
    }


def run(c, w, rng):
    regs = [r.id for r in w.regs if r.service in c.affected and r.created < c.created]
    sig, out = _signals(c, w, rng), []
    for ev in w.cfg["evaluators"]:
        eid = ev["id"]
        x, detail = sig[eid] if eid != "regression" else (0.0, {"evals": regs})
        if eid == "llm_review":
            detail["rubric"] = {k: max(1, min(5, round(4.3 - 0.9 * x + rng.gauss(0, 0.45))))
                                for k in ("correctness", "test_adequacy", "spec_alignment", "readability")}
        cost = ev["cost"] * (len(regs) if eid == "regression" else 1)
        out.append(EvalResult(eid, "skip" if eid == "regression" and not regs else "pass", 1.0, x, [],
                              round(rng.uniform(*ev["duration_s"]), 1), round(cost, 3), detail))
    return out


def center(w):
    """Express every signal relative to the fleet average, then set status, score and findings."""
    hist = w.changes
    means = {e.evaluator: sum(c.evals[i].signal for c in hist) / len(hist) for i, e in enumerate(hist[0].evals)}
    for c in w.changes + w.inflight + [w.hero]:
        rng = random.Random(f"{w.seed}-f-{c.id}")
        for e in c.evals:
            e.signal = round(e.signal - means[e.evaluator], 3)
            e.score = round(sigmoid(1.2 - 1.8 * e.signal), 2) if e.status != "skip" else 1.0
            if e.status == "pass" and e.signal > THRESH[e.evaluator]:
                e.status = "warn"
                sev, msg = rng.choice(TEMPLATES[e.evaluator])
                e.findings = [Finding(rng.choice(c.files), rng.randint(12, 400), sev, msg)]


def logit(c, w):
    return B_GATE + sum(e.signal for e in c.evals)


def p_bad(c, w, version=None):
    version = version or ("v1" if c.merged < -90 else "v2")
    a, b = V1 if version == "v1" else w.platt
    return sigmoid(a * logit(c, w) + b), version


def _num(s):
    return float(s.split()[-1])


def gate(c, w, p_override=None, blocked=None):
    p, version = p_bad(c, w)
    p = p_override if p_override is not None else p
    band = w.band(p)
    who = w.authors[c.author]
    if blocked:
        return _set(c, GateDecision(p, band, "block", f"always_block.{blocked[0]}", blocked[1], version, logit(c, w)))
    if who.kind == "human":
        return _set(c, GateDecision(p, band, "human_review", "gate.human_authored",
                                    f"Human-authored change: peer review is always required (P(bad) {p:.2f}).", version, logit(c, w)))
    route = next(r for r in w.cfg["gate"]["routes"] if r["when"]["risk_tier"] == c.tier)
    thr, need = _num(route["auto_merge_if"]["p_bad"]), int(_num(route["auto_merge_if"]["trust_level"]))
    svc, name = c.latent.get("trust_svc", c.affected[0]), who.name.lower()
    if p < thr and c.trust >= need:
        return _set(c, GateDecision(p, band, "auto_merge", f"routes.{c.tier}.auto_merge_if",
                                    f"P(bad) {p:.2f} is under the {thr:.2f} {c.tier} threshold and {name} holds level {c.trust} on {svc} "
                                    f"(needs {need}), so it auto-merges.", version, logit(c, w)))
    why = ([f"P(bad) {p:.2f} is at or above the {thr:.2f} {c.tier} threshold"] if p >= thr else []) + \
          ([f"{name} holds level {c.trust} on {svc} (auto-merge needs {need})"] if c.trust < need else [])
    return _set(c, GateDecision(p, band, "human_review", f"routes.{c.tier}.otherwise",
                                " and ".join(why) + ", so it goes to human review.", version, logit(c, w)))


def _set(c, g):
    g.p_bad = round(g.p_bad, 3)
    c.gate = g
    return g
