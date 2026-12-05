# ExposureEcho

**AI-Powered Community Environmental Intelligence Platform**

> “Giving communities a voice. Revealing the signals our environment leaves behind.”

ExposureEcho lets people report environmental concerns in their neighbourhood — air,
water, noise, dust, waste dumping and other issues. Each report is classified with
Google Gemini (when configured) or an explainable keyword fallback, then stored in
SQLite. Nearby reports from multiple contributors are grouped into **potential
hotspots** and shown on an interactive Leaflet/OpenStreetMap map.

> **Scientific limitation:** Potential hotspots are based on community-submitted
> observations and require further investigation. They are not scientifically verified
> pollution measurements. ExposureEcho does not measure pollution, confirm pollution,
> replace sensors or official inspections, or diagnose health conditions.

---

## 1. What is implemented

| Area | Feature |
|---|---|
| Homepage | Branding, hero, category cards, about, how-it-works, impact, CTA, footer |
| Accounts | Citizen registration, login, logout, hashed passwords, duplicate-email protection |
| Roles | Public registration creates **citizens only**; administrators are created by CLI |
| Citizen dashboard | Welcome, total/pending/under-review/resolved counts, recent reports |
| Reporting | Description, map pin, geolocation, manual coordinates, optional photo |
| Uploads | JPG/JPEG/PNG/WEBP only, 5 MB limit, secure random filenames, Pillow validation |
| AI | Gemini classification with JSON validation; automatic keyword fallback on any error |
| Hotspots | Haversine distance, 500 m radius, 7-day window, 3 reports, 2 contributors |
| Map | Leaflet + OpenStreetMap, category colours, hotspot circles, report list, tile error message |
| Admin | Totals, category breakdown, hotspot list, all reports, status updates |
| Privacy | Public APIs expose no names/emails/user IDs and round coordinates to 3 decimals |
| Security | Flask sessions, CSRF protection, parameterised SQL, authorisation checks, secure uploads |
| Demo data | `seed-demo` CLI with 8 clearly marked synthetic reports and 4 demo contributors |
| Tests | 35 automated tests, no live Gemini key required |

### Prototype hotspot parameters (not scientific thresholds)

- Maximum radius: **500 metres**
- Time window: **7 days**
- Minimum reports: **3**
- Minimum distinct contributors: **2**

All four are configurable in `.env` or `config.py`.

---

## 2. Technology stack

- **Frontend:** HTML5, CSS3, vanilla JavaScript, Jinja templates
- **Backend:** Python Flask
- **Database:** SQLite
- **AI:** Google Gemini through the official `google-genai` Python SDK (optional)
- **Map:** Leaflet.js with OpenStreetMap tiles
- **Security:** Werkzeug password hashing, Flask sessions, Flask-WTF CSRF
- **Testing:** pytest

No React, Angular, Node.js, PHP or paid map API is used.

---

## 3. Project structure

```text
exposure_echo/
│
├── app.py                       Flask app factory, routes, APIs, auth, CLI commands
├── config.py                    All configuration + hotspot prototype constants
├── forms.py                     WTForms forms and CSRF-protected validation
├── requirements.txt             Python dependencies
├── .env.example                 Template for environment variables
├── .env                         Your local secrets (ignored by git; generated automatically)
├── .gitignore
├── README.md
│
├── database/
│   ├── schema.sql               users + reports tables, indexes, constraints
│   ├── database.py              SQLite connection, init-db command, teardown
│   ├── seed.py                  Synthetic demo users/reports (idempotent)
│   └── __init__.py
│
├── services/
│   ├── ai_service.py            Gemini call, JSON validation, graceful fallback
│   ├── fallback_classifier.py   Explainable keyword rules + allowed categories
│   ├── hotspot_service.py       Haversine distance + potential hotspot grouping
│   └── __init__.py
│
├── templates/
│   ├── base.html                Navigation, flash messages, footer, layout
│   ├── index.html               Homepage
│   ├── register.html            Citizen registration
│   ├── login.html               Login
│   ├── user_dashboard.html      Citizen dashboard
│   ├── my_reports.html          Citizen report history
│   ├── report_form.html         Submission form + location picker
│   ├── report_detail.html       Full report, AI summary, photo, admin status form
│   ├── map.html                 Public interactive map
│   ├── admin_dashboard.html     Administrator overview + map
│   ├── admin_reports.html       All reports and quick status updates
│   └── error.html               400/403/404/413/500 pages
│
├── static/
│   ├── css/style.css            Complete environment-themed design system
│   ├── js/main.js               Nav, flash messages
│   ├── js/report.js             Map picker, geolocation, character counter
│   ├── js/map.js                Leaflet markers, hotspot circles, report list, filters
│   ├── js/dashboard.js          Stat counters and table search
│   └── images/                  Optional local images
│
├── uploads/                     Uploaded evidence photos (ignored by git)
│
├── instance/
│   └── exposureecho.db          SQLite database (created automatically)
│
└── tests/
    └── test_app.py              Automated test suite
```

