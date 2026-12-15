"""FastAPI routes: JSON views over the seeded world. scripts/build_static.py saves each answer as a file for the static site."""
import math
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException

from crucible import calibration, memory, regression, trust
from crucible.evals import postmerge
from crucible.live import HERO_DIFF, STAGES, Live
from crucible.models import BAD
from crucible.simulate import get_world

ROOT = Path(__file__).resolve().parent
S = {}


def boot(reset=False):
    S["w"] = get_world(reset)
    S["live"] = Live(S["w"])
    S["cache"] = {}


def cached(key, fn):
    if key not in S["cache"]:
        S["cache"][key] = fn()
    return S["cache"][key]


app = FastAPI(title="Software Factory")
boot()


def summary_row(c):
    return {"id": c.id, "title": c.title, "author": c.author, "services": c.services, "affected": c.affected, "tier": c.tier,
            "created": c.created, "merged": c.merged, "p_bad": c.gate.p_bad if c.gate else None,
            "decision": c.gate.decision if c.gate else None, "fate": c.fate.observed(c.merged),
            "incident": c.fate.incident, "lines": c.lines, "blocked_by": c.blocked_by}


def weekly(fn, weeks=26):
    w = S["w"]
    return [fn([c for c in w.changes if -7 * (weeks - k) <= c.merged < -7 * (weeks - k - 1)]) for k in range(weeks)]


@app.get("/api/summary")
def summary():
    def build():
        w = S["w"]
        recent = [c for c in w.changes if c.merged >= -30]
        obs = lambda c: c.fate.observed(c.merged)
        failed = lambda xs: round(sum(obs(c) in ("perf_regression", "reverted", "incident") for c in xs) / max(1, len(xs)), 3)
        done = lambda kind: [c for c in w.changes if -120 <= c.merged <= -30 and c.author.startswith("agent") == (kind == "agent")]
        good = lambda xs: round(sum(c.gen_cost + c.eval_cost for c in xs) / max(1, sum(c.fate.label == "clean" for c in xs)), 2)
        rep = calibration.report(w)
        return {
            "changes_week": sum(1 for c in w.changes if c.merged >= -7),
            "agent_share": round(sum(c.author.startswith("agent") for c in recent) / len(recent), 3),
            "cfr": {"agent": failed(done("agent")), "human": failed(done("human"))},
            "ece": rep["v2"]["ece"], "ece_v1": rep["v1"]["ece"],
            "cost_per_good": good([c for c in w.changes if -90 <= c.merged <= -30]),
            "spark": {
                "changes": weekly(lambda xs: round(len(xs) / 7, 1)),
                "agent_share": weekly(lambda xs: round(sum(c.author.startswith("agent") for c in xs) / max(1, len(xs)), 2)),
                "cfr_agent": weekly(lambda xs: failed([c for c in xs if c.author.startswith("agent") and c.merged <= -30]) if xs and xs[0].merged <= -30 else None),
                "cfr_human": weekly(lambda xs: failed([c for c in xs if not c.author.startswith("agent") and c.merged <= -30]) if xs and xs[0].merged <= -30 else None),
                "calib_gap": weekly(lambda xs: round(abs(sum(c.gate.p_bad for c in xs) / max(1, len(xs)) -
                                                         sum(c.fate.label in BAD for c in xs) / max(1, len(xs))), 3)),
                "cost": weekly(lambda xs: good(xs)),
            },
        }
    return cached("summary", build)


@app.get("/api/meta")
def meta():
    w = S["w"]
    return {"authors": {a.id: asdict(a) for a in w.authors.values()}, "services": {s.id: asdict(s) for s in w.services.values()},
            "stages": STAGES, "levels": trust.LEVELS, "grid": trust.GRID, "regs": {r.id: r.incident for r in w.regs},
            "recent": [c.id for c in reversed(w.changes[-300:])], "mems": {e["id"]: e["agent"] for e in mem()["edits"]}}


