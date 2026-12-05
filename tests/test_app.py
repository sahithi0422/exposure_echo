"""
ExposureEcho automated tests.

Run with:
    python -m pytest -q

The Gemini API is always mocked, so no real API key is required.
"""

import io
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PIL import Image
from werkzeug.security import check_password_hash, generate_password_hash

from app import create_app
from database.database import get_db
from services import ai_service
from services.fallback_classifier import classify_report as keyword_classify
from services.hotspot_service import find_hotspots, haversine_m

CITIZEN = {
    "name": "Test Citizen",
    "email": "citizen@example.com",
    "password": "Password123!",
}
ADMIN = {
    "name": "Test Admin",
    "email": "admin@example.com",
    "password": "AdminPass123!",
}


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture()
def app(tmp_path):
    application = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "test-secret-key",
            "DATABASE": str(tmp_path / "test.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "GEMINI_API_KEY": "",
            "GEMINI_MODEL": "gemini-test-model",
            "HOTSPOT_RADIUS_M": 500,
            "HOTSPOT_TIME_WINDOW_DAYS": 7,
            "HOTSPOT_MIN_REPORTS": 3,
            "HOTSPOT_MIN_CONTRIBUTORS": 2,
        }
    )
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def db(app):
    with app.app_context():
        yield get_db()


def register(client, name=CITIZEN["name"], email=CITIZEN["email"], password=CITIZEN["password"]):
    return client.post(
        "/register",
        data={
            "name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )


def login(client, email=CITIZEN["email"], password=CITIZEN["password"]):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def logout(client):
    return client.post("/logout", follow_redirects=True)


def create_admin(app, email=ADMIN["email"], password=ADMIN["password"]):
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'admin')",
            (ADMIN["name"], email, generate_password_hash(password)),
        )
        db.commit()


def submit_report(client, lat="12.9716", lng="77.5946", description=None):
    description = description or (
        "Thick smoke is coming from several vehicles parked near the main road every morning."
    )
    return client.post(
        "/report/new",
        data={
            "description": description,
            "category": "",
            "latitude": lat,
            "longitude": lng,
        },
        follow_redirects=True,
    )


def make_png_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (12, 12), (30, 90, 50)).save(buffer, format="PNG")
    buffer.seek(0)
    return buffer


def fake_gemini_result(description, api_key="", model="", timeout_ms=0):
    return {
        "category": "Air Pollution",
        "summary": "Mock Gemini summary of smoke near a road.",
        "keywords": ["smoke", "vehicles", "road"],
        "source": "Gemini AI",
    }


# ---------------------------------------------------------------------------
# Startup, database and homepage
# ---------------------------------------------------------------------------


