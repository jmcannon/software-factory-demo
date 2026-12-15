"""Guards for the demo: determinism, the hero storyline, and an API smoke test."""
from fastapi.testclient import TestClient

from crucible import calibration, trust
from crucible.evals import postmerge
from crucible.simulate import World

W = World()


def test_deterministic():
    a, b = World(), World()
    assert [(c.id, c.gate.p_bad, c.fate.label) for c in a.changes] == [(c.id, c.gate.p_bad, c.fate.label) for c in b.changes]
    assert calibration.report(a) == calibration.report(b)


def test_world_shape():
    assert 950 <= len(W.changes) <= 1150
    mix = postmerge.outcomes(W)["mix"]
    assert 0.74 <= mix["clean"] / sum(mix.values()) <= 0.82
    rep = calibration.report(W)
    assert rep["v2"]["brier"] < rep["v1"]["brier"] and rep["v2"]["ece"] < rep["v1"]["ece"]


def test_hero_storyline():
    c = W.by_id["PR-4127"]
    assert (c.author, c.services, c.gate.p_bad, c.gate.decision) == ("agent:forge", ["payments-svc"], 0.04, "auto_merge")
    inc = W.inc_by_id["INC-2291"]
    assert (inc.sev, inc.change, round((inc.resolved - inc.opened) * 1440)) == (2, "PR-4127", 47)
    demo = [e for e in W.trust_events if e.reason.startswith("INC-2291")]
    assert [(e.author, e.service, e.from_level, e.to_level) for e in demo] == [("agent:forge", "payments-svc", 3, 1)]
    reg = next(r for r in W.regs if r.id == "REG-118")
    assert (reg.incident, reg.created, reg.description) == ("INC-2291", -29.0, "Retries must reuse the original idempotency key")
    d = W.by_id["PR-4203"]
    assert d.fate.incident == "INC-2340" and W.inc_by_id["INC-2340"].sev == 3
    assert calibration.report(W)["dismissed"][0]["change"] == "PR-4203"
    h = W.hero
    assert (h.id, h.author, h.trust, trust.level_at(W, "agent:atlas", "payments-svc", 0)) == ("PR-4318", "agent:atlas", 2, 2)


def test_api_smoke():
    import api
    with TestClient(api.app) as client:
        for path in ["summary", "meta", "floor", "changes", "changes/PR-4318", "changes/PR-4127", "outcomes", "calibration",
                     "trust", "memory", "incidents", "incidents/INC-2291", "policy"]:
            assert client.get(f"/api/{path}").status_code == 200, path
        sc = client.get("/api/changes/PR-4318").json()
        assert sc["similar"][0]["id"] == "PR-4127" and sc["similar"][0]["fate"] == "incident"
        assert client.post("/api/incidents/INC-2340/generate-eval").json()["created"]
        m = client.get("/api/memory").json()
        assert {e["id"]: e["decision"] for e in m["edits"]}["MEM-309"] == "block"
        assert client.get("/api/meta").json()["mems"]["MEM-311"] == "agent:forge"


def test_static_build(tmp_path):
    from scripts.build_static import build
    assert build(tmp_path) > 1000
    for f in ["index.html", "app.js", "api/meta.json", "api/outcomes.30.json", "api/changes/PR-4318.json", "api/memory.json",
              "api/incidents/INC-2340/generate-eval.json"]:
        assert (tmp_path / f).exists(), f
