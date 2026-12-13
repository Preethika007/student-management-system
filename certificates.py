"""Certificates & Achievements page (independent file)"""
import os
import re
import uuid
import sqlite3
import html as _html
from flask import request, session, redirect, send_from_directory, abort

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

def esc(x):
    return _html.escape(str(x))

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

UP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads_certs")
ALLOWED = {"pdf", "jpg", "jpeg", "png"}
MAX_MB = 5
CERT_CATS = ["Course", "Internship", "Workshop", "Academic", "Other"]
ACH_CATS = ["Technical", "Sports", "Cultural", "Academic", "Other"]

def ddb():
    con = db()
    con.execute("CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT, kind TEXT, title TEXT, category TEXT, day TEXT, note TEXT, fname TEXT, orig TEXT)")
    return con

def certificates_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    if request.args.get("view") == "docs":
        return documents_page()
    kind = "ach" if request.args.get("view") == "ach" else "cert"
    msg = request.args.get("msg", "")
    tabs = tabs_html(kind)
    cats = ACH_CATS if kind == "ach" else CERT_CATS
    opts = "".join(f"<option>{c}</option>" for c in cats)
    if kind == "ach":
        heading, cat_label, file_label, req = "Add Achievement", "Type", "Certificate (optional, PDF/JPG/PNG, max 5 MB)", ""
        note_field = '<div><label>Description</label><input name="note" maxlength="200"></div>'
    else:
        heading, cat_label, file_label, req = "Upload Certificate", "Category", "Certificate file (PDF/JPG/PNG, max 5 MB)", " required"
        note_field = ""
    form = (f'<b>{heading}</b><form class="frm" method="post" action="/certificates/upload" enctype="multipart/form-data" style="margin-top:10px">'
            f'<input type="hidden" name="kind" value="{kind}">'
            f'<div><label>Title</label><input name="title" maxlength="120" required></div>'
            f'<div><label>{cat_label}</label><select name="category">{opts}</select></div>'
            f'<div><label>Date</label><input type="date" name="day"></div>'
            f'{note_field}'
            f'<div><label>{file_label}</label><input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png"{req}></div>'
            f'<div><button class="btn">Save</button></div></form>')
    con = ddb()
    rows = con.execute("SELECT id,title,category,day,note,fname FROM docs WHERE student=? AND kind=? ORDER BY id DESC", (who, kind)).fetchall()
    con.close()
    tr = ""
    for did, title, cat, day, note, fname in rows:
        sub = f'<small class="note">{esc(note)}</small>' if note else ""
        view = f'<a href="/certificates/file/{did}" target="_blank">View</a>' if fname else "-"
        dele = (f'<form method="post" action="/certificates/delete/{did}" style="margin:0" '
                f'onsubmit="return confirm(\'Delete this?\')"><button class="btn red">Delete</button></form>')
        tr += f'<tr><td>{esc(title)}{sub}</td><td>{esc(cat)}</td><td>{esc(day or "-")}</td><td>{view}</td><td>{dele}</td></tr>'
    table = (f'<table><tr><th>Title</th><th>{cat_label}</th><th>Date</th><th>File</th><th></th></tr>{tr}</table>'
             if rows else "<p>Nothing added yet.</p>")
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    return layout("Certificates & Achievements", "cert",
                  f'<div class="card"><div class="pills">{tabs}</div></div>{banner}'
                  f'<div class="card">{form}</div><div class="card">{table}</div>')

