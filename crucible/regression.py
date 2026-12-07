"""Incident -> regression eval: extract the failing trace, write an assertion, add it to the service's suite."""
from .models import RegressionEval

SUMMARIES = {
    "retry": "Duplicate charges on payment capture retries", "ledger": "Ledger entries double-posted during failover",
    "refunds": "Partial refunds rounded to the wrong currency unit", "capture": "Capture requests timed out under load",
    "webhooks": "Webhook signatures rejected after key rotation", "cart": "Cart totals dropped promo lines on merge",
    "pricing": "Regional prices served from the wrong price book", "tax": "Tax rounded per line instead of per order",
    "session": "Sessions expired early for logged-in shoppers", "cache": "Stale results served after cache key change",
    "ranking": "Ranking model returned empty results for long queries", "indexing": "Index lag above 20 minutes",
    "query-parser": "Quoted queries parsed as wildcard", "checkout-ui": "Pay button disabled on Safari",
    "nav": "Navigation menu failed to render on mobile", "a11y": "Focus trapped in address form", "bundle": "JS bundle 404 after deploy",
    "email": "Order confirmation emails delayed by 2 hours", "push": "Push notifications sent twice", "templates": "Template variables rendered raw",
    "timeouts": "Upstream timeouts cascaded into 5xx", "pooling": "Connection pool exhausted under burst traffic", "tls": "TLS handshake failures to payment gateway",
}
ASSERTIONS = {"retry": "Retries must reuse the original idempotency key", "ttl": "Cache TTL must honour per-tenant overrides"}


def summary(service, area):
    return SUMMARIES.get(area, f"{area} failure in {service}")


def make(inc, by, day):
    assertion = ASSERTIONS.get(inc.area, f"{inc.summary.split(' on ')[0]} must not recur")
    trace = [f"POST /{inc.service}/{inc.area}  req_id=7f3a…  -> " + ("502 (upstream timeout)" if inc.area == "retry" else "200 (unexpected payload)"),
             f"retry #1  same request, new idempotency_key=k-91c2…  -> 200" if inc.area == "retry"
             else f"{inc.area}: state diverged from expected snapshot",
             f"assert {assertion.lower().replace(' ', '_')[:48]}  # FAILED on replay"]
    return RegressionEval("", inc, inc.service, inc.area, assertion, trace, by, round(day, 2))


def record_runs(w):
    """Every change touching the eval's service after it was created runs it."""
    for r in w.regs:
        r.runs = [(c.id, c.blocked_by != r.id) for c in w.changes if r.service in c.affected and c.created > r.created]


def generate(w, inc_id, by="You"):
    inc = w.inc_by_id[inc_id]
    existing = next((r for r in w.regs if r.incident == inc_id), None)
    if existing:
        return existing, False
    r = make(inc, by, 0.0)
    r.id, r.incident = f"REG-{max(int(x.id[4:]) for x in w.regs) + 1}", inc.id
    w.regs.append(r)
    return r, True


def stats(w):
    covered = {}
    for r in sorted(w.regs, key=lambda r: r.created):
        covered.setdefault((r.service, r.area), r.created)
    repeats = [i for i in w.incidents if (i.service, i.area) in covered and covered[i.service, i.area] < w.by_id[i.change].created]
    return {"generated": sum(1 for r in w.regs), "repeat_incidents": len(repeats),
            "pre_merge_catches": sum(1 for c in w.changes if c.blocked_by.startswith("REG"))}
