Bro, this is a project worth taking seriously. I wouldn't approach Stockroom as another basic CRUD inventory management system. I'd develop it into a **proper multi-tenant Inventory & Warehouse Management SaaS** that a small or medium-sized business could genuinely subscribe to and use for daily operations.

The objective should be to move from:

- Adding products and updating quantities.
- Viewing stock in a dashboard.
- Recording basic purchases and sales.

To a complete product that handles inventory operations, purchasing, suppliers, warehouses, stock movement, audit history, reporting, user permissions, and business-level automation.

# **STOCKROOM — Product Development Specification**



SaaS product direction

Architecture + database + roadmap



Product: Stockroom · Version 1.0 specification · November 2026

## **1. Current Stockroom assessment**

I inspected the deployed application rather than assuming what you've already built.

[InRetail - Inventory SAAS Dashboard by Harsh Advani | UI UX Designer on Dribbble](https://images.openai.com/static-rsc-4/waZqMh70LiKNs9XZ8tsIwvZAJ0l57qtZ7556OvPTeJgut0i5lt0XoXwPSy4oYDohem_YcwZm-O3l-VeSmACzk9Eb2VJnqPZAFCCCRZlR81peNSfrQImIj25uYjdlbbgthZJvgPfYStALBci0lro7tVSzjn8hvV7QRj57iCmuXyw?purpose=inline)

[dribbble.com](https://dribbble.com/shots/27225264-InRetail-Inventory-SAAS-Dashboard?utm_source=chatgpt.com)

Your current application already establishes a useful foundation:

| Existing module | Current functionality                                         |
| --------------- | ------------------------------------------------------------- |
| Overview        | Product count, stock count, low-stock count, sales overview   |
| Products        | Name, SKU, barcode, price, cost, opening stock, reorder point |
| Orders          | Customer sales and stock deduction                            |
| Purchasing      | Suppliers, purchase orders, stock receiving                   |
| Stock history   | Opening stock, sales and manual adjustments                   |
| THESAGRA        | Connected inventory database                                  |

The most important thing I noticed is that you already have the beginnings of an actual business workflow:

**Purchase → Receive → Store → Sell → Deduct stock → Audit movement.**

That should become the backbone of the entire application.

### **What is missing**

Your current product is closer to a single-workspace inventory application than a commercial inventory SaaS.

The important missing capabilities are:

1. Multiple businesses with isolated data.
2. Multiple warehouses and storage locations.
3. Product variants and configurable attributes.
4. Purchase orders with partial receiving and approval.
5. Sales order lifecycle, reservations and fulfilment.
6. Returns, refunds and damaged stock.
7. Batch, expiry and serial-number tracking.
8. Stock transfers and physical stock counts.
9. Proper inventory valuation and financial reporting.
10. Organization-level roles and permissions.
11. Subscription, billing and usage management.
12. API access and third-party integrations.

I would not replace your existing UI or rewrite everything. I'd evolve the existing application around these capabilities.

## **2. Product vision**

**STOCKROOM**

Product direction

# **Inventory operations, under control.**

A unified inventory and warehouse operations platform for growing businesses.

**Inventory intelligence**

Real-time stock, availability and valuation.

**Warehouse operations**

Locations, transfers and stock control.

**Supply chain**

Suppliers, purchasing and receiving.

**Business intelligence**

Reports, forecasts and operational insights.

### **Target customers**

Don't try to build an ERP for every industry initially.

Start with:

- Small and medium-sized retailers.
- Ecommerce businesses.
- Wholesale distributors.
- Electronics and hardware stores.
- Small manufacturers with component inventories.

Your first target should be businesses that have 100–20,000 SKUs and need more control than spreadsheets provide.

### **Product positioning**

Stockroom should answer five questions immediately:

1. What do I own?
2. Where is my inventory?
3. How much can I sell right now?
4. What do I need to purchase?
5. Where did every unit of stock go?

## **3. Complete module architecture**

This is the target product architecture, not a requirement to build everything in the first release.

[ERP System Falling Short? Ragic’s No-Code Database Fills the Gaps](https://images.openai.com/static-rsc-4/TTZbGvwXiFEpXGjCQhFRQWGH2TqDkiMFEp_NrIPCUOZSOieqpRzJCT2P1Ch9ZE35u8LJOh7h8aWu9QAHg7jEFBhpgPZzZpexwXdYoeZYVxDN5fjrg1DfOu_UMm2rzhV1ME-U_DTP-1n1w6IzsGiTM8uRsHEJU0oBdFIUfp66KXI?purpose=inline)

[ragic.com](https://www.ragic.com/intl/en/blog/541/erp-vs-no-code-database?utm_source=chatgpt.com)

| Module                   | Priority | Purpose                               |
| ------------------------ | -------- | ------------------------------------- |
| Organization & workspace | P0       | Multiple businesses and tenants       |
| Product catalog          | P0       | Products, SKUs, variants              |
| Inventory engine         | P0       | Stock balances and movement ledger    |
| Purchasing               | P0       | Suppliers and purchase orders         |
| Sales                    | P0       | Orders and fulfilment                 |
| Warehouse management     | P1       | Multiple warehouses and bins          |
| Stock transfers          | P1       | Inter-warehouse movements             |
| Stock counting           | P1       | Physical verification                 |
| Returns                  | P1       | Sales and purchase returns            |
| Reporting                | P1       | Business analytics                    |
| Barcode system           | P1       | Scan-based operations                 |
| Notifications            | P1       | Alerts and automation                 |
| Billing                  | P2       | SaaS subscriptions                    |
| Integrations             | P2       | External APIs and webhooks            |
| Forecasting              | P2       | Demand and replenishment intelligence |

P0 means foundational release, P1 means operational expansion, and P2 means commercial maturity.

## **4. Database architecture — the most important part**

This is where I would invest the most engineering effort.

A real inventory system cannot simply update `products.quantity` whenever somebody sells or receives an item.

That approach eventually creates inconsistent stock, especially when two employees perform transactions simultaneously.

**My recommendation: use an inventory ledger as the source of truth, with a separate balance table for fast reads.**

This is also consistent with modern inventory database design patterns.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.cleverence.com\&sz=32)

design, schema, and best practices+2



### **4.1 Database relationship overview**

\#chatgpt-mermaid-\_r_em\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_em\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_em\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_em\_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-\_r_em\_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_em\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_em\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_em\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_em\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_em\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_em\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_em\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_em\_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_em\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_em\_ p{margin:0;}#chatgpt-mermaid-\_r_em\_ .entityBox{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_em\_ .relationshipLabelBox{fill:rgb(48, 48, 48);opacity:0.7;background-color:rgb(48, 48, 48);}#chatgpt-mermaid-\_r_em\_ .relationshipLabelBox rect{opacity:0.5;}#chatgpt-mermaid-\_r_em\_ .labelBkg{background-color:rgba(48, 48, 48, 0.5);}#chatgpt-mermaid-\_r_em\_ .edgeLabel{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_em\_ .edgeLabel .label rect{fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_em\_ .edgeLabel .label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_em\_ .edgeLabel .label{fill:rgb(31, 78, 148);font-size:14px;}#chatgpt-mermaid-\_r_em\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_em\_ .edge-pattern-dashed{stroke-dasharray:8,8;}#chatgpt-mermaid-\_r_em\_ .node rect,#chatgpt-mermaid-\_r_em\_ .node circle,#chatgpt-mermaid-\_r_em\_ .node ellipse,#chatgpt-mermaid-\_r_em\_ .node polygon{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-\_r_em\_ .relationshipLine{stroke:rgb(175, 175, 175);stroke-width:1px;fill:none;}#chatgpt-mermaid-\_r_em\_ .marker{fill:none!important;stroke:rgb(175, 175, 175)!important;stroke-width:1;}#chatgpt-mermaid-\_r_em\_ [data-look=neo].labelBkg{background-color:rgba(48, 48, 48, 0.5);}#chatgpt-mermaid-\_r_em\_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_em\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_em\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_em\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_em\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_em\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_em\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_em\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_em\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}ORGANIZATIONSUSERSWAREHOUSESPRODUCTSSUPPLIERSCUSTOMERSPURCHASE_ORDERSSALES_ORDERSPRODUCT_VARIANTSPRODUCT_BARCODESINVENTORY_BALANCESWAREHOUSE_LOCATIONSINVENTORY_MOVEMENTSINVENTORY_LOTSPURCHASE_ORDER_ITEMSSALES_ORDER_ITEMSAUDIT_LOGSemploysownscatalogsmanagesservescreatescreateshasidentifiesstocked_ascontainsstoresmovestracksupdatesreceivescontainscontainsperformed_byrecords

This is a conceptual relationship diagram. The actual schema below adds the necessary constraints and operational entities.

### **4.2 Organization and multi-tenancy tables**

The product must support multiple independent businesses.

For example:

- Business A: Mumbai Electronics.
- Business B: ABC Wholesale.
- Business C: Fashion House.

All three can use the same Stockroom infrastructure without seeing each other's data.

**organizations**

| Column       | Type       | Purpose                     |
| ------------ | ---------- | --------------------------- |
| id           | UUID       | Primary key                 |
| name         | VARCHAR    | Business name               |
| slug         | VARCHAR    | Unique workspace identifier |
| email        | VARCHAR    | Business email              |
| phone        | VARCHAR    | Contact number              |
| country_code | VARCHAR    | Country                     |
| currency     | VARCHAR(3) | INR, USD, etc.              |
| timezone     | VARCHAR    | Business timezone           |
| status       | ENUM       | active, suspended, trial    |
| created_at   | TIMESTAMP  | Creation                    |

**users**

- id
- name
- email
- password_hash
- email_verified_at
- status
- last_login_at
- created_at

**organization_members**

- id
- organization_id
- user_id
- role_id
- joined_at
- status

**roles**

- id
- organization_id
- name
- description
- is_system_role

**permissions**

- id
- key
- module
- description

**role_permissions**

- role_id
- permission_id

Important: a user can belong to multiple organizations with different roles in each organization.

Every business-owned database record must be scoped to its organization.

Use PostgreSQL Row-Level Security (RLS), application authorization and tenant-scoped repository queries together. Never trust a tenant ID supplied by the browser without validating membership.

### **4.3 Product catalog**

The product catalog needs to be more flexible than your current product form.

[Stitch Labs Price, Features, Reviews & Ratings - Capterra India](https://images.openai.com/static-rsc-4/tzE9idOvVUzss5D0UhyR2Y9CsqiniKCH3yVBLxjivlTMUmXWnApkxpD6E0roijPZx1ptufPARcGc2EExdux5mZc0yl58v_ziX-jzt3rQNsClz5zsdibXIJEgwe2n2hz3T9EoTdYwSkutbm6m9fxkpZrsYx6YwzDQ-B7H1d2Qr2s?purpose=inline)

[capterra.in](https://www.capterra.in/software/139349/stitch-labs?utm_source=chatgpt.com)

**products**

| Column          | Type      | Purpose                    |
| --------------- | --------- | -------------------------- |
| id              | UUID      | Product ID                 |
| organization_id | UUID      | Tenant                     |
| category_id     | UUID      | Category                   |
| name            | VARCHAR   | Product name               |
| description     | TEXT      | Description                |
| brand           | VARCHAR   | Brand                      |
| product_type    | ENUM      | physical, digital, service |
| tracking_type   | ENUM      | none, lot, serial          |
| base_unit_id    | UUID      | Default measurement unit   |
| is_active       | BOOLEAN   | Active status              |
| created_at      | TIMESTAMP | Created                    |
| updated_at      | TIMESTAMP | Updated                    |
| deleted_at      | TIMESTAMP | Soft deletion              |

**product_variants**

A product may have multiple variants.

Example:

Product: T-shirt

- Black / Small
- Black / Medium
- White / Small
- White / Medium

Each variant gets its own SKU and stock balance.

Columns:

- id
- organization_id
- product_id
- sku
- variant_name
- attributes JSONB
- cost_price
- selling_price
- weight
- dimensions JSONB
- is_active

**product_barcodes**

- id
- organization_id
- product_variant_id
- barcode
- barcode_type
- is_primary

**product_categories**

- id
- organization_id
- parent_id
- name
- description

**units_of_measure**

- id
- organization_id
- name
- abbreviation
- measurement_type

**unit_conversions**

- id
- organization_id
- from_unit_id
- to_unit_id
- conversion_factor

This allows a business to purchase a carton containing 24 units and sell individual units without corrupting inventory quantities.

### **4.4 Warehouses and storage locations**

[Inside Amazon's Largest Warehouse in India - Zero Error | ET Retail](https://images.openai.com/static-rsc-4/nmVbE2jH4HI-Pn1ByqZXElxC7wQrq8IRDiM9tn_-zvh6akechhRugGfheeCUaKFBco1P569BxAf71-pf0y0pSDTDJNSU1055wt6j6pcaz6irHKfmgG3LSd9IDrSJaQgyU7KRH0JjfZSf5wc4GOXKw_Xrohys7bq9E5RCICqF9Gc?purpose=inline)

[retail.economictimes.indiatimes.com](https://retail.economictimes.indiatimes.com/slide-shows/inside-amazons-largest-warehouse-in-india/65403091?utm_source=chatgpt.com)

**warehouses**

- id
- organization_id
- name
- code
- address
- manager_user_id
- status
- created_at

**warehouse_locations**

- id
- organization_id
- warehouse_id
- parent_location_id
- code
- name
- location_type
- is_pickable
- is_receivable
- is_active

Location hierarchy:

```
Mumbai Warehouse
    |
    +-- Zone A
    |     +-- Rack A1
    |     |     +-- Bin A1-01
    |     |     +-- Bin A1-02
    |
    +-- Zone B
          +-- Rack B1
                +-- Bin B1-01
```

Do not hardcode a maximum depth. A parent-child location model gives you room to grow.

### **4.5 Inventory engine**

This is the heart of Stockroom.

**inventory_balances**

One row represents the stock state of a particular product variant at a particular location and tracking bucket.

| Column                | Type           |
| --------------------- | -------------- |
| id                    | UUID           |
| organization_id       | UUID           |
| product_variant_id    | UUID           |
| warehouse_location_id | UUID           |
| lot_id                | UUID, nullable |
| quantity_on_hand      | NUMERIC(18,4)  |
| quantity_reserved     | NUMERIC(18,4)  |
| quantity_damaged      | NUMERIC(18,4)  |
| quantity_on_order     | NUMERIC(18,4)  |
| updated_at            | TIMESTAMP      |

Available quantity:

\\[ Available = OnHand - Reserved - Damaged \\]

`quantity_on_order` is informational and must not be treated as physically available stock.

Use a unique constraint on the organization, variant, location and tracking bucket.

**inventory_movements**

This table is append-only.

| Column                  | Type      | Purpose                                     |
| ----------------------- | --------- | ------------------------------------------- |
| id                      | UUID      | Movement ID                                 |
| organization_id         | UUID      | Tenant                                      |
| product_variant_id      | UUID      | Product                                     |
| movement_type           | ENUM      | Receipt, sale, transfer, adjustment, return |
| source_location_id      | UUID      | From location                               |
| destination_location_id | UUID      | To location                                 |
| lot_id                  | UUID      | Batch                                       |
| quantity                | NUMERIC   | Movement quantity                           |
| unit_cost               | NUMERIC   | Historical cost                             |
| reference_type          | VARCHAR   | PO, SO, transfer, etc.                      |
| reference_id            | UUID      | Source document                             |
| reason_code             | VARCHAR   | Explanation                                 |
| performed_by            | UUID      | User                                        |
| idempotency_key         | VARCHAR   | Duplicate prevention                        |
| created_at              | TIMESTAMP | Timestamp                                   |

A movement should never be silently edited or deleted.

If a mistake occurs, create a reversal movement and then a corrected movement.

**Critical inventory rules:**

1. All inventory changes must go through one inventory service.
2. Update the ledger and balance in the same database transaction.
3. Lock affected balance rows or use atomic conditional updates.
4. Reject insufficient-stock operations unless backorders are explicitly enabled.
5. Make retries idempotent.
6. Reconcile balances against the movement ledger periodically.
7. Never allow a user to directly edit the stock balance field.

For transfers, create a single transfer workflow with paired source and destination movements. The two sides must commit together.

### **4.6 Lots, batches and serial numbers**

**inventory_lots**

- id
- organization_id
- product_variant_id
- lot_number
- manufacture_date
- expiry_date
- supplier_id
- received_at

**inventory_serial_numbers**

- id
- organization_id
- product_variant_id
- lot_id
- serial_number
- warehouse_location_id
- status
- received_at
- sold_at

Use batch tracking for food, cosmetics and pharmaceutical-style expiry workflows. Use serial tracking for electronics, equipment and warranty-sensitive products.

Implement FEFO (first-expiring, first-out) for expiry-controlled products and FIFO for the appropriate stock-picking workflows.

### **4.7 Purchasing schema**

[Pesto | AI-first ERP for Food & Beverage industry](https://images.openai.com/static-rsc-4/gdq7mkxSWqSiiO4CHqtPJRju36nIEhnUooqUBBL0C96coQLMeodj3D88kbqq9Bfdj3LEEEAqxqbyPekMPvRqb3P8dbEPlnV4wJlEhngInwUWV2yHGYQ7E3DFJnTWXNLz8fNkWU7k2PBmWNPBViskwKmANC-jnzQ9sN9FfgyQuaI?purpose=inline)

[heypesto.ai](https://heypesto.ai/?utm_source=chatgpt.com)

**suppliers**

- id
- organization_id
- name
- email
- phone
- tax_number
- address
- payment_terms
- status

**purchase_orders**

- id
- organization_id
- supplier_id
- warehouse_id
- po_number
- status
- order_date
- expected_delivery_date
- subtotal
- tax_amount
- discount_amount
- total_amount
- created_by
- approved_by
- created_at

**purchase_order_items**

- id
- purchase_order_id
- product_variant_id
- ordered_quantity
- received_quantity
- unit_cost
- tax_rate
- line_total

**purchase_receipts**

- id
- organization_id
- purchase_order_id
- receipt_number
- received_by
- received_at
- status

**purchase_receipt_items**

- id
- receipt_id
- purchase_order_item_id
- product_variant_id
- received_quantity
- accepted_quantity
- rejected_quantity
- warehouse_location_id
- lot_id

Support partial receiving. If a business orders 100 units and receives 60 today, the purchase order must remain partially received with 40 units outstanding.

Receiving accepted goods creates inventory movements. Rejected goods must not increase sellable stock.

### **4.8 Sales schema**

**customers**

- id
- organization_id
- name
- email
- phone
- billing_address
- shipping_address
- tax_number

**sales_orders**

- id
- organization_id
- customer_id
- warehouse_id
- order_number
- status
- subtotal
- discount
- tax_amount
- total_amount
- created_by
- created_at

**sales_order_items**

- id
- sales_order_id
- product_variant_id
- ordered_quantity
- fulfilled_quantity
- unit_price
- discount
- tax_rate
- line_total

**inventory_reservations**

- id
- organization_id
- sales_order_id
- product_variant_id
- warehouse_location_id
- quantity
- status
- expires_at
- created_at

A confirmed sales order can reserve inventory without immediately reducing physical on-hand quantity.

The actual stock issue happens when goods are dispatched, according to the configured fulfilment policy.

### **4.9 Other essential tables**

| Table                 | Purpose                               |
| --------------------- | ------------------------------------- |
| stock_transfers       | Transfer header                       |
| stock_transfer_items  | Products and quantities transferred   |
| stock_counts          | Physical stock count sessions         |
| stock_count_items     | Expected versus counted quantities    |
| stock_adjustments     | Approved manual corrections           |
| sales_returns         | Customer returns                      |
| sales_return_items    | Returned products and conditions      |
| purchase_returns      | Goods returned to suppliers           |
| inventory_cost_layers | Historical inventory valuation layers |
| audit_logs            | User and system activity              |
| notifications         | User notifications                    |
| attachments           | Documents and invoices                |
| webhook_endpoints     | External integrations                 |
| webhook_deliveries    | Delivery attempts and results         |
| subscriptions         | SaaS plan information                 |
| usage_records         | Plan usage and limits                 |

For a real financial-grade inventory engine, preserve historical unit costs and use an explicit costing strategy such as moving weighted average or FIFO. Do not recalculate old sales using today's product cost.

## **5. Business workflows — how everything should work**

These workflows are more important than simply creating more pages.

### **Workflow A: Purchasing and receiving**

\#chatgpt-mermaid-\_r_fm\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_fm\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_fm\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_fm\_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-\_r_fm\_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_fm\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_fm\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_fm\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_fm\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_fm\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fm\_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fm\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_fm\_ p{margin:0;}#chatgpt-mermaid-\_r_fm\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .cluster-label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .cluster-label span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_fm\_ .label text,#chatgpt-mermaid-\_r_fm\_ span{fill:rgb(237, 237, 237);color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .node rect,#chatgpt-mermaid-\_r_fm\_ .node circle,#chatgpt-mermaid-\_r_fm\_ .node ellipse,#chatgpt-mermaid-\_r_fm\_ .node polygon,#chatgpt-mermaid-\_r_fm\_ .node path{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .rough-node .label text,#chatgpt-mermaid-\_r_fm\_ .node .label text,#chatgpt-mermaid-\_r_fm\_ .image-shape .label,#chatgpt-mermaid-\_r_fm\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_fm\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .rough-node .label,#chatgpt-mermaid-\_r_fm\_ .node .label,#chatgpt-mermaid-\_r_fm\_ .image-shape .label,#chatgpt-mermaid-\_r_fm\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_fm\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_fm\_ .root .anchor path{fill:rgb(175, 175, 175)!important;stroke-width:0;stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fm\_ .arrowheadPath{fill:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fm\_ .edgePath .path{stroke:rgb(175, 175, 175);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .flowchart-link{stroke:rgb(175, 175, 175);fill:none;}#chatgpt-mermaid-\_r_fm\_ .edgeLabel{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_fm\_ .edgeLabel p{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fm\_ .edgeLabel rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fm\_ .labelBkg{background-color:rgba(0, 0, 0, 0.5);}#chatgpt-mermaid-\_r_fm\_ .cluster rect{fill:rgb(48, 48, 48);stroke:rgba(255, 255, 255, 0.15);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .cluster text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ .cluster span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(48, 48, 48);border:1px solid rgba(255, 255, 255, 0.15);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_fm\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fm\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_fm\_ .icon-shape,#chatgpt-mermaid-\_r_fm\_ .image-shape{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_fm\_ .icon-shape p,#chatgpt-mermaid-\_r_fm\_ .image-shape p{background-color:rgb(0, 0, 0);padding:2px;}#chatgpt-mermaid-\_r_fm\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_fm\_ .image-shape .label rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fm\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_fm\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_fm\_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_fm\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_fm\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_fm\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_fm\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fm\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_fm\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fm\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_fm\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_fm\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_fm\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_fm\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .node rect,#chatgpt-mermaid-\_r_fm\_ .node circle,#chatgpt-mermaid-\_r_fm\_ .node ellipse,#chatgpt-mermaid-\_r_fm\_ .node polygon,#chatgpt-mermaid-\_r_fm\_ .node path{fill:rgb(0, 40, 77);stroke:rgba(255, 255, 255, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_fm\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_fm\_ .mermaid-decision .label-container{fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_fm\_ .edgePaths .flowchart-link{stroke:rgb(175, 175, 175);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_fm\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fm\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}Create Purchase OrderSubmit for ApprovalApproved?Rejected / RevisedSend to SupplierGoods ArriveInspect Quantity and QualityRecord Accepted GoodsCreate Inventory MovementsUpdate Stock BalancesRemaining Quantity?Partially ReceivedPurchase Order CompletedNoYesYesNo

### **Workflow B: Sales and fulfilment**

\#chatgpt-mermaid-\_r_fn\_{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;fill:rgb(237, 237, 237);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_fn\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_fn\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_fn\_ .error-icon{fill:rgb(48, 48, 48);}#chatgpt-mermaid-\_r_fn\_ .error-text{fill:rgb(237, 237, 237);stroke:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_fn\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_fn\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_fn\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_fn\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_fn\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fn\_ .marker.cross{stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fn\_ svg{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:16px;}#chatgpt-mermaid-\_r_fn\_ p{margin:0;}#chatgpt-mermaid-\_r_fn\_ .label{font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .cluster-label text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .cluster-label span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_fn\_ .label text,#chatgpt-mermaid-\_r_fn\_ span{fill:rgb(237, 237, 237);color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .node rect,#chatgpt-mermaid-\_r_fn\_ .node circle,#chatgpt-mermaid-\_r_fn\_ .node ellipse,#chatgpt-mermaid-\_r_fn\_ .node polygon,#chatgpt-mermaid-\_r_fn\_ .node path{fill:rgb(9, 23, 44);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .rough-node .label text,#chatgpt-mermaid-\_r_fn\_ .node .label text,#chatgpt-mermaid-\_r_fn\_ .image-shape .label,#chatgpt-mermaid-\_r_fn\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_fn\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .rough-node .label,#chatgpt-mermaid-\_r_fn\_ .node .label,#chatgpt-mermaid-\_r_fn\_ .image-shape .label,#chatgpt-mermaid-\_r_fn\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_fn\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_fn\_ .root .anchor path{fill:rgb(175, 175, 175)!important;stroke-width:0;stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fn\_ .arrowheadPath{fill:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fn\_ .edgePath .path{stroke:rgb(175, 175, 175);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .flowchart-link{stroke:rgb(175, 175, 175);fill:none;}#chatgpt-mermaid-\_r_fn\_ .edgeLabel{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_fn\_ .edgeLabel p{background-color:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fn\_ .edgeLabel rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fn\_ .labelBkg{background-color:rgba(0, 0, 0, 0.5);}#chatgpt-mermaid-\_r_fn\_ .cluster rect{fill:rgb(48, 48, 48);stroke:rgba(255, 255, 255, 0.15);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .cluster text{fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ .cluster span{color:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";font-size:12px;background:rgb(48, 48, 48);border:1px solid rgba(255, 255, 255, 0.15);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_fn\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(237, 237, 237);}#chatgpt-mermaid-\_r_fn\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_fn\_ .icon-shape,#chatgpt-mermaid-\_r_fn\_ .image-shape{background-color:rgb(0, 0, 0);text-align:center;}#chatgpt-mermaid-\_r_fn\_ .icon-shape p,#chatgpt-mermaid-\_r_fn\_ .image-shape p{background-color:rgb(0, 0, 0);padding:2px;}#chatgpt-mermaid-\_r_fn\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_fn\_ .image-shape .label rect{opacity:0.5;background-color:rgb(0, 0, 0);fill:rgb(0, 0, 0);}#chatgpt-mermaid-\_r_fn\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_fn\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_fn\_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_fn\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_fn\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_fn\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_fn\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fn\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_fn\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_fn\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_fn\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_fn\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_fn\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_fn\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .node rect,#chatgpt-mermaid-\_r_fn\_ .node circle,#chatgpt-mermaid-\_r_fn\_ .node ellipse,#chatgpt-mermaid-\_r_fn\_ .node polygon,#chatgpt-mermaid-\_r_fn\_ .node path{fill:rgb(0, 40, 77);stroke:rgba(255, 255, 255, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_fn\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_fn\_ .mermaid-decision .label-container{fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_fn\_ .edgePaths .flowchart-link{stroke:rgb(175, 175, 175);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_fn\_ .marker{fill:rgb(175, 175, 175);stroke:rgb(175, 175, 175);}#chatgpt-mermaid-\_r_fn\_ :root{--mermaid-font-family:-apple-system-body,ui-sans-serif,-apple-system,system-ui,"Segoe UI",Helvetica,"Apple Color Emoji",Arial,sans-serif,"Segoe UI Emoji","Segoe UI Symbol";}Create Sales OrderCheck AvailabilityEnough Stock?Backorder / Reject / PartialReserve InventoryPick ItemsPack ItemsDispatchPost Stock IssueComplete OrderNoYes

### **Workflow C: Warehouse transfer**

1. Employee requests transfer.
2. Manager approves transfer if required.
3. Source warehouse reserves or stages the stock.
4. Warehouse employee dispatches the stock.
5. Transfer becomes in transit.
6. Destination warehouse receives and verifies stock.
7. Both sides of the movement are recorded.
8. Discrepancies are flagged for investigation.

### **Workflow D: Physical stock count**

1. Manager starts a count session.
2. System captures expected stock.
3. Employee scans or counts actual inventory.
4. System calculates variance.
5. Large discrepancies require approval.
6. Approved adjustments create ledger movements.
7. Count session is closed and audit history retained.

## **6. User interface and experience improvements**

Your existing navigation is a good starting point, but the product needs to become operationally oriented.

[Next.js Inventory Management Kit | TheFrontKit](https://images.openai.com/static-rsc-4/x_lZ6gINhbRY1brlpHGjmEdLqsQHlszBfwhefap_WW2dTJWckpRZBacOMjqUpYfemVNxKDEsO23imDP6XnJI0LHAKQf-GzwTgvtTNASoszMtwpqYAnl7PxcCs5WXA3oYq3xiQvCrR4t5e8zz8mbu3_5TQnjsOMek6IPAC9g-bkw?purpose=inline)

[Catalog Management designs, themes, templates and downloadable graphic elements on Dribbble](https://images.openai.com/static-rsc-4/6o1BsoKCrJ_hOZcD0FhNXjl8Pm3BrtQ5rSYEdKdo_obl5vdfp_1ws7TSPrMlhGZKWoYWMiL_dZHmUVSJYDGlgCKaHnZamXmnSWFq92BgeidhkqB9mqVn7KXRmbBa1fGq358FX1jP6GrsmLYWA7X_flcNNzi806hIs5Edl7XC3Rw?purpose=inline)

[Pacioli ERP | Sistema de Facturación Electrónica DGII para República Dominicana](https://images.openai.com/static-rsc-4/wVK1iaLeXnmRBTj8zyqIGS2C789j0GEYm1shEB19s-tVLp8noKsWrDh8_y7X26zNWAswjzRdpo1pbcOIbFWZx18FVU2E4YdcTkt9TfabaYi4Q66Oj3oLAUOKlPkKhOOcBQV9j94EyVexCCo_iQrJ4_VePADnuziOMI49obRlZvY?purpose=inline)

16

### **Recommended navigation**

```
STOCKROOM

WORKSPACE
  Overview
  Activity

CATALOG
  Products
  Categories
  Variants
  Barcodes

INVENTORY
  Stock overview
  Stock movements
  Adjustments
  Reservations
  Stock counts
  Transfers

WAREHOUSE
  Warehouses
  Locations
  Bin management

SALES
  Orders
  Customers
  Returns

PURCHASING
  Purchase orders
  Goods receiving
  Suppliers
  Supplier returns

ANALYTICS
  Inventory reports
  Sales reports
  Purchase reports
  Valuation
  Forecasting

SETTINGS
  Organization
  Team & permissions
  Integrations
  API keys
  Billing
```

### **Dashboard improvements**

Your current dashboard has basic KPIs. Expand it into an actual decision-making interface.

**Top KPI cards**

- Total inventory value.
- Total active SKUs.
- Available stock.
- Reserved stock.
- Low-stock items.
- Out-of-stock items.
- Open purchase orders.
- Pending sales orders.

**Analytics**

- Inventory value over time.
- Sales trends.
- Fast-moving products.
- Slow-moving products.
- Dead stock.
- Stock turnover.
- Purchase versus sales comparison.
- Warehouse-level inventory distribution.

**Action center**

- 12 products need replenishment.
- 3 purchase orders awaiting approval.
- 2 shipments awaiting receiving.
- 4 stock count discrepancies.
- 1 batch approaching expiry.

These are illustrative examples of dashboard content, not actual values.

### **Product details page**

Each product should have a dedicated page with tabs:

1. Overview.
2. Variants.
3. Stock by warehouse.
4. Movement history.
5. Purchase history.
6. Sales history.
7. Supplier information.
8. Documents and attachments.

Clicking a product should answer practically every question about its stock and history.

## **7. API architecture**

Stockroom should be API-first. The frontend should not contain inventory business logic.

The same APIs should eventually power:

- Web dashboard.
- Mobile warehouse application.
- Barcode scanner interface.
- Third-party ecommerce integrations.
- External reporting tools.

Use REST initially. You can add webhooks and integrations without introducing GraphQL prematurely.

### **API route specification**

Base path:

`/api/v1`

| Method | Endpoint                            | Purpose                       |
| ------ | ----------------------------------- | ----------------------------- |
| GET    | `/organizations`                    | List accessible organizations |
| POST   | `/organizations`                    | Create organization           |
| GET    | `/products`                         | List products                 |
| POST   | `/products`                         | Create product                |
| GET    | `/products/:id`                     | Product details               |
| PATCH  | `/products/:id`                     | Update product                |
| GET    | `/inventory/balances`               | Stock balances                |
| GET    | `/inventory/movements`              | Movement history              |
| POST   | `/inventory/adjustments`            | Adjust stock                  |
| GET    | `/warehouses`                       | List warehouses               |
| POST   | `/warehouses`                       | Create warehouse              |
| POST   | `/inventory/transfers`              | Create transfer               |
| POST   | `/inventory/transfers/:id/dispatch` | Dispatch transfer             |
| POST   | `/inventory/transfers/:id/receive`  | Receive transfer              |
| POST   | `/purchase-orders`                  | Create PO                     |
| POST   | `/purchase-orders/:id/approve`      | Approve PO                    |
| POST   | `/purchase-orders/:id/receive`      | Receive goods                 |
| POST   | `/sales-orders`                     | Create sales order            |
| POST   | `/sales-orders/:id/confirm`         | Confirm order                 |
| POST   | `/sales-orders/:id/fulfill`         | Fulfil order                  |
| POST   | `/sales-orders/:id/ship`            | Ship order                    |
| POST   | `/stock-counts`                     | Start physical count          |
| POST   | `/stock-counts/:id/submit`          | Submit count                  |
| POST   | `/stock-counts/:id/approve`         | Approve variance              |

### **API behaviour requirements**

Every mutation should:

- Validate the current user's permissions.
- Validate organization ownership.
- Validate the current document status.
- Validate inventory availability.
- Use database transactions.
- Support idempotency for retryable requests.
- Record who performed the action.
- Return a consistent response structure.

Example:

```
{
  "success": true,
  "data": {
    "movement_id": "uuid",
    "product_id": "uuid",
    "quantity_changed": 10,
    "quantity_available": 45
  },
  "meta": {
    "request_id": "req_123"
  }
}
```

Use pagination, filtering, sorting and search on all large collection endpoints.

## **8. Technology and infrastructure**

I would choose a modular monolith initially rather than microservices.

You are building this as an individual developer. Microservices will create deployment, debugging and consistency problems before you have enough customers to justify them.

**Recommended architecture**

**Stockroom Web Application**

React / TypeScript · Dashboard · Operations

**Backend API**

Authentication · Tenant isolation · Permissions · Validation

**Business modules**

Catalog, inventory, purchasing, sales, warehouse, reporting

**Background workers**

Notifications, exports, webhooks, scheduled reports

**PostgreSQL**

Authoritative records · Ledger · Balances · Tenant isolation

**Redis**

Caching and job queues

**Object storage**

Invoices, images, documents

### **Suggested stack**

| Layer             | Recommendation                                                     |
| ----------------- | ------------------------------------------------------------------ |
| Frontend          | React + TypeScript                                                 |
| UI                | Tailwind CSS + reusable components                                 |
| Backend           | Node.js + TypeScript + NestJS                                      |
| Database          | PostgreSQL                                                         |
| Database access   | Prisma or Drizzle                                                  |
| Cache             | Redis                                                              |
| Background jobs   | BullMQ                                                             |
| Authentication    | Secure sessions or short-lived access tokens with refresh rotation |
| File storage      | S3-compatible object storage                                       |
| Charts            | Recharts                                                           |
| API documentation | OpenAPI / Swagger                                                  |
| Testing           | Vitest + Playwright                                                |
| Deployment        | Railway initially                                                  |
| Error monitoring  | Sentry                                                             |
| Logging           | Structured application logs                                        |

**Important THESAGRA decision:** Your current Stockroom interface already advertises a THESAGRA connection. Preserve that integration as a distinct database adapter. However, don't make THESAGRA the sole production database for inventory until it reliably supports the transactional guarantees, constraints, concurrent updates, indexing, backups and recovery this product needs. PostgreSQL is the recommended operational source of truth in this specification.

You can subsequently build a THESAGRA adapter or analytical synchronization layer without compromising stock accuracy.

### **Suggested backend folder structure**

```
backend/
│
├── src/
│   ├── modules/
│   │   ├── auth/
│   │   ├── organizations/
│   │   ├── users/
│   │   ├── permissions/
│   │   ├── products/
│   │   ├── categories/
│   │   ├── inventory/
│   │   ├── warehouses/
│   │   ├── purchasing/
│   │   ├── suppliers/
│   │   ├── sales/
│   │   ├── customers/
│   │   ├── transfers/
│   │   ├── stock-counts/
│   │   ├── returns/
│   │   ├── reports/
│   │   ├── notifications/
│   │   ├── integrations/
│   │   └── billing/
│   │
│   ├── common/
│   ├── database/
│   ├── events/
│   ├── workers/
│   ├── middleware/
│   ├── config/
│   └── main.ts
│
├── migrations/
├── tests/
├── Dockerfile
└── package.json
```

Each module should own its business rules and repository access. Modules communicate through application services or domain events rather than directly modifying another module's tables.

## **9. Security and SaaS requirements**

A commercial product must treat security as a foundational feature.

### **Authentication**

- Email and password registration.
- Email verification.
- Password reset.
- Session management.
- Logout from all devices.
- Optional Google OAuth.
- Optional MFA.
- Login rate limiting.

### **Roles and permissions**

Suggested default roles:

| Role               | Permissions                   |
| ------------------ | ----------------------------- |
| Owner              | Everything, including billing |
| Admin              | Business administration       |
| Inventory manager  | Products, stock, transfers    |
| Warehouse staff    | Receiving, picking, counting  |
| Purchasing manager | Suppliers and purchase orders |
| Sales staff        | Customers and sales orders    |
| Viewer             | Read-only access              |

Make permissions configurable.

For example, warehouse staff should not automatically have permission to change product prices or view subscription billing.

### **Audit system**

Record:

- Who made the change.
- Which organization it belongs to.
- What entity changed.
- Previous and new values where appropriate.
- Timestamp.
- Request ID.
- Source device or IP where justified.

Audit logs must be protected against ordinary user modification.

### **Data protection**

- TLS for all network traffic.
- Encryption at rest through infrastructure.
- Secure password hashing.
- Strict organization-level data isolation.
- Backup and restore testing.
- Rate limiting.
- Input validation.
- Secure file upload handling.
- Secret management.
- Dependency vulnerability scanning.

## **10. SaaS monetization**

You should build Stockroom as a product with a free trial and paid plans, not just an application with a login screen.

Suggested initial pricing hypothesis for the Indian market:

| Feature          | Starter | Growth  | Business |
| ---------------- | ------- | ------- | -------- |
| Monthly price    | ₹499    | ₹1,499  | ₹3,999   |
| Products         | 250     | 2,500   | 20,000   |
| Warehouses       | 1       | 3       | 10       |
| Team members     | 2       | 5       | 20       |
| Purchase orders  | Yes     | Yes     | Yes      |
| Sales orders     | Yes     | Yes     | Yes      |
| Stock transfers  | —       | Yes     | Yes      |
| Advanced reports | —       | Yes     | Yes      |
| API access       | —       | Limited | Yes      |
| Audit history    | 30 days | 1 year  | Extended |

These are proposed test prices, not verified market prices. Validate willingness to pay with actual businesses before committing to pricing.

### **Subscription architecture**

You need:

- Plans.
- Subscriptions.
- Trial periods.
- Billing cycles.
- Payment status.
- Invoices.
- Usage limits.
- Feature entitlements.
- Cancellation and renewal.
- Payment failure handling.

For India, investigate a payment gateway such as Razorpay for subscription billing.

Do not simply hide a UI feature when a user exceeds their plan. Enforce entitlements in the backend.

## **11. Features that can differentiate Stockroom**

This is where I would make the product more than another inventory CRUD application.

[Buy Zebra MC2200 Mobile Computer 1D/2D Wireless Barcode Scanner  – SRK Innovation](https://images.openai.com/static-rsc-4/VEUGMDadC3MdbGDk97jAiOcm7qZFoMI3yZXclcJ3iAY1TBA1N0NASVIOBkQ8uhCOxUViWpKaw2SCSRLAfqZ7LY5_ifdWI3MtiK-okMzk32sJxGaXhdCS4JFfosHMr-6rf_Cexo_xf3XELk-05RmUnbuzWAxcDKG1_htK_te9NWA?purpose=inline)

**1. Barcode-first operations**

Scan products to receive, pick, transfer and count inventory. Support USB scanners and phone cameras.

High priority

[AI-Driven Inventory Forecasting for Manufacturers](https://images.openai.com/static-rsc-4/tQ5drrAT4ObcPKnDcJ8M0qxKAIIlAM5FFkNnVLtNJgwVXi9Rlp2R2yUrdKhexF41UCEwY0hQDAhb9gBPBQcwJX-FjGOc20D9KpHqUFHk8GipWWhQTQf25JuU9XOBodhic7zFQLbkDrqH29YxI2ZYIr5TD_cvhzWxp4hxWyx6DHc?purpose=inline)

**2. Intelligent replenishment**

Calculate reorder suggestions using sales velocity, lead time, safety stock and outstanding purchase orders.

High priority

[Indian Pharmacy Software: H1 Register + CDSCO Compliance](https://images.openai.com/static-rsc-4/krUNM7hqkElu-T1hihkx6a2dGYPHS1xIO1OjCEw0Diqu5g1lV1QEwJlkddVruC7Sw5xgMLK8ZZkej8vi7x4Tul8eNrPLLztdAUlWbQPTrQz7nlIe_EXy5rTqpmuxBvxZJOUifwrhzKUCNLtC3fgoRuroMfm6r2MQp5hLEku_vRo?purpose=inline)

**3. Expiry and batch intelligence**

Identify expiring batches, enforce FEFO picking and generate expiry notifications.

Expansion

**4. Stockroom AI assistant**

Allow business owners to ask questions such as "Which products are likely to run out next week?" or "What is my slow-moving inventory?"

Advanced

[Mobile Inventory UX for Barcode Scanning & Transfers by UITOP on Dribbble](https://images.openai.com/static-rsc-4/XO2LuXxzlJin6012p2sC_6zlfftdUMABMIvclje_ExmFx4PMFIPpPR7leQBs_RZAhac2fHronQFz5FRe5tth9cpaSa7kCVLBy66DXVbEm3skTCfmehFALTpXLjBEvA7GPwnG41rjU50DDubuRHWNL24J2h9YGzfYjF1LO-Fr1nY?purpose=inline)

**5. Offline warehouse mode**

Let staff capture scans and counts without connectivity, then synchronize safely when online.

Advanced

### **AI implementation — do it properly**

Don't add an AI chatbot just to claim the product has AI.

Build an analytics layer first.

Examples:

- Reorder recommendations based on actual demand.
- Unusual inventory movement detection.
- Dead-stock identification.
- Demand forecasting.
- Natural-language reports.
- Supplier performance analysis.

AI should read authorized business data through controlled reporting tools. It should never directly execute arbitrary SQL or change stock quantities.

For example:

User: "Which products should I reorder this week?"

The assistant:

1. Reads available stock.
2. Reads sales velocity.
3. Checks supplier lead times.
4. Checks open purchase orders.
5. Calculates suggested reorder quantities.
6. Explains the recommendation.
7. Requests approval before creating a purchase order.

That is a genuine business application of AI.

## **12. Development roadmap**

I would develop this in carefully defined phases. Don't attempt to implement 25 modules simultaneously.

1. **Phase 1 — Establish the foundation**

   P0 · Must build first
   - Organization registration and workspace creation.
   - Multi-tenant authentication.
   - Team members and permissions.
   - Product catalog with variants.
   - Categories and barcodes.
   - PostgreSQL schema and migrations.
   - Inventory ledger and balance engine.
   - Dashboard connected to real data.

   **Completion condition:** Two different businesses can use Stockroom without accessing each other's data.
2. **Phase 2 — Complete inventory operations**

   P0
   - Multiple warehouses.
   - Warehouse locations.
   - Stock adjustments.
   - Stock transfers.
   - Inventory reservations.
   - Batch and serial tracking.
   - Physical stock counts.
   - Movement history.

   **Completion condition:** Every stock change is traceable and balances remain consistent.
3. **Phase 3 — Purchasing and sales**

   P0
   - Supplier management.
   - Purchase orders.
   - Purchase approvals.
   - Partial goods receiving.
   - Customer management.
   - Sales orders.
   - Stock reservations.
   - Picking and dispatch.
   - Sales and purchase returns.

   **Completion condition:** A business can manage its complete purchase-to-sale lifecycle.
4. **Phase 4 — Business intelligence**

   P1
   - Inventory valuation.
   - Sales analytics.
   - Stock turnover.
   - Dead-stock reports.
   - Reorder recommendations.
   - Supplier performance.
   - CSV and PDF exports.
   - Scheduled reports.

   **Completion condition:** Business owners can make purchasing and inventory decisions using reliable data.
5. **Phase 5 — SaaS commercialization**

   P1/P2
   - Subscription management.
   - Payment integration.
   - Usage limits.
   - Organization onboarding.
   - Email notifications.
   - Public API.
   - Webhooks.
   - Integration documentation.
   - Customer support tools.

   **Completion condition:** An external business can register, subscribe, onboard its team and independently operate Stockroom.
6. **Phase 6 — Advanced intelligence**

   P2
   - AI inventory assistant.
   - Demand forecasting.
   - Predictive replenishment.
   - Offline scanning.
   - Mobile warehouse experience.
   - Ecommerce integrations.
   - Advanced automation.

   **Completion condition:** Stockroom provides measurable value beyond conventional inventory tracking.

## **13. Testing requirements**

This is non-negotiable. Inventory software has to be trustworthy.

| Test scenario               | Expected result                         |
| --------------------------- | --------------------------------------- |
| Receive 100 units           | On-hand increases by 100                |
| Sell 10 units               | On-hand decreases by 10 when dispatched |
| Reserve 20 units            | Available decreases by 20               |
| Cancel reservation          | Available increases by 20               |
| Transfer 10 units           | Source decreases, destination increases |
| Receive partial PO          | Only received quantity enters stock     |
| Attempt negative stock      | Rejected unless backorders are enabled  |
| Duplicate API request       | No duplicate movement                   |
| Unauthorized adjustment     | Rejected                                |
| Cross-tenant product access | Rejected                                |
| Return damaged goods        | Added to damaged/quarantine stock       |
| Physical count discrepancy  | Requires appropriate approval           |
| Reverse movement            | Original movement remains in history    |
| Concurrent sales            | No overselling beyond configured policy |

### **Particularly important: concurrency testing**

Imagine two employees simultaneously sell the last 5 units of a product.

Your system must not allow both transactions to successfully sell those same 5 units.

Test concurrent requests using actual database transactions, locks and idempotency controls.

### **Production-readiness criteria**

Before public launch:

- Automated unit and integration tests.
- End-to-end tests for purchasing and sales.
- Tenant isolation tests.
- Load tests for stock operations.
- Backup restoration test.
- Database migration test.
- API authentication and authorization tests.
- Error monitoring.
- Health checks.
- Production logging.

## **14. Product acceptance criteria**

Use these as your definition of done.

**Stockroom release checklist**

0/17 complete

A new business can register and create its workspace.

A user can invite employees and assign permissions.

A business can create products, variants and SKUs.

Products can be assigned to multiple warehouses.

Stock can be received through purchase orders.

Purchase orders support partial receiving.

Sales orders can reserve and fulfil stock.

Transfers have dispatch and receiving stages.

Every inventory change produces an immutable movement record.

Stock balances reconcile with the movement ledger.

Physical counts can be submitted and approved.

Returns distinguish sellable and damaged stock.

Reports show accurate inventory valuation.

Users cannot access another organization's data.

Subscription plans and limits are enforced by the backend.

APIs and webhooks are documented.

A new customer can onboard without developer assistance.

Reset checklist

## **15. Important product decisions**

There are a few decisions I would lock before writing more code.

| Decision             | Recommendation                                       |
| -------------------- | ---------------------------------------------------- |
| Product architecture | Modular monolith                                     |
| Tenant model         | Shared database, organization-scoped records and RLS |
| Inventory authority  | Append-only movement ledger                          |
| Balance calculation  | Transactionally maintained balance table             |
| Database             | PostgreSQL                                           |
| Warehouse model      | Multiple warehouses and hierarchical locations       |
| Costing              | Moving weighted average initially; FIFO as an option |
| Sales stock handling | Reservation followed by dispatch                     |
| Receiving            | Partial receiving supported                          |
| Authentication       | Organization membership and RBAC                     |
| Integration          | Versioned REST API and webhooks                      |
| Deployment           | Railway initially                                    |
| SaaS model           | Trial + subscription plans                           |

One additional decision: do not turn this into an accounting application immediately. Track inventory costs, purchase costs and sales values, but leave full accounting, payroll and tax filing to future integrations.

## **16. Recommended repository documentation**

I would keep the development specification in your repository instead of letting all the requirements live in chat.

Suggested structure:

```
stockroom/
│
├── README.md
│
├── docs/
│   ├── PRODUCT_VISION.md
│   ├── PRODUCT_REQUIREMENTS.md
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── DATABASE_SCHEMA.md
│   ├── INVENTORY_ENGINE.md
│   ├── PURCHASING_WORKFLOW.md
│   ├── SALES_WORKFLOW.md
│   ├── WAREHOUSE_MANAGEMENT.md
│   ├── API_SPECIFICATION.md
│   ├── SECURITY_AND_RBAC.md
│   ├── SAAS_BILLING.md
│   ├── TESTING_STRATEGY.md
│   ├── DEPLOYMENT.md
│   └── ROADMAP.md
│
├── backend/
├── frontend/
├── infrastructure/
└── tests/
```

This makes the project maintainable and gives future contributors a clear understanding of the system.

## **17. My recommendation: what you should actually build next**

Don't start with AI, subscriptions or fancy analytics.

Your biggest engineering challenge is the inventory engine.

I'd prioritize these five deliverables:

Start here

**Next engineering milestone**

# **Stockroom Core Engine**

The foundation everything else depends on.

**1. Database foundation**

Organization, product, warehouse, location and inventory tables.

**2. Transaction engine**

Movement ledger, balance updates, database locking and idempotency.

**3. Purchasing engine**

Purchase orders, partial receipts and supplier management.

**4. Sales engine**

Order lifecycle, reservation and fulfilment.

**5. Reconciliation**

Background checks that verify inventory balances against ledger entries.

### **A final thought about the product**

You already have THESAGRA and Stockroom as two separate development efforts.

I would use them to develop different engineering strengths:

- **THESAGRA:** Database internals, persistence, query execution and storage.
- **Stockroom:** Business architecture, transactional systems, multi-tenancy, API design, distributed operations and eventually AI-powered business intelligence.

That combination can become a very strong engineering portfolio. More importantly, Stockroom has a plausible commercial use case rather than being another demonstration project.

### **References for the architecture**

These are useful technical references when implementing the specification:

1. [Inventory database design and best practices](https://www.cleverence.com/articles/for-business/inventory-management-database-6392/?utm_source=chatgpt.com) — ledger, schema, concurrency and traceability.
2. [Inventory database architecture](https://www.cleverence.com/articles/for-business/inventory-database-4827/?utm_source=chatgpt.com) — stock balances, movements and tracking.
3. [SAP warehouse and inventory management](https://help.sap.com/doc/9f8b1e91e4a442499364d2b49c8d4bdb/2025/en-US/FSD_CLOUD_PE_2025_latest.pdf?utm_source=chatgpt.com) — warehouse hierarchy, bins, batch and serial tracking.
4. [Inventory application architecture example](https://inventory.suvishaz.com/inventory/architecture?utm_source=chatgpt.com) — modular monolith, tenant isolation and ledger architecture.
5. [Multi-tenant inventory SaaS architecture](https://www.weblineindia.com/blog/multi-tenant-saas-inventory-system-on-aws/?utm_source=chatgpt.com) — SaaS security, reporting and integrations.

**One thing I want to establish before we start implementation:** I would preserve your existing Stockroom application and evolve it rather than throwing away the work you've already done.

The next practical step is to turn this specification into a repository-specific implementation plan, mapping your existing frontend, backend and THESAGRA connection against the target architecture, so that every change has a clear purpose and you don't end up rewriting working features.

## Repository-specific phased delivery plan

This roadmap applies the feature brief to the current Stockroom repository. The initial customer focus is **retail/ecommerce businesses and wholesale/distributors**. The product should be globally configurable; country-specific tax compliance must be implemented and verified for explicitly supported jurisdictions rather than assumed.

### Current implementation baseline

The application has a FastAPI API, a static HTML/CSS/JavaScript dashboard, and a THESAGRA-backed database. Working inventory flows include product management, stock adjustments and movement history, customer sales orders, suppliers, purchase orders, and partial purchase receiving. Schema tables for variants, reservations, transfers, counts, and audit records remain groundwork; many do not yet have complete API or UI workflows.

The Phase 1 foundation now provides one-time owner setup for the existing default workspace, email/password sign-in, expiring revocable sessions, CSRF checks, owner/admin/manager/staff roles, configurable 1-to-30-day manual invitation links, membership management, workspace creation/switching, and organization-scoped access for the current inventory APIs. The web UI includes first-run setup, sign-in, team management, role-aware actions, and workspace switching. API, remote-THESAGRA, isolation, and browser smoke tests pass locally.

Phase 1 is not complete for production: password-reset/email delivery is absent; login throttling is per-process; full warehouse-level access controls and session/account administration remain; and THESAGRA concurrency, crash recovery, backup/restore, and deployment behavior have not passed production gates. Do not deploy this as a commercial or warehouse-critical SaaS.

### Delivery guardrails

- **THESAGRA remains the required database.** Do not silently substitute another database. Before claiming multi-user production readiness, test THESAGRA's atomic transactions, concurrent updates, uniqueness under concurrency, idempotent retries, crash recovery, and tested backup/restore on the actual deployment configuration. If it cannot meet a gate, keep the deployment restricted and label the limitation; do not simulate guarantees in application code.
- Use a modular monolith and preserve working FastAPI workflows. Improve the existing UI as a coherent product rather than throwing it away. Revisit React/TypeScript when the tested API and module boundaries justify that migration.
- Treat the inventory movement ledger as the auditable record of stock changes. Balances are a maintained projection that must reconcile against ledger entries.
- Never trust an organization or warehouse ID supplied by the browser as proof of access. Derive access from the authenticated user and verified memberships on every request.
- Use a shared product UX standard in every phase: clear navigation, task-oriented workflows, searchable/filterable tables, responsive layouts, keyboard accessibility, and explicit loading, empty, success, and error states.

### Phase 0 — Verify foundations and make the data transition safe

**Deliverables**

- Exercise THESAGRA transaction, concurrency, uniqueness, recovery, idempotency, and backup/restore behavior with repeatable tests.
- Document which existing tables are live workflows and which are schema-only.
- Define the one-time bootstrap procedure that assigns the existing default workspace and its legacy data to its first owner without creating a shared default password.
- Establish API and workflow acceptance tests before changing public behavior.

**Exit gate:** there is a tested database capability matrix and a recoverable, verified migration path. Until then, the app remains development-only and must not be presented as production-safe SaaS.

**Status:** local transaction commit/rollback and local/remote API persistence have smoke coverage. Concurrency, crash recovery, idempotency under retry, and backup restoration are still unverified, so this phase remains open.

### Phase 1 — Accounts, organization isolation, permissions, and application shell

**Deliverables**

- **Implemented:** bootstrap the existing default workspace to the first owner using `STOCKROOM_BOOTSTRAP_TOKEN`; add password login, logout, revocable expiring sessions, salted scrypt hashes, HTTP-only same-site cookies, CSRF protection, membership/role checks, and server-side authorization.
- **Implemented:** Owner, Admin, Manager, and Staff roles; create/switch workspaces; create one-time invitation links with configurable 1-to-30-day expiry; update member roles and membership status; enforce tenant scoping for the current products, inventory, sales, purchasing, suppliers, summary, and team API workflows.
- **Implemented:** sign-in/first-run UI, workspace switcher, team page, and permission-aware navigation/actions; view pending/expired invitations and revoke unused links; show member join and last-login times.
- **Implemented:** organization-scoped activity feed with actor name/email and recent product, inventory, supplier, purchase-order, invitation, and membership actions.
- **Remaining:** password reset and invitation email delivery; distributed authentication rate limiting; full account/session management; warehouse-level authorization; broader tenant-isolation coverage for future modules; complete audit coverage for every future mutation.
- Keep authorization enforcement in the API even where the UI hides actions. Do not treat a successful local suite as proof of production readiness.

**Exit gate:** locally verified for unauthenticated rejection, CSRF, role restrictions, invitation acceptance and revocation, member role updates and activity attribution, workspace switching, tenant isolation across products/orders/suppliers/purchase orders/summary, and access to the default workspace. Broader tenant tests and production deployment gates remain open.

### Phase 2 — Reliable catalog and single-warehouse inventory operations

**Deliverables**

- Finish product/catalog workflows: categories, brands, variants, SKU/barcode validation, units of measure, supplier associations, and product detail/history.
- Implement stock-in, stock-out, adjustment reasons, available/reserved/on-hand quantities, low-stock thresholds, and auditable compensating corrections.
- Make stock-changing operations atomic, permission-checked, idempotent where retryable, and attributable to the acting user.
- Add reconciliation checks that compare ledger totals with maintained balances and clearly surface discrepancies.
- Deliver a polished inventory workspace: dashboard, product list/detail, stock levels, movement history, quick actions, and accessible responsive forms.

**Exit gate:** tested stock workflows cannot create negative or double-applied balances, every stock change is traceable, and reconciliation is clean after each tested workflow.

**Status:** implementation is underway. The current slice adds brand/category/unit metadata, a hierarchical category master, product-supplier sourcing, barcode lookup, active/inactive catalog control, actor-attributed movement history, organization-scoped reconciliation, and idempotency for order creation and stock adjustments. Independent inventory-bearing variants, unit conversions, broader stock-operation retry coverage, and the complete catalog/detail UX remain before this phase can pass its exit gate.

### Phase 3 — Complete purchasing and sales workflows for retail and wholesale

**Deliverables**

- Purchasing lifecycle: supplier records, purchase orders, optional approval, expected delivery, partial goods receipts, receipt history, and remaining quantities.
- Sales lifecycle: customer records, draft/confirmed orders, reservation, partial fulfilment, dispatch/completion, cancellation, and returns that create compensating stock movements.
- Support wholesale basics such as customer-specific pricing or price lists, larger multi-line orders, and partial fulfilment without creating a separate inventory engine.
- Record actor, timestamps, status transitions, and source documents in the audit history.
- Design operational screens around the actual work: order queues, receiving, fulfilment, actionable status, and clear recovery from validation errors.

**Progress:** the purchasing workspace now separates purchase orders, suppliers, and new-order creation into task-focused subpages, with visual supplier selection, multi-line orders, expected delivery dates, and tenant-scoped downloadable PDF documents. The catalog has a hierarchical category master with edit and safe deactivation controls. Invitation links support configurable 1-to-30-day expiry. PDF amounts show the configured workspace currency; applicable tax and delivery charges are explicitly not calculated. These UX improvements do not complete the purchasing/sales lifecycle or the phase exit gate.

**Exit gate:** purchase-to-receipt-to-stock and sales-to-reservation-to-fulfilment-to-return are covered end-to-end in API and browser tests, including partial quantities, retries, and invalid status transitions.

### Phase 4 — Warehouse execution

**Deliverables**

- Multiple warehouses and hierarchical locations/bins, with warehouse-level member access.
- Transfer workflow with dispatch and receive steps; in-transit stock remains explicit until received.
- Physical stock counts, submitted variances, approval where required, and ledger-backed posting.
- Barcode-assisted receiving, picking, counting, and transfers.
- Add batch/expiry and serial tracking as explicit product tracking modes where customer research requires them; do not force these fields on every SKU.

**Exit gate:** location balances reconcile across transfers and counts; a user cannot operate in an unauthorized warehouse; partial, lost, and duplicate transfer actions are handled safely.

### Phase 5 — Reporting, valuation, and globally configurable finance

**Deliverables**

- Inventory valuation, stock ageing, fast/slow movers, low-stock/reorder suggestions, and purchase-versus-sales reporting based on defined and tested calculations.
- Date-range filters and reliable CSV export first; add spreadsheet/PDF formats only when their output and currency rules are specified.
- Organization-level locale, timezone, and currency settings, with appropriate currency precision.
- Define a jurisdiction-aware tax and invoice model. Add a tax/invoice integration only for named jurisdictions with verified rules; do not advertise universal tax compliance.

**Exit gate:** every report reconciles to its documented source records, respects organization scope, and has test fixtures for date/timezone and currency precision.

### Phase 6 — SaaS operations and integrations

**Deliverables**

- Subscription plans and billing, entitlement/usage enforcement, product/warehouse/team limits, and invoice/payment status.
- Versioned API, API keys with scoped permissions, webhooks with retry/idempotency behavior, and import/export tools.
- Scheduled alerts for low stock, expiring lots, delayed receipts, and approvals, with notification preferences.
- Production operations: secret management, environment separation, monitoring, structured logs, backup/restore drills, and deployment checks.

**Exit gate:** limits are enforced by the backend, integrations can be revoked and audited, jobs are safe to retry, and operational recovery has been rehearsed. Commercial multi-tenant launch still depends on passing the THESAGRA gate in Phase 0.

### Phase 7 — Forecasting and intelligence

Add demand forecasts, automated replenishment suggestions, dead-stock signals, anomaly detection, and natural-language reporting only after the underlying sales and inventory history is complete, reconciled, and sufficiently representative. Keep recommendations explainable and require human approval before they change stock or place orders.

### How to execute the phases

Build one vertical slice at a time: data model/migration, domain operation, authenticated API, focused tests, audit behavior, and the UI workflow. Do not start the next slice until the current phase's exit gate passes. The first implementation milestone is **Phase 0 followed by Phase 1**, not subscriptions, AI, or additional decorative dashboard work.