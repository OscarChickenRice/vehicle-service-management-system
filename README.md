# Vehicle Service & Maintenance Management System

A team project for an independent vehicle workshop. The current combined version uses **Flet** for the app interface, **Flask** for the REST API, and **MySQL** for persistent storage.

## Included in this combined version

- Customer registration, login, logout and password change
- Customer and vehicle CRUD through the Flask API
- Service appointment booking and management through the Flask API
- Spare parts inventory CRUD connected to MySQL
- Low-stock and out-of-stock alerts using the configured minimum stock level
- Payment CRUD and search, linked to customers and their appointments
- Role-based API protection for customer and workshop accounts

## Project structure

```text
vehicle-service-management-system/
├── app/
│   ├── main.py
│   ├── accounts.py
│   ├── payment_ui.py
│   └── records.py
├── backend/
│   ├── server.py
│   ├── auth.py
│   ├── appointments.py
│   ├── payments.py
│   ├── validation.py
│   └── schema.sql
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.14 (the version range declared in `pyproject.toml`)
- MySQL Server / MySQL Workbench
- A terminal such as PowerShell

## Setup

1. Open this project folder in VS Code.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. In MySQL Workbench, open and execute `backend/schema.sql`.
5. Copy `.env.example` to a new file named `.env` in the project root. Set `WORKSHOP_DB_USER` and `WORKSHOP_DB_PASSWORD` to an account that exists on this computer. The password may be blank only if that account has no password. The project-root `.env` is loaded consistently and takes precedence over inherited environment values; if `.env` is absent, process environment values are used. **Do not upload `.env` to GitHub.**
6. Create the first workshop superadmin account. In a new terminal:

   ```powershell
   cd backend
   python -m flask --app server create-superadmin
   ```

   Enter a password when prompted. Use the username `superadmin` to sign in.

### Recommended least-privilege MySQL account

The sample keeps `root` for compatibility with existing local setups, but a dedicated account is safer. First run `backend/schema.sql` in Workbench using an administrator account. Then, in Workbench, create an account for the computer running Flask and grant only the database operations used by the app. For a backend connecting to its own computer at `127.0.0.1`, run this manually and replace the example password with a new local secret:

```sql
CREATE USER IF NOT EXISTS 'workshop_app'@'127.0.0.1' IDENTIFIED BY 'replace-with-a-new-local-password';
GRANT SELECT, INSERT, UPDATE, DELETE ON vehicle_workshop.* TO 'workshop_app'@'127.0.0.1';
```

Then set `WORKSHOP_DB_USER=workshop_app` and that account's password in the local `.env`. Do not use the example password. If MySQL reports an account-host mismatch, configure the account host to match the host shown by the local MySQL administrator; do not grant access from every host. The application never creates MySQL users or changes grants automatically. Run schema setup and migrations with an administrator account, not the app account.

### MySQL error diagnostics

The backend logs a short diagnostic and never logs the database password. Error 1045 points to rejected credentials or an account-host permission mismatch; 2003 points to an unreachable server; 1049 means the configured database is missing; and 1146 means a required table is missing. For a direct credential check, test the same TCP destination the backend uses from PowerShell or a terminal with `mysql --protocol=TCP -h 127.0.0.1 -P 3306 -u <WORKSHOP_DB_USER> -p vehicle_workshop`; enter the password only at the prompt. A successful Workbench connection alone may use a different host or authentication path.

## Run the application

Keep two terminals open.

**Terminal 1 — Flask backend** (from the project root):

```powershell
python backend/server.py
```

The API runs at `http://127.0.0.1:5000`.

**Terminal 2 — Flet app** (from the project root):

```powershell
python app/main.py
```

The app uses `http://127.0.0.1:5000/api` by default. If the backend runs elsewhere, set `WORKSHOP_API_URL` in `.env`.

## Database notes