@app.get("/api/floor")
def floor():
    lv = S["live"]
    return {"stages": STAGES, "cards": lv.cards, "events": list(lv.events)[-50:], "hero": lv.hero}


@app.get("/api/changes")
def changes(author: str = "", service: str = "", fate: str = "", q: str = "", limit: int = 100):
    w = S["w"]
    out = [c for c in reversed(w.changes) if (not author or c.author == author) and (not service or service in c.affected)
           and (not fate or c.fate.observed(c.merged) == fate) and (not q or q.lower() in (c.id + c.title).lower())]
    return {"total": len(out), "changes": [summary_row(c) for c in out[:limit]]}


def similar(c, k=5):
    w = S["w"]

    def score(o):
        jac = len(set(o.affected) & set(c.affected)) / len(set(o.affected) | set(c.affected))
        size = max(0.0, 1 - abs(math.log1p(o.lines) - math.log1p(c.lines)) / 4)
        files = len(set(o.files) & set(c.files)) > 0
        return round(0.4 * (o.area == c.area) + 0.25 * jac + 0.15 * size + 0.05 * (o.author == c.author) + 0.15 * files, 3)
    cands = sorted(((score(o), o) for o in w.changes if o.merged < c.created - 0.5 and o.id != c.id), key=lambda x: -x[0])[:k]
    return [{**summary_row(o), "similarity": s} for s, o in cands]


def rule_yaml(rule):
    text = (ROOT / "factory.yaml").read_text().splitlines()
    key = {"always_block": rule.split(".")[-1].split("_severity")[0], "gate": "human_authored"}.get(rule.split(".")[0])
    if rule.startswith("routes."):
        i = next(k for k, l in enumerate(text) if f"risk_tier: {rule.split('.')[1]}" in l)
        return "\n".join(text[i:i + 3])
    return next((l.strip() for l in text if key and key in l), rule)


def diff_for(c):
    if c.id == "PR-4318":
        return [{"t": d[0], "text": d[1], "comment": dict(zip(("evaluator", "severity", "text"), d[2].split("|"))) if len(d) > 2 else None}
                for d in HERO_DIFF]
    notes = [(e.evaluator, f) for e in c.evals for f in e.findings]
    out = []
    for k, f in enumerate(c.files[:2]):
        out += [{"t": "@@", "text": f}, {"t": " ", "text": f"def {c.area.replace('-', '_')}_{k}(ctx):"},
                {"t": "-", "text": "    result = legacy_path(ctx)"}, {"t": "+", "text": f"    result = {c.area.replace('-', '_')}.run(ctx, timeout=cfg.timeout)",
                                                                       "comment": {"evaluator": notes[0][0], "severity": notes[0][1].severity, "text": notes[0][1].message} if notes and k == 0 else None},
                {"t": "+", "text": "    metrics.emit(result)"}, {"t": " ", "text": "    return result"}]
    return out


