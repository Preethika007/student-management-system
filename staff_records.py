import calendar
import html
import os
import sqlite3
from datetime import date, timedelta
from flask import request, session, redirect, abort

import attendance as att   # your attendance.py (same folder)

MAIN_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

STYLE = """*{box-sizing:border-box}
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#eef2f7;color:#1f2937}
header{background:#0b1040;color:#fff;padding:0 28px;height:60px;display:flex;align-items:center;justify-content:space-between;font-size:20px;font-weight:bold}
header a{color:#fff;text-decoration:none;font-size:15px;font-weight:normal;background:rgba(255,255,255,.15);padding:8px 18px;border-radius:8px}
main{max-width:760px;margin:16px auto;padding:0 12px}
.card{background:#fff;border-radius:12px;padding:16px;margin-bottom:14px;box-shadow:0 1px 4px rgba(0,0,0,.1)}
.pills a{display:inline-block;margin:0 6px 6px 0;padding:8px 14px;border:1px solid #6d46a8;border-radius:20px;color:#6d46a8;text-decoration:none}
.pills a.on{background:#6d46a8;color:#fff}
.days{display:grid;grid-template-columns:repeat(auto-fill,minmax(90px,1fr));gap:8px}
.days label{border:1px solid #c8d0e0;border-radius:8px;padding:8px;font-size:14px;display:block}
input,select{padding:8px;border:1px solid #b8bfd0;border-radius:6px;font-size:15px}
table{width:100%;border-collapse:collapse}
td,th{padding:6px 4px;text-align:left}
td input,td select{width:100%}
.btn{padding:11px 22px;border:0;border-radius:8px;background:#243a8f;color:#fff;font-size:16px;cursor:pointer;margin-top:12px}
.ok{background:#e3f6ea;color:#1d6b3a;padding:9px;border-radius:6px;margin-bottom:12px}
a.back{display:inline-block;margin-bottom:12px;color:#243a8f}"""


def page(title, body, back=None):
    """Common page. back = URL for the '← Back' button on the right side of the header."""
    back_btn = ('<a href="%s" style="float:right;padding:6px 14px!important;background:#fff!important;'
                'color:#1a237e!important;border-radius:6px!important;text-decoration:none!important;'
                'font-weight:700!important">&larr; Back</a>' % back) if back else ""
    return ('<!doctype html><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><style>%s</style>'
            '<header><span>EduTrack - %s</span>%s</header><main>%s</main>'
            % (title, STYLE, title, back_btn, body))

def my_student(user_id):
    """Name of the student if he/she belongs to the logged-in staff, else None."""
    con = sqlite3.connect(MAIN_DB)
    row = con.execute(
        "SELECT name FROM users WHERE id=? AND role='student' AND mentor_id=?",
        (user_id, session["user_id"])).fetchone()
    con.close()
    return row[0] if row else None


