"""
Valor Creator Network — 60-Day Execution Tracker
A local web app to work through and track your 60-day agency scaling plan.

Run:
    pip install flask
    python app.py
Then open http://127.0.0.1:5000 in your browser.

Your progress is saved automatically in valor_tracker.db (same folder).
"""

import os
import sqlite3
from datetime import datetime
from flask import Flask, request, jsonify, redirect, url_for, render_template_string

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "valor_tracker.db")
TOTAL_DAYS = 60

# ---------------------------------------------------------------------------
# The plan content
# ---------------------------------------------------------------------------

DAILY_ROUTINE = [
    "Recruiting block — 15–25 personalised DMs to active-but-unsupported creators + 10 follow-ups. Log every one.",
    "Activation check — every creator who signed in the last 7 days has gone live and isn't stuck.",
    "Numbers glance — new activations today, who went live, anyone gone dark 3+ days.",
    "One system task — make progress on this week's Build deliverable.",
]

WEEKS = {
    1: {
        "phase": "Phase 1 — Fix the Machine",
        "title": "Economics + Comp",
        "tasks": [
            "Pull your real numbers: current active creators, revenue per active creator, your TikTok commission split, monthly churn %.",
            "Redesign recruiter comp: small base/draw + bounty paid only on activation, with a 30-day clawback. Kill all per-signup bounties.",
            "Redesign manager comp: override % on roster diamond production + a day-90 retention bonus.",
            "Define your 'activated' bar (e.g. 7 valid LIVE days + a diamond floor in the first 14 days).",
        ],
        "build": "A one-page comp doc your team can read + a simple creator tracking sheet.",
    },
    2: {
        "phase": "Phase 1 — Fix the Machine",
        "title": "Activation Playbook + Discord Spine",
        "tasks": [
            "Write the Week-1 Activation SOP: live within 48h, first session is a welcome PK battle, a traffic push on it, first payout milestone made visible.",
            "Stand up the Discord spine: cohort channels, a live leaderboard, a #wins channel, a daily check-in ritual, a PK matchmaking channel.",
        ],
        "build": "The Activation SOP as a checklist + the Discord structure live.",
    },
    3: {
        "phase": "Phase 2 — Run the Activation Engine",
        "title": "Recruit + Run the SOP",
        "tasks": [
            "Ramp your personal recruiting to full daily target.",
            "Every new creator runs the Activation SOP — live within 48h, no exceptions.",
            "Place every new creator in a Discord cohort on day one.",
            "Run your first weekly leaderboard reset and first scheduled PK battle event.",
            "Track the funnel: view → DM → reply → call → signed → ACTIVATED. Write down conversion at each stage.",
        ],
        "build": "Funnel tracking in place so you can see where the leak is.",
    },
    4: {
        "phase": "Phase 2 — Run the Activation Engine",
        "title": "Fix the Leak + Scale Activation",
        "tasks": [
            "Find your biggest funnel leak from the data and fix that one thing (usually: people sign and never go live).",
            "Hit your target of activated creators this week — activated, not signed.",
        ],
        "build": "Acquisition SOP: DM script, qualification questions, follow-up cadence, onboarding steps.",
    },
    5: {
        "phase": "Phase 3 — Layer In Retention",
        "title": "7 / 30 / 90 Checkpoints",
        "tasks": [
            "Implement the 7/30/90 checkpoints (Day 7: live consistently + first win; Day 30: first LIVE task + set schedule + cohort; Day 90: leaderboard + advancement path).",
            "Turn on the day-90 retention bonus for managers.",
            "Start tracking cohort retention — of everyone who joined a given week, what % is still active later.",
        ],
        "build": "The 7/30/90 retention checklist + a cohort retention tracker.",
    },
    6: {
        "phase": "Phase 3 — Layer In Retention",
        "title": "Plug the Churn",
        "tasks": [
            "Review your first cohort retention numbers honestly. If churn is high, fix the week-1 experience before recruiting more.",
            "Systematise what's working: write every repeated 'save' into the SOP.",
            "Hold managers to a retained-roster KPI, not signups.",
        ],
        "build": "Cohort retention tracker live and reviewed.",
    },
    7: {
        "phase": "Phase 4 — Referral Loop + Recruiter Growth",
        "title": "Referral + Recruiters",
        "tasks": [
            "Turn on the referral ask for creators past day 30 who've had a payout win. Reward as an override on real production, never a flat bounty.",
            "If your base supports it, recruit 1–2 recruiters under the new activation-bounty comp.",
            "Have an employment lawyer review how you classify recruiters before scaling the override model.",
        ],
        "build": "Referral program live and anchored to production.",
    },
    8: {
        "phase": "Phase 4 — Referral Loop + Recruiter Growth",
        "title": "Review + Set the Next 60",
        "tasks": [
            "Pull your 60-day scorecard: total activated, cohort retention curves, diamonds per active creator, funnel conversion, churn by manager.",
            "Identify your one binding constraint for the next 60 days (usually activation or retention).",
            "Set your next 60-day plan against that constraint.",
        ],
        "build": "KPI dashboard (daily/weekly/monthly views) + your next-60 plan.",
    },
}