def test_database_tables_are_created(app, db):
    tables = {
        row["name"]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    assert "users" in tables
    assert "reports" in tables

    columns = {row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()}
    assert {"user_id", "name", "email", "password_hash", "role", "created_at"} <= columns


def test_homepage_and_map_load(client):
    assert client.get("/").status_code == 200
    assert client.get("/map").status_code == 200
    assert client.get("/api/reports").status_code == 200
    assert client.get("/api/hotspots").status_code == 200


# ---------------------------------------------------------------------------
# Registration, login, logout, hashing and role rules
# ---------------------------------------------------------------------------


def test_register_hashes_password_and_forces_citizen_role(app, client, db):
    response = register(client)
    assert response.status_code == 200
    assert b"Account created successfully" in response.data

    user = db.execute("SELECT * FROM users WHERE email = ?", (CITIZEN["email"],)).fetchone()
    assert user is not None
    assert user["password_hash"] != CITIZEN["password"]
    assert check_password_hash(user["password_hash"], CITIZEN["password"])
    assert user["role"] == "citizen"


def test_public_registration_cannot_create_admin(app, client, db):
    response = client.post(
        "/register",
        data={
            "name": "Sneaky User",
            "email": "sneaky@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "admin",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    user = db.execute("SELECT role FROM users WHERE email = ?", ("sneaky@example.com",)).fetchone()
    assert user["role"] == "citizen"


def test_duplicate_email_rejected(client):
    register(client)
    response = register(client, name="Someone Else")
    assert b"already exists" in response.data


def test_registration_validation(client):
    response = client.post(
        "/register",
        data={
            "name": "",
            "email": "not-an-email",
            "password": "short",
            "confirm_password": "different",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"field-error" in response.data


def test_login_logout_and_protected_page(client):
    register(client)

    failed = client.post(
        "/login",
        data={"email": CITIZEN["email"], "password": "wrong-password"},
        follow_redirects=True,
    )
    assert b"Incorrect email or password" in failed.data

    success = login(client)
    assert success.status_code == 302
    assert "/dashboard" in success.headers["Location"]

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert b"Welcome back" in dashboard.data

    logout(client)
    protected = client.get("/dashboard", follow_redirects=False)
    assert protected.status_code == 302
    assert "/login" in protected.headers["Location"]


# ---------------------------------------------------------------------------
# Report submission and storage
# ---------------------------------------------------------------------------


def test_report_submission_uses_ai_and_stores_report(app, client, db, monkeypatch):
    register(client)
    login(client)
    monkeypatch.setattr(ai_service, "classify_report", fake_gemini_result)

    response = submit_report(client)
    assert response.status_code == 200
    assert b"Report submitted successfully" in response.data

    report = db.execute("SELECT * FROM reports").fetchone()
    assert report is not None
    assert report["category"] == "Air Pollution"
    assert report["classification_source"] == "Gemini AI"
    assert report["status"] == "Pending"
    assert report["ai_summary"].startswith("Mock Gemini summary")
    assert "smoke" in report["ai_keywords"]
    assert report["latitude"] == pytest.approx(12.9716)


def test_report_submission_without_ai_falls_back(client, db):
    register(client)
    login(client)
    response = submit_report(
        client,
        description="A loud generator runs all night and makes it hard to sleep. The noise is unbearable.",
    )
    assert response.status_code == 200
    report = db.execute("SELECT * FROM reports").fetchone()
    assert report["category"] == "Noise Pollution"
    assert report["classification_source"] == "Keyword Fallback"


def test_invalid_coordinates_are_rejected(client, db):
    register(client)
    login(client)
    response = submit_report(client, lat="999", lng="888")
    assert response.status_code == 200
    assert b"field-error" in response.data
    assert db.execute("SELECT COUNT(*) AS c FROM reports").fetchone()["c"] == 0


def test_valid_image_upload_is_stored(app, client, db):
    register(client)
    login(client)
    response = client.post(
        "/report/new",
        data={
            "description": "Garbage is dumped near the park and plastic is spreading on the road.",
            "category": "",
            "latitude": "12.9720",
            "longitude": "77.5950",
            "image": (make_png_bytes(), "evidence.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    report = db.execute("SELECT * FROM reports").fetchone()
    assert report["image_filename"]
    assert report["image_filename"].endswith(".png")
    stored_file = Path(app.config["UPLOAD_FOLDER"]) / report["image_filename"]
    assert stored_file.is_file()
    assert stored_file.stat().st_size > 0


def test_executable_extension_is_rejected(client, db):
    register(client)
    login(client)
    response = client.post(
        "/report/new",
        data={
            "description": "There is a lot of smoke coming from vehicles near the main road.",
            "category": "",
            "latitude": "12.9716",
            "longitude": "77.5946",
            "image": (io.BytesIO(b"MZ fake executable"), "malware.exe"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Only JPG, PNG or WEBP images are allowed" in response.data
    assert db.execute("SELECT COUNT(*) AS c FROM reports").fetchone()["c"] == 0


def test_disguised_non_image_is_rejected(client, db):
    register(client)
    login(client)
    response = client.post(
        "/report/new",
        data={
            "description": "Thick dust is blowing from a construction site into nearby homes.",
            "category": "",
            "latitude": "12.9716",
            "longitude": "77.5946",
            "image": (io.BytesIO(b"this is not a real png"), "fake.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"not a valid image" in response.data
    assert db.execute("SELECT COUNT(*) AS c FROM reports").fetchone()["c"] == 0


def test_oversized_upload_is_rejected(client):
    register(client)
    login(client)
    big = io.BytesIO(b"0" * (5 * 1024 * 1024 + 2048))
    response = client.post(
        "/report/new",
        data={
            "description": "Smoke from vehicles near the main road is very thick today.",
            "category": "",
            "latitude": "12.9716",
            "longitude": "77.5946",
            "image": (big, "huge.png"),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 413


# ---------------------------------------------------------------------------
# Ownership and admin authorisation
# ---------------------------------------------------------------------------


def test_citizen_cannot_view_another_citizens_report(app, client):
    register(client)
    login(client)
    submit_report(client)
    with app.app_context():
        db = get_db()
        report_id = db.execute("SELECT report_id FROM reports").fetchone()["report_id"]

    logout(client)
    register(client, name="Second Citizen", email="second@example.com")
    login(client, email="second@example.com")

    response = client.get(f"/reports/{report_id}")
    assert response.status_code == 403


def test_citizen_cannot_access_admin_pages(client):
    register(client)
    login(client)
    assert client.get("/admin").status_code == 403
    assert client.get("/admin/reports").status_code == 403


def test_admin_can_view_reports_and_update_status(app, client, db):
    register(client, name="Report Owner", email="owner@example.com")
    login(client, email="owner@example.com")
    submit_report(client)
    logout(client)

    create_admin(app)
    login(client, email=ADMIN["email"], password=ADMIN["password"])
    assert client.get("/admin").status_code == 200
    assert client.get("/admin/reports").status_code == 200

    report_id = db.execute("SELECT report_id FROM reports").fetchone()["report_id"]
    response = client.post(
        f"/admin/reports/{report_id}/status",
        data={"status": "Resolved"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"status updated" in response.data

    updated = db.execute(
        "SELECT status FROM reports WHERE report_id = ?", (report_id,)
    ).fetchone()
    assert updated["status"] == "Resolved"


# ---------------------------------------------------------------------------
# Keyword fallback and Gemini service
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("There is a lot of smoke coming from vehicles near the main road.", "Air Pollution"),
        ("Sewage is flowing into the lake behind our street.", "Water Pollution"),
        ("Loud construction noise continues late into the night.", "Noise Pollution"),
        ("Cement dust is blowing from the construction site into homes.", "Dust Pollution"),
        ("Garbage and plastic are dumped on the footpath.", "Waste Dumping"),
        ("A strange smell is present near the park.", "Other"),
    ],
)
def test_keyword_fallback_categories(text, expected):
    result = keyword_classify(text)
    assert result["category"] == expected
    assert result["source"] == "Keyword Fallback"
    assert result["summary"]
    assert result["keywords"]


def test_ai_service_without_key_uses_fallback():
    result = ai_service.classify_report(
        "Smoke and exhaust fumes are coming from vehicles.", api_key=""
    )
    assert result["source"] == "Keyword Fallback"
    assert result["category"] == "Air Pollution"


def test_ai_service_uses_valid_gemini_json(monkeypatch):
    def fake_call(description, api_key, model, timeout_ms=15000):
        return '```json\n{"category": "Dust Pollution", "summary": "Mock dust summary.", "keywords": ["dust", "cement"]}\n```'

    monkeypatch.setattr(ai_service, "_call_gemini", fake_call)
    result = ai_service.classify_report(
        "Cement dust is blowing everywhere.", api_key="fake-key", model="gemini-test"
    )
    assert result["source"] == "Gemini AI"
    assert result["category"] == "Dust Pollution"
    assert result["keywords"] == ["dust", "cement"]


def test_ai_service_invalid_category_falls_back(monkeypatch):
    def fake_call(description, api_key, model, timeout_ms=15000):
        return '{"category": "Alien Radiation", "summary": "Nope", "keywords": ["x"]}'

    monkeypatch.setattr(ai_service, "_call_gemini", fake_call)
    result = ai_service.classify_report(
        "Smoke from a burning pile behind the market.", api_key="fake-key", model="gemini-test"
    )
    assert result["source"] == "Keyword Fallback"


def test_ai_service_exception_falls_back(monkeypatch):
    def exploding_call(description, api_key, model, timeout_ms=15000):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr(ai_service, "_call_gemini", exploding_call)
    result = ai_service.classify_report(
        "Garbage is piling up near the school.", api_key="fake-key", model="gemini-test"
    )
    assert result["source"] == "Keyword Fallback"
    assert result["category"] == "Waste Dumping"


# ---------------------------------------------------------------------------
# Hotspot algorithm
# ---------------------------------------------------------------------------


def test_haversine_known_distance():
    # Bengaluru city centre to Chennai city centre is about 290 km.
    distance = haversine_m(12.9716, 77.5946, 13.0827, 80.2707)
    assert 285_000 < distance < 295_000


def test_hotspot_detection_with_nearby_reports():
    now = datetime.now(timezone.utc)
    reports = [
        {
            "report_id": 1,
            "user_id": 1,
            "category": "Air Pollution",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "created_at": (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
        },
        {
            "report_id": 2,
            "user_id": 2,
            "category": "Dust Pollution",
            "latitude": 12.9720,
            "longitude": 77.5950,
            "created_at": (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
        },
        {
            "report_id": 3,
            "user_id": 3,
            "category": "Noise Pollution",
            "latitude": 12.9712,
            "longitude": 77.5940,
            "created_at": (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"),
        },
    ]
    hotspots = find_hotspots(reports, radius_m=500, window_days=7, min_reports=3, min_contributors=2)
    assert len(hotspots) == 1
    assert hotspots[0]["report_count"] == 3
    assert hotspots[0]["contributor_count"] == 3
    assert "further investigation" in hotspots[0]["label"].lower()
    assert not any("user_id" in spot for spot in hotspots)


def test_no_hotspot_when_reports_are_far_apart_or_too_few():
    now = datetime.now(timezone.utc)
    far_reports = [
        {
            "report_id": 1,
            "user_id": 1,
            "category": "Air Pollution",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "created_at": (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
        },
        {
            "report_id": 2,
            "user_id": 2,
            "category": "Water Pollution",
            "latitude": 13.0827,
            "longitude": 80.2707,
            "created_at": (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
        },
        {
            "report_id": 3,
            "user_id": 3,
            "category": "Noise Pollution",
            "latitude": 19.0760,
            "longitude": 72.8777,
            "created_at": (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),
        },
    ]
    assert find_hotspots(far_reports) == []


def test_single_contributor_does_not_create_hotspot():
    now = datetime.now(timezone.utc)
    reports = [
        {
            "report_id": index,
            "user_id": 1,
            "category": "Air Pollution",
            "latitude": 12.9716 + index * 0.0001,
            "longitude": 77.5946,
            "created_at": (now - timedelta(hours=index)).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for index in range(1, 4)
    ]
    assert find_hotspots(reports, min_reports=3, min_contributors=2) == []


# ---------------------------------------------------------------------------
# Public API privacy and hotspot API
# ---------------------------------------------------------------------------


def test_public_reports_api_excludes_private_fields_and_rounds_coordinates(client, monkeypatch):
    register(client)
    login(client)
    monkeypatch.setattr(ai_service, "classify_report", fake_gemini_result)
    submit_report(client, lat="12.97161", lng="77.59461")

    response = client.get("/api/reports")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["count"] == 1
    report = payload["reports"][0]

    assert set(report.keys()) == {
        "report_id",
        "category",
        "description",
        "latitude",
        "longitude",
        "status",
        "is_demo",
        "created_at",
    }
    assert report["latitude"] == 12.972
    assert report["longitude"] == 77.595
    assert "citizen@example.com" not in response.get_data(as_text=True)
    assert "Test Citizen" not in response.get_data(as_text=True)
    assert "user_id" not in response.get_data(as_text=True)


def test_hotspot_api_after_seeding(app, client):
    runner = app.test_cli_runner()
    first = runner.invoke(args=["seed-demo"])
    assert first.exit_code == 0
    assert "Inserted 8 synthetic reports" in first.output

    second = runner.invoke(args=["seed-demo"])
    assert second.exit_code == 0
    assert "already present" in second.output

    with app.app_context():
        db = get_db()
        total = db.execute("SELECT COUNT(*) AS c FROM reports").fetchone()["c"]
        demo_total = db.execute("SELECT COUNT(*) AS c FROM reports WHERE is_demo = 1").fetchone()["c"]
    assert total == 8
    assert demo_total == 8

    response = client.get("/api/hotspots")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["count"] >= 1
    assert payload["hotspots"][0]["report_count"] >= 3
    assert "further investigation" in payload["hotspots"][0]["label"].lower()
    assert "user_id" not in response.get_data(as_text=True)
    assert "submitter" not in response.get_data(as_text=True)


def test_seed_demo_reports_are_marked_synthetic(app, client):
    runner = app.test_cli_runner()
    runner.invoke(args=["seed-demo"])
    with app.app_context():
        db = get_db()
        rows = db.execute("SELECT description, classification_source, is_demo FROM reports").fetchall()
    assert rows
    assert all(row["is_demo"] == 1 for row in rows)
    assert all("[SYNTHETIC DEMO DATA]" in row["description"] for row in rows)
    assert all(row["classification_source"] == "Synthetic Demo Data" for row in rows)


# ---------------------------------------------------------------------------
# CLI administrator creation (non-interactive input via CliRunner)
# ---------------------------------------------------------------------------


def test_create_admin_cli(app):
    runner = app.test_cli_runner()
    result = runner.invoke(
        args=["create-admin"],
        input="CLI Admin\ncli-admin@example.com\nStrongPass123!\nStrongPass123!\n",
    )
    assert result.exit_code == 0, result.output
    with app.app_context():
        db = get_db()
        admin = db.execute(
            "SELECT role, password_hash FROM users WHERE email = ?", ("cli-admin@example.com",)
        ).fetchone()
    assert admin["role"] == "admin"
    assert check_password_hash(admin["password_hash"], "StrongPass123!")
