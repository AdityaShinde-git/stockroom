# Stockroom

Stockroom is a Python/FastAPI inventory application using THESAGRA as its
database. It now includes an initial authenticated multi-workspace foundation
alongside the inventory workflows; it remains a development-stage product,
not a production SaaS.
## Requirements

- Python 3.11+
- The THESAGRA project in the sibling directory `C:\code\python\THESAGRA`

Install the THESAGRA project from its local source, then install Stockroom:

```powershell
python -m pip install -e ..\THESAGRA
python -m pip install -e .
```

Start the app:

```powershell
python -m stockroom
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Interactive API
documentation is at `/docs`.

Without remote connection settings, the app creates `stockroom.db` in the
current directory on first run. Set `THESAGRA_DB_PATH` to select another local
database file:

```powershell
$env:THESAGRA_DB_PATH = "C:\data\stockroom.db"
python -m stockroom
```

## First run and accounts

Before the first run, configure a one-time bootstrap key of at least 20
characters. Generate one locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set the generated value as `STOCKROOM_BOOTSTRAP_TOKEN` in the environment or
hosting provider's secrets, then start Stockroom. The first-time setup screen
uses this key to assign the existing default workspace and its legacy data to
the first owner. There is no default username or password. Bootstrap is
disabled when the key is not configured and permanently closes after an owner
has been created.

Signed-in users can create workspaces, invite teammates, and assign Owner,
Admin, Manager, or Staff access. Invitation links are currently created for
manual sharing; Stockroom does not send invitation or password-reset email.
Authentication throttling is in-process and is not shared across multiple
service workers. HTTPS deployments should set `STOCKROOM_COOKIE_SECURE=true`
when TLS terminates before the application; local HTTP defaults to non-Secure
cookies for development.

To connect the app to a remote THESAGRA server, set these variables on the
Stockroom API service:

```text
THESAGRA_HOST=<private server hostname>
THESAGRA_PORT=5439
THESAGRA_DATABASE=stockroom
THESAGRA_APP_USERNAME=stockroom_app
THESAGRA_APP_PASSWORD=<app-user secret>
```

The hostname must be reachable from the Stockroom service, such as a private
Railway hostname when both services are in the same project. Create the
database and a restricted app account first; grant it `CONNECT`, `READ`, and
`WRITE` permissions. The app creates its tables on startup, so the account
also needs permission to create tables. Do not use the server administrator
account as the app account. Keep the password in the hosting provider's secret
variables. Alternatively, configure a full `THESAGRA_URL` connection URI
instead of the separate host settings. Set `THESAGRA_TLS=true` if the server
requires TLS.

## Railway deployment

Run two services in the same Railway project and environment:

1. The THESAGRA service runs the database TCP server. Mount its persistent
   volume at `/data`, set `THESAGRA_USERNAME` and `THESAGRA_PASSWORD` on that
   service, and use this start command:

   ```sh
   python -m thesagra.cli --serve --data-dir /data --host 0.0.0.0 --port 5439
   ```

   Use Railway private networking for database access; do not expose port
   `5439` publicly. This server uses named database storage under `/data`, not
   the `THESAGRA_DB_PATH` single-file setting.

2. The Stockroom service builds from this repository root, where `pyproject.toml`
   is located. Its start command is:

   ```sh
   python -m uvicorn stockroom.main:app --host 0.0.0.0 --port $PORT
   ```

   The THESAGRA package is installed from its pinned GitHub commit by the
   project dependencies. Copy the actual private hostname shown for the
   THESAGRA service into `THESAGRA_HOST`; do not include angle brackets or
   placeholder text.

Before Stockroom starts, create the `stockroom` database and a restricted
`stockroom_app` user on the THESAGRA server. Grant the user `CONNECT`, `READ`,
and `WRITE` on that database. Stockroom initializes and migrates its schema
on startup, so it needs the server's supported table-creation access as well.
Use a distinct app password and keep it only in the two services' secret
variables.

## Features

- Add and browse products with a unique SKU, brand, category, unit of measure,
  barcode, price, cost, and available stock.
- Scan a barcode to find active catalog products; archive and restore products
  without deleting their history.
- Maintain supplier-specific SKUs, costs, lead times, and preferred sourcing.
- Edit product details without altering stock counts.
- Record opening stock and reasoned, actor-attributed stock adjustments.
- Retry sales-order creation and stock adjustments safely with idempotency keys.
- Reconcile inventory balances against the movement ledger by workspace.
- Place customer orders and deduct stock atomically.
- Browse orders and their line items.
- Maintain supplier records and hierarchical product categories, including
  category editing and safe deactivation from the category master.
- Create supplier purchase orders, receive them partially or in full, and
  update inventory only when goods arrive.
- Manage suppliers from their own workspace page, independent of purchase
  orders and order creation.
- Navigate purchase orders and new-order creation as separate purchasing
  pages.
- Build multi-product purchase orders with supplier contact and delivery
  details, then download a PDF to share. Applicable taxes and delivery charges
  are not calculated in the purchase order document.
- Track stock using balance records and an inventory movement ledger.
- View product, stock, order, and sales totals.
- Search products and orders, filter stock status, and export the visible
  product list to CSV.
- Use the workspace on mobile screens and switch between light and dark
  themes; the selected theme is saved on the device and applies to the
  workspace.
- Sign in with an owner account, switch workspaces, invite teammates, and
  manage basic roles and membership access.
- Set invitation links to expire from 1 to 30 days after creation.
- Use the browser UI or API endpoints documented at `/docs`.
- Open the public product overview at `/landingpage`; it is a static,
  dependency-free page separate from the signed-in workspace at `/`.

## Product direction

Stockroom's operational UI is informed by the inventory, sales, purchasing,
and reporting workflows used in modern retail systems. The supplied Dreams POS
reference informs broad interaction patterns such as grouped navigation, quick
actions, searchable tables, and an at-a-glance dashboard. Stockroom uses its
own visual design and implementation.

Inventory practices informed by Shopify, Zoho Inventory, and Odoo prioritize
accurate stock counts, reorder visibility, auditable stock movement,
transactional sales, supplier records, and receiving against purchase orders.
Stockroom implements these workflows with a location-aware schema while
keeping the interface and implementation original.

Research references:

- [Dreams POS billers page](https://dreamspos.dreamstechnologies.com/retail-pos/html/billers.html)
- [Shopify inventory management](https://www.shopify.com/blog/inventory-management)
- [Zoho Inventory features](https://www.zoho.com/inventory/features/)
- [Odoo inventory](https://www.odoo.com/app/inventory)

## API

- `GET /api/auth/bootstrap-status`, `POST /api/auth/bootstrap`, and
  `POST /api/auth/login` / `POST /api/auth/logout`
- `GET /api/auth/me`, `GET /api/auth/organizations`, and
  `POST /api/auth/switch-organization`
- `POST /api/auth/accept-invitation`, `POST /api/organizations`, and
  `GET/POST/PATCH /api/team/...` (invitation creation accepts `expires_in_days`)
- `GET /api/products`, `POST /api/products`, and `PUT /api/products/{id}`
- `PATCH /api/products/{id}/status`, `GET /api/products/{id}/history`, and
  `GET /api/products/{id}/suppliers` / `PUT /api/products/{id}/suppliers`
- `GET /api/barcodes/{barcode}`, `GET /api/units`, and `POST /api/units`
- `GET /api/orders` and `POST /api/orders`
- `POST /api/products/{id}/adjust`, `GET /api/stock-movements`, and
  `GET /api/inventory/reconciliation`
- `GET/POST/PATCH /api/categories`, `PATCH /api/categories/{id}/status`, and
  `GET/POST /api/suppliers`
- `GET /api/locations`
- `GET/POST /api/purchase-orders`, `GET /api/purchase-orders/{id}/pdf`, and
  `POST /api/purchase-orders/{id}/receive`
- `GET /api/summary`

The THESAGRA schema now includes organization and membership/RBAC foundations,
product variants and barcodes, units and conversions, warehouses and
hierarchical locations, fixed-point inventory fields, lots and serials,
reservations, receipt records, sales-order records, transfers, stock counts,
cost layers, and audit-log storage. Existing products and orders are migrated
into a default organization; legacy products receive a default variant and
warehouse-location mapping. Quantities and monetary values in the new
scaled fields use integer ten-thousandths to avoid binary floating-point
rounding in those fields. The current catalog slice adds category, brand, unit,
barcode lookup, supplier sourcing, and idempotent adjustment/order foundations;
independent stock-bearing variants and unit conversions are still in progress.

To explicitly run the local migration, first stop Stockroom, then run:

```powershell
python -m stockroom.migrate --database .\stockroom.db
```



The command creates a timestamped backup directory beside the database,
including its THESAGRA WAL when present, before opening the database. Keep the
backup until you have verified the migrated records. Startup also applies the
idempotent schema migration automatically.

**Important limitation:** using THESAGRA exclusively is your requirement, but
its current experimental implementation does not guarantee production-grade
multi-process locking/isolation, crash recovery, or mature backup/restore
behavior. Stockroom now enforces authenticated organization membership and
server-side roles for its existing inventory APIs, but this is an initial
foundation: password reset/email delivery, distributed rate limiting,
warehouse access controls, complete purchasing/sales lifecycle, transfers,
counts, reporting, and finance remain unfinished. India GST support has not
been implemented; no tax-compliance claim should be inferred. Do not expose
this build as a commercial
multi-tenant SaaS or treat it as warehouse-critical production software yet.
#   s t o c k r o o m 
 
 