import json
import os
import secrets
import threading
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from thesagra import THESAGRAConnection
from thesagra.drivers.python.errors import QueryError as RemoteQueryError
from thesagra.query.engine import QueryError, RelationalEngine
from thesagra.query.parser import parse
from thesagra.server.protocol import bind_parameters
from thesagra.storage.database import DatabaseFile


class InventoryError(Exception):
    pass


class DuplicateSKU(InventoryError):
    pass


class ProductNotFound(InventoryError):
    pass


class CategoryNotFound(InventoryError):
    pass


class InsufficientStock(InventoryError):
    pass


class SupplierNotFound(InventoryError):
    pass


class PurchaseOrderNotFound(InventoryError):
    pass


class InvalidReceipt(InventoryError):
    pass


class StockCountNotFound(InventoryError):
    pass


class InvalidStockCount(InventoryError):
    pass


class AccountConflict(InventoryError):
    pass


class InvalidInvitation(InventoryError):
    pass


_UNSET = object()


class InventoryStore:
    @staticmethod
    def _scaled_amount(value):
        decimal_value = Decimal(str(value or 0))
        if not decimal_value.is_finite() or abs(decimal_value) >= Decimal(
            "100000000000000"
        ):
            raise InventoryError(
                "Scaled values must be finite and below 100 trillion"
            )
        amount = decimal_value * 10000
        return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    def __init__(
        self,
        database_path=None,
        connection_url=None,
        connection_host=None,
        connection_port=5439,
        username=None,
        password=None,
        database=None,
        tls=False,
        tls_ca=None,
    ):
        remote_connection = (
            connection_url is not None or connection_host is not None
        )
        if database_path is not None and remote_connection:
            raise ValueError(
                "Choose either a local database path or a remote connection"
            )
        if connection_url is not None and connection_host is not None:
            raise ValueError(
                "Choose either a connection URL or host credentials"
            )
        self.connection = None
        self.engine = None
        self.database_path = None
        self._remote_transaction_active = False
        if connection_url is not None:
            self.connection = THESAGRAConnection(
                uri=connection_url,
                tls=tls,
                tls_ca=tls_ca,
            ).connect()
        elif connection_host is not None:
            if not username or not password or not database:
                raise ValueError(
                    "Remote host connections require username, password, "
                    "and database"
                )
            self.connection = THESAGRAConnection(
                host=connection_host,
                port=connection_port,
                username=username,
                password=password,
                database=database,
                tls=tls,
                tls_ca=tls_ca,
            ).connect()
        else:
            self.database_path = os.fspath(database_path or "stockroom.db")
            os.makedirs(
                os.path.dirname(os.path.abspath(self.database_path)),
                exist_ok=True,
            )
            if os.path.isfile(self.database_path):
                local_database = DatabaseFile.open(self.database_path)
            else:
                local_database = DatabaseFile.create(self.database_path)
            self.engine = RelationalEngine(local_database)
        self.lock = threading.RLock()
        try:
            self._initialize_schema()
        except Exception:
            self.close()
            raise

    def _execute(self, sql, parameters=None):
        if self.connection is not None:
            result = self.connection.execute(sql, parameters)
            keyword = sql.strip().split(None, 1)[0].rstrip(";").upper()
            if keyword in ("BEGIN", "START"):
                self._remote_transaction_active = True
            elif keyword in ("COMMIT", "ROLLBACK"):
                self._remote_transaction_active = False
            return result
        if parameters:
            sql = bind_parameters(sql, parameters)
        return self.engine.execute(parse(sql))

    def _in_transaction(self):
        if self.engine is not None:
            return self.engine.active_transaction is not None
        return self._remote_transaction_active

    @staticmethod
    def _error_message(exc):
        message = str(exc)
        prefix = "QUERY_ERROR: "
        return message[len(prefix):] if message.startswith(prefix) else message

    def _has_table(self, table_name):
        if self.engine is not None:
            return table_name.lower() in self.engine.catalog.tables
        try:
            self._execute(f"SELECT * FROM {table_name} LIMIT 0;")
            return True
        except RemoteQueryError as exc:
            message = self._error_message(exc)
            if (
                "unknown table" in message.lower()
                or "does not exist" in message.lower()
                or "not found" in message.lower()
            ):
                return False
            raise

    def _has_column(self, table_name, column_name):
        if self.engine is not None:
            table = self.engine.catalog.tables.get(table_name.lower())
            return table is not None and table.column(column_name) is not None
        try:
            result = self._execute(f"SELECT * FROM {table_name} LIMIT 0;")
            return any(
                name.lower() == column_name.lower()
                for name in result.columns
            )
        except RemoteQueryError as exc:
            message = self._error_message(exc)
            if (
                "unknown table" in message.lower()
                or "does not exist" in message.lower()
                or "not found" in message.lower()
            ):
                return False
            raise

    def _ensure_column(self, table_name, column_name, definition):
        if self._has_column(table_name, column_name):
            return
        try:
            self._execute(
                f"ALTER TABLE {table_name} ADD COLUMN "
                f"{column_name} {definition};"
            )
        except RemoteQueryError as exc:
            if self._error_message(exc) != (
                f"Column '{column_name}' already exists"
            ):
                raise

    def _drop_column_if_present(self, table_name, column_name):
        if not self._has_column(table_name, column_name):
            return
        try:
            self._execute(
                f"ALTER TABLE {table_name} DROP COLUMN {column_name};"
            )
        except RemoteQueryError as exc:
            if self._error_message(exc) != (
                f"Unknown column '{column_name}' in table '{table_name}'"
            ):
                raise

    def _create_table(self, table_name, statement):
        if self._has_table(table_name):
            return
        try:
            self._execute(statement)
        except RemoteQueryError as exc:
            if self._error_message(exc) != (
                f"Table '{table_name}' already exists"
            ):
                raise

    def _ensure_unique_index(self, index_name, table_name, columns):
        if self.engine is not None:
            table = self.engine.catalog.tables.get(table_name.lower())
            if table and any(
                index.name.lower() == index_name.lower()
                for index in table.indexes
            ):
                return
        try:
            self._execute(
                f"CREATE UNIQUE INDEX {index_name} ON "
                f"{table_name} ({', '.join(columns)});"
            )
        except RemoteQueryError as exc:
            if "already exists" not in self._error_message(exc).lower():
                raise

    def _ensure_index(self, index_name, table_name, columns):
        if self.engine is not None:
            table = self.engine.catalog.tables.get(table_name.lower())
            if table and any(
                index.name.lower() == index_name.lower()
                for index in table.indexes
            ):
                return
        try:
            self._execute(
                f"CREATE INDEX {index_name} ON "
                f"{table_name} ({', '.join(columns)});"
            )
        except RemoteQueryError as exc:
            if "already exists" not in self._error_message(exc).lower():
                raise

    def _initialize_schema(self):
        schemas = (
            (
                "categories",
                "CREATE TABLE categories ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "name TEXT NOT NULL UNIQUE, "
                "description TEXT, "
                "parent_id INTEGER, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (parent_id) REFERENCES categories(id));",
            ),
            (
                "suppliers",
                "CREATE TABLE suppliers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "name TEXT NOT NULL, "
                "contact_name TEXT, "
                "email TEXT, "
                "phone TEXT, "
                "address TEXT, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);",
            ),
            (
                "customers",
                "CREATE TABLE customers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "name TEXT NOT NULL, "
                "email TEXT UNIQUE, "
                "phone TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);",
            ),
            (
                "locations",
                "CREATE TABLE locations ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "code TEXT NOT NULL UNIQUE, "
                "name TEXT NOT NULL, "
                "address TEXT, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);",
            ),
            (
                "products",
                "CREATE TABLE products ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "sku TEXT NOT NULL UNIQUE, "
                "barcode TEXT UNIQUE, "
                "name TEXT NOT NULL, "
                "description TEXT, "
                "category_id INTEGER, "
                "unit_price REAL NOT NULL, "
                "unit_cost REAL NOT NULL DEFAULT 0, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (category_id) REFERENCES categories(id));",
            ),
            (
                "product_suppliers",
                "CREATE TABLE product_suppliers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "product_id INTEGER NOT NULL, "
                "supplier_id INTEGER NOT NULL, "
                "supplier_sku TEXT, "
                "unit_cost REAL NOT NULL, "
                "lead_time_days INTEGER NOT NULL DEFAULT 0, "
                "is_preferred BOOLEAN NOT NULL DEFAULT FALSE, "
                "FOREIGN KEY (product_id) REFERENCES products(id), "
                "FOREIGN KEY (supplier_id) REFERENCES suppliers(id));",
            ),
            (
                "inventory_balances",
                "CREATE TABLE inventory_balances ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "product_id INTEGER NOT NULL, "
                "location_id INTEGER NOT NULL, "
                "on_hand_quantity INTEGER NOT NULL DEFAULT 0, "
                "reserved_quantity INTEGER NOT NULL DEFAULT 0, "
                "reorder_level INTEGER NOT NULL DEFAULT 5, "
                "FOREIGN KEY (product_id) REFERENCES products(id), "
                "FOREIGN KEY (location_id) REFERENCES locations(id));",
            ),
            (
                "inventory_movements",
                "CREATE TABLE inventory_movements ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "product_id INTEGER NOT NULL, "
                "location_id INTEGER NOT NULL, "
                "movement_type TEXT NOT NULL, "
                "quantity_change INTEGER NOT NULL, "
                "reason TEXT NOT NULL, "
                "reference_type TEXT, "
                "reference_id INTEGER, "
                "legacy_movement_id INTEGER UNIQUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (product_id) REFERENCES products(id), "
                "FOREIGN KEY (location_id) REFERENCES locations(id));",
            ),
            (
                "orders",
                "CREATE TABLE orders ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "customer_id INTEGER, "
                "location_id INTEGER NOT NULL, "
                "customer_name TEXT NOT NULL, "
                "total REAL NOT NULL, "
                "status TEXT NOT NULL, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (customer_id) REFERENCES customers(id), "
                "FOREIGN KEY (location_id) REFERENCES locations(id));",
            ),
            (
                "order_items",
                "CREATE TABLE order_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "order_id INTEGER NOT NULL, "
                "product_id INTEGER NOT NULL, "
                "quantity INTEGER NOT NULL, "
                "unit_price REAL NOT NULL, "
                "FOREIGN KEY (order_id) REFERENCES orders(id), "
                "FOREIGN KEY (product_id) REFERENCES products(id));",
            ),
            (
                "purchase_orders",
                "CREATE TABLE purchase_orders ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "po_number TEXT UNIQUE, "
                "supplier_id INTEGER NOT NULL, "
                "location_id INTEGER NOT NULL, "
                "status TEXT NOT NULL, "
                "expected_at TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "received_at TEXT, "
                "FOREIGN KEY (supplier_id) REFERENCES suppliers(id), "
                "FOREIGN KEY (location_id) REFERENCES locations(id));",
            ),
            (
                "purchase_order_items",
                "CREATE TABLE purchase_order_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "purchase_order_id INTEGER NOT NULL, "
                "product_id INTEGER NOT NULL, "
                "quantity_ordered INTEGER NOT NULL, "
                "quantity_received INTEGER NOT NULL DEFAULT 0, "
                "unit_cost REAL NOT NULL, "
                "FOREIGN KEY (purchase_order_id) "
                "REFERENCES purchase_orders(id), "
                "FOREIGN KEY (product_id) REFERENCES products(id));",
            ),
        )
        with self.lock:
            for table_name, statement in schemas:
                self._create_table(table_name, statement)

            self._ensure_unique_index(
                "uq_product_suppliers_product_supplier",
                "product_suppliers",
                ("product_id", "supplier_id"),
            )
            self._ensure_unique_index(
                "uq_inventory_balances_product_location",
                "inventory_balances",
                ("product_id", "location_id"),
            )
            self._ensure_column("products", "barcode", "TEXT")
            self._ensure_unique_index(
                "uq_products_barcode",
                "products",
                ("barcode",),
            )
            self._ensure_column("products", "description", "TEXT")
            self._ensure_column("products", "category_id", "INTEGER")
            self._ensure_column(
                "products",
                "unit_cost",
                "REAL NOT NULL DEFAULT 0",
            )
            self._ensure_column(
                "products",
                "is_active",
                "BOOLEAN NOT NULL DEFAULT TRUE",
            )
            self._ensure_column(
                "products",
                "created_at",
                "TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP",
            )
            self._ensure_column(
                "orders",
                "customer_id",
                "INTEGER",
            )

            locations = self._execute(
                "SELECT id FROM locations WHERE code=?;",
                ["MAIN"],
            ).rows
            if locations:
                self.default_location_id = locations[0][0]
            else:
                self._execute(
                    "INSERT INTO locations (code, name) VALUES (?, ?);",
                    ["MAIN", "Main warehouse"],
                )
                self.default_location_id = self._execute(
                    "SELECT id FROM locations WHERE code=?;",
                    ["MAIN"],
                ).rows[0][0]

            self._ensure_column(
                "orders",
                "location_id",
                f"INTEGER NOT NULL DEFAULT {self.default_location_id}",
            )

            legacy_stock = self._has_column("products", "stock_quantity")
            legacy_reorder = self._has_column("products", "reorder_level")
            product_sql = "SELECT id"
            if legacy_stock:
                product_sql += ", stock_quantity"
            if legacy_reorder:
                product_sql += ", reorder_level"
            existing_products = self._execute(
                product_sql + " FROM products;"
            ).rows
            for row in existing_products:
                product_id = row[0]
                index = 1
                quantity = row[index] if legacy_stock else 0
                index += 1 if legacy_stock else 0
                reorder_level = row[index] if legacy_reorder else 5
                balance = self._execute(
                    "SELECT id FROM inventory_balances "
                    "WHERE product_id=? AND location_id=?;",
                    [product_id, self.default_location_id],
                ).rows
                if not balance:
                    self._execute(
                        "INSERT INTO inventory_balances "
                        "(product_id, location_id, on_hand_quantity, "
                        "reserved_quantity, reorder_level) "
                        "VALUES (?, ?, ?, 0, ?);",
                        [
                            product_id,
                            self.default_location_id,
                            quantity,
                            reorder_level,
                        ],
                    )

            self._migrate_legacy_movements()
            if legacy_stock:
                self._migrate_opening_balances(existing_products)
            self._drop_column_if_present("products", "stock_quantity")
            self._drop_column_if_present("products", "reorder_level")
            self._initialize_saas_schema()

    def _initialize_saas_schema(self):
        schemas = (
            (
                "organizations",
                "CREATE TABLE organizations ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "name TEXT NOT NULL, "
                "slug TEXT NOT NULL UNIQUE, "
                "email TEXT, "
                "phone TEXT, "
                "country_code TEXT, "
                "currency TEXT NOT NULL DEFAULT 'INR', "
                "timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata', "
                "status TEXT NOT NULL DEFAULT 'trial', "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);",
            ),
            (
                "users",
                "CREATE TABLE users ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "name TEXT NOT NULL, "
                "email TEXT NOT NULL UNIQUE, "
                "password_hash TEXT NOT NULL, "
                "email_verified_at TEXT, "
                "status TEXT NOT NULL DEFAULT 'active', "
                "last_login_at TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);",
            ),
            (
                "user_sessions",
                "CREATE TABLE user_sessions ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "user_id INTEGER NOT NULL, "
                "organization_id INTEGER NOT NULL, "
                "token_hash TEXT NOT NULL, "
                "csrf_hash TEXT NOT NULL, "
                "expires_at TEXT NOT NULL, "
                "revoked_at TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (user_id) REFERENCES users(id), "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id));",
            ),
            (
                "roles",
                "CREATE TABLE roles ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "name TEXT NOT NULL, "
                "description TEXT, "
                "is_system_role BOOLEAN NOT NULL DEFAULT FALSE, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id));",
            ),
            (
                "permissions",
                "CREATE TABLE permissions ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "permission_key TEXT NOT NULL UNIQUE, "
                "module TEXT NOT NULL, "
                "description TEXT);",
            ),
            (
                "organization_members",
                "CREATE TABLE organization_members ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "user_id INTEGER NOT NULL, "
                "role_id INTEGER NOT NULL, "
                "status TEXT NOT NULL DEFAULT 'active', "
                "joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (user_id) REFERENCES users(id), "
                "FOREIGN KEY (role_id) REFERENCES roles(id));",
            ),
            (
                "role_permissions",
                "CREATE TABLE role_permissions ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "role_id INTEGER NOT NULL, "
                "permission_id INTEGER NOT NULL, "
                "FOREIGN KEY (role_id) REFERENCES roles(id), "
                "FOREIGN KEY (permission_id) REFERENCES permissions(id));",
            ),
            (
                "organization_invitations",
                "CREATE TABLE organization_invitations ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "email TEXT NOT NULL, "
                "role_id INTEGER NOT NULL, "
                "token_hash TEXT NOT NULL, "
                "expires_at TEXT NOT NULL, "
                "accepted_at TEXT, "
                "created_by INTEGER NOT NULL, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (role_id) REFERENCES roles(id), "
                "FOREIGN KEY (created_by) REFERENCES users(id));",
            ),
            (
                "units_of_measure",
                "CREATE TABLE units_of_measure ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "name TEXT NOT NULL, "
                "abbreviation TEXT NOT NULL, "
                "measurement_type TEXT NOT NULL, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id));",
            ),
            (
                "unit_conversions",
                "CREATE TABLE unit_conversions ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "from_unit_id INTEGER NOT NULL, "
                "to_unit_id INTEGER NOT NULL, "
                "factor_scaled INTEGER NOT NULL, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (from_unit_id) REFERENCES units_of_measure(id), "
                "FOREIGN KEY (to_unit_id) REFERENCES units_of_measure(id));",
            ),
            (
                "product_variants",
                "CREATE TABLE product_variants ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_id INTEGER NOT NULL, "
                "sku TEXT NOT NULL, "
                "variant_name TEXT NOT NULL DEFAULT 'Default', "
                "attributes_json TEXT NOT NULL DEFAULT '{}', "
                "cost_price_scaled INTEGER NOT NULL DEFAULT 0, "
                "selling_price_scaled INTEGER NOT NULL DEFAULT 0, "
                "weight_scaled INTEGER, "
                "dimensions_json TEXT, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_id) REFERENCES products(id));",
            ),
            (
                "product_barcodes",
                "CREATE TABLE product_barcodes ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "barcode TEXT NOT NULL, "
                "barcode_type TEXT NOT NULL DEFAULT 'unknown', "
                "is_primary BOOLEAN NOT NULL DEFAULT FALSE, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id));",
            ),
            (
                "warehouses",
                "CREATE TABLE warehouses ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "name TEXT NOT NULL, "
                "code TEXT NOT NULL, "
                "address TEXT, "
                "manager_user_id INTEGER, "
                "status TEXT NOT NULL DEFAULT 'active', "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (manager_user_id) REFERENCES users(id));",
            ),
            (
                "warehouse_locations",
                "CREATE TABLE warehouse_locations ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "warehouse_id INTEGER NOT NULL, "
                "parent_location_id INTEGER, "
                "code TEXT NOT NULL, "
                "name TEXT NOT NULL, "
                "location_type TEXT NOT NULL DEFAULT 'storage', "
                "is_pickable BOOLEAN NOT NULL DEFAULT TRUE, "
                "is_receivable BOOLEAN NOT NULL DEFAULT TRUE, "
                "is_active BOOLEAN NOT NULL DEFAULT TRUE, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (warehouse_id) REFERENCES warehouses(id), "
                "FOREIGN KEY (parent_location_id) "
                "REFERENCES warehouse_locations(id));",
            ),
            (
                "inventory_lots",
                "CREATE TABLE inventory_lots ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "supplier_id INTEGER, "
                "lot_number TEXT NOT NULL, "
                "manufacture_date TEXT, "
                "expiry_date TEXT, "
                "received_at TEXT, "
                "status TEXT NOT NULL DEFAULT 'active', "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (supplier_id) REFERENCES suppliers(id));",
            ),
            (
                "inventory_serial_numbers",
                "CREATE TABLE inventory_serial_numbers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "lot_id INTEGER, "
                "serial_number TEXT NOT NULL, "
                "warehouse_location_id INTEGER, "
                "status TEXT NOT NULL DEFAULT 'available', "
                "received_at TEXT, "
                "sold_at TEXT, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (lot_id) REFERENCES inventory_lots(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id));",
            ),
            (
                "inventory_stock_buckets",
                "CREATE TABLE inventory_stock_buckets ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "warehouse_location_id INTEGER NOT NULL, "
                "lot_id INTEGER, "
                "serial_number_id INTEGER, "
                "tracking_key TEXT NOT NULL DEFAULT 'UNTRACKED', "
                "quantity_on_hand_scaled INTEGER NOT NULL DEFAULT 0, "
                "quantity_reserved_scaled INTEGER NOT NULL DEFAULT 0, "
                "quantity_damaged_scaled INTEGER NOT NULL DEFAULT 0, "
                "quantity_on_order_scaled INTEGER NOT NULL DEFAULT 0, "
                "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (lot_id) REFERENCES inventory_lots(id), "
                "FOREIGN KEY (serial_number_id) "
                "REFERENCES inventory_serial_numbers(id));",
            ),
            (
                "inventory_reservations",
                "CREATE TABLE inventory_reservations ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "sales_order_id INTEGER, "
                "product_variant_id INTEGER NOT NULL, "
                "warehouse_location_id INTEGER NOT NULL, "
                "inventory_bucket_id INTEGER NOT NULL, "
                "lot_id INTEGER, "
                "quantity_scaled INTEGER NOT NULL, "
                "status TEXT NOT NULL DEFAULT 'active', "
                "expires_at TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (inventory_bucket_id) "
                "REFERENCES inventory_stock_buckets(id), "
                "FOREIGN KEY (lot_id) REFERENCES inventory_lots(id));",
            ),
            (
                "purchase_receipts",
                "CREATE TABLE purchase_receipts ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "purchase_order_id INTEGER NOT NULL, "
                "receipt_number TEXT NOT NULL, "
                "received_by INTEGER, "
                "received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "status TEXT NOT NULL DEFAULT 'posted', "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (purchase_order_id) "
                "REFERENCES purchase_orders(id), "
                "FOREIGN KEY (received_by) REFERENCES users(id));",
            ),
            (
                "purchase_receipt_items",
                "CREATE TABLE purchase_receipt_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "receipt_id INTEGER NOT NULL, "
                "purchase_order_item_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "received_quantity_scaled INTEGER NOT NULL, "
                "accepted_quantity_scaled INTEGER NOT NULL, "
                "rejected_quantity_scaled INTEGER NOT NULL DEFAULT 0, "
                "warehouse_location_id INTEGER NOT NULL, "
                "lot_id INTEGER, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (receipt_id) REFERENCES purchase_receipts(id), "
                "FOREIGN KEY (purchase_order_item_id) "
                "REFERENCES purchase_order_items(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (lot_id) REFERENCES inventory_lots(id));",
            ),
            (
                "sales_orders",
                "CREATE TABLE sales_orders ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "customer_id INTEGER, "
                "customer_name TEXT NOT NULL DEFAULT '', "
                "warehouse_id INTEGER NOT NULL, "
                "order_number TEXT NOT NULL, "
                "status TEXT NOT NULL DEFAULT 'draft', "
                "subtotal_scaled INTEGER NOT NULL DEFAULT 0, "
                "discount_scaled INTEGER NOT NULL DEFAULT 0, "
                "tax_scaled INTEGER NOT NULL DEFAULT 0, "
                "total_scaled INTEGER NOT NULL DEFAULT 0, "
                "created_by INTEGER, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (customer_id) REFERENCES customers(id), "
                "FOREIGN KEY (warehouse_id) REFERENCES warehouses(id), "
                "FOREIGN KEY (created_by) REFERENCES users(id));",
            ),
            (
                "sales_order_items",
                "CREATE TABLE sales_order_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "sales_order_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "ordered_quantity_scaled INTEGER NOT NULL, "
                "fulfilled_quantity_scaled INTEGER NOT NULL DEFAULT 0, "
                "unit_price_scaled INTEGER NOT NULL, "
                "discount_scaled INTEGER NOT NULL DEFAULT 0, "
                "tax_scaled INTEGER NOT NULL DEFAULT 0, "
                "line_total_scaled INTEGER NOT NULL, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (sales_order_id) REFERENCES sales_orders(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id));",
            ),
            (
                "stock_transfers",
                "CREATE TABLE stock_transfers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "transfer_number TEXT NOT NULL, "
                "source_warehouse_id INTEGER NOT NULL, "
                "destination_warehouse_id INTEGER NOT NULL, "
                "status TEXT NOT NULL DEFAULT 'draft', "
                "created_by INTEGER, "
                "approved_by INTEGER, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "dispatched_at TEXT, "
                "received_at TEXT, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (source_warehouse_id) REFERENCES warehouses(id), "
                "FOREIGN KEY (destination_warehouse_id) "
                "REFERENCES warehouses(id), "
                "FOREIGN KEY (created_by) REFERENCES users(id), "
                "FOREIGN KEY (approved_by) REFERENCES users(id));",
            ),
            (
                "stock_transfer_items",
                "CREATE TABLE stock_transfer_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "transfer_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "source_location_id INTEGER NOT NULL, "
                "destination_location_id INTEGER NOT NULL, "
                "quantity_scaled INTEGER NOT NULL, "
                "received_quantity_scaled INTEGER NOT NULL DEFAULT 0, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (transfer_id) REFERENCES stock_transfers(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (source_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (destination_location_id) "
                "REFERENCES warehouse_locations(id));",
            ),
            (
                "stock_counts",
                "CREATE TABLE stock_counts ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "warehouse_id INTEGER NOT NULL, "
                "session_key TEXT, "
                "status TEXT NOT NULL DEFAULT 'draft', "
                "started_by INTEGER, "
                "approved_by INTEGER, "
                "started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "submitted_at TEXT, "
                "closed_at TEXT, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (warehouse_id) REFERENCES warehouses(id), "
                "FOREIGN KEY (started_by) REFERENCES users(id), "
                "FOREIGN KEY (approved_by) REFERENCES users(id));",
            ),
            (
                "stock_count_items",
                "CREATE TABLE stock_count_items ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "stock_count_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "warehouse_location_id INTEGER NOT NULL, "
                "expected_quantity_scaled INTEGER NOT NULL, "
                "counted_quantity_scaled INTEGER, "
                "variance_scaled INTEGER, "
                "counted_by INTEGER, "
                "counted_at TEXT, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (stock_count_id) REFERENCES stock_counts(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (counted_by) REFERENCES users(id));",
            ),
            (
                "inventory_cost_layers",
                "CREATE TABLE inventory_cost_layers ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "product_variant_id INTEGER NOT NULL, "
                "warehouse_location_id INTEGER NOT NULL, "
                "lot_id INTEGER, "
                "quantity_remaining_scaled INTEGER NOT NULL, "
                "unit_cost_scaled INTEGER NOT NULL, "
                "received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "reference_type TEXT, "
                "reference_id INTEGER, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (product_variant_id) "
                "REFERENCES product_variants(id), "
                "FOREIGN KEY (warehouse_location_id) "
                "REFERENCES warehouse_locations(id), "
                "FOREIGN KEY (lot_id) REFERENCES inventory_lots(id));",
            ),
            (
                "audit_logs",
                "CREATE TABLE audit_logs ("
                "id INTEGER PRIMARY KEY AUTO_INCREMENT, "
                "organization_id INTEGER NOT NULL, "
                "user_id INTEGER, "
                "action TEXT NOT NULL, "
                "entity_type TEXT NOT NULL, "
                "entity_id INTEGER, "
                "before_json TEXT, "
                "after_json TEXT, "
                "request_id TEXT, "
                "source_ip TEXT, "
                "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "FOREIGN KEY (organization_id) REFERENCES organizations(id), "
                "FOREIGN KEY (user_id) REFERENCES users(id));",
            ),
        )
        for table_name, statement in schemas:
            self._create_table(table_name, statement)

        self._ensure_column("organization_invitations", "revoked_at", "TEXT")
        self._ensure_column("audit_logs", "before_json", "TEXT")
        self._ensure_column("audit_logs", "after_json", "TEXT")
        self._ensure_column("audit_logs", "source_ip", "TEXT")
        organizations = self._execute(
            "SELECT id FROM organizations WHERE slug=?;",
            ["default"],
        ).rows
        if organizations:
            self.default_organization_id = organizations[0][0]
        else:
            self._execute(
                "INSERT INTO organizations "
                "(name, slug, currency, timezone, status) "
                "VALUES (?, ?, ?, ?, ?);",
                [
                    "Default workspace",
                    "default",
                    "INR",
                    "Asia/Kolkata",
                    "trial",
                ],
            )
            self.default_organization_id = self._execute(
                "SELECT id FROM organizations WHERE slug=?;",
                ["default"],
            ).rows[0][0]

        organization_columns = (
            "categories",
            "suppliers",
            "customers",
            "locations",
            "products",
            "product_suppliers",
            "inventory_balances",
            "inventory_movements",
            "orders",
            "order_items",
            "purchase_orders",
            "purchase_order_items",
        )
        for table_name in organization_columns:
            self._ensure_column(
                table_name,
                "organization_id",
                f"INTEGER NOT NULL DEFAULT {self.default_organization_id}",
            )

        for table_name, column_name, definition in (
            ("stock_counts", "session_key", "TEXT"),
            ("inventory_balances", "product_variant_id", "INTEGER"),
            ("inventory_balances", "warehouse_location_id", "INTEGER"),
            ("inventory_balances", "on_hand_scaled", "INTEGER"),
            ("inventory_balances", "reserved_scaled", "INTEGER"),
            ("inventory_balances", "damaged_scaled", "INTEGER"),
            ("inventory_balances", "on_order_scaled", "INTEGER"),
            ("inventory_movements", "product_variant_id", "INTEGER"),
            ("inventory_movements", "source_location_id", "INTEGER"),
            ("inventory_movements", "destination_location_id", "INTEGER"),
            ("inventory_movements", "quantity_scaled", "INTEGER"),
            ("inventory_movements", "unit_cost_scaled", "INTEGER"),
            ("inventory_movements", "performed_by", "INTEGER"),
            ("inventory_movements", "idempotency_key", "TEXT"),
            ("products", "base_unit_id", "INTEGER"),
            ("products", "brand", "TEXT"),
            ("products", "product_type", "TEXT NOT NULL DEFAULT 'physical'"),
            ("products", "tracking_type", "TEXT NOT NULL DEFAULT 'none'"),
            ("purchase_orders", "approved_by", "INTEGER"),
            ("purchase_orders", "created_by", "INTEGER"),
            ("purchase_orders", "subtotal_scaled", "INTEGER NOT NULL DEFAULT 0"),
            ("purchase_orders", "tax_scaled", "INTEGER NOT NULL DEFAULT 0"),
            ("purchase_orders", "discount_scaled", "INTEGER NOT NULL DEFAULT 0"),
            ("purchase_orders", "total_scaled", "INTEGER NOT NULL DEFAULT 0"),
            ("sales_orders", "customer_name", "TEXT NOT NULL DEFAULT ''"),
            ("orders", "idempotency_key", "TEXT"),
            ("orders", "idempotency_payload", "TEXT"),
            ("purchase_order_items", "product_variant_id", "INTEGER"),
            ("purchase_order_items", "ordered_quantity_scaled", "INTEGER"),
            ("purchase_order_items", "received_quantity_scaled", "INTEGER"),
            ("purchase_order_items", "unit_cost_scaled", "INTEGER"),
        ):
            self._ensure_column(table_name, column_name, definition)

        indexes = (
            (
                "uq_user_sessions_token_hash",
                "user_sessions",
                ("token_hash",),
            ),
            (
                "uq_organization_invitations_token_hash",
                "organization_invitations",
                ("token_hash",),
            ),
            ("uq_roles_org_name", "roles", ("organization_id", "name")),
            (
                "uq_org_member_user",
                "organization_members",
                ("organization_id", "user_id"),
            ),
            (
                "uq_role_permission",
                "role_permissions",
                ("role_id", "permission_id"),
            ),
            (
                "uq_unit_org_abbreviation",
                "units_of_measure",
                ("organization_id", "abbreviation"),
            ),
            (
                "uq_unit_conversion",
                "unit_conversions",
                ("organization_id", "from_unit_id", "to_unit_id"),
            ),
            (
                "uq_inventory_variant_warehouse",
                "inventory_balances",
                (
                    "organization_id",
                    "product_variant_id",
                    "warehouse_location_id",
                ),
            ),
            (
                "uq_variant_org_sku",
                "product_variants",
                ("organization_id", "sku"),
            ),
            (
                "uq_product_barcode_org",
                "product_barcodes",
                ("organization_id", "barcode"),
            ),
            (
                "uq_warehouse_org_code",
                "warehouses",
                ("organization_id", "code"),
            ),
            (
                "uq_warehouse_location_code",
                "warehouse_locations",
                ("organization_id", "warehouse_id", "code"),
            ),
            (
                "uq_inventory_bucket_tracking",
                "inventory_stock_buckets",
                ("organization_id", "product_variant_id", "warehouse_location_id", "tracking_key"),
            ),
            (
                "uq_stock_count_session_key",
                "stock_counts",
                ("session_key",),
            ),
            (
                "uq_stock_count_item_variant_location",
                "stock_count_items",
                (
                    "organization_id",
                    "stock_count_id",
                    "product_variant_id",
                    "warehouse_location_id",
                ),
            ),
            (
                "uq_inventory_lot",
                "inventory_lots",
                ("organization_id", "product_variant_id", "lot_number"),
            ),
            (
                "uq_inventory_serial",
                "inventory_serial_numbers",
                ("organization_id", "serial_number"),
            ),
            (
                "uq_purchase_receipt_number",
                "purchase_receipts",
                ("organization_id", "receipt_number"),
            ),
            (
                "uq_sales_order_number",
                "sales_orders",
                ("organization_id", "order_number"),
            ),
            (
                "uq_order_idempotency",
                "orders",
                ("organization_id", "idempotency_key"),
            ),
            (
                "uq_stock_transfer_number",
                "stock_transfers",
                ("organization_id", "transfer_number"),
            ),
            (
                "uq_idempotency_key",
                "inventory_movements",
                ("organization_id", "idempotency_key"),
            ),
        )
        for index_name, table_name, columns in indexes:
            self._ensure_unique_index(index_name, table_name, columns)

        query_indexes = (
            ("ix_products_org_name", "products", ("organization_id", "name")),
            (
                "ix_balances_org_product",
                "inventory_balances",
                ("organization_id", "product_id"),
            ),
            (
                "ix_movements_org_variant",
                "inventory_movements",
                ("organization_id", "product_variant_id", "id"),
            ),
            (
                "ix_movements_org_created",
                "inventory_movements",
                ("organization_id", "created_at"),
            ),
            (
                "ix_purchase_orders_org_status",
                "purchase_orders",
                ("organization_id", "status"),
            ),
            (
                "ix_sales_orders_org_status",
                "sales_orders",
                ("organization_id", "status"),
            ),
            (
                "ix_audit_org_created",
                "audit_logs",
                ("organization_id", "created_at"),
            ),
        )
        for index_name, table_name, columns in query_indexes:
            self._ensure_index(index_name, table_name, columns)

        for key, module, description in (
            ("products.read", "products", "View product catalog"),
            ("products.write", "products", "Manage products"),
            ("inventory.read", "inventory", "View inventory"),
            ("inventory.write", "inventory", "Adjust inventory"),
            ("purchasing.read", "purchasing", "View purchasing"),
            ("purchasing.write", "purchasing", "Manage purchasing"),
            ("sales.read", "sales", "View sales"),
            ("sales.write", "sales", "Manage sales"),
            ("team.manage", "team", "Manage organization members"),
            ("settings.manage", "settings", "Manage organization settings"),
            ("reports.read", "reports", "View organization reports"),
            ("audit.read", "audit", "View organization activity"),
        ):
            if not self._execute(
                "SELECT id FROM permissions WHERE permission_key=?;",
                [key],
            ).rows:
                self._execute(
                    "INSERT INTO permissions "
                    "(permission_key, module, description) VALUES (?, ?, ?);",
                    [key, module, description],
                )

        owner_roles = self._execute(
            "SELECT id FROM roles WHERE organization_id=? AND name=?;",
            [self.default_organization_id, "Owner"],
        ).rows
        if owner_roles:
            owner_role_id = owner_roles[0][0]
        else:
            self._execute(
                "INSERT INTO roles "
                "(organization_id, name, description, is_system_role) "
                "VALUES (?, ?, ?, TRUE);",
                [
                    self.default_organization_id,
                    "Owner",
                    "Full access to this organization",
                ],
            )
            owner_role_id = self._execute(
                "SELECT id FROM roles WHERE organization_id=? AND name=?;",
                [self.default_organization_id, "Owner"],
            ).rows[0][0]
        permissions = self._execute("SELECT id FROM permissions;").rows
        for (permission_id,) in permissions:
            if not self._execute(
                "SELECT id FROM role_permissions "
                "WHERE role_id=? AND permission_id=?;",
                [owner_role_id, permission_id],
            ).rows:
                self._execute(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "VALUES (?, ?);",
                    [owner_role_id, permission_id],
                )
        self._ensure_organization_roles(self.default_organization_id)

        warehouse_rows = self._execute(
            "SELECT id FROM warehouses "
            "WHERE organization_id=? AND code=?;",
            [self.default_organization_id, "MAIN"],
        ).rows
        if warehouse_rows:
            default_warehouse_id = warehouse_rows[0][0]
        else:
            self._execute(
                "INSERT INTO warehouses "
                "(organization_id, name, code, status) "
                "VALUES (?, ?, ?, ?);",
                [
                    self.default_organization_id,
                    "Main warehouse",
                    "MAIN",
                    "active",
                ],
            )
            default_warehouse_id = self._execute(
                "SELECT id FROM warehouses "
                "WHERE organization_id=? AND code=?;",
                [self.default_organization_id, "MAIN"],
            ).rows[0][0]
        self.default_warehouse_id = default_warehouse_id
        units = self._execute(
            "SELECT id FROM units_of_measure "
            "WHERE organization_id=? AND abbreviation=?;",
            [self.default_organization_id, "ea"],
        ).rows
        if units:
            self.default_unit_id = units[0][0]
        else:
            self._execute(
                "INSERT INTO units_of_measure "
                "(organization_id, name, abbreviation, measurement_type) "
                "VALUES (?, ?, ?, ?);",
                [
                    self.default_organization_id,
                    "Each",
                    "ea",
                    "count",
                ],
            )
            self.default_unit_id = self._execute(
                "SELECT id FROM units_of_measure "
                "WHERE organization_id=? AND abbreviation=?;",
                [self.default_organization_id, "ea"],
            ).rows[0][0]

        for old_location_id, code, name, address in self._execute(
            "SELECT id, code, name, address FROM locations;"
        ).rows:
            target = self._execute(
                "SELECT id FROM warehouse_locations "
                "WHERE organization_id=? AND warehouse_id=? AND code=?;",
                [self.default_organization_id, default_warehouse_id, code],
            ).rows
            if target:
                warehouse_location_id = target[0][0]
            else:
                self._execute(
                    "INSERT INTO warehouse_locations "
                    "(organization_id, warehouse_id, code, name, "
                    "location_type, is_pickable, is_receivable, is_active) "
                    "VALUES (?, ?, ?, ?, ?, TRUE, TRUE, TRUE);",
                    [
                        self.default_organization_id,
                        default_warehouse_id,
                        code,
                        name or address or code,
                        "storage",
                    ],
                )
                warehouse_location_id = self._execute(
                    "SELECT id FROM warehouse_locations "
                    "WHERE organization_id=? AND warehouse_id=? AND code=?;",
                    [self.default_organization_id, default_warehouse_id, code],
                ).rows[0][0]
            if old_location_id == self.default_location_id:
                self.default_warehouse_location_id = warehouse_location_id

            balances = self._execute(
                "SELECT id, product_id, on_hand_quantity, reserved_quantity, "
                "on_hand_scaled, reserved_scaled, product_variant_id, "
                "warehouse_location_id FROM inventory_balances "
                "WHERE location_id=?;",
                [old_location_id],
            ).rows
            for balance in balances:
                (
                    balance_id,
                    product_id,
                    on_hand,
                    reserved,
                    on_hand_scaled,
                    reserved_scaled,
                    variant_id,
                    mapped_location_id,
                ) = balance
                self._execute(
                    "UPDATE inventory_balances SET product_variant_id=?, "
                    "warehouse_location_id=?, on_hand_scaled=?, "
                    "reserved_scaled=? WHERE id=?;",
                    [
                        variant_id or product_id,
                        mapped_location_id or warehouse_location_id,
                        on_hand_scaled if on_hand_scaled is not None
                        else on_hand * 10000,
                        reserved_scaled if reserved_scaled is not None
                        else reserved * 10000,
                        balance_id,
                    ],
                )

        for product in self._execute(
            "SELECT id, sku, unit_price, unit_cost, is_active, barcode, "
            "base_unit_id "
            "FROM products;"
        ).rows:
            (
                product_id,
                sku,
                unit_price,
                unit_cost,
                is_active,
                barcode,
                base_unit_id,
            ) = product
            if not base_unit_id:
                self._execute(
                    "UPDATE products SET base_unit_id=? WHERE id=?;",
                    [self.default_unit_id, product_id],
                )
            variants = self._execute(
                "SELECT id FROM product_variants "
                "WHERE organization_id=? AND product_id=?;",
                [self.default_organization_id, product_id],
            ).rows
            if variants:
                variant_id = variants[0][0]
            else:
                self._execute(
                    "INSERT INTO product_variants "
                    "(id, organization_id, product_id, sku, variant_name, "
                    "attributes_json, cost_price_scaled, selling_price_scaled, "
                    "is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    [
                        product_id,
                        self.default_organization_id,
                        product_id,
                        sku,
                        "Default",
                        "{}",
                        self._scaled_amount(unit_cost),
                        self._scaled_amount(unit_price),
                        bool(is_active),
                    ],
                )
                variant_id = product_id

            if barcode and not self._execute(
                "SELECT id FROM product_barcodes "
                "WHERE organization_id=? AND barcode=?;",
                [self.default_organization_id, barcode],
            ).rows:
                self._execute(
                    "INSERT INTO product_barcodes "
                    "(organization_id, product_variant_id, barcode, "
                    "barcode_type, is_primary) VALUES (?, ?, ?, ?, TRUE);",
                    [
                        self.default_organization_id,
                        variant_id,
                        barcode,
                        "unknown",
                    ],
                )
            movements = self._execute(
                "SELECT id, quantity_change, product_variant_id, "
                "quantity_scaled, location_id, source_location_id, "
                "destination_location_id FROM inventory_movements "
                "WHERE product_id=?;",
                [product_id],
            ).rows
            for (
                movement_id,
                quantity,
                movement_variant,
                quantity_scaled,
                old_location_id,
                source_location_id,
                destination_location_id,
            ) in movements:
                mapped_location_id = self._warehouse_location_for(
                    old_location_id
                )
                self._execute(
                    "UPDATE inventory_movements SET product_variant_id=?, "
                    "quantity_scaled=?, source_location_id=?, "
                    "destination_location_id=? WHERE id=?;",
                    [
                        movement_variant or variant_id,
                        quantity_scaled
                        if quantity_scaled is not None
                        else quantity * 10000,
                        source_location_id
                        or (mapped_location_id if quantity < 0 else None),
                        destination_location_id
                        or (mapped_location_id if quantity > 0 else None),
                        movement_id,
                    ],
                )
        balances = self._execute(
            "SELECT organization_id, product_variant_id, "
            "warehouse_location_id, on_hand_quantity, reserved_quantity, "
            "on_hand_scaled, reserved_scaled, damaged_scaled, on_order_scaled "
            "FROM inventory_balances;"
        ).rows
        for balance in balances:
            (
                organization_id,
                variant_id,
                warehouse_location_id,
                on_hand,
                reserved,
                on_hand_scaled,
                reserved_scaled,
                damaged_scaled,
                on_order_scaled,
            ) = balance
            if not variant_id or not warehouse_location_id:
                continue
            existing_bucket = self._execute(
                "SELECT id FROM inventory_stock_buckets "
                "WHERE organization_id=? AND product_variant_id=? "
                "AND warehouse_location_id=? AND tracking_key=?;",
                [
                    organization_id,
                    variant_id,
                    warehouse_location_id,
                    "UNTRACKED",
                ],
            ).rows
            if existing_bucket:
                continue
            self._execute(
                "INSERT INTO inventory_stock_buckets "
                "(organization_id, product_variant_id, warehouse_location_id, "
                "tracking_key, quantity_on_hand_scaled, "
                "quantity_reserved_scaled, quantity_damaged_scaled, "
                "quantity_on_order_scaled) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                [
                    organization_id,
                    variant_id,
                    warehouse_location_id,
                    "UNTRACKED",
                    on_hand_scaled
                    if on_hand_scaled is not None
                    else on_hand * 10000,
                    reserved_scaled
                    if reserved_scaled is not None
                    else reserved * 10000,
                    damaged_scaled or 0,
                    on_order_scaled or 0,
                ],
            )
        self._migrate_legacy_sales()

    def _migrate_legacy_sales(self):
        for order_id, customer_name, total, status, created_at in self._execute(
            "SELECT id, customer_name, total, status, created_at FROM orders;"
        ).rows:
            order_number = f"SO-{order_id:06d}"
            existing = self._execute(
                "SELECT id FROM sales_orders "
                "WHERE organization_id=? AND order_number=?;",
                [self.default_organization_id, order_number],
            ).rows
            if existing:
                sales_order_id = existing[0][0]
            else:
                self._execute(
                    "INSERT INTO sales_orders "
                    "(organization_id, customer_name, warehouse_id, "
                    "order_number, status, subtotal_scaled, total_scaled, "
                    "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                    [
                        self.default_organization_id,
                        customer_name,
                        self.default_warehouse_id,
                        order_number,
                        "fulfilled" if status == "placed" else status,
                        self._scaled_amount(total),
                        self._scaled_amount(total),
                        created_at,
                    ],
                )
                sales_order_id = self._execute(
                    "SELECT id FROM sales_orders "
                    "WHERE organization_id=? AND order_number=?;",
                    [self.default_organization_id, order_number],
                ).rows[0][0]

            old_items = self._execute(
                "SELECT product_id, quantity, unit_price "
                "FROM order_items WHERE order_id=?;",
                [order_id],
            ).rows
            for product_id, quantity, unit_price in old_items:
                if self._execute(
                    "SELECT id FROM sales_order_items "
                    "WHERE sales_order_id=? AND product_variant_id=?;",
                    [sales_order_id, product_id],
                ).rows:
                    continue
                quantity_scaled = quantity * 10000
                price_scaled = self._scaled_amount(unit_price)
                self._execute(
                    "INSERT INTO sales_order_items "
                    "(organization_id, sales_order_id, product_variant_id, "
                    "ordered_quantity_scaled, fulfilled_quantity_scaled, "
                    "unit_price_scaled, line_total_scaled) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?);",
                    [
                        self.default_organization_id,
                        sales_order_id,
                        product_id,
                        quantity_scaled,
                        quantity_scaled,
                        price_scaled,
                        quantity * price_scaled,
                    ],
                )

    def _ensure_organization_roles(self, organization_id):
        grants = {
            "Owner": None,
            "Admin": None,
            "Manager": (
                "products.read",
                "products.write",
                "inventory.read",
                "inventory.write",
                "purchasing.read",
                "purchasing.write",
                "sales.read",
                "sales.write",
                "reports.read",
            ),
            "Staff": (
                "products.read",
                "inventory.read",
                "inventory.write",
                "purchasing.read",
                "sales.read",
            ),
        }
        all_permissions = [
            row[0]
            for row in self._execute("SELECT id FROM permissions;").rows
        ]
        for role_name, permission_keys in grants.items():
            role_rows = self._execute(
                "SELECT id FROM roles "
                "WHERE organization_id=? AND name=?;",
                [organization_id, role_name],
            ).rows
            if role_rows:
                role_id = role_rows[0][0]
            else:
                self._execute(
                    "INSERT INTO roles "
                    "(organization_id, name, description, is_system_role) "
                    "VALUES (?, ?, ?, TRUE);",
                    [
                        organization_id,
                        role_name,
                        f"Stockroom {role_name.lower()} role",
                    ],
                )
                role_id = self._execute(
                    "SELECT id FROM roles "
                    "WHERE organization_id=? AND name=?;",
                    [organization_id, role_name],
                ).rows[0][0]
            allowed = all_permissions
            if permission_keys is not None:
                allowed = [
                    row[0]
                    for row in self._execute(
                        "SELECT id FROM permissions WHERE permission_key IN ("
                        + ", ".join("?" for _ in permission_keys)
                        + ");",
                        list(permission_keys),
                    ).rows
                ]
            for permission_id in allowed:
                if not self._execute(
                    "SELECT id FROM role_permissions "
                    "WHERE role_id=? AND permission_id=?;",
                    [role_id, permission_id],
                ).rows:
                    self._execute(
                        "INSERT INTO role_permissions "
                        "(role_id, permission_id) VALUES (?, ?);",
                        [role_id, permission_id],
                    )

    def _organization_defaults(self, organization_id):
        if organization_id == self.default_organization_id:
            return {
                "warehouse_id": self.default_warehouse_id,
                "location_id": self.default_location_id,
                "warehouse_location_id": self.default_warehouse_location_id,
                "unit_id": self.default_unit_id,
            }
        warehouse = self._execute(
            "SELECT id FROM warehouses "
            "WHERE organization_id=? AND code=?;",
            [organization_id, "MAIN"],
        ).rows
        location = self._execute(
            "SELECT id FROM locations "
            "WHERE organization_id=? ORDER BY id LIMIT 1;",
            [organization_id],
        ).rows
        warehouse_location = self._execute(
            "SELECT id FROM warehouse_locations "
            "WHERE organization_id=? AND warehouse_id=? "
            "ORDER BY id LIMIT 1;",
            [organization_id, warehouse[0][0] if warehouse else 0],
        ).rows
        unit = self._execute(
            "SELECT id FROM units_of_measure "
            "WHERE organization_id=? AND abbreviation=?;",
            [organization_id, "ea"],
        ).rows
        if not (warehouse and location and warehouse_location and unit):
            raise InventoryError(
                f"Organization {organization_id} has incomplete defaults"
            )
        return {
            "warehouse_id": warehouse[0][0],
            "location_id": location[0][0],
            "warehouse_location_id": warehouse_location[0][0],
            "unit_id": unit[0][0],
        }

    def create_organization_for_user(self, user_id, name, slug):
        with self.lock:
            self._execute("BEGIN;")
            try:
                self._execute(
                    "INSERT INTO organizations (name, slug, status) "
                    "VALUES (?, ?, 'trial');",
                    [name, slug],
                )
                organization_id = self._execute(
                    "SELECT id FROM organizations WHERE slug=?;",
                    [slug],
                ).rows[0][0]
                self._ensure_organization_roles(organization_id)
                owner_role_id = self._execute(
                    "SELECT id FROM roles "
                    "WHERE organization_id=? AND name=?;",
                    [organization_id, "Owner"],
                ).rows[0][0]
                self._execute(
                    "INSERT INTO organization_members "
                    "(organization_id, user_id, role_id, status) "
                    "VALUES (?, ?, ?, 'active');",
                    [organization_id, user_id, owner_role_id],
                )
                self._execute(
                    "INSERT INTO warehouses "
                    "(organization_id, name, code, status) "
                    "VALUES (?, ?, ?, 'active');",
                    [organization_id, "Main warehouse", "MAIN"],
                )
                warehouse_id = self._execute(
                    "SELECT id FROM warehouses "
                    "WHERE organization_id=? AND code=?;",
                    [organization_id, "MAIN"],
                ).rows[0][0]
                location_code = f"ORG{organization_id}-MAIN"
                self._execute(
                    "INSERT INTO locations "
                    "(organization_id, code, name) VALUES (?, ?, ?);",
                    [organization_id, location_code, "Main warehouse"],
                )
                self._execute(
                    "INSERT INTO warehouse_locations "
                    "(organization_id, warehouse_id, code, name, "
                    "location_type, is_pickable, is_receivable, is_active) "
                    "VALUES (?, ?, ?, ?, 'storage', TRUE, TRUE, TRUE);",
                    [
                        organization_id,
                        warehouse_id,
                        location_code,
                        "Main storage",
                    ],
                )
                self._execute(
                    "INSERT INTO units_of_measure "
                    "(organization_id, name, abbreviation, measurement_type) "
                    "VALUES (?, ?, ?, ?);",
                    [organization_id, "Each", "ea", "count"],
                )
                self._execute("COMMIT;")
                return {
                    "id": organization_id,
                    "name": name,
                    "slug": slug,
                    "role": "Owner",
                }
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def _migrate_opening_balances(self, legacy_products):
        has_movements = self._has_table("stock_movements")
        for row in legacy_products:
            product_id = row[0]
            legacy_quantity = row[1]
            movement_total = 0
            if has_movements:
                movements = self._execute(
                    "SELECT quantity_change FROM stock_movements "
                    "WHERE product_id=?;",
                    [product_id],
                ).rows
                movement_total = sum(movement[0] for movement in movements)
            opening_quantity = legacy_quantity - movement_total
            if not opening_quantity:
                continue
            existing = self._execute(
                "SELECT id FROM inventory_movements "
                "WHERE product_id=? AND reference_type=? AND reference_id=?;",
                [product_id, "migration", product_id],
            ).rows
            if existing:
                continue
            self._execute(
                "INSERT INTO inventory_movements "
                "(product_id, location_id, movement_type, quantity_change, "
                "reason, reference_type, reference_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?);",
                [
                    product_id,
                    self.default_location_id,
                    "opening_balance",
                    opening_quantity,
                    "Opening balance migration",
                    "migration",
                    product_id,
                ],
            )

    def _migrate_legacy_movements(self):
        if not self._has_table("stock_movements"):
            return
        rows = self._execute(
            "SELECT id, product_id, quantity_change, reason, created_at "
            "FROM stock_movements;"
        ).rows
        for movement_id, product_id, quantity, reason, created_at in rows:
            migrated = self._execute(
                "SELECT id FROM inventory_movements "
                "WHERE legacy_movement_id=?;",
                [movement_id],
            ).rows
            if migrated:
                continue
            normalized_reason = str(reason)
            if normalized_reason.lower().startswith("opening"):
                movement_type = "opening_balance"
                reference_type = None
                reference_id = None
            elif normalized_reason.startswith("Order #"):
                movement_type = "sale"
                reference_type = "order"
                reference_id = int(normalized_reason.split("#", 1)[1])
            else:
                movement_type = "adjustment"
                reference_type = None
                reference_id = None
            self._execute(
                "INSERT INTO inventory_movements "
                "(product_id, location_id, movement_type, quantity_change, "
                "reason, reference_type, reference_id, legacy_movement_id, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                [
                    product_id,
                    self.default_location_id,
                    movement_type,
                    quantity,
                    normalized_reason,
                    reference_type,
                    reference_id,
                    movement_id,
                    created_at,
                ],
            )

    def list_products(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            products = self._execute(
                "SELECT p.id, p.sku, p.barcode, p.name, p.description, "
                "p.category_id, p.unit_price, p.unit_cost, p.is_active, "
                "p.brand, p.base_unit_id, p.product_type, p.tracking_type, "
                "c.name, u.abbreviation "
                "FROM products p "
                "LEFT JOIN categories c ON p.category_id=c.id "
                "LEFT JOIN units_of_measure u ON p.base_unit_id=u.id "
                "WHERE p.organization_id=? ORDER BY p.name;",
                [organization_id],
            ).rows
            balances = self._execute(
                "SELECT product_id, on_hand_quantity, reserved_quantity, "
                "reorder_level FROM inventory_balances "
                "WHERE organization_id=?;",
                [organization_id],
            ).rows
        totals = {}
        for product_id, on_hand, reserved, reorder_level in balances:
            current = totals.setdefault(
                product_id,
                {"on_hand": 0, "reserved": 0, "reorder_level": 0},
            )
            current["on_hand"] += on_hand
            current["reserved"] += reserved
            current["reorder_level"] += reorder_level
        return [
            {
                "id": row[0],
                "sku": row[1],
                "barcode": row[2],
                "name": row[3],
                "description": row[4],
                "category_id": row[5],
                "unit_price": row[6],
                "unit_cost": row[7],
                "is_active": row[8],
                "brand": row[9],
                "base_unit_id": row[10],
                "product_type": row[11],
                "tracking_type": row[12],
                "category_name": row[13],
                "unit_abbreviation": row[14] or "ea",
                "stock_quantity": totals.get(row[0], {}).get("on_hand", 0)
                - totals.get(row[0], {}).get("reserved", 0),
                "on_hand_quantity": totals.get(row[0], {}).get("on_hand", 0),
                "reserved_quantity": totals.get(row[0], {}).get("reserved", 0),
                "available_quantity": totals.get(row[0], {}).get("on_hand", 0)
                - totals.get(row[0], {}).get("reserved", 0),
                "reorder_level": totals.get(row[0], {}).get(
                    "reorder_level",
                    0,
                ),
            }
            for row in products
        ]

    def list_units_of_measure(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            rows = self._execute(
                "SELECT id, name, abbreviation, measurement_type, is_active "
                "FROM units_of_measure WHERE organization_id=? "
                "ORDER BY name;",
                [organization_id],
            ).rows
        return [
            {
                "id": row[0],
                "name": row[1],
                "abbreviation": row[2],
                "measurement_type": row[3],
                "is_active": row[4],
            }
            for row in rows
        ]

    def create_unit_of_measure(
        self,
        name,
        abbreviation,
        measurement_type,
        organization_id=None,
        created_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        name = name.strip()
        abbreviation = abbreviation.strip()
        measurement_type = measurement_type.strip().lower()
        if not name or not abbreviation or not measurement_type:
            raise InventoryError("Unit name, abbreviation, and type are required")
        with self.lock:
            try:
                self._execute(
                    "INSERT INTO units_of_measure "
                    "(organization_id, name, abbreviation, measurement_type) "
                    "VALUES (?, ?, ?, ?);",
                    [organization_id, name, abbreviation, measurement_type],
                )
            except (QueryError, RemoteQueryError) as exc:
                if "Duplicate primary key or unique value" in str(exc):
                    raise InventoryError(
                        f"Unit abbreviation '{abbreviation}' already exists"
                    ) from exc
                raise
            unit_id = self._execute(
                "SELECT id FROM units_of_measure "
                "WHERE organization_id=? AND abbreviation=?;",
                [organization_id, abbreviation],
            ).rows[0][0]
            self.record_audit_event(
                organization_id,
                created_by,
                "unit.created",
                "unit_of_measure",
                unit_id,
                after={
                    "name": name,
                    "abbreviation": abbreviation,
                    "measurement_type": measurement_type,
                },
            )
        return next(
            unit
            for unit in self.list_units_of_measure(organization_id)
            if unit["id"] == unit_id
        )

    def get_product_by_barcode(self, barcode, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            rows = self._execute(
                "SELECT id FROM products "
                "WHERE organization_id=? AND barcode=? AND is_active=TRUE;",
                [organization_id, barcode],
            ).rows
        if not rows:
            return None
        product_id = rows[0][0]
        return next(
            (
                product
                for product in self.list_products(organization_id)
                if product["id"] == product_id
            ),
            None,
        )

    def list_product_suppliers(self, product_id, organization_id):
        with self.lock:
            if not self._execute(
                "SELECT id FROM products WHERE id=? AND organization_id=?;",
                [product_id, organization_id],
            ).rows:
                raise ProductNotFound(f"Product {product_id} does not exist")
            rows = self._execute(
                "SELECT ps.id, ps.supplier_id, s.name, ps.supplier_sku, "
                "ps.unit_cost, ps.lead_time_days, ps.is_preferred "
                "FROM product_suppliers ps "
                "JOIN suppliers s ON ps.supplier_id=s.id "
                "WHERE ps.organization_id=? AND ps.product_id=? "
                "AND s.organization_id=? ORDER BY ps.is_preferred DESC;",
                [organization_id, product_id, organization_id],
            ).rows
        return [
            {
                "id": row[0],
                "supplier_id": row[1],
                "supplier_name": row[2],
                "supplier_sku": row[3],
                "unit_cost": row[4],
                "lead_time_days": row[5],
                "is_preferred": row[6],
            }
            for row in rows
        ]

    def set_product_supplier(
        self,
        product_id,
        supplier_id,
        supplier_sku,
        unit_cost,
        lead_time_days,
        is_preferred,
        organization_id,
        updated_by=None,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                if not self._execute(
                    "SELECT id FROM products WHERE id=? AND organization_id=?;",
                    [product_id, organization_id],
                ).rows:
                    raise ProductNotFound(f"Product {product_id} does not exist")
                if not self._execute(
                    "SELECT id FROM suppliers WHERE id=? "
                    "AND organization_id=? AND is_active=TRUE;",
                    [supplier_id, organization_id],
                ).rows:
                    raise SupplierNotFound(
                        f"Supplier {supplier_id} does not exist or is inactive"
                    )
                if is_preferred:
                    self._execute(
                        "UPDATE product_suppliers SET is_preferred=FALSE "
                        "WHERE organization_id=? AND product_id=?;",
                        [organization_id, product_id],
                    )
                association = self._execute(
                    "SELECT id FROM product_suppliers "
                    "WHERE organization_id=? AND product_id=? "
                    "AND supplier_id=?;",
                    [organization_id, product_id, supplier_id],
                ).rows
                if association:
                    association_id = association[0][0]
                    self._execute(
                        "UPDATE product_suppliers SET supplier_sku=?, "
                        "unit_cost=?, lead_time_days=?, is_preferred=? "
                        "WHERE id=? AND organization_id=?;",
                        [
                            supplier_sku,
                            unit_cost,
                            lead_time_days,
                            is_preferred,
                            association_id,
                            organization_id,
                        ],
                    )
                else:
                    self._execute(
                        "INSERT INTO product_suppliers "
                        "(organization_id, product_id, supplier_id, "
                        "supplier_sku, unit_cost, lead_time_days, is_preferred) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            product_id,
                            supplier_id,
                            supplier_sku,
                            unit_cost,
                            lead_time_days,
                            is_preferred,
                        ],
                    )
                    association_id = self._execute(
                        "SELECT id FROM product_suppliers "
                        "WHERE organization_id=? AND product_id=? "
                        "AND supplier_id=?;",
                        [organization_id, product_id, supplier_id],
                    ).rows[0][0]
                self.record_audit_event(
                    organization_id,
                    updated_by,
                    "product.supplier_updated",
                    "product_supplier",
                    association_id,
                    after={
                        "product_id": product_id,
                        "supplier_id": supplier_id,
                        "supplier_sku": supplier_sku,
                        "unit_cost": unit_cost,
                        "lead_time_days": lead_time_days,
                        "is_preferred": is_preferred,
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return self.list_product_suppliers(product_id, organization_id)

    def create_product(
        self,
        sku,
        name,
        unit_price,
        stock_quantity,
        reorder_level=5,
        barcode=None,
        description=None,
        category_id=None,
        unit_cost=0,
        brand=None,
        base_unit_id=None,
        organization_id=None,
        performed_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        try:
            with self.lock:
                self._execute("BEGIN;")
                if barcode:
                    existing_barcode = self._execute(
                        "SELECT id FROM products "
                        "WHERE organization_id=? AND barcode=?;",
                        [organization_id, barcode],
                    ).rows
                    if existing_barcode:
                        raise DuplicateSKU(
                            "A product with this barcode already exists"
                        )
                if category_id is not None:
                    category = self._execute(
                        "SELECT is_active FROM categories "
                        "WHERE id=? AND organization_id=?;",
                        [category_id, organization_id],
                    ).rows
                    if not category or not category[0][0]:
                        raise InventoryError(
                            f"Active category {category_id} does not exist"
                        )
                base_unit_id = base_unit_id or defaults["unit_id"]
                if not self._execute(
                    "SELECT id FROM units_of_measure "
                    "WHERE id=? AND organization_id=? AND is_active=TRUE;",
                    [base_unit_id, organization_id],
                ).rows:
                    raise InventoryError("The selected unit does not exist")
                self._execute(
                    "INSERT INTO products "
                    "(organization_id, sku, barcode, name, description, "
                    "category_id, base_unit_id, unit_price, unit_cost, brand, "
                    "is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, TRUE);",
                    [
                        organization_id,
                        sku,
                        barcode,
                        name,
                        description,
                        category_id,
                        base_unit_id,
                        unit_price,
                        unit_cost,
                        brand,
                    ],
                )
                result = self._execute(
                    "SELECT id FROM products "
                    "WHERE organization_id=? AND sku=?;",
                    [organization_id, sku],
                )
                product_id = result.rows[0][0]
                self._execute(
                    "INSERT INTO product_variants "
                    "(id, organization_id, product_id, sku, variant_name, "
                    "attributes_json, cost_price_scaled, selling_price_scaled, "
                    "is_active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE);",
                    [
                        product_id,
                        organization_id,
                        product_id,
                        sku,
                        "Default",
                        "{}",
                        self._scaled_amount(unit_cost),
                        self._scaled_amount(unit_price),
                    ],
                )
                if barcode:
                    self._execute(
                        "INSERT INTO product_barcodes "
                        "(organization_id, product_variant_id, barcode, "
                        "barcode_type, is_primary) VALUES (?, ?, ?, ?, TRUE);",
                        [
                            organization_id,
                            product_id,
                            barcode,
                            "unknown",
                        ],
                    )
                self._execute(
                    "INSERT INTO inventory_balances "
                    "(organization_id, product_id, product_variant_id, "
                    "location_id, warehouse_location_id, on_hand_quantity, "
                    "reserved_quantity, reorder_level, on_hand_scaled, "
                    "reserved_scaled, damaged_scaled, on_order_scaled) "
                    "VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 0, 0, 0);",
                    [
                        organization_id,
                        product_id,
                        product_id,
                        defaults["location_id"],
                        defaults["warehouse_location_id"],
                        stock_quantity,
                        reorder_level,
                        stock_quantity * 10000,
                    ],
                )
                self._execute(
                    "INSERT INTO inventory_stock_buckets "
                    "(organization_id, product_variant_id, "
                    "warehouse_location_id, tracking_key, "
                    "quantity_on_hand_scaled) VALUES (?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        product_id,
                        defaults["warehouse_location_id"],
                        "UNTRACKED",
                        stock_quantity * 10000,
                    ],
                )
                self.record_audit_event(
                    organization_id,
                    performed_by,
                    "product.created",
                    "product",
                    product_id,
                    after={"sku": sku, "name": name},
                )
                if stock_quantity:
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(organization_id, product_id, product_variant_id, "
                        "location_id, destination_location_id, movement_type, "
                        "quantity_change, quantity_scaled, reason, "
                        "reference_type, performed_by) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            product_id,
                            product_id,
                            defaults["location_id"],
                            defaults["warehouse_location_id"],
                            "opening_balance",
                            stock_quantity,
                            stock_quantity * 10000,
                            "Opening stock",
                            "product",
                            performed_by,
                        ],
                    )
                self._execute("COMMIT;")
        except (QueryError, RemoteQueryError) as exc:
            if self._in_transaction():
                self._execute("ROLLBACK;")
            if "Duplicate primary key or unique value" in str(exc):
                raise DuplicateSKU("A product with this SKU already exists") from exc
            raise
        except DuplicateSKU:
            if self._in_transaction():
                self._execute("ROLLBACK;")
            raise
        except Exception:
            if self._in_transaction():
                self._execute("ROLLBACK;")
            raise
        return next(
            product for product in self.list_products(organization_id)
            if product["id"] == product_id
        )

    def update_product(
        self,
        product_id,
        sku,
        name,
        unit_price,
        reorder_level,
        barcode=_UNSET,
        description=_UNSET,
        category_id=_UNSET,
        unit_cost=_UNSET,
        brand=_UNSET,
        base_unit_id=_UNSET,
        organization_id=None,
        performed_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        try:
            with self.lock:
                self._execute("BEGIN;")
                try:
                    existing_product = self._execute(
                        "SELECT barcode, description, category_id, unit_cost, "
                        "brand, base_unit_id "
                        "FROM products WHERE id=? AND organization_id=?;",
                        [product_id, organization_id],
                    ).rows
                    if not existing_product:
                        raise ProductNotFound(
                            f"Product {product_id} does not exist"
                        )
                    current = existing_product[0]
                    barcode = current[0] if barcode is _UNSET else barcode
                    description = (
                        current[1] if description is _UNSET else description
                    )
                    category_id = (
                        current[2] if category_id is _UNSET else category_id
                    )
                    unit_cost = current[3] if unit_cost is _UNSET else unit_cost
                    brand = current[4] if brand is _UNSET else brand
                    base_unit_id = (
                        current[5]
                        if base_unit_id is _UNSET
                        else base_unit_id
                    )
                    base_unit_id = base_unit_id or defaults["unit_id"]
                    if barcode:
                        existing_barcode = self._execute(
                            "SELECT id FROM products "
                            "WHERE organization_id=? AND barcode=?;",
                            [organization_id, barcode],
                        ).rows
                        if existing_barcode and existing_barcode[0][0] != product_id:
                            raise DuplicateSKU(
                                "A product with this barcode already exists"
                            )
                    if category_id is not None:
                        category = self._execute(
                            "SELECT is_active FROM categories "
                            "WHERE id=? AND organization_id=?;",
                            [category_id, organization_id],
                        ).rows
                        if not category or (
                            not category[0][0] and category_id != current[2]
                        ):
                            raise InventoryError(
                                f"Active category {category_id} does not exist"
                            )
                    if not self._execute(
                        "SELECT id FROM units_of_measure "
                        "WHERE id=? AND organization_id=? AND is_active=TRUE;",
                        [base_unit_id, organization_id],
                    ).rows:
                        raise InventoryError("The selected unit does not exist")
                    variant_barcode = self._execute(
                        "SELECT product_variant_id FROM product_barcodes "
                        "WHERE organization_id=? AND barcode=?;",
                        [organization_id, barcode],
                    ).rows if barcode else []
                    if variant_barcode and variant_barcode[0][0] != product_id:
                        raise DuplicateSKU(
                            "A product with this barcode already exists"
                        )
                    self._execute(
                        "UPDATE products SET sku=?, barcode=?, name=?, "
                        "description=?, category_id=?, unit_price=?, unit_cost=?, "
                        "brand=?, base_unit_id=? "
                        "WHERE id=? AND organization_id=?;",
                        [
                            sku,
                            barcode,
                            name,
                            description,
                            category_id,
                            unit_price,
                            unit_cost,
                            brand,
                            base_unit_id,
                            product_id,
                            organization_id,
                        ],
                    )
                    self._execute(
                        "UPDATE inventory_balances SET reorder_level=? "
                        "WHERE product_id=? AND location_id=? "
                        "AND organization_id=?;",
                        [
                            reorder_level,
                            product_id,
                            defaults["location_id"],
                            organization_id,
                        ],
                    )
                    self._execute(
                        "UPDATE product_variants SET sku=?, cost_price_scaled=?, "
                        "selling_price_scaled=?, is_active=TRUE "
                        "WHERE organization_id=? AND product_id=?;",
                        [
                            sku,
                            self._scaled_amount(unit_cost),
                            self._scaled_amount(unit_price),
                            organization_id,
                            product_id,
                        ],
                    )
                    self._execute(
                        "DELETE FROM product_barcodes "
                        "WHERE organization_id=? AND product_variant_id=?;",
                        [organization_id, product_id],
                    )
                    if barcode:
                        self._execute(
                            "INSERT INTO product_barcodes "
                            "(organization_id, product_variant_id, barcode, "
                            "barcode_type, is_primary) "
                            "VALUES (?, ?, ?, ?, TRUE);",
                            [
                                organization_id,
                                product_id,
                                barcode,
                                "unknown",
                            ],
                        )
                    self.record_audit_event(
                        organization_id,
                        performed_by,
                        "product.updated",
                        "product",
                        product_id,
                        after={"sku": sku, "name": name},
                    )
                    self._execute("COMMIT;")
                except Exception:
                    if self._in_transaction():
                        self._execute("ROLLBACK;")
                    raise
        except (QueryError, RemoteQueryError) as exc:
            if "Duplicate primary key or unique value" in str(exc):
                raise DuplicateSKU("A product with this SKU already exists") from exc
            raise
        return next(
            product for product in self.list_products(organization_id)
            if product["id"] == product_id
        )

    def set_product_status(
        self,
        product_id,
        active,
        organization_id,
        updated_by=None,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                product = self._execute(
                    "SELECT sku, name, is_active FROM products "
                    "WHERE id=? AND organization_id=?;",
                    [product_id, organization_id],
                ).rows
                if not product:
                    raise ProductNotFound(
                        f"Product {product_id} does not exist"
                    )
                self._execute(
                    "UPDATE products SET is_active=? "
                    "WHERE id=? AND organization_id=?;",
                    [active, product_id, organization_id],
                )
                self._execute(
                    "UPDATE product_variants SET is_active=? "
                    "WHERE organization_id=? AND product_id=?;",
                    [active, organization_id, product_id],
                )
                self.record_audit_event(
                    organization_id,
                    updated_by,
                    "product.status_updated",
                    "product",
                    product_id,
                    before={"is_active": product[0][2]},
                    after={
                        "is_active": active,
                        "sku": product[0][0],
                        "name": product[0][1],
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            product
            for product in self.list_products(organization_id)
            if product["id"] == product_id
        )

    def list_orders(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            orders = self._execute(
                "SELECT id, customer_name, total, status, created_at "
                "FROM orders WHERE organization_id=? ORDER BY id DESC;",
                [organization_id],
            ).rows
            result = []
            for order in orders:
                items = self._execute(
                    "SELECT p.name, oi.quantity, oi.unit_price "
                    "FROM order_items oi "
                    "JOIN products p ON oi.product_id=p.id "
                    "WHERE oi.order_id=? AND oi.organization_id=?;",
                    [order[0], organization_id],
                ).rows
                result.append(
                    {
                        "id": order[0],
                        "customer_name": order[1],
                        "total": order[2],
                        "status": order[3],
                        "created_at": order[4],
                        "items": [
                            {
                                "product_name": item[0],
                                "quantity": item[1],
                                "unit_price": item[2],
                            }
                            for item in items
                        ],
                    }
                )
        return result

    def create_order(
        self,
        customer_name,
        requested_items,
        organization_id=None,
        performed_by=None,
        idempotency_key=None,
    ):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        quantities = {}
        for item in requested_items:
            product_id = item["product_id"]
            quantities[product_id] = (
                quantities.get(product_id, 0) + item["quantity"]
            )
        idempotency_payload = json.dumps(
            {
                "customer_name": customer_name.strip(),
                "items": [
                    {"product_id": product_id, "quantity": quantity}
                    for product_id, quantity in sorted(quantities.items())
                ],
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        with self.lock:
            if idempotency_key:
                previous = self._execute(
                    "SELECT id, idempotency_payload FROM orders "
                    "WHERE organization_id=? AND idempotency_key=?;",
                    [organization_id, idempotency_key],
                ).rows
                if previous:
                    if previous[0][1] != idempotency_payload:
                        raise InventoryError(
                            "Idempotency key was already used for a different order"
                        )
                    return next(
                        order
                        for order in self.list_orders(organization_id)
                        if order["id"] == previous[0][0]
                    )
            self._execute("BEGIN;")
            try:
                products = {}
                total = 0.0
                for product_id, quantity in quantities.items():
                    rows = self._execute(
                        "SELECT id, name, unit_price, is_active "
                        "FROM products WHERE id=? AND organization_id=?;",
                        [product_id, organization_id],
                    ).rows
                    if not rows:
                        raise ProductNotFound(
                            f"Product {product_id} does not exist"
                        )
                    product = rows[0]
                    if not product[3]:
                        raise ProductNotFound(
                            f"Product {product[1]} is inactive"
                        )
                    balances = self._execute(
                        "SELECT id, on_hand_quantity, reserved_quantity, "
                        "on_hand_scaled "
                        "FROM inventory_balances "
                        "WHERE product_id=? AND location_id=? "
                        "AND organization_id=?;",
                        [
                            product_id,
                            defaults["location_id"],
                            organization_id,
                        ],
                    ).rows
                    if not balances:
                        raise InsufficientStock(
                            f"No stock balance exists for {product[1]}"
                        )
                    balance = balances[0]
                    available = balance[1] - balance[2]
                    if available < quantity:
                        raise InsufficientStock(
                            f"Not enough stock for {product[1]}"
                        )
                    products[product_id] = (product, balance)
                    total += product[2] * quantity

                self._execute(
                    "INSERT INTO orders "
                    "(organization_id, customer_name, total, status, "
                    "location_id, idempotency_key, idempotency_payload) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        customer_name.strip(),
                        round(total, 2),
                        "placed",
                        defaults["location_id"],
                        idempotency_key,
                        idempotency_payload if idempotency_key else None,
                    ],
                )
                order_id = self._execute(
                    "SELECT id FROM orders WHERE organization_id=? "
                    "ORDER BY id DESC LIMIT 1;",
                    [organization_id],
                ).rows[0][0]
                sales_order_number = f"SO-{order_id:06d}"
                self._execute(
                    "INSERT INTO sales_orders "
                    "(organization_id, customer_id, customer_name, "
                    "warehouse_id, order_number, status, subtotal_scaled, "
                    "total_scaled) VALUES (?, NULL, ?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        customer_name,
                        defaults["warehouse_id"],
                        sales_order_number,
                        "fulfilled",
                        self._scaled_amount(total),
                        self._scaled_amount(total),
                    ],
                )
                sales_order_id = self._execute(
                    "SELECT id FROM sales_orders "
                    "WHERE organization_id=? AND order_number=?;",
                    [organization_id, sales_order_number],
                ).rows[0][0]

                for product_id, quantity in quantities.items():
                    product, balance = products[product_id]
                    self._execute(
                        "INSERT INTO order_items "
                        "(organization_id, order_id, product_id, quantity, "
                        "unit_price) VALUES (?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            order_id,
                            product_id,
                            quantity,
                            product[2],
                        ],
                    )
                    quantity_scaled = quantity * 10000
                    unit_price_scaled = self._scaled_amount(product[2])
                    self._execute(
                        "INSERT INTO sales_order_items "
                        "(organization_id, sales_order_id, product_variant_id, "
                        "ordered_quantity_scaled, fulfilled_quantity_scaled, "
                        "unit_price_scaled, line_total_scaled) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            sales_order_id,
                            product_id,
                            quantity_scaled,
                            quantity_scaled,
                            unit_price_scaled,
                            quantity * unit_price_scaled,
                        ],
                    )
                    self._execute(
                        "UPDATE inventory_balances SET on_hand_quantity=?, "
                        "on_hand_scaled=? WHERE id=?;",
                        [
                            balance[1] - quantity,
                            balance[3] - quantity_scaled,
                            balance[0],
                        ],
                    )
                    self._execute(
                        "UPDATE inventory_stock_buckets "
                        "SET quantity_on_hand_scaled=? "
                        "WHERE organization_id=? AND product_variant_id=? "
                        "AND warehouse_location_id=? AND tracking_key=?;",
                        [
                            balance[3] - quantity_scaled,
                            organization_id,
                            product_id,
                            defaults["warehouse_location_id"],
                            "UNTRACKED",
                        ],
                    )
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(organization_id, product_id, product_variant_id, "
                        "location_id, source_location_id, movement_type, "
                        "quantity_change, quantity_scaled, reason, "
                        "reference_type, reference_id, performed_by) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            product_id,
                            product_id,
                            defaults["location_id"],
                            defaults["warehouse_location_id"],
                            "sale",
                            -quantity,
                            -quantity_scaled,
                            f"Order #{order_id}",
                            "order",
                            order_id,
                            performed_by,
                        ],
                    )
                self.record_audit_event(
                    organization_id,
                    performed_by,
                    "order.created",
                    "order",
                    order_id,
                    after={"status": "fulfilled", "total": total},
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

        return next(
            order for order in self.list_orders(organization_id)
            if order["id"] == order_id
        )

    def adjust_stock(
        self,
        product_id,
        quantity_change,
        reason,
        organization_id=None,
        performed_by=None,
        idempotency_key=None,
    ):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        with self.lock:
            if idempotency_key:
                previous = self._execute(
                    "SELECT product_id, quantity_change, reason "
                    "FROM inventory_movements "
                    "WHERE organization_id=? AND idempotency_key=?;",
                    [organization_id, idempotency_key],
                ).rows
                if previous:
                    if tuple(previous[0]) != (
                        product_id,
                        quantity_change,
                        reason,
                    ):
                        raise InventoryError(
                            "Idempotency key was already used for a different adjustment"
                        )
                    return next(
                        item
                        for item in self.list_products(organization_id)
                        if item["id"] == product_id
                    )
            self._execute("BEGIN;")
            try:
                result = self._execute(
                    "SELECT id, sku, name, unit_price, is_active "
                    "FROM products WHERE id=? AND organization_id=?;",
                    [product_id, organization_id],
                )
                if not result.rows:
                    raise ProductNotFound(f"Product {product_id} does not exist")
                product = result.rows[0]
                balances = self._execute(
                    "SELECT id, on_hand_quantity, on_hand_scaled "
                    "FROM inventory_balances "
                    "WHERE product_id=? AND location_id=? "
                    "AND organization_id=?;",
                    [
                        product_id,
                        defaults["location_id"],
                        organization_id,
                    ],
                ).rows
                if not balances:
                    raise ProductNotFound(
                        f"Stock balance for product {product_id} does not exist"
                    )
                balance = balances[0]
                new_quantity = balance[1] + quantity_change
                if new_quantity < 0:
                    raise InsufficientStock(
                        f"Adjustment would make stock for {product[2]} negative"
                    )
                self._execute(
                    "UPDATE inventory_balances SET on_hand_quantity=?, "
                    "on_hand_scaled=? WHERE id=?;",
                    [
                        new_quantity,
                        balance[2] + quantity_change * 10000,
                        balance[0],
                    ],
                )
                self._execute(
                    "UPDATE inventory_stock_buckets "
                    "SET quantity_on_hand_scaled=? "
                    "WHERE organization_id=? AND product_variant_id=? "
                    "AND warehouse_location_id=? AND tracking_key=?;",
                    [
                        balance[2] + quantity_change * 10000,
                        organization_id,
                        product_id,
                        defaults["warehouse_location_id"],
                        "UNTRACKED",
                    ],
                )
                self._execute(
                    "INSERT INTO inventory_movements "
                    "(organization_id, product_id, product_variant_id, "
                    "location_id, source_location_id, destination_location_id, "
                    "movement_type, quantity_change, quantity_scaled, reason, "
                    "reference_type, performed_by, idempotency_key) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        product_id,
                        product_id,
                        defaults["location_id"],
                        defaults["warehouse_location_id"]
                        if quantity_change < 0
                        else None,
                        defaults["warehouse_location_id"]
                        if quantity_change > 0
                        else None,
                        "adjustment",
                        quantity_change,
                        quantity_change * 10000,
                        reason,
                        "manual",
                        performed_by,
                        idempotency_key,
                    ],
                )
                self.record_audit_event(
                    organization_id,
                    performed_by,
                    "inventory.adjusted",
                    "product",
                    product_id,
                    before={"quantity": balance[1]},
                    after={
                        "quantity": new_quantity,
                        "quantity_change": quantity_change,
                        "reason": reason,
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            item for item in self.list_products(organization_id)
            if item["id"] == product_id
        )

    def list_stock_movements(
        self,
        limit=100,
        organization_id=None,
        product_id=None,
    ):
        organization_id = organization_id or self.default_organization_id
        limit = max(1, min(int(limit), 500))
        product_filter = " AND sm.product_id=?" if product_id is not None else ""
        parameters = [organization_id, organization_id]
        if product_id is not None:
            parameters.append(product_id)
        with self.lock:
            if product_id is not None and not self._execute(
                "SELECT id FROM products "
                "WHERE id=? AND organization_id=?;",
                [product_id, organization_id],
            ).rows:
                raise ProductNotFound(f"Product {product_id} does not exist")
            rows = self._execute(
                "SELECT sm.id, sm.product_id, p.name, sm.quantity_change, "
                "sm.reason, sm.created_at, sm.performed_by, "
                "u.name, u.email FROM inventory_movements sm "
                "JOIN products p ON sm.product_id=p.id "
                "LEFT JOIN users u ON sm.performed_by=u.id "
                "WHERE sm.organization_id=? AND p.organization_id=? "
                f"{product_filter} "
                f"ORDER BY sm.id DESC LIMIT {limit};",
                parameters,
            ).rows
        return [
            {
                "id": row[0],
                "product_id": row[1],
                "product_name": row[2],
                "quantity_change": row[3],
                "reason": row[4],
                "created_at": row[5],
                "performed_by": row[6],
                "actor_name": row[7] or "System",
                "actor_email": row[8] or "",
            }
            for row in rows
        ]

    def summary(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            products = self._execute(
                "SELECT id FROM products "
                "WHERE is_active=TRUE AND organization_id=?;",
                [organization_id],
            ).rows
            balances = self._execute(
                "SELECT on_hand_quantity, reserved_quantity, reorder_level "
                "FROM inventory_balances WHERE organization_id=?;",
                [organization_id],
            ).rows
            orders = self._execute(
                "SELECT COUNT(*), SUM(total) FROM orders "
                "WHERE organization_id=?;",
                [organization_id],
            ).rows[0]
        return {
            "product_count": len(products),
            "units_in_stock": sum(row[0] - row[1] for row in balances),
            "low_stock_count": sum(
                1 for row in balances
                if row[0] - row[1] <= row[2]
            ),
            "order_count": orders[0] or 0,
            "sales_total": orders[1] or 0,
        }

    def reconcile_inventory(self, organization_id=None):
        scope = " WHERE organization_id=?" if organization_id is not None else ""
        parameters = [organization_id] if organization_id is not None else []
        with self.lock:
            balances = self._execute(
                "SELECT organization_id, product_variant_id, "
                "warehouse_location_id, on_hand_scaled "
                "FROM inventory_balances" + scope + ";",
                parameters,
            ).rows
            buckets = self._execute(
                "SELECT organization_id, product_variant_id, "
                "warehouse_location_id, quantity_on_hand_scaled "
                "FROM inventory_stock_buckets" + scope + ";",
                parameters,
            ).rows
            movements = self._execute(
                "SELECT organization_id, product_variant_id, "
                "source_location_id, destination_location_id, "
                "quantity_change, quantity_scaled "
                "FROM inventory_movements" + scope + ";",
                parameters,
            ).rows

        balance_totals = {}
        for organization_id, variant_id, location_id, quantity in balances:
            key = (organization_id, variant_id, location_id)
            balance_totals[key] = balance_totals.get(key, 0) + (
                quantity or 0
            )

        bucket_totals = {}
        for organization_id, variant_id, location_id, quantity in buckets:
            key = (organization_id, variant_id, location_id)
            bucket_totals[key] = bucket_totals.get(key, 0) + (
                quantity or 0
            )

        ledger_totals = {}
        for (
            organization_id,
            variant_id,
            source_location_id,
            destination_location_id,
            quantity_change,
            quantity_scaled,
        ) in movements:
            quantity = (
                quantity_scaled
                if quantity_scaled is not None
                else quantity_change * 10000
            )
            if source_location_id is not None:
                key = (
                    organization_id,
                    variant_id,
                    source_location_id,
                )
                ledger_totals[key] = ledger_totals.get(key, 0) - abs(
                    quantity
                )
            if destination_location_id is not None:
                key = (
                    organization_id,
                    variant_id,
                    destination_location_id,
                )
                ledger_totals[key] = ledger_totals.get(key, 0) + abs(
                    quantity
                )
            if (
                source_location_id is None
                and destination_location_id is None
            ):
                continue

        keys = set(balance_totals) | set(bucket_totals) | set(ledger_totals)
        mismatches = []
        for key in sorted(keys):
            balance_quantity = balance_totals.get(key, 0)
            bucket_quantity = bucket_totals.get(key, 0)
            ledger_quantity = ledger_totals.get(key, 0)
            if (
                balance_quantity != bucket_quantity
                or balance_quantity != ledger_quantity
            ):
                organization_id, variant_id, location_id = key
                mismatches.append(
                    {
                        "organization_id": organization_id,
                        "product_variant_id": variant_id,
                        "warehouse_location_id": location_id,
                        "balance_scaled": balance_quantity,
                        "bucket_scaled": bucket_quantity,
                        "ledger_scaled": ledger_quantity,
                    }
                )
        return mismatches

    def create_stock_count(self, organization_id=None, started_by=None):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        session_key = secrets.token_urlsafe(24)
        with self.lock:
            self._execute("BEGIN;")
            try:
                self._execute(
                    "INSERT INTO stock_counts "
                    "(organization_id, warehouse_id, session_key, status, "
                    "started_by) VALUES (?, ?, ?, 'in_progress', ?);",
                    [
                        organization_id,
                        defaults["warehouse_id"],
                        session_key,
                        started_by,
                    ],
                )
                count_id = self._execute(
                    "SELECT id FROM stock_counts WHERE session_key=?;",
                    [session_key],
                ).rows[0][0]
                variants = self._execute(
                    "SELECT pv.id, p.id, p.name, pv.sku "
                    "FROM product_variants pv "
                    "JOIN products p ON p.id=pv.product_id "
                    "WHERE pv.organization_id=? AND pv.is_active=TRUE "
                    "AND p.organization_id=? AND p.is_active=TRUE "
                    "ORDER BY p.name;",
                    [organization_id, organization_id],
                ).rows
                balances = self._execute(
                    "SELECT product_variant_id, on_hand_quantity, "
                    "on_hand_scaled FROM inventory_balances "
                    "WHERE organization_id=? AND warehouse_location_id=?;",
                    [
                        organization_id,
                        defaults["warehouse_location_id"],
                    ],
                ).rows
                quantities = {
                    row[0]: (row[1], row[2])
                    for row in balances
                }
                for variant_id, _product_id, _name, _sku in variants:
                    on_hand_quantity, on_hand_scaled = quantities.get(
                        variant_id, (0, 0)
                    )
                    expected_quantity = (
                        on_hand_scaled
                        if on_hand_scaled is not None
                        else (on_hand_quantity or 0) * 10000
                    )
                    self._execute(
                        "INSERT INTO stock_count_items "
                        "(organization_id, stock_count_id, "
                        "product_variant_id, warehouse_location_id, "
                        "expected_quantity_scaled) "
                        "VALUES (?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            count_id,
                            variant_id,
                            defaults["warehouse_location_id"],
                            expected_quantity,
                        ],
                    )
                self.record_audit_event(
                    organization_id,
                    started_by,
                    "stock_count.started",
                    "stock_count",
                    count_id,
                    after={
                        "status": "in_progress",
                        "item_count": len(variants),
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return self.get_stock_count(count_id, organization_id)

    def list_stock_counts(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            count_rows = self._execute(
                "SELECT sc.id, sc.warehouse_id, w.name, sc.status, "
                "sc.started_by, sc.approved_by, sc.started_at, "
                "sc.submitted_at, sc.closed_at FROM stock_counts sc "
                "JOIN warehouses w ON w.id=sc.warehouse_id "
                "WHERE sc.organization_id=? AND w.organization_id=? "
                "ORDER BY sc.id DESC LIMIT 100;",
                [organization_id, organization_id],
            ).rows
            if count_rows:
                first_count_id = min(row[0] for row in count_rows)
                item_counts = self._execute(
                    "SELECT stock_count_id, COUNT(*), "
                    "COUNT(counted_quantity_scaled) FROM stock_count_items "
                    "WHERE organization_id=? AND stock_count_id>=? "
                    "GROUP BY stock_count_id;",
                    [organization_id, first_count_id],
                ).rows
                discrepancy_counts = self._execute(
                    "SELECT stock_count_id, COUNT(*) FROM stock_count_items "
                    "WHERE organization_id=? AND stock_count_id>=? "
                    "AND variance_scaled != 0 GROUP BY stock_count_id;",
                    [organization_id, first_count_id],
                ).rows
            else:
                item_counts = []
                discrepancy_counts = []
        items_by_count = {
            row[0]: (row[1], row[2])
            for row in item_counts
        }
        discrepancies_by_count = {
            row[0]: row[1]
            for row in discrepancy_counts
        }
        return [
            {
                "id": row[0],
                "warehouse_id": row[1],
                "warehouse_name": row[2],
                "status": row[3],
                "started_by": row[4],
                "approved_by": row[5],
                "started_at": row[6],
                "submitted_at": row[7],
                "closed_at": row[8],
                "item_count": items_by_count.get(row[0], (0, 0))[0],
                "counted_item_count": items_by_count.get(row[0], (0, 0))[1],
                "discrepancy_count": discrepancies_by_count.get(row[0], 0),
            }
            for row in count_rows
        ]

    def get_stock_count(self, stock_count_id, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            count = self._execute(
                "SELECT sc.id, sc.warehouse_id, w.name, sc.status, "
                "sc.started_by, sc.approved_by, sc.started_at, "
                "sc.submitted_at, sc.closed_at FROM stock_counts sc "
                "JOIN warehouses w ON w.id=sc.warehouse_id "
                "WHERE sc.id=? AND sc.organization_id=? "
                "AND w.organization_id=?;",
                [stock_count_id, organization_id, organization_id],
            ).rows
            if not count:
                raise StockCountNotFound(
                    f"Stock count {stock_count_id} does not exist"
                )
            item_rows = self._execute(
                "SELECT sci.id, pv.product_id, pv.id, p.name, pv.sku, "
                "p.barcode, pv.variant_name, wl.id, wl.name, "
                "sci.expected_quantity_scaled, "
                "sci.counted_quantity_scaled, sci.variance_scaled, "
                "sci.counted_by, sci.counted_at "
                "FROM stock_count_items sci "
                "JOIN product_variants pv ON pv.id=sci.product_variant_id "
                "JOIN products p ON p.id=pv.product_id "
                "JOIN warehouse_locations wl "
                "ON wl.id=sci.warehouse_location_id "
                "WHERE sci.stock_count_id=? AND sci.organization_id=? "
                "AND pv.organization_id=? AND p.organization_id=? "
                "AND wl.organization_id=? "
                "ORDER BY p.name;",
                [
                    stock_count_id,
                    organization_id,
                    organization_id,
                    organization_id,
                    organization_id,
                ],
            ).rows

        row = count[0]
        items = []
        for item in item_rows:
            expected_scaled = item[9] or 0
            counted_scaled = item[10]
            variance_scaled = (
                item[11]
                if item[11] is not None
                else (
                    counted_scaled - expected_scaled
                    if counted_scaled is not None
                    else None
                )
            )
            items.append(
                {
                    "id": item[0],
                    "product_id": item[1],
                    "product_variant_id": item[2],
                    "product_name": item[3],
                    "sku": item[4],
                    "barcode": item[5],
                    "variant_name": item[6],
                    "warehouse_location_id": item[7],
                    "warehouse_location_name": item[8],
                    "expected_quantity": expected_scaled / 10000,
                    "expected_quantity_scaled": expected_scaled,
                    "counted_quantity": (
                        counted_scaled / 10000
                        if counted_scaled is not None
                        else None
                    ),
                    "counted_quantity_scaled": counted_scaled,
                    "variance_quantity": (
                        variance_scaled / 10000
                        if variance_scaled is not None
                        else None
                    ),
                    "variance_scaled": variance_scaled,
                    "counted_by": item[12],
                    "counted_at": item[13],
                }
            )
        return {
            "id": row[0],
            "warehouse_id": row[1],
            "warehouse_name": row[2],
            "status": row[3],
            "started_by": row[4],
            "approved_by": row[5],
            "started_at": row[6],
            "submitted_at": row[7],
            "closed_at": row[8],
            "items": items,
        }

    def record_stock_count_item(
        self,
        stock_count_id,
        item_id,
        counted_quantity,
        organization_id=None,
        counted_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        counted_quantity_scaled = self._scaled_amount(counted_quantity)
        if counted_quantity_scaled < 0:
            raise InventoryError("Counted quantity must be a non-negative integer")
        with self.lock:
            self._execute("BEGIN;")
            try:
                count = self._execute(
                    "SELECT status FROM stock_counts "
                    "WHERE id=? AND organization_id=?;",
                    [stock_count_id, organization_id],
                ).rows
                if not count:
                    raise StockCountNotFound(
                        f"Stock count {stock_count_id} does not exist"
                    )
                if count[0][0] != "in_progress":
                    raise InvalidStockCount(
                        "Only in-progress stock counts can be edited"
                    )
                item = self._execute(
                    "SELECT expected_quantity_scaled, "
                    "counted_quantity_scaled FROM stock_count_items "
                    "WHERE id=? AND stock_count_id=? AND organization_id=?;",
                    [item_id, stock_count_id, organization_id],
                ).rows
                if not item:
                    raise InvalidStockCount(
                        f"Item {item_id} does not belong to this stock count"
                    )
                expected_scaled, previous_scaled = item[0]
                variance_scaled = (
                    counted_quantity_scaled - expected_scaled
                )
                counted_at = datetime.now(timezone.utc).isoformat()
                self._execute(
                    "UPDATE stock_count_items "
                    "SET counted_quantity_scaled=?, variance_scaled=?, "
                    "counted_by=?, counted_at=? "
                    "WHERE id=? AND stock_count_id=? AND organization_id=?;",
                    [
                        counted_quantity_scaled,
                        variance_scaled,
                        counted_by,
                        counted_at,
                        item_id,
                        stock_count_id,
                        organization_id,
                    ],
                )
                self.record_audit_event(
                    organization_id,
                    counted_by,
                    "stock_count.item_counted",
                    "stock_count_item",
                    item_id,
                    before={"counted_quantity_scaled": previous_scaled},
                    after={
                        "counted_quantity_scaled": counted_quantity_scaled,
                        "variance_scaled": variance_scaled,
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return self.get_stock_count(stock_count_id, organization_id)

    def submit_stock_count(self, stock_count_id, organization_id=None,
                           submitted_by=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            self._execute("BEGIN;")
            try:
                count = self._execute(
                    "SELECT status FROM stock_counts "
                    "WHERE id=? AND organization_id=?;",
                    [stock_count_id, organization_id],
                ).rows
                if not count:
                    raise StockCountNotFound(
                        f"Stock count {stock_count_id} does not exist"
                    )
                if count[0][0] == "submitted":
                    self._execute("COMMIT;")
                    return self.get_stock_count(
                        stock_count_id, organization_id
                    )
                if count[0][0] != "in_progress":
                    raise InvalidStockCount(
                        "Only in-progress stock counts can be submitted"
                    )
                items = self._execute(
                    "SELECT counted_quantity_scaled, variance_scaled "
                    "FROM stock_count_items WHERE stock_count_id=? "
                    "AND organization_id=?;",
                    [stock_count_id, organization_id],
                ).rows
                if any(item[0] is None for item in items):
                    raise InvalidStockCount(
                        "Count every item before submitting this stock count"
                    )
                submitted_at = datetime.now(timezone.utc).isoformat()
                self._execute(
                    "UPDATE stock_counts SET status='submitted', "
                    "submitted_at=? "
                    "WHERE id=? AND organization_id=? "
                    "AND status='in_progress';",
                    [
                        submitted_at,
                        stock_count_id,
                        organization_id,
                    ],
                )
                self.record_audit_event(
                    organization_id,
                    submitted_by,
                    "stock_count.submitted",
                    "stock_count",
                    stock_count_id,
                    before={"status": "in_progress"},
                    after={
                        "status": "submitted",
                        "item_count": len(items),
                        "discrepancy_count": sum(
                            1 for item in items if item[1] != 0
                        ),
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return self.get_stock_count(stock_count_id, organization_id)

    def list_categories(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            rows = self._execute(
                "SELECT id, name, description, parent_id, is_active "
                "FROM categories WHERE organization_id=? ORDER BY name;",
                [organization_id],
            ).rows
        names = {row[0]: row[1] for row in rows}
        return [
            {
                "id": row[0],
                "name": row[1],
                "description": row[2],
                "parent_id": row[3],
                "parent_name": names.get(row[3]),
                "is_active": row[4],
            }
            for row in rows
        ]

    def create_category(
        self,
        name,
        description=None,
        parent_id=None,
        organization_id=None,
        created_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        name = (name or "").strip()
        description = (description or "").strip() or None
        if not name:
            raise InventoryError("Category name cannot be empty")
        with self.lock:
            if parent_id is not None and not self._execute(
                "SELECT id FROM categories WHERE id=? AND organization_id=? "
                "AND is_active=TRUE;",
                [parent_id, organization_id],
            ).rows:
                raise InventoryError(
                    f"Active parent category {parent_id} does not exist"
                )
            try:
                self._execute(
                    "INSERT INTO categories "
                    "(organization_id, name, description, parent_id) "
                    "VALUES (?, ?, ?, ?);",
                    [organization_id, name, description, parent_id],
                )
            except (QueryError, RemoteQueryError) as exc:
                if "Duplicate primary key or unique value" in str(exc):
                    raise InventoryError(
                        f"Category '{name}' already exists"
                    ) from exc
                raise
            category_id = self._execute(
                "SELECT id FROM categories "
                "WHERE organization_id=? AND name=?;",
                [organization_id, name],
            ).rows[0][0]
            self.record_audit_event(
                organization_id,
                created_by,
                "category.created",
                "category",
                category_id,
                after={"name": name, "parent_id": parent_id},
            )
        return next(
            category for category in self.list_categories(organization_id)
            if category["id"] == category_id
        )

    def update_category(
        self,
        category_id,
        name,
        description=None,
        parent_id=None,
        organization_id=None,
        updated_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        name = (name or "").strip()
        description = (description or "").strip() or None
        if not name:
            raise InventoryError("Category name cannot be empty")

        with self.lock:
            self._execute("BEGIN;")
            try:
                rows = self._execute(
                    "SELECT id, name, description, parent_id, is_active "
                    "FROM categories WHERE organization_id=?;",
                    [organization_id],
                ).rows
                by_id = {
                    row[0]: {
                        "id": row[0],
                        "name": row[1],
                        "description": row[2],
                        "parent_id": row[3],
                        "is_active": row[4],
                    }
                    for row in rows
                }
                current = by_id.get(category_id)
                if not current:
                    raise CategoryNotFound(
                        f"Category {category_id} does not exist"
                    )
                if parent_id is not None:
                    parent = by_id.get(parent_id)
                    if not parent or (
                        not parent["is_active"] and parent_id != current["parent_id"]
                    ):
                        raise InventoryError(
                            f"Active parent category {parent_id} does not exist"
                        )
                    ancestor_id = parent_id
                    visited = set()
                    while ancestor_id is not None:
                        if ancestor_id == category_id:
                            raise InventoryError(
                                "A category cannot be its own descendant"
                            )
                        if ancestor_id in visited:
                            raise InventoryError(
                                "The category hierarchy contains a cycle"
                            )
                        visited.add(ancestor_id)
                        ancestor = by_id.get(ancestor_id)
                        ancestor_id = ancestor["parent_id"] if ancestor else None
                try:
                    self._execute(
                        "UPDATE categories SET name=?, description=?, parent_id=? "
                        "WHERE id=? AND organization_id=?;",
                        [name, description, parent_id, category_id, organization_id],
                    )
                except (QueryError, RemoteQueryError) as exc:
                    if "Duplicate primary key or unique value" in str(exc):
                        raise InventoryError(
                            f"Category '{name}' already exists"
                        ) from exc
                    raise
                self.record_audit_event(
                    organization_id,
                    updated_by,
                    "category.updated",
                    "category",
                    category_id,
                    before={
                        "name": current["name"],
                        "description": current["description"],
                        "parent_id": current["parent_id"],
                    },
                    after={
                        "name": name,
                        "description": description,
                        "parent_id": parent_id,
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            category for category in self.list_categories(organization_id)
            if category["id"] == category_id
        )

    def set_category_status(
        self,
        category_id,
        active,
        organization_id=None,
        updated_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            self._execute("BEGIN;")
            try:
                rows = self._execute(
                    "SELECT id, name, is_active, parent_id FROM categories "
                    "WHERE id=? AND organization_id=?;",
                    [category_id, organization_id],
                ).rows
                if not rows:
                    raise CategoryNotFound(f"Category {category_id} does not exist")
                current = rows[0]
                if active and not current[2] and current[3] is not None:
                    parent = self._execute(
                        "SELECT id FROM categories WHERE id=? "
                        "AND organization_id=? AND is_active=TRUE;",
                        [current[3], organization_id],
                    ).rows
                    if not parent:
                        raise InventoryError(
                            "Reactivate the parent category first"
                        )
                if not active and current[2]:
                    children = self._execute(
                        "SELECT id FROM categories WHERE organization_id=? "
                        "AND parent_id=? AND is_active=TRUE;",
                        [organization_id, category_id],
                    ).rows
                    if children:
                        raise InventoryError(
                            "Deactivate active child categories first"
                        )
                self._execute(
                    "UPDATE categories SET is_active=? "
                    "WHERE id=? AND organization_id=?;",
                    [active, category_id, organization_id],
                )
                if bool(current[2]) != bool(active):
                    self.record_audit_event(
                        organization_id,
                        updated_by,
                        "category.activated" if active else "category.deactivated",
                        "category",
                        category_id,
                        before={"name": current[1], "is_active": current[2]},
                        after={"name": current[1], "is_active": active},
                    )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            category for category in self.list_categories(organization_id)
            if category["id"] == category_id
        )

    def list_suppliers(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            rows = self._execute(
                "SELECT id, name, contact_name, email, phone, address, "
                "is_active FROM suppliers "
                "WHERE organization_id=? ORDER BY name;",
                [organization_id],
            ).rows
        return [
            {
                "id": row[0],
                "name": row[1],
                "contact_name": row[2],
                "email": row[3],
                "phone": row[4],
                "address": row[5],
                "is_active": row[6],
            }
            for row in rows
        ]

    def create_supplier(
        self,
        name,
        contact_name=None,
        email=None,
        phone=None,
        address=None,
        organization_id=None,
        performed_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            self._execute("BEGIN;")
            try:
                self._execute(
                    "INSERT INTO suppliers "
                    "(organization_id, name, contact_name, email, phone, address) "
                    "VALUES (?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        name,
                        contact_name,
                        email,
                        phone,
                        address,
                    ],
                )
                supplier_id = self._execute(
                    "SELECT id FROM suppliers WHERE organization_id=? "
                    "ORDER BY id DESC LIMIT 1;",
                    [organization_id],
                ).rows[0][0]
                self.record_audit_event(
                    organization_id,
                    performed_by,
                    "supplier.created",
                    "supplier",
                    supplier_id,
                    after={"name": name, "email": email},
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            supplier for supplier in self.list_suppliers(organization_id)
            if supplier["id"] == supplier_id
        )

    def list_locations(self, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            rows = self._execute(
                "SELECT id, code, name, address, is_active "
                "FROM locations WHERE organization_id=? ORDER BY name;",
                [organization_id],
            ).rows
        return [
            {
                "id": row[0],
                "code": row[1],
                "name": row[2],
                "address": row[3],
                "is_active": row[4],
            }
            for row in rows
        ]

    def _warehouse_location_for(self, location_id, organization_id=None):
        organization_id = organization_id or self.default_organization_id
        location = self._execute(
            "SELECT code FROM locations WHERE id=? AND organization_id=?;",
            [location_id, organization_id],
        ).rows
        if not location:
            raise InventoryError(f"Location {location_id} does not exist")
        mapped = self._execute(
            "SELECT id FROM warehouse_locations "
            "WHERE organization_id=? AND warehouse_id=? AND code=?;",
            [
                organization_id,
                self._organization_defaults(organization_id)["warehouse_id"],
                location[0][0],
            ],
        ).rows
        if not mapped:
            raise InventoryError(
                f"Location {location_id} has no warehouse location mapping"
            )
        return mapped[0][0]

    def create_purchase_order(
        self,
        supplier_id,
        requested_items,
        location_id=None,
        expected_at=None,
        organization_id=None,
        created_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        defaults = self._organization_defaults(organization_id)
        with self.lock:
            self._execute("BEGIN;")
            try:
                if not self._execute(
                    "SELECT id FROM suppliers WHERE id=? "
                    "AND organization_id=? AND is_active=TRUE;",
                    [supplier_id, organization_id],
                ).rows:
                    raise SupplierNotFound(
                        f"Supplier {supplier_id} does not exist or is inactive"
                    )
                target_location = (
                    location_id
                    if location_id is not None
                    else defaults["location_id"]
                )
                if not self._execute(
                    "SELECT id FROM locations "
                    "WHERE id=? AND organization_id=? AND is_active=TRUE;",
                    [target_location, organization_id],
                ).rows:
                    raise InventoryError(
                        f"Location {target_location} does not exist or is inactive"
                    )

                quantities = {}
                for item in requested_items:
                    product_id = item["product_id"]
                    quantity = item["quantity"]
                    if quantity <= 0 or item["unit_cost"] < 0:
                        raise InventoryError(
                            "Purchase quantities must be positive and costs "
                            "cannot be negative"
                        )
                    if product_id in quantities:
                        raise InventoryError(
                            "A product may appear only once in a purchase order"
                        )
                    product = self._execute(
                        "SELECT id FROM products "
                        "WHERE id=? AND organization_id=? "
                        "AND is_active=TRUE;",
                        [product_id, organization_id],
                    ).rows
                    if not product:
                        raise ProductNotFound(
                            f"Product {product_id} does not exist or is inactive"
                        )
                    quantities[product_id] = (
                        quantity,
                        item["unit_cost"],
                    )
                if not quantities:
                    raise InventoryError(
                        "A purchase order must contain at least one product"
                    )

                warehouse_location_id = self._warehouse_location_for(
                    target_location,
                    organization_id,
                )
                total_scaled = sum(
                    quantity * self._scaled_amount(unit_cost)
                    for quantity, unit_cost in quantities.values()
                )
                self._execute(
                    "INSERT INTO purchase_orders "
                    "(organization_id, supplier_id, location_id, status, "
                    "expected_at, subtotal_scaled, total_scaled, created_by) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        supplier_id,
                        target_location,
                        "open",
                        expected_at,
                        total_scaled,
                        total_scaled,
                        created_by,
                    ],
                )
                purchase_order_id = self._execute(
                    "SELECT id FROM purchase_orders "
                    "WHERE organization_id=? "
                    "ORDER BY id DESC LIMIT 1;",
                    [organization_id],
                ).rows[0][0]
                po_number = f"PO-{purchase_order_id:06d}"
                self._execute(
                    "UPDATE purchase_orders SET po_number=? WHERE id=?;",
                    [po_number, purchase_order_id],
                )
                for product_id, (quantity, unit_cost) in quantities.items():
                    self._execute(
                        "INSERT INTO purchase_order_items "
                        "(organization_id, purchase_order_id, product_id, "
                        "product_variant_id, quantity_ordered, "
                        "quantity_received, unit_cost, ordered_quantity_scaled, "
                        "received_quantity_scaled, unit_cost_scaled) "
                        "VALUES (?, ?, ?, ?, ?, 0, ?, ?, 0, ?);",
                        [
                            organization_id,
                            purchase_order_id,
                            product_id,
                            product_id,
                            quantity,
                            unit_cost,
                            quantity * 10000,
                            self._scaled_amount(unit_cost),
                        ],
                    )
                    balance = self._execute(
                        "SELECT id, on_order_scaled FROM inventory_balances "
                        "WHERE product_id=? AND location_id=? "
                        "AND organization_id=?;",
                        [product_id, target_location, organization_id],
                    ).rows
                    if balance:
                        self._execute(
                            "UPDATE inventory_balances SET on_order_scaled=? "
                            "WHERE id=?;",
                            [
                                (balance[0][1] or 0) + quantity * 10000,
                                balance[0][0],
                            ],
                        )
                    else:
                        product_balance = self._execute(
                            "SELECT reorder_level FROM inventory_balances "
                            "WHERE product_id=? AND organization_id=? LIMIT 1;",
                            [product_id, organization_id],
                        ).rows
                        reorder_level = (
                            product_balance[0][0] if product_balance else 5
                        )
                        self._execute(
                            "INSERT INTO inventory_balances "
                            "(organization_id, product_id, product_variant_id, "
                            "location_id, warehouse_location_id, "
                            "on_hand_quantity, reserved_quantity, reorder_level, "
                            "on_hand_scaled, reserved_scaled, damaged_scaled, "
                            "on_order_scaled) "
                            "VALUES (?, ?, ?, ?, ?, 0, 0, ?, 0, 0, 0, ?);",
                            [
                                organization_id,
                                product_id,
                                product_id,
                                target_location,
                                warehouse_location_id,
                                reorder_level,
                                quantity * 10000,
                            ],
                        )
                    bucket = self._execute(
                        "SELECT id, quantity_on_order_scaled "
                        "FROM inventory_stock_buckets "
                        "WHERE organization_id=? AND product_variant_id=? "
                        "AND warehouse_location_id=? AND tracking_key=?;",
                        [
                            organization_id,
                            product_id,
                            warehouse_location_id,
                            "UNTRACKED",
                        ],
                    ).rows
                    if bucket:
                        self._execute(
                            "UPDATE inventory_stock_buckets "
                            "SET quantity_on_order_scaled=? WHERE id=?;",
                            [
                                bucket[0][1] + quantity * 10000,
                                bucket[0][0],
                            ],
                        )
                    else:
                        self._execute(
                            "INSERT INTO inventory_stock_buckets "
                            "(organization_id, product_variant_id, "
                            "warehouse_location_id, tracking_key, "
                            "quantity_on_order_scaled) VALUES (?, ?, ?, ?, ?);",
                            [
                                organization_id,
                                product_id,
                                warehouse_location_id,
                                "UNTRACKED",
                                quantity * 10000,
                            ],
                        )
                    association = self._execute(
                        "SELECT id FROM product_suppliers "
                        "WHERE product_id=? AND supplier_id=? "
                        "AND organization_id=?;",
                        [product_id, supplier_id, organization_id],
                    ).rows
                    if not association:
                        self._execute(
                            "INSERT INTO product_suppliers "
                            "(organization_id, product_id, supplier_id, "
                            "unit_cost) VALUES (?, ?, ?, ?);",
                            [
                                organization_id,
                                product_id,
                                supplier_id,
                                unit_cost,
                            ],
                        )
                self.record_audit_event(
                    organization_id,
                    created_by,
                    "purchase_order.created",
                    "purchase_order",
                    purchase_order_id,
                    after={
                        "status": "ordered",
                        "supplier_id": supplier_id,
                        "item_count": len(quantities),
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            order for order in self.list_purchase_orders(organization_id)
            if order["id"] == purchase_order_id
        )

    def list_purchase_orders(self, organization_id=None, purchase_order_id=None):
        organization_id = organization_id or self.default_organization_id
        order_filter = "AND po.id=? " if purchase_order_id is not None else ""
        parameters = [organization_id, organization_id, organization_id]
        if purchase_order_id is not None:
            parameters.append(purchase_order_id)
        with self.lock:
            orders = self._execute(
                "SELECT po.id, po.po_number, po.supplier_id, s.name, "
                "po.location_id, l.name, po.status, po.expected_at, "
                "po.created_at, po.received_at, s.contact_name, s.email, "
                "s.phone, s.address, po.subtotal_scaled, po.tax_scaled, "
                "po.total_scaled, l.address "
                "FROM purchase_orders po "
                "JOIN suppliers s ON po.supplier_id=s.id "
                "JOIN locations l ON po.location_id=l.id "
                "WHERE po.organization_id=? AND s.organization_id=? "
                "AND l.organization_id=? "
                + order_filter
                + "ORDER BY po.id DESC;",
                parameters,
            ).rows
            organization = self._execute(
                "SELECT name, currency FROM organizations WHERE id=?;",
                [organization_id],
            ).rows
            result = []
            for order in orders:
                items = self._execute(
                    "SELECT poi.id, poi.product_id, p.name, p.sku, "
                    "poi.quantity_ordered, poi.quantity_received, poi.unit_cost "
                    "FROM purchase_order_items poi "
                    "JOIN products p ON poi.product_id=p.id "
                    "WHERE poi.purchase_order_id=? "
                    "AND poi.organization_id=? AND p.organization_id=?;",
                    [order[0], organization_id, organization_id],
                ).rows
                result.append(
                    {
                        "id": order[0],
                        "po_number": order[1],
                        "supplier_id": order[2],
                        "supplier_name": order[3],
                        "location_id": order[4],
                        "location_name": order[5],
                        "status": order[6],
                        "expected_at": order[7],
                        "created_at": order[8],
                        "received_at": order[9],
                        "supplier_contact_name": order[10],
                        "supplier_email": order[11],
                        "supplier_phone": order[12],
                        "supplier_address": order[13],
                        "subtotal": (order[14] or 0) / 10000,
                        "tax": (order[15] or 0) / 10000,
                        "total": (order[16] or 0) / 10000,
                        "location_address": order[17],
                        "organization_name": organization[0][0] if organization else "",
                        "currency": organization[0][1] if organization else "INR",
                        "items": [
                            {
                                "id": item[0],
                                "product_id": item[1],
                                "product_name": item[2],
                                "sku": item[3],
                                "quantity_ordered": item[4],
                                "quantity_received": item[5],
                                "unit_cost": item[6],
                                "line_total": item[4] * item[6],
                            }
                            for item in items
                        ],
                    }
                )
        return result

    def get_purchase_order(self, purchase_order_id, organization_id):
        orders = self.list_purchase_orders(
            organization_id=organization_id,
            purchase_order_id=purchase_order_id,
        )
        if not orders:
            raise PurchaseOrderNotFound(
                f"Purchase order {purchase_order_id} does not exist"
            )
        return orders[0]

    def receive_purchase_order(
        self,
        purchase_order_id,
        received_items,
        organization_id=None,
        received_by=None,
    ):
        organization_id = organization_id or self.default_organization_id
        with self.lock:
            self._execute("BEGIN;")
            try:
                order = self._execute(
                    "SELECT id, po_number, location_id, status "
                    "FROM purchase_orders "
                    "WHERE id=? AND organization_id=?;",
                    [purchase_order_id, organization_id],
                ).rows
                if not order:
                    raise PurchaseOrderNotFound(
                        f"Purchase order {purchase_order_id} does not exist"
                    )
                if order[0][3] in ("received", "cancelled"):
                    raise InvalidReceipt(
                        f"Purchase order {order[0][1]} cannot receive items "
                        f"while {order[0][3]}"
                    )
                if not received_items:
                    raise InvalidReceipt(
                        "Provide at least one purchase-order item to receive"
                    )
                previous_receipts = self._execute(
                    "SELECT id FROM purchase_receipts "
                    "WHERE organization_id=? AND purchase_order_id=?;",
                    [organization_id, purchase_order_id],
                ).rows
                receipt_number = (
                    f"{order[0][1]}-R{len(previous_receipts) + 1:02d}"
                )
                warehouse_location_id = self._warehouse_location_for(
                    order[0][2],
                    organization_id,
                )
                self._execute(
                    "INSERT INTO purchase_receipts "
                    "(organization_id, purchase_order_id, receipt_number, "
                    "status) VALUES (?, ?, ?, ?);",
                    [
                        organization_id,
                        purchase_order_id,
                        receipt_number,
                        "posted",
                    ],
                )
                receipt_id = self._execute(
                    "SELECT id FROM purchase_receipts "
                    "WHERE organization_id=? AND receipt_number=?;",
                    [organization_id, receipt_number],
                ).rows[0][0]
                seen_item_ids = set()
                for received in received_items:
                    item_id = received["item_id"]
                    quantity = received["quantity"]
                    if item_id in seen_item_ids or quantity <= 0:
                        raise InvalidReceipt(
                            "Each receipt needs unique items and positive quantities"
                        )
                    seen_item_ids.add(item_id)
                    item = self._execute(
                        "SELECT id, product_id, quantity_ordered, "
                        "quantity_received, product_variant_id, unit_cost, "
                        "unit_cost_scaled FROM purchase_order_items "
                        "WHERE id=? AND purchase_order_id=? "
                        "AND organization_id=?;",
                        [item_id, purchase_order_id, organization_id],
                    ).rows
                    if not item:
                        raise InvalidReceipt(
                            f"Item {item_id} is not part of this purchase order"
                        )
                    item = item[0]
                    remaining = item[2] - item[3]
                    if quantity > remaining:
                        raise InvalidReceipt(
                            f"Cannot receive {quantity}; item {item_id} has "
                            f"only {remaining} remaining"
                        )
                    self._execute(
                        "UPDATE purchase_order_items SET quantity_received=?, "
                        "received_quantity_scaled=? WHERE id=? "
                        "AND organization_id=?;",
                        [
                            item[3] + quantity,
                            (item[3] + quantity) * 10000,
                            item_id,
                            organization_id,
                        ],
                    )
                    quantity_scaled = quantity * 10000
                    variant_id = item[4] or item[1]
                    unit_cost_scaled = (
                        item[6]
                        if item[6] is not None
                        else self._scaled_amount(item[5])
                    )
                    balance = self._execute(
                        "SELECT id, on_hand_quantity, on_hand_scaled, "
                        "on_order_scaled FROM inventory_balances "
                        "WHERE product_id=? AND location_id=? "
                        "AND organization_id=?;",
                        [item[1], order[0][2], organization_id],
                    ).rows
                    if balance:
                        self._execute(
                            "UPDATE inventory_balances SET on_hand_quantity=?, "
                            "on_hand_scaled=?, on_order_scaled=? WHERE id=?;",
                            [
                                balance[0][1] + quantity,
                                (balance[0][2] or 0) + quantity_scaled,
                                max(
                                    0,
                                    (balance[0][3] or 0) - quantity_scaled,
                                ),
                                balance[0][0],
                            ],
                        )
                    else:
                        self._execute(
                            "INSERT INTO inventory_balances "
                            "(organization_id, product_id, product_variant_id, "
                            "location_id, warehouse_location_id, "
                            "on_hand_quantity, reserved_quantity, reorder_level, "
                            "on_hand_scaled, reserved_scaled, damaged_scaled, "
                            "on_order_scaled) "
                            "VALUES (?, ?, ?, ?, ?, ?, 0, 5, ?, 0, 0, 0);",
                            [
                                organization_id,
                                item[1],
                                variant_id,
                                order[0][2],
                                warehouse_location_id,
                                quantity,
                                quantity_scaled,
                            ],
                        )
                    bucket = self._execute(
                        "SELECT id, quantity_on_hand_scaled, "
                        "quantity_on_order_scaled FROM inventory_stock_buckets "
                        "WHERE organization_id=? AND product_variant_id=? "
                        "AND warehouse_location_id=? AND tracking_key=?;",
                        [
                            organization_id,
                            variant_id,
                            warehouse_location_id,
                            "UNTRACKED",
                        ],
                    ).rows
                    if bucket:
                        self._execute(
                            "UPDATE inventory_stock_buckets SET "
                            "quantity_on_hand_scaled=?, "
                            "quantity_on_order_scaled=? WHERE id=?;",
                            [
                                bucket[0][1] + quantity_scaled,
                                max(
                                    0,
                                    bucket[0][2] - quantity_scaled,
                                ),
                                bucket[0][0],
                            ],
                        )
                    else:
                        self._execute(
                            "INSERT INTO inventory_stock_buckets "
                            "(organization_id, product_variant_id, "
                            "warehouse_location_id, tracking_key, "
                            "quantity_on_hand_scaled) VALUES (?, ?, ?, ?, ?);",
                            [
                                organization_id,
                                variant_id,
                                warehouse_location_id,
                                "UNTRACKED",
                                quantity_scaled,
                            ],
                        )
                    self._execute(
                        "INSERT INTO purchase_receipt_items "
                        "(organization_id, receipt_id, purchase_order_item_id, "
                        "product_variant_id, received_quantity_scaled, "
                        "accepted_quantity_scaled, rejected_quantity_scaled, "
                        "warehouse_location_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, 0, ?);",
                        [
                            organization_id,
                            receipt_id,
                            item_id,
                            variant_id,
                            quantity_scaled,
                            quantity_scaled,
                            warehouse_location_id,
                        ],
                    )
                    self._execute(
                        "INSERT INTO inventory_cost_layers "
                        "(organization_id, product_variant_id, "
                        "warehouse_location_id, quantity_remaining_scaled, "
                        "unit_cost_scaled, reference_type, reference_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            variant_id,
                            warehouse_location_id,
                            quantity_scaled,
                            unit_cost_scaled,
                            "purchase_order",
                            purchase_order_id,
                        ],
                    )
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(organization_id, product_id, product_variant_id, "
                        "location_id, destination_location_id, movement_type, "
                        "quantity_change, quantity_scaled, unit_cost_scaled, "
                        "reason, reference_type, reference_id, performed_by) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);",
                        [
                            organization_id,
                            item[1],
                            variant_id,
                            order[0][2],
                            warehouse_location_id,
                            "purchase_receipt",
                            quantity,
                            quantity_scaled,
                            unit_cost_scaled,
                            f"Receipt for {order[0][1]}",
                            "purchase_order",
                            purchase_order_id,
                            received_by,
                        ],
                    )
                remaining_items = self._execute(
                    "SELECT id, quantity_ordered, quantity_received "
                    "FROM purchase_order_items "
                    "WHERE purchase_order_id=? AND organization_id=?;",
                    [purchase_order_id, organization_id],
                ).rows
                if any(item[2] < item[1] for item in remaining_items):
                    status = "partially_received"
                else:
                    status = "received"
                if status == "received":
                    self._execute(
                        "UPDATE purchase_orders SET status=?, received_at=? "
                        "WHERE id=? AND organization_id=?;",
                        [
                            status,
                            datetime.now(timezone.utc).isoformat(),
                            purchase_order_id,
                            organization_id,
                        ],
                    )
                else:
                    self._execute(
                        "UPDATE purchase_orders SET status=? "
                        "WHERE id=? AND organization_id=?;",
                        [status, purchase_order_id, organization_id],
                    )
                self.record_audit_event(
                    organization_id,
                    received_by,
                    "purchase_order.received",
                    "purchase_order",
                    purchase_order_id,
                    after={
                        "status": status,
                        "receipt_number": receipt_number,
                        "item_count": len(received_items),
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            order for order in self.list_purchase_orders(organization_id)
            if order["id"] == purchase_order_id
        )

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def bootstrap_owner(self, name, email, password_hash, organization_name):
        with self.lock:
            self._execute("BEGIN;")
            try:
                if self._execute("SELECT id FROM users LIMIT 1;").rows:
                    raise AccountConflict(
                        "Initial owner setup has already been completed"
                    )
                organization = self._execute(
                    "SELECT id FROM organizations WHERE slug=?;",
                    ["default"],
                ).rows
                if not organization:
                    raise AccountConflict(
                        "The default organization is unavailable"
                    )
                organization_id = organization[0][0]
                if self._execute(
                    "SELECT id FROM users WHERE email=?;",
                    [email],
                ).rows:
                    raise AccountConflict("An account already uses this email")
                self._execute(
                    "INSERT INTO users (name, email, password_hash) "
                    "VALUES (?, ?, ?);",
                    [name, email, password_hash],
                )
                user_id = self._execute(
                    "SELECT id FROM users WHERE email=?;",
                    [email],
                ).rows[0][0]
                self._execute(
                    "UPDATE organizations SET name=? WHERE id=?;",
                    [organization_name, organization_id],
                )
                role_id = self._execute(
                    "SELECT id FROM roles "
                    "WHERE organization_id=? AND name=?;",
                    [organization_id, "Owner"],
                ).rows[0][0]
                self._execute(
                    "INSERT INTO organization_members "
                    "(organization_id, user_id, role_id, status) "
                    "VALUES (?, ?, ?, 'active');",
                    [organization_id, user_id, role_id],
                )
                self._execute("COMMIT;")
                return {
                    "user_id": user_id,
                    "organization_id": organization_id,
                    "role": "Owner",
                }
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def get_user_by_email(self, email):
        with self.lock:
            rows = self._execute(
                "SELECT id, name, email, password_hash, status "
                "FROM users WHERE email=?;",
                [email],
            ).rows
        if not rows:
            return None
        row = rows[0]
        return {
            "id": row[0],
            "name": row[1],
            "email": row[2],
            "password_hash": row[3],
            "status": row[4],
        }

    def has_registered_users(self):
        with self.lock:
            return bool(self._execute("SELECT id FROM users LIMIT 1;").rows)

    def create_auth_session(
        self,
        user_id,
        organization_id,
        token_hash,
        csrf_hash,
        expires_at,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                membership = self._execute(
                    "SELECT id FROM organization_members "
                    "WHERE user_id=? AND organization_id=? AND status='active';",
                    [user_id, organization_id],
                ).rows
                if not membership:
                    raise AccountConflict(
                        "The user is not an active member of this organization"
                    )
                self._execute(
                    "INSERT INTO user_sessions "
                    "(user_id, organization_id, token_hash, csrf_hash, "
                    "expires_at) VALUES (?, ?, ?, ?, ?);",
                    [
                        user_id,
                        organization_id,
                        token_hash,
                        csrf_hash,
                        expires_at,
                    ],
                )
                self._execute(
                    "UPDATE users SET last_login_at=? "
                    "WHERE id=?;",
                    [
                        datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        user_id,
                    ],
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def authenticate_session(self, token_hash, now):
        with self.lock:
            sessions = self._execute(
                "SELECT id, user_id, organization_id, csrf_hash "
                "FROM user_sessions WHERE token_hash=? "
                "AND revoked_at IS NULL AND expires_at>?;",
                [token_hash, now],
            ).rows
            if not sessions:
                return None
            session_id, user_id, organization_id, csrf_hash = sessions[0]
            user = self._execute(
                "SELECT name, email FROM users "
                "WHERE id=? AND status='active';",
                [user_id],
            ).rows
            membership = self._execute(
                "SELECT role_id FROM organization_members "
                "WHERE user_id=? AND organization_id=? AND status='active';",
                [user_id, organization_id],
            ).rows
            organization = self._execute(
                "SELECT name, slug, currency FROM organizations "
                "WHERE id=? AND status!='suspended';",
                [organization_id],
            ).rows
            if not user or not membership or not organization:
                return None
            role = self._execute(
                "SELECT name FROM roles WHERE id=? AND organization_id=?;",
                [membership[0][0], organization_id],
            ).rows
            if not role:
                return None
            return {
                "session_id": session_id,
                "user_id": user_id,
                "organization_id": organization_id,
                "csrf_hash": csrf_hash,
                "name": user[0][0],
                "email": user[0][1],
                "role": role[0][0],
                "organization_name": organization[0][0],
                "organization_slug": organization[0][1],
                "organization_currency": organization[0][2],
            }

    def revoke_auth_session(self, token_hash, now):
        with self.lock:
            self._execute(
                "UPDATE user_sessions SET revoked_at=? "
                "WHERE token_hash=? AND revoked_at IS NULL;",
                [now, token_hash],
            )

    def switch_auth_session_organization(
        self,
        session_id,
        user_id,
        organization_id,
        csrf_hash,
    ):
        with self.lock:
            if not self._execute(
                "SELECT id FROM organization_members "
                "WHERE user_id=? AND organization_id=? AND status='active';",
                [user_id, organization_id],
            ).rows:
                raise AccountConflict(
                    "The user is not an active member of this organization"
                )
            self._execute(
                "UPDATE user_sessions SET organization_id=?, csrf_hash=? "
                "WHERE id=? AND user_id=? AND revoked_at IS NULL;",
                [organization_id, csrf_hash, session_id, user_id],
            )

    def change_user_password(self, user_id, password_hash, current_token_hash, now):
        with self.lock:
            self._execute("BEGIN;")
            try:
                self._execute(
                    "UPDATE users SET password_hash=? WHERE id=?;",
                    [password_hash, user_id],
                )
                self._execute(
                    "UPDATE user_sessions SET revoked_at=? "
                    "WHERE user_id=? AND token_hash<>? AND revoked_at IS NULL;",
                    [now, user_id, current_token_hash],
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def user_has_permission(self, user_id, organization_id, permission_key):
        with self.lock:
            membership = self._execute(
                "SELECT role_id FROM organization_members "
                "WHERE user_id=? AND organization_id=? AND status='active';",
                [user_id, organization_id],
            ).rows
            if not membership:
                return False
            permission = self._execute(
                "SELECT id FROM permissions WHERE permission_key=?;",
                [permission_key],
            ).rows
            if not permission:
                return False
            return bool(
                self._execute(
                    "SELECT id FROM role_permissions "
                    "WHERE role_id=? AND permission_id=?;",
                    [membership[0][0], permission[0][0]],
                ).rows
            )

    def record_audit_event(
        self,
        organization_id,
        user_id,
        action,
        entity_type,
        entity_id=None,
        before=None,
        after=None,
        source_ip=None,
    ):
        with self.lock:
            self._execute(
                "INSERT INTO audit_logs "
                "(organization_id, user_id, action, entity_type, entity_id, "
                "before_json, after_json, source_ip) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
                [
                    organization_id,
                    user_id,
                    action,
                    entity_type,
                    entity_id,
                    json.dumps(before, sort_keys=True) if before is not None else None,
                    json.dumps(after, sort_keys=True) if after is not None else None,
                    source_ip,
                ],
            )

    def list_audit_events(self, organization_id, limit=50):
        limit = min(max(int(limit), 1), 100)
        with self.lock:
            rows = self._execute(
                "SELECT id, user_id, action, entity_type, entity_id, "
                "before_json, after_json, created_at "
                "FROM audit_logs WHERE organization_id=? "
                f"ORDER BY id DESC LIMIT {limit};",
                [organization_id],
            ).rows
            result = []
            for row in rows:
                user = (
                    self._execute(
                        "SELECT name, email FROM users WHERE id=?;",
                        [row[1]],
                    ).rows
                    if row[1] is not None
                    else []
                )
                result.append(
                    {
                        "id": row[0],
                        "actor_name": user[0][0] if user else "System",
                        "actor_email": user[0][1] if user else "",
                        "action": row[2],
                        "entity_type": row[3],
                        "entity_id": row[4],
                        "before_json": row[5],
                        "after_json": row[6],
                        "created_at": row[7],
                    }
                )
        return result

    def list_user_organizations(self, user_id):
        with self.lock:
            rows = self._execute(
                "SELECT o.id, o.name, o.slug, r.name "
                "FROM organization_members om "
                "JOIN organizations o ON om.organization_id=o.id "
                "JOIN roles r ON om.role_id=r.id "
                "WHERE om.user_id=? AND om.status='active' "
                "AND o.status!='suspended' ORDER BY o.name;",
                [user_id],
            ).rows
        return [
            {
                "id": row[0],
                "name": row[1],
                "slug": row[2],
                "role": row[3],
            }
            for row in rows
        ]

    def list_organization_members(self, organization_id):
        with self.lock:
            rows = self._execute(
                "SELECT om.id, u.id, u.name, u.email, u.status, r.name, "
                "om.status, u.last_login_at, om.joined_at "
                "FROM organization_members om "
                "JOIN users u ON om.user_id=u.id "
                "JOIN roles r ON om.role_id=r.id "
                "WHERE om.organization_id=? ORDER BY u.name;",
                [organization_id],
            ).rows
        return [
            {
                "id": row[0],
                "user_id": row[1],
                "name": row[2],
                "email": row[3],
                "user_status": row[4],
                "role": row[5],
                "membership_status": row[6],
                "last_login_at": row[7],
                "joined_at": row[8],
            }
            for row in rows
        ]

    def update_organization_member(
        self,
        organization_id,
        member_id,
        requester_id,
        role_name=None,
        active=None,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                member = self._execute(
                    "SELECT om.user_id, r.name, om.status "
                    "FROM organization_members om "
                    "JOIN roles r ON om.role_id=r.id "
                    "WHERE om.id=? AND om.organization_id=?;",
                    [member_id, organization_id],
                ).rows
                if not member:
                    raise AccountConflict("Member does not exist")
                if member[0][1] == "Owner":
                    raise AccountConflict(
                        "The organization owner cannot be changed here"
                    )
                if member[0][0] == requester_id and active is False:
                    raise AccountConflict("You cannot deactivate your own account")
                before = {
                    "role": member[0][1],
                    "status": member[0][2],
                }
                if active is not None:
                    self._execute(
                        "UPDATE organization_members SET status=? "
                        "WHERE id=? AND organization_id=?;",
                        [
                            "active" if active else "inactive",
                            member_id,
                            organization_id,
                        ],
                    )
                if role_name is not None:
                    role = self._execute(
                        "SELECT id FROM roles "
                        "WHERE organization_id=? AND name=?;",
                        [organization_id, role_name],
                    ).rows
                    if not role or role_name == "Owner":
                        raise AccountConflict("The selected role is not assignable")
                    self._execute(
                        "UPDATE organization_members SET role_id=? "
                        "WHERE id=? AND organization_id=?;",
                        [role[0][0], member_id, organization_id],
                    )
                updated_member = self._execute(
                    "SELECT r.name, om.status, u.email "
                    "FROM organization_members om "
                    "JOIN roles r ON om.role_id=r.id "
                    "JOIN users u ON om.user_id=u.id "
                    "WHERE om.id=? AND om.organization_id=?;",
                    [member_id, organization_id],
                ).rows[0]
                self.record_audit_event(
                    organization_id,
                    requester_id,
                    "team.member_updated",
                    "organization_member",
                    member_id,
                    before=before,
                    after={
                        "role": updated_member[0],
                        "status": updated_member[1],
                        "email": updated_member[2],
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def create_organization_invitation(
        self,
        organization_id,
        email,
        role_name,
        token_hash,
        expires_at,
        created_by,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                if self._execute(
                    "SELECT om.id FROM organization_members om "
                    "JOIN users u ON om.user_id=u.id "
                    "WHERE om.organization_id=? AND u.email=? "
                    "AND om.status='active';",
                    [organization_id, email],
                ).rows:
                    raise AccountConflict(
                        "This email is already a member of the organization"
                    )
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                if self._execute(
                    "SELECT id FROM organization_invitations "
                    "WHERE organization_id=? AND email=? "
                    "AND accepted_at IS NULL AND revoked_at IS NULL "
                    "AND expires_at>?;",
                    [organization_id, email, now],
                ).rows:
                    raise AccountConflict(
                        "A pending invitation already exists for this email"
                    )
                role = self._execute(
                    "SELECT id FROM roles WHERE organization_id=? AND name=?;",
                    [organization_id, role_name],
                ).rows
                if not role or role_name == "Owner":
                    raise AccountConflict("The selected role is not assignable")
                self._execute(
                    "INSERT INTO organization_invitations "
                    "(organization_id, email, role_id, token_hash, expires_at, "
                    "created_by) VALUES (?, ?, ?, ?, ?, ?);",
                    [
                        organization_id,
                        email,
                        role[0][0],
                        token_hash,
                        expires_at,
                        created_by,
                    ],
                )
                invitation_id = self._execute(
                    "SELECT id FROM organization_invitations WHERE token_hash=?;",
                    [token_hash],
                ).rows[0][0]
                self.record_audit_event(
                    organization_id,
                    created_by,
                    "team.invitation_created",
                    "organization_invitation",
                    invitation_id,
                    after={
                        "email": email,
                        "role": role_name,
                        "expires_at": expires_at,
                    },
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def get_organization_invitation(self, token_hash):
        with self.lock:
            rows = self._execute(
                "SELECT oi.email, oi.organization_id, oi.role_id, "
                "oi.expires_at, o.name, r.name "
                "FROM organization_invitations oi "
                "JOIN organizations o ON oi.organization_id=o.id "
                "JOIN roles r ON oi.role_id=r.id "
                "WHERE oi.token_hash=? AND oi.accepted_at IS NULL "
                "AND oi.revoked_at IS NULL;",
                [token_hash],
            ).rows
        if not rows:
            return None
        row = rows[0]
        return {
            "email": row[0],
            "organization_id": row[1],
            "role_id": row[2],
            "expires_at": row[3],
            "organization_name": row[4],
            "role": row[5],
        }

    def list_organization_invitations(self, organization_id, now):
        with self.lock:
            rows = self._execute(
                "SELECT oi.id, oi.email, r.name, oi.expires_at, oi.created_at, "
                "u.name, u.email "
                "FROM organization_invitations oi "
                "JOIN roles r ON oi.role_id=r.id "
                "JOIN users u ON oi.created_by=u.id "
                "WHERE oi.organization_id=? AND oi.accepted_at IS NULL "
                "AND oi.revoked_at IS NULL ORDER BY oi.id DESC;",
                [organization_id],
            ).rows
        invitations = []
        for row in rows:
            invitations.append(
                {
                    "id": row[0],
                    "email": row[1],
                    "role": row[2],
                    "expires_at": row[3],
                    "created_at": row[4],
                    "created_by_name": row[5],
                    "created_by_email": row[6],
                    "status": "expired" if row[3] <= now else "pending",
                }
            )
        return invitations

    def revoke_organization_invitation(
        self,
        organization_id,
        invitation_id,
        revoked_by,
        revoked_at,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                invitation = self._execute(
                    "SELECT oi.email, r.name, oi.accepted_at, oi.revoked_at, "
                    "oi.expires_at "
                    "FROM organization_invitations oi "
                    "JOIN roles r ON oi.role_id=r.id "
                    "WHERE oi.id=? AND oi.organization_id=?;",
                    [invitation_id, organization_id],
                ).rows
                if not invitation:
                    raise AccountConflict("Invitation does not exist")
                if invitation[0][2] is not None or invitation[0][3] is not None:
                    raise AccountConflict(
                        "Only unaccepted invitations can be revoked"
                    )
                self._execute(
                    "UPDATE organization_invitations SET revoked_at=? "
                    "WHERE id=? AND organization_id=?;",
                    [revoked_at, invitation_id, organization_id],
                )
                self.record_audit_event(
                    organization_id,
                    revoked_by,
                    "team.invitation_revoked",
                    "organization_invitation",
                    invitation_id,
                    before={
                        "email": invitation[0][0],
                        "role": invitation[0][1],
                        "status": (
                            "expired"
                            if invitation[0][4] <= revoked_at
                            else "pending"
                        ),
                    },
                    after={"status": "revoked"},
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

    def accept_organization_invitation(
        self,
        token_hash,
        name,
        password_hash,
        now,
        existing_user_id=None,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                invitations = self._execute(
                    "SELECT id, organization_id, email, role_id, expires_at "
                    "FROM organization_invitations "
                    "WHERE token_hash=? AND accepted_at IS NULL "
                    "AND revoked_at IS NULL;",
                    [token_hash],
                ).rows
                if not invitations or invitations[0][4] <= now:
                    raise InvalidInvitation(
                        "The invitation is invalid or has expired"
                    )
                invitation_id, organization_id, email, role_id, _ = invitations[0]
                user_rows = self._execute(
                    "SELECT id, status FROM users WHERE email=?;",
                    [email],
                ).rows
                if user_rows:
                    if user_rows[0][1] != "active":
                        raise AccountConflict("This account is not active")
                    user_id = user_rows[0][0]
                    if user_id != existing_user_id:
                        raise AccountConflict(
                            "Sign in to this account before accepting its invitation"
                        )
                else:
                    if existing_user_id is not None:
                        raise AccountConflict("The account no longer exists")
                    self._execute(
                        "INSERT INTO users (name, email, password_hash) "
                        "VALUES (?, ?, ?);",
                        [name, email, password_hash],
                    )
                    user_id = self._execute(
                        "SELECT id FROM users WHERE email=?;",
                        [email],
                    ).rows[0][0]
                membership = self._execute(
                    "SELECT id FROM organization_members "
                    "WHERE organization_id=? AND user_id=?;",
                    [organization_id, user_id],
                ).rows
                if membership:
                    raise AccountConflict(
                        "This user is already a member of the organization"
                    )
                self._execute(
                    "INSERT INTO organization_members "
                    "(organization_id, user_id, role_id, status) "
                    "VALUES (?, ?, ?, 'active');",
                    [organization_id, user_id, role_id],
                )
                self._execute(
                    "UPDATE organization_invitations SET accepted_at=? "
                    "WHERE id=?;",
                    [now, invitation_id],
                )
                self.record_audit_event(
                    organization_id,
                    user_id,
                    "team.invitation_accepted",
                    "organization_invitation",
                    invitation_id,
                    after={"email": email},
                )
                self._execute("COMMIT;")
                return {
                    "user_id": user_id,
                    "organization_id": organization_id,
                }
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
