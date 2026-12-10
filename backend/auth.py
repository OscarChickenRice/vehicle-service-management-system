import hashlib
import re
import secrets
import smtplib

import click
from mysql.connector import IntegrityError
from flask import g, jsonify, request
from validation import customer_values
from werkzeug.security import check_password_hash, generate_password_hash
from workshop_email import password_notice
from recovery import register_recovery
import workshop_email


def password_hash(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError("Use a password between 8 and 128 characters.")
    return generate_password_hash(password)


def username_value(username):
    if not isinstance(username, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,50}", username):
        raise ValueError("Use 3–50 letters, numbers, dots, underscores or hyphens for the username.")
    return username.lower()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def register_auth(app, connect):
    register_recovery(app, connect, password_hash)
    @app.cli.command("create-superadmin")
    @click.password_option()
    def create_superadmin(password):
        """Create the one superadmin account from a local terminal."""
        try:
            hashed = password_hash(password)
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        with connect() as db, db.cursor(buffered=True) as cursor:
            cursor.execute(
                "SELECT Role FROM WORKSHOP_ACCOUNT WHERE Username = 'superadmin'"
            )
            if cursor.fetchone():
                raise click.ClickException("The superadmin account already exists.")
            cursor.execute("""
                INSERT INTO WORKSHOP_ACCOUNT (Username, Password_Hash, Role)
                VALUES ('superadmin', %s, 'superadmin')
            """, (hashed,))
            db.commit()
        click.echo("Superadmin created.")

    @app.post("/api/register/email-code")
    def signup_email_code():
        data = request.get_json(silent=True)
        address = data.get("email") if isinstance(data, dict) else None
        if not isinstance(address, str) or len(address) > 100 or not re.fullmatch(
                r"[A-Za-z0-9_+.%'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", address):
            return {"error": "Enter a valid email address."}, 400
        if not workshop_email.configured():
            return {"error": "Workshop email delivery is unavailable."}, 503
        with connect() as db, db.cursor(buffered=True) as cursor:
            cursor.execute("SELECT Customer_ID FROM CUSTOMER WHERE Email=%s", (address,))
            if cursor.fetchone():
                return {"error": "This email already has a customer profile. Sign in or contact the workshop."}, 409
            cursor.execute("DELETE FROM SIGNUP_EMAIL_CODE WHERE Requested_At < UTC_TIMESTAMP() - INTERVAL 1 DAY")
            cursor.execute("""INSERT INTO SIGNUP_EMAIL_CODE (Address) VALUES (%s)
                ON DUPLICATE KEY UPDATE Address=Address""", (address,))
            cursor.execute("""SELECT Requested_At > UTC_TIMESTAMP() - INTERVAL 1 MINUTE
                FROM SIGNUP_EMAIL_CODE WHERE Address=%s FOR UPDATE""", (address,))
            if cursor.fetchone()[0]:
                return {"error": "Wait one minute before requesting another code."}, 429
            code = f"{secrets.randbelow(1000000):06d}"
            cursor.execute("""UPDATE SIGNUP_EMAIL_CODE SET Code_Hash=%s, Requested_At=UTC_TIMESTAMP(),
                Attempts=0 WHERE Address=%s""", (generate_password_hash(code), address))
            try:
                workshop_email.deliver(address, "Verify your workshop registration",
                    f"Your registration code is {code}. Enter it in the registration form within 10 minutes.")
            except (OSError, ValueError, smtplib.SMTPException):
                return {"error": "Could not send the registration code. Please try again."}, 503
            db.commit()
        return "", 204

    @app.post("/api/register")
    def register_customer():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Provide account and customer details."}, 400
        try:
            username = username_value(data.get("username"))
            if username == "superadmin":
                raise ValueError("Choose another username.")
            hashed = password_hash(data.get("password"))
            profile = customer_values(data)
        except ValueError as error:
            return {"error": str(error)}, 400

        address = profile[2]
        code = data.get("email_code")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            return {"error": "Enter the six-digit registration code sent to your email."}, 400
        with connect() as db, db.cursor(buffered=True) as cursor:
            cursor.execute("""SELECT Code_Hash FROM SIGNUP_EMAIL_CODE WHERE Address=%s AND Attempts < 5
                AND Requested_At > UTC_TIMESTAMP() - INTERVAL 10 MINUTE FOR UPDATE""", (address,))
            challenge = cursor.fetchone()
            if not challenge:
                return {"error": "Request a new registration code for this email."}, 400
            if not check_password_hash(challenge[0], code):
                cursor.execute("UPDATE SIGNUP_EMAIL_CODE SET Attempts=Attempts+1 WHERE Address=%s", (address,))
                db.commit()
                return {"error": "Incorrect registration code."}, 400
            try:
                cursor.execute("""
                    INSERT INTO CUSTOMER (Cus_Name, Phone, Email, Street_Address, Zip_Code)
                    VALUES (%s, %s, %s, %s, %s)
                """, profile)
                customer_id = cursor.lastrowid
            except IntegrityError as error:
                if error.errno != 1062:
                    raise
                return {"error": "This email address is already on a customer profile. Use another email address."}, 409
            try:
                cursor.execute("""
                    INSERT INTO WORKSHOP_ACCOUNT (Username, Password_Hash, Role, Customer_ID)
                    VALUES (%s, %s, 'customer', %s)
                """, (username, hashed, customer_id))
            except IntegrityError as error:
                if error.errno != 1062:
                    raise
                db.rollback()
                return {"error": "This username is already in use. Choose another username or sign in."}, 409
            cursor.execute("INSERT INTO ACCOUNT_EMAIL (Account_ID, Verified_Address) VALUES (%s,%s)",
                           (cursor.lastrowid, address))
            cursor.execute("DELETE FROM SIGNUP_EMAIL_CODE WHERE Address=%s", (address,))
            db.commit()
        return {"message": "Email verified and customer account created. You can now sign in."}, 201

    @app.post("/api/login")
    def login():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Enter a username and password."}, 400
        username = data.get("username")
        password = data.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or len(username) > 50 or len(password) > 128:
            return {"error": "Invalid username or password."}, 401
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT Account_ID, Username, Password_Hash, Role, Customer_ID, Active
                FROM WORKSHOP_ACCOUNT WHERE Username = %s FOR UPDATE
            """, (username.strip().lower(),))
            account = cursor.fetchone()
            if not account or not account["Active"] or not check_password_hash(account["Password_Hash"], password):
                return {"error": "Invalid username or password."}, 401
            token = secrets.token_urlsafe(32)
            cursor.execute("DELETE FROM WORKSHOP_SESSION WHERE Expires_At <= UTC_TIMESTAMP()")
            cursor.execute("""
                INSERT INTO WORKSHOP_SESSION (Token_Hash, Account_ID, Expires_At)
                VALUES (%s, %s, UTC_TIMESTAMP() + INTERVAL 8 HOUR)
            """, (token_hash(token), account["Account_ID"]))
            db.commit()
        return {"token": token, "role": account["Role"], "customer_id": account["Customer_ID"]}

    @app.before_request
    def authorize():
        if not request.path.startswith("/api/") or request.endpoint in {
            "login", "register_customer", "signup_email_code", "request_recovery", "reset_forgotten_password",
        }:
            return
        signature = request.headers.get("Authorization", "")
        match = re.fullmatch(r"Bearer ([A-Za-z0-9_-]{43})", signature)
        if not match:
            return {"error": "Sign in to continue."}, 401
        g.token_hash = token_hash(match[1])
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute("""
                SELECT a.Account_ID, a.Role, a.Customer_ID
                FROM WORKSHOP_SESSION s JOIN WORKSHOP_ACCOUNT a ON a.Account_ID = s.Account_ID
                WHERE s.Token_Hash = %s AND s.Expires_At > UTC_TIMESTAMP() AND a.Active = TRUE
            """, (g.token_hash,))
            g.account = cursor.fetchone()
        if not g.account:
            return {"error": "Your session has ended. Sign in again."}, 401

    @app.post("/api/logout")
    def logout():
        with connect() as db, db.cursor() as cursor:
            cursor.execute("DELETE FROM WORKSHOP_SESSION WHERE Token_Hash = %s", (g.token_hash,))
            db.commit()
        return "", 204

    @app.post("/api/change-password")
    def change_password():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return {"error": "Provide your current and new password."}, 400
        current = data.get("current_password")
        if not isinstance(current, str) or not 1 <= len(current) <= 128:
            return {"error": "Enter your current password."}, 400
        account_id = g.account["Account_ID"]
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            cursor.execute(
                "SELECT Password_Hash, Active FROM WORKSHOP_ACCOUNT WHERE Account_ID = %s FOR UPDATE",
                (account_id,),
            )
            account = cursor.fetchone()
            if not account or not account["Active"]:
                return {"error": "Your session has ended. Sign in again."}, 401
            if not check_password_hash(account["Password_Hash"], current):
                return {"error": "Current password is incorrect."}, 403
            if data.get("new_password") == current:
                return {"error": "Choose a different new password."}, 400
            try:
                hashed = password_hash(data.get("new_password"))
            except ValueError as error:
                return {"error": str(error)}, 400
            cursor.execute(
                "UPDATE WORKSHOP_ACCOUNT SET Password_Hash = %s WHERE Account_ID = %s",
                (hashed, account_id),
            )
            cursor.execute("DELETE FROM WORKSHOP_SESSION WHERE Account_ID = %s", (account_id,))
            password_notice(cursor, account_id)
            db.commit()
        return "", 204

    @app.route("/api/accounts", methods=["GET", "POST"])
    @app.put("/api/accounts/<int:account_id>")
    def accounts(account_id=None):
        if g.account["Role"] not in {"admin", "superadmin"}:
            return {"error": "Administrator access is required."}, 403
        with connect() as db, db.cursor(dictionary=True, buffered=True) as cursor:
            if request.method == "GET":
                cursor.execute("""
                    SELECT a.Account_ID, a.Username, a.Role, a.Active, c.Cus_Name
                    FROM WORKSHOP_ACCOUNT a LEFT JOIN CUSTOMER c ON c.Customer_ID = a.Customer_ID
                    WHERE %s = 'superadmin' OR a.Role = 'customer'
                    ORDER BY a.Username
                """, (g.account["Role"],))
                return jsonify(cursor.fetchall())

            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return {"error": "Provide account details."}, 400
            try:
                if request.method == "POST":
                    if g.account["Role"] != "superadmin":
                        return {"error": "Only the superadmin can create administrator accounts."}, 403
                    username = username_value(data.get("username"))
                    if username == "superadmin":
                        raise ValueError("Choose another username.")
                    hashed = password_hash(data.get("password"))
                    cursor.execute("""
                        INSERT INTO WORKSHOP_ACCOUNT (Username, Password_Hash, Role)
                        VALUES (%s, %s, 'admin')
                    """, (username, hashed))
                    db.commit()
                    return {"account_id": cursor.lastrowid}, 201

                active = data.get("active")
                password = data.get("password")
                if type(active) is not bool:
                    raise ValueError("Select an account status.")
                if account_id == g.account["Account_ID"] and not active:
                    raise ValueError("You cannot disable the account you are signed in to.")
                hashed = password_hash(password) if password else None
                cursor.execute("SELECT Role FROM WORKSHOP_ACCOUNT WHERE Account_ID = %s FOR UPDATE", (account_id,))
                target = cursor.fetchone()
                if target is None:
                    return {"error": "Account not found."}, 404
                if target["Role"] == "superadmin" and account_id != g.account["Account_ID"]:
                    return {"error": "Only the superadmin can manage their own account."}, 403
                if g.account["Role"] == "admin" and target["Role"] != "customer":
                    return {"error": "Administrators can only manage customer accounts."}, 403
                cursor.execute("""
                    UPDATE WORKSHOP_ACCOUNT SET Active = %s, Password_Hash = COALESCE(%s, Password_Hash)
                    WHERE Account_ID = %s
                """, (active, hashed, account_id))
                if not active or hashed:
                    cursor.execute("DELETE FROM WORKSHOP_SESSION WHERE Account_ID = %s", (account_id,))
                if hashed:
                    password_notice(cursor, account_id)
                db.commit()
                return "", 204
            except ValueError as error:
                return {"error": str(error)}, 400

