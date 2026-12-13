import sqlite3
from flask import Flask, render_template, request, redirect, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "edutrack_secret_key"
from edutrack_home import bp
app.register_blueprint(bp)

# Staff must type this code on the Register page to create a staff account.
# Change it to your own secret and share it only with staff.
STAFF_CODE = "EDU-STAFF-2026"

DEFAULT_STAFF_EMAIL = "staff@edutrack.com"

STUDENT_COLUMNS = {
    "user_id": "INTEGER",
    "cgpa": "REAL",
    "pgpa": "REAL",
    "achievements": "REAL",
    "attendance": "REAL",
    "arrears": "INTEGER",
}


# ---------------------------------------------------------------- database
def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def add_missing_columns(c, table, wanted):
    existing = [row[1] for row in c.execute("PRAGMA table_info(%s)" % table)]
    for name, col_type in wanted.items():
        if name not in existing:
            c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, col_type))


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        active INTEGER DEFAULT 1,
        mentor_id INTEGER
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        department TEXT,
        year TEXT,
        phone TEXT
    )""")
    add_missing_columns(c, "users", {"active": "INTEGER DEFAULT 1", "mentor_id": "INTEGER"})
    add_missing_columns(c, "students", STUDENT_COLUMNS)

    default_users = [
        ("Admin Staff", DEFAULT_STAFF_EMAIL, "staff123", "staff"),
        ("Student One", "student@edutrack.com", "student123", "student"),
    ]
    for name, email, pwd, role in default_users:
        if c.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone() is None:
            c.execute(
                "INSERT INTO users (name, email, password, role, active) VALUES (?, ?, ?, ?, 1)",
                (name, email, generate_password_hash(pwd), role),
            )

    # Students that existed before mentors: give them to the default staff account.
    c.execute(
        """UPDATE users SET mentor_id = (SELECT id FROM users WHERE email = ?)
           WHERE role = 'student' AND mentor_id IS NULL""",
        (DEFAULT_STAFF_EMAIL,),
    )
    # Old student rows without user_id: link them to the user with the same email.
    c.execute(
        """UPDATE students SET user_id = (SELECT id FROM users WHERE users.email = students.email)
           WHERE user_id IS NULL"""
    )
    conn.commit()
    conn.close()


# ----------------------------------------------------------------- helpers
def verify_password(stored, entered):
    if stored.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(stored, entered)
    return stored == entered


def to_number(text, cast=float):
    text = (text or "").strip()
    if text == "":
        return None
    try:
        return cast(text)
    except ValueError:
        return None


def clean_email(text):
    """Emails are saved in lower case so login never fails because of capital letters."""
    return (text or "").strip().lower()


def clean_year(text):
    """Save the year the same way every time: I, II, III or IV."""
    text = (text or "").strip().upper()
    table = {"1": "I", "2": "II", "3": "III", "4": "IV",
             "I": "I", "II": "II", "III": "III", "IV": "IV"}
    return table.get(text, text)


def get_staff_list(conn):
    return conn.execute(
        "SELECT id, name FROM users WHERE role = 'staff' ORDER BY name"
    ).fetchall()


PROFILE_SQL = """
    SELECT u.id, u.name, u.email, u.active, u.mentor_id, m.name AS mentor_name,
           s.department, s.year, s.phone, s.cgpa, s.pgpa, s.achievements,
           s.attendance, s.arrears
    FROM users u
    LEFT JOIN users m ON m.id = u.mentor_id
    LEFT JOIN students s ON s.user_id = u.id
