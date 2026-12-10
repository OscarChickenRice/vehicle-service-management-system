from datetime import date
from decimal import Decimal, InvalidOperation

from flask import g, jsonify, request


MAINTENANCE_STATUSES = {"Pending", "In Progress", "Completed"}
MAX_LABOR_COST = Decimal("99999999.99")
MAX_MILEAGE = 9_999_999


def _positive_id(value, label):
    if isinstance(value, bool):
        raise ValueError(f"Select a valid {label.lower()}.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Select a valid {label.lower()}.") from None
    if str(value).strip() != str(parsed) or not 0 < parsed <= 4294967295:
        raise ValueError(f"Select a valid {label.lower()}.")
    return parsed


def _non_negative_int(value, label, maximum):
    if isinstance(value, bool):
        raise ValueError(f"Enter a valid {label.lower()}.")
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(f"Enter a valid {label.lower()}.") from None
    if not 0 <= parsed <= maximum:
        raise ValueError(f"{label} must be between 0 and {maximum:,}.")
    return parsed


def _parse_money(value, label):
    raw = "0" if value is None or str(value).strip() == "" else str(value).strip()
    try:
        amount = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValueError(f"Enter a valid {label.lower()}.") from None
    if not amount.is_finite() or amount < 0 or amount > MAX_LABOR_COST:
        raise ValueError(f"{label} must be between 0.00 and 99,999,999.99.")
    if amount.as_tuple().exponent < -2:
        raise ValueError(f"{label} can have at most 2 decimal places.")
    return amount.quantize(Decimal("0.01"))


def _parse_date(raw, label, *, required=True):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValueError(f"Use YYYY-MM-DD for the {label.lower()}.")
        return None
    if not isinstance(raw, str):
        raise ValueError(f"Use YYYY-MM-DD for the {label.lower()}.")
    cleaned = raw.strip()
    try:
        parsed = date.fromisoformat(cleaned)
        if parsed.isoformat() != cleaned:
            raise ValueError
    except ValueError:
        raise ValueError(f"Use YYYY-MM-DD for the {label.lower()}.") from None
    return parsed


def maintenance_values(data):
    """Validate a maintenance request and return normalized field values."""
    raw_appointment = data.get("appointment_id")
    appointment_id = (
        None
        if raw_appointment is None or str(raw_appointment).strip() == ""
        else _positive_id(raw_appointment, "appointment")
    )
    vehicle_id = _positive_id(data.get("vehicle_id"), "vehicle")

    mechanic_name = data.get("mechanic_name")
    if not isinstance(mechanic_name, str) or not 1 <= len(mechanic_name.strip()) <= 100:
        raise ValueError("Enter a mechanic name (1–100 characters).")
    mechanic_name = mechanic_name.strip()

    mileage = _non_negative_int(data.get("mileage", 0), "Mileage", MAX_MILEAGE)

    service_details = data.get("service_details")
    if not isinstance(service_details, str) or not 1 <= len(service_details.strip()) <= 1000:
        raise ValueError("Enter service details (1–1000 characters).")
    service_details = service_details.strip()

    labor_cost = _parse_money(data.get("labor_cost", "0"), "Labor cost")
    service_charge = _parse_money(data.get("service_charge", "0"), "Service charge")

    status = data.get("status", "Pending")
    if not isinstance(status, str) or status not in MAINTENANCE_STATUSES:
        raise ValueError("Select Pending, In Progress, or Completed as the maintenance status.")

    service_date = _parse_date(data.get("service_date"), "service date", required=True)
    next_service_date = _parse_date(data.get("next_service_date"), "next service date", required=False)
    if next_service_date is not None and next_service_date < service_date:
        raise ValueError("Next service date cannot be earlier than the service date.")

    return (
        appointment_id,
        vehicle_id,
        mechanic_name,
        mileage,
        service_details,
        labor_cost,
        service_charge,
        status,
        service_date,
        next_service_date,
    )


def _format_record(record, parts):
    for key in ("Appointment_Date", "Service_Date", "Next_Service_Date"):
        if record.get(key) is not None and hasattr(record[key], "isoformat"):
            record[key] = record[key].isoformat()
    formatted_parts = []
    for part in parts:
        unit_price = Decimal(str(part["Unit_Price"])).quantize(Decimal("0.01"))
        line_total = (unit_price * int(part["Quantity_Used"])).quantize(Decimal("0.01"))
        formatted_parts.append({
            "Maintenance_Part_ID": part["Maintenance_Part_ID"],
            "Maintenance_ID": part["Maintenance_ID"],
            "Part_ID": part["Part_ID"],
            "Part_Name": part["Part_Name"],
            "Quantity_Used": int(part["Quantity_Used"]),
            "Unit_Price": f"{unit_price:.2f}",
            "Line_Total": f"{line_total:.2f}",
        })
    record["parts"] = formatted_parts
    return record


