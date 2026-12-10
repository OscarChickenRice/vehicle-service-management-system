import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "app"))

import server
from main import check_stock
from validation import spare_part_values


class MemoryInventory:
    def __init__(self):
        self.rows = []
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

    def execute(self, sql, params=()):
        compact = " ".join(sql.split())
        if compact.startswith("SELECT * FROM spare_parts ORDER BY"):
            self.rows = sorted(self.store.rows, key=lambda item: item["part_id"], reverse=True)
        elif compact.startswith("SELECT * FROM spare_parts WHERE part_id"):
            self.result = next((row for row in self.store.rows if row["part_id"] == params[0]), None)
        elif compact.startswith("INSERT INTO spare_parts"):
            name, quantity, minimum, price = params
            self.lastrowid = self.store.next_id
            self.store.next_id += 1
            self.store.rows.append({
                "part_id": self.lastrowid,
                "part_name": name,
                "quantity": quantity,
                "minimum_stock": minimum,
                "unit_price": Decimal(price),
            })
        elif compact.startswith("UPDATE spare_parts SET"):
            name, quantity, minimum, price, part_id = params
            row = next(row for row in self.store.rows if row["part_id"] == part_id)
            row.update(part_name=name, quantity=quantity, minimum_stock=minimum, unit_price=Decimal(price))
        elif compact.startswith("DELETE FROM spare_parts"):
            self.store.rows = [row for row in self.store.rows if row["part_id"] != params[0]]
        else:
            raise AssertionError(f"Unexpected inventory SQL: {compact}")

    def fetchall(self):
        return [dict(row) for row in self.rows]

    def fetchone(self):
        return dict(self.result) if self.result is not None else None


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.app.config.update(TESTING=True)

        def test_staff_session():
            from flask import g
            g.account = {"Role": "admin", "Account_ID": 1, "Customer_ID": None}

        server.app.before_request_funcs[None] = [test_staff_session]

    def setUp(self):
        self.store = MemoryInventory()
        self.original_connect = server.connect
        server.connect = self.store.connect
        self.client = server.app.test_client()

    def tearDown(self):
        server.connect = self.original_connect

    def test_spare_part_crud_and_low_stock_refresh_data(self):
        created = self.client.post("/api/spare-parts", json={
            "part_name": "Oil Filter", "quantity": 2,
            "minimum_stock": 5, "unit_price": "12.50",
        })
        self.assertEqual(created.status_code, 201)
        part_id = created.get_json()["part_id"]

        fetched = self.client.get("/api/spare-parts").get_json()
        self.assertEqual(fetched[0]["part_name"], "Oil Filter")
        self.assertEqual(str(fetched[0]["unit_price"]), "12.50")
        self.assertEqual(check_stock(fetched[0]["quantity"], fetched[0]["minimum_stock"]), "LOW STOCK")

        updated = self.client.put(f"/api/spare-parts/{part_id}", json={
            "part_name": "Premium Oil Filter", "quantity": 8,
            "minimum_stock": 4, "unit_price": "15.75",
        })
        self.assertEqual(updated.status_code, 200)
        changed = self.client.get(f"/api/spare-parts/{part_id}").get_json()
        self.assertEqual(changed["part_name"], "Premium Oil Filter")
        self.assertEqual(check_stock(changed["quantity"], changed["minimum_stock"]), "IN STOCK")

        deleted = self.client.delete(f"/api/spare-parts/{part_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get(f"/api/spare-parts/{part_id}").status_code, 404)

    def test_stock_status_zero_threshold_and_boundaries(self):
        self.assertEqual(check_stock(0, 0), "OUT OF STOCK")
        self.assertEqual(check_stock(0, 5), "OUT OF STOCK")
        self.assertEqual(check_stock(2, 5), "LOW STOCK")
        self.assertEqual(check_stock(5, 5), "IN STOCK")
        self.assertEqual(check_stock(6, 5), "IN STOCK")

    def test_spare_part_input_validation(self):
        with self.assertRaises(ValueError):
            spare_part_values({"part_name": "Oil", "quantity": "-1", "minimum_stock": 0, "unit_price": "1.00"})
        with self.assertRaises(ValueError):
            spare_part_values({"part_name": "Oil", "quantity": 1, "minimum_stock": 0, "unit_price": "1.009"})
        response = self.client.post("/api/spare-parts", json={
            "part_name": "Oil", "quantity": -1, "minimum_stock": 0, "unit_price": "1.00",
        })
        self.assertEqual(response.status_code, 400)

    def test_missing_part_errors_are_reported(self):
        self.assertEqual(self.client.get("/api/spare-parts/99").status_code, 404)
        self.assertEqual(self.client.delete("/api/spare-parts/99").status_code, 404)


if __name__ == "__main__":
    unittest.main()