---

## 4. Run it on Windows + VS Code

### Step 1 — Open the project folder in VS Code

Open the `exposure_echo` folder (File → Open Folder).

### Step 2 — Create a virtual environment

Open **Terminal → New Terminal** (PowerShell) in the project folder:

```powershell
python -m venv .venv
```

If `python` is not recognised, use `py -m venv .venv` or install Python from
[python.org](https://www.python.org/downloads/) and tick **“Add python.exe to PATH”**.

### Step 3 — Activate the environment

```powershell
.venv\Scripts\Activate.ps1
```

If PowerShell blocks scripts, run this once for the current user and activate again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.venv\Scripts\Activate.ps1
```

Alternative that does not need a policy change:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

### Step 4 — Install dependencies

```powershell
pip install -r requirements.txt
```

### Step 5 — Create the environment file

```powershell
Copy-Item .env.example .env
```

Open `.env` and set these values:

```dotenv
FLASK_SECRET_KEY=replace-with-a-long-random-string
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
FLASK_DEBUG=1
```

Generate a strong secret key:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Paste the output as `FLASK_SECRET_KEY`.

**Gemini API key (optional):**

1. Go to <https://aistudio.google.com/app/apikey>.
2. Sign in with a Google account and click **Create API key**.
3. Copy the key into `.env` as `GEMINI_API_KEY=...`.
4. Never put the key in Python, HTML or JavaScript, and never commit `.env`.

**Changing the Gemini model:** edit `GEMINI_MODEL` in `.env`, for example
`gemini-2.5-flash` or another currently supported Flash model, then restart the app.
No code change is needed. If the key is empty or the API fails, the app automatically
uses the keyword fallback classifier and still saves the report.

Optional settings (sensible defaults shown):

```dotenv
# DATABASE_PATH=C:/absolute/path/instance/exposureecho.db
# UPLOAD_FOLDER=C:/absolute/path/uploads
# SESSION_COOKIE_SECURE=0
# GEMINI_TIMEOUT_MS=15000
# HOTSPOT_RADIUS_M=500
# HOTSPOT_TIME_WINDOW_DAYS=7
# HOTSPOT_MIN_REPORTS=3
# HOTSPOT_MIN_CONTRIBUTORS=2
```

### Step 6 — Initialize the database

The schema is also created automatically on first run, but you can run it explicitly:

```powershell
flask --app app init-db
```

If `flask` is not recognised:

```powershell
python -m flask --app app init-db
```

### Step 7 — Create an administrator

```powershell
flask --app app create-admin
```

The command securely prompts for the admin name, email and password (input hidden).
No administrator password is hard-coded in the source code.

If you forget the admin password, reset it (or create the admin) at any time:

```powershell
flask --app app reset-admin
```

You can also run it non-interactively:

```powershell
flask --app app reset-admin --email admin@example.com --password "YourNewPassword"
```

or set `ADMIN_EMAIL` / `ADMIN_PASSWORD` environment variables. `init-db` is
non-destructive, so the account and its password are permanent unless you delete
`instance/exposureecho.db`.

#### Permanent admin login

If both `ADMIN_EMAIL` and `ADMIN_PASSWORD` are present in `.env`, the app
recreates that administrator automatically on startup whenever it is missing -
for example after deleting `instance/exposureecho.db`, running `init-db`, or
moving the project to a new machine (as long as you copy `.env`). Credentials
are stored hashed in the database and never hard-coded in the source; `.env` is
excluded from git and from the shareable zip.

Set them in `.env`:

```ini
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=YourStrongPassword
```

Restart the app after changing these values. To force a new password, run
`flask --app app reset-admin` (or clear the value and restart).

### Step 8 — Insert synthetic demonstration data

```powershell
flask --app app seed-demo
```

This is safe to run multiple times — it will not create duplicates. It inserts
**8 clearly labelled synthetic reports** from **4 demo citizens**. Five reports are
placed within 500 m of one another near the Bengaluru city centre, so the hotspot
algorithm produces at least one potential hotspot.

### Step 9 — Start the project

```powershell
python app.py
```

### Step 10 — Open in your browser

<http://127.0.0.1:5000>

---

## 5. Demo logins

### Synthetic citizen accounts

Password for every demo citizen: **`DemoPass123!`**

| Name | Email |
|---|---|
| Demo Citizen Aisha | `demo.aisha@exposureecho.demo` |
| Demo Citizen Rohan | `demo.rohan@exposureecho.demo` |
| Demo Citizen Meera | `demo.meera@exposureecho.demo` |
| Demo Citizen Vikram | `demo.vikram@exposureecho.demo` |

Every seeded report starts with `[SYNTHETIC DEMO DATA]`, carries a **Synthetic demo**
badge and a `Synthetic Demo Data` classification source. These are not real pollution
events.

### Administrator login

Use the email and password you entered during `flask --app app create-admin`.
Administrators land on `/admin` after login.

---

## 6. How to test the important workflows

### Registration and login
1. Click **Register**, create a citizen account.
2. Log in. The citizen dashboard appears with totals and recent reports.
3. Log out using the navigation button.

### Submit a report
1. Go to **Report an Issue**.
2. Describe the observation (at least 15 characters).
3. Click the map, press **Use my location**, or type latitude/longitude.
   The selected coordinates appear under the map.
4. Optionally attach a JPG/PNG/WEBP image under 5 MB.
5. Submit. The report detail page shows the category, summary, keywords and
   classification source.
6. The report appears on **My dashboard**, **My reports** and the **public map**.

### Test Gemini
- With no key: submit “Thick smoke from vehicles near the main road”. The source shows
  **Keyword Fallback**.
- With a key in `.env` and the server restarted: submit again. The source should show
  **Gemini AI**. If Gemini fails or returns invalid JSON, the report is still saved
  using the keyword fallback — no report is lost.

### Test hotspot identification
1. Run `flask --app app seed-demo`.
2. Open **Explore Map** or the admin dashboard.
3. The five reports near the city centre form a **potential hotspot** circle labelled
   “Potential hotspot – further investigation required.”
4. Check the JSON directly: <http://127.0.0.1:5000/api/hotspots>
5. Decrease `HOTSPOT_MIN_REPORTS` in `.env` to experiment with the prototype thresholds.

### Test admin review
1. Log in with the admin account.
2. Open **Admin → Manage all reports**.
3. Change a report status to *Under Review*, *Resolved* or *Rejected* and click **Save**.
4. Open the report to view the photo, exact coordinates, AI summary and status history.
5. Log in as the report’s owner to see the updated status on the citizen dashboard.

### Test access control
- A citizen who visits `/admin` receives **403 Access denied**.
- A citizen cannot open another citizen’s report or photo.
- Public map APIs never include names, emails, user IDs or exact coordinates.

---

## 7. Running the automated tests

```powershell
python -m pytest -q
```

Expected result in this build:

```text
35 passed
```

The tests cover server startup, schema creation, registration, duplicate email,
password hashing, login/logout, protected routes, report submission, storage,
coordinate validation, valid/invalid/oversized uploads, keyword fallback, mocked Gemini
success and failure, Haversine distance, hotspot detection, single-contributor rejection,
public API privacy, coordinate rounding, seed idempotency, admin access control and
admin status updates.

No real Gemini API key is required: the Gemini call is mocked.

---

## 8. Public JSON APIs

### `GET /api/reports`

Returns non-rejected reports with **approximate** coordinates rounded to 3 decimal places
(~110 m). No user identity fields are returned.

```json
{
  "reports": [
    {
      "report_id": 1,
      "category": "Air Pollution",
      "description": "Thick smoke near the main road…",
      "latitude": 12.972,
      "longitude": 77.595,
      "status": "Pending",
      "is_demo": true,
      "created_at": "2026-12-04 10:30:00"
    }
  ],
  "count": 1,
  "coordinate_precision": "approximate (3 decimal places, ~110 m)",
  "note": "Community observations only; not verified pollution measurements."
}
```

### `GET /api/hotspots`

Returns potential hotspot centres, report counts, contributor counts, categories and the
prototype parameters. It never returns contributor identities.

```json
{
  "hotspots": [
    {
      "center_lat": 12.972,
      "center_lng": 77.595,
      "radius_m": 500,
      "report_count": 5,
      "contributor_count": 4,
      "categories": ["Air Pollution", "Dust Pollution", "Noise Pollution", "Waste Dumping"],
      "label": "Potential hotspot – further investigation required."
    }
  ],
  "count": 1,
  "parameters": {
    "radius_m": 500,
    "time_window_days": 7,
    "min_reports": 3,
    "min_contributors": 2
  },
  "disclaimer": "Potential hotspots are based on community-submitted observations…"
}
```

---

## 9. How the hotspot algorithm works

1. Load non-rejected reports with valid coordinates inside the last 7 days.
2. Compute distance between reports with the **Haversine formula** (metres).
3. For each report, collect all reports within the configured radius.
4. Keep groups that have at least 3 reports from at least 2 distinct contributors.
5. Compute the centre (average latitude/longitude) and remove duplicate/overlapping groups.
6. Return the group as a **potential hotspot** with report IDs kept server-side only.

This is deliberately simple for a hackathon dataset. It is **not** a scientific
clustering or pollution model, and the thresholds are **not** scientifically validated.

---

## 10. Security notes

- Passwords are hashed with Werkzeug (`generate_password_hash`) and never stored in plain text.
- Public registration always inserts `role = 'citizen'`; a `role` field in the request is ignored.
- Admin routes use an `admin_required` decorator; report detail/photo routes check ownership.
- All SQL uses parameterised queries.
- All POST forms are protected by Flask-WTF CSRF tokens.
- Uploads are renamed randomly, stored outside `static`, verified with Pillow, and served only
  to the owner or an administrator. Executables and disguised files are rejected.
- `MAX_CONTENT_LENGTH = 5 MB` produces a friendly 413 page.
- Public APIs exclude names, emails, user IDs, passwords and exact coordinates.
- Sessions use `HttpOnly`, `SameSite=Lax`, and an 8-hour lifetime.

For production, also:
- set `SESSION_COOKIE_SECURE=1` and serve over HTTPS,
- set `FLASK_DEBUG=0`,
- use a long random `FLASK_SECRET_KEY`,
- run behind a production WSGI server,
- keep `.env`, `instance/` and `uploads/` private.

---

## 11. Common problems and fixes

| Problem | Fix |
|---|---|
| `python` is not recognised | Install Python 3.11+ from python.org and enable “Add to PATH”, or use `py`. |
| `flask` is not recognised | Activate `.venv`, or run `python -m flask --app app ...`. |
| PowerShell blocks `Activate.ps1` | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again. |
| `Install 'email_validator' for email validation support` | Run `pip install -r requirements.txt` again (it includes `email-validator`). |
| `Unable to import google.genai` | Run `pip install google-genai`; the app still works without it by using the fallback. |
| Gemini always shows “Keyword Fallback” | Check `GEMINI_API_KEY` in `.env`, restart the server, confirm the model name is supported. |
| `GEMINI_API_KEY` accidentally committed | Revoke it in Google AI Studio, generate a new key, and never commit `.env`. |
| Port 5000 already in use | Stop the other process, or run `set PORT=5001` then `python app.py`. |
| Map tiles are blank | Check internet access; the report list still works and the app shows an error message. |
| 413 File too large | Use an image below 5 MB. |
| Database is locked | Close other running copies of the app; SQLite allows one writer at a time. |
| No hotspot appears | Ensure `seed-demo` ran, reports are within 7 days, within 500 m and from 2+ contributors. |
| Demo data inserted twice? | `seed-demo` is idempotent and will say “Demo data already present”. |
| Want a fresh database | Stop the app and delete `instance/exposureecho.db`, then restart or run `init-db` again. |

---

## 12. Known limitations

- This is a prototype, not a pollution measurement or detection system.
- The hotspot algorithm uses simple geographical grouping, not scientific modelling.
- Approximate public coordinates mean markers are not exact; exact coordinates remain internal.
- AI classification can be wrong or inconsistent; users may manually override the category.
- Photos are not sent to Gemini; image analysis is out of scope for this MVP.
- No email verification, password reset, notifications or pagination yet.
- The map uses the public OpenStreetMap tile service and needs internet access.
- SQLite is ideal for a hackathon demo, not high-traffic production deployment.
- Demo reports are synthetic and must never be presented as real pollution events.

---

## 13. Suggested 3-minute demo flow

1. **Homepage** — explain the problem and the tagline.
2. **Register / log in** as `demo.aisha@exposureecho.demo` / `DemoPass123!`.
3. **Citizen dashboard** — show stats and existing synthetic reports.
4. **Submit a report** — click the map, describe vehicle smoke, submit, show AI/fallback result.
5. **Explore Map** — show the category-coloured reports and the potential hotspot circle.
6. **Admin login** — show totals, category breakdown, all reports, change a status.
7. **Close** with the scientific-limitation note: community signals, not verified measurements.

---

Built for a 24-hour college hackathon with Flask, SQLite, Leaflet and optional Gemini.
