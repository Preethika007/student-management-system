import calendar
import html as _html
import certificates   # Certificates page is in its own file
import leaves         # Leave / OD page is in its own file
import clubs_events   # Events & Clubs page is in its own file
import os
import sqlite3
from datetime import date, timedelta
from flask import request, session, redirect

START = date(2026, 12, 4)   # attendance counting starts from this date
MIN_PERCENT = 70            # alert comes only below this
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attendance.db")

def student():
    # finds who is logged in
    for key in ("student_id", "user_id", "_user_id", "email", "username", "id"):
        if session.get(key):
            return str(session[key])
    other = {k: v for k, v in session.items() if not k.startswith("_") and k != "csrf_token"}
    return str(sorted(other.items())) if other else None

def db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS checkin(student TEXT, day TEXT, PRIMARY KEY(student, day))")
    return con

def present_days(who):
    con = db()
    days = {r[0] for r in con.execute("SELECT day FROM checkin WHERE student=?", (who,))}
    con.close()
    return days

def mark_present():
    who, today = student(), date.today()
    if who and today >= START and today.weekday() != 6:
        con = db()
        with con:
            con.execute("INSERT OR IGNORE INTO checkin VALUES(?,?)", (who, today.isoformat()))
        con.close()
    return redirect("/student-dashboard")

def low_alert(marked):
    today = date.today()
    days = [START + timedelta(i) for i in range((today - START).days + 1)]
    days = [d for d in days if d.weekday() != 6]
    total = len(days)
    present = sum(d.isoformat() in marked for d in days)
    if present * 100 >= MIN_PERCENT * total:
        return f'<div class="alert" style="background:#2e7d32">&#10004; Your attendance is {MIN_PERCENT}% or above. You are allowed to write the exam.</div>'
    percent = int(present * 1000 / total) / 10
    return f'<div class="alert">&#9888; ALERT: Your attendance is {percent}%, below {MIN_PERCENT}%. You are not allowed to write the exam.</div>'

# Adds the Attendance button below Dashboard in the left menu
MENU = """<script>
// Makes the Home page sidebar look exactly like the Dashboard sidebar
(function(){
  if (location.pathname !== '/student-home') return;
  var nav = document.querySelector('nav');
  if (!nav) return;
  var st = document.createElement('style');
  st.textContent = 'nav{flex:0 0 112px !important;background:#6d46a8 !important;padding-top:14px !important}'
    + 'nav a{display:flex !important;flex-direction:column;align-items:center;gap:4px;padding:12px 4px !important;font-size:11px !important;font-weight:normal !important;color:#fff;text-decoration:none}'
    + 'nav a:hover{background:rgba(255,255,255,.15)}'
    + 'nav a.on{background:#fbc531 !important;color:#1f2937 !important;font-weight:bold !important}'
    + 'nav .ico{font-size:20px}'
    + 'nav .brand{color:#fff;font-weight:bold;font-size:12px;letter-spacing:1px;padding:0 4px 12px;margin:0 12px 6px;border-bottom:1px solid rgba(255,255,255,.3)}';
  document.head.appendChild(st);
  var b = document.createElement('div');
  b.className = 'brand';
  b.textContent = 'EDUTRACK';
  nav.insertBefore(b, nav.firstChild);
  var icons = {'Home': '&#127968;', 'Dashboard': '&#128202;'};
  Array.from(nav.querySelectorAll('a')).forEach(function(a){
    var t = a.textContent.trim();
    if (icons[t] && !a.querySelector('.ico')) a.innerHTML = '<span class="ico">' + icons[t] + '</span>' + t;
  });
})();

(function(){
  var links = Array.from(document.querySelectorAll('a'));
  function find(t){ return links.find(function(a){ return a.textContent.trim().endsWith(t); }); }
  var home = find('Home'), dash = find('Dashboard');
  // copy a menu link that is not highlighted
  var plain = location.pathname === '/student-home' ? dash : home;
  var a = plain ? plain.cloneNode(false) : document.createElement('a');
  a.removeAttribute('id');
  a.href = '/attendance';
  a.innerHTML = '<div style="font-size:22px">&#128197;</div>Attendance';
  if (dash) { dash.after(a); var m = a.cloneNode(false); m.href = '/marks'; m.innerHTML = '<div style="font-size:22px">&#127891;</div>Marks'; a.after(m); var c = a.cloneNode(false); c.href = '/certificates'; c.innerHTML = '<div style=\"font-size:22px\">&#127942;</div>Certificates'; m.after(c); }
  else { a.style.cssText = 'position:fixed;left:10px;bottom:20px;background:orange;padding:12px'; document.body.appendChild(a); }
})();

// Makes the dashboard cover the full width (removes the right side gap)
(function(){
  var title = Array.from(document.querySelectorAll('body *')).find(function(e){ return !e.children.length && e.textContent.trim() === 'Academic snapshot'; });
  if (!title) return;
  function widen(e){
    e.style.maxWidth = 'none';
    e.style.width = 'auto';
    e.style.alignSelf = 'stretch';
    e.style.marginRight = '0';
    e.style.boxSizing = 'border-box';
  }
  var box = title.parentElement.parentElement;
  Array.from(box.children).forEach(function(c){
    if (!['SCRIPT','NAV','ASIDE','A'].includes(c.tagName) && getComputedStyle(c).position !== 'fixed') widen(c);
  });
  for (var e = box; e && e !== document.body; e = e.parentElement) {
    widen(e);
    e.style.flexGrow = '1';
  }
  box.style.paddingRight = '20px';
})();
</script>"""

