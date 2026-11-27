import os
import tempfile
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from thesagra import THESAGRAServer
from thesagra.drivers.python.client import THESAGRAConnection

from stockroom.main import create_app


class InventoryAPITests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        database_path = os.path.join(self.directory.name, "api.db")
        self.client_context = TestClient(create_app(database_path))
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.directory.cleanup()

    def test_product_and_order_flow(self):
        product_response = self.client.post(
            "/api/products",
            json={
                "sku": "CUP-1",
                "name": "Coffee cup",
                "unit_price": 12.5,
                "stock_quantity": 4,
            },
        )
        self.assertEqual(product_response.status_code, 201)
        product_id = product_response.json()["id"]

        order_response = self.client.post(
            "/api/orders",
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": product_id, "quantity": 2}],
            },
        )
        self.assertEqual(order_response.status_code, 201)
        self.assertEqual(
            self.client.get("/api/products").json()[0]["stock_quantity"],
            2,
        )
        self.assertEqual(self.client.get("/api/summary").json()["order_count"], 1)

    def test_duplicate_sku_and_insufficient_stock_return_conflict(self):
        product = {
            "sku": "MUG-1",
            "name": "Travel mug",
            "unit_price": 18,
            "stock_quantity": 1,
        }
        created = self.client.post("/api/products", json=product)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.client.post("/api/products", json=product).status_code, 409)

        response = self.client.post(
            "/api/orders",
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": created.json()["id"], "quantity": 2}],
            },
        )
        self.assertEqual(response.status_code, 409)

    def test_stock_adjustment_and_product_update(self):
        created = self.client.post(
            "/api/products",
            json={
                "sku": "PEN-1",
                "name": "Fountain pen",
                "unit_price": 32,
                "stock_quantity": 5,
                "reorder_level": 2,
            },
        )
        product_id = created.json()["id"]

        updated = self.client.put(
            f"/api/products/{product_id}",
            json={
                "sku": "PEN-1",
                "name": "Classic fountain pen",
                "unit_price": 35,
                "reorder_level": 3,
            },
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["name"], "Classic fountain pen")

        adjusted = self.client.post(
            f"/api/products/{product_id}/adjust",
            json={"quantity_change": -3, "reason": "Cycle count"},
        )
        self.assertEqual(adjusted.status_code, 200)
        self.assertEqual(adjusted.json()["stock_quantity"], 2)
        self.assertEqual(self.client.get("/api/summary").json()["low_stock_count"], 1)
        self.assertEqual(
            self.client.get("/api/stock-movements").json()[0]["reason"],
            "Cycle count",
        )

    def test_supplier_purchase_order_and_receiving_workflow(self):
        product = self.client.post(
            "/api/products",
            json={
                "sku": "TEA-2",
                "name": "Earl Grey",
                "unit_price": 9,
                "stock_quantity": 1,
            },
        ).json()
        supplier = self.client.post(
            "/api/suppliers",
            json={"name": "Tea distributor", "email": "tea@example.test"},
        )
        self.assertEqual(supplier.status_code, 201)
        purchase_order = self.client.post(
            "/api/purchase-orders",
            json={
                "supplier_id": supplier.json()["id"],
                "items": [
                    {
                        "product_id": product["id"],
                        "quantity": 4,
                        "unit_cost": 2.5,
                    }
                ],
            },
        )
        self.assertEqual(purchase_order.status_code, 201)
        po = purchase_order.json()
        item_id = po["items"][0]["id"]

        received = self.client.post(
            f"/api/purchase-orders/{po['id']}/receive",
            json={"items": [{"item_id": item_id, "quantity": 2}]},
        )

        self.assertEqual(received.status_code, 200)
        self.assertEqual(received.json()["status"], "partially_received")
        self.assertEqual(
            self.client.get("/api/products").json()[0]["stock_quantity"],
            3,
        )

    def test_dashboard_and_docs_load(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_partial_remote_config_does_not_fall_back_to_local_file(self):
        settings = {
            "THESAGRA_DATABASE": "stockroom",
            "THESAGRA_APP_USERNAME": "stockroom_app",
            "THESAGRA_APP_PASSWORD": "app-secret",
        }
        with patch.dict(os.environ, settings, clear=True):
            with self.assertRaisesRegex(ValueError, "THESAGRA_HOST"):
                with TestClient(create_app()):
                    pass

    def test_placeholder_remote_host_is_rejected_before_connecting(self):
        settings = {
            "THESAGRA_HOST": "<database-service-private-hostname>",
            "THESAGRA_PORT": "5439",
            "THESAGRA_DATABASE": "stockroom",
            "THESAGRA_APP_USERNAME": "stockroom_app",
            "THESAGRA_APP_PASSWORD": "app-secret",
        }
        with patch.dict(os.environ, settings, clear=True):
            with self.assertRaisesRegex(ValueError, "actual private hostname"):
                with TestClient(create_app()):
                    pass

    def test_remote_database_config_persists_api_data(self):
        data_directory = os.path.join(self.directory.name, "hosted")
        server = THESAGRAServer(
            os.path.join(self.directory.name, "unused.db"),
            host="127.0.0.1",
            port=0,
            username="root",
            password="strong-admin-secret",
            database_directory=data_directory,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address
        try:
            with THESAGRAConnection(
                host=host,
                port=port,
                username="root",
                password="strong-admin-secret",
            ) as admin:
                admin.create_database("stockroom")
                admin.create_role("stockroom_rw")
                admin.create_user("stockroom_app", "stockroom-app-secret")
                admin.grant_role("stockroom_rw", "stockroom_app")
                for privilege in ("CONNECT", "READ", "WRITE"):
                    admin.grant_database(
                        "stockroom_rw",
                        "stockroom",
                        privilege,
                    )

            settings = {
                "THESAGRA_HOST": host,
                "THESAGRA_PORT": str(port),
                "THESAGRA_DATABASE": "stockroom",
                "THESAGRA_APP_USERNAME": "stockroom_app",
                "THESAGRA_APP_PASSWORD": "stockroom-app-secret",
            }
            with patch.dict(os.environ, settings):
                os.environ.pop("THESAGRA_URL", None)
                with TestClient(create_app()) as remote_client:
                    created = remote_client.post(
                        "/api/products",
                        json={
                            "sku": "REMOTE-1",
                            "name": "Remote mug",
                            "unit_price": 14.5,
                            "stock_quantity": 5,
                        },
                    )
                    self.assertEqual(created.status_code, 201)
                    self.assertEqual(
                        remote_client.get("/api/products").json()[0]["sku"],
                        "REMOTE-1",
                    )

                with TestClient(create_app()) as reopened_client:
                    products = reopened_client.get("/api/products").json()
                    self.assertEqual(products[0]["sku"], "REMOTE-1")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