def certificates_upload():
    who = student()
    if not who:
        return redirect("/student-login")
    kind = "ach" if request.form.get("kind") == "ach" else "cert"
    back = f"/certificates?view={kind}"
    title = request.form.get("title", "").strip()[:120]
    if not title:
        return redirect(back + "&msg=Please enter a title")
    f = request.files.get("file")
    fname = orig = ""
    if f and f.filename:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED:
            return redirect(back + "&msg=Only PDF, JPG or PNG files are allowed")
        data = f.read(MAX_MB * 1024 * 1024 + 1)
        if len(data) > MAX_MB * 1024 * 1024:
            return redirect(back + "&msg=File is too big (max 5 MB)")
        os.makedirs(UP, exist_ok=True)
        fname = uuid.uuid4().hex + "." + ext
        with open(os.path.join(UP, fname), "wb") as out:
            out.write(data)
        orig = os.path.basename(f.filename)[:120]
    elif kind == "cert":
        return redirect(back + "&msg=Please choose a certificate file")
    cats = ACH_CATS if kind == "ach" else CERT_CATS
    cat = request.form.get("category", "Other")
    cat = cat if cat in cats else "Other"
    con = ddb()
    with con:
        con.execute("INSERT INTO docs(student,kind,title,category,day,note,fname,orig) VALUES(?,?,?,?,?,?,?,?)",
                    (who, kind, title, cat, request.form.get("day", "")[:10], request.form.get("note", "")[:200], fname, orig))
    con.close()
    return redirect(back + "&msg=Saved")

def certificates_file(doc_id):
    who = student()
    con = ddb()
    row = con.execute("SELECT fname FROM docs WHERE id=? AND student=?", (doc_id, who)).fetchone()
    con.close()
    if not who or not row or not row[0]:
        abort(404)
    return send_from_directory(UP, row[0])

def certificates_delete(doc_id):
    who = student()
    if not who:
        return redirect("/student-login")
    con = ddb()
    row = con.execute("SELECT kind,fname FROM docs WHERE id=? AND student=?", (doc_id, who)).fetchone()
    if row:
        with con:
            con.execute("DELETE FROM docs WHERE id=?", (doc_id,))
        if row[1]:
            try:
                os.remove(os.path.join(UP, row[1]))
            except OSError:
                pass
    con.close()
    kind = row[0] if row else "cert"
    return redirect(f"/certificates?view={kind}&msg=Deleted")

def tabs_html(active):
    return (pill("/certificates?view=docs", "ID Proofs &amp; Documents", active == "docs")
            + pill("/certificates?view=cert", "Certificates", active == "cert")
            + pill("/certificates?view=ach", "Achievements", active == "ach"))
# ---------------- ID PROOFS & DOCUMENTS (third button) ----------------
CSS += """
.dgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px}
.dcard{background:#fff;border-radius:12px;padding:14px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
.dcard h4{margin:0 0 8px;display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:15px}
.dcard label{display:block;font-size:12px;color:#454b63;margin:8px 0 4px}
.dcard input{width:100%;height:38px;border:1px solid #b8bfd0;border-radius:8px;padding:0 10px;font-size:14px;background:#fff}
.dcard input[type=file]{height:auto;padding:7px 10px}
.bdg{font-size:11px;padding:2px 10px;border-radius:12px;background:#e5e7eb;color:#555;white-space:nowrap}
.bdg.yes{background:#c9efe2;color:#0b5a45}
.bdg.part{background:#fde9b8;color:#7a4b00}
.acts{display:flex;gap:8px;align-items:center;margin-top:12px;flex-wrap:wrap}
.btn.sm{height:34px;padding:0 16px}
.prog{height:10px;background:#e5e7eb;border-radius:6px;overflow:hidden;margin-top:8px}
.prog div{height:100%;background:#6d46a8}
"""

UPD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads_docs")
ALLOWED = {"pdf", "jpg", "jpeg", "png"}
MAX_MB = 5

def D(key, label, num=None, rx=None, exp=False, mask=False, hint=""):
    return {"key": key, "label": label, "num": num, "rx": rx, "exp": exp, "mask": mask, "hint": hint}

