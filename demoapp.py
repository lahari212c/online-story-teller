import os
import random
import string 
import time
from flask import (
    Flask, render_template, redirect,
    url_for, request, flash, session
)
import mysql.connector
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

# Upload settings
UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

def allowed_file(filename: str) -> bool:
    return (
        filename and "."
        in filename and 
        filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )

# MySQL connection
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="12345",
    database="story_teller"
)
curs = conn.cursor(dictionary=True)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/create", methods=["GET"])
def create():
    session.pop("_flashes", None)  # Clear any prior flash messages
    return render_template("create.html")

@app.route("/insert", methods=["POST"])
def insert():
    s_title = request.form.get("title", "").strip()
    s_desc = request.form.get("content", "").strip()
    s_file = request.files.get("s_file")

    s_filename = None
    if s_file and allowed_file(s_file.filename):
        safe_name = secure_filename(s_file.filename)
        timestamp = int(time.time())
        s_filename = f"{timestamp}_{safe_name}"
        s_file.save(os.path.join(app.config["UPLOAD_FOLDER"], s_filename))
    else:
        flash("Invalid or missing image file – story saved without cover image.", "warning")

    curs.execute(
        "INSERT INTO story_table (s_title, s_desc, s_file) VALUES (%s, %s, %s)",
        (s_title, s_desc, s_filename),
    )
    conn.commit()

    flash("Story added successfully!", "success")
    return redirect(url_for("result"))

@app.route("/result")
def result():
    curs.execute("SELECT * FROM story_table ")
    stories = curs.fetchall()
    return render_template("dash.html", stories=stories)

@app.route("/search_title")
def search_title():
    s_title = request.args.get("title", "").strip().lower()
    stories, message = None, None
    if s_title:
        curs.execute("SELECT * FROM story_table WHERE LOWER(s_title) = %s", (s_title,))
        stories = curs.fetchall()
        if not stories:
            message = "No Title name record found"
    return render_template("search.html", stories=stories, message=message)

@app.route("/view/<s_title>")
def view(s_title):
    curs.execute("SELECT * FROM story_table WHERE s_title = %s", (s_title,))
    data = curs.fetchone()
    return render_template("view.html", data=data)

@app.route("/update/<int:s_id>", methods=["GET", "POST"])
def update(s_id):
    if request.method == "POST":
        s_title = request.form.get("title", "").strip()
        s_desc = request.form.get("content", "").strip()
        s_file = request.files.get("s_file")

        new_filename = None
        if s_file and allowed_file(s_file.filename):
            safe_name = secure_filename(s_file.filename)
            new_filename = f"{s_id}_{safe_name}"
            s_file.save(os.path.join(app.config["UPLOAD_FOLDER"], new_filename))
        else:
            curs.execute("SELECT s_file FROM story_table WHERE s_id = %s", (s_id,))
            existing = curs.fetchone()
            new_filename = existing.get("s_file") if existing else None

        curs.execute(
            """
            UPDATE story_table
               SET s_title=%s, s_desc=%s, s_file=%s
             WHERE s_id=%s
            """,
            (s_title, s_desc, new_filename, s_id),
        )
        conn.commit()
        flash("Story updated successfully!", "success")
        return redirect(url_for("result"))
    else:
        curs.execute("SELECT * FROM story_table WHERE s_id = %s", (s_id,))
        story = curs.fetchone()
        return render_template("update.html", story=story)

@app.route("/delete/<s_title>")
def delete(s_title):
    curs.execute("DELETE FROM story_table WHERE s_title = %s", (s_title,))
    conn.commit()
    flash(f"Deleted story: {s_title}", "info")
    return redirect(url_for("result"))

@app.route("/dashboard")
def dashboard():
    return redirect(url_for("result"))

@app.route("/view_stories")
def view_stories():

    curs.execute("SELECT * FROM story_table ")
    stories = curs.fetchall()

    return render_template("view_story.html", stories=stories)


if __name__ == "__main__":
    app.run(debug=True)
