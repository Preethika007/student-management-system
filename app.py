import sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, session, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "edutrack_secret_key"


def get_db():
    conn = sqlite3.connect("database.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        active INTEGER DEFAULT 1
    )""")
    columns = [row[1] for row in c.execute("PRAGMA table_info(users)")]
    if "active" not in columns:
        c.execute("ALTER TABLE users ADD COLUMN active INTEGER DEFAULT 1")
    c.execute("""CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        department TEXT,
        year TEXT,
        phone TEXT
    )""")
    default_users = [
        ("Admin Staff", "staff@edutrack.com", "staff123", "staff"),
        ("Student One", "student@edutrack.com", "student123", "student"),
    ]
    for name, email, pwd, role in default_users:
        c.execute("SELECT * FROM users WHERE email = ?", (email,))
        if c.fetchone() is None:
            c.execute(
                "INSERT INTO users (name, email, password, role, active) VALUES (?, ?, ?, ?, 1)",
                (name, email, generate_password_hash(pwd), role),
            )
    conn.commit()
    conn.close()


def verify_password(stored, entered):
    if stored.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(stored, entered)
    return stored == entered


def student_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("role") != "student":
            return redirect("/student-login")
        return f(*args, **kwargs)
    return wrapper


def staff_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("role") != "staff":
            return redirect("/staff-login")
        return f(*args, **kwargs)
    return wrapper


def get_student(uid):
    conn = get_db()
    s = conn.execute(
        """SELECT u.id, u.name, u.email, u.active,
                  s.department, s.year, s.phone
           FROM users u LEFT JOIN students s ON s.user_id = u.id
           WHERE u.id = ? AND u.role = 'student'""",
        (uid,),
    ).fetchone()
    conn.close()
    return s


def save_student_details(conn, uid, name, email, department, year, phone):
    row = conn.execute("SELECT id FROM students WHERE user_id = ?", (uid,)).fetchone()
    if row:
        conn.execute(
            "UPDATE students SET name=?, email=?, department=?, year=?, phone=? WHERE user_id=?",
            (name, email, department, year, phone, uid),
        )
    else:
        conn.execute(
            "INSERT INTO students (user_id, name, email, department, year, phone) VALUES (?,?,?,?,?,?)",
            (uid, name, email, department, year, phone),
        )


# ---------- Home / Register ----------

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
@app.route("/student_register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        email = f.get("email", "").strip().lower()
        password = f.get("password", "")
        role = f.get("role", "student")
        if role not in ("student", "staff"):
            role = "student"
        if not name or not email or not password:
            return render_template("register.html", error="Name, email and password are required")
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute(
                "INSERT INTO users (name, email, password, role, active) VALUES (?, ?, ?, ?, 1)",
                (name, email, generate_password_hash(password), role),
            )
            if role == "student":
                save_student_details(conn, c.lastrowid, name, email,
                                     f.get("department", ""), f.get("year", ""), f.get("phone", ""))
            conn.commit()
            conn.close()
            return redirect(("/staff-login" if role == "staff" else "/student-login") + "?registered=1")
        except sqlite3.IntegrityError:
            conn.rollback()
            conn.close()
            return render_template("register.html", error="This email is already registered")
    return render_template("register.html")


# ---------- Login / Logout ----------

def do_login(role, template, dashboard):
    error = None
    info = None
    if request.args.get("registered"):
        info = "Registration successful. Please login."
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE email = ? AND role = ?", (email, role)
        ).fetchone()
        conn.close()
        if user and verify_password(user["password"], password):
            if user["active"] == 0:
                error = "Your account is deactivated. Please contact staff."
            else:
                session["user_id"] = user["id"]
                session["role"] = role
                session["name"] = user["name"]
                return redirect(dashboard)
        else:
            error = "Invalid email or password"
    return render_template(template, error=error, info=info)


@app.route("/student-login", methods=["GET", "POST"])
def student_login():
    return do_login("student", "student_login.html", "/student-dashboard")


@app.route("/staff-login", methods=["GET", "POST"])
def staff_login():
    return do_login("staff", "staff_login.html", "/staff-dashboard")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ---------- STUDENT side (own data only) ----------

@app.route("/student-dashboard")
@student_required
def student_dashboard():
    student = get_student(session["user_id"])
    return render_template("student_dashboard.html", student=student)


@app.route("/student/edit", methods=["GET", "POST"])
@student_required
def student_edit_self():
    uid = session["user_id"]
    student = get_student(uid)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not name:
            return render_template("student_form.html", student=student, mode="self", error="Name is required")
        conn = get_db()
        conn.execute("UPDATE users SET name=? WHERE id=?", (name, uid))
        save_student_details(conn, uid, name, student["email"],
                             student["department"] or "", student["year"] or "", phone)
        conn.commit()
        conn.close()
        session["name"] = name
        return redirect("/student-dashboard")
    return render_template("student_form.html", student=student, mode="self")


# ---------- STAFF side (all students) ----------

@app.route("/staff-dashboard")
@staff_required
def staff_dashboard():
    q = request.args.get("q", "").strip()
    sql = """SELECT u.id, u.name, u.email, u.active,
                    s.department, s.year, s.phone
             FROM users u LEFT JOIN students s ON s.user_id = u.id
             WHERE u.role = 'student'"""
    params = ()
    if q:
        sql += " AND (u.name LIKE ? OR u.email LIKE ? OR s.department LIKE ?)"
        params = (f"%{q}%", f"%{q}%", f"%{q}%")
    sql += " ORDER BY u.id DESC"
    conn = get_db()
    students = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template("staff_dashboard.html", students=students, q=q, total=len(students))


@app.route("/staff/student/<int:uid>")
@staff_required
def staff_view_student(uid):
    student = get_student(uid)
    if not student:
        abort(404)
    return render_template("student_view.html", student=student)


@app.route("/staff/student/add", methods=["GET", "POST"])
@staff_required
def staff_add_student():
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        email = f.get("email", "").strip().lower()
        password = f.get("password", "")
        if not name or not email or not password:
            return render_template("student_form.html", student=None, mode="add",
                                   error="Name, email and password are required")
        try:
            conn = get_db()
            c = conn.cursor()
            c.execute(
                "INSERT INTO users (name, email, password, role, active) VALUES (?, ?, ?, 'student', 1)",
                (name, email, generate_password_hash(password)),
            )
            save_student_details(conn, c.lastrowid, name, email,
                                 f.get("department", ""), f.get("year", ""), f.get("phone", ""))
            conn.commit()
            conn.close()
            return redirect("/staff-dashboard")
        except sqlite3.IntegrityError:
            conn.rollback()
            conn.close()
            return render_template("student_form.html", student=None, mode="add",
                                   error="This email already exists")
    return render_template("student_form.html", student=None, mode="add")


@app.route("/staff/student/<int:uid>/edit", methods=["GET", "POST"])
@staff_required
def staff_edit_student(uid):
    student = get_student(uid)
    if not student:
        abort(404)
    if request.method == "POST":
        f = request.form
        name = f.get("name", "").strip()
        email = f.get("email", "").strip().lower()
        try:
            conn = get_db()
            conn.execute("UPDATE users SET name=?, email=? WHERE id=?", (name, email, uid))
            save_student_details(conn, uid, name, email,
                                 f.get("department", ""), f.get("year", ""), f.get("phone", ""))
            conn.commit()
            conn.close()
            return redirect("/staff-dashboard")
        except sqlite3.IntegrityError:
            conn.rollback()
            conn.close()
            return render_template("student_form.html", student=student, mode="staff",
                                   error="This email already exists")
    return render_template("student_form.html", student=student, mode="staff")


@app.route("/staff/student/<int:uid>/delete", methods=["POST"])
@staff_required
def staff_delete_student(uid):
    conn = get_db()
    conn.execute("DELETE FROM students WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM users WHERE id = ? AND role = 'student'", (uid,))
    conn.commit()
    conn.close()
    return redirect("/staff-dashboard")


@app.route("/toggle-student/<int:user_id>", methods=["POST"])
@staff_required
def toggle_student(user_id):
    conn = get_db()
    conn.execute("UPDATE users SET active = 1 - active WHERE id = ? AND role = 'student'", (user_id,))
    conn.commit()
    conn.close()
    return redirect("/staff-dashboard")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)