@app.get("/api/changes/{cid}")
def scorecard(cid: str):
    w, lv = S["w"], S["live"]
    c = w.by_id.get(cid) or (w.hero if cid == w.hero.id else None)
    if not c:
        raise HTTPException(404, f"{cid} not found")
    hero = c.id == w.hero.id
    row = summary_row(c)
    evals = [asdict(e) for e in c.evals]
    gate = asdict(c.gate) if c.gate else None
    stage = next((k["stage"] for k in lv.cards if k["id"] == c.id), None)
    out = {**row, "files": c.files, "added": c.added, "removed": c.removed, "coverage_delta": c.coverage_delta,
           "complexity_delta": c.complexity_delta, "tokens": c.tokens, "gen_cost": c.gen_cost, "eval_cost": round(c.eval_cost, 2),
           "trust": {s: trust.level_at(w, c.author, s, c.merged) for s in c.affected} if c.author.startswith("agent") else {},
           "stage": STAGES[stage] if stage is not None else ("Merged" if c.merged < -0.01 else None),
           "inflight": any(x.id == c.id for x in w.inflight), "evals": evals, "gate": gate, "deployment": c.deployment,
           "kpis": [asdict(k) | {"significant": k.significant} for k in c.fate.kpis] if c.merged < -0.01 else [],
           "similar": similar(c), "diff": diff_for(c), "hero": hero,
           "regression_evals": [{"id": r.id, "incident": r.incident, "description": r.description} for r in w.regs if r.service in c.affected and r.created < c.created]}
    if hero:
        H = lv.hero
        live = {e["evaluator"]: e for e in H["evals"]}
        out.update(started=H["started"], previous_gate=H["previous_gate"], attempt=H["attempt"], approved_by=H["approved_by"], fate="pending",
                   blocked_by="REG-118 (replaying INC-2291); atlas pushed a fix" if H["attempt"] >= 2 else "",
                   evals=[live.get(e["evaluator"], {**e, "status": "queued", "findings": []}) for e in evals],
                   gate=H["gate"], kpis=H["kpis"], stage=STAGES[H["stage"]] if H["stage"] >= 0 else None,
                   deployment={"strategy": "flag_rollout", "steps": [[p, 0] for p in H["rollout"]], "verify": ["p95_latency", "error_rate", "business_kpi"],
                               "verification": "in progress"} if H["rollout"] else None)
    if out["gate"]:
        out["gate"]["rule_yaml"] = rule_yaml(out["gate"]["rule"])
    return out


@app.get("/api/outcomes")
def outcomes(window: int = 180):
    return cached(("outcomes", window), lambda: postmerge.outcomes(S["w"], window))


@app.get("/api/calibration")
def calib(window: int = 180):
    return cached(("calibration", window), lambda: calibration.report(S["w"], window))


@app.get("/api/trust")
def trust_grid():
    w = S["w"]
    rows = []
    for a in trust.INITIAL:
        cells = []
        for s in trust.GRID:
            cells.append({"service": s, "level": trust.level_at(w, a, s, 0), "max": w.cfg["trust"]["max_level"][w.services[s].tier],
                          "series": [trust.level_at(w, a, s, d) for d in range(-180, 1, 6)],
                          "changes": sum(1 for c in w.changes if c.author == a and s in c.affected)})
        rows.append({"author": a, "cells": cells})
    return {"rows": rows, "events": [asdict(e) for e in sorted(w.trust_events, key=lambda e: -e.day)], "rules": w.cfg["trust"]}


def mem():
    return cached("memory", lambda: memory.build(S["w"]))


@app.get("/api/memory")
def agent_memory():
    return mem()


def incident_row(i):
    w = S["w"]
    c = w.by_id[i.change]
    return {**asdict(i), "author": c.author, "change_title": c.title, "evals": [r.id for r in w.regs if r.incident == i.id],
            "rolled_back": c.deployment["verification"] == "rolled_back"}


@app.get("/api/incidents")
def incidents():
    w = S["w"]
    return {"incidents": [incident_row(i) for i in sorted(w.incidents, key=lambda i: -i.opened)], "stats": regression.stats(w)}


