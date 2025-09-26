import os
import time
import random
import csv
import string
from flask import Flask, render_template, redirect, url_for, request, session, jsonify,flash,Response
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


#============= CSV EXPORT ===============
@app.route("/export_csv")
def export_csv():
    if not session.get('admin_id'):
        return redirect(url_for('login'))

    try:
        # Fetch all stories of this admin
        curs.execute(
            "SELECT s_id, s_title, s_desc, s_file, created_at FROM story WHERE a_id=%s",
            (session["admin_id"],)
        )
        stories = curs.fetchall()

        # Create CSV response
        def generate():
            # Header
            yield ",".join(['Story ID', 'Title', 'Description', 'Image', 'Created At']) + "\n"
            for story in stories:
                row = [
                    str(story['s_id']),
                    '"' + (story['s_title'] or '').replace('"', '""') + '"',
                    '"' + (story['s_desc'] or '').replace('"', '""') + '"',
                    story['s_file'] or '',
                    str(story['created_at'] or '')
                ]
                yield ",".join(row) + "\n"

        return Response(generate(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=stories.csv"})
    except Exception as e:
        print("CSV export error:", e)
        return "Error exporting CSV", 500


# ----- HOME-----
@app.route("/")
def home():
    curs.execute("SELECT s_id, s_title, s_desc, s_file, created_at FROM story ORDER BY s_id DESC LIMIT 3")
    stories = curs.fetchall()
    return render_template("home.html", stories=stories)

# ----- PUBLIC DASHBOARD -----
@app.route("/")
def index():
    curs.execute("SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC")
    stories = curs.fetchall()
    return render_template("user_dashboard.html", stories=stories)

#  user dashboard route
@app.route("/dashboard/user")
def user_dashboard():
    curs.execute("SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC")
    stories = curs.fetchall()
    return render_template("user_dashboard.html", stories=stories)

# ----- ADMIN DASHBOARD -----
@app.route("/dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("login"))
    username = session.get("username", "Guest")
    curs.execute(
        "SELECT s_id, s_title, s_desc, s_file FROM story WHERE a_id=%s",
        (session["admin_id"],)
    )
    stories = curs.fetchall()
    return render_template("dashboard.html", username=username, stories=stories)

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

#-----------------user view------------
# @app.route("/view_story/<int:s_id>")
# def view_story_popup(s_id):
#     curs.execute("SELECT * FROM story WHERE s_id=%s", (s_id,))
#     story = curs.fetchone()
#     if story:
#         return jsonify(success=True, story=story)
#     return jsonify(success=False, message="Story not found"), 404

# ----- VIEW STORY -----
@app.route("/view_story/<int:story_id>")
def view_story(story_id):
    curs.execute("SELECT s_id, s_title, s_desc, s_file, created_at FROM story WHERE s_id = %s", (story_id,))
    story = curs.fetchone()
    if not story:
        return "Story not found", 404
    return render_template("view_story.html", story=story)


#-----------admin view-----------
@app.route("/get_story/<int:s_id>")
def get_story(s_id):
    curs.execute("SELECT * FROM story WHERE s_id=%s", (s_id,))
    story = curs.fetchone()
    if story:
        return jsonify(success=True, story=story)
    return jsonify(success=False, message="Story not found")



# ----- CREATE STORY -----
@app.route("/create", methods=["GET", "POST"])
def create():
    if "admin_id" not in session:
        return jsonify(success=False, message="Login required.")  # for AJAX
    if request.method == "POST":
        try:
            s_title = request.form.get("title", "").strip()
            s_desc = request.form.get("content", "").strip()
            s_file = request.files.get("s_file")

            if not s_title or not s_desc:
                return jsonify(success=False, message="Title and content are required.")

            s_filename = None
            if s_file and allowed_file(s_file.filename):
                safe_name = secure_filename(s_file.filename)
                s_filename = f"{int(time.time())}_{safe_name}"
                upload_path = os.path.join(app.config["UPLOAD_FOLDER"], s_filename)
                s_file.save(upload_path)
            elif s_file:
                return jsonify(success=False, message="File type not allowed.")

            curs.execute(
                "INSERT INTO story (a_id, s_title, s_desc, s_file) VALUES (%s, %s, %s, %s)",
                (session["admin_id"], s_title, s_desc, s_filename)
            )
            conn.commit()
            return jsonify(success=True, message="Story created successfully!")
        except mysql.connector.Error as e:
            print("MySQL Error:", e)
            return jsonify(success=False, message=f"MySQL Error: {e}")
        except Exception as e:
            print("General Error:", e)
            return jsonify(success=False, message=f"Server Error: {e}")
    return render_template("create.html")

#----------UPDATE----------------
def get_story_by_id(s_id):
    curs.execute("SELECT * FROM story WHERE s_id=%s", (s_id,))
    return curs.fetchone()  # returns None if not found

@app.route("/update/<int:s_id>", methods=["GET", "POST"])
def update(s_id):
    story = get_story_by_id(s_id)
    if not story:
        return jsonify(success=False, message="Story not found")
    if request.method == "POST":
        title = request.form.get("title")
        content = request.form.get("content")
        file = request.files.get("s_file")

        filename = story['s_file']
        if file and file.filename != "":
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        curs.execute(
            "UPDATE story SET s_title=%s, s_desc=%s, s_file=%s WHERE s_id=%s",
            (title, content, filename, s_id)
        )
        conn.commit()
        return jsonify(success=True, message="Story updated successfully!")

    # If GET request → render update form
    return render_template("update.html", story=story)

#------------search stories--------------
@app.route('/search_title', methods=['GET'])
def search_title():
    title_query = request.args.get('title', '').strip()
    stories = []
    message = None

    # Decide template based on admin session
    if session.get('admin_id'):
        template = 'search.html'        # Admin sees full controls
    else:
        template = 'search_user.html'   # User sees only view

    if title_query:
        try:
            if session.get('admin_id'):
                # Admin sees only their stories
                curs.execute("""
                    SELECT s_id, s_title, s_file, s_desc, created_at
                    FROM story
                    WHERE a_id=%s AND s_title LIKE %s
                """, (session['admin_id'], f"%{title_query}%"))
            else:
                # User sees all stories
                curs.execute("""
                    SELECT s_id, s_title, s_file, s_desc, created_at
                    FROM story
                    WHERE s_title LIKE %s
                """, (f"%{title_query}%",))

            stories = curs.fetchall()
            if not stories:
                message = "No stories found with that title."
        except mysql.connector.Error as e:
            message = f"Database error: {e}"

    return render_template(template, stories=stories, message=message)


@app.route('/search_user', methods=['GET'])
def search_user():
    title_query = request.args.get('title', '').strip()
    stories = []
    message = None

    if title_query:
        try:
            # User sees all stories
            curs.execute("""
                SELECT s_id, s_title, s_file, s_desc, created_at
                FROM story
                WHERE s_title LIKE %s
            """, (f"%{title_query}%",))
            stories = curs.fetchall()
            if not stories:
                message = "No stories found with that title."
        except mysql.connector.Error as e:
            message = f"Database error: {e}"

    return render_template('search_user.html', stories=stories, message=message)








#@-------DELETE----------
@app.route("/delete/<int:s_id>", methods=["POST"])
def delete(s_id):
    if "admin_id" not in session:
        return jsonify(success=False, message="Login required.")
    try:
        # Delete the story only if it belongs to the logged-in admin
        curs.execute("DELETE FROM story WHERE s_id=%s AND a_id=%s", (s_id, session["admin_id"]))
        conn.commit()
        return jsonify(success=True, message="Story deleted successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))

# ----- SIGNUP -----


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template("signup.html")
    try:
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        gender = request.form.get("gender", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()

        if not username or not email or not phone or not gender or not password or not confirm_password:
            return render_template("signup.html", message="All fields are required.", success=False)

        if password != confirm_password:
            return render_template("signup.html", message="Passwords do not match.", success=False)

        curs.execute("SELECT * FROM admin WHERE username=%s OR email=%s", (username, email))
        if curs.fetchone():
            return render_template("signup.html", message="Username or email already exists.", success=False)

        hashed_password = generate_password_hash(password)
        curs.execute(
            "INSERT INTO admin (username, email, phone, gender, password) VALUES (%s, %s, %s, %s, %s)",
            (username, email, phone, gender, hashed_password)
        )
        conn.commit()

        flash("Registration successful! Please login.")
        return redirect(url_for("login"))

    except Exception as e:
        print("Signup error:", e)
        return render_template("signup.html", message="Server error: " + str(e), success=False)




# ----- LOGIN (EMAIL-BASED) -----
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        # Generate and store CAPTCHA
        session["captcha_text"] = generate_captcha()
        return render_template("login.html", captcha_text=session["captcha_text"], message="")

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "").strip()
    captcha_input = request.form.get("captcha", "").strip()

    # Validate CAPTCHA
    if captcha_input.upper() != session.get("captcha_text", ""):
        session["captcha_text"] = generate_captcha()
        return render_template(
            "login.html",
            captcha_text=session["captcha_text"],
            message="CAPTCHA incorrect."
        )

    # Check credentials
    curs.execute("SELECT * FROM admin WHERE email=%s", (email,))
    admin = curs.fetchone()
    if not admin or not check_password_hash(admin["password"], password):
        session["captcha_text"] = generate_captcha()
        return render_template(
            "login.html",
            captcha_text=session["captcha_text"],
            message="Invalid email or password."
        )

    # Store session and redirect
    session["username"] = admin["username"]
    session["admin_id"] = admin["a_id"]
    return redirect(url_for("admin_dashboard"))
#========change password===========

@app.route("/change_password", methods=["GET", "POST"])
def change_password():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    message = ""
    success = False  

    # Fetch email + password of logged in admin
    curs.execute("SELECT email, password FROM admin WHERE a_id=%s", (session["admin_id"],))
    admin = curs.fetchone()

    # You only want to *display* the current password (not secure, only for demo!)
    current_password_plain = None
    if admin:
        # If password is stored as hashed (usually it is), you can't display the plain password.
        # Just for demo purposes, assuming you stored plain text (⚠️ not recommended).
        current_password_plain = admin["password"]

    if request.method == "POST":
        new = request.form.get("new_password", "").strip()
        confirm = request.form.get("confirm_password", "").strip()

        if new != confirm:
            message = "New passwords do not match."
        else:
            hashed = generate_password_hash(new)
            curs.execute("UPDATE admin SET password=%s WHERE a_id=%s", (hashed, session["admin_id"]))
            conn.commit()
            message = "Password changed successfully!"
            success = True

    # Pass email + current password to template
    return render_template(
        "change_password.html",
        message=message,
        success=success,
        email=admin["email"],
        current_password=current_password_plain
    )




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
    return redirect(url_for("index"))  # fixed to redirect to home page


##===============account============
@app.route("/account", methods=["GET", "POST"])
def account():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    # Fetch current admin details
    curs.execute("SELECT username, email, phone, gender FROM admin WHERE a_id=%s", (session["admin_id"],))
    admin = curs.fetchone()
    if not admin:
        flash("Account not found.", "error")
        return redirect(url_for("login"))

    if request.method == "POST":
        print("FORM DATA:", request.form)
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        gender = request.form.get("gender", "").strip()

        if not all([username, email, phone, gender]):
            return render_template("account.html", admin=admin, message="All fields are required.", success=False)

        try:
            curs.execute(
                "UPDATE admin SET username=%s, email=%s, phone=%s, gender=%s WHERE a_id=%s",
                (username, email, phone, gender, session["admin_id"])
            )
            conn.commit()
        except Exception as e:
            # Log error
            print("Update error:", e)
            return render_template("account.html", admin=admin, message="Update failed.", success=False)

        # Refresh local admin dict to reflect changes
        admin = {
            "username": username,
            "email": email,
            "phone": phone,
            "gender": gender
        }
        return render_template("account.html", admin=admin, message="Account updated successfully.", success=True)

    # On GET
    return render_template("account.html", admin=admin)

# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)
