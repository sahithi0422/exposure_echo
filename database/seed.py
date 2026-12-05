"""
Synthetic demonstration data for ExposureEcho.

Everything created here is clearly labelled synthetic demo data. It does not
describe real pollution events. Running the seeder more than once is safe:
if the demo accounts already exist it does nothing.
"""

from datetime import datetime, timedelta, timezone

from flask import current_app
from werkzeug.security import generate_password_hash

from database.database import get_db

DEMO_PASSWORD = "DemoPass123!"

DEMO_USERS = [
    ("Demo Citizen Aisha", "demo.aisha@exposureecho.demo"),
    ("Demo Citizen Rohan", "demo.rohan@exposureecho.demo"),
    ("Demo Citizen Meera", "demo.meera@exposureecho.demo"),
    ("Demo Citizen Vikram", "demo.vikram@exposureecho.demo"),
]

# (email, description, category, lat, lng, days_ago, status, summary, keywords)
# The first five reports form a cluster near the Bengaluru city centre.
DEMO_REPORTS = [
    (
        "demo.aisha@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Thick dark smoke is coming from a row of vehicles "
        "parked near the main road every morning. The smell is strong and it is "
        "hard to breathe while walking past.",
        "Air Pollution",
        12.9719,
        77.5949,
        1,
        "Pending",
        "Synthetic demo: smoke reported near a busy road, possibly linked to vehicle emissions.",
        "smoke, vehicles, road, emissions",
    ),
    (
        "demo.rohan@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] A lot of cement dust is blowing from a small building "
        "site into nearby homes. Window sills and plants are covered with a grey layer.",
        "Dust Pollution",
        12.9722,
        77.5943,
        2,
        "Under Review",
        "Synthetic demo: construction dust drifting towards nearby homes.",
        "dust, cement, construction, homes",
    ),
    (
        "demo.meera@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Strong exhaust fumes and visible haze near the junction "
        "during the evening rush hour. Several people were coughing.",
        "Air Pollution",
        12.9712,
        77.5953,
        3,
        "Pending",
        "Synthetic demo: exhaust fumes and haze reported during evening traffic.",
        "exhaust, fumes, haze, traffic",
    ),
    (
        "demo.rohan@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Loud speakers and honking continue late into the night "
        "near the residential lane. It is difficult to sleep even with the windows closed.",
        "Noise Pollution",
        12.9725,
        77.5950,
        4,
        "Resolved",
        "Synthetic demo: late-night noise from speakers and traffic near homes.",
        "noise, speakers, honking, night",
    ),
    (
        "demo.vikram@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Garbage has been dumped on the footpath and is rotting "
        "in the open. Plastic bags are scattered along the street.",
        "Waste Dumping",
        12.9709,
        77.5938,
        5,
        "Pending",
        "Synthetic demo: open garbage dumping with scattered plastic on a footpath.",
        "garbage, dumping, plastic, footpath",
    ),
    (
        "demo.aisha@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Grey wastewater appears to be flowing from a drain into "
        "the lake edge. There is a noticeable smell and some foam near the bank.",
        "Water Pollution",
        12.9350,
        77.6250,
        2,
        "Under Review",
        "Synthetic demo: wastewater and foam reported near a lake edge.",
        "wastewater, drain, lake, foam",
    ),
    (
        "demo.meera@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Construction debris and plastic waste have been left on "
        "an empty plot for several weeks. The pile is growing after each rain.",
        "Waste Dumping",
        13.0300,
        77.5100,
        6,
        "Pending",
        "Synthetic demo: construction debris and plastic accumulating on an empty plot.",
        "debris, plastic, waste, plot",
    ),
    (
        "demo.vikram@exposureecho.demo",
        "[SYNTHETIC DEMO DATA] Unusual dust from a nearby stone-cutting workshop settles "
        "on vehicles and rooftops in this lane every afternoon.",
        "Dust Pollution",
        12.9000,
        77.5700,
        6,
        "Resolved",
        "Synthetic demo: workshop dust settling on vehicles and rooftops.",
        "dust, workshop, stone, rooftops",
    ),
]


def seed_demo():
    """
    Insert demo users and reports. Returns (created, message).

    Idempotent: the presence of the first demo account means data already exists.
    """
    db = get_db()
    marker_email = DEMO_USERS[0][1]
    existing = db.execute(
        "SELECT user_id FROM users WHERE email = ?", (marker_email,)
    ).fetchone()
    if existing:
        return False, "Demo data already present — nothing was inserted."

    password_hash = generate_password_hash(DEMO_PASSWORD)
    user_ids = {}
    for name, email in DEMO_USERS:
        cursor = db.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'citizen')",
            (name, email, password_hash),
        )
        user_ids[email] = cursor.lastrowid

    now = datetime.now(timezone.utc)
    for (
        email,
        description,
        category,
        latitude,
        longitude,
        days_ago,
        status,
        summary,
        keywords,
    ) in DEMO_REPORTS:
        created_at = (now - timedelta(days=days_ago, hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            INSERT INTO reports (
                user_id, description, category, latitude, longitude,
                ai_summary, ai_keywords, classification_source,
                status, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                user_ids[email],
                description,
                category,
                latitude,
                longitude,
                summary,
                keywords,
                "Synthetic Demo Data",
                status,
                created_at,
            ),
        )

    db.commit()

    counts = db.execute(
        "SELECT COUNT(*) AS total, COUNT(DISTINCT user_id) AS contributors "
        "FROM reports WHERE is_demo = 1"
    ).fetchone()
    return (
        True,
        f"Inserted {counts['total']} synthetic reports from {counts['contributors']} "
        f"demo contributors. Database: {current_app.config['DATABASE']}",
    )