"""


def get_profile(conn, user_id):
    return conn.execute(
        PROFILE_SQL + " WHERE u.id = ? AND u.role = 'student'", (user_id,)
    ).fetchone()


def get_my_student(conn, user_id):
    """A staff member may only touch students whose mentor is that staff member."""
    return conn.execute(
        PROFILE_SQL + " WHERE u.id = ? AND u.role = 'student' AND u.mentor_id = ?",
        (user_id, session["user_id"]),
    ).fetchone()


def ensure_student_row(conn, user_id):
    row = conn.execute("SELECT id FROM students WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        user = conn.execute("SELECT name, email FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.execute(
            "INSERT INTO students (user_id, name, email) VALUES (?, ?, ?)",
            (user_id, user["name"], user["email"]),
        )


def year_number(text):
    text = (text or "").strip().upper()
    table = {"I": 1, "1": 1, "II": 2, "2": 2, "III": 3, "3": 3, "IV": 4, "4": 4}
    return table.get(text, 0)


def build_stats(students):
    """Numbers for the cards at the top of the staff dashboard.
    Always counts ALL of this staff member's students (not only the search result)."""
    total = len(students)
    active = sum(1 for s in students if s["active"] == 1)
    inactive = total - active
    values = [s["attendance"] for s in students if s["attendance"] is not None]
    avg_att = round(sum(values) / len(values), 1) if values else 0

    dept_counts = {}
    for s in students:
        dept = " ".join((s["department"] or "").split()).upper() or "NOT SET"
        dept_counts[dept] = dept_counts.get(dept, 0) + 1
    return {
        "total": total,
        "active": active,
        "inactive": inactive,
        "avg_att": avg_att,
        "dept_counts": dept_counts,
    }


def build_rings(p):
    def fmt(value, digits=2, suffix=""):
        return "-" if value is None else ("%." + str(digits) + "f%s") % (value, suffix)

    cgpa, pgpa = p["cgpa"], p["pgpa"]
    ach, att, arr = p["achievements"], p["attendance"], p["arrears"]
    clamp = lambda v: 0 if v is None else max(0, min(100, v))
    return [
        {"label": "CGPA", "value": fmt(cgpa), "sub": "out of 10", "pct": clamp(cgpa * 10 if cgpa is not None else None), "color": "#1D9E75"},
        {"label": "PGPA", "value": fmt(pgpa), "sub": "out of 10", "pct": clamp(pgpa * 10 if pgpa is not None else None), "color": "#534AB7"},
        {"label": "Achievements", "value": fmt(ach, 0, "%"), "sub": "completed", "pct": clamp(ach), "color": "#BA7517"},
        {"label": "Attendance", "value": fmt(att, 0, "%"), "sub": "this semester", "pct": clamp(att), "color": "#378ADD"},
        {
            "label": "Arrears",
            "value": "-" if arr is None else str(arr),
            "sub": "none pending" if arr == 0 else ("pending" if arr else "not entered"),
            "pct": 100 if arr is not None else 0,
            "color": "#639922" if not arr else "#D85A30",
        },
    ]


def render_profile(p, staff_view):
    initials = "".join(part[0] for part in p["name"].split()[:2]).upper() or "?"
    return render_template(
        "student_profile.html",
        p=p,
        rings=build_rings(p),
        year_now=year_number(p["year"]),
        initials=initials,
        staff_view=staff_view,
    )


def do_login(role, template, dashboard):
    error = None
    info = None
    if request.args.get("registered"):
        info = "Registration successful. Please wait for your mentor to activate your account."
    if request.method == "POST":
        email = clean_email(request.form.get("email"))
        password = request.form.get("password", "")
        conn = get_db()
        # lower(email) so old accounts saved with capital letters still work
        user = conn.execute(
            "SELECT * FROM users WHERE lower(email) = ? AND role = ?", (email, role)
        ).fetchone()
        conn.close()
        if user is None:
            error = "No %s account found with this email" % role
        if user is None:
            error = "No %s account found with this email" % role
        elif not verify_password(user["password"], password):
            error = "Wrong password"
        elif user["active"] == 0:
            error = "Your account is not activated yet. Please ask your mentor to click Activate."
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["role"] = role
            session["email"] = email
            return redirect(dashboard)
    return render_template(template, error=error, info=info)


def staff_required():
    return session.get("role") == "staff"


# ------------------------------------------------------------------ routes
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/student-login", methods=["GET", "POST"])
def student_login():
    return do_login("student", "student_login.html", "/student-dashboard")


@app.route("/staff-login", methods=["GET", "POST"])
def staff_login():
    return do_login("staff", "staff_login.html", "/staff-dashboard")


