import os
import sqlite3
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from functools import wraps
from pathlib import Path

import requests
from flask import (
    Flask, flash, g, redirect, render_template, request, session, url_for
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "database.db"
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

DISTRICT_COORDS = {
    "Rangamati": {"lat": 22.7324, "lon": 92.2985},
    "Khagrachhari": {"lat": 23.1193, "lon": 91.9847},
    "Bandarban": {"lat": 22.1953, "lon": 92.2184},
}

DISTRICT_AREAS = {
    "Rangamati": [
        "All Areas", "Rangamati Sadar", "Kaptai", "Baghaichhari", "Barkal",
        "Juraichhari", "Langadu", "Naniarchar", "Rajasthali", "Belaichhari"
    ],
    "Khagrachhari": [
        "All Areas", "Khagrachhari Sadar", "Dighinala", "Panchhari", "Matiranga",
        "Ramgarh", "Mahalchhari", "Manikchhari", "Lakshmichhari"
    ],
    "Bandarban": [
        "All Areas", "Bandarban Sadar", "Lama", "Ali Kadam", "Naikhongchhari",
        "Rowangchhari", "Ruma", "Thanchi"
    ],
}

DISASTER_TYPES = {
    "Weather": [
        "Heavy Rainfall", "Landslide Warning", "Flood Warning", "Storm Warning",
        "Thunderstorm", "Cyclone Warning", "Extreme Heat", "Cold Wave"
    ],
    "Fire Service": [
        "Fire Accident", "Building Collapse", "Rescue Emergency", "Landslide Rescue",
        "Road Accident Emergency", "Gas Leakage", "Earthquake Damage Report"
    ],
}

WEATHER_RELATED = set(DISASTER_TYPES["Weather"])
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "pdf", "doc", "docx"}


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_one(query, params=()):
    return get_db().execute(query, params).fetchone()


def query_all(query, params=()):
    return get_db().execute(query, params).fetchall()


def execute(query, params=()):
    db = get_db()
    cursor = db.execute(query, params)
    db.commit()
    return cursor


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def current_user():
    if session.get("account_kind") == "user" and session.get("user_id"):
        return query_one("SELECT * FROM users WHERE id = ?", (session["user_id"],))
    return None


def current_authority():
    if session.get("account_kind") == "authority" and session.get("authority_id"):
        return query_one("SELECT * FROM authorities WHERE id = ?", (session["authority_id"],))
    return None


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("account_kind"):
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = current_user()
        if not user or user["role"] != "admin":
            flash("Admin access required.", "danger")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def user_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        user = current_user()
        if not user or user["role"] != "user":
            flash("User access required.", "danger")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def authority_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        authority = current_authority()
        if not authority:
            flash("Authority access required.", "danger")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


@app.context_processor
def inject_globals():
    return {
        "session_user": current_user(),
        "session_authority": current_authority(),
        "district_areas": DISTRICT_AREAS,
        "disaster_types": DISASTER_TYPES,
    }


def weather_code_description(code):
    descriptions = {
        0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
        45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Moderate drizzle",
        55: "Dense drizzle", 61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
        71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow", 80: "Rain showers",
        81: "Moderate rain showers", 82: "Violent rain showers", 95: "Thunderstorm",
        96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
    }
    return descriptions.get(code, "Unknown weather condition")


def get_weather_by_district(district):
    coords = DISTRICT_COORDS.get(district)
    if not coords:
        return {"error": "Unknown district"}

    params = {
        "latitude": coords["lat"],
        "longitude": coords["lon"],
        "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,weather_code",
        "timezone": "Asia/Dhaka",
    }

    try:
        response = requests.get("https://api.open-meteo.com/v1/forecast", params=params, timeout=8)
        response.raise_for_status()
        data = response.json()
        current = data.get("current", {})
        code = current.get("weather_code")
        return {
            "temperature": current.get("temperature_2m"),
            "pressure": current.get("surface_pressure"),
            "humidity": current.get("relative_humidity_2m"),
            "wind_speed": current.get("wind_speed_10m"),
            "condition": weather_code_description(code),
            "checked_at": now_text(),
        }
    except Exception as exc:
        return {
            "error": "Weather data could not be loaded. Check internet connection or API availability.",
            "details": str(exc),
        }


