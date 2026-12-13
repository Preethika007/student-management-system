"""Leave / OD / Medical Leave page (independent file)

Student page : /leave
Staff page   : /staff-leaves   (approve / reject)
Connect it   : import leaves  +  leaves.setup(app)
"""
import os
import uuid
import sqlite3
import html as _html
from datetime import date, timedelta
from flask import request, session, redirect, send_from_directory, abort

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attendance.db")
UP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads_leaves")
ALLOWED = {"pdf", "jpg", "jpeg", "png"}
MAX_MB = 5
LEAVE_LETTER_REQUIRED = False   # True = normal Leave also needs a letter. Medical and OD always need one.
KINDS = {"leave": "Leave", "od": "OD (On Duty)", "medical": "Medical Leave"}


def student():
    # finds who is logged in
    for key in ("student_id", "user_id", "_user_id", "email", "username", "id"):
        if session.get(key):
            return str(session[key])
    other = {k: v for k, v in session.items() if not k.startswith("_") and k != "csrf_token"}
    return str(sorted(other.items())) if other else None


def is_staff():
    # guesses staff login from the session (any key or value that has the word "staff")
    return any("staff" in (str(k) + str(v)).lower() for k, v in session.items())


def db():
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT, kind TEXT, "
                "from_day TEXT, to_day TEXT, days INTEGER, reason TEXT, place TEXT, status TEXT, remark TEXT, "
                "fname TEXT, orig TEXT, created TEXT)")
    return con


def esc(x):
    return _html.escape(str(x))


def nice(d):
    try:
        return date.fromisoformat(d).strftime("%d-%m-%Y")
    except ValueError:
        return d or "-"


def count_days(a, b):
    n, d = 0, a
    while d <= b:
        if d.weekday() != 6:      # Sunday is a holiday
            n += 1
        d += timedelta(days=1)
    return n


CSS = """*{box-sizing:border-box}
body{margin:0;font-family:Arial,sans-serif;background:#eef2f7;color:#1f2937}
header{height:58px;background:#1a1f6b;color:#fff;padding:0 24px;font-size:20px;font-weight:bold;display:flex;align-items:center;justify-content:space-between}
header a{color:#fff;font-size:14px;font-weight:normal}
nav{position:fixed;top:58px;bottom:0;left:0;width:112px;background:#6d46a8;padding-top:14px;overflow-y:auto}
nav .brand{color:#fff;font-weight:bold;font-size:12px;letter-spacing:1px;text-align:center;padding:0 4px 12px;margin:0 12px 6px;border-bottom:1px solid rgba(255,255,255,.3)}
nav a{display:flex;flex-direction:column;align-items:center;gap:4px;padding:12px 4px;color:#fff;text-decoration:none;font-size:11px;text-align:center}
nav a .ico{font-size:20px}
nav a:hover{background:rgba(255,255,255,.15)}
nav a.on{background:#fbc531;color:#1f2937;font-weight:bold}
main{margin-left:112px;padding:12px;display:flex;flex-direction:column;gap:12px}
main.full{margin-left:0}
.card{background:#fff;border-radius:12px;padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.08);overflow-x:auto}
.pills{display:flex;flex-wrap:wrap;gap:8px}
.pill{padding:8px 16px;border-radius:20px;border:1px solid #6d46a8;color:#6d46a8;text-decoration:none;font-size:14px}
.pill.on{background:#6d46a8;color:#fff}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:9px 6px;border-bottom:1px solid #e5e7eb;vertical-align:top}
.frm{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;align-items:end}
.frm label{display:block;font-size:12px;color:#454b63;margin-bottom:4px}
.frm input,.frm select,.frm textarea{width:100%;border:1px solid #b8bfd0;border-radius:8px;padding:0 10px;font-size:14px;background:#fff;font-family:inherit}
.frm input,.frm select{height:40px}
.frm textarea{padding:8px 10px;height:40px;resize:vertical}
.frm input[type=file]{padding:8px 10px;height:auto}
.btn{height:40px;padding:0 22px;border:0;border-radius:8px;background:#6d46a8;color:#fff;font-weight:bold;cursor:pointer}
.btn.red{background:#c62828;height:32px;padding:0 14px}
.btn.green{background:#2e7d32;height:32px;padding:0 14px}
.msg{background:#fff7da;border:1px solid #fbc531;border-radius:8px;padding:10px 14px}
small.note{display:block;color:#6b7280}
.bdg{font-size:12px;padding:3px 12px;border-radius:12px;background:#e5e7eb;color:#555;white-space:nowrap}
.bdg.yes{background:#c9efe2;color:#0b5a45}
.bdg.part{background:#fde9b8;color:#7a4b00}
.bdg.no{background:#f8d0d0;color:#8a1c1c}
.stats{display:flex;flex-wrap:wrap;gap:12px}
.stat{flex:1;min-width:130px;background:#f3f0fa;border-radius:10px;padding:10px 14px}
.stat b{display:block;font-size:22px;color:#6d46a8}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.row input{height:32px;border:1px solid #b8bfd0;border-radius:8px;padding:0 8px;font-size:13px}"""


