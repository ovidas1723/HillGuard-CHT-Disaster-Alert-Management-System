# HillGuard: CHT Disaster Alert Management System

A Flask + SQLite web application for disaster alert creation, admin verification, live weather support, and area-based email notification.

## Main Features

- 3 Panels: Admin, Authority, User
- 6 seeded authority accounts for Rangamati, Khagrachhari, and Bandarban
- Weather authority and Fire Service authority separation
- Authority can create disaster alert only for its own district
- Disaster type is restricted according to authority type
- Admin verifies pending alerts using:
  - authority verification status
  - area jurisdiction
  - disaster type matching
  - evidence/report
  - emergency instruction
  - live weather support
- Live weather data from Open-Meteo API
- Admin approves/rejects alerts
- Approved alerts are sent to users by district/area
- Email log system
- SMTP support for real email
- Simulated email mode when SMTP is not configured
- SQLite database auto-create and seed system

## Technology

- Backend: Python Flask
- Database: SQLite
- Frontend: HTML, CSS, Bootstrap
- Weather API: Open-Meteo
- Email: Python SMTP / simulated log

## Installation

1. Extract the project ZIP.
2. Open the folder in VS Code.
3. Install requirements:

```bash
pip install -r requirements.txt
```

4. Run the project:

```bash
python app.py
```

5. Open in browser:

```text
http://127.0.0.1:5000
```

## Demo Login

### Admin

```text
Email: admin@chtalert.com
Password: admin123
Account Type: Admin / User
```

### Demo User

```text
Email: user.rangamati@gmail.com
Password: user123
Account Type: Admin / User
```

Other demo users:

```text
user.khagrachhari@gmail.com / user123
user.bandarban@gmail.com / user123
```

### Authority Accounts

Password for all authority accounts:

```text
authority123
```

Account Type must be selected as `Authority` on login page.

```text
rangamati.weather@chtalert.com
rangamati.fire@chtalert.com
khagrachhari.weather@chtalert.com
khagrachhari.fire@chtalert.com
bandarban.weather@chtalert.com
bandarban.fire@chtalert.com
```

## Authority Names

- Rangamati Abahawa Odhidoptor
- Rangamati Fire Service
- Khagrachhari Abahawa Odhidoptor
- Khagrachhari Fire Service
- Bandarban Abahawa Odhidoptor
- Bandarban Fire Service

## Real Email Setup

By default, the app simulates email sending and stores logs in the Email Logs page.

For real email sending, set environment variables before running the app:

```bash
set SMTP_HOST=smtp.gmail.com
set SMTP_PORT=587
set SMTP_USER=your-email@gmail.com
set SMTP_PASSWORD=your-app-password
set SMTP_FROM=your-email@gmail.com
python app.py
```

For PowerShell:

```powershell
$env:SMTP_HOST="smtp.gmail.com"
$env:SMTP_PORT="587"
$env:SMTP_USER="your-email@gmail.com"
$env:SMTP_PASSWORD="your-app-password"
$env:SMTP_FROM="your-email@gmail.com"
python app.py
```

Use a Gmail App Password, not your normal Gmail password.

## Database Tables

- users
- authorities
- alerts
- email_logs

## Project Workflow

1. Authority logs in.
2. Authority creates disaster alert.
3. Alert status becomes Pending.
4. Admin opens pending alert.
5. System shows authority details and live weather data.
6. Admin checks verification checklist.
7. Admin approves or rejects alert.
8. If approved, users of the selected district/area receive email notification.
9. Users can view approved alerts from dashboard.

## Notes

- Internet connection is needed for live weather data.
- Without SMTP settings, email will be simulated and recorded in logs.
- The database file `database.db` is created automatically when the project runs.
