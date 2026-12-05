"""
ExposureEcho — AI-powered community environmental intelligence platform.

Run locally:
    python app.py
or:
    flask --app app run --debug

This file contains the Flask app factory, page routes, public JSON APIs,
authentication/authorisation helpers and CLI commands.
"""

import logging
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

import click
from flask import (
    Flask,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFError, CSRFProtect
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config
from database.database import get_db, init_app as init_db_app, init_db
from database.seed import DEMO_PASSWORD, seed_demo
from forms import STATUS_CHOICES, LoginForm, RegistrationForm, ReportForm, StatusForm
from services import ai_service
from services.fallback_classifier import ALLOWED_CATEGORIES
from services.hotspot_service import (
    HOTSPOT_LABEL,
    find_hotspots,
    parse_timestamp,
)

# ---------------------------------------------------------------------------
# Authentication decorators
# ---------------------------------------------------------------------------


def login_required(view):
    """Redirect anonymous visitors to the login page."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """Allow only authenticated administrators."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in with an administrator account.", "warning")
            return redirect(url_for("login", next=request.path))
        if session.get("role") != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _safe_next(target):
    """Only allow same-site relative redirect targets."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return None


def _client_ip_for_logs():
    # Kept minimal: we do not store IP addresses in the database.
    return request.remote_addr or "unknown"


# ---------------------------------------------------------------------------
# Image upload helpers
# ---------------------------------------------------------------------------


def _save_image(file_storage):
    """
    Validate and store an uploaded photo.

    Returns (filename, error_message). Exactly one of the two is None.
    Images are verified with Pillow, renamed with a random filename and saved
    outside the static folder. Executables and disguised files are rejected.
    """
    if not file_storage or not file_storage.filename:
        return None, None

    original = secure_filename(file_storage.filename)
    if not original or "." not in original:
        return None, "Please choose a valid image file."

    extension = original.rsplit(".", 1)[1].lower()
    if extension not in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
        return None, "Unsupported image type. Please upload JPG, JPEG, PNG or WEBP."

    stream = file_storage.stream
    try:
        stream.seek(0)
        image = Image.open(stream)
        image.verify()
        image_format = (image.format or "").lower()
        stream.seek(0)
    except Exception:  # noqa: BLE001 - any unreadable file is invalid
        return None, "The uploaded file is not a valid image."

    format_to_extension = {"jpeg": "jpg", "png": "png", "webp": "webp"}
    if image_format not in format_to_extension:
        return None, "Only JPG, PNG and WEBP images are supported."

    safe_name = f"{uuid.uuid4().hex}.{format_to_extension[image_format]}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / safe_name
    try:
        file_storage.save(destination)
    except OSError:
        current_app.logger.exception("Could not save uploaded image")
        return None, "The image could not be saved. Please try again."

    return safe_name, None


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------


def _ensure_bootstrap_admin(app):
    """Recreate the ADMIN_EMAIL/ADMIN_PASSWORD admin if it is missing.

    This makes the configured admin login permanent: deleting the database,
    re-running `init-db`, or copying the project to a fresh machine still
    restores the account on the next start. Credentials live in .env only.
    """
    email = (app.config.get("ADMIN_EMAIL") or "").strip().lower()
    password = app.config.get("ADMIN_PASSWORD") or ""
    if not email or len(password) < 8:
        return

    db = get_db()
    existing = db.execute("SELECT role FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        if existing["role"] != "admin":
            app.logger.warning(
                "ADMIN_EMAIL %s belongs to a non-admin account; not promoting it.", email
            )
        return

    db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
        ("ExposureEcho Administrator", email, generate_password_hash(password)),
    )
    db.commit()
    app.logger.info("Bootstrap administrator ensured for %s.", email)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    # Accept URLs with or without a trailing slash (e.g. /admin and /admin/).
    app.url_map.strict_slashes = False

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    init_db_app(app)
    CSRFProtect(app)

    logging.basicConfig(level=logging.INFO)
    if not app.config.get("TESTING"):
        app.logger.info("Database: %s", app.config["DATABASE"])
        if not app.config.get("GEMINI_API_KEY"):
            app.logger.info("Gemini key not configured — keyword fallback is active.")

    # Create tables automatically on first run (also available as `init-db`).
    with app.app_context():
        init_db()
        if not app.config.get("TESTING"):
            _ensure_bootstrap_admin(app)

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def calculate_hotspots():
        """Compute potential hotspots from non-rejected reports."""
        db = get_db()
        rows = db.execute(
            """
            SELECT report_id, user_id, category, latitude, longitude, created_at
            FROM reports
            WHERE status != 'Rejected'
            """
        ).fetchall()
        return find_hotspots(
            rows,
            radius_m=current_app.config["HOTSPOT_RADIUS_M"],
            window_days=current_app.config["HOTSPOT_TIME_WINDOW_DAYS"],
            min_reports=current_app.config["HOTSPOT_MIN_REPORTS"],
            min_contributors=current_app.config["HOTSPOT_MIN_CONTRIBUTORS"],
        )

    def _public_description(text, limit=170):
        cleaned = " ".join((text or "").split())
        if len(cleaned) <= limit:
            return cleaned
        return cleaned[:limit].rstrip() + "…"

    # ------------------------------------------------------------------
    # Template helpers
    # ------------------------------------------------------------------

    @app.template_filter("pretty_datetime")
    def pretty_datetime(value):
        parsed = parse_timestamp(value)
        return parsed.strftime("%d %b %Y, %H:%M UTC") if parsed else "—"

    @app.template_filter("keyword_list")
    def keyword_list(value):
        if not value:
            return []
        return [item.strip() for item in str(value).split(",") if item.strip()]

    @app.context_processor
    def inject_globals():
        return {
            "current_user": {
                "id": session.get("user_id"),
                "name": session.get("user_name"),
                "role": session.get("role"),
            },
            "current_year": datetime.now(timezone.utc).year,
            "status_options": [(status, status) for status in STATUS_CHOICES],
            "hotspot_label": HOTSPOT_LABEL,
        }

    # ------------------------------------------------------------------
    # Public pages
    # ------------------------------------------------------------------

    @app.get("/")
    def index():
        db = get_db()
        stats = {"reports": 0, "contributors": 0, "resolved": 0, "hotspots": 0}
        try:
            row = db.execute(
                """
                SELECT COUNT(*) AS total,
                       COUNT(DISTINCT user_id) AS contributors,
                       COALESCE(SUM(status = 'Resolved'), 0) AS resolved
                FROM reports
                """
            ).fetchone()
            stats["reports"] = row["total"] or 0
            stats["contributors"] = row["contributors"] or 0
            stats["resolved"] = row["resolved"] or 0
            stats["hotspots"] = len(calculate_hotspots())
        except sqlite3.Error:
            app.logger.exception("Could not load homepage statistics")
        return render_template("index.html", stats=stats)

    @app.get("/map")
    def map_page():
        return render_template("map.html")

    # ------------------------------------------------------------------
    # Registration / login / logout
    # ------------------------------------------------------------------

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if session.get("user_id"):
            return redirect(url_for("user_dashboard"))

        form = RegistrationForm()
        if form.validate_on_submit():
            name = form.name.data.strip()
            email = form.email.data.strip().lower()
            password = form.password.data
            db = get_db()

            existing = db.execute(
                "SELECT user_id FROM users WHERE email = ?", (email,)
            ).fetchone()
            if existing:
                flash("An account with that email already exists. Try logging in.", "error")
            else:
                try:
                    db.execute(
                        "INSERT INTO users (name, email, password_hash, role) "
                        "VALUES (?, ?, ?, 'citizen')",
                        (name, email, generate_password_hash(password)),
                    )
                    db.commit()
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash("That email is already registered.", "error")
                else:
                    flash("Account created successfully. Please log in.", "success")
                    return redirect(url_for("login"))

        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if session.get("user_id"):
            return redirect(url_for("user_dashboard"))

        form = LoginForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            password = form.password.data
            db = get_db()
            user = db.execute(
                "SELECT user_id, name, email, password_hash, role FROM users WHERE email = ?",
                (email,),
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session.permanent = True
                session["user_id"] = user["user_id"]
                session["user_name"] = user["name"]
                session["role"] = user["role"]
                flash(f"Welcome back, {user['name']}.", "success")
                next_url = _safe_next(request.args.get("next") or request.form.get("next"))
                if next_url:
                    return redirect(next_url)
                if user["role"] == "admin":
                    return redirect(url_for("admin_dashboard"))
                return redirect(url_for("user_dashboard"))

            flash("Incorrect email or password. Please try again.", "error")

        return render_template("login.html", form=form)

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    # ------------------------------------------------------------------
    # Citizen pages
    # ------------------------------------------------------------------

    @app.get("/dashboard")
    @login_required
    def user_dashboard():
        db = get_db()
        user_id = session["user_id"]
        counts = db.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(status = 'Pending'), 0) AS pending,
                   COALESCE(SUM(status = 'Under Review'), 0) AS under_review,
                   COALESCE(SUM(status = 'Resolved'), 0) AS resolved,
                   COALESCE(SUM(status = 'Rejected'), 0) AS rejected
            FROM reports WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
        recent = db.execute(
            "SELECT * FROM reports WHERE user_id = ? ORDER BY created_at DESC, report_id DESC LIMIT 5",
            (user_id,),
        ).fetchall()
        return render_template(
            "user_dashboard.html",
            counts=counts,
            recent=recent,
        )

    @app.get("/my-reports")
    @login_required
    def my_reports():
        db = get_db()
        reports = db.execute(
            "SELECT * FROM reports WHERE user_id = ? ORDER BY created_at DESC, report_id DESC",
            (session["user_id"],),
        ).fetchall()
        return render_template("my_reports.html", reports=reports)

    @app.route("/report/new", methods=["GET", "POST"])
    @app.route("/report", methods=["GET", "POST"])
    @login_required
    def new_report():
        form = ReportForm()

        if form.validate_on_submit():
            description = form.description.data.strip()
            manual_category = (form.category.data or "").strip()
            if manual_category and manual_category not in ALLOWED_CATEGORIES:
                manual_category = ""

            image_name, image_error = _save_image(form.image.data)
            if image_error:
                flash(image_error, "error")
                return render_template("report_form.html", form=form)

            ai_result = ai_service.classify_report(
                description,
                api_key=current_app.config["GEMINI_API_KEY"],
                model=current_app.config["GEMINI_MODEL"],
                timeout_ms=current_app.config["GEMINI_TIMEOUT_MS"],
            )
            category = manual_category or ai_result["category"]
            if category not in ALLOWED_CATEGORIES:
                category = "Other"
            keywords = ", ".join(ai_result.get("keywords", []))
            created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

            db = get_db()
            try:
                cursor = db.execute(
                    """
                    INSERT INTO reports (
                        user_id, description, category, latitude, longitude,
                        image_filename, ai_summary, ai_keywords,
                        classification_source, category_overridden, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
                    """,
                    (
                        session["user_id"],
                        description,
                        category,
                        float(form.latitude.data),
                        float(form.longitude.data),
                        image_name,
                        ai_result.get("summary", ""),
                        keywords,
                        ai_result.get("source", "Keyword Fallback"),
                        1 if manual_category else 0,
                        created_at,
                    ),
                )
                db.commit()
            except sqlite3.Error:
                db.rollback()
                current_app.logger.exception("Could not save report")
                if image_name:
                    try:
                        (Path(current_app.config["UPLOAD_FOLDER"]) / image_name).unlink()
                    except OSError:
                        pass
                flash("Your report could not be saved because of a database error. Please try again.", "error")
                return render_template("report_form.html", form=form)

            flash(
                f"Report submitted successfully. Category: {category} "
                f"({ai_result.get('source', 'Keyword Fallback')}).",
                "success",
            )
            return redirect(url_for("report_detail", report_id=cursor.lastrowid))

        return render_template("report_form.html", form=form)

    @app.get("/reports/<int:report_id>")
    @login_required
    def report_detail(report_id):
        db = get_db()
        report = db.execute(
            """
            SELECT r.*, u.name AS submitter_name, u.email AS submitter_email
            FROM reports r JOIN users u ON u.user_id = r.user_id
            WHERE r.report_id = ?
            """,
            (report_id,),
        ).fetchone()
        if report is None:
            abort(404)

        is_admin = session.get("role") == "admin"
        if report["user_id"] != session.get("user_id") and not is_admin:
            abort(403)

        return render_template(
            "report_detail.html",
            report=report,
            is_admin=is_admin,
            status_form=StatusForm(status=report["status"]),
        )

    @app.get("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        """Serve evidence photos only to the owner or an administrator."""
        db = get_db()
        if session.get("role") == "admin":
            allowed = db.execute(
                "SELECT 1 FROM reports WHERE image_filename = ?", (filename,)
            ).fetchone()
        else:
            allowed = db.execute(
                "SELECT 1 FROM reports WHERE image_filename = ? AND user_id = ?",
                (filename, session.get("user_id")),
            ).fetchone()
        if not allowed:
            abort(404)
        return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)

    # ------------------------------------------------------------------
    # Public JSON APIs (privacy-aware, no user identity)
    # ------------------------------------------------------------------

    @app.get("/api/reports")
    def api_reports():
        db = get_db()
        rows = db.execute(
            """
            SELECT report_id, category, description, latitude, longitude,
                   status, is_demo, created_at
            FROM reports
            WHERE status != 'Rejected'
            ORDER BY created_at DESC, report_id DESC
            """
        ).fetchall()

        reports = []
        for row in rows:
            reports.append(
                {
                    "report_id": row["report_id"],
                    "category": row["category"],
                    "description": _public_description(row["description"]),
                    "latitude": round(float(row["latitude"]), 3),
                    "longitude": round(float(row["longitude"]), 3),
                    "status": row["status"],
                    "is_demo": bool(row["is_demo"]),
                    "created_at": row["created_at"],
                }
            )

        return jsonify(
            {
                "reports": reports,
                "count": len(reports),
                "coordinate_precision": "approximate (3 decimal places, ~110 m)",
                "note": "Community observations only; not verified pollution measurements.",
            }
        )

    @app.get("/api/hotspots")
    def api_hotspots():
        hotspots = calculate_hotspots()
        public = []
        for spot in hotspots:
            public.append(
                {
                    "center_lat": round(spot["center_lat"], 3),
                    "center_lng": round(spot["center_lng"], 3),
                    "radius_m": spot["radius_m"],
                    "report_count": spot["report_count"],
                    "contributor_count": spot["contributor_count"],
                    "categories": spot["categories"],
                    "first_report_at": spot["first_report_at"],
                    "last_report_at": spot["last_report_at"],
                    "label": spot["label"],
                }
            )

        return jsonify(
            {
                "hotspots": public,
                "count": len(public),
                "parameters": {
                    "radius_m": current_app.config["HOTSPOT_RADIUS_M"],
                    "time_window_days": current_app.config["HOTSPOT_TIME_WINDOW_DAYS"],
                    "min_reports": current_app.config["HOTSPOT_MIN_REPORTS"],
                    "min_contributors": current_app.config["HOTSPOT_MIN_CONTRIBUTORS"],
                },
                "disclaimer": (
                    "Potential hotspots are based on community-submitted observations "
                    "and require further investigation. They are not scientifically "
                    "verified pollution measurements."
                ),
            }
        )

    # ------------------------------------------------------------------
    # Administrator pages
    # ------------------------------------------------------------------

    @app.get("/admin")
    @admin_required
    def admin_dashboard():
        db = get_db()
        counts = db.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(status = 'Pending'), 0) AS pending,
                   COALESCE(SUM(status = 'Under Review'), 0) AS under_review,
                   COALESCE(SUM(status = 'Resolved'), 0) AS resolved,
                   COALESCE(SUM(status = 'Rejected'), 0) AS rejected
            FROM reports
            """
        ).fetchone()
        category_counts = db.execute(
            "SELECT category, COUNT(*) AS total FROM reports GROUP BY category ORDER BY total DESC"
        ).fetchall()
        recent = db.execute(
            """
            SELECT r.*, u.name AS submitter_name
            FROM reports r JOIN users u ON u.user_id = r.user_id
            ORDER BY r.created_at DESC, r.report_id DESC LIMIT 8
            """
        ).fetchall()
        hotspots = calculate_hotspots()

        return render_template(
            "admin_dashboard.html",
            counts=counts,
            category_counts=category_counts,
            recent=recent,
            hotspot_count=len(hotspots),
            hotspots=hotspots,
        )

    @app.get("/admin/reports")
    @admin_required
    def admin_reports():
        db = get_db()
        reports = db.execute(
            """
            SELECT r.*, u.name AS submitter_name, u.email AS submitter_email
            FROM reports r JOIN users u ON u.user_id = r.user_id
            ORDER BY r.created_at DESC, r.report_id DESC
            """
        ).fetchall()
        return render_template("admin_reports.html", reports=reports)

    @app.post("/admin/reports/<int:report_id>/status")
    @admin_required
    def update_report_status(report_id):
        db = get_db()
        report = db.execute(
            "SELECT report_id FROM reports WHERE report_id = ?", (report_id,)
        ).fetchone()
        if report is None:
            abort(404)

        form = StatusForm()
        if form.validate_on_submit():
            db.execute(
                "UPDATE reports SET status = ? WHERE report_id = ?",
                (form.status.data, report_id),
            )
            db.commit()
            flash(f"Report #{report_id} status updated to “{form.status.data}”.", "success")
        else:
            flash("That status update was not valid.", "error")

        return redirect(url_for("report_detail", report_id=report_id))

    # ------------------------------------------------------------------
    # CLI commands
    # ------------------------------------------------------------------

    @app.cli.command("create-admin")
    def create_admin_command():
        """Create an administrator account securely (prompts for credentials)."""
        name = click.prompt("Administrator full name").strip()
        email = click.prompt("Administrator email").strip().lower()
        if not name:
            raise click.ClickException("Name cannot be empty.")
        if "@" not in email or "." not in email.split("@")[-1]:
            raise click.ClickException("Please enter a valid email address.")

        password = click.prompt(
            "Password (minimum 8 characters)", hide_input=True, confirmation_prompt=True
        )
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")

        db = get_db()
        existing = db.execute("SELECT user_id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise click.ClickException("An account with that email already exists.")

        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
            (name, email, generate_password_hash(password)),
        )
        db.commit()
        click.echo(f"Administrator account created for {email}.")

    @app.cli.command("reset-admin")
    @click.option("--email", default=None, help="Admin email (or ADMIN_EMAIL env var).")
    @click.option("--password", default=None, help="New password (or ADMIN_PASSWORD env var).")
    def reset_admin_command(email, password):
        """Create an admin, or reset the password of an existing admin.

        Works non-interactively when --email/--password or the ADMIN_EMAIL and
        ADMIN_PASSWORD environment variables are supplied.
        """
        email = (email or os.environ.get("ADMIN_EMAIL") or "").strip().lower()
        password = password or os.environ.get("ADMIN_PASSWORD") or ""
        if not email:
            email = click.prompt("Administrator email").strip().lower()
        if not password:
            password = click.prompt(
                "New password (minimum 8 characters)",
                hide_input=True,
                confirmation_prompt=True,
            )
        if "@" not in email or "." not in email.split("@")[-1]:
            raise click.ClickException("Please enter a valid email address.")
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")

        password_hash = generate_password_hash(password)
        db = get_db()
        existing = db.execute("SELECT user_id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            db.execute(
                "UPDATE users SET password_hash = ?, role = 'admin' WHERE email = ?",
                (password_hash, email),
            )
            action = "Password reset for existing admin"
        else:
            db.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
                ("ExposureEcho Administrator", email, password_hash),
            )
            action = "Administrator account created"
        db.commit()
        click.echo(f"{action}: {email}")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Insert synthetic demonstration reports (safe to run repeatedly)."""
        created, message = seed_demo()
        click.echo(message)
        if created:
            click.echo("")
            click.echo("Synthetic citizen logins (password for all): " + DEMO_PASSWORD)
            for name, email in [
                ("Demo Citizen Aisha", "demo.aisha@exposureecho.demo"),
                ("Demo Citizen Rohan", "demo.rohan@exposureecho.demo"),
                ("Demo Citizen Meera", "demo.meera@exposureecho.demo"),
                ("Demo Citizen Vikram", "demo.vikram@exposureecho.demo"),
            ]:
                click.echo(f"  {name}: {email}")

    # ------------------------------------------------------------------
    # Error handlers
    # ------------------------------------------------------------------

    @app.errorhandler(403)
    def forbidden(_error):
        return (
            render_template(
                "error.html",
                code=403,
                title="Access denied",
                message="You do not have permission to view this page or report.",
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(_error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page not found",
                message=(
                    f"No page exists at {request.path}. Start the server with "
                    "`python app.py` and use http://127.0.0.1:5000 - opening the "
                    "project through http://localhost/exposure_echo/ returns a "
                    "404 because Apache only serves the files, it does not run "
                    "Flask."
                ),
            ),
            404,
        )

    @app.errorhandler(413)
    def too_large(_error):
        return (
            render_template(
                "error.html",
                code=413,
                title="File too large",
                message="The upload is larger than the 5 MB limit. Please choose a smaller photograph.",
            ),
            413,
        )

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        app.logger.warning("CSRF failure from %s: %s", _client_ip_for_logs(), error.description)
        return (
            render_template(
                "error.html",
                code=400,
                title="Session expired",
                message="Your form session expired or was invalid. Please go back, refresh the page and try again.",
            ),
            400,
        )

    @app.errorhandler(500)
    def server_error(_error):
        app.logger.exception("Unhandled server error")
        return (
            render_template(
                "error.html",
                code=500,
                title="Something went wrong",
                message="The server hit an unexpected error. Please try again.",
            ),
            500,
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=int(os.getenv("PORT", "5000")),
        debug=app.config.get("DEBUG", True),
    )