# every document a student may need to keep in the system
DOCS = [
    D("aadhaar", "Aadhaar Card", "Aadhaar number", r"\d{12}", False, True, "12 digits"),
    D("pan", "PAN Card", "PAN number", r"[A-Z]{5}\d{4}[A-Z]", False, True, "Example: ABCDE1234F"),
    D("passport", "Passport", "Passport number", r"[A-Z]\d{7}", True, True, "Example: A1234567"),
    D("voter", "Voter ID (EPIC)", "Voter ID number", r"[A-Z]{3}\d{7}", False, True, "Example: ABC1234567"),
    D("dl", "Driving Licence", "Licence number", r"[A-Z0-9\-]{6,20}", True, True, "6 to 20 letters/digits"),
    D("ration", "Ration Card", "Ration card number"),
    D("bank", "Bank Passbook", "Account number", r"\d{9,18}", False, True, "9 to 18 digits"),
    D("photo", "Passport-size Photo"),
    D("sslc", "SSLC Marksheet", "Register number"),
    D("hsc", "HSC Marksheet", "Register number"),
    D("tc", "Transfer Certificate (TC)"),
    D("community", "Community Certificate", "Certificate number"),
    D("income", "Income Certificate", "Certificate number"),
    D("nativity", "Nativity Certificate"),
    D("firstgrad", "First Graduate Certificate"),
    D("collegeid", "College ID Card", "College ID number"),
    D("buspass", "Bus Pass"),
]
DOC_MAP = {d["key"]: d for d in DOCS}

def idb():
    con = db()
    con.execute("CREATE TABLE IF NOT EXISTS idocs(student TEXT, dtype TEXT, number TEXT, expiry TEXT, fname TEXT, PRIMARY KEY(student, dtype))")
    return con

def mask(n):
    return "\u2022" * (len(n) - 4) + n[-4:] if len(n) > 4 else n

def documents_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    con = idb()
    rows = {r[0]: r for r in con.execute("SELECT dtype,number,expiry,fname FROM idocs WHERE student=?", (who,))}
    con.close()
    added = sum(1 for r in rows.values() if r[1] or r[3])
    pct = round(added * 100 / len(DOCS))
    cards = ""
    for d in DOCS:
        r = rows.get(d["key"])
        number, expiry, fname = (r[1], r[2], r[3]) if r else ("", "", "")
        if fname:
            badge = '<span class="bdg yes">File uploaded</span>'
        elif number:
            badge = '<span class="bdg part">Number saved</span>'
        else:
            badge = '<span class="bdg">Not added</span>'
        fields = ""
        if d["num"]:
            val = esc(number) if (number and not d["mask"]) else ""
            if number and d["mask"]:
                ph = f"Saved: {mask(number)} (leave blank to keep)"
            else:
                ph = d["hint"] or d["num"]
            fields += (f'<label>{d["num"]}</label><input name="number" maxlength="30" value="{val}" '
                       f'placeholder="{esc(ph)}" autocomplete="off">')
        if d["exp"]:
            fields += f'<label>Expiry date</label><input type="date" name="expiry" value="{esc(expiry or "")}">'
        flabel = "Replace file" if fname else "Upload file"
        fields += (f'<label>{flabel} (PDF/JPG/PNG, max 5 MB)</label>'
                   f'<input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png">')
        view = f'<a href="/documents/file/{d["key"]}" target="_blank">View</a>' if fname else ""
        remove = ""
        if r:
            remove = (f'<form method="post" action="/documents/remove/{d["key"]}" style="margin:0" '
                      f'onsubmit="return confirm(\'Remove this document?\')"><button class="btn red">Remove</button></form>')
        cards += (f'<div class="dcard"><form method="post" action="/documents/save/{d["key"]}" enctype="multipart/form-data">'
                  f'<h4>{d["label"]} {badge}</h4>{fields}'
                  f'<div class="acts"><button class="btn sm">Save</button>{view}</div></form>'
                  f'<div class="acts">{remove}</div></div>')
    msg = request.args.get("msg", "")
    banner = f'<div class="msg">{esc(msg)}</div>' if msg else ""
    head = (f'<div class="card"><b>{added} of {len(DOCS)} documents added</b>'
            f'<div class="prog"><div style="width:{pct}%"></div></div>'
            f'<small class="note">Aadhaar, PAN and other numbers are shown hidden (only last 4 digits).</small></div>')
    return layout("Certificates & Achievements", "cert",
                  f'<div class="card"><div class="pills">{tabs_html("docs")}</div></div>{head}{banner}<div class="dgrid">{cards}</div>')

