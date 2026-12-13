"""ID Proofs & Documents page: Aadhaar, PAN, Passport etc. (independent file)"""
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
           + link("/documents", "&#128193;", "Documents", "docs")
           + link("/certificates", "&#127942;", "Certificates", "cert"))
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{CSS}</style><header>EduTrack - {title}</header>'
            f'<nav>{nav}</nav><main>{body}</main>')

def pill(href, text, on):
    return f'<a class="pill{" on" if on else ""}" href="{href}">{text}</a>'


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

def ddb():
    con = db()
    con.execute("CREATE TABLE IF NOT EXISTS idocs(student TEXT, dtype TEXT, number TEXT, expiry TEXT, fname TEXT, PRIMARY KEY(student, dtype))")
    return con

def mask(n):
    return "\u2022" * (len(n) - 4) + n[-4:] if len(n) > 4 else n

def documents_page():
    who = student()
    if not who:
        return 'Please <a href="/student-login">login</a> first'
    con = ddb()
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
    return layout("ID Proofs & Documents", "docs", f'{head}{banner}<div class="dgrid">{cards}</div>')

def documents_save(dtype):
    who = student()
    if not who:
        return redirect("/student-login")
    d = DOC_MAP.get(dtype)
    if not d:
        abort(404)
    back = "/documents?msg="
    con = ddb()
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
    con = ddb()
    row = con.execute("SELECT fname FROM idocs WHERE student=? AND dtype=?", (who, dtype)).fetchone()
    con.close()
    if not who or not row or not row[0]:
        abort(404)
    return send_from_directory(UPD, row[0])

def documents_remove(dtype):
    who = student()
    if not who:
        return redirect("/student-login")
    con = ddb()
    row = con.execute("SELECT fname FROM idocs WHERE student=? AND dtype=?", (who, dtype)).fetchone()
    with con:
        con.execute("DELETE FROM idocs WHERE student=? AND dtype=?", (who, dtype))
    con.close()
    if row and row[0]:
        try:
            os.remove(os.path.join(UPD, row[0]))
        except OSError:
            pass
    return redirect("/documents?msg=Removed")

def setup(app):
    app.add_url_rule("/documents", "documents_page", documents_page)
    app.add_url_rule("/documents/save/<dtype>", "documents_save", documents_save, methods=["POST"])
    app.add_url_rule("/documents/file/<dtype>", "documents_file", documents_file)
    app.add_url_rule("/documents/remove/<dtype>", "documents_remove", documents_remove, methods=["POST"])