import os
import re
import secrets
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .documents import build_purchase_order_pdf
from .store import (
    AccountConflict,
    CategoryNotFound,
    DuplicateSKU,
    InvalidReceipt,
    InsufficientStock,
    InventoryError,
    InventoryStore,
    InvalidInvitation,
    InvalidStockCount,
    PurchaseOrderNotFound,
    ProductNotFound,
    StockCountNotFound,
    SupplierNotFound,
)
from .security import (
    constant_time_equal,
    hash_password,
    new_token,
    token_digest,
    verify_password,
)


STATIC_DIR = Path(__file__).parent / "static"
_DUMMY_PASSWORD_HASH = hash_password("stockroom-invalid-password")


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
    brand: str | None = Field(default=None, max_length=100)
    base_unit_id: int | None = Field(default=None, gt=0)

class ProductUpdate(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    unit_price: float = Field(gt=0, allow_inf_nan=False)
    reorder_level: int = Field(ge=0)
    barcode: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    category_id: int | None = Field(default=None, gt=0)
    unit_cost: float = Field(default=0, ge=0, allow_inf_nan=False)
    brand: str | None = Field(default=None, max_length=100)
    base_unit_id: int | None = Field(default=None, gt=0)


class ProductStatusInput(BaseModel):
    active: bool


class CategoryInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    parent_id: int | None = Field(default=None, gt=0)


class CategoryStatusInput(BaseModel):
    active: bool


class UnitInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    abbreviation: str = Field(min_length=1, max_length=16)
    measurement_type: str = Field(min_length=1, max_length=32)


class ProductSupplierInput(BaseModel):
    supplier_id: int = Field(gt=0)
    supplier_sku: str | None = Field(default=None, max_length=80)
    unit_cost: float = Field(ge=0, allow_inf_nan=False)
    lead_time_days: int = Field(default=0, ge=0, le=3650)
    is_preferred: bool = False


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


class StockCountItemInput(BaseModel):
    counted_quantity: float = Field(ge=0, le=999999999, allow_inf_nan=False)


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


class BootstrapInput(BaseModel):
    setup_token: str = Field(min_length=20, max_length=256)
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)
    organization_name: str = Field(min_length=1, max_length=160)


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class OrganizationInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class SwitchOrganizationInput(BaseModel):
    organization_id: int = Field(gt=0)


class InvitationInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    role: str = Field(pattern="^(Admin|Manager|Staff)$")
    expires_in_days: int = Field(default=3, ge=1, le=30)


