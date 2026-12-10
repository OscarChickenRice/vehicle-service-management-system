import sys
import unittest
from pathlib import Path

import mysql.connector
from flask import Flask
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from auth import register_auth


class AuthStore:
    def __init__(self):
        self.customers = {}
        self.accounts = {}
        self.signup_codes = {}
        self.sessions = {}
        self.next_customer_id = 1
        self.next_account_id = 1

    def connect(self):
        return AuthConnection(self)


class AuthConnection:
    def __init__(self, store):
        self.store = store
        self.created_customer_id = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self, **kwargs):
        return AuthCursor(self, dictionary=kwargs.get("dictionary", False))

    def commit(self):
        self.created_customer_id = None

    def rollback(self):
        if self.created_customer_id is not None:
            customer = self.store.customers.pop(self.created_customer_id, None)
            if customer:
                self.store.signup_codes.pop(customer["Email"], None)
            self.created_customer_id = None


class AuthCursor:
    def __init__(self, connection, dictionary=False):
        self.connection = connection
        self.store = connection.store
        self.dictionary = dictionary
        self.row = None
        self.lastrowid = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        query = " ".join(sql.split())
        if query.startswith("SELECT Code_Hash FROM SIGNUP_EMAIL_CODE"):
            self.row = (self.store.signup_codes.get(params[0]),) if params[0] in self.store.signup_codes else None
        elif query.startswith("INSERT INTO CUSTOMER"):
            name, phone, email, street, zip_code = params
            if email in {record["Email"] for record in self.store.customers.values()}:
                raise mysql.connector.IntegrityError(msg="duplicate customer email", errno=1062)
            customer_id = self.store.next_customer_id
            self.store.next_customer_id += 1
            self.store.customers[customer_id] = {
                "Customer_ID": customer_id, "Cus_Name": name, "Phone": phone,
                "Email": email, "Street_Address": street, "Zip_Code": zip_code,
            }
            self.connection.created_customer_id = customer_id
            self.lastrowid = customer_id
        elif query.startswith("INSERT INTO WORKSHOP_ACCOUNT"):
            username, password_hash, customer_id = params
            role = "customer"
            if username in self.store.accounts:
                raise mysql.connector.IntegrityError(msg="duplicate account username", errno=1062)
            account_id = self.store.next_account_id
            self.store.next_account_id += 1
            self.store.accounts[username] = {
                "Account_ID": account_id, "Username": username, "Password_Hash": password_hash,
                "Role": role, "Customer_ID": customer_id, "Active": True,
            }
            self.lastrowid = account_id
        elif query.startswith("INSERT INTO ACCOUNT_EMAIL"):
            return
        elif query.startswith("DELETE FROM SIGNUP_EMAIL_CODE"):
            self.store.signup_codes.pop(params[0], None)
        elif query.startswith("SELECT Account_ID, Username, Password_Hash, Role, Customer_ID, Active FROM WORKSHOP_ACCOUNT"):
            self.row = self.store.accounts.get(params[0])
        elif query.startswith("DELETE FROM WORKSHOP_SESSION WHERE Expires_At"):
            return
        elif query.startswith("INSERT INTO WORKSHOP_SESSION"):
            token_hash, account_id = params
            self.store.sessions[token_hash] = account_id
        else:
            raise AssertionError(f"Unexpected authentication SQL: {query}")

    def fetchone(self):
        return dict(self.row) if self.dictionary and isinstance(self.row, dict) else self.row


class AuthRouteTests(unittest.TestCase):
    def setUp(self):
        self.store = AuthStore()
        self.app = Flask(__name__)
        self.app.config["TESTING"] = True
        register_auth(self.app, self.store.connect)
        self.client = self.app.test_client()
        self.store.signup_codes["buyer@example.test"] = generate_password_hash("123456")

    def registration(self, username="buyer", email="buyer@example.test"):
        return {
            "username": username, "password": "customer-pass-8", "email_code": "123456",
            "Cus_Name": "Alicia Tan", "Phone": "0123456789", "Email": email,
            "Street_Address": "Workshop Road", "Zip_Code": "12345",
        }

    def test_registration_hashes_password_and_duplicate_username_is_rejected_atomically(self):
        created = self.client.post("/api/register", json=self.registration())
        self.assertEqual(created.status_code, 201)
        account = self.store.accounts["buyer"]
        self.assertNotEqual(account["Password_Hash"], "customer-pass-8")
        self.assertTrue(check_password_hash(account["Password_Hash"], "customer-pass-8"))

        self.store.signup_codes["second@example.test"] = generate_password_hash("123456")
        duplicate = self.client.post(
            "/api/register", json=self.registration("buyer", "second@example.test")
        )
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(len(self.store.customers), 1)

    def test_customer_and_admin_login_and_invalid_password(self):
        self.client.post("/api/register", json=self.registration())
        self.store.accounts["staff"] = {
            "Account_ID": 99, "Username": "staff", "Password_Hash": generate_password_hash("staff-pass-8"),
            "Role": "admin", "Customer_ID": None, "Active": True,
        }
        for username, password, role in (
            ("buyer", "customer-pass-8", "customer"),
            ("staff", "staff-pass-8", "admin"),
        ):
            with self.subTest(username=username):
                response = self.client.post("/api/login", json={"username": username, "password": password})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["role"], role)
                self.assertIn("token", response.json)
        rejected = self.client.post("/api/login", json={"username": "buyer", "password": "wrong-pass-8"})
        self.assertEqual(rejected.status_code, 401)


if __name__ == "__main__":
    unittest.main()
