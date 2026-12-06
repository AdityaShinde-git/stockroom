import json
import os
import tempfile
import unittest

from stockroom.store import (
    DuplicateSKU,
    InvalidReceipt,
    InsufficientStock,
    InventoryStore,
    ProductNotFound,
)
from thesagra.query.engine import RelationalEngine
from thesagra.query.parser import parse
from thesagra.storage.database import DatabaseFile
from thesagra.storage.page import (
    HEADER_SIZE,
    PAGE_SIZE,
    PAGE_KIND_DATA_CHAIN,
    encode_data_payload,
    encode_record,
    decode_page,
)


class InventoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.directory.name, "stockroom.db")
        self.store = InventoryStore(self.database_path)

    def tearDown(self):
        self.directory.cleanup()

    def test_duplicate_sku_is_rejected(self):
        self.store.create_product("MUG-01", "Travel mug", 18.5, 6)
        with self.assertRaises(DuplicateSKU):
            self.store.create_product("MUG-01", "Another mug", 20, 2)

    def test_order_reduces_stock_and_updates_summary(self):
        product = self.store.create_product("BEAN-01", "Coffee beans", 12.5, 8)
        order = self.store.create_order(
            "Ada Lovelace",
            [{"product_id": product["id"], "quantity": 3}],
        )
        self.assertEqual(order["total"], 37.5)
        self.assertEqual(order["items"][0]["product_name"], "Coffee beans")
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 5)
        self.assertEqual(self.store.summary()["order_count"], 1)
        movement = self.store.list_stock_movements()[0]
        self.assertEqual(movement["quantity_change"], -3)
        self.assertEqual(movement["reason"], "Order #1")
        sales_order = self.store._execute(
            "SELECT status, total_scaled FROM sales_orders "
            "WHERE customer_name=?;",
            ["Ada Lovelace"],
        ).rows[0]
        self.assertEqual(sales_order, ("fulfilled", 375000))
        scaled_balance = self.store._execute(
            "SELECT on_hand_scaled, product_variant_id, organization_id "
            "FROM inventory_balances WHERE product_id=?;",
            [product["id"]],
        ).rows[0]
        self.assertEqual(scaled_balance, (50000, product["id"], 1))
        stock_bucket = self.store._execute(
            "SELECT quantity_on_hand_scaled, quantity_reserved_scaled "
            "FROM inventory_stock_buckets WHERE product_variant_id=?;",
            [product["id"]],
        ).rows[0]
        self.assertEqual(stock_bucket, (50000, 0))
        self.assertEqual(self.store.reconcile_inventory(), [])


    def test_insufficient_stock_rolls_back_order(self):
        product = self.store.create_product("TEA-01", "Green tea", 7, 2)
        with self.assertRaises(InsufficientStock):
            self.store.create_order(
                "Grace Hopper",
                [{"product_id": product["id"], "quantity": 3}],
            )
        self.assertEqual(self.store.list_orders(), [])
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 2)

    def test_unknown_product_is_rejected(self):
        with self.assertRaises(ProductNotFound):
            self.store.create_order(
                "Grace Hopper",
                [{"product_id": 999, "quantity": 1}],
            )

    def test_inventory_persists_when_store_reopens(self):
        self.store.create_product("PEN-01", "Fountain pen", 32, 4)
        reopened = InventoryStore(self.database_path)
        self.assertEqual(reopened.list_products()[0]["sku"], "PEN-01")
        self.assertEqual(
            reopened._execute(
                "SELECT COUNT(*) FROM product_variants WHERE product_id=?;",
                [1],
            ).rows[0][0],
            1,
        )

    def test_stock_adjustment_is_audited_and_cannot_go_negative(self):
        product = self.store.create_product("PEN-02", "Ballpoint pen", 3, 5, 2)

        updated = self.store.adjust_stock(product["id"], -2, "Cycle count")

        self.assertEqual(updated["stock_quantity"], 3)
        self.assertEqual(self.store.summary()["low_stock_count"], 0)
        self.assertEqual(self.store.list_stock_movements()[0]["reason"], "Cycle count")
        with self.assertRaises(InsufficientStock):
            self.store.adjust_stock(product["id"], -4, "Damaged stock")
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 3)

    def test_purchase_order_partial_receipt_updates_balance_and_ledger(self):
        product = self.store.create_product("SOAP-1", "Hand soap", 8, 2)
        supplier = self.store.create_supplier(
            "Northwind Supply",
            email="orders@example.test",
        )
        order = self.store.create_purchase_order(
            supplier["id"],
            [{"product_id": product["id"], "quantity": 5, "unit_cost": 3.25}],
        )
        item_id = order["items"][0]["id"]

        partial = self.store.receive_purchase_order(
            order["id"],
            [{"item_id": item_id, "quantity": 2}],
        )

        self.assertEqual(partial["status"], "partially_received")
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 4)
        purchase_balance = self.store._execute(
            "SELECT on_hand_scaled, on_order_scaled "
            "FROM inventory_balances WHERE product_id=?;",
            [product["id"]],
        ).rows[0]
        self.assertEqual(purchase_balance, (40000, 30000))
        bucket_balance = self.store._execute(
            "SELECT quantity_on_hand_scaled, quantity_on_order_scaled "
            "FROM inventory_stock_buckets WHERE product_variant_id=?;",
            [product["id"]],
        ).rows[0]
        self.assertEqual(bucket_balance, (40000, 30000))
        completed = self.store.receive_purchase_order(
            order["id"],
            [{"item_id": item_id, "quantity": 3}],
        )
        self.assertEqual(completed["status"], "received")
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 7)
        bucket_balance = self.store._execute(
            "SELECT quantity_on_hand_scaled, quantity_on_order_scaled "
            "FROM inventory_stock_buckets WHERE product_variant_id=?;",
            [product["id"]],
        ).rows[0]
        self.assertEqual(bucket_balance, (70000, 0))
        self.assertEqual(
            sum(
                row["quantity_change"]
                for row in self.store.list_stock_movements()
                if row["reason"] == f"Receipt for {order['po_number']}"
            ),
            5,
        )
        self.assertEqual(
            self.store._execute(
                "SELECT COUNT(*) FROM purchase_receipts "
                "WHERE purchase_order_id=?;",
                [order["id"]],
            ).rows[0][0],
            2,
        )
        self.assertEqual(
            self.store._execute(
                "SELECT SUM(quantity_remaining_scaled), MAX(unit_cost_scaled) "
                "FROM inventory_cost_layers WHERE product_variant_id=?;",
                [product["id"]],
            ).rows[0],
            (50000, 32500),
        )
        self.assertEqual(self.store.reconcile_inventory(), [])

    def test_purchase_receipt_succeeds_after_audit_table_spans_pages(self):
        product = self.store.create_product("SOAP-2", "Dish soap", 8, 0)
        supplier = self.store.create_supplier("Local soap supplier")
        order = self.store.create_purchase_order(
            supplier["id"],
            [{"product_id": product["id"], "quantity": 1, "unit_cost": 3}],
        )
        audit_table = self.store.engine.catalog.get_table("audit_logs")
        page_capacity = PAGE_SIZE - HEADER_SIZE
        timestamp = "2026-01-01T00:00:00.000000+00:00"

        def audit_rows():
            return self.store._execute(
                "SELECT * FROM audit_logs;"
            ).rows

        def next_id(rows):
            return max((row[0] for row in rows), default=0) + 1

        while True:
            rows = audit_rows()
            remaining_capacity = page_capacity - len(
                encode_data_payload(rows)
            )
            filler_size = 4 + len(encode_record((
                next_id(rows),
                self.store.default_organization_id,
                None,
                "x",
                "x",
                None,
                None,
                None,
                None,
                None,
                timestamp,
            )))
            if remaining_capacity < filler_size:
                break
            self.store.record_audit_event(
                self.store.default_organization_id,
                None,
                "x",
                "x",
            )

        rows = audit_rows()
        receipt_number = f"{order['po_number']}-R01"
        receipt_audit = (
            next_id(rows),
            self.store.default_organization_id,
            None,
            "purchase_order.received",
            "purchase_order",
            order["id"],
            None,
            json.dumps(
                {
                    "item_count": 1,
                    "receipt_number": receipt_number,
                    "status": "received",
                },
                sort_keys=True,
            ),
            None,
            None,
            timestamp,
        )
        remaining_capacity = page_capacity - len(encode_data_payload(rows))
        self.assertLess(
            remaining_capacity,
            4 + len(encode_record(receipt_audit)),
        )

        received = self.store.receive_purchase_order(
            order["id"],
            [{"item_id": order["items"][0]["id"], "quantity": 1}],
        )

        self.assertEqual(received["status"], "received")
        self.assertEqual(
            self.store._execute(
                "SELECT COUNT(*) FROM audit_logs;"
            ).rows[0][0],
            len(rows) + 1,
        )
        self.assertEqual(
            decode_page(
                self.store.engine.database._read_page(audit_table.page_id),
                audit_table.page_id,
            )[0],
            PAGE_KIND_DATA_CHAIN,
        )

    def test_receipt_cannot_exceed_ordered_quantity(self):
        product = self.store.create_product("OIL-1", "Olive oil", 12, 0)
        supplier = self.store.create_supplier("Local wholesaler")
        order = self.store.create_purchase_order(
            supplier["id"],
            [{"product_id": product["id"], "quantity": 2, "unit_cost": 7}],
        )
        with self.assertRaises(InvalidReceipt):
            self.store.receive_purchase_order(
                order["id"],
                [{"item_id": order["items"][0]["id"], "quantity": 3}],
            )
        self.assertEqual(self.store.list_products()[0]["stock_quantity"], 0)

    def test_existing_product_table_gets_reorder_level_migration(self):
        legacy_path = os.path.join(self.directory.name, "legacy.db")
        engine = RelationalEngine(DatabaseFile.create(legacy_path))
        engine.execute(
            parse(
                "CREATE TABLE products ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "sku TEXT NOT NULL UNIQUE, "
                "name TEXT NOT NULL, "
                "unit_price REAL NOT NULL, "
                "stock_quantity INTEGER NOT NULL DEFAULT 0, "
                "reorder_level INTEGER NOT NULL DEFAULT 5);"
            )
        )
        engine.execute(
            parse(
                "CREATE TABLE stock_movements ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "product_id INTEGER NOT NULL, "
                "quantity_change INTEGER NOT NULL, "
                "reason TEXT NOT NULL, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);"
            )
        )
        engine.execute(
            parse(
                "CREATE TABLE orders ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "customer_name TEXT NOT NULL, "
                "total REAL NOT NULL, "
                "status TEXT NOT NULL, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);"
            )
        )
        engine.execute(
            parse(
                "CREATE TABLE order_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "order_id INTEGER NOT NULL, "
                "product_id INTEGER NOT NULL, "
                "quantity INTEGER NOT NULL, "
                "unit_price REAL NOT NULL);"
            )
        )
        engine.execute(
            parse(
                "INSERT INTO products "
                "(sku, name, unit_price, stock_quantity, reorder_level) "
                "VALUES ('LEGACY-1', 'Legacy product', 8, 2, 5);"
            )
        )
        engine.execute(
            parse(
                "INSERT INTO stock_movements "
                "(product_id, quantity_change, reason) "
                "VALUES (1, -1, 'Legacy adjustment');"
            )
        )
        engine.execute(
            parse(
                "INSERT INTO orders (customer_name, total, status) "
                "VALUES ('Legacy customer', 8, 'placed');"
            )
        )
        engine.execute(
            parse(
                "INSERT INTO order_items "
                "(order_id, product_id, quantity, unit_price) "
                "VALUES (1, 1, 1, 8);"
            )
        )

        migrated = InventoryStore(legacy_path)

        self.assertEqual(migrated.list_products()[0]["stock_quantity"], 2)
        self.assertEqual(migrated.list_products()[0]["reorder_level"], 5)
        self.assertFalse(migrated._has_column("products", "stock_quantity"))
        movements = migrated._execute(
            "SELECT quantity_change FROM inventory_movements "
            "WHERE product_id=?;",
            [1],
        ).rows
        self.assertEqual(sum(row[0] for row in movements), 2)
        self.assertEqual(migrated.reconcile_inventory(), [])
        migrated_sale = migrated._execute(
            "SELECT customer_name, status, total_scaled FROM sales_orders "
            "WHERE order_number=?;",
            ["SO-000001"],
        ).rows[0]
        self.assertEqual(
            migrated_sale,
            ("Legacy customer", "fulfilled", 80000),
        )
        migrated_sale_item = migrated._execute(
            "SELECT ordered_quantity_scaled, fulfilled_quantity_scaled "
            "FROM sales_order_items;",
        ).rows[0]
        self.assertEqual(migrated_sale_item, (10000, 10000))

        reopened = InventoryStore(legacy_path)
        movements = reopened._execute(
            "SELECT quantity_change FROM inventory_movements "
            "WHERE product_id=?;",
            [1],
        ).rows
        self.assertEqual(sum(row[0] for row in movements), 2)