BASELINE_FIELDS = [
    ("active_creators", "Current active creators"),
    ("rev_per_creator", "Revenue per active creator / month"),
    ("tiktok_split", "Commission split with TikTok"),
    ("churn", "Current monthly creator churn"),
    ("activated_def", "Your 'activated' definition"),
    ("dm_target", "Your daily DM target"),
]


def week_for_day(day):
    return min((day - 1) // 7 + 1, 8)


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS task_state (
            key TEXT PRIMARY KEY,
            done INTEGER DEFAULT 0,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS notes (
            day INTEGER PRIMARY KEY,
            content TEXT,
            updated_at TEXT
        );
        CREATE TABLE IF NOT EXISTS baseline (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    conn.commit()
    conn.close()


def all_states():
    conn = get_db()
    rows = conn.execute("SELECT key, done FROM task_state").fetchall()
    conn.close()
    return {r["key"]: bool(r["done"]) for r in rows}


def get_note(day):
    conn = get_db()
    row = conn.execute("SELECT content FROM notes WHERE day = ?", (day,)).fetchone()
    conn.close()
    return row["content"] if row else ""


def get_baseline():
    conn = get_db()
    rows = conn.execute("SELECT key, value FROM baseline").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    states = all_states()
    # open at the first day not yet marked complete
    current = 1
    for d in range(1, TOTAL_DAYS + 1):
        if not states.get(f"day:{d}:complete"):
            current = d
            break
    else:
        current = TOTAL_DAYS
    return redirect(url_for("day_view", day=current))


@app.route("/day/<int:day>")
def day_view(day):
    day = max(1, min(TOTAL_DAYS, day))
    states = all_states()
    w = week_for_day(day)
    week = WEEKS[w]

    completed_days = sum(1 for d in range(1, TOTAL_DAYS + 1) if states.get(f"day:{d}:complete"))

    total_tasks = sum(len(wk["tasks"]) + 1 for wk in WEEKS.values())  # +1 for each build
    done_tasks = 0
    for wi, wk in WEEKS.items():
        for ti in range(len(wk["tasks"])):
            if states.get(f"week:{wi}:task:{ti}"):
                done_tasks += 1
        if states.get(f"week:{wi}:build"):
            done_tasks += 1

    # streak: consecutive completed days ending at the latest completed run
    streak = 0
    for d in range(1, TOTAL_DAYS + 1):
        if states.get(f"day:{d}:complete"):
            streak += 1
        else:
            break

    track = []
    for d in range(1, TOTAL_DAYS + 1):
        track.append({
            "day": d,
            "week": week_for_day(d),
            "done": states.get(f"day:{d}:complete", False),
            "current": d == day,
        })

    routine = [
        {"i": i, "text": t, "done": states.get(f"day:{day}:routine:{i}", False)}
        for i, t in enumerate(DAILY_ROUTINE)
    ]
    week_tasks = [
        {"i": i, "text": t, "done": states.get(f"week:{w}:task:{i}", False)}
        for i, t in enumerate(week["tasks"])
    ]

    return render_template_string(
        TEMPLATE,
        day=day,
        total_days=TOTAL_DAYS,
        week_num=w,
        week=week,
        routine=routine,
        week_tasks=week_tasks,
        build_done=states.get(f"week:{w}:build", False),
        note=get_note(day),
        day_complete=states.get(f"day:{day}:complete", False),
        completed_days=completed_days,
        done_tasks=done_tasks,
        total_tasks=total_tasks,
        streak=streak,
        pct_days=round(completed_days / TOTAL_DAYS * 100),
        track=track,
        baseline=get_baseline(),
        baseline_fields=BASELINE_FIELDS,
    )


@app.route("/api/toggle", methods=["POST"])
def toggle():
    data = request.get_json(force=True)
    key = data.get("key")
    done = 1 if data.get("done") else 0
    if not key:
        return jsonify({"error": "missing key"}), 400
    conn = get_db()
    conn.execute(
        "INSERT INTO task_state (key, done, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET done = excluded.done, updated_at = excluded.updated_at",
        (key, done, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True, "key": key, "done": bool(done)})


@app.route("/api/notes", methods=["POST"])
def save_notes():
    data = request.get_json(force=True)
    day = int(data.get("day", 0))
    content = data.get("content", "")
    conn = get_db()
    conn.execute(
        "INSERT INTO notes (day, content, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(day) DO UPDATE SET content = excluded.content, updated_at = excluded.updated_at",
        (day, content, datetime.utcnow().isoformat()),
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/baseline", methods=["POST"])
def save_baseline():
    data = request.get_json(force=True)
    conn = get_db()
    for k, v in data.items():
        conn.execute(
            "INSERT INTO baseline (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (k, v),
        )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Template
# ---------------------------------------------------------------------------

TEMPLATE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Valor — Day {{ day }} / {{ total_days }}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<style>
:root{
  --ink:#0d1120; --ink2:#11162a; --surface:#161d36; --surface2:#1c2542;
  --line:#27314f; --line2:#323e63;
  --text:#e9edf8; --muted:#8b95b4; --faint:#5d678a;
  --diamond:#54e6d6; --diamond-dim:#2c8f87;
  --ember:#ff8a5b; --good:#54e6d6;
  --radius:14px;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:
    radial-gradient(1100px 540px at 82% -8%, rgba(84,230,214,.10), transparent 60%),
    radial-gradient(900px 500px at -6% 110%, rgba(255,138,91,.07), transparent 55%),
    var(--ink);
  color:var(--text);
  font-family:'Inter',system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
  -webkit-font-smoothing:antialiased;
  min-height:100vh;
}
a{color:inherit;text-decoration:none}
.shell{display:grid;grid-template-columns:300px 1fr;min-height:100vh}

/* ---- Sidebar ---- */
.rail{
  background:linear-gradient(180deg, var(--ink2), var(--ink));
  border-right:1px solid var(--line);
  padding:26px 22px 40px;position:sticky;top:0;height:100vh;overflow-y:auto;
}
.brand{display:flex;align-items:center;gap:11px;margin-bottom:4px}
.brand .gem{width:22px;height:22px;flex:0 0 auto}
.brand h1{
  font-family:'Space Grotesk',sans-serif;font-weight:700;font-size:18px;
  letter-spacing:.14em;margin:0;text-transform:uppercase;
}
.brand small{display:block;color:var(--faint);font-size:10.5px;letter-spacing:.26em;
  text-transform:uppercase;margin-top:2px;font-weight:600}

.statline{display:flex;gap:8px;margin:22px 0 24px}
.stat{flex:1;background:var(--surface);border:1px solid var(--line);
  border-radius:11px;padding:11px 12px}
.stat .n{font-family:'JetBrains Mono',monospace;font-weight:700;font-size:19px;
  color:var(--diamond);line-height:1}
.stat .l{color:var(--muted);font-size:10px;letter-spacing:.08em;text-transform:uppercase;margin-top:6px}
.stat.ember .n{color:var(--ember)}

.tracklabel{color:var(--faint);font-size:10.5px;letter-spacing:.2em;
  text-transform:uppercase;font-weight:600;margin:6px 0 12px}
.weekrow{display:flex;align-items:center;gap:9px;margin-bottom:7px}
.weekrow .wlab{font-family:'JetBrains Mono',monospace;font-size:10px;color:var(--faint);
  width:22px;flex:0 0 auto}
.cells{display:flex;flex-wrap:wrap;gap:5px}
.cell{
  width:23px;height:23px;border-radius:6px;border:1px solid var(--line);
  background:var(--ink2);display:flex;align-items:center;justify-content:center;
  font-family:'JetBrains Mono',monospace;font-size:10px;color:var(--faint);
  transition:transform .12s ease, border-color .15s ease;
}
.cell:hover{transform:translateY(-2px);border-color:var(--line2);color:var(--text)}
.cell.done{background:linear-gradient(135deg, var(--diamond-dim), #1f7e76);
  border-color:var(--diamond);color:#04120f;font-weight:700}
.cell.current{border-color:var(--ember);box-shadow:0 0 0 2px rgba(255,138,91,.25);color:var(--ember)}
.cell.current.done{color:#04120f}

/* ---- Main ---- */
.main{padding:40px 48px 80px;max-width:920px}
.topbar{display:flex;justify-content:space-between;align-items:flex-end;
  gap:24px;flex-wrap:wrap;margin-bottom:8px}
.phaseband{color:var(--diamond);font-family:'Space Grotesk',sans-serif;font-weight:600;
  font-size:12.5px;letter-spacing:.14em;text-transform:uppercase}
.daybig{font-family:'JetBrains Mono',monospace;font-weight:700;font-size:46px;line-height:.95;margin:8px 0 2px}
.daybig span{color:var(--faint);font-size:24px}
.weektitle{font-family:'Space Grotesk',sans-serif;font-weight:600;font-size:21px;margin:2px 0 0}
.nav{display:flex;gap:10px}
.nav a{
  width:42px;height:42px;border-radius:11px;border:1px solid var(--line2);
  background:var(--surface);display:flex;align-items:center;justify-content:center;
  font-size:18px;color:var(--muted);transition:.15s}
.nav a:hover{border-color:var(--diamond);color:var(--diamond)}
.nav a.disabled{opacity:.3;pointer-events:none}

.progress{height:7px;border-radius:99px;background:var(--ink2);
  border:1px solid var(--line);margin:24px 0 34px;overflow:hidden}
.progress > i{display:block;height:100%;border-radius:99px;
  background:linear-gradient(90deg,var(--diamond),#8af0e6);
  width:{{ pct_days }}%;transition:width .4s ease}

.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);
  padding:24px 26px;margin-bottom:20px}
.card h2{font-family:'Space Grotesk',sans-serif;font-size:14px;font-weight:600;
  letter-spacing:.04em;margin:0 0 4px;display:flex;align-items:center;gap:10px}
.card .sub{color:var(--muted);font-size:12.5px;margin:0 0 18px}
.eyebrow{font-size:10px;color:var(--faint);letter-spacing:.2em;text-transform:uppercase;
  font-weight:600;border:1px solid var(--line2);border-radius:6px;padding:3px 8px}

.check{display:flex;gap:13px;align-items:flex-start;padding:12px 0;
  border-top:1px solid var(--line);cursor:pointer}
.check:first-of-type{border-top:none}
.box{width:21px;height:21px;flex:0 0 auto;margin-top:1px;border-radius:6px;
  border:1.5px solid var(--line2);background:var(--ink2);position:relative;transition:.15s}
.check:hover .box{border-color:var(--diamond)}
.check.on .box{background:var(--diamond);border-color:var(--diamond)}
.check.on .box::after{content:"";position:absolute;left:6px;top:2px;width:5px;height:10px;
  border:solid #04120f;border-width:0 2.5px 2.5px 0;transform:rotate(45deg)}
.check .txt{font-size:14px;line-height:1.5;color:var(--text)}
.check.on .txt{color:var(--muted);text-decoration:line-through;text-decoration-color:var(--faint)}

.build{margin-top:18px;border-top:1px dashed var(--line2);padding-top:16px}

textarea{width:100%;min-height:130px;resize:vertical;background:var(--ink2);
  border:1px solid var(--line2);border-radius:11px;color:var(--text);
  font-family:'Inter',sans-serif;font-size:14px;line-height:1.6;padding:14px 16px;outline:none}
textarea:focus{border-color:var(--diamond)}
.saved{font-size:11px;color:var(--diamond-dim);margin-top:8px;height:14px;transition:.2s}

.donebtn{margin-top:6px;width:100%;padding:15px;border-radius:12px;cursor:pointer;
  font-family:'Space Grotesk',sans-serif;font-weight:600;font-size:14.5px;letter-spacing:.03em;
  border:1px solid var(--diamond);background:transparent;color:var(--diamond);transition:.16s}
.donebtn:hover{background:rgba(84,230,214,.08)}
.donebtn.done{background:linear-gradient(135deg,var(--diamond-dim),#1f7e76);
  border-color:var(--diamond);color:#04120f}

.bl{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.bl label{display:block;font-size:11px;color:var(--muted);margin-bottom:5px;letter-spacing:.02em}
.bl input{width:100%;background:var(--ink2);border:1px solid var(--line2);border-radius:9px;
  color:var(--text);font-family:'JetBrains Mono',monospace;font-size:13px;padding:9px 11px;outline:none}
.bl input:focus{border-color:var(--diamond)}

@media (max-width:860px){
  .shell{grid-template-columns:1fr}
  .rail{position:static;height:auto;border-right:none;border-bottom:1px solid var(--line)}
  .main{padding:30px 22px 70px}
  .bl{grid-template-columns:1fr}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
.box:focus-visible,.donebtn:focus-visible,.cell:focus-visible{outline:2px solid var(--ember);outline-offset:2px}
</style>
</head>
<body>
<div class="shell">

  <aside class="rail">
    <div class="brand">
      <svg class="gem" viewBox="0 0 24 24" fill="none"><path d="M5 3h14l3 6-10 12L2 9z" stroke="#54e6d6" stroke-width="1.6" stroke-linejoin="round"/><path d="M2 9h20M9 3 7 9l5 12 5-12-2-6" stroke="#54e6d6" stroke-width="1.2" opacity=".55"/></svg>
      <div><h1>Valor</h1><small>Creator Network</small></div>
    </div>

    <div class="statline">
      <div class="stat"><div class="n">{{ completed_days }}<span style="color:var(--faint);font-size:13px">/{{ total_days }}</span></div><div class="l">Days done</div></div>
      <div class="stat ember"><div class="n">{{ streak }}</div><div class="l">Streak</div></div>
      <div class="stat"><div class="n">{{ done_tasks }}</div><div class="l">Tasks</div></div>
    </div>

    <div class="tracklabel">The 60-day track</div>
    {% for w in range(1, 9) %}
    <div class="weekrow">
      <span class="wlab">W{{ w }}</span>
      <div class="cells">
        {% for c in track if c.week == w %}
        <a href="/day/{{ c.day }}" class="cell {{ 'done' if c.done }} {{ 'current' if c.current }}" title="Day {{ c.day }}">{{ c.day }}</a>
        {% endfor %}
      </div>
    </div>
    {% endfor %}
  </aside>

  <main class="main">
    <div class="topbar">
      <div>
        <div class="phaseband">{{ week.phase }}</div>
        <div class="daybig">DAY {{ "%02d"|format(day) }} <span>/ {{ total_days }}</span></div>
        <div class="weektitle">Week {{ week_num }} · {{ week.title }}</div>
      </div>
      <div class="nav">
        <a href="/day/{{ day-1 }}" class="{{ 'disabled' if day == 1 }}" aria-label="Previous day">‹</a>
        <a href="/day/{{ day+1 }}" class="{{ 'disabled' if day == total_days }}" aria-label="Next day">›</a>
      </div>
    </div>

    <div class="progress"><i></i></div>

    <!-- Daily routine -->
    <section class="card">
      <h2>Today's founder routine <span class="eyebrow">every day</span></h2>
      <p class="sub">The non-negotiables. Run these whatever day it is.</p>
      {% for r in routine %}
      <div class="check {{ 'on' if r.done }}" data-key="day:{{ day }}:routine:{{ r.i }}" role="checkbox" tabindex="0" aria-checked="{{ 'true' if r.done else 'false' }}">
        <span class="box"></span><span class="txt">{{ r.text }}</span>
      </div>
      {% endfor %}
    </section>

    <!-- Week tasks -->
    <section class="card">
      <h2>This week's work <span class="eyebrow">week {{ week_num }}</span></h2>
      <p class="sub">{{ week.title }}. These stay checked across every day this week.</p>
      {% for t in week_tasks %}
      <div class="check {{ 'on' if t.done }}" data-key="week:{{ week_num }}:task:{{ t.i }}" role="checkbox" tabindex="0" aria-checked="{{ 'true' if t.done else 'false' }}">
        <span class="box"></span><span class="txt">{{ t.text }}</span>
      </div>
      {% endfor %}
      <div class="build">
        <div class="check {{ 'on' if build_done }}" data-key="week:{{ week_num }}:build" role="checkbox" tabindex="0" aria-checked="{{ 'true' if build_done else 'false' }}">
          <span class="box"></span><span class="txt"><strong style="color:var(--ember)">Build this:</strong> {{ week.build }}</span>
        </div>
      </div>
    </section>

    <!-- Notes -->
    <section class="card">
      <h2>My work today</h2>
      <p class="sub">What you actually did, who you signed, what worked, what to fix tomorrow.</p>
      <textarea id="notes" placeholder="Log today's work…">{{ note }}</textarea>
      <div class="saved" id="savedflag"></div>
    </section>

    <button class="donebtn {{ 'done' if day_complete }}" id="donebtn" data-key="day:{{ day }}:complete">
      {{ 'Day complete ✓' if day_complete else 'Mark day ' + day|string + ' complete' }}
    </button>

    <!-- Baseline -->
    <section class="card" style="margin-top:34px">
      <h2>Baseline numbers <span class="eyebrow">set once</span></h2>
      <p class="sub">Fill these in so your targets are real. Saved automatically.</p>
      <div class="bl">
        {% for key, label in baseline_fields %}
        <div>
          <label for="bl_{{ key }}">{{ label }}</label>
          <input id="bl_{{ key }}" data-bl="{{ key }}" value="{{ baseline.get(key, '') }}" placeholder="—">
        </div>
        {% endfor %}
      </div>
    </section>
  </main>
</div>

<script>
const day = {{ day }};

async function post(url, body){
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  return r.json();
}

// checkbox rows
document.querySelectorAll('.check').forEach(el => {
  const toggle = async () => {
    const on = !el.classList.contains('on');
    el.classList.toggle('on', on);
    el.setAttribute('aria-checked', on ? 'true':'false');
    await post('/api/toggle', {key: el.dataset.key, done: on});
  };
  el.addEventListener('click', toggle);
  el.addEventListener('keydown', e => { if(e.key===' '||e.key==='Enter'){e.preventDefault();toggle();} });
});

// mark day complete
const dbtn = document.getElementById('donebtn');
dbtn.addEventListener('click', async () => {
  const on = !dbtn.classList.contains('done');
  dbtn.classList.toggle('done', on);
  dbtn.textContent = on ? 'Day complete ✓' : 'Mark day ' + day + ' complete';
  await post('/api/toggle', {key: dbtn.dataset.key, done: on});
  const cell = document.querySelector('.cell.current');
  if(cell) cell.classList.toggle('done', on);
});

// notes autosave (debounced)
const notes = document.getElementById('notes');
const flag = document.getElementById('savedflag');
let t;
notes.addEventListener('input', () => {
  clearTimeout(t);
  flag.textContent = 'Saving…';
  t = setTimeout(async () => {
    await post('/api/notes', {day, content: notes.value});
    flag.textContent = 'Saved ✓';
    setTimeout(()=>flag.textContent='', 1500);
  }, 600);
});

// baseline autosave
document.querySelectorAll('[data-bl]').forEach(inp => {
  let bt;
  inp.addEventListener('input', () => {
    clearTimeout(bt);
    bt = setTimeout(() => post('/api/baseline', {[inp.dataset.bl]: inp.value}), 500);
  });
});

// keyboard arrows for day nav
document.addEventListener('keydown', e => {
  if(e.target.tagName === 'TEXTAREA' || e.target.tagName === 'INPUT') return;
  if(e.key === 'ArrowLeft' && day > 1) location.href = '/day/' + (day-1);
  if(e.key === 'ArrowRight' && day < {{ total_days }}) location.href = '/day/' + (day+1);
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    init_db()
    print("\n  Valor 60-Day Tracker running →  http://127.0.0.1:5000\n")
    app.run(debug=False, port=5000)