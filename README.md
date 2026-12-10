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

- Python 3.10 or newer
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
5. Copy `.env.example` to a new file named `.env` in the project root. Put your own MySQL password in `WORKSHOP_DB_PASSWORD`. **Do not upload `.env` to GitHub.**
6. Create the first workshop superadmin account. In a new terminal:

   ```powershell
   cd backend
   python -m flask --app server create-superadmin
   ```

   Enter a password when prompted. Use the username `superadmin` to sign in.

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