def student_layout(title, body):
    def link(href, ico, name, on=False):
        c = ' class="on"' if on else ""
        return f'<a{c} href="{href}"><span class="ico">{ico}</span>{name}</a>'
    nav = ('<div class="brand">EDUTRACK</div>'
           + link("/student-home", "&#127968;", "Home")
           + link("/student-dashboard", "&#128202;", "Dashboard")
           + link("/attendance", "&#128197;", "Attendance")
           + link("/marks", "&#127891;", "Marks")
           + link("/certificates", "&#127942;", "Certificates")
           + link("/leave", "&#128221;", "Leave", True))
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style><header>EduTrack - {title}</header>'
            f'<nav>{nav}</nav><main>{body}</main>')


def staff_layout(title, body):
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style>'
            f'<header>EduTrack - {title}<a href="javascript:history.back()" style="float:right;padding:6px 14px;background:#fff;color:#1a237e;border-radius:6px;text-decoration:none;font-weight:700">&larr; Back</a></header>'
            f'<main class="full">{body}</main>')
def pill(href, text, on):
    return f'<a class="pill{" on" if on else ""}" href="{href}">{text}</a>'


def badge(status):
    cls = {"Approved": "yes", "Pending": "part", "Rejected": "no"}.get(status, "")
    return f'<span class="bdg {cls}">{esc(status)}</span>'


FORM_JS = """<script>
(function(){
  var k = document.getElementById('lv_kind'), p = document.getElementById('lv_place'),
      f = document.getElementById('lv_file'), fl = document.getElementById('lv_flabel'),
      need = %s;
  function upd(){
    var v = k.value;
    p.style.display = v === 'od' ? 'block' : 'none';
    p.querySelector('input').required = v === 'od';
    var req = v === 'od' || v === 'medical' || (v === 'leave' && need);
    f.required = req;
    fl.textContent = (req ? 'Leave letter / proof (required)' : 'Leave letter (optional)') + ' - PDF/JPG/PNG, max 5 MB';
  }
  k.addEventListener('change', upd); upd();
})();
</script>"""


# ---------------- STUDENT PAGE ----------------
def leave_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    msg = request.args.get("msg", "")
    con = db()
    rows = con.execute("SELECT id,kind,from_day,to_day,days,reason,place,status,remark,fname,created "
                       "FROM leaves WHERE student=? ORDER BY id DESC", (who,)).fetchall()
    con.close()

    pending = sum(1 for r in rows if r[7] == "Pending")
    used = {"leave": 0, "od": 0, "medical": 0}
    for r in rows:
        if r[7] == "Approved" and r[1] in used:
            used[r[1]] += r[4]
    stats = (f'<div class="stats">'
             f'<div class="stat"><b>{pending}</b>Pending requests</div>'
             f'<div class="stat"><b>{used["leave"]}</b>Leave days approved</div>'
             f'<div class="stat"><b>{used["od"]}</b>OD days approved</div>'
             f'<div class="stat"><b>{used["medical"]}</b>Medical days approved</div></div>')

    opts = "".join(f'<option value="{k}">{v}</option>' for k, v in KINDS.items())
    today = date.today().isoformat()
    form = (f'<b>Apply for Leave / OD</b>'
            f'<form class="frm" method="post" action="/leave/apply" enctype="multipart/form-data" style="margin-top:10px">'
            f'<div><label>Type</label><select name="kind" id="lv_kind">{opts}</select></div>'
            f'<div><label>From date</label><input type="date" name="from_day" min="{today}" required></div>'
            f'<div><label>To date</label><input type="date" name="to_day" min="{today}" required></div>'
            f'<div id="lv_place" style="display:none"><label>Event / Place (for OD)</label><input name="place" maxlength="120"></div>'
            f'<div style="grid-column:1/-1"><label>Reason</label><textarea name="reason" maxlength="300" required></textarea></div>'
            f'<div><label id="lv_flabel">Leave letter (optional)</label><input type="file" id="lv_file" name="file" accept=".pdf,.jpg,.jpeg,.png"></div>'
            f'<div><button class="btn">Submit</button></div></form>'
            + FORM_JS % ("true" if LEAVE_LETTER_REQUIRED else "false"))

    tr = ""
    for lid, kind, fd, td, days, reason, place, status, remark, fname, created in rows:
        extra = f'<small class="note">{esc(place)}</small>' if place else ""
        rem = f'<small class="note">Mentor: {esc(remark)}</small>' if remark else ""
        view = f'<a href="/leave/file/{lid}" target="_blank">View</a>' if fname else "-"
        cancel = ""
        if status == "Pending":
            cancel = (f'<form method="post" action="/leave/cancel/{lid}" style="margin:0" '
                      f'onsubmit="return confirm(\'Cancel this request?\')"><button class="btn red">Cancel</button></form>')
        tr += (f'<tr><td>{nice(created)}</td><td>{esc(KINDS.get(kind, kind))}{extra}</td>'
               f'<td>{nice(fd)} to {nice(td)}</td><td>{days}</td><td>{esc(reason)}</td><td>{view}</td>'
               f'<td>{badge(status)}{rem}</td><td>{cancel}</td></tr>')
    table = (f'<table><tr><th>Applied</th><th>Type</th><th>Dates</th><th>Days</th><th>Reason</th>'
             f'<th>Letter</th><th>Status</th><th></th></tr>{tr}</table>'
             if rows else "<p>No leave requests yet.</p>")
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    return student_layout("Leave / OD", f'{banner}<div class="card">{stats}</div>'
                          f'<div class="card">{form}</div><div class="card"><b>My requests</b>{table}</div>')


