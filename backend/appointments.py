from datetime import date
from decimal import Decimal

from flask import g, jsonify, request
from mysql.connector import IntegrityError


FIELDS = ("customer_name", "phone", "plate", "vehicle_model", "service_type",
          "date", "time_slot", "bay", "notes", "appointment_status")
DB_FIELDS = {field: "Appointment_Status" if field == "appointment_status" else field for field in FIELDS}
SERVICE_TYPES = {"Oil Change", "Brake Service", "Diagnostics", "General Maintenance"}
TIME_SLOTS = {"09:00–10:30", "10:30–12:00", "13:30–15:00", "15:00–16:30"}
BAYS = {"Bay 1", "Bay 2", "Bay 3"}
APPOINTMENT_STATUSES = {"Pending", "Confirmed", "In Progress", "Completed", "Cancelled"}
STATUS_TRANSITIONS = {
    "Pending": {"Confirmed", "Cancelled"},
    "Confirmed": {"In Progress", "Cancelled"},
    "In Progress": {"Completed"},
    "Completed": set(),
    "Cancelled": set(),
}


def valid_status_transition(current, requested):
    return requested == current or requested in STATUS_TRANSITIONS.get(current, set())


def register_appointments(app, connect):
    @app.get("/api/my-service-history")
    def my_service_history():
        if g.account["Role"] != "customer":
            return {"error": "Customer access is required."}, 403
        customer_id = g.account.get("Customer_ID")
        if customer_id is None:
            return {"error": "Customer account is not linked to a customer profile."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT m.Maintenance_ID, m.Vehicle_ID,
                       v.License_Plate AS plate, CONCAT(v.Make, ' ', v.Model) AS vehicle_model,
                       a.appointment_id, a.service_type, a.date AS Appointment_Date,
                       a.time_slot, a.bay, a.Appointment_Status AS appointment_status,
                       m.Mechanic_Name, m.Mileage, m.Service_Details,
                       m.Labor_Cost, m.Service_Charge, m.Parts_Cost, m.Total_Cost,
                       m.Service_Date, m.Next_Service_Date, m.Status AS Maintenance_Status
                FROM MAINTENANCE_RECORD m
                JOIN VEHICLE v ON v.Vehicle_ID = m.Vehicle_ID
                LEFT JOIN WORKSHOP_APPOINTMENT a
                  ON a.appointment_id = m.Appointment_ID
                 AND a.customer_id = v.Customer_ID
                 AND a.plate = v.License_Plate
                WHERE v.Customer_ID = %s AND m.Status = 'Completed'
                ORDER BY m.Service_Date DESC, m.Maintenance_ID DESC
            """, (customer_id,))
            rows = cursor.fetchall()

            cursor.execute("""
                SELECT NULL AS Maintenance_ID, a.appointment_id, v.Vehicle_ID,
                       v.License_Plate AS plate, CONCAT(v.Make, ' ', v.Model) AS vehicle_model,
                       a.service_type, a.date AS Appointment_Date, a.time_slot, a.bay,
                       a.Appointment_Status AS appointment_status,
                       NULL AS Mechanic_Name, NULL AS Mileage, NULL AS Service_Details,
                       NULL AS Labor_Cost, NULL AS Service_Charge, NULL AS Parts_Cost,
                       NULL AS Total_Cost, NULL AS Service_Date, NULL AS Next_Service_Date,
                       NULL AS Maintenance_Status
                FROM WORKSHOP_APPOINTMENT a
                JOIN VEHICLE v
                  ON v.Customer_ID = a.customer_id AND v.License_Plate = a.plate
                WHERE a.customer_id = %s AND a.Appointment_Status = 'Completed'
                  AND NOT EXISTS (
                      SELECT 1 FROM MAINTENANCE_RECORD m
                      WHERE m.Appointment_ID = a.appointment_id
                        AND m.Vehicle_ID = v.Vehicle_ID
                        AND m.Status = 'Completed'
                  )
                ORDER BY a.date DESC, a.appointment_id DESC
            """, (customer_id,))
            rows.extend(cursor.fetchall())

            maintenance_ids = [row["Maintenance_ID"] for row in rows if row.get("Maintenance_ID") is not None]
            parts_by_maintenance = {maintenance_id: [] for maintenance_id in maintenance_ids}
            if maintenance_ids:
                placeholders = ", ".join(["%s"] * len(maintenance_ids))
                cursor.execute(f"""
                    SELECT mp.Maintenance_ID, sp.part_name AS Part_Name,
                           mp.Quantity_Used, mp.Unit_Price
                    FROM MAINTENANCE_PART mp
                    JOIN spare_parts sp ON sp.part_id = mp.Part_ID
                    WHERE mp.Maintenance_ID IN ({placeholders})
                    ORDER BY mp.Maintenance_Part_ID
                """, tuple(maintenance_ids))
                for part in cursor.fetchall():
                    unit_price = Decimal(str(part["Unit_Price"])).quantize(Decimal("0.01"))
                    quantity = int(part["Quantity_Used"])
                    parts_by_maintenance[part["Maintenance_ID"]].append({
                        "Part_Name": part["Part_Name"],
                        "Quantity_Used": quantity,
                        "Unit_Price": f"{unit_price:.2f}",
                        "Line_Total": f"{(unit_price * quantity).quantize(Decimal('0.01')):.2f}",
                    })

            for row in rows:
                row["parts"] = parts_by_maintenance.get(row.get("Maintenance_ID"), [])
                for key in ("Appointment_Date", "Service_Date", "Next_Service_Date"):
                    if row.get(key) is not None and hasattr(row[key], "isoformat"):
                        row[key] = row[key].isoformat()
            rows.sort(
                key=lambda row: row.get("Service_Date") or row.get("Appointment_Date") or "",
                reverse=True,
            )
            return jsonify(rows)

    @app.post("/api/my-appointments/<int:appointment_id>/cancel")
    def cancel_my_appointment(appointment_id):
        if g.account["Role"] != "customer":
            return {"error": "Customer access is required."}, 403
        customer_id = g.account.get("Customer_ID")
        if customer_id is None:
            return {"error": "Customer account is not linked to a customer profile."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT Appointment_Status
                FROM WORKSHOP_APPOINTMENT
                WHERE appointment_id = %s AND customer_id = %s
                FOR UPDATE
            """, (appointment_id, customer_id))
            appointment = cursor.fetchone()
            if appointment is None:
                return {"error": "Appointment not found."}, 404
            if appointment["Appointment_Status"] not in {"Pending", "Confirmed"}:
                return {"error": "Only pending or confirmed appointments can be cancelled."}, 409

            cursor.execute("""
                UPDATE WORKSHOP_APPOINTMENT
                SET Appointment_Status = 'Cancelled'
                WHERE appointment_id = %s AND customer_id = %s
                  AND Appointment_Status IN ('Pending', 'Confirmed')
            """, (appointment_id, customer_id))
            if cursor.rowcount == 0:
                return {"error": "Only pending or confirmed appointments can be cancelled."}, 409
            db.commit()
            return {"message": "Appointment cancelled."}

    @app.route("/api/appointments", methods=["GET", "POST"])
    @app.route("/api/appointments/<int:appointment_id>", methods=["PUT", "DELETE"])
    def appointment_records(appointment_id=None):
        role = g.account["Role"]
        customer = role == "customer"
        if not customer and role not in {"admin", "superadmin"}:
            return {"error": "Workshop staff access is required to manage appointments."}, 403
        owner = g.account["Customer_ID"] if customer else None
        if customer and appointment_id is not None:
            return {"error": "Workshop staff manage existing appointments."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            if request.method == "GET":
                columns = ", ".join(
                    f"{DB_FIELDS[field]} AS {field}" for field in FIELDS
                )
                sql = f"SELECT appointment_id, customer_id, {columns} FROM WORKSHOP_APPOINTMENT"
                if customer:
                    cursor.execute(sql + " WHERE customer_id = %s AND Appointment_Status IN ('Pending', 'Confirmed', 'In Progress')", (owner,))
                else:
                    cursor.execute(sql)
                rows = cursor.fetchall()
                for row in rows:
                    row["date"] = row["date"].isoformat()
                return jsonify(rows)

            current_status = None
            if appointment_id is not None:
                cursor.execute(
                    "SELECT appointment_id, Appointment_Status FROM WORKSHOP_APPOINTMENT WHERE appointment_id = %s FOR UPDATE",
                    (appointment_id,),
                )
                current = cursor.fetchone()
                if not current:
                    return {"error": "Appointment not found."}, 404
                current_status = current["Appointment_Status"]
            if request.method == "DELETE":
                cursor.execute("DELETE FROM WORKSHOP_APPOINTMENT WHERE appointment_id = %s", (appointment_id,))
                db.commit()
                return "", 204

            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return {"error": "Provide appointment details."}, 400
            if customer:
                vehicle_id = data.get("vehicle_id")
                if type(vehicle_id) is not int or not 0 < vehicle_id <= 4294967295:
                    return {"error": "Select one of your vehicles."}, 400
                cursor.execute("""
                    SELECT c.Cus_Name AS customer_name, c.Phone AS phone,
                           v.License_Plate AS plate, CONCAT(v.Make, ' ', v.Model) AS vehicle_model
                    FROM VEHICLE v JOIN CUSTOMER c ON c.Customer_ID = v.Customer_ID
                    WHERE v.Vehicle_ID = %s AND v.Customer_ID = %s FOR UPDATE
                """, (vehicle_id, owner))
                vehicle = cursor.fetchone()
                if not vehicle:
                    return {"error": "Select one of your own vehicles."}, 403
                data.update(vehicle)
                data["appointment_status"] = "Pending"

            data.setdefault("appointment_status", "Pending")
            data.setdefault("notes", "")
            for field, limit in zip(FIELDS, (100, 40, 20, 105, 40, 10, 20, 20, 1000, 20)):
                value = data.get(field)
                if not isinstance(value, str) or len(value.strip()) > limit or (not value.strip() and field != "notes"):
                    return {"error": f"Check {field.replace('_', ' ')}."}, 400
                data[field] = value.strip()
            try:
                day = date.fromisoformat(data["date"])
                if day.isoformat() != data["date"]:
                    raise ValueError
            except ValueError:
                return {"error": "Use YYYY-MM-DD for the appointment date."}, 400
            if (data["service_type"] not in SERVICE_TYPES or data["time_slot"] not in TIME_SLOTS
                    or data["bay"] not in BAYS or data["appointment_status"] not in APPOINTMENT_STATUSES):
                return {"error": "Select valid appointment options."}, 400

            if appointment_id is None and data["appointment_status"] != "Pending":
                return {"error": "New appointments must start as Pending."}, 400

            if appointment_id is not None and not valid_status_transition(
                current_status, data["appointment_status"]
            ):
                return {"error": f"Appointment status cannot change from {current_status} to {data['appointment_status']}."}, 409

            values = tuple(data[field] for field in FIELDS)
            try:
                if appointment_id is None:
                    columns = ", ".join(f"`{DB_FIELDS[field]}`" for field in FIELDS)
                    markers = ", ".join(["%s"] * (len(FIELDS) + 1))
                    cursor.execute(
                        f"INSERT INTO WORKSHOP_APPOINTMENT (customer_id, {columns}) VALUES ({markers})",
                        (owner, *values),
                    )
                    db.commit()
                    return {"appointment_id": cursor.lastrowid}, 201
                assignments = ", ".join(f"`{DB_FIELDS[field]}` = %s" for field in FIELDS)
                cursor.execute(
                    f"UPDATE WORKSHOP_APPOINTMENT SET {assignments} WHERE appointment_id = %s",
                    (*values, appointment_id),
                )
                db.commit()
            except IntegrityError as error:
                if error.errno != 1062:
                    raise
                return {"error": "That bay is already booked for the selected time."}, 409
            return "", 204
