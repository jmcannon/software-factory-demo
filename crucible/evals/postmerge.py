"""Post-merge evaluation: rollout, KPI attribution, fates over time, DORA, cost per good change."""
import random
from statistics import median

from ..models import BAD, KpiDelta

KPI_UNIT = {"conversion": "%", "auth_success": "%", "click_through": "%", "delivery_rate": "%"}


def deploy(c, w, rng):
    plan = w.cfg["rollout"]["critical" if c.tier == "critical" else "default"]
    offsets = {1: 0.02, 10: 0.08, 50: 0.2, 100: 0.33} if plan["strategy"] == "flag_rollout" else {10: 0.02, 100: 0.15}
    steps = [[pct, round(c.merged + offsets[pct], 3)] for pct in plan["steps"]]
    fate = c.fate.label
    rolled = fate in ("reverted", "incident") and (c.id == "PR-4127" or rng.random() < 0.4)
    c.deployment = {"strategy": plan["strategy"], "steps": steps, "verify": plan["verify"],
                    "verification": "rolled_back" if rolled else "passed"}
    c.fate.kpis = kpi_deltas(c, w, rng)


def kpi_deltas(c, w, rng):
    """Exposed vs control cohort at the widest rollout step: observed delta and its 95% interval."""
    svc = w.services[c.affected[0]]
    perf = c.fate.label == "perf_regression"
    out = []
    for metric, unit, good, effect, se in (
        ("p95_latency", "ms", "down", rng.uniform(18, 60) if perf else (-rng.uniform(8, 40) if rng.random() < 0.08 else rng.gauss(0, 2)), rng.uniform(3, 8)),
        ("error_rate", "pp", "down", rng.uniform(0.05, 0.3) if c.fate.label == "incident" else rng.gauss(0, 0.01), rng.uniform(0.02, 0.05)),
        (svc.kpi, KPI_UNIT[svc.kpi], "up", (-rng.uniform(0.1, 0.4) if perf else rng.gauss(0.02, 0.06)), rng.uniform(0.05, 0.12)),
    ):
        obs = effect + rng.gauss(0, se)
        out.append(KpiDelta(metric, round(obs, 3), round(obs - 1.96 * se, 3), round(obs + 1.96 * se, 3), unit, good))
    return out


def kpi_series(w):
    """Daily p95 per service with the KPI bumps attributable to individual changes."""
    rng, out = random.Random(f"{w.seed}-kpi"), {}
    for s in [x for x in w.services.values() if x.kind == "service"]:
        vals = [s.p95 * (1 + rng.gauss(0, 0.015)) for _ in range(181)]
        markers = []
        for c in w.changes:
            k = c.fate.kpis[0] if c.fate.kpis else None
            if not k or not k.significant or c.affected[0] != s.id:
                continue
            start = int(c.merged) + 180     # regressions last until fixed; gains fade as traffic shifts
            end = min(181, start + (int(c.fate.days_to_label) + 3 if c.fate.label == "perf_regression" else 12))
            for d in range(max(0, start), end):
                vals[d] += k.delta * (0.5 if k.delta < 0 else 1)
            if abs(k.delta) >= 30:
                markers.append({"day": round(c.merged, 2), "change": c.id, "delta": k.delta})
        out[s.id] = {"p95": [round(v, 1) for v in vals], "markers": markers}
    return out


def _weekly(changes, fn, weeks):
    out = []
    for k in range(weeks):
        lo, hi = -7 * (weeks - k), -7 * (weeks - k - 1)
        cs = [c for c in changes if lo <= c.merged < hi]
        out.append(fn(cs) if cs else None)
    return out


def outcomes(w, window=180):
    weeks = max(4, window // 7)
    cs = [c for c in w.changes if c.merged >= -window]
    kinds = {"agent": [c for c in cs if c.author.startswith("agent")], "human": [c for c in cs if not c.author.startswith("agent")]}
    obs = lambda c: c.fate.observed(c.merged)
    failed = lambda c: c.fate.label in ("perf_regression", "reverted", "incident") and obs(c) != "pending"

    mature = [c for c in w.changes if -(window + 30) <= c.merged <= -30]   # cohort whose 30-day window has closed
    is_agent = lambda c: c.author.startswith("agent")

    def funnel(xs):
        m = xs
        return [len(m), sum(not (failed(c) and c.fate.days_to_label <= 7) for c in m),
                sum(not failed(c) for c in m), sum(c.fate.label == "clean" for c in m)]

    def cfr(xs):
        done = [c for c in xs if c.merged <= -30]      # only weeks whose 30-day window has closed
        return round(sum(failed(c) for c in done) / len(done), 3) if done else None

    def restore(xs):
        hrs = [(w.inc_by_id[c.fate.incident].resolved - w.inc_by_id[c.fate.incident].opened) * 24 for c in xs if c.fate.incident]
        return round(median(hrs), 1) if hrs else None

    dora = {name: {k: _weekly(v, fn, weeks) for k, v in kinds.items()} for name, fn in (
        ("deploy_frequency", len), ("lead_time_h", lambda x: round(median((c.merged - c.created) * 24 for c in x), 1)),
        ("change_failure_rate", cfr), ("time_to_restore_h", restore))}
    authors = ["agent:atlas", "agent:forge", "agent:quill", "agent:patch", "human"]
    survival = {}
    for a in authors:
        m = [c for c in mature if c.author == a or (a == "human" and not is_agent(c))]
        survival[a] = [round(sum(c.fate.label == "clean" or c.fate.days_to_label > t for c in m) / max(1, len(m)), 3) for t in range(31)]

    def cost(xs):
        good = sum(c.fate.label == "clean" for c in xs)
        return round(sum(c.gen_cost + c.eval_cost for c in xs) / good, 2) if good else None

    attributions = [dict(change=c.id, title=c.title, author=c.author, service=c.affected[0], metric=k.metric, delta=k.delta,
                         lo=k.lo, hi=k.hi, unit=k.unit, good=(k.delta < 0) == (k.good_when == "down"),
                         z=abs(k.delta) / max(1e-9, (k.hi - k.lo) / 3.92))
                    for c in cs for k in c.fate.kpis if k.significant]
    attributions.sort(key=lambda r: r["z"], reverse=True)
    mix = {f: sum(c.fate.label == f for c in mature) for f in ("clean", "reworked", "perf_regression", "reverted", "incident")}
    return {
        "window": window, "weeks": weeks, "mix": mix,
        "cohort": [-(window + 30), -30],
        "funnel": {"all": funnel(mature), "agent": funnel([c for c in mature if is_agent(c)]), "human": funnel([c for c in mature if not is_agent(c)])},
        "dora": dora, "survival": survival,
        "cost": {k: _weekly(v, cost, weeks) for k, v in kinds.items()},
        "cost_per_good": {"agent": cost([c for c in mature if is_agent(c)]), "human": cost([c for c in mature if not is_agent(c)])},
        "attribution": {"positive": [r for r in attributions if r["good"]][:6], "negative": [r for r in attributions if not r["good"]][:6]},
        "kpi_series": {k: w.kpi_series[k] for k in ("payments-svc", "checkout-api")},
    }
