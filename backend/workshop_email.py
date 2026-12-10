import io
import json
import logging
import os
import re
import secrets
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage

from flask import g, request
from werkzeug.security import check_password_hash, generate_password_hash


def configured():
    return bool(os.getenv("WORKSHOP_SMTP_HOST") and os.getenv("WORKSHOP_SMTP_FROM"))


def deliver(recipient, subject, body, document=None):
    message = EmailMessage()
    message["From"] = os.environ["WORKSHOP_SMTP_FROM"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    if document:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        output = io.BytesIO()
        pdf = canvas.Canvas(output, pagesize=A4)
        pdf.setTitle(subject)
        pdf.setFont("Helvetica-Bold", 20)
        pdf.drawString(48, 770, document["title"])
        pdf.setFont("Helvetica", 12)
        for index, line in enumerate(document["lines"]):
            pdf.drawString(48, 725 - 24 * index, line)
        pdf.save()
        message.add_attachment(output.getvalue(), maintype="application", subtype="pdf",
                               filename=document["filename"])
    host = os.environ["WORKSHOP_SMTP_HOST"]
    implicit_tls = os.getenv("WORKSHOP_SMTP_MODE", "starttls").lower() == "ssl"
    port = int(os.getenv("WORKSHOP_SMTP_PORT", "465" if implicit_tls else "587"))
    context = ssl.create_default_context()
    client = (smtplib.SMTP_SSL(host, port, context=context, timeout=6) if implicit_tls
              else smtplib.SMTP(host, port, timeout=6))
    with client:
        if not implicit_tls:
            client.starttls(context=context)
        if os.getenv("WORKSHOP_SMTP_USER"):
            client.login(os.environ["WORKSHOP_SMTP_USER"], os.getenv("WORKSHOP_SMTP_PASSWORD", ""))
        client.send_message(message)


def enqueue(cursor, key, recipient, subject, body, document=None):
    cursor.execute("""
        INSERT INTO WORKSHOP_EMAIL_QUEUE
            (Event_Key, Recipient, Subject, Body, Document_JSON, Next_Attempt)
        VALUES (%s, %s, %s, %s, %s, UTC_TIMESTAMP())
        ON DUPLICATE KEY UPDATE Event_Key = Event_Key
    """, (key, recipient, subject, body, json.dumps(document) if document else None))


def password_notice(cursor, account_id):
    if not configured():
        return
    cursor.execute("SELECT Verified_Address FROM ACCOUNT_EMAIL WHERE Account_ID = %s", (account_id,))
    row = cursor.fetchone()
    if row and row["Verified_Address"]:
        enqueue(cursor, "password:" + secrets.token_hex(16), row["Verified_Address"],
                "Workshop account password changed",
                "Your workshop account password was changed. If you did not request this, contact your workshop.")


def payment_notice(cursor, record, kind, simulated=False):
    if not configured():
        return
    cursor.execute("""
        SELECT e.Verified_Address FROM ACCOUNT_EMAIL e
        JOIN WORKSHOP_ACCOUNT a ON a.Account_ID = e.Account_ID
        WHERE a.Customer_ID = %s AND a.Active = TRUE
    """, (record["Customer_ID"],))
    row = cursor.fetchone()
    if not row or not row["Verified_Address"]:
        return
    number = record["Payment_ID"]
    title = f"{kind} #{number}"
    lines = [f"Customer: {record['Customer_Name']}", f"Appointment: #{record['Appointment_ID']}",
             f"Service: {record['Appointment_Service']}", f"Service date: {record['Appointment_Date']}",
             f"Billing record date: {record['Payment_Date']}", f"Amount: RM {record['Amount']:,.2f}",
             f"Status: {record['Payment_Status']}"]
    if kind == "Receipt":
        lines.append(f"Payment method: {record['Payment_Method']}")
    if simulated:
        lines.append("Simulated payment. No funds were collected through the app.")
    enqueue(cursor, f"{kind.lower()}:{number}", row["Verified_Address"], "Workshop " + title,
            f"Your workshop {title.lower()} is attached." + (" " + lines[-1] if simulated else ""),
            {"title": title, "lines": lines, "filename": f"{kind.lower()}-{number}.pdf"})


def send_next(connect):
    with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
        cursor.execute("""
            SELECT * FROM WORKSHOP_EMAIL_QUEUE
            WHERE Sent_At IS NULL AND Next_Attempt <= UTC_TIMESTAMP()
            ORDER BY ID LIMIT 1 FOR UPDATE
        """)
        row = cursor.fetchone()
        if not row:
            return False
        try:
            document = json.loads(row["Document_JSON"]) if row["Document_JSON"] else None
            deliver(row["Recipient"], row["Subject"], row["Body"], document)
        except Exception as error:
            logging.warning("Workshop email %s deferred (%s)", row["ID"], type(error).__name__)
            delay = min(3600, 30 * 2 ** min(row["Attempts"], 7))
            cursor.execute("""UPDATE WORKSHOP_EMAIL_QUEUE SET Attempts = Attempts + 1,
                Next_Attempt = DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s SECOND) WHERE ID = %s""",
                           (delay, row["ID"]))
        else:
            cursor.execute("UPDATE WORKSHOP_EMAIL_QUEUE SET Sent_At = UTC_TIMESTAMP() WHERE ID = %s",
                           (row["ID"],))
        db.commit()
        return True


def register_email(app, connect):
    worker = None
    lock = threading.Lock()

    def work():
        while True:
            try:
                if send_next(connect):
                    continue
            except Exception as error:
                logging.warning("Workshop email queue unavailable (%s)", type(error).__name__)
            time.sleep(10)

    @app.before_request
    def start_mail_worker():
        nonlocal worker
        if configured() and not app.testing:
            with lock:
                if worker is None or not worker.is_alive():
                    worker = threading.Thread(target=work, daemon=True, name="workshop-email")
                    worker.start()

    @app.get("/api/account-email")
    def email_status():
        if not configured():
            return {"enabled": False}
        with connect() as db, db.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT Verified_Address, Pending_Address FROM ACCOUNT_EMAIL WHERE Account_ID = %s",
                           (g.account["Account_ID"],))
            return {"enabled": True, **(cursor.fetchone() or {})}

    @app.post("/api/account-email/request")
    def request_code():
        if not configured():
            return {"error": "Workshop email delivery has not been configured."}, 503
        data = request.get_json(silent=True)
        address = data.get("address") if isinstance(data, dict) else None
        if not isinstance(address, str) or len(address) > 254 or not re.fullmatch(
                r"[A-Za-z0-9_+.%'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", address):
            return {"error": "Enter a valid email address."}, 400
        account_id = g.account["Account_ID"]
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""INSERT INTO ACCOUNT_EMAIL (Account_ID) VALUES (%s)
                ON DUPLICATE KEY UPDATE Account_ID = Account_ID""", (account_id,))
            cursor.execute("""SELECT Requested_At > UTC_TIMESTAMP() - INTERVAL 60 SECOND AS Recent
                FROM ACCOUNT_EMAIL WHERE Account_ID = %s FOR UPDATE""", (account_id,))
            if cursor.fetchone()["Recent"]:
                return {"error": "Wait one minute before requesting another code."}, 429
            code = f"{secrets.randbelow(1000000):06d}"
            cursor.execute("""UPDATE ACCOUNT_EMAIL SET Pending_Address = %s, Code_Hash = %s,
                Requested_At = UTC_TIMESTAMP(), Code_Expires = UTC_TIMESTAMP() + INTERVAL 10 MINUTE,
                Attempts = 0 WHERE Account_ID = %s""", (address, generate_password_hash(code), account_id))
            try:
                deliver(address, "Verify your workshop email", f"Your verification code is {code}. It expires in 10 minutes.")
            except (OSError, ValueError, smtplib.SMTPException):
                return {"error": "The workshop could not send the code. Check the address or contact the workshop."}, 503
            db.commit()
        return "", 204

    @app.post("/api/account-email/confirm")
    def confirm_code():
        if not configured():
            return {"error": "Workshop email delivery has not been configured."}, 503
        data = request.get_json(silent=True)
        code = data.get("code") if isinstance(data, dict) else None
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            return {"error": "Enter the six-digit code."}, 400
        account_id = g.account["Account_ID"]
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""SELECT Code_Hash FROM ACCOUNT_EMAIL WHERE Account_ID = %s AND Attempts < 5
                AND Code_Expires > UTC_TIMESTAMP() FOR UPDATE""", (account_id,))
            row = cursor.fetchone()
            if not row:
                return {"error": "Request a new verification code."}, 400
            if not check_password_hash(row["Code_Hash"], code):
                cursor.execute("UPDATE ACCOUNT_EMAIL SET Attempts = Attempts + 1 WHERE Account_ID = %s", (account_id,))
                db.commit()
                return {"error": "Incorrect verification code."}, 400
            cursor.execute("""UPDATE ACCOUNT_EMAIL SET Verified_Address = Pending_Address, Pending_Address = NULL,
                Code_Hash = NULL, Code_Expires = NULL WHERE Account_ID = %s""", (account_id,))
            db.commit()
        return "", 204