def leave_apply():
    who = student()
    if not who:
        return redirect("/student-login")
    back = "/leave?msg="
    kind = request.form.get("kind", "leave")
    if kind not in KINDS:
        kind = "leave"
    reason = request.form.get("reason", "").strip()[:300]
    place = request.form.get("place", "").strip()[:120] if kind == "od" else ""
    try:
        a = date.fromisoformat(request.form.get("from_day", ""))
        b = date.fromisoformat(request.form.get("to_day", ""))
    except ValueError:
        return redirect(back + "Please choose both dates")
    if b < a:
        return redirect(back + "To date cannot be before From date")
    if (b - a).days > 180:
        return redirect(back + "Leave period is too long")
    if not reason:
        return redirect(back + "Please enter the reason")
    if kind == "od" and not place:
        return redirect(back + "Please enter the event / place for OD")
    days = count_days(a, b)
    if days == 0:
        return redirect(back + "Selected dates are only Sundays (holiday)")

    needs_file = kind in ("od", "medical") or LEAVE_LETTER_REQUIRED
    f = request.files.get("file")
    fname = orig = ""
    if f and f.filename:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED:
            return redirect(back + "Only PDF, JPG or PNG files are allowed")
        data = f.read(MAX_MB * 1024 * 1024 + 1)
        if len(data) > MAX_MB * 1024 * 1024:
            return redirect(back + "File is too big (max 5 MB)")
        os.makedirs(UP, exist_ok=True)
        fname = uuid.uuid4().hex + "." + ext
        with open(os.path.join(UP, fname), "wb") as out:
            out.write(data)
        orig = os.path.basename(f.filename)[:120]
    elif needs_file:
        return redirect(back + "Please upload the letter / proof for this type")

    con = db()
    with con:
        con.execute("INSERT INTO leaves(student,kind,from_day,to_day,days,reason,place,status,remark,fname,orig,created) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (who, kind, a.isoformat(), b.isoformat(), days, reason, place, "Pending", "", fname, orig,
                     date.today().isoformat()))
    con.close()
    return redirect(back + "Request submitted. Waiting for mentor approval")


def leave_file(lid):
    who = student()
    if not who:
        abort(404)
    con = db()
    row = con.execute("SELECT student,fname FROM leaves WHERE id=?", (lid,)).fetchone()
    con.close()
    if not row or not row[1] or not (row[0] == who or is_staff()):
        abort(404)
    return send_from_directory(UP, row[1])


def leave_cancel(lid):
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    row = con.execute("SELECT fname FROM leaves WHERE id=? AND student=? AND status='Pending'", (lid, who)).fetchone()
    if row:
        with con:
            con.execute("DELETE FROM leaves WHERE id=?", (lid,))
        if row[0]:
            try:
                os.remove(os.path.join(UP, row[0]))
            except OSError:
                pass
    con.close()
    return redirect("/leave?msg=" + ("Request cancelled" if row else "Only pending requests can be cancelled"))


