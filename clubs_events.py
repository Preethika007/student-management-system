"""Events & Clubs page (independent file)

Student page : /events        (tabs: Events | Clubs | My Activity)
Staff page   : /staff-events  (in the second file clubs_staff.py)
Connect it   : import clubs_events  +  clubs_events.setup(app)
Needs        : leaves.py, certificates.py and clubs_staff.py in the same folder
"""
import os
import uuid
import sqlite3
from datetime import date, timedelta
from flask import request, redirect

import certificates
import leaves
from leaves import student, is_staff, esc, nice, pill

DEMO = True        # True = adds 4 sample clubs and 4 sample events once. Change to False later.
ALLOWED = {"pdf", "jpg", "jpeg", "png"}
MAX_MB = 5

CSS = leaves.CSS + """
.egrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px}
.ecard{background:#fff;border-radius:12px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.08);display:flex;flex-direction:column;gap:6px}
.ecard h4{margin:0;font-size:16px}
.ecard p{margin:0;font-size:13px;color:#4b5563}
.ecard.past{opacity:.75}
.meta{font-size:13px;color:#454b63}
.btn.sm{height:34px;padding:0 16px}
.sec{margin:4px 0 0;font-size:16px}
details summary{cursor:pointer;color:#6d46a8}
details div{font-size:13px;color:#454b63;padding:4px 0}"""


def db():
    con = sqlite3.connect(leaves.DB)
    con.execute("CREATE TABLE IF NOT EXISTS clubs(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, descr TEXT, coordinator TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, club_id INTEGER, "
                "day TEXT, time TEXT, venue TEXT, descr TEXT, deadline TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS event_reg(event_id INTEGER, student TEXT, created TEXT, PRIMARY KEY(event_id, student))")
    cols = {r[1] for r in con.execute("PRAGMA table_info(event_reg)")}
    for c in ("name", "regno", "dept", "year", "phone", "email", "extra"):
        if c not in cols:
            con.execute(f"ALTER TABLE event_reg ADD COLUMN {c} TEXT")
    con.execute("CREATE TABLE IF NOT EXISTS club_members(club_id INTEGER, student TEXT, created TEXT, PRIMARY KEY(club_id, student))")
    con.execute("CREATE TABLE IF NOT EXISTS ev_meta(k TEXT PRIMARY KEY)")
    if DEMO and not con.execute("SELECT 1 FROM ev_meta WHERE k='seeded'").fetchone():
        for name, descr in (("Coding Club", "Weekly coding practice, hackathons and project building."),
                            ("Robotics Club", "Build robots, drones and IoT projects together."),
                            ("Cultural Club", "Dance, music, drama and college cultural fest."),
                            ("Sports Club", "Inter-department matches and fitness events.")):
            con.execute("INSERT INTO clubs(name,descr,coordinator) VALUES(?,?,?)", (name, descr, "Staff coordinator"))
        ids = [r[0] for r in con.execute("SELECT id FROM clubs ORDER BY id")]
        t = date.today()
        sample = [("Hackathon 2026", ids[0], t + timedelta(days=10), "09:30", "Seminar Hall", "24-hour team coding challenge.", t + timedelta(days=7)),
                  ("Robo Race", ids[1], t + timedelta(days=20), "10:00", "Main Ground", "Line follower robot race.", t + timedelta(days=15)),
                  ("Cultural Fest", ids[2], t + timedelta(days=30), "16:00", "Auditorium", "Dance, music and drama performances.", t + timedelta(days=25)),
                  ("Inter-Dept Cricket", ids[3], t - timedelta(days=5), "09:00", "College Ground", "Department cricket tournament.", t - timedelta(days=8))]
        for title, cid, day, tm, venue, descr, dl in sample:
            con.execute("INSERT INTO events(title,club_id,day,time,venue,descr,deadline) VALUES(?,?,?,?,?,?,?)",
                        (title, cid, day.isoformat(), tm, venue, descr, dl.isoformat()))
        con.execute("INSERT INTO ev_meta VALUES('seeded')")
        con.commit()
    return con


def layout(title, body):
    def link(href, ico, name, on=False):
        c = ' class="on"' if on else ""
        return f'<a{c} href="{href}"><span class="ico">{ico}</span>{name}</a>'
    nav = ('<div class="brand">EDUTRACK</div>'
           + link("/student-home", "&#127968;", "Home")
           + link("/student-dashboard", "&#128202;", "Dashboard")
           + link("/attendance", "&#128197;", "Attendance")
           + link("/marks", "&#127891;", "Marks")
           + link("/certificates", "&#127942;", "Certificates")
           + link("/leave", "&#128221;", "Leave")
           + link("/events", "&#127881;", "Events", True))
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style><header>EduTrack - {title}</header>'
            f'<nav>{nav}</nav><main>{body}</main>')