class AcceptInvitationInput(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    name: str = Field(default="", max_length=120)
    password: str = Field(min_length=12, max_length=128)


class ChangePasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class TeamMemberUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(Admin|Manager|Staff)$")
    active: bool | None = None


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


def _normalize_email(value):
    email = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    return email


def _slug_for(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{slug[:48] or 'workspace'}-{secrets.token_hex(4)}"


def create_app(database_path=None, bootstrap_token=None):
    configured_bootstrap_token = (
        bootstrap_token
        if bootstrap_token is not None
        else os.environ.get("STOCKROOM_BOOTSTRAP_TOKEN")
    )
    secure_cookie_setting = os.environ.get("STOCKROOM_COOKIE_SECURE")
    if secure_cookie_setting is not None:
        normalized_secure = secure_cookie_setting.strip().lower()
        if normalized_secure not in ("true", "false", "1", "0", "yes", "no"):
            raise ValueError(
                "STOCKROOM_COOKIE_SECURE must be true, false, 1, 0, yes, or no"
            )
        configured_secure_cookie = normalized_secure in ("true", "1", "yes")
    else:
        configured_secure_cookie = None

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
        version="0.2.0",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    auth_attempts = {}
    auth_attempts_lock = threading.Lock()

    def enforce_rate_limit(scope, request, limit=10):
        client_host = request.client.host if request.client else "unknown"
        key = (scope, client_host)
        now = time.monotonic()
        with auth_attempts_lock:
            recent = [
                attempted_at
                for attempted_at in auth_attempts.get(key, [])
                if now - attempted_at < 600
            ]
            if len(recent) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail="Too many attempts. Try again in a few minutes.",
                )
            recent.append(now)
            auth_attempts[key] = recent

    def clear_rate_limit(scope, request):
        client_host = request.client.host if request.client else "unknown"
        with auth_attempts_lock:
            auth_attempts.pop((scope, client_host), None)

    def cookie_secure(request):
        if configured_secure_cookie is not None:
            return configured_secure_cookie
        return request.url.scheme == "https"

    def set_session_cookies(response, request, token, csrf_token):
        secure = cookie_secure(request)
        response.set_cookie(
            "stockroom_session",
            token,
            max_age=12 * 60 * 60,
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
        )
        response.set_cookie(
            "stockroom_csrf",
            csrf_token,
            max_age=12 * 60 * 60,
            httponly=False,
            secure=secure,
            samesite="lax",
            path="/",
        )

    def clear_session_cookies(response, request):
        secure = cookie_secure(request)
        response.delete_cookie(
            "stockroom_session",
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
        )
        response.delete_cookie(
            "stockroom_csrf",
            httponly=False,
            secure=secure,
            samesite="lax",
            path="/",
        )

    def start_session(response, request, user_id, organization_id):
        token = new_token()
        csrf_token = new_token()
        expires_at = (
            datetime.now(timezone.utc) + timedelta(hours=12)
        ).isoformat(timespec="seconds")
        request.app.state.store.create_auth_session(
            user_id,
            organization_id,
            token_digest(token),
            token_digest(csrf_token),
            expires_at,
        )
        set_session_cookies(response, request, token, csrf_token)

    def current_actor(request: Request):
        raw_token = request.cookies.get("stockroom_session")
        if not raw_token:
            raise HTTPException(status_code=401, detail="Sign in to continue")
        store = request.app.state.store
        actor = store.authenticate_session(
            token_digest(raw_token),
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        if actor is None:
            raise HTTPException(status_code=401, detail="Your session has expired")
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            csrf_cookie = request.cookies.get("stockroom_csrf", "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            if (
                not csrf_cookie
                or not csrf_header
                or not constant_time_equal(csrf_cookie, csrf_header)
                or not constant_time_equal(
                    token_digest(csrf_cookie),
                    actor["csrf_hash"],
                )
            ):
                raise HTTPException(status_code=403, detail="CSRF validation failed")
        return actor

    def permission_required(permission_key):
        def dependency(request: Request):
            actor = current_actor(request)
            if not request.app.state.store.user_has_permission(
                actor["user_id"],
                actor["organization_id"],
                permission_key,
            ):
                raise HTTPException(status_code=403, detail="Permission denied")
            return actor
        return dependency

    def actor_payload(actor):
        return {
            "user": {
                "id": actor["user_id"],
                "name": actor["name"],
                "email": actor["email"],
            },
            "organization": {
                "id": actor["organization_id"],
                "name": actor["organization_name"],
                "slug": actor["organization_slug"],
                "currency": actor.get("organization_currency", "INR"),
            },
            "role": actor["role"],
        }

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/landingpage", include_in_schema=False)
    def landing_page():
        return FileResponse(STATIC_DIR / "landing.html")

    @app.get("/api/auth/bootstrap-status")
    def bootstrap_status(request: Request):
        setup_required = not request.app.state.store.has_registered_users()
        return {
            "setup_required": setup_required,
            "setup_available": bool(configured_bootstrap_token),
        }

    @app.post("/api/auth/bootstrap", status_code=201)
    def bootstrap_owner(payload: BootstrapInput, request: Request):
        if not configured_bootstrap_token:
            raise HTTPException(
                status_code=503,
                detail="Initial setup is disabled; configure STOCKROOM_BOOTSTRAP_TOKEN",
            )
        if not constant_time_equal(
            payload.setup_token,
            configured_bootstrap_token,
        ):
            raise HTTPException(status_code=403, detail="Invalid setup token")
        email = _normalize_email(payload.email)
        password_hash = hash_password(payload.password)
        try:
            account = request.app.state.store.bootstrap_owner(
                payload.name.strip(),
                email,
                password_hash,
                payload.organization_name.strip(),
            )
        except AccountConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        response = JSONResponse(
            status_code=201,
            content={
                "user": {
                    "id": account["user_id"],
                    "name": payload.name.strip(),
                    "email": email,
                },
                "organization": {
                    "id": account["organization_id"],
                    "name": payload.organization_name.strip(),
                    "slug": "default",
                },
                "role": "Owner",
            },
        )
        start_session(
            response,
            request,
            account["user_id"],
            account["organization_id"],
        )
        return response

    @app.post("/api/auth/login")
    def login(payload: LoginInput, request: Request):
        enforce_rate_limit("login", request)
        email = _normalize_email(payload.email)
        user = request.app.state.store.get_user_by_email(email)
        valid = verify_password(
            payload.password,
            user["password_hash"] if user else _DUMMY_PASSWORD_HASH,
        )
        if not user or not valid or user["status"] != "active":
            raise HTTPException(status_code=401, detail="Email or password is incorrect")
        clear_rate_limit("login", request)
        organizations = request.app.state.store.list_user_organizations(user["id"])
        if not organizations:
            raise HTTPException(status_code=403, detail="No active workspace membership")
        organization = organizations[0]
        actor = {
            "user_id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "organization_id": organization["id"],
            "organization_name": organization["name"],
            "organization_slug": organization["slug"],
            "role": organization["role"],
        }
        response = JSONResponse(content=actor_payload(actor))
        start_session(response, request, user["id"], organization["id"])
        return response

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, actor=Depends(current_actor)):
        raw_token = request.cookies.get("stockroom_session")
        request.app.state.store.revoke_auth_session(
            token_digest(raw_token),
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        response = Response(status_code=204)
        clear_session_cookies(response, request)
        return response

    @app.get("/api/auth/me")
    def get_current_user(actor=Depends(current_actor)):
        return actor_payload(actor)

    @app.get("/api/auth/organizations")
    def list_my_organizations(
        request: Request,
        actor=Depends(current_actor),
    ):
        return request.app.state.store.list_user_organizations(actor["user_id"])

    @app.post("/api/auth/switch-organization")
    def switch_organization(
        payload: SwitchOrganizationInput,
        request: Request,
        actor=Depends(current_actor),
    ):
        csrf_token = new_token()
        try:
            request.app.state.store.switch_auth_session_organization(
                actor["session_id"],
                actor["user_id"],
                payload.organization_id,
                token_digest(csrf_token),
            )
        except AccountConflict as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        organizations = request.app.state.store.list_user_organizations(
            actor["user_id"]
        )
        organization = next(
            (item for item in organizations if item["id"] == payload.organization_id),
            None,
        )
        response = JSONResponse(
            content={
                "organization": organization,
                "role": organization["role"],
            }
        )
        response.set_cookie(
            "stockroom_csrf",
            csrf_token,
            max_age=12 * 60 * 60,
            httponly=False,
            secure=cookie_secure(request),
            samesite="lax",
            path="/",
        )
        return response

    @app.post("/api/auth/change-password")
    def change_password(
        payload: ChangePasswordInput,
        request: Request,
        actor=Depends(current_actor),
    ):
        user = request.app.state.store.get_user_by_email(actor["email"])
        if not verify_password(payload.current_password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Current password is incorrect")
        if payload.new_password == payload.current_password:
            raise HTTPException(
                status_code=422,
                detail="Choose a new password different from the current password",
            )
        request.app.state.store.change_user_password(
            actor["user_id"],
            hash_password(payload.new_password),
            token_digest(request.cookies["stockroom_session"]),
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        return {"message": "Password changed"}

    @app.post("/api/auth/accept-invitation", status_code=201)
    def accept_invitation(payload: AcceptInvitationInput, request: Request):
        store = request.app.state.store
        invitation = store.get_organization_invitation(
            token_digest(payload.token)
        )
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not invitation or invitation["expires_at"] <= now:
            raise HTTPException(
                status_code=400,
                detail="The invitation is invalid or has expired",
            )
        email = invitation["email"]
        existing_user = store.get_user_by_email(email)
        if existing_user:
            if not verify_password(payload.password, existing_user["password_hash"]):
                raise HTTPException(
                    status_code=401,
                    detail="Sign in with the invited account's password to accept",
                )
            user_id = existing_user["id"]
        else:
            if len(payload.name.strip()) < 1:
                raise HTTPException(
                    status_code=422,
                    detail="Enter your name to accept this invitation",
                )
            user_id = None
        try:
            accepted = store.accept_organization_invitation(
                token_digest(payload.token),
                payload.name.strip(),
                hash_password(payload.password),
                now,
                existing_user_id=user_id,
            )
        except (AccountConflict, InvalidInvitation) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        response = JSONResponse(
            status_code=201,
            content={
                "message": "Invitation accepted",
                "organization_id": accepted["organization_id"],
            },
        )
        start_session(
            response,
            request,
            accepted["user_id"],
            accepted["organization_id"],
        )
        return response

    @app.post("/api/organizations", status_code=201)
    def create_organization(
        payload: OrganizationInput,
        request: Request,
        actor=Depends(permission_required("settings.manage")),
    ):
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Workspace name is required")
        try:
            organization = request.app.state.store.create_organization_for_user(
                actor["user_id"],
                name,
                _slug_for(name),
            )
        except (AccountConflict, InventoryError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        response = JSONResponse(status_code=201, content=organization)
        start_session(
            response,
            request,
            actor["user_id"],
            organization["id"],
        )
        return response

    @app.get("/api/team/members")
    def list_team_members(
        request: Request,
        actor=Depends(permission_required("team.manage")),
    ):
        return request.app.state.store.list_organization_members(
            actor["organization_id"]
        )

    @app.get("/api/team/invitations")
    def list_team_invitations(
        request: Request,
        actor=Depends(permission_required("team.manage")),
    ):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return request.app.state.store.list_organization_invitations(
            actor["organization_id"],
            now,
        )

    @app.post("/api/team/invitations", status_code=201)
    def create_team_invitation(
        payload: InvitationInput,
        request: Request,
        actor=Depends(permission_required("team.manage")),
    ):
        email = _normalize_email(payload.email)
        token = new_token()
        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)
        ).isoformat(timespec="seconds")
        try:
            request.app.state.store.create_organization_invitation(
                actor["organization_id"],
                email,
                payload.role,
                token_digest(token),
                expires_at,
                actor["user_id"],
            )
        except AccountConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "email": email,
            "role": payload.role,
            "expires_at": expires_at,
            "expires_in_days": payload.expires_in_days,
            "invitation_url": f"/?invite={token}",
        }

    @app.delete("/api/team/invitations/{invitation_id}", status_code=204)
    def revoke_team_invitation(
        invitation_id: int,
        request: Request,
        actor=Depends(permission_required("team.manage")),
    ):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        try:
            request.app.state.store.revoke_organization_invitation(
                actor["organization_id"],
                invitation_id,
                actor["user_id"],
                now,
            )
        except AccountConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return Response(status_code=204)

    @app.get("/api/team/activity")
    def list_team_activity(
        request: Request,
        actor=Depends(permission_required("audit.read")),
    ):
        return request.app.state.store.list_audit_events(
            actor["organization_id"]
        )

    @app.patch("/api/team/members/{member_id}")
    def update_team_member(
        member_id: int,
        payload: TeamMemberUpdate,
        request: Request,
        actor=Depends(permission_required("team.manage")),
    ):
        if payload.role is None and payload.active is None:
            raise HTTPException(
                status_code=422,
                detail="Provide a role or active status to update",
            )
        try:
            request.app.state.store.update_organization_member(
                actor["organization_id"],
                member_id,
                actor["user_id"],
                role_name=payload.role,
                active=payload.active,
            )
        except AccountConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return request.app.state.store.list_organization_members(
            actor["organization_id"]
        )

    @app.get("/api/products")
    def list_products(actor=Depends(permission_required("products.read"))):
        return app.state.store.list_products(actor["organization_id"])

    @app.get("/api/units")
    def list_units(actor=Depends(permission_required("products.read"))):
        return app.state.store.list_units_of_measure(actor["organization_id"])

    @app.post("/api/units", status_code=201)
    def create_unit(
        payload: UnitInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.create_unit_of_measure(
                **payload.model_dump(),
                organization_id=actor["organization_id"],
                created_by=actor["user_id"],
            )
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/barcodes/{barcode}")
    def lookup_barcode(
        barcode: str,
        request: Request,
        actor=Depends(permission_required("products.read")),
    ):
        product = request.app.state.store.get_product_by_barcode(
            barcode,
            actor["organization_id"],
        )
        if product is None:
            raise HTTPException(status_code=404, detail="Barcode not found")
        return product

    @app.post("/api/products", status_code=201)
    def create_product(
        product: ProductInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.create_product(
                **product.model_dump(),
                organization_id=actor["organization_id"],
                performed_by=actor["user_id"],
            )
        except DuplicateSKU as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.put("/api/products/{product_id}")
    def update_product(
        product_id: int,
        product: ProductUpdate,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.update_product(
                product_id,
                **product.model_dump(exclude_unset=True),
                organization_id=actor["organization_id"],
                performed_by=actor["user_id"],
            )
        except DuplicateSKU as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.patch("/api/products/{product_id}/status")
    def set_product_status(
        product_id: int,
        payload: ProductStatusInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.set_product_status(
                product_id,
                payload.active,
                actor["organization_id"],
                updated_by=actor["user_id"],
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/orders")
    def list_orders(actor=Depends(permission_required("sales.read"))):
        return app.state.store.list_orders(actor["organization_id"])

    @app.post("/api/orders", status_code=201)
    def create_order(
        order: OrderInput,
        request: Request,
        idempotency_key: str | None = Header(
            default=None,
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
        ),
        actor=Depends(permission_required("sales.write")),
    ):
        try:
            return request.app.state.store.create_order(
                order.customer_name,
                [item.model_dump() for item in order.items],
                organization_id=actor["organization_id"],
                performed_by=actor["user_id"],
                idempotency_key=idempotency_key,
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InsufficientStock as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/products/{product_id}/adjust")
    def adjust_stock(
        product_id: int,
        adjustment: StockAdjustmentInput,
        request: Request,
        idempotency_key: str | None = Header(
            default=None,
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
        ),
        actor=Depends(permission_required("inventory.write")),
    ):
        try:
            return request.app.state.store.adjust_stock(
                product_id,
                **adjustment.model_dump(),
                organization_id=actor["organization_id"],
                performed_by=actor["user_id"],
                idempotency_key=idempotency_key,
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InsufficientStock as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/stock-movements")
    def list_stock_movements(actor=Depends(permission_required("inventory.read"))):
        return app.state.store.list_stock_movements(
            organization_id=actor["organization_id"]
        )

    @app.get("/api/inventory/reconciliation")
    def reconcile_inventory(
        request: Request,
        actor=Depends(permission_required("inventory.read")),
    ):
        mismatches = request.app.state.store.reconcile_inventory(
            actor["organization_id"]
        )
        return {"balanced": not mismatches, "mismatches": mismatches}

    @app.get("/api/stock-counts")
    def list_stock_counts(
        request: Request,
        actor=Depends(permission_required("inventory.read")),
    ):
        return request.app.state.store.list_stock_counts(
            actor["organization_id"]
        )

    @app.post("/api/stock-counts", status_code=201)
    def create_stock_count(
        request: Request,
        actor=Depends(permission_required("inventory.write")),
    ):
        try:
            return request.app.state.store.create_stock_count(
                organization_id=actor["organization_id"],
                started_by=actor["user_id"],
            )
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/stock-counts/{stock_count_id}")
    def get_stock_count(
        stock_count_id: int,
        request: Request,
        actor=Depends(permission_required("inventory.read")),
    ):
        try:
            return request.app.state.store.get_stock_count(
                stock_count_id,
                actor["organization_id"],
            )
        except StockCountNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.patch(
        "/api/stock-counts/{stock_count_id}/items/{item_id}"
    )
    def record_stock_count_item(
        stock_count_id: int,
        item_id: int,
        payload: StockCountItemInput,
        request: Request,
        actor=Depends(permission_required("inventory.write")),
    ):
        try:
            return request.app.state.store.record_stock_count_item(
                stock_count_id,
                item_id,
                payload.counted_quantity,
                organization_id=actor["organization_id"],
                counted_by=actor["user_id"],
            )
        except StockCountNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/stock-counts/{stock_count_id}/submit")
    def submit_stock_count(
        stock_count_id: int,
        request: Request,
        actor=Depends(permission_required("inventory.write")),
    ):
        try:
            return request.app.state.store.submit_stock_count(
                stock_count_id,
                organization_id=actor["organization_id"],
                submitted_by=actor["user_id"],
            )
        except StockCountNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidStockCount as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/products/{product_id}/history")
    def product_history(
        product_id: int,
        request: Request,
        actor=Depends(permission_required("inventory.read")),
    ):
        try:
            return request.app.state.store.list_stock_movements(
                organization_id=actor["organization_id"],
                product_id=product_id,
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/products/{product_id}/suppliers")
    def list_product_suppliers(
        product_id: int,
        request: Request,
        actor=Depends(permission_required("purchasing.read")),
    ):
        try:
            return request.app.state.store.list_product_suppliers(
                product_id,
                actor["organization_id"],
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.put("/api/products/{product_id}/suppliers")
    def set_product_supplier(
        product_id: int,
        payload: ProductSupplierInput,
        request: Request,
        actor=Depends(permission_required("purchasing.write")),
    ):
        try:
            return request.app.state.store.set_product_supplier(
                product_id,
                **payload.model_dump(),
                organization_id=actor["organization_id"],
                updated_by=actor["user_id"],
            )
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SupplierNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/categories")
    def list_categories(actor=Depends(permission_required("products.read"))):
        return app.state.store.list_categories(actor["organization_id"])

    @app.post("/api/categories", status_code=201)
    def create_category(
        category: CategoryInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.create_category(
                **category.model_dump(),
                organization_id=actor["organization_id"],
                created_by=actor["user_id"],
            )
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.patch("/api/categories/{category_id}")
    def update_category(
        category_id: int,
        category: CategoryInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.update_category(
                category_id,
                **category.model_dump(),
                organization_id=actor["organization_id"],
                updated_by=actor["user_id"],
            )
        except CategoryNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.patch("/api/categories/{category_id}/status")
    def set_category_status(
        category_id: int,
        status: CategoryStatusInput,
        request: Request,
        actor=Depends(permission_required("products.write")),
    ):
        try:
            return request.app.state.store.set_category_status(
                category_id,
                status.active,
                organization_id=actor["organization_id"],
                updated_by=actor["user_id"],
            )
        except CategoryNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/suppliers")
    def list_suppliers(actor=Depends(permission_required("purchasing.read"))):
        return app.state.store.list_suppliers(actor["organization_id"])

    @app.post("/api/suppliers", status_code=201)
    def create_supplier(
        supplier: SupplierInput,
        request: Request,
        actor=Depends(permission_required("purchasing.write")),
    ):
        return request.app.state.store.create_supplier(
            **supplier.model_dump(),
            organization_id=actor["organization_id"],
            performed_by=actor["user_id"],
        )

    @app.get("/api/locations")
    def list_locations(actor=Depends(permission_required("inventory.read"))):
        return app.state.store.list_locations(actor["organization_id"])

    @app.get("/api/purchase-orders")
    def list_purchase_orders(actor=Depends(permission_required("purchasing.read"))):
        return app.state.store.list_purchase_orders(actor["organization_id"])

    @app.post("/api/purchase-orders", status_code=201)
    def create_purchase_order(
        purchase_order: PurchaseOrderInput,
        request: Request,
        actor=Depends(permission_required("purchasing.write")),
    ):
        try:
            return request.app.state.store.create_purchase_order(
                purchase_order.supplier_id,
                [item.model_dump() for item in purchase_order.items],
                location_id=purchase_order.location_id,
                expected_at=purchase_order.expected_at,
                organization_id=actor["organization_id"],
                created_by=actor["user_id"],
            )
        except SupplierNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ProductNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InventoryError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/purchase-orders/{purchase_order_id}/pdf")
    def download_purchase_order_pdf(
        purchase_order_id: int,
        request: Request,
        actor=Depends(permission_required("purchasing.read")),
    ):
        try:
            order = request.app.state.store.get_purchase_order(
                purchase_order_id,
                actor["organization_id"],
            )
        except PurchaseOrderNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        filename = f"{order['po_number']}.pdf"
        return Response(
            content=build_purchase_order_pdf(order),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/purchase-orders/{purchase_order_id}/receive")
    def receive_purchase_order(
        purchase_order_id: int,
        receipt: PurchaseReceiptInput,
        request: Request,
        actor=Depends(permission_required("purchasing.write")),
    ):
        try:
            return request.app.state.store.receive_purchase_order(
                purchase_order_id,
                [item.model_dump() for item in receipt.items],
                organization_id=actor["organization_id"],
                received_by=actor["user_id"],
            )
        except PurchaseOrderNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except InvalidReceipt as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/summary")
    def summary(actor=Depends(permission_required("products.read"))):
        return app.state.store.summary(actor["organization_id"])

    return app


app = create_app()
