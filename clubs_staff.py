"""Events & Clubs - STAFF part (second file of clubs_events.py)

Staff page : /staff-events  (add events and clubs, see who registered, track a student)
It is connected automatically by clubs_events.py, nothing else to do.
"""
from datetime import date
from flask import request, redirect

import leaves
from leaves import is_staff, esc, nice
from clubs_events import db, CSS, post_btn


SQL_REGS = "SELECT student,name,regno,dept,year,phone,email,extra FROM event_reg WHERE event_id=? ORDER BY created"


def reg_line(r):
    sid, name, regno, dept, year, phone, email, extra = r
    if not name:
        return f"<div>{esc(sid)}</div>"
    more = f" | {esc(extra)}" if extra else ""
    return (f"<div><b>{esc(name)}</b> ({esc(regno)}) - {esc(dept)}, {esc(year)}"
            f"<br>&#128222; {esc(phone)} &nbsp; {esc(email)}{more}</div>")


def student_activity(con, who):
    # read-only view for the mentor: only this student's clubs and events
    today = date.today().isoformat()
    ev = con.execute("SELECT e.title,e.day,e.venue FROM event_reg r JOIN events e ON e.id=r.event_id "
                     "WHERE r.student=? ORDER BY e.day DESC", (who,)).fetchall()
    tr = "".join(f'<tr><td>{esc(t)}</td><td>{nice(d)}</td><td>{esc(v or "-")}</td><td>'
                 + ('<span class="bdg part">Upcoming</span>' if d >= today else '<span class="bdg yes">Completed</span>')
                 + '</td></tr>' for t, d, v in ev)
    t1 = (f'<table><tr><th>Event</th><th>Date</th><th>Venue</th><th>Status</th></tr>{tr}</table>'
          if ev else "<p>No events registered.</p>")
    cl = con.execute("SELECT c.name,c.coordinator FROM club_members m JOIN clubs c ON c.id=m.club_id "
                     "WHERE m.student=? ORDER BY c.name", (who,)).fetchall()
    tr = "".join(f'<tr><td>{esc(n)}</td><td>{esc(co or "-")}</td></tr>' for n, co in cl)
    t2 = (f'<table><tr><th>Club</th><th>Coordinator</th></tr>{tr}</table>'
          if cl else "<p>Not a member of any club.</p>")
    return (f'<h3>{esc(who)}</h3><b>Clubs</b>{t2}<div style="height:12px"></div><b>Events</b>{t1}')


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
        regs = con.execute(SQL_REGS, (eid,)).fetchall()
        lst = "".join(reg_line(r) for r in regs) or "<div>No one yet</div>"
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
    people = sorted({r[0] for r in con.execute("SELECT student FROM event_reg UNION SELECT student FROM club_members")})
    sel = request.args.get("student", "")
    opts = '<option value="">Select student</option>' + "".join(
        f'<option value="{esc(p)}"{" selected" if p == sel else ""}>{esc(p)}</option>' for p in people)
    track = ('<b>Track a student</b><form method="get" action="/staff-events" class="row" style="margin-top:10px">'
             f'<select name="student" style="height:40px;border:1px solid #b8bfd0;border-radius:8px;padding:0 10px">{opts}</select>'
             '<button class="btn">View</button></form>')
    if sel:
        track += student_activity(con, sel)
    con.close()
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    html = (f'{banner}<div class="card">{track}</div><div class="card">{event_form}</div><div class="card"><b>All events</b>{ev_table}</div>'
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


def setup(app):
    app.add_url_rule("/staff-events", "staff_events", staff_events)
    app.add_url_rule("/staff-events/add-club", "add_club", add_club, methods=["POST"])
    app.add_url_rule("/staff-events/add-event", "add_event", add_event, methods=["POST"])
    app.add_url_rule("/staff-events/delete-event/<int:eid>", "delete_event", delete_event, methods=["POST"])
    app.add_url_rule("/staff-events/delete-club/<int:cid>", "delete_club", delete_club, methods=["POST"])