@app.route("/register", methods=["GET", "POST"])
def register():
    conn = get_db()
    mentors = get_staff_list(conn)
    if request.method == "POST":
        name = request.form["name"].strip()
        email = clean_email(request.form["email"])
        password = generate_password_hash(request.form["password"])
        role = request.form.get("role", "student")
        mentor_id = to_number(request.form.get("mentor_id"), int)

        error = None
        if role == "staff":
            if request.form.get("staff_code", "").strip() != STAFF_CODE:
                error = "Wrong staff code"
            active, mentor_id = 1, None
        else:
            role, active = "student", 0
            mentor_id = None
        if error is None:
            try:
                conn.execute(
                    "INSERT INTO users (name, email, password, role, active, mentor_id) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (name, email, password, role, active, mentor_id),
                )
                conn.commit()
                conn.close()
                if role == "staff":
                    return redirect("/staff-login")
                return redirect("/student-login?registered=1")
            except sqlite3.IntegrityError:
                error = "This email is already registered"
        conn.close()
        return render_template("register.html", mentors=mentors, error=error)
    conn.close()
    return render_template("register.html", mentors=mentors)


@app.route("/staff-dashboard")
def staff_dashboard():
    if not staff_required():
        return redirect("/staff-login")
    q = request.args.get("q", "").strip()
    conn = get_db()

    # all students of this staff member -> used for the cards and department chart
    all_students = conn.execute(
        PROFILE_SQL + " WHERE u.role = 'student' AND u.mentor_id = ?",
        (session["user_id"],),
    ).fetchall()
    stats = build_stats(all_students)

    # the table (filtered by search box)
    sql = PROFILE_SQL + " WHERE u.role = 'student' AND u.mentor_id = ?"
    params = [session["user_id"]]
    if q:
        sql += " AND (u.name LIKE ? OR u.email LIKE ? OR s.department LIKE ?)"
        params += ["%" + q + "%"] * 3
    sql += " ORDER BY u.id DESC"
    students = conn.execute(sql, params).fetchall()

    me = conn.execute("SELECT name FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    conn.close()
    return render_template(
        "staff_dashboard.html",
        students=students,
        q=q,
        me=me,
        stats=stats,
        total=stats["total"],
        active=stats["active"],
        inactive=stats["inactive"],
        avg_att=stats["avg_att"],
        dept_counts=stats["dept_counts"],
    )


@app.route("/add-mentees", methods=["GET", "POST"])
def add_mentees():
    if not staff_required():
        return redirect("/staff-login")
    conn = get_db()
    if request.method == "POST":
        for sid in request.form.getlist("student_ids"):
            conn.execute(
                "UPDATE users SET mentor_id = ? "
                "WHERE id = ? AND role = 'student' AND mentor_id IS NULL",
                (session["user_id"], sid))
        conn.commit()
        conn.close()
        return redirect("/staff-dashboard")
    q = request.args.get("q", "").strip()
    rows = conn.execute(
        "SELECT u.id, u.name, u.email, s.department FROM users u "
        "LEFT JOIN students s ON s.user_id = u.id "
        "WHERE u.role = 'student' AND u.mentor_id IS NULL "
        "AND (u.name LIKE ? OR u.email LIKE ?)",
        (f"%{q}%", f"%{q}%")).fetchall()
    conn.close()
    return render_template("add_mentees.html", students=rows, q=q)

@app.route("/edit-student/<int:user_id>", methods=["GET", "POST"])
def edit_student(user_id):
    if not staff_required():
        return redirect("/staff-login")
    conn = get_db()
    student = get_my_student(conn, user_id)
    if student is None:
        conn.close()
        abort(404)
    if request.method == "POST":
        f = request.form
        ensure_student_row(conn, user_id)
        name = f["name"].strip()
        new_mentor = to_number(f.get("mentor_id"), int)
        if new_mentor not in [m["id"] for m in get_staff_list(conn)]:
            new_mentor = session["user_id"]
        conn.execute(
            "UPDATE users SET name = ?, mentor_id = ? WHERE id = ?",
            (name, new_mentor, user_id),
        )
        conn.execute(
            """UPDATE students SET name = ?, department = ?, year = ?, phone = ?,
               cgpa = ?, pgpa = ?, achievements = ?, attendance = ?, arrears = ?
               WHERE user_id = ?""",
            (name, f.get("department", "").strip(), clean_year(f.get("year")),
             f.get("phone", "").strip(),
             to_number(f.get("cgpa")), to_number(f.get("pgpa")),
             to_number(f.get("achievements")), to_number(f.get("attendance")),
             to_number(f.get("arrears"), int), user_id),
        )
        conn.commit()
        conn.close()
        return redirect("/staff-dashboard")
    mentors = get_staff_list(conn)
    conn.close()
    return render_template(
        "student_form.html", mode="edit", s=student, p=student,
        error=None, mentors=mentors,
        year_now=year_number(student["year"]),
        rings=build_rings(student),
        initials="".join(w[0] for w in student["name"].split()[:2]).upper() or "?",
        staff_view=True,
    )
@app.route("/view-student/<int:user_id>")
def view_student(user_id):
    if not staff_required():
        return redirect("/staff-login")
    conn = get_db()
    student = get_my_student(conn, user_id)
    conn.close()
    if student is None:
        abort(404)
    return render_profile(student, staff_view=True)


@app.route("/toggle-student/<int:user_id>", methods=["POST"])
def toggle_student(user_id):
    if not staff_required():
        return redirect("/staff-login")
    conn = get_db()
    conn.execute(
        "UPDATE users SET active = 1 - active "
        "WHERE id = ? AND role = 'student' AND mentor_id = ?",
        (user_id, session["user_id"]),
    )
    conn.commit()
    conn.close()
    return redirect(request.referrer or "/staff-dashboard")


@app.route("/delete-student/<int:user_id>", methods=["POST"])
def delete_student(user_id):
    if not staff_required():
        return redirect("/staff-login")
    conn = get_db()
    if get_my_student(conn, user_id) is not None:
        conn.execute("DELETE FROM students WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
    conn.close()
    return redirect("/staff-dashboard")


@app.route("/student-dashboard")
def student_dashboard():
    if session.get("role") != "student":
        return redirect("/student-login")
    conn = get_db()
    me = get_profile(conn, session["user_id"])
    conn.close()
    if me is None or me["active"] == 0:
        session.clear()
        return redirect("/student-login")
    return render_profile(me, staff_view=False)


@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():
    if session.get("role") != "student":
        return redirect("/student-login")
    conn = get_db()
    me = get_profile(conn, session["user_id"])
    if request.method == "POST":
        f = request.form
        ensure_student_row(conn, session["user_id"])
        conn.execute(
            "UPDATE students SET department = ?, year = ?, phone = ? WHERE user_id = ?",
            (f.get("department", "").strip(), clean_year(f.get("year")),
             f.get("phone", "").strip(), session["user_id"]),
        )
        conn.commit()
        conn.close()
        return redirect("/student-dashboard")
    conn.close()
    return render_template("student_form.html", mode="self", s=me, p=me, error=None, mentors=[])

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

@app.route("/attendance")
def attendance():
    present = 18
    total = 20
    percent = present * 100 // total
    return f"""
    <body style="margin:0;font-family:Arial;background:#e9eef5">
    <h2 style="background:#0b1040;color:white;padding:16px;margin:0">EduTrack - Attendance</h2>
    <div style="background:white;margin:20px;padding:20px;border-radius:12px">
    <h1>{percent}%</h1>
    <p>{present} / {total} days present</p>
    <a href="/student-dashboard">Back to Dashboard</a>
    </div>
    </body>
    """
from attendance import setup, attendance_page
setup(app)
app.view_functions["attendance"] = attendance_page
import staff_records
staff_records.setup(app)
import staff_more
staff_more.setup(app)
import os
import sqlite3
from datetime import date, datetime
from flask import request, redirect, session, render_template

EXAM_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exams.db')

def exam_db():
    conn = sqlite3.connect(EXAM_DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_exam_db():
    conn = exam_db()
    conn.execute("""CREATE TABLE IF NOT EXISTS exams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT, subject TEXT, exam_date TEXT, session TEXT, time TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS hall_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reg_no TEXT, student_name TEXT, status TEXT, reason TEXT, requested_at TEXT)""")
    conn.commit()
    conn.close()

init_exam_db()

def current_reg_no():
    return session.get('reg_no') or session.get('student_id') or '2023CS001'

def current_student_name():
    return session.get('name') or session.get('student_name') or 'Student Name'

def is_staff():
    return True

@app.route('/exam_schedule')
def exam_schedule():
    reg_no = current_reg_no()
    student = {
        "name": current_student_name(),
        "reg_no": reg_no,
        "dept": "Computer Science",
        "year": "III Year / Semester 5",
        "exam": "Semester Examination - Dec 2026",
        "hall": "Block A - Room 204",
        "seat": "A-37",
    }
    conn = exam_db()
    rows = conn.execute("SELECT * FROM exams ORDER BY exam_date").fetchall()
    req = conn.execute(
        "SELECT * FROM hall_requests WHERE reg_no=? ORDER BY id DESC LIMIT 1",
        (reg_no,)).fetchone()
    conn.close()

    today = date.today()
    upcoming, past = [], []
    for r in rows:
        e = dict(r)
        d = datetime.strptime(e["exam_date"], "%Y-%m-%d").date()
        e["date"] = e["exam_date"]
        e["day"] = d.strftime("%A")
        if d < today:
            e["status"] = "Completed"
            past.append(e)
        else:
            e["status"] = "Upcoming"
            upcoming.append(e)

    ht_status = req["status"] if req else "None"
    ht_reason = req["reason"] if req else ""
    return render_template('exam_schedule.html', student=student,
                           upcoming=upcoming, past=past,
                           ht_status=ht_status, ht_reason=ht_reason)

@app.route('/hall_ticket/request', methods=['POST'])
def request_hall_ticket():
    reg_no = current_reg_no()
    conn = exam_db()
    last = conn.execute(
        "SELECT * FROM hall_requests WHERE reg_no=? ORDER BY id DESC LIMIT 1",
        (reg_no,)).fetchone()
    if not last or last["status"] == "Rejected":
        conn.execute(
            "INSERT INTO hall_requests (reg_no, student_name, status, reason, requested_at) VALUES (?,?,?,?,?)",
            (reg_no, current_student_name(), "Pending", "",
             datetime.now().strftime("%d-%m-%Y %H:%M")))
        conn.commit()
    conn.close()
    return redirect('/exam_schedule')

@app.route('/staff_exams')
def staff_exams():
    if not is_staff():
        return redirect('/')
    conn = exam_db()
    exams = conn.execute("SELECT * FROM exams ORDER BY exam_date").fetchall()
    hall_reqs = conn.execute("SELECT * FROM hall_requests ORDER BY id DESC").fetchall()
    conn.close()
    return render_template('staff_exams.html', exams=exams, hall_reqs=hall_reqs)

@app.route('/staff_exams/add', methods=['POST'])
def add_exam():
    if not is_staff():
        return redirect('/')
    f = request.form
    conn = exam_db()
    conn.execute(
        "INSERT INTO exams (code, subject, exam_date, session, time) VALUES (?,?,?,?,?)",
        (f['code'].strip(), f['subject'].strip(), f['exam_date'], f['session'], f['time'].strip()))
    conn.commit()
    conn.close()
    return redirect('/staff_exams')

@app.route('/staff_exams/delete/<int:exam_id>', methods=['POST'])
def delete_exam(exam_id):
    if not is_staff():
        return redirect('/')
    conn = exam_db()
    conn.execute("DELETE FROM exams WHERE id=?", (exam_id,))
    conn.commit()
    conn.close()
    return redirect('/staff_exams')

@app.route('/staff_exams/hall/<int:req_id>/<action>', methods=['POST'])
def hall_action(req_id, action):
    if not is_staff():
        return redirect('/')
    conn = exam_db()
    if action == 'approve':
        conn.execute("UPDATE hall_requests SET status='Approved', reason='' WHERE id=?", (req_id,))
    elif action == 'reject':
        reason = request.form.get('reason', '').strip() or 'Not approved by mentor'
        conn.execute("UPDATE hall_requests SET status='Rejected', reason=? WHERE id=?", (reason, req_id))
    conn.commit()
    conn.close()
    return redirect('/staff_exams')
import re

NAV_ITEMS = [
    ("Home", "🏠", "/student-home"),
    ("Dashboard", "📊", "/student-dashboard"),
    ("Attendance", "📅", "/attendance"),
    ("Marks", "🎓", "/marks"),
    ("Certificates", "🏆", "/certificates"),
    ("Leave", "📝", "/leave"),
    ("Exams", "📋", "/exam_schedule"),
    ("Hall Ticket", "🎫", "/exam_schedule#hall"),
    ("Events", "🎉", "/events"),
]
NAV_HREFS = {}

NAV_CSS = """<style>
nav{flex:0 0 112px !important;width:112px;background:#6d46a8 !important;padding-top:14px !important;text-align:center}
nav .brand{color:#fff;font-size:12px;font-weight:700;letter-spacing:2px;padding:6px 4px 14px}
nav a{display:flex !important;flex-direction:column;align-items:center;gap:4px;padding:12px 4px !important;color:#fff !important;text-decoration:none;font-size:11px !important;font-weight:normal}
nav a span{font-size:22px !important;line-height:1}
nav a:hover{background:rgba(255,255,255,.15)}
nav a.on{background:#fbc531 !important;color:#1f2937 !important;font-weight:bold}
</style>"""

@app.after_request
def unify_sidebar(resp):
    try:
        if resp.mimetype != 'text/html' or resp.direct_passthrough:
            return resp
        html = resp.get_data(as_text=True)
        m = re.search(r'<nav\b[^>]*>(.*?)</nav>', html, re.S | re.I)
        if not m or 'Certificates' not in m.group(1):
            return resp
        path = request.path
        if path != '/exam_schedule':
            for href, inner in re.findall(
                    r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                    m.group(1), re.S | re.I):
                label = re.sub(r'<[^>]+>', '', inner)
                label = re.sub(r'[^A-Za-z ]', '', label).strip().lower()
                if label and 'exam' not in label and 'hall' not in label:
                    NAV_HREFS[label] = href
        items = ''
        for label, icon, default in NAV_ITEMS:
            href = NAV_HREFS.get(label.lower(), default)
            cls = ''
            if label == 'Exams' and path == '/exam_schedule':
                cls = ' class="on"'
            elif label not in ('Exams', 'Hall Ticket') and href.split('#')[0] == path:
                cls = ' class="on"'
            nid = ' id="nav-exams"' if label == 'Exams' else (' id="nav-hall"' if label == 'Hall Ticket' else '')
            items += '<a href="%s"%s%s><span>%s</span>%s</a>' % (href, nid, cls, icon, label)
        new_nav = NAV_CSS + '<nav><div class="brand">EDUTRACK</div>' + items + '</nav>'
        html = html[:m.start()] + new_nav + html[m.end():]
        resp.set_data(html)
    except Exception:
        pass
    return resp
@app.after_request
def back_button_style(resp):
    try:
        if resp.mimetype == "text/html" and not resp.direct_passthrough:
            html = resp.get_data(as_text=True)
            js = ("<script>document.addEventListener('DOMContentLoaded',function(){"
                  "document.querySelectorAll('a,button').forEach(function(a){"
                  "if(a.textContent.trim().indexOf('Back')<0)return;"
                  "a.addEventListener('click',function(e){"
                  "e.preventDefault();"
                  "location.href='/staff-dashboard';"
                  "});});});</script>")
            if "</body>" in html:
                resp.set_data(html.replace("</body>", js + "</body>"))
    except Exception as e:
        print("back_button_style error:", e)
    return resp
import sidebar_fix
sidebar_fix.setup(app)

if __name__ == "__main__":
    init_db()
    app.run(debug=True)