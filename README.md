# Gestion Location

A Windows desktop app to manage **clothing rental shops**, built for a supervisor who runs several sub-shops. It runs **locally** (no internet needed) and replaces the Excel sheets many small rental shops still use.

## The idea

A real rental shop tracks everything in Excel: customer, phone, rental date, size, garment ID, total paid, payment status, and return. This works at first, but it leads to double bookings, forgotten returns and no clear history.

This project replaces that with a simple app where:

- each **sub-shop** manages its own stock, rentals, payments and daily declaration;
- the **supervisor** creates the sub-shops and receives their data;
- the app is installed per client, and each client is **customised at installation**, not by forking the code.

## Roles

| Role | Can do |
|---|---|
| **Supervisor** | Create additional supervisor and sub-shop accounts, reset sub-shop passwords, see data from all shops |
| **Sub-shop** | Manage its own stock, rentals and daily declaration (it is also the seller) |

## Features

**Implemented foundation**
- Local SQLite database, created automatically, with dated backups
- First-run supervisor setup and sign-in
- Supervisor can create sub-shop accounts with generated temporary passwords that must be changed on first sign-in
- Argon2 password hashing, lockout after 5 failed attempts, and auto-lock after 10 minutes of inactivity
- Supervisor recovery code; recovery rotates the code
- Password change and role-specific dashboards
- Supervisor sub-shop overview and temporary-password reset
- Supervisor can create additional supervisor accounts, each with its own recovery code
- Sub-shop clothing inventory with per-shop garment codes, status, rental price, and deposit
- Sub-shop dashboard with per-store inventory counts, latest clothing additions, and quick actions

Editing/disabling accounts, activation-file installation, rental workflows, and daily declarations are not implemented yet. Location and declaration entries are currently placeholders.

**Planned**
- Rentals: new rental, payment status (unpaid / partial / paid), return tracking, availability by date
- Stock: garment search and editing
- End-of-day declaration
- Push sub-shop data to the supervisor (signed sync files, shared via a cloud folder)
- Excel import for existing shops

## Tech stack

Python · Tkinter · SQLite · argon2-cffi

## Project layout

| File | Role |
|---|---|
| `app.py` | Desktop interface: first-run setup, login, recovery, and session lock |
| `auth.py` | Supervisor setup, sub-shop account creation, password hashing, lockout, and recovery |
| `base.py` | Database location, connection, initialization, and backup |
| `schema_location.sql` | Initial schema for shops, users, and settings |
| `test_auth.py`, `test_app.py` | Authentication and database tests |

## Getting started

```bash
pip install -r requirements.txt
python app.py
```

On first launch, create the initial **Supervisor** account and save the recovery code shown by the app. Once signed in, a supervisor can create additional supervisor accounts from the dashboard; each account receives its own recovery code. Data is stored in `%APPDATA%\GestionLocation` on Windows. Supervisors can also create sub-shop accounts, and sub-shops can add clothing items to their own inventory.

## Tests

```bash
python test_auth.py
python test_app.py
```

## Design notes

- Every synced row has a global `uid` (for example `S01-000004`) so data from several shops never collides.
- Rows carry `synchronise` and `supprime` flags, so deletions are synced too.
- A sub-shop only ever sees its own data.

## Status

Work in progress. The local database and supervisor authentication foundation are implemented. Sub-shop installation, rentals, stock, and daily declarations are next.
