# Vehicle Service & Maintenance Management System

A team project for an independent vehicle workshop. The current combined version uses **Flet** for the app interface, **Flask** for the REST API, and **MySQL** for persistent storage.

## Included in this combined version# VEHICLE SERVICE & MAINTENANCE MANAGEMENT SYSTEM

## 1. PROJECT OVERVIEW

The Vehicle Service & Maintenance Management System is a software application designed to help vehicle workshops manage customer information, vehicle records, service appointments, maintenance activities, spare parts inventory, and payment records.

The system uses a Flet frontend, Flask backend, and MySQL database.

The application supports desktop and Android platforms.

## 2. SYSTEM FEATURES

### Customer Management
- Customer registration and login.
- Manage customer profile information.
- View registered vehicles.

### Vehicle Management
- Register and manage vehicle information.
- Associate vehicles with customer accounts.
- Retrieve vehicle service history.

### Service Appointment Management
- Create service appointments.
- Manage appointment status.
- View upcoming and completed appointments.
- Cancel eligible appointments.

### Maintenance Management
- Record vehicle maintenance activities.
- Manage maintenance records.
- Calculate maintenance costs.
- View maintenance history.

### Spare Parts Inventory Management
- Add, edit, delete, and search spare parts.
- Manage stock quantities.
- Set minimum stock levels.
- Track unit prices.
- Low stock alerts.

### Payment Management
- Create and manage payment records.
- Search payment information.
- View customer payment history.
- Simulated customer payment functionality.

Note: The simulated payment feature does not process real financial transactions.

## 3. TECHNOLOGIES USED

| Technology | Purpose |
| Python | Main programming language |
| Flet | Frontend application |
| Flask | Backend API |
| MySQL Server | Database management |
| MySQL Workbench | Database administration |
| Git & GitHub | Version control |

## 4. SYSTEM REQUIREMENTS

Before running the project, ensure the following software is available:

- Windows 10 or Windows 11.
- Python 3.14.
- MySQL Server 8.0 or a compatible supported MySQL Server version.
- MySQL Workbench (recommended).
- Visual Studio Code (recommended).
- Git (optional, for cloning the repository).

IMPORTANT:

MySQL Server is required to run the backend because the application stores its data in a MySQL database.

MySQL Workbench is a database management tool. Installing Workbench alone does not install MySQL Server.

If MySQL Server is not installed on your computer, install it before continuing.

## 5. DOWNLOAD AND INSTALL MYSQL

If MySQL Server is not installed:

1. Visit the official MySQL website:
   https://dev.mysql.com/downloads/installer/

2. Download MySQL Installer for Windows.

3. Run the installer.

4. Select a setup type that includes:
   - MySQL Server
   - MySQL Workbench

5. Follow the installation wizard.

6. Configure MySQL Server.

7. Set your own MySQL root password during installation.

8. Complete the installation and ensure the MySQL service is running.

IMPORTANT:

Each developer should use their own MySQL password. Do not use or share another developer's personal database password.

## 6. CLONE OR DOWNLOAD THE PROJECT

Clone the repository:

    git clone https://github.com/OscarChickenRice/vehicle-service-management-system.git

Open the project folder in Visual Studio Code.

If downloading the ZIP file:

1. Download the repository ZIP from GitHub.
2. Extract the ZIP file.
3. Open the extracted project folder in Visual Studio Code.

Ensure that the project root contains:

    app/
    backend/
    tests/
    requirements.txt
    pyproject.toml
    .gitignore

## 7. INSTALL PYTHON DEPENDENCIES

Open the VS Code terminal inside the project root directory.

Check Python:

    py --version

Install project dependencies:

    py -m pip install -r requirements.txt

Wait until the installation is completed.

## 8. DATABASE SETUP

The project uses the following database:

    vehicle_workshop

### Step 1: Open MySQL Workbench

Open MySQL Workbench and connect to your local MySQL Server using your own credentials.

### Step 2: Create the Database

Execute:

    CREATE DATABASE vehicle_workshop;

### Step 3: Import the Database Schema

Open the following SQL file:

    backend/schema.sql

Execute the SQL script in MySQL Workbench.

### Step 4: Apply Database Migrations

Check the SQL migration files located in:

    backend/migrations/

Apply the required migrations in the correct order according to the project version and database setup instructions.

Do not blindly execute migrations that have already been applied.

### Step 5: Verify the Database

Ensure that the required tables have been created successfully before starting the backend.

## 9. CONFIGURE ENVIRONMENT VARIABLES

The backend requires database credentials to connect to MySQL.

Create a file named:

    .env

Place it in the project root directory.