def mark_card():
    # the "Mark Present" box shown on the Dashboard
    who, today = student(), date.today()
    if not who:
        return ""
    if today.isoformat() in present_days(who):
        inside = '<b style="color:#2e7d32">&#10004; You are marked Present today</b>'
    elif today.weekday() == 6 or today < START:
        inside = "<b>No attendance today</b>"
    else:
        inside = '<form method="post" action="/attendance/mark" style="margin:0"><button style="background:#2e7d32;color:white;border:0;border-radius:8px;padding:12px 20px;font-weight:bold;cursor:pointer">Mark Present</button></form>'
    return f"""<div id="markcard" style="background:white;border-radius:12px;padding:16px;margin:16px 0;display:flex;gap:20px;align-items:center;flex-wrap:wrap">
<b>Today's Attendance ({today:%d-%m-%Y})</b>{inside}</div>
<script>
(function(){{
  var card = document.getElementById('markcard');
  var title = Array.from(document.querySelectorAll('body *')).find(function(e){{ return !e.children.length && e.textContent.trim() === 'Academic snapshot'; }});
  if (title) {{ title.parentElement.before(card); }}
  else {{ card.style.cssText += ';position:fixed;right:20px;bottom:20px;box-shadow:0 2px 10px #0005'; }}
}})();
</script>"""

