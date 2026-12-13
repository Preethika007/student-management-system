"""EduTrack: staff entry form + student home page (Flask blueprint, SQLite)."""
import os, secrets, sqlite3
from datetime import date
from flask import (Blueprint, abort, current_app, redirect, render_template,
                   request, send_from_directory, session, url_for)

bp = Blueprint("edutrack_home", __name__)

# ---- CHANGE THESE TWO to match what your login code stores in session ----
def is_staff():
    return session.get("role") == "staff"

def student_id():
    if session.get("role") != "student" or not session.get("email"):
        return None
    con = db()
    row = con.execute("SELECT college_id FROM details WHERE lower(email)=?",
                      (session["email"].lower(),)).fetchone()
    con.close()
    return row["college_id"] if row else "Not added yet"
# --------------------------------------------------------------------------

SECTIONS = [
    ("Student Profile", [("name", "Student Name"), ("college_id", "College ID"),
        ("email", "College Email"), ("batch", "Academic Batch"), ("department", "Department"),
        ("prev_mentor", "Previous Mentor"), ("curr_mentor", "Current Mentor")]),
    ("Personal Details", [("dob", "Date of Birth"), ("gender", "Gender"),
        ("community", "Community"), ("religion", "Religion"), ("caste", "Caste"),
        ("languages", "Languages Known"), ("aadhaar", "Aadhaar Number"),
        ("pan", "PAN Number"), ("passport", "Passport Number")]),
    ("Parent Details", [(f"{p.lower()}_{k}", f"{p} {label}") for p in ("Father", "Mother")
        for k, label in (("name", "Name"), ("job", "Occupation"),
                         ("phone", "Phone Number"), ("address", "Address"))]),
    ("Academic Details", [("reg_no", "University Register Number"),
        ("admission_year", "Year of Admission"), ("admission_mode", "Mode of Admission"),
        ("sslc_year", "SSLC Year of Passing"), ("sslc_percent", "SSLC Percentage"),
        ("hsc_year", "HSC Year of Passing"), ("hsc_percent", "HSC Percentage")]),
    ("Bus Route", [("bus_address", "Address")]),
]
FIELDS = [k for _, items in SECTIONS for k, _ in items]
CHOICES = {"gender": ["Female", "Male", "Other"], "admission_mode": ["TNEA", "Management"]}
MASKED = {"aadhaar", "pan", "passport"}

def db():
    os.makedirs(current_app.instance_path, exist_ok=True)
    con = sqlite3.connect(os.path.join(current_app.instance_path, "student_details.db"))
    con.row_factory = sqlite3.Row
    cols = ", ".join(f"{f} TEXT" for f in FIELDS if f != "college_id")
    con.execute(f"CREATE TABLE IF NOT EXISTS details (college_id TEXT PRIMARY KEY, {cols}, photo TEXT)")
    return con

def fetch(cid):
    con = db()
    row = con.execute("SELECT * FROM details WHERE college_id=?", (cid,)).fetchone()
    con.close()
    return dict(row) if row else None

def age(dob):
    try:
        d = date.fromisoformat(dob)
    except (TypeError, ValueError):
        return ""
    t = date.today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))

def csrf():
    return session.setdefault("csrf", secrets.token_hex(16))

@bp.route("/staff/students")
def staff_list():
    if not is_staff():
        abort(403)
    con = db()
    rows = con.execute("SELECT college_id, name FROM details ORDER BY college_id").fetchall()
    con.close()
    return render_template("staff_list.html", students=rows)

@bp.route("/staff/student", methods=["GET", "POST"])
def staff_form():
    if not is_staff():
        abort(403)
    cid = request.args.get("id", "").strip()
    data = (fetch(cid) if cid else None) or {}
    error = None
    if request.method == "POST":
        if request.form.get("csrf") != session.get("csrf"):
            abort(400)
        old_photo = data.get("photo")
        data = {f: request.form.get(f, "").strip() for f in FIELDS}
        data["photo"] = old_photo
        if cid:
            data["college_id"] = cid          # ID cannot be changed while editing
        if not data["college_id"] or not data["name"]:
            error = "Student Name and College ID are required."
        elif not cid and fetch(data["college_id"]):
            error = "This College ID already exists. Open it from the student list."
        file = request.files.get("photo")
        if not error and file and file.filename:
            ext = os.path.splitext(file.filename)[1].lower()
            if ext not in (".jpg", ".jpeg", ".png"):
                error = "Photo must be a JPG or PNG file."
            else:
                folder = os.path.join(current_app.instance_path, "photos")
                os.makedirs(folder, exist_ok=True)
                data["photo"] = secrets.token_hex(12) + ext
                file.save(os.path.join(folder, data["photo"]))
        if not error:
            cols = FIELDS + ["photo"]
            con = db()
            con.execute(f"INSERT OR REPLACE INTO details ({', '.join(cols)}) "
                        f"VALUES ({', '.join('?' * len(cols))})", [data[c] for c in cols])
            con.commit()
            con.close()
            return redirect(url_for(".staff_form", id=data["college_id"], saved=1))
    return render_template("staff_form.html", sections=SECTIONS, choices=CHOICES, data=data,
                           editing=bool(cid and fetch(cid)), error=error, csrf=csrf(),
                           saved=request.args.get("saved"))

@bp.route("/student-home")
def student_home():
    cid = student_id()
    if not cid:
        abort(403)
    data = fetch(cid) or {"college_id": cid}
    shown = dict(data)
    for f in MASKED:
        v = shown.get(f) or ""
        if v:
            shown[f] = "X" * max(len(v) - 4, 0) + v[-4:]
    return render_template("student_home.html", d=shown, age=age(data.get("dob")), sections=SECTIONS)

@bp.route("/student-photo/<cid>")
def photo(cid):
    if not (is_staff() or student_id() == cid):
        abort(403)
    row = fetch(cid)
    if not row or not row.get("photo"):
        abort(404)
    return send_from_directory(os.path.join(current_app.instance_path, "photos"), row["photo"])