Add the following configuration:

    WORKSHOP_DB_HOST=127.0.0.1
    WORKSHOP_DB_PORT=3306
    WORKSHOP_DB_USER=root
    WORKSHOP_DB_PASSWORD=YOUR_OWN_MYSQL_PASSWORD
    WORKSHOP_DB_NAME=vehicle_workshop

Replace YOUR_OWN_MYSQL_PASSWORD with your own MySQL root password.

IMPORTANT:

- Every developer must configure their own .env file.
- The .env file is not included in the GitHub repository.
- Never upload personal database passwords to GitHub.
- The .env.example file can be used as a configuration template.

## 10. START THE FLASK BACKEND

Make sure MySQL Server is running.

Open the project root directory in VS Code Terminal.

Start the Flask backend:

    py backend/server.py

The backend should be available at:

    http://127.0.0.1:5000

Keep the terminal running while using the application.

If the backend cannot connect to MySQL, check:

- MySQL Server service status.
- MySQL username and password.
- Database name.
- Port number.
- Database schema and migrations.
- .env configuration.

## 11. RUN THE DESKTOP APPLICATION

Open another VS Code terminal.

Run the Flet application using the project's configured entry point.

For example, if the configured entry point is app/main.py:

    flet run app/main.py

If Windows does not recognize the flet command, locate the Flet executable installed in your Python Scripts directory and run it directly.

The Flask backend must remain running while using the application.

## 12. ANDROID APK SETUP

The project supports Android APK builds through Flet.

Before building:

1. Ensure that the required Flet and Flutter build dependencies are installed.
2. Enable Windows Developer Mode if required for symbolic links.
3. Open the project root directory in VS Code Terminal.

Build the APK:

    flet build apk

If Windows cannot recognize the flet command, use the full path to flet.exe.

The generated APK is normally located under:

    build/apk/

### Android Backend Configuration

The Android application communicates with the Flask backend through an HTTP API.

When using an Android device:

1. Connect the phone and backend computer to the same Wi-Fi network.
2. Start the MySQL Server on the backend computer.
3. Start the Flask backend.
4. Find the computer's local IPv4 address.
5. Open Backend Settings in the Android application.
6. Enter the backend URL.

Example:

    http://192.168.1.100:5000/api

Replace the example IP address with the actual IPv4 address of the computer running Flask.

Make sure Windows Firewall allows the Flask application to accept connections on port 5000.

IMPORTANT:

The Android application does not connect directly to MySQL. It communicates with the Flask backend.

If the backend computer is switched off, the application cannot access the database.

## 13. TROUBLESHOOTING

### Problem 1: Cannot reach MySQL Server

Possible causes:
- MySQL Server is not installed.
- MySQL Server service is stopped.
- Incorrect database credentials.
- Incorrect database port.
- MySQL Server is not configured correctly.

Solutions:
- Install MySQL Server.
- Start the MySQL service.
- Check the .env configuration.
- Verify the connection using MySQL Workbench.

### Problem 2: Required MySQL Table Is Missing

Possible causes:
- Database schema has not been imported.
- Required migrations have not been applied.
- The backend is connected to the wrong database.

Solutions:
- Check the vehicle_workshop database.
- Execute the required schema.
- Apply the required migrations.

### Problem 3: Could Not Reach the Flask API

Possible causes:
- Flask backend is not running.
- Incorrect Backend API URL.
- Firewall is blocking the connection.
- Android device and backend computer are on different networks.

Solutions:
- Start the Flask backend.
- Check the backend IP address.
- Verify the API URL in Backend Settings.
- Check Windows Firewall settings.

### Problem 4: Flet Command Not Recognized

Possible solution:

Use the full path to the Flet executable.

Example:

    & "C:\Users\YOUR_USERNAME\AppData\Local\Programs\Python\Python314\Scripts\flet.exe" build apk

Replace YOUR_USERNAME with your Windows username.

## 14. SECURITY NOTES

- Never upload .env to GitHub.
- Never share personal database passwords.
- Use secure passwords for database accounts.
- Do not expose MySQL port 3306 publicly.
- Only allow trusted users to access the backend.
- Keep the backend and database software updated.

## 15. PROJECT ARCHITECTURE

The application follows a three-tier architecture:

Presentation Layer:
Flet frontend application.

Application Layer:
Flask backend and REST API.

Data Layer:
MySQL database.

Application communication:

Flet Application
       |
       v
Flask Backend API
       |
       v
MySQL Database

## 16. PROJECT REPOSITORY

GitHub Repository:

https://github.com/OscarChickenRice/vehicle-service-management-system

Development Branch:

android-migration

---

END OF README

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