def attendance_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    marked = present_days(who)
    today = date.today()
    try:
        first = date.fromisoformat(request.args.get("month", "") + "-01")
    except ValueError:
        first = today.replace(day=1)
    boxes, present, absent = "<div></div>" * ((first.weekday() + 1) % 7), 0, 0
    for n in range(1, calendar.monthrange(first.year, first.month)[1] + 1):
        d = first.replace(day=n)
        if d.weekday() == 6:
            status, color = "Holiday", "#9e9e9e"
        elif d.isoformat() in marked:
            status, color = "Present", "#2e7d32"
            present += 1
        elif d > today or d < START:
            status, color = "", "#e0e0e0"
        else:
            status, color = "Absent", "#c62828"
            absent += 1
        boxes += f'<div class="box" style="background:{color}"><b>{n}</b><br><small>{status}</small></div>'
    total = present + absent
    percent = round(present * 100 / total) if total else 0
    return f"""<!doctype html><meta charset="utf-8"><title>Attendance</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;font-family:Arial,sans-serif;background:#eef2f7;color:#1f2937}}
header{{height:58px;background:#1a1f6b;color:white;padding:0 24px;font-size:20px;font-weight:bold;display:flex;align-items:center}}
nav{{position:fixed;top:58px;bottom:0;left:0;width:112px;background:#6d46a8;padding-top:14px}}
nav .brand{{color:#fff;font-weight:bold;font-size:12px;letter-spacing:1px;text-align:center;padding:0 4px 12px;margin:0 12px 6px;border-bottom:1px solid rgba(255,255,255,.3)}}
nav a{{display:flex;flex-direction:column;align-items:center;gap:4px;padding:12px 4px;color:#fff;text-decoration:none;font-size:11px;text-align:center}}
nav a .ico{{font-size:20px}}
nav a:hover{{background:rgba(255,255,255,.15)}}
nav a.on{{background:#fbc531;color:#1f2937;font-weight:bold}}
main{{margin-left:112px;padding:12px;height:calc(100vh - 58px);display:flex;flex-direction:column;gap:10px}}
.top{{display:flex;flex-wrap:wrap;align-items:center;gap:24px}}
.alert{{border-radius:12px;padding:14px;color:white;background:#c62828;font-weight:bold}}
.full{{flex:1;display:flex}}
.card{{background:#fff;border-radius:12px;padding:12px 16px}}
.grid{{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;text-align:center;flex:1;grid-auto-rows:1fr}}
.box{{border-radius:8px;padding:6px 0;color:white;min-height:44px}}
.box[style*="e0e0e0"]{{color:#555}}
</style>
<header>EduTrack - Attendance</header>
<nav>
<div class="brand">EDUTRACK</div>
<a href="/student-home"><span class="ico">&#127968;</span>Home</a>
<a href="/student-dashboard"><span class="ico">&#128202;</span>Dashboard</a>
<a class="on" href="/attendance"><span class="ico">&#128197;</span>Attendance</a>
<a href="/marks"><span class="ico">&#127891;</span>Marks</a>
<a href="/certificates"><span class="ico">&#127942;</span>Certificates</a>
</nav>
<main>
<div class="card top"><form>Month: <input type="month" name="month" value="{first:%Y-%m}" onchange="this.form.submit()"></form>
<b>{first:%B %Y} : {percent}%</b><span>Present: {present} &nbsp; Absent: {absent}</span></div>
<div class="card full"><div class="grid"><b>Sun</b><b>Mon</b><b>Tue</b><b>Wed</b><b>Thu</b><b>Fri</b><b>Sat</b>{boxes}</div></div>
{low_alert(marked)}
</main>"""

# ---------------- MARKS & RESULTS PAGE ----------------
DEMO = True   # True = shows sample marks until real marks are added. Change to False later.
POINTS = {"O": 10, "A+": 9, "A": 8, "B+": 7, "B": 6, "C": 5, "U": 0}

def esc(x):
    return _html.escape(str(x))

def mdb():
    con = db()
    con.execute("CREATE TABLE IF NOT EXISTS marks(student TEXT, exam TEXT, subject TEXT, mark REAL, max_mark REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS results(student TEXT, semester INTEGER, subject TEXT, grade TEXT, points REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS grade_dist(scope TEXT, grade TEXT, n INTEGER, PRIMARY KEY(scope, grade))")
    return con

def seed(con, who):
    if not DEMO:
        return
    if not con.execute("SELECT 1 FROM marks WHERE student=?", (who,)).fetchone():
        subs = ["Data Structures", "DBMS", "Operating Systems", "Networks", "Maths"]
        for ex, ms in (("CAT1", [38, 42, 35, 44, 40]), ("CAT2", [41, 39, 45, 37, 43])):
            for sub, m in zip(subs, ms):
                con.execute("INSERT INTO marks VALUES(?,?,?,?,?)", (who, ex, sub, m, 50))
        for sem, gs in ((1, ["A", "A+", "B+", "A", "O"]), (2, ["A+", "A", "A", "B+", "A+"])):
            for sub, g in zip(subs, gs):
                con.execute("INSERT INTO results VALUES(?,?,?,?,?)", (who, sem, sub, g, POINTS[g]))
    sample = {"class": {"O": 4, "A+": 9, "A": 14, "B+": 8, "B": 4, "C": 1, "U": 0},
              "department": {"O": 12, "A+": 30, "A": 41, "B+": 25, "B": 10, "C": 4, "U": 2}}
    for scope, data in sample.items():
        for g, n in data.items():
            con.execute("INSERT OR IGNORE INTO grade_dist VALUES(?,?,?)", (scope, g, n))
    con.commit()

