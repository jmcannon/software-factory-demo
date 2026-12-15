# Software Factory

A clickable, fully simulated demo of a software factory whose eval layer grades every code change twice: once before merge (a prediction) and again after deploy (a verdict). Then it grades the graders. **Every number is simulated** from seed 42.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py            # builds dist/, serves http://localhost:8000, opens the browser
```

The site is plain files: `scripts/build_static.py` asks the FastAPI app (`api.py`) for every view and saves each answer as JSON in `dist/api/`, next to a copy of `web/`. Every number comes from seed 42, so nothing needs a server at view time. `run.py` serves `dist/` exactly as GitHub Pages will.

## Publish on GitHub Pages

1. Push this repo to GitHub (on a free GitHub plan, Pages needs the repo to be public).
2. In the repo, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Push to `main`. `.github/workflows/pages.yml` runs the tests, builds `dist/`, and publishes it to `https://<user>.github.io/<repo>/`. Every later push redeploys.

- **Offline:** run `.venv/bin/python scripts/vendor.py` once while online. `index.html` falls back to `web/vendor/` when the CDNs are unreachable (fonts fall back to system fonts).
- **About this project** (top right) explains the idea in plain words, with diagrams. Every page opens with a collapsible "What is this page?" box, and **ⓘ How this works** adds a guided overlay.
- **Tests:** `.venv/bin/python -m pytest -q` checks determinism, the hero storyline, every API route, and the static build.
- **Branding:** replace the CSS variables at the top of `web/styles.css` and drop your own logo into `web/assets/logo.svg`.

## Demo path (about 7 minutes)

1. **Factory Floor:** about 66% of changes come from agents. PR-4318 sits in Rollout.
2. **Change Scorecard, PR-4318:** blocked on its first attempt when REG-118 failed, then human-approved after the fix; 86% safe, and PR-4127 at the top of similar past changes with an incident badge.
3. **Incident to Eval, INC-2291:** how REG-118 was generated. Click **Generate regression eval** on INC-2340 to show it live.
4. **Trust Ledger:** forge × payments-svc, demoted from 3 to 1 by rule, with the evidence.
5. **Agent Memory:** atlas's memory file. MEM-309 ("REG-118 is flaky") was blocked because it would weaken an eval; on forge, MEM-311 proposes sharing the INC-2291 lesson with every agent.
6. **Eval the Evals:** gate v1 vs v2 reliability diagram, plus the ignored-finding list topped by PR-4203.
7. **Outcomes:** agents vs humans on failure rate and cost per good change.
8. **Policy:** drag the what-if slider.

## How it fits together

| File | Role |
| --- | --- |
| `crucible/simulate.py` | Seeded 180-day world, scripted heroes (PR-4127, INC-2291, REG-118, PR-4203, PR-4318) |
| `crucible/evals/premerge.py` | Seven evaluators, risk logit, gate decision from `factory.yaml` |
| `crucible/calibration.py` | Gate v2 = Platt scaling fitted on v1-era fates; reliability bins, Brier, ECE, evaluator precision |
| `crucible/trust.py` | Replays history through the promote and demote rules; the INC-2291 demotion falls out of them |
| `crucible/evals/postmerge.py` | Rollouts, KPI attribution with 95% intervals, DORA, survival, cost per good change |
| `crucible/regression.py` | Incident to regression eval |
| `crucible/memory.py` | Agent Memory concept view: scripted memory files, graded memory edits, consolidation |
| `crucible/live.py` | Factory Floor snapshot: in-flight cards, recent events, PR-4318's blocked-then-approved state |
| `api.py` | FastAPI routes, one per view |
| `scripts/build_static.py` | Saves every route's answer as JSON for the static site |
| `web/` | Alpine.js + Tailwind + ECharts; reads `api/*.json` |

Hidden `true_risk` drives each change's fate and is never sent to the UI. The hero changes' scores are fixed by the script; the gate formula reproduces them from their evaluator signals.