@app.get("/api/incidents/{iid}")
def incident(iid: str):
    w = S["w"]
    i = w.inc_by_id.get(iid)
    if not i:
        raise HTTPException(404, f"{iid} not found")
    c = w.by_id[i.change]
    timeline = [{"day": d, "kind": "deploy", "text": f"{c.id} rollout {p}%"} for p, d in c.deployment["steps"]]
    timeline += [{"day": i.opened, "kind": "alert", "text": f"Alert: {i.summary}"}]
    if c.deployment["verification"] == "rolled_back":
        timeline += [{"day": i.resolved, "kind": "rollback", "text": f"Verification rolled back {c.id} after {round((i.resolved - i.opened) * 1440)} min"}]
    timeline += [{"day": i.resolved + 0.01, "kind": "resolved", "text": "Incident resolved"}]
    regs = []
    for r in w.regs:
        if r.incident == i.id:
            H = S["live"].hero
            hero = {e["evaluator"]: e["status"] for e in H["evals"]}
            runs = r.runs + ([("PR-4318", False)] + ([("PR-4318", True)] if H["attempt"] == 2 and hero["regression"] == "pass" else [])
                             if r.id == "REG-118" and "regression" in hero else [])
            regs.append({**asdict(r), "runs": len(runs), "catches": [x for x, ok in runs if not ok]})
    trace = regression.make(i, "", 0).trace
    return {**incident_row(i), "change": summary_row(c), "timeline": sorted(timeline, key=lambda t: t["day"]), "trace": trace, "regs": regs}


@app.post("/api/incidents/{iid}/generate-eval")
def generate_eval(iid: str):
    w = S["w"]
    if iid not in w.inc_by_id:
        raise HTTPException(404, f"{iid} not found")
    r, created = regression.generate(w, iid)
    i = w.inc_by_id[iid]
    suite = sum(1 for x in w.regs if x.service == i.service)
    return {"created": created, "eval": {**asdict(r), "runs": len(r.runs), "catches": []},
            "steps": [f"Extracted the failing trace from {iid} ({len(r.trace)} spans)", f"Wrote assertion: {r.description}",
                      f"Added {r.id} to the {i.service} suite ({suite} regression evals)"], "stats": regression.stats(w)}


@app.get("/api/policy")
def policy():
    w = S["w"]
    text = (ROOT / "factory.yaml").read_text()
    lines = text.splitlines()
    recent = [c for c in w.changes if c.merged >= -30]
    line = lambda needle: next(k + 1 for k, l in enumerate(lines) if needle in l)
    rules = [("regression_eval_failed", "blocked (later fixed)", [c.id for c in recent if c.blocked_by.startswith("REG")]),
             ("security_severity", "blocked (later fixed)", [c.id for c in recent if c.blocked_by.startswith("security")]),
             ("human_authored", "human review", [c.id for c in recent if c.gate.rule == "gate.human_authored"])]
    for t in ("critical", "standard", "low"):
        rules += [(f"risk_tier: {t}", "auto-merged", [c.id for c in recent if c.gate.rule == f"routes.{t}.auto_merge_if"]),
                  (f"risk_tier: {t}", "human review", [c.id for c in recent if c.gate.rule == f"routes.{t}.otherwise"])]
    rules += [("critical: { strategy", "flag rollouts", [c.id for c in recent if c.deployment["strategy"] == "flag_rollout"]),
              ("default:  { strategy", "canaries", [c.id for c in recent if c.deployment["strategy"] == "canary"]),
              ("window_days: 30", "fates labelled", [c.id for c in recent if c.fate.observed(c.merged) != "pending"]),
              ("promote:", "promotions", [f"{e.author} {e.service}" for e in w.trust_events if e.day >= -30 and e.to_level > e.from_level]),
              ("block_if:", "memory edits blocked", [e["id"] for e in mem()["edits"] if e["decision"] == "block"]),
              ("org_edits:", "awaiting approval", [e["id"] for e in mem()["edits"] if e["decision"] == "human_review"]),
              ("demote:", "demotions", [f"{e.author} {e.service}" for e in w.trust_events if e.day >= -30 and e.to_level < e.from_level])]
    whatif = [[round(c.gate.p_bad, 3), int(c.trust >= 3), int(c.fate.label in ("perf_regression", "reverted", "incident"))]
              for c in w.changes if c.tier == "critical" and c.author.startswith("agent") and c.fate.observed(c.merged) != "pending"]
    return {"yaml": text, "rules": [{"line": line(n), "label": lab, "count": len(ids), "items": ids} for n, lab, ids in rules], "whatif": whatif}
