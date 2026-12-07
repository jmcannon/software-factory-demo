"""Trust ledger: replay 180 days of fates through the promote and demote rules in factory.yaml."""
from bisect import bisect_right
from collections import defaultdict

from .models import TrustEvent

GRID = ["checkout-api", "payments-svc", "search-svc", "web-frontend", "notifications"]
LEVELS = ["Observe", "Supervised", "Gated", "Trusted", "Autonomous"]
# levels on day -180, when the factory switched trust on: "*" is the default for every other service
INITIAL = {"agent:atlas": {"*": 1}, "agent:forge": {"*": 1, "payments-svc": 2},
           "agent:quill": {"*": 0, "web-frontend": 2}, "agent:patch": {"*": 2}}
SEVERE = ("reverted", "incident")


def replay(w):
    cfg = w.cfg["trust"]
    pr, dm, mx = cfg["promote"], cfg["demote"], cfg["max_level"]
    level, hist, since = {}, {}, {}
    for a, init in INITIAL.items():
        for s in GRID:
            level[a, s] = init.get(s, init["*"])
            hist[a, s], since[a, s] = [(-180.0, level[a, s])], -180.0
    cells = defaultdict(list)
    for c in w.changes:
        if c.author in INITIAL:
            for s in c.affected:
                cells[c.author, s].append(c)
    demotions = sorted((i.opened + 1.0, i) for i in w.incidents
                       if i.sev <= dm["on_incident_sev_at_most"] and w.by_id[i.change].author in INITIAL)
    events = []

    def move(a, s, to, day, reason, evidence):
        events.append(TrustEvent(a, s, level[a, s], to, round(day, 2), reason, evidence))
        level[a, s], since[a, s] = to, day
        hist[a, s].append((day, to))

    for day in range(-179, 1):
        while demotions and demotions[0][0] <= day:
            d, inc = demotions.pop(0)
            a, s = w.by_id[inc.change].author, inc.service
            if s in GRID and level[a, s] > 0:
                move(a, s, max(0, level[a, s] - dm["levels"]), d, f"{inc.id} (sev {inc.sev}) caused by {inc.change}",
                     {"incident": inc.id, "change": inc.change, "rule": f"demote.on_incident_sev_at_most: {dm['on_incident_sev_at_most']}"})
        for (a, s), cs in cells.items():
            if level[a, s] >= mx[w.services[s].tier]:
                continue
            start = max(since[a, s], day - pr["window_days"])
            seen = [c for c in cs if start < c.merged <= day - 7]
            if len(seen) < pr["min_changes"]:
                continue
            bad = [c for c in seen if c.fate.label in SEVERE and c.merged + c.fate.days_to_label <= day]
            incs = [i for i in w.incidents if i.service == s and w.by_id[i.change].author == a
                    and start < i.opened <= day and i.sev <= pr["no_incident_sev_at_most"]]
            if len(bad) / len(seen) <= pr["max_bad_rate"] and not incs:
                move(a, s, level[a, s] + 1, day, f"{len(seen)} changes in {pr['window_days']} days, {len(bad)} reverted or incident",
                     {"changes": len(seen), "bad": len(bad), "bad_rate": round(len(bad) / len(seen), 3), "incidents": 0,
                      "rule": f"promote: min_changes {pr['min_changes']}, max_bad_rate {pr['max_bad_rate']}"})
    return events, hist


def level_at(w, author, service, day):
    h = w.levels[author, service]
    return h[bisect_right([d for d, _ in h], day) - 1][1]


def trust_for(w, c, day):
    """An agent's effective level on a change is its lowest level across the services the change can break."""
    if c.author not in INITIAL:
        return -1
    lv = {s: level_at(w, c.author, s, day) for s in c.affected}
    c.latent["trust_svc"] = min(lv, key=lv.get)
    return lv[c.latent["trust_svc"]]
