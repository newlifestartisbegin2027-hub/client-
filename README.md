# Web Design Client Inquiry System

A full-stack client inquiry, qualification, and lead management system built with **Python Flask**, **SQLite**, **HTML5**, **CSS3**, and **JavaScript**.

## Features

- **Landing Page (`/`)**: Minimal agency introduction with customizable logo (`static/images/logo.png`) and agency name (`AGENCY_NAME`), leading directly into the project questionnaire.
- **7-Step Client Inquiry Form (`/inquiry`)**:
  - Progress bar, clickable step indicator, and mobile-first responsive layout.
  - Client & server-side validation (required fields, email, 7–15 digit phone, URL, file extensions and sizes).
  - Dynamic conditional logic (E-commerce, Website Redesign, Branding Services, Copywriting Support, Ongoing Maintenance).
  - Duplicate submission protection via single-use `submission_token`.
- **Submission Success Page (`/success/<reference_code>`)**: Displays confirmation and unique reference code.
- **Admin Portal (`/admin/login`, `/admin`, `/admin/submission/<id>`)**:
  - Password-hashed authentication (`werkzeug.security`), CSRF protection, and session-protected routes.
  - Real-time KPI cards, search/filter, inline status updates, internal notes, uploaded asset downloads, and CSV export (with formula-injection sanitization).
- **Health Check (`/health`)**: Verifies application and SQLite database connectivity (`200 OK`).

## Project Structure

```text
web-design-inquiry/
    app.py
    config.py
    requirements.txt
    Procfile
    render.yaml
    .gitignore
    .env.example
    templates/
        base.html
        index.html
        form.html
        success.html
        admin_login.html
        dashboard.html
        submission_details.html
    static/
        css/style.css
        js/main.js
        js/form.js
        images/logo.png
    uploads/
    README.md
```

## Local Development

1. **Navigate to the project directory:**
   ```bash
   cd web-design-inquiry
   ```

2. **Create and activate a virtual environment:**
   - Windows (PowerShell):
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Copy `.env.example` to `.env` and set your `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and `AGENCY_NAME`.

5. **Run locally:**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000/` (admin portal at `/admin`).

---

## Production Deployment on Render

### Persistent Storage Note (SQLite vs. PostgreSQL)
- **Render Starter+ (with Persistent Disk — supported out-of-the-box):**
  `render.yaml` mounts a Persistent Disk at `/var/data` and sets `DATA_DIR=/var/data`, storing both `database.db` and `uploads/` safely across redeploys.
- **Render Free Tier (Ephemeral Filesystem):**
  Render's Free tier does **not** support Persistent Disks—any local `database.db` and `uploads/` files are wiped on redeploy or spin-down. If you deploy on the Free tier or scale to multiple instances, migrate from `sqlite3` to **Render PostgreSQL** (`psycopg` / `SQLAlchemy`) and move uploaded brand assets to object storage (such as AWS S3 or Cloudflare R2).

### Render Service Settings
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 60`
- **Health Check Path:** `/health`

### Required Environment Variables on Render
| Variable | Description |
| :--- | :--- |
| `SECRET_KEY` | Long random secret string for Flask sessions & CSRF |
| `ADMIN_USERNAME` | Admin portal login username |
| `ADMIN_PASSWORD` | Strong admin portal password (hashed on first DB seed) |
| `AGENCY_NAME` | Your agency's display name |
| `DATA_DIR` | `/var/data` (matches Persistent Disk mount path) |
| `FLASK_DEBUG` | `0` (disabled in production) |

### Step-by-Step GitHub & Render Deployment
1. **Push to GitHub** (from `web-design-inquiry/`):
   ```bash
   git init
   git add .
   git commit -m "Prepare Web Design Client Inquiry System for Render production"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
   *(Verify `.env` and `database.db` are not listed in `git status` before pushing.)*
2. **Deploy on Render**:
   - In the Render Dashboard, click **New +** → **Blueprint** (to use `render.yaml` automatically) or **Web Service**.
   - Connect your GitHub repository.
   - Set `ADMIN_PASSWORD` (and `AGENCY_NAME` / `SECRET_KEY` if creating manually).
   - Confirm the Persistent Disk is mounted at `/var/data` (if on Starter+).
   - Click **Create Web Service** and verify `https://<your-service>.onrender.com/health` returns `{"database":"connected","status":"ok"}`.
