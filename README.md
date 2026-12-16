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
| **Supervisor** | Create, disable and reset sub-shop accounts, export activation files, see data from all shops |
| **Sub-shop** | Manage its own stock, rentals and daily declaration (it is also the seller) |

## Features

**Done**
- Local SQLite database, created automatically, with dated backups
- Login screen, first-run setup, forced password change for temporary passwords
- Argon2 password hashing, lockout after 5 failed attempts, auto-lock after 10 minutes of inactivity
- Supervisor recovery code
- Sub-shop installation with an **activation file** (the temporary password is never stored in clear)
- Supervisor screen: create, enable/disable and reset sub-shops

**Planned**
- Rentals: new rental, payment status (unpaid / partial / paid), return tracking, availability by date
- Stock: garments with size, colour and state; add and search
- End-of-day declaration
- Push sub-shop data to the supervisor (signed sync files, shared via a cloud folder)
- Excel import for existing shops

## Tech stack

Python · PySide6 (Qt) · SQLite · argon2-cffi

## Project layout

| File | Role |
|---|---|
| `app.py` | Qt interface: login, installation, main window |
| `auth.py` | Accounts, roles, lockout, recovery, activation files |
| `base.py` | Database creation, opening, backup |
| `schema_location.sql` | Full relational schema |
| `test_auth.py`, `test_app.py` | Automated tests |

## Getting started

```bash
pip install -r requirements.txt
python app.py
```

On first launch, choose **Supervisor** to create the main account, or **Sub-shop** to load an activation file. Data is stored in `%APPDATA%\GestionLocation` on Windows.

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

Work in progress. The authentication and installation module is done, and the rental module is next.
