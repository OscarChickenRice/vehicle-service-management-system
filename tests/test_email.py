"""Set WORKSHOP_EMAIL_DB_TEST=1 to run against a local MySQL development server.

The integration test creates its own temporary database and captures outgoing SMTP.
"""
import os
import re
import sys
import unittest
import uuid
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

import mysql.connector
from flask import Flask

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
from auth import password_hash, register_auth
from db_config import get_database_settings
from payments import register_payments
from workshop_email import register_email, send_next


@unittest.skipUnless(os.getenv("WORKSHOP_EMAIL_DB_TEST") == "1", "requires local MySQL")
class EmailIntegrationTest(unittest.TestCase):
    def test_verified_delivery_and_payment_events(self):
        settings = asdict(get_database_settings())
        settings.pop("database")
        settings["connection_timeout"] = 5
        settings["use_pure"] = True
        name = "workshop_mail_test_" + uuid.uuid4().hex
        with mysql.connector.connect(**settings) as db, db.cursor(buffered=True) as cursor:
            cursor.execute(f"CREATE DATABASE {name} CHARACTER SET utf8mb4")
            try:
                cursor.execute(f"USE {name}")
                schema = (BACKEND / "schema.sql").read_text(encoding="utf-8-sig")
                cursor.execute(schema.split("USE vehicle_workshop;", 1)[1])
                while cursor.nextset():
                    pass
                cursor.execute("INSERT INTO WORKSHOP_ACCOUNT (Username, Password_Hash, Role) VALUES (%s,%s,'admin')",
                               ("staff", password_hash("teststaffpass")))
                db.commit()
                self.exercise(lambda: mysql.connector.connect(database=name, **settings))
            finally:
                cursor.execute(f"DROP DATABASE {name}")

    def exercise(self, connect):
        app = Flask(__name__)
        app.testing = True
        register_auth(app, connect)
        register_email(app, connect)
        register_payments(app, connect)
        client = app.test_client()

        def login(username, password):
            result = client.post("/api/login", json=dict(username=username, password=password))
            return {"Authorization": "Bearer " + result.json["token"]}

        registration = dict(username="buyer", password="testbuyerpass", Cus_Name="Test Buyer",
                            Phone="0123456789", Street_Address="Workshop Road", Zip_Code="12345")
        for optional_fields in ({}, {"Email": "   "}, {"Email": None}, {"Email": "invalid"}):
            rejected = client.post("/api/register", json={**registration, **optional_fields})
            self.assertEqual(rejected.status_code, 400)
            self.assertIn("email", rejected.json["error"].lower())
        registration["Email"] = "profile@example.invalid"
        self.assertEqual(client.post("/api/register", json=registration).status_code, 400)
        with patch("workshop_email.configured", return_value=True), patch("workshop_email.deliver") as send:
            request_code = {"email": registration["Email"]}
            self.assertEqual(client.post("/api/register/email-code", json=request_code).status_code, 204)
            self.assertEqual(client.post("/api/register/email-code", json=request_code).status_code, 429)
            signup_code = re.search(r"\b[0-9]{6}\b", send.call_args.args[2])[0]
            registration["email_code"] = signup_code
            wrong = f"{(int(signup_code) + 1) % 1000000:06d}"
            for changes in ({"Email": "another@example.invalid"}, {"email_code": wrong}):
                self.assertEqual(client.post("/api/register", json={**registration, **changes}).status_code, 400)
            self.assertEqual(client.post("/api/register", json={**registration, "username": "staff"}).status_code, 409)
            self.assertEqual(client.post("/api/register", json=registration).status_code, 201)
            self.assertEqual(client.post("/api/register", json=registration).status_code, 400)
            self.assertEqual(client.post("/api/register/email-code", json=request_code).status_code, 409)
        buyer = login("buyer", "testbuyerpass")
        staff = login("staff", "teststaffpass")
        with connect() as db, db.cursor() as cursor:
            cursor.execute("SELECT Customer_ID FROM WORKSHOP_ACCOUNT WHERE Username='buyer'")
            customer_id, = cursor.fetchone()
            cursor.execute("""INSERT INTO WORKSHOP_APPOINTMENT
                (customer_id, customer_name, phone, plate, vehicle_model, service_type, date, time_slot, bay)
                VALUES (%s,'Test Buyer','0123456789','ABC123','Car','Oil change',CURRENT_DATE,'09:00','Bay 1')""",
                           (customer_id,))
            appointment_id = cursor.lastrowid
            db.commit()
        payload = dict(customer_id=customer_id, appointment_id=appointment_id, amount="42.50",
                       payment_method="Cash", payment_status="Pending", payment_date="2026-12-10")
        env = {"WORKSHOP_SMTP_HOST": "mail.invalid", "WORKSHOP_SMTP_FROM": "workshop@example.invalid",
               "WORKSHOP_SMTP_MODE": "starttls", "WORKSHOP_SMTP_PORT": "587", "WORKSHOP_SMTP_USER": ""}
        with patch.dict(os.environ, env), patch("workshop_email.smtplib.SMTP") as smtp:
            transport = smtp.return_value
            self.assertEqual(client.get("/api/account-email").status_code, 401)
            self.assertEqual(client.get("/api/account-email", headers=buyer).json["Verified_Address"], registration["Email"])
            address = {"address": "buyer@example.invalid"}
            self.assertEqual(client.post("/api/account-email/request", json=address, headers=buyer).status_code, 204)
            verification = transport.send_message.call_args.args[0]
            code = re.search(r"\b[0-9]{6}\b", verification.get_content())[0]
            self.assertEqual(client.post("/api/account-email/request", json=address, headers=buyer).status_code, 429)
            wrong_code = f"{(int(code) + 1) % 1000000:06d}"
            self.assertEqual(client.post("/api/account-email/confirm", json={"code": wrong_code}, headers=buyer).status_code, 400)
            self.assertEqual(client.post("/api/account-email/confirm", json={"code": code}, headers=buyer).status_code, 204)
            self.assertEqual(client.post("/api/account-email/confirm", json={"code": code}, headers=buyer).status_code, 400)
            self.assertEqual(client.get("/api/account-email", headers=buyer).json["Verified_Address"], address["address"])
            created = client.post("/api/payments", json=payload, headers=staff)
            self.assertEqual(created.status_code, 201)
            number = created.json["Payment_ID"]
            pay_url = f"/api/my-payments/{number}/pay"
            self.assertEqual(client.post(pay_url, json={"payment_method": "Card"}, headers=buyer).status_code, 200)
            self.assertEqual(client.post(pay_url, json={"payment_method": "Card"}, headers=buyer).status_code, 409)
            payload["payment_status"] = "Paid"
            self.assertEqual(client.put(f"/api/payments/{number}", json=payload, headers=staff).status_code, 200)
            self.assertEqual(client.post("/api/change-password", headers=buyer, json={
                "current_password": "testbuyerpass", "new_password": "changedbuyerpass"}).status_code, 204)
            while send_next(connect):
                pass
            messages = [c.args[0] for c in transport.send_message.call_args_list]
            self.assertEqual([m["Subject"] for m in messages], [
                "Verify your workshop email", f"Workshop Invoice #{number}", f"Workshop Receipt #{number}",
                "Workshop account password changed"])
            self.assertTrue(all(m["To"] == address["address"] for m in messages))
            self.assertIn("Simulated payment", messages[2].get_body().get_content())
            for message in messages[1:3]:
                attachment, = message.iter_attachments()
                self.assertEqual(attachment.get_content_type(), "application/pdf")
                self.assertTrue(attachment.get_payload(decode=True).startswith(b"%PDF-"))
            self.assertNotIn("changedbuyerpass", messages[-1].as_string())
            with connect() as db, db.cursor() as cursor:
                cursor.execute("SELECT Account_ID FROM WORKSHOP_ACCOUNT WHERE Customer_ID = %s", (customer_id,))
                account_id, = cursor.fetchone()
            reset = client.put(f"/api/accounts/{account_id}", headers=staff,
                               json={"active": True, "password": "newbuyerreset"})
            self.assertEqual(reset.status_code, 204)
            with patch.object(transport, "send_message", side_effect=OSError("offline")), self.assertLogs(level="WARNING"):
                self.assertTrue(send_next(connect))
            self.assertFalse(send_next(connect))
            with connect() as db, db.cursor() as cursor:
                cursor.execute("UPDATE WORKSHOP_EMAIL_QUEUE SET Next_Attempt = UTC_TIMESTAMP() WHERE Sent_At IS NULL AND Attempts = 1")
                self.assertEqual(cursor.rowcount, 1)
                db.commit()
            self.assertTrue(send_next(connect))
            self.assertFalse(send_next(connect))
            retry_message = transport.send_message.call_args.args[0]
            self.assertEqual(retry_message["Subject"], "Workshop account password changed")
            self.assertNotIn("newbuyerreset", retry_message.as_string())

            with connect() as db, db.cursor() as cursor:
                cursor.execute("INSERT INTO WORKSHOP_ACCOUNT (Username, Password_Hash, Role) VALUES ('chief',%s,'superadmin')",
                               (password_hash("chief-password"),))
                cursor.execute("""INSERT INTO ACCOUNT_EMAIL (Account_ID, Verified_Address)
                    SELECT Account_ID, CONCAT(Username,'@example.invalid') FROM WORKSHOP_ACCOUNT
                    WHERE Role IN ('admin','superadmin')""")
                db.commit()
            before = transport.send_message.call_count
            for email in ("chief@example.invalid", "absent@example.invalid"):
                self.assertEqual(client.post("/api/recovery/request", json={"email": email}).status_code, 200)
            self.assertEqual(transport.send_message.call_count, before)
            for user, old_password in (("buyer", "newbuyerreset"), ("staff", "teststaffpass")):
                old_session = login(user, old_password)
                email = {"email": f"{user}@example.invalid"}
                self.assertEqual(client.post("/api/recovery/request", json=email).status_code, 200)
                letter = transport.send_message.call_args.args[0].get_content()
                self.assertIn("login ID is " + user, letter)
                code = re.search(r"\b[0-9]{6}\b", letter)[0]
                fields = {"username": user, "new_password": "recoveredpass", "code": code}
                self.assertEqual(client.post("/api/recovery/reset", json={**fields, "username": "chief"}).status_code, 400)
                self.assertEqual(client.post("/api/recovery/reset", json=fields).status_code, 204)
                self.assertEqual(client.post("/api/recovery/reset", json=fields).status_code, 400)
                self.assertEqual(client.get("/api/account-email", headers=old_session).status_code, 401)
                login(user, "recoveredpass")
