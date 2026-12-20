#!/usr/bin/env python3
"""Add clearly labeled sample cafe inventory through the Stockroom API."""

import argparse
import getpass
import http.cookiejar
import json
import sys
import urllib.error
import urllib.parse
import urllib.request


DEFAULT_URL = "https://stockroom-production-ac27cb95.up.railway.app"

CATEGORIES = (
    ("Demo - Coffee & Tea", "Staged cafe inventory for demonstration."),
    ("Demo - Chilled Goods", "Staged cafe inventory for demonstration."),
    ("Demo - Drinkware", "Staged cafe inventory for demonstration."),
    ("Demo - Cafe Supplies", "Staged cafe inventory for demonstration."),
)

SUPPLIERS = (
    "Demo - Nilgiri Coffee Co.",
    "Demo - Daily Dairy Supply",
    "Demo - Hearth Ceramics",
    "Demo - Paper & Pantry",
)

PRODUCTS = (
    {
        "sku": "DEMO-CAFE-001",
        "name": "Roasted Arabica Beans, 1 kg",
        "description": "Demo stock. Medium roast whole beans.",
        "brand": "Demo House Blend",
        "category": "Demo - Coffee & Tea",
        "unit_cost": 850,
        "unit_price": 1299,
        "stock_quantity": 14,
        "reorder_level": 8,
        "supplier": "Demo - Nilgiri Coffee Co.",
    },
    {
        "sku": "DEMO-CAFE-002",
        "name": "Loose Leaf Breakfast Tea, 250 g",
        "description": "Demo stock. Black breakfast tea.",
        "brand": "Demo House Blend",
        "category": "Demo - Coffee & Tea",
        "unit_cost": 210,
        "unit_price": 349,
        "stock_quantity": 19,
        "reorder_level": 8,
        "supplier": "Demo - Nilgiri Coffee Co.",
    },
    {
        "sku": "DEMO-CAFE-003",
        "name": "Whole Milk, 1 L",
        "description": "Demo stock. Chilled whole milk.",
        "brand": "Demo Dairy",
        "category": "Demo - Chilled Goods",
        "unit_cost": 68,
        "unit_price": 90,
        "stock_quantity": 26,
        "reorder_level": 12,
        "supplier": "Demo - Daily Dairy Supply",
    },
    {
        "sku": "DEMO-CAFE-004",
        "name": "Oat Drink, 1 L",
        "description": "Demo stock. Barista-style oat drink.",
        "brand": "Demo Pantry",
        "category": "Demo - Chilled Goods",
        "unit_cost": 110,
        "unit_price": 155,
        "stock_quantity": 9,
        "reorder_level": 10,
        "supplier": "Demo - Daily Dairy Supply",
    },
    {
        "sku": "DEMO-CAFE-005",
        "name": "Ceramic Pour-over",
        "description": "Demo stock. Reusable ceramic dripper.",
        "brand": "Demo Hearth",
        "category": "Demo - Drinkware",
        "unit_cost": 520,
        "unit_price": 899,
        "stock_quantity": 4,
        "reorder_level": 6,
        "supplier": "Demo - Hearth Ceramics",
    },
    {
        "sku": "DEMO-CAFE-006",
        "name": "Espresso Cup Set, 6 pc",
        "description": "Demo stock. Ceramic espresso cups.",
        "brand": "Demo Hearth",
        "category": "Demo - Drinkware",
        "unit_cost": 420,
        "unit_price": 749,
        "stock_quantity": 7,
        "reorder_level": 5,
        "supplier": "Demo - Hearth Ceramics",
    },
    {
        "sku": "DEMO-CAFE-007",
        "name": "Paper Coffee Filters, 100 pc",
        "description": "Demo stock. Unbleached cone filters.",
        "brand": "Demo Pantry",
        "category": "Demo - Cafe Supplies",
        "unit_cost": 145,
        "unit_price": 229,
        "stock_quantity": 18,
        "reorder_level": 8,
        "supplier": "Demo - Paper & Pantry",
    },
    {
        "sku": "DEMO-CAFE-008",
        "name": "Takeaway Cups, 12 oz, 50 pc",
        "description": "Demo stock. Double-wall paper cups.",
        "brand": "Demo Pantry",
        "category": "Demo - Cafe Supplies",
        "unit_cost": 190,
        "unit_price": 299,
        "stock_quantity": 6,
        "reorder_level": 10,
        "supplier": "Demo - Paper & Pantry",
    },
)


