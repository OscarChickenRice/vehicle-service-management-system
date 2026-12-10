import hashlib
import logging
import re
import secrets
import smtplib

from flask import request
from werkzeug.security import check_password_hash, generate_password_hash
import workshop_email


def register_recovery(app, connect, password_hash):
    @app.post("/api/recovery/request")
    def request_recovery():
        if not workshop_email.configured():
            return {"error": "Workshop email is unavailable."}, 503
        data = request.get_json(silent=True)
        address = data.get("email") if isinstance(data, dict) else None
        if not isinstance(address, str) or len(address) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", address):
            return {"error": "Enter your verified email address."}, 400
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""SELECT a.Account_ID, a.Username, a.Password_Hash, e.Verified_Address
                FROM WORKSHOP_ACCOUNT a JOIN ACCOUNT_EMAIL e ON e.Account_ID=a.Account_ID
                WHERE a.Active=TRUE AND a.Role IN ('admin','customer') AND e.Verified_Address=%s
                FOR UPDATE""", (address,))
            for account in cursor.fetchall():
                key = (account["Account_ID"],)
                cursor.execute("""SELECT Account_ID FROM ACCOUNT_RECOVERY WHERE Account_ID=%s
                    AND Requested_At > UTC_TIMESTAMP() - INTERVAL 1 MINUTE""", key)
                if cursor.fetchone():
                    continue
                code = f"{secrets.randbelow(1000000):06d}"
                cursor.execute("""REPLACE INTO ACCOUNT_RECOVERY
                    (Account_ID, Code_Hash, Email_Address, Password_State, Requested_At)
                    VALUES (%s,%s,%s,%s,UTC_TIMESTAMP())""", (
                        account["Account_ID"], generate_password_hash(code), account["Verified_Address"],
                        hashlib.sha256(account["Password_Hash"].encode()).hexdigest()))
                try:
                    workshop_email.deliver(account["Verified_Address"], "Workshop login ID and recovery code",
                        f"Your login ID is {account['Username']}. Your password reset code is {code}. "
                        "It expires in 10 minutes. If you only needed your ID, you can sign in now. "
                        "If you did not request recovery, you can ignore this email.")
                except (OSError, ValueError, smtplib.SMTPException):
                    logging.warning("Workshop account recovery email delivery failed")
            db.commit()
        return {"message": "If this email is verified for an eligible account, check your inbox for your login ID and code."}

    @app.post("/api/recovery/reset")
    def reset_forgotten_password():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Enter your login ID, code and new password."}, 400
        username, code = data.get("username"), data.get("code")
        invalid = {"error": "Invalid or expired recovery code."}, 400
        if not isinstance(username, str) or len(username) > 50 or not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            return invalid
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""SELECT a.Account_ID, r.Code_Hash FROM WORKSHOP_ACCOUNT a
                JOIN ACCOUNT_RECOVERY r ON r.Account_ID=a.Account_ID
                JOIN ACCOUNT_EMAIL e ON e.Account_ID=a.Account_ID
                WHERE a.Username=%s AND a.Active=TRUE AND a.Role IN ('admin','customer')
                AND BINARY r.Email_Address=BINARY e.Verified_Address AND r.Password_State=SHA2(a.Password_Hash,256)
                AND r.Requested_At > UTC_TIMESTAMP() - INTERVAL 10 MINUTE AND r.Attempts < 5
                FOR UPDATE""", (username.strip().lower(),))
            record = cursor.fetchone()
            if not record:
                return invalid
            key = (record["Account_ID"],)
            if not check_password_hash(record["Code_Hash"], code):
                cursor.execute("UPDATE ACCOUNT_RECOVERY SET Attempts=Attempts+1 WHERE Account_ID=%s", key)
                db.commit()
                return invalid
            try:
                hashed = password_hash(data.get("new_password"))
            except ValueError as error:
                return {"error": str(error)}, 400
            cursor.execute("UPDATE WORKSHOP_ACCOUNT SET Password_Hash=%s WHERE Account_ID=%s", (hashed, *key))
            cursor.execute("DELETE FROM ACCOUNT_RECOVERY WHERE Account_ID=%s", key)
            cursor.execute("DELETE FROM WORKSHOP_SESSION WHERE Account_ID=%s", key)
            workshop_email.password_notice(cursor, key[0])
            db.commit()
        return "", 204
