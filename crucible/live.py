"""Factory-floor snapshot: in-flight cards and recent events, with PR-4318 shown where its story ends."""
from collections import deque
from dataclasses import asdict

from .evals import premerge
from .models import Finding, KpiDelta

STAGES = ["Plan", "Code", "Pre-merge evals", "Gate", "Rollout", "Production"]


HERO_DIFF = [
    ("@@", "shared-http-client/retry_policy.py"),
    (" ", "class RetryPolicy:"),
    ("-", "    max_attempts: int = 2"),
    ("+", "    max_attempts: int = 4"),
    ("+", "    backoff: Backoff = Backoff.exponential(base_ms=50, cap_ms=800)"),
    (" ", ""),
    (" ", "    def prepare(self, request, attempt):"),
    ("-", "        return request"),
    ("+", "        headers = {**request.headers, \"Idempotency-Key\": new_key()}", "llm_review|low|Consider whether callers rely on a stable key across attempts."),
    ("+", "        return request.copy(headers=headers)", "regression|high|REG-118: replayed INC-2291 trace sends two captures with different idempotency keys."),
    ("@@", "shared-http-client/client.py"),
    ("-", "    self.retry = RetryPolicy() if opts.retry else None"),
    ("+", "    self.retry = opts.retry or RetryPolicy()   # retries now on by default"),
]


class Live:
    def __init__(self, w):
        self.w = w
        self.cards = [self._card(c, k % 6) for k, c in enumerate(w.inflight[:17])]
        self.events = deque(self._history_events(), maxlen=50)
        h = w.hero
        reg = next(e for e in h.evals if e.evaluator == "regression")
        reg.status = "pass"
        self.block = premerge.gate(h, w, p_override=0.14, blocked=(
            "regression_eval_failed", "REG-118 failed: it replays the INC-2291 trace and this change sends a new idempotency key on each retry. "
            "Any failing regression eval blocks, whatever the score."))
        self.final = premerge.gate(h, w, p_override=0.14)
        self.kpis = [KpiDelta("p95_latency", -38.0, -52.0, -24.0, "ms", "down"), KpiDelta("conversion", 0.2, -0.1, 0.5, "%", "up")]
        reg.findings = [Finding("shared-http-client/retry_policy.py", 41, "high", "First run failed: REG-118 replayed the INC-2291 trace and saw two "
                                "captures with different idempotency keys. Passed after atlas's fix.")]
        # PR-4318 is shown where the story ends: blocked by REG-118, fixed, approved, rolling out at 10%
        self.hero = {"started": True, "stage": 4, "evals": [asdict(e) for e in h.evals], "attempt": 2, "gate": asdict(self.final),
                     "previous_gate": asdict(self.block), "rollout": [1, 10], "kpis": [asdict(k) | {"significant": k.significant} for k in self.kpis],
                     "done": True, "approved_by": "Priya Raman"}
        self.cards.append(self._card(h, 4, hero=True))
        story = [("stage_change", "info", f"{h.id} opened by agent:atlas"), ("gate_decision", "bad", f"{h.id} BLOCKED by gate: REG-118 failed"),
                 ("memory", "bad", "MEM-309 BLOCKED: agent:atlas tried to remember that REG-118 is flaky"),
                 ("stage_change", "info", f"{h.id} fix pushed: REG-118 passes"),
                 ("gate_decision", "info", f"{h.id} human review (P(bad) 0.14), approved by Priya Raman"),
                 ("memory", "info", "MEM-311 proposed by consolidation: share the INC-2291 lesson with every agent (human review)"),
                 ("rollout_step", "info", f"{h.id} feature flag at 10%: p95 −38 ms")]
        self.events.extend({"type": t, "id": h.id, "level": lv, "day": 0, "text": x} for t, lv, x in story)

    # ---- cards and events ----------------------------------------------------------------
    def _card(self, c, stage, hero=False):
        return {"id": c.id, "title": c.title, "author": c.author, "services": c.services, "stage": stage, "hero": hero,
                "risk": c.gate.p_bad if c.gate else None, "dots": [e.status for e in c.evals] if stage >= 2 else [], "tag": ""}

    def _history_events(self):
        w, out = self.w, []
        for c in w.changes[-40:]:
            out.append({"type": "gate_decision", "id": c.id, "level": "info", "day": c.merged,
                        "text": f"{c.id} {c.gate.decision.replace('_', ' ')} (P(bad) {c.gate.p_bad:.2f})"})
        for i in w.incidents:
            if i.opened > -14:
                out.append({"type": "incident", "id": i.id, "level": "bad", "day": i.opened, "text": f"{i.id} sev {i.sev} on {i.service}: {i.summary}"})
        return sorted(out, key=lambda e: e["day"])
