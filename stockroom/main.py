import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .store import (
    DuplicateSKU,
    InvalidReceipt,
    InsufficientStock,
    InventoryError,
    InventoryStore,
    PurchaseOrderNotFound,
    ProductNotFound,
    SupplierNotFound,
)


STATIC_DIR = Path(__file__).parent / "static"


class ProductInput(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    unit_price: float = Field(gt=0, allow_inf_nan=False)
    stock_quantity: int = Field(ge=0)
    reorder_level: int = Field(default=5, ge=0)
    barcode: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    category_id: int | None = Field(default=None, gt=0)
    unit_cost: float = Field(default=0, ge=0, allow_inf_nan=False)

class ProductUpdate(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    unit_price: float = Field(gt=0, allow_inf_nan=False)
    reorder_level: int = Field(ge=0)
    barcode: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    category_id: int | None = Field(default=None, gt=0)
    unit_cost: float = Field(default=0, ge=0, allow_inf_nan=False)


class CategoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    parent_id: int | None = Field(default=None, gt=0)


class SupplierInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    contact_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=500)

class OrderItemInput(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class OrderInput(BaseModel):
    customer_name: str = Field(min_length=1, max_length=120)
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)

class StockAdjustmentInput(BaseModel):
    quantity_change: int = Field(ne=0)
    reason: str = Field(min_length=3, max_length=160)

class PurchaseOrderItemInput(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    unit_cost: float = Field(ge=0, allow_inf_nan=False)


class PurchaseOrderInput(BaseModel):
    supplier_id: int = Field(gt=0)
    location_id: int | None = Field(default=None, gt=0)
    expected_at: str | None = Field(default=None, max_length=40)
    items: list[PurchaseOrderItemInput] = Field(min_length=1, max_length=100)


class ReceiptItemInput(BaseModel):
    item_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class PurchaseReceiptInput(BaseModel):
    items: list[ReceiptItemInput] = Field(min_length=1, max_length=100)


def _create_store(database_path=None):
    if database_path is not None:
        return InventoryStore(database_path)

    connection_url = os.environ.get("THESAGRA_URL")
    connection_host = os.environ.get("THESAGRA_HOST")
    remote_settings = (
        "THESAGRA_PORT",
        "THESAGRA_DATABASE",
        "THESAGRA_APP_USERNAME",
        "THESAGRA_APP_PASSWORD",
    )
    has_remote_settings = any(
        os.environ.get(name) for name in remote_settings
    )
    if connection_url and (connection_host or has_remote_settings):
        raise ValueError(
            "Set THESAGRA_URL or separate THESAGRA_HOST settings, not both"
        )
    if connection_url:
        return InventoryStore(
            connection_url=connection_url,
            tls=_tls_enabled(),
            tls_ca=os.environ.get("THESAGRA_TLS_CA") or None,
        )
    if connection_host:
        if "<" in connection_host or ">" in connection_host:
            raise ValueError(
                "THESAGRA_HOST must be the actual private hostname, "
                "not placeholder text"
            )
        try:
            connection_port = int(os.environ.get("THESAGRA_PORT", "5439"))
        except ValueError as exc:
            raise ValueError("THESAGRA_PORT must be an integer") from exc
        if not 1 <= connection_port <= 65535:
            raise ValueError("THESAGRA_PORT must be between 1 and 65535")
        return InventoryStore(
            connection_host=connection_host,
            connection_port=connection_port,
            username=os.environ.get("THESAGRA_APP_USERNAME"),
            password=os.environ.get("THESAGRA_APP_PASSWORD"),
            database=os.environ.get("THESAGRA_DATABASE"),
            tls=_tls_enabled(),
            tls_ca=os.environ.get("THESAGRA_TLS_CA") or None,
        )
    if has_remote_settings:
        raise ValueError(
            "THESAGRA_HOST is required for separate remote connection settings"
        )

    return InventoryStore(
        os.environ.get("THESAGRA_DB_PATH", "stockroom.db")
    )


def _tls_enabled():
    tls_value = os.environ.get("THESAGRA_TLS", "false").strip().lower()
    if tls_value not in ("true", "false", "1", "0", "yes", "no"):
        raise ValueError(
            "THESAGRA_TLS must be true, false, 1, 0, yes, or no"
        )
    return tls_value in ("true", "1", "yes")


def create_app(database_path=None):
    @asynccontextmanager
    async def lifespan(app):
        store = _create_store(database_path)
        app.state.store = store
        try:
            yield
        finally:
            store.close()

    app = FastAPI(
        title="Stockroom",
        description="Inventory and order management powered by THESAGRA.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/products")
    def list_products():
        return app.state.store.list_products()

    @app.post("/api/products", status_code=201)
    def create_product(product: ProductInput):
        try:
            return app.state.store.create_product(**product.model_dump())
        except DuplicateSKU as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.put("/api/products/{product_id}")
    def update_product(product_id: int, product: ProductUpdate):
        try:
            return app.state.store.update_product(
                product_id,
                **product.model_dump(exclude_unset=True),
            )
        except DuplicateSKU as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/orders")
    def list_orders():
        return app.state.store.list_orders()

    @app.post("/api/orders", status_code=201)
    def create_order(order: OrderInput):
        try:
            return app.state.store.create_order(
                order.customer_name,
                [item.model_dump() for item in order.items],
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InsufficientStock as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/products/{product_id}/adjust")
    def adjust_stock(product_id: int, adjustment: StockAdjustmentInput):
        try:
            return app.state.store.adjust_stock(
                product_id,
                **adjustment.model_dump(),
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InsufficientStock as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/stock-movements")
    def list_stock_movements():
        return app.state.store.list_stock_movements()

    @app.get("/api/categories")
    def list_categories():
        return app.state.store.list_categories()

    @app.post("/api/categories", status_code=201)
    def create_category(category: CategoryInput):
        try:
            return app.state.store.create_category(**category.model_dump())
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/suppliers")
    def list_suppliers():
        return app.state.store.list_suppliers()

    @app.post("/api/suppliers", status_code=201)
    def create_supplier(supplier: SupplierInput):
        return app.state.store.create_supplier(**supplier.model_dump())

    @app.get("/api/locations")
    def list_locations():
        return app.state.store.list_locations()

    @app.get("/api/purchase-orders")
    def list_purchase_orders():
        return app.state.store.list_purchase_orders()

    @app.post("/api/purchase-orders", status_code=201)
    def create_purchase_order(purchase_order: PurchaseOrderInput):
        try:
            return app.state.store.create_purchase_order(
                purchase_order.supplier_id,
                [item.model_dump() for item in purchase_order.items],
                location_id=purchase_order.location_id,
                expected_at=purchase_order.expected_at,
            )
        except SupplierNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/purchase-orders/{purchase_order_id}/receive")
    def receive_purchase_order(
        purchase_order_id: int,
        receipt: PurchaseReceiptInput,
    ):
        try:
            return app.state.store.receive_purchase_order(
                purchase_order_id,
                [item.model_dump() for item in receipt.items],
            )
        except PurchaseOrderNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidReceipt as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/summary")
    def summary():
        return app.state.store.summary()

    return app


app = create_app()
