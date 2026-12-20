import os
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from thesagra import THESAGRAServer
from thesagra.drivers.python.client import THESAGRAConnection

from stockroom.main import create_app


class InventoryAPITests(unittest.TestCase):
    setup_token = "test-bootstrap-token-for-local-suite"

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        database_path = os.path.join(self.directory.name, "api.db")
        self.database_path = database_path
        self.client_context = TestClient(
            create_app(database_path, bootstrap_token=self.setup_token)
        )
        self.client = self.client_context.__enter__()
        response = self.client.post(
            "/api/auth/bootstrap",
            json={
                "setup_token": self.setup_token,
                "organization_name": "Test workspace",
                "name": "Test Owner",
                "email": "owner@example.test",
                "password": "test-owner-password-123",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)

    def api_request(self, method, path, client=None, **kwargs):
        client = client or self.client
        headers = dict(kwargs.pop("headers", {}))
        csrf_token = client.cookies.get("stockroom_csrf")
        if csrf_token:
            headers.setdefault("X-CSRF-Token", csrf_token)
        return client.request(method, path, headers=headers, **kwargs)

    def test_public_landing_page_is_separate_from_workspace(self):
        response = self.client.get("/landingpage")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn('href="/static/landing.css?v=26"', response.text)
        self.assertIn('src="/static/landing.js?v=19"', response.text)
        self.assertNotIn('src="/static/theme.js"', response.text)
        self.assertNotIn("data-theme-toggle", response.text)
        self.assertIn("The record says four.", response.text)
        self.assertIn("The shelf says three.", response.text)
        self.assertIn("Stockroom keeps an item's SKU", response.text)
        self.assertIn("The count finds it.", response.text)
        self.assertIn("Fifteen on hand.", response.text)
        self.assertIn('id="payoff-title"', response.text)
        self.assertIn('class="ledger-easter-egg"', response.text)
        self.assertIn('class="footer-cta" href="/"', response.text)
        self.assertNotIn("page-progress", response.text)
        self.assertNotIn("Pause footage", response.text)
        self.assertIn('href="https://mixkit.co/license/#videoFree"', response.text)
        self.assertNotIn('src="https://', response.text)
        self.assertEqual(self.client.get("/static/landing.css").status_code, 200)
        self.assertEqual(self.client.get("/static/landing.js").status_code, 200)
        self.assertEqual(
            self.client.get("/static/media/demo-stock-count.png").status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/static/media/demo-overview.png").status_code,
            200,
        )
        self.assertEqual(self.client.head("/static/media/pottery-wheel.mp4").status_code, 200)
        self.assertEqual(self.client.get("/static/theme.js").status_code, 200)

        workspace = self.client.get("/")
        self.assertEqual(workspace.status_code, 200)
        self.assertIn('data-view="suppliers"', workspace.text)
        self.assertIn('id="view-suppliers"', workspace.text)

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.directory.cleanup()

    def test_product_and_order_flow(self):
        product_response = self.api_request(
            "POST",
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

        order_response = self.api_request(
            "POST",
            "/api/orders",
            headers={"Idempotency-Key": "order-create-flow-001"},
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": product_id, "quantity": 2}],
            },
        )
        self.assertEqual(order_response.status_code, 201)
        retried_order = self.api_request(
            "POST",
            "/api/orders",
            headers={"Idempotency-Key": "order-create-flow-001"},
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": product_id, "quantity": 2}],
            },
        )
        self.assertEqual(retried_order.status_code, 201, retried_order.text)
        self.assertEqual(retried_order.json()["id"], order_response.json()["id"])
        mismatched_retry = self.api_request(
            "POST",
            "/api/orders",
            headers={"Idempotency-Key": "order-create-flow-001"},
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": product_id, "quantity": 1}],
            },
        )
        self.assertEqual(mismatched_retry.status_code, 409)
        self.assertEqual(
            self.api_request("GET", "/api/products").json()[0]["stock_quantity"],
            2,
        )
        self.assertEqual(self.api_request("GET", "/api/summary").json()["order_count"], 1)

    def test_duplicate_sku_and_insufficient_stock_return_conflict(self):
        product = {
            "sku": "MUG-1",
            "name": "Travel mug",
            "unit_price": 18,
            "stock_quantity": 1,
        }
        created = self.api_request("POST", "/api/products", json=product)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.api_request("POST", "/api/products", json=product).status_code, 409)

        response = self.api_request(
            "POST",
            "/api/orders",
            json={
                "customer_name": "Test Customer",
                "items": [{"product_id": created.json()["id"], "quantity": 2}],
            },
        )
        self.assertEqual(response.status_code, 409)

    def test_stock_adjustment_and_product_update(self):
        created = self.api_request(
            "POST",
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

        updated = self.api_request(
            "PUT",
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
        persisted = next(
            item
            for item in self.api_request("GET", "/api/products").json()
            if item["id"] == product_id
        )
        self.assertEqual(persisted["name"], "Classic fountain pen")
        self.assertEqual(persisted["unit_price"], 35)
        self.assertEqual(persisted["stock_quantity"], 5)

        adjusted = self.api_request(
            "POST",
            f"/api/products/{product_id}/adjust",
            json={"quantity_change": -3, "reason": "Cycle count"},
        )
        self.assertEqual(adjusted.status_code, 200)
        self.assertEqual(adjusted.json()["stock_quantity"], 2)
        self.assertEqual(self.api_request("GET", "/api/summary").json()["low_stock_count"], 1)
        self.assertEqual(
            self.api_request("GET", "/api/stock-movements").json()[0]["reason"],
            "Cycle count",
        )
        activity = self.api_request("GET", "/api/team/activity").json()
        product_created = next(
            item for item in activity if item["action"] == "product.created"
        )
        stock_adjusted = next(
            item for item in activity if item["action"] == "inventory.adjusted"
        )
        self.assertEqual(product_created["actor_email"], "owner@example.test")
        self.assertEqual(stock_adjusted["actor_email"], "owner@example.test")
        self.assertIn('"Cycle count"', stock_adjusted["after_json"])

    def test_stock_count_captures_variance_and_submission_is_repeatable(self):
        created = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "COUNT-1",
                "name": "Countable item",
                "unit_price": 10,
                "stock_quantity": 5,
            },
        )
        self.assertEqual(created.status_code, 201, created.text)

        started = self.api_request("POST", "/api/stock-counts")
        self.assertEqual(started.status_code, 201, started.text)
        count = started.json()
        self.assertEqual(count["status"], "in_progress")
        self.assertEqual(len(count["items"]), 1)
        item = count["items"][0]
        self.assertEqual(item["expected_quantity"], 5)
        self.assertIsNone(item["counted_quantity"])

        adjusted = self.api_request(
            "POST",
            f"/api/products/{created.json()['id']}/adjust",
            json={"quantity_change": 1, "reason": "Receipt during count"},
        )
        self.assertEqual(adjusted.status_code, 200, adjusted.text)

        recorded = self.api_request(
            "PATCH",
            f"/api/stock-counts/{count['id']}/items/{item['id']}",
            json={"counted_quantity": 3.25},
        )
        self.assertEqual(recorded.status_code, 200, recorded.text)
        self.assertEqual(recorded.json()["items"][0]["variance_quantity"], -1.75)

        submitted = self.api_request(
            "POST", f"/api/stock-counts/{count['id']}/submit"
        )
        self.assertEqual(submitted.status_code, 200, submitted.text)
        self.assertEqual(submitted.json()["status"], "submitted")
        retried = self.api_request(
            "POST", f"/api/stock-counts/{count['id']}/submit"
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(retried.json()["status"], "submitted")
        self.assertEqual(
            self.api_request("GET", "/api/products").json()[0]["stock_quantity"],
            6,
        )
        summaries = self.api_request("GET", "/api/stock-counts").json()
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0]["item_count"], 1)
        self.assertEqual(summaries[0]["counted_item_count"], 1)
        self.assertEqual(summaries[0]["discrepancy_count"], 1)
        rejected_edit = self.api_request(
            "PATCH",
            f"/api/stock-counts/{count['id']}/items/{item['id']}",
            json={"counted_quantity": 4},
        )
        self.assertEqual(rejected_edit.status_code, 409)

    def test_stock_count_cannot_submit_with_unentered_items(self):
        for sku in ("COUNT-A", "COUNT-B"):
            created = self.api_request(
                "POST",
                "/api/products",
                json={
                    "sku": sku,
                    "name": sku,
                    "unit_price": 10,
                    "stock_quantity": 1,
                },
            )
            self.assertEqual(created.status_code, 201, created.text)

        count = self.api_request("POST", "/api/stock-counts").json()
        first_item = count["items"][0]
        recorded = self.api_request(
            "PATCH",
            f"/api/stock-counts/{count['id']}/items/{first_item['id']}",
            json={"counted_quantity": 0},
        )
        self.assertEqual(recorded.status_code, 200, recorded.text)
        incomplete = self.api_request(
            "POST", f"/api/stock-counts/{count['id']}/submit"
        )
        self.assertEqual(incomplete.status_code, 409)

        for item in count["items"][1:]:
            recorded = self.api_request(
                "PATCH",
                f"/api/stock-counts/{count['id']}/items/{item['id']}",
                json={"counted_quantity": 1},
            )
            self.assertEqual(recorded.status_code, 200, recorded.text)
        submitted = self.api_request(
            "POST", f"/api/stock-counts/{count['id']}/submit"
        )
        self.assertEqual(submitted.status_code, 200, submitted.text)

    def test_stock_count_is_scoped_to_the_active_workspace(self):
        created = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "PRIVATE-COUNT",
                "name": "Private count item",
                "unit_price": 10,
                "stock_quantity": 1,
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        count = self.api_request("POST", "/api/stock-counts").json()

        other_workspace = self.api_request(
            "POST",
            "/api/organizations",
            json={"name": "Another workspace"},
        )
        self.assertEqual(other_workspace.status_code, 201, other_workspace.text)
        switched = self.api_request(
            "POST",
            "/api/auth/switch-organization",
            json={"organization_id": other_workspace.json()["id"]},
        )
        self.assertEqual(switched.status_code, 200, switched.text)
        self.assertEqual(self.api_request("GET", "/api/stock-counts").json(), [])
        self.assertEqual(
            self.api_request(
                "GET", f"/api/stock-counts/{count['id']}"
            ).status_code,
            404,
        )

    def test_catalog_metadata_barcode_lookup_and_idempotent_adjustment(self):
        category = self.api_request(
            "POST",
            "/api/categories",
            json={"name": "Beverages", "description": "Drinks"},
        )
        self.assertEqual(category.status_code, 201, category.text)
        unit = self.api_request(
            "POST",
            "/api/units",
            json={
                "name": "Bottle",
                "abbreviation": "btl",
                "measurement_type": "count",
            },
        )
        self.assertEqual(unit.status_code, 201, unit.text)
        product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "JUICE-1",
                "name": "Apple juice",
                "brand": "Orchard",
                "category_id": category.json()["id"],
                "base_unit_id": unit.json()["id"],
                "barcode": "0123456789012",
                "unit_price": 3.25,
                "unit_cost": 1.5,
                "stock_quantity": 4,
            },
        )
        self.assertEqual(product.status_code, 201, product.text)
        self.assertEqual(product.json()["category_name"], "Beverages")
        self.assertEqual(product.json()["brand"], "Orchard")
        self.assertEqual(product.json()["unit_abbreviation"], "btl")
        lookup = self.api_request("GET", "/api/barcodes/0123456789012")
        self.assertEqual(lookup.status_code, 200, lookup.text)
        self.assertEqual(lookup.json()["id"], product.json()["id"])
        supplier = self.api_request(
            "POST",
            "/api/suppliers",
            json={"name": "Orchard distributor"},
        )
        self.assertEqual(supplier.status_code, 201, supplier.text)
        association = self.api_request(
            "PUT",
            f"/api/products/{product.json()['id']}/suppliers",
            json={
                "supplier_id": supplier.json()["id"],
                "supplier_sku": "ORCH-JUICE-1",
                "unit_cost": 1.25,
                "lead_time_days": 4,
                "is_preferred": True,
            },
        )
        self.assertEqual(association.status_code, 200, association.text)
        self.assertTrue(association.json()[0]["is_preferred"])
        self.assertEqual(
            self.api_request(
                "GET",
                f"/api/products/{product.json()['id']}/suppliers",
            ).json()[0]["supplier_sku"],
            "ORCH-JUICE-1",
        )
        deactivated = self.api_request(
            "PATCH",
            f"/api/products/{product.json()['id']}/status",
            json={"active": False},
        )
        self.assertEqual(deactivated.status_code, 200, deactivated.text)
        self.assertFalse(deactivated.json()["is_active"])
        inactive_sale = self.api_request(
            "POST",
            "/api/orders",
            json={
                "customer_name": "Walk-in",
                "items": [{"product_id": product.json()["id"], "quantity": 1}],
            },
        )
        self.assertEqual(inactive_sale.status_code, 404)
        reactivated = self.api_request(
            "PATCH",
            f"/api/products/{product.json()['id']}/status",
            json={"active": True},
        )
        self.assertEqual(reactivated.status_code, 200, reactivated.text)

        headers = {"Idempotency-Key": "stock-adjustment-juice-001"}
        adjustment = {
            "quantity_change": 3,
            "reason": "Receiving correction",
        }
        first = self.api_request(
            "POST",
            f"/api/products/{product.json()['id']}/adjust",
            headers=headers,
            json=adjustment,
        )
        retry = self.api_request(
            "POST",
            f"/api/products/{product.json()['id']}/adjust",
            headers=headers,
            json=adjustment,
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["stock_quantity"], 7)
        movements = self.api_request(
            "GET",
            f"/api/products/{product.json()['id']}/history",
        )
        self.assertEqual(movements.status_code, 200, movements.text)
        self.assertEqual(
            sum(
                movement["reason"] == "Receiving correction"
                for movement in movements.json()
            ),
            1,
        )
        reused_key = self.api_request(
            "POST",
            f"/api/products/{product.json()['id']}/adjust",
            headers=headers,
            json={
                "quantity_change": 1,
                "reason": "Different correction",
            },
        )
        self.assertEqual(reused_key.status_code, 409, reused_key.text)
        self.assertTrue(
            self.api_request("GET", "/api/inventory/reconciliation").json()["balanced"]
        )

    def test_category_master_supports_hierarchy_edits_and_safe_deactivation(self):
        root = self.api_request(
            "POST",
            "/api/categories",
            json={"name": "Pantry", "description": "Shelf-stable goods"},
        )
        self.assertEqual(root.status_code, 201, root.text)
        child = self.api_request(
            "POST",
            "/api/categories",
            json={"name": "Tea", "parent_id": root.json()["id"]},
        )
        self.assertEqual(child.status_code, 201, child.text)
        self.assertEqual(child.json()["parent_name"], "Pantry")

        cycle = self.api_request(
            "PATCH",
            f"/api/categories/{root.json()['id']}",
            json={"name": "Pantry", "parent_id": child.json()["id"]},
        )
        self.assertEqual(cycle.status_code, 422, cycle.text)

        updated = self.api_request(
            "PATCH",
            f"/api/categories/{root.json()['id']}",
            json={
                "name": "Dry goods",
                "description": "Updated description",
                "parent_id": None,
            },
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["name"], "Dry goods")
        categories = self.api_request("GET", "/api/categories").json()
        self.assertEqual(
            next(item for item in categories if item["id"] == child.json()["id"])["parent_name"],
            "Dry goods",
        )

        blocked = self.api_request(
            "PATCH",
            f"/api/categories/{root.json()['id']}/status",
            json={"active": False},
        )
        self.assertEqual(blocked.status_code, 409, blocked.text)
        deactivated_child = self.api_request(
            "PATCH",
            f"/api/categories/{child.json()['id']}/status",
            json={"active": False},
        )
        self.assertEqual(deactivated_child.status_code, 200, deactivated_child.text)
        deactivated_root = self.api_request(
            "PATCH",
            f"/api/categories/{root.json()['id']}/status",
            json={"active": False},
        )
        self.assertEqual(deactivated_root.status_code, 200, deactivated_root.text)
        inactive_category_product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "INACTIVE-CATEGORY",
                "name": "Inactive category item",
                "unit_price": 5,
                "stock_quantity": 0,
                "category_id": root.json()["id"],
            },
        )
        self.assertEqual(inactive_category_product.status_code, 422)
        reactivated_root = self.api_request(
            "PATCH",
            f"/api/categories/{root.json()['id']}/status",
            json={"active": True},
        )
        self.assertEqual(reactivated_root.status_code, 200, reactivated_root.text)
        missing = self.api_request(
            "PATCH",
            "/api/categories/99999/status",
            json={"active": True},
        )
        self.assertEqual(missing.status_code, 404)

    def test_supplier_purchase_order_and_receiving_workflow(self):
        product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "TEA-2",
                "name": "Earl Grey",
                "unit_price": 9,
                "stock_quantity": 1,
            },
        ).json()
        second_product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "TEA-3",
                "name": "Tea tins",
                "unit_price": 5,
                "stock_quantity": 0,
            },
        ).json()
        supplier = self.api_request(
            "POST",
            "/api/suppliers",
            json={
                "name": "Tea distributor",
                "contact_name": "Asha Rao",
                "email": "tea@example.test",
                "address": "12 Market Road",
            },
        )
        self.assertEqual(supplier.status_code, 201)
        purchase_order = self.api_request(
            "POST",
            "/api/purchase-orders",
            json={
                "supplier_id": supplier.json()["id"],
                "items": [
                    {
                        "product_id": product["id"],
                        "quantity": 4,
                        "unit_cost": 2.5,
                    },
                    {
                        "product_id": second_product["id"],
                        "quantity": 2,
                        "unit_cost": 1.25,
                    },
                ],
            },
        )
        self.assertEqual(purchase_order.status_code, 201)
        po = purchase_order.json()
        item_id = po["items"][0]["id"]

        pdf = self.api_request("GET", f"/api/purchase-orders/{po['id']}/pdf")
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertIn(f'filename="{po["po_number"]}.pdf"', pdf.headers["content-disposition"])
        self.assertTrue(pdf.content.startswith(b"%PDF-1.4"))
        self.assertIn(b"Tea distributor", pdf.content)
        self.assertIn(b"Asha Rao", pdf.content)
        self.assertIn(b"Earl Grey", pdf.content)
        self.assertIn(b"Tea tins", pdf.content)
        self.assertIn(b"INR 12.50", pdf.content)

        received = self.api_request(
            "POST",
            f"/api/purchase-orders/{po['id']}/receive",
            json={"items": [{"item_id": item_id, "quantity": 2}]},
        )

        self.assertEqual(received.status_code, 200)
        self.assertEqual(received.json()["status"], "partially_received")
        self.assertEqual(
            self.api_request("GET", "/api/products").json()[0]["stock_quantity"],
            3,
        )
        activity = self.api_request("GET", "/api/team/activity").json()
        self.assertTrue(
            {"supplier.created", "purchase_order.created", "purchase_order.received"}
            <= {entry["action"] for entry in activity}
        )
        self.assertTrue(
            all(
                entry["actor_email"] == "owner@example.test"
                for entry in activity
                if entry["action"].startswith(("supplier.", "purchase_order."))
            )
        )

    def test_dashboard_and_docs_load(self):
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn('id="purchasing-page-orders"', dashboard.text)
        self.assertIn('id="purchasing-page-suppliers"', dashboard.text)
        self.assertIn('id="purchasing-page-create"', dashboard.text)
        self.assertIn('id="view-categories"', dashboard.text)
        self.assertEqual(self.client.get("/docs").status_code, 200)
        self.assertEqual(
            self.api_request("GET", "/api/auth/me").json()["organization"]["currency"],
            "INR",
        )

    def test_authentication_and_csrf_protect_inventory_api(self):
        response = self.api_request(
            "POST",
            "/api/products",
            headers={"X-CSRF-Token": "invalid"},
            json={
                "sku": "CSRF-1",
                "name": "Protected item",
                "unit_price": 5,
                "stock_quantity": 1,
            },
        )
        self.assertEqual(response.status_code, 403)

        logout = self.api_request("POST", "/api/auth/logout", json={})
        self.assertEqual(logout.status_code, 204, logout.text)
        self.assertEqual(self.client.get("/api/products").status_code, 401)
        bad_login = self.api_request(
            "POST",
            "/api/auth/login",
            json={"email": "owner@example.test", "password": "incorrect"},
        )
        self.assertEqual(bad_login.status_code, 401)
        login = self.api_request(
            "POST",
            "/api/auth/login",
            json={
                "email": "OWNER@example.test",
                "password": "test-owner-password-123",
            },
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(
            self.api_request("GET", "/api/auth/me").json()["role"],
            "Owner",
        )

    def test_invitation_grants_only_assigned_permissions(self):
        invitation = self.api_request(
            "POST",
            "/api/team/invitations",
            json={"email": "staff@example.test", "role": "Staff"},
        )
        self.assertEqual(invitation.status_code, 201)
        token = parse_qs(urlparse(invitation.json()["invitation_url"]).query)["invite"][0]
        accepted = self.api_request(
            "POST",
            "/api/auth/accept-invitation",
            json={
                "token": token,
                "name": "Inventory Staff",
                "password": "staff-account-password-123",
            },
        )
        self.assertEqual(accepted.status_code, 201)
        self.assertEqual(
            self.api_request("GET", "/api/auth/me").json()["role"],
            "Staff",
        )
        self.assertEqual(self.api_request("GET", "/api/products").status_code, 200)
        self.assertEqual(self.api_request("GET", "/api/purchase-orders").status_code, 200)
        self.assertEqual(self.api_request("GET", "/api/team/members").status_code, 403)
        denied = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "STAFF-1",
                "name": "Not permitted",
                "unit_price": 5,
                "stock_quantity": 1,
            },
        )
        self.assertEqual(denied.status_code, 403)

        logout = self.api_request("POST", "/api/auth/logout", json={})
        self.assertEqual(logout.status_code, 204, logout.text)
        self.api_request(
            "POST",
            "/api/auth/login",
            json={
                "email": "owner@example.test",
                "password": "test-owner-password-123",
            },
        )
        members = self.api_request("GET", "/api/team/members").json()
        staff_member = next(member for member in members if member["email"] == "staff@example.test")
        updated = self.api_request(
            "PATCH",
            f"/api/team/members/{staff_member['id']}",
            json={"role": "Manager"},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(
            next(member for member in updated.json() if member["email"] == "staff@example.test")["role"],
            "Manager",
        )
        updated_staff = next(
            member
            for member in updated.json()
            if member["email"] == "staff@example.test"
        )
        self.assertTrue(updated_staff["joined_at"])
        self.assertTrue(updated_staff["last_login_at"])
        activity = self.api_request("GET", "/api/team/activity")
        self.assertEqual(activity.status_code, 200, activity.text)
        role_change = next(
            item
            for item in activity.json()
            if item["action"] == "team.member_updated"
        )
        self.assertEqual(role_change["actor_email"], "owner@example.test")
        self.assertIn('"Manager"', role_change["after_json"])

    def test_pending_invitation_can_be_listed_and_revoked(self):
        created = self.api_request(
            "POST",
            "/api/team/invitations",
            json={"email": "pending@example.test", "role": "Staff"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        invitation_token = parse_qs(
            urlparse(created.json()["invitation_url"]).query
        )["invite"][0]
        invitations = self.api_request("GET", "/api/team/invitations")
        self.assertEqual(invitations.status_code, 200, invitations.text)
        invitation = invitations.json()[0]
        self.assertEqual(invitation["email"], "pending@example.test")
        self.assertEqual(invitation["status"], "pending")
        self.assertEqual(invitation["created_by_email"], "owner@example.test")

        revoked = self.api_request(
            "DELETE",
            f"/api/team/invitations/{invitation['id']}",
        )
        self.assertEqual(revoked.status_code, 204, revoked.text)
        self.assertEqual(self.api_request("GET", "/api/team/invitations").json(), [])
        acceptance = self.api_request(
            "POST",
            "/api/auth/accept-invitation",
            json={
                "token": invitation_token,
                "name": "Pending User",
                "password": "pending-account-password-123",
            },
        )
        self.assertEqual(acceptance.status_code, 400, acceptance.text)

        activity = self.api_request("GET", "/api/team/activity")
        self.assertEqual(activity.status_code, 200, activity.text)
        self.assertEqual(
            [entry["action"] for entry in activity.json()[:2]],
            ["team.invitation_revoked", "team.invitation_created"],
        )
        self.assertTrue(
            all(
                entry["actor_email"] == "owner@example.test"
                for entry in activity.json()[:2]
            )
        )

    def test_invitation_expiry_is_configurable_and_bounded(self):
        started_at = datetime.now(timezone.utc)
        created = self.api_request(
            "POST",
            "/api/team/invitations",
            json={
                "email": "longer-invite@example.test",
                "role": "Staff",
                "expires_in_days": 12,
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        invitation = created.json()
        self.assertEqual(invitation["expires_in_days"], 12)
        expiry = datetime.fromisoformat(invitation["expires_at"])
        self.assertAlmostEqual(
            (expiry - started_at).total_seconds(),
            12 * 24 * 60 * 60,
            delta=3,
        )
        for days in (0, 31):
            invalid = self.api_request(
                "POST",
                "/api/team/invitations",
                json={
                    "email": f"invalid-{days}-days@example.test",
                    "role": "Staff",
                    "expires_in_days": days,
                },
            )
            self.assertEqual(invalid.status_code, 422, invalid.text)

    def test_workspace_switch_keeps_inventory_isolated(self):
        original_product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "FIRST-1",
                "name": "First workspace item",
                "unit_price": 10,
                "stock_quantity": 3,
            },
        )
        original_order = self.api_request(
            "POST",
            "/api/orders",
            json={
                "customer_name": "First workspace customer",
                "items": [{"product_id": original_product.json()["id"], "quantity": 1}],
            },
        )
        original_supplier = self.api_request(
            "POST",
            "/api/suppliers",
            json={"name": "First workspace supplier"},
        )
        original_purchase_order = self.api_request(
            "POST",
            "/api/purchase-orders",
            json={
                "supplier_id": original_supplier.json()["id"],
                "items": [
                    {
                        "product_id": original_product.json()["id"],
                        "quantity": 2,
                        "unit_cost": 4,
                    }
                ],
            },
        )
        original_organization_id = self.api_request(
            "GET",
            "/api/auth/organizations",
        ).json()[0]["id"]
        created_workspace = self.api_request(
            "POST",
            "/api/organizations",
            json={"name": "Second workspace"},
        )
        self.assertEqual(created_workspace.status_code, 201, created_workspace.text)
        second_product = self.api_request(
            "POST",
            "/api/products",
            json={
                "sku": "SECOND-1",
                "name": "Second workspace item",
                "unit_price": 20,
                "stock_quantity": 4,
            },
        )
        second_order = self.api_request(
            "POST",
            "/api/orders",
            json={
                "customer_name": "Second workspace customer",
                "items": [{"product_id": second_product.json()["id"], "quantity": 1}],
            },
        )
        second_supplier = self.api_request(
            "POST",
            "/api/suppliers",
            json={"name": "Second workspace supplier"},
        )
        second_purchase_order = self.api_request(
            "POST",
            "/api/purchase-orders",
            json={
                "supplier_id": second_supplier.json()["id"],
                "items": [
                    {
                        "product_id": second_product.json()["id"],
                        "quantity": 3,
                        "unit_cost": 8,
                    }
                ],
            },
        )
        for response in (
            original_order,
            original_supplier,
            original_purchase_order,
            second_order,
            second_supplier,
            second_purchase_order,
        ):
            self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(second_product.status_code, 201, second_product.text)
        cross_workspace_pdf = self.api_request(
            "GET",
            f"/api/purchase-orders/{original_purchase_order.json()['id']}/pdf",
        )
        self.assertEqual(cross_workspace_pdf.status_code, 404)
        self.assertEqual(
            [product["sku"] for product in self.api_request("GET", "/api/products").json()],
            ["SECOND-1"],
        )
        switched = self.api_request(
            "POST",
            "/api/auth/switch-organization",
            json={"organization_id": original_organization_id},
        )
        self.assertEqual(switched.status_code, 200, switched.text)
        self.assertEqual(
            [product["sku"] for product in self.api_request("GET", "/api/products").json()],
            ["FIRST-1"],
        )
        self.assertEqual(
            [order["customer_name"] for order in self.api_request("GET", "/api/orders").json()],
            ["First workspace customer"],
        )
        self.assertEqual(
            [supplier["name"] for supplier in self.api_request("GET", "/api/suppliers").json()],
            ["First workspace supplier"],
        )
        self.assertEqual(
            [
                order["supplier_name"]
                for order in self.api_request("GET", "/api/purchase-orders").json()
            ],
            ["First workspace supplier"],
        )
        self.assertEqual(
            self.api_request("GET", "/api/summary").json()["order_count"],
            1,
        )
        self.assertEqual(original_product.status_code, 201)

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
                "STOCKROOM_BOOTSTRAP_TOKEN": self.setup_token,
            }
            with patch.dict(os.environ, settings):
                os.environ.pop("THESAGRA_URL", None)
                with TestClient(create_app()) as remote_client:
                    bootstrap = remote_client.post(
                        "/api/auth/bootstrap",
                        json={
                            "setup_token": self.setup_token,
                            "organization_name": "Remote workspace",
                            "name": "Remote Owner",
                            "email": "remote-owner@example.test",
                            "password": "remote-owner-password-123",
                        },
                    )
                    self.assertEqual(bootstrap.status_code, 201, bootstrap.text)
                    created = self.api_request(
                        "POST",
                        "/api/products",
                        client=remote_client,
                        json={
                            "sku": "REMOTE-1",
                            "name": "Remote mug",
                            "unit_price": 14.5,
                            "stock_quantity": 5,
                        },
                    )
                    self.assertEqual(created.status_code, 201)
                    self.assertEqual(
                        self.api_request("GET", "/api/products", client=remote_client).json()[0]["sku"],
                        "REMOTE-1",
                    )

                with TestClient(create_app()) as reopened_client:
                    login = self.api_request(
                        "POST",
                        "/api/auth/login",
                        client=reopened_client,
                        json={
                            "email": "remote-owner@example.test",
                            "password": "remote-owner-password-123",
                        },
                    )
                    self.assertEqual(login.status_code, 200, login.text)
                    products = self.api_request(
                        "GET",
                        "/api/products",
                        client=reopened_client,
                    ).json()
                    self.assertEqual(products[0]["sku"], "REMOTE-1")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)
