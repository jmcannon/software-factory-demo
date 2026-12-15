/* Software Factory front end: one Alpine component, hash routing, static JSON data, ECharts. */
const I = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
const NAV = [
  { id: 'floor', label: 'Factory Floor', q: 'What is the factory doing right now?', icon: I('<rect x="3" y="4" width="5" height="16" rx="1"/><rect x="10" y="4" width="5" height="10" rx="1"/><rect x="17" y="4" width="4" height="13" rx="1"/>') },
  { id: 'changes', label: 'Change Scorecard', q: 'Should this ship, and why?', icon: I('<path d="M9 4h6v3H9z"/><path d="M7 5H5v16h14V5h-2"/><path d="m9 14 2 2 4-4"/>') },
  { id: 'outcomes', label: 'Outcomes', q: 'What happened to what we shipped?', icon: I('<path d="M3 20h18"/><path d="m4 16 5-5 4 3 7-8"/>') },
  { id: 'evals', label: 'Eval the Evals', q: 'Can we trust the gate?', icon: I('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><path d="M12 12 20 4"/>') },
  { id: 'trust', label: 'Trust Ledger', q: 'Who is allowed to do what, and why?', icon: I('<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6z"/><path d="m9 12 2 2 4-4"/>') },
  { id: 'memory', label: 'Agent Memory', q: 'What have the agents learned, and who checked it?', icon: I('<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/><path d="M9 8h6"/>') },
  { id: 'incidents', label: 'Incident to Eval', q: 'Does every failure make us stronger?', icon: I('<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>') },
  { id: 'policy', label: 'Policy', q: 'What are the rules, and what did they do?', icon: I('<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4"/><path d="m10 12-2 2 2 2m4-4 2 2-2 2"/>') },
];
const EXPLAIN = {
  floor: [['KPI tiles', 'Outcomes, trust and money at a glance. Failure rate is split agent vs human; calibration error is how far the gate\'s predictions sit from what production actually did.', 'floor-kpis'],
    ['The pipeline', 'Each change moves from Plan to Production. The ring is the gate\'s P(bad); the dots are the seven pre-merge evaluators.', 'floor-pipe'],
    ['The gate', 'The gate applies factory.yaml. A failing regression eval blocks a change whatever its score.', 'floor-gate'],
    ['Recent events', 'The latest pipeline events. Gate blocks and incidents are highlighted, and every ID links to its detail page.', 'floor-feed']],
  changes: [['Decision and rule', 'The gate decision, the policy rule that fired (quoted from factory.yaml), and the one-sentence explanation it stored.', 'sc-head'],
    ['Calibrated risk', 'P(bad) is a probability, not a pass/fail. The band is the observed bad-rate interval of the calibration bin it lands in. The bar shows how far each evaluator moved this change from the fleet average.', 'sc-risk'],
    ['Evaluators', 'Status, score, duration and cost. Failing regression evals are pinned to the top and link to the incident that created them. Test failures are weighted by each test\'s flake rate.', 'sc-evals'],
    ['Memory', 'The five most similar past changes and what actually happened to them: the prediction sits next to the outcome.', 'sc-similar']],
  outcomes: [['Fate funnel', 'Every merged change is tracked for 30 days. The worst outcome in the window wins.', 'oc-funnel'],
    ['Survival', 'Share of each author\'s changes still clean N days after merge.', 'oc-survival'],
    ['DORA, split', 'The four DORA metrics, weekly, agents vs humans.', 'oc-dora'],
    ['Business impact', 'Canary and flag cohorts attribute KPI deltas to single changes, with 95% intervals. Only intervals that exclude zero count.', 'oc-attr']],
  evals: [['Reliability diagram', 'Each point is a bin of predictions. On the diagonal, predicted risk equals observed bad rate. Gate v1 was overconfident; v2 was recalibrated on observed fates.', 'ev-rel'],
    ['Scores', 'Brier score and expected calibration error: lower is better.', 'ev-scores'],
    ['Evaluator leaderboard', 'Catch rate = bad changes flagged; noise rate = clean changes flagged. Pre-merge blocks count as catches.', 'ev-board'],
    ['Ignored, then bad', 'Findings a human dismissed whose change later went bad. They feed each evaluator\'s precision.', 'ev-ignored']],
  trust: [['The grid', 'Each agent holds a level (0-4) per service. Levels gate what it may do there.', 'tr-grid'],
    ['Earned and revoked', 'Levels move only by rule: promotions need a clean record, an incident at sev 2 or worse demotes two levels.', 'tr-detail'],
    ['Rules as code', 'The thresholds come from factory.yaml.', 'tr-rules']],
  memory: [['Memory file', 'What the agent reads at the start of every task. Organization memory is shared and read-only; agent memory is its own. Each entry is tagged with the signal that produced it.', 'mem-file'],
    ['Edits are changes', 'A memory edit changes behaviour without changing code, so it runs five checks first. An edit that would weaken an eval is blocked, whatever else it scores.', 'mem-edits'],
    ['Consolidation', 'A job reads recent traces and outcomes, merges duplicates, prunes contradicted entries and proposes sharing lessons across agents.', 'mem-dream'],
    ['Rules as code', 'The memory rules come from factory.yaml, next to the gate and trust rules.', 'mem-rules']],
  incidents: [['Incidents', 'Every incident is joined to the change that caused it.', 'in-list'],
    ['Timeline and trace', 'Deploy, alert, rollback, resolution, and the failing trace.', 'in-detail'],
    ['Generate regression eval', 'One click turns the trace into an eval that every future change to the service must pass.', 'in-gen'],
    ['The payoff', 'Incidents covered by an eval have not repeated.', 'in-stats']],
  policy: [['Config as code', 'factory.yaml drives the gate, rollout, fate labelling and trust.', 'po-yaml'],
    ['Fire counts', 'Each badge counts how often the rule fired in the last 30 days. Click one to see the changes.', 'po-badges'],
    ['What-if', 'Move the critical-tier threshold and replay six months of history against it.', 'po-whatif']],
};
// "What is this page?" boxes: a headline, plain-language purpose, and what is on screen.
// **double asterisks** render as bold; PR-/INC-/REG- ids become links.
const INTRO = {
  floor: { title: 'Mission control for an AI-run software factory',
    what: 'A view of every code change moving through the delivery pipeline, from planning to production. **Most changes here are written by AI coding agents**; the rest by engineers.',
    items: [['Health at a glance', 'Five numbers for the whole factory: volume, how much the agents write, how often changes fail, how accurate the gate\'s predictions are, and what a successful change costs.'],
      ['The pipeline', 'Six columns, one per stage. Each card is one change (a pull request) and moves right as it progresses.'],
      ['Reading a card', 'The ring is the **predicted chance the change goes bad**; the dots are the seven automated checks (green pass, amber warning, red fail).'],
      ['Recent events', 'A log of what just happened. **Red rows** are blocked changes and incidents.']] },
  changes: { title: 'Should this change ship, and why?',
    what: 'The report card for a single change. **Before merge**, the factory predicts how likely it is to cause trouble. **After deploy**, it records what actually happened.',
    items: [['Gate decision', 'Auto-merge, send to a human, or block, plus the **exact policy rule** that decided it.'],
      ['Risk score', 'The predicted probability the change goes bad, P(bad). **0.14 means a 14% chance**, or 86% safe.'],
      ['Evaluators', 'The seven automated checks, each with its result, time taken and cost. Click a row for details.'],
      ['Similar past changes', 'Earlier changes that looked like this one, and **what happened to them**.'],
      ['Rollout and impact', 'How the change is being released, and its measured effect on latency and conversion.']] },
  outcomes: { title: 'What actually happened to everything we shipped',
    what: 'Every merged change is watched for **30 days** and given a fate: clean, reworked, slowed things down, reverted, or caused an incident.',
    items: [['Fate funnel', 'Of all merged changes, how many stayed healthy for 7 days, for 30 days, and needed no follow-up at all.'],
      ['Survival curve', 'For each agent and for humans, the share of changes **still trouble-free** N days after merge.'],
      ['DORA metrics', 'The four industry-standard measures of delivery speed and stability, **agents vs humans**.'],
      ['Impact and cost', 'The changes with the largest measured effect on latency or business metrics, and what each good change costs in AI and testing spend.']] },
  evals: { title: 'Can we trust the gate?',
    what: 'The gate predicts risk before merge. This page **checks those predictions against what really happened** in production, the way you would check a weather forecaster against the weather.',
    items: [['Reliability diagram', 'If the gate says "20% risk", about 20% of those changes should go bad. Points on the diagonal are honest. The old gate (**v1, grey**) was overconfident; the recalibrated gate (**v2, blue**) sits close to the line.'],
      ['Accuracy scores', 'Brier score and calibration error: two standard measures of prediction quality. **Lower is better.**'],
      ['Evaluator leaderboard', 'For each automated check: how many bad changes it caught, how often it raised a false alarm, and what each real catch cost.'],
      ['Ignored, then bad', 'Warnings a human reviewer **dismissed** where the change later failed.']] },
  trust: { title: 'Who is allowed to do what, and why',
    what: 'Each AI agent **earns autonomy separately for each service**, based on its track record there. Good results earn promotions; incidents cause demotions.',
    items: [['The grid', 'Agents down the side, services across the top. Each cell shows the current level (**L0 to L4**) and a sparkline of the last six months.'],
      ['The evidence', 'Click any cell to see every promotion and demotion, the rule that triggered it, and the changes behind it.'],
      ['The rules', 'Promotion and demotion thresholds straight from the policy file, and what each level allows.']] },
  memory: { title: 'What the agents have learned, and who checked it',
    what: 'Each agent keeps a **memory file** it reads before every task, fed by its outcomes, review notes and discoveries. A memory edit changes how an agent behaves **without any code changing**, so the factory grades every edit the way it grades a pull request.',
    items: [['Memory file', 'Pick an agent to see what it remembers, where each lesson came from (PR-, INC- and review links), and what was pruned.'],
      ['Memory edits', 'Every change to memory, with its five checks and the decision. MEM-309 shows why this matters: atlas tried to remember that **REG-118 is flaky**, and the gate blocked it.'],
      ['Consolidation', 'The cleanup job that keeps memory short and true, and proposes **sharing a lesson with every agent** when one agent learns it the hard way.']] },
  incidents: { title: 'Every failure becomes a permanent test',
    what: 'When something breaks, the factory turns the failure into a **regression eval** that every future change to that service must pass, so **the same bug cannot ship twice**.',
    items: [['The payoff', 'How many regression evals have been created from incidents, and how many incidents have repeated since. **The goal is zero.**'],
      ['Incident list', 'All incidents, newest first, each linked to the change that caused it.'],
      ['Incident detail', 'Timeline (deploy, alert, rollback, resolved), the failing trace, and the regression evals generated from it.']] },
  policy: { title: 'The rules behind every decision, as code',
    what: 'One file, **factory.yaml**, controls the gate, how changes roll out, how outcomes are labelled and how agents earn trust.',
    items: [['The policy file', 'The badge at the end of each rule counts **how often it fired** in the last 30 days. Click one to see which changes.'],
      ['What-if simulator', 'Move the slider to change the auto-merge risk threshold for critical services, and see **how many past changes would have slipped through** and gone bad.']] },
};
const SIGNAL = { seed: 'seed', feedback: 'feedback', outcome: 'outcome', discovery: 'discovery' };
const CHECK_NAMES = { replay: 'Trajectory replay', regression: 'Regression evals', contradiction: 'Contradiction check', weakens_eval: 'Weakens an eval?', scope: 'Scope and approver' };
const OP = { add: '+ add', remove: '− remove', update: '↺ merge', promote: '⇡ share org-wide' };
const STAGE_TIPS = ['The agent or engineer has picked up the task.', 'Code is being written and pushed.', 'Seven automated checks score the change before it can merge.',
  'Policy decides: auto-merge, human review, or block.', 'The change is released to users gradually while health metrics are watched.', 'Fully released. The factory keeps watching it for 30 days.'];
