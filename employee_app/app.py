from flask import Flask, render_template, request, redirect, url_for
import psycopg2
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "secret123"

login_manager = LoginManager(app)
login_manager.login_view = "login"

conn = psycopg2.connect(
    dbname="emp_tracking_sys",
    user="postgres",
    password="postgres",
    host="localhost",
    port="5432"
)

class User(UserMixin):
    def __init__(self, id, username, role):
        self.id = id
        self.username = username
        self.role = role

@login_manager.user_loader
def load_user(user_id):
    cur = conn.cursor()
    cur.execute("SELECT id, username, role FROM users WHERE id=%s", (user_id,))
    user = cur.fetchone()
    if user:
        return User(user[0], user[1], user[2])
    return None

@app.route("/", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        cur = conn.cursor()
        cur.execute("SELECT id, password, role FROM users WHERE username=%s", (username,))
        user = cur.fetchone()

        if user and check_password_hash(user[1], password):
            login_user(User(user[0], username, user[2]))
            cur.execute("INSERT INTO login_logs(user_id) VALUES(%s)", (user[0],))
            conn.commit()
            return redirect(url_for("dashboard"))

    return render_template("login.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(
            request.form["password"], method="pbkdf2:sha256"
        )
        role = request.form["role"]

        cur = conn.cursor()
        cur.execute("INSERT INTO users(username,password,role) VALUES(%s,%s,%s)",
                    (username,password,role))
        conn.commit()
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.role == "admin":
        return render_template("admin_dashboard.html", user=current_user.username)
    else:
        return render_template("employee_dashboard.html", user=current_user.username)

@app.route("/assign", methods=["GET", "POST"])
@login_required
def assign():
    if current_user.role != "admin":
        return "Unauthorized"

    cur = conn.cursor()

    # Handle task assignment
    if request.method == "POST":
        emp_id = request.form["employee_id"]
        task = request.form["task"]

        cur.execute(
            "INSERT INTO tasks(employee_id, task_name, status) VALUES(%s,%s,'Pending')",
            (emp_id, task)
        )
        conn.commit()

    # Get filter value
    status_filter = request.args.get("status")

    cur.execute("SELECT id, username FROM users WHERE role='employee'")
    employees = cur.fetchall()

    if status_filter:
        cur.execute("""
            SELECT t.id, u.username, t.task_name, t.status
            FROM tasks t JOIN users u ON t.employee_id = u.id
            WHERE t.status = %s
        """, (status_filter,))
    else:
        cur.execute("""
            SELECT t.id, u.username, t.task_name, t.status
            FROM tasks t JOIN users u ON t.employee_id = u.id
        """)

    tasks = cur.fetchall()
    return render_template("assign_task.html", employees=employees, tasks=tasks)


@app.route("/mytasks")
@login_required
def mytasks():
    status_filter = request.args.get("status")
    cur = conn.cursor()

    if status_filter:
        cur.execute("""
            SELECT id, task_name, status 
            FROM tasks 
            WHERE employee_id=%s AND status=%s
        """, (current_user.id, status_filter))
    else:
        cur.execute("""
            SELECT id, task_name, status 
            FROM tasks 
            WHERE employee_id=%s
        """, (current_user.id,))

    tasks = cur.fetchall()
    return render_template("my_tasks.html", tasks=tasks)

@app.route("/analytics")
@login_required
def analytics():
    if current_user.role != "admin":
        return "Unauthorized"

    cur = conn.cursor()

    # Total users
    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0]

    # Total tasks
    cur.execute("SELECT COUNT(*) FROM tasks")
    total_tasks = cur.fetchone()[0]

    # Task status counts
    cur.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status")
    status_data = cur.fetchall()

    # Tasks per user
    cur.execute("""
        SELECT u.username, COUNT(t.id)
        FROM users u
        LEFT JOIN tasks t ON u.id = t.employee_id
        WHERE u.role='employee'
        GROUP BY u.username
    """)
    tasks_per_user = cur.fetchall()

    # Login activity
    cur.execute("""
        SELECT u.username, COUNT(l.id)
        FROM users u
        LEFT JOIN login_logs l ON u.id = l.user_id
        GROUP BY u.username
    """)
    login_data = cur.fetchall()

    return render_template(
        "analytics.html",
        total_users=total_users,
        total_tasks=total_tasks,
        status_data=status_data,
        tasks_per_user=tasks_per_user,
        login_data=login_data
    )



@app.route("/update_task/<int:id>", methods=["POST"])
@login_required
def update_task(id):
    status = request.form["status"]

    cur = conn.cursor()
    cur.execute("UPDATE tasks SET status=%s, updated_at=NOW() WHERE id=%s",
                (status, id))
    conn.commit()
    return redirect("/mytasks")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

if __name__ == "__main__":
    app.run(debug=True)