class StockroomAPI:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def request(self, path, method="GET", payload=None, csrf=False):
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        if csrf:
            token = next(
                (
                    cookie.value
                    for cookie in self.cookies
                    if cookie.name == "stockroom_csrf"
                ),
                None,
            )
            if not token:
                raise RuntimeError("The server did not issue a CSRF token.")
            headers["X-CSRF-Token"] = token

        request = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                body = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(detail)
                detail = parsed.get("detail", detail)
            except (json.JSONDecodeError, AttributeError):
                pass
            raise RuntimeError(
                f"Stockroom API returned HTTP {error.code}: {detail}"
            ) from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Could not reach Stockroom: {error.reason}") from error
        return json.loads(body) if body else None


def choose_organization(api, requested_id):
    organizations = api.request("/api/auth/organizations")
    if not organizations:
        raise RuntimeError("Your account has no active workspaces.")

    for index, organization in enumerate(organizations, start=1):
        print(
            f"  {index}. {organization['name']} "
            f"(ID {organization['id']}, {organization['role']})"
        )

    if requested_id is not None:
        selected = next(
            (item for item in organizations if item["id"] == requested_id),
            None,
        )
        if selected is None:
            raise RuntimeError(
                f"Workspace ID {requested_id} is not available to this account."
            )
    elif len(organizations) == 1:
        selected = organizations[0]
    else:
        while True:
            answer = input("Choose the workspace number to seed: ").strip()
            try:
                selected = organizations[int(answer) - 1]
                break
            except (ValueError, IndexError):
                print("Enter one of the workspace numbers shown above.")

    current = api.request("/api/auth/me")
    current_organization = current.get("organization")
    current_organization_id = (
        current_organization.get("id")
        if isinstance(current_organization, dict)
        else current.get("organization_id")
    )
    if current_organization_id is None:
        raise RuntimeError(
            "Stockroom did not return the current workspace ID after login."
        )
    if current_organization_id != selected["id"]:
        api.request(
            "/api/auth/switch-organization",
            method="POST",
            payload={"organization_id": selected["id"]},
            csrf=True,
        )
    return selected