def build_admin_checks(alert, authority, weather):
    checks = []
    checks.append({
        "title": "Verified Authority",
        "status": authority["verification_status"] == "Verified",
        "details": f"{authority['org_name']} status: {authority['verification_status']}",
    })
    checks.append({
        "title": "Area Jurisdiction Match",
        "status": alert["district"] == authority["district"],
        "details": f"Authority district: {authority['district']}; Alert district: {alert['district']}",
    })
    allowed_types = DISASTER_TYPES.get(authority["authority_type"], [])
    checks.append({
        "title": "Disaster Type Match",
        "status": alert["disaster_type"] in allowed_types,
        "details": f"{authority['authority_type']} authority submitted: {alert['disaster_type']}",
    })
    checks.append({
        "title": "Evidence / Report Available",
        "status": bool(alert["evidence_text"] or alert["evidence_file"]),
        "details": "Text report or attachment is available." if (alert["evidence_text"] or alert["evidence_file"]) else "No evidence/report was attached.",
    })
    checks.append({
        "title": "Emergency Instruction Available",
        "status": bool(alert["safety_instruction"] and alert["emergency_contact"]),
        "details": "Safety instruction and emergency contact are provided." if (alert["safety_instruction"] and alert["emergency_contact"]) else "Safety instruction or emergency contact is missing.",
    })

    weather_ok = False
    weather_details = "Weather data is mainly supportive for weather-related alerts."
    if alert["disaster_type"] in WEATHER_RELATED and not weather.get("error"):
        humidity = weather.get("humidity") or 0
        condition = (weather.get("condition") or "").lower()
        wind = weather.get("wind_speed") or 0
        pressure = weather.get("pressure") or 0
        weather_ok = (
            humidity >= 80 or "rain" in condition or "thunder" in condition or wind >= 25 or pressure <= 1005
        )
        weather_details = (
            f"Temperature: {weather.get('temperature')}°C, Pressure: {pressure} hPa, "
            f"Humidity: {humidity}%, Wind: {wind} km/h, Condition: {weather.get('condition')}"
        )
    elif weather.get("error"):
        weather_details = weather.get("error")

    checks.append({
        "title": "Weather Verification Support",
        "status": weather_ok if alert["disaster_type"] in WEATHER_RELATED else None,
        "details": weather_details,
    })
    return checks


def send_alert_email(user, alert):
    subject = f"Disaster Alert: {alert['title']}"
    body = f"""Dear {user['name']},

A disaster alert has been approved for your area.

Title: {alert['title']}
Disaster Type: {alert['disaster_type']}
District: {alert['district']}
Area: {alert['area']}
Severity: {alert['severity']}

Description:
{alert['description']}

Safety Instruction:
{alert['safety_instruction']}

Emergency Contact: {alert['emergency_contact']}

Please stay alert and follow official safety instructions.

CHT Disaster Alert System
"""

    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    smtp_from = os.environ.get("SMTP_FROM", smtp_user or "noreply@cht-alert.local")

    if not smtp_host or not smtp_user or not smtp_password:
        return "Simulated", "SMTP not configured. Email saved as simulated log."

    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = user["email"]
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.sendmail(smtp_from, [user["email"]], msg.as_string())
        return "Sent", "Email sent successfully."
    except Exception as exc:
        return "Failed", str(exc)


