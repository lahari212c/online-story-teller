import os
import time
import random
import string
from math import ceil
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, request, session, jsonify, flash, Response
import mysql.connector
from werkzeug.utils import secure_filename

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
    database="newstory3"
)
curs = conn.cursor(dictionary=True)

# ---------------- UTILITIES ----------------
def allowed_file(filename):
    return filename and "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_captcha():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=5))

# ---------------- ROUTES ----------------

# ----- HOME -----
@app.route("/")
def home():
    curs.execute("SELECT s_id, s_title, s_desc, s_file, created_at FROM story ORDER BY s_id DESC LIMIT 3")
    stories = curs.fetchall()
    username = session.get("username", "")
    return render_template("home.html", stories=stories, username=username)


# ----- USER DASHBOARD -----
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

    # Pagination parameters
    page = request.args.get('page', 1, type=int)   # current page, default 1
    per_page = 5  # stories per page

    # Count total stories
    curs.execute("SELECT COUNT(*) as count FROM story WHERE a_id=%s", (session["admin_id"],))
    total_stories = curs.fetchone()['count']
    total_pages = ceil(total_stories / per_page)

    # Fetch stories for current page
    offset = (page - 1) * per_page
    curs.execute("""
        SELECT s_id, s_title, s_desc, created_at
        FROM story
        WHERE a_id=%s

        LIMIT %s OFFSET %s
    """, (session["admin_id"], per_page, offset))

    stories = curs.fetchall()   # list of dicts

    return render_template(
        "dashboard.html",
        username=username,
        stories=stories,
        page=page,
        total_pages=total_pages
    )



# ----- GET STORIES WITH PAGINATION -----
@app.route("/get_stories")
def get_stories():
    page = int(request.args.get("page", 1))
    category = request.args.get("category", "")  # Get optional category filter
    offset = (page - 1) * items_per_page

    try:
        # Count total stories with optional category filter
        if category:
            curs.execute("SELECT COUNT(*) AS total FROM story WHERE s_category = %s", (category,))
        else:
            curs.execute("SELECT COUNT(*) AS total FROM story")
        total = curs.fetchone()["total"]
        total_pages = (total + items_per_page - 1) // items_per_page

        # Fetch stories with optional category filter
        if category:
            curs.execute(
                "SELECT s_id, s_title, s_desc, s_file FROM story WHERE s_category = %s ORDER BY s_id DESC LIMIT %s OFFSET %s",
                (category, items_per_page, offset)
            )
        else:
            curs.execute(
                "SELECT s_id, s_title, s_desc, s_file FROM story ORDER BY s_id DESC LIMIT %s OFFSET %s",
                (items_per_page, offset)
            )

        stories = curs.fetchall()
        return jsonify(success=True, stories=stories, page=page, total_pages=total_pages)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500

    
 #captch refresh========   
@app.route('/refresh_captcha')
def refresh_captcha():
    captcha = ''.join(random.choices('ABCDEFGHJKLMNPQRSTUVWXYZ23456789', k=6))
    session['captcha'] = captcha
    return jsonify({'captcha': captcha})

# ----- VIEW PAGE -----


from datetime import datetime

@app.route("/view_page/<int:s_id>")
def view_page(s_id):
    # Fetch story with admin details
    curs.execute("""
        SELECT st.s_id, st.s_title, st.category, st.s_desc, st.s_file, st.created_at,
               ad.username AS created_person
        FROM story st
        JOIN admin ad ON st.a_id = ad.a_id
        WHERE st.s_id=%s
    """, (s_id,))
    story = curs.fetchone()

    if not story:
        return "Story not found", 404

    # Format created_at
    if story.get('created_at') and isinstance(story['created_at'], datetime):
        story['created_at'] = story['created_at'].strftime('%d %B %Y')

    # Ensure created_person is always a string
    if not story.get('created_person'):
        story['created_person'] = "Unknown"

    # Pass username for navbar separately
    username = session.get('username', '')

    return render_template("view_page.html", story=story, username=username)



# ----- VIEW STORY -----


@app.route("/view_story/<int:s_id>")
def view_story(s_id):
    # Fetch story with admin details
    curs.execute("""
        SELECT st.s_id, st.s_title, st.category, st.s_desc, st.s_file, st.created_at,
               ad.username AS created_person
        FROM story st
        JOIN admin ad ON st.a_id = ad.a_id
        WHERE st.s_id=%s
    """, (s_id,))
    story = curs.fetchone()

    if not story:
        return "Story not found", 404

    # Convert row to dict
    story_dict = dict(story)

    # Format created_at
    if story_dict.get('created_at'):
        if isinstance(story_dict['created_at'], datetime):
            story_dict['created_at'] = story_dict['created_at'].strftime('%d %B %Y')
        else:
            story_dict['created_at'] = str(story_dict['created_at'])

    return render_template("view_story.html", story=story_dict)






