import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "app"))

import flet as ft
from flask import Flask, g
from appointments import FIELDS, register_appointments, valid_status_transition
from maintenance_ui import customer_service_history_controls


class MemoryAppointmentStore:
    def __init__(self):
        self.appointments = {
            10: self.make_appointment(10, 1, "Pending"),
            11: self.make_appointment(11, 1, "Confirmed"),
            12: self.make_appointment(12, 1, "In Progress"),
            13: self.make_appointment(13, 1, "Completed"),
            14: self.make_appointment(14, 1, "Cancelled"),
            20: self.make_appointment(20, 2, "Pending"),
        }
        self.next_id = 21

    @staticmethod
    def make_appointment(appointment_id, customer_id, status):
        return {
            "appointment_id": appointment_id,
            "customer_id": customer_id,
            "customer_name": "Alicia Tan" if customer_id == 1 else "Ben Lim",
            "phone": "0123456789",
            "plate": "WXY1234" if customer_id == 1 else "ABC9988",
            "vehicle_model": "Toyota Vios",
            "service_type": "Oil Change",
            "date": date(2026, 12, appointment_id % 28 + 1),
            "time_slot": "09:00–10:30",
            "bay": "Bay 1",
            "notes": "",
            "appointment_status": status,
        }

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
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        compact = " ".join(sql.split())
        if compact.startswith("SELECT Appointment_Status FROM WORKSHOP_APPOINTMENT"):
            appointment_id, customer_id = params
            row = self.store.appointments.get(appointment_id)
            self.result = ({"Appointment_Status": row["appointment_status"]}
                           if row and row["customer_id"] == customer_id else None)
        elif compact.startswith("SELECT appointment_id, Appointment_Status FROM WORKSHOP_APPOINTMENT"):
            row = self.store.appointments.get(params[0])
            self.result = ({"appointment_id": row["appointment_id"],
                            "Appointment_Status": row["appointment_status"]} if row else None)
        elif compact.startswith("SELECT appointment_id, customer_id,"):
            rows = list(self.store.appointments.values())
            if "WHERE customer_id = %s" in compact:
                customer_id = params[0]
                rows = [row for row in rows if row["customer_id"] == customer_id
                        and row["appointment_status"] in {"Pending", "Confirmed", "In Progress"}]
            self.rows = [{**row, "Appointment_Status": row["appointment_status"]} for row in rows]
        elif compact.startswith("SELECT a.appointment_id, a.service_type"):
            customer_id = params[0]
            self.rows = [
                {
                    "appointment_id": row["appointment_id"],
                    "service_type": row["service_type"],
                    "Appointment_Date": row["date"],
                    "time_slot": row["time_slot"],
                    "bay": row["bay"],
                    "plate": row["plate"],
                    "vehicle_model": row["vehicle_model"],
                    "notes": row["notes"],
                    "appointment_status": row["appointment_status"],
                    "Maintenance_ID": None,
                    "Mechanic_Name": None,
                    "Mileage": None,
                    "Service_Details": None,
                    "Labor_Cost": None,
                    "Parts_Cost": None,
                    "Total_Cost": None,
                    "Service_Date": None,
                    "Next_Service_Date": None,
                    "Maintenance_Status": None,
                }
                for row in self.store.appointments.values()
                if row["customer_id"] == customer_id and row["appointment_status"] == "Completed"
            ]
        elif compact.startswith("UPDATE WORKSHOP_APPOINTMENT SET Appointment_Status = 'Cancelled'"):
            appointment_id, customer_id = params
            row = self.store.appointments.get(appointment_id)
            if row and row["customer_id"] == customer_id and row["appointment_status"] in {"Pending", "Confirmed"}:
                row["appointment_status"] = "Cancelled"
                self.rowcount = 1
            else:
                self.rowcount = 0
        elif compact.startswith("UPDATE WORKSHOP_APPOINTMENT SET"):
            appointment_id = params[-1]
            row = self.store.appointments[appointment_id]
            for field, value in zip(FIELDS, params[:-1]):
                row[field] = value
        elif compact.startswith("INSERT INTO WORKSHOP_APPOINTMENT"):
            customer_id, *values = params
            row = dict(zip(FIELDS, values))
            self.lastrowid = self.store.next_id
            row.update(appointment_id=self.lastrowid, customer_id=customer_id)
            row["date"] = date.fromisoformat(row["date"])
            self.store.appointments[self.lastrowid] = row
            self.store.next_id += 1
        elif compact.startswith("SELECT c.Cus_Name AS customer_name"):
            self.result = {
                "customer_name": "Alicia Tan",
                "phone": "0123456789",
                "plate": "WXY1234",
                "vehicle_model": "Toyota Vios",
            }
        elif compact.startswith("DELETE FROM WORKSHOP_APPOINTMENT"):
            self.store.appointments.pop(params[0], None)
        else:
            raise AssertionError(f"Unexpected appointment SQL: {compact}")

    def fetchone(self):
        return dict(self.result) if self.result is not None else None

    def fetchall(self):
        return [dict(row) for row in self.rows]


class AppointmentTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryAppointmentStore()
        self.role = "admin"
        self.customer_id = None
        self.app = Flask(__name__)
        self.app.before_request(self.inject_session)
        register_appointments(self.app, self.store.connect)
        self.client = self.app.test_client()

    def inject_session(self):
        g.account = {"Role": self.role, "Customer_ID": self.customer_id}

    def payload(self, appointment_id=10):
        row = self.store.appointments[appointment_id]
        return {
            "customer_name": row["customer_name"],
            "phone": row["phone"],
            "plate": row["plate"],
            "vehicle_model": row["vehicle_model"],
            "service_type": row["service_type"],
            "date": row["date"].isoformat() if hasattr(row["date"], "isoformat") else row["date"],
            "time_slot": row["time_slot"],
            "bay": row["bay"],
            "notes": row["notes"],
            "appointment_status": row["appointment_status"],
        }

    def test_customer_can_cancel_pending_and_confirmed_appointments(self):
        self.role = "customer"
        self.customer_id = 1
        for appointment_id in (10, 11):
            with self.subTest(appointment_id=appointment_id):
                response = self.client.post(f"/api/my-appointments/{appointment_id}/cancel", json={})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self.store.appointments[appointment_id]["appointment_status"], "Cancelled")

    def test_customer_cannot_cancel_another_customers_appointment(self):
        self.role = "customer"
        self.customer_id = 1
        response = self.client.post("/api/my-appointments/20/cancel", json={})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.store.appointments[20]["appointment_status"], "Pending")

    def test_customer_cannot_cancel_in_progress_completed_or_cancelled_appointments(self):
        self.role = "customer"
        self.customer_id = 1
        for appointment_id in (12, 13, 14):
            with self.subTest(appointment_id=appointment_id):
                response = self.client.post(f"/api/my-appointments/{appointment_id}/cancel", json={})
                self.assertEqual(response.status_code, 409)

    def test_only_workshop_staff_can_update_appointment_status(self):
        for role in ("customer", "mechanic"):
            with self.subTest(role=role):
                self.role = role
                self.customer_id = 1 if role == "customer" else None
                response = self.client.put("/api/appointments/10", json={**self.payload(), "appointment_status": "Confirmed"})
                self.assertEqual(response.status_code, 403)
        self.assertEqual(self.store.appointments[10]["appointment_status"], "Pending")

    def test_invalid_staff_status_transition_is_rejected(self):
        self.role = "admin"
        response = self.client.put(
            "/api/appointments/10",
            json={**self.payload(), "appointment_status": "Completed"},
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.store.appointments[10]["appointment_status"], "Pending")
        self.assertFalse(valid_status_transition("Completed", "In Progress"))
        self.assertFalse(valid_status_transition("Cancelled", "Confirmed"))

    def test_new_appointments_always_start_pending(self):
        self.role = "admin"
        pending = self.client.post(
            "/api/appointments",
            json={**self.payload(), "appointment_status": "Completed"},
        )
        self.assertEqual(pending.status_code, 400)
        self.assertNotIn(21, self.store.appointments)

    def test_completed_appointments_move_from_upcoming_to_service_history(self):
        self.role = "admin"
        confirmed = self.client.put(
            "/api/appointments/11",
            json={**self.payload(11), "appointment_status": "In Progress"},
        )
        self.assertEqual(confirmed.status_code, 204)
        progressing = self.client.put(
            "/api/appointments/11",
            json={**self.payload(11), "appointment_status": "Completed"},
        )
        self.assertEqual(progressing.status_code, 204)

        self.role = "customer"
        self.customer_id = 1
        upcoming = self.client.get("/api/appointments").get_json()
        upcoming_ids = {row["appointment_id"] for row in upcoming}
        self.assertNotIn(11, upcoming_ids)
        self.assertNotIn(13, upcoming_ids)
        self.assertNotIn(14, upcoming_ids)
        self.assertIn(10, upcoming_ids)
        self.assertIn(12, upcoming_ids)

        history = self.client.get("/api/my-service-history")
        self.assertEqual(history.status_code, 200)
        history_row = next(row for row in history.get_json() if row["appointment_id"] == 11)
        self.assertEqual(history_row["appointment_status"], "Completed")
        self.assertEqual(history_row["service_type"], "Oil Change")
        self.assertIn(11, self.store.appointments)

    def test_completed_appointment_renders_in_customer_service_history(self):
        rendered = []
        page = type("FakePage", (), {"update": lambda self: None})()
        appointment = {
            "appointment_id": 13,
            "plate": "WXY1234",
            "service_type": "Oil Change",
            "Appointment_Date": "2026-12-14",
            "time_slot": "09:00–10:30",
            "bay": "Bay 1",
            "vehicle_model": "Toyota Vios",
            "Maintenance_ID": None,
        }
        customer_service_history_controls(
            page,
            lambda path: [appointment] if path == "my-service-history" else [],
            heading=lambda title: ft.Text(title),
            surface=lambda content: ft.Container(content=content),
            render=rendered.append,
            on_back=lambda: None,
        )
        rendered_text = str(rendered[0])
        self.assertIn("My Service History", rendered_text)
        self.assertIn("Completed", rendered_text)

    def test_schema_and_safe_migration_define_and_backfill_appointment_status(self):
        schema = (ROOT / "backend" / "schema.sql").read_text(encoding="utf-8")
        migration = (ROOT / "backend" / "migrations" / "20261210_appointment_status.sql").read_text(encoding="utf-8")
        self.assertIn("Appointment_Status ENUM('Pending', 'Confirmed', 'In Progress', 'Completed', 'Cancelled')", schema)
        self.assertIn("WHEN ''Scheduled'' THEN ''Pending''", migration)
        self.assertIn("WHEN ''Checked-In'' THEN ''Confirmed''", migration)
        self.assertIn("Appointment_Status = 'Cancelled'", migration)


if __name__ == "__main__":
    unittest.main()
