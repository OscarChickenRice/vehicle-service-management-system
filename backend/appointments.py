from datetime import date

from flask import g, jsonify, request
from mysql.connector import IntegrityError


FIELDS = ("customer_name", "phone", "plate", "vehicle_model", "service_type",
          "date", "time_slot", "bay", "notes", "status")
SERVICE_TYPES = {"Oil Change", "Brake Service", "Diagnostics", "General Maintenance"}
TIME_SLOTS = {"09:00–10:30", "10:30–12:00", "13:30–15:00", "15:00–16:30"}
BAYS = {"Bay 1", "Bay 2", "Bay 3"}
STATUSES = {"Scheduled", "Checked-In", "In Progress", "Completed", "Cancelled"}


def register_appointments(app, connect):
    @app.route("/api/appointments", methods=["GET", "POST"])
    @app.route("/api/appointments/<int:appointment_id>", methods=["PUT", "DELETE"])
    def appointment_records(appointment_id=None):
        customer = g.account["Role"] == "customer"
        owner = g.account["Customer_ID"] if customer else None
        if customer and appointment_id is not None:
            return {"error": "Workshop staff manage existing appointments."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            if request.method == "GET":
                columns = ", ".join(FIELDS)
                sql = f"SELECT appointment_id, customer_id, {columns} FROM WORKSHOP_APPOINTMENT"
                cursor.execute(sql + " WHERE customer_id = %s", (owner,)) if customer else cursor.execute(sql)
                rows = cursor.fetchall()
                for row in rows:
                    row["date"] = row["date"].isoformat()
                return jsonify(rows)

            if appointment_id is not None:
                cursor.execute(
                    "SELECT appointment_id FROM WORKSHOP_APPOINTMENT WHERE appointment_id = %s FOR UPDATE",
                    (appointment_id,),
                )
                if not cursor.fetchone():
                    return {"error": "Appointment not found."}, 404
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
                data["status"] = "Scheduled"

            data.setdefault("status", "Scheduled")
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
                    or data["bay"] not in BAYS or data["status"] not in STATUSES):
                return {"error": "Select valid appointment options."}, 400

            values = tuple(data[field] for field in FIELDS)
            try:
                if appointment_id is None:
                    columns = ", ".join(FIELDS)
                    markers = ", ".join(["%s"] * (len(FIELDS) + 1))
                    cursor.execute(
                        f"INSERT INTO WORKSHOP_APPOINTMENT (customer_id, {columns}) VALUES ({markers})",
                        (owner, *values),
                    )
                    db.commit()
                    return {"appointment_id": cursor.lastrowid}, 201
                assignments = ", ".join(f"`{field}` = %s" for field in FIELDS)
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