def post_btn(action, label, cls="btn sm", confirm=""):
    c = f' onsubmit="return confirm(\'{confirm}\')"' if confirm else ""
    return f'<form method="post" action="{action}" style="margin:0"{c}><button class="{cls}">{label}</button></form>'


# ---------------- STUDENT PAGE ----------------
def event_card(r, mine, today):
    eid, title, club, day, tm, venue, descr, deadline, count = r
    past = day < today
    last = deadline or day
    if eid in mine:
        act = '<span class="bdg yes">Registered</span> ' + (post_btn(f"/events/unregister/{eid}", "Cancel", "btn red", "Cancel your registration?") if not past else "")
    elif past or last < today:
        act = '<span class="bdg">Registration closed</span>'
    else:
        act = f'<a class="btn sm" href="/events/register/{eid}" style="display:inline-flex;align-items:center;text-decoration:none">Register</a>'
    club_b = f'<span class="bdg part">{esc(club)}</span>' if club else ""
    return (f'<div class="ecard{" past" if past else ""}"><h4>{esc(title)}</h4><div>{club_b}</div>'
            f'<div class="meta">&#128197; {nice(day)} {esc(tm or "")}<br>&#128205; {esc(venue or "-")}</div>'
            f'<p>{esc(descr or "")}</p>'
            f'<div class="meta">Last date to register: {nice(last)} &nbsp;|&nbsp; {count} registered</div>'
            f'<div class="row" style="margin-top:6px">{act}</div></div>')


def events_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    tab = request.args.get("tab", "events")
    if tab not in ("events", "clubs", "mine"):
        tab = "events"
    msg = request.args.get("msg", "")
    today = date.today().isoformat()
    con = db()
    if tab == "events":
        rows = con.execute("SELECT e.id,e.title,c.name,e.day,e.time,e.venue,e.descr,e.deadline,"
                           "(SELECT COUNT(*) FROM event_reg r WHERE r.event_id=e.id) "
                           "FROM events e LEFT JOIN clubs c ON c.id=e.club_id ORDER BY e.day").fetchall()
        mine = {r[0] for r in con.execute("SELECT event_id FROM event_reg WHERE student=?", (who,))}
        up = "".join(event_card(r, mine, today) for r in rows if r[3] >= today)
        past = "".join(event_card(r, mine, today) for r in rows if r[3] < today)
        body = (f'<b class="sec">Upcoming events</b><div class="egrid">{up or "<p>No upcoming events.</p>"}</div>'
                + (f'<b class="sec">Past events</b><div class="egrid">{past}</div>' if past else ""))
    elif tab == "clubs":
        rows = con.execute("SELECT c.id,c.name,c.descr,c.coordinator,"
                           "(SELECT COUNT(*) FROM club_members m WHERE m.club_id=c.id) FROM clubs c ORDER BY c.name").fetchall()
        joined = {r[0] for r in con.execute("SELECT club_id FROM club_members WHERE student=?", (who,))}
        cards = ""
        for cid, name, descr, coord, n in rows:
            if cid in joined:
                act = '<span class="bdg yes">Member</span> ' + post_btn(f"/events/club/leave/{cid}", "Leave", "btn red", "Leave this club?")
            else:
                act = post_btn(f"/events/club/join/{cid}", "Join")
            cards += (f'<div class="ecard"><h4>{esc(name)}</h4><p>{esc(descr or "")}</p>'
                      f'<div class="meta">Coordinator: {esc(coord or "-")} &nbsp;|&nbsp; {n} members</div>'
                      f'<div class="row" style="margin-top:6px">{act}</div></div>')
        body = f'<div class="egrid">{cards or "<p>No clubs yet.</p>"}</div>'
    else:
        ev = con.execute("SELECT e.id,e.title,e.day,e.venue FROM event_reg r JOIN events e ON e.id=r.event_id "
                         "WHERE r.student=? ORDER BY e.day DESC", (who,)).fetchall()
        tr = ""
        for eid, title, day, venue in ev:
            if day >= today:
                status = '<span class="bdg part">Upcoming</span>'
                act = post_btn(f"/events/unregister/{eid}", "Cancel", "btn red", "Cancel your registration?")
            else:
                status = '<span class="bdg yes">Completed</span>'
                act = (f'<form method="post" action="/events/cert/{eid}" enctype="multipart/form-data" class="row" style="margin:0">'
                       f'<input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png" required>'
                       f'<button class="btn sm">Add certificate</button></form>')
            tr += f'<tr><td>{esc(title)}</td><td>{nice(day)}</td><td>{esc(venue or "-")}</td><td>{status}</td><td>{act}</td></tr>'
        t1 = (f'<table><tr><th>Event</th><th>Date</th><th>Venue</th><th>Status</th><th>Action</th></tr>{tr}</table>'
              if ev else "<p>You have not registered for any event.</p>")
        cl = con.execute("SELECT c.id,c.name,c.coordinator FROM club_members m JOIN clubs c ON c.id=m.club_id "
                         "WHERE m.student=? ORDER BY c.name", (who,)).fetchall()
        tr = "".join(f'<tr><td>{esc(n)}</td><td>{esc(co or "-")}</td><td>{post_btn(f"/events/club/leave/{cid}", "Leave", "btn red", "Leave this club?")}</td></tr>'
                     for cid, n, co in cl)
        t2 = (f'<table><tr><th>Club</th><th>Coordinator</th><th></th></tr>{tr}</table>'
              if cl else "<p>You have not joined any club.</p>")
        body = (f'<div class="card"><b>My events</b>{t1}'
                f'<small class="note">After an event is completed, upload your participation certificate. '
                f'It will appear in your Certificates page.</small></div>'
                f'<div class="card"><b>My clubs</b>{t2}</div>')
    con.close()
    tabs = (pill("/events?tab=events", "Events", tab == "events") + pill("/events?tab=clubs", "Clubs", tab == "clubs")
            + pill("/events?tab=mine", "My Activity", tab == "mine"))
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    inner = body if tab == "mine" else f'<div class="card">{body}</div>'
    return layout("Events & Clubs", f'<div class="card"><div class="pills">{tabs}</div></div>{banner}{inner}')