`backend/schema.sql` creates the `vehicle_workshop` database and its customer, vehicle, account, session, appointment, payment and spare-parts tables. A payment is tied to a customer and an appointment owned by that customer. The spare-parts table stores part name, quantity, minimum stock and unit price.

If you already created the `spare_parts` table manually, compare its columns with the definition in `backend/schema.sql` before running the SQL file. The expected columns are `part_id`, `part_name`, `quantity`, `minimum_stock` and `unit_price`.

## Existing database migration

The schema creates Service_Charge for new databases. For an existing database, apply the service-charge migration manually from the project root. It adds the field with a 0.00 default and preserves existing maintenance rows:

~~~powershell
mysql -u root -p vehicle_workshop < backend/migrations/20261210_maintenance_cost_history.sql
~~~

Verify in MySQL:

~~~sql
SHOW COLUMNS FROM MAINTENANCE_RECORD LIKE 'Service_Charge';
SELECT COUNT(*) FROM MAINTENANCE_RECORD WHERE Service_Charge IS NULL;
~~~

The first query should show a DECIMAL(10,2) column and the second should return zero. This migration is safe to rerun. Do not rerun 20261210_appointment_status.sql if it has already been applied.

## Current implementation status

This is an integration build, not a claim that every planned assignment module is finished.

| Planned module / feature | Status in this build |
|---|---|
| Customer Management | API and app UI included |
| Vehicle Management | API and app UI included |
| Service Appointment Management | API and app UI included |
| Spare Parts Inventory Management | API and app UI included; MySQL-backed |
| Low Stock Alert | Included; zero quantity is shown as out of stock |
| Maintenance Management | Implemented across MySQL, API and UI|
| Payment Management | API and dark-theme app UI included; test with your MySQL database before presenting |
| Automatic Service Cost Calculation | Parts and total are calculated automatically; labour and service charge are staff-configurable inputs |
| Vehicle Service History | Customer portal shows completed maintenance and appointment history with service dates, parts and costs |

Please test the app with your own MySQL database before presenting or deploying it. The backend and UI can be extended with the remaining assignment modules.

## Automatic emails

New customers verify their email directly on **Register as a Customer**. Select **Send Email Code**, enter the six-digit code, and select **Verify Email and Register**. Completing registration enables recovery and email notifications immediately. Existing accounts can still use **Home → Email Settings**. For an existing database, also apply `backend/migrations/20261210_signup_email.sql`.

On existing databases, run `backend/migrations/20261210_account_recovery.sql` for login recovery. Customers and admins can choose **Forgot login ID or password?** on the sign-in screen to receive their username and a single-use, ten-minute reset code at their previously verified email. Superadmin accounts are excluded.

1. Install the updated backend dependencies with `python -m pip install -r requirements.txt`.
2. For an existing installation, select the workshop database in MySQL Workbench and run `backend/migrations/20261210_email.sql`. New installations get both email tables from `backend/schema.sql`.
3. On the Flask server, copy the six `WORKSHOP_SMTP_*` settings from `.env.example` into your local `.env`. Enter your provider's SMTP host, sending address, username and SMTP password or app password. Use `starttls` with port 587 or `ssl` with port 465 as directed by your provider. Restart Flask.
4. In the Flet app, sign in and open **Home → Email Settings**. Enter your address, request the code, then enter it within ten minutes. Each account verifies its own delivery address, including accounts with an existing customer profile email.

Verified accounts receive a notice after a password change or administrator password reset. Customers receive an invoice PDF when staff create a payment record and a receipt PDF when the payment is first marked **Paid**. Receipts for the customer payment demo explicitly identify the payment as simulated. Email notifications apply to new events after setup and verification.

Flask starts the delivery worker on its first authorized or public request. Keep the backend running for delivery and retries. A failed SMTP delivery stays in `WORKSHOP_EMAIL_QUEUE` with a scheduled retry. Credentials belong only in the server environment or its local `.env`.
