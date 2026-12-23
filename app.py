import csv
import io
import os
import re
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from config import Config

LEAD_STATUSES = [
    "New",
    "Under Review",
    "Qualified",
    "Not Qualified",
    "Contacted",
    "Project Accepted",
]

BUDGET_OPTIONS = [
    "Under ₹10,000",
    "₹10,000–₹25,000",
    "₹25,000–₹50,000",
    "₹50,000–₹1,00,000",
    "Above ₹1,00,000",
    "Not sure yet",
]

WEBSITE_TYPES = [
    "Business",
    "Portfolio",
    "E-commerce",
    "Landing Page",
    "Blog",
    "Other",
]

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^\+?[\d\s\-().]{7,20}$")
URL_REGEX = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.IGNORECASE)


def sanitize_csv_cell(value):
    """Prevent CSV formula injection (CWE-1236) when opened in spreadsheets."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db_dir = os.path.dirname(os.path.abspath(app.config["DATABASE_PATH"]))
    os.makedirs(db_dir, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    def generate_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(32)
        return session["csrf_token"]

    def validate_csrf_token():
        session_csrf = session.get("csrf_token")
        request_csrf = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
        return bool(session_csrf and request_csrf and secrets.compare_digest(session_csrf, request_csrf))

    @app.context_processor
    def inject_globals():
        return {
            "agency_name": app.config["AGENCY_NAME"],
            "lead_statuses": LEAD_STATUSES,
            "current_year": datetime.now(timezone.utc).year,
            "csrf_token": generate_csrf_token,
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE_PATH"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(exception=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def init_db():
        db = sqlite3.connect(app.config["DATABASE_PATH"])
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS admin_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submission_token TEXT UNIQUE NOT NULL,
                reference_code TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL DEFAULT 'New',

                -- Step 1: Contact Information
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                business_name TEXT NOT NULL,
                current_website TEXT,
                location TEXT NOT NULL,

                -- Step 2: About Your Business
                business_description TEXT NOT NULL,
                years_in_business TEXT NOT NULL,
                ideal_customers TEXT NOT NULL,
                differentiator TEXT,
                business_goals TEXT NOT NULL,

                -- Step 3: Your Ideal Website
                website_type TEXT NOT NULL,
                website_purpose TEXT NOT NULL,
                required_pages TEXT,
                reference_websites TEXT,
                design_style TEXT,
                has_brand_identity TEXT NOT NULL,

                -- Conditional: E-commerce
                ecommerce_product_count TEXT,
                ecommerce_payment TEXT,
                ecommerce_shipping TEXT,

                -- Conditional: No logo/brand identity
                needs_branding TEXT,

                -- Step 4: Project Information
                project_type TEXT NOT NULL,
                redesign_problems TEXT,
                has_content TEXT NOT NULL,
                content_copywriting_needed TEXT,
                has_images TEXT,
                needs_copywriting TEXT,
                needs_domain_hosting TEXT,
                special_features TEXT,

                -- Step 5: Budget and Investment
                budget_range TEXT NOT NULL,
                maintenance_budget TEXT NOT NULL,
                maintenance_requirements TEXT,

                -- Step 6: Timeline and Communication
                preferred_start_date TEXT NOT NULL,
                expected_completion_date TEXT,
                decision_maker TEXT NOT NULL,
                communication_method TEXT NOT NULL,
                feedback_availability TEXT,

                -- Step 7: Final Questions
                why_our_agency TEXT,
                ready_to_start TEXT NOT NULL,
                additional_info TEXT,
                consent_contacted INTEGER NOT NULL DEFAULT 0,

                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS submission_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submission_id INTEGER NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL,
                FOREIGN KEY (submission_id) REFERENCES submissions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS submission_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submission_id INTEGER NOT NULL,
                author TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (submission_id) REFERENCES submissions(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status);
            CREATE INDEX IF NOT EXISTS idx_submissions_website_type ON submissions(website_type);
            CREATE INDEX IF NOT EXISTS idx_submissions_created_at ON submissions(created_at);
            CREATE INDEX IF NOT EXISTS idx_files_submission_id ON submission_files(submission_id);
            CREATE INDEX IF NOT EXISTS idx_notes_submission_id ON submission_notes(submission_id);
            """
        )

        # Seed default admin user if not present
        admin_username = app.config["ADMIN_USERNAME"]
        existing = db.execute(
            "SELECT id FROM admin_users WHERE username = ?", (admin_username,)
        ).fetchone()
        if not existing:
            pw_hash = app.config["ADMIN_PASSWORD_HASH"] or generate_password_hash(
                app.config["ADMIN_PASSWORD"]
            )
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            db.execute(
                "INSERT INTO admin_users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (admin_username, pw_hash, now),
            )
        db.commit()
        db.close()

    with app.app_context():
        init_db()

    def login_required(view):
        @wraps(view)
        def wrapped_view(*args, **kwargs):
            if not session.get("admin_logged_in"):
                flash("Please sign in to access the admin dashboard.", "warning")
                return redirect(url_for("admin_login", next=request.path))
            return view(*args, **kwargs)

        return wrapped_view

    def allowed_file(filename):
        return (
            "." in filename
            and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]
        )

    def clean_str(val, max_len=2000):
        if val is None:
            return ""
        return str(val).strip()[:max_len]

    def validate_submission(form_data, files):
        errors = {}

        def require(field, label, max_len=2000):
            val = clean_str(form_data.get(field), max_len)
            if not val:
                errors[field] = f"{label} is required."
            return val

        # Step 1
        full_name = require("full_name", "Full name", 150)
        email = require("email", "Email address", 200)
        if email and not EMAIL_REGEX.match(email):
            errors["email"] = "Please enter a valid email address."
        phone = require("phone", "Phone number", 50)
        if phone:
            digits = re.sub(r"\D", "", phone)
            if not PHONE_REGEX.match(phone) or not (7 <= len(digits) <= 15):
                errors["phone"] = "Please enter a valid phone number (7–15 digits)."
        business_name = require("business_name", "Business name", 200)
        current_website = clean_str(form_data.get("current_website"), 300)
        if current_website:
            if not current_website.startswith(("http://", "https://")):
                current_website = "https://" + current_website
            if not URL_REGEX.match(current_website):
                errors["current_website"] = "Please enter a valid website URL."
        location = require("location", "Location", 150)

        # Step 2
        business_description = require("business_description", "Business description")
        years_in_business = require("years_in_business", "Time in business", 100)
        ideal_customers = require("ideal_customers", "Ideal customers")
        differentiator = clean_str(form_data.get("differentiator"))
        business_goals = require("business_goals", "Main business goals")

        # Step 3
        website_type = require("website_type", "Website type", 100)
        if website_type and website_type not in WEBSITE_TYPES:
            errors["website_type"] = "Invalid website type selected."
        website_purpose = require("website_purpose", "Main purpose of the website")

        required_pages_list = [
            clean_str(p, 100) for p in form_data.getlist("required_pages") if clean_str(p, 100)
        ]
        other_pages = clean_str(form_data.get("required_pages_other"), 500)
        if other_pages:
            required_pages_list.append(other_pages)
        required_pages = ", ".join(required_pages_list)

        reference_websites = clean_str(form_data.get("reference_websites"))
        design_style = clean_str(form_data.get("design_style"), 150)
        has_brand_identity = require("has_brand_identity", "Logo & brand identity status", 50)

        # Conditional: E-commerce
        ecommerce_product_count = clean_str(form_data.get("ecommerce_product_count"), 100)
        ecommerce_payment = clean_str(form_data.get("ecommerce_payment"), 300)
        ecommerce_shipping = clean_str(form_data.get("ecommerce_shipping"), 300)
        if website_type == "E-commerce":
            if not ecommerce_product_count:
                errors["ecommerce_product_count"] = "Please specify the estimated number of products."
            if not ecommerce_payment:
                errors["ecommerce_payment"] = "Please specify payment integration preferences."
            if not ecommerce_shipping:
                errors["ecommerce_shipping"] = "Please specify shipping requirements."

        # Conditional: No logo/brand identity
        needs_branding = clean_str(form_data.get("needs_branding"), 100)
        if has_brand_identity == "No" and not needs_branding:
            errors["needs_branding"] = "Please indicate whether you need branding services."

        # Step 4
        project_type = require("project_type", "Project type (New or Redesign)", 100)
        redesign_problems = clean_str(form_data.get("redesign_problems"))
        if project_type == "Website Redesign" and not redesign_problems:
            errors["redesign_problems"] = "Please describe the problems with your current website."

        has_content = require("has_content", "Website content availability", 50)
        content_copywriting_needed = clean_str(form_data.get("content_copywriting_needed"), 100)
        if has_content == "No" and not content_copywriting_needed:
            errors["content_copywriting_needed"] = (
                "Please indicate whether you need copywriting for your website content."
            )

        has_images = clean_str(form_data.get("has_images"), 100)
        needs_copywriting = clean_str(form_data.get("needs_copywriting"), 100)
        needs_domain_hosting = clean_str(form_data.get("needs_domain_hosting"), 100)

        special_features_list = [
            clean_str(f, 100) for f in form_data.getlist("special_features") if clean_str(f, 100)
        ]
        other_features = clean_str(form_data.get("special_features_other"), 500)
        if other_features:
            special_features_list.append(other_features)
        special_features = ", ".join(special_features_list)

        # File validation
        valid_files = []
        for f in files:
            if not f or not f.filename:
                continue
            if not allowed_file(f.filename):
                errors["brand_assets"] = (
                    f"File '{f.filename}' has an unsupported type. Allowed: "
                    + ", ".join(sorted(app.config["ALLOWED_EXTENSIONS"]))
                )
                break
            f.stream.seek(0, os.SEEK_END)
            size = f.stream.tell()
            f.stream.seek(0)
            if size == 0:
                errors["brand_assets"] = f"File '{f.filename}' is empty."
                break
            if size > app.config["MAX_FILE_SIZE"]:
                errors["brand_assets"] = (
                    f"File '{f.filename}' exceeds the 10 MB per-file limit."
                )
                break
            valid_files.append((f, size))

        # Step 5
        budget_range = require("budget_range", "Budget range", 100)
        if budget_range and budget_range not in BUDGET_OPTIONS:
            errors["budget_range"] = "Invalid budget range selected."
        maintenance_budget = require("maintenance_budget", "Ongoing maintenance budget", 50)
        maintenance_requirements = clean_str(form_data.get("maintenance_requirements"))
        if maintenance_budget == "Yes" and not maintenance_requirements:
            errors["maintenance_requirements"] = "Please describe your ongoing maintenance requirements."

        # Step 6
        preferred_start_date = require("preferred_start_date", "Preferred project start date", 50)
        expected_completion_date = clean_str(form_data.get("expected_completion_date"), 50)
        decision_maker = require("decision_maker", "Main decision-maker", 150)
        communication_method = require("communication_method", "Preferred communication method", 100)
        feedback_availability = clean_str(form_data.get("feedback_availability"), 100)

        # Step 7
        why_our_agency = clean_str(form_data.get("why_our_agency"))
        ready_to_start = require("ready_to_start", "Project readiness", 100)
        additional_info = clean_str(form_data.get("additional_info"))
        consent_contacted = 1 if form_data.get("consent_contacted") in ("on", "true", "1", "yes") else 0
        if not consent_contacted:
            errors["consent_contacted"] = "You must consent to be contacted regarding this inquiry."

        cleaned = {
            "full_name": full_name,
            "email": email,
            "phone": phone,
            "business_name": business_name,
            "current_website": current_website,
            "location": location,
            "business_description": business_description,
            "years_in_business": years_in_business,
            "ideal_customers": ideal_customers,
            "differentiator": differentiator,
            "business_goals": business_goals,
            "website_type": website_type,
            "website_purpose": website_purpose,
            "required_pages": required_pages,
            "reference_websites": reference_websites,
            "design_style": design_style,
            "has_brand_identity": has_brand_identity,
            "ecommerce_product_count": ecommerce_product_count,
            "ecommerce_payment": ecommerce_payment,
            "ecommerce_shipping": ecommerce_shipping,
            "needs_branding": needs_branding,
            "project_type": project_type,
            "redesign_problems": redesign_problems,
            "has_content": has_content,
            "content_copywriting_needed": content_copywriting_needed,
            "has_images": has_images,
            "needs_copywriting": needs_copywriting,
            "needs_domain_hosting": needs_domain_hosting,
            "special_features": special_features,
            "budget_range": budget_range,
            "maintenance_budget": maintenance_budget,
            "maintenance_requirements": maintenance_requirements,
            "preferred_start_date": preferred_start_date,
            "expected_completion_date": expected_completion_date,
            "decision_maker": decision_maker,
            "communication_method": communication_method,
            "feedback_availability": feedback_availability,
            "why_our_agency": why_our_agency,
            "ready_to_start": ready_to_start,
            "additional_info": additional_info,
            "consent_contacted": consent_contacted,
        }
        return cleaned, valid_files, errors

    # -------------------- PUBLIC ROUTES --------------------

    @app.route("/health")
    def health_check():
        try:
            db = get_db()
            db.execute("SELECT 1").fetchone()
            return jsonify({"status": "ok", "database": "connected"}), 200
        except sqlite3.Error:
            return jsonify({"status": "error", "database": "unavailable"}), 503

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/inquiry", methods=["GET", "POST"])
    def inquiry_form():
        if request.method == "GET":
            token = uuid.uuid4().hex
            session["form_token"] = token
            return render_template(
                "form.html",
                submission_token=token,
                website_types=WEBSITE_TYPES,
                budget_options=BUDGET_OPTIONS,
                errors={},
                form_data={},
            )

        # POST: Prevent duplicate submissions
        token = clean_str(request.form.get("submission_token"), 64)
        session_token = session.get("form_token")
        if not token or (session_token and token != session_token):
            # Check if this token was already submitted
            db = get_db()
            existing = db.execute(
                "SELECT reference_code FROM submissions WHERE submission_token = ?", (token,)
            ).fetchone()
            if existing:
                return redirect(url_for("submission_success", reference_code=existing["reference_code"]))
            flash("Your form session expired or was already submitted. Please try again.", "warning")
            return redirect(url_for("inquiry_form"))

        db = get_db()
        already_exists = db.execute(
            "SELECT reference_code FROM submissions WHERE submission_token = ?", (token,)
        ).fetchone()
        if already_exists:
            return redirect(url_for("submission_success", reference_code=already_exists["reference_code"]))

        files = request.files.getlist("brand_assets")
        cleaned, valid_files, errors = validate_submission(request.form, files)

        if errors:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"ok": False, "errors": errors}), 400
            return (
                render_template(
                    "form.html",
                    submission_token=token,
                    website_types=WEBSITE_TYPES,
                    budget_options=BUDGET_OPTIONS,
                    errors=errors,
                    form_data=request.form,
                ),
                400,
            )

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        reference_code = f"INQ-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}"

        cursor = db.execute(
            """
            INSERT INTO submissions (
                submission_token, reference_code, status,
                full_name, email, phone, business_name, current_website, location,
                business_description, years_in_business, ideal_customers, differentiator, business_goals,
                website_type, website_purpose, required_pages, reference_websites, design_style, has_brand_identity,
                ecommerce_product_count, ecommerce_payment, ecommerce_shipping, needs_branding,
                project_type, redesign_problems, has_content, content_copywriting_needed,
                has_images, needs_copywriting, needs_domain_hosting, special_features,
                budget_range, maintenance_budget, maintenance_requirements,
                preferred_start_date, expected_completion_date, decision_maker, communication_method, feedback_availability,
                why_our_agency, ready_to_start, additional_info, consent_contacted,
                created_at, updated_at
            ) VALUES (
                ?, ?, 'New',
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?
            )
            """,
            (
                token,
                reference_code,
                cleaned["full_name"],
                cleaned["email"],
                cleaned["phone"],
                cleaned["business_name"],
                cleaned["current_website"],
                cleaned["location"],
                cleaned["business_description"],
                cleaned["years_in_business"],
                cleaned["ideal_customers"],
                cleaned["differentiator"],
                cleaned["business_goals"],
                cleaned["website_type"],
                cleaned["website_purpose"],
                cleaned["required_pages"],
                cleaned["reference_websites"],
                cleaned["design_style"],
                cleaned["has_brand_identity"],
                cleaned["ecommerce_product_count"],
                cleaned["ecommerce_payment"],
                cleaned["ecommerce_shipping"],
                cleaned["needs_branding"],
                cleaned["project_type"],
                cleaned["redesign_problems"],
                cleaned["has_content"],
                cleaned["content_copywriting_needed"],
                cleaned["has_images"],
                cleaned["needs_copywriting"],
                cleaned["needs_domain_hosting"],
                cleaned["special_features"],
                cleaned["budget_range"],
                cleaned["maintenance_budget"],
                cleaned["maintenance_requirements"],
                cleaned["preferred_start_date"],
                cleaned["expected_completion_date"],
                cleaned["decision_maker"],
                cleaned["communication_method"],
                cleaned["feedback_availability"],
                cleaned["why_our_agency"],
                cleaned["ready_to_start"],
                cleaned["additional_info"],
                cleaned["consent_contacted"],
                now,
                now,
            ),
        )
        submission_id = cursor.lastrowid

        for file_obj, file_size in valid_files:
            orig_name = secure_filename(file_obj.filename) or "asset"
            stored_name = f"{submission_id}_{uuid.uuid4().hex[:8]}_{orig_name}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_name)
            file_obj.save(save_path)
            db.execute(
                """
                INSERT INTO submission_files (submission_id, original_filename, stored_filename, file_size, uploaded_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (submission_id, orig_name, stored_name, file_size, now),
            )

        db.commit()
        session.pop("form_token", None)

        success_url = url_for("submission_success", reference_code=reference_code)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": True, "redirect_url": success_url, "reference_code": reference_code})
        return redirect(success_url)

    @app.route("/success/<reference_code>")
    def submission_success(reference_code):
        db = get_db()
        submission = db.execute(
            "SELECT reference_code, full_name, business_name, website_type, created_at FROM submissions WHERE reference_code = ?",
            (reference_code,),
        ).fetchone()
        if not submission:
            abort(404)
        return render_template("success.html", submission=submission)

    # -------------------- ADMIN ROUTES --------------------

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if session.get("admin_logged_in"):
            return redirect(url_for("admin_dashboard"))

        error = None
        if request.method == "POST":
            if not validate_csrf_token():
                abort(403)
            username = clean_str(request.form.get("username"), 100)
            password = request.form.get("password") or ""
            db = get_db()
            user = db.execute(
                "SELECT id, username, password_hash FROM admin_users WHERE username = ?",
                (username,),
            ).fetchone()

            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["admin_logged_in"] = True
                session["admin_username"] = user["username"]
                session.permanent = True
                next_url = request.args.get("next")
                if next_url and next_url.startswith("/admin"):
                    return redirect(next_url)
                return redirect(url_for("admin_dashboard"))
            error = "Invalid username or password."

        return render_template("admin_login.html", error=error)

    @app.route("/admin/logout", methods=["POST", "GET"])
    def admin_logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("admin_login"))

    def build_filtered_query():
        status_filter = clean_str(request.args.get("status"), 50)
        website_type_filter = clean_str(request.args.get("website_type"), 50)
        budget_filter = clean_str(request.args.get("budget"), 100)
        search_q = clean_str(request.args.get("q"), 150)

        where_clauses = []
        params = []

        if status_filter and status_filter in LEAD_STATUSES:
            where_clauses.append("status = ?")
            params.append(status_filter)

        if website_type_filter and website_type_filter in WEBSITE_TYPES:
            where_clauses.append("website_type = ?")
            params.append(website_type_filter)

        if budget_filter and budget_filter in BUDGET_OPTIONS:
            where_clauses.append("budget_range = ?")
            params.append(budget_filter)

        if search_q:
            like = f"%{search_q}%"
            where_clauses.append(
                "(full_name LIKE ? OR email LIKE ? OR business_name LIKE ? OR location LIKE ? OR reference_code LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        return where_sql, params, {
            "status": status_filter,
            "website_type": website_type_filter,
            "budget": budget_filter,
            "q": search_q,
        }

    @app.route("/admin")
    @login_required
    def admin_dashboard():
        db = get_db()

        # Real KPI counts from SQLite
        stats_row = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'New' THEN 1 ELSE 0 END) AS new_count,
                SUM(CASE WHEN status IN ('Under Review', 'Contacted', 'Qualified', 'Not Qualified', 'Project Accepted') THEN 1 ELSE 0 END) AS reviewed_count,
                SUM(CASE WHEN status IN ('Qualified', 'Project Accepted') THEN 1 ELSE 0 END) AS qualified_count,
                SUM(CASE WHEN status = 'Not Qualified' THEN 1 ELSE 0 END) AS rejected_count
            FROM submissions
            """
        ).fetchone()

        stats = {
            "total": stats_row["total"] or 0,
            "new": stats_row["new_count"] or 0,
            "reviewed": stats_row["reviewed_count"] or 0,
            "qualified": stats_row["qualified_count"] or 0,
            "rejected": stats_row["rejected_count"] or 0,
        }

        where_sql, params, filters = build_filtered_query()
        submissions = db.execute(
            f"""
            SELECT id, reference_code, full_name, email, business_name, website_type,
                   budget_range, project_type, status, created_at
            FROM submissions
            {where_sql}
            ORDER BY id DESC
            """,
            params,
        ).fetchall()

        recent_submissions = db.execute(
            """
            SELECT id, reference_code, full_name, business_name, website_type, budget_range, status, created_at
            FROM submissions
            ORDER BY id DESC
            LIMIT 5
            """
        ).fetchall()

        return render_template(
            "dashboard.html",
            stats=stats,
            submissions=submissions,
            recent_submissions=recent_submissions,
            filters=filters,
            website_types=WEBSITE_TYPES,
            budget_options=BUDGET_OPTIONS,
        )

    @app.route("/admin/submission/<int:submission_id>")
    @login_required
    def submission_details(submission_id):
        db = get_db()
        submission = db.execute(
            "SELECT * FROM submissions WHERE id = ?", (submission_id,)
        ).fetchone()
        if not submission:
            abort(404)

        files = db.execute(
            "SELECT * FROM submission_files WHERE submission_id = ? ORDER BY id ASC",
            (submission_id,),
        ).fetchall()
        notes = db.execute(
            "SELECT * FROM submission_notes WHERE submission_id = ? ORDER BY id DESC",
            (submission_id,),
        ).fetchall()

        return render_template(
            "submission_details.html",
            submission=submission,
            files=files,
            notes=notes,
        )

    @app.route("/admin/submission/<int:submission_id>/status", methods=["POST"])
    @login_required
    def update_submission_status(submission_id):
        if not validate_csrf_token():
            if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"ok": False, "error": "Invalid or expired CSRF token."}), 403
            abort(403)
        new_status = clean_str(
            request.form.get("status") if request.form else (request.get_json(silent=True) or {}).get("status"),
            50,
        )
        if new_status not in LEAD_STATUSES:
            if request.is_json:
                return jsonify({"ok": False, "error": "Invalid status."}), 400
            flash("Invalid lead status selected.", "error")
            return redirect(url_for("submission_details", submission_id=submission_id))

        db = get_db()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        cur = db.execute(
            "UPDATE submissions SET status = ?, updated_at = ? WHERE id = ?",
            (new_status, now, submission_id),
        )
        db.commit()
        if cur.rowcount == 0:
            abort(404)

        if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": True, "status": new_status, "updated_at": now})

        flash(f"Lead status updated to '{new_status}'.", "success")
        return redirect(url_for("submission_details", submission_id=submission_id))

    @app.route("/admin/submission/<int:submission_id>/notes", methods=["POST"])
    @login_required
    def add_submission_note(submission_id):
        if not validate_csrf_token():
            abort(403)
        note_text = clean_str(request.form.get("note"), 2000)
        if not note_text:
            flash("Note cannot be empty.", "error")
            return redirect(url_for("submission_details", submission_id=submission_id))

        db = get_db()
        exists = db.execute(
            "SELECT id FROM submissions WHERE id = ?", (submission_id,)
        ).fetchone()
        if not exists:
            abort(404)

        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        author = session.get("admin_username", "admin")
        db.execute(
            "INSERT INTO submission_notes (submission_id, author, note, created_at) VALUES (?, ?, ?, ?)",
            (submission_id, author, note_text, now),
        )
        db.execute(
            "UPDATE submissions SET updated_at = ? WHERE id = ?",
            (now, submission_id),
        )
        db.commit()
        flash("Internal note added.", "success")
        return redirect(url_for("submission_details", submission_id=submission_id))

    @app.route("/admin/uploads/<path:filename>")
    @login_required
    def download_upload(filename):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename, as_attachment=True)

    @app.route("/admin/export")
    @login_required
    def export_csv():
        db = get_db()
        where_sql, params, _ = build_filtered_query()
        rows = db.execute(
            f"SELECT * FROM submissions {where_sql} ORDER BY id DESC",
            params,
        ).fetchall()

        output = io.StringIO()
        writer = csv.writer(output)

        columns = [
            "id", "reference_code", "status", "created_at",
            "full_name", "email", "phone", "business_name", "current_website", "location",
            "business_description", "years_in_business", "ideal_customers", "differentiator", "business_goals",
            "website_type", "website_purpose", "required_pages", "reference_websites", "design_style", "has_brand_identity",
            "ecommerce_product_count", "ecommerce_payment", "ecommerce_shipping", "needs_branding",
            "project_type", "redesign_problems", "has_content", "content_copywriting_needed",
            "has_images", "needs_copywriting", "needs_domain_hosting", "special_features",
            "budget_range", "maintenance_budget", "maintenance_requirements",
            "preferred_start_date", "expected_completion_date", "decision_maker", "communication_method", "feedback_availability",
            "why_our_agency", "ready_to_start", "additional_info",
        ]
        writer.writerow(columns)
        for row in rows:
            writer.writerow([sanitize_csv_cell(row[col]) for col in columns])

        csv_data = output.getvalue()
        filename = f"client_inquiries_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.errorhandler(403)
    def forbidden_error(error):
        if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": "Forbidden: invalid security token."}), 403
        return "Forbidden: invalid or expired security token. Please go back, refresh, and try again.", 403

    @app.errorhandler(404)
    def not_found_error(error):
        return (
            render_template(
                "index.html",
            )
            if request.path == "/"
            else ("Page not found.", 404)
        )

    @app.errorhandler(413)
    def request_entity_too_large(error):
        flash("Uploaded files exceed the 16 MB total limit.", "error")
        return redirect(url_for("inquiry_form"))

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
