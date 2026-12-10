import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import server
from validation import vehicle_values


class MemoryRecordStore:
    def __init__(self):
        self.customers = [
            {"Customer_ID": 1, "Cus_Name": "Alicia Tan", "Phone": "0123456789"},
            {"Customer_ID": 2, "Cus_Name": "Ben Lim", "Phone": "0198765432"},
        ]
        self.vehicles = [
            {"Vehicle_ID": 1, "Customer_ID": 1, "License_Plate": "WXY1234",
             "VIN": "1HGCM82633A004352", "Make": "Honda", "Model": "Civic", "Year": 2022},
            {"Vehicle_ID": 2, "Customer_ID": 2, "License_Plate": "ABC9988",
             "VIN": "2HGCM82633A004353", "Make": "Honda", "Model": "City", "Year": 2021},
        ]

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


class MemoryCursor:
    def __init__(self, store):
        self.store = store
        self.rows = []
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        compact = " ".join(sql.split())
        if compact.startswith("SELECT * FROM VEHICLE WHERE Customer_ID = %s"):
            customer_id, *search_values = params
            self.rows = [row for row in self.store.vehicles if row["Customer_ID"] == customer_id]
            if search_values:
                query = str(search_values[0]).strip("%").casefold()
                self.rows = [row for row in self.rows
                             if query in " ".join(map(str, row.values())).casefold()]
        elif compact.startswith("SELECT * FROM VEHICLE WHERE ("):
            query = str(params[0]).strip("%").casefold()
            self.rows = [row for row in self.store.vehicles
                         if query in " ".join(map(str, row.values())).casefold()]
            self.rows.sort(key=lambda row: row["Vehicle_ID"], reverse=True)
        elif compact.startswith("SELECT * FROM CUSTOMER WHERE ("):
            query = str(params[0]).strip("%").casefold()
            self.rows = [row for row in self.store.customers
                         if query in " ".join(map(str, row.values())).casefold()]
            self.rows.sort(key=lambda row: row["Customer_ID"], reverse=True)
        elif compact.startswith("SELECT * FROM CUSTOMER ORDER BY"):
            self.rows = list(reversed(self.store.customers))
        elif compact.startswith("SELECT * FROM CUSTOMER WHERE Customer_ID = %s"):
            self.result = next((row for row in self.store.customers if row["Customer_ID"] == params[0]), None)
        else:
            raise AssertionError(f"Unexpected SQL: {compact}")

    def fetchall(self):
        return [dict(row) for row in self.rows]

    def fetchone(self):
        return dict(self.result) if self.result else None


class CustomerVehicleTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryRecordStore()
        self.original_connect = server.connect
        server.connect = self.store.connect
        server.app.config.update(TESTING=True)
        server.app.before_request_funcs[None] = [self.inject_session]
        self.role = "admin"
        self.customer_id = None
        self.client = server.app.test_client()

    def tearDown(self):
        server.connect = self.original_connect

    def inject_session(self):
        from flask import g
        g.account = {"Role": self.role, "Account_ID": 1, "Customer_ID": self.customer_id}

    def test_vehicle_registration_and_vin_validation(self):
        data = {
            "License_Plate": "abc1234", "VIN": "1HGCM82633A004352",
            "Make": "Honda", "Model": "Civic", "Year": "2022",
            "Color": "Black", "Customer_ID": "1",
        }
        self.assertEqual(vehicle_values(data)[0], "ABC1234")
        self.assertIsNone(vehicle_values({**data, "VIN": ""})[1])
        self.assertIsNone(vehicle_values({**data, "VIN": None})[1])
        for invalid in ("1HGCM82633A00435I", "1HGCM82633A00435O", "1HGCM82633A00435Q"):
            with self.subTest(vin=invalid), self.assertRaises(ValueError):
                vehicle_values({**data, "VIN": invalid})

    def test_staff_search_and_customer_vehicle_search_stay_scoped(self):
        result = self.client.get("/api/customers?q=alicia").get_json()
        self.assertEqual([row["Customer_ID"] for row in result], [1])
        result = self.client.get("/api/vehicles?q=abc").get_json()
        self.assertEqual([row["Vehicle_ID"] for row in result], [2])

        self.role = "customer"
        self.customer_id = 1
        own = self.client.get("/api/vehicles?q=honda").get_json()
        self.assertEqual([row["Vehicle_ID"] for row in own], [1])
        self.assertEqual(self.client.get("/api/vehicles/2").status_code, 403)
        self.assertEqual(self.client.get("/api/customers").status_code, 403)
        self.assertEqual(self.client.get("/api/customers/2").status_code, 403)


if __name__ == "__main__":
    unittest.main()
