import html
import os
from flask import request, session, redirect, abort, send_from_directory

import certificates   # your certificates.py
import leaves         # your leaves.py
from staff_records import page, my_student

BTN = 'style="padding:7px 14px;border:0;border-radius:6px;color:#fff;cursor:pointer;background:%s"'


def check(user_id):
    """Returns (name, None) for a mentee of this staff, else (None, response)."""
    if session.get("role") != "staff":
        return None, redirect("/staff-login")
    name = my_student(user_id)
    if name is None:
        abort(404)
    return name, None


# ---------------------------------------------------- certificates & achievements
def staff_certificates(user_id):
    name, bad = check(user_id)
    if bad:
        return bad
    who = str(user_id)
    f = request.form
    if request.method == "POST":
        kind = "ach" if f.get("kind") == "ach" else "cert"
        cats = certificates.ACH_CATS if kind == "ach" else certificates.CERT_CATS
        cat = f.get("category", "Other")
        cat = cat if cat in cats else "Other"
        title = f.get("title", "").strip()[:120]
        if title:
            con = certificates.ddb()
            with con:
                con.execute("INSERT INTO docs(student,kind,title,category,day,note,fname,orig) "
                            "VALUES(?,?,?,?,?,?,?,?)",
                            (who, kind, title, cat, f.get("day", "")[:10], f.get("note", "")[:200], "", ""))
            con.close()
        return redirect("/staff-certificates/%d?saved=1" % user_id)

    con = certificates.ddb()
    rows = con.execute("SELECT id,kind,title,category,day,note,fname FROM docs "
                       "WHERE student=? ORDER BY id DESC", (who,)).fetchall()
    con.close()
    tr = ""
    for did, kind, title, cat, day, note, fname in rows:
        view = ('<a href="/staff-certificates/file/%d" target="_blank">View</a>' % did) if fname else "-"
        tr += ('<tr><td>%s<br><small>%s</small></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>'
               '<form method="post" action="/staff-certificates/%d/delete/%d" style="margin:0" '
               'onsubmit="return confirm(\'Delete this?\')"><button %s>Delete</button></form></td></tr>'
               % (html.escape(title), html.escape(note or ""),
                  "Achievement" if kind == "ach" else "Certificate",
                  html.escape(cat), html.escape(day or "-"), view, user_id, did, BTN % "#c62828"))
    table = ('<table><tr><th>Title</th><th>Type</th><th>Category</th><th>Date</th><th>File</th><th></th></tr>%s</table>' % tr
             if rows else "<p>Nothing added yet.</p>")
    cat_opts = "".join("<option>%s</option>" % c for c in certificates.CERT_CATS + certificates.ACH_CATS)
    msg = '<div class="ok">Saved.</div>' if request.args.get("saved") else ""
    body = (
        '%s'
        '<div class="card" style="overflow-x:auto"><h3 style="margin-top:0">%s</h3>%s</div>'
        '<form method="post" class="card"><b>Add certificate / achievement</b>'
        '<p><select name="kind"><option value="cert">Certificate</option><option value="ach">Achievement</option></select> '
        '<select name="category">%s</select> <input type="date" name="day"></p>'
        '<p><input name="title" placeholder="Title" maxlength="120" required style="width:100%%"></p>'
        '<p><input name="note" placeholder="Description (optional)" maxlength="200" style="width:100%%"></p>'
        '<button class="btn">Add</button></form>'
        % (msg, html.escape(name), table, cat_opts))
    return page("Certificates", body, back="/edit-student/%d" % user_id)


def staff_cert_file(doc_id):
    if session.get("role") != "staff":
        abort(404)
    con = certificates.ddb()
    row = con.execute("SELECT student,fname FROM docs WHERE id=?", (doc_id,)).fetchone()
    con.close()
    if not row or not row[1] or not row[0].isdigit() or my_student(int(row[0])) is None:
        abort(404)
    return send_from_directory(certificates.UP, row[1])


def staff_cert_delete(user_id, doc_id):
    name, bad = check(user_id)
    if bad:
        return bad
    con = certificates.ddb()
    row = con.execute("SELECT fname FROM docs WHERE id=? AND student=?", (doc_id, str(user_id))).fetchone()
    if row:
        with con:
            con.execute("DELETE FROM docs WHERE id=?", (doc_id,))
        if row[0]:
            try:
                os.remove(os.path.join(certificates.UP, row[0]))
            except OSError:
                pass
    con.close()
    return redirect("/staff-certificates/%d?saved=1" % user_id)


# ------------------------------------------------------------------ leave / OD
def staff_leave(user_id):
    name, bad = check(user_id)
    if bad:
        return bad
    con = leaves.db()
    rows = con.execute("SELECT id,kind,from_day,to_day,days,reason,place,status,remark,fname "
                       "FROM leaves WHERE student=? ORDER BY id DESC", (str(user_id),)).fetchall()
    con.close()
    tr = ""
    for lid, kind, fd, td, days, reason, place, st, remark, fname in rows:
        view = ('<a href="/leave/file/%d" target="_blank">View</a>' % lid) if fname else "-"
        if st == "Pending":
            act = ('<form method="post" action="/staff-leave/%d/decide/%d">'
                   '<input name="remark" placeholder="Remarks (optional)" maxlength="150"> '
                   '<button %s name="action" value="Approved">Approve</button> '
                   '<button %s name="action" value="Rejected">Reject</button></form>'
                   % (user_id, lid, BTN % "#2e7d32", BTN % "#c62828"))
        else:
            act = html.escape(remark or "")
        tr += ('<tr><td>%s<br><small>%s</small></td><td>%s to %s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
               % (html.escape(leaves.KINDS.get(kind, kind)), html.escape(place or ""),
                  leaves.nice(fd), leaves.nice(td), days, html.escape(reason), view, html.escape(st), act))
    table = ('<table><tr><th>Type</th><th>Dates</th><th>Days</th><th>Reason</th><th>Letter</th><th>Status</th><th>Action</th></tr>%s</table>' % tr
             if rows else "<p>No leave requests.</p>")
    msg = '<div class="ok">Saved.</div>' if request.args.get("saved") else ""
    body = ('%s'
            '<div class="card" style="overflow-x:auto"><h3 style="margin-top:0">%s</h3>%s</div>'
            % (msg, html.escape(name), table))
    return page("Leave / OD", body, back="/edit-student/%d" % user_id)


def staff_leave_decide(user_id, lid):
    name, bad = check(user_id)
    if bad:
        return bad
    action = request.form.get("action")
    if action not in ("Approved", "Rejected"):
        abort(400)
    con = leaves.db()
    with con:
        con.execute("UPDATE leaves SET status=?, remark=? WHERE id=? AND student=? AND status='Pending'",
                    (action, request.form.get("remark", "").strip()[:150], lid, str(user_id)))
    con.close()
    return redirect("/staff-leave/%d?saved=1" % user_id)


def setup(app):
    app.add_url_rule("/staff-certificates/<int:user_id>", "staff_certificates",
                     staff_certificates, methods=["GET", "POST"])
    app.add_url_rule("/staff-certificates/file/<int:doc_id>", "staff_cert_file", staff_cert_file)
    app.add_url_rule("/staff-certificates/<int:user_id>/delete/<int:doc_id>", "staff_cert_delete",
                     staff_cert_delete, methods=["POST"])
    app.add_url_rule("/staff-leave/<int:user_id>", "staff_leave", staff_leave)
    app.add_url_rule("/staff-leave/<int:user_id>/decide/<int:lid>", "staff_leave_decide",
                     staff_leave_decide, methods=["POST"])