def notify_users_for_alert(alert):
    if alert["area"] and alert["area"] != "All Areas":
        users = query_all(
            "SELECT * FROM users WHERE role = 'user' AND district = ? AND area = ?",
            (alert["district"], alert["area"]),
        )
    else:
        users = query_all(
            "SELECT * FROM users WHERE role = 'user' AND district = ?",
            (alert["district"],),
        )

    count = 0
    for user in users:
        status, message = send_alert_email(user, alert)
        execute(
            """
            INSERT INTO email_logs (alert_id, user_id, email, status, message, sent_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (alert["id"], user["id"], user["email"], status, message, now_text()),
        )
        count += 1
    return count


def init_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
            district TEXT,
            area TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS authorities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            org_name TEXT NOT NULL,
            authority_type TEXT NOT NULL CHECK(authority_type IN ('Weather', 'Fire Service')),
            district TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            phone TEXT,
            password TEXT NOT NULL,
            verification_status TEXT NOT NULL DEFAULT 'Verified',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            authority_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            disaster_type TEXT NOT NULL,
            district TEXT NOT NULL,
            area TEXT NOT NULL,
            severity TEXT NOT NULL CHECK(severity IN ('Low', 'Medium', 'High', 'Critical')),
            description TEXT NOT NULL,
            safety_instruction TEXT NOT NULL,
            emergency_contact TEXT NOT NULL,
            evidence_text TEXT,
            evidence_file TEXT,
            status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Rejected')),
            rejection_reason TEXT,
            created_at TEXT NOT NULL,
            approved_by INTEGER,
            approved_at TEXT,
            weather_temperature REAL,
            weather_pressure REAL,
            weather_humidity REAL,
            weather_wind_speed REAL,
            weather_condition TEXT,
            weather_checked_at TEXT,
            FOREIGN KEY (authority_id) REFERENCES authorities(id),
            FOREIGN KEY (approved_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS email_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            status TEXT NOT NULL,
            message TEXT,
            sent_at TEXT NOT NULL,
            FOREIGN KEY (alert_id) REFERENCES alerts(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        """
    )

    user_count = db.execute("SELECT COUNT(*) AS total FROM users").fetchone()["total"]
    if user_count == 0:
        db.execute(
            "INSERT INTO users (name, email, phone, password, role, district, area, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("System Admin", "admin@chtalert.com", "01700000000", generate_password_hash("admin123"), "admin", None, None, now_text()),
        )
        demo_users = [
            ("Rangamati Demo User", "user.rangamati@gmail.com", "01711111111", "Rangamati", "Rangamati Sadar"),
            ("Khagrachhari Demo User", "user.khagrachhari@gmail.com", "01722222222", "Khagrachhari", "Khagrachhari Sadar"),
            ("Bandarban Demo User", "user.bandarban@gmail.com", "01733333333", "Bandarban", "Bandarban Sadar"),
        ]
        for name, email, phone, district, area in demo_users:
            db.execute(
                "INSERT INTO users (name, email, phone, password, role, district, area, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (name, email, phone, generate_password_hash("user123"), "user", district, area, now_text()),
            )

    authority_count = db.execute("SELECT COUNT(*) AS total FROM authorities").fetchone()["total"]
    if authority_count == 0:
        authorities = [
            ("Rangamati Abahawa Odhidoptor", "Weather", "Rangamati", "rangamati.weather@chtalert.com", "0351-000001"),
            ("Rangamati Fire Service", "Fire Service", "Rangamati", "rangamati.fire@chtalert.com", "0351-000002"),
            ("Khagrachhari Abahawa Odhidoptor", "Weather", "Khagrachhari", "khagrachhari.weather@chtalert.com", "0371-000001"),
            ("Khagrachhari Fire Service", "Fire Service", "Khagrachhari", "khagrachhari.fire@chtalert.com", "0371-000002"),
            ("Bandarban Abahawa Odhidoptor", "Weather", "Bandarban", "bandarban.weather@chtalert.com", "0361-000001"),
            ("Bandarban Fire Service", "Fire Service", "Bandarban", "bandarban.fire@chtalert.com", "0361-000002"),
        ]
        for org_name, authority_type, district, email, phone in authorities:
            db.execute(
                """
                INSERT INTO authorities (org_name, authority_type, district, email, phone, password, verification_status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'Verified', ?)
                """,
                (org_name, authority_type, district, email, phone, generate_password_hash("authority123"), now_text()),
            )

    db.commit()
    db.close()