const FATE = { clean: '✓ clean', reworked: '↺ reworked', perf_regression: '⏱ perf regression', reverted: '⟲ reverted', incident: '⚠ incident', pending: '◔ watching' };
const DECISION = { auto_merge: '✓ Auto-merge', human_review: '◐ Human review', block: '✕ Blocked' };
const EVAL_NAMES = { tests: 'Unit and integration tests', static: 'Static analysis', security: 'Security scan', blast: 'Blast radius', llm_review: 'LLM review rubric', regression: 'Regression evals', similarity: 'Historical similarity' };
const AVAR = { 'agent:atlas': '--s1', 'agent:forge': '--s2', 'agent:quill': '--s3', 'agent:patch': '--s4', human: '--s5' };
const cvar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const dayDate = d => new Date(Date.UTC(2026, 11, 10, 9) + d * 864e5);
const charts = {};
// /api/outcomes?window=30 -> api/outcomes.30.json (relative, so the site works under a GitHub Pages sub-path).
// Must match data_path() in scripts/build_static.py.
const dataUrl = p => { const [path, win] = p.replace(/^\/api\//, '').split('?window='); return `api/${path}${win ? '.' + win : ''}.json`; };

function chart(id, option) {
  const el = document.getElementById(id);
  if (!el) return;
  if (charts[id] && charts[id].getDom() !== el) { charts[id].dispose(); delete charts[id]; }
  charts[id] = charts[id] || echarts.init(el, null, { renderer: 'svg' });
  const txt = cvar('--muted'), bd = cvar('--border');
  charts[id].setOption({
    animationDuration: 600, textStyle: { fontFamily: 'Inter', color: txt }, grid: { left: 44, right: 16, top: 24, bottom: 28, containLabel: false },
    tooltip: { trigger: 'axis', backgroundColor: cvar('--surface'), borderColor: bd, textStyle: { color: cvar('--text'), fontSize: 12 } },
    legend: { top: 0, right: 0, textStyle: { color: txt, fontSize: 11 }, itemWidth: 12, itemHeight: 4 }, ...option,
  }, true);
}
const axis = (extra = {}) => ({ axisLine: { lineStyle: { color: cvar('--border') } }, splitLine: { lineStyle: { color: cvar('--border'), opacity: .5 } }, axisLabel: { color: cvar('--muted'), fontSize: 11 }, ...extra });
const line = (name, data, color, extra = {}) => ({ name, type: 'line', data, showSymbol: false, smooth: .2, lineStyle: { width: 2, color }, itemStyle: { color }, connectNulls: true, ...extra });

document.addEventListener('alpine:init', () => {
  Alpine.directive('num', (el, { expression, modifiers }, { evaluateLater, effect }) => {
    const get = evaluateLater(expression); let cur = null;
    const fmt = x => modifiers.includes('pct') ? (x * 100).toFixed(1) + '%' : modifiers.includes('money') ? '$' + x.toFixed(2)
      : modifiers.includes('p2') ? x.toFixed(2) : modifiers.includes('p3') ? x.toFixed(3) : modifiers.includes('f1') ? x.toFixed(1) : Math.round(x).toLocaleString();
    effect(() => get(v => {
      if (v == null || isNaN(v)) { el.textContent = '—'; return; }
      const from = cur ?? 0, t0 = performance.now(); cur = v;
      const step = now => { const k = Math.min(1, (now - t0) / 700); el.textContent = fmt(from + (v - from) * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    }));
  });

  Alpine.data('app', () => ({
    NAV, FATE, DECISION, EVAL_NAMES, SIGNAL, CHECK_NAMES, OP, INTRO, STAGE_TIPS, introClosed: JSON.parse(localStorage.introClosed || '{}'), route: { name: 'floor', id: null }, range: 180,
    meta: null, summary: null, floor: null, sc: null, out: null, cal: null, tr: null, mem: null, magent: 'agent:atlas', incs: null, inc: null, pol: null,
    explain: false, spots: [], split: false, sort: { key: 'catch_rate', dir: -1 }, cell: ['agent:forge', 'payments-svc'],
    ab: null, missing: '', gen: null, badge: null, threshold: 0.05, expanded: {}, jump: '',

    async init() {
      this.meta = await this.api('/api/meta');
      window.addEventListener('hashchange', () => this.go());
      window.addEventListener('resize', () => { Object.values(charts).forEach(c => c.resize()); this.place(); });
      this.$refs.main.addEventListener('scroll', () => this.place(), { passive: true });
      const flip = e => { const h = e.target.closest?.('.help'); if (h) h.classList.toggle('l', h.getBoundingClientRect().left > innerWidth - 300); };
      document.addEventListener('mouseover', flip); document.addEventListener('focusin', flip);
      this.go();
    },
    api: p => fetch(dataUrl(p)).then(r => (r.ok ? r.json() : null)),
    get nav() { return NAV.find(n => n.id === this.route.name) || (this.route.name === 'about' ? { label: 'About this project', q: '' } : NAV[0]); },

    async go() {
      const [name, id] = (location.hash.replace(/^#\/?/, '') || 'floor').split('/');
      Object.values(charts).forEach(c => c.dispose()); for (const k in charts) delete charts[k];
      this.route = { name, id }; this.explain = false; this.spots = []; this.badge = null;
      this.$refs.main.scrollTop = 0;
      await this.load();
    },
    async load() {
      const { name, id } = this.route, w = this.range;
      if (name === 'floor') { [this.summary, this.floor] = await Promise.all([this.api('/api/summary'), this.api('/api/floor')]); }
      if (name === 'changes') { if (!id) return (location.hash = '#/changes/PR-4318'); const d = await this.api(`/api/changes/${id}`); this.missing = d ? '' : id; if (d) this.sc = d; }
      if (name === 'outcomes') this.out = await this.api(`/api/outcomes?window=${w}`);
      if (name === 'evals') this.cal = await this.api(`/api/calibration?window=${w}`);
      if (name === 'trust') this.tr = await this.api('/api/trust');
      if (name === 'memory') { this.magent = 'agent:' + (id || 'atlas'); this.mem = this.mem || await this.api('/api/memory'); }
      if (name === 'incidents') {
        if (!id) return (location.hash = '#/incidents/INC-2291');
        this.gen = null;
        [this.incs, this.inc] = await Promise.all([this.api('/api/incidents'), this.api(`/api/incidents/${id}`)]);
      }
      if (name === 'policy') this.pol = await this.api('/api/policy');
      if (name === 'about' && !this.ab) {
        const [s, cal, inc] = await Promise.all([this.api('/api/summary'), this.api('/api/calibration?window=180'), this.api('/api/incidents')]);
        this.ab = { s, cal, st: inc.stats };
      }
      this.$nextTick(() => this.draw());
    },
    draw() {
      const n = this.route.name;
      if (n === 'changes' && this.sc) this.drawContrib();
      if (n === 'outcomes' && this.out) this.drawOutcomes();
      if (n === 'evals' && this.cal) this.drawReliability();
      if (n === 'policy' && this.pol) this.drawWhatif();
      if (n === 'about' && this.ab) this.drawAbout();
    },
    // About page: the reliability idea in miniature, old gate vs recalibrated gate
    drawAbout() {
      const pts = v => this.ab.cal[v].bins.filter(b => b.n >= 5).map(b => [b.mean_p, b.rate]);
      const mx = Math.min(1, Math.ceil(Math.max(...[...pts('v1'), ...pts('v2')].flat()) * 10 + 0.5) / 10);
      const s = (name, data, c) => ({ name, type: 'line', data, smooth: .15, symbol: 'circle', symbolSize: 8, lineStyle: { width: 2, color: c }, itemStyle: { color: c, borderColor: cvar('--surface'), borderWidth: 2 } });
      chart('ab-rel', {
        grid: { left: 44, right: 14, top: 30, bottom: 40 }, legend: { top: 0, left: 0, textStyle: { color: cvar('--muted'), fontSize: 11 }, itemWidth: 14, itemHeight: 4 },
        tooltip: { trigger: 'item', backgroundColor: cvar('--surface'), borderColor: cvar('--border'), textStyle: { color: cvar('--text'), fontSize: 12 },
          formatter: p => p.seriesName.startsWith('Perfect') ? '' : `${p.seriesName}<br>predicted ${Math.round(p.value[0] * 100)}% · actually ${Math.round(p.value[1] * 100)}%` },
        xAxis: axis({ type: 'value', min: 0, max: mx, name: 'Predicted risk', nameLocation: 'middle', nameGap: 24, nameTextStyle: { color: cvar('--muted'), fontSize: 11 }, axisLabel: { color: cvar('--muted'), fontSize: 10, formatter: v => Math.round(v * 100) + '%' } }),
        yAxis: axis({ type: 'value', min: 0, max: mx, name: 'Actually went bad', nameLocation: 'middle', nameGap: 32, nameTextStyle: { color: cvar('--muted'), fontSize: 11 }, axisLabel: { color: cvar('--muted'), fontSize: 10, formatter: v => Math.round(v * 100) + '%' } }),
        series: [
          { name: 'Perfectly honest', type: 'line', data: [[0, 0], [mx, mx]], symbol: 'none', silent: true, lineStyle: { type: 'dashed', width: 1.5, color: cvar('--muted') } },
          s('First version (overconfident)', pts('v1'), cvar('--v1')), s('After recalibration', pts('v2'), cvar('--s1'))],
      });
    },

    setRange(r) { this.range = r; this.load(); },

    get intro() { return INTRO[this.route.name] || INTRO.floor; },
    get introOpen() { return !this.introClosed[this.route.name]; },
    toggleIntro() { this.introClosed[this.route.name] = this.introOpen; localStorage.introClosed = JSON.stringify(this.introClosed); this.$nextTick(() => this.place()); },

    // ---- explain layer ---------------------------------------------------------------
    toggleExplain() { this.explain = !this.explain; this.$nextTick(() => this.place()); },
    place() {
      if (!this.explain) { this.spots = []; return; }
      this.spots = (EXPLAIN[this.route.name] || []).map(([, , hs], k) => {
        const el = document.querySelector(`[data-hs="${hs}"]`); if (!el) return null;
        const r = el.getBoundingClientRect();
        return { n: k + 1, x: r.left - 8, y: r.top - 8, w: r.width, h: r.height, top: r.top, left: r.left };
      }).filter(Boolean);
    },
    get points() { return EXPLAIN[this.route.name] || []; },

    // ---- formatting ------------------------------------------------------------------
    link(id) { return id.startsWith('MEM-') ? `#/memory/${(this.meta?.mems[id] || 'agent:atlas').slice(6)}` : id.startsWith('PR-') ? `#/changes/${id}` : id.startsWith('INC-') ? `#/incidents/${id}` : id.startsWith('REG-') ? `#/incidents/${this.meta?.regs[id] || ''}` : '#'; },
    rich(s) { return this.linkify(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); },
    linkify(s) { return esc(s).replace(/\b(PR-\d+|INC-\d+|REG-\d+|MEM-\d+)\b/g, m => `<a class="chip" href="${this.link(m)}">${m}</a>`); },
    who(id) { return this.meta?.authors[id]?.name || id; },
    short(id) { return id?.startsWith('agent:') ? id : this.who(id); },
    initials(id) { return id?.startsWith('agent:') ? id[6].toUpperCase() : this.who(id).split(' ').map(x => x[0]).join(''); },
    acolor(id) { return `var(${AVAR[id] || '--muted'})`; },
    rel(d) { return d > -1 ? 'today' : `${Math.round(-d)}d ago`; },
    date(d) { return dayDate(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' }); },
    pct(x, k = 1) { return x == null ? '—' : (x * 100).toFixed(k) + '%'; },
    signed(x, unit, k = 1) { const r = +x.toFixed(k); return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toFixed(k) + (unit === '%' ? '%' : ' ' + unit); },
    spark(vals, w = 120, h = 28) {
      const v = vals.map((x, i) => [i, x]).filter(p => p[1] != null); if (!v.length) return '';
      const lo = Math.min(...v.map(p => p[1])), hi = Math.max(...v.map(p => p[1])), span = hi - lo || 1;
      return v.map(([i, x]) => `${(i / (vals.length - 1) * w).toFixed(1)},${(h - 2 - (x - lo) / span * (h - 4)).toFixed(1)}`).join(' ');
    },
    ring(p) { const c = 2 * Math.PI * 9; return `${Math.min(1, p / 0.5) * c} ${c}`; },
    riskColor(p) { return p == null ? 'var(--border)' : p < 0.1 ? 'var(--good)' : p < 0.25 ? 'var(--warn)' : 'var(--bad)'; },
    cards(stage) { return (this.floor?.cards || []).filter(c => c.stage === stage).sort((a, b) => b.hero - a.hero); },
    get feed() { return (this.floor?.events || []).slice().reverse(); },

    // ---- scorecard ------------------------------------------------------------------
    get evalsSorted() {
      const rank = e => e.evaluator === 'regression' && e.status === 'fail' ? 0 : 1;
      return (this.sc?.evals || []).slice().sort((a, b) => rank(a) - rank(b));
    },
    gauge() {
      const g = this.sc?.gate; if (!g) return null;
      const max = Math.max(0.5, g.band[1] * 1.15), thr = { critical: 0.05, standard: 0.1, low: 0.2 }[this.sc.tier];
      return { max, p: g.p_bad / max * 100, lo: g.band[0] / max * 100, hi: g.band[1] / max * 100, thr: thr / max * 100, thrv: thr };
    },
    drawContrib() {
      if (!this.sc) return;
      const ev = this.sc.evals.filter(e => e.status !== 'skip' && e.status !== 'queued');
      const colors = ['--s1', '--s2', '--s3', '--s4', '--s5', '--s6', '--s7'];
      chart('contrib', {
        grid: { left: 8, right: 8, top: 30, bottom: 22 }, tooltip: { trigger: 'item', backgroundColor: cvar('--surface'), textStyle: { color: cvar('--text') }, formatter: p => `${EVAL_NAMES[p.seriesName]}<br>${p.value > 0 ? '+' : ''}${p.value.toFixed(2)} logit vs fleet average` },
        legend: { top: 0, left: 0, textStyle: { color: cvar('--muted'), fontSize: 10 }, formatter: n => EVAL_NAMES[n].split(' ')[0], itemWidth: 10, itemHeight: 8 },
        xAxis: axis({ type: 'value', name: '← safer  ·  riskier →', nameLocation: 'middle', nameGap: 4, nameTextStyle: { fontSize: 10, color: cvar('--muted') }, axisLabel: { show: false } }),
        yAxis: { type: 'category', data: [''], show: false },
        series: ev.map((e, i) => ({ name: e.evaluator, type: 'bar', stack: 'r', barWidth: 22, data: [e.signal], itemStyle: { color: cvar(colors[i % 7]), borderColor: cvar('--surface'), borderWidth: 2 } })),
      });
    },
    toggle(k) { this.expanded[k] = !this.expanded[k]; },
    goJump() { const v = this.jump.trim().toUpperCase(); if (v) location.hash = `#/changes/${v.startsWith('PR-') ? v : 'PR-' + v}`; },

    // ---- outcomes --------------------------------------------------------------------
    weeks(n) { return Array.from({ length: n }, (_, k) => this.date(-7 * (n - k))); },
    drawOutcomes() {
      const o = this.out, wk = this.weeks(o.weeks), A = cvar('--agent'), H = cvar('--human');
      const stages = ['Merged', 'Survived 7 days', 'Survived 30 days', 'Clean'];
      const fser = this.split ? [['Agents', o.funnel.agent, A], ['Humans', o.funnel.human, H]] : [['All changes', o.funnel.all, cvar('--brand-primary')]];
      chart('funnel', {
        grid: { left: 110, right: 92, top: 24, bottom: 10 }, tooltip: { trigger: 'axis', valueFormatter: v => v + '%' },
        legend: { show: this.split, top: 0, right: 0, textStyle: { color: cvar('--muted') } },
        xAxis: { type: 'value', max: 100, show: false }, yAxis: axis({ type: 'category', data: stages, inverse: true, axisLine: { show: false } }),
        series: fser.map(([n, f, c]) => ({ name: n, type: 'bar', barGap: '15%', data: f.map(x => +(x / f[0] * 100).toFixed(1)), itemStyle: { color: c, borderRadius: [0, 4, 4, 0] },
          label: { show: true, position: 'right', color: cvar('--text'), fontSize: 11, formatter: p => `${f[p.dataIndex]} · ${p.value}%` } })),
      });
      const names = { 'agent:atlas': 'atlas', 'agent:forge': 'forge', 'agent:quill': 'quill', 'agent:patch': 'patch', human: 'humans' };
      chart('survival', {
        grid: { left: 40, right: 60, top: 28, bottom: 26 }, tooltip: { trigger: 'axis', valueFormatter: v => (v * 100).toFixed(1) + '%' },
        xAxis: axis({ type: 'category', data: [...Array(31).keys()].map(d => `day ${d}`), boundaryGap: false, axisLabel: { color: cvar('--muted'), interval: 4, formatter: v => v.slice(4) } }),
        yAxis: axis({ type: 'value', min: v => Math.floor(v.min * 20) / 20, max: 1, axisLabel: { formatter: v => Math.round(v * 100) + '%', color: cvar('--muted') } }),
        series: Object.entries(o.survival).map(([a, s]) => line(names[a], s, cvar(AVAR[a]), { step: 'end', smooth: false, endLabel: { show: true, formatter: names[a], color: cvar('--text'), fontSize: 11 } })),
      });
      const dora = { deploy_frequency: 'Deployments per week', lead_time_h: 'Lead time (median hours)', change_failure_rate: 'Change failure rate', time_to_restore_h: 'Time to restore (median hours)' };
      Object.entries(dora).forEach(([k, t]) => chart(`dora-${k}`, {
        title: { text: t, textStyle: { fontSize: 12, color: cvar('--text'), fontWeight: 600 } }, grid: { left: 40, right: 10, top: 46, bottom: 22 },
        legend: { top: 20, left: 0, textStyle: { color: cvar('--muted'), fontSize: 10 } },
        xAxis: axis({ type: 'category', data: wk, axisLabel: { color: cvar('--muted'), fontSize: 10, interval: Math.ceil(o.weeks / 5) } }),
        yAxis: axis({ type: 'value', axisLabel: { color: cvar('--muted'), fontSize: 10, formatter: v => k === 'change_failure_rate' ? Math.round(v * 100) + '%' : v } }),
        series: [line('agents', o.dora[k].agent, A), line('humans', o.dora[k].human, H)],
      }));
      chart('cost', {
        grid: { left: 44, right: 16, top: 28, bottom: 24 }, tooltip: { trigger: 'axis', valueFormatter: v => v == null ? '—' : '$' + v.toFixed(2) },
        xAxis: axis({ type: 'category', data: wk, axisLabel: { color: cvar('--muted'), fontSize: 10, interval: Math.ceil(o.weeks / 6) } }),
        yAxis: axis({ type: 'value', axisLabel: { formatter: v => '$' + v, color: cvar('--muted') } }),
        series: [line('agents', o.cost.agent, A), line('humans', o.cost.human, H)],
      });
      const ks = o.kpi_series['payments-svc'];
      chart('kpi', {
        grid: { left: 44, right: 16, top: 16, bottom: 24 }, tooltip: { trigger: 'axis', valueFormatter: v => v + ' ms' },
        xAxis: axis({ type: 'category', data: ks.p95.map((_, i) => this.date(i - 180)), axisLabel: { color: cvar('--muted'), fontSize: 10, interval: 29 } }),
        yAxis: axis({ type: 'value', scale: true, axisLabel: { formatter: v => v + 'ms', color: cvar('--muted') } }),
        series: [line('p95', ks.p95, cvar('--s1'), { markPoint: { symbol: 'pin', symbolSize: 26, label: { fontSize: 9, formatter: p => p.data.change.slice(3) },
          data: ks.markers.map(m => ({ coord: [Math.round(m.day) + 180, ks.p95[Math.round(m.day) + 180]], change: m.change, itemStyle: { color: m.delta > 0 ? cvar('--bad') : cvar('--good') } })) } })],
      });
    },

    // ---- eval the evals --------------------------------------------------------------
    drawReliability() {
      const pts = (v, c) => this.cal[v].bins.filter(b => b.n >= 5).map(b => ({ value: [b.mean_p, b.rate], b, symbolSize: 6 + Math.sqrt(b.n) * 1.6, itemStyle: { color: c, borderColor: cvar('--surface'), borderWidth: 2 } }));
      const v1 = cvar('--v1'), v2 = cvar('--brand-accent');
      const s = (name, v, c) => [{ name, type: 'line', data: pts(v, c).map(p => p.value), lineStyle: { color: c, width: 2, type: v === 'v1' ? 'dashed' : 'solid' }, symbol: 'none', tooltip: { show: false } },
        { name, type: 'scatter', data: pts(v, c), z: 5 }];
      chart('reliability', {
        grid: { left: 52, right: 24, top: 36, bottom: 48 }, legend: { top: 0, left: 0, data: ['Gate v1 (days −180 to −91)', 'Gate v2 (day −90 on)', 'Perfect calibration'], textStyle: { color: cvar('--text') } },
        tooltip: { trigger: 'item', backgroundColor: cvar('--surface'), textStyle: { color: cvar('--text'), fontSize: 12 }, formatter: p => {
          const b = p.data.b; if (!b) return '';
          return `<b>${p.seriesName}</b><br>Predicted P(bad) ${b.lo.toFixed(1)}–${b.hi.toFixed(1)} (mean ${b.mean_p.toFixed(3)})<br>Observed bad rate <b>${(b.rate * 100).toFixed(1)}%</b> (90% CI ${(b.ci[0] * 100).toFixed(0)}–${(b.ci[1] * 100).toFixed(0)}%)<br>${b.bad} bad of ${b.n} changes`; } },
        xAxis: axis({ type: 'value', min: 0, max: 1, name: 'Predicted P(bad)', nameLocation: 'middle', nameGap: 28, nameTextStyle: { color: cvar('--muted') } }),
        yAxis: axis({ type: 'value', min: 0, max: 1, name: 'Observed bad-fate rate', nameLocation: 'middle', nameGap: 38, nameTextStyle: { color: cvar('--muted') } }),
        series: [{ name: 'Perfect calibration', type: 'line', data: [[0, 0], [1, 1]], symbol: 'none', lineStyle: { color: cvar('--muted'), type: 'dotted', width: 1.5 }, itemStyle: { color: cvar('--muted') } },
          ...s('Gate v1 (days −180 to −91)', 'v1', v1), ...s('Gate v2 (day −90 on)', 'v2', v2)],
      });
    },
    get board() {
      const { key, dir } = this.sort;
      return (this.cal?.evaluators || []).slice().sort((a, b) => ((a[key] ?? -1) > (b[key] ?? -1) ? 1 : -1) * dir);
    },
    sortBy(k) { this.sort = { key: k, dir: this.sort.key === k ? -this.sort.dir : -1 }; },
    improve(a, b) { return Math.round((1 - b / a) * 100); },

    // ---- trust -----------------------------------------------------------------------
    get cellEvents() { return (this.tr?.events || []).filter(e => e.author === this.cell[0] && e.service === this.cell[1]); },
    stepPts(series, w = 110, h = 26) { return series.map((v, i) => `${(i / (series.length - 1) * w).toFixed(1)},${(h - 2 - v / 4 * (h - 4)).toFixed(1)}`).join(' '); },

    // ---- agent memory ----------------------------------------------------------------
    get memEntries() { return this.mem?.agents[this.magent] || []; },
    get memEdits() { return (this.mem?.edits || []).filter(e => e.agent === this.magent || e.scope === 'org').sort((a, b) => b.day - a.day); },
    editOf(entry) { return (this.mem?.edits || []).find(e => e.text === entry.text && e.op !== 'remove' && e.decision === 'auto_merge'); },

    // ---- incidents -------------------------------------------------------------------
    async generate() {
      const id = this.inc.id;
      this.gen = { steps: [], eval: null, busy: true };
      const r = await this.api(`/api/incidents/${id}/generate-eval`);
      for (const s of r.steps) { await new Promise(ok => setTimeout(ok, 800)); this.gen.steps.push(s); }
      await new Promise(ok => setTimeout(ok, 500));
      this.gen.eval = r.eval; this.gen.busy = false; this.meta.regs[r.eval.id] = id;
      this.incs.stats = r.stats; const row = this.incs.incidents.find(i => i.id === id); if (row && !row.evals.includes(r.eval.id)) row.evals.push(r.eval.id);
      if (r.created) this.inc.regs.push(r.eval);
    },

    // ---- policy ----------------------------------------------------------------------
    get yamlLines() {
      return (this.pol?.yaml || '').split('\n').map((l, i) => {
        let h = esc(l).replace(/(#.*)$/, '<span class="c">$1</span>').replace(/^(\s*-?\s*)([\w_]+):/, '$1<span class="k">$2</span>:')
          .replace(/(&quot;.*?&quot;)/g, '<span class="s">$1</span>').replace(/([{\s\[,])(-?\d+\.?\d*)(?=[\s,}\]]|$)/g, '$1<span class="n">$2</span>');
        return { n: i + 1, h, badges: (this.pol?.rules || []).filter(r => r.line === i + 1) };
      });
    },
    whatif(t) {
      const rows = this.pol?.whatif || [];
      const auto = rows.filter(r => r[1] && r[0] < t), any = rows.filter(r => r[0] < t);
      return { auto: auto.length, bad: auto.filter(r => r[2]).length, any: any.length, anyBad: any.filter(r => r[2]).length, total: rows.length };
    },
    drawWhatif() {
      const ts = Array.from({ length: 30 }, (_, i) => +((i + 1) / 100).toFixed(2));
      chart('whatif', {
        grid: { left: 36, right: 12, top: 26, bottom: 24 }, tooltip: { trigger: 'axis' },
        xAxis: axis({ type: 'category', data: ts, axisLabel: { color: cvar('--muted'), fontSize: 10, interval: 4 } }), yAxis: axis({ type: 'value' }),
        series: [line('would auto-merge', ts.map(t => this.whatif(t).auto), cvar('--s1'), { markLine: { symbol: 'none', label: { formatter: `${this.threshold.toFixed(2)}`, color: cvar('--text') }, lineStyle: { color: cvar('--brand-accent') }, data: [{ xAxis: this.threshold.toFixed(2) }] } }),
          line('of those, went bad', ts.map(t => this.whatif(t).bad), cvar('--bad'))],
      });
    },
  }));
});
