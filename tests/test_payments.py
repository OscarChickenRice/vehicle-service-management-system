import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "app"))

import flet as ft
from flask import Flask, g
from payments import payment_values, register_payments
from payment_ui import payment_controls


class MemoryPaymentStore:
    def __init__(self):
        self.customers = {
            1: {"Customer_ID": 1, "Cus_Name": "Alicia Tan", "Phone": "0123456789"},
            2: {"Customer_ID": 2, "Cus_Name": "Ben Lim", "Phone": "0198765432"},
        }
        self.appointments = {
            10: {"appointment_id": 10, "customer_id": 1, "date": date(2026, 12, 10),
                 "service_type": "Oil Change"},
            20: {"appointment_id": 20, "customer_id": 2, "date": date(2026, 12, 11),
                 "service_type": "Brake Service"},
        }
        self.payments = []
        self.next_id = 1

    def connect(self):
        return MemoryConnection(self)


class MemoryConnection:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self, **_):
        return MemoryCursor(self.store)

    def commit(self):
        pass


class MemoryCursor:
    def __init__(self, store):
        self.store = store
        self.result = None
        self.rows = []
        self.lastrowid = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def joined(self, payment):
        customer = self.store.customers[payment["Customer_ID"]]
        appointment = self.store.appointments[payment["Appointment_ID"]]
        return {
            **payment,
            "Customer_Name": customer["Cus_Name"],
            "Customer_Phone": customer["Phone"],
            "Appointment_Date": appointment["date"],
            "Appointment_Service": appointment["service_type"],
        }

    def execute(self, sql, params=()):
        compact = " ".join(sql.split())
        if compact.startswith("SELECT p.Payment_ID"):
            rows = [self.joined(item) for item in self.store.payments]
            if "WHERE p.Payment_ID = %s" in compact:
                self.result = next((item for item in rows if item["Payment_ID"] == params[0]), None)
            elif "WHERE CAST(p.Payment_ID AS CHAR) LIKE %s" in compact:
                query = str(params[0]).strip("% ").casefold()
                self.rows = [item for item in rows if query in " ".join(str(value) for value in (
                    item["Payment_ID"], item["Customer_Name"], item["Customer_Phone"],
                    item["Appointment_ID"], item["Payment_Method"], item["Payment_Status"], item["Amount"],
                )).casefold()]
            else:
                self.rows = rows
            self.rows.sort(key=lambda item: (item["Payment_Date"], item["Payment_ID"]), reverse=True)
        elif compact.startswith("SELECT appointment_id FROM WORKSHOP_APPOINTMENT"):
            appointment = self.store.appointments.get(params[0])
            self.result = {"appointment_id": appointment["appointment_id"]} if appointment and appointment["customer_id"] == params[1] else None
        elif compact.startswith("SELECT Payment_ID FROM PAYMENT"):
            self.result = {"Payment_ID": params[0]} if any(item["Payment_ID"] == params[0] for item in self.store.payments) else None
        elif compact.startswith("INSERT INTO PAYMENT"):
            customer_id, appointment_id, amount, method, status, payment_date = params
            self.lastrowid = self.store.next_id
            self.store.next_id += 1
            self.store.payments.append({
                "Payment_ID": self.lastrowid, "Customer_ID": customer_id,
                "Appointment_ID": appointment_id, "Amount": amount,
                "Payment_Method": method, "Payment_Status": status,
                "Payment_Date": payment_date,
            })
        elif compact.startswith("UPDATE PAYMENT SET"):
            customer_id, appointment_id, amount, method, status, payment_date, payment_id = params
            row = next(item for item in self.store.payments if item["Payment_ID"] == payment_id)
            row.update(Customer_ID=customer_id, Appointment_ID=appointment_id, Amount=amount,
                       Payment_Method=method, Payment_Status=status, Payment_Date=payment_date)
        elif compact.startswith("DELETE FROM PAYMENT"):
            self.store.payments = [item for item in self.store.payments if item["Payment_ID"] != params[0]]
        else:
            raise AssertionError(f"Unexpected payment SQL: {compact}")

    def fetchone(self):
        return dict(self.result) if self.result is not None else None

    def fetchall(self):
        return [dict(item) for item in self.rows]


class PaymentTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryPaymentStore()
        self.role = "admin"
        self.app = Flask(__name__)
        self.app.before_request(self.inject_session)
        register_payments(self.app, self.store.connect)
        self.client = self.app.test_client()

    def inject_session(self):
        g.account = {"Role": self.role}

    def valid_payload(self):
        return {
            "customer_id": 1, "appointment_id": 10, "amount": "245.50",
            "payment_method": "Card", "payment_status": "Pending",
            "payment_date": "2026-12-09",
        }

    def test_payment_create_read_search_update_delete(self):
        created = self.client.post("/api/payments", json=self.valid_payload())
        self.assertEqual(created.status_code, 201)
        payment_id = created.get_json()["Payment_ID"]
        self.assertEqual(created.get_json()["Customer_Name"], "Alicia Tan")
        self.assertEqual(created.get_json()["Appointment_ID"], 10)

        listed = self.client.get("/api/payments").get_json()
        self.assertEqual(len(listed), 1)
        self.assertEqual(self.client.get(f"/api/payments/{payment_id}").status_code, 200)
        self.assertEqual(len(self.client.get("/api/payments?q=Alicia").get_json()), 1)
        self.assertEqual(self.client.get("/api/payments?q=not-found").get_json(), [])

        changed = self.valid_payload()
        changed.update(amount="300.00", payment_method="Online Banking", payment_status="Paid")
        updated = self.client.put(f"/api/payments/{payment_id}", json=changed)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["Payment_Method"], "Online Banking")
        self.assertEqual(updated.get_json()["Payment_Status"], "Paid")
        self.assertEqual(str(updated.get_json()["Amount"]), "300.00")

        self.assertEqual(self.client.delete(f"/api/payments/{payment_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/api/payments/{payment_id}").status_code, 404)

    def test_payment_validation_and_customer_appointment_relationship(self):
        self.assertEqual(self.client.post("/api/payments", json=[]).status_code, 400)
        invalid = self.valid_payload()
        invalid["payment_method"] = "Cheque"
        self.assertEqual(self.client.post("/api/payments", json=invalid).status_code, 400)

        invalid = self.valid_payload()
        invalid["amount"] = "20.999"
        self.assertEqual(self.client.post("/api/payments", json=invalid).status_code, 400)

        mismatched = self.valid_payload()
        mismatched["customer_id"] = 2
        response = self.client.post("/api/payments", json=mismatched)
        self.assertEqual(response.status_code, 400)
        self.assertIn("not linked", response.get_json()["error"])

        with self.assertRaises(ValueError):
            payment_values({**self.valid_payload(), "amount": "NaN"})
        with self.assertRaises(ValueError):
            payment_values({**self.valid_payload(), "payment_date": "2026-13-01"})

    def test_schema_enforces_payment_customer_and_appointment_links(self):
        schema = (ROOT / "backend" / "schema.sql").read_text(encoding="utf-8")
        self.assertIn("UNIQUE KEY appointment_customer (appointment_id, customer_id)", schema)
        self.assertIn("FOREIGN KEY (Customer_ID)", schema)
        self.assertIn("FOREIGN KEY (Appointment_ID, Customer_ID)", schema)
        self.assertIn("REFERENCES WORKSHOP_APPOINTMENT (appointment_id, customer_id)", schema)

    def test_staff_only_and_missing_payment_errors(self):
        self.assertEqual(self.client.get("/api/payments/99").status_code, 404)
        self.assertEqual(self.client.delete("/api/payments/99").status_code, 404)

        self.role = "customer"
        self.assertEqual(self.client.get("/api/payments").status_code, 403)

    def test_payment_ui_renders_search_and_customer_appointment_form(self):
        rendered = []
        fake_page = type("FakePage", (), {"update": lambda self: None})()

        def api(path, method="GET", payload=None):
            if path == "customers":
                return [{"Customer_ID": 1, "Cus_Name": "Alicia Tan"}]
            if path == "appointments":
                return [{"appointment_id": 10, "customer_id": 1, "date": "2026-12-10",
                         "service_type": "Oil Change", "plate": "ABC123"}]
            response = self.client.open("/api/" + path, method=method, json=payload)
            if response.status_code >= 400:
                raise RuntimeError(response.get_json()["error"])
            return None if response.status_code == 204 else response.get_json()

        payment_controls(
            fake_page, api,
            heading=lambda text: ft.Text(text),
            surface=lambda content: ft.Container(content=content),
            button=lambda label, icon, on_click: ft.TextButton(label, on_click=on_click),
            render=lambda controls: rendered.append(controls),
        )
        search_row = next(item for item in rendered[-1] if isinstance(item, ft.Row))
        self.assertTrue(any(isinstance(item, ft.TextField) for item in search_row.controls))
        add_button = next(
            item for item in rendered[-1]
            if isinstance(item, ft.TextButton) and item.content == "Add Payment"
        )
        add_button.on_click(None)
        form = rendered[-1]

        def flatten(items):
            for item in items:
                yield item
                children = getattr(item, "controls", None)
                if children:
                    yield from flatten(children)
                content = getattr(item, "content", None)
                if isinstance(content, ft.Control):
                    yield from flatten([content])

        widgets = list(flatten(form))
        self.assertTrue(any(isinstance(item, ft.Dropdown) and item.label == "Customer" for item in widgets))
        self.assertTrue(any(isinstance(item, ft.Dropdown) and item.label == "Appointment" for item in widgets))

        amount = next(item for item in widgets if isinstance(item, ft.TextField) and item.label == "Amount (RM)")
        amount.value = "99.00"
        save = next(item for item in widgets if isinstance(item, ft.TextButton) and item.content == "Save Payment")
        save.on_click(None)
        self.assertEqual(len(self.store.payments), 1)
        self.assertEqual(self.store.payments[0]["Amount"], Decimal("99.00"))

        listing = list(flatten(rendered[-1]))
        edit = next(item for item in listing if isinstance(item, ft.TextButton) and item.content == "Edit")
        edit.on_click(None)
        edit_widgets = list(flatten(rendered[-1]))
        status = next(item for item in edit_widgets if isinstance(item, ft.Dropdown) and item.label == "Payment Status")
        status.value = "Paid"
        save_edit = next(item for item in edit_widgets if isinstance(item, ft.TextButton) and item.content == "Save Payment")
        save_edit.on_click(None)
        self.assertEqual(self.store.payments[0]["Payment_Status"], "Paid")


if __name__ == "__main__":
    unittest.main()