def num(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------ attendance
def month_start(text):
    try:
        return date.fromisoformat((text or "") + "-01")
    except ValueError:
        return date.today().replace(day=1)


def eligible_days(first):
    today = date.today()
    out = []
    for n in range(1, calendar.monthrange(first.year, first.month)[1] + 1):
        d = first.replace(day=n)
        if d.weekday() != 6 and att.START <= d <= today:
            out.append(d)
    return out


def sync_percent(user_id):
    """Keeps the 'Attendance %' ring on the dashboard in step with the calendar."""
    marked = att.present_days(str(user_id))
    today = date.today()
    days = [att.START + timedelta(i) for i in range((today - att.START).days + 1)]
    days = [d for d in days if d.weekday() != 6]
    if not days:
        return
    pct = round(sum(d.isoformat() in marked for d in days) * 100 / len(days), 1)
    con = sqlite3.connect(MAIN_DB)
    with con:
        con.execute("UPDATE students SET attendance=? WHERE user_id=?", (pct, user_id))
    con.close()


def staff_attendance(user_id):
    if session.get("role") != "staff":
        return redirect("/staff-login")
    name = my_student(user_id)
    if name is None:
        abort(404)
    who = str(user_id)
    first = month_start(request.values.get("month"))
    days = eligible_days(first)

    if request.method == "POST":
        chosen = set(request.form.getlist("day"))
        con = att.db()
        with con:
            for d in days:
                iso = d.isoformat()
                if iso in chosen:
                    con.execute("INSERT OR IGNORE INTO checkin VALUES(?,?)", (who, iso))
                else:
                    con.execute("DELETE FROM checkin WHERE student=? AND day=?", (who, iso))
        con.close()
        sync_percent(user_id)
        return redirect("/staff-attendance/%d?month=%s&saved=1" % (user_id, first.strftime("%Y-%m")))

    marked = att.present_days(who)
    boxes = "".join(
        '<label><input type="checkbox" name="day" value="%s"%s> %d %s</label>'
        % (d.isoformat(), " checked" if d.isoformat() in marked else "", d.day, d.strftime("%a"))
        for d in days) or "<p>No days to edit in this month.</p>"
    msg = '<div class="ok">Saved.</div>' if request.args.get("saved") else ""
    body = (
        '%s'
        '<div class="card"><h3 style="margin-top:0">%s</h3>'
        '<form method="get">Month: <input type="month" name="month" value="%s" onchange="this.form.submit()"></form></div>'
        '<form method="post" class="card"><input type="hidden" name="month" value="%s">'
        '<p>Tick the days the student was <b>Present</b>. Untick = Absent. Sundays are holidays.</p>'
        '<div class="days">%s</div><button class="btn">Save attendance</button></form>'
        % (msg, html.escape(name), first.strftime("%Y-%m"), first.strftime("%Y-%m"), boxes))
    return page("Edit attendance", body, back="/edit-student/%d" % user_id)


# ----------------------------------------------------------------- marks
TABS = [("cat1", "CAT 1"), ("cat2", "CAT 2"), ("result", "Semester result")]


def grade_select(current):
    opts = '<option value="">-</option>' + "".join(
        '<option%s>%s</option>' % (" selected" if g == current else "", g) for g in att.POINTS)
    return '<select name="grade">%s</select>' % opts


def staff_marks(user_id):
    if session.get("role") != "staff":
        return redirect("/staff-login")
    name = my_student(user_id)
    if name is None:
        abort(404)
    who = str(user_id)
    view = request.values.get("view", "cat1")
    if view not in dict(TABS):
        view = "cat1"
    sem = int(num(request.values.get("sem")) or 1)
    sem = max(1, min(8, sem))
    con = att.mdb()

    if request.method == "POST":
        f = request.form
        with con:
            if view == "result":
                con.execute("DELETE FROM results WHERE student=? AND semester=?", (who, sem))
                for sub, g in zip(f.getlist("subject"), f.getlist("grade")):
                    sub = sub.strip()
                    if sub and g in att.POINTS:
                        con.execute("INSERT INTO results VALUES(?,?,?,?,?)",
                                    (who, sem, sub, g, att.POINTS[g]))
            else:
                exam = view.upper()
                con.execute("DELETE FROM marks WHERE student=? AND exam=?", (who, exam))
                for sub, m, x in zip(f.getlist("subject"), f.getlist("mark"), f.getlist("maxmark")):
                    sub, m, x = sub.strip(), num(m), (num(x) or 50)
                    if sub and m is not None and x > 0:
                        con.execute("INSERT INTO marks VALUES(?,?,?,?,?)",
                                    (who, exam, sub, min(max(m, 0), x), x))
        con.close()
        return redirect("/staff-marks/%d?view=%s&sem=%d&saved=1" % (user_id, view, sem))

    if view == "result":
        existing = con.execute("SELECT subject, grade FROM results WHERE student=? AND semester=?",
                               (who, sem)).fetchall()
    else:
        existing = con.execute("SELECT subject, mark, max_mark FROM marks WHERE student=? AND exam=?",
                               (who, view.upper())).fetchall()
    con.close()

    blank = max(3, 6 - len(existing))
    rows = ""
    if view == "result":
        for sub, g in list(existing) + [("", "")] * blank:
            rows += '<tr><td><input name="subject" value="%s"></td><td>%s</td></tr>' % (
                html.escape(sub), grade_select(g))
        head = "<tr><th>Subject</th><th>Grade</th></tr>"
        sem_box = ('<form method="get" class="card">Semester: <select name="sem" onchange="this.form.submit()">%s</select>'
                   '<input type="hidden" name="view" value="result"></form>'
                   % "".join('<option%s>%d</option>' % (" selected" if s == sem else "", s) for s in range(1, 9)))
    else:
        for sub, m, x in list(existing) + [("", None, 50)] * blank:
            rows += ('<tr><td><input name="subject" value="%s"></td>'
                     '<td><input name="mark" type="number" step="0.1" min="0" value="%s"></td>'
                     '<td><input name="maxmark" type="number" step="0.1" min="1" value="%g"></td></tr>'
                     % (html.escape(sub), "" if m is None else "%g" % m, x))
        head = "<tr><th>Subject</th><th>Mark</th><th>Out of</th></tr>"
        sem_box = ""

    pills = "".join('<a class="%s" href="/staff-marks/%d?view=%s">%s</a>'
                    % ("on" if k == view else "", user_id, k, t) for k, t in TABS)
    msg = '<div class="ok">Saved.</div>' if request.args.get("saved") else ""
    body = (
        '%s'
        '<div class="card"><h3 style="margin-top:0">%s</h3><div class="pills">%s</div></div>%s'
        '<form method="post" class="card"><input type="hidden" name="view" value="%s">'
        '<input type="hidden" name="sem" value="%d">'
        '<table>%s%s</table><button class="btn">Save</button></form>'
        % (msg, html.escape(name), pills, sem_box, view, sem, head, rows))
    return page("Edit marks", body, back="/edit-student/%d" % user_id)


def setup(app):
    app.add_url_rule("/staff-attendance/<int:user_id>", "staff_attendance",
                     staff_attendance, methods=["GET", "POST"])
    app.add_url_rule("/staff-marks/<int:user_id>", "staff_marks",
                     staff_marks, methods=["GET", "POST"])