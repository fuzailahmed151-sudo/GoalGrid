from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from datetime import datetime, date, timedelta
from functools import wraps
import os

# ----------------------
# App setup
# ----------------------
app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///football.db"
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "super-secret-key")

db = SQLAlchemy(app)
migrate = Migrate(app, db)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# Track online users
online_users = set()

# ----------------------
# Database Models
# ----------------------
class Match(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    league = db.Column(db.String(100))
    start_time = db.Column(db.DateTime)
    iframe = db.Column(db.Text, nullable=False)
    iframe_width = db.Column(db.String(20))   # NEW
    iframe_height = db.Column(db.String(20))  # NEW
    aspect_ratio = db.Column(db.String(10))   # NEW
    home_logo = db.Column(db.String(300))
    away_logo = db.Column(db.String(300))

class Visitor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(200), nullable=False)
    date = db.Column(db.Date, nullable=False)

# ----------------------
# Visitor Tracking
# ----------------------
@app.before_request
def track_visitors():
    if "visitor_id" not in session:
        session["visitor_id"] = os.urandom(16).hex()
    today = date.today()
    if not Visitor.query.filter_by(session_id=session["visitor_id"], date=today).first():
        db.session.add(Visitor(session_id=session["visitor_id"], date=today))
        db.session.commit()
    online_users.add(session["visitor_id"])

@app.teardown_request
def remove_online_users(exception=None):
    if "visitor_id" in session:
        online_users.discard(session["visitor_id"])

# ----------------------
# Admin Decorator
# ----------------------
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            flash("Admin login required", "warning")
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated

# ----------------------
# Routes
# ----------------------
@app.route("/")
def index():
    matches = Match.query.order_by(Match.start_time.asc().nullslast()).all()
    now = datetime.now()
    for m in matches:
        m.status = "live" if m.start_time and m.start_time <= now else "upcoming"
    return render_template("index.html", matches=matches)

@app.route("/watch/<int:match_id>")
def watch_match(match_id):
    match = Match.query.get_or_404(match_id)
    now = datetime.now()
    match.status = "live" if match.start_time and match.start_time <= now else "upcoming"
    return render_template("watch.html", match=match)

# ----------------------
# Admin Authentication
# ----------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            flash("Logged in as Admin", "success")
            return redirect(url_for("admin_panel"))
        else:
            flash("Wrong password!", "danger")
    return render_template("login.html")

@app.route("/admin/logout")
@admin_required
def admin_logout():
    session.pop("admin_logged_in", None)
    flash("Logged out successfully!", "success")
    return redirect(url_for("index"))

# ----------------------
# Admin Panel
# ----------------------
@app.route("/admin", methods=["GET", "POST"])
@admin_required
def admin_panel():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        league = request.form.get("league", "").strip()
        start_time_raw = request.form.get("start_time", "").strip()
        iframe = request.form.get("iframe", "").strip()
        home_logo = request.form.get("home_logo", "").strip()
        away_logo = request.form.get("away_logo", "").strip()

        if not title or not iframe:
            flash("Title and iframe are required.", "danger")
            return redirect(url_for("admin_panel"))

        dt = None
        if start_time_raw:
            for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    dt = datetime.strptime(start_time_raw, fmt)
                    break
                except ValueError:
                    continue

        db.session.add(Match(
            title=title,
            league=league or None,
            start_time=dt,
            iframe=iframe,
            home_logo=home_logo or None,
            away_logo=away_logo or None
        ))
        db.session.commit()
        flash("Match added successfully!", "success")
        return redirect(url_for("admin_panel"))

    matches = Match.query.order_by(Match.start_time.desc().nullslast()).all()

    # Visitor stats
    today = date.today()
    total_visitors_today = Visitor.query.filter_by(date=today).count()
    online_count = len(online_users)
    last_7_days = [(today - timedelta(days=i)).strftime("%b %d") for i in range(6, -1, -1)]
    visitor_counts = [Visitor.query.filter_by(date=today - timedelta(days=i)).count() for i in range(6, -1, -1)]

    return render_template(
        "admin.html",
        matches=matches,
        online_count=online_count,
        visitors_today=total_visitors_today,
        last_7_days=last_7_days,
        visitor_counts=visitor_counts
    )

# ----------------------
# Admin Edit/Delete Matches
# ----------------------
@app.route("/admin/edit/<int:match_id>", methods=["GET", "POST"])
@admin_required
def edit_match(match_id):
    match = Match.query.get_or_404(match_id)

    if request.method == "POST":
        match.title = request.form.get("title", "").strip()
        match.league = request.form.get("league", "").strip()
        start_time = request.form.get("start_time")
        match.start_time = datetime.strptime(start_time, "%Y-%m-%dT%H:%M") if start_time else None
        match.iframe = request.form.get("iframe", "").strip()
        match.home_logo = request.form.get("home_logo", "").strip()
        match.away_logo = request.form.get("away_logo", "").strip()
        db.session.commit()
        flash("Match updated successfully!", "success")
        return redirect(url_for("admin_panel"))

    return render_template("edit_match.html", match=match)

@app.route("/admin/delete/<int:match_id>", methods=["POST"])
@admin_required
def delete_match(match_id):
    match = Match.query.get_or_404(match_id)
    db.session.delete(match)
    db.session.commit()
    flash("Match deleted.", "success")
    return redirect(url_for("admin_panel"))

# ----------------------
# Run App
# ----------------------
if __name__ == "__main__":
    with app.app_context():
        db.create_all()  # Ensure tables exist
    app.run(debug=True)