CSS = """*{box-sizing:border-box}
body{margin:0;font-family:Arial,sans-serif;background:#eef2f7;color:#1f2937}
header{height:58px;background:#1a1f6b;color:#fff;padding:0 24px;font-size:20px;font-weight:bold;display:flex;align-items:center}
nav{position:fixed;top:58px;bottom:0;left:0;width:112px;background:#6d46a8;padding-top:14px}
nav .brand{color:#fff;font-weight:bold;font-size:12px;letter-spacing:1px;text-align:center;padding:0 4px 12px;margin:0 12px 6px;border-bottom:1px solid rgba(255,255,255,.3)}
nav a{display:flex;flex-direction:column;align-items:center;gap:4px;padding:12px 4px;color:#fff;text-decoration:none;font-size:11px;text-align:center}
nav a .ico{font-size:20px}
nav a:hover{background:rgba(255,255,255,.15)}
nav a.on{background:#fbc531;color:#1f2937;font-weight:bold}
main{margin-left:112px;padding:12px;display:flex;flex-direction:column;gap:12px}
.card{background:#fff;border-radius:12px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.08);overflow-x:auto}
.pills{display:flex;flex-wrap:wrap;gap:8px}
.pill{padding:8px 16px;border-radius:20px;border:1px solid #6d46a8;color:#6d46a8;text-decoration:none;font-size:14px}
.pill.on{background:#6d46a8;color:#fff}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:9px 6px;border-bottom:1px solid #e5e7eb}
tr.tot td{font-weight:bold;background:#f3f0fa}
.ok{color:#2e7d32;font-weight:bold}
.bad{color:#c62828;font-weight:bold}
h3{margin:14px 0 8px}
.bar{display:flex;align-items:center;gap:10px;margin:8px 0}
.bar span{width:34px;font-weight:bold}
.bar .fill{height:20px;background:#b9a5e0;border-radius:4px;min-width:2px}
.bar .fill.me{background:#fbc531}
.mine{font-size:18px;margin:6px 0 10px}
.frm{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;align-items:end}
.frm label{display:block;font-size:12px;color:#454b63;margin-bottom:4px}
.frm input,.frm select{width:100%;height:40px;border:1px solid #b8bfd0;border-radius:8px;padding:0 10px;font-size:14px;background:#fff}
.frm input[type=file]{padding:8px 10px;height:auto}
.btn{height:40px;padding:0 22px;border:0;border-radius:8px;background:#6d46a8;color:#fff;font-weight:bold;cursor:pointer}
.btn.red{background:#c62828;height:32px;padding:0 14px}
.msg{background:#fff7da;border:1px solid #fbc531;border-radius:8px;padding:10px 14px}
small.note{display:block;color:#6b7280}"""

def layout(title, active, body):
    def link(href, ico, name, key):
        on = ' class="on"' if key == active else ""
        return f'<a{on} href="{href}"><span class="ico">{ico}</span>{name}</a>'
    nav = ('<div class="brand">EDUTRACK</div>'
           + link("/student-home", "&#127968;", "Home", "home")
           + link("/student-dashboard", "&#128202;", "Dashboard", "dash")
           + link("/attendance", "&#128197;", "Attendance", "att")
           + link("/marks", "&#127891;", "Marks", "marks")
           + link("/certificates", "&#127942;", "Certificates", "cert"))
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style><header>EduTrack - {title}</header>'
            f'<nav>{nav}</nav><main>{body}</main>')

def pill(href, text, on):
    return f'<a class="pill{" on" if on else ""}" href="{href}">{text}</a>'

def marks_table(rows):
    if not rows:
        return "<p>No marks added yet.</p>"
    tr, tm, tx = "", 0, 0
    for sub, m, x in rows:
        pc = round(m * 100 / x) if x else 0
        tm += m
        tx += x
        cls = "bad" if pc < 50 else "ok"
        tr += f'<tr><td>{esc(sub)}</td><td>{m:g} / {x:g}</td><td class="{cls}">{pc}%</td></tr>'
    pc = round(tm * 100 / tx) if tx else 0
    tr += f'<tr class="tot"><td>Total</td><td>{tm:g} / {tx:g}</td><td>{pc}%</td></tr>'
    return f'<table><tr><th>Subject</th><th>Mark</th><th>Percent</th></tr>{tr}</table>'