# ---------------- STAFF PAGE ----------------
def staff_leaves():
    if not is_staff():
        return 'Please <a href="/staff-login">login as staff</a> first'
    status = request.args.get("status", "Pending")
    if status not in ("Pending", "Approved", "Rejected", "All"):
        status = "Pending"
    msg = request.args.get("msg", "")
    con = db()
    if status == "All":
        rows = con.execute("SELECT id,student,kind,from_day,to_day,days,reason,place,status,remark,fname "
                           "FROM leaves ORDER BY id DESC").fetchall()
    else:
        rows = con.execute("SELECT id,student,kind,from_day,to_day,days,reason,place,status,remark,fname "
                           "FROM leaves WHERE status=? ORDER BY id DESC", (status,)).fetchall()
    con.close()
    tabs = "".join(pill(f"/staff-leaves?status={s}", s, s == status) for s in ("Pending", "Approved", "Rejected", "All"))
    tr = ""
    for lid, who, kind, fd, td, days, reason, place, st, remark, fname in rows:
        extra = f'<small class="note">{esc(place)}</small>' if place else ""
        view = f'<a href="/leave/file/{lid}" target="_blank">View</a>' if fname else "-"
        if st == "Pending":
            act = (f'<form method="post" action="/staff-leaves/decide/{lid}" class="row">'
                   f'<input name="remark" maxlength="150" placeholder="Remarks (optional)">'
                   f'<button class="btn green" name="action" value="Approved">Approve</button>'
                   f'<button class="btn red" name="action" value="Rejected">Reject</button></form>')
        else:
            act = f'<small class="note">{esc(remark)}</small>' if remark else ""
        tr += (f'<tr><td>{esc(who)}</td><td>{esc(KINDS.get(kind, kind))}{extra}</td>'
               f'<td>{nice(fd)} to {nice(td)}</td><td>{days}</td><td>{esc(reason)}</td><td>{view}</td>'
               f'<td>{badge(st)}</td><td>{act}</td></tr>')
    table = (f'<table><tr><th>Student</th><th>Type</th><th>Dates</th><th>Days</th><th>Reason</th>'
             f'<th>Letter</th><th>Status</th><th>Action</th></tr>{tr}</table>'
             if rows else "<p>No requests here.</p>")
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    return staff_layout("Leave / OD Requests", f'{banner}<div class="card"><div class="pills">{tabs}</div></div>'
                                              f'<div class="card">{table}</div>')


def staff_decide(lid):
    if not is_staff():
        return redirect("/staff-login")
    action = request.form.get("action")
    if action not in ("Approved", "Rejected"):
        abort(400)
    con = db()
    with con:
        con.execute("UPDATE leaves SET status=?, remark=? WHERE id=? AND status='Pending'",
                    (action, request.form.get("remark", "").strip()[:150], lid))
    con.close()
    return redirect(f"/staff-leaves?status=Pending&msg=Request {action.lower()}")


# ---------------- adds the "Leave" button to the other pages' left menu ----------------
NAV_JS = """<script>
window.addEventListener('load', function(){
  var nav = document.querySelector('nav');
  if (!nav || nav.querySelector('a[href="/leave"]')) return;
  var all = nav.querySelectorAll('a'), last = all[all.length - 1];
  var a = last ? last.cloneNode(false) : document.createElement('a');
  a.removeAttribute('id'); a.classList.remove('on'); a.classList.remove('active');
  a.href = '/leave';
  a.innerHTML = '<div style="font-size:22px">&#128221;</div>Leave';
  nav.appendChild(a);
});
</script>"""
NAV_PAGES = ("/student-home", "/student-dashboard", "/attendance", "/marks", "/certificates")


def setup(app):
    app.add_url_rule("/leave", "leave_page", leave_page)
    app.add_url_rule("/leave/apply", "leave_apply", leave_apply, methods=["POST"])
    app.add_url_rule("/leave/file/<int:lid>", "leave_file", leave_file)
    app.add_url_rule("/leave/cancel/<int:lid>", "leave_cancel", leave_cancel, methods=["POST"])
    app.add_url_rule("/staff-leaves", "staff_leaves", staff_leaves)
    app.add_url_rule("/staff-leaves/decide/<int:lid>", "staff_decide", staff_decide, methods=["POST"])

    @app.after_request
    def add_leave_link(response):
        if request.path in NAV_PAGES and response.status_code == 200 and response.mimetype == "text/html":
            page = response.get_data(as_text=True)
            page = page.replace("</body>", NAV_JS + "</body>") if "</body>" in page else page + NAV_JS
            response.set_data(page)
        return response