# ----- CREATE STORY -----
CATEGORIES = ["Motivation", "Adventure", "Life Lessons", "Humor", "Fantasy", "Science"]
for cat in CATEGORIES:
    curs.execute("INSERT IGNORE INTO category (c_name) VALUES (%s)", (cat,))
conn.commit()


@app.route("/create", methods=["GET", "POST"])
def create():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    # Get admin username
    curs.execute("SELECT username FROM admin WHERE a_id=%s", (session["admin_id"],))
    row = curs.fetchone()
    username = row["username"] if row else "Admin"

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        category_id = request.form.get("category", "").strip()
        file = request.files.get("s_file")
        filename = None

        if file and file.filename != "":
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        if not all([title, content, category_id]):
            return jsonify(success=False, message="All fields are required.")

        try:
            curs.execute("""
                INSERT INTO story (s_title, s_desc, s_file, c_id, a_id, created_at)
                VALUES (%s, %s, %s, %s, %s, NOW())
            """, (title, content, filename, category_id, session["admin_id"]))
            conn.commit()
            return jsonify(success=True)
        except Exception as e:
            return jsonify(success=False, message=str(e))

    # GET: fetch categories from DB
    curs.execute("SELECT c_id, c_name FROM category ORDER BY c_name")
    categories = curs.fetchall()
    return render_template("create.html", username=username, categories=categories)


# ----- UPDATE STORY -----
@app.route("/update/<int:s_id>", methods=["GET", "POST"])
def update(s_id):
    # Fetch story
    curs.execute("SELECT * FROM story WHERE s_id=%s", (s_id,))
    story = curs.fetchone()
    if not story:
        return "Story not found", 404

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

    # Pass username for navbar
    username = session.get("username", "")
    return render_template("update.html", story=story, username=username)


# ----- DELETE STORY -----
@app.route("/delete/<int:s_id>", methods=["POST"])
def delete(s_id):
    if "admin_id" not in session:
        return jsonify(success=False, message="Login required.")
    try:
        curs.execute("DELETE FROM story WHERE s_id=%s AND a_id=%s", (s_id, session["admin_id"]))
        conn.commit()
        return jsonify(success=True, message="Story deleted successfully!")
    except Exception as e:
        return jsonify(success=False, message=str(e))

# ----- SEARCH STORIES -----
# ----- SEARCH STORIES FOR ADMIN -----
@app.route("/search_admin")
def search_admin():
    # Get search parameters from query string
    query = request.args.get("q", "").strip()           # title search
    category = request.args.get("category", "").strip() # category search
    admin_id = session.get('admin_id')                 # logged-in admin ID

    stories = []
    admin = None

    if admin_id:
        # Fetch admin details for navbar
        curs.execute("SELECT * FROM admin WHERE a_id = %s", (admin_id,))
        admin = curs.fetchone()

        # Base SQL query to fetch stories by this admin
        sql = """
            SELECT st.s_id, st.s_title, st.s_file, st.s_desc, st.created_at, st.category,
                   ad.username AS created_person
            FROM story st
            JOIN admin ad ON st.a_id = ad.a_id
            WHERE st.a_id = %s
        """
        params = [admin_id]

        # Add search filters
        if query:
            sql += " AND LOWER(st.s_title) LIKE LOWER(%s)"
            params.append(f"%{query}%")
        if category:
            sql += " AND LOWER(st.category) = LOWER(%s)"
            params.append(category)

        # Optional: order by newest stories first
        sql += " ORDER BY st.created_at DESC"

        # Execute query
        curs.execute(sql, tuple(params))
        stories = curs.fetchall()

    return render_template(
        "search.html",  # or your search.html template
        stories=stories,
        query=query,
        category=category,
        admin=admin
    )



# ----- SEARCH USER -----
@app.route("/search")
def search_stories():
    query = request.args.get("q", "").strip()  # user input

    stories = []

    if query:
        sql = """
            SELECT st.s_id, st.s_title, st.s_file, st.s_desc, st.created_at, ad.username AS created_person
            FROM story st
            JOIN admin ad ON st.a_id = ad.a_id
            WHERE LOWER(st.s_title) LIKE LOWER(%s)
        """
        curs.execute(sql, ('%' + query + '%',))
        stories = curs.fetchall()

    return render_template("search_user.html", stories=stories, query=query)