def result_body(con, who):
    rows = con.execute("SELECT semester,subject,grade,points FROM results WHERE student=? ORDER BY semester", (who,)).fetchall()
    if not rows:
        return "<p>No results yet.</p>"
    sems = {}
    for sem, sub, g, pt in rows:
        sems.setdefault(sem, []).append((sub, g, pt))
    out = ""
    for sem, items in sems.items():
        gpa = sum(pt for _, _, pt in items) / len(items)
        tr = "".join(f'<tr><td>{esc(sub)}</td><td>{esc(g)}</td><td>{pt:g}</td></tr>' for sub, g, pt in items)
        out += (f'<h3>Semester {sem} &nbsp; <small>GPA {gpa:.2f}</small></h3>'
                f'<table><tr><th>Subject</th><th>Grade</th><th>Points</th></tr>{tr}</table>')
    return out

def grade_body(con, who, scope):
    scope = scope if scope in ("class", "department") else "class"
    switch = (pill("/marks?view=grade&scope=class", "Class Grade", scope == "class")
              + pill("/marks?view=grade&scope=department", "Department Grade", scope == "department"))
    last = con.execute("SELECT points FROM results WHERE student=? AND semester=(SELECT MAX(semester) FROM results WHERE student=?)", (who, who)).fetchall()
    mine = "-"
    if last:
        gpa = sum(r[0] for r in last) / len(last)
        mine = next((g for g, pt in POINTS.items() if round(gpa) >= pt), "U")
    dist = dict(con.execute("SELECT grade,n FROM grade_dist WHERE scope=?", (scope,)).fetchall())
    top = max(dist.values()) if dist and max(dist.values()) else 1
    bars = ""
    for g in POINTS:
        n = dist.get(g, 0)
        me = " me" if g == mine else ""
        bars += f'<div class="bar"><span>{g}</span><div class="fill{me}" style="width:{n * 100 / top:.0f}%"></div><b>{n}</b></div>'
    label = "Class" if scope == "class" else "Department"
    return (f'<div class="pills">{switch}</div>'
            f'<div class="mine">Your grade: <b>{mine}</b> &nbsp; <small>(yellow bar)</small></div>'
            f'<b>{label} grade distribution</b>{bars}')

def marks_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    tabs = [("cat1", "CAT 1 Marks"), ("cat2", "CAT 2 Marks"), ("result", "Semester Result"), ("grade", "Grade")]
    view = request.args.get("view", "cat1")
    if view not in dict(tabs):
        view = "cat1"
    con = mdb()
    seed(con, who)
    top = "".join(pill(f"/marks?view={k}", t, k == view) for k, t in tabs)
    if view in ("cat1", "cat2"):
        rows = con.execute("SELECT subject,mark,max_mark FROM marks WHERE student=? AND exam=?", (who, view.upper())).fetchall()
        body = marks_table(rows)
    elif view == "result":
        body = result_body(con, who)
    else:
        body = grade_body(con, who, request.args.get("scope", "class"))
    con.close()
    return layout("Marks & Results", "marks", f'<div class="card"><div class="pills">{top}</div></div><div class="card">{body}</div>')

def setup(app):
    app.add_url_rule("/marks", "marks_page", marks_page)
    app.add_url_rule("/attendance", "attendance_page", attendance_page)
    app.add_url_rule("/attendance/mark", "mark_present", mark_present, methods=["POST"])
    certificates.setup(app)
    leaves.setup(app)      # Leave / OD page
    clubs_events.setup(app)   # Events & Clubs page

    @app.after_request
    def add_menu(response):
        if request.path in ("/student-home", "/student-dashboard") and response.status_code == 200:
            page = response.get_data(as_text=True)
            card = mark_card() if request.path == "/student-dashboard" else ""
            response.set_data(page.replace("</body>", card + MENU + "</body>"))
        return response