YEARS = ["1st year", "2nd year", "3rd year", "4th year"]
SQL_REG = "INSERT OR REPLACE INTO event_reg(event_id,student,created,name,regno,dept,year,phone,email,extra) VALUES(?,?,?,?,?,?,?,?,?,?)"
SQL_LAST = "SELECT name,regno,dept,year,phone,email FROM event_reg WHERE student=? AND name IS NOT NULL AND name!='' ORDER BY rowid DESC LIMIT 1"


def event_register(eid):
    # GET = shows the details form, POST = checks the details and registers
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    ev = con.execute("SELECT title,day,time,venue,deadline FROM events WHERE id=?", (eid,)).fetchone()
    today = date.today().isoformat()
    if not ev:
        con.close()
        return redirect("/events?tab=events&msg=Event not found")
    if ev[1] < today or (ev[4] or ev[1]) < today:
        con.close()
        return redirect("/events?tab=events&msg=Registration is closed for this event")
    err, extra = "", ""
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()[:80]
        regno = f.get("regno", "").strip()[:30]
        dept = f.get("dept", "").strip()[:60]
        year = f.get("year", "")
        phone = f.get("phone", "").strip()
        email = f.get("email", "").strip()[:80]
        extra = f.get("extra", "").strip()[:150]
        if not (name and regno and dept):
            err = "Please fill your name, register number and department"
        elif year not in YEARS:
            err = "Please select your year"
        elif not (phone.isdigit() and len(phone) == 10):
            err = "Phone number must be 10 digits"
        elif "@" not in email or "." not in email:
            err = "Please enter a valid email"
        if not err:
            with con:
                con.execute(SQL_REG, (eid, who, today, name, regno, dept, year, phone, email, extra))
            con.close()
            return redirect("/events?tab=events&msg=Registered successfully for " + ev[0])
        vals = (name, regno, dept, year, phone, email)
    else:
        vals = con.execute(SQL_LAST, (who,)).fetchone() or ("", "", "", "", "", "")
    con.close()
    yopts = '<option value="">Select year</option>' + "".join(
        f'<option{" selected" if y == vals[3] else ""}>{y}</option>' for y in YEARS)
    banner = f'<div class="msg">{esc(err)}</div>' if err else ""
    form = (f'<b>{esc(ev[0])}</b>'
            f'<div class="meta">&#128197; {nice(ev[1])} {esc(ev[2] or "")} &nbsp; &#128205; {esc(ev[3] or "-")}</div>'
            f'<form class="frm" method="post" action="/events/register/{eid}" style="margin-top:12px">'
            f'<div><label>Full name</label><input name="name" maxlength="80" value="{esc(vals[0])}" required></div>'
            f'<div><label>Register number</label><input name="regno" maxlength="30" value="{esc(vals[1])}" required></div>'
            f'<div><label>Department</label><input name="dept" maxlength="60" value="{esc(vals[2])}" required></div>'
            f'<div><label>Year</label><select name="year" required>{yopts}</select></div>'
            f'<div><label>Phone number</label><input name="phone" maxlength="10" inputmode="numeric" value="{esc(vals[4])}" required></div>'
            f'<div><label>Email</label><input type="email" name="email" maxlength="80" value="{esc(vals[5])}" required></div>'
            f'<div style="grid-column:1/-1"><label>Team name / remarks (optional)</label>'
            f'<input name="extra" maxlength="150" value="{esc(extra)}"></div>'
            f'<div class="row"><button class="btn">Register</button>'
            f'<a href="/events?tab=events">Cancel</a></div></form>')
    return layout("Event Registration", f'{banner}<div class="card">{form}</div>')