def documents_save(dtype):
    who = student()
    if not who:
        return redirect("/student-login")
    d = DOC_MAP.get(dtype)
    if not d:
        abort(404)
    back = "/certificates?view=docs&msg="
    con = idb()
    old = con.execute("SELECT number,expiry,fname FROM idocs WHERE student=? AND dtype=?", (who, dtype)).fetchone()
    number, expiry, fname = old if old else ("", "", "")
    raw = request.form.get("number", "").strip()
    if d["num"] and raw:
        if d["rx"]:
            n = re.sub(r"\s+", "", raw).upper()
            if not re.fullmatch(d["rx"], n):
                con.close()
                return redirect(back + f"Invalid {d['num']}. {d['hint']}")
        else:
            n = raw[:30]
        number = n
    if d["exp"]:
        expiry = request.form.get("expiry", "")[:10]
    new_file = ""
    f = request.files.get("file")
    if f and f.filename:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED:
            con.close()
            return redirect(back + "Only PDF, JPG or PNG files are allowed")
        data = f.read(MAX_MB * 1024 * 1024 + 1)
        if len(data) > MAX_MB * 1024 * 1024:
            con.close()
            return redirect(back + "File is too big (max 5 MB)")
        os.makedirs(UPD, exist_ok=True)
        new_file = uuid.uuid4().hex + "." + ext
        with open(os.path.join(UPD, new_file), "wb") as out:
            out.write(data)
    if not (number or fname or new_file):
        con.close()
        return redirect(back + "Please enter the details or choose a file")
    with con:
        con.execute("INSERT OR REPLACE INTO idocs VALUES(?,?,?,?,?)", (who, dtype, number, expiry, new_file or fname))
    con.close()
    if new_file and fname:
        try:
            os.remove(os.path.join(UPD, fname))
        except OSError:
            pass
    return redirect(back + f"{d['label']} saved")

def documents_file(dtype):
    who = student()
    con = idb()
    row = con.execute("SELECT fname FROM idocs WHERE student=? AND dtype=?", (who, dtype)).fetchone()
    con.close()
    if not who or not row or not row[0]:
        abort(404)
    return send_from_directory(UPD, row[0])

def documents_remove(dtype):
    who = student()
    if not who:
        return redirect("/student-login")
    con = idb()
    row = con.execute("SELECT fname FROM idocs WHERE student=? AND dtype=?", (who, dtype)).fetchone()
    with con:
        con.execute("DELETE FROM idocs WHERE student=? AND dtype=?", (who, dtype))
    con.close()
    if row and row[0]:
        try:
            os.remove(os.path.join(UPD, row[0]))
        except OSError:
            pass
    return redirect("/certificates?view=docs&msg=Removed")

def documents_redirect():
    # old /documents link now opens the Documents tab inside the Certificates page
    return redirect("/certificates?view=docs")

def setup(app):
    app.add_url_rule("/certificates", "certificates_page", certificates_page)
    app.add_url_rule("/certificates/upload", "certificates_upload", certificates_upload, methods=["POST"])
    app.add_url_rule("/certificates/file/<int:doc_id>", "certificates_file", certificates_file)
    app.add_url_rule("/certificates/delete/<int:doc_id>", "certificates_delete", certificates_delete, methods=["POST"])
    app.add_url_rule("/documents", "documents_redirect", documents_redirect)
    app.add_url_rule("/documents/save/<dtype>", "documents_save", documents_save, methods=["POST"])
    app.add_url_rule("/documents/file/<dtype>", "documents_file", documents_file)
    app.add_url_rule("/documents/remove/<dtype>", "documents_remove", documents_remove, methods=["POST"])