@app.route("/")
def index():
    recent_alerts = query_all(
        """
        SELECT alerts.*, authorities.org_name
        FROM alerts
        JOIN authorities ON alerts.authority_id = authorities.id
        WHERE alerts.status = 'Approved'
        ORDER BY alerts.approved_at DESC
        LIMIT 6
        """
    )
    return render_template("index.html", recent_alerts=recent_alerts)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        district = request.form.get("district", "").strip()
        area = request.form.get("area", "").strip()

        if not all([name, email, password, district, area]):
            flash("Please fill all required fields.", "danger")
            return redirect(url_for("register"))

        if query_one("SELECT id FROM users WHERE email = ?", (email,)):
            flash("Email already exists.", "danger")
            return redirect(url_for("register"))

        execute(
            """
            INSERT INTO users (name, email, phone, password, role, district, area, created_at)
            VALUES (?, ?, ?, ?, 'user', ?, ?, ?)
            """,
            (name, email, phone, generate_password_hash(password), district, area, now_text()),
        )
        flash("Registration successful. Please login.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        account_type = request.form.get("account_type", "user")
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if account_type == "authority":
            authority = query_one("SELECT * FROM authorities WHERE email = ?", (email,))
            if authority and check_password_hash(authority["password"], password):
                session.clear()
                session["account_kind"] = "authority"
                session["authority_id"] = authority["id"]
                flash("Authority login successful.", "success")
                return redirect(url_for("authority_dashboard"))
            flash("Invalid authority email or password.", "danger")
            return redirect(url_for("login"))

        user = query_one("SELECT * FROM users WHERE email = ?", (email,))
        if user and check_password_hash(user["password"], password):
            session.clear()
            session["account_kind"] = "user"
            session["user_id"] = user["id"]
            flash("Login successful.", "success")
            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("user_dashboard"))

        flash("Invalid email or password.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("index"))


@app.route("/user/dashboard")
@user_required
def user_dashboard():
    user = current_user()
    alerts = query_all(
        """
        SELECT alerts.*, authorities.org_name, authorities.authority_type
        FROM alerts
        JOIN authorities ON alerts.authority_id = authorities.id
        WHERE alerts.status = 'Approved'
          AND alerts.district = ?
          AND (alerts.area = 'All Areas' OR alerts.area = ?)
        ORDER BY alerts.approved_at DESC
        """,
        (user["district"], user["area"]),
    )
    return render_template("user_dashboard.html", alerts=alerts)


@app.route("/authority/dashboard")
@authority_required
def authority_dashboard():
    authority = current_authority()
    alerts = query_all(
        "SELECT * FROM alerts WHERE authority_id = ? ORDER BY created_at DESC",
        (authority["id"],),
    )
    return render_template("authority_dashboard.html", alerts=alerts, authority=authority)


@app.route("/authority/create-alert", methods=["GET", "POST"])
@authority_required
def create_alert():
    authority = current_authority()
    allowed_types = DISASTER_TYPES.get(authority["authority_type"], [])
    areas = DISTRICT_AREAS.get(authority["district"], ["All Areas"])

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        disaster_type = request.form.get("disaster_type", "").strip()
        area = request.form.get("area", "").strip()
        severity = request.form.get("severity", "").strip()
        description = request.form.get("description", "").strip()
        safety_instruction = request.form.get("safety_instruction", "").strip()
        emergency_contact = request.form.get("emergency_contact", "").strip()
        evidence_text = request.form.get("evidence_text", "").strip()
        evidence_file = None

        if disaster_type not in allowed_types:
            flash("Selected disaster type is not allowed for this authority type.", "danger")
            return redirect(url_for("create_alert"))

        if area not in areas:
            flash("Selected area is outside this authority district.", "danger")
            return redirect(url_for("create_alert"))

        file = request.files.get("evidence_file")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Only png, jpg, jpeg, pdf, doc, docx files are allowed.", "danger")
                return redirect(url_for("create_alert"))
            filename = secure_filename(f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
            file.save(UPLOAD_FOLDER / filename)
            evidence_file = filename

        if not all([title, disaster_type, area, severity, description, safety_instruction, emergency_contact]):
            flash("Please fill all required fields.", "danger")
            return redirect(url_for("create_alert"))

        execute(
            """
            INSERT INTO alerts
            (authority_id, title, disaster_type, district, area, severity, description,
             safety_instruction, emergency_contact, evidence_text, evidence_file, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)
            """,
            (
                authority["id"], title, disaster_type, authority["district"], area, severity,
                description, safety_instruction, emergency_contact, evidence_text, evidence_file, now_text()
            ),
        )
        flash("Disaster alert submitted to admin for verification.", "success")
        return redirect(url_for("authority_dashboard"))

    return render_template("create_alert.html", authority=authority, allowed_types=allowed_types, areas=areas)


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    stats = {
        "pending": query_one("SELECT COUNT(*) AS c FROM alerts WHERE status = 'Pending'")["c"],
        "approved": query_one("SELECT COUNT(*) AS c FROM alerts WHERE status = 'Approved'")["c"],
        "rejected": query_one("SELECT COUNT(*) AS c FROM alerts WHERE status = 'Rejected'")["c"],
        "users": query_one("SELECT COUNT(*) AS c FROM users WHERE role = 'user'")["c"],
        "authorities": query_one("SELECT COUNT(*) AS c FROM authorities")["c"],
    }
    pending_alerts = query_all(
        """
        SELECT alerts.*, authorities.org_name, authorities.authority_type, authorities.verification_status
        FROM alerts
        JOIN authorities ON alerts.authority_id = authorities.id
        WHERE alerts.status = 'Pending'
        ORDER BY alerts.created_at DESC
        """
    )
    recent_alerts = query_all(
        """
        SELECT alerts.*, authorities.org_name, authorities.authority_type
        FROM alerts
        JOIN authorities ON alerts.authority_id = authorities.id
        ORDER BY alerts.created_at DESC
        LIMIT 8
        """
    )
    return render_template("admin_dashboard.html", stats=stats, pending_alerts=pending_alerts, recent_alerts=recent_alerts)


@app.route("/admin/alerts/<int:alert_id>")
@admin_required
def admin_alert_details(alert_id):
    alert = query_one(
        """
        SELECT alerts.*, authorities.org_name, authorities.authority_type,
               authorities.district AS authority_district, authorities.verification_status,
               authorities.phone AS authority_phone, authorities.email AS authority_email
        FROM alerts
        JOIN authorities ON alerts.authority_id = authorities.id
        WHERE alerts.id = ?
        """,
        (alert_id,),
    )
    if not alert:
        flash("Alert not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    authority = query_one("SELECT * FROM authorities WHERE id = ?", (alert["authority_id"],))
    weather = get_weather_by_district(alert["district"])
    checks = build_admin_checks(alert, authority, weather)
    return render_template("admin_alert_details.html", alert=alert, weather=weather, checks=checks)


@app.route("/admin/alerts/<int:alert_id>/approve", methods=["POST"])
@admin_required
def approve_alert(alert_id):
    user = current_user()
    alert = query_one("SELECT * FROM alerts WHERE id = ?", (alert_id,))
    if not alert or alert["status"] != "Pending":
        flash("Only pending alerts can be approved.", "warning")
        return redirect(url_for("admin_dashboard"))

    weather = get_weather_by_district(alert["district"])
    execute(
        """
        UPDATE alerts
        SET status = 'Approved', approved_by = ?, approved_at = ?,
            weather_temperature = ?, weather_pressure = ?, weather_humidity = ?,
            weather_wind_speed = ?, weather_condition = ?, weather_checked_at = ?
        WHERE id = ?
        """,
        (
            user["id"], now_text(), weather.get("temperature"), weather.get("pressure"),
            weather.get("humidity"), weather.get("wind_speed"), weather.get("condition"),
            weather.get("checked_at"), alert_id
        ),
    )
    updated_alert = query_one("SELECT * FROM alerts WHERE id = ?", (alert_id,))
    email_count = notify_users_for_alert(updated_alert)
    flash(f"Alert approved. Notification email processed for {email_count} user(s).", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/alerts/<int:alert_id>/reject", methods=["POST"])
@admin_required
def reject_alert(alert_id):
    reason = request.form.get("rejection_reason", "").strip()
    if not reason:
        flash("Rejection reason is required.", "danger")
        return redirect(url_for("admin_alert_details", alert_id=alert_id))
    execute(
        "UPDATE alerts SET status = 'Rejected', rejection_reason = ? WHERE id = ? AND status = 'Pending'",
        (reason, alert_id),
    )
    flash("Alert rejected with reason.", "info")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/authorities")
@admin_required
def admin_authorities():
    authorities = query_all("SELECT * FROM authorities ORDER BY district, authority_type")
    return render_template("admin_authorities.html", authorities=authorities)


@app.route("/admin/authorities/<int:authority_id>/toggle", methods=["POST"])
@admin_required
def toggle_authority(authority_id):
    authority = query_one("SELECT * FROM authorities WHERE id = ?", (authority_id,))
    if not authority:
        flash("Authority not found.", "danger")
        return redirect(url_for("admin_authorities"))
    new_status = "Unverified" if authority["verification_status"] == "Verified" else "Verified"
    execute("UPDATE authorities SET verification_status = ? WHERE id = ?", (new_status, authority_id))
    flash(f"Authority status changed to {new_status}.", "success")
    return redirect(url_for("admin_authorities"))


@app.route("/admin/users")
@admin_required
def admin_users():
    users = query_all("SELECT * FROM users WHERE role = 'user' ORDER BY district, area, name")
    return render_template("admin_users.html", users=users)


@app.route("/admin/email-logs")
@admin_required
def email_logs():
    logs = query_all(
        """
        SELECT email_logs.*, alerts.title, users.name
        FROM email_logs
        JOIN alerts ON email_logs.alert_id = alerts.id
        JOIN users ON email_logs.user_id = users.id
        ORDER BY email_logs.sent_at DESC
        LIMIT 100
        """
    )
    return render_template("email_logs.html", logs=logs)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