def event_unregister(eid):
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    with con:
        con.execute("DELETE FROM event_reg WHERE event_id=? AND student=?", (eid, who))
    con.close()
    return redirect("/events?tab=mine&msg=Registration cancelled")


def club_join(cid):
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    if con.execute("SELECT 1 FROM clubs WHERE id=?", (cid,)).fetchone():
        with con:
            con.execute("INSERT OR IGNORE INTO club_members VALUES(?,?,?)", (cid, who, date.today().isoformat()))
        m = "You joined the club"
    else:
        m = "Club not found"
    con.close()
    return redirect("/events?tab=clubs&msg=" + m)


def club_leave(cid):
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    with con:
        con.execute("DELETE FROM club_members WHERE club_id=? AND student=?", (cid, who))
    con.close()
    return redirect("/events?tab=clubs&msg=You left the club")


def event_cert(eid):
    # saves the participation certificate into the Certificates page
    who = student()
    if not who:
        return redirect("/student-login")
    back = "/events?tab=mine&msg="
    con = db()
    row = con.execute("SELECT e.title,e.day FROM event_reg r JOIN events e ON e.id=r.event_id "
                      "WHERE r.event_id=? AND r.student=?", (eid, who)).fetchone()
    con.close()
    if not row:
        return redirect(back + "Register for the event first")
    if row[1] >= date.today().isoformat():
        return redirect(back + "You can add the certificate after the event is completed")
    f = request.files.get("file")
    if not f or not f.filename:
        return redirect(back + "Please choose a file")
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED:
        return redirect(back + "Only PDF, JPG or PNG files are allowed")
    data = f.read(MAX_MB * 1024 * 1024 + 1)
    if len(data) > MAX_MB * 1024 * 1024:
        return redirect(back + "File is too big (max 5 MB)")
    os.makedirs(certificates.UP, exist_ok=True)
    fname = uuid.uuid4().hex + "." + ext
    with open(os.path.join(certificates.UP, fname), "wb") as out:
        out.write(data)
    cc = certificates.ddb()
    with cc:
        cc.execute("INSERT INTO docs(student,kind,title,category,day,note,fname,orig) VALUES(?,?,?,?,?,?,?,?)",
                   (who, "cert", f"{row[0]} - Participation", "Other", row[1], "", fname, os.path.basename(f.filename)[:120]))
    cc.close()
    return redirect(back + "Certificate added to your Certificates page")


# ---------------- adds the "Events" button to the other pages' left menu ----------------
NAV_JS = """<script>
window.addEventListener('load', function(){
  var nav = document.querySelector('nav');
  if (!nav || nav.querySelector('a[href="/events"]')) return;
  var all = nav.querySelectorAll('a'), last = all[all.length - 1];
  var a = last ? last.cloneNode(false) : document.createElement('a');
  a.removeAttribute('id'); a.classList.remove('on'); a.classList.remove('active');
  a.href = '/events';
  a.innerHTML = '<div style="font-size:22px">&#127881;</div>Events';
  nav.appendChild(a);
});
</script>"""
NAV_PAGES = ("/student-home", "/student-dashboard", "/attendance", "/marks", "/certificates", "/leave")


def setup(app):
    app.add_url_rule("/events", "events_page", events_page)
    app.add_url_rule("/events/register/<int:eid>", "event_register", event_register, methods=["GET", "POST"])
    app.add_url_rule("/events/unregister/<int:eid>", "event_unregister", event_unregister, methods=["POST"])
    app.add_url_rule("/events/club/join/<int:cid>", "club_join", club_join, methods=["POST"])
    app.add_url_rule("/events/club/leave/<int:cid>", "club_leave", club_leave, methods=["POST"])
    app.add_url_rule("/events/cert/<int:eid>", "event_cert", event_cert, methods=["POST"])

    import clubs_staff            # staff part (second file)
    clubs_staff.setup(app)

    @app.after_request
    def add_events_link(response):
        if request.path in NAV_PAGES and response.status_code == 200 and response.mimetype == "text/html":
            page = response.get_data(as_text=True)
            page = page.replace("</body>", NAV_JS + "</body>") if "</body>" in page else page + NAV_JS
            response.set_data(page)
        return response