# ----- SIGNUP -----
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return render_template("signup.html")
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    gender = request.form.get("gender", "").strip()
    password = request.form.get("password", "").strip()
    confirm_password = request.form.get("confirm_password", "").strip()
    if not all([username, email, phone, gender, password, confirm_password]):
        return render_template("signup.html", message="All fields are required.", success=False)
    if password != confirm_password:
        return render_template("signup.html", message="Passwords do not match.", success=False)
    curs.execute("SELECT * FROM admin WHERE username=%s OR email=%s", (username, email))
    if curs.fetchone():
        return render_template("signup.html", message="Username or email already exists.", success=False)
    # Store password in plain text
    curs.execute("INSERT INTO admin (username, email, phone, gender, password) VALUES (%s,%s,%s,%s,%s)",
                 (username, email, phone, gender, password))
    conn.commit()
    flash("Registration successful! Please login.")
    return redirect(url_for("login"))

# ----- LOGIN -----
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        session["captcha_text"] = generate_captcha()
        return render_template("login.html", captcha_text=session["captcha_text"], message="")
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "").strip()
    captcha_input = request.form.get("captcha", "").strip()
    if captcha_input.upper() != session.get("captcha_text", ""):
        session["captcha_text"] = generate_captcha()
        return render_template("login.html", captcha_text=session["captcha_text"], message="CAPTCHA incorrect.")
    curs.execute("SELECT * FROM admin WHERE email=%s", (email,))
    admin = curs.fetchone()
    if not admin or admin["password"] != password:
        session["captcha_text"] = generate_captcha()
        return render_template("login.html", captcha_text=session["captcha_text"], message="Invalid email or password.")
    session["username"] = admin["username"]
    session["admin_id"] = admin["a_id"]
    return redirect(url_for("admin_dashboard"))

# ----- LOGOUT -----
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# ----- CHANGE PASSWORD -----
@app.route("/change_password", methods=["GET", "POST"])
def change_password():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    message = ""
    success = False

    # Fetch admin email, username, and current password
    curs.execute("SELECT username, email, password FROM admin WHERE a_id=%s", (session["admin_id"],))
    admin = curs.fetchone()
    if not admin:
        return redirect(url_for("login"))

    if request.method == "POST":
        current = request.form.get("current_password", "").strip()
        new = request.form.get("new_password", "").strip()
        confirm = request.form.get("confirm_password", "").strip()

        # Check if current password matches
        if current != admin["password"]:
            message = "Current password is incorrect."
        elif new != confirm:
            message = "New passwords do not match."
        else:
            # Update password in database
            curs.execute("UPDATE admin SET password=%s WHERE a_id=%s", (new, session["admin_id"]))
            conn.commit()
            message = "Password changed successfully!"
            success = True
            admin["password"] = new

    return render_template(
        "change_password.html",
        message=message,
        success=success,
        email=admin["email"],
        username=admin["username"],  # ✅ Pass username for navbar
        current_password=admin["password"]
    )


# ----- ACCOUNT SETTINGS -----
@app.route("/account", methods=["GET", "POST"])
def account():
    if "admin_id" not in session:
        return redirect(url_for("login"))

    curs.execute("SELECT username, email, phone, gender FROM admin WHERE a_id=%s", (session["admin_id"],))
    row = curs.fetchone()
    
    # Use dictionary keys instead of indices
    admin = {
        "username": row["username"],
        "email": row["email"],
        "phone": row["phone"],
        "gender": row["gender"]
    }

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        gender = request.form.get("gender", "").strip()
        if not all([username, email, phone, gender]):
            return render_template("account.html", admin=admin, message="All fields are required.", success=False)

        curs.execute(
            "UPDATE admin SET username=%s, email=%s, phone=%s, gender=%s WHERE a_id=%s",
            (username, email, phone, gender, session["admin_id"])
        )
        conn.commit()

        # Update admin dictionary
        admin = {"username": username, "email": email, "phone": phone, "gender": gender}
        return render_template("account.html", admin=admin, message="Account updated successfully.", success=True)

    return render_template("account.html", admin=admin)


# ----- CSV EXPORT -----
@app.route("/export_csv")
def export_csv():
    if not session.get('admin_id'):
        return redirect(url_for('login'))
    try:
        curs.execute(
            "SELECT s_id, s_title, s_desc, s_file, created_at FROM story WHERE a_id=%s",
            (session["admin_id"],)
        )
        stories = curs.fetchall()
        def generate():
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

# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)
