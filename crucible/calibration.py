"""Evaluating the evaluators: Platt recalibration, reliability bins, Brier, ECE, evaluator precision and recall."""
import math

from .evals import premerge
from .models import BAD

SEV = {"high": 3, "medium": 2, "low": 1}
FATE_RANK = {"incident": 4, "reverted": 3, "perf_regression": 2, "reworked": 1}


def matured(w, window=180):
    return [c for c in w.changes if c.merged >= -window and c.fate.observed(c.merged) != "pending"]


def is_bad(c):
    return c.fate.label in BAD


def platt(L, y, iters=30):
    """Fit p = sigmoid(a*L + b) by Newton's method on the log loss."""
    a, b = 1.0, 0.0
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for l, t in zip(L, y):
            p = premerge.sigmoid(a * l + b)
            r, wt = p - t, p * (1 - p)
            ga, gb, haa, hab, hbb = ga + r * l, gb + r, haa + wt * l * l, hab + wt * l, hbb + wt
        det = haa * hbb - hab * hab
        a, b = a - (hbb * ga - hab * gb) / det, b - (haa * gb - hab * ga) / det
    return round(a, 4), round(b, 4)


def wilson(k, n, z=1.645):
    if n == 0:
        return (0.0, 1.0)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0, c - h), 3), round(min(1, c + h), 3))


def bins(ps, ys, n=10):
    out = []
    for i in range(n):
        idx = [k for k, p in enumerate(ps) if min(int(p * n), n - 1) == i]
        k = sum(ys[j] for j in idx)
        out.append({"lo": i / n, "hi": (i + 1) / n, "n": len(idx), "bad": k,
                    "mean_p": round(sum(ps[j] for j in idx) / len(idx), 3) if idx else None,
                    "rate": round(k / len(idx), 3) if idx else None, "ci": wilson(k, len(idx))})
    return out


def brier(ps, ys):
    return round(sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps), 4)


def ece(b):
    n = sum(x["n"] for x in b)
    return round(sum(x["n"] / n * abs(x["mean_p"] - x["rate"]) for x in b if x["n"]), 4)


def fit(w):
    """Gate v2 = Platt scaling fitted on the fates observed while gate v1 was live."""
    v1 = [c for c in matured(w) if c.merged < -90]
    w.platt = platt([premerge.logit(c, w) for c in v1], [is_bad(c) for c in v1])
    v2 = [c for c in matured(w) if c.merged >= -90]
    w.v2_bins = bins([premerge.p_bad(c, w, "v2")[0] for c in v2], [is_bad(c) for c in v2])
    return w.platt


def band(w, p):
    return tuple(w.v2_bins[min(int(p * 10), 9)]["ci"])


def report(w, window=180):
    out = {}
    for v in ("v1", "v2"):
        cs = [c for c in matured(w) if c.gate.version == v]
        ps, ys = [c.gate.p_bad for c in cs], [int(is_bad(c)) for c in cs]
        b = bins(ps, ys)
        out[v] = {"bins": b, "brier": brier(ps, ys), "ece": ece(b), "n": len(cs)}
    top = max(out["v2"]["bins"], key=lambda x: x["n"])
    out["callout"] = (f"When v2 says {round(100 * (1 - top['mean_p']))}% safe, "
                      f"{round(100 * (1 - top['rate']))}% of those changes stayed clean.")
    out["platt"] = {"a": w.platt[0], "b": w.platt[1], "v1": premerge.V1}
    out["evaluators"] = evaluator_stats(w, window)
    out["dismissed"] = dismissed(w)
    return out


def evaluator_stats(w, window=180):
    cs = [c for c in w.changes if -(window + 30) <= c.merged <= -30]   # cohort whose fates are final
    bad = [c for c in cs if is_bad(c)]
    rows = []
    for i, ev in enumerate(w.cfg["evaluators"]):
        flagged = [c for c in cs if c.evals[i].status in ("warn", "fail")]
        tp = sum(is_bad(c) for c in flagged)
        blocks = sum(1 for c in w.changes if c.merged >= -window and c.blocked_by and
                     c.blocked_by.startswith({"regression": "REG", "security": "security"}.get(ev["id"], "-")))
        cost = sum(c.evals[i].cost for c in cs)
        rows.append({"id": ev["id"], "name": ev["name"], "flags": len(flagged), "blocks": blocks,
                     "catch_rate": round(tp / len(bad), 3) if bad else 0,
                     "noise_rate": round((len(flagged) - tp) / max(1, len(cs) - len(bad)), 3),
                     "precision": round(tp / len(flagged), 3) if flagged else None,
                     "cost": round(cost, 2), "cost_per_catch": round(cost / (tp + blocks), 2) if tp + blocks else None})
    return rows


def dismissed(w, limit=8):
    rows = []
    for c in w.changes:
        fate = c.fate.observed(c.merged)
        if fate not in FATE_RANK or fate == "reworked":
            continue
        for e in c.evals:
            for f in e.findings:
                if f.dismissed_by:
                    rows.append({"change": c.id, "title": c.title, "author": c.author, "evaluator": e.evaluator, "severity": f.severity,
                                 "message": f.message, "dismissed_by": f.dismissed_by, "fate": fate, "incident": c.fate.incident,
                                 "day": c.merged, "_k": (FATE_RANK[fate], SEV[f.severity], c.merged)})
    rows.sort(key=lambda r: r.pop("_k"), reverse=True)
    return rows[:limit]
