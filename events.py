"""Events & Clubs page (independent file)

Student page : /events        (tabs: Events | Clubs | My Activity)
Staff page   : /staff-events  (add events and clubs, see who registered)
Connect it   : import events  +  events.setup(app)
Needs        : leaves.py and certificates.py in the same folder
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
        act = post_btn(f"/events/register/{eid}", "Register")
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


def event_register(eid):
    who = student()
    if not who:
        return redirect("/student-login")
    con = db()
    ev = con.execute("SELECT day,deadline FROM events WHERE id=?", (eid,)).fetchone()
    today = date.today().isoformat()
    if not ev:
        m = "Event not found"
    elif ev[0] < today or (ev[1] or ev[0]) < today:
        m = "Registration is closed for this event"
    else:
        with con:
            con.execute("INSERT OR IGNORE INTO event_reg VALUES(?,?,?)", (eid, who, today))
        m = "Registered successfully"
    con.close()
    return redirect("/events?tab=events&msg=" + m)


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


# ---------------- STAFF PAGE ----------------
def staff_events():
    if not is_staff():
        return 'Please <a href="/staff-login">login as staff</a> first'
    msg = request.args.get("msg", "")
    con = db()
    clubs = con.execute("SELECT id,name,coordinator FROM clubs ORDER BY name").fetchall()
    club_opts = '<option value="">No club</option>' + "".join(f'<option value="{c[0]}">{esc(c[1])}</option>' for c in clubs)

    club_form = ('<b>Add Club</b><form class="frm" method="post" action="/staff-events/add-club" style="margin-top:10px">'
                 '<div><label>Club name</label><input name="name" maxlength="80" required></div>'
                 '<div><label>Coordinator</label><input name="coordinator" maxlength="80"></div>'
                 '<div style="grid-column:1/-1"><label>Description</label><textarea name="descr" maxlength="250"></textarea></div>'
                 '<div><button class="btn">Add club</button></div></form>')
    event_form = (f'<b>Add Event</b><form class="frm" method="post" action="/staff-events/add-event" style="margin-top:10px">'
                  f'<div><label>Title</label><input name="title" maxlength="100" required></div>'
                  f'<div><label>Club</label><select name="club_id">{club_opts}</select></div>'
                  f'<div><label>Event date</label><input type="date" name="day" required></div>'
                  f'<div><label>Time</label><input type="time" name="time"></div>'
                  f'<div><label>Venue</label><input name="venue" maxlength="100"></div>'
                  f'<div><label>Last date to register</label><input type="date" name="deadline"></div>'
                  f'<div style="grid-column:1/-1"><label>Description</label><textarea name="descr" maxlength="300"></textarea></div>'
                  f'<div><button class="btn">Add event</button></div></form>')

    tr = ""
    for eid, title, club, day, tm, venue in con.execute(
            "SELECT e.id,e.title,c.name,e.day,e.time,e.venue FROM events e LEFT JOIN clubs c ON c.id=e.club_id "
            "ORDER BY e.day DESC").fetchall():
        regs = [r[0] for r in con.execute("SELECT student FROM event_reg WHERE event_id=? ORDER BY created", (eid,))]
        lst = "".join(f"<div>{esc(s)}</div>" for s in regs) or "<div>No one yet</div>"
        tr += (f'<tr><td>{esc(title)}<small class="note">{esc(club or "")}</small></td><td>{nice(day)} {esc(tm or "")}</td>'
               f'<td>{esc(venue or "-")}</td><td><details><summary>{len(regs)} registered</summary>{lst}</details></td>'
               f'<td>{post_btn(f"/staff-events/delete-event/{eid}", "Delete", "btn red", "Delete this event?")}</td></tr>')
    ev_table = (f'<table><tr><th>Event</th><th>Date</th><th>Venue</th><th>Registrations</th><th></th></tr>{tr}</table>'
                if tr else "<p>No events yet.</p>")

    tr = ""
    for cid, name, coord in clubs:
        mem = [r[0] for r in con.execute("SELECT student FROM club_members WHERE club_id=? ORDER BY created", (cid,))]
        lst = "".join(f"<div>{esc(s)}</div>" for s in mem) or "<div>No members yet</div>"
        tr += (f'<tr><td>{esc(name)}</td><td>{esc(coord or "-")}</td>'
               f'<td><details><summary>{len(mem)} members</summary>{lst}</details></td>'
               f'<td>{post_btn(f"/staff-events/delete-club/{cid}", "Delete", "btn red", "Delete this club?")}</td></tr>')
    cl_table = (f'<table><tr><th>Club</th><th>Coordinator</th><th>Members</th><th></th></tr>{tr}</table>'
                if tr else "<p>No clubs yet.</p>")
    con.close()
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    html = (f'{banner}<div class="card">{event_form}</div><div class="card"><b>All events</b>{ev_table}</div>'
            f'<div class="card">{club_form}</div><div class="card"><b>All clubs</b>{cl_table}</div>')
    return leaves.staff_layout("Events & Clubs (Staff)", html).replace(leaves.CSS, CSS, 1)


def add_club():
    if not is_staff():
        return redirect("/staff-login")
    name = request.form.get("name", "").strip()[:80]
    if not name:
        return redirect("/staff-events?msg=Please enter the club name")
    con = db()
    with con:
        con.execute("INSERT INTO clubs(name,descr,coordinator) VALUES(?,?,?)",
                    (name, request.form.get("descr", "").strip()[:250], request.form.get("coordinator", "").strip()[:80]))
    con.close()
    return redirect("/staff-events?msg=Club added")


def add_event():
    if not is_staff():
        return redirect("/staff-login")
    title = request.form.get("title", "").strip()[:100]
    try:
        day = date.fromisoformat(request.form.get("day", "")).isoformat()
    except ValueError:
        return redirect("/staff-events?msg=Please choose the event date")
    if not title:
        return redirect("/staff-events?msg=Please enter the title")
    try:
        deadline = date.fromisoformat(request.form.get("deadline", "")).isoformat()
    except ValueError:
        deadline = day
    cid = request.form.get("club_id", "")
    cid = int(cid) if cid.isdigit() else None
    con = db()
    with con:
        con.execute("INSERT INTO events(title,club_id,day,time,venue,descr,deadline) VALUES(?,?,?,?,?,?,?)",
                    (title, cid, day, request.form.get("time", "")[:5], request.form.get("venue", "").strip()[:100],
                     request.form.get("descr", "").strip()[:300], deadline))
    con.close()
    return redirect("/staff-events?msg=Event added")


def delete_event(eid):
    if not is_staff():
        return redirect("/staff-login")
    con = db()
    with con:
        con.execute("DELETE FROM event_reg WHERE event_id=?", (eid,))
        con.execute("DELETE FROM events WHERE id=?", (eid,))
    con.close()
    return redirect("/staff-events?msg=Event deleted")


def delete_club(cid):
    if not is_staff():
        return redirect("/staff-login")
    con = db()
    with con:
        con.execute("DELETE FROM club_members WHERE club_id=?", (cid,))
        con.execute("UPDATE events SET club_id=NULL WHERE club_id=?", (cid,))
        con.execute("DELETE FROM clubs WHERE id=?", (cid,))
    con.close()
    return redirect("/staff-events?msg=Club deleted")


# ---------------- adds the "Events" button to the ot