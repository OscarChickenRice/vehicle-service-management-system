from datetime import date
from decimal import Decimal, InvalidOperation

from flask import g, jsonify, request
from workshop_email import payment_notice


PAYMENT_METHODS = {"Cash", "Card", "Online Banking"}
PAYMENT_STATUSES = {"Pending", "Paid", "Refunded"}
MAX_AMOUNT = Decimal("99999999.99")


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


def payment_values(data):
    """Validate a payment request and return SQL values in column order."""
    customer_id = _positive_id(data.get("customer_id"), "customer")
    appointment_id = _positive_id(data.get("appointment_id"), "appointment")

    try:
        amount = Decimal(str(data.get("amount", "")).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a valid payment amount.") from None
    if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
        raise ValueError("Payment amount must be greater than 0 and no more than 99,999,999.99.")
    if amount.as_tuple().exponent < -2:
        raise ValueError("Payment amount can have at most 2 decimal places.")

    method = data.get("payment_method")
    if not isinstance(method, str) or method not in PAYMENT_METHODS:
        raise ValueError("Select Cash, Card, or Online Banking as the payment method.")
    status = data.get("payment_status")
    if not isinstance(status, str) or status not in PAYMENT_STATUSES:
        raise ValueError("Select Pending, Paid, or Refunded as the payment status.")

    raw_date = data.get("payment_date")
    if not isinstance(raw_date, str):
        raise ValueError("Use YYYY-MM-DD for the payment date.")
    try:
        payment_date = date.fromisoformat(raw_date.strip())
        if payment_date.isoformat() != raw_date.strip():
            raise ValueError
    except ValueError:
        raise ValueError("Use YYYY-MM-DD for the payment date.") from None

    return customer_id, appointment_id, amount, method, status, payment_date


def register_payments(app, connect):
    @app.get("/api/my-payments")
    def my_payments():
        if g.account["Role"] != "customer":
            return {"error": "Customer access is required."}, 403

        customer_id = g.account["Customer_ID"]

        if customer_id is None:
            return {
                "error": "Customer account is not linked to a customer profile."
            }, 403
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT
                    p.Payment_ID,
                    p.Appointment_ID,
                    a.date AS Appointment_Date,
                    a.service_type AS Appointment_Service,
                    p.Amount,
                    p.Payment_Method,
                    p.Payment_Status,
                    p.Payment_Date
                FROM PAYMENT p
                JOIN WORKSHOP_APPOINTMENT a
                    ON a.appointment_id = p.Appointment_ID
                WHERE p.Customer_ID = %s
                ORDER BY p.Payment_Date DESC, p.Payment_ID DESC
            """, (customer_id,))

            rows = cursor.fetchall()

            for row in rows:
                if row["Appointment_Date"]:
                    row["Appointment_Date"] = row["Appointment_Date"].isoformat()

                if row["Payment_Date"]:
                    row["Payment_Date"] = row["Payment_Date"].isoformat()

            return jsonify(rows)

    @app.post("/api/my-payments/<int:payment_id>/pay")
    def pay_my_payment(payment_id):
        if g.account["Role"] != "customer":
            return {"error": "Customer access is required."}, 403

        customer_id = g.account.get("Customer_ID")
        if customer_id is None:
            return {"error": "Customer account is not linked to a customer profile."}, 403

        data = request.get_json(silent=True)
        if not isinstance(data, dict) or set(data) != {"payment_method"}:
            return {"error": "Choose a payment method to continue."}, 400
        method = data.get("payment_method")
        if not isinstance(method, str) or method not in PAYMENT_METHODS:
            return {"error": "Select Cash, Card, or Online Banking as the payment method."}, 400

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT Payment_ID, Payment_Status
                FROM PAYMENT
                WHERE Payment_ID = %s AND Customer_ID = %s
                FOR UPDATE
            """, (payment_id, customer_id))
            payment = cursor.fetchone()
            if payment is None:
                return {"error": "Payment not found."}, 404
            if payment["Payment_Status"] != "Pending":
                return {"error": "Only pending payments can be paid."}, 409

            cursor.execute("""
                UPDATE PAYMENT
                SET Payment_Method = %s, Payment_Status = 'Paid', Payment_Date = CURRENT_DATE
                WHERE Payment_ID = %s AND Customer_ID = %s AND Payment_Status = 'Pending'
            """, (method, payment_id, customer_id))
            if cursor.rowcount == 0:
                return {"error": "Only pending payments can be paid."}, 409

            cursor.execute("""
                SELECT p.Payment_ID, p.Customer_ID, c.Cus_Name AS Customer_Name,
                       c.Phone AS Customer_Phone, p.Appointment_ID, a.date AS Appointment_Date,
                       a.service_type AS Appointment_Service, p.Amount, p.Payment_Method,
                       p.Payment_Status, p.Payment_Date
                FROM PAYMENT p
                JOIN CUSTOMER c ON c.Customer_ID = p.Customer_ID
                JOIN WORKSHOP_APPOINTMENT a ON a.appointment_id = p.Appointment_ID
                WHERE p.Payment_ID = %s AND p.Customer_ID = %s
            """, (payment_id, customer_id))
            record = cursor.fetchone()
            payment_notice(cursor, record, "Receipt", simulated=True)
            db.commit()
            record["Appointment_Date"] = record["Appointment_Date"].isoformat()
            record["Payment_Date"] = record["Payment_Date"].isoformat()
            return jsonify(record)

    @app.route("/api/payments", methods=["GET", "POST"])
    @app.route("/api/payments/<int:payment_id>", methods=["GET", "PUT", "DELETE"])
    def payment_records(payment_id=None):
        if g.account["Role"] not in {"admin", "superadmin"}:
            return {"error": "Workshop staff access is required to manage payments."}, 403

        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            if request.method == "GET":
                sql = """
                    SELECT p.Payment_ID, p.Customer_ID, c.Cus_Name AS Customer_Name,
                           c.Phone AS Customer_Phone, p.Appointment_ID, a.date AS Appointment_Date,
                           a.service_type AS Appointment_Service, p.Amount, p.Payment_Method,
                           p.Payment_Status, p.Payment_Date
                    FROM PAYMENT p
                    JOIN CUSTOMER c ON c.Customer_ID = p.Customer_ID
                    JOIN WORKSHOP_APPOINTMENT a ON a.appointment_id = p.Appointment_ID
                """
                if payment_id is not None:
                    cursor.execute(sql + " WHERE p.Payment_ID = %s", (payment_id,))
                    record = cursor.fetchone()
                    if record is None:
                        return {"error": "Payment not found."}, 404
                    record["Appointment_Date"] = record["Appointment_Date"].isoformat()
                    record["Payment_Date"] = record["Payment_Date"].isoformat()
                    return jsonify(record)

                query = (request.args.get("q") or "").strip()
                if query:
                    like = f"%{query}%"
                    cursor.execute(sql + """
                        WHERE CAST(p.Payment_ID AS CHAR) LIKE %s
                           OR c.Cus_Name LIKE %s OR c.Phone LIKE %s
                           OR CAST(p.Appointment_ID AS CHAR) LIKE %s
                           OR p.Payment_Method LIKE %s OR p.Payment_Status LIKE %s
                           OR CAST(p.Amount AS CHAR) LIKE %s
                        ORDER BY p.Payment_Date DESC, p.Payment_ID DESC
                    """, (like, like, like, like, like, like, like))
                else:
                    cursor.execute(sql + " ORDER BY p.Payment_Date DESC, p.Payment_ID DESC")
                rows = cursor.fetchall()
                for row in rows:
                    row["Appointment_Date"] = row["Appointment_Date"].isoformat()
                    row["Payment_Date"] = row["Payment_Date"].isoformat()
                return jsonify(rows)

            if request.method == "DELETE":
                cursor.execute("SELECT Payment_ID FROM PAYMENT WHERE Payment_ID = %s FOR UPDATE", (payment_id,))
                if cursor.fetchone() is None:
                    return {"error": "Payment not found."}, 404
                cursor.execute("DELETE FROM PAYMENT WHERE Payment_ID = %s", (payment_id,))
                db.commit()
                return "", 204

            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return {"error": "Provide payment details as a JSON object."}, 400
            try:
                values = payment_values(data)
            except ValueError as error:
                return {"error": str(error)}, 400

            customer_id, appointment_id, amount, method, status, payment_date = values
            cursor.execute("""
                SELECT appointment_id FROM WORKSHOP_APPOINTMENT
                WHERE appointment_id = %s AND customer_id = %s FOR UPDATE
            """, (appointment_id, customer_id))
            if cursor.fetchone() is None:
                return {"error": "The selected appointment is not linked to the selected customer."}, 400

            previous_status = None
            if payment_id is None:
                cursor.execute("""
                    INSERT INTO PAYMENT
                        (Customer_ID, Appointment_ID, Amount, Payment_Method, Payment_Status, Payment_Date)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, values)
                payment_id = cursor.lastrowid
            else:
                cursor.execute("SELECT Payment_Status FROM PAYMENT WHERE Payment_ID = %s FOR UPDATE", (payment_id,))
                previous = cursor.fetchone()
                if previous is None:
                    return {"error": "Payment not found."}, 404
                previous_status = previous["Payment_Status"]
                cursor.execute("""
                    UPDATE PAYMENT SET Customer_ID = %s, Appointment_ID = %s, Amount = %s,
                        Payment_Method = %s, Payment_Status = %s, Payment_Date = %s
                    WHERE Payment_ID = %s
                """, (*values, payment_id))

            cursor.execute("""
                SELECT p.Payment_ID, p.Customer_ID, c.Cus_Name AS Customer_Name,
                       c.Phone AS Customer_Phone, p.Appointment_ID, a.date AS Appointment_Date,
                       a.service_type AS Appointment_Service, p.Amount, p.Payment_Method,
                       p.Payment_Status, p.Payment_Date
                FROM PAYMENT p
                JOIN CUSTOMER c ON c.Customer_ID = p.Customer_ID
                JOIN WORKSHOP_APPOINTMENT a ON a.appointment_id = p.Appointment_ID
                WHERE p.Payment_ID = %s
            """, (payment_id,))
            record = cursor.fetchone()
            if request.method == "POST":
                payment_notice(cursor, record, "Invoice")
            if status == "Paid" and previous_status != "Paid":
                payment_notice(cursor, record, "Receipt")
            db.commit()
            record["Appointment_Date"] = record["Appointment_Date"].isoformat()
            record["Payment_Date"] = record["Payment_Date"].isoformat()
            return jsonify(record), 201 if request.method == "POST" else 200
