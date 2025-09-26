import os
import time
import random
import string
from flask import Flask, render_template, redirect, url_for, request, session, jsonify
import mysql.connector
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- FLASK APP SETUP ----------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

# Upload folder setup
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

items_per_page = 6  # stories per page

# ---------------- DATABASE CONNECTION ----------------
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="12345",
    database="newstory"
)
curs = conn.cursor(dictionary=True)

# ---------------- UTILITIES ----------------
def allowed_file(filename):
    return filename and "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_captcha():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))

# ---------------- ROUTES ----------------

# ----- PUBLIC DASHBOARD -----
@app.route("/")
def index():
    curs.execute("SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC")
    stories = curs.fetchall()
    return render_template("user_dashboard.html", stories=stories)

@app.route("/get_stories")
def get_stories():
    page = int(request.args.get("page", 1))
    offset = (page - 1) * items_per_page
    try:
        curs.execute("SELECT COUNT(*) AS total FROM story")
        total = curs.fetchone()["total"]
        total_pages = (total + items_per_page - 1) // items_per_page

        curs.execute(
            "SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC LIMIT %s OFFSET %s",
            (items_per_page, offset)
        )
        stories = curs.fetchall()
        return jsonify(success=True, stories=stories, page=page, total_pages=total_pages)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500

@app.route("/view_story/<int:s_id>")
def view_story_popup(s_id):
    curs.execute("SELECT * FROM story WHERE s_id=%s", (s_id,))
    story = curs.fetchone()
    if story:
        return jsonify(success=True, story=story)
    return jsonify(success=False, message="Story not found"), 404

# ----- ADMIN DASHBOARD -----
@app.route("/dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    curs.execute(
        "SELECT s_id, s_title, s_desc, s_file FROM story WHERE a_id=%s ORDER BY s_id DESC",
        (session["admin_id"],)
    )
    stories = curs.fetchall()
    return render_template("dashboard.html", stories=stories)

@app.route("/dashboard/user")
def user_dashboard():
    curs.execute("SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC")
    stories = curs.fetchall()
    return render_template("user_dashboard.html", stories=stories)

# ----- CREATE STORY -----
@app.route("/create", methods=["GET", "POST"])
def create():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        s_title = request.form.get("title", "").strip()
        s_desc = request.form.get("content", "").strip()
        s_file = request.files.get("s_file")

        s_filename = None
        if s_file and allowed_file(s_file.filename):
            safe_name = secure_filename(s_file.filename)
            s_filename = f"{int(time.time())}_{safe_name}"
            s_file.save(os.path.join(app.config["UPLOAD_FOLDER"], s_filename))

        curs.execute(
            "INSERT INTO story (a_id, s_title, s_desc, s_file) VALUES (%s, %s, %s, %s)",
            (session["admin_id"], s_title, s_desc, s_filename)
        )
        conn.commit()
        return redirect(url_for("admin_dashboard"))

    return render_template("create.html")

# ----- DELETE STORY -----
@app.route("/delete/<int:s_id>")
def delete(s_id):
    if "admin_id" not in session:
        return redirect(url_for("login"))

    curs.execute("DELETE FROM story WHERE s_id=%s AND a_id=%s", (s_id, session["admin_id"]))
    conn.commit()
    return redirect(url_for("admin_dashboard"))

# ----- SEARCH STORY -----
@app.route("/search_title")
def search_title():
    s_title = request.args.get("title", "").strip().lower()
    stories, message = None, None
    if s_title:
        curs.execute("SELECT * FROM story WHERE LOWER(s_title)=%s", (s_title,))
        stories = curs.fetchall()
        if not stories:
            message = "No matching stories found"
    return render_template("search.html", stories=stories, message=message)

# ----- SIGNUP -----
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template("signup.html")
    try:
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()

        if not username or not email or not password:
            return jsonify(success=False, message="All fields are required.")

        # Check duplicates
        curs.execute("SELECT * FROM admin WHERE username=%s OR email=%s", (username, email))
        if curs.fetchone():
            return jsonify(success=False, message="Username or email already exists.")

        hashed_password = generate_password_hash(password)
        curs.execute(
            "INSERT INTO admin (username, email, password) VALUES (%s, %s, %s)", 
            (username, email, hashed_password)
        )
        conn.commit()
        return jsonify(success=True, message="Registration successful!")
    except Exception as e:
        print("Signup error:", e)
        return jsonify(success=False, message="Server error: " + str(e))

# ----- LOGIN (EMAIL-BASED) -----
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        session["captcha_text"] = generate_captcha()
        return render_template("login.html", captcha_text=session["captcha_text"], message="")

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "").strip()
    captcha_input = request.form.get("captcha", "").strip()

    # CAPTCHA validation
    if captcha_input.upper() != session.get("captcha_text", ""):
        session["captcha_text"] = generate_captcha()
        return jsonify(success=False, message="CAPTCHA incorrect.", captcha_text=session["captcha_text"])

    curs.execute("SELECT * FROM admin WHERE email=%s", (email,))
    admin = curs.fetchone()

    if not admin or not check_password_hash(admin["password"], password):
        session["captcha_text"] = generate_captcha()
        return jsonify(success=False, message="Invalid email or password.", captcha_text=session["captcha_text"])

    session["username"] = admin["username"]
    session["admin_id"] = admin["a_id"]
    return jsonify(success=True, redirect_url=url_for("admin_dashboard"))

# ----- FORGOT PASSWORD (EMAIL-BASED) -----
@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    message = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        curs.execute("SELECT * FROM admin WHERE email=%s", (email,))
        if curs.fetchone():
            session["reset_email"] = email
            return redirect(url_for("reset_password"))
        else:
            message = "Email not found"
    return render_template("forgot.html", message=message)

# ----- RESET PASSWORD (EMAIL-BASED) -----
@app.route("/reset_password", methods=["GET", "POST"])
def reset_password():
    if "reset_email" not in session:
        return redirect(url_for("forgot"))

    email = session["reset_email"]
    if request.method == "POST":
        new_password = request.form.get("password", "").strip()
        hashed_password = generate_password_hash(new_password)
        curs.execute("UPDATE admin SET password=%s WHERE email=%s", (hashed_password, email))
        conn.commit()
        session.pop("reset_email", None)
        session["message"] = "Password updated successfully! Please log in."
        return redirect(url_for("login"))

    return render_template("reset_password.html", email=email)

# ----- LOGOUT -----
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)
