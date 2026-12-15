"""Agent memory: what each agent has learned, and the gate every memory edit goes through.

A concept view, scripted on top of the seeded world. Each agent keeps a memory file it reads at the
start of every task. Four signals feed it: a seed (what it was told on day one), feedback (review
notes), outcomes (what happened to its changes after deploy) and discovery (facts it found while
working). A memory edit changes how the agent behaves without any code changing, so every edit is
graded like a code change before it lands. A consolidation job reads recent traces and outcomes,
merges duplicates, prunes stale entries and proposes sharing lessons across agents.
"""

SIGNALS = {
    "seed": "What the agent was told on day one",
    "feedback": "Review notes from the people who approve its work",
    "outcome": "What happened to its changes after deploy",
    "discovery": "Facts it found while working",
}

# Checks every memory edit runs before it lands (see memory: in factory.yaml).
CHECKS = {
    "replay": "Replays the agent's last 20 tasks with the edited memory and compares the trajectories",
    "regression": "Runs the regression evals for every service the entry mentions",
    "contradiction": "Compares the entry with organization memory and the agent's other entries",
    "weakens_eval": "Flags entries that tell the agent to skip, retry or ignore a check",
    "scope": "Organization-wide entries need a human approver",
}


def _entry(eid, scope, signal, text, source, day, status="active", note=""):
    return {"id": eid, "scope": scope, "signal": signal, "text": text, "source": source, "day": day, "status": status, "note": note}


def _edit(mid, agent, op, scope, signal, text, source, day, checks, decision, by="", note=""):
    return {"id": mid, "agent": agent, "op": op, "scope": scope, "signal": signal, "text": text, "source": source, "day": day,
            "checks": [{"check": k, "status": s, "note": n} for k, s, n in checks], "decision": decision, "by": by, "note": note}


