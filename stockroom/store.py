import os
import threading
from datetime import datetime, timezone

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


class InsufficientStock(InventoryError):
    pass


class SupplierNotFound(InventoryError):
    pass


class PurchaseOrderNotFound(InventoryError):
    pass


class InvalidReceipt(InventoryError):
    pass


_UNSET = object()


class InventoryStore:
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
            self._execute(
                f"SELECT {column_name} FROM {table_name} LIMIT 0;"
            )
            return True
        except RemoteQueryError as exc:
            message = self._error_message(exc)
            if "Unknown column" in message or "unknown column" in message:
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

    def list_products(self):
        with self.lock:
            products = self._execute(
                "SELECT id, sku, barcode, name, description, category_id, "
                "unit_price, unit_cost, is_active FROM products ORDER BY name;"
            ).rows
            balances = self._execute(
                "SELECT product_id, on_hand_quantity, reserved_quantity, "
                "reorder_level FROM inventory_balances;"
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
                "stock_quantity": totals.get(row[0], {}).get("on_hand", 0)
                - totals.get(row[0], {}).get("reserved", 0),
                "reorder_level": totals.get(row[0], {}).get(
                    "reorder_level",
                    0,
                ),
            }
            for row in products
        ]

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
    ):
        try:
            with self.lock:
                self._execute("BEGIN;")
                if barcode:
                    existing_barcode = self._execute(
                        "SELECT id FROM products WHERE barcode=?;",
                        [barcode],
                    ).rows
                    if existing_barcode:
                        raise DuplicateSKU(
                            "A product with this barcode already exists"
                        )
                if category_id is not None:
                    if not self._execute(
                        "SELECT id FROM categories WHERE id=?;",
                        [category_id],
                    ).rows:
                        raise InventoryError(
                            f"Category {category_id} does not exist"
                        )
                self._execute(
                    "INSERT INTO products "
                    "(sku, barcode, name, description, category_id, "
                    "unit_price, unit_cost, is_active) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, TRUE);",
                    [
                        sku,
                        barcode,
                        name,
                        description,
                        category_id,
                        unit_price,
                        unit_cost,
                    ],
                )
                result = self._execute(
                    "SELECT id FROM products WHERE sku=?;",
                    [sku],
                )
                product_id = result.rows[0][0]
                self._execute(
                    "INSERT INTO inventory_balances "
                    "(product_id, location_id, on_hand_quantity, "
                    "reserved_quantity, reorder_level) VALUES (?, ?, ?, 0, ?);",
                    [
                        product_id,
                        self.default_location_id,
                        stock_quantity,
                        reorder_level,
                    ],
                )
                if stock_quantity:
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(product_id, location_id, movement_type, "
                        "quantity_change, reason, reference_type) "
                        "VALUES (?, ?, ?, ?, ?, ?);",
                        [
                            product_id,
                            self.default_location_id,
                            "opening_balance",
                            stock_quantity,
                            "Opening stock",
                            "product",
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
            product for product in self.list_products()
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
    ):
        try:
            with self.lock:
                self._execute("BEGIN;")
                try:
                    existing_product = self._execute(
                        "SELECT barcode, description, category_id, unit_cost "
                        "FROM products WHERE id=?;",
                        [product_id],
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
                    if barcode:
                        existing_barcode = self._execute(
                            "SELECT id FROM products WHERE barcode=?;",
                            [barcode],
                        ).rows
                        if existing_barcode and existing_barcode[0][0] != product_id:
                            raise DuplicateSKU(
                                "A product with this barcode already exists"
                            )
                    if category_id is not None and not self._execute(
                        "SELECT id FROM categories WHERE id=?;",
                        [category_id],
                    ).rows:
                        raise InventoryError(
                            f"Category {category_id} does not exist"
                        )
                    self._execute(
                        "UPDATE products SET sku=?, barcode=?, name=?, "
                        "description=?, category_id=?, unit_price=?, unit_cost=? "
                        "WHERE id=?;",
                        [
                            sku,
                            barcode,
                            name,
                            description,
                            category_id,
                            unit_price,
                            unit_cost,
                            product_id,
                        ],
                    )
                    self._execute(
                        "UPDATE inventory_balances SET reorder_level=? "
                        "WHERE product_id=? AND location_id=?;",
                        [
                            reorder_level,
                            product_id,
                            self.default_location_id,
                        ],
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
            product for product in self.list_products()
            if product["id"] == product_id
        )

    def list_orders(self):
        with self.lock:
            orders = self._execute(
                "SELECT id, customer_name, total, status, created_at "
                "FROM orders ORDER BY id DESC;"
            ).rows
            result = []
            for order in orders:
                items = self._execute(
                    "SELECT p.name, oi.quantity, oi.unit_price "
                    "FROM order_items oi "
                    "JOIN products p ON oi.product_id=p.id "
                    "WHERE oi.order_id=?;",
                    [order[0]],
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

    def create_order(self, customer_name, requested_items):
        with self.lock:
            self._execute("BEGIN;")
            try:
                quantities = {}
                for item in requested_items:
                    product_id = item["product_id"]
                    quantities[product_id] = (
                        quantities.get(product_id, 0) + item["quantity"]
                    )

                products = {}
                total = 0.0
                for product_id, quantity in quantities.items():
                    rows = self._execute(
                        "SELECT id, name, unit_price, is_active "
                        "FROM products WHERE id=?;",
                        [product_id],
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
                        "SELECT id, on_hand_quantity, reserved_quantity "
                        "FROM inventory_balances "
                        "WHERE product_id=? AND location_id=?;",
                        [product_id, self.default_location_id],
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
                    "(customer_name, total, status, location_id) "
                    "VALUES (?, ?, ?, ?);",
                    [
                        customer_name,
                        round(total, 2),
                        "placed",
                        self.default_location_id,
                    ],
                )
                order_id = self._execute(
                    "SELECT id FROM orders ORDER BY id DESC LIMIT 1;"
                ).rows[0][0]

                for product_id, quantity in quantities.items():
                    product, balance = products[product_id]
                    self._execute(
                        "INSERT INTO order_items "
                        "(order_id, product_id, quantity, unit_price) "
                        "VALUES (?, ?, ?, ?);",
                        [order_id, product_id, quantity, product[2]],
                    )
                    self._execute(
                        "UPDATE inventory_balances SET on_hand_quantity=? "
                        "WHERE id=?;",
                        [balance[1] - quantity, balance[0]],
                    )
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(product_id, location_id, movement_type, "
                        "quantity_change, reason, reference_type, reference_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?);",
                        [
                            product_id,
                            self.default_location_id,
                            "sale",
                            -quantity,
                            f"Order #{order_id}",
                            "order",
                            order_id,
                        ],
                    )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise

        return next(order for order in self.list_orders() if order["id"] == order_id)

    def adjust_stock(self, product_id, quantity_change, reason):
        with self.lock:
            self._execute("BEGIN;")
            try:
                result = self._execute(
                    "SELECT id, sku, name, unit_price, is_active "
                    "FROM products WHERE id=?;",
                    [product_id],
                )
                if not result.rows:
                    raise ProductNotFound(f"Product {product_id} does not exist")
                product = result.rows[0]
                balances = self._execute(
                    "SELECT id, on_hand_quantity FROM inventory_balances "
                    "WHERE product_id=? AND location_id=?;",
                    [product_id, self.default_location_id],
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
                    "UPDATE inventory_balances SET on_hand_quantity=? "
                    "WHERE id=?;",
                    [new_quantity, balance[0]],
                )
                self._execute(
                    "INSERT INTO inventory_movements "
                    "(product_id, location_id, movement_type, "
                    "quantity_change, reason, reference_type) "
                    "VALUES (?, ?, ?, ?, ?, ?);",
                    [
                        product_id,
                        self.default_location_id,
                        "adjustment",
                        quantity_change,
                        reason,
                        "manual",
                    ],
                )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            item for item in self.list_products()
            if item["id"] == product_id
        )

    def list_stock_movements(self, limit=100):
        with self.lock:
            rows = self._execute(
                "SELECT sm.id, sm.product_id, p.name, sm.quantity_change, "
                "sm.reason, sm.created_at FROM inventory_movements sm "
                "JOIN products p ON sm.product_id=p.id "
                f"ORDER BY sm.id DESC LIMIT {limit};"
            ).rows
        return [
            {
                "id": row[0],
                "product_id": row[1],
                "product_name": row[2],
                "quantity_change": row[3],
                "reason": row[4],
                "created_at": row[5],
            }
            for row in rows
        ]

    def summary(self):
        with self.lock:
            products = self._execute(
                "SELECT id FROM products WHERE is_active=TRUE;"
            ).rows
            balances = self._execute(
                "SELECT on_hand_quantity, reserved_quantity, reorder_level "
                "FROM inventory_balances;"
            ).rows
            orders = self._execute(
                "SELECT COUNT(*), SUM(total) FROM orders;"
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

    def list_categories(self):
        with self.lock:
            rows = self._execute(
                "SELECT id, name, description, parent_id, is_active "
                "FROM categories ORDER BY name;"
            ).rows
        return [
            {
                "id": row[0],
                "name": row[1],
                "description": row[2],
                "parent_id": row[3],
                "is_active": row[4],
            }
            for row in rows
        ]

    def create_category(self, name, description=None, parent_id=None):
        with self.lock:
            if parent_id is not None and not self._execute(
                "SELECT id FROM categories WHERE id=?;",
                [parent_id],
            ).rows:
                raise InventoryError(f"Category {parent_id} does not exist")
            try:
                self._execute(
                    "INSERT INTO categories (name, description, parent_id) "
                    "VALUES (?, ?, ?);",
                    [name, description, parent_id],
                )
            except (QueryError, RemoteQueryError) as exc:
                if "Duplicate primary key or unique value" in str(exc):
                    raise InventoryError(
                        f"Category '{name}' already exists"
                    ) from exc
                raise
            category_id = self._execute(
                "SELECT id FROM categories WHERE name=?;",
                [name],
            ).rows[0][0]
        return next(
            category for category in self.list_categories()
            if category["id"] == category_id
        )

    def list_suppliers(self):
        with self.lock:
            rows = self._execute(
                "SELECT id, name, contact_name, email, phone, address, "
                "is_active FROM suppliers ORDER BY name;"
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
    ):
        with self.lock:
            self._execute(
                "INSERT INTO suppliers "
                "(name, contact_name, email, phone, address) "
                "VALUES (?, ?, ?, ?, ?);",
                [name, contact_name, email, phone, address],
            )
            supplier_id = self._execute(
                "SELECT id FROM suppliers ORDER BY id DESC LIMIT 1;"
            ).rows[0][0]
        return next(
            supplier for supplier in self.list_suppliers()
            if supplier["id"] == supplier_id
        )

    def list_locations(self):
        with self.lock:
            rows = self._execute(
                "SELECT id, code, name, address, is_active "
                "FROM locations ORDER BY name;"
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

    def create_purchase_order(
        self,
        supplier_id,
        requested_items,
        location_id=None,
        expected_at=None,
    ):
        with self.lock:
            self._execute("BEGIN;")
            try:
                if not self._execute(
                    "SELECT id FROM suppliers WHERE id=? AND is_active=TRUE;",
                    [supplier_id],
                ).rows:
                    raise SupplierNotFound(
                        f"Supplier {supplier_id} does not exist or is inactive"
                    )
                target_location = (
                    location_id
                    if location_id is not None
                    else self.default_location_id
                )
                if not self._execute(
                    "SELECT id FROM locations "
                    "WHERE id=? AND is_active=TRUE;",
                    [target_location],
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
                        "WHERE id=? AND is_active=TRUE;",
                        [product_id],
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

                self._execute(
                    "INSERT INTO purchase_orders "
                    "(supplier_id, location_id, status, expected_at) "
                    "VALUES (?, ?, ?, ?);",
                    [supplier_id, target_location, "open", expected_at],
                )
                purchase_order_id = self._execute(
                    "SELECT id FROM purchase_orders "
                    "ORDER BY id DESC LIMIT 1;"
                ).rows[0][0]
                po_number = f"PO-{purchase_order_id:06d}"
                self._execute(
                    "UPDATE purchase_orders SET po_number=? WHERE id=?;",
                    [po_number, purchase_order_id],
                )
                for product_id, (quantity, unit_cost) in quantities.items():
                    self._execute(
                        "INSERT INTO purchase_order_items "
                        "(purchase_order_id, product_id, quantity_ordered, "
                        "quantity_received, unit_cost) "
                        "VALUES (?, ?, ?, 0, ?);",
                        [
                            purchase_order_id,
                            product_id,
                            quantity,
                            unit_cost,
                        ],
                    )
                    association = self._execute(
                        "SELECT id FROM product_suppliers "
                        "WHERE product_id=? AND supplier_id=?;",
                        [product_id, supplier_id],
                    ).rows
                    if not association:
                        self._execute(
                            "INSERT INTO product_suppliers "
                            "(product_id, supplier_id, unit_cost) "
                            "VALUES (?, ?, ?);",
                            [product_id, supplier_id, unit_cost],
                        )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            order for order in self.list_purchase_orders()
            if order["id"] == purchase_order_id
        )

    def list_purchase_orders(self):
        with self.lock:
            orders = self._execute(
                "SELECT po.id, po.po_number, po.supplier_id, s.name, "
                "po.location_id, l.name, po.status, po.expected_at, "
                "po.created_at, po.received_at "
                "FROM purchase_orders po "
                "JOIN suppliers s ON po.supplier_id=s.id "
                "JOIN locations l ON po.location_id=l.id "
                "ORDER BY po.id DESC;"
            ).rows
            result = []
            for order in orders:
                items = self._execute(
                    "SELECT poi.id, poi.product_id, p.name, "
                    "poi.quantity_ordered, poi.quantity_received, poi.unit_cost "
                    "FROM purchase_order_items poi "
                    "JOIN products p ON poi.product_id=p.id "
                    "WHERE poi.purchase_order_id=?;",
                    [order[0]],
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
                        "items": [
                            {
                                "id": item[0],
                                "product_id": item[1],
                                "product_name": item[2],
                                "quantity_ordered": item[3],
                                "quantity_received": item[4],
                                "unit_cost": item[5],
                            }
                            for item in items
                        ],
                    }
                )
        return result

    def receive_purchase_order(self, purchase_order_id, received_items):
        with self.lock:
            self._execute("BEGIN;")
            try:
                order = self._execute(
                    "SELECT id, po_number, location_id, status "
                    "FROM purchase_orders WHERE id=?;",
                    [purchase_order_id],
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
                        "quantity_received FROM purchase_order_items "
                        "WHERE id=? AND purchase_order_id=?;",
                        [item_id, purchase_order_id],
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
                        "UPDATE purchase_order_items SET quantity_received=? "
                        "WHERE id=?;",
                        [item[3] + quantity, item_id],
                    )
                    balance = self._execute(
                        "SELECT id, on_hand_quantity FROM inventory_balances "
                        "WHERE product_id=? AND location_id=?;",
                        [item[1], order[0][2]],
                    ).rows
                    if balance:
                        self._execute(
                            "UPDATE inventory_balances SET on_hand_quantity=? "
                            "WHERE id=?;",
                            [balance[0][1] + quantity, balance[0][0]],
                        )
                    else:
                        self._execute(
                            "INSERT INTO inventory_balances "
                            "(product_id, location_id, on_hand_quantity, "
                            "reserved_quantity, reorder_level) "
                            "VALUES (?, ?, ?, 0, 5);",
                            [item[1], order[0][2], quantity],
                        )
                    self._execute(
                        "INSERT INTO inventory_movements "
                        "(product_id, location_id, movement_type, "
                        "quantity_change, reason, reference_type, reference_id) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?);",
                        [
                            item[1],
                            order[0][2],
                            "purchase_receipt",
                            quantity,
                            f"Receipt for {order[0][1]}",
                            "purchase_order",
                            purchase_order_id,
                        ],
                    )
                remaining_items = self._execute(
                    "SELECT id, quantity_ordered, quantity_received "
                    "FROM purchase_order_items WHERE purchase_order_id=?;",
                    [purchase_order_id],
                ).rows
                if any(item[2] < item[1] for item in remaining_items):
                    status = "partially_received"
                else:
                    status = "received"
                if status == "received":
                    self._execute(
                        "UPDATE purchase_orders SET status=?, received_at=? "
                        "WHERE id=?;",
                        [
                            status,
                            datetime.now(timezone.utc).isoformat(),
                            purchase_order_id,
                        ],
                    )
                else:
                    self._execute(
                        "UPDATE purchase_orders SET status=? WHERE id=?;",
                        [status, purchase_order_id],
                    )
                self._execute("COMMIT;")
            except Exception:
                if self._in_transaction():
                    self._execute("ROLLBACK;")
                raise
        return next(
            order for order in self.list_purchase_orders()
            if order["id"] == purchase_order_id
        )

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