def _fetch_maintenance_list(cursor, *, maintenance_id=None, query="", owner_customer_id=None):
    sql = """
        SELECT m.Maintenance_ID, m.Appointment_ID, m.Vehicle_ID,
               v.License_Plate, v.Make, v.Model, v.`Year` AS Vehicle_Year,
               v.Customer_ID, c.Cus_Name AS Customer_Name, c.Phone AS Customer_Phone,
               a.date AS Appointment_Date, a.service_type AS Appointment_Service,
               m.Mechanic_Name, m.Mileage, m.Service_Details,
               m.Labor_Cost, m.Service_Charge, m.Parts_Cost, m.Total_Cost,
               m.Status, m.Service_Date, m.Next_Service_Date
        FROM MAINTENANCE_RECORD m
        JOIN VEHICLE v ON v.Vehicle_ID = m.Vehicle_ID
        JOIN CUSTOMER c ON c.Customer_ID = v.Customer_ID
        LEFT JOIN WORKSHOP_APPOINTMENT a
          ON a.appointment_id = m.Appointment_ID
         AND a.customer_id = v.Customer_ID
         AND a.plate = v.License_Plate
    """
    conditions = []
    params = []
    if maintenance_id is not None:
        conditions.append("m.Maintenance_ID = %s")
        params.append(maintenance_id)
    if owner_customer_id is not None:
        conditions.append("v.Customer_ID = %s")
        params.append(owner_customer_id)
    if query:
        like = f"%{query}%"
        conditions.append("""(
            CAST(m.Maintenance_ID AS CHAR) LIKE %s
            OR v.License_Plate LIKE %s OR v.Make LIKE %s OR v.Model LIKE %s
            OR c.Cus_Name LIKE %s OR m.Mechanic_Name LIKE %s
            OR m.Service_Details LIKE %s OR m.Status LIKE %s
        )""")
        params.extend([like] * 8)

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY m.Service_Date DESC, m.Maintenance_ID DESC"
    cursor.execute(sql, tuple(params))
    records = cursor.fetchall()
    if not records:
        return []

    ids = [row["Maintenance_ID"] for row in records]
    placeholders = ", ".join(["%s"] * len(ids))
    cursor.execute(f"""
        SELECT mp.Maintenance_Part_ID, mp.Maintenance_ID, mp.Part_ID,
               sp.part_name AS Part_Name, mp.Quantity_Used, mp.Unit_Price
        FROM MAINTENANCE_PART mp
        JOIN spare_parts sp ON sp.part_id = mp.Part_ID
        WHERE mp.Maintenance_ID IN ({placeholders})
        ORDER BY mp.Maintenance_Part_ID ASC
    """, tuple(ids))
    parts_by_record = {record_id: [] for record_id in ids}
    for part in cursor.fetchall():
        parts_by_record[part["Maintenance_ID"]].append(part)

    return [_format_record(row, parts_by_record[row["Maintenance_ID"]]) for row in records]


def _recalculate_costs(cursor, maintenance_id):
    cursor.execute("""
        SELECT COALESCE(SUM(Quantity_Used * Unit_Price), 0) AS parts_cost
        FROM MAINTENANCE_PART
        WHERE Maintenance_ID = %s
    """, (maintenance_id,))
    parts_cost = Decimal(str(cursor.fetchone()["parts_cost"])).quantize(Decimal("0.01"))
    cursor.execute(
        "SELECT Labor_Cost, Service_Charge FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s FOR UPDATE",
        (maintenance_id,),
    )
    costs = cursor.fetchone()
    labor_cost = Decimal(str(costs["Labor_Cost"])).quantize(Decimal("0.01"))
    service_charge = Decimal(str(costs["Service_Charge"])).quantize(Decimal("0.01"))
    total_cost = (labor_cost + service_charge + parts_cost).quantize(Decimal("0.01"))
    cursor.execute("""
        UPDATE MAINTENANCE_RECORD
        SET Parts_Cost = %s, Total_Cost = %s
        WHERE Maintenance_ID = %s
    """, (parts_cost, total_cost, maintenance_id))