def main():
    parser = argparse.ArgumentParser(
        description="Add staged cafe products to a Stockroom workspace."
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_URL,
        help=f"Stockroom base URL (default: {DEFAULT_URL})",
    )
    parser.add_argument(
        "--organization-id",
        type=int,
        help="Select a workspace ID instead of prompting when several are available.",
    )
    args = parser.parse_args()

    base_url = args.url.rstrip("/")
    if base_url.endswith("/landingpage"):
        base_url = base_url[: -len("/landingpage")]
    parsed_url = urllib.parse.urlsplit(base_url)
    if parsed_url.scheme not in ("https", "http") or not parsed_url.netloc:
        parser.error("--url must be an absolute http:// or https:// URL")
    if parsed_url.scheme != "https" and parsed_url.hostname not in (
        "localhost",
        "127.0.0.1",
        "::1",
    ):
        parser.error("Use HTTPS when connecting to a non-local Stockroom server")

    api = StockroomAPI(base_url)
    print(f"Sign in to Stockroom at {base_url}")
    email = input("Account email: ").strip()
    password = getpass.getpass("Account password (not saved): ")
    api.request(
        "/api/auth/login",
        method="POST",
        payload={"email": email, "password": password},
    )

    print("\nWorkspaces available to this account:")
    organization = choose_organization(api, args.organization_id)

    existing_categories = {
        item["name"]: item for item in api.request("/api/categories")
    }
    existing_suppliers = {
        item["name"]: item for item in api.request("/api/suppliers")
    }
    existing_products = {
        item["sku"]: item for item in api.request("/api/products")
    }
    new_categories = [
        name for name, _ in CATEGORIES if name not in existing_categories
    ]
    new_suppliers = [name for name in SUPPLIERS if name not in existing_suppliers]
    new_products = [
        product for product in PRODUCTS if product["sku"] not in existing_products
    ]
    skipped_products = len(PRODUCTS) - len(new_products)
    supplier_links_to_add = 0
    for product in PRODUCTS:
        existing = existing_products.get(product["sku"])
        if not existing or existing["name"] != product["name"]:
            continue
        product_suppliers = api.request(
            f"/api/products/{existing['id']}/suppliers"
        )
        if not any(
            item["supplier_name"] == product["supplier"]
            for item in product_suppliers
        ):
            supplier_links_to_add += 1

    print(f"\nPreview for workspace: {organization['name']}")
    print(f"  Categories to add: {len(new_categories)}")
    print(f"  Suppliers to add:  {len(new_suppliers)}")
    print(f"  Products to add:   {len(new_products)}")
    print(f"  Existing demo SKUs (stock left unchanged): {skipped_products}")
    print(f"  Missing demo supplier links to add: {supplier_links_to_add}")
    print("  All sample names and SKUs are prefixed with 'Demo' or 'DEMO-'.")
    print("  No existing records will be deleted.")
    if not (
        new_categories or new_suppliers or new_products or supplier_links_to_add
    ):
        print("This demo data is already present; nothing needs to be added.")
        return

    confirmation = input(
        f"\nType ADD DEMO DATA to add these records to "
        f"'{organization['name']}': "
    )
    if confirmation != "ADD DEMO DATA":
        print("Cancelled. No records were added.")
        return

    category_ids = {
        name: item["id"] for name, item in existing_categories.items()
    }
    for name, description in CATEGORIES:
        if name not in category_ids:
            item = api.request(
                "/api/categories",
                method="POST",
                payload={"name": name, "description": description},
                csrf=True,
            )
            category_ids[name] = item["id"]

    supplier_ids = {
        name: item["id"] for name, item in existing_suppliers.items()
    }
    for name in SUPPLIERS:
        if name not in supplier_ids:
            item = api.request(
                "/api/suppliers",
                method="POST",
                payload={"name": name},
                csrf=True,
            )
            supplier_ids[name] = item["id"]

    added = 0
    links_added = 0
    for product in PRODUCTS:
        existing = existing_products.get(product["sku"])
        if existing and existing["name"] != product["name"]:
            continue
        if existing:
            created = existing
            current_suppliers = api.request(
                f"/api/products/{created['id']}/suppliers"
            )
            has_supplier = any(
                item["supplier_name"] == product["supplier"]
                for item in current_suppliers
            )
        else:
            payload = {
                key: value
                for key, value in product.items()
                if key not in ("category", "supplier")
            }
            payload["category_id"] = category_ids[product["category"]]
            created = api.request(
                "/api/products",
                method="POST",
                payload=payload,
                csrf=True,
            )
            has_supplier = False
            added += 1

        if not has_supplier:
            api.request(
                f"/api/products/{created['id']}/suppliers",
                method="PUT",
                payload={
                    "supplier_id": supplier_ids[product["supplier"]],
                    "supplier_sku": product["sku"],
                    "unit_cost": product["unit_cost"],
                    "lead_time_days": 5,
                    "is_preferred": not existing,
                },
                csrf=True,
            )
            links_added += 1

        if not existing:
            print(
                f"  Added {created['sku']}: {created['name']} "
                f"({created['stock_quantity']} on hand)"
            )

    print(
        f"\nDone. Added {len(new_categories)} categories, "
        f"{len(new_suppliers)} suppliers, and {added} products "
        f"to {organization['name']}; added {links_added} supplier links."
    )
    print("Opening stock is recorded through Stockroom's inventory ledger.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, json.JSONDecodeError) as error:
        print(f"Seed failed: {error}", file=sys.stderr)
        sys.exit(1)