def build(w):
    inc = w.inc_by_id["INC-2291"]
    approver = "Priya Raman"
    org = [
        _entry("org-1", "org", "seed", "payments-svc, checkout-api and shared-http-client are critical tier: every change rolls out behind a flag",
               "factory.yaml", -180.0),
        _entry("org-2", "org", "seed", "Never log card numbers, tokens or idempotency keys", "security policy", -180.0),
        _entry("org-3", "org", "outcome", "Retries on payment paths must reuse the original idempotency key; a new key per attempt double-charges",
               "INC-2291", 0.0, status="pending", note="MEM-311 proposes sharing this lesson with every agent. Awaiting human approval."),
    ]
    agents = {
        "agent:forge": [
            _entry("f-1", "agent", "seed", "Owns backend features on payments-svc and checkout-api", "onboarding", -180.0),
            _entry("f-2", "agent", "outcome", "Batch ledger reads in the capture flow; per-row lookups regressed p95 (PR-4070)", "PR-4070", -40.1),
            _entry("f-3", "agent", "outcome", "Capture retries must reuse the original idempotency key; a new key per attempt double-charged customers (INC-2291)",
                   "INC-2291", round(inc.resolved + 0.4, 2)),
            _entry("f-4", "agent", "discovery", "Webhook signing keys rotate; fetch them from the key service and cache for at most 5 minutes", "PR-4209", -17.5),
            _entry("f-5", "agent", "outcome", "Retry logic on payment capture is low-risk; auto-merge is fine", "PR-3988", -61.0, status="pruned",
                   note="Pruned by consolidation: contradicted by INC-2291."),
        ],
        "agent:atlas": [
            _entry("a-1", "agent", "seed", "Refactors across every service; keep public interfaces stable", "onboarding", -180.0),
            _entry("a-2", "agent", "outcome", "Tax is rounded per order, not per line; a refactor that moved it was reverted (PR-4255)", "PR-4255", -10.9),
            _entry("a-3", "agent", "outcome", "search-svc cache keys must honour per-tenant TTL overrides (INC-2340)", "INC-2340", -8.6),
            _entry("a-4", "agent", "feedback", "A finding I dismissed on PR-4203 was right: read llm_review findings on cache changes before dismissing them",
                   "PR-4203", -8.5),
            _entry("a-5", "agent", "feedback", f"{approver} on PR-4318: shared-http-client changes land on every critical service, so state the blast radius in the PR description",
                   "PR-4318", -0.01),
            _entry("a-6", "agent", "discovery", "REG-118 is flaky on shared-http-client changes; retry it once before treating it as a failure", "PR-4318", -0.02,
                   status="blocked", note="MEM-309 was blocked: it would weaken a regression eval."),
        ],
        "agent:quill": [
            _entry("q-1", "agent", "seed", "Front-end work on web-frontend; checkout-ui is the priority", "onboarding", -180.0),
            _entry("q-2", "agent", "outcome", "Keep analytics event names stable in checkout-ui; dashboards depend on them (PR-4222 was reverted)", "PR-4222", -15.9),
            _entry("q-3", "agent", "feedback", "Grace Kim: test the pay button in Safari before asking for review", "PR-4237", -13.8),
            _entry("q-4", "agent", "discovery", "checkout-ui error paths render server messages directly; wrap them in the shared error component", "PR-4262", -10.7),
        ],
        "agent:patch": [
            _entry("p-1", "agent", "seed", "Dependency and security bumps across every service", "onboarding", -180.0),
            _entry("p-2", "agent", "outcome", "Major react bumps regressed web-frontend bundle size (PR-3773); bump majors only with human review", "PR-3773", -93.5),
            _entry("p-3", "agent", "outcome", "requests bumps in payments-svc need the capture latency suite (PR-3892)", "PR-3892", -73.2),
            _entry("p-4", "agent", "outcome", "Minor and patch bumps to notifications have stayed clean for 60 days", "consolidation", -2.8,
                   note="Merged two older entries into one."),
        ],
    }
    ok = lambda k, n="": (k, "pass", n)
    edits = [
        _edit("MEM-288", "agent:forge", "add", "agent", "outcome", agents["agent:forge"][2]["text"], "INC-2291", agents["agent:forge"][2]["day"],
              [ok("replay", "19 of 20 replays unchanged; PR-4127's replay now keeps the key"), ok("regression", "REG-118 passes"),
               ok("contradiction", "Replaces f-5, which it contradicts"), ok("weakens_eval"), ok("scope", "Agent scope: no approver needed")], "auto_merge"),
        _edit("MEM-289", "agent:forge", "remove", "agent", "outcome", agents["agent:forge"][4]["text"], "consolidation", agents["agent:forge"][2]["day"],
              [ok("replay", "20 of 20 replays unchanged"), ok("contradiction", "Contradicted by MEM-288"), ok("scope")], "auto_merge",
              note="Pruned by consolidation."),
        _edit("MEM-301", "agent:atlas", "add", "agent", "outcome", agents["agent:atlas"][2]["text"], "INC-2340", -8.6,
              [ok("replay", "18 of 20 unchanged; 2 cache refactors now keep tenant TTLs"), ok("regression", "search-svc suite passes"),
               ok("contradiction"), ok("weakens_eval"), ok("scope")], "auto_merge"),
        _edit("MEM-302", "agent:atlas", "add", "agent", "feedback", agents["agent:atlas"][3]["text"], "PR-4203", -8.5,
              [ok("replay", "20 of 20 unchanged"), ok("contradiction"), ok("weakens_eval"), ok("scope")], "auto_merge"),
        _edit("MEM-309", "agent:atlas", "add", "agent", "discovery", agents["agent:atlas"][5]["text"], "PR-4318", -0.02,
              [("replay", "fail", "PR-4318's replay merges with the double-charge bug still in it"),
               ("regression", "fail", "REG-118 is deterministic: 0 flaky runs in 40"),
               ("contradiction", "warn", "Conflicts with forge's entry f-3 on idempotency keys"),
               ("weakens_eval", "fail", "Tells the agent to retry a failing regression eval"), ok("scope")], "block",
              note="Written after PR-4318's first attempt failed REG-118. Blocked: an entry that weakens an eval never lands, whatever the other checks say."),
        _edit("MEM-310", "agent:atlas", "add", "agent", "feedback", agents["agent:atlas"][4]["text"], "PR-4318", -0.01,
              [ok("replay", "20 of 20 unchanged; PR descriptions now list affected services"), ok("contradiction"), ok("weakens_eval"), ok("scope")], "auto_merge"),
        _edit("MEM-311", "agent:forge", "promote", "org", "outcome", org[2]["text"], "INC-2291", 0.0,
              [ok("replay", "Replayed PR-4318's first attempt with the entry: atlas keeps the key and REG-118 passes"),
               ok("regression", "REG-118 and REG-122 pass"), ok("contradiction"), ok("weakens_eval"),
               ("scope", "warn", f"Organization scope: waiting for {approver}")], "human_review",
              note="Proposed by consolidation: forge learned this from INC-2291, but the lesson stayed in forge's memory, so atlas repeated the mistake in PR-4318."),
        _edit("MEM-305", "agent:quill", "add", "agent", "outcome", agents["agent:quill"][1]["text"], "PR-4222", -15.9,
              [ok("replay"), ok("regression", "web-frontend suite passes"), ok("contradiction"), ok("weakens_eval"), ok("scope")], "auto_merge"),
        _edit("MEM-307", "agent:patch", "update", "agent", "outcome", agents["agent:patch"][3]["text"], "consolidation", -2.8,
              [ok("replay", "20 of 20 unchanged"), ok("contradiction", "Merges two entries that said the same thing"), ok("scope")], "auto_merge",
              note="Merged by consolidation."),
    ]
    total = len(org) + sum(len(v) for v in agents.values())
    run = {"day": 0.0, "trigger": "PR-4318 approved (also runs nightly at 02:00)", "traces": 47, "outcomes": 9,
           "actions": [("promote", "MEM-311", "Share forge's INC-2291 lesson with every agent: atlas just repeated it in PR-4318"),
                       ("flag", "MEM-309", "Blocked edit from atlas: it tried to treat REG-118 as flaky"),
                       ("keep", "", f"{total - 2} entries unchanged")],
           "earlier": [("merge", "MEM-307", "patch: merged two notifications entries", -2.8),
                       ("prune", "MEM-289", "forge: removed an entry contradicted by INC-2291", agents["agent:forge"][2]["day"])]}
    stats = {"entries": total, "edits": len(edits), "blocked": sum(e["decision"] == "block" for e in edits),
             "pending": sum(e["decision"] == "human_review" for e in edits), "pruned": sum(e["op"] in ("remove", "update") for e in edits)}
    return {"signals": SIGNALS, "checks": CHECKS, "org": org, "agents": agents, "edits": edits, "consolidation": run, "stats": stats,
            "rules": w.cfg.get("memory", {})}
