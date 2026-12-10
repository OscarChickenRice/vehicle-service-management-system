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
from maintenance import maintenance_values, register_maintenance
from maintenance_ui import maintenance_controls


class MemoryMaintenanceStore:
    def __init__(self):
        self.customers = {
            1: {"Customer_ID": 1, "Cus_Name": "Alicia Tan", "Phone": "0123456789"},
            2: {"Customer_ID": 2, "Cus_Name": "Ben Lim", "Phone": "0198765432"},
        }
        self.vehicles = {
            1: {"Vehicle_ID": 1, "License_Plate": "WXY1234", "Make": "Toyota", "Model": "Vios", "Year": 2022, "Customer_ID": 1},
            2: {"Vehicle_ID": 2, "License_Plate": "ABC9988", "Make": "Honda", "Model": "City", "Year": 2021, "Customer_ID": 2},
        }
        self.appointments = {
            10: {"appointment_id": 10, "customer_id": 1, "date": date(2026, 12, 10),
                 "service_type": "Oil Change", "plate": "WXY1234", "appointment_status": "Pending"},
        }
        self.spare_parts = {
            1: {"part_id": 1, "part_name": "Engine Oil 5W-30", "quantity": 5, "minimum_stock": 2, "unit_price": Decimal("45.00")},
            2: {"part_id": 2, "part_name": "Oil Filter", "quantity": 2, "minimum_stock": 1, "unit_price": Decimal("18.50")},
        }
        self.records = []
        self.record_parts = []
        self.next_id = 1
        self.next_part_id = 1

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

    def _joined(self, record):
        vehicle = self.store.vehicles[record["Vehicle_ID"]]
        customer = self.store.customers[vehicle["Customer_ID"]]
        appointment = self.store.appointments.get(record["Appointment_ID"])
        if appointment and (
            appointment["customer_id"] != vehicle["Customer_ID"]
            or appointment["plate"] != vehicle["License_Plate"]
        ):
            appointment = None
        return {
            **record,
            "License_Plate": vehicle["License_Plate"],
            "Make": vehicle["Make"],
            "Model": vehicle["Model"],
            "Vehicle_Year": vehicle["Year"],
            "Customer_ID": vehicle["Customer_ID"],
            "Customer_Name": customer["Cus_Name"],
            "Customer_Phone": customer["Phone"],
            "Appointment_Date": appointment["date"] if appointment else None,
            "Appointment_Service": appointment["service_type"] if appointment else None,
        }

    def execute(self, sql, params=()):
        compact = " ".join(sql.split())
        if compact.startswith("SELECT m.Maintenance_ID, m.Appointment_ID"):
            rows = [self._joined(item) for item in self.store.records]
            idx = 0
            if "m.Maintenance_ID = %s" in compact:
                rows = [item for item in rows if item["Maintenance_ID"] == params[idx]]
                idx += 1
            if "v.Customer_ID = %s" in compact:
                rows = [item for item in rows if item["Customer_ID"] == params[idx]]
                idx += 1
            if "CAST(m.Maintenance_ID AS CHAR) LIKE %s" in compact:
                query = str(params[idx]).strip("% ").casefold()
                rows = [
                    item for item in rows
                    if query in " ".join(str(v) for v in (
                        item["Maintenance_ID"], item["License_Plate"], item["Make"], item["Model"],
                        item["Customer_Name"], item["Mechanic_Name"], item["Service_Details"], item["Status"],
                    )).casefold()
                ]
            rows.sort(key=lambda item: (item["Service_Date"], item["Maintenance_ID"]), reverse=True)
            self.rows = rows
        elif compact.startswith("SELECT mp.Maintenance_Part_ID, mp.Maintenance_ID"):
            ids = set(params)
            self.rows = [
                {
                    **item,
                    "Part_Name": self.store.spare_parts[item["Part_ID"]]["part_name"],
                }
                for item in self.store.record_parts
                if item["Maintenance_ID"] in ids
            ]
        elif compact.startswith("SELECT Vehicle_ID FROM VEHICLE"):
            self.result = {"Vehicle_ID": params[0]} if params[0] in self.store.vehicles else None
        elif compact.startswith("SELECT appointment_id FROM WORKSHOP_APPOINTMENT"):
            self.result = {"appointment_id": params[0]} if params[0] in self.store.appointments else None
        elif compact.startswith("SELECT a.appointment_id FROM WORKSHOP_APPOINTMENT a JOIN VEHICLE v"):
            appointment_id, vehicle_id = params
            appointment = self.store.appointments.get(appointment_id)
            vehicle = self.store.vehicles.get(vehicle_id)
            self.result = (
                {"appointment_id": appointment_id}
                if appointment and vehicle
                and appointment["plate"] == vehicle["License_Plate"]
                and appointment["customer_id"] == vehicle["Customer_ID"]
                else None
            )
        elif compact.startswith("SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Appointment_ID = %s"):
            self.result = next(
                ({"Maintenance_ID": r["Maintenance_ID"]} for r in self.store.records if r["Appointment_ID"] == params[0]),
                None,
            )
        elif compact.startswith("SELECT Maintenance_ID FROM MAINTENANCE_RECORD WHERE Maintenance_ID = %s"):
            self.result = next(
                ({"Maintenance_ID": r["Maintenance_ID"]} for r in self.store.records if r["Maintenance_ID"] == params[0]),
                None,
            )
        elif compact.startswith("INSERT INTO MAINTENANCE_RECORD"):
            (appt_id, veh_id, mech, mileage, details, labor, service_charge,
             parts_cost, total, status, sdate, ndate) = params
            self.lastrowid = self.store.next_id
            self.store.next_id += 1
            self.store.records.append({
                "Maintenance_ID": self.lastrowid,
                "Appointment_ID": appt_id,
                "Vehicle_ID": veh_id,
                "Mechanic_Name": mech,
                "Mileage": mileage,
                "Service_Details": details,
                "Labor_Cost": labor,
                "Service_Charge": service_charge,
                "Parts_Cost": parts_cost,
                "Total_Cost": total,
                "Status": status,
                "Service_Date": sdate,
                "Next_Service_Date": ndate,
            })
        elif compact.startswith("UPDATE MAINTENANCE_RECORD SET Appointment_ID = %s"):
            (appt_id, veh_id, mech, mileage, details, labor, service_charge,
             status, sdate, ndate, mid) = params
            row = next(r for r in self.store.records if r["Maintenance_ID"] == mid)
            row.update(
                Appointment_ID=appt_id, Vehicle_ID=veh_id, Mechanic_Name=mech,
                Mileage=mileage, Service_Details=details, Labor_Cost=labor,
                Service_Charge=service_charge, Status=status, Service_Date=sdate, Next_Service_Date=ndate,
            )
        elif compact.startswith("SELECT COALESCE(SUM(Quantity_Used * Unit_Price), 0) AS parts_cost"):
            mid = params[0]
            total = sum(Decimal(item["Quantity_Used"]) * item["Unit_Price"] for item in self.store.record_parts if item["Maintenance_ID"] == mid)
            self.result = {"parts_cost": total}
        elif compact.startswith("SELECT Labor_Cost, Service_Charge FROM MAINTENANCE_RECORD"):
            row = next(r for r in self.store.records if r["Maintenance_ID"] == params[0])
            self.result = {"Labor_Cost": row["Labor_Cost"], "Service_Charge": row["Service_Charge"]}
        elif compact.startswith("UPDATE MAINTENANCE_RECORD SET Parts_Cost = %s"):
            parts_cost, total_cost, mid = params
            row = next(r for r in self.store.records if r["Maintenance_ID"] == mid)
            row["Parts_Cost"] = parts_cost
            row["Total_Cost"] = total_cost
        elif compact.startswith("SELECT Part_ID, Quantity_Used FROM MAINTENANCE_PART"):
            self.rows = [
                {"Part_ID": item["Part_ID"], "Quantity_Used": item["Quantity_Used"]}
                for item in self.store.record_parts
                if item["Maintenance_ID"] == params[0]
            ]
        elif compact.startswith("UPDATE spare_parts SET quantity = quantity + %s"):
            qty, part_id = params
            self.store.spare_parts[part_id]["quantity"] += qty
        elif compact.startswith("UPDATE spare_parts SET quantity = quantity - %s"):
            qty, part_id = params
            self.store.spare_parts[part_id]["quantity"] -= qty
        elif compact.startswith("DELETE FROM MAINTENANCE_RECORD"):
            self.store.records = [r for r in self.store.records if r["Maintenance_ID"] != params[0]]
            self.store.record_parts = [p for p in self.store.record_parts if p["Maintenance_ID"] != params[0]]
        elif compact.startswith("SELECT part_id, part_name, quantity, unit_price FROM spare_parts"):
            part = self.store.spare_parts.get(params[0])
            self.result = dict(part) if part else None
        elif compact.startswith("SELECT Maintenance_Part_ID FROM MAINTENANCE_PART WHERE Maintenance_ID = %s"):
            mid, pid = params
            self.result = next(
                ({"Maintenance_Part_ID": p["Maintenance_Part_ID"]} for p in self.store.record_parts
                 if p["Maintenance_ID"] == mid and p["Part_ID"] == pid),
                None,
            )
        elif compact.startswith("INSERT INTO MAINTENANCE_PART"):
            mid, pid, qty, price = params
            self.lastrowid = self.store.next_part_id
            self.store.next_part_id += 1
            self.store.record_parts.append({
                "Maintenance_Part_ID": self.lastrowid,
                "Maintenance_ID": mid,
                "Part_ID": pid,
                "Quantity_Used": qty,
                "Unit_Price": price,
            })
        elif compact.startswith("UPDATE MAINTENANCE_PART SET Quantity_Used = Quantity_Used + %s"):
            qty, price, mpid = params
            row = next(p for p in self.store.record_parts if p["Maintenance_Part_ID"] == mpid)
            row["Quantity_Used"] += qty
            row["Unit_Price"] = price
        elif compact.startswith("SELECT Maintenance_Part_ID, Part_ID, Quantity_Used FROM MAINTENANCE_PART"):
            mpid, mid = params
            self.result = next(
                (dict(p) for p in self.store.record_parts
                 if p["Maintenance_Part_ID"] == mpid and p["Maintenance_ID"] == mid),
                None,
            )
        elif compact.startswith("DELETE FROM MAINTENANCE_PART"):
            self.store.record_parts = [p for p in self.store.record_parts if p["Maintenance_Part_ID"] != params[0]]
        else:
            raise AssertionError(f"Unexpected maintenance SQL: {compact}")

    def fetchone(self):
        return dict(self.result) if self.result is not None else None

    def fetchall(self):
        return [dict(item) for item in self.rows]


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryMaintenanceStore()
        self.role = "admin"
        self.customer_id = None
        self.app = Flask(__name__)
        self.app.before_request(self.inject_session)
        register_maintenance(self.app, self.store.connect)
        self.client = self.app.test_client()

    def inject_session(self):
        g.account = {"Role": self.role, "Customer_ID": self.customer_id}

    def valid_payload(self):
        return {
            "appointment_id": 10,
            "vehicle_id": 1,
            "mechanic_name": "Jason Lee",
            "mileage": 45000,
            "service_details": "Engine oil and filter replacement",
            "labor_cost": "60.00",
            "service_charge": "15.00",
            "status": "In Progress",
            "service_date": "2026-12-09",
            "next_service_date": "2027-06-09",
        }

    def test_crud_parts_cost_calculation_and_stock_sync(self):
        created = self.client.post("/api/maintenance", json=self.valid_payload())
        self.assertEqual(created.status_code, 201)
        data = created.get_json()
        mid = data["Maintenance_ID"]
        self.assertEqual(data["License_Plate"], "WXY1234")
        self.assertEqual(str(data["Service_Charge"]), "15.00")
        self.assertEqual(str(data["Total_Cost"]), "75.00")
        self.assertEqual(self.store.appointments[10]["appointment_status"], "Pending")

        added_part = self.client.post(f"/api/maintenance/{mid}/parts", json={"part_id": 1, "quantity_used": 2})
        self.assertEqual(added_part.status_code, 201)
        updated_data = added_part.get_json()
        self.assertEqual(self.store.spare_parts[1]["quantity"], 3)
        self.assertEqual(str(updated_data["Parts_Cost"]), "90.00")
        self.assertEqual(str(updated_data["Total_Cost"]), "165.00")

        too_much = self.client.post(f"/api/maintenance/{mid}/parts", json={"part_id": 1, "quantity_used": 10})
        self.assertEqual(too_much.status_code, 409)
        self.assertEqual(self.store.spare_parts[1]["quantity"], 3)

        mp_id = updated_data["parts"][0]["Maintenance_Part_ID"]
        removed = self.client.delete(f"/api/maintenance/{mid}/parts/{mp_id}")
        self.assertEqual(removed.status_code, 200)
        self.assertEqual(self.store.spare_parts[1]["quantity"], 5)
        self.assertEqual(str(removed.get_json()["Total_Cost"]), "75.00")

        self.client.post(f"/api/maintenance/{mid}/parts", json={"part_id": 2, "quantity_used": 1})
        self.assertEqual(self.store.spare_parts[2]["quantity"], 1)

        completed = self.client.put(f"/api/maintenance/{mid}", json={
            **self.valid_payload(), "labor_cost": "70.00", "service_charge": "17.00",
            "status": "Completed",
        })
        self.assertEqual(completed.status_code, 200)
        self.assertEqual(str(completed.get_json()["Total_Cost"]), "105.50")
        self.assertEqual(str(completed.get_json()["Service_Charge"]), "17.00")
        self.assertEqual(self.store.appointments[10]["appointment_status"], "Pending")
        self.assertEqual(len(self.client.get("/api/maintenance?q=WXY1234").get_json()), 1)
        self.assertEqual(self.client.get("/api/maintenance?q=missing").get_json(), [])

        self.assertEqual(self.client.delete(f"/api/maintenance/{mid}").status_code, 204)
        self.assertEqual(self.store.spare_parts[2]["quantity"], 2)

    def test_appointment_vehicle_relationship_checked_on_create_and_update(self):
        invalid = self.client.post("/api/maintenance", json={
            **self.valid_payload(), "vehicle_id": 2,
        })
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("does not belong", invalid.get_json()["error"])
        self.assertEqual(self.store.records, [])

        created = self.client.post("/api/maintenance", json=self.valid_payload())
        self.assertEqual(created.status_code, 201)
        mid = created.get_json()["Maintenance_ID"]
        invalid_update = self.client.put(
            f"/api/maintenance/{mid}",
            json={**self.valid_payload(), "vehicle_id": 2},
        )
        self.assertEqual(invalid_update.status_code, 400)
        self.assertEqual(self.store.records[0]["Vehicle_ID"], 1)

    def test_validation_and_role_permissions(self):
        self.assertEqual(self.client.post("/api/maintenance", json=[]).status_code, 400)
        with self.assertRaises(ValueError):
            maintenance_values({**self.valid_payload(), "next_service_date": "2026-12-01"})
        with self.assertRaises(ValueError):
            maintenance_values({**self.valid_payload(), "labor_cost": "-5"})
        with self.assertRaises(ValueError):
            maintenance_values({**self.valid_payload(), "service_charge": "1.009"})

        self.client.post("/api/maintenance", json=self.valid_payload())
        self.client.post("/api/maintenance", json={
            "appointment_id": None, "vehicle_id": 2, "mechanic_name": "Sam",
            "mileage": 12000, "service_details": "Brake inspection",
            "labor_cost": "40.00", "status": "Pending", "service_date": "2026-12-09",
        })

        self.role = "customer"
        self.customer_id = 1
        history = self.client.get("/api/maintenance")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.get_json()), 1)
        self.assertEqual(history.get_json()[0]["License_Plate"], "WXY1234")
        self.assertEqual(self.client.get("/api/maintenance/2").status_code, 404)
        self.assertEqual(self.client.post("/api/maintenance", json=self.valid_payload()).status_code, 403)

    def test_ui_handles_empty_vehicles_and_create_flow(self):
        rendered = []
        fake_page = type("FakePage", (), {"update": lambda self: None, "show_dialog": lambda self, d: None})()
        vehicles_data = []

        def api(path, method="GET", payload=None):
            if path == "vehicles":
                return vehicles_data
            if path == "customers":
                return [{"Customer_ID": 1, "Cus_Name": "Alicia Tan"}]
            if path == "appointments":
                return []
            if path == "spare-parts":
                return list(self.store.spare_parts.values())
            response = self.client.open("/api/" + path, method=method, json=payload)
            if response.status_code >= 400:
                raise RuntimeError(response.get_json()["error"])
            return None if response.status_code == 204 else response.get_json()

        maintenance_controls(
            fake_page, api,
            heading=lambda text: ft.Text(text),
            surface=lambda content: ft.Container(content=content),
            button=lambda label, icon, on_click: ft.TextButton(label, on_click=on_click),
            render=lambda controls: rendered.append(controls),
        )
        new_btn = next(
            item for item in rendered[-1]
            if isinstance(item, ft.TextButton) and item.content == "New Maintenance Job"
        )
        new_btn.on_click(None)
        self.assertEqual(rendered[-1][0].value, "New Maintenance Job")

        vehicles_data.append(self.store.vehicles[1])
        new_btn.on_click(None)

        def flatten(items):
            for item in items:
                yield item
                for child in getattr(item, "controls", None) or []:
                    yield from flatten([child])
                content = getattr(item, "content", None)
                if isinstance(content, ft.Control):
                    yield from flatten([content])

        widgets = list(flatten(rendered[-1]))
        mechanic = next(w for w in widgets if isinstance(w, ft.TextField) and w.label == "Mechanic Name")
        details = next(w for w in widgets if isinstance(w, ft.TextField) and w.label == "Service & Diagnosis Details")
        mechanic.value = "Jason Lee"
        details.value = "Full service"
        save_btn = next(w for w in widgets if isinstance(w, ft.TextButton) and w.content == "Save Maintenance")
        save_btn.on_click(None)
        self.assertEqual(len(self.store.records), 1)
        self.assertEqual(self.store.records[0]["Mechanic_Name"], "Jason Lee")


if __name__ == "__main__":
    unittest.main()