def register_maintenance(app, connect):
    @app.route("/api/maintenance", methods=["GET", "POST"])
    @app.route("/api/maintenance/<int:maintenance_id>", methods=["GET", "PUT", "DELETE"])
    def maintenance_records(maintenance_id=None):
        is_customer = g.account["Role"] == "customer"
        if is_customer and request.method != "GET":
            return {"error": "Workshop staff access is required to manage maintenance records."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            if request.method == "GET":
                owner = g.account["Customer_ID"] if is_customer else None
                if maintenance_id is not None:
                    rows = _fetch_maintenance_list(cursor, maintenance_id=maintenance_id, owner_customer_id=owner)
                    if not rows:
                        return {"error": "Maintenance record not found."}, 404
                    return jsonify(rows[0])
                query = (request.args.get("q") or "").strip()
                return jsonify(_fetch_maintenance_list(cursor, query=query, owner_customer_id=owner))

            if request.method == "DELETE":
                cursor.execute(
                    "SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s FOR UPDATE",
                    (maintenance_id,),
                )
                if cursor.fetchone() is None:
                    return {"error": "Maintenance record not found."}, 404
                cursor.execute(
                    "SELECT Part_ID, Quantity_Used FROM MAINTENANCE_PART WHERE Maintenance_ID = %s FOR UPDATE",
                    (maintenance_id,),
                )
                for used in cursor.fetchall():
                    cursor.execute(
                        "UPDATE spare_parts SET quantity = quantity + %s WHERE part_id = %s",
                        (used["Quantity_Used"], used["Part_ID"]),
                    )
                cursor.execute("DELETE FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s", (maintenance_id,))
                db.commit()
                return "", 204

            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return {"error": "Provide maintenance details as a JSON object."}, 400
            try:
                (
                    appointment_id,
                    vehicle_id,
                    mechanic_name,
                    mileage,
                    service_details,
                    labor_cost,
                    service_charge,
                    status,
                    service_date,
                    next_service_date,
                ) = maintenance_values(data)
            except ValueError as error:
                return {"error": str(error)}, 400

            cursor.execute("SELECT Vehicle_ID FROM VEHICLE WHERE Vehicle_ID = %s FOR UPDATE", (vehicle_id,))
            if cursor.fetchone() is None:
                return {"error": "The selected vehicle no longer exists."}, 400

            if appointment_id is not None:
                cursor.execute(
                    "SELECT appointment_id FROM WORKSHOP_APPOINTMENT WHERE appointment_id = %s FOR UPDATE",
                    (appointment_id,),
                )
                if cursor.fetchone() is None:
                    return {"error": "The selected appointment no longer exists."}, 400
                cursor.execute("""
                    SELECT a.appointment_id
                    FROM WORKSHOP_APPOINTMENT a
                    JOIN VEHICLE v
                      ON v.License_Plate = a.plate
                     AND v.Customer_ID = a.customer_id
                    WHERE a.appointment_id = %s AND v.Vehicle_ID = %s
                    FOR UPDATE
                """, (appointment_id, vehicle_id))
                if cursor.fetchone() is None:
                    return {
                        "error": "The selected appointment does not belong to the selected vehicle and customer."
                    }, 400
                cursor.execute(
                    "SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Appointment_ID = %s FOR UPDATE",
                    (appointment_id,),
                )
                existing_for_appt = cursor.fetchone()
                if existing_for_appt is not None and existing_for_appt["Maintenance_ID"] != maintenance_id:
                    return {"error": "That appointment already has a maintenance record."}, 409

            if maintenance_id is None:
                parts_cost = Decimal("0.00")
                total_cost = (labor_cost + service_charge + parts_cost).quantize(Decimal("0.01"))
                cursor.execute("""
                    INSERT INTO MAINTENANCE_RECORD (
                        Appointment_ID, Vehicle_ID, Mechanic_Name, Mileage, Service_Details,
                        Labor_Cost, Service_Charge, Parts_Cost, Total_Cost,
                        Status, Service_Date, Next_Service_Date
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    appointment_id, vehicle_id, mechanic_name, mileage, service_details,
                    labor_cost, service_charge, parts_cost, total_cost, status, service_date, next_service_date,
                ))
                maintenance_id = cursor.lastrowid
                created = True
            else:
                cursor.execute(
                    "SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s FOR UPDATE",
                    (maintenance_id,),
                )
                if cursor.fetchone() is None:
                    return {"error": "Maintenance record not found."}, 404
                cursor.execute("""
                    UPDATE MAINTENANCE_RECORD
                    SET Appointment_ID = %s, Vehicle_ID = %s, Mechanic_Name = %s,
                        Mileage = %s, Service_Details = %s, Labor_Cost = %s,
                        Service_Charge = %s, Status = %s, Service_Date = %s,
                        Next_Service_Date = %s
                    WHERE Maintenance_ID = %s
                """, (
                    appointment_id, vehicle_id, mechanic_name,
                    mileage, service_details, labor_cost, service_charge,
                    status, service_date, next_service_date, maintenance_id,
                ))
                _recalculate_costs(cursor, maintenance_id)
                created = False

            db.commit()
            record = _fetch_maintenance_list(cursor, maintenance_id=maintenance_id)[0]
            return jsonify(record), 201 if created else 200

    @app.post("/api/maintenance/<int:maintenance_id>/parts")
    def add_maintenance_part(maintenance_id):
        if g.account["Role"] not in {"admin", "superadmin"}:
            return {"error": "Workshop staff access is required to manage maintenance parts."}, 403

        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Provide a spare part and quantity."}, 400
        try:
            part_id = _positive_id(data.get("part_id"), "spare part")
            quantity_used = _non_negative_int(data.get("quantity_used"), "Quantity used", 100_000)
            if quantity_used < 1:
                raise ValueError("Quantity used must be at least 1.")
        except ValueError as error:
            return {"error": str(error)}, 400

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute(
                "SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s FOR UPDATE",
                (maintenance_id,),
            )
            if cursor.fetchone() is None:
                return {"error": "Maintenance record not found."}, 404

            cursor.execute(
                "SELECT part_id, part_name, quantity, unit_price FROM spare_parts WHERE part_id = %s FOR UPDATE",
                (part_id,),
            )
            part = cursor.fetchone()
            if part is None:
                return {"error": "Spare part not found."}, 404
            if int(part["quantity"]) < quantity_used:
                return {
                    "error": f"Not enough stock for {part['part_name']} (available: {part['quantity']})."
                }, 409

            unit_price = Decimal(str(part["unit_price"])).quantize(Decimal("0.01"))
            cursor.execute(
                "UPDATE spare_parts SET quantity = quantity - %s WHERE part_id = %s",
                (quantity_used, part_id),
            )
            cursor.execute("""
                SELECT Maintenance_Part_ID FROM MAINTENANCE_PART
                WHERE Maintenance_ID = %s AND Part_ID = %s FOR UPDATE
            """, (maintenance_id, part_id))
            existing = cursor.fetchone()
            if existing is None:
                cursor.execute("""
                    INSERT INTO MAINTENANCE_PART (Maintenance_ID, Part_ID, Quantity_Used, Unit_Price)
                    VALUES (%s, %s, %s, %s)
                """, (maintenance_id, part_id, quantity_used, unit_price))
            else:
                cursor.execute("""
                    UPDATE MAINTENANCE_PART
                    SET Quantity_Used = Quantity_Used + %s, Unit_Price = %s
                    WHERE Maintenance_Part_ID = %s
                """, (quantity_used, unit_price, existing["Maintenance_Part_ID"]))

            _recalculate_costs(cursor, maintenance_id)
            db.commit()
            record = _fetch_maintenance_list(cursor, maintenance_id=maintenance_id)[0]
            return jsonify(record), 201

    @app.delete("/api/maintenance/<int:maintenance_id>/parts/<int:maintenance_part_id>")
    def remove_maintenance_part(maintenance_id, maintenance_part_id):
        if g.account["Role"] not in {"admin", "superadmin"}:
            return {"error": "Workshop staff access is required to manage maintenance parts."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT Maintenance_Part_ID, Part_ID, Quantity_Used
                FROM MAINTENANCE_PART
                WHERE Maintenance_Part_ID = %s AND Maintenance_ID = %s FOR UPDATE
            """, (maintenance_part_id, maintenance_id))
            used = cursor.fetchone()
            if used is None:
                return {"error": "Used spare part entry not found."}, 404

            cursor.execute(
                "UPDATE spare_parts SET quantity = quantity + %s WHERE part_id = %s",
                (used["Quantity_Used"], used["Part_ID"]),
            )
            cursor.execute(
                "DELETE FROM MAINTENANCE_PART WHERE Maintenance_Part_ID = %s",
                (maintenance_part_id,),
            )
            _recalculate_costs(cursor, maintenance_id)
            db.commit()
            record = _fetch_maintenance_list(cursor, maintenance_id=maintenance_id)[0]
            return jsonify(record), 200
