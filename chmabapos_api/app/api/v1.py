from __future__ import annotations

import asyncio
import csv
import io
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from urllib.parse import urlencode
from uuid import UUID

from typing import Literal

from fastapi import APIRouter, Body, Depends, File, Header, HTTPException, Query, Request, Response, UploadFile, status
from app.serial_masking import mask_serial
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from starlette.responses import JSONResponse
from pydantic import ValidationError
import re
from sqlalchemy import cast, delete, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.billing import FREE_PLAN_CODE, is_in_force, load_entitlement, plan_from_terms, plan_terms, recommend_plan
from app.analytics import emit
from app import support_content
from pathlib import Path

from app.config import settings
from app.features import FEATURE_CATALOG
from app.media import delete_by_url, read_chat_upload, read_image_upload, store_image, upsert_media_asset
from app.money import round_money
from app.timeutil import add_months
from app.schemas import held_line_key
from app.services.shopper_sessions import create_shopper_session, revoke_shopper_session
from app.slugs import (
    DEFAULT_COMPANY_SLUG,
    DEFAULT_STORE_SLUG,
    RESERVED_COMPANY_SLUGS,
    RESERVED_STORE_SLUGS,
    InvalidSlug,
    allocate_slug,
    clean_slug,
    ensure_not_reserved,
    slugify,
)
from app.storefront import accent_choices, resolve_accent, store_open_state
from app.verticals import CAPABILITY_KEYS, capabilities_for, default_capabilities, default_categories, sample_products
from app.deps import SESSION_EXPIRED_DETAIL, StoreContext, get_current_membership, get_current_session_id, get_current_shopper, get_current_user, get_db, get_optional_shopper, get_store_context, get_store_context_read, require_permission, require_roles, require_roles_or_permission
from app.permissions import ALL_PERMISSIONS, PERMISSIONS, member_permissions, seed_system_roles
from app.email import html_to_text, send_email, send_invitation_email, send_new_signin_email, send_password_changed_email, send_password_reset_email, send_store_ready_email, send_verification_email, send_welcome_email, username_for
from app.services import mail as mail_service
from app.services import mail_events
from app.services import mailing as mailing_service
from app.services import contacts as contacts_service
from app.services import ai as ai_service
from app.services import activity as activity_service
from app.services import expenses as expenses_service
from app.services import help_repo
from app.services import guides as guides_service
from app.services import support as support_service
from app.services import support_chat as support_chat_service
from app.services import support_tickets as support_tickets_service
from app.services import store_chat as store_chat_service
from app.services import reminders as reminders_service
from app.services.richtext import sanitize_html
from app.models import (
    ApprovalRequest,
    BillingPayment,
    BillingReceipt,
    Category,
    Combo,
    ComboGroup,
    ComboGroupOption,
    ComboItem,
    Company,
    CompanyCurrency,
    Currency,
    Customer,
    DiningArea,
    DiningTable,
    Reservation,
    EmailVerificationToken,
    ExchangeRate,
    Expense,
    ExpenseBudget,
    ExpenseCategory,
    HeldOrder,
    InventoryBalance,
    Invitation,
    MediaAsset,
    Membership,
    MembershipStore,
    Role,
    RolePermission,
    Modifier,
    ModifierGroup,
    Notification,
    Order,
    OrderItem,
    OrderTender,
    PasswordResetToken,
    Payment,
    Plan,
    Product,
    ProductBatch,
    ProductSerial,
    ProductSerialPhoto,
    SerialConditionHistory,
    SerialServiceTicket,
    ProductVariant,
    PurchaseOrder,
    Refund,
    Shift,
    StockMovement,
    EmailSend,
    EmailSuppression,
    ShopperAccount,
    ShopperAddress,
    ShopperEmailCode,
    Store,
    StoreChatCannedReply,
    StoreChatConversation,
    StoreChatMessage,
    StoreChatReaction,
    StoreSequence,
    Supplier,
    SupplierBill,
    SupplierPrice,
    SupportChatConversation,
    SupportChatMessage,
    SupportTicket,
    SupportTicketAttachment,
    SupportTicketMessage,
    TenantAuditLog,
    TradeIn,
    RepairOrder,
    RepairOrderEvent,
    RepairOrderLine,
    WarrantyClaim,
    WarrantyClaimEvent,
    Subscription,
    User,
    VariantInventoryBalance,
    utcnow,
)
from app.schemas import (
    APIModel,
    BillingCheckoutRead,
    BillingUsageRead,
    BillingCheckoutRequest,
    BillingPaymentRead,
    BillingReceiptRead,
    BillingScheduleRequest,
    CategoryCreateRequest,
    CategoryMarginRow,
    CategoryUpdateRequest,
    CategoryRead,
    CashFlowComparison,
    CashFlowPoint,
    CashFlowReport,
    CompanyCurrencyRead,
    CompanyRead,
    CompanyUpdateRequest,
    CurrencyRead,
    CurrencySettingsRequest,
    CustomerBriefRead,
    CustomerCreateRequest,
    CustomerDetailRead,
    ChmabaPayWebhookEvent,
    ComboInput,
    ComboGroupOptionRead,
    ComboGroupRead,
    ComboItemRead,
    ComboMarginRow,
    ComboRead,
    CustomerRead,
    CustomerUpdateRequest,
    ExchangeRateCreateRequest,
    ExchangeQuoteRead,
    DiningAreaCreateRequest,
    DiningAreaRead,
    DiningAreaUpdateRequest,
    DiningTableCreateRequest,
    DiningTableRead,
    ReservationCreateRequest,
    ReservationRead,
    ReservationUpdateRequest,
    DiningTableUpdateRequest,
    ExchangeRateRead,
    ExchangeRateUpdateRequest,
    EXPENSE_STATUSES,
    ExpenseCategoryCreateRequest,
    ExpenseCategoryRead,
    ExpenseCategoryUpdateRequest,
    ExpenseBudgetReport,
    ExpenseBudgetRow,
    ExpenseBudgetSetRequest,
    ExpenseCreateRequest,
    ExpenseListRead,
    ExpenseRead,
    ExpenseSummary,
    ExpenseUpdateRequest,
    ProfitLossCategoryRow,
    ProfitLossComparison,
    ProfitLossMethodRow,
    ProfitLossPoint,
    ProfitLossReport,
    ProfitLossVendorRow,
    GoogleAuthResponse,
    GoogleSignInRequest,
    HealthResponse,
    HeldItemRead,
    HeldOrderCreateRequest,
    HeldOrderMergeRequest,
    HeldOrderRead,
    HeldOrderSplitRequest,
    HeldOrderTransferRequest,
    HeldLineUpdateRequest,
    HeldOrderFireRequest,
    HeldOrderUpdateRequest,
    InvitationCreateRequest,
    InvitationAcceptRequest,
    InvitationRead,
    InventoryAdjustRequest,
    InventoryRead,
    InventoryRestockRequest,
    InventoryRestockSerialInput,
    InventoryVariantRead,
    LoginRequest,
    MediaAssetRead,
    MembershipRead,
    MembershipUpdateRequest,
    ModifierGroupInput,
    ModifierGroupRead,
    ModifierRead,
    NotificationRead,
    OrderCancelRequest,
    OrderCollectRequest,
    OrderMarkPaidRequest,
    OrderPickupUpdateRequest,
    DeliveryUpdateRequest,
    OrderCreateRequest,
    OrderItemRequest,
    OrderRead,
    OrderSettlementRead,
    OrderTenderRead,
    OrderTenderRequest,
    PaymentLinkVerificationRead,
    PaymentLinkTestScanRead,
    PaymentLinkTestScanStatusRead,
    PaymentLinkTestScanStatusRequest,
    PaymentRead,
    PlanFeatureRead,
    PlanRead,
    POSProductHit,
    POSSearchResult,
    POSSerialHit,
    PRODUCT_UNITS,
    PublicStatsRead,
    GuideCategoryPageRead,
    GuideDetailRead,
    GuideIndexRead,
    ProductBatchInput,
    ExpiringBatchRead,
    ProductBatchRead,
    ProductBatchesSetRequest,
    ProductCreateRequest,
    ProductRead,
    ProductSerialInput,
    ProductSerialRead,
    ProductSerialsSetRequest,
    ProductSerialUpdateRequest,
    TradeInCreateRequest,
    TradeInRead,
    WarrantyClaimCreateRequest,
    WarrantyClaimDecideRequest,
    WarrantyClaimEventRead,
    WarrantyClaimRead,
    WarrantyClaimResolveRequest,
    WarrantyClaimSupplierCreditRequest,
    RepairOrderActionRequest,
    RepairOrderCollectRequest,
    RepairOrderCreateRequest,
    RepairOrderEventRead,
    RepairOrderLineCreateRequest,
    RepairOrderLineRead,
    RepairOrderRead,
    RepairOrderUpdateRequest,
    RepairStatusRead,
    PublicMenuRead,
    PublicOrderStatusRead,
    ShopperCodeRequest,
    ShopperRead,
    ShopperTokenResponse,
    ShopperProfileUpdate,
    ShopperAddressRead,
    ShopperAddressUpdate,
    ShopperAddressWrite,
    ShopperDeleteRequest,
    ShopperVerifyRequest,
    PublicStoreCardRead,
    PublicStoreDirectoryRead,
    PublicMenuItem,
    PublicModifier,
    PublicModifierGroup,
    PublicMenuVariant,
    PublicOrderSubmitRequest,
    PublicOrderPaymentRead,
    PublicOrderPaymentStateRead,
    StorePublicOrderSettings,
    SerialConditionHistoryRead,
    SerialConditionRequest,
    SerialLookupRead,
    SerialPhotoRead,
    SerialServiceTicketCreateRequest,
    SerialServiceTicketRead,
    SerialServiceTicketUpdateRequest,
    ProductUpdateRequest,
    ProductVariantRead,
    ProductVariantsSetRequest,
    SupplierPriceInput,
    SupplierPriceRead,
    SupplierPricesSetRequest,
    PurchaseOrderLineCostRequest,
    PurchaseOrderReceiveItem,
    PurchaseOrderReceiveRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetTokenRequest,
    ProfileUpdateRequest,
    PreferencesUpdateRequest,
    ChangePasswordRequest,
    RefundCreateRequest,
    RefundItemRequest,
    RefundItemRead,
    RefundRead,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResendVerificationResponse,
    ConsolidatedReportRead,
    ConsolidatedProfitLossReport,
    ConsolidatedStoreProfitLoss,
    ConsolidatedStoreReportRead,
    AttributeSuggestions,
    APPROVAL_ACTIONS,
    ApprovalDecisionRequest,
    ApprovalPolicy,
    ApprovalPolicyRead,
    ApprovalRequestRead,
    default_approval_policy,
    MarginReport,
    CustomReportRow,
    CustomReportResponse,
    CustomReportAIRequest,
    CustomReportAIResponse,
    CustomReportInsightsRequest,
    CustomReportInsightsResponse,
    ConditionBatteryBucket,
    ConditionGradeMarginRow,
    ConditionOnHandRow,
    ConditionReport,
    ConditionSupplierRow,
    MarginLineRow,
    MarginReportRow,
    ReportSummary,
    ReportTransactionRead,
    ReservationReport,
    ReservationReportRow,
    ShiftCloseRequest,
    ShiftOpenRequest,
    ShiftRead,
    StoreCreateRequest,
    StoreChatCannedReplyRead,
    StoreChatCannedReplyWrite,
    StoreChatAnalyticsRead,
    StoreChatConversationSummary,
    StoreChatMessageRead,
    StoreChatReactionRequest,
    StoreChatSendRead,
    StoreChatSendRequest,
    StoreChatSessionRead,
    StoreChatConversationUpdateRequest,
    StoreChatThreadRead,
    StoreChatTypingRead,
    StoreChatUnreadRead,
    StoreChatUploadRead,
    StoreRead,
    StorefrontAccentRead,
    StoreUpdateRequest,
    SupplierBillCreateRequest,
    SupplierBillPayRequest,
    SupplierBillRead,
    SupplierBillUpdateRequest,
    BillAgingBucket,
    BillsDueReport,
    BillVendorRow,
    SetupChecklistRead,
    SampleProductsClearRead,
    SetupChecklistStepRead,
    SessionPolicyRead,
    SessionPolicyUpdateRequest,
    StockTransferCreateRequest,
    StockTransferItemRequest,
    StockMovementRead,
    SubscriptionRead,
    SupportArticleRead,
    SupportChatAskRequest,
    SupportChatAvailabilityRead,
    SupportChatConversationSummary,
    SupportChatHandoffRead,
    SupportChatHandoffRequest,
    SupportChatRead,
    SupportChatRequest,
    SupportChatSendRead,
    SupportChatSendRequest,
    SupportChatStartRequest,
    SupportChatThreadRead,
    SupportChatTypingRead,
    SupportChatUnreadRead,
    SupportChatUploadRead,
    SupportConversationDetailRead,
    SupportConversationRead,
    SupportEscalationRead,
    SupportEscalationRequest,
    SupportFeedbackRead,
    SupportFeedbackRequest,
    SupportMessageRead,
    SupportSectionRead,
    SupportStarterPromptsRead,
    SupportTicketAttachmentRead,
    SupportTicketRead,
    SupportTicketDetailRead,
    SupportTicketMessageRead,
    SupportTicketReplyRequest,
    SupportTicketUpdateRequest,
    SupportTicketAiDraftRead,
    SupportTicketAiDraftRequest,
    TokenResponse,
    UserRead,
    VariantMarginRow,
    VariantStockTransferRequest,
    VerifyEmailRequest,
    WorkspaceRead,
    PermissionRead,
    RoleCreateRequest,
    RoleRead,
    RoleUpdateRequest,
    WorkspaceMembershipRead,
    WorkspaceSwitchRequest,
    WorkspaceSetupRequest,
)
from app.security import create_opaque_token, create_token, create_verification_code, decode_token, hash_opaque_token, hash_password, verify_password
from app.services.billing_lifecycle import enforce_plan_capacity, pause_stores_over_capacity, record_capacity_actions, restore_capacity, revoke_staff_over_capacity
from app.services.google_auth import GOOGLE_AUTH_URL, exchange_authorization_code, verify_google_id_token
from app.services.orders import complete_order, ensure_transaction_available, hold_order_stock, release_order_stock, transaction_usage, weighted_average_cost
from app.services.billing_emails import queue_billing_failure_email, queue_billing_receipt_email
from app.services.email_layout import data_table, transactional_email
from app.services.inventory import low_stock_items
from app.services.sale_emails import ONLINE_ORDER_ACK_SOURCE, queue_online_order_acknowledgement, queue_order_expired_notice, queue_refund_confirmation, queue_repair_ready, queue_service_ticket_email, receipt_body
from app.services.turnstile import verify_turnstile
from app.services.store_notifications import daily_summary_body, low_stock_body, owner_emails, queue_public_order_note, queue_refund_note, queue_shift_closed_note, queue_team_activity
from app.services.sessions import create_session, is_new_device, revoke_session_by_token, revoke_user_sessions, rotate_session
from app.services.session_policy import load_platform_session_policy, session_cookie_max_age
from app.services.activity import record_activity
from app.services import email_policy
from app.services import health as health_service
from app.services.client_ip import client_ip
from app.services.payments.base import PaymentProviderError, ProviderPayment
from app.services.payments.chamabapay import ChmabaPayClient
from app.services.payments.registry import payment_provider_for
from app.services.platform_config import load_payment_settings, save_payment_settings
from app.services.pricing import period_end, period_total

logger = logging.getLogger("chmabapos.api.v1")


router = APIRouter()
owner_roles = Depends(require_roles("owner"))
manager_roles = Depends(require_roles("owner", "manager"))
catalog_roles = Depends(require_roles("owner", "manager", "inventory_manager"))
# Per-domain alias: built-in catalog roles keep access, and a custom role with
# the `catalog.manage` permission is also allowed. Endpoint-by-endpoint migration
# avoids the over-granting of a single coarse alias.
catalog_manage_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "catalog.manage"))
inventory_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "inventory.manage"))
report_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "reports.view"))
sales_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "sales.create"))
serials_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "serials.manage"))
warranty_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "warranty.manage"))
repair_manage_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "repairs.manage"))
repair_collect_roles = Depends(require_roles_or_permission(("owner", "manager"), "repairs.collect"))
tradein_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "trade_ins.manage"))
purchasing_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "purchasing.manage"))
purchasing_view_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "purchasing.view"))
# Expenses include wages and rent, so they sit with the owner/manager money view
# rather than with the inventory roles that already read sales reports.
expenses_view_roles = Depends(require_roles_or_permission(("owner", "manager"), "expenses.view"))
expenses_manage_roles = Depends(require_roles_or_permission(("owner", "manager"), "expenses.manage"))
orders_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "orders.cancel"))
refund_roles = Depends(require_roles_or_permission(("owner", "manager"), "sales.refund"))
order_cancel_roles = Depends(require_roles_or_permission(("owner", "manager"), "orders.cancel"))
held_order_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "held_orders.use"))
shift_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "shifts.manage"))
collect_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "sales.collect_balance"))
customer_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "customers.manage"))
delivery_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "deliveries.manage"))
catalog_view_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager", "cashier"), "catalog.view"))
inventory_view_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager", "cashier"), "inventory.view"))
orders_view_roles = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager", "cashier"), "orders.view"))
dining_config_roles = Depends(require_roles_or_permission(("owner", "manager"), "dining.config"))
dining_operate_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "dining.operate"))
notifications_roles = Depends(require_roles_or_permission(("owner", "manager"), "notifications.send"))
loyalty_roles = Depends(require_roles_or_permission(("owner", "manager"), "loyalty.adjust"))
loyalty_redeem_roles = Depends(require_roles_or_permission(("owner", "manager", "cashier"), "loyalty.redeem"))
team_manage_roles = Depends(require_roles_or_permission(("owner",), "team.manage"))
billing_manage_roles = Depends(require_roles_or_permission(("owner",), "billing.manage"))
settings_manage_roles = Depends(require_roles_or_permission(("owner",), "settings.manage"))
approval_policy_roles = Depends(require_roles_or_permission(("owner",), "approvals.policy_manage"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime:
    if value is None:
        return now_utc()
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


async def get_currency(db: AsyncSession, code: str) -> Currency:
    result = await db.execute(select(Currency).where(Currency.code == code.upper(), Currency.is_active.is_(True)))
    currency = result.scalar_one_or_none()
    if not currency:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Currency {code.upper()} is not supported")
    return currency


async def require_enabled_currency(db: AsyncSession, company_id: UUID, code: str) -> Currency:
    currency = await get_currency(db, code)
    result = await db.execute(select(CompanyCurrency).where(CompanyCurrency.company_id == company_id, CompanyCurrency.currency_code == currency.code, CompanyCurrency.is_enabled.is_(True)))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Currency {currency.code} is not enabled for this company")
    return currency


async def get_exchange_rate(db: AsyncSession, company_id: UUID, base_code: str, quote_code: str, at: datetime | None = None) -> Decimal:
    base_code = base_code.upper()
    quote_code = quote_code.upper()
    if base_code == quote_code:
        return Decimal("1")
    effective_at = as_utc(at)
    direct_result = await db.execute(
        select(ExchangeRate)
        .where(ExchangeRate.company_id == company_id, ExchangeRate.base_currency_code == base_code, ExchangeRate.quote_currency_code == quote_code, ExchangeRate.is_active.is_(True), ExchangeRate.effective_from <= effective_at)
        .order_by(ExchangeRate.effective_from.desc())
        .limit(1)
    )
    direct = direct_result.scalar_one_or_none()
    if direct:
        return direct.rate
    inverse_result = await db.execute(
        select(ExchangeRate)
        .where(ExchangeRate.company_id == company_id, ExchangeRate.base_currency_code == quote_code, ExchangeRate.quote_currency_code == base_code, ExchangeRate.is_active.is_(True), ExchangeRate.effective_from <= effective_at)
        .order_by(ExchangeRate.effective_from.desc())
        .limit(1)
    )
    inverse = inverse_result.scalar_one_or_none()
    if inverse:
        return (Decimal("1") / inverse.rate).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"No exchange rate configured for {base_code}/{quote_code}")


def round_currency(amount: Decimal, decimal_places: int) -> Decimal:
    """Round money to a currency's precision. The implementation lives in app.money.

    Kept as the local name so the existing call sites stay put; one implementation
    is what stops a new one hardcoding two decimals for riel.
    """
    return round_money(amount, decimal_places)


def user_read(user: User) -> UserRead:
    return UserRead.model_validate(user)


def product_read(product: Product, balance: InventoryBalance | None = None, variants: list[ProductVariantRead] | None = None) -> ProductRead:
    return ProductRead(
        id=product.id,
        company_id=product.company_id,
        category_id=product.category_id,
        name=product.name,
        sku=product.sku,
        description=product.description,
        image=product.image,
        barcode=product.barcode,
        brand=product.brand,
        unit=product.unit,
        track_inventory=product.track_inventory,
        track_serials=product.track_serials,
        is_sample=product.is_sample,
        attributes=product.attributes,
        modifier_group_id=product.modifier_group_id,
        price=product.price,
        cost_price=product.cost_price,
        tax_rate=product.tax_rate,
        is_active=product.is_active,
        created_at=product.created_at,
        updated_at=product.updated_at,
        category=CategoryRead.model_validate(product.category) if product.category else None,
        on_hand=sum((variant.on_hand or 0) for variant in (variants or [])) if variants else (balance.on_hand if balance else 0),
        reorder_point=balance.reorder_point if balance else 10,
        variants=variants or [],
    )


def variant_read(variant: ProductVariant, balance: VariantInventoryBalance | None = None) -> ProductVariantRead:
    return ProductVariantRead(
        id=variant.id,
        product_id=variant.product_id,
        sku=variant.sku,
        barcode=variant.barcode,
        name=variant.name,
        image=variant.image,
        price=variant.price,
        cost_price=variant.cost_price,
        attributes=variant.attributes,
        is_active=variant.is_active,
        position=variant.position,
        on_hand=balance.on_hand if balance else 0,
        reorder_point=balance.reorder_point if balance else 10,
    )


async def load_product_variants(db: AsyncSession, store_id: UUID, product: Product) -> list[ProductVariantRead]:
    variants = (await db.execute(select(ProductVariant).where(ProductVariant.product_id == product.id).order_by(ProductVariant.position, ProductVariant.name))).scalars().all()
    if not variants:
        return []
    variant_ids = [variant.id for variant in variants]
    balances_result = await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id.in_(variant_ids)))
    balances = {balance.variant_id: balance for balance in balances_result.scalars().all()}
    return [variant_read(variant, balances.get(variant.id)) for variant in variants]


async def serial_stock_counts(
    db: AsyncSession,
    store_id: UUID,
    product_ids: list[UUID],
) -> tuple[dict[UUID, Decimal], dict[UUID, Decimal]]:
    """In-stock serial units for these products, per product and per variant.

    A serial-tracked product's real stock is the set of units a person can see
    in the serial list, not a balance somebody may have edited directly. Reads
    therefore count ``in_stock`` serials for this store (plus the unattributed
    company pool) so the badge, the inventory page and the till can never
    contradict the units themselves.
    """
    if not product_ids:
        return {}, {}
    rows = (
        await db.execute(
            select(ProductSerial.product_id, ProductSerial.variant_id, func.count(ProductSerial.id))
            .where(
                ProductSerial.product_id.in_(product_ids),
                ProductSerial.status == "in_stock",
                or_(ProductSerial.store_id == store_id, ProductSerial.store_id.is_(None)),
            )
            .group_by(ProductSerial.product_id, ProductSerial.variant_id)
        )
    ).all()
    by_product: dict[UUID, Decimal] = {}
    by_variant: dict[UUID, Decimal] = {}
    for product_id, variant_id, count in rows:
        units = Decimal(count)
        by_product[product_id] = by_product.get(product_id, Decimal("0")) + units
        if variant_id:
            by_variant[variant_id] = by_variant.get(variant_id, Decimal("0")) + units
    return by_product, by_variant


async def serial_stock_counts_for_company(
    db: AsyncSession,
    store_id: UUID,
    company_id: UUID,
    product_ids: list[UUID] | None = None,
) -> tuple[dict[UUID, Decimal], dict[UUID, Decimal]]:
    """Batched serial stock for every product in a company.

    The catalogue and inventory views need counts for many products at once; an
    ``IN (product ids)`` list overflows Postgres' parameter limit at scale, so
    this joins the company instead.
    """
    statement = (
        select(ProductSerial.product_id, ProductSerial.variant_id, func.count(ProductSerial.id))
        .join(Product, Product.id == ProductSerial.product_id)
        .where(
            Product.company_id == company_id,
            ProductSerial.status == "in_stock",
            or_(ProductSerial.store_id == store_id, ProductSerial.store_id.is_(None)),
        )
    )
    if product_ids:
        statement = statement.where(ProductSerial.product_id.in_(product_ids))
    rows = (await db.execute(statement.group_by(ProductSerial.product_id, ProductSerial.variant_id))).all()
    by_product: dict[UUID, Decimal] = {}
    by_variant: dict[UUID, Decimal] = {}
    for product_id, variant_id, count in rows:
        units = Decimal(count)
        by_product[product_id] = by_product.get(product_id, Decimal("0")) + units
        if variant_id:
            by_variant[variant_id] = by_variant.get(variant_id, Decimal("0")) + units
    return by_product, by_variant


async def serial_tracking_balances_match(db: AsyncSession, store_id: UUID, product: Product) -> bool:
    """Whether every balance unit is already backed by an in-stock serial.

    Turning serial tracking on for a product that carries unsynced stock would
    make the two ledgers disagree immediately, so the switch is only allowed
    when the balances already describe serial units.
    """
    by_product, by_variant = await serial_stock_counts(db, store_id, [product.id])
    variant_ids = (await db.execute(select(ProductVariant.id).where(ProductVariant.product_id == product.id))).scalars().all()
    if variant_ids:
        balances = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()
        actual = {balance.variant_id: balance.on_hand for balance in balances}
        return all(actual.get(variant_id, Decimal("0")) == by_variant.get(variant_id, Decimal("0")) for variant_id in variant_ids)
    balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product.id))).scalar_one_or_none()
    return (balance.on_hand if balance else Decimal("0")) == by_product.get(product.id, Decimal("0"))


async def get_plan(db: AsyncSession, plan_code: str, *, include_inactive: bool = False) -> Plan:
    query = select(Plan).where(Plan.code == plan_code)
    if not include_inactive:
        query = query.where(Plan.is_active.is_(True))
    result = await db.execute(query)
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plan not found")
    return plan


async def get_company(db: AsyncSession, company_id: UUID) -> Company:
    result = await db.execute(select(Company).where(Company.id == company_id))
    company = result.scalar_one_or_none()
    if not company:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")
    return company


async def store_limit_block_detail(db: AsyncSession, company_id: UUID) -> str | None:
    """Return a human-friendly 403 detail if the company cannot add a store.

    Limits come from the effective plan (in-force subscription, or Free once a
    paid plan expires). A pending upgrade that raises the cap is surfaced so the
    owner knows to finish it. Returns None when adding a store is allowed.
    """
    ent = await load_entitlement(db, company_id)
    if not ent.subscription:
        return ent.denied_reason(action="add more stores")
    store_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == company_id, Store.is_active.is_(True)))
    plan = ent.plan
    if plan and store_count >= plan.max_stores:
        if ent.pending and ent.pending_plan and ent.pending_plan.max_stores > plan.max_stores:
            return f"Your active {plan.name} plan allows {plan.max_stores} store(s). Complete your {ent.pending_plan.name} payment to unlock up to {ent.pending_plan.max_stores} store(s)."
        return f"{plan.name} plan allows {plan.max_stores} store(s)"
    return None


async def member_capacity_block_detail(db: AsyncSession, company_id: UUID, *, count_invited: bool, action: str) -> str | None:
    """Return a human-friendly 403 detail if the company cannot add team members."""
    ent = await load_entitlement(db, company_id)
    if not ent.subscription:
        return ent.denied_reason(action=action)
    statuses = ["active", "invited"] if count_invited else ["active"]
    member_count = await db.scalar(select(func.count(Membership.id)).where(Membership.company_id == company_id, Membership.status.in_(statuses)))
    plan = ent.plan
    if plan and member_count >= plan.max_members:
        if ent.pending and ent.pending_plan and ent.pending_plan.max_members > plan.max_members:
            return f"Your active {plan.name} plan allows {plan.max_members} team member(s). Complete your {ent.pending_plan.name} payment to invite up to {ent.pending_plan.max_members}."
        return f"{plan.name} plan allows {plan.max_members} team member(s)"
    return None


async def require_plan_feature(db: AsyncSession, company_id: UUID, feature: str) -> None:
    """Raise 403 unless the effective plan includes ``feature``.

    The effective plan is the in-force paid subscription, or Free once a paid
    plan expires — an expired plan no longer unlocks paid features.
    """
    ent = await load_entitlement(db, company_id)
    if ent.plan.capabilities.get(feature):
        return
    if ent.subscription is None or ent.expired is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ent.denied_reason(action="use this feature"))
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"The {ent.plan.name} plan does not include this feature. Upgrade your plan to unlock it.",
    )


def _plan_feature_dependency(feature: str):
    """Dependency form of :func:`require_plan_feature` for a group of routes.

    Serial, warranty, batch and combo surfaces are a dozen routes each;
    expressing the same gate once as a dependency keeps every route in a group
    gated without a copy of the check drifting out of date.
    """

    async def _gate(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> None:
        await require_plan_feature(db, membership.company_id, feature)

    return _gate


requires_serials_warranty = _plan_feature_dependency("serials_warranty")
requires_batches_expiry = _plan_feature_dependency("batches_expiry")
requires_combos = _plan_feature_dependency("combos")
requires_delivery_dispatch = _plan_feature_dependency("delivery_dispatch")


async def require_store_plan_feature(db: AsyncSession, store: Store, feature: str, *, detail: str) -> None:
    """Plan gate for endpoints addressed by store rather than by membership.

    The public storefront has no session, so entitlement is resolved from the
    store's company and the refusal is phrased about the store.
    """
    ent = await load_entitlement(db, store.company_id)
    if ent.plan.capabilities.get(feature):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


_SEQUENCE_MODELS: dict[str, tuple[type, str]] = {
    "order": (Order, "order_number"),
    "purchase_order": (PurchaseOrder, "po_number"),
    "warranty": (WarrantyClaim, "claim_number"),
    "repair": (RepairOrder, "job_number"),
}


async def next_document_number(db: AsyncSession, *, store_id: UUID, scope: str, prefix: str) -> str:
    """Allocate the next per-store sequential document number like ``PREFIX-000042``.

    Each (store, scope) pair keeps its own counter row in ``store_sequences`` so a
    branch's receipts/POs read CHM-000042, CHM-000043, ... independently of other
    stores. Numbers are unique per store (enforced by ``uq_order_store_number`` /
    ``uq_purchase_order_store_number``); the counter row is locked to stay safe
    under concurrent cashiers. A missing counter row is seeded one past however
    many documents the store already has.

    The counter can still point at a number already issued: it is seeded from a
    *count*, so deleting documents - or restoring a backup - leaves it behind the
    highest number. Walk forward to the first free number instead of handing the
    caller one that the unique constraint will reject.
    """
    model, column = _SEQUENCE_MODELS[scope]
    number_column = getattr(model, column)
    for _attempt in range(3):
        row = (
            await db.execute(
                select(StoreSequence)
                .where(StoreSequence.store_id == store_id, StoreSequence.scope == scope)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None:
            try:
                async with db.begin_nested():
                    existing = await db.scalar(select(func.count()).select_from(model).where(model.store_id == store_id))
                    db.add(StoreSequence(store_id=store_id, scope=scope, next_value=int(existing or 0) + 1))
                    await db.flush()
                continue
            except IntegrityError:
                continue
        for _skip in range(50):
            digits = str(row.next_value).rjust(max(6, len(str(row.next_value))), "0")
            number = f"{prefix}-{digits}"
            taken = await db.scalar(select(model.id).where(model.store_id == store_id, number_column == number))
            row.next_value += 1
            if taken is None:
                return number
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not allocate a document number. Try again.")


async def get_membership_stores(db: AsyncSession, membership_id: UUID) -> list[UUID]:
    result = await db.execute(select(MembershipStore.store_id).where(MembershipStore.membership_id == membership_id))
    return list(result.scalars().all())


def _aba_link_merchant_account_id(raw_link: str) -> str | None:
    """Best-effort slug from an ABA PayWay share link.

    e.g. ``https://link.payway.com.kh/ABAPAYpe518710Y`` -> ``ABAPAYpe518710Y``.
    """
    cleaned = (raw_link or "").split("?", 1)[0].rstrip("/")
    if not cleaned:
        return None
    if "/" not in cleaned:
        # PayWay also shows the merchant account id on its own, and merchants
        # paste that. ChmabaPay requires this field, so an id with no URL around
        # it is still the id rather than a reason to send an invalid body.
        return cleaned
    slug = cleaned.rsplit("/", 1)[-1].strip()
    return slug or None


def aba_payway_status_message(status: str) -> tuple[bool, str]:
    """Merchant-readable outcome for a payment-link verification attempt."""
    if status == "active":
        return True, "Connection verified. KHQR checkout is live."
    if status == "pending":
        return True, "Link accepted. It is awaiting activation on the provider."
    if status == "error":
        return False, "We could not verify this ABA PayWay link. Check the link and try again."
    return False, "Save an ABA PayWay link before testing the connection."


def _aba_links_for(obj: Company | Store) -> dict[str, dict]:
    """The object's links per currency, with the legacy USD columns folded in.

    The map is the source of truth going forward; an object that predates it still
    answers for USD from ``aba_payway_link``/``aba_payway_status``, so no merchant
    loses their live link to this change.
    """
    links = {
        str(currency).upper(): dict(entry)
        for currency, entry in (getattr(obj, "aba_payway_links", None) or {}).items()
        if isinstance(entry, dict)
    }
    legacy = getattr(obj, "aba_payway_link", None)
    if legacy and "USD" not in links:
        links["USD"] = {"link": legacy, "status": getattr(obj, "aba_payway_status", "none") or "none"}
    return links


def _store_aba_links(obj: Company | Store, links: dict[str, dict]) -> None:
    """Write the map, keeping the legacy USD columns in step while they exist.

    A fresh outer dict every time on purpose: SQLAlchemy's JSON column does not
    track in-place changes to a nested dict, so re-assigning the same object would
    leave the database holding an earlier snapshot (the second currency's status
    stayed ``none`` for exactly that reason).
    """
    obj.aba_payway_links = {currency: dict(entry) for currency, entry in links.items()} or None
    usd = links.get("USD") or {}
    obj.aba_payway_link = usd.get("link") or None
    obj.aba_payway_status = usd.get("status") or ("none" if not usd else obj.aba_payway_status)


def _active_link_for(obj: Company | Store, currency_code: str) -> tuple[str | None, str | None]:
    """An active ABA PayWay link for one currency on a store or company.

    Never borrows another currency's link: a KHR sale is minted against the KHR
    link or refused, because a riel QR backed by a dollar merchant account does
    not settle. The store reference is shared by the merchant account.
    """
    code = (currency_code or "USD").upper()
    entry = _aba_links_for(obj).get(code) or {}
    if entry.get("status") == "active" and entry.get("link"):
        return entry["link"], getattr(obj, "chamabapay_store_id", None)
    return None, None


def _link_to_exercise(obj: Company | Store, *, preferred_currency: str | None = None) -> tuple[str, str] | None:
    """The saved link a test scan or connection test should exercise, and its currency.

    The test paths read the legacy USD columns only, so a merchant who saved a
    riel link was told they had no link at all while the till minted KHR from it,
    and the test payment was always created in USD - which ChmabaPay refuses when
    the destination link settles in another currency. Prefer the currency the
    object actually trades in, then USD, then whatever is saved.
    """
    links = _aba_links_for(obj)
    order: list[str] = []
    for code in (preferred_currency, "USD", *links.keys()):
        if code and code.upper() not in order:
            order.append(code.upper())
    for code in order:
        entry = links.get(code) or {}
        if entry.get("link"):
            return entry["link"], code
    return None


async def _store_money_places(db: AsyncSession, store: Store) -> int:
    """The store currency's decimal places: 0 for KHR, 2 for USD."""
    code = (store.currency_code or "USD").upper()
    places = (await db.execute(select(Currency.decimal_places).where(Currency.code == code))).scalar_one_or_none()
    return 2 if places is None else int(places)


async def sync_aba_payway_link(
    db: AsyncSession,
    obj: Company | Store,
    raw_link: str | None,
    *,
    external_id: str,
    merchant_name: str | None,
    currency: str = "USD",
    force: bool = False,
) -> str:
    """Set one currency's ABA PayWay link and register it with the active provider.

    ChmabaPay holds one link per currency, so a merchant who prices in riel saves a
    second link beside the USD one. Each is validated and activated on its own, and
    clearing one leaves the other untouched. ``force`` re-validates the saved link
    even when it is unchanged, which backs the explicit "test connection" action.
    """
    currency = (currency or "USD").strip().upper()
    cleaned = (raw_link or "").strip() or None
    links = _aba_links_for(obj)
    previous = (links.get(currency) or {}).get("link") or None
    changed = cleaned != previous

    if not cleaned:
        links.pop(currency, None)
        _store_aba_links(obj, links)
        if not links:
            # No currency left at all: the merchant is disconnected.
            obj.chamabapay_store_id = None
        return "none"

    entry = dict(links.get(currency) or {})
    entry["link"] = cleaned
    entry.setdefault("status", "none")
    links[currency] = entry
    _store_aba_links(obj, links)

    provider = await payment_provider_for(db)
    ensure_store = getattr(provider, "ensure_store", None)
    if ensure_store is None:
        if changed or force:
            entry["status"] = "pending"
            links[currency] = entry
            _store_aba_links(obj, links)
        return entry["status"]

    # A currency that has never been registered with the provider (status "none")
    # must go through ensure_store even when its link is unchanged: otherwise a
    # second currency is stored but never activated, which looks like support while
    # nothing can actually be paid in it.
    if not changed and entry.get("status") not in (None, "none") and getattr(obj, "chamabapay_store_id", None) and not force:
        return entry["status"]

    try:
        result = await ensure_store(
            external_id,
            cleaned,
            merchant_account_id=_aba_link_merchant_account_id(cleaned),
            merchant_name=merchant_name,
            store_id=getattr(obj, "chamabapay_store_id", None),
            currency=currency,
        )
    except PaymentProviderError as exc:
        # A provider blip must not disconnect a link that already works: clearing
        # the store reference here made one failed test permanently stop KHQR
        # ("unavailable until the ... link is active") until someone re-saved the
        # link. Keep the working link and its store, and report the failure to
        # whoever asked so the merchant sees the real reason.
        logger.warning(
            "ChmabaPay link sync failed for %s %s (%s): %s",
            type(obj).__name__,
            getattr(obj, "id", None),
            currency,
            exc,
        )
        if entry.get("status") != "active":
            entry["status"] = "error"
            links[currency] = entry
            _store_aba_links(obj, links)
        return "error"

    obj.chamabapay_store_id = result.get("id") or getattr(obj, "chamabapay_store_id", None)
    entry["status"] = "active" if (result.get("status") or "active") == "active" else "pending"
    links[currency] = entry
    _store_aba_links(obj, links)
    return entry["status"]


async def active_payment_provider(db: AsyncSession) -> ChmabaPayClient:
    """Resolve the ChmabaPay provider (admin-managed settings, env fallback)."""
    cfg = await load_payment_settings(db)
    return ChmabaPayClient(
        mode=cfg.get("chamabapay_mode") or None,
        api_url=cfg.get("chamabapay_api_url") or None,
        api_key=cfg.get("chamabapay_api_key") or None,
    )


async def create_khqr_payment(provider: ChmabaPayClient, amount: Decimal, reference: str, **kwargs) -> ProviderPayment:
    """Mint a KHQR payment and feed the platform-health signal.

    The health sweep can see that ChmabaPay answers, but not that a cashier just
    failed to take money. Recording the attempt here is what turns "we cannot
    generate KHQR and nobody knows" into a paged incident.
    """
    try:
        payment = await provider.create_payment(amount, reference, **kwargs)
    except PaymentProviderError as exc:
        health_service.record_khqr_failure(str(exc))
        raise
    health_service.record_khqr_success()
    return payment


# ChmabaPay creates ``Internal Probe`` for the platform's own payment smoke and
# then disables it. It answers ``is_internal`` like the store that collects plan
# fees, so caching it silently pointed every plan checkout at a store ChmabaPay
# rejects with ``store_not_found`` - and kept doing it after the smoke was done
# with it. Never treat it as the platform store.
_PLATFORM_STORE_EXCLUDED_EXTERNAL_IDS = frozenset({"chamabapay-internal-probe"})


def _store_is_active(store: dict) -> bool:
    return (store.get("status") or "active").lower() == "active"


def _usable_platform_store(stores: list[dict]) -> dict | None:
    """The store that should collect plan fees: an active internal store.

    The payment-smoke store is skipped: it exists only for the probe, is
    disabled once the probe finishes, and minting plan fees against it fails.
    """
    for store in stores:
        if not store.get("is_internal") or not store.get("id"):
            continue
        if (store.get("external_id") or "").strip().lower() in _PLATFORM_STORE_EXCLUDED_EXTERNAL_IDS:
            continue
        if _store_is_active(store):
            return store
    return None


async def resolve_platform_store_id(db: AsyncSession, provider: ChmabaPayClient) -> str | None:
    """Find the ChmabaPay store that collects Chmaba plan fees.

    Uses the effective settings — a value stored by an admin overrides the env
    default (``load_payment_settings``) — otherwise auto-detects an active
    internal store and caches it, so the platform store id is not something
    operators must supply.

    A configured store that ChmabaPay still lists as active, or does not list at
    all, is kept: the platform's own store can live outside the API key's
    account, so absence from ``list_stores`` is not proof it is gone. A store
    the provider reports as disabled is dropped instead of being used until
    someone edits settings, which is how every plan checkout started answering
    502 with ``store_not_found``.
    """
    configured = (await load_payment_settings(db)).get("chamabapay_platform_store_id")
    try:
        stores = await provider.list_stores()
    except PaymentProviderError:
        return configured or None
    if configured:
        known = next((store for store in stores if str(store.get("id")) == configured), None)
        if known is None or _store_is_active(known):
            return configured
        logger.warning(
            "Configured ChmabaPay platform store %s is %s; resolving another internal store",
            configured,
            known.get("status"),
        )
    usable = _usable_platform_store(stores)
    store_id = str(usable["id"]) if usable else None
    if store_id:
        await save_payment_settings(db, {"chamabapay_platform_store_id": store_id})
        return store_id
    return None


def _plan_checkout_failure_detail(exc: PaymentProviderError) -> str:
    """Turn a provider failure into something whoever pays the bill can act on.

    ``store_not_found`` has one known fix - the store that collects plan fees was
    deleted or disabled in ChmabaPay - so name the setting instead of echoing a
    provider code that reads like a transient outage.
    """
    message = str(exc)
    if "store_not_found" in message:
        return "The ChmabaPay store that collects plan payments is missing or disabled. Set the platform store in Admin -> Settings -> Payments, then try again."
    return message


async def request_billing_payment(db: AsyncSession, amount, reference: str, metadata: dict) -> tuple[str, ProviderPayment]:
    """Create a billing payment with ChmabaPay.

    Rolls the transaction back and raises 502 on provider failure, logging the
    provider's own reason: a plan checkout that fails here is money the platform
    does not collect, and the in-memory health signal alone is not searchable.
    """
    provider = await active_payment_provider(db)
    store_ref = await resolve_platform_store_id(db, provider)
    if not store_ref:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="ChmabaPay platform store not found. Create an internal store in ChmabaPay, or set CHAMABAPAY_PLATFORM_STORE_ID.",
        )
    try:
        result = await create_khqr_payment(provider, amount, reference, idempotency_key=reference, store_ref=store_ref, metadata=metadata)
    except PaymentProviderError as exc:
        logger.warning(
            "Plan checkout failed at ChmabaPay (store=%s, amount=%s, plan=%s, reference=%s): %s",
            store_ref,
            amount,
            (metadata or {}).get("plan_code"),
            reference,
            exc,
        )
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=_plan_checkout_failure_detail(exc)) from exc
    return provider.name, result


async def mark_held_ticket_paid(db: AsyncSession, order: Order, *, external_id: str | None = None, paid_at: datetime | None = None) -> HeldOrder | None:
    """Keep the kitchen ticket in step when the order it belongs to is settled.

    A public order is two records - the sale and the ticket the kitchen board
    reads - and they must agree. Matching by the link first and the provider id
    second covers orders created before the link existed. Idempotent.
    """
    ticket = (await db.execute(select(HeldOrder).where(HeldOrder.order_id == order.id))).scalar_one_or_none()
    if ticket is None and external_id:
        ticket = (await db.execute(select(HeldOrder).where(HeldOrder.payment_external_id == external_id))).scalar_one_or_none()
    if ticket is not None and not ticket.paid_at:
        ticket.payment_status = "paid"
        ticket.paid_at = paid_at or now_utc()
    return ticket


async def reconcile_held_order_payment(db: AsyncSession, held: HeldOrder, *, provider: Any | None = None) -> str | None:
    """Ask the provider about a ticket's QR, then settle the sale behind it.

    Ticket-first callers (the shopper's status page, the background sweep) must
    not leave the order behind: marking only the ticket paid made the kitchen
    start work the reports never recorded. The reverse already holds after this:
    an order settled through the till or the merchant's Orders page marks its
    ticket too. Returns the provider status, or ``None`` when it was not asked.
    """
    if (held.payment_status or "unpaid") != "pending" or not held.payment_external_id:
        return None
    if provider is None:
        provider = await active_payment_provider(db)
    reconcile = getattr(provider, "reconcile", None)
    if reconcile is None:
        return None
    try:
        result = await reconcile(held.payment_external_id)
    except PaymentProviderError:
        return None
    provider_status = str(result.get("status", "")).upper()
    if provider_status == "PAID":
        paid_at = now_utc()
        if held.order_id:
            try:
                # A savepoint so a sale that can no longer be fulfilled (the last
                # unit went elsewhere) still leaves the ticket paid, without
                # committing a half-applied completion.
                async with db.begin_nested():
                    order = (
                        await db.execute(
                            select(Order)
                            .where(Order.id == held.order_id)
                            .options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.refunds), selectinload(Order.customer))
                        )
                    ).scalar_one_or_none()
                    if order is not None and order.status not in {"paid", "refunded"}:
                        payment = next((row for row in order.payments if row.external_id == held.payment_external_id), None)
                        if payment is None:
                            payment = next((row for row in order.payments if row.status != "paid" and row.external_id), None)
                        if payment is not None and payment.status != "paid":
                            payment.status = "paid"
                            await db.flush()
                            await settle_order_after_payment(db, order, paid_at)
                            await _notify_stock_shortfall(db, order)
            except HTTPException as exc:
                if exc.status_code != status.HTTP_409_CONFLICT:
                    raise
                logger.warning("Held-order payment settled but order %s could not complete: %s", held.order_id, exc.detail)
        # Set after the savepoint, so a rolled-back completion cannot take the
        # ticket's paid state with it: the money is real even when the sale is not.
        held.payment_status = "paid"
        held.paid_at = held.paid_at or paid_at
    elif provider_status in {"FAILED", "EXPIRED"}:
        held.payment_status = "failed" if provider_status == "FAILED" else "expired"
    return provider_status


async def _notify_stock_shortfall(db: AsyncSession, order: Order) -> None:
    """Tell managers when a late payment completed a sale whose unit had left.

    ``complete_order`` records the money (it is real) but refuses to draw stock
    that another sale already took. That is not something the till can resolve,
    so the owner/manager gets an actionable notification instead.
    """
    shortfall = getattr(order, "stock_shortfall", None)
    if not shortfall:
        return
    store = await db.get(Store, order.store_id)
    summary = ", ".join(f"{row['product_name']} x{row['missing_units']}" for row in shortfall)
    logger.warning("Order %s settled after its stock was released: %s", order.order_number, summary)
    if store is None:
        return
    await notify_company_managers(
        db,
        store.company_id,
        order.store_id,
        "late_payment_review",
        f"Stock check needed: {order.order_number}",
        f"{summary} could not be drawn from stock. The unit may already be sold or removed - check the stock ledger before refunding or replacing it.",
    )
    await record_activity(
        db,
        "order.late_payment_stock_shortfall",
        company_id=store.company_id,
        store_id=order.store_id,
        details={"order_number": order.order_number, "shortfall": summary},
    )


async def reconcile_pending_order_payment(db: AsyncSession, order: Order) -> bool:
    """Re-check a pending KHQR order payment with the provider.

    ChmabaPay QR codes expire in about three minutes but can still settle after
    expiry ("late payment"). On read, an open KHQR payment is re-checked against
    the provider and the order completed when it reports PAID. A no-op for
    providers without reconciliation, and safe to call repeatedly.

    A completed order also marks its kitchen ticket paid, so settling through
    the till or the merchant's Orders page cannot leave the board behind.
    """
    if order.status in {"paid", "cancelled", "refunded"}:
        # A closed sale must never be revived by a provider read: its stock and
        # refunds already moved. The webhook ignores these too.
        return False
    open_payments = [payment for payment in order.payments if payment.status != "paid" and payment.external_id]
    if not open_payments:
        return False
    provider = await active_payment_provider(db)
    reconcile = getattr(provider, "reconcile", None)
    if reconcile is None:
        return False
    paid = False
    changed = False
    for payment in open_payments:
        try:
            result = await reconcile(payment.external_id)
        except PaymentProviderError:
            continue
        payment_status = str(result.get("status", "")).upper()
        if payment_status == "PAID":
            payment.status = "paid"
            changed = True
            # A split cash + KHQR order settles across more than one payment row;
            # finalize only once every tender has been paid. A deposit QR opens
            # the reservation for pickup instead of completing it.
            if await settle_order_after_payment(db, order, now_utc()):
                paid = True
                await _notify_stock_shortfall(db, order)
                if order.status == "paid":
                    await mark_held_ticket_paid(db, order, external_id=payment.external_id)
            continue
        if payment_status == "FAILED" and payment.status == "pending":
            payment.status = "failed"
            changed = True
    if changed:
        await db.commit()
    return paid


async def workspace_response(db: AsyncSession, membership: Membership, store: Store) -> WorkspaceRead:
    company = await get_company(db, membership.company_id)
    subscription_result = await db.execute(
        select(Subscription).where(Subscription.company_id == company.id, Subscription.status.in_(["active", "pending"])).order_by(Subscription.created_at.desc())
    )
    subscription = subscription_result.scalars().first()
    if not subscription:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Company has no active plan")
    billing_payment_result = await db.execute(
        select(BillingPayment)
        .where(BillingPayment.subscription_id == subscription.id, BillingPayment.status != "paid")
        .order_by(BillingPayment.created_at.desc())
        .limit(1)
    )
    billing_payment = billing_payment_result.scalar_one_or_none()
    entitlement = await load_entitlement(db, company.id)
    return WorkspaceRead(
        company=CompanyRead.model_validate(company),
        store=StoreRead.model_validate(store),
        subscription=SubscriptionRead.model_validate(subscription),
        membership_role=membership.role,
        billing_payment=BillingPaymentRead.model_validate(billing_payment).model_dump(mode="json") if billing_payment else None,
        capabilities=list(capabilities_for(company.vertical, store.preferences)),
        capability_defaults=list(default_capabilities(company.vertical)),
        plan_features=sorted(key for key, enabled in entitlement.plan.capabilities.items() if enabled),
        permissions=await member_permissions(db, membership),
    )


@router.get("/health", response_model=HealthResponse, tags=["system"])
async def health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Liveness plus a summary of the last platform sweep.

    Deliberately still answers 200 when a dependency is down: the container
    healthcheck polls this every few seconds, and a red dependency must page a
    human - not restart the API in a loop. Names are omitted because the route
    is public; the detail lives in Admin -> System health.
    """
    await db.execute(select(1))
    dependencies = await health_service.health_summary(db)
    return HealthResponse(status="ok", service=settings.app_name, version="v1", database="connected", dependencies=dependencies)


async def issue_verification_code(db: AsyncSession, user_id: UUID) -> tuple[str, UUID]:
    """Issue a fresh email confirmation code, retiring any previous one.

    Returns ``(code, verification_id)``. The id is the row's UUID: the client
    sends it with the code so the check is bound to this account instead of
    searching the whole six-digit space. Codes are six digits and
    ``token_hash`` is globally unique, so two users can draw the same code;
    retry instead of letting the insert violate the unique constraint.
    """
    await db.execute(
        EmailVerificationToken.__table__.update()
        .where(EmailVerificationToken.user_id == user_id, EmailVerificationToken.used_at.is_(None))
        .values(used_at=now_utc())
    )
    for _ in range(20):
        code = create_verification_code()
        digest = hash_opaque_token(code)
        exists = (await db.execute(select(EmailVerificationToken.id).where(EmailVerificationToken.token_hash == digest))).scalar_one_or_none()
        if exists is None:
            token = EmailVerificationToken(user_id=user_id, token_hash=digest, expires_at=now_utc() + timedelta(hours=24))
            db.add(token)
            await db.flush()
            return code, token.id
    raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Could not issue a confirmation code. Please try again.")


async def enforce_turnstile(token: str | None, request: Request) -> None:
    """Reject a bot-flagged auth request when Turnstile is configured.

    A no-op unless ``turnstile_secret_key`` is set, so development, tests and
    deployments without keys keep working without the widget.
    """
    if not settings.turnstile_enabled:
        return
    # Send the visitor, not the nginx container, so Cloudflare can bind the
    # token to the address that solved it.
    remote_ip = client_ip(request)
    if not await verify_turnstile(token, remote_ip=remote_ip):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="We could not verify that you are human. Please refresh and try again.",
        )


@router.post("/auth/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED, tags=["auth"])
async def register(payload: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)) -> RegisterResponse:
    await enforce_turnstile(payload.turnstile_token, request)
    email = payload.email.lower()
    reason = email_policy.blocked_reason(email)
    if reason:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")
    user = User(email=email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    await db.flush()
    await contacts_service.link_contact_for_user(db, user.email, user.id)
    code, verification_id = await issue_verification_code(db, user.id)
    await record_activity(db, "user.registered", user=user, details={"full_name": user.full_name})
    emit(db, "user.registered", user=user, properties={"method": "password"})
    await db.commit()
    await db.refresh(user)
    await send_verification_email(user.email, code)
    return RegisterResponse(
        user=user_read(user),
        message="Check your email to confirm your account",
        verification_id=verification_id,
        dev_verification_token=code if settings.environment in {"development", "test"} else None,
        mailhog_url=settings.mailhog_ui_url if settings.environment in {"development", "test"} else None,
    )


@router.post("/auth/resend-verification", response_model=ResendVerificationResponse, tags=["auth"])
async def resend_verification(payload: ResendVerificationRequest, db: AsyncSession = Depends(get_db)) -> ResendVerificationResponse:
    # Turnstile is enforced on register/login only; the confirmation screen has
    # no widget, so a token is not required here. A per-address window stops the
    # endpoint being used to bomb one inbox with codes.
    email = payload.email.lower()
    if not support_service.check_rate_limit(f"resend-email:{email}", limit=1, window_seconds=60):
        return ResendVerificationResponse(message="If this email belongs to an unverified Chmaba account, a new code is on its way.")
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or user.is_email_verified:
        # Stay vague so the endpoint cannot be used to probe which emails exist.
        return ResendVerificationResponse(message="If this email belongs to an unverified Chmaba account, a new code is on its way.")
    code, verification_id = await issue_verification_code(db, user.id)
    await db.commit()
    await send_verification_email(user.email, code)
    return ResendVerificationResponse(
        message="A new confirmation code was sent to your email",
        verification_id=verification_id,
        dev_verification_token=code if settings.environment in {"development", "test"} else None,
        mailhog_url=settings.mailhog_ui_url if settings.environment in {"development", "test"} else None,
    )


@router.post("/auth/verify-email", response_model=UserRead, tags=["auth"])
async def verify_email(payload: VerifyEmailRequest, db: AsyncSession = Depends(get_db)) -> UserRead:
    query = select(EmailVerificationToken).where(EmailVerificationToken.token_hash == hash_opaque_token(payload.token))
    attempt_key = None
    if payload.verification_id is not None:
        # Bind the attempt to the exact pending row issued to this signup.
        query = query.where(EmailVerificationToken.id == payload.verification_id)
        # Even a bound six-digit code is guessable if one id can be tried
        # indefinitely. Five attempts per fifteen minutes makes a self-service
        # brute force impractical, while a real typo still fits.
        attempt_key = f"verify-token:{payload.verification_id}"
        if not support_service.check_rate_limit(attempt_key, limit=5, window_seconds=15 * 60):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many confirmation attempts. Request a new code and try again.",
            )
    elif settings.environment == "production":
        # A code alone must never be enough in production: the six-digit space is
        # small, and a global lookup lets a bot walk it.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="verification_id is required",
        )
    result = await db.execute(query)
    verification = result.scalar_one_or_none()
    if not verification or verification.used_at or verification.expires_at < now_utc():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification token is invalid or expired")
    user_result = await db.execute(select(User).where(User.id == verification.user_id))
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.is_email_verified = True
    verification.used_at = now_utc()
    if attempt_key:
        support_service.clear_rate_limit(attempt_key)
    await record_activity(db, "user.email_verified", user=user)
    emit(db, "user.email_verified", user=user, properties={"method": "code"})
    await db.commit()
    await db.refresh(user)
    await send_welcome_email(user.email, user.full_name, username_for(user.email, user.full_name))
    return user_read(user)


def _refresh_cookie_samesite() -> str:
    """Return the SameSite mode the refresh cookie must use.

    The web app and the API may live on different origins. In that case a
    "lax" cookie set on the API origin is a third-party cookie and is not sent
    on the fetch to ``/auth/refresh``, which silently ends the session when the
    short access token expires. Production runs over HTTPS, so "none" (which
    requires Secure) is safe; local development stays "lax" over plain http.
    """
    return "none" if settings.environment == "production" else "lax"


def _set_refresh_cookie(response: Response, token: str, *, max_age: int | None) -> None:
    """Store the refresh token in an httpOnly cookie.

    ``max_age`` is the remaining lifetime of the session in seconds, so the
    cookie and the server-side session expire together. The cookie is httpOnly
    so JavaScript (and therefore any XSS) can never read it.
    """
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=max_age,
        httponly=True,
        samesite=_refresh_cookie_samesite(),
        secure=settings.environment == "production",
        path="/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/")


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
async def login(payload: LoginRequest, response: Response, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    await enforce_turnstile(payload.turnstile_token, request)
    email = payload.email.lower()
    # Count the attempt before checking the password, and clear the window on a
    # success. A failure therefore accumulates, but a person who signs in
    # correctly is never left locked out by their own earlier typos.
    attempt_key = f"login-attempt:{email}"
    if not support_service.check_rate_limit(
        attempt_key,
        limit=settings.auth_login_failure_limit,
        window_seconds=settings.auth_login_failure_window_minutes * 60,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait a moment and try again.",
            headers={"Retry-After": "60"},
        )
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is suspended")
    if not user.is_email_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirm your email before signing in")
    support_service.clear_rate_limit(attempt_key)
    new_device = await is_new_device(db, user.id, user_agent=request.headers.get("user-agent"))
    session, refresh_token = await create_session(db, user, remember=payload.remember_me, request=request)
    await record_activity(db, "user.logged_in", user=user, details={"method": "password"})
    emit(db, "user.logged_in", user=user, properties={"method": "password"})
    cookie_max_age = session_cookie_max_age(session)
    await db.commit()
    if new_device:
        # Best-effort security notice; never block the sign-in if mail is down.
        try:
            await send_new_signin_email(
                user.email,
                user.full_name,
                device=request.headers.get("user-agent"),
                ip=request.client.host if request.client else None,
            )
        except Exception:
            pass
    _set_refresh_cookie(response, refresh_token, max_age=cookie_max_age)
    return TokenResponse(
        access_token=create_token(user.id, session_id=session.id),
        expires_in=settings.jwt_access_ttl_minutes * 60,
        user=user_read(user),
    )


@router.post("/auth/refresh", response_model=TokenResponse, tags=["auth"])
async def refresh_access_token(response: Response, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Rotate the refresh cookie and mint a fresh short-lived access token."""
    raw = request.cookies.get(settings.session_cookie_name)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=SESSION_EXPIRED_DETAIL)
    session, new_token = await rotate_session(db, raw, request=request)
    if session is None or new_token is None:
        await db.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=SESSION_EXPIRED_DETAIL)
    user = (await db.execute(select(User).where(User.id == session.user_id, User.is_active.is_(True)))).scalar_one_or_none()
    if user is None:
        session.revoked_at = now_utc()
        await db.commit()
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=SESSION_EXPIRED_DETAIL)
    cookie_max_age = session_cookie_max_age(session)
    await db.commit()
    _set_refresh_cookie(response, new_token, max_age=cookie_max_age)
    return TokenResponse(
        access_token=create_token(user.id, session_id=session.id),
        expires_in=settings.jwt_access_ttl_minutes * 60,
        user=user_read(user),
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
async def logout(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Revoke the current session so its access token stops working at once."""
    raw = request.cookies.get(settings.session_cookie_name)
    if raw:
        await revoke_session_by_token(db, raw)
        await db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


@router.post("/auth/google", response_model=GoogleAuthResponse, tags=["auth"])
async def google_signin(payload: GoogleSignInRequest, response: Response, request: Request, db: AsyncSession = Depends(get_db)) -> GoogleAuthResponse:
    if not settings.google_client_id:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google sign-in is not configured")
    try:
        claims = verify_google_id_token(payload.id_token, settings.google_client_id)
    except Exception:
        logger.exception("Google ID token verification failed during POST /auth/google")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google sign-in failed. Please try again")
    user, is_new_user = await _google_claims_to_user(db, claims)
    session, refresh_token = await create_session(db, user, remember=payload.remember_me, request=request)
    await record_activity(db, "user.google_signup" if is_new_user else "user.google_login", user=user)
    cookie_max_age = session_cookie_max_age(session)
    await db.commit()
    await db.refresh(user)
    if is_new_user:
        await send_welcome_email(user.email, user.full_name, username_for(user.email, user.full_name))
    _set_refresh_cookie(response, refresh_token, max_age=cookie_max_age)
    return GoogleAuthResponse(
        access_token=create_token(user.id, session_id=session.id),
        expires_in=settings.jwt_access_ttl_minutes * 60,
        user=user_read(user),
        is_new_user=is_new_user,
    )


async def _google_claims_to_user(db: AsyncSession, claims: dict) -> tuple[User, bool]:
    """Find or create the merchant behind verified Google claims. Returns (user, is_new_user)."""
    sub = claims.get("sub")
    email = (claims.get("email") or "").lower().strip()
    if not sub or not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Google did not return a valid profile")
    if not claims.get("email_verified"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your Google account email is not verified")

    result = await db.execute(select(User).where(User.google_sub == sub))
    user = result.scalar_one_or_none()
    if user is None:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if user is not None and user.google_sub is not None and user.google_sub != sub:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This email is already linked to a different Google account",
            )

    is_new_user = user is None
    if is_new_user:
        full_name = (claims.get("name") or "").strip() or email.split("@", 1)[0]
        user = User(
            email=email,
            full_name=full_name[:160],
            password_hash=hash_password(secrets.token_urlsafe(48)),
            is_email_verified=True,
            google_sub=sub,
        )
        db.add(user)
    else:
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is deactivated")
        if user.platform_role in {"admin", "super_admin"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Sign in with Google is only available for merchant accounts. Admins must use email and password",
            )
        if user.google_sub is None:
            user.google_sub = sub
        if not user.is_email_verified:
            user.is_email_verified = True
    return user, is_new_user


@router.get("/auth/google/authorize", tags=["auth"])
async def google_authorize(
    remember: bool = Query(default=False),
    platform: str | None = Query(default=None),
) -> RedirectResponse:
    if not settings.google_client_id or not settings.google_client_secret or not settings.google_redirect_uri:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google sign-in is not configured")
    # The OAuth round-trip has no request body, so the "remember me" choice
    # rides along in the state (which is already CSRF-bound to a cookie) and is
    # read back in the callback. ".r" = remembered, ".p" = session-only.
    state = secrets.token_urlsafe(24) + (".r" if remember else ".p")
    params = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "online",
            "state": state,
            "prompt": "select_account",
        }
    )
    redirect = RedirectResponse(f"{GOOGLE_AUTH_URL}?{params}", status_code=status.HTTP_302_FOUND)
    redirect.set_cookie(
        "chmaba_oauth_state",
        state,
        httponly=True,
        samesite="lax",
        max_age=600,
        path="/",
    )
    # Where the callback should hand the token back. Phones cannot receive the
    # web app's fragment, so the Android client asks for its own scheme and the
    # callback redirects to chmaba://auth instead. Only this fixed value is
    # honoured, so the parameter cannot be used as an open redirect.
    if (platform or "").lower() == "android":
        redirect.set_cookie(
            "chmaba_oauth_platform",
            "android",
            httponly=True,
            samesite="lax",
            max_age=600,
            path="/",
        )
    return redirect


@router.get("/auth/google/callback", tags=["auth"])
async def google_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> RedirectResponse:
    # The authorize step records whether this round-trip belongs to the Android
    # client; if so the token is handed back through the app's own scheme rather
    # than the web app's fragment, which a phone cannot receive.
    on_android = (request.cookies.get("chmaba_oauth_platform") or "").lower() == "android"

    def redirect_to_login(notice: str, *, extra: dict[str, str] | None = None) -> RedirectResponse:
        params = {"google_error": notice} if extra is None else extra
        base = "chmaba://auth" if on_android else f"{settings.frontend_url}/login"
        target = f"{base}#{urlencode(params)}"
        response = RedirectResponse(target, status_code=status.HTTP_302_FOUND)
        response.delete_cookie("chmaba_oauth_state", path="/")
        response.delete_cookie("chmaba_oauth_platform", path="/")
        return response

    if not settings.google_client_id or not settings.google_client_secret or not settings.google_redirect_uri:
        return redirect_to_login("Google sign-in is not configured")
    expected_state = request.cookies.get("chmaba_oauth_state")
    if error or not code or not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return redirect_to_login("Google sign-in was cancelled or failed. Please try again")
    remember = state.endswith(".r")
    try:
        token_response = await exchange_authorization_code(
            code, settings.google_client_id, settings.google_client_secret, settings.google_redirect_uri
        )
        claims = verify_google_id_token(token_response["id_token"], settings.google_client_id)
        user, is_new_user = await _google_claims_to_user(db, claims)
        await record_activity(db, "user.google_signup" if is_new_user else "user.google_login", user=user)
        await db.commit()
        await db.refresh(user)
    except HTTPException as exc:
        await db.rollback()
        return redirect_to_login(exc.detail)
    except Exception:
        await db.rollback()
        logger.exception("Google OAuth callback failed after authorization code exchange")
        return redirect_to_login("Google sign-in failed. Please try again")
    session, refresh_token = await create_session(db, user, remember=remember, request=request)
    cookie_max_age = session_cookie_max_age(session)
    await db.commit()
    if is_new_user:
        await send_welcome_email(user.email, user.full_name, username_for(user.email, user.full_name))
    access_token = create_token(user.id, session_id=session.id)
    response = redirect_to_login(
        "",
        extra={
            "access_token": access_token,
            "is_new_user": "1" if is_new_user else "0",
            "remember": "1" if remember else "0",
        },
    )
    _set_refresh_cookie(response, refresh_token, max_age=cookie_max_age)
    return response


@router.post("/auth/request-password-reset", tags=["auth"])
async def request_password_reset(payload: PasswordResetRequest, request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await enforce_turnstile(payload.turnstile_token, request)
    # Serialise requests for one account so two simultaneous "send me a link"
    # taps cannot both retire the old token and then insert a live one.
    email = payload.email.lower()
    # The same vague answer on every path: a caller must not learn whether the
    # address exists, and the limit must not become an account oracle.
    if not support_service.check_rate_limit(f"reset-email:{email}", limit=3, window_seconds=3600):
        return {"message": "If an active account exists for this email, a reset link has been sent"}
    result = await db.execute(select(User).where(User.email == email, User.is_active.is_(True)).with_for_update())
    user = result.scalar_one_or_none()
    if user:
        # Retire every earlier link before issuing a new one. Otherwise a user
        # who asks twice leaves two working links in their inbox, and using the
        # newer one would not stop the older one from resetting the password
        # again. Only the most recent email should ever be usable.
        await db.execute(
            PasswordResetToken.__table__.update()
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now_utc())
        )
        raw_token = create_opaque_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hash_opaque_token(raw_token), expires_at=now_utc() + timedelta(minutes=30)))
        await record_activity(db, "user.password_reset_requested", user=user)
        await db.commit()
        await send_password_reset_email(user.email, raw_token)
    return {"message": "If an active account exists for this email, a reset link has been sent"}


@router.post("/auth/reset-password/validate", tags=["auth"])
async def validate_password_reset(payload: PasswordResetTokenRequest, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    """Report whether a reset link can still be used.

    The reset page calls this before showing the form, so a spent or expired
    link says so immediately instead of looking valid until the user submits.
    """
    result = await db.execute(
        select(PasswordResetToken.id)
        .join(User, User.id == PasswordResetToken.user_id)
        .where(
            PasswordResetToken.token_hash == hash_opaque_token(payload.token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now_utc(),
            User.is_active.is_(True),
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset link is invalid or has expired")
    return {"valid": True}


@router.post("/auth/reset-password", tags=["auth"])
async def reset_password(payload: PasswordResetConfirmRequest, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    # Lock the row so two simultaneous submissions of the same link cannot
    # both pass the "not used yet" check and apply two different passwords.
    result = await db.execute(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_opaque_token(payload.token))
        .with_for_update()
    )
    reset_token = result.scalar_one_or_none()
    if not reset_token or reset_token.used_at or reset_token.expires_at < now_utc():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset token is invalid or expired")
    user_result = await db.execute(select(User).where(User.id == reset_token.user_id, User.is_active.is_(True)).with_for_update())
    user = user_result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password reset token is invalid or expired")
    user.password_hash = hash_password(payload.password)
    # Spend every outstanding link for the account, not just the one used:
    # older emails can still sit in an inbox and must not reopen an account
    # whose password has just been changed.
    await db.execute(
        PasswordResetToken.__table__.update()
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now_utc())
    )
    # A reset is the recovery path after a suspected compromise, so every
    # existing sign-in must stop rather than keep a live refresh token.
    await revoke_user_sessions(db, user.id)
    await record_activity(db, "user.password_reset", user=user)
    await db.commit()
    # Best-effort security notice; never fail the reset if mail is down.
    try:
        await send_password_changed_email(user.email, user.full_name)
    except Exception:
        pass
    return {"message": "Password has been reset. You can sign in now"}


@router.get("/auth/me", response_model=UserRead, tags=["auth"])
async def me(user: User = Depends(get_current_user)) -> UserRead:
    return user_read(user)


def _validated_slug(value: str, reserved: frozenset[str]) -> str:
    """Validate a merchant-supplied slug, turning a bad value into a 400."""
    try:
        return ensure_not_reserved(clean_slug(value), reserved)
    except InvalidSlug as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


def _retired_slug(column, slug: str):
    """SQL predicate: ``slug`` appears in a JSON list of retired addresses.

    ``previous_slugs`` is a plain ``JSON`` column, and Postgres only supports the
    containment operator on ``jsonb``, so the column is cast for the comparison.
    A row that never renamed stores NULL, which casts to NULL and never matches -
    exactly the behaviour wanted.
    """
    return cast(column, JSONB).contains([slug])


async def _unique_company_slug(db: AsyncSession, base: str) -> str:
    """A free, non-reserved company slug derived from ``base``.

    Retired addresses count as taken: a renamed company keeps its old slug
    redirecting to the new one, so the value can never be handed to a second
    business.
    """
    taken: set[str] = set()
    for slug, history in (await db.execute(select(Company.slug, Company.previous_slugs))).all():
        if slug:
            taken.add(slug)
        taken.update(history or [])
    return allocate_slug(base, taken, RESERVED_COMPANY_SLUGS, fallback=DEFAULT_COMPANY_SLUG)


async def _unique_store_slug(db: AsyncSession, company_id: UUID, base: str) -> str:
    """A free, non-reserved store slug, unique within the company.

    As with companies, a retired store address stays reserved so a printed link
    keeps resolving instead of silently opening a different store.
    """
    taken: set[str] = set()
    rows = await db.execute(select(Store.slug, Store.previous_slugs).where(Store.company_id == company_id))
    for slug, history in rows.all():
        if slug:
            taken.add(slug)
        taken.update(history or [])
    return allocate_slug(base, taken, RESERVED_STORE_SLUGS, fallback=DEFAULT_STORE_SLUG)


async def _resolve_company_slug(db: AsyncSession, requested: str | None, name: str) -> str:
    """Use the merchant's slug when given (409 if taken), else generate one."""
    if not requested:
        return await _unique_company_slug(db, slugify(name, fallback=DEFAULT_COMPANY_SLUG))
    slug = _validated_slug(requested, RESERVED_COMPANY_SLUGS)
    clash = await db.scalar(
        select(Company.id).where(or_(Company.slug == slug, _retired_slug(Company.previous_slugs, slug)))
    )
    if clash:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That web address is already taken")
    return slug


async def _resolve_store_slug(db: AsyncSession, company_id: UUID, requested: str | None, name: str) -> str:
    """Use the merchant's slug when given (409 if taken), else generate one."""
    if not requested:
        return await _unique_store_slug(db, company_id, slugify(name, fallback=DEFAULT_STORE_SLUG))
    slug = _validated_slug(requested, RESERVED_STORE_SLUGS)
    clash = await db.scalar(
        select(Store.id).where(
            Store.company_id == company_id,
            or_(Store.slug == slug, _retired_slug(Store.previous_slugs, slug)),
        )
    )
    if clash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That web address is already used by another store",
        )
    return slug


@router.post("/workspaces/setup", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED, tags=["workspace"])
async def setup_workspace(payload: WorkspaceSetupRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> WorkspaceRead:
    existing_membership = await db.execute(select(Membership).where(Membership.user_id == user.id))
    if existing_membership.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="User already belongs to a workspace")
    currency_result = await db.execute(select(Currency).where(Currency.code == payload.currency_code, Currency.is_active.is_(True)))
    currency = currency_result.scalar_one_or_none()
    if not currency:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Currency is not supported")
    plan = await get_plan(db, payload.plan_code)
    company = Company(
        name=payload.company_name.strip(),
        country=payload.country,
        default_currency_code=currency.code,
        vertical=payload.vertical,
        slug=await _unique_company_slug(db, slugify(payload.company_name, fallback=DEFAULT_COMPANY_SLUG)),
    )
    db.add(company)
    await db.flush()
    store = Store(
        company_id=company.id,
        name=payload.store_name.strip(),
        address=payload.store_address,
        phone=payload.store_phone,
        timezone=payload.timezone,
        currency_code=currency.code,
        slug=await _unique_store_slug(db, company.id, slugify(payload.store_name, fallback=DEFAULT_STORE_SLUG)),
    )
    # Turn the onboarding answers into a per-store configuration: remember what
    # the merchant told us, and seed any capability packs they opted into that
    # their business type does not already enable. Stored as a delta so the
    # defaults keep tracking ``Company.vertical`` if it changes later.
    seeded_caps = [key for key in payload.capability_answers if key in CAPABILITY_KEYS]
    default_caps = set(default_capabilities(payload.vertical))
    added_caps = [key for key in seeded_caps if key not in default_caps]
    store.preferences = {
        "onboarding_profile": {
            "store_count_band": payload.store_count_band,
            "team_size_band": payload.team_size_band,
            "capability_answers": seeded_caps,
        },
        "capability_overrides": {"added": added_caps, "removed": []},
    }
    membership = Membership(company_id=company.id, user_id=user.id, role="owner", status="active")
    db.add_all([store, membership])
    await db.flush()
    db.add(MembershipStore(membership_id=membership.id, store_id=store.id))
    await seed_system_roles(db, company.id)
    await expenses_service.seed_default_expense_categories(db, company.id)
    db.add(CompanyCurrency(company_id=company.id, currency_code=currency.code, is_enabled=True, is_primary=True))
    subscription = Subscription(
        company_id=company.id,
        plan_code=plan.code,
        billing_cycle=payload.billing_cycle,
        status="active" if plan.code == "free" else "pending",
        starts_at=now_utc(),
        ends_at=None,
        plan_terms=None if plan.code == "free" else plan_terms(plan),
    )
    db.add(subscription)
    await db.flush()
    for name in default_categories(payload.vertical):
        db.add(Category(company_id=company.id, name=name))
    await db.flush()
    # Seed a few demo products so the owner can try a sale before entering
    # their own catalogue. They are flagged ``is_sample`` and excluded from
    # "added a product" counts everywhere.
    category_ids = {
        category.name: category.id
        for category in (await db.execute(select(Category).where(Category.company_id == company.id))).scalars().all()
    }
    for index, sample in enumerate(sample_products(payload.vertical)):
        opening_stock = Decimal(str(sample.get("opening_stock", 0)))
        cost_price = Decimal(str(sample["cost_price"])) if sample.get("cost_price") is not None else None
        product = Product(
            company_id=company.id,
            category_id=category_ids.get(str(sample.get("category"))),
            name=str(sample["name"]),
            sku=f"SAMPLE-{payload.vertical.upper()}-{index + 1}",
            price=Decimal(str(sample["price"])),
            cost_price=cost_price,
            unit=str(sample.get("unit", "each")),
            is_sample=True,
        )
        db.add(product)
        await db.flush()
        db.add(InventoryBalance(store_id=store.id, product_id=product.id, on_hand=opening_stock, reorder_point=10))
        if opening_stock:
            db.add(
                StockMovement(
                    store_id=store.id,
                    product_id=product.id,
                    quantity=opening_stock,
                    movement_type="opening_balance",
                    reason="sample_product",
                    unit_cost=cost_price,
                    created_by=user.id,
                )
            )
    billing_payment = None
    if payload.vertical == "restaurant":
        # A restaurant workspace starts with a usable floor: one area and one
        # table. Without this the Floor is empty until the owner finds
        # Settings → Tables, which new-owner testing showed they do not.
        area = DiningArea(store_id=store.id, name="Main floor", position=1)
        db.add(area)
        await db.flush()
        db.add(DiningTable(store_id=store.id, area_id=area.id, name="T1", seats=4, status="available", position=1))
    if plan.code != "free":
        billing_cycle = payload.billing_cycle
        total_amount = period_total(plan.monthly_price, billing_cycle)
        reference = f"plan-{company.id}-{uuid.uuid4().hex}"
        metadata = {"type": "subscription", "subscription_id": str(subscription.id), "plan_code": plan.code, "billing_cycle": billing_cycle}
        provider_name, provider_payment = await request_billing_payment(db, total_amount, reference, metadata)
        metadata["provider"] = provider_name
        billing_payment = BillingPayment(subscription_id=subscription.id, company_id=company.id, plan_code=plan.code, billing_cycle=billing_cycle, provider=provider_name, amount=total_amount, currency_code=provider_payment.currency, external_id=provider_payment.id, reference_id=provider_payment.reference_id or reference, status=provider_payment.status, qr_string=provider_payment.qr_string, checkout_url=provider_payment.checkout_url, provider_metadata=metadata)
        db.add(billing_payment)
    emit(
        db,
        "workspace.created",
        user=user,
        company_id=company.id,
        store_id=store.id,
        properties={
            "vertical": company.vertical,
            "plan_code": plan.code,
            "billing_cycle": payload.billing_cycle,
            "country": company.country,
            "currency": currency.code,
        },
    )
    emit(
        db,
        "plan.selected",
        user=user,
        company_id=company.id,
        store_id=store.id,
        properties={"plan_code": plan.code, "billing_cycle": payload.billing_cycle},
    )
    await db.commit()
    await db.refresh(membership)
    await db.refresh(store)
    await db.refresh(subscription)
    await send_store_ready_email(user.email, user.full_name, username_for(user.email, user.full_name), store.name)
    return WorkspaceRead(company=CompanyRead.model_validate(company), store=StoreRead.model_validate(store), subscription=SubscriptionRead.model_validate(subscription), membership_role=membership.role, billing_payment=BillingPaymentRead.model_validate(billing_payment).model_dump(mode="json") if billing_payment else None, capabilities=list(capabilities_for(company.vertical, store.preferences)), capability_defaults=list(default_capabilities(company.vertical)), plan_features=sorted(key for key, enabled in plan.capabilities.items() if enabled))


@router.get("/workspaces/current", response_model=WorkspaceRead, tags=["workspace"])
async def current_workspace(membership: Membership = Depends(get_current_membership), context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> WorkspaceRead:
    return await workspace_response(db, membership, context.store)


@router.get("/workspaces", response_model=list[WorkspaceMembershipRead], tags=["workspace"])
async def list_workspaces(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> list[WorkspaceMembershipRead]:
    """Every active workspace the caller belongs to, for a switcher."""
    rows = (
        await db.execute(
            select(Membership, Company.name)
            .join(Company, Company.id == Membership.company_id)
            .where(Membership.user_id == user.id, Membership.status == "active", Company.is_active.is_(True))
            .order_by(Membership.created_at)
        )
    ).all()
    chosen_id = (user.preferences or {}).get("current_company_id")
    return [
        WorkspaceMembershipRead(
            company_id=membership.company_id,
            name=name,
            role=membership.role,
            is_current=bool(chosen_id) and str(membership.company_id) == str(chosen_id),
        )
        for membership, name in rows
    ]


@router.post("/workspaces/switch", response_model=WorkspaceRead, tags=["workspace"])
async def switch_workspace(payload: WorkspaceSwitchRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> WorkspaceRead:
    """Persist the caller's chosen workspace and return its workspace payload."""
    membership = (
        await db.execute(
            select(Membership)
            .join(Company, Company.id == Membership.company_id)
            .where(Membership.user_id == user.id, Membership.company_id == payload.company_id, Membership.status == "active", Company.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if not membership:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found or not accessible")
    store_query = select(Store).where(Store.company_id == membership.company_id, Store.is_active.is_(True)).order_by(Store.created_at)
    if membership.role != "owner":
        store_query = store_query.join(MembershipStore, MembershipStore.store_id == Store.id).where(MembershipStore.membership_id == membership.id)
    store = (await db.execute(store_query)).scalars().first()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace has no accessible store")
    preferences = dict(user.preferences or {})
    preferences["current_company_id"] = str(payload.company_id)
    user.preferences = preferences
    await db.commit()
    return await workspace_response(db, membership, store)


async def _role_permissions(db: AsyncSession, role_id: UUID) -> list[str]:
    return sorted((await db.execute(select(RolePermission.permission).where(RolePermission.role_id == role_id))).scalars().all())


def _role_read(role: Role, permissions: list[str]) -> RoleRead:
    return RoleRead(id=role.id, key=role.key, name=role.name, is_system=role.is_system, permissions=permissions)


async def _validate_assignable_role(db: AsyncSession, company_id: UUID, key: str) -> None:
    """A member can only be given a role that exists for their company (never owner)."""
    if key == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The owner role cannot be assigned")
    exists = await db.scalar(select(Role.id).where(Role.company_id == company_id, Role.key == key))
    if not exists:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown role")


@router.get("/permissions", response_model=list[PermissionRead], tags=["roles"])
async def list_permissions(membership: Membership = Depends(get_current_membership)) -> list[PermissionRead]:
    """The permission catalog (key, label, group) for the role editor."""
    return [PermissionRead(key=key, label=label, group=group) for key, (label, group) in PERMISSIONS.items()]


@router.get("/roles", response_model=list[RoleRead], tags=["roles"])
async def list_roles(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> list[RoleRead]:
    roles = (await db.execute(select(Role).where(Role.company_id == membership.company_id).order_by(Role.is_system.desc(), Role.created_at))).scalars().all()
    return [_role_read(role, await _role_permissions(db, role.id)) for role in roles]


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED, tags=["roles"])
async def create_role(payload: RoleCreateRequest, membership: Membership = Depends(require_permission("team.manage")), db: AsyncSession = Depends(get_db)) -> RoleRead:
    await require_plan_feature(db, membership.company_id, "custom_roles")
    unknown = sorted(set(payload.permissions) - set(ALL_PERMISSIONS))
    if unknown:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown permissions: {', '.join(unknown)}")
    slug = re.sub(r"[^a-z0-9]+", "_", payload.name.strip().lower()).strip("_")[:40]
    base = f"role_{slug}" if slug else "role_custom"
    existing = set((await db.execute(select(Role.key).where(Role.company_id == membership.company_id))).scalars().all())
    key = base
    suffix = 2
    while key in existing:
        key = f"{base}_{suffix}"
        suffix += 1
    role = Role(company_id=membership.company_id, key=key, name=payload.name.strip(), is_system=False)
    db.add(role)
    await db.flush()
    for permission in sorted(set(payload.permissions)):
        db.add(RolePermission(role_id=role.id, permission=permission))
    await db.commit()
    return _role_read(role, sorted(set(payload.permissions)))


@router.patch("/roles/{role_id}", response_model=RoleRead, tags=["roles"])
async def update_role(role_id: UUID, payload: RoleUpdateRequest, membership: Membership = Depends(require_permission("team.manage")), db: AsyncSession = Depends(get_db)) -> RoleRead:
    await require_plan_feature(db, membership.company_id, "custom_roles")
    role = (await db.execute(select(Role).where(Role.id == role_id, Role.company_id == membership.company_id))).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.key == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The owner role cannot be changed")
    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.permissions is not None:
        unknown = sorted(set(payload.permissions) - set(ALL_PERMISSIONS))
        if unknown:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown permissions: {', '.join(unknown)}")
        await db.execute(delete(RolePermission).where(RolePermission.role_id == role.id))
        for permission in sorted(set(payload.permissions)):
            db.add(RolePermission(role_id=role.id, permission=permission))
    await db.commit()
    return _role_read(role, await _role_permissions(db, role.id))


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["roles"])
async def delete_role(role_id: UUID, membership: Membership = Depends(require_permission("team.manage")), db: AsyncSession = Depends(get_db)) -> Response:
    await require_plan_feature(db, membership.company_id, "custom_roles")
    role = (await db.execute(select(Role).where(Role.id == role_id, Role.company_id == membership.company_id))).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")
    if role.is_system:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Built-in roles cannot be deleted")
    assigned = await db.scalar(select(func.count(Membership.id)).where(Membership.company_id == membership.company_id, Membership.role == role.key, Membership.status == "active"))
    if assigned:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Reassign members before deleting this role")
    await db.delete(role)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/company", response_model=CompanyRead, tags=["workspace"])
async def update_company(payload: CompanyUpdateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> CompanyRead:
    company = await get_company(db, membership.company_id)
    if payload.default_currency_code:
        await require_enabled_currency(db, company.id, payload.default_currency_code)
    for field in ("name", "country", "address", "email", "phone", "tax_id", "default_currency_code", "vertical"):
        value = getattr(payload, field)
        if value is not None:
            if isinstance(value, str) and field in {"name", "country"}:
                setattr(company, field, value.strip())
            elif isinstance(value, str):
                setattr(company, field, value.strip() or None)
            else:
                setattr(company, field, value)
    if "date_format" in payload.model_fields_set or "time_format" in payload.model_fields_set:
        # Stored in the company settings bag next to the approval policy so the
        # choice is shared by every store and teammate. Empty clears the override
        # and falls back to the device default.
        settings_bag = dict(company.settings or {})
        if "date_format" in payload.model_fields_set:
            if payload.date_format:
                settings_bag["date_format"] = payload.date_format
            else:
                settings_bag.pop("date_format", None)
        if "time_format" in payload.model_fields_set:
            if payload.time_format:
                settings_bag["time_format"] = payload.time_format
            else:
                settings_bag.pop("time_format", None)
        company.settings = settings_bag
    if "aba_payway_links" in payload.model_fields_set and payload.aba_payway_links is not None:
        for currency, link in payload.aba_payway_links.items():
            await sync_aba_payway_link(db, company, link, external_id=f"company:{company.id}", merchant_name=company.name, currency=currency)
    elif "aba_payway_link" in payload.model_fields_set:
        await sync_aba_payway_link(db, company, payload.aba_payway_link, external_id=f"company:{company.id}", merchant_name=company.name)
    if payload.slug is not None and "slug" in payload.model_fields_set:
        # A rename keeps the old slug in history, so a link already printed or
        # shared keeps resolving via the storefront redirect.
        new_slug = _validated_slug(payload.slug, RESERVED_COMPANY_SLUGS)
        if new_slug != company.slug:
            # Both a live address and a retired one are spoken for: another
            # business cannot take over a slug that still redirects here.
            clash = await db.scalar(
                select(Company.id).where(
                    Company.id != company.id,
                    or_(Company.slug == new_slug, _retired_slug(Company.previous_slugs, new_slug)),
                )
            )
            if clash:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That web address is already taken")
            # Reclaiming one of this company's own old addresses removes it from
            # history rather than leaving the same value as both current and old.
            history = [old for old in (company.previous_slugs or []) if old != new_slug]
            if company.slug and company.slug != new_slug and company.slug not in history:
                history.append(company.slug)
            company.previous_slugs = history or None
            company.slug = new_slug
    await db.commit()
    await db.refresh(company)
    return CompanyRead.model_validate(company)


_FIRST_STEP_TITLES = {
    "coffee": "Add your menu items",
    "restaurant": "Add your menu items",
    "mart": "Add products with barcodes",
    "electronics": "Add products with serial numbers",
    "shop": "Add your first product",
    "general": "Add your first product",
}

# Onboarding bands that imply the merchant runs more than one store.
_MULTI_STORE_BANDS = {"2-5", "6-50", "50+"}


async def _build_setup_steps(db: AsyncSession, company: Company, store: Store) -> list[SetupChecklistStepRead]:
    """The merchant's ordered setup journey, computed from real rows and their
    onboarding answers. Shared by the checklist endpoint and the support
    assistant so the coach and the AI agree on what comes next."""
    product_count = await db.scalar(select(func.count(Product.id)).where(Product.company_id == company.id, Product.is_active.is_(True), Product.is_sample.is_(False))) or 0
    paid_orders = await db.scalar(select(func.count(Order.id)).where(Order.store_id == store.id, Order.status == "paid")) or 0
    shifts = await db.scalar(select(func.count(Shift.id)).where(Shift.store_id == store.id)) or 0
    members = await db.scalar(select(func.count(Membership.id)).where(Membership.company_id == company.id, Membership.status == "active")) or 0
    payment_ready = bool(company.aba_payway_link)
    store_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == company.id)) or 0
    table_count = await db.scalar(select(func.count(DiningTable.id)).where(DiningTable.store_id == store.id)) or 0
    profile = store.preferences.get("onboarding_profile") if isinstance(store.preferences, dict) else None
    store_band = str(profile.get("store_count_band") or "") if isinstance(profile, dict) else ""
    team_band = str(profile.get("team_size_band") or "") if isinstance(profile, dict) else ""

    steps = [
        SetupChecklistStepRead(
            id="first-sale",
            title="Ring up your first sale",
            description="Try the register with a sample item - it takes about 30 seconds.",
            done=paid_orders > 0,
            href="pos",
            anchor="pos-new-sale",
            article_id="getting-started.first-sale",
        ),
        SetupChecklistStepRead(
            id="add-product",
            title=_FIRST_STEP_TITLES.get(company.vertical, _FIRST_STEP_TITLES["general"]),
            description="Add your own item to replace the samples.",
            done=product_count > 0,
            href="products",
            anchor="catalog-add-product",
            article_id="getting-started.add-products",
        ),
        SetupChecklistStepRead(
            id="open-shift",
            title="Open a shift",
            description="Start a register session for accurate cash tracking.",
            done=shifts > 0,
            href="dashboard",
            anchor="pos-open-shift",
        ),
        SetupChecklistStepRead(
            id="payments",
            title="Set up KHQR payments",
            description="Add a payment link to accept QR payments.",
            done=payment_ready,
            href="settings",
            anchor="settings-khqr",
        ),
    ]
    # A restaurant's floor is part of setup, not only the onboarding seed: the
    # journey points at it while the plan actually offers tables.
    if company.vertical == "restaurant":
        entitlement = await load_entitlement(db, company.id)
        if entitlement.plan.capabilities.get("table_management"):
            steps.insert(
                2,
                SetupChecklistStepRead(
                    id="add-tables",
                    title="Set up your tables",
                    description="Name your floor and tables so dine-in orders have a seat.",
                    done=table_count > 0,
                    href="settings",
                    anchor="settings-tables",
                    article_id="restaurant.tables",
                ),
            )
    # Branch on the onboarding answers: only a merchant who told us they run more
    # than one store sees the multi-store step.
    if store_band in _MULTI_STORE_BANDS:
        steps.append(
            SetupChecklistStepRead(
                id="add-store",
                title="Add your second store",
                description="Run another location from the same workspace.",
                done=store_count > 1,
                href="settings",
                anchor="settings-add-store",
            )
        )
    # Solo merchants are never nudged to invite anyone. Workspaces created before
    # the onboarding questions have no profile, so they keep the step as before.
    if not isinstance(profile, dict) or team_band != "1":
        steps.append(
            SetupChecklistStepRead(
                id="team",
                title="Invite a team member",
                description="Give a colleague owner, manager or cashier access.",
                done=members > 1,
                href="team",
                anchor="team-invite",
            )
        )
    return steps


@router.get("/setup/checklist", response_model=SetupChecklistRead, tags=["workspace"])
async def setup_checklist(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SetupChecklistRead:
    """A short, data-driven setup checklist for a new workspace.

    Progress is computed from real rows (products, shifts, paid orders, team,
    payment link) so it never claims a step is done when it is not. The first
    step's wording adapts to the company's business type.
    """
    company = await get_company(db, membership.company_id)
    steps = await _build_setup_steps(db, company, context.store)
    completed = sum(1 for step in steps if step.done)
    next_step_id = next((step.id for step in steps if not step.done), None)
    return SetupChecklistRead(steps=steps, completed=completed, total=len(steps), goal="first_sale", next_step_id=next_step_id)


@router.get("/support/articles", response_model=list[SupportSectionRead], tags=["support"])
async def support_articles(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
    query: str | None = Query(default=None, max_length=120),
    language: Literal["en", "km"] = Query(default="en"),
) -> list[SupportSectionRead]:
    """Help articles for the caller's business type and role, optionally searched.

    The vertical comes from the company row (never the client) so a workspace can
    only ever read guidance meant for its own business type.
    """
    company = await get_company(db, membership.company_id)
    sections = await help_repo.load_sections(db)
    if sections is None:
        # Empty table or migration not yet run: use the static fallback corpus.
        sections = support_content.SUPPORT_SECTIONS
    filtered = support_content.filter_sections(sections, vertical=company.vertical, role=membership.role, query=query, language=language)
    return [SupportSectionRead.model_validate(section) for section in filtered]


@router.get("/support/starter-prompts", response_model=SupportStarterPromptsRead, tags=["support"])
async def support_starter_prompts(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
    language: Literal["en", "km"] = Query(default="en"),
) -> SupportStarterPromptsRead:
    """Suggested questions for the caller's business type and role."""
    company = await get_company(db, membership.company_id)
    prompts = support_content.starter_prompts_for(vertical=company.vertical, role=membership.role, language=language)
    return SupportStarterPromptsRead(prompts=prompts)


@router.post("/support/chat", response_model=SupportChatRead, tags=["support"])
async def support_chat(
    payload: SupportChatRequest,
    membership: Membership = Depends(get_current_membership),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> SupportChatRead:
    """Answer a how-to question, grounded in the caller's help corpus.

    The company vertical and membership role come from the database, never the
    request body, so the assistant can only be grounded in guidance the caller
    is allowed to see.
    """
    company = await get_company(db, membership.company_id)
    if not support_service.check_rate_limit(str(membership.user_id), limit=settings.support_rate_limit_per_hour):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have reached the support chat limit for now. Please try again later.",
        )
    try:
        conversation = await support_service.resolve_conversation(
            db,
            company_id=membership.company_id,
            user_id=membership.user_id,
            conversation_id=payload.conversation_id,
            question=payload.message,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    steps = await _build_setup_steps(db, company, context.store)
    current_step = next((step for step in steps if not step.done), None)
    journey = f"{current_step.title} - {current_step.description}" if current_step is not None else None
    try:
        result = await support_service.answer(
            db,
            question=payload.message,
            history=[turn.model_dump() for turn in payload.history],
            vertical=company.vertical,
            role=membership.role,
            store_id=context.store.id,
            company_id=membership.company_id,
            language=payload.language,
            journey=journey,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ai_service.AINotConfiguredError as exc:
        # A setup problem the platform admin can fix, not an upstream failure.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ai_service.AIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    await support_service.add_message(db, conversation_id=conversation.id, role="user", content=payload.message.strip())
    await support_service.add_message(db, conversation_id=conversation.id, role="assistant", content=result["answer"], guide_ids=result["guide_ids"])
    await db.commit()
    result["conversation_id"] = conversation.id
    return SupportChatRead(**result)


@router.get("/support/conversations", response_model=list[SupportConversationRead], tags=["support"])
async def support_conversations(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[SupportConversationRead]:
    """List the caller's support conversations, most recently active first."""
    rows = await support_service.list_conversations(db, company_id=membership.company_id, user_id=membership.user_id)
    return [SupportConversationRead.model_validate(row) for row in rows]


@router.get("/support/conversations/{conversation_id}", response_model=SupportConversationDetailRead, tags=["support"])
async def support_conversation(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportConversationDetailRead:
    """Return one conversation and its transcript, scoped to the caller."""
    found = await support_service.conversation_with_messages(
        db,
        conversation_id=conversation_id,
        company_id=membership.company_id,
        user_id=membership.user_id,
    )
    if found is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    conversation, messages = found
    return SupportConversationDetailRead(
        id=conversation.id,
        title=conversation.title,
        messages=[SupportMessageRead.model_validate(message) for message in messages],
    )


@router.delete("/support/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["support"])
async def support_conversation_delete(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Delete one of the caller's conversations and its transcript."""
    deleted = await support_service.delete_conversation(
        db,
        conversation_id=conversation_id,
        company_id=membership.company_id,
        user_id=membership.user_id,
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/support/chat/stream", tags=["support"])
async def support_chat_stream(
    payload: SupportChatRequest,
    membership: Membership = Depends(get_current_membership),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream an answer as server-sent events.

    Each event is ``data: {"delta": "..."}``; the stream ends with ``data: [DONE]``.
    Configuration, input and rate-limit checks run before streaming starts, so a
    problem is a normal JSON error rather than a truncated stream.
    """
    company = await get_company(db, membership.company_id)
    if not support_service.check_rate_limit(str(membership.user_id), limit=settings.support_rate_limit_per_hour):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have reached the support chat limit for now. Please try again later.",
        )
    history = [turn.model_dump() for turn in payload.history]
    steps = await _build_setup_steps(db, company, context.store)
    current_step = next((step for step in steps if not step.done), None)
    journey = f"{current_step.title} - {current_step.description}" if current_step is not None else None
    try:
        await ai_service.require_chat_config(db)
        _system, _messages, guides = support_service.build_prompt(question=payload.message, history=history, vertical=company.vertical, role=membership.role, language=payload.language, corpus=await help_repo.load_sections(db), journey=journey)
        conversation = await support_service.resolve_conversation(
            db,
            company_id=membership.company_id,
            user_id=membership.user_id,
            conversation_id=payload.conversation_id,
            question=payload.message,
        )
    except ai_service.AINotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))

    conversation_id = conversation.id
    guide_ids = [guide["id"] for guide in guides]
    # Persist the question before the answer streams, so a dropped stream still
    # leaves the user turn on record.
    await support_service.add_message(db, conversation_id=conversation_id, role="user", content=payload.message.strip())
    await db.commit()

    async def event_stream():
        yield f"data: {json.dumps({'conversation_id': str(conversation_id)})}\n\n"
        # Cite the guides so the client can show sources under the answer.
        yield f"data: {json.dumps({'guides': guides})}\n\n"
        answer = ""
        try:
            async for chunk in support_service.stream_answer(
                db,
                question=payload.message,
                history=history,
                vertical=company.vertical,
                role=membership.role,
                store_id=context.store.id,
                company_id=membership.company_id,
                language=payload.language,
                journey=journey,
            ):
                answer += chunk
                yield f"data: {json.dumps({'delta': chunk})}\n\n"
        except ai_service.AIError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"
        yield "data: [DONE]\n\n"
        if answer:
            # A fresh session: the request's session may already be closing as
            # the streaming response finishes.
            await support_service.add_message_standalone(
                conversation_id=conversation_id,
                role="assistant",
                content=answer,
                guide_ids=guide_ids,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _email_support_inbox(db: AsyncSession, ticket: SupportTicket, merchant: User, body: str) -> None:
    """Best-effort email to the configured support inbox when a merchant replies."""
    try:
        mail_cfg = await mail_service.load_mail_settings(db)
        inbox = (mail_cfg.get("mail_support_inbox") or "").strip()
        if not inbox:
            return
        company = await get_company(db, ticket.company_id)
        facts = [
            ["From", escape(merchant.full_name or merchant.email)],
            ["Company", escape(company.name)],
        ]
        reply_text = escape(html_to_text(body)).replace("\n", "<br />")
        body_html = (
            '<p style="margin:0 0 4px 0;">A merchant replied on a support ticket.</p>'
            + data_table(["", ""], facts, aligns=["left", "right"], show_header=False)
            + '<p style="margin:16px 0 0 0;"><strong>Question</strong></p>'
            + f'<p style="margin:6px 0 0 0;">{escape(ticket.question)}</p>'
            + '<p style="margin:16px 0 0 0;"><strong>Reply</strong></p>'
            + f'<p style="margin:6px 0 0 0;">{reply_text}</p>'
            + '<p style="margin:18px 0 0 0;">Open the admin panel to answer the merchant.</p>'
        )
        html = transactional_email(
            heading=f"Merchant reply on {ticket.reference}",
            preview=f"Reply on support ticket {ticket.reference}.",
            body=body_html,
            badge="Support",
        )
        await send_email(
            inbox,
            f"Merchant reply on support ticket {ticket.reference}",
            html_to_text(html),
            html=html,
            reply_to=merchant.email,
            purpose="ops",
        )
    except Exception:
        pass


@router.post("/support/escalate", response_model=SupportEscalationRead, tags=["support"])
async def support_escalate(
    payload: SupportEscalationRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> SupportEscalationRead:
    """Send a question to the human support team.

    Recorded as a platform activity, which the internal ops group receives, with
    enough context (store, role, transcript, and the guides that were shown) for
    the team to pick it up without asking the merchant to repeat themselves. When
    the workspace's plan includes ``priority_support`` the escalation is flagged.
    """
    company = await get_company(db, membership.company_id)
    entitlement = await load_entitlement(db, membership.company_id)
    priority = bool(entitlement.plan.capabilities.get("priority_support"))
    transcript = "\n".join(
        f"{turn.role}: {turn.content.strip()[:500]}"
        for turn in payload.history[-8:]
        if turn.content.strip()
    )
    reference = f"SUP-{uuid.uuid4().hex[:6].upper()}"
    await activity_service.record_activity(
        db,
        "support.escalated",
        user=user,
        company_id=membership.company_id,
        details={
            "company": company.name,
            "store": context.store.name,
            "role": membership.role,
            "question": payload.message.strip(),
            "topic": payload.topic.strip() if payload.topic else None,
            "priority": "yes" if priority else "no",
            "reference": reference,
            "conversation_id": str(payload.conversation_id) if payload.conversation_id else None,
            "guide_ids": ", ".join(payload.guide_ids) or None,
            "transcript": transcript or None,
        },
    )
    ticket = SupportTicket(
        reference=reference,
        company_id=membership.company_id,
        user_id=user.id,
        store_id=context.store.id,
        question=html_to_text(sanitize_html(payload.message.strip()))[:1000],
        status="open",
    )
    db.add(ticket)
    await db.flush()
    if transcript:
        # Stored as a plain-text system note; strip anything tag-like so it can
        # never be re-interpreted as markup in the ops inbox.
        db.add(SupportTicketMessage(ticket_id=ticket.id, author_type="system", body=html_to_text(sanitize_html(transcript))[:4000]))
    if payload.attachment_ids:
        try:
            await support_tickets_service.bind_attachments(
                db,
                company_id=membership.company_id,
                ticket_id=ticket.id,
                message_id=None,
                attachment_ids=payload.attachment_ids,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    await db.commit()

    # Best-effort confirmation to the merchant: their request must never fail
    # because the email could not be sent.
    try:
        facts = [["Reference", escape(reference)]]
        if payload.topic:
            facts.append(["Topic", escape(payload.topic.strip())])
        message_html = escape(payload.message.strip()).replace("\n", "<br />")
        body_html = (
            '<p style="margin:0 0 4px 0;">Thanks for contacting Chmaba support. '
            "We have your request and our team has been notified.</p>"
            + data_table(["", ""], facts, aligns=["left", "right"], show_header=False)
            + '<p style="margin:16px 0 0 0;"><strong>Your message</strong></p>'
            + f'<p style="margin:6px 0 0 0;">{message_html}</p>'
            + '<p style="margin:18px 0 0 0;">Our team will follow up by email. '
            "You can keep using the in-app help and assistant in the meantime.</p>"
        )
        html = transactional_email(
            heading="We received your support request",
            preview=f"Support request {reference} received.",
            body=body_html,
            badge="Support",
        )
        await send_email(
            payload.contact_email or user.email,
            f"We received your support request ({reference})",
            html_to_text(html),
            html=html,
            purpose="support",
        )
    except Exception:
        pass

    base_detail = (
        "Our priority support team has been notified and will follow up shortly."
        if priority
        else "Our support team has been notified and will follow up by email."
    )
    detail = f"{base_detail} Reference: {reference}."
    return SupportEscalationRead(received=True, priority=priority, detail=detail)


@router.get("/support/tickets", response_model=list[SupportTicketRead], tags=["support"])
async def support_tickets(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[SupportTicketRead]:
    """The caller's workspace support requests and their current status."""
    rows = (
        await db.execute(
            select(SupportTicket)
            .where(SupportTicket.company_id == membership.company_id)
            .order_by(SupportTicket.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return [SupportTicketRead.model_validate(row) for row in rows]


@router.get("/support/tickets/{ticket_id}", response_model=SupportTicketDetailRead, tags=["support"])
async def support_ticket_detail(
    ticket_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketDetailRead:
    """One of the caller's tickets with its thread (system context hidden)."""
    row = (
        await db.execute(
            select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.company_id == membership.company_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found")
    return await support_tickets_service.ticket_detail_read(db, row, include_system=False)


@router.post("/support/tickets/{ticket_id}/reply", response_model=SupportTicketDetailRead, tags=["support"], status_code=status.HTTP_201_CREATED)
async def support_ticket_reply(
    ticket_id: UUID,
    payload: SupportTicketReplyRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketDetailRead:
    """Reply to the caller's ticket; this reopens it and notifies the team."""
    row = (
        await db.execute(
            select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.company_id == membership.company_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found")
    body = sanitize_html(payload.body.strip())
    message = SupportTicketMessage(ticket_id=ticket_id, author_type="merchant", author_user_id=user.id, body=body)
    db.add(message)
    await db.flush()
    if payload.attachment_ids:
        try:
            await support_tickets_service.bind_attachments(
                db,
                company_id=membership.company_id,
                ticket_id=ticket_id,
                message_id=message.id,
                attachment_ids=payload.attachment_ids,
            )
        except ValueError as exc:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    row.status = "open"
    await db.commit()
    await activity_service.record_activity(db, "support.ticket_replied", user=user, company_id=membership.company_id, details={"reference": row.reference, "message": html_to_text(body)[:300]})
    await db.commit()
    await _email_support_inbox(db, row, user, body)
    return await support_tickets_service.ticket_detail_read(db, row, include_system=False)


@router.post("/support/tickets/{ticket_id}/ai-draft", response_model=SupportTicketAiDraftRead, tags=["support"])
async def support_ticket_ai_draft(
    ticket_id: UUID,
    payload: SupportTicketAiDraftRequest,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketAiDraftRead:
    """Let a merchant rewrite their reply draft with AI before sending it."""
    row = (
        await db.execute(
            select(SupportTicket).where(SupportTicket.id == ticket_id, SupportTicket.company_id == membership.company_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found")
    try:
        result = await support_tickets_service.rewrite_reply(
            db, ticket=row, draft=payload.body, instruction=payload.instruction, tone=payload.tone
        )
    except ai_service.AINotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ai_service.AIError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    await db.commit()
    return SupportTicketAiDraftRead(**result)


@router.post("/support/attachments", response_model=SupportTicketAttachmentRead, status_code=status.HTTP_201_CREATED, tags=["support"])
async def upload_support_attachment(
    file: UploadFile = File(...),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportTicketAttachmentRead:
    """Stage a reference image while composing a request or a reply.

    The row starts unowned and is claimed by ``/support/escalate`` or
    ``/support/tickets/{id}/reply``, so abandoning a draft leaves nothing
    visible on the ticket. Images only, 5 MB max, at most 5 per message.
    """
    suffix, content = await read_image_upload(file)
    url = store_image(content, suffix, membership.company_id)
    attachment = SupportTicketAttachment(
        company_id=membership.company_id,
        url=url,
        content_type=file.content_type,
        byte_size=len(content),
        original_filename=file.filename,
        created_by=membership.user_id,
    )
    db.add(attachment)
    await db.commit()
    await db.refresh(attachment)
    return SupportTicketAttachmentRead.model_validate(attachment)


@router.post("/support/feedback", response_model=SupportFeedbackRead, tags=["support"])
async def support_feedback(
    payload: SupportFeedbackRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportFeedbackRead:
    """Record whether an assistant answer was helpful.

    Stored as a platform activity (not forwarded to Telegram) so the team can
    find content gaps: a run of down-votes on the same question is a signal to
    improve the guide that should have answered it.
    """
    await activity_service.record_activity(
        db,
        "support.feedback",
        user=user,
        company_id=membership.company_id,
        notify=False,
        details={
            "rating": payload.rating,
            "question": payload.question.strip(),
            "guide_ids": payload.guide_ids,
        },
    )
    await db.commit()
    return SupportFeedbackRead(received=True)


# --- Live support chat (merchant side) --------------------------------------
#
# The thread is company-scoped: anyone in the workspace can pick it up, because
# support is about the business rather than the individual who opened it. The
# realtime contract matches store chat - REST for history, then an SSE stream
# over ``after_seq`` - so the two inboxes behave the same way.

SUPPORT_CHAT_THREAD_PAGE = 200
SUPPORT_CHAT_STREAM_POLL_SECONDS = 1.5
SUPPORT_CHAT_STREAM_MAX_SECONDS = 900


def _support_chat_attachment_fields(payload) -> dict:
    """Validate a live-chat send and return the attachment columns to store."""
    if payload.kind == "text":
        if not (payload.body or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Write a message first")
        return {}
    if not payload.attachment_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An attachment is required")
    if not payload.attachment_url.startswith(f"{settings.media_url_prefix}/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported attachment")
    return {
        "attachment_url": payload.attachment_url,
        "attachment_name": payload.attachment_name,
        "attachment_content_type": payload.attachment_content_type,
        "attachment_byte_size": payload.attachment_byte_size,
    }


def _support_chat_subject(text: str | None) -> str | None:
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return None
    return cleaned[:120] + ("…" if len(cleaned) > 120 else "")


def _merchant_support_filter(membership: Membership) -> list:
    """Tenancy, plus privacy for non-managers.

    Support is company-wide for owners and managers, because they answer for the
    business. A cashier or custom role sees only threads they opened, so an
    owner's billing conversation is not readable from the till account.
    """
    conditions = [SupportChatConversation.company_id == membership.company_id]
    if membership.role not in {"owner", "manager"}:
        conditions.append(SupportChatConversation.user_id == membership.user_id)
    return conditions


async def _merchant_support_conversation(
    db: AsyncSession,
    membership: Membership,
    conversation_id: UUID,
) -> SupportChatConversation:
    conversation = (
        await db.execute(
            select(SupportChatConversation).where(
                SupportChatConversation.id == conversation_id,
                *_merchant_support_filter(membership),
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


def _ensure_support_chat_open(conversation: SupportChatConversation) -> None:
    """A closed thread is terminal for the merchant; only support can reopen it.

    ``resolved`` stays reopenable because it means "solved, tell us if it comes
    back". ``closed`` means the thread should stop, so the merchant starts a new
    one instead of reviving a spam or abandoned conversation.
    """
    if conversation.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This conversation is closed. Start a new chat if you still need help.",
        )


async def _support_chat_messages(
    db: AsyncSession,
    conversation_id: UUID,
    *,
    limit: int = SUPPORT_CHAT_THREAD_PAGE,
    before_seq: int | None = None,
) -> list[SupportChatMessage]:
    return await support_chat_service.thread_messages(
        db, conversation_id, limit=limit, before_seq=before_seq
    )


async def _support_chat_thread_read(
    db: AsyncSession,
    conversation: SupportChatConversation,
    viewer_side: str,
    *,
    before_seq: int | None = None,
) -> SupportChatThreadRead:
    return await support_chat_service.thread_read(
        db, conversation, viewer_side, before_seq=before_seq
    )


async def _support_chat_stream(
    *,
    after_seq: int,
    conversation_id: UUID,
    viewer_side: str,
):
    """Server-sent events over the support message cursor.

    Each poll opens its own session so a held-open stream does not occupy a
    request-pool connection. ``after_seq=0`` means "from now": the client has
    already loaded history over REST and only wants new turns.
    """
    from app.db import SessionLocal

    cursor = max(after_seq, 0)
    if cursor == 0:
        async with SessionLocal() as db:
            cursor = await db.scalar(
                select(func.max(SupportChatMessage.seq)).where(
                    SupportChatMessage.conversation_id == conversation_id
                )
            ) or 0
    deadline = time.monotonic() + SUPPORT_CHAT_STREAM_MAX_SECONDS
    deletion_cursor = None
    last_receipt = None
    yield ": connected\n\n"
    while True:
        rows: list[SupportChatMessage] = []
        deleted_rows: list[SupportChatMessage] = []
        receipt_event = None
        async with SessionLocal() as db:
            conversation = await db.get(SupportChatConversation, conversation_id)
            if conversation is None:
                return
            delivered_at = (
                conversation.agent_delivered_at.isoformat()
                if conversation.agent_delivered_at is not None
                else None
            )
            read_at = (
                conversation.agent_read_at.isoformat()
                if conversation.agent_read_at is not None
                else None
            )
            receipt = (delivered_at, read_at)
            if receipt != last_receipt:
                last_receipt = receipt
                receipt_event = {
                    "conversation_id": str(conversation_id),
                    "delivered_at": delivered_at,
                    "read_at": read_at,
                }
            rows = list(
                (
                    await db.execute(
                        select(SupportChatMessage)
                        .where(
                            SupportChatMessage.conversation_id == conversation_id,
                            SupportChatMessage.seq > cursor,
                        )
                        .order_by(SupportChatMessage.seq.asc())
                        .limit(50)
                    )
                ).scalars().all()
            )
            if rows:
                cursor = rows[-1].seq
                reads = await support_chat_service.message_reads(db, rows, viewer_side)
                for message, read in zip(rows, reads):
                    payload = {
                        "conversation_id": str(conversation_id),
                        "message": read.model_dump(mode="json"),
                    }
                    yield f"id: {read.seq}\nevent: message\ndata: {json.dumps(payload)}\n\n"
            deletion_query = select(SupportChatMessage).where(
                SupportChatMessage.conversation_id == conversation_id,
                SupportChatMessage.deleted_at.is_not(None),
            )
            if deletion_cursor is not None:
                deletion_query = deletion_query.where(SupportChatMessage.deleted_at > deletion_cursor)
            deleted_rows = list(
                (
                    await db.execute(deletion_query.order_by(SupportChatMessage.deleted_at.asc()).limit(50))
                ).scalars().all()
            )
            if deleted_rows:
                deletion_cursor = deleted_rows[-1].deleted_at
                deleted_reads = await support_chat_service.message_reads(db, deleted_rows, viewer_side)
                for read in deleted_reads:
                    payload = {
                        "conversation_id": str(conversation_id),
                        "message": read.model_dump(mode="json"),
                    }
                    yield f"event: message\ndata: {json.dumps(payload)}\n\n"
        if receipt_event is not None:
            yield f"event: receipt\ndata: {json.dumps(receipt_event)}\n\n"
        if time.monotonic() >= deadline:
            yield "event: reconnect\ndata: {}\n\n"
            return
        if not rows and not deleted_rows and receipt_event is None:
            yield f"event: heartbeat\ndata: {json.dumps({'seq': cursor})}\n\n"
        await asyncio.sleep(SUPPORT_CHAT_STREAM_POLL_SECONDS)


@router.get(
    "/support/chat/conversations",
    response_model=list[SupportChatConversationSummary],
    tags=["support"],
)
async def list_support_chat_conversations(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
    state: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    mine: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[SupportChatConversationSummary]:
    """The workspace's support threads, newest activity first.

    ``mine=1`` narrows to the caller's own threads. The floating assistant uses
    it to resume the same conversation instead of picking up a colleague's
    thread; the Support page still lists the workspace's threads.
    """
    query = select(SupportChatConversation).where(*_merchant_support_filter(membership))
    if mine:
        query = query.where(SupportChatConversation.user_id == membership.user_id)
    if state in {"ai", "waiting", "live", "resolved", "closed"}:
        query = query.where(SupportChatConversation.status == state)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.where(
            or_(
                SupportChatConversation.reference.ilike(needle),
                SupportChatConversation.subject.ilike(needle),
                SupportChatConversation.last_message_preview.ilike(needle),
            )
        )
    rows = (
        await db.execute(
            query.order_by(
                SupportChatConversation.last_message_at.desc().nulls_last(),
                SupportChatConversation.created_at.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return await support_chat_service.conversation_summaries(db, list(rows), "merchant")


@router.post(
    "/support/chat/conversations",
    response_model=SupportChatThreadRead,
    status_code=status.HTTP_201_CREATED,
    tags=["support"],
)
async def start_support_chat_conversation(
    payload: SupportChatStartRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> SupportChatThreadRead:
    """Open a support thread, optionally with a first message.

    The thread starts in ``ai`` so the assistant can answer immediately. Asking
    for a human later moves the very same thread to ``waiting``; nothing is lost
    or copied into a ticket.
    """
    reference = f"SUP-{uuid.uuid4().hex[:6].upper()}"
    conversation = SupportChatConversation(
        reference=reference,
        company_id=membership.company_id,
        store_id=context.store.id,
        user_id=user.id,
        subject=payload.subject or _support_chat_subject(payload.body),
        status="ai",
    )
    db.add(conversation)
    await db.flush()
    if (payload.body or "").strip() or payload.kind != "text":
        attachment = _support_chat_attachment_fields(payload)
        await support_chat_service.append_message(
            db,
            conversation,
            author_type="merchant",
            kind=payload.kind,
            body=payload.body,
            author_user_id=user.id,
            **attachment,
        )
    await db.commit()
    await db.refresh(conversation)
    return await _support_chat_thread_read(db, conversation, "merchant")


@router.get("/support/chat/availability", response_model=SupportChatAvailabilityRead, tags=["support"])
async def support_chat_availability(
    membership: Membership = Depends(get_current_membership),
) -> SupportChatAvailabilityRead:
    """Whether an agent is at the ops inbox right now.

    Presence is a heartbeat from the admin Live chat page, not a promise of
    staffing. It is still the honest answer to "will a person join me now?".
    """
    agents = support_chat_service.online_agent_count()
    return SupportChatAvailabilityRead(online=agents > 0, agents_online=agents)


@router.get("/support/chat/unread-count", response_model=SupportChatUnreadRead, tags=["support"])
async def support_chat_unread_count(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatUnreadRead:
    """Unread human replies for the workspace, for the sidebar badge."""
    total = await db.scalar(
        select(func.coalesce(func.sum(SupportChatConversation.merchant_unread_count), 0)).where(
            *_merchant_support_filter(membership),
            SupportChatConversation.merchant_unread_count > 0,
        )
    )
    return SupportChatUnreadRead(unread=int(total or 0))


@router.get(
    "/support/chat/conversations/{conversation_id}",
    response_model=SupportChatThreadRead,
    tags=["support"],
)
async def support_chat_thread(
    conversation_id: UUID,
    before_seq: int | None = Query(default=None, ge=0),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatThreadRead:
    """Open a thread. Opening the live view clears the merchant's unread badge."""
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    if before_seq is None:
        conversation.merchant_unread_count = 0
        conversation.merchant_read_at = utcnow()
        conversation.merchant_delivered_at = utcnow()
        await support_chat_service.clear_merchant_notifications(db, conversation, membership.user_id)
        await db.commit()
    else:
        conversation.merchant_delivered_at = utcnow()
        await db.commit()
    return await _support_chat_thread_read(db, conversation, "merchant", before_seq=before_seq)


@router.post(
    "/support/chat/conversations/{conversation_id}/messages",
    response_model=SupportChatSendRead,
    status_code=status.HTTP_201_CREATED,
    tags=["support"],
)
async def support_chat_reply(
    conversation_id: UUID,
    payload: SupportChatSendRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatSendRead:
    """Send a message on a thread that is waiting on, or being handled by, a human.

    On an ``ai`` thread the client uses ``/ask`` instead, so the message and the
    assistant's streamed answer stay in order. A message on a resolved thread
    reopens it, which is how a merchant says "it is still happening".
    """
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    _ensure_support_chat_open(conversation)
    attachment = _support_chat_attachment_fields(payload)
    message = await support_chat_service.append_message(
        db,
        conversation,
        author_type="merchant",
        kind=payload.kind,
        body=payload.body,
        author_user_id=user.id,
        **attachment,
    )
    if conversation.status in {"waiting", "live"} and support_chat_service.support_online():
        await support_chat_service.notify_agent_group(db, conversation)
    await db.commit()
    summary = (await support_chat_service.conversation_summaries(db, [conversation], "merchant"))[0]
    reads = await support_chat_service.message_reads(db, [message], "merchant")
    return SupportChatSendRead(conversation=summary, message=reads[0])


@router.delete(
    "/support/chat/conversations/{conversation_id}/messages/{message_id}",
    response_model=SupportChatSendRead,
    tags=["support"],
)
async def support_chat_delete_message(
    conversation_id: UUID,
    message_id: UUID,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatSendRead:
    """Delete one of the merchant's own messages, leaving a tombstone.

    Support replies and assistant turns stay intact; only the author can remove
    their own merchant message, and the content is cleared from the row.
    """
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    message = await db.get(SupportChatMessage, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    if message.author_type != "merchant" or message.author_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own messages",
        )
    await support_chat_service.delete_message(db, conversation, message, deleted_by=user.id)
    await db.commit()
    summary = (await support_chat_service.conversation_summaries(db, [conversation], "merchant"))[0]
    reads = await support_chat_service.message_reads(db, [message], "merchant")
    return SupportChatSendRead(conversation=summary, message=reads[0])


@router.post("/support/chat/conversations/{conversation_id}/ask", tags=["support"])
async def support_chat_ask(
    conversation_id: UUID,
    payload: SupportChatAskRequest,
    user: User = Depends(get_current_user),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Ask the assistant inside a support thread and stream the answer.

    The merchant's turn is persisted before the first byte, so a dropped stream
    still leaves an accurate transcript. The assistant's answer is appended when
    the stream completes. Once a human is involved the endpoint refuses, because
    two voices answering the same message is worse than waiting for the agent.
    """
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    _ensure_support_chat_open(conversation)
    if conversation.status != "ai":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A support agent has joined this conversation. Send a normal message instead.",
        )
    if not support_service.check_rate_limit(str(membership.user_id), limit=settings.support_rate_limit_per_hour):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You have reached the support chat limit for now. Please try again later.",
        )
    company = await get_company(db, membership.company_id)
    # Prefer the thread's own turns: the client cannot accidentally send a
    # different history than what the other side sees.
    previous = await _support_chat_messages(db, conversation.id, limit=12)
    history = [
        {"role": "assistant" if item.author_type in {"assistant", "agent"} else "user", "content": item.body}
        for item in previous
        if item.body and item.author_type in {"merchant", "assistant", "agent"}
    ]
    if not history:
        history = [turn.model_dump() for turn in payload.history]
    try:
        await ai_service.require_chat_config(db)
        _system, _messages, guides = support_service.build_prompt(
            question=payload.message,
            history=history,
            vertical=company.vertical,
            role=membership.role,
            language=payload.language,
            corpus=await help_repo.load_sections(db),
        )
    except ai_service.AINotConfiguredError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if conversation.subject is None:
        conversation.subject = _support_chat_subject(payload.message)
    await support_chat_service.append_message(
        db,
        conversation,
        author_type="merchant",
        body=payload.message,
        author_user_id=user.id,
    )
    await db.commit()
    guide_ids = [guide["id"] for guide in guides]

    async def event_stream():
        yield f"data: {json.dumps({'conversation_id': str(conversation_id)})}\n\n"
        yield f"data: {json.dumps({'guides': guides})}\n\n"
        answer = ""
        try:
            async for chunk in support_service.stream_answer(
                db,
                question=payload.message,
                history=history,
                vertical=company.vertical,
                role=membership.role,
                store_id=conversation.store_id,
                company_id=membership.company_id,
                language=payload.language,
            ):
                answer += chunk
                yield f"data: {json.dumps({'delta': chunk})}\n\n"
        except ai_service.AIError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"
        yield "data: [DONE]\n\n"
        if answer:
            await support_chat_service.append_message_standalone(
                conversation_id,
                author_type="assistant",
                body=answer,
                guide_ids=guide_ids,
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/support/chat/conversations/{conversation_id}/handoff",
    response_model=SupportChatHandoffRead,
    tags=["support"],
)
async def support_chat_handoff(
    conversation_id: UUID,
    payload: SupportChatHandoffRequest,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatHandoffRead:
    """Ask a human to join the thread, and alert the ops group when one is online.

    The thread is not copied or closed; it stops taking automatic answers and
    appears in the live inbox either way. If an agent is present, Telegram gets
    the reference, workspace, store, topic and recent message, with a deep link
    when the admin host is set. If nobody is present the request is queued and
    the merchant is told plainly that the team is offline, rather than being
    left to believe someone is about to join.
    """
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    _ensure_support_chat_open(conversation)
    if conversation.status == "resolved":
        conversation.resolved_at = None
    if conversation.status != "waiting":
        conversation.agent_unread_count = (conversation.agent_unread_count or 0) + 1
    conversation.status = "waiting"
    conversation.handoff_requested_at = utcnow()
    if payload.topic and not conversation.subject:
        conversation.subject = payload.topic.strip()[:200]
    online = support_chat_service.support_online()
    if online:
        await support_chat_service.notify_agent_group(db, conversation, handoff=True, note=payload.note)
    else:
        # Do not page off-duty phones. The thread is still visible in the ops
        # inbox as an offline request when the team returns. Clearing the stamp
        # also keeps the marker accurate if this thread was handled before.
        conversation.agent_alert_pending = False
        conversation.agent_notified_at = None
    await db.commit()
    await db.refresh(conversation)
    summary = (await support_chat_service.conversation_summaries(db, [conversation], "merchant"))[0]
    detail = (
        "A support teammate is online and has been notified. You're in the queue."
        if online
        else "Our support team is offline right now. We have your message and will reply here as soon as we're back."
    )
    return SupportChatHandoffRead(conversation=summary, online=online, detail=detail)


@router.post(
    "/support/chat/conversations/{conversation_id}/close",
    response_model=SupportChatConversationSummary,
    tags=["support"],
)
async def support_chat_close(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatConversationSummary:
    """Close a thread the merchant no longer needs. A closed thread is read-only;
    the merchant starts a new conversation if the issue returns."""
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    conversation.status = "closed"
    conversation.resolved_at = utcnow()
    conversation.merchant_unread_count = 0
    await db.commit()
    await db.refresh(conversation)
    summary = (await support_chat_service.conversation_summaries(db, [conversation], "merchant"))[0]
    return summary


@router.post(
    "/support/chat/conversations/{conversation_id}/read",
    response_model=SupportChatUnreadRead,
    tags=["support"],
)
async def support_chat_mark_read(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatUnreadRead:
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    conversation.merchant_unread_count = 0
    conversation.merchant_read_at = utcnow()
    conversation.merchant_delivered_at = utcnow()
    await support_chat_service.clear_merchant_notifications(db, conversation, membership.user_id)
    await db.commit()
    return SupportChatUnreadRead(unread=0)


@router.post(
    "/support/chat/conversations/{conversation_id}/delivered",
    response_model=SupportChatUnreadRead,
    tags=["support"],
)
async def support_chat_delivered(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatUnreadRead:
    """Record that the merchant's client received the thread without opening it.

    A hidden tab still receives the SSE stream, so it can honestly report
    "delivered" without claiming the merchant read the message. Opening the tab
    or the thread then stamps ``merchant_read_at``.
    """
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    conversation.merchant_delivered_at = utcnow()
    await db.commit()
    return SupportChatUnreadRead(unread=int(conversation.merchant_unread_count or 0))


@router.post(
    "/support/chat/conversations/{conversation_id}/typing",
    response_model=SupportChatTypingRead,
    tags=["support"],
)
async def support_chat_typing(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatTypingRead:
    """Record that the merchant is typing, and report whether an agent is."""
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    support_chat_service.mark_typing(conversation.id, "merchant")
    return SupportChatTypingRead(typing=support_chat_service.is_typing(conversation.id, "admin"))


@router.get(
    "/support/chat/conversations/{conversation_id}/typing",
    response_model=SupportChatTypingRead,
    tags=["support"],
)
async def support_chat_typing_state(
    conversation_id: UUID,
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> SupportChatTypingRead:
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    return SupportChatTypingRead(typing=support_chat_service.is_typing(conversation.id, "admin"))


@router.get("/support/chat/conversations/{conversation_id}/stream", tags=["support"])
async def support_chat_stream(
    conversation_id: UUID,
    after_seq: int = Query(default=0, ge=0),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Server-sent events for one merchant support thread."""
    conversation = await _merchant_support_conversation(db, membership, conversation_id)
    conversation.merchant_delivered_at = utcnow()
    await db.commit()
    return StreamingResponse(
        _support_chat_stream(
            after_seq=after_seq,
            conversation_id=conversation.id,
            viewer_side="merchant",
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@router.post(
    "/support/chat/upload",
    response_model=SupportChatUploadRead,
    status_code=status.HTTP_201_CREATED,
    tags=["support"],
)
async def support_chat_upload(
    file: UploadFile = File(...),
    membership: Membership = Depends(get_current_membership),
) -> SupportChatUploadRead:
    """Store a photo or document and return its URL for a support message."""
    suffix, content, kind = await read_chat_upload(file)
    url = store_image(content, suffix, membership.company_id)
    return SupportChatUploadRead(
        url=url,
        kind=kind,
        content_type=file.content_type,
        byte_size=len(content),
        original_filename=file.filename,
    )


async def approval_availability(db: AsyncSession, company_id: UUID) -> tuple[bool, int, bool, bool, bool]:
    roles = (await db.execute(select(Membership.role).where(Membership.company_id == company_id, Membership.status == "active"))).scalars().all()
    team_size = len(roles)
    has_manager = any(role in ("manager", "inventory_manager") for role in roles)
    has_inventory_manager = any(role == "inventory_manager" for role in roles)
    has_cashier = any(role == "cashier" for role in roles)
    # The matrix is only useful once there is someone besides the owner to watch.
    available = team_size >= 2 and any(role != "owner" for role in roles)
    return available, team_size, has_manager, has_inventory_manager, has_cashier


@router.get("/approval-policy", response_model=ApprovalPolicyRead, tags=["workspace"])
async def get_approval_policy(membership: Membership = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "approvals.decide")), db: AsyncSession = Depends(get_db)) -> ApprovalPolicyRead:
    company = await get_company(db, membership.company_id)
    stored = (company.settings or {}).get("approval_policy") or default_approval_policy()
    available, team_size, has_manager, has_inventory_manager, has_cashier = await approval_availability(db, company.id)
    return ApprovalPolicyRead(policy=ApprovalPolicy.model_validate(stored), available=available, team_size=team_size, has_manager=has_manager, has_inventory_manager=has_inventory_manager, has_cashier=has_cashier)


@router.put("/approval-policy", response_model=ApprovalPolicyRead, tags=["workspace"])
async def update_approval_policy(payload: ApprovalPolicy, membership: Membership = approval_policy_roles, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> ApprovalPolicyRead:
    unknown = sorted(set(payload.rules) - set(APPROVAL_ACTIONS))
    if unknown:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown approval actions: {', '.join(unknown)}")
    for action, rule in payload.rules.items():
        if rule.mode != "off" and not rule.approvers:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Choose at least one approver for {action}")
    company = await get_company(db, membership.company_id)
    settings = dict(company.settings or {})
    settings["approval_policy"] = payload.model_dump(mode="json")
    company.settings = settings
    await log_audit(db, membership, None, "approval_policy_updated", "settings", entity_id=company.id, details={"enabled": payload.enabled, "rules": {action: rule.mode for action, rule in payload.rules.items()}}, user=user)
    await db.commit()
    available, team_size, has_manager, has_inventory_manager, has_cashier = await approval_availability(db, company.id)
    return ApprovalPolicyRead(policy=payload, available=available, team_size=team_size, has_manager=has_manager, has_inventory_manager=has_inventory_manager, has_cashier=has_cashier)


@router.get("/stores", response_model=list[StoreRead], tags=["workspace"])
async def list_stores(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), include_inactive: bool = False) -> list[StoreRead]:
    if include_inactive and membership.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the workspace owner can view deactivated stores")
    query = select(Store).where(Store.company_id == membership.company_id)
    if not include_inactive:
        query = query.where(Store.is_active.is_(True))
    if membership.role != "owner":
        query = query.join(MembershipStore, MembershipStore.store_id == Store.id).where(MembershipStore.membership_id == membership.id)
    query = query.order_by(Store.created_at)
    result = await db.execute(query)
    return [StoreRead.model_validate(store) for store in result.scalars().unique().all()]


@router.post("/stores", response_model=StoreRead, status_code=status.HTTP_201_CREATED, tags=["workspace"])
async def create_store(payload: StoreCreateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> StoreRead:
    company = await get_company(db, membership.company_id)
    block_detail = await store_limit_block_detail(db, company.id)
    if block_detail:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=block_detail)
    currency_result = await db.execute(select(Currency).where(Currency.code == payload.currency_code, Currency.is_active.is_(True)))
    if not currency_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Currency is not supported")
    store = Store(
        company_id=company.id,
        name=payload.name.strip(),
        address=payload.address,
        phone=payload.phone,
        email=payload.email,
        timezone=payload.timezone,
        currency_code=payload.currency_code,
        slug=await _resolve_store_slug(db, company.id, payload.slug, payload.name),
        listed_in_directory=bool(payload.listed_in_directory),
    )
    db.add(store)
    await db.flush()
    db.add(MembershipStore(membership_id=membership.id, store_id=store.id))
    await db.commit()
    await db.refresh(store)
    return StoreRead.model_validate(store)


@router.patch("/stores/{store_id}", response_model=StoreRead, tags=["workspace"])
async def update_store(store_id: UUID, payload: StoreUpdateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> StoreRead:
    result = await db.execute(select(Store).where(Store.id == store_id, Store.company_id == membership.company_id))
    store = result.scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    if payload.is_active is False and store.is_active:
        active_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == membership.company_id, Store.is_active.is_(True)))
        if active_count <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot deactivate your last active store")
        open_shifts = await db.scalar(select(func.count(Shift.id)).where(Shift.store_id == store.id, Shift.status == "open"))
        if open_shifts:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Close open shifts for this store before deactivating it")
    if payload.is_active is True and not store.is_active:
        ent = await load_entitlement(db, membership.company_id)
        active_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == membership.company_id, Store.is_active.is_(True)))
        if ent.plan and active_count >= ent.plan.max_stores:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{ent.plan.name} plan allows {ent.plan.max_stores} active store(s). Upgrade your plan to run more.")
    if payload.currency_code:
        await require_enabled_currency(db, membership.company_id, payload.currency_code)
    for field in ("name", "address", "phone", "email", "timezone", "currency_code", "service_tax_rate"):
        value = getattr(payload, field)
        if value is not None:
            setattr(store, field, value.strip() if isinstance(value, str) and field == "name" else value)
    if payload.is_active is not None:
        store.is_active = payload.is_active
    if payload.preferences is not None:
        current_prefs = dict(store.preferences or {})
        current_prefs.update(payload.preferences)
        store.preferences = current_prefs
    if payload.storefront is not None:
        # Stored whole: branding and policy are one document the editor reads and
        # writes in a single pass, and a partial merge would leave stale halves.
        store.storefront = payload.storefront.model_dump(exclude_none=True)
    if payload.listed_in_directory is not None:
        store.listed_in_directory = payload.listed_in_directory
    if "aba_payway_links" in payload.model_fields_set and payload.aba_payway_links is not None:
        for currency, link in payload.aba_payway_links.items():
            await sync_aba_payway_link(db, store, link, external_id=f"store:{store.id}", merchant_name=store.name, currency=currency)
    elif "aba_payway_link" in payload.model_fields_set:
        await sync_aba_payway_link(db, store, payload.aba_payway_link, external_id=f"store:{store.id}", merchant_name=store.name)
    if payload.slug is not None and "slug" in payload.model_fields_set:
        # A rename keeps the old slug in history, so a printed or shared link
        # keeps resolving via the storefront redirect.
        new_slug = _validated_slug(payload.slug, RESERVED_STORE_SLUGS)
        if new_slug != store.slug:
            # A live sibling or a retired address of this company both block the
            # name, so a printed link keeps pointing at the store it named.
            clash = await db.scalar(
                select(Store.id).where(
                    Store.company_id == store.company_id,
                    Store.id != store.id,
                    or_(Store.slug == new_slug, _retired_slug(Store.previous_slugs, new_slug)),
                )
            )
            if clash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That web address is already used by another store",
                )
            # Reclaiming one of this store's own old addresses removes it from
            # history rather than leaving the same value as both current and old.
            history = [old for old in (store.previous_slugs or []) if old != new_slug]
            if store.slug and store.slug != new_slug and store.slug not in history:
                history.append(store.slug)
            store.previous_slugs = history or None
            store.slug = new_slug
    await db.commit()
    await db.refresh(store)
    return StoreRead.model_validate(store)


@router.get("/storefront/accents", response_model=list[StorefrontAccentRead], tags=["workspace"])
async def list_storefront_accents(membership: Membership = Depends(get_current_membership)) -> list[StorefrontAccentRead]:
    """The accent presets a merchant may choose for their store page.

    Served rather than hard-coded in the editor so the UI cannot offer a preset
    the API would reject, and so adding one later needs no front-end change.
    """
    return [StorefrontAccentRead(**choice) for choice in accent_choices()]


@router.post("/company/payment-link/verify", response_model=PaymentLinkVerificationRead, tags=["workspace"])
async def verify_company_payment_link(membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkVerificationRead:
    company = await get_company(db, membership.company_id)
    target = _link_to_exercise(company)
    if target is None:
        ok, message = aba_payway_status_message("none")
        return PaymentLinkVerificationRead(scope="company", id=company.id, aba_payway_link=company.aba_payway_link, aba_payway_status="none", ok=ok, message=message)
    link, currency = target
    status = await sync_aba_payway_link(db, company, link, external_id=f"company:{company.id}", merchant_name=company.name, currency=currency, force=True)
    await db.commit()
    await db.refresh(company)
    ok, message = aba_payway_status_message(status)
    return PaymentLinkVerificationRead(scope="company", id=company.id, aba_payway_link=link, aba_payway_status=status, ok=ok, message=message)


@router.post("/stores/{store_id}/payment-link/verify", response_model=PaymentLinkVerificationRead, tags=["workspace"])
async def verify_store_payment_link(store_id: UUID, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkVerificationRead:
    result = await db.execute(select(Store).where(Store.id == store_id, Store.company_id == membership.company_id))
    store = result.scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    target = _link_to_exercise(store, preferred_currency=store.currency_code)
    if target is None:
        ok, message = aba_payway_status_message("none")
        return PaymentLinkVerificationRead(scope="store", id=store.id, aba_payway_link=store.aba_payway_link, aba_payway_status="none", ok=ok, message=message)
    link, currency = target
    status = await sync_aba_payway_link(db, store, link, external_id=f"store:{store.id}", merchant_name=store.name, currency=currency, force=True)
    await db.commit()
    await db.refresh(store)
    ok, message = aba_payway_status_message(status)
    return PaymentLinkVerificationRead(scope="store", id=store.id, aba_payway_link=link, aba_payway_status=status, ok=ok, message=message)


# A $0.10 dollar scan says nothing about a riel link: riel has no subunit, so
# the amount is a whole number of riel and must clear the provider's minimum.
TEST_SCAN_AMOUNTS: dict[str, Decimal] = {"USD": Decimal("0.10"), "KHR": Decimal("1000")}
TEST_SCAN_REFERENCE_PREFIX = "test-scan:"


def _test_scan_reference(scope: str, entity_id: UUID) -> str:
    """Reference id that lets the async webhook find the link's owner.

    ChmabaPay echoes ``reference_id`` back on its events but not the payment
    metadata, so the scope and entity id travel inside the reference itself.
    """
    return f"{TEST_SCAN_REFERENCE_PREFIX}{scope}:{entity_id}:{uuid.uuid4().hex}"


def _parse_test_scan_reference(reference_id: str) -> tuple[str, UUID] | None:
    parts = reference_id.split(":")
    if len(parts) != 4 or parts[0] != "test-scan" or parts[1] not in {"company", "store"}:
        return None
    try:
        return parts[1], UUID(parts[2])
    except ValueError:
        return None


async def _generate_test_scan(db: AsyncSession, obj: Company | Store, link: str, scope: str, *, external_id: str, merchant_name: str | None, currency: str = "USD") -> PaymentLinkTestScanRead:
    currency = (currency or "USD").upper()
    await sync_aba_payway_link(db, obj, link, external_id=external_id, merchant_name=merchant_name, currency=currency, force=True)
    await db.commit()
    await db.refresh(obj)
    store_ref = getattr(obj, "chamabapay_store_id", None)
    if not store_ref:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Your ABA PayWay link is not active yet — verify it first")
    provider = await active_payment_provider(db)
    reference_id = _test_scan_reference(scope, obj.id)
    try:
        payment = await create_khqr_payment(
            provider,
            TEST_SCAN_AMOUNTS.get(currency, TEST_SCAN_AMOUNTS["USD"]),
            reference_id,
            idempotency_key=reference_id,
            store_ref=store_ref,
            currency=currency,
            metadata={"type": "test_scan", "scope": scope},
        )
    except PaymentProviderError as exc:
        # Log it: the response body reaches the merchant's toast, but ops reading
        # the container logs need the provider's own reason too.
        logger.warning("ChmabaPay test scan failed for %s %s (%s): %s", scope, obj.id, currency, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    return PaymentLinkTestScanRead(
        scope=scope,
        qr_string=payment.qr_string or payment.checkout_url or "",
        checkout_url=payment.checkout_url,
        payment_public_id=payment.id,
        amount=str(payment.amount),
        currency=payment.currency,
        expires_at=payment.expires_at,
    )


async def _test_scan_status(
    db: AsyncSession,
    scope: str,
    payload: PaymentLinkTestScanStatusRequest,
    *,
    obj: Company | Store | None = None,
    membership: Membership | None = None,
) -> PaymentLinkTestScanStatusRead:
    provider = await active_payment_provider(db)
    try:
        data = await provider.reconcile(payload.payment_public_id)
    except PaymentProviderError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    status = str(data.get("status") or "UNKNOWN").upper()
    paid = status == "PAID"
    if paid and await _activate_link_from_test_scan(db, scope, obj, membership, payload.payment_public_id):
        await db.commit()
    return PaymentLinkTestScanStatusRead(scope=scope, status=status, paid=paid, aba_payway_status=getattr(obj, "aba_payway_status", None))


async def _activate_link_from_test_scan(
    db: AsyncSession,
    scope: str,
    obj: Company | Store | None,
    membership: Membership | None,
    payment_public_id: str,
) -> bool:
    """Activate a link from the synchronous poll while the merchant watches."""
    actor = await db.get(User, membership.user_id) if membership is not None else None
    return await _activate_pending_link(db, scope, obj, membership=membership, actor=actor, via="test_scan", payment_public_id=payment_public_id)


async def _activate_link_from_test_scan_reference(db: AsyncSession, reference_id: str, payment_public_id: str) -> bool:
    """Activate a link from a settled test-scan webhook (the merchant may be gone).

    Runs for events whose ``reference_id`` carries a test-scan scope and entity
    (see ``_test_scan_reference``). Attribution falls back to the workspace owner
    because a webhook has no acting user.
    """
    parsed = _parse_test_scan_reference(reference_id)
    if parsed is None:
        return False
    scope, entity_id = parsed
    obj: Company | Store | None = await db.get(Company, entity_id) if scope == "company" else await db.get(Store, entity_id)
    if obj is None:
        return False
    company_id = obj.id if scope == "company" else obj.company_id
    membership, actor = await _owner_actor(db, company_id)
    return await _activate_pending_link(db, scope, obj, membership=membership, actor=actor, via="test_scan_webhook", payment_public_id=payment_public_id)


async def _owner_actor(db: AsyncSession, company_id: UUID) -> tuple[Membership | None, User | None]:
    """The acting owner for an automatic (no-user) activation, if one exists."""
    result = await db.execute(select(Membership).where(Membership.company_id == company_id, Membership.role == "owner", Membership.status == "active").order_by(Membership.created_at))
    membership = result.scalars().first()
    if membership is None:
        membership = (await db.execute(select(Membership).where(Membership.company_id == company_id).order_by(Membership.created_at))).scalars().first()
    if membership is None:
        return None, None
    return membership, await db.get(User, membership.user_id)


async def _activate_pending_link(
    db: AsyncSession,
    scope: str,
    obj: Company | Store | None,
    *,
    membership: Membership | None,
    actor: User | None,
    via: str,
    payment_public_id: str | None,
) -> bool:
    """Promote a merchant link to ``active`` once a $0.10 test payment settles.

    A settled test scan proves the ABA PayWay link works end to end, so it no
    longer needs platform review: the link becomes ``active`` and the POS can
    start generating KHQR payments for it. Idempotent — an already-active link,
    or one with no saved ABA URL, is left untouched. Returns whether a change
    was staged for commit.
    """
    if obj is None or not getattr(obj, "aba_payway_link", None) or getattr(obj, "aba_payway_status", None) == "active":
        return False
    obj.aba_payway_status = "active"
    if membership is not None and actor is not None:
        await log_audit(
            db,
            membership,
            obj.id if scope == "store" else None,
            "payment_link_activated",
            scope,
            obj.id,
            {"via": via, "payment_public_id": payment_public_id},
            actor,
        )
    return True


@router.post("/company/payment-link/test-scan", response_model=PaymentLinkTestScanRead, tags=["workspace"])
async def test_scan_company_payment_link(membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkTestScanRead:
    company = await get_company(db, membership.company_id)
    target = _link_to_exercise(company)
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Save a company ABA PayWay link before running a test payment")
    link, currency = target
    return await _generate_test_scan(db, company, link, "company", external_id=f"company:{company.id}", merchant_name=company.name, currency=currency)


@router.post("/company/payment-link/test-scan/status", response_model=PaymentLinkTestScanStatusRead, tags=["workspace"])
async def test_scan_company_payment_link_status(payload: PaymentLinkTestScanStatusRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkTestScanStatusRead:
    company = await get_company(db, membership.company_id)
    return await _test_scan_status(db, "company", payload, obj=company, membership=membership)


@router.post("/stores/{store_id}/payment-link/test-scan", response_model=PaymentLinkTestScanRead, tags=["workspace"])
async def test_scan_store_payment_link(store_id: UUID, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkTestScanRead:
    result = await db.execute(select(Store).where(Store.id == store_id, Store.company_id == membership.company_id))
    store = result.scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    target = _link_to_exercise(store, preferred_currency=store.currency_code)
    if target is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Save a store ABA PayWay link before running a test payment")
    link, currency = target
    return await _generate_test_scan(db, store, link, "store", external_id=f"store:{store.id}", merchant_name=store.name, currency=currency)


@router.post("/stores/{store_id}/payment-link/test-scan/status", response_model=PaymentLinkTestScanStatusRead, tags=["workspace"])
async def test_scan_store_payment_link_status(store_id: UUID, payload: PaymentLinkTestScanStatusRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> PaymentLinkTestScanStatusRead:
    result = await db.execute(select(Store).where(Store.id == store_id, Store.company_id == membership.company_id))
    store = result.scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    return await _test_scan_status(db, "store", payload, obj=store, membership=membership)


@router.get("/plans/features", response_model=list[PlanFeatureRead], tags=["billing"])
async def list_plan_features() -> list[PlanFeatureRead]:
    """The canonical paid-capability catalog.

    Public and platform-wide so the admin plan editor (and any other client)
    renders exactly the keys the API gates on, instead of a hardcoded copy that
    drifts the moment a capability is added.
    """
    return [PlanFeatureRead(key=key, label=label) for key, label in FEATURE_CATALOG.items()]


@router.get("/plans", response_model=list[PlanRead], tags=["billing"])
async def list_plans(db: AsyncSession = Depends(get_db)) -> list[PlanRead]:
    result = await db.execute(select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.monthly_price))
    return [PlanRead.model_validate(plan) for plan in result.scalars().all()]


@router.get("/plans/recommended", response_model=PlanRead, tags=["billing"])
async def recommended_plan(
    stores: str = Query(default="1"),
    team: str = Query(default="1"),
    db: AsyncSession = Depends(get_db),
) -> PlanRead:
    """The cheapest active plan whose limits cover the onboarding answers.

    ``stores`` and ``team`` are band keys (``1``, ``2-5``, ``6-50``, ``50+`` and
    ``1``, ``2-10``, ``11-99``, ``100+``); unknown values fall back to ``1``.
    Public, so the signup plan picker can call it before an account exists.
    """
    result = await db.execute(select(Plan).where(Plan.is_active.is_(True)))
    chosen = recommend_plan(list(result.scalars().all()), stores, team)
    if chosen is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No plans are available")
    return PlanRead.model_validate(chosen)


@router.get("/public/stats", response_model=PublicStatsRead, tags=["public"])
async def public_stats(response: Response, db: AsyncSession = Depends(get_db)) -> PublicStatsRead:
    """Unauthenticated aggregate figures for the marketing homepage.

    Served without caching so the numbers are always current; the frontend
    reads it once per visit. ``value_processed`` is net of refunds and reported
    for the single busiest currency so amounts in different currencies are never
    added together.
    """
    active_stores = await db.scalar(select(func.count(Store.id)).where(Store.is_active.is_(True))) or 0
    active_products = await db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True), Product.is_sample.is_(False))) or 0
    completed_sales = await db.scalar(select(func.count(Order.id)).where(Order.status == "paid")) or 0

    gross_rows = (await db.execute(select(Order.currency_code, func.coalesce(func.sum(Order.total), 0)).where(Order.status == "paid").group_by(Order.currency_code))).all()
    currency_code = "USD"
    gross = Decimal("0")
    for code, amount in gross_rows:
        amount = Decimal(amount or 0)
        if amount > gross:
            gross = amount
            currency_code = code
    refunds = await db.scalar(select(func.coalesce(func.sum(Refund.total), 0)).where(Refund.currency_code == currency_code)) or Decimal("0")
    value_processed = (gross - Decimal(refunds)).quantize(Decimal("0.01"))

    response.headers["Cache-Control"] = "no-store"
    return PublicStatsRead(
        active_stores=int(active_stores),
        completed_sales=int(completed_sales),
        value_processed=value_processed,
        currency_code=currency_code,
        active_products=int(active_products),
    )


@router.get("/public/guides", response_model=GuideIndexRead, tags=["public"])
async def public_guides(response: Response, db: AsyncSession = Depends(get_db)) -> GuideIndexRead:
    """The public User Guides library: categories, published guides and picks.

    Unauthenticated on purpose: this is the marketing site's setup library, read
    before a merchant has an account. Drafts and archived guides never appear
    here, and an inactive category hides all of its guides.
    """
    response.headers["Cache-Control"] = "public, max-age=60"
    return GuideIndexRead.model_validate(await guides_service.load_public_index(db))


@router.get("/public/guides/{category_slug}", response_model=GuideCategoryPageRead, tags=["public"])
async def public_guide_category(
    category_slug: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> GuideCategoryPageRead:
    """Published guides in one category, grouped in their reading order."""
    payload = await guides_service.load_public_category(db, category_slug)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guide category not found")
    response.headers["Cache-Control"] = "public, max-age=60"
    return GuideCategoryPageRead.model_validate(payload)


@router.get("/public/guides/{category_slug}/{guide_slug}", response_model=GuideDetailRead, tags=["public"])
async def public_guide_detail(
    category_slug: str,
    guide_slug: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> GuideDetailRead:
    """One published guide, with its previous and next guide for reading flow."""
    payload = await guides_service.load_public_guide(db, category_slug, guide_slug)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guide not found")
    response.headers["Cache-Control"] = "public, max-age=60"
    return GuideDetailRead.model_validate(payload)


@router.get("/currencies", response_model=list[CurrencyRead], tags=["settings"])
async def list_currencies(db: AsyncSession = Depends(get_db)) -> list[CurrencyRead]:
    result = await db.execute(select(Currency).where(Currency.is_active.is_(True)).order_by(Currency.code))
    return [CurrencyRead.model_validate(currency) for currency in result.scalars().all()]


@router.get("/settings/currencies", response_model=list[CompanyCurrencyRead], tags=["settings"])
async def company_currencies(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> list[CompanyCurrencyRead]:
    result = await db.execute(select(CompanyCurrency, Currency).join(Currency, Currency.code == CompanyCurrency.currency_code).where(CompanyCurrency.company_id == membership.company_id).order_by(CompanyCurrency.is_primary.desc(), Currency.code))
    return [CompanyCurrencyRead(currency=CurrencyRead.model_validate(currency), is_enabled=link.is_enabled, is_primary=link.is_primary) for link, currency in result.all()]


@router.put("/settings/currencies", response_model=list[CompanyCurrencyRead], tags=["settings"])
async def update_company_currencies(payload: CurrencySettingsRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> list[CompanyCurrencyRead]:
    if payload.primary_code not in payload.enabled_codes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Primary currency must be enabled")
    if len(payload.enabled_codes) > 1:
        await require_plan_feature(db, membership.company_id, "multi_currency")
    result = await db.execute(select(Currency).where(Currency.code.in_(payload.enabled_codes), Currency.is_active.is_(True)))
    currencies = result.scalars().all()
    if len(currencies) != len(payload.enabled_codes):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more currencies are not supported")
    links_result = await db.execute(select(CompanyCurrency).where(CompanyCurrency.company_id == membership.company_id))
    links = {link.currency_code: link for link in links_result.scalars().all()}
    for code in payload.enabled_codes:
        link = links.get(code)
        if not link:
            link = CompanyCurrency(company_id=membership.company_id, currency_code=code)
            db.add(link)
        link.is_enabled = True
        link.is_primary = code == payload.primary_code
    for code, link in links.items():
        if code not in payload.enabled_codes:
            link.is_enabled = False
            link.is_primary = False
    company = await get_company(db, membership.company_id)
    company.default_currency_code = payload.primary_code
    await db.commit()
    return await company_currencies(membership, db)


def _company_session_override(company: Company, max_ttl_minutes: int) -> int | None:
    """The company's configured session length, clamped to the platform max."""
    raw = dict(company.settings or {}).get("session_ttl_minutes")
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return min(value, max_ttl_minutes)


@router.get("/settings/session", response_model=SessionPolicyRead, tags=["settings"])
async def get_session_policy(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> SessionPolicyRead:
    """The company's sign-in session length plus the platform default and cap."""
    default_ttl, max_ttl = await load_platform_session_policy(db)
    company = await get_company(db, membership.company_id)
    return SessionPolicyRead(
        company_ttl_minutes=_company_session_override(company, max_ttl),
        default_ttl_minutes=default_ttl,
        max_ttl_minutes=max_ttl,
    )


@router.put("/settings/session", response_model=SessionPolicyRead, tags=["settings"])
async def update_session_policy(payload: SessionPolicyUpdateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> SessionPolicyRead:
    """Set (or clear) how long a normal sign-in lasts for this company's team.

    The value lives in ``Company.settings`` and is bounded by the platform
    maximum; clearing it falls back to the platform default.
    """
    default_ttl, max_ttl = await load_platform_session_policy(db)
    company = await get_company(db, membership.company_id)
    settings_bag = dict(company.settings or {})
    if payload.ttl_minutes is None:
        settings_bag.pop("session_ttl_minutes", None)
    else:
        if payload.ttl_minutes > max_ttl:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Session length cannot exceed {max_ttl} minutes")
        settings_bag["session_ttl_minutes"] = payload.ttl_minutes
    company.settings = settings_bag
    await db.commit()
    return SessionPolicyRead(
        company_ttl_minutes=_company_session_override(company, max_ttl),
        default_ttl_minutes=default_ttl,
        max_ttl_minutes=max_ttl,
    )


@router.get("/exchange-rates", response_model=list[ExchangeRateRead], tags=["settings"])
async def list_exchange_rates(
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
    base_currency_code: str | None = Query(default=None, min_length=3, max_length=3),
    quote_currency_code: str | None = Query(default=None, min_length=3, max_length=3),
    active_only: bool = True,
) -> list[ExchangeRateRead]:
    query = select(ExchangeRate).where(ExchangeRate.company_id == membership.company_id)
    if active_only:
        query = query.where(ExchangeRate.is_active.is_(True))
    if base_currency_code:
        query = query.where(ExchangeRate.base_currency_code == base_currency_code.upper())
    if quote_currency_code:
        query = query.where(ExchangeRate.quote_currency_code == quote_currency_code.upper())
    result = await db.execute(query.order_by(ExchangeRate.base_currency_code, ExchangeRate.quote_currency_code, ExchangeRate.effective_from.desc()))
    return [ExchangeRateRead.model_validate(rate) for rate in result.scalars().all()]


@router.get("/exchange-rates/quote", response_model=ExchangeQuoteRead, tags=["settings"])
async def quote_exchange_rate(
    base_currency_code: str = Query(min_length=3, max_length=3),
    quote_currency_code: str = Query(min_length=3, max_length=3),
    amount: Decimal = Query(gt=0, max_digits=20, decimal_places=8),
    effective_at: datetime | None = None,
    context: StoreContext = Depends(get_store_context),
    db: AsyncSession = Depends(get_db),
) -> ExchangeQuoteRead:
    base_currency = await require_enabled_currency(db, context.membership.company_id, base_currency_code)
    quote_currency = await require_enabled_currency(db, context.membership.company_id, quote_currency_code)
    if amount != round_currency(amount, base_currency.decimal_places):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Amount must use {base_currency.decimal_places} decimal place(s) for {base_currency.code}")
    rate = await get_exchange_rate(db, context.membership.company_id, base_currency.code, quote_currency.code, effective_at)
    return ExchangeQuoteRead(
        base_currency_code=base_currency.code,
        quote_currency_code=quote_currency.code,
        rate=rate,
        amount=amount,
        converted_amount=round_currency(amount * rate, quote_currency.decimal_places),
        quote_decimal_places=quote_currency.decimal_places,
    )


@router.post("/exchange-rates", response_model=ExchangeRateRead, status_code=status.HTTP_201_CREATED, tags=["settings"])
async def create_exchange_rate(payload: ExchangeRateCreateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> ExchangeRateRead:
    await require_plan_feature(db, membership.company_id, "multi_currency")
    if payload.base_currency_code == payload.quote_currency_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Base and quote currencies must be different")
    await require_enabled_currency(db, membership.company_id, payload.base_currency_code)
    await require_enabled_currency(db, membership.company_id, payload.quote_currency_code)
    exchange_rate = ExchangeRate(
        company_id=membership.company_id,
        base_currency_code=payload.base_currency_code,
        quote_currency_code=payload.quote_currency_code,
        rate=payload.rate,
        effective_from=as_utc(payload.effective_from),
        created_by=membership.user_id,
    )
    db.add(exchange_rate)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An exchange rate already exists for this pair and effective time")
    await db.refresh(exchange_rate)
    return ExchangeRateRead.model_validate(exchange_rate)


@router.patch("/exchange-rates/{exchange_rate_id}", response_model=ExchangeRateRead, tags=["settings"])
async def update_exchange_rate(exchange_rate_id: UUID, payload: ExchangeRateUpdateRequest, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> ExchangeRateRead:
    await require_plan_feature(db, membership.company_id, "multi_currency")
    result = await db.execute(select(ExchangeRate).where(ExchangeRate.id == exchange_rate_id, ExchangeRate.company_id == membership.company_id))
    exchange_rate = result.scalar_one_or_none()
    if not exchange_rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exchange rate not found")
    exchange_rate.is_active = payload.is_active
    await db.commit()
    await db.refresh(exchange_rate)
    return ExchangeRateRead.model_validate(exchange_rate)


# ---------------------------------------------------------------------------
# Dining floor (restaurant / table management)
# ---------------------------------------------------------------------------


@router.get("/dining/areas", response_model=list[DiningAreaRead], tags=["dining"])
async def list_dining_areas(context: StoreContext = Depends(get_store_context_read), db: AsyncSession = Depends(get_db)) -> list[DiningAreaRead]:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    result = await db.execute(select(DiningArea).where(DiningArea.store_id == context.store.id).order_by(DiningArea.position, DiningArea.name))
    return [DiningAreaRead.model_validate(area) for area in result.scalars().all()]


@router.post("/dining/areas", response_model=DiningAreaRead, status_code=status.HTTP_201_CREATED, tags=["dining"])
async def create_dining_area(payload: DiningAreaCreateRequest, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> DiningAreaRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    area = DiningArea(store_id=context.store.id, name=payload.name.strip(), position=payload.position)
    db.add(area)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An area with that name already exists")
    await db.refresh(area)
    return DiningAreaRead.model_validate(area)


@router.patch("/dining/areas/{area_id}", response_model=DiningAreaRead, tags=["dining"])
async def update_dining_area(area_id: UUID, payload: DiningAreaUpdateRequest, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> DiningAreaRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    area = (await db.execute(select(DiningArea).where(DiningArea.id == area_id, DiningArea.store_id == context.store.id))).scalar_one_or_none()
    if not area:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Area not found")
    if payload.name is not None:
        area.name = payload.name.strip()
    if payload.position is not None:
        area.position = payload.position
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An area with that name already exists")
    await db.refresh(area)
    return DiningAreaRead.model_validate(area)


@router.delete("/dining/areas/{area_id}", tags=["dining"])
async def delete_dining_area(area_id: UUID, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    area = (await db.execute(select(DiningArea).where(DiningArea.id == area_id, DiningArea.store_id == context.store.id))).scalar_one_or_none()
    if not area:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Area not found")
    # Tables survive: the FK is ON DELETE SET NULL, so they fall into the
    # implicit "Main" group rather than being deleted with the area.
    await db.delete(area)
    await db.commit()
    return {"ok": True}


async def _dining_area_for_store(db: AsyncSession, area_id: UUID | None, store_id: UUID) -> None:
    if not area_id:
        return
    area = (await db.execute(select(DiningArea).where(DiningArea.id == area_id, DiningArea.store_id == store_id))).scalar_one_or_none()
    if not area:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Area not found")


@router.get("/dining/tables", response_model=list[DiningTableRead], tags=["dining"])
async def list_dining_tables(context: StoreContext = Depends(get_store_context_read), db: AsyncSession = Depends(get_db)) -> list[DiningTableRead]:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    result = await db.execute(select(DiningTable).where(DiningTable.store_id == context.store.id).order_by(DiningTable.position, DiningTable.name))
    return [DiningTableRead.model_validate(table) for table in result.scalars().all()]


@router.post("/dining/tables", response_model=DiningTableRead, status_code=status.HTTP_201_CREATED, tags=["dining"])
async def create_dining_table(payload: DiningTableCreateRequest, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> DiningTableRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    await _dining_area_for_store(db, payload.area_id, context.store.id)
    table = DiningTable(store_id=context.store.id, area_id=payload.area_id, name=payload.name.strip(), seats=payload.seats, status=payload.status, position=payload.position, qr_token=uuid.uuid4().hex)
    db.add(table)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A table with that name already exists")
    await db.refresh(table)
    return DiningTableRead.model_validate(table)


@router.patch("/dining/tables/{table_id}", response_model=DiningTableRead, tags=["dining"])
async def update_dining_table(table_id: UUID, payload: DiningTableUpdateRequest, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> DiningTableRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
    if not table:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    if payload.name is not None:
        table.name = payload.name.strip()
    if "area_id" in payload.model_fields_set:
        await _dining_area_for_store(db, payload.area_id, context.store.id)
        table.area_id = payload.area_id
    if payload.seats is not None:
        table.seats = payload.seats
    if payload.status is not None:
        table.status = payload.status
    if payload.position is not None:
        table.position = payload.position
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A table with that name already exists")
    await db.refresh(table)
    return DiningTableRead.model_validate(table)


@router.delete("/dining/tables/{table_id}", tags=["dining"])
async def delete_dining_table(table_id: UUID, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
    if not table:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    await db.delete(table)
    await db.commit()
    return {"ok": True}


@router.post("/dining/tables/{table_id}/rotate-qr", response_model=DiningTableRead, tags=["dining"])
async def rotate_dining_table_qr(table_id: UUID, membership: Membership = dining_config_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> DiningTableRead:
    """Issue a new QR code for a table, retiring the old one.

    A code that leaks - a photographed table tent, a screenshot shared onward -
    is killed by rotating it. The table survives, so its open tickets are not
    orphaned, but the previously printed code stops resolving.
    """
    await require_plan_feature(db, context.membership.company_id, "table_management")
    table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
    if not table:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")
    table.qr_token = uuid.uuid4().hex
    await db.commit()
    await db.refresh(table)
    return DiningTableRead.model_validate(table)


# ---------------------------------------------------------------------------
# Reservations & waitlist (restaurant)
# ---------------------------------------------------------------------------


def reservation_read(reservation: Reservation, table_name: str | None = None) -> ReservationRead:
    return ReservationRead(
        id=reservation.id,
        store_id=reservation.store_id,
        kind=reservation.kind,
        customer_name=reservation.customer_name,
        phone=reservation.phone,
        party_size=reservation.party_size,
        reserved_at=reservation.reserved_at,
        duration_minutes=reservation.duration_minutes,
        table_id=reservation.table_id,
        table_name=table_name,
        status=reservation.status,
        notes=reservation.notes,
        created_at=reservation.created_at,
        updated_at=reservation.updated_at,
    )


async def _table_name_map(db: AsyncSession, store_id: UUID, table_ids: set[UUID]) -> dict[UUID, str]:
    if not table_ids:
        return {}
    rows = (await db.execute(select(DiningTable.id, DiningTable.name).where(DiningTable.store_id == store_id, DiningTable.id.in_(table_ids)))).all()
    return {row[0]: row[1] for row in rows}


async def _require_store_table(db: AsyncSession, store_id: UUID, table_id: UUID | None) -> None:
    if table_id is None:
        return
    table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == store_id))).scalar_one_or_none()
    if not table:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Table not found")


async def _set_table_status(db: AsyncSession, store_id: UUID, table_id: UUID | None, new_status: str, *, only_if: str | None = None) -> None:
    if table_id is None:
        return
    table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == store_id))).scalar_one_or_none()
    if table and (only_if is None or table.status == only_if):
        table.status = new_status


@router.get("/dining/reservations", response_model=list[ReservationRead], tags=["dining"])
async def list_reservations(context: StoreContext = Depends(get_store_context_read), db: AsyncSession = Depends(get_db), day: date | None = Query(default=None, alias="date"), status_filter: str | None = Query(default=None, alias="status")) -> list[ReservationRead]:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    statement = select(Reservation).where(Reservation.store_id == context.store.id)
    if day is not None:
        start = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
        statement = statement.where(Reservation.reserved_at >= start, Reservation.reserved_at < start + timedelta(days=1))
    if status_filter:
        statement = statement.where(Reservation.status == status_filter)
    statement = statement.order_by(Reservation.reserved_at.asc().nulls_last(), Reservation.created_at.asc())
    rows = (await db.execute(statement)).scalars().all()
    names = await _table_name_map(db, context.store.id, {row.table_id for row in rows if row.table_id})
    return [reservation_read(row, names.get(row.table_id)) for row in rows]


@router.post("/dining/reservations", response_model=ReservationRead, status_code=status.HTTP_201_CREATED, tags=["dining"])
async def create_reservation(payload: ReservationCreateRequest, context: StoreContext = Depends(get_store_context), _membership: Membership = dining_operate_roles, db: AsyncSession = Depends(get_db)) -> ReservationRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    await _require_store_table(db, context.store.id, payload.table_id)
    reservation = Reservation(
        store_id=context.store.id,
        kind=payload.kind,
        customer_name=payload.customer_name.strip(),
        phone=(payload.phone or "").strip() or None,
        party_size=payload.party_size,
        reserved_at=payload.reserved_at,
        duration_minutes=payload.duration_minutes,
        table_id=payload.table_id,
        status=payload.status or ("waiting" if payload.kind == "waitlist" else "booked"),
        notes=(payload.notes or "").strip() or None,
        created_by=context.user.id,
    )
    db.add(reservation)
    await db.commit()
    await db.refresh(reservation)
    names = await _table_name_map(db, context.store.id, {reservation.table_id} if reservation.table_id else set())
    return reservation_read(reservation, names.get(reservation.table_id))


@router.patch("/dining/reservations/{reservation_id}", response_model=ReservationRead, tags=["dining"])
async def update_reservation(reservation_id: UUID, payload: ReservationUpdateRequest, context: StoreContext = Depends(get_store_context), _membership: Membership = dining_operate_roles, db: AsyncSession = Depends(get_db)) -> ReservationRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    reservation = (await db.execute(select(Reservation).where(Reservation.id == reservation_id, Reservation.store_id == context.store.id))).scalar_one_or_none()
    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reservation not found")
    if payload.table_id is not None:
        await _require_store_table(db, context.store.id, payload.table_id)
        reservation.table_id = payload.table_id
    if payload.customer_name is not None:
        reservation.customer_name = payload.customer_name.strip()
    if payload.phone is not None:
        reservation.phone = payload.phone.strip() or None
    if payload.party_size is not None:
        reservation.party_size = payload.party_size
    if payload.reserved_at is not None:
        reservation.reserved_at = payload.reserved_at
    if payload.duration_minutes is not None:
        reservation.duration_minutes = payload.duration_minutes
    if payload.status is not None:
        reservation.status = payload.status
    if payload.notes is not None:
        reservation.notes = payload.notes.strip() or None
    # Seating a reservation occupies its table; cancelling or a no-show frees it.
    if payload.status == "seated":
        await _set_table_status(db, context.store.id, reservation.table_id, "occupied")
    elif payload.status in {"cancelled", "no_show"}:
        await _set_table_status(db, context.store.id, reservation.table_id, "available", only_if="occupied")
    await db.commit()
    await db.refresh(reservation)
    names = await _table_name_map(db, context.store.id, {reservation.table_id} if reservation.table_id else set())
    return reservation_read(reservation, names.get(reservation.table_id))


@router.delete("/dining/reservations/{reservation_id}", tags=["dining"])
async def delete_reservation(reservation_id: UUID, context: StoreContext = Depends(get_store_context), _membership: Membership = dining_operate_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    reservation = (await db.execute(select(Reservation).where(Reservation.id == reservation_id, Reservation.store_id == context.store.id))).scalar_one_or_none()
    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reservation not found")
    await db.delete(reservation)
    await db.commit()
    return {"ok": True}


@router.get("/categories", response_model=list[CategoryRead], tags=["catalog"])
async def list_categories(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> list[CategoryRead]:
    result = await db.execute(select(Category).where(Category.company_id == membership.company_id).order_by(Category.parent_id, Category.name))
    return [CategoryRead.model_validate(category) for category in result.scalars().all()]


@router.post("/categories", response_model=CategoryRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_category(payload: CategoryCreateRequest, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> CategoryRead:
    if payload.parent_id:
        parent_result = await db.execute(select(Category).where(Category.id == payload.parent_id, Category.company_id == membership.company_id, Category.is_active.is_(True)))
        if not parent_result.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parent category not found")
    category = Category(company_id=membership.company_id, name=payload.name.strip(), parent_id=payload.parent_id)
    db.add(category)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Category already exists")
    await db.refresh(category)
    return CategoryRead.model_validate(category)



@router.patch("/categories/{category_id}", response_model=CategoryRead, tags=["catalog"])
async def update_category(category_id: UUID, payload: CategoryUpdateRequest, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> CategoryRead:
    category = (await db.execute(select(Category).where(Category.id == category_id, Category.company_id == membership.company_id))).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    if payload.name is not None:
        category.name = payload.name.strip()
    if payload.is_active is not None:
        category.is_active = payload.is_active
    await db.commit()
    await db.refresh(category)
    return CategoryRead.model_validate(category)


@router.delete("/categories/{category_id}", tags=["catalog"])
async def delete_category(category_id: UUID, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    category = (await db.execute(select(Category).where(Category.id == category_id, Category.company_id == membership.company_id))).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    await db.delete(category)
    await db.commit()
    return {"ok": True}
async def category_for_company(db: AsyncSession, category_id: UUID | None, company_id: UUID) -> Category | None:
    if not category_id:
        return None
    result = await db.execute(select(Category).where(Category.id == category_id, Category.company_id == company_id, Category.is_active.is_(True)))
    category = result.scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found")
    return category


@router.get("/products", response_model=list[ProductRead], tags=["catalog"])
async def list_products(
    context: StoreContext = Depends(get_store_context),
    _view: Membership = catalog_view_roles,
    db: AsyncSession = Depends(get_db),
    search: str | None = Query(default=None, max_length=100),
    category_id: UUID | None = None,
    active_only: bool = True,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
) -> list[ProductRead]:
    query = select(Product).where(Product.company_id == context.membership.company_id).options(selectinload(Product.category)).order_by(Product.name)
    if active_only:
        query = query.where(Product.is_active.is_(True))
    if search:
        query = query.where(Product.name.ilike(f"%{search}%") | Product.sku.ilike(f"%{search}%") | Product.barcode.ilike(f"%{search}%"))
    if category_id:
        query = query.where(Product.category_id == category_id)
    if offset:
        query = query.offset(offset)
    if limit:
        query = query.limit(limit)
    products = (await db.execute(query)).scalars().all()
    product_ids = [product.id for product in products]
    # Scope the follow-up reads to this page. A page is at most 5,000 ids, well
    # under Postgres' bind limit; an unbounded legacy call falls back to the
    # company-wide join (an IN list of every id overflowed at ~32k products).
    scoped = bool(product_ids) and len(product_ids) <= 5000
    balances: dict[UUID, InventoryBalance] = {}
    if product_ids:
        balance_query = select(InventoryBalance).where(InventoryBalance.store_id == context.store.id)
        if scoped:
            balance_query = balance_query.where(InventoryBalance.product_id.in_(product_ids))
        balances = {balance.product_id: balance for balance in (await db.execute(balance_query)).scalars().all()}
    variants_by_product: dict[UUID, list[ProductVariantRead]] = {}
    if product_ids:
        variant_query = (
            select(ProductVariant)
            .join(Product, Product.id == ProductVariant.product_id)
            .where(Product.company_id == context.membership.company_id)
            .order_by(ProductVariant.position, ProductVariant.name)
        )
        if scoped:
            variant_query = variant_query.where(ProductVariant.product_id.in_(product_ids))
        variants = (await db.execute(variant_query)).scalars().all()
        variant_ids = [variant.id for variant in variants]
        variant_balance_query = select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id)
        if variant_ids:
            variant_balance_query = variant_balance_query.where(VariantInventoryBalance.variant_id.in_(variant_ids))
        variant_balances = {balance.variant_id: balance for balance in (await db.execute(variant_balance_query)).scalars().all()}
        for variant in variants:
            variants_by_product.setdefault(variant.product_id, []).append(variant_read(variant, variant_balances.get(variant.id)))
    reads = [product_read(product, balances.get(product.id), variants_by_product.get(product.id, [])) for product in products]
    # Serial-tracked stock is what the serial list says it is. One grouped query
    # for the company keeps the catalogue badge and the serial modal in agreement.
    if any(product.track_serials for product in products):
        serial_by_product, serial_by_variant = await serial_stock_counts_for_company(db, context.store.id, context.membership.company_id, product_ids if scoped else None)
        for read in reads:
            if not read.track_serials:
                continue
            if read.variants:
                for variant in read.variants:
                    variant.on_hand = float(serial_by_variant.get(variant.id, Decimal("0")))
            else:
                read.on_hand = float(serial_by_product.get(read.id, Decimal("0")))
    # Variant products keep their stock per variant; surface the summed total
    # at the product level so every consumer (catalogue, inventory, purchasing)
    # agrees on how many units are available instead of some showing 0.
    for read in reads:
        if read.variants:
            read.on_hand = sum((variant.on_hand or 0) for variant in read.variants)
    return reads


@router.get("/pos/search", response_model=POSSearchResult, tags=["catalog"])
async def pos_search(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=20, ge=1, le=50),
    context: StoreContext = Depends(get_store_context),
    _view: Membership = catalog_view_roles,
    db: AsyncSession = Depends(get_db),
) -> POSSearchResult:
    """Unified till search: catalogue lines plus the serial units behind them.

    Matches product name, SKU, barcode and brand, variant SKU/name/barcode, and
    serial number or IMEI. Serials are limited to this store (or the
    unattributed company pool) and to in-stock units, and the payload carries no
    cost, supplier or warranty data — a cashier only needs enough to sell.
    Exact barcode/SKU/serial hits rank first so a scanner wedge always wins.
    """
    term = q.strip()
    like = f"%{term}%"
    lowered = term.lower()

    variant_match = select(ProductVariant.product_id).where(
        ProductVariant.sku.ilike(like) | ProductVariant.barcode.ilike(like) | ProductVariant.name.ilike(like)
    )
    products = (
        await db.execute(
            select(Product)
            .where(
                Product.company_id == context.membership.company_id,
                Product.is_active.is_(True),
                Product.name.ilike(like)
                | Product.sku.ilike(like)
                | Product.barcode.ilike(like)
                | Product.brand.ilike(like)
                | Product.id.in_(variant_match),
            )
            .order_by(Product.name)
            .limit(200)
        )
    ).scalars().all()
    product_ids = [product.id for product in products]

    balances: dict[UUID, InventoryBalance] = {}
    variants_by_product: dict[UUID, list[ProductVariant]] = {}
    variant_balances: dict[UUID, VariantInventoryBalance] = {}
    if product_ids:
        balances = {balance.product_id: balance for balance in (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id.in_(product_ids)))).scalars().all()}
        variants = (await db.execute(select(ProductVariant).where(ProductVariant.product_id.in_(product_ids)).order_by(ProductVariant.position, ProductVariant.name))).scalars().all()
        variant_ids = [variant.id for variant in variants]
        if variant_ids:
            variant_balances = {balance.variant_id: balance for balance in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()}
        for variant in variants:
            variants_by_product.setdefault(variant.product_id, []).append(variant)

    serial_by_product: dict[UUID, Decimal] = {}
    serial_by_variant: dict[UUID, Decimal] = {}
    if product_ids:
        tracked_ids = [product.id for product in products if product.track_serials]
        if tracked_ids:
            serial_by_product, serial_by_variant = await serial_stock_counts(db, context.store.id, tracked_ids)

    product_hits: list[POSProductHit] = []
    for product in products:
        active_variants = [variant for variant in variants_by_product.get(product.id, []) if variant.is_active]
        if not active_variants:
            balance = balances.get(product.id)
            stock = float(serial_by_product.get(product.id, Decimal("0"))) if product.track_serials else (float(balance.on_hand) if balance else 0)
            product_hits.append(POSProductHit(product_id=product.id, variant_id=None, name=product.name, variant_name=None, sku=product.sku, barcode=product.barcode, price=product.price, stock=stock, image=product.image, track_serials=product.track_serials))
            continue
        for variant in active_variants:
            balance = variant_balances.get(variant.id)
            stock = float(serial_by_variant.get(variant.id, Decimal("0"))) if product.track_serials else (float(balance.on_hand) if balance else 0)
            product_hits.append(POSProductHit(product_id=product.id, variant_id=variant.id, name=product.name, variant_name=variant.name, sku=variant.sku or product.sku, barcode=variant.barcode or product.barcode, price=variant.price if variant.price is not None else product.price, stock=stock, image=variant.image or product.image, track_serials=product.track_serials))

    def product_rank(hit: POSProductHit) -> int:
        if lowered in {str(hit.sku).lower(), str(hit.barcode or "").lower()}:
            return 0
        if str(hit.name).lower().startswith(lowered):
            return 1
        return 2

    product_hits.sort(key=lambda hit: (product_rank(hit), hit.name.lower()))
    product_hits = product_hits[:limit]

    serial_rows = (
        await db.execute(
            select(ProductSerial, Product.name, ProductVariant.name, ProductVariant.sku, ProductVariant.price, ProductVariant.image, Product.sku, Product.price, Product.image)
            .join(Product, Product.id == ProductSerial.product_id)
            .outerjoin(ProductVariant, ProductVariant.id == ProductSerial.variant_id)
            .where(
                ProductSerial.company_id == context.membership.company_id,
                ProductSerial.status == "in_stock",
                (ProductSerial.store_id == context.store.id) | ProductSerial.store_id.is_(None),
                ProductSerial.serial_number.ilike(like) | ProductSerial.imei.ilike(like),
            )
            .order_by(ProductSerial.created_at.desc())
            .limit(max(limit * 5, 50))
        )
    ).all()

    def serial_rank(row: tuple) -> int:
        serial = row[0]
        return 0 if lowered in {str(serial.serial_number).lower(), str(serial.imei or "").lower()} else 1

    serial_rows = sorted(serial_rows, key=lambda row: (serial_rank(row), -row[0].created_at.timestamp()))[:limit]
    serial_hits = [
        POSSerialHit(
            id=serial.id,
            serial_number=serial.serial_number,
            imei=serial.imei,
            product_id=serial.product_id,
            variant_id=serial.variant_id,
            product_name=product_name,
            variant_name=variant_name,
            sku=variant_sku or product_sku,
            price=variant_price if variant_price is not None else product_price,
            image=variant_image or product_image,
            condition_grade=serial.condition_grade,
            battery_health=serial.battery_health,
            battery_cycle_count=serial.battery_cycle_count,
        )
        for serial, product_name, variant_name, variant_sku, variant_price, variant_image, product_sku, product_price, product_image in serial_rows
    ]
    return POSSearchResult(products=product_hits, serials=serial_hits)


BUILTIN_ATTRIBUTE_KEYS = ["Color", "Storage", "RAM", "Size", "Chip", "Screen", "Model", "Warranty"]


@router.get("/catalog/attribute-suggestions", response_model=AttributeSuggestions, tags=["catalog"])
async def attribute_suggestions(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> AttributeSuggestions:
    product_attrs = (await db.execute(select(Product.attributes).where(Product.company_id == membership.company_id, Product.attributes.isnot(None)))).scalars().all()
    variant_attrs = (await db.execute(select(ProductVariant.attributes).join(Product, Product.id == ProductVariant.product_id).where(Product.company_id == membership.company_id, ProductVariant.attributes.isnot(None)))).scalars().all()
    values: dict[str, set[str]] = {}
    for raw in [*product_attrs, *variant_attrs]:
        if not isinstance(raw, dict):
            continue
        for key, value in raw.items():
            clean_key = str(key).strip()
            clean_value = "" if value is None else str(value).strip()
            if clean_key and clean_value:
                values.setdefault(clean_key, set()).add(clean_value)
    brands = (await db.execute(select(Product.brand).where(Product.company_id == membership.company_id, Product.brand.isnot(None)).distinct())).scalars().all()
    names = (await db.execute(select(Product.name).where(Product.company_id == membership.company_id).distinct().limit(200))).scalars().all()
    skus = (await db.execute(select(Product.sku).where(Product.company_id == membership.company_id).distinct().limit(200))).scalars().all()
    variant_names = (await db.execute(select(ProductVariant.name).join(Product, Product.id == ProductVariant.product_id).where(Product.company_id == membership.company_id).distinct().limit(200))).scalars().all()
    variant_skus = (await db.execute(select(ProductVariant.sku).join(Product, Product.id == ProductVariant.product_id).where(Product.company_id == membership.company_id).distinct().limit(200))).scalars().all()
    keys = sorted(set(BUILTIN_ATTRIBUTE_KEYS) | set(values.keys()))
    return AttributeSuggestions(keys=keys, values={key: sorted(found) for key, found in values.items()}, brands=sorted({brand for brand in brands if brand}), names=sorted(names), skus=sorted(skus), variant_names=sorted(variant_names), variant_skus=sorted(variant_skus))


@router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_product(payload: ProductCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ProductRead:
    if payload.track_serials and payload.opening_stock:
        # A unit's identity is its serial, so a serial-tracked product cannot
        # start with anonymous stock. Without this guard the opening balance and
        # the serial list would disagree from day one.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial-tracked products start at 0. Add each unit, with its serial, from Inventory → Receive stock.")
    await category_for_company(db, payload.category_id, membership.company_id)
    duplicate = await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.sku == payload.sku.strip()))
    if duplicate.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU already exists")
    barcode = payload.barcode.strip() if payload.barcode else None
    if barcode:
        barcode_duplicate = await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.barcode == barcode))
        if barcode_duplicate.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Barcode already exists")
    product = Product(company_id=membership.company_id, category_id=payload.category_id, name=payload.name.strip(), sku=payload.sku.strip(), description=payload.description, image=payload.image, barcode=barcode, brand=payload.brand.strip() if payload.brand else None, unit=payload.unit, track_inventory=payload.track_inventory, track_serials=payload.track_serials, attributes=payload.attributes, modifier_group_id=payload.modifier_group_id, price=payload.price, cost_price=payload.cost_price, tax_rate=payload.tax_rate)
    db.add(product)
    await db.flush()
    balance = InventoryBalance(store_id=context.store.id, product_id=product.id, on_hand=payload.opening_stock, reorder_point=payload.reorder_point)
    db.add(balance)
    if payload.opening_stock:
        db.add(StockMovement(store_id=context.store.id, product_id=product.id, quantity=payload.opening_stock, movement_type="opening_balance", reason="product_created", unit_cost=payload.cost_price, created_by=context.user.id))
    emit(
        db,
        "product.created",
        user=context.user,
        company_id=membership.company_id,
        store_id=context.store.id,
        properties={
            "track_inventory": bool(payload.track_inventory),
            "opening_stock": str(payload.opening_stock or 0),
        },
    )
    await db.commit()
    product_result = await db.execute(select(Product).where(Product.id == product.id).options(selectinload(Product.category)))
    return product_read(product_result.scalar_one(), balance)


@router.patch("/products/{product_id}", response_model=ProductRead, tags=["catalog"])
async def update_product(product_id: UUID, payload: ProductUpdateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ProductRead:
    result = await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id).options(selectinload(Product.category)))
    product = result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if payload.category_id is not None:
        await category_for_company(db, payload.category_id, membership.company_id)
    if payload.sku and payload.sku != product.sku:
        duplicate = await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.sku == payload.sku, Product.id != product.id))
        if duplicate.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="SKU already exists")
    if payload.barcode and payload.barcode != product.barcode:
        barcode_duplicate = await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.barcode == payload.barcode, Product.id != product.id))
        if barcode_duplicate.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Barcode already exists")
    price_changed = payload.price is not None and payload.price != product.price
    cost_changed = payload.cost_price is not None and payload.cost_price != product.cost_price
    gate = "allow"
    if price_changed or cost_changed:
        policy = await load_approval_policy(db, membership.company_id)
        rule = policy.rules.get("price_cost_edit")
        amount = payload.price if price_changed else payload.cost_price
        gate = approval_gate(rule, amount) if policy.enabled else "allow"
        if gate == "request":
            is_approver = rule is not None and membership.role in rule.approvers
            if not (is_approver and not (policy.maker_checker and membership.role != "owner")):
                return await _pending_approval_response(db, membership, store_id=context.store.id, action="price_cost_edit", amount=amount, payload={**payload.model_dump(mode="json"), "product_id": str(product.id)}, user=context.user)
    await _apply_product_update(db, store_id=context.store.id, membership=membership, product=product, payload=payload, user=context.user)
    if gate == "review":
        await log_audit(db, membership, context.store.id, "price_cost_edit_reviewed", "product", entity_id=product.id, details={"product": product.name, "price": str(product.price), "cost_price": str(product.cost_price) if product.cost_price is not None else None, "mode": "review"}, user=context.user)
        await notify_company_managers(db, membership.company_id, context.store.id, "price_cost_edit_review", f"Price change flagged: {product.name}", f"by {context.user.full_name}")
        await db.commit()
    balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))
    await db.refresh(product)
    return product_read(product, balance_result.scalar_one_or_none(), await load_product_variants(db, context.store.id, product))


@router.put("/products/{product_id}/variants", response_model=ProductRead, tags=["catalog"])
async def set_product_variants(product_id: UUID, payload: ProductVariantsSetRequest, context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ProductRead:
    result = await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id).options(selectinload(Product.category)))
    product = result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    existing_list = (await db.execute(select(ProductVariant).where(ProductVariant.product_id == product.id))).scalars().all()
    existing_by_id = {variant.id: variant for variant in existing_list}
    existing_by_sku = {variant.sku: variant for variant in existing_list}
    # The payload is the authoritative set. Reject two rows that resolve to the
    # same SKU before touching the database so the client gets one clear 409
    # instead of a 500 from the unique constraint.
    seen_skus: set[str] = set()
    for item in payload.variants:
        sku = item.sku.strip()
        if sku in seen_skus:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Variant SKU already exists: {sku}")
        if product.track_serials and item.opening_stock:
            # Variant stock follows the same rule as the product: one serial per
            # unit. An opening balance here would create units nobody can see in
            # the serial list.
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{product.name} tracks serials; receive each unit with its serial instead of setting opening stock")
        seen_skus.add(sku)
    kept: set[UUID] = set()
    for index, item in enumerate(payload.variants):
        sku = item.sku.strip()
        barcode = item.barcode.strip() if item.barcode else None
        # Prefer the row's id, but fall back to its SKU: a client that lost the
        # id, or that reuses a removed variant's SKU, still edits the intended
        # variant instead of colliding with it.
        variant = existing_by_id.get(item.id) if item.id else None
        if variant is None:
            variant = existing_by_sku.get(sku)
        if variant is not None:
            if variant.id in kept:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Variant SKU already exists: {sku}")
            variant.sku = sku
            variant.barcode = barcode
            variant.name = item.name.strip()
            variant.image = item.image
            variant.price = item.price
            variant.cost_price = item.cost_price
            variant.attributes = item.attributes
            variant.is_active = item.is_active
            variant.position = index
        else:
            variant = ProductVariant(product_id=product.id, sku=sku, barcode=barcode, name=item.name.strip(), image=item.image, price=item.price, cost_price=item.cost_price, attributes=item.attributes, is_active=item.is_active, position=index)
            db.add(variant)
            await db.flush()
            if item.opening_stock or item.reorder_point:
                db.add(VariantInventoryBalance(store_id=context.store.id, variant_id=variant.id, on_hand=item.opening_stock, reorder_point=item.reorder_point))
                if item.opening_stock:
                    db.add(StockMovement(store_id=context.store.id, product_id=product.id, variant_id=variant.id, quantity=item.opening_stock, movement_type="opening_balance", reason="variant_created", unit_cost=item.cost_price, created_by=context.user.id))
        kept.add(variant.id)
        existing_by_sku[sku] = variant
    # Remove variants the client dropped. This is safe now that a reused SKU
    # resolves to an update above rather than a fresh insert.
    for variant_id, variant in existing_by_id.items():
        if variant_id not in kept:
            await db.delete(variant)
    try:
        await db.commit()
    except IntegrityError:
        # e.g. two rows swapping SKUs at once; a 409 is clearer than a 500.
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Variant SKU already exists") from None
    refreshed = (await db.execute(select(Product).where(Product.id == product.id).options(selectinload(Product.category)))).scalar_one()
    balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))
    return product_read(refreshed, balance_result.scalar_one_or_none(), await load_product_variants(db, context.store.id, refreshed))


@router.get("/products/{product_id}/serials", response_model=list[ProductSerialRead], tags=["catalog"])
async def list_product_serials(product_id: UUID, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), status_filter: str | None = Query(default=None, alias="status"), variant_id: UUID | None = Query(default=None), store_id: UUID | None = Query(default=None), _gate: None = Depends(requires_serials_warranty)) -> list[ProductSerialRead]:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == context.membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if await release_stale_serial_reservations(db, context.membership.company_id):
        await db.commit()
    statement = select(ProductSerial).where(ProductSerial.product_id == product.id)
    if status_filter:
        statement = statement.where(ProductSerial.status == status_filter)
    if variant_id:
        statement = statement.where(ProductSerial.variant_id == variant_id)
    if store_id:
        statement = statement.where(ProductSerial.store_id == store_id)
    rows = (await db.execute(statement.order_by(ProductSerial.created_at.desc()))).scalars().all()
    return [ProductSerialRead.model_validate(row) for row in rows]


async def product_has_variants(db: AsyncSession, product_id: UUID) -> bool:
    return (await db.execute(select(ProductVariant.id).where(ProductVariant.product_id == product_id).limit(1))).scalar_one_or_none() is not None


def stage_serial_condition(db: AsyncSession, company_id: UUID, serial: ProductSerial, user_id: UUID) -> SerialConditionHistory:
    """Stamp the unit's current condition and append an audit history row."""
    now = utcnow()
    serial.graded_at = now
    serial.graded_by = user_id
    history = SerialConditionHistory(
        company_id=company_id,
        serial_id=serial.id,
        condition_grade=serial.condition_grade,
        battery_health=serial.battery_health,
        battery_cycle_count=serial.battery_cycle_count,
        condition_report=serial.condition_report,
        graded_by=user_id,
        graded_at=now,
    )
    db.add(history)
    return history


async def supplier_name_map(db: AsyncSession, supplier_ids: set[UUID]) -> dict[UUID, str]:
    ids = {supplier_id for supplier_id in supplier_ids if supplier_id}
    if not ids:
        return {}
    rows = (await db.execute(select(Supplier.id, Supplier.name).where(Supplier.id.in_(ids)))).all()
    return {row[0]: row[1] for row in rows}


def serial_read(serial: ProductSerial, supplier_name: str | None = None) -> ProductSerialRead:
    read = ProductSerialRead.model_validate(serial)
    if supplier_name is not None:
        read.supplier_name = supplier_name
    return read


async def adjust_serial_stock(db: AsyncSession, store_id: UUID, product: Product, variant_id: UUID | None, quantity: int, movement_type: str, reason: str, user_id: UUID, unit_cost: Decimal | None = None) -> None:
    """Keep inventory balances in step with serial units.

    Stock for a product with variants lives on the variants; for a product
    without variants it lives on the product. A serial with no variant on a
    product that has variants is unattributed until it is sold onto a variant,
    so it is intentionally left out of the balances here.
    """
    if quantity == 0:
        return
    if variant_id:
        balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
        if not balance:
            if quantity < 0:
                return
            balance = VariantInventoryBalance(store_id=store_id, variant_id=variant_id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
        balance.on_hand = max(Decimal("0"), balance.on_hand + quantity)
        db.add(StockMovement(store_id=store_id, product_id=product.id, variant_id=variant_id, quantity=quantity, movement_type=movement_type, reason=reason, unit_cost=unit_cost, created_by=user_id))
    elif not await product_has_variants(db, product.id):
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product.id).with_for_update())).scalar_one_or_none()
        if not balance:
            if quantity < 0:
                return
            balance = InventoryBalance(store_id=store_id, product_id=product.id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
        balance.on_hand = max(Decimal("0"), balance.on_hand + quantity)
        db.add(StockMovement(store_id=store_id, product_id=product.id, quantity=quantity, movement_type=movement_type, reason=reason, unit_cost=unit_cost, created_by=user_id))


@router.post("/products/{product_id}/serials", response_model=list[ProductSerialRead], status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def add_product_serials(product_id: UUID, payload: ProductSerialsSetRequest, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[ProductSerialRead]:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    created: list[ProductSerial] = []
    for item in payload.serials:
        serial_number = item.serial_number.strip()
        if not serial_number:
            continue
        duplicate = await db.execute(select(ProductSerial).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number == serial_number))
        if duplicate.scalar_one_or_none():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial already exists: {serial_number}")
        variant = None
        if item.variant_id:
            variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == item.variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
            if not variant:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant not found")
        # A unit must carry a cost so a later sale cannot borrow an unrelated
        # trade-in/batch layer. Fall back explicitly to the variant/product cost.
        unit_cost = item.cost_price
        if unit_cost is None and variant is not None:
            unit_cost = variant.cost_price
        if unit_cost is None:
            unit_cost = product.cost_price
        supplier_until = add_months(utcnow(), item.supplier_warranty_months) if item.supplier_warranty_months else None
        customer_months = item.customer_warranty_months if item.customer_warranty_months is not None else item.supplier_warranty_months
        if item.supplier_id:
            supplier = (await db.execute(select(Supplier).where(Supplier.id == item.supplier_id, Supplier.company_id == membership.company_id))).scalar_one_or_none()
            if not supplier:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier not found")
        serial = ProductSerial(company_id=membership.company_id, product_id=product.id, variant_id=item.variant_id, store_id=context.store.id, serial_number=serial_number, imei=item.imei.strip() if item.imei else None, status="in_stock", cost_price=unit_cost, supplier_warranty_months=item.supplier_warranty_months, supplier_warranty_until=supplier_until, customer_warranty_months=customer_months, condition_grade=item.condition_grade, battery_health=item.battery_health, battery_cycle_count=item.battery_cycle_count, condition_report=item.condition_report, supplier_id=item.supplier_id)
        db.add(serial)
        await db.flush()
        if item.condition_grade is not None or item.battery_health is not None or item.battery_cycle_count is not None or item.condition_report is not None:
            stage_serial_condition(db, membership.company_id, serial, context.user.id)
        # A new serial is a physical unit, so it adds stock to the matching balance.
        await adjust_serial_stock(db, context.store.id, product, item.variant_id, 1, "restock", "serial_added", context.user.id, unit_cost=unit_cost)
        created.append(serial)
    await db.commit()
    for serial in created:
        await db.refresh(serial)
    names = await supplier_name_map(db, {serial.supplier_id for serial in created})
    return [serial_read(serial, names.get(serial.supplier_id)) for serial in created]


def trade_in_read(trade_in: TradeIn, product_name: str = "") -> TradeInRead:
    return TradeInRead(
        id=trade_in.id,
        store_id=trade_in.store_id,
        customer_id=trade_in.customer_id,
        product_id=trade_in.product_id,
        product_name=product_name,
        serial_id=trade_in.serial_id,
        order_id=trade_in.order_id,
        serial_number=trade_in.serial_number,
        imei=trade_in.imei,
        condition_grade=trade_in.condition_grade,
        battery_health=trade_in.battery_health,
        assessed_value=trade_in.assessed_value,
        kind=trade_in.kind,
        payout_method=trade_in.payout_method,
        status=trade_in.status,
        notes=trade_in.notes,
        created_at=trade_in.created_at,
    )


@router.post("/trade-ins", response_model=TradeInRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_trade_in(payload: TradeInCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = tradein_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> TradeInRead:
    product = (await db.execute(select(Product).where(Product.id == payload.product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    serial_number = payload.serial_number.strip()
    existing = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number == serial_number).with_for_update())).scalar_one_or_none()
    if payload.variant_id:
        variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == payload.variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
        if not variant:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant not found")
    elif await product_has_variants(db, product.id):
        # An unattributed serial on a variant product is counted nowhere the till
        # can see, so the unit would enter stock and still read as zero on hand.
        # Require a variant, mirroring restock_inventory.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a variant to receive into")
    if payload.customer_id:
        customer = (await db.execute(select(Customer).where(Customer.id == payload.customer_id, Customer.company_id == membership.company_id))).scalar_one_or_none()
        if not customer:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Customer not found")
    previous_status = None
    if existing:
        # A buyback / trade-in of a unit that already left our stock. The serial
        # is the permanent identity of the physical device, so we re-stock the
        # same row instead of creating a duplicate (docs/buyback-and-receipts.md).
        # A unit that is still in stock (in_stock / reserved) cannot be bought
        # back — it never left the shop.
        if existing.status in ("in_stock", "reserved"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial is already in stock: {serial_number}")
        previous_status = existing.status
        serial = existing
        serial.product_id = product.id
        serial.variant_id = payload.variant_id
        serial.store_id = context.store.id
        serial.imei = payload.imei.strip() if payload.imei else serial.imei
        serial.status = "in_stock"
        serial.cost_price = payload.assessed_value
        serial.condition_grade = payload.condition_grade
        serial.battery_health = payload.battery_health
        serial.condition_report = payload.condition_report
        # The previous sale cycle is over: detach the unit from the old order
        # line so it can be sold again. The TradeIn record keeps the audit trail.
        serial.order_item_id = None
        serial.sold_at = None
        # The prior warranty cycle belonged to the previous sale; a used device
        # starts a fresh cycle with whatever warranty the shop grants on resale.
        serial.supplier_warranty_months = None
        serial.supplier_warranty_until = None
        serial.customer_warranty_months = None
        serial.customer_warranty_until = None
    else:
        # The device becomes stock at its assessed value, so resale margin is real.
        serial = ProductSerial(company_id=membership.company_id, product_id=product.id, variant_id=payload.variant_id, store_id=context.store.id, serial_number=serial_number, imei=payload.imei.strip() if payload.imei else None, status="in_stock", cost_price=payload.assessed_value, condition_grade=payload.condition_grade, battery_health=payload.battery_health, condition_report=payload.condition_report)
        db.add(serial)
        await db.flush()
    if payload.condition_grade is not None or payload.battery_health is not None or payload.condition_report is not None:
        stage_serial_condition(db, membership.company_id, serial, context.user.id)
    await adjust_serial_stock(db, context.store.id, product, payload.variant_id, 1, "restock", "trade_in", context.user.id, unit_cost=payload.assessed_value)
    # A trade-in settles the value as store credit; a buyback is paid out to the
    # customer, defaulting to cash when the client does not name a method.
    payout_method = payload.payout_method or ("cash" if payload.kind == "buyback" else "store_credit")
    trade_in = TradeIn(company_id=membership.company_id, store_id=context.store.id, customer_id=payload.customer_id, product_id=product.id, serial_id=serial.id, serial_number=serial_number, imei=serial.imei, condition_grade=payload.condition_grade, battery_health=payload.battery_health, condition_report=payload.condition_report, assessed_value=payload.assessed_value, kind=payload.kind, payout_method=payout_method, status="accepted", serial_previous_status=previous_status, notes=(payload.notes or "").strip() or None, created_by=context.user.id)
    db.add(trade_in)
    await db.commit()
    await db.refresh(trade_in)
    return trade_in_read(trade_in, product.name)


@router.get("/trade-ins", response_model=list[TradeInRead], tags=["catalog"])
async def list_trade_ins(context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[TradeInRead]:
    rows = (await db.execute(select(TradeIn, Product.name).join(Product, Product.id == TradeIn.product_id).where(TradeIn.store_id == context.store.id).order_by(TradeIn.created_at.desc()))).all()
    return [trade_in_read(trade_in, name) for trade_in, name in rows]


@router.get("/trade-ins/{trade_in_id}", response_model=TradeInRead, tags=["catalog"])
async def get_trade_in(trade_in_id: UUID, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> TradeInRead:
    row = (await db.execute(select(TradeIn, Product.name).join(Product, Product.id == TradeIn.product_id).where(TradeIn.id == trade_in_id, TradeIn.store_id == context.store.id))).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trade-in not found")
    trade_in, name = row
    return trade_in_read(trade_in, name)


@router.post("/trade-ins/{trade_in_id}/void", response_model=TradeInRead, tags=["catalog"])
async def void_trade_in(trade_in_id: UUID, context: StoreContext = Depends(get_store_context), membership: Membership = tradein_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> TradeInRead:
    trade_in = (await db.execute(select(TradeIn).where(TradeIn.id == trade_in_id, TradeIn.store_id == context.store.id))).scalar_one_or_none()
    if not trade_in:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trade-in not found")
    if trade_in.status != "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in is not open")
    if trade_in.order_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in is already applied to a sale")
    serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == trade_in.serial_id))).scalar_one_or_none() if trade_in.serial_id else None
    if serial is not None:
        if serial.status != "in_stock":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The traded unit is no longer in stock")
        product = (await db.execute(select(Product).where(Product.id == serial.product_id))).scalar_one_or_none()
        if product is not None:
            await adjust_serial_stock(db, context.store.id, product, serial.variant_id, -1, "manual_adjustment", "trade_in_void", context.user.id)
        if trade_in.serial_previous_status:
            # This was a buyback of a unit that previously left our stock: revert
            # it to its prior lifecycle state instead of deleting the permanent
            # serial record.
            serial.status = trade_in.serial_previous_status
            serial.order_item_id = None
            serial.cost_price = None
            serial.condition_grade = None
            serial.battery_health = None
            serial.condition_report = None
            serial.supplier_warranty_months = None
            serial.supplier_warranty_until = None
            serial.customer_warranty_months = None
            serial.customer_warranty_until = None
        else:
            await db.delete(serial)
            trade_in.serial_id = None
    trade_in.status = "void"
    await db.commit()
    await db.refresh(trade_in)
    product_name = (await db.execute(select(Product.name).where(Product.id == trade_in.product_id))).scalar_one_or_none()
    return trade_in_read(trade_in, product_name or "")


async def _serial_infos(db: AsyncSession, ids: set[UUID]) -> dict[UUID, tuple[ProductSerial, str | None, str | None]]:
    """Serial rows with their product/variant names, keyed by serial id.

    A claim payload needs the claimed unit *and* the replacement unit that took
    its place; loading both in one query keeps the claim list from turning into
    two extra queries per row.
    """
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(ProductSerial, Product.name, ProductVariant.name)
            .join(Product, Product.id == ProductSerial.product_id)
            .outerjoin(ProductVariant, ProductVariant.id == ProductSerial.variant_id)
            .where(ProductSerial.id.in_(ids))
        )
    ).all()
    return {serial.id: (serial, product_name, variant_name) for serial, product_name, variant_name in rows}


def warranty_claim_read(claim: WarrantyClaim, infos: dict[UUID, tuple[ProductSerial, str | None, str | None]]) -> WarrantyClaimRead:
    serial, product_name, variant_name = infos.get(claim.serial_id, (None, None, None))
    replacement = infos.get(claim.replacement_serial_id) if claim.replacement_serial_id else None
    return WarrantyClaimRead(
        id=claim.id,
        store_id=claim.store_id,
        claim_number=claim.claim_number,
        serial_id=claim.serial_id,
        serial_number=serial.serial_number if serial else None,
        product_id=serial.product_id if serial else None,
        variant_id=serial.variant_id if serial else None,
        product_name=product_name,
        variant_name=variant_name,
        customer_id=claim.customer_id,
        order_id=claim.order_id,
        status=claim.status,
        resolution=claim.resolution,
        issue=claim.issue,
        description=claim.description,
        cost=claim.cost,
        replacement_serial_id=claim.replacement_serial_id,
        replacement_serial_number=replacement[0].serial_number if replacement else None,
        exchanged_at=claim.exchanged_at,
        warranty_policy=claim.warranty_policy,
        warranty_until=claim.warranty_until,
        supplier_credit=claim.supplier_credit,
        supplier_credit_at=claim.supplier_credit_at,
        refund_id=claim.refund_id,
        service_ticket_id=claim.service_ticket_id,
        claimed_at=claim.claimed_at,
        decided_at=claim.decided_at,
        resolved_at=claim.resolved_at,
        events=[WarrantyClaimEventRead.model_validate(event) for event in sorted(claim.events, key=lambda row: row.created_at)],
    )


async def _warranty_claims_read(db: AsyncSession, claims: list[WarrantyClaim]) -> list[WarrantyClaimRead]:
    ids = {value for claim in claims for value in (claim.serial_id, claim.replacement_serial_id) if value}
    infos = await _serial_infos(db, ids)
    return [warranty_claim_read(claim, infos) for claim in claims]


def _warranty_event(db: AsyncSession, claim: WarrantyClaim, from_status: str | None, to_status: str, note: str | None, actor_id: UUID | None) -> None:
    # Add through the session: touching ``claim.events`` on a just-flushed instance
    # would emit a lazy load, which is illegal in the async context.
    db.add(WarrantyClaimEvent(claim_id=claim.id, from_status=from_status, to_status=to_status, note=note, actor_id=actor_id))


async def _load_warranty_claim(db: AsyncSession, claim_id: UUID, store_id: UUID) -> WarrantyClaim:
    claim = (await db.execute(select(WarrantyClaim).where(WarrantyClaim.id == claim_id, WarrantyClaim.store_id == store_id).options(selectinload(WarrantyClaim.events)).execution_options(populate_existing=True))).scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Warranty claim not found")
    return claim


# A late claim is normal - the customer walked in last week and the paperwork is
# only being keyed now. Rewriting a claim's date months afterwards is an admin
# correction, not a daily action, and it moves the warranty-cost figure between
# report periods, so the window stays deliberately short.
CLAIM_BACKDATE_DAYS = 7


def _claim_date(value: datetime | None, serial: ProductSerial, store: Store) -> datetime:
    """Resolve the claim date, reading a naive value as the store's local day.

    A date-only input (``2026-12-10``) must mean that local day, not midnight
    UTC: a store west of Greenwich would otherwise report the claim on the day
    before.
    """
    now = now_utc()
    if value is None:
        return now
    if value.tzinfo is None:
        claimed_at = value.replace(tzinfo=_store_timezone(store)).astimezone(timezone.utc)
    else:
        claimed_at = value.astimezone(timezone.utc)
    if claimed_at > now + timedelta(minutes=5):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The claim date cannot be in the future")
    if claimed_at < now - timedelta(days=CLAIM_BACKDATE_DAYS):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"A claim can be dated at most {CLAIM_BACKDATE_DAYS} days back")
    if serial.sold_at and claimed_at < as_utc(serial.sold_at):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The claim date cannot be before the unit was sold")
    return claimed_at


@router.post("/warranty-claims", response_model=WarrantyClaimRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_warranty_claim(payload: WarrantyClaimCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = warranty_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> WarrantyClaimRead:
    serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == payload.serial_id, ProductSerial.company_id == membership.company_id))).scalar_one_or_none()
    if not serial:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found")
    if serial.status != "sold":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only a sold unit can be claimed")
    order_id = await db.scalar(select(OrderItem.order_id).where(OrderItem.id == serial.order_item_id)) if serial.order_item_id else None
    customer_id = payload.customer_id
    if customer_id is None and order_id:
        customer_id = await db.scalar(select(Order.customer_id).where(Order.id == order_id))
    claimed_at = _claim_date(payload.claimed_at, serial, context.store)
    claim = WarrantyClaim(company_id=membership.company_id, store_id=context.store.id, claim_number=await next_document_number(db, store_id=context.store.id, scope="warranty", prefix="WC"), serial_id=serial.id, customer_id=customer_id, order_id=order_id, order_item_id=serial.order_item_id, status="open", issue=payload.issue.strip(), description=(payload.description or "").strip() or None, claimed_at=claimed_at, created_by=context.user.id)
    db.add(claim)
    await db.flush()
    _warranty_event(db, claim, None, "open", "Claim filed", context.user.id)
    if payload.claimed_at is not None:
        # A backdated claim moves the warranty-cost figure between report periods,
        # so the change is recorded even though no money moves.
        await log_audit(db, membership, context.store.id, "warranty_claim_backdated", "warranty_claim", claim.id, {"claim_number": claim.claim_number, "claimed_at": claimed_at.isoformat()}, context.user)
    claim_id = claim.id
    await db.commit()
    return (await _warranty_claims_read(db, [await _load_warranty_claim(db, claim_id, context.store.id)]))[0]


@router.get("/warranty-claims", response_model=list[WarrantyClaimRead], tags=["catalog"])
async def list_warranty_claims(context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[WarrantyClaimRead]:
    claims = (await db.execute(select(WarrantyClaim).where(WarrantyClaim.store_id == context.store.id).options(selectinload(WarrantyClaim.events)).order_by(WarrantyClaim.claimed_at.desc()))).scalars().all()
    return await _warranty_claims_read(db, list(claims))


@router.get("/warranty-claims/{claim_id}", response_model=WarrantyClaimRead, tags=["catalog"])
async def get_warranty_claim(claim_id: UUID, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> WarrantyClaimRead:
    claim = await _load_warranty_claim(db, claim_id, context.store.id)
    return (await _warranty_claims_read(db, [claim]))[0]


@router.post("/warranty-claims/{claim_id}/decide", response_model=WarrantyClaimRead, tags=["catalog"])
async def decide_warranty_claim(claim_id: UUID, payload: WarrantyClaimDecideRequest, context: StoreContext = Depends(get_store_context), membership: Membership = warranty_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> WarrantyClaimRead:
    claim = await _load_warranty_claim(db, claim_id, context.store.id)
    if claim.status != "open":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Claim is not open")
    claim.decided_at = utcnow()
    claim.decided_by = context.user.id
    if payload.approve:
        claim.status = "approved"
        claim.resolution = payload.resolution or "repair"
        _warranty_event(db, claim, "open", "approved", payload.note or f"Approved ({claim.resolution})", context.user.id)
    else:
        claim.status = "denied"
        claim.resolution = "deny"
        claim.resolved_at = utcnow()
        _warranty_event(db, claim, "open", "denied", payload.note or "Denied", context.user.id)
    claim_id = claim.id
    await db.commit()
    return (await _warranty_claims_read(db, [await _load_warranty_claim(db, claim_id, context.store.id)]))[0]


@router.post("/warranty-claims/{claim_id}/resolve", response_model=WarrantyClaimRead, tags=["catalog"])
async def resolve_warranty_claim(claim_id: UUID, payload: WarrantyClaimResolveRequest, context: StoreContext = Depends(get_store_context), membership: Membership = warranty_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> WarrantyClaimRead:
    claim = await _load_warranty_claim(db, claim_id, context.store.id)
    if claim.status not in ("open", "approved"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Claim is not open for resolution")
    previous = claim.status
    resolved_at = utcnow()
    original = (await db.execute(select(ProductSerial).where(ProductSerial.id == claim.serial_id).with_for_update())).scalar_one_or_none()
    if original is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="The claimed unit no longer exists")
    # Any resolution that moves units is recorded with the swap date, so the
    # warranty document and the report period both describe the real event.
    exchanged_at = as_utc(payload.exchanged_at)
    if payload.exchanged_at is not None:
        if exchanged_at > now_utc() + timedelta(minutes=5):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The exchange date cannot be in the future")
        if original.sold_at and exchanged_at < original.sold_at:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The exchange cannot predate the original sale")

    if payload.resolution == "repair":
        ticket = SerialServiceTicket(company_id=claim.company_id, serial_id=claim.serial_id, store_id=context.store.id, ticket_type="repair", status="resolved", summary=claim.issue[:180], description=payload.note, cost=payload.cost, created_by=context.user.id, resolved_at=resolved_at)
        db.add(ticket)
        await db.flush()
        claim.service_ticket_id = ticket.id
        claim.cost = payload.cost
        claim.status = "repaired"
        note = payload.note or "Resolved: repair"
    elif payload.resolution == "replace":
        replacement, policy = await _consume_replacement_unit(db, claim, original, payload, store_id=context.store.id, user_id=context.user.id, exchanged_at=exchanged_at)
        claim.replacement_serial_id = replacement.id
        claim.exchanged_at = exchanged_at
        claim.warranty_policy = policy
        claim.warranty_until = replacement.customer_warranty_until
        # The shop bears the replacement machine's cost unless a supplier credit
        # or an explicit override says otherwise.
        claim.cost = payload.cost if payload.cost is not None else replacement.cost_price
        claim.status = "replaced"
        note = payload.note or f"Resolved: replaced with {replacement.serial_number} ({policy.replace('_', ' ')})"
    elif payload.resolution == "refund":
        if payload.refund_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Record the refund on the order first, then link it to the claim")
        refund = (await db.execute(select(Refund).where(Refund.id == payload.refund_id, Refund.store_id == context.store.id))).scalar_one_or_none()
        if refund is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Refund not found")
        if claim.order_id and refund.order_id != claim.order_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That refund belongs to a different order")
        claim.refund_id = refund.id
        claim.cost = payload.cost
        claim.status = "refunded"
        note = payload.note or "Resolved: refunded"
    elif payload.resolution == "deny":
        claim.cost = None
        claim.status = "denied"
        note = payload.note or "Denied"
    else:  # pragma: no cover - the schema limits the values
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported resolution")
    claim.resolution = payload.resolution
    claim.resolved_at = resolved_at
    _warranty_event(db, claim, previous, claim.status, note, context.user.id)
    claim_id = claim.id
    await db.commit()
    return (await _warranty_claims_read(db, [await _load_warranty_claim(db, claim_id, context.store.id)]))[0]


async def _consume_replacement_unit(db: AsyncSession, claim: WarrantyClaim, original: ProductSerial, payload: WarrantyClaimResolveRequest, *, store_id: UUID, user_id: UUID, exchanged_at: datetime) -> tuple[ProductSerial, str]:
    """Turn an in-stock unit into the customer's replacement.

    The replacement is never a new serial number typed by hand: it must already
    exist in stock as the same product and variant, so the shelf count, the
    purchase cost and the supplier trail all stay true. The returned unit is
    parked in a non-sellable bucket and the claim keeps the pairing.
    """
    if payload.replacement_serial_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose the replacement unit from stock")
    replacement = (await db.execute(select(ProductSerial).where(ProductSerial.id == payload.replacement_serial_id, ProductSerial.company_id == claim.company_id).with_for_update())).scalar_one_or_none()
    if replacement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Replacement unit not found")
    if replacement.id == original.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A unit cannot replace itself")
    if replacement.product_id != original.product_id or replacement.variant_id != original.variant_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The replacement must be the same product and variant as the claimed unit")
    if replacement.status != "in_stock":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That unit is no longer in stock")
    if replacement.store_id not in (None, store_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That unit belongs to another store")
    product = (await db.execute(select(Product).where(Product.id == replacement.product_id))).scalar_one_or_none()
    if product is None:  # pragma: no cover - the FK guarantees the product
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The replacement unit's product no longer exists")

    policy = payload.warranty_policy or "carry_over"
    if policy == "reset":
        months = payload.warranty_months or replacement.customer_warranty_months or original.customer_warranty_months
        if not months:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a warranty term in months for the reset replacement")
        anchor_at = exchanged_at
        until = add_months(anchor_at, months)
    else:
        months = original.customer_warranty_months
        anchor_at = original.warranty_anchor_at or original.sold_at or exchanged_at
        until = original.customer_warranty_until
        if until is None and months:
            until = add_months(anchor_at, months)
        if until is not None and until <= exchanged_at:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The original warranty has already expired; resolve as a reset replacement or a refund instead")

    # The machine leaves the shelf: draw the balance down and record why.
    await adjust_serial_stock(db, replacement.store_id or store_id, product, replacement.variant_id, -1, "warranty_replacement", "warranty_out", user_id, unit_cost=replacement.cost_price)
    replacement.status = "sold"
    # The customer's ownership continues from the original purchase: the swap is
    # not a second sale and must not restart the clock by itself.
    replacement.sold_at = original.sold_at or exchanged_at
    replacement.order_item_id = original.order_item_id
    replacement.customer_warranty_months = months
    replacement.warranty_anchor_at = anchor_at
    replacement.customer_warranty_until = until

    # The returned unit comes back to the shop, never to the sellable shelf.
    original.status = payload.returned_unit_status
    original.sold_at = None
    original.warranty_anchor_at = None
    original.customer_warranty_until = None
    # Its original cost was expensed at the first sale, so it re-enters the books
    # at zero: the next sale's cost of goods is only the refurbishment capitalised
    # onto it. Leaving the old cost_price would count the same unit twice.
    original.cost_price = Decimal("0.00")
    original.refurb_cost = None
    return replacement, policy


@router.post("/warranty-claims/{claim_id}/supplier-credit", response_model=WarrantyClaimRead, tags=["catalog"])
async def record_warranty_supplier_credit(claim_id: UUID, payload: WarrantyClaimSupplierCreditRequest, context: StoreContext = Depends(get_store_context), membership: Membership = warranty_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> WarrantyClaimRead:
    """Record what the supplier reimbursed for a resolved claim.

    The claim's cost stays the gross expense on the day it was resolved; the
    credit is recognised on the day it was received, so the profit and loss
    shows the net warranty cost the shop actually bore without rewriting a
    closed period.
    """
    claim = await _load_warranty_claim(db, claim_id, context.store.id)
    if claim.status in ("open", "approved", "denied"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Record the supplier credit after the claim is resolved")
    received_at = as_utc(payload.received_at)
    if payload.received_at is not None:
        if received_at > now_utc() + timedelta(minutes=5):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The credit date cannot be in the future")
        if received_at < now_utc() - timedelta(days=CLAIM_BACKDATE_DAYS):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"A supplier credit can be dated at most {CLAIM_BACKDATE_DAYS} days back")
    previous_credit = claim.supplier_credit
    claim.supplier_credit = payload.amount
    claim.supplier_credit_at = received_at if payload.amount > 0 else None
    _warranty_event(db, claim, claim.status, claim.status, payload.note or f"Supplier credit {payload.amount}", context.user.id)
    await log_audit(
        db,
        membership,
        context.store.id,
        "warranty_supplier_credit",
        "warranty_claim",
        claim.id,
        {"claim_number": claim.claim_number, "previous": str(previous_credit) if previous_credit is not None else None, "amount": str(payload.amount), "received_at": claim.supplier_credit_at.isoformat() if claim.supplier_credit_at else None},
        context.user,
    )
    claim_id = claim.id
    await db.commit()
    return (await _warranty_claims_read(db, [await _load_warranty_claim(db, claim_id, context.store.id)]))[0]


# --- Repair orders (docs/repair-order-plan.md) -------------------------------

_REPAIR_ACTIVE_STATUSES = ("intake", "quoted", "approved", "in_progress", "ready")
_REPAIR_LINE_EDITABLE = ("intake", "quoted")


def _repair_event(db: AsyncSession, order: RepairOrder, from_status: str | None, to_status: str, note: str | None, actor_id: UUID | None) -> None:
    db.add(RepairOrderEvent(repair_order_id=order.id, from_status=from_status, to_status=to_status, note=note, actor_id=actor_id))


def _repair_line_read(line: RepairOrderLine) -> RepairOrderLineRead:
    return RepairOrderLineRead(
        id=line.id,
        kind=line.kind,
        description=line.description,
        quantity=line.quantity,
        unit_price=line.unit_price,
        line_total=(Decimal(str(line.unit_price)) * Decimal(str(line.quantity))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        product_id=line.product_id,
        variant_id=line.variant_id,
        serial_number=line.serial_number,
        unit_cost=line.unit_cost,
        stock_consumed=line.stock_consumed,
    )


def repair_order_read(order: RepairOrder, customer_name: str | None = None) -> RepairOrderRead:
    return RepairOrderRead(
        id=order.id,
        store_id=order.store_id,
        job_number=order.job_number,
        customer_id=order.customer_id,
        customer_name=customer_name,
        serial_id=order.serial_id,
        serial_number=order.serial_number,
        imei=order.imei,
        device_description=order.device_description,
        accessories=list(order.accessories or []),
        issue=order.issue,
        diagnosis=order.diagnosis,
        status=order.status,
        technician_id=order.technician_id,
        quote_total=order.quote_total,
        approved_at=order.approved_at,
        promised_at=order.promised_at,
        order_id=order.order_id,
        warranty_claim_id=order.warranty_claim_id,
        service_ticket_id=order.service_ticket_id,
        received_at=order.received_at,
        completed_at=order.completed_at,
        collected_at=order.collected_at,
        created_at=order.created_at,
        lines=[_repair_line_read(line) for line in order.lines],
        events=[RepairOrderEventRead.model_validate(event) for event in order.events],
    )


async def _load_repair_order(db: AsyncSession, order_id: UUID, store_id: UUID, *, for_update: bool = False) -> RepairOrder:
    statement = (
        select(RepairOrder)
        .where(RepairOrder.id == order_id, RepairOrder.store_id == store_id)
        .options(selectinload(RepairOrder.lines), selectinload(RepairOrder.events))
        .execution_options(populate_existing=True)
    )
    if for_update:
        statement = statement.with_for_update()
    order = (await db.execute(statement)).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repair order not found")
    return order


async def _repair_customer_name(db: AsyncSession, customer_id: UUID | None) -> str | None:
    if not customer_id:
        return None
    return await db.scalar(select(Customer.name).where(Customer.id == customer_id))


async def _repair_quote_total(db: AsyncSession, order_id: UUID) -> Decimal:
    rows = (await db.execute(select(RepairOrderLine.quantity, RepairOrderLine.unit_price).where(RepairOrderLine.repair_order_id == order_id))).all()
    total = sum((Decimal(str(quantity)) * Decimal(str(price)) for quantity, price in rows), Decimal("0.00"))
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _repair_read(db: AsyncSession, order_id: UUID, store_id: UUID) -> RepairOrderRead:
    loaded = await _load_repair_order(db, order_id, store_id)
    return repair_order_read(loaded, await _repair_customer_name(db, loaded.customer_id))


async def _repair_transition(db: AsyncSession, order: RepairOrder, *, from_statuses: tuple[str, ...], to_status: str, note: str | None, actor_id: UUID, detail: str) -> None:
    if order.status not in from_statuses:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot {detail} while the repair order is {order.status}")
    previous = order.status
    order.status = to_status
    _repair_event(db, order, previous, to_status, note, actor_id)


async def _repair_quote_requests(db: AsyncSession, company_id: UUID, repair_order_id: UUID) -> list[ApprovalRequest]:
    """Pending repair_quote approval requests for one job, newest first."""
    rows = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.company_id == company_id, ApprovalRequest.action == "repair_quote", ApprovalRequest.status == "pending").order_by(ApprovalRequest.created_at.desc()))).scalars().all()
    return [row for row in rows if str((row.payload or {}).get("repair_order_id")) == str(repair_order_id)]


async def _expire_repair_quote_requests(db: AsyncSession, company_id: UUID, repair_order_id: UUID, reason: str) -> None:
    """Close pending repair_quote approvals when the quote changes or the job leaves quoted."""
    now = now_utc()
    for row in await _repair_quote_requests(db, company_id, repair_order_id):
        row.status = "expired"
        row.decided_at = now
        row.decision_reason = reason[:255]


@router.post("/repair-orders", response_model=RepairOrderRead, status_code=status.HTTP_201_CREATED, tags=["repairs"])
async def create_repair_order(payload: RepairOrderCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    if payload.customer_id:
        customer = await db.scalar(select(Customer.id).where(Customer.id == payload.customer_id, Customer.company_id == membership.company_id))
        if not customer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    serial_number = (payload.serial_number or "").strip() or None
    imei = (payload.imei or "").strip() or None
    if payload.serial_id:
        serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == payload.serial_id, ProductSerial.company_id == membership.company_id))).scalar_one_or_none()
        if not serial:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found")
        serial_number = serial.serial_number
        imei = imei or serial.imei
    order = RepairOrder(
        company_id=membership.company_id,
        store_id=context.store.id,
        job_number=await next_document_number(db, store_id=context.store.id, scope="repair", prefix="RO"),
        customer_id=payload.customer_id,
        serial_id=payload.serial_id,
        serial_number=serial_number,
        imei=imei,
        device_description=payload.device_description.strip(),
        accessories=[str(item).strip() for item in payload.accessories if str(item).strip()] or None,
        issue=payload.issue.strip(),
        status="intake",
        public_token=secrets.token_urlsafe(24),
        technician_id=payload.technician_id,
        promised_at=as_utc(payload.promised_at) if payload.promised_at else None,
        created_by=context.user.id,
    )
    db.add(order)
    await db.flush()
    _repair_event(db, order, None, "intake", "Job created", context.user.id)
    order_id = order.id
    await db.commit()
    return await _repair_read(db, order_id, context.store.id)


@router.get("/repair-orders", response_model=list[RepairOrderRead], tags=["repairs"])
async def list_repair_orders(context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), status_filter: str | None = Query(default=None, alias="status"), limit: int = Query(default=200, ge=1, le=500)) -> list[RepairOrderRead]:
    statement = select(RepairOrder).where(RepairOrder.store_id == context.store.id).order_by(RepairOrder.created_at.desc()).limit(limit)
    if status_filter:
        statement = statement.where(RepairOrder.status == status_filter)
    orders = (await db.execute(statement)).scalars().unique().all()
    customer_ids = {order.customer_id for order in orders if order.customer_id}
    names = dict((await db.execute(select(Customer.id, Customer.name).where(Customer.id.in_(customer_ids)))).all()) if customer_ids else {}
    return [repair_order_read(order, names.get(order.customer_id)) for order in orders]


@router.get("/repair-orders/{repair_order_id}", response_model=RepairOrderRead, tags=["repairs"])
async def get_repair_order(repair_order_id: UUID, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    return await _repair_read(db, repair_order_id, context.store.id)


@router.patch("/repair-orders/{repair_order_id}", response_model=RepairOrderRead, tags=["repairs"])
async def update_repair_order(repair_order_id: UUID, payload: RepairOrderUpdateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status not in _REPAIR_ACTIVE_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A finished repair order cannot be edited")
    if payload.device_description is not None:
        order.device_description = payload.device_description.strip()
    if payload.issue is not None:
        order.issue = payload.issue.strip()
    if payload.diagnosis is not None:
        order.diagnosis = payload.diagnosis.strip() or None
    if payload.accessories is not None:
        order.accessories = [str(item).strip() for item in payload.accessories if str(item).strip()] or None
    if payload.technician_id is not None:
        order.technician_id = payload.technician_id or None
    if payload.promised_at is not None:
        order.promised_at = as_utc(payload.promised_at)
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/lines", response_model=RepairOrderRead, status_code=status.HTTP_201_CREATED, tags=["repairs"])
async def add_repair_order_line(repair_order_id: UUID, payload: RepairOrderLineCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status not in _REPAIR_LINE_EDITABLE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quote lines can only be changed before the customer approves")
    serial_number: str | None = None
    if payload.kind == "part":
        if payload.product_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A part line needs a product")
        product = (await db.execute(select(Product).where(Product.id == payload.product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        if payload.variant_id:
            variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == payload.variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
            if not variant:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
        wanted = (payload.serial_number or "").strip() or None
        if product.track_serials:
            # A serialised part is one exact stock unit, validated when quoted and
            # sold by the invoice at collect.
            if Decimal(str(payload.quantity)) != Decimal("1"):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A serialised part must be one unit per line")
            if not wanted:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter the serial number of the part unit")
            serial = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == membership.company_id, ProductSerial.product_id == product.id, ProductSerial.serial_number == wanted))).scalar_one_or_none()
            if not serial:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found for this product")
            if serial.status != "in_stock":
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That part unit is not in stock")
            if serial.store_id not in (None, context.store.id):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That part unit belongs to another store")
            if payload.variant_id and serial.variant_id not in (None, payload.variant_id):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That serial does not match the variant")
            busy = await db.scalar(
                select(func.count())
                .select_from(RepairOrderLine)
                .join(RepairOrder, RepairOrder.id == RepairOrderLine.repair_order_id)
                .where(
                    RepairOrder.company_id == membership.company_id,
                    RepairOrderLine.serial_number == wanted,
                    RepairOrderLine.kind == "part",
                    RepairOrder.status.in_(_REPAIR_ACTIVE_STATUSES),
                    RepairOrder.id != order.id,
                )
            )
            if busy:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That serial is already on another open repair order")
            serial_number = wanted
        elif wanted:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This product does not track serials")
    line = RepairOrderLine(
        company_id=membership.company_id,
        repair_order_id=order.id,
        kind=payload.kind,
        description=payload.description.strip(),
        quantity=payload.quantity,
        unit_price=payload.unit_price,
        product_id=payload.product_id if payload.kind == "part" else None,
        variant_id=payload.variant_id if payload.kind == "part" else None,
        serial_number=serial_number,
    )
    db.add(line)
    await db.flush()
    if order.status == "quoted":
        order.quote_total = await _repair_quote_total(db, order.id)
        await _expire_repair_quote_requests(db, membership.company_id, order.id, "Quote total changed")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.delete("/repair-orders/{repair_order_id}/lines/{line_id}", response_model=RepairOrderRead, tags=["repairs"])
async def remove_repair_order_line(repair_order_id: UUID, line_id: UUID, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status not in _REPAIR_LINE_EDITABLE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Quote lines can only be changed before the customer approves")
    line = (await db.execute(select(RepairOrderLine).where(RepairOrderLine.id == line_id, RepairOrderLine.repair_order_id == order.id, RepairOrderLine.company_id == membership.company_id))).scalar_one_or_none()
    if not line:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Line not found")
    await db.delete(line)
    await db.flush()
    if order.status == "quoted":
        order.quote_total = await _repair_quote_total(db, order.id)
        await _expire_repair_quote_requests(db, membership.company_id, order.id, "Quote total changed")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/quote", response_model=RepairOrderRead, tags=["repairs"])
async def quote_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    total = await _repair_quote_total(db, order.id)
    if total <= 0 and not order.lines:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Add at least one quote line before submitting the quote")
    order.quote_total = total
    await _repair_transition(db, order, from_statuses=("intake", "quoted"), to_status="quoted", note=(payload.note if payload else None) or "Quote submitted", actor_id=context.user.id, detail="submit the quote")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/approve", response_model=RepairOrderRead, tags=["repairs"])
async def approve_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_collect_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status != "quoted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Cannot approve the quote while the repair order is {order.status}")
    total = order.quote_total if order.quote_total is not None else await _repair_quote_total(db, order.id)
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get("repair_quote")
    gate = approval_gate(rule, total) if policy.enabled else "allow"
    note = (payload.note if payload else None) or "Customer approved the quote"
    if gate == "request":
        is_approver = rule is not None and membership.role in rule.approvers
        if not (is_approver and not (policy.maker_checker and membership.role != "owner")):
            # One open request per quote: clicking Approve again while the manager
            # has not decided reuses it instead of spamming the approvals queue.
            existing = None
            now = now_utc()
            for row in await _repair_quote_requests(db, membership.company_id, order.id):
                if row.expires_at and row.expires_at < now:
                    row.status = "expired"
                    row.decided_at = now
                elif Decimal(str(row.amount if row.amount is not None else "0")) == total:
                    existing = existing or row
                else:
                    row.status = "expired"
                    row.decided_at = now
                    row.decision_reason = "Quote total changed"
            if existing is not None:
                await db.commit()
                await db.refresh(existing)
                return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={"status": "pending_approval", "approval_request": ApprovalRequestRead.model_validate(existing).model_dump(mode="json")})
            return await _pending_approval_response(db, membership, store_id=context.store.id, action="repair_quote", amount=total, payload={"repair_order_id": str(order.id), "note": note}, user=context.user, reason=f"{order.job_number} · {order.device_description}")
    await _repair_transition(db, order, from_statuses=("quoted",), to_status="approved", note=note, actor_id=context.user.id, detail="approve the quote")
    order.approved_at = utcnow()
    order.approved_by = context.user.id
    if gate == "review":
        await log_audit(db, membership, context.store.id, "repair_quote_reviewed", "repair_order", order.id, {"job_number": order.job_number, "amount": str(total), "mode": "review"}, context.user)
        await notify_company_managers(db, membership.company_id, context.store.id, "repair_quote_review", f"Repair quote flagged: {order.job_number}", f"{total} approved by {context.user.full_name}")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/decline", response_model=RepairOrderRead, tags=["repairs"])
async def decline_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_collect_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    await _repair_transition(db, order, from_statuses=("quoted",), to_status="declined", note=(payload.note if payload else None) or "Customer declined the quote", actor_id=context.user.id, detail="decline the quote")
    await _expire_repair_quote_requests(db, membership.company_id, order.id, "Quote declined")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


async def _hold_repair_parts(db: AsyncSession, order: RepairOrder, store_id: UUID, user_id: UUID) -> None:
    """Reserve every part line's stock when the repair starts.

    Non-serial stock comes off its balance with a repair_reservation movement and
    serial units flip to reserved, so neither another repair nor the till can take
    a quoted part while the work is open. The hold is released before the invoice
    at collect (or on cancel), keeping the sale the movement that finally draws it.
    """
    lines = [line for line in order.lines if line.kind == "part" and line.product_id and not line.stock_reserved]
    if not lines:
        return
    products = {product.id: product for product in (await db.execute(select(Product).where(Product.id.in_({line.product_id for line in lines})))).scalars().all()}
    needed: dict[tuple[UUID, UUID | None], Decimal] = {}
    held_ids: set[UUID] = set()
    for line in lines:
        product = products.get(line.product_id)
        if product is None:
            continue
        if product.track_serials:
            if not line.serial_number:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A serialised part line is missing its serial number; remove it and add the unit again")
            serial = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == order.company_id, ProductSerial.product_id == product.id, ProductSerial.serial_number == line.serial_number).with_for_update())).scalar_one_or_none()
            if serial is None or serial.status != "in_stock":
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"The part unit {line.serial_number} is no longer in stock")
            serial.status = "reserved"
            held_ids.add(line.id)
        elif product.track_inventory:
            key = (product.id, line.variant_id)
            needed[key] = needed.get(key, Decimal("0")) + Decimal(str(line.quantity))
            held_ids.add(line.id)
    for (product_id, variant_id), quantity in needed.items():
        product = products[product_id]
        if variant_id:
            balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
        else:
            balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product_id).with_for_update())).scalar_one_or_none()
        if balance is None or balance.on_hand < quantity:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Not enough stock for {product.name} to start this repair")
        balance.on_hand -= quantity
        db.add(StockMovement(store_id=store_id, product_id=product_id, variant_id=variant_id, quantity=-quantity, movement_type="repair_reservation", reason="repair_order_reserved", reference_id=order.job_number, created_by=user_id))
    for line in lines:
        if line.id in held_ids:
            line.stock_reserved = True


async def _release_repair_parts(db: AsyncSession, order: RepairOrder, store_id: UUID, user_id: UUID, *, reason: str) -> None:
    """Put back any part stock held at start, before collecting or cancelling."""
    lines = [line for line in order.lines if line.kind == "part" and line.stock_reserved]
    if not lines:
        return
    product_ids = {line.product_id for line in lines if line.product_id}
    products = {product.id: product for product in (await db.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all()} if product_ids else {}
    for line in lines:
        product = products.get(line.product_id) if line.product_id else None
        if product is not None and product.track_serials and line.serial_number:
            serial = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == order.company_id, ProductSerial.product_id == product.id, ProductSerial.serial_number == line.serial_number).with_for_update())).scalar_one_or_none()
            if serial is not None and serial.status == "reserved":
                serial.status = "in_stock"
        elif product is not None and product.track_inventory:
            quantity = Decimal(str(line.quantity))
            if line.variant_id:
                balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id == line.variant_id).with_for_update())).scalar_one_or_none()
                if balance is None:
                    balance = VariantInventoryBalance(store_id=store_id, variant_id=line.variant_id, on_hand=Decimal("0"), reorder_point=10)
                    db.add(balance)
                    await db.flush()
            else:
                balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product.id).with_for_update())).scalar_one_or_none()
                if balance is None:
                    balance = InventoryBalance(store_id=store_id, product_id=product.id, on_hand=Decimal("0"), reorder_point=10)
                    db.add(balance)
                    await db.flush()
            balance.on_hand += quantity
            db.add(StockMovement(store_id=store_id, product_id=product.id, variant_id=line.variant_id, quantity=quantity, movement_type="repair_reservation_release", reason=reason, reference_id=order.job_number, created_by=user_id))
        line.stock_reserved = False


@router.post("/repair-orders/{repair_order_id}/start", response_model=RepairOrderRead, tags=["repairs"])
async def start_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    await _repair_transition(db, order, from_statuses=("approved",), to_status="in_progress", note=(payload.note if payload else None) or "Repair started", actor_id=context.user.id, detail="start the repair")
    await _hold_repair_parts(db, order, context.store.id, context.user.id)
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/ready", response_model=RepairOrderRead, tags=["repairs"])
async def ready_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    await _repair_transition(db, order, from_statuses=("in_progress",), to_status="ready", note=(payload.note if payload else None) or "Repair ready for collection", actor_id=context.user.id, detail="mark the repair ready")
    order.completed_at = utcnow()
    if not order.public_token:
        order.public_token = secrets.token_urlsafe(24)
    customer = await db.get(Customer, order.customer_id) if order.customer_id else None
    job_number = order.job_number
    device_description = order.device_description
    status_url = f"{settings.frontend_url.rstrip('/')}/repair/{order.public_token}"
    await db.commit()
    # Best-effort customer notice; a mail failure never undoes the status change.
    if customer and customer.email:
        try:
            if await queue_repair_ready(
                db,
                context.store,
                recipient=customer.email,
                customer_name=customer.name,
                job_number=job_number,
                device_description=device_description,
                status_url=status_url,
            ):
                await db.commit()
        except Exception:
            await db.rollback()
            logging.getLogger(__name__).exception("Could not queue the repair-ready email")
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/collect", response_model=RepairOrderRead, tags=["repairs"])
async def collect_repair_order(repair_order_id: UUID, payload: RepairOrderCollectRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_collect_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    """Invoice a finished repair at the approved quote and take payment.

    The invoice is an ordinary sale, so tax, tenders, stock draw, frozen cost and
    the shift drawer work unchanged. Each quote line keeps its approved price;
    labour and fee lines are billed through the configured service product.
    """
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status != "ready":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only a ready repair can be collected")
    if order.order_id:
        linked_invoice = await db.get(Order, order.order_id)
        if linked_invoice is not None:
            if linked_invoice.status == "payment_pending":
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Invoice {linked_invoice.order_number} is awaiting payment; cancel it in Orders to collect another way")
            if linked_invoice.status == "paid":
                # The payment settled without the job being flipped (e.g. linked late).
                order.collected_at = linked_invoice.paid_at or utcnow()
                order.status = "collected"
                for line in order.lines:
                    if line.kind == "part":
                        line.stock_consumed = True
                _repair_event(db, order, "ready", "collected", f"Collected \u00b7 invoice {linked_invoice.order_number}", context.user.id)
                await db.commit()
                return await _repair_read(db, repair_order_id, context.store.id)
    if not order.lines:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The repair has no lines to invoice")
    preferences = dict(context.store.preferences or {})
    needs_labour = any(line.kind != "part" for line in order.lines)
    labour_product = None
    if needs_labour:
        labour_reference = (payload.labour_product_id if payload else None) or preferences.get("repair_service_product_id")
        try:
            labour_product_id = UUID(str(labour_reference))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose the service product that bills repair labour") from exc
        labour_product = (await db.execute(select(Product).where(Product.id == labour_product_id, Product.company_id == membership.company_id, Product.is_active.is_(True)))).scalar_one_or_none()
        if not labour_product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repair labour product not found")
        if labour_product.track_inventory or labour_product.track_serials:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The repair labour product must be a service product with inventory tracking off")
        if preferences.get("repair_service_product_id") != str(labour_product.id):
            preferences["repair_service_product_id"] = str(labour_product.id)
            context.store.preferences = preferences
    part_ids = {line.product_id for line in order.lines if line.kind == "part" and line.product_id}
    serial_tracked_ids: set[UUID] = set()
    if part_ids:
        serial_tracked_ids = set((await db.execute(select(Product.id).where(Product.id.in_(part_ids), Product.track_serials.is_(True)))).scalars().all())
    grouped: dict[tuple[UUID, UUID | None], dict] = {}
    for line in order.lines:
        product_id = line.product_id if line.kind == "part" else labour_product.id
        if product_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A part line is missing its product")
        variant_id = line.variant_id if line.kind == "part" else None
        entry = grouped.setdefault((product_id, variant_id), {"quantity": Decimal("0"), "amount": Decimal("0"), "serials": []})
        quantity = Decimal(str(line.quantity))
        entry["quantity"] += quantity
        entry["amount"] += quantity * Decimal(str(line.unit_price))
        if line.kind == "part" and product_id in serial_tracked_ids:
            if not line.serial_number:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A serialised part line is missing its serial number; remove it and add the unit again")
            if quantity != Decimal("1"):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A serialised part must be one unit per line")
            entry["serials"].append(line.serial_number)
    sale_items: list[OrderItemRequest] = []
    for (product_id, variant_id), entry in grouped.items():
        if entry["quantity"] <= 0:
            continue
        if product_id in serial_tracked_ids and len(entry["serials"]) != int(entry["quantity"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A serialised part line is missing its serial number; remove it and add the unit again")
        unit_price = (entry["amount"] / entry["quantity"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        sale_items.append(OrderItemRequest(product_id=product_id, variant_id=variant_id, quantity=entry["quantity"], unit_price=unit_price, serial_numbers=entry["serials"]))
    if not sale_items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The repair has no billable lines")
    # Hand back any parts held at start so the invoice below draws them itself.
    await _release_repair_parts(db, order, context.store.id, context.user.id, reason="repair_order_collected")
    await db.flush()
    invoice = await create_order(
        payload=OrderCreateRequest(items=sale_items, payment_method=payload.payment_method if payload else "cash", customer_id=order.customer_id),
        context=context,
        _sales=membership,
        db=db,
    )
    if not isinstance(invoice, OrderRead):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The repair invoice could not be created")
    # create_order commits its own transaction, so reload the job before linking.
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This repair was already collected")
    order.order_id = invoice.id
    if invoice.status == "paid":
        order.collected_at = utcnow()
        order.status = "collected"
        for line in order.lines:
            if line.kind == "part":
                line.stock_consumed = True
        _repair_event(db, order, "ready", "collected", (payload.note if payload else None) or f"Collected · invoice {invoice.order_number}", context.user.id)
    else:
        # Asynchronous payment (KHQR): the invoice is linked now and complete_order
        # marks the job collected the moment the payment settles.
        _repair_event(db, order, "ready", "ready", (payload.note if payload else None) or f"QR payment requested · invoice {invoice.order_number}", context.user.id)
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


@router.post("/repair-orders/{repair_order_id}/cancel", response_model=RepairOrderRead, tags=["repairs"])
async def cancel_repair_order(repair_order_id: UUID, payload: RepairOrderActionRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = repair_manage_roles, db: AsyncSession = Depends(get_db)) -> RepairOrderRead:
    order = await _load_repair_order(db, repair_order_id, context.store.id, for_update=True)
    if order.order_id:
        linked_invoice = await db.get(Order, order.order_id)
        if linked_invoice is not None and linked_invoice.status == "payment_pending":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Invoice {linked_invoice.order_number} is awaiting payment; cancel it in Orders before cancelling this repair")
    await _release_repair_parts(db, order, context.store.id, context.user.id, reason="repair_order_cancelled")
    await _repair_transition(db, order, from_statuses=_REPAIR_ACTIVE_STATUSES, to_status="cancelled", note=(payload.note if payload else None) or "Job cancelled", actor_id=context.user.id, detail="cancel the repair")
    await _expire_repair_quote_requests(db, membership.company_id, order.id, "Job cancelled")
    await db.commit()
    return await _repair_read(db, repair_order_id, context.store.id)


async def _public_merchant_payment_context(db: AsyncSession, store: Store, currency: str = "USD") -> tuple[str | None, str | None, str]:
    """Resolve the ChmabaPay link/store for one currency, or (None, None, 'none').

    The store's own link wins; the company link is the fallback for that *same*
    currency. A currency the merchant has no link for resolves to 'none' rather
    than borrowing the other currency's link - which would take dollars for a riel
    price.
    """
    currency = (currency or "USD").upper()
    link, store_ref = _active_link_for(store, currency)
    scope = "store"
    if not link:
        company = await get_company(db, store.company_id)
        link, store_ref = _active_link_for(company, currency)
        scope = "company"
    if not link:
        return None, None, "none"
    return link, store_ref, scope


async def _resolve_public_store(db: AsyncSession, token: str) -> tuple[Store | None, DiningTable | None]:
    store = (await db.execute(select(Store).where(Store.public_order_token == token, Store.public_order_enabled.is_(True), Store.is_active.is_(True)))).scalar_one_or_none()
    if store is not None:
        return store, None
    table = (await db.execute(select(DiningTable).where(DiningTable.qr_token == token))).scalar_one_or_none()
    if table is None:
        return None, None
    store = (await db.execute(select(Store).where(Store.id == table.store_id, Store.public_order_enabled.is_(True), Store.is_active.is_(True)))).scalar_one_or_none()
    return store, table


def _public_product_fields(product: Product, display: dict, serials: list[str] | None = None) -> dict:
    """The product fields this store chose to publish, as PublicMenuItem kwargs.

    Returns nothing when the shop has not opted in, so the shape of the public
    payload is decided in one place instead of at every call site. Availability,
    price and name are unaffected - they have always been public.
    """
    if not display:
        return {}
    fields: dict = {}
    if display.get("sku"):
        fields["sku"] = product.sku
    if display.get("brand"):
        fields["brand"] = product.brand
    if display.get("unit"):
        fields["unit"] = product.unit
    if display.get("barcode"):
        fields["barcode"] = product.barcode
    if display.get("attributes") and product.attributes:
        fields["attributes"] = {str(key): str(value) for key, value in dict(product.attributes).items()}
    if display.get("serials") and serials:
        # Masked here rather than at the query, so the rule has exactly one home.
        fields["serials"] = [masked for masked in (mask_serial(value) for value in serials) if masked]
    return fields


async def _public_menu_payload(db: AsyncSession, store: Store, table: DiningTable | None) -> PublicMenuRead:
    """Menu plus storefront identity for a publicly reachable store.

    Shared by the tokenised legacy link and the slug-based storefront address, so
    both surfaces filter, price and flag availability identically instead of
    drifting apart.
    """
    # Carried on the response so a legacy ``/order/<token>`` link can be sent on
    # to the canonical ``/<company>/<store>`` address without a second request.
    # ``None`` until the tenant has been backfilled with a slug.
    company_slug = await db.scalar(select(Company.slug).where(Company.id == store.company_id))
    # Resolved here so the storefront never has to duplicate the preset table, and
    # so an unknown or removed preset still renders the default rather than failing.
    accent_key, accent = resolve_accent((store.storefront or {}).get("accent"))
    # Resolved server-side against the store's own hours and timezone, so every
    # visitor sees the same answer and the page needs no clock or tz library.
    is_open = store_open_state(store.storefront, store.timezone)
    # Which extra product fields this store publishes. Absent config means the
    # defaults, which are all off.
    display = dict((store.storefront or {}).get("display") or {})
    rows = (await db.execute(select(Product, Category.name).outerjoin(Category, Category.id == Product.category_id).where(Product.company_id == store.company_id, Product.is_active.is_(True)).order_by(Product.name))).all()
    balances = {balance.product_id: balance.on_hand for balance in (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store.id))).scalars().all()}
    variants_by_product: dict = {}
    variant_balances: dict = {}
    serials_by_product: dict = {}
    product_ids = [product.id for product, _ in rows]
    if product_ids:
        active_variants = (await db.execute(select(ProductVariant).where(ProductVariant.product_id.in_(product_ids), ProductVariant.is_active.is_(True)).order_by(ProductVariant.name))).scalars().all()
        variant_ids = [variant.id for variant in active_variants]
        for variant in active_variants:
            variants_by_product.setdefault(variant.product_id, []).append(variant)
        if variant_ids:
            variant_balances = {balance.variant_id: balance.on_hand for balance in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store.id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()}
        if display.get("serials"):
            # The units this store actually holds, capped: the page shows which ones
            # exist so a buyer can check a box or quote one, it is not an export.
            held_rows = (await db.execute(select(ProductSerial.product_id, ProductSerial.serial_number).where(ProductSerial.company_id == store.company_id, ProductSerial.product_id.in_(product_ids), ProductSerial.store_id == store.id, ProductSerial.status == "in_stock").order_by(ProductSerial.serial_number))).all()
            for held_product_id, serial_number in held_rows:
                held = serials_by_product.setdefault(held_product_id, [])
                if len(held) < 25:
                    held.append(serial_number)
    # Add-on groups a guest may choose, loaded once for the whole menu. Only the
    # shop's selection rule and the add-on names and prices travel; never cost or
    # stock, and never the ingredient recipe behind an add-on.
    group_ids = {product.modifier_group_id for product, _ in rows if product.modifier_group_id}
    modifier_groups_by_id: dict = {}
    if group_ids:
        group_rows = (await db.execute(select(ModifierGroup).where(ModifierGroup.id.in_(group_ids)).options(selectinload(ModifierGroup.modifiers)))).scalars().all()
        for group in group_rows:
            modifier_groups_by_id[group.id] = PublicModifierGroup(
                id=group.id,
                name=group.name,
                min_select=group.min_select,
                max_select=group.max_select,
                is_required=group.is_required,
                modifiers=[
                    PublicModifier(id=modifier.id, name=modifier.name, price_delta=modifier.price_delta)
                    for modifier in sorted(group.modifiers, key=lambda row: (row.position, row.name))
                ],
            )
    items = []
    for product, category_name in rows:
        # Public menu shows a simple availability flag, never live counts or costs.
        product_variants = variants_by_product.get(product.id, [])
        public_variants = [
            PublicMenuVariant(
                id=variant.id,
                name=variant.name,
                price=variant.price if variant.price is not None else product.price,
                available=(variant_balances.get(variant.id, Decimal("0")) > 0) if product.track_inventory else True,
            )
            for variant in product_variants
        ]
        # With sizes/options, availability is per variant; otherwise it is the product balance.
        available = any(variant.available for variant in public_variants) if public_variants else ((balances.get(product.id, Decimal("0")) > 0) if product.track_inventory else True)
        items.append(PublicMenuItem(id=product.id, name=product.name, description=product.description, image=product.image, price=product.price, category=category_name, available=available, variants=public_variants, modifier_groups=[modifier_groups_by_id[product.modifier_group_id]] if product.modifier_group_id in modifier_groups_by_id else [], **_public_product_fields(product, display, serials_by_product.get(product.id, []))))
    return PublicMenuRead(store_name=store.name, table_name=table.name if table else None, currency_code=store.currency_code, require_online_payment=bool(dict(store.preferences or {}).get("public_order_require_payment", False)), unpaid_order_expiry_minutes=int(dict(store.preferences or {}).get("unpaid_order_expiry_minutes") or 0), chat_enabled=bool(dict(store.preferences or {}).get("chat_enabled", True)), company_slug=company_slug, store_slug=store.slug, address=store.address, phone=store.phone, email=store.email, storefront=store.storefront, accent_key=accent_key, accent_brand=accent["brand"], accent_soft=accent["brand_soft"], is_open=is_open, timezone=store.timezone, items=items)


async def _resolve_public_store_by_slug(db: AsyncSession, company_slug: str, store_slug: str) -> Store | None:
    """The store a public ``/<company-slug>/<store-slug>`` address points at.

    A renamed slug still resolves: the retired value is remembered in
    ``previous_slugs`` so a link already printed or shared keeps working. The
    canonical slugs travel back on the payload, so the caller can send the
    visitor on to the address the store uses now.
    """
    live = (
        select(Store)
        .join(Company, Company.id == Store.company_id)
        .where(
            Store.public_order_enabled.is_(True),
            Store.is_active.is_(True),
            Company.is_active.is_(True),
        )
    )
    # The address as issued is tried first, so a slug that is live *and* also
    # retired elsewhere cannot shadow the store it currently belongs to.
    store = (
        await db.execute(live.where(Company.slug == company_slug, Store.slug == store_slug))
    ).scalar_one_or_none()
    if store is not None:
        return store
    # Retired address. Either segment may have been renamed (a company rename
    # moves every store's prefix, a store rename moves only its own), so each
    # side accepts its live value or a retired one. `first()` rather than
    # `scalar_one_or_none()`: if a legacy row ever carries a slug another tenant
    # also renamed away from, a duplicate must not turn the page into a 500.
    return (
        await db.execute(
            live.where(
                or_(Company.slug == company_slug, _retired_slug(Company.previous_slugs, company_slug)),
                or_(Store.slug == store_slug, _retired_slug(Store.previous_slugs, store_slug)),
            )
        )
    ).scalars().first()


@router.get("/public/order/{token}", response_model=PublicMenuRead, tags=["public"])
async def public_menu(token: str, db: AsyncSession = Depends(get_db)) -> PublicMenuRead:
    """Legacy tokenised link. Kept forever: printed QR codes point at it."""
    store, table = await _resolve_public_store(db, token)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Online ordering is not available")
    return await _public_menu_payload(db, store, table)


async def _resolve_public_table(db: AsyncSession, store: Store, code: str | None) -> DiningTable | None:
    """The table a public table code names, scoped to one store.

    The code is a capability for exactly one table. Resolving it without the
    store predicate would let a code from one business open a table page on
    another, so the scope is part of the lookup rather than a later check.
    """
    if not code:
        return None
    # Table QR ordering is part of the paid table-management capability. A
    # workspace that has never bought it (or has lapsed to Free) must not keep
    # taking dine-in orders through an old printed QR.
    entitlement = await load_entitlement(db, store.company_id)
    if not entitlement.plan.capabilities.get("table_management"):
        return None
    return (
        await db.execute(
            select(DiningTable).where(
                DiningTable.store_id == store.id,
                DiningTable.qr_token == code,
            )
        )
    ).scalar_one_or_none()


@router.get("/public/store/{company_slug}/{store_slug}", response_model=PublicMenuRead, tags=["public"])
async def public_store(
    company_slug: str,
    store_slug: str,
    table: str | None = Query(default=None, description="A dining-table QR code, when the page was opened from a table."),
    db: AsyncSession = Depends(get_db),
) -> PublicMenuRead:
    """Slug-addressed storefront — the canonical public address for a store.

    Same payload as the tokenised link, so the storefront app and the legacy page
    can never disagree about prices or availability. When a table code is present
    the payload carries the table name, and the storefront renders dine-in mode.
    """
    store = await _resolve_public_store_by_slug(db, company_slug, store_slug)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This store page is not available")
    dining_table = await _resolve_public_table(db, store, table)
    if table and dining_table is None:
        # Refused, never ignored: dropping an unknown code would turn a dine-in
        # order into a takeaway without telling anyone.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This table link is not available")
    return await _public_menu_payload(db, store, dining_table)


async def _submit_public_order(db: AsyncSession, store: Store, table: DiningTable | None, payload: PublicOrderSubmitRequest, shopper_id: UUID | None = None) -> HeldOrderRead:
    """Price, validate and create the held ticket for a public order.

    Shared by the tokenised legacy link and the slug-addressed storefront, so both
    price, validate stock and alert the merchant identically instead of drifting.
    """
    # The menu itself stays public (it is the storefront's discovery surface);
    # submitting an order is the paid step.
    await require_store_plan_feature(db, store, "online_ordering", detail="This store is not accepting online orders right now")
    product_ids = [item.product_id for item in payload.items]
    products = {product.id: product for product in (await db.execute(select(Product).where(Product.company_id == store.company_id, Product.id.in_(product_ids), Product.is_active.is_(True)))).scalars().all()}
    if len(products) != len(set(product_ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more products are not available")
    variant_ids = [item.variant_id for item in payload.items if item.variant_id]
    variants = {variant.id: variant for variant in (await db.execute(select(ProductVariant).where(ProductVariant.id.in_(variant_ids), ProductVariant.is_active.is_(True)))).scalars().all()} if variant_ids else {}
    balances = {balance.product_id: balance for balance in (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store.id, InventoryBalance.product_id.in_(product_ids)))).scalars().all()}
    variant_balances = {balance.variant_id: balance for balance in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store.id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()} if variant_ids else {}
    # Add-on prices come from the catalogue, never from the request. This endpoint
    # is unauthenticated, so a client-supplied delta would let a guest discount
    # their own order; loading the real rows also rejects an add-on that does not
    # belong to the product.
    group_ids = {product.modifier_group_id for product in products.values() if product.modifier_group_id}
    modifiers_by_group_name: dict[tuple[UUID, str], Modifier] = {}
    if group_ids:
        modifier_rows = (await db.execute(select(Modifier).where(Modifier.group_id.in_(group_ids)))).scalars().all()
        modifiers_by_group_name = {(row.group_id, row.name): row for row in modifier_rows}
    # A dine-in order is already sitting at the table: the guest expects it to reach
    # the kitchen without a cashier pressing Fire, so its lines are stamped as fired
    # the moment the ticket exists. Online pickup/delivery stays unfired - staff fire
    # it when they start working it. This is a kitchen signal only: stock, tax and
    # payment are still settled on the normal path.
    fired_at = now_utc().isoformat() if table is not None else None
    snapshot: list[dict] = []
    for requested in payload.items:
        product = products[requested.product_id]
        variant = variants.get(requested.variant_id) if requested.variant_id else None
        if requested.variant_id and (not variant or variant.product_id != product.id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Variant not available for {product.name}")
        balance = variant_balances.get(variant.id) if variant is not None else balances.get(product.id)
        if product.track_inventory and (not balance or balance.on_hand < requested.quantity):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {product.name}")
        base_price = variant.price if (variant and variant.price is not None) else product.price
        modifier_meta = []
        for entry in requested.modifiers:
            meta = modifiers_by_group_name.get((product.modifier_group_id, entry.name)) if product.modifier_group_id else None
            if meta is None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"'{entry.name}' is not an available add-on for {product.name}")
            modifier_meta.append(meta)
        modifier_delta = sum((meta.price_delta for meta in modifier_meta), Decimal("0.00"))
        unit_price = base_price + modifier_delta
        line_total = (unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        snapshot.append({"line_key": held_line_key(product.id, variant.id if variant else None, requested.modifiers), "product_id": str(product.id), "product_name": product.name, "sku": variant.sku if variant else product.sku, "variant_id": str(variant.id) if variant else None, "variant_name": variant.name if variant else None, "attributes": None, "modifiers": [{"name": meta.name, "price_delta": str(meta.price_delta)} for meta in modifier_meta] or None, "unit_price": str(unit_price), "quantity": str(requested.quantity), "line_total": str(line_total), "seat": None, "course": None, "fired_at": fired_at})
    held = HeldOrder(store_id=store.id, created_by=None, label=table.name if table else "Online order", order_type="dine_in" if table else "takeaway", table_id=table.id if table else None, status="open", source="qr" if table else "online", customer_note=(payload.customer_note or "").strip() or None, items=snapshot, public_token=secrets.token_urlsafe(32), shopper_id=shopper_id)
    db.add(held)
    if table is not None:
        table.status = "occupied"
    await db.flush()
    # Price the basket once and use those figures for both records; two
    # independent summings of the same cart is how a ticket and an order drift.
    line_total_sum = sum((Decimal(str(line["line_total"])) for line in snapshot), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax_rate = store.service_tax_rate or Decimal("10.00")
    tax_inclusive = bool(dict(store.preferences or {}).get("tax_inclusive", False))
    tax_amount = Decimal("0.00") if tax_inclusive else (line_total_sum * tax_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    order_total = line_total_sum if tax_inclusive else line_total_sum + tax_amount
    requires_payment = bool(dict(store.preferences or {}).get("public_order_require_payment", False))
    if requires_payment:
        await require_plan_feature(db, store.company_id, "khqr_payments")
    # A public order becomes a real Order immediately, whichever way the store
    # takes payment. A paid online sale has to land in Orders and in reporting by
    # itself, without a member of staff settling anything by hand, and an unpaid
    # one has to read as money owed rather than as nothing at all. Payment gates
    # fulfilment, not whether the sale exists. The ticket stays beside it as the
    # kitchen's work item, which is the job it is actually good at.
    prefix = (str(dict(store.preferences or {}).get("receipt_prefix") or "CHM").strip().upper()[:6]) or "CHM"
    order = Order(
        store_id=store.id,
        created_by=None,
        order_number=await next_document_number(db, store_id=store.id, scope="order", prefix=prefix),
        status="payment_pending",
        source="online",
        public_token=held.public_token,
        customer_name=(payload.customer_name or "").strip() or None,
        order_type="dine_in" if table else "takeaway",
        table_id=table.id if table else None,
        currency_code=store.currency_code,
        subtotal=line_total_sum,
        discount=Decimal("0.00"),
        tax=tax_amount,
        total=order_total,
        tip=Decimal("0.00"),
        items=[
            OrderItem(
                product_id=UUID(str(line["product_id"])),
                product_name=str(line["product_name"]),
                # order_items.sku is NOT NULL and a product need not carry one,
                # so an empty string keeps the line instead of failing the order.
                sku=str(line.get("sku") or ""),
                variant_id=UUID(str(line["variant_id"])) if line.get("variant_id") else None,
                variant_name=line.get("variant_name"),
                attributes=line.get("attributes"),
                modifiers=line.get("modifiers"),
                unit_price=Decimal(str(line["unit_price"])),
                quantity=Decimal(str(line["quantity"])),
                line_total=Decimal(str(line["line_total"])),
            )
            for line in snapshot
        ],
    )
    db.add(order)
    await db.flush()
    # The ticket is the kitchen's docket for this order. Saying so explicitly is what lets the
    # two be kept in step by fact, rather than by matching a payment id and hoping.
    held.order_id = order.id
    if requires_payment:
        # Charge in the store's own currency. A store priced in riel needs a KHR
        # link: the provider refuses a currency it has no link for, and borrowing
        # the USD link would take dollars for a riel price.
        currency = (store.currency_code or "USD").upper()
        link, store_ref, scope = await _public_merchant_payment_context(db, store, currency)
        if not store_ref:
            # The store requires online payment but has no active merchant link;
            # never accept the order unpaid.
            await db.rollback()
            if currency == "KHR":
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This store prices in KHR but has no verified KHR payment link, so online payment is unavailable")
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Online payment is unavailable right now; please try again later")
        provider = await active_payment_provider(db)
        reference = f"online-{held.id.hex[:12]}"
        metadata: dict = {"type": "online_order", "store_id": str(store.id), "merchant_connection": scope}
        if link:
            metadata["merchant_aba_link"] = link
        try:
            provider_payment = await create_khqr_payment(provider, order_total, reference, idempotency_key=reference, store_ref=store_ref, currency=currency, metadata=metadata)
        except PaymentProviderError as exc:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
        held.payment_status = provider_payment.status or "pending"
        held.payment_provider = provider.name
        held.payment_external_id = provider_payment.id
        held.payment_qr_string = provider_payment.qr_string
        held.payment_checkout_url = provider_payment.checkout_url
        # Attach the very same payment to the order. The mock completion endpoint
        # and the provider webhook both look a Payment up by the provider's id
        # before falling back to the ticket, so linking it here is what lets a
        # paid public order settle through the machinery the till already uses
        # instead of adding a second settlement path to keep in step.
        db.add(
            Payment(
                order_id=order.id,
                provider=provider.name,
                status=provider_payment.status or "pending",
                amount=order_total,
                currency_code=store.currency_code,
                external_id=provider_payment.id,
                # Agrees with the till's own QR payment: the provider's reference
                # when it gives one, otherwise the reference we sent. The webhook
                # resolves a payment by external_id or reference_id, so matching
                # that path keeps a webhook carrying only the reference working.
                reference_id=provider_payment.reference_id or reference,
                qr_string=provider_payment.qr_string,
                checkout_url=provider_payment.checkout_url,
                provider_metadata=metadata,
            )
        )
    await db.commit()
    await db.refresh(held)
    # Alert owners in a second transaction so a mail problem can never stop the
    # customer's order from landing on the board.
    try:
        if await queue_public_order_note(db, store, held):
            await db.commit()
    except Exception:
        await db.rollback()
        logging.getLogger(__name__).exception("Could not queue the online-order alert")
    # Optional acknowledgement to the customer, also best-effort.
    if payload.customer_email:
        try:
            if await queue_online_order_acknowledgement(
                db,
                store,
                recipient=str(payload.customer_email),
                customer_name=(payload.customer_name or "").strip() or None,
                label=held.label,
                lines=held.items or [],
                order_token=held.public_token,
                held_order_id=held.id,
            ):
                await db.commit()
        except Exception:
            await db.rollback()
            logging.getLogger(__name__).exception("Could not queue the online-order acknowledgement")
    return held_order_read(held, None, store.service_tax_rate, bool(dict(store.preferences or {}).get("tax_inclusive", False)))


@router.get("/public/stores", response_model=PublicStoreDirectoryRead, tags=["public"])
async def public_store_directory(
    q: str | None = Query(default=None, max_length=80),
    vertical: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=24, ge=1, le=60),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> PublicStoreDirectoryRead:
    """The public directory: stores that have published a page.

    A store appears only when it is active, its company is active, it has opted
    in with ``listed_in_directory``, online ordering is enabled and both slugs
    exist. Listing is an explicit opt-in rather than "anything with a page", so
    internal, unbranded and withdrawn stores cannot fill the directory with
    entries that erode the trust the page exists to build. A merchant sets the
    flag in Settings -> Store settings -> All stores, and platform admin can
    unlist a store through ``PATCH /admin/stores/{id}``.

    Paged server-side: the directory must never try to load every store.
    """
    filters = [
        Store.is_active.is_(True),
        Company.is_active.is_(True),
        # Listing is an explicit opt-in; online ordering is necessary but not
        # sufficient, so a store can take orders from a shared link without being
        # discoverable.
        Store.listed_in_directory.is_(True),
        Store.public_order_enabled.is_(True),
        Store.slug.is_not(None),
        Company.slug.is_not(None),
    ]
    if q and q.strip():
        needle = f"%{q.strip()}%"
        filters.append(or_(Store.name.ilike(needle), Company.name.ilike(needle)))

    base = select(Store, Company).join(Company, Company.id == Store.company_id).where(*filters)

    # The facet is computed from the unfiltered set, so choosing a vertical does
    # not make every other chip disappear from the page. The join is required:
    # the filters reference Store columns, so without it this becomes an implicit
    # cross join and reports verticals for companies that have no listed store.
    verticals = sorted(
        {
            value
            for value in (
                await db.execute(select(Company.vertical).join(Store, Store.company_id == Company.id).where(*filters))
            ).scalars()
            if value
        }
    )

    if vertical and vertical.strip():
        base = base.where(Company.vertical == vertical.strip().lower())

    total = await db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = (await db.execute(base.order_by(Store.name).limit(limit).offset(offset))).all()

    cards: list[PublicStoreCardRead] = []
    for store, company in rows:
        brand = store.storefront or {}
        cards.append(
            PublicStoreCardRead(
                store_name=store.name,
                company_slug=company.slug,
                store_slug=store.slug,
                tagline=brand.get("tagline"),
                logo=brand.get("logo"),
                cover=brand.get("cover"),
                banner=brand.get("banner"),
                address=store.address,
                is_open=store_open_state(store.storefront, store.timezone),
                vertical=company.vertical,
                updated_at=store.updated_at,
            )
        )
    return PublicStoreDirectoryRead(stores=cards, total=total, verticals=verticals)


async def _attach_guest_orders(db: AsyncSession, shopper: ShopperAccount) -> int:
    """Attach earlier guest orders placed with this shopper's address.

    Matching goes through the acknowledgement email, because that is the only
    place a guest's address was ever recorded - the order itself deliberately does
    not keep it. This keeps PII in one place rather than duplicating it.

    Only orders that are still **unattributed** are touched, so a merge can never
    take an order away from an account that already owns it. Returns how many
    moved, which the caller does not need but tests find useful.
    """
    if not shopper.email:
        return 0
    # Case-insensitive: the address was typed by a customer on a public form, and
    # its case carries no meaning.
    order_ids = (
        await db.execute(
            select(EmailSend.held_order_id).where(
                EmailSend.source == "online_order_ack",
                func.lower(EmailSend.recipient_email) == shopper.email.strip().lower(),
                EmailSend.held_order_id.is_not(None),
            )
        )
    ).scalars().all()
    if not order_ids:
        return 0
    moved = await db.execute(
        update(HeldOrder)
        .where(HeldOrder.id.in_(order_ids), HeldOrder.shopper_id.is_(None))
        .values(shopper_id=shopper.id)
    )
    # Link the merchant's own customer record for each company the guest actually
    # ordered from, so staff can tell a registered shopper from a walk-in. Only
    # companies with a matching order are touched: a shopper should not appear in
    # the customer list of a shop they have never bought from.
    email = shopper.email.strip().lower()
    company_ids = (
        await db.execute(
            select(Store.company_id)
            .join(HeldOrder, HeldOrder.store_id == Store.id)
            .where(HeldOrder.id.in_(order_ids))
            .distinct()
        )
    ).scalars().all()
    for company_id in company_ids:
        customer = (
            await db.execute(
                select(Customer)
                .where(Customer.company_id == company_id, func.lower(Customer.email) == email)
                .order_by(Customer.created_at)
            )
        ).scalars().first()
        if customer is None:
            # Created the moment the person proves the address, named from the
            # shopper profile so the row is not a bare email in the list.
            db.add(Customer(company_id=company_id, name=shopper.full_name or email, email=email, shopper_id=shopper.id))
        elif customer.shopper_id is None:
            # An existing CRM row the merchant already kept: link it, never fork it.
            customer.shopper_id = shopper.id
    return moved.rowcount or 0


async def _issue_shopper_code(db: AsyncSession, shopper: ShopperAccount) -> str:
    """Issue a fresh six-digit code, retiring any outstanding one.

    Mirrors the staff verification flow: the code is short, so two shoppers can
    draw the same one, which is why ``token_hash`` is globally unique and the
    insert retries rather than failing.
    """
    await db.execute(
        ShopperEmailCode.__table__.update()
        .where(ShopperEmailCode.shopper_id == shopper.id, ShopperEmailCode.used_at.is_(None))
        .values(used_at=now_utc())
    )
    for _ in range(20):
        code = create_verification_code()
        digest = hash_opaque_token(code)
        if (await db.execute(select(ShopperEmailCode.id).where(ShopperEmailCode.token_hash == digest))).scalar_one_or_none() is None:
            db.add(
                ShopperEmailCode(
                    shopper_id=shopper.id,
                    token_hash=digest,
                    expires_at=now_utc() + timedelta(minutes=15),
                )
            )
            await db.flush()
            return code
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Could not issue a sign-in code")


async def _issue_shopper_token(db: AsyncSession, shopper: ShopperAccount) -> str:
    """Start a revocable session and mint the access token that references it.

    Every sign-in goes through here, so every real shopper token can be revoked by
    signing out - which is the whole point of the session row.
    """
    session = await create_shopper_session(db, shopper)
    return create_token(shopper.id, token_type="shopper", session_id=session.id)


@router.post("/public/auth/email-code", status_code=status.HTTP_202_ACCEPTED, tags=["public"])
async def shopper_request_code(payload: ShopperCodeRequest, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Email a shopper a six-digit sign-in code.

    Always reports the same thing, even for an address nobody has used before:
    saying "no such account" would turn this endpoint into a way to discover who
    shops here. The account is created unverified on first use, and an account
    created that way is inert until someone proves control of the address.
    """
    email = payload.email.strip().lower()
    shopper = (await db.execute(select(ShopperAccount).where(ShopperAccount.email == email))).scalar_one_or_none()
    if shopper is None:
        shopper = ShopperAccount(email=email)
        db.add(shopper)
        await db.flush()
    code = await _issue_shopper_code(db, shopper)
    # Queued to the outbox rather than sent inline, so a slow mail provider cannot
    # hold up the request - the same pattern as every other transactional email.
    db.add(
        EmailSend(
            recipient_email=email,
            subject="Your Chmaba sign-in code",
            body_html=f"<p>Your sign-in code is <strong>{code}</strong>. It expires in 15 minutes.</p>",
            status="queued",
            source="shopper_signin",
        )
    )
    await db.commit()
    return {"status": "code_sent"}


@router.post("/public/auth/verify", response_model=ShopperTokenResponse, tags=["public"])
async def shopper_verify_code(payload: ShopperVerifyRequest, db: AsyncSession = Depends(get_db)) -> ShopperTokenResponse:
    """Exchange a code for a shopper token. Codes are single-use."""
    email = payload.email.strip().lower()
    shopper = (await db.execute(select(ShopperAccount).where(ShopperAccount.email == email))).scalar_one_or_none()
    digest = hash_opaque_token(payload.code.strip())
    row = None
    if shopper is not None and shopper.is_active:
        row = (
            await db.execute(
                select(ShopperEmailCode).where(
                    ShopperEmailCode.shopper_id == shopper.id,
                    ShopperEmailCode.token_hash == digest,
                    ShopperEmailCode.used_at.is_(None),
                )
            )
        ).scalar_one_or_none()
    if row is None or as_utc(row.expires_at) <= now_utc():
        # One message for "no such account", "wrong code" and "expired", so the
        # response cannot be used to probe for either.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That code is not valid")
    row.used_at = now_utc()
    shopper.is_email_verified = True
    # A shopper who chose "Create account" supplies these with the code. Existing
    # accounts keep their details: a sign-in must not rename somebody.
    if payload.full_name and not (shopper.full_name or "").strip():
        shopper.full_name = payload.full_name.strip()
    if payload.phone and not (shopper.phone or "").strip():
        shopper.phone = payload.phone.strip()
    # Confirming an address is what earns the history: any earlier guest orders
    # placed with it are attached now, which is much of the point of signing in.
    await _attach_guest_orders(db, shopper)
    # The session is created *before* the commit: the token names it, and a token
    # pointing at a session that was never persisted is dead on arrival.
    access_token = await _issue_shopper_token(db, shopper)
    await db.commit()
    await db.refresh(shopper)
    return ShopperTokenResponse(
        access_token=access_token,
        shopper=ShopperRead.model_validate(shopper),
    )


@router.post("/public/auth/google", response_model=ShopperTokenResponse, tags=["public"])
async def shopper_google_signin(payload: GoogleSignInRequest, db: AsyncSession = Depends(get_db)) -> ShopperTokenResponse:
    """Sign a shopper in with a Google ID token.

    Uses the same client-side ID-token flow as staff sign-in, so no extra redirect
    URI is needed. The identity it lands in is a *shopper*, never a staff user.
    """
    if not settings.google_client_id:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Google sign-in is not configured")
    try:
        claims = verify_google_id_token(payload.id_token, settings.google_client_id)
    except Exception:
        logger.exception("Google ID token verification failed during POST /public/auth/google")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google sign-in failed. Please try again")

    email = str(claims.get("email") or "").strip().lower()
    sub = str(claims.get("sub") or "").strip() or None
    # An unverified Google address is not proof of anything, so it is refused
    # rather than used to claim an account.
    if not email or not claims.get("email_verified", False):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google sign-in failed. Please try again")

    # Look up by provider id first: someone who signs in with Google twice must
    # land on the same account even if they later change their email there, and
    # matching on email first could collide with an account they made with a code.
    shopper = None
    if sub:
        shopper = (
            await db.execute(select(ShopperAccount).where(ShopperAccount.google_sub == sub))
        ).scalar_one_or_none()
    if shopper is None:
        shopper = (
            await db.execute(select(ShopperAccount).where(ShopperAccount.email == email))
        ).scalar_one_or_none()
        # Linking Google to an address confirms it, because Google verified it.
        if shopper is not None and sub and not shopper.google_sub:
            shopper.google_sub = sub
    if shopper is None:
        shopper = ShopperAccount(
            email=email, full_name=claims.get("name"), is_email_verified=True, google_sub=sub
        )
        db.add(shopper)
    else:
        shopper.is_email_verified = True

    # Google has verified this address, so it earns the same history a confirmed
    # emailed code does.
    await _attach_guest_orders(db, shopper)
    # The session is created *before* the commit: the token names it, and a token
    # pointing at a session that was never persisted is dead on arrival.
    access_token = await _issue_shopper_token(db, shopper)
    await db.commit()
    await db.refresh(shopper)
    return ShopperTokenResponse(
        access_token=access_token,
        shopper=ShopperRead.model_validate(shopper),
    )


def _telegram_login_is_valid(payload: dict, bot_token: str) -> bool:
    """Verify a Telegram Login Widget payload.

    Telegram signs the payload with HMAC-SHA256 keyed by ``sha256(bot_token)``,
    over every field except ``hash``, sorted by name and joined with newlines. The
    comparison is constant-time.

    This is the whole authentication: the payload arrives from the browser, so
    without this check anyone could POST any user id and be signed in as them.
    """
    received = str(payload.get("hash") or "")
    if not received:
        return False
    fields = {str(key): str(value) for key, value in payload.items() if key != "hash" and value is not None}
    if not fields:
        return False
    data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret_key = hashlib.sha256(bot_token.encode("utf-8")).digest()
    expected = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received)


@router.post("/public/auth/telegram", response_model=ShopperTokenResponse, tags=["public"])
async def shopper_telegram_signin(payload: dict, db: AsyncSession = Depends(get_db)) -> ShopperTokenResponse:
    """Sign a shopper in with Telegram Login.

    Telegram supplies no email address, so the identity is keyed on the Telegram
    user id and the account is created without one. An address can be attached
    later by signing in with a code or Google, which links to the same row.
    """
    if not settings.telegram_bot_token:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Telegram sign-in is not configured")
    if not _telegram_login_is_valid(payload, settings.telegram_bot_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram sign-in failed. Please try again")

    # A valid signature proves the payload came from Telegram, not that it is
    # recent: without this an old payload could be replayed indefinitely.
    try:
        auth_date = int(payload.get("auth_date") or 0)
    except (TypeError, ValueError):
        auth_date = 0
    if auth_date <= 0 or (now_utc() - datetime.fromtimestamp(auth_date, tz=timezone.utc)) > timedelta(hours=24):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram sign-in failed. Please try again")

    telegram_id = str(payload.get("id") or "").strip()
    if not telegram_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram sign-in failed. Please try again")

    shopper = (
        await db.execute(select(ShopperAccount).where(ShopperAccount.telegram_id == telegram_id))
    ).scalar_one_or_none()
    if shopper is None:
        name = " ".join(
            part for part in (str(payload.get("first_name") or "").strip(), str(payload.get("last_name") or "").strip()) if part
        )
        shopper = ShopperAccount(
            # No address, and no placeholder for one: ``email`` is nullable precisely
            # so a provider-only shopper can exist honestly.
            email=None,
            full_name=name or str(payload.get("username") or "").strip() or None,
            telegram_id=telegram_id,
        )
        db.add(shopper)
    # The session is created *before* the commit: the token names it, and a token
    # pointing at a session that was never persisted is dead on arrival.
    access_token = await _issue_shopper_token(db, shopper)
    await db.commit()
    await db.refresh(shopper)
    return ShopperTokenResponse(
        access_token=access_token,
        shopper=ShopperRead.model_validate(shopper),
    )


@router.post("/public/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["public"])
async def shopper_logout(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """End the session the presented token belongs to, immediately.

    The token is read here rather than through ``get_current_shopper`` because
    signing out must work even when the session is already gone - a second tap,
    or a token whose session expired. A token with no session (server-minted) has
    nothing to revoke; the call still succeeds, because signing out of a public
    surface should never be able to fail.
    """
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        try:
            payload = decode_token(header[7:].strip())
            if payload.get("type") == "shopper" and payload.get("sid"):
                await revoke_shopper_session(db, UUID(payload["sid"]))
                await db.commit()
        except Exception:  # noqa: BLE001 - a bad token is not an error to report
            logging.getLogger(__name__).info("Shopper logout presented an unusable token")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/public/auth/orders", tags=["public"])
async def shopper_orders(
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """The signed-in shopper's own orders, most recent first.

    Returns an explicit shape rather than reusing ``HeldOrderRead``: that model is
    built for staff and carries ``store_id``, ``created_by`` and fulfilment
    internals a customer has no business seeing. Naming the fields here keeps any
    leak visible in review instead of hidden inside a reused model.

    ``subtotal`` rather than ``total`` on purpose: tax lives in the store's own
    configuration and is already computed in one place, and duplicating that
    arithmetic for a list view is how two totals start disagreeing. The order page
    shows the figure that is actually charged.
    """
    rows = (
        await db.execute(
            select(HeldOrder, Store.name)
            .join(Store, Store.id == HeldOrder.store_id)
            .where(HeldOrder.shopper_id == shopper.id)
            .order_by(HeldOrder.created_at.desc())
            .limit(50)
        )
    ).all()
    return [
        {
            "public_token": held.public_token,
            "store_name": store_name,
            "label": held.label,
            "status": held.status,
            "payment_status": held.payment_status,
            "subtotal": str(
                sum((Decimal(str(line.get("line_total", "0"))) for line in (held.items or [])), Decimal("0.00"))
            ),
            "created_at": held.created_at.isoformat(),
        }
        for held, store_name in rows
    ]


@router.get("/public/config", tags=["public"])
async def public_config() -> dict[str, str | None]:
    """Browser configuration that is safe to publish.

    The Google client ID identifies the OAuth application; it is public. Returning
    it lets the storefront enable Google sign-in from the API's existing config,
    instead of a second copy that must be kept in step at build time.
    """
    return {"google_client_id": settings.google_client_id or None}


@router.get("/public/auth/me", response_model=ShopperRead, tags=["public"])
async def shopper_me(shopper: ShopperAccount = Depends(get_current_shopper)) -> ShopperRead:
    """The signed-in shopper.

    Requires a ``shopper`` token, so a staff token is refused here just as a
    shopper token is refused by staff endpoints.
    """
    return ShopperRead.model_validate(shopper)


@router.patch("/public/auth/me", response_model=ShopperRead, tags=["public"])
async def update_shopper_me(
    payload: ShopperProfileUpdate,
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> ShopperRead:
    """Update the shopper's name or phone. Email is the identity and stays fixed."""
    if payload.full_name is not None:
        shopper.full_name = payload.full_name.strip() or None
    if payload.phone is not None:
        shopper.phone = payload.phone.strip() or None
    if payload.marketing_opt_in is not None:
        shopper.marketing_opt_in = payload.marketing_opt_in
        shopper.marketing_opt_in_at = utcnow()
        if shopper.email:
            email = shopper.email.strip().lower()
            if payload.marketing_opt_in:
                await db.execute(delete(EmailSuppression).where(func.lower(EmailSuppression.email) == email))
            else:
                existing = (await db.execute(select(EmailSuppression).where(func.lower(EmailSuppression.email) == email))).scalar_one_or_none()
                if existing is None:
                    db.add(EmailSuppression(email=email, reason="unsubscribed"))
    await db.commit()
    await db.refresh(shopper)
    return ShopperRead.model_validate(shopper)


@router.get("/public/auth/addresses", response_model=list[ShopperAddressRead], tags=["public"])
async def list_shopper_addresses(
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> list[ShopperAddressRead]:
    rows = (
        await db.execute(
            select(ShopperAddress)
            .where(ShopperAddress.shopper_id == shopper.id)
            .order_by(ShopperAddress.is_default.desc(), ShopperAddress.created_at.asc())
        )
    ).scalars().all()
    return [ShopperAddressRead.model_validate(row) for row in rows]


async def _clear_default_address(db: AsyncSession, shopper_id: UUID, keep_id: UUID | None = None) -> None:
    query = update(ShopperAddress).where(ShopperAddress.shopper_id == shopper_id)
    if keep_id is not None:
        query = query.where(ShopperAddress.id != keep_id)
    await db.execute(query.values(is_default=False))


@router.post("/public/auth/addresses", response_model=ShopperAddressRead, status_code=status.HTTP_201_CREATED, tags=["public"])
async def create_shopper_address(
    payload: ShopperAddressWrite,
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> ShopperAddressRead:
    existing = await db.scalar(select(func.count()).select_from(ShopperAddress).where(ShopperAddress.shopper_id == shopper.id)) or 0
    # The first address is the default whether or not the client said so.
    is_default = payload.is_default or existing == 0
    if is_default:
        await _clear_default_address(db, shopper.id)
    address = ShopperAddress(
        shopper_id=shopper.id,
        **payload.model_dump(exclude={"is_default"}),
        is_default=is_default,
    )
    db.add(address)
    await db.commit()
    await db.refresh(address)
    return ShopperAddressRead.model_validate(address)


@router.patch("/public/auth/addresses/{address_id}", response_model=ShopperAddressRead, tags=["public"])
async def update_shopper_address(
    address_id: UUID,
    payload: ShopperAddressUpdate,
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> ShopperAddressRead:
    address = await db.get(ShopperAddress, address_id)
    if address is None or address.shopper_id != shopper.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("is_default"):
        await _clear_default_address(db, shopper.id, keep_id=address.id)
    for field, value in changes.items():
        setattr(address, field, value)
    await db.commit()
    await db.refresh(address)
    return ShopperAddressRead.model_validate(address)


@router.delete("/public/auth/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["public"])
async def delete_shopper_address(
    address_id: UUID,
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> Response:
    address = await db.get(ShopperAddress, address_id)
    if address is None or address.shopper_id != shopper.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    was_default = address.is_default
    await db.delete(address)
    await db.flush()
    if was_default:
        next_address = (
            await db.execute(
                select(ShopperAddress)
                .where(ShopperAddress.shopper_id == shopper.id)
                .order_by(ShopperAddress.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if next_address is not None:
            next_address.is_default = True
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/public/auth/export", tags=["public"])
async def export_shopper_data(
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Everything the shopper's own account holds, as a JSON download."""
    addresses = (
        await db.execute(select(ShopperAddress).where(ShopperAddress.shopper_id == shopper.id))
    ).scalars().all()
    order_rows = (
        await db.execute(
            select(HeldOrder, Store.name)
            .join(Store, Store.id == HeldOrder.store_id)
            .where(HeldOrder.shopper_id == shopper.id)
            .order_by(HeldOrder.created_at.desc())
        )
    ).all()
    conversation_rows = (
        await db.execute(
            select(StoreChatConversation, Store.name)
            .join(Store, Store.id == StoreChatConversation.store_id)
            .where(StoreChatConversation.shopper_id == shopper.id)
            .order_by(StoreChatConversation.last_message_at.desc().nulls_last())
        )
    ).all()
    payload = {
        "exported_at": utcnow().isoformat(),
        "profile": ShopperRead.model_validate(shopper).model_dump(mode="json"),
        "addresses": [ShopperAddressRead.model_validate(address).model_dump(mode="json") for address in addresses],
        "orders": [
            {
                "public_token": held.public_token,
                "store_name": store_name,
                "label": held.label,
                "status": held.status,
                "payment_status": held.payment_status,
                "created_at": held.created_at.isoformat() if held.created_at else None,
            }
            for held, store_name in order_rows
        ],
        "conversations": [
            {
                "store_name": store_name,
                "status": conversation.status,
                "last_message_at": conversation.last_message_at.isoformat() if conversation.last_message_at else None,
                "last_message_preview": conversation.last_message_preview,
            }
            for conversation, store_name in conversation_rows
        ],
    }
    return Response(
        content=json.dumps(payload, default=str),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="chmaba-account-export.json"'},
    )


@router.post("/public/auth/delete-account", status_code=status.HTTP_204_NO_CONTENT, tags=["public"])
async def delete_shopper_account(
    payload: ShopperDeleteRequest,
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Delete the shopper's account and anonymise its traces.

    Orders and store conversations are financial/merchant records and are kept, but
    the shopper's identity is removed from them: no name, email or phone remains,
    and the account itself, its sessions, codes and addresses are deleted.
    """
    if not shopper.email or payload.confirm_email.strip().lower() != shopper.email.strip().lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Type your email to confirm deletion")
    email = shopper.email.strip().lower()
    existing = (await db.execute(select(EmailSuppression).where(func.lower(EmailSuppression.email) == email))).scalar_one_or_none()
    if existing is None:
        db.add(EmailSuppression(email=email, reason="account_deleted"))

    # A store keeps the thread as a record, but not who the person was.
    await db.execute(
        update(StoreChatConversation)
        .where(StoreChatConversation.shopper_id == shopper.id)
        .values(shopper_id=None, guest_name="Deleted customer", guest_email=None, guest_phone=None)
    )
    customer_ids = (
        await db.execute(select(Customer.id).where(Customer.shopper_id == shopper.id))
    ).scalars().all()
    if customer_ids:
        await db.execute(
            update(Order)
            .where(Order.customer_id.in_(customer_ids))
            .values(customer_id=None, customer_name="Deleted customer")
        )
        await db.execute(
            update(Customer)
            .where(Customer.id.in_(customer_ids))
            .values(shopper_id=None, name="Deleted customer", email=None, phone=None)
        )
    await db.execute(
        update(HeldOrder).where(HeldOrder.shopper_id == shopper.id).values(shopper_id=None)
    )
    await db.delete(shopper)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/public/orders/{token}", response_model=PublicOrderStatusRead, tags=["public"])
async def public_order_status(token: str, db: AsyncSession = Depends(get_db)) -> PublicOrderStatusRead:
    """Follow up on a public order using its unguessable token.

    The token is the whole authorisation: it proves ownership of one ticket and
    nothing more, so the response is narrow by construction. The total comes from
    ``held_order_read`` rather than being recomputed here, so the figure the
    customer sees can never drift from the one the till uses.
    """
    held = (await db.execute(select(HeldOrder).where(HeldOrder.public_token == token))).scalar_one_or_none()
    store = None
    if held is not None:
        store = (await db.execute(select(Store).where(Store.id == held.store_id))).scalar_one_or_none()
    if held is None or store is None:
        # One message for both cases: distinguishing them would tell an attacker
        # whether a token exists.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    if (held.payment_status or "unpaid") == "pending" and held.payment_external_id:
        # The shopper may be reopening a page they closed before the QR landed.
        # Ask now rather than leaving the answer to the hourly sweep.
        if await reconcile_held_order_payment(db, held) is not None:
            await db.commit()

    read = held_order_read(
        held,
        None,
        store.service_tax_rate,
        bool(dict(store.preferences or {}).get("tax_inclusive", False)),
    )
    return PublicOrderStatusRead(
        store_name=store.name,
        label=read.label,
        status=read.status,
        payment_status=read.payment_status,
        total=read.total,
        currency_code=store.currency_code,
        created_at=read.created_at,
    )


@router.get("/public/repairs/{token}", response_model=RepairStatusRead, tags=["public"])
async def public_repair_status(token: str, db: AsyncSession = Depends(get_db)) -> RepairStatusRead:
    """Follow a repair with its unguessable job token.

    The token is the whole authorisation, so the response is narrow: device,
    issue, status and dates - no customer details and no row ids.
    """
    row = (
        await db.execute(
            select(RepairOrder, Store, Company.name)
            .join(Store, Store.id == RepairOrder.store_id)
            .join(Company, Company.id == RepairOrder.company_id)
            .where(RepairOrder.public_token == token)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repair not found")
    order, store, _company_name = row
    return RepairStatusRead(
        store_name=store.name,
        store_phone=store.phone,
        job_number=order.job_number,
        device_description=order.device_description,
        issue=order.issue,
        status=order.status,
        quote_total=order.quote_total,
        currency_code=store.currency_code,
        promised_at=order.promised_at,
        received_at=order.received_at,
        completed_at=order.completed_at,
        collected_at=order.collected_at,
    )


@router.post("/public/order/{token}", response_model=HeldOrderRead, status_code=status.HTTP_201_CREATED, tags=["public"])
async def public_submit_order(token: str, payload: PublicOrderSubmitRequest, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    """Legacy tokenised ordering. Kept forever: printed table QR codes use it."""
    store, table = await _resolve_public_store(db, token)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Online ordering is not available")
    return await _submit_public_order(db, store, table, payload)


@router.post("/public/store/{company_slug}/{store_slug}/orders", response_model=HeldOrderRead, status_code=status.HTTP_201_CREATED, tags=["public"])
async def public_store_submit_order(company_slug: str, store_slug: str, payload: PublicOrderSubmitRequest, request: Request, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    """Order from the slug-addressed storefront.

    Identical semantics to the tokenised link; only the address differs.

    When the request carries a shopper token the order is attributed to that
    shopper, so it appears in their history. A missing, stale or foreign token is
    deliberately **ignored rather than refused**: guest checkout must keep working,
    and a stale token sitting in a browser is not a reason to lose a sale.
    """
    shopper_id = None
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        try:
            claims = decode_token(header[7:].strip())
            if claims.get("type") == "shopper":
                candidate = UUID(claims["sub"])
                shopper_id = await db.scalar(
                    select(ShopperAccount.id).where(
                        ShopperAccount.id == candidate, ShopperAccount.is_active.is_(True)
                    )
                )
        except Exception:
            shopper_id = None
    store = await _resolve_public_store_by_slug(db, company_slug, store_slug)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This store page is not available")
    dining_table = await _resolve_public_table(db, store, payload.table_token)
    if payload.table_token and dining_table is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This table link is not available")
    return await _submit_public_order(db, store, dining_table, payload, shopper_id=shopper_id)


@router.get("/public/order/{token}/payment/{held_id}", response_model=PublicOrderPaymentRead, tags=["public"])
async def public_order_payment_status(token: str, held_id: UUID, response: Response, db: AsyncSession = Depends(get_db)) -> PublicOrderPaymentRead:
    """Poll the online-payment state for a submitted public order."""
    store, _table = await _resolve_public_store(db, token)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Online ordering is not available")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if (held.payment_status or "unpaid") == "pending" and held.payment_external_id:
        # Ask the provider, rather than only reporting what we last stored. Somebody is
        # watching this screen, and the webhook that normally settles a QR can arrive
        # late - or, on a machine the provider cannot call back, never arrive at all.
        #
        # This is the same reconcile the background sweep uses, minus its age cutoff and
        # its batch: a poll means a shopper is waiting now, so "it can wait for the next
        # sweep" is exactly the wrong answer. Safe to repeat; it is a read of their state.
        # It also settles the order behind the ticket, so the sale is never left out of
        # reporting when only the kitchen screen was being watched.
        if await reconcile_held_order_payment(db, held) is not None:
            await db.commit()
    # A payment's state must never be cached. The route sent no cache headers at all, so a
    # browser was free to reuse an earlier response - and a poll that keeps reading "pending"
    # from cache tells a shopper to pay for something they already paid for, which is the
    # one thing this screen exists to get right.
    response.headers["Cache-Control"] = "no-store"
    return PublicOrderPaymentRead(held_order_id=held.id, payment_status=held.payment_status or "unpaid", qr_string=held.payment_qr_string, checkout_url=held.payment_checkout_url, paid=(held.payment_status == "paid"))


@router.get("/public/order/{order_token}/payment", response_model=PublicOrderPaymentStateRead, tags=["public"])
async def public_order_payment_by_token(order_token: str, response: Response, db: AsyncSession = Depends(get_db)) -> PublicOrderPaymentStateRead:
    """Poll a public order's payment, addressed by the order's own token.

    The confirmation used to poll the held ticket, so the shopper's answer came from a
    different record than the one that records the sale. Two records that must be kept in
    step drift, and twice they did: once the order settled while the screen stayed on
    "pending", once the screen cleared while the sale went missing from reporting. The
    order's token is unguessable and unique, so it addresses the sale itself.

    The ticket is still marked paid alongside, because the kitchen board reads it. That
    coupling goes when the board reads orders instead.
    """
    order = (await db.execute(select(Order).where(Order.public_token == order_token).options(selectinload(Order.payments)))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    order_number = order.order_number
    # Read now: a commit below expires the object, and the deadline is worked out from it.
    order_created_at = order.created_at
    paid_payment = next((row for row in order.payments if row.status == "paid"), None)
    payment = paid_payment or (max(order.payments, key=lambda row: row.created_at) if order.payments else None)
    payment_status = payment.status if payment is not None else "unpaid"
    qr_string = payment.qr_string if payment is not None else None
    checkout_url = payment.checkout_url if payment is not None else None
    if payment is not None and payment.status == "pending" and payment.external_id:
        # Ask the provider, for the same reason the ticket poll does: a shopper is watching
        # now, and the webhook may be late or may never arrive at all.
        provider = await active_payment_provider(db)
        reconcile = getattr(provider, "reconcile", None)
        if reconcile is not None:
            try:
                result = await reconcile(payment.external_id)
            except PaymentProviderError:
                result = None
            if result is not None:
                provider_status = str(result.get("status", "")).upper()
                if provider_status == "PAID":
                    payment.status = "paid"
                    await db.flush()
                    await settle_order_after_payment(db, order, now_utc())
                    # The kitchen board still reads the ticket, so keep it in step.
                    await mark_held_ticket_paid(db, order, external_id=payment.external_id)
                    await db.commit()
                    await db.refresh(payment)
                    payment_status = payment.status
                elif provider_status in {"FAILED", "EXPIRED"}:
                    payment.status = "failed" if provider_status == "FAILED" else "expired"
                    await db.commit()
                    await db.refresh(payment)
                    payment_status = payment.status
    # A payment's state must never be cached: a poll reading "pending" from cache tells a
    # shopper to pay for something they have already paid for.
    # The deadline the store will actually enforce, from the same preference the sweep reads,
    # so the page counts down to a moment that exists rather than one it worked out itself.
    expires_at = None
    if payment_status != "paid":
        store_row = await db.get(Store, order.store_id)
        window_minutes = int(dict((store_row.preferences if store_row else None) or {}).get("unpaid_order_expiry_minutes") or 0)
        if window_minutes > 0:
            expires_at = order_created_at + timedelta(minutes=window_minutes)
    response.headers["Cache-Control"] = "no-store"
    return PublicOrderPaymentStateRead(order_token=order_token, order_number=order_number, payment_status=payment_status, qr_string=qr_string, checkout_url=checkout_url, expires_at=expires_at, paid=(payment_status == "paid"))


@router.patch("/stores/{store_id}/public-order", response_model=StorePublicOrderSettings, tags=["workspace"])
async def set_store_public_order(store_id: UUID, payload: StorePublicOrderSettings, membership: Membership = settings_manage_roles, db: AsyncSession = Depends(get_db)) -> StorePublicOrderSettings:
    store = (await db.execute(select(Store).where(Store.id == store_id, Store.company_id == membership.company_id))).scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    if payload.enabled:
        # Turning ordering on is the billable action; turning it off must always
        # work, so a lapsed workspace can still close its storefront.
        await require_store_plan_feature(db, store, "online_ordering", detail="The Starter plan includes online ordering. Upgrade your plan to open your storefront.")
    store.public_order_enabled = payload.enabled
    if payload.enabled and not store.public_order_token:
        store.public_order_token = uuid.uuid4().hex
    if payload.require_online_payment is not None or payload.unpaid_order_expiry_minutes is not None or payload.chat_enabled is not None or payload.chat_reply_email is not None:
        prefs = dict(store.preferences or {})
        if payload.require_online_payment is not None:
            prefs["public_order_require_payment"] = bool(payload.require_online_payment)
        if payload.unpaid_order_expiry_minutes is not None:
            # Clamped rather than rejected: a stray number should not fail a settings save, and
            # zero has to mean "never" - an order must not expire the instant it is placed.
            prefs["unpaid_order_expiry_minutes"] = max(0, min(int(payload.unpaid_order_expiry_minutes), 7 * 24 * 60))
        if payload.chat_enabled is not None:
            prefs["chat_enabled"] = bool(payload.chat_enabled)
        if payload.chat_reply_email is not None:
            prefs["chat_reply_email"] = bool(payload.chat_reply_email)
        store.preferences = prefs
    await db.commit()
    settings_prefs = dict(store.preferences or {})
    return StorePublicOrderSettings(enabled=store.public_order_enabled, token=store.public_order_token, require_online_payment=bool(settings_prefs.get("public_order_require_payment", False)), unpaid_order_expiry_minutes=int(settings_prefs.get("unpaid_order_expiry_minutes") or 0), chat_enabled=bool(settings_prefs.get("chat_enabled", True)), chat_reply_email=bool(settings_prefs.get("chat_reply_email", True)))


@router.patch("/serials/{serial_id}", response_model=ProductSerialRead, tags=["catalog"])
async def update_product_serial(serial_id: UUID, payload: ProductSerialUpdateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> ProductSerialRead:
    serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == serial_id, ProductSerial.company_id == membership.company_id))).scalar_one_or_none()
    if not serial:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found")
    if payload.serial_number is not None:
        new_number = payload.serial_number.strip()
        if not new_number:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial number cannot be empty")
        if new_number != serial.serial_number:
            # Sold or currently-held units keep their history: renaming one
            # would rewrite the sale, receipt and warranty trail. A unit
            # released back to stock by a lapsed QR is editable again.
            if serial.status in {"sold", "reserved"}:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot change the serial number of a unit that has already been sold")
            duplicate = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number == new_number, ProductSerial.id != serial.id))).scalar_one_or_none()
            if duplicate:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial already exists: {new_number}")
            serial.serial_number = new_number
    previous_status = serial.status
    if payload.status is not None:
        serial.status = payload.status
    if payload.imei is not None:
        serial.imei = payload.imei.strip() or None
    if payload.cost_price is not None:
        serial.cost_price = payload.cost_price
    if payload.supplier_id is not None:
        if payload.supplier_id:
            supplier = (await db.execute(select(Supplier).where(Supplier.id == payload.supplier_id, Supplier.company_id == membership.company_id))).scalar_one_or_none()
            if not supplier:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier not found")
        serial.supplier_id = payload.supplier_id or None
    if payload.supplier_warranty_months is not None:
        serial.supplier_warranty_months = payload.supplier_warranty_months
        # Anchor to when the unit was received, not to the edit date.
        anchor = serial.created_at or utcnow()
        serial.supplier_warranty_until = add_months(anchor, payload.supplier_warranty_months) if payload.supplier_warranty_months else None
    if payload.customer_warranty_months is not None:
        serial.customer_warranty_months = payload.customer_warranty_months
        # Re-anchor on the date the term actually started. An exchange-anchored
        # replacement must not silently drift back to the purchase date (or to
        # today) when its months are edited later.
        anchor = serial.warranty_anchor_at or serial.sold_at
        if serial.sold_at and anchor and payload.customer_warranty_months:
            serial.customer_warranty_until = add_months(anchor, payload.customer_warranty_months)
        else:
            serial.customer_warranty_until = None
    condition_changed = False
    # Use the field set (not the value) so an explicit null clears a previously
    # recorded condition instead of being treated as "not provided".
    if "condition_grade" in payload.model_fields_set:
        serial.condition_grade = payload.condition_grade
        condition_changed = True
    if "battery_health" in payload.model_fields_set:
        serial.battery_health = payload.battery_health
        condition_changed = True
    if "battery_cycle_count" in payload.model_fields_set:
        serial.battery_cycle_count = payload.battery_cycle_count
        condition_changed = True
    if "condition_report" in payload.model_fields_set:
        serial.condition_report = payload.condition_report
        condition_changed = True
    if condition_changed:
        stage_serial_condition(db, membership.company_id, serial, context.user.id)
    # A unit is counted in exactly one stock bucket: a variant balance for variant
    # products, the product balance otherwise. Move it out of the old bucket and
    # into the new one in a single pass, so a request that changes both the
    # variant and the status can never adjust the same physical unit twice.
    variant_provided = "variant_id" in payload.model_fields_set
    new_variant_id = payload.variant_id if variant_provided else serial.variant_id
    if variant_provided and new_variant_id and new_variant_id != serial.variant_id:
        variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == new_variant_id, ProductVariant.product_id == serial.product_id))).scalar_one_or_none()
        if not variant:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant not found")
    old_variant_id = serial.variant_id
    was_in_stock = previous_status == "in_stock"
    is_in_stock = serial.status == "in_stock"
    scrapping = serial.status == "scrapped" and previous_status != "scrapped"
    if scrapping:
        # Snapshot the basis while the unit is written off, so later cost edits
        # cannot move the loss to another period.
        serial.scrapped_at = utcnow()
        serial.write_off_cost = (serial.cost_price or Decimal("0.00")) + (serial.refurb_cost or Decimal("0.00"))
        serial.store_id = serial.store_id or context.store.id
    if old_variant_id != new_variant_id or was_in_stock != is_in_stock:
        product = (await db.execute(select(Product).where(Product.id == serial.product_id))).scalar_one_or_none()
        if product:
            has_variants = await product_has_variants(db, product.id)
            # Release the old bucket if the unit was actually counted there. An
            # unattributed unit on a variant product never was, so leave it alone.
            if was_in_stock and (old_variant_id or not has_variants):
                if scrapping:
                    # Scrapping a unit that was on the shelf is a write-off, not a
                    # neutral status change: the movement carries the basis.
                    await adjust_serial_stock(db, context.store.id, product, old_variant_id, -1, "write_off", "scrapped", context.user.id, unit_cost=serial.write_off_cost)
                else:
                    await adjust_serial_stock(db, context.store.id, product, old_variant_id, -1, "variant_transfer_out" if old_variant_id else "manual_adjustment", "serial_reassigned" if old_variant_id else "serial_status", context.user.id)
            # Claim the new bucket if the unit is in stock now.
            if is_in_stock and (new_variant_id or not has_variants):
                await adjust_serial_stock(db, context.store.id, product, new_variant_id, 1, "variant_transfer_in" if new_variant_id else "manual_adjustment", "serial_reassigned" if new_variant_id else "serial_status", context.user.id)
    serial.variant_id = new_variant_id
    await db.commit()
    await db.refresh(serial)
    names = await supplier_name_map(db, {serial.supplier_id})
    return serial_read(serial, names.get(serial.supplier_id))


@router.delete("/serials/{serial_id}", tags=["catalog"])
async def delete_product_serial(serial_id: UUID, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> dict:
    """Remove a mistakenly-entered unit from stock.

    Only units that were never sold can be deleted: a sold unit carries the sale,
    receipt, warranty and condition history, so deleting it would rewrite the
    audit trail. Its stock is released if it was actually counted.
    """
    serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == serial_id, ProductSerial.company_id == membership.company_id))).scalar_one_or_none()
    if not serial:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found")
    if serial.status in {"sold", "reserved"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete a unit that has already been sold")
    serial_number = serial.serial_number
    # Unattributed units on a variant product were never counted, so
    # adjust_serial_stock leaves those balances untouched.
    if serial.status == "in_stock":
        product = (await db.execute(select(Product).where(Product.id == serial.product_id))).scalar_one_or_none()
        if product:
            await adjust_serial_stock(db, context.store.id, product, serial.variant_id, -1, "manual_adjustment", "serial_deleted", context.user.id)
    await db.delete(serial)
    await db.commit()
    return {"deleted": True, "serial_number": serial_number}


@router.get("/serials", response_model=list[SerialLookupRead], tags=["catalog"])
async def search_serials(query: str | None = Query(default=None, max_length=120), limit: int = Query(default=50, ge=1, le=200), membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[SerialLookupRead]:
    statement = (
        select(ProductSerial, Product.name, ProductVariant.name, Supplier.name, Order.order_number, Order.customer_name)
        .join(Product, Product.id == ProductSerial.product_id)
        .outerjoin(ProductVariant, ProductVariant.id == ProductSerial.variant_id)
        .outerjoin(Supplier, Supplier.id == ProductSerial.supplier_id)
        .outerjoin(OrderItem, OrderItem.id == ProductSerial.order_item_id)
        .outerjoin(Order, Order.id == OrderItem.order_id)
        .where(ProductSerial.company_id == membership.company_id)
        .order_by(ProductSerial.created_at.desc())
        .limit(limit)
    )
    term = (query or "").strip()
    if term:
        like = f"%{term}%"
        statement = statement.where(ProductSerial.serial_number.ilike(like) | ProductSerial.imei.ilike(like))
    rows = (await db.execute(statement)).all()
    return [
        SerialLookupRead(id=serial.id, serial_number=serial.serial_number, imei=serial.imei, status=serial.status, product_id=serial.product_id, product_name=product_name, variant_id=serial.variant_id, variant_name=variant_name, store_id=serial.store_id, cost_price=serial.cost_price, supplier_warranty_months=serial.supplier_warranty_months, supplier_warranty_until=serial.supplier_warranty_until, customer_warranty_months=serial.customer_warranty_months, customer_warranty_until=serial.customer_warranty_until, sold_at=serial.sold_at, condition_grade=serial.condition_grade, battery_health=serial.battery_health, battery_cycle_count=serial.battery_cycle_count, supplier_id=serial.supplier_id, supplier_name=supplier_name, order_number=order_number, customer_name=customer_name, photos=[SerialPhotoRead.model_validate(photo) for photo in serial.photos], created_at=serial.created_at, updated_at=serial.updated_at)
        for serial, product_name, variant_name, supplier_name, order_number, customer_name in rows
    ]


async def serial_for_company(db: AsyncSession, serial_id: UUID, company_id: UUID) -> ProductSerial:
    serial = (await db.execute(select(ProductSerial).where(ProductSerial.id == serial_id, ProductSerial.company_id == company_id))).scalar_one_or_none()
    if not serial:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Serial not found")
    return serial


@router.get("/serials/{serial_id}/conditions", response_model=list[SerialConditionHistoryRead], tags=["catalog"])
async def list_serial_conditions(serial_id: UUID, membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[SerialConditionHistoryRead]:
    await serial_for_company(db, serial_id, membership.company_id)
    rows = (await db.execute(select(SerialConditionHistory).where(SerialConditionHistory.serial_id == serial_id).order_by(SerialConditionHistory.graded_at.desc()))).scalars().all()
    return [SerialConditionHistoryRead.model_validate(row) for row in rows]


@router.post("/serials/{serial_id}/conditions", response_model=SerialConditionHistoryRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def record_serial_condition_endpoint(serial_id: UUID, payload: SerialConditionRequest, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> SerialConditionHistoryRead:
    serial = await serial_for_company(db, serial_id, membership.company_id)
    if payload.condition_grade is not None:
        serial.condition_grade = payload.condition_grade
    if payload.battery_health is not None:
        serial.battery_health = payload.battery_health
    if payload.battery_cycle_count is not None:
        serial.battery_cycle_count = payload.battery_cycle_count
    if payload.condition_report is not None:
        serial.condition_report = payload.condition_report
    history = stage_serial_condition(db, membership.company_id, serial, context.user.id)
    await db.commit()
    await db.refresh(history)
    return SerialConditionHistoryRead.model_validate(history)


@router.get("/serials/{serial_id}/photos", response_model=list[SerialPhotoRead], tags=["catalog"])
async def list_serial_photos(serial_id: UUID, membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[SerialPhotoRead]:
    await serial_for_company(db, serial_id, membership.company_id)
    rows = (await db.execute(select(ProductSerialPhoto).where(ProductSerialPhoto.serial_id == serial_id).order_by(ProductSerialPhoto.position, ProductSerialPhoto.created_at))).scalars().all()
    return [SerialPhotoRead.model_validate(row) for row in rows]


@router.post("/serials/{serial_id}/photos", response_model=list[SerialPhotoRead], status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def add_serial_photo(serial_id: UUID, file: UploadFile = File(...), context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[SerialPhotoRead]:
    """Attach a photo of this exact unit. Many photos per serial are allowed."""
    serial = await serial_for_company(db, serial_id, membership.company_id)
    suffix, content = await read_image_upload(file)
    asset = await upsert_media_asset(db, company_id=membership.company_id, created_by=membership.user_id, content=content, suffix=suffix, filename=file.filename, content_type=file.content_type)
    next_position = (await db.execute(select(func.count()).select_from(ProductSerialPhoto).where(ProductSerialPhoto.serial_id == serial.id))).scalar_one()
    db.add(ProductSerialPhoto(company_id=membership.company_id, serial_id=serial.id, url=asset.url, position=next_position))
    await db.commit()
    rows = (await db.execute(select(ProductSerialPhoto).where(ProductSerialPhoto.serial_id == serial.id).order_by(ProductSerialPhoto.position, ProductSerialPhoto.created_at))).scalars().all()
    return [SerialPhotoRead.model_validate(row) for row in rows]


@router.delete("/serial-photos/{photo_id}", status_code=status.HTTP_200_OK, tags=["catalog"])
async def delete_serial_photo(photo_id: UUID, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> dict:
    photo = (await db.execute(select(ProductSerialPhoto).where(ProductSerialPhoto.id == photo_id, ProductSerialPhoto.company_id == membership.company_id))).scalar_one_or_none()
    if not photo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    await db.delete(photo)
    await db.commit()
    return {"deleted": str(photo_id)}


@router.get("/serials/{serial_id}/tickets", response_model=list[SerialServiceTicketRead], tags=["catalog"])
async def list_serial_tickets(serial_id: UUID, membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> list[SerialServiceTicketRead]:
    await serial_for_company(db, serial_id, membership.company_id)
    rows = (await db.execute(select(SerialServiceTicket).where(SerialServiceTicket.serial_id == serial_id).order_by(SerialServiceTicket.created_at.desc()))).scalars().all()
    return [SerialServiceTicketRead.model_validate(row) for row in rows]


@router.post("/serials/{serial_id}/tickets", response_model=SerialServiceTicketRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_serial_ticket(serial_id: UUID, payload: SerialServiceTicketCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> SerialServiceTicketRead:
    serial = await serial_for_company(db, serial_id, membership.company_id)
    ticket = SerialServiceTicket(company_id=membership.company_id, serial_id=serial_id, store_id=context.store.id, ticket_type=payload.ticket_type, status="open", summary=payload.summary.strip(), description=(payload.description.strip() if payload.description else None), cost=payload.cost, created_by=context.user.id)
    if payload.cost and serial.status != "sold":
        # Repairing a unit the shop owns (in stock, returned or defective) adds
        # the cost to the unit's basis. A customer's sold unit is a warranty
        # expense handled by the claim, not a cost of this unit.
        serial.refurb_cost = (serial.refurb_cost or Decimal("0.00")) + payload.cost
        ticket.capitalized_cost = payload.cost
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    return SerialServiceTicketRead.model_validate(ticket)


@router.patch("/tickets/{ticket_id}", response_model=SerialServiceTicketRead, tags=["catalog"])
async def update_serial_ticket(ticket_id: UUID, payload: SerialServiceTicketUpdateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = serials_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_serials_warranty)) -> SerialServiceTicketRead:
    ticket = (await db.execute(select(SerialServiceTicket).where(SerialServiceTicket.id == ticket_id, SerialServiceTicket.company_id == membership.company_id))).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    if payload.summary is not None:
        ticket.summary = payload.summary.strip()
    if payload.description is not None:
        ticket.description = payload.description.strip() or None
    if payload.cost is not None:
        ticket.cost = payload.cost
    serial = await db.get(ProductSerial, ticket.serial_id)
    if serial is not None and serial.status != "sold":
        # Keep the unit's refurb cost in step with the ticket without ever
        # counting the same cost twice: only the delta is capitalised.
        target = ticket.cost or Decimal("0.00")
        delta = target - (ticket.capitalized_cost or Decimal("0.00"))
        if delta:
            serial.refurb_cost = max(Decimal("0.00"), (serial.refurb_cost or Decimal("0.00")) + delta)
            ticket.capitalized_cost = target
    previous_status = ticket.status
    if payload.status is not None:
        ticket.status = payload.status
        ticket.resolved_at = utcnow() if payload.status == "resolved" else None
    await db.commit()
    await db.refresh(ticket)
    # Best-effort customer notice when a repair/inspection is resolved.
    if ticket.status == "resolved" and previous_status != "resolved":
        try:
            serial = await db.get(ProductSerial, ticket.serial_id)
            item = await db.get(OrderItem, serial.order_item_id) if serial and serial.order_item_id else None
            order = await db.get(Order, item.order_id) if item else None
            customer = await db.get(Customer, order.customer_id) if order and order.customer_id else None
            if serial and item and customer and customer.email:
                if await queue_service_ticket_email(
                    db,
                    context.store,
                    recipient=customer.email,
                    customer_name=customer.name,
                    product_name=item.product_name,
                    serial_number=serial.serial_number,
                    ticket_type=ticket.ticket_type,
                    summary=ticket.summary,
                ):
                    await db.commit()
        except Exception:
            await db.rollback()
            logging.getLogger(__name__).exception("Could not queue the service-ticket email")
    return SerialServiceTicketRead.model_validate(ticket)


def modifier_group_read(group: ModifierGroup) -> ModifierGroupRead:
    return ModifierGroupRead(
        id=group.id,
        name=group.name,
        min_select=group.min_select,
        max_select=group.max_select,
        is_required=group.is_required,
        position=group.position,
        modifiers=[ModifierRead.model_validate(modifier) for modifier in group.modifiers],
    )


@router.get("/modifier-groups", response_model=list[ModifierGroupRead], tags=["catalog"])
async def list_modifier_groups(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> list[ModifierGroupRead]:
    groups = (await db.execute(select(ModifierGroup).where(ModifierGroup.company_id == membership.company_id).options(selectinload(ModifierGroup.modifiers)).order_by(ModifierGroup.position, ModifierGroup.name))).scalars().all()
    return [modifier_group_read(group) for group in groups]


@router.post("/modifier-groups", response_model=ModifierGroupRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_modifier_group(payload: ModifierGroupInput, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ModifierGroupRead:
    group = ModifierGroup(company_id=membership.company_id, name=payload.name.strip(), min_select=payload.min_select, max_select=payload.max_select, is_required=payload.is_required)
    db.add(group)
    await db.flush()
    for index, item in enumerate(payload.modifiers):
        db.add(Modifier(group_id=group.id, name=item.name.strip(), price_delta=item.price_delta, ingredient_product_id=item.ingredient_product_id, quantity=item.quantity, is_default=item.is_default, position=index))
    await db.commit()
    result = await db.execute(select(ModifierGroup).where(ModifierGroup.id == group.id).options(selectinload(ModifierGroup.modifiers)))
    return modifier_group_read(result.scalar_one())


@router.patch("/modifier-groups/{group_id}", response_model=ModifierGroupRead, tags=["catalog"])
async def update_modifier_group(group_id: UUID, payload: ModifierGroupInput, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ModifierGroupRead:
    group = (await db.execute(select(ModifierGroup).where(ModifierGroup.id == group_id, ModifierGroup.company_id == membership.company_id).options(selectinload(ModifierGroup.modifiers)))).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Modifier group not found")
    group.name = payload.name.strip()
    group.min_select = payload.min_select
    group.max_select = payload.max_select
    group.is_required = payload.is_required
    for modifier in list(group.modifiers):
        await db.delete(modifier)
    await db.flush()
    for index, item in enumerate(payload.modifiers):
        db.add(Modifier(group_id=group.id, name=item.name.strip(), price_delta=item.price_delta, ingredient_product_id=item.ingredient_product_id, quantity=item.quantity, is_default=item.is_default, position=index))
    await db.commit()
    result = await db.execute(select(ModifierGroup).where(ModifierGroup.id == group.id).options(selectinload(ModifierGroup.modifiers)))
    return modifier_group_read(result.scalar_one())


@router.delete("/modifier-groups/{group_id}", tags=["catalog"])
async def delete_modifier_group(group_id: UUID, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    group = (await db.execute(select(ModifierGroup).where(ModifierGroup.id == group_id, ModifierGroup.company_id == membership.company_id))).scalar_one_or_none()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Modifier group not found")
    await db.delete(group)
    await db.commit()
    return {"ok": True}


def combo_read(combo: Combo) -> ComboRead:
    items: list[ComboItemRead] = []
    for item in sorted(combo.items, key=lambda row: (row.position, str(row.id))):
        unit_price = item.variant.price if item.variant is not None and item.variant.price is not None else item.product.price
        items.append(
            ComboItemRead(
                id=item.id,
                product_id=item.product_id,
                variant_id=item.variant_id,
                product_name=item.product.name,
                variant_name=item.variant.name if item.variant else None,
                sku=item.variant.sku if item.variant else item.product.sku,
                quantity=float(item.quantity),
                unit_price=unit_price,
                position=item.position,
            )
        )
    groups: list[ComboGroupRead] = []
    for group in sorted(combo.groups, key=lambda row: (row.position, str(row.id))):
        options: list[ComboGroupOptionRead] = []
        for option in sorted(group.options, key=lambda row: (row.position, str(row.id))):
            options.append(
                ComboGroupOptionRead(
                    id=option.id,
                    product_id=option.product_id,
                    variant_id=option.variant_id,
                    product_name=option.product.name,
                    variant_name=option.variant.name if option.variant else None,
                    sku=option.variant.sku if option.variant else option.product.sku,
                    price_delta=option.price_delta,
                    position=option.position,
                )
            )
        groups.append(
            ComboGroupRead(
                id=group.id,
                name=group.name,
                min_select=group.min_select,
                max_select=group.max_select,
                is_required=group.is_required,
                position=group.position,
                options=options,
            )
        )
    return ComboRead(
        id=combo.id,
        company_id=combo.company_id,
        name=combo.name,
        sku=combo.sku,
        description=combo.description,
        image=combo.image,
        price=combo.price,
        is_active=combo.is_active,
        position=combo.position,
        created_at=combo.created_at,
        updated_at=combo.updated_at,
        items=items,
        groups=groups,
    )


def _combo_options() -> tuple:
    return (
        selectinload(Combo.items).selectinload(ComboItem.product),
        selectinload(Combo.items).selectinload(ComboItem.variant),
        selectinload(Combo.groups).selectinload(ComboGroup.options).selectinload(ComboGroupOption.product),
        selectinload(Combo.groups).selectinload(ComboGroup.options).selectinload(ComboGroupOption.variant),
    )


async def _validate_combo_components(db: AsyncSession, company_id: UUID, items: list, groups: list) -> None:
    """Every item and every group option must be an active product of this company (and a matching variant)."""
    pairs: list[tuple[UUID, UUID | None]] = [(item.product_id, item.variant_id) for item in items]
    for group in groups:
        if group.min_select < 0 or group.max_select < 1 or group.min_select > group.max_select:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Group {group.name} has an invalid selection range")
        pairs += [(option.product_id, option.variant_id) for option in group.options]
    product_ids = {product_id for product_id, _ in pairs}
    products = {product.id: product for product in (await db.execute(select(Product).where(Product.id.in_(product_ids), Product.company_id == company_id, Product.is_active.is_(True)))).scalars().all()}
    if len(products) != len(product_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more combo products are not available")
    variant_ids = {variant_id for _, variant_id in pairs if variant_id}
    variants: dict[UUID, ProductVariant] = {}
    if variant_ids:
        variants = {variant.id: variant for variant in (await db.execute(select(ProductVariant).where(ProductVariant.id.in_(variant_ids), ProductVariant.is_active.is_(True)))).scalars().all()}
        if len(variants) != len(variant_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more combo variants are not available")
    for product_id, variant_id in pairs:
        if variant_id and (variant_id not in variants or variants[variant_id].product_id != product_id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Combo variant does not belong to its product")


@router.get("/combos", response_model=list[ComboRead], tags=["catalog"])
async def list_combos(membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_combos)) -> list[ComboRead]:
    combos = (await db.execute(select(Combo).where(Combo.company_id == membership.company_id).options(*_combo_options()).order_by(Combo.position, Combo.name))).scalars().all()
    return [combo_read(combo) for combo in combos]


@router.post("/combos", response_model=ComboRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_combo(payload: ComboInput, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_combos)) -> ComboRead:
    await _validate_combo_components(db, membership.company_id, payload.items, payload.groups)
    combo = Combo(company_id=membership.company_id, name=payload.name.strip(), sku=(payload.sku.strip() if payload.sku else None), description=payload.description, image=payload.image, price=payload.price, is_active=payload.is_active)
    db.add(combo)
    await db.flush()
    for index, item in enumerate(payload.items):
        db.add(ComboItem(combo_id=combo.id, product_id=item.product_id, variant_id=item.variant_id, quantity=item.quantity, position=index))
    for group_index, group in enumerate(payload.groups):
        group_row = ComboGroup(combo_id=combo.id, name=group.name.strip(), min_select=group.min_select, max_select=group.max_select, is_required=group.is_required, position=group_index)
        db.add(group_row)
        await db.flush()
        for option_index, option in enumerate(group.options):
            db.add(ComboGroupOption(group_id=group_row.id, product_id=option.product_id, variant_id=option.variant_id, price_delta=option.price_delta, position=option_index))
    await db.commit()
    result = await db.execute(select(Combo).where(Combo.id == combo.id).options(*_combo_options()))
    return combo_read(result.scalar_one())


@router.patch("/combos/{combo_id}", response_model=ComboRead, tags=["catalog"])
async def update_combo(combo_id: UUID, payload: ComboInput, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_combos)) -> ComboRead:
    combo = (await db.execute(select(Combo).where(Combo.id == combo_id, Combo.company_id == membership.company_id).options(selectinload(Combo.items), selectinload(Combo.groups)))).scalar_one_or_none()
    if not combo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combo not found")
    await _validate_combo_components(db, membership.company_id, payload.items, payload.groups)
    combo.name = payload.name.strip()
    combo.sku = payload.sku.strip() if payload.sku else None
    combo.description = payload.description
    combo.image = payload.image
    combo.price = payload.price
    combo.is_active = payload.is_active
    for item in list(combo.items):
        await db.delete(item)
    for group in list(combo.groups):
        await db.delete(group)
    await db.flush()
    for index, item in enumerate(payload.items):
        db.add(ComboItem(combo_id=combo.id, product_id=item.product_id, variant_id=item.variant_id, quantity=item.quantity, position=index))
    for group_index, group in enumerate(payload.groups):
        group_row = ComboGroup(combo_id=combo.id, name=group.name.strip(), min_select=group.min_select, max_select=group.max_select, is_required=group.is_required, position=group_index)
        db.add(group_row)
        await db.flush()
        for option_index, option in enumerate(group.options):
            db.add(ComboGroupOption(group_id=group_row.id, product_id=option.product_id, variant_id=option.variant_id, price_delta=option.price_delta, position=option_index))
    await db.commit()
    result = await db.execute(select(Combo).where(Combo.id == combo.id).options(*_combo_options()))
    return combo_read(result.scalar_one())


@router.delete("/combos/{combo_id}", tags=["catalog"])
async def delete_combo(combo_id: UUID, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_combos)) -> dict:
    combo = (await db.execute(select(Combo).where(Combo.id == combo_id, Combo.company_id == membership.company_id))).scalar_one_or_none()
    if not combo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Combo not found")
    await db.delete(combo)
    await db.commit()
    return {"ok": True}


def batch_read(batch: ProductBatch) -> ProductBatchRead:
    return ProductBatchRead(
        id=batch.id,
        product_id=batch.product_id,
        variant_id=batch.variant_id,
        store_id=batch.store_id,
        batch_code=batch.batch_code,
        expiry_date=batch.expiry_date,
        quantity_on_hand=batch.quantity_on_hand,
        cost_price=batch.cost_price,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


@router.get("/products/{product_id}/batches", response_model=list[ProductBatchRead], tags=["catalog"])
async def list_product_batches(product_id: UUID, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_batches_expiry)) -> list[ProductBatchRead]:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == context.membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    rows = (await db.execute(select(ProductBatch).where(ProductBatch.product_id == product.id).order_by(ProductBatch.expiry_date.asc().nulls_last(), ProductBatch.created_at))).scalars().all()
    return [batch_read(batch) for batch in rows]


@router.post("/products/{product_id}/batches", response_model=list[ProductBatchRead], status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def add_product_batches(product_id: UUID, payload: ProductBatchesSetRequest, context: StoreContext = Depends(get_store_context), membership: Membership = inventory_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_batches_expiry)) -> list[ProductBatchRead]:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    created: list[ProductBatch] = []
    for item in payload.batches:
        batch = ProductBatch(company_id=membership.company_id, product_id=product.id, variant_id=item.variant_id, store_id=context.store.id, batch_code=(item.batch_code.strip() if item.batch_code else None), expiry_date=item.expiry_date, quantity_on_hand=item.quantity_on_hand, cost_price=item.cost_price)
        db.add(batch)
        created.append(batch)
    await db.commit()
    for batch in created:
        await db.refresh(batch)
    return [batch_read(batch) for batch in created]


@router.get("/inventory/expiring-batches", response_model=list[ExpiringBatchRead], tags=["inventory"])
async def list_expiring_batches(days: int = Query(default=30, ge=0, le=365), context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_batches_expiry)) -> list[ExpiringBatchRead]:
    """Batches at this store with stock left that expire within ``days`` (or already have)."""
    today = now_utc().date()
    cutoff = today + timedelta(days=days)
    rows = (await db.execute(
        select(ProductBatch, Product, ProductVariant)
        .join(Product, Product.id == ProductBatch.product_id)
        .outerjoin(ProductVariant, ProductVariant.id == ProductBatch.variant_id)
        .where(
            ProductBatch.store_id == context.store.id,
            ProductBatch.quantity_on_hand > 0,
            ProductBatch.expiry_date.isnot(None),
            ProductBatch.expiry_date <= cutoff,
        )
        .order_by(ProductBatch.expiry_date.asc())
    )).all()
    return [
        ExpiringBatchRead(
            id=batch.id,
            product_id=batch.product_id,
            product_name=product.name,
            variant_id=batch.variant_id,
            variant_name=variant.name if variant else None,
            batch_code=batch.batch_code,
            expiry_date=batch.expiry_date,
            quantity_on_hand=batch.quantity_on_hand,
            days_until_expiry=(batch.expiry_date - today).days if batch.expiry_date else None,
        )
        for batch, product, variant in rows
    ]


@router.post("/products/{product_id}/image", response_model=ProductRead, tags=["catalog"])
async def upload_product_image(product_id: UUID, file: UploadFile = File(...), context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ProductRead:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id).options(selectinload(Product.category)))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    suffix, content = await read_image_upload(file)
    asset = await upsert_media_asset(db, company_id=membership.company_id, created_by=membership.user_id, content=content, suffix=suffix, filename=file.filename, content_type=file.content_type)
    product.image = asset.url
    await db.commit()
    refreshed = (await db.execute(select(Product).where(Product.id == product.id).options(selectinload(Product.category)))).scalar_one()
    balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))
    return product_read(refreshed, balance_result.scalar_one_or_none(), await load_product_variants(db, context.store.id, refreshed))


@router.post("/products/{product_id}/variants/{variant_id}/image", response_model=ProductRead, tags=["catalog"])
async def upload_variant_image(product_id: UUID, variant_id: UUID, file: UploadFile = File(...), context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> ProductRead:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id).options(selectinload(Product.category)))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
    if not variant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
    suffix, content = await read_image_upload(file)
    asset = await upsert_media_asset(db, company_id=membership.company_id, created_by=membership.user_id, content=content, suffix=suffix, filename=file.filename, content_type=file.content_type)
    variant.image = asset.url
    await db.commit()
    refreshed = (await db.execute(select(Product).where(Product.id == product.id).options(selectinload(Product.category)))).scalar_one()
    balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))
    return product_read(refreshed, balance_result.scalar_one_or_none(), await load_product_variants(db, context.store.id, refreshed))


@router.get("/media/assets", response_model=list[MediaAssetRead], tags=["catalog"])
async def list_media_assets(search: str | None = None, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> list[MediaAssetRead]:
    query = select(MediaAsset).where(MediaAsset.company_id == membership.company_id)
    if search and search.strip():
        query = query.where(MediaAsset.original_filename.ilike(f"%{search.strip()}%"))
    rows = (await db.execute(query.order_by(MediaAsset.created_at.desc()))).scalars().all()
    return [MediaAssetRead.model_validate(row) for row in rows]


@router.post("/media/assets", response_model=MediaAssetRead, status_code=status.HTTP_201_CREATED, tags=["catalog"])
async def create_media_asset(file: UploadFile = File(...), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> MediaAssetRead:
    suffix, content = await read_image_upload(file)
    asset = await upsert_media_asset(db, company_id=membership.company_id, created_by=membership.user_id, content=content, suffix=suffix, filename=file.filename, content_type=file.content_type)
    await db.commit()
    await db.refresh(asset)
    return MediaAssetRead.model_validate(asset)


@router.delete("/media/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["catalog"])
async def delete_media_asset(asset_id: UUID, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> Response:
    asset = (await db.execute(select(MediaAsset).where(MediaAsset.id == asset_id, MediaAsset.company_id == membership.company_id))).scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media not found")
    in_use_product = (await db.execute(select(Product.id).where(Product.company_id == membership.company_id, Product.image == asset.url).limit(1))).scalar_one_or_none()
    in_use_variant = (await db.execute(select(ProductVariant.id).join(Product, Product.id == ProductVariant.product_id).where(Product.company_id == membership.company_id, ProductVariant.image == asset.url).limit(1))).scalar_one_or_none()
    if in_use_product or in_use_variant:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This image is used by a product or variant")
    url = asset.url
    await db.delete(asset)
    await db.commit()
    delete_by_url(url)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def stock_state(on_hand: Decimal, reorder_point: Decimal | int) -> str:
    return "out" if on_hand == 0 else "low" if on_hand <= reorder_point else "healthy"


def refund_cash_amount(refund: Refund) -> Decimal:
    """Cash part of a refund, including a split tender's recorded breakdown."""
    if isinstance(refund.breakdown, list) and refund.breakdown:
        total = Decimal("0")
        for row in refund.breakdown:
            if str(row.get("method") or "") == "cash":
                total += Decimal(str(row.get("amount") or "0"))
        return total
    return Decimal(str(refund.total)) if refund.method == "cash" else Decimal("0")


def refund_breakdown_from_payments(payments: list[Payment], total: Decimal) -> tuple[list[dict] | None, str | None]:
    """Split a refund across the tenders that actually paid the sale.

    Returns ``(breakdown, method)`` or ``(None, None)`` for a single-method sale,
    where the caller keeps the existing behaviour. For a mixed sale the refund is
    apportioned by each tender's base amount so cash refunds stay visible to the
    drawer and shift report.
    """
    paid = [payment for payment in payments if payment.status == "paid"]
    if not paid or (len(paid) == 1 and paid[0].provider != "mixed"):
        return None, None
    parts: list[tuple[str, Decimal]] = []
    for payment in paid:
        meta = payment_breakdown(payment)
        if meta:
            parts.extend(meta)
        else:
            parts.append((payment.provider, Decimal(str(payment.amount))))
    base = sum((amount for _, amount in parts), Decimal("0"))
    if base <= 0 or total <= 0:
        return None, None
    rows: list[dict] = []
    remaining = total
    for index, (method_name, amount) in enumerate(parts):
        if index == len(parts) - 1:
            share = remaining
        else:
            share = (total * amount / base).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            remaining -= share
        rows.append({"method": method_name, "amount": str(share)})
    methods = {row["method"] for row in rows if Decimal(row["amount"]) > 0}
    method = next(iter(methods)) if len(methods) == 1 else "mixed"
    return rows, method


def payment_parts(provider: str, amount: Decimal, metadata: object) -> list[tuple[str, Decimal]] | None:
    """Tender parts of a mixed payment, in store-base amounts, when recorded.

    Takes plain values so report aggregates can call it without hydrating the
    Payment rows.
    """
    rows = metadata.get("tenders") if isinstance(metadata, dict) else None
    if provider != "mixed" or not isinstance(rows, list) or not rows:
        return None
    parts: list[tuple[str, Decimal]] = []
    for row in rows:
        try:
            part_amount = Decimal(str(row.get("base_amount") or "0"))
        except (ArithmeticError, ValueError):
            continue
        if part_amount:
            parts.append((str(row.get("method") or "mixed"), part_amount))
    return parts or None


def payment_breakdown(payment: Payment) -> list[tuple[str, Decimal]] | None:
    """Tender parts of a mixed payment, in store-base amounts, when recorded."""
    return payment_parts(payment.provider, payment.amount, payment.provider_metadata)


async def inventory_for_product(db: AsyncSession, store_id: UUID, product: Product) -> InventoryRead:
    result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product.id))
    balance = result.scalar_one_or_none()
    on_hand = balance.on_hand if balance else Decimal("0")
    reorder_point = balance.reorder_point if balance else 10
    variant_rows: list[InventoryVariantRead] = []
    variants = (await db.execute(select(ProductVariant).where(ProductVariant.product_id == product.id).order_by(ProductVariant.position, ProductVariant.name))).scalars().all()
    serial_by_product: dict[UUID, Decimal] = {}
    serial_by_variant: dict[UUID, Decimal] = {}
    if product.track_serials:
        serial_by_product, serial_by_variant = await serial_stock_counts(db, store_id, [product.id])
    if variants:
        balances = {row.variant_id: row for row in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id.in_([variant.id for variant in variants])))).scalars().all()}
        for variant in variants:
            variant_balance = balances.get(variant.id)
            variant_on_hand = variant_balance.on_hand if variant_balance else Decimal("0")
            if product.track_serials:
                variant_on_hand = serial_by_variant.get(variant.id, Decimal("0"))
            variant_reorder = variant_balance.reorder_point if variant_balance else 10
            variant_rows.append(InventoryVariantRead(variant_id=variant.id, name=variant.name, sku=variant.sku, on_hand=float(variant_on_hand), reorder_point=variant_reorder, status=stock_state(variant_on_hand, variant_reorder), price=variant.price, cost_price=variant.cost_price))
        # A variant product keeps its stock per variant and leaves the product-level
        # balance at zero. Surface the summed variant stock at the product level so
        # every consumer (purchase order dropdown, inventory page, products page)
        # agrees on how many units are available, instead of some showing 0.
        on_hand = sum((Decimal(str(row.on_hand)) for row in variant_rows), Decimal("0"))
    elif product.track_serials:
        # A tracked product without variants keeps its units on the product row.
        on_hand = serial_by_product.get(product.id, Decimal("0"))
    return InventoryRead(store_id=store_id, product_id=product.id, product_name=product.name, sku=product.sku, price=product.price, cost_price=product.cost_price, on_hand=float(on_hand), reorder_point=reorder_point, status=stock_state(on_hand, reorder_point), updated_at=balance.updated_at if balance else product.updated_at, track_serials=product.track_serials, image=product.image, variants=variant_rows)


@router.get("/inventory", response_model=list[InventoryRead], tags=["inventory"])
async def list_inventory(context: StoreContext = Depends(get_store_context), _view: Membership = inventory_view_roles, db: AsyncSession = Depends(get_db), low_stock: bool = False, limit: int | None = Query(default=None, ge=1, le=5000), offset: int = Query(default=0, ge=0)) -> list[InventoryRead]:
    products_query = select(Product).where(Product.company_id == context.membership.company_id, Product.is_active.is_(True)).order_by(Product.name)
    if offset:
        products_query = products_query.offset(offset)
    if limit:
        products_query = products_query.limit(limit)
    products = (await db.execute(products_query)).scalars().all()
    # Batch the per-product data instead of one query per row (N+1), and scope it
    # to the page so a 100k catalogue does not read every balance on each request.
    product_ids = [product.id for product in products]
    scoped = bool(product_ids) and len(product_ids) <= 5000
    balances: dict[UUID, InventoryBalance] = {}
    if product_ids:
        balance_query = select(InventoryBalance).where(InventoryBalance.store_id == context.store.id)
        if scoped:
            balance_query = balance_query.where(InventoryBalance.product_id.in_(product_ids))
        balances = {balance.product_id: balance for balance in (await db.execute(balance_query)).scalars().all()}
    variants_by_product: dict[UUID, list[ProductVariant]] = defaultdict(list)
    if product_ids:
        variant_query = (
            select(ProductVariant)
            .join(Product, Product.id == ProductVariant.product_id)
            .where(Product.company_id == context.membership.company_id)
            .order_by(ProductVariant.position, ProductVariant.name)
        )
        if scoped:
            variant_query = variant_query.where(ProductVariant.product_id.in_(product_ids))
        variant_rows_all = (await db.execute(variant_query)).scalars().all()
        for variant in variant_rows_all:
            variants_by_product[variant.product_id].append(variant)
        variant_ids = [variant.id for variant in variant_rows_all]
        variant_balance_query = select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id)
        if variant_ids:
            variant_balance_query = variant_balance_query.where(VariantInventoryBalance.variant_id.in_(variant_ids))
        variant_balances = {balance.variant_id: balance for balance in (await db.execute(variant_balance_query)).scalars().all()}
    else:
        variant_balances = {}
    serial_by_product: dict[UUID, Decimal] = {}
    serial_by_variant: dict[UUID, Decimal] = {}
    if any(product.track_serials for product in products):
        serial_by_product, serial_by_variant = await serial_stock_counts_for_company(db, context.store.id, context.membership.company_id, product_ids if scoped else None)
    inventory: list[InventoryRead] = []
    for product in products:
        balance = balances.get(product.id)
        on_hand = balance.on_hand if balance else Decimal("0")
        reorder_point = balance.reorder_point if balance else 10
        variant_rows: list[InventoryVariantRead] = []
        product_variants = variants_by_product.get(product.id, [])
        if product_variants:
            for variant in product_variants:
                variant_balance = variant_balances.get(variant.id)
                variant_on_hand = variant_balance.on_hand if variant_balance else Decimal("0")
                if product.track_serials:
                    variant_on_hand = serial_by_variant.get(variant.id, Decimal("0"))
                variant_reorder = variant_balance.reorder_point if variant_balance else 10
                variant_rows.append(InventoryVariantRead(variant_id=variant.id, name=variant.name, sku=variant.sku, on_hand=float(variant_on_hand), reorder_point=variant_reorder, status=stock_state(variant_on_hand, variant_reorder), price=variant.price, cost_price=variant.cost_price))
            on_hand = sum((Decimal(str(row.on_hand)) for row in variant_rows), Decimal("0"))
        elif product.track_serials:
            on_hand = serial_by_product.get(product.id, Decimal("0"))
        inventory.append(InventoryRead(store_id=context.store.id, product_id=product.id, product_name=product.name, sku=product.sku, price=product.price, cost_price=product.cost_price, on_hand=float(on_hand), reorder_point=reorder_point, status=stock_state(on_hand, reorder_point), updated_at=balance.updated_at if balance else product.updated_at, track_serials=product.track_serials, image=product.image, variants=variant_rows))

    def effective_status(item: InventoryRead) -> str:
        # on_hand already reflects summed variant stock for variant products,
        # so a single check covers both variant and non-variant products.
        return stock_state(item.on_hand, item.reorder_point or 10)

    return [item for item in inventory if not low_stock or effective_status(item) in {"low", "out"}]


@router.get("/inventory/movements", response_model=list[StockMovementRead], tags=["inventory"])
async def list_stock_movements(context: StoreContext = Depends(get_store_context), membership: Membership = inventory_view_roles, db: AsyncSession = Depends(get_db), product_id: UUID | None = None, variant_id: UUID | None = None, limit: int = Query(default=100, ge=1, le=300)) -> list[StockMovementRead]:
    """Recent stock changes for this store, newest first.

    Every restock, sale, refund, transfer and manual adjustment lands here with
    its reason, so a balance can always be explained.
    """
    await require_plan_feature(db, membership.company_id, "inventory_management")
    statement = (
        select(StockMovement, Product.name, ProductVariant.name, User.full_name)
        .join(Product, Product.id == StockMovement.product_id)
        .outerjoin(ProductVariant, ProductVariant.id == StockMovement.variant_id)
        .outerjoin(User, User.id == StockMovement.created_by)
        .where(StockMovement.store_id == context.store.id, Product.company_id == membership.company_id)
        .order_by(StockMovement.created_at.desc())
        .limit(limit)
    )
    if product_id:
        statement = statement.where(StockMovement.product_id == product_id)
    if variant_id:
        statement = statement.where(StockMovement.variant_id == variant_id)
    rows = (await db.execute(statement)).all()
    return [
        StockMovementRead(
            id=movement.id,
            created_at=movement.created_at,
            product_id=movement.product_id,
            product_name=product_name,
            variant_id=movement.variant_id,
            variant_name=variant_name,
            quantity=movement.quantity,
            movement_type=movement.movement_type,
            reason=movement.reason,
            reference_id=movement.reference_id,
            unit_cost=movement.unit_cost,
            actor=actor_name,
        )
        for movement, product_name, variant_name, actor_name in rows
    ]


@router.patch("/inventory/{product_id}", response_model=InventoryRead, tags=["inventory"])
async def adjust_inventory(product_id: UUID, payload: InventoryAdjustRequest, context: StoreContext = Depends(get_store_context), membership: Membership = inventory_roles, db: AsyncSession = Depends(get_db)) -> InventoryRead:
    await require_plan_feature(db, membership.company_id, "inventory_management")
    product_result = await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id, Product.is_active.is_(True)))
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if product.track_serials:
        # The serial is the unit's identity; setting a balance here would add or
        # remove stock that no serial row can ever account for.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This product tracks serials. Add or remove a serial unit instead of adjusting the balance.")
    if payload.variant_id:
        variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == payload.variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
        if not variant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
        existing = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id == variant.id))).scalar_one_or_none()
    else:
        existing = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))).scalar_one_or_none()
    difference = payload.quantity - (existing.on_hand if existing else Decimal("0"))
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get("stock_write_off")
    gate = approval_gate(rule, abs(difference)) if policy.enabled else "allow"
    if gate == "request":
        is_approver = rule is not None and membership.role in rule.approvers
        if not (is_approver and not (policy.maker_checker and membership.role != "owner")):
            return await _pending_approval_response(db, membership, store_id=context.store.id, action="stock_write_off", amount=abs(difference), payload={"product_id": str(product.id), "variant_id": str(payload.variant_id) if payload.variant_id else None, "quantity": str(payload.quantity), "reason": payload.reason}, user=context.user, reason=payload.reason)
    result = await _apply_inventory_change(db, store_id=context.store.id, membership=membership, product=product, variant_id=payload.variant_id, quantity=payload.quantity, reason=payload.reason, user=context.user)
    if gate == "review":
        await log_audit(db, membership, context.store.id, "stock_write_off_reviewed", "inventory", entity_id=product.id, details={"product": product.name, "difference": str(difference), "mode": "review"}, user=context.user)
        await notify_company_managers(db, membership.company_id, context.store.id, "stock_write_off_review", f"Stock adjustment flagged: {product.name}", f"{difference} units by {context.user.full_name}")
        await db.commit()
    return result


async def create_received_serial(
    db: AsyncSession,
    *,
    company_id: UUID,
    store_id: UUID,
    product: Product,
    variant_id: UUID | None,
    serial_number: str,
    entry: InventoryRestockSerialInput | None,
    default_unit_cost: Decimal | None,
    default_supplier_months: int | None,
    default_customer_months: int | None,
    user_id: UUID,
    purchase_order_id: UUID | None = None,
    default_supplier_id: UUID | None = None,
) -> ProductSerial:
    """Create one received unit, applying any per-unit override over batch defaults."""
    supplier_months = entry.supplier_warranty_months if entry and entry.supplier_warranty_months is not None else default_supplier_months
    customer_months = entry.customer_warranty_months if entry and entry.customer_warranty_months is not None else (default_customer_months if default_customer_months is not None else supplier_months)
    unit_cost = entry.unit_cost if entry and entry.unit_cost is not None else default_unit_cost
    supplier_until = add_months(utcnow(), supplier_months) if supplier_months else None
    serial = ProductSerial(
        company_id=company_id,
        product_id=product.id,
        variant_id=variant_id,
        store_id=store_id,
        serial_number=serial_number,
        imei=(entry.imei.strip() if entry and entry.imei else None),
        status="in_stock",
        cost_price=unit_cost,
        supplier_warranty_months=supplier_months,
        supplier_warranty_until=supplier_until,
        customer_warranty_months=customer_months,
        supplier_id=(entry.supplier_id if entry and entry.supplier_id else default_supplier_id),
        condition_grade=(entry.condition_grade if entry else None),
        battery_health=(entry.battery_health if entry else None),
        battery_cycle_count=(entry.battery_cycle_count if entry else None),
        condition_report=(entry.condition_report if entry else None),
        purchase_order_id=purchase_order_id,
    )
    db.add(serial)
    await db.flush()
    if entry and (entry.condition_grade is not None or entry.battery_health is not None or entry.battery_cycle_count is not None or entry.condition_report is not None):
        stage_serial_condition(db, company_id, serial, user_id)
    return serial


@router.post("/inventory/{product_id}/restock", response_model=InventoryRead, tags=["inventory"])
async def restock_inventory(product_id: UUID, payload: InventoryRestockRequest, context: StoreContext = Depends(get_store_context), membership: Membership = inventory_roles, db: AsyncSession = Depends(get_db)) -> InventoryRead:
    await require_plan_feature(db, membership.company_id, "inventory_management")
    product_result = await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id, Product.is_active.is_(True)))
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if product.track_serials and not payload.variant_id and await product_has_variants(db, product.id):
        # An unattributed unit is counted on the product row, which a variant
        # product never shows, so it would be stock nobody can sell.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose a variant to receive into")
    detail = payload.reason or (f"Received from {payload.supplier}" if payload.supplier else "Stock received")
    serial_values: list[str] = []
    entries_by_number: dict[str, InventoryRestockSerialInput] = {}
    if payload.serials is not None:
        if not product.track_serials:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Product does not track serials")
        for entry in payload.serials:
            number = entry.serial_number.strip()
            if not number:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial number is required")
            if number in entries_by_number:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate serial numbers in request")
            entries_by_number[number] = entry
        serial_values = list(entries_by_number)
        if payload.quantity != int(payload.quantity) or len(serial_values) != int(payload.quantity):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide one serial per unit received")
        clashes = (await db.execute(select(ProductSerial.serial_number).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number.in_(serial_values)))).scalars().all()
        if clashes:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial already exists: {clashes[0]}")
        entry_supplier_ids = {entry.supplier_id for entry in entries_by_number.values() if entry.supplier_id}
        if entry_supplier_ids:
            found_suppliers = set((await db.execute(select(Supplier.id).where(Supplier.id.in_(entry_supplier_ids), Supplier.company_id == membership.company_id))).scalars().all())
            if entry_supplier_ids - found_suppliers:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier not found")
    elif payload.serial_numbers:
        if not product.track_serials:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Product does not track serials")
        serial_values = [value.strip() for value in payload.serial_numbers if value.strip()]
        if len(serial_values) != len(set(serial_values)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate serial numbers in request")
        if payload.quantity != int(payload.quantity) or len(serial_values) != int(payload.quantity):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide one serial per unit received")
        clashes = (await db.execute(select(ProductSerial.serial_number).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number.in_(serial_values)))).scalars().all()
        if clashes:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial already exists: {clashes[0]}")
    elif product.track_serials:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide one serial per unit received")
    customer_months = payload.customer_warranty_months if payload.customer_warranty_months is not None else payload.supplier_warranty_months
    # Movement cost is a batch aggregate; per-unit costs live on the serials. When
    # only per-unit costs are supplied, record their average so the ledger is not blank.
    movement_unit_cost = payload.unit_cost
    entry_costs = [entry.unit_cost for entry in entries_by_number.values() if entry.unit_cost is not None]
    if entry_costs:
        movement_unit_cost = (sum(entry_costs) / Decimal(len(entry_costs))).quantize(Decimal("0.01"))
    if payload.variant_id:
        variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == payload.variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
        if not variant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
        balance_result = await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id == variant.id).with_for_update())
        balance = balance_result.scalar_one_or_none()
        if not balance:
            balance = VariantInventoryBalance(store_id=context.store.id, variant_id=variant.id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
        balance.on_hand += payload.quantity
        db.add(StockMovement(store_id=context.store.id, product_id=product.id, variant_id=variant.id, quantity=payload.quantity, movement_type="restock", reason=detail, reference_id=payload.reference or payload.supplier, unit_cost=movement_unit_cost, created_by=context.user.id))
        if balance.on_hand <= (balance.reorder_point or 10):
            await notify_company_managers(db, membership.company_id, context.store.id, "low_stock", f"Low stock: {product.name} · {variant.name}", f"Only {balance.on_hand} left (reorder point {balance.reorder_point or 10})")
        for serial_number in serial_values:
            await create_received_serial(db, company_id=membership.company_id, store_id=context.store.id, product=product, variant_id=variant.id, serial_number=serial_number, entry=entries_by_number.get(serial_number), default_unit_cost=payload.unit_cost, default_supplier_months=payload.supplier_warranty_months, default_customer_months=customer_months, user_id=context.user.id)
        await db.commit()
        return await inventory_for_product(db, context.store.id, product)
    balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id).with_for_update())
    balance = balance_result.scalar_one_or_none()
    if not balance:
        balance = InventoryBalance(store_id=context.store.id, product_id=product.id, on_hand=0, reorder_point=10)
        db.add(balance)
        await db.flush()
    balance.on_hand += payload.quantity
    db.add(StockMovement(store_id=context.store.id, product_id=product.id, quantity=payload.quantity, movement_type="restock", reason=detail, reference_id=payload.reference or payload.supplier, unit_cost=movement_unit_cost, created_by=context.user.id))
    if balance.on_hand <= (balance.reorder_point or 10):
        await notify_company_managers(db, membership.company_id, context.store.id, "low_stock", f"Low stock: {product.name}", f"Only {balance.on_hand} left (reorder point {balance.reorder_point or 10})")
    for serial_number in serial_values:
        await create_received_serial(db, company_id=membership.company_id, store_id=context.store.id, product=product, variant_id=None, serial_number=serial_number, entry=entries_by_number.get(serial_number), default_unit_cost=payload.unit_cost, default_supplier_months=payload.supplier_warranty_months, default_customer_months=customer_months, user_id=context.user.id)
    await db.commit()
    return await inventory_for_product(db, context.store.id, product)


@router.post("/inventory/{product_id}/variant-transfer", response_model=InventoryRead, tags=["inventory"])
async def transfer_variant_stock(product_id: UUID, payload: VariantStockTransferRequest, context: StoreContext = Depends(get_store_context), membership: Membership = inventory_roles, db: AsyncSession = Depends(get_db)) -> InventoryRead:
    """Move stock between two variants of the same product in one atomic step.

    This is the fix for a mis-entered balance: instead of setting each variant
    separately (where the total can silently drift), the source is decremented
    and the destination incremented by the same amount, and both movements are
    recorded so the correction stays auditable.
    """
    await require_plan_feature(db, membership.company_id, "inventory_management")
    product_result = await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id, Product.is_active.is_(True)))
    product = product_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if payload.from_variant_id == payload.to_variant_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source and destination variants must be different")
    if product.track_serials:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This product tracks serials; reassign the serial to the correct variant instead of moving stock")
    variant_ids = [payload.from_variant_id, payload.to_variant_id]
    variant_rows = (await db.execute(select(ProductVariant).where(ProductVariant.id.in_(variant_ids), ProductVariant.product_id == product.id))).scalars().all()
    variants = {variant.id: variant for variant in variant_rows}
    if len(variants) != 2:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
    # Lock both balances in a stable (variant_id) order so simultaneous transfers
    # in opposite directions cannot deadlock.
    locked = await db.execute(
        select(VariantInventoryBalance)
        .where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id.in_(variant_ids))
        .order_by(VariantInventoryBalance.variant_id)
        .with_for_update()
    )
    balances = {row.variant_id: row for row in locked.scalars().all()}
    source = balances.get(payload.from_variant_id)
    source_on_hand = source.on_hand if source else Decimal("0")
    if source_on_hand < payload.quantity:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock: {variants[payload.from_variant_id].name} has only {source_on_hand}")
    if source is None:
        source = VariantInventoryBalance(store_id=context.store.id, variant_id=payload.from_variant_id, on_hand=0, reorder_point=10)
        db.add(source)
        await db.flush()
    target = balances.get(payload.to_variant_id)
    if target is None:
        target = VariantInventoryBalance(store_id=context.store.id, variant_id=payload.to_variant_id, on_hand=0, reorder_point=10)
        db.add(target)
        await db.flush()
    source.on_hand -= payload.quantity
    target.on_hand += payload.quantity
    reference = f"VTR-{now_utc():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    db.add(StockMovement(store_id=context.store.id, product_id=product.id, variant_id=source.variant_id, quantity=-payload.quantity, movement_type="variant_transfer_out", reason=payload.reason, reference_id=reference, created_by=context.user.id))
    db.add(StockMovement(store_id=context.store.id, product_id=product.id, variant_id=target.variant_id, quantity=payload.quantity, movement_type="variant_transfer_in", reason=payload.reason, reference_id=reference, created_by=context.user.id))
    if source.on_hand <= (source.reorder_point or 10):
        await notify_company_managers(db, membership.company_id, context.store.id, "low_stock", f"Low stock: {product.name} · {variants[payload.from_variant_id].name}", f"Only {source.on_hand} left (reorder point {source.reorder_point or 10})")
    await log_audit(db, membership, context.store.id, "variant_stock_transferred", "inventory", entity_id=product.id, details={"reference": reference, "from_variant_id": str(payload.from_variant_id), "to_variant_id": str(payload.to_variant_id), "quantity": str(payload.quantity), "reason": payload.reason}, user=context.user)
    await record_activity(db, "inventory.variant_transferred", company_id=membership.company_id, store_id=context.store.id, details={"company": await _company_name(db, membership.company_id), "product": product.name, "from_variant": variants[payload.from_variant_id].name, "to_variant": variants[payload.to_variant_id].name, "quantity": str(payload.quantity), "reference": reference})
    await db.commit()
    return await inventory_for_product(db, context.store.id, product)


@router.post("/inventory/transfers", tags=["inventory"])
async def transfer_stock(payload: StockTransferCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = inventory_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, membership.company_id, "inventory_management")
    if payload.to_store_id == context.store.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source and destination stores must be different")
    to_store_result = await db.execute(select(Store).where(Store.id == payload.to_store_id, Store.company_id == membership.company_id, Store.is_active.is_(True)))
    to_store = to_store_result.scalar_one_or_none()
    if not to_store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Destination store not found")
    if membership.role != "owner":
        allowed = set(await get_membership_stores(db, membership.id))
        if payload.to_store_id not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to the destination store")
    keys = [(item.product_id, item.variant_id) for item in payload.items]
    if len(keys) != len(set(keys)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate items in transfer")
    product_ids = {item.product_id for item in payload.items}
    products_result = await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.id.in_(product_ids), Product.is_active.is_(True)))
    products = {product.id: product for product in products_result.scalars().all()}
    if len(products) != len(product_ids):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more products are not available")
    store_ids = [context.store.id, payload.to_store_id]
    variant_ids = {item.variant_id for item in payload.items if item.variant_id}
    variants: dict[UUID, ProductVariant] = {}
    variant_map: dict[tuple[UUID, UUID], VariantInventoryBalance] = {}
    if variant_ids:
        variants_result = await db.execute(select(ProductVariant).where(ProductVariant.id.in_(variant_ids), ProductVariant.is_active.is_(True)))
        variants = {variant.id: variant for variant in variants_result.scalars().all()}
        if len(variants) != len(variant_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more variants are not available")
        for item in payload.items:
            if item.variant_id and variants[item.variant_id].product_id != item.product_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant does not match its product")
        # Lock variant balances in a consistent order (variant, store) to avoid deadlocks
        # between opposite-direction transfers running at the same time.
        variant_rows = await db.execute(
            select(VariantInventoryBalance)
            .where(VariantInventoryBalance.store_id.in_(store_ids), VariantInventoryBalance.variant_id.in_(variant_ids))
            .order_by(VariantInventoryBalance.variant_id, VariantInventoryBalance.store_id)
            .with_for_update()
        )
        variant_map = {(row.store_id, row.variant_id): row for row in variant_rows.scalars().all()}
    # Lock product-level balances in a consistent order (product, store) to avoid deadlocks
    # between opposite-direction transfers running at the same time.
    balances_result = await db.execute(
        select(InventoryBalance)
        .where(InventoryBalance.store_id.in_(store_ids), InventoryBalance.product_id.in_(product_ids))
        .order_by(InventoryBalance.product_id, InventoryBalance.store_id)
        .with_for_update()
    )
    balance_map: dict[tuple[UUID, UUID], InventoryBalance] = {}
    for balance in balances_result.scalars().all():
        balance_map[(balance.store_id, balance.product_id)] = balance

    # Serial-tracked products move real serial units, so the caller must say
    # which ones. Validate them against the source store before touching balances.
    serial_values = [value.strip() for item in payload.items for value in (item.serial_numbers or []) if value.strip()]
    if len(serial_values) != len(set(serial_values)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate serial numbers in transfer")
    serials_by_item: dict[tuple[UUID, UUID | None], list[ProductSerial]] = {}
    if serial_values:
        serial_rows = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == membership.company_id, ProductSerial.serial_number.in_(serial_values)).with_for_update())).scalars().all()
        by_number = {row.serial_number: row for row in serial_rows}
        missing = next((value for value in serial_values if value not in by_number), None)
        if missing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown serial: {missing}")
        for item in payload.items:
            for value in (item.serial_numbers or []):
                value = value.strip()
                if not value:
                    continue
                serial = by_number[value]
                if serial.status != "in_stock":
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Serial {value} is not in stock")
                if serial.store_id != context.store.id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Serial {value} is not at {context.store.name}")
                if serial.product_id != item.product_id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Serial {value} does not belong to this product")
                if serial.variant_id != item.variant_id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Serial {value} does not belong to the chosen variant")
                serials_by_item.setdefault((item.product_id, item.variant_id), []).append(serial)
    for item in payload.items:
        product = products[item.product_id]
        provided = len(item.serial_numbers or [])
        if product.track_serials:
            if item.quantity != int(item.quantity) or provided != int(item.quantity):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Provide one serial per unit transferred for {product.name}")
        elif provided:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{product.name} does not track serials")

    def source_on_hand(item: StockTransferItemRequest) -> Decimal:
        if item.variant_id:
            row = variant_map.get((context.store.id, item.variant_id))
            return row.on_hand if row else Decimal("0")
        row = balance_map.get((context.store.id, item.product_id))
        return row.on_hand if row else Decimal("0")

    shortage = next(
        (
            f"{products[item.product_id].name} · {variants[item.variant_id].name}" if item.variant_id else products[item.product_id].name
            for item in payload.items
            if source_on_hand(item) < item.quantity
        ),
        None,
    )
    if shortage:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock at {context.store.name} for {shortage}")
    reference = f"TRF-{now_utc():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    moved = []
    for item in payload.items:
        product = products[item.product_id]
        for serial in serials_by_item.get((item.product_id, item.variant_id), []):
            serial.store_id = payload.to_store_id
        if item.variant_id:
            variant = variants[item.variant_id]
            label = f"{product.name} · {variant.name}"
            source = variant_map.get((context.store.id, variant.id))
            if source is None:
                source = VariantInventoryBalance(store_id=context.store.id, variant_id=variant.id, on_hand=0, reorder_point=10)
                db.add(source)
                await db.flush()
                variant_map[(context.store.id, variant.id)] = source
            target = variant_map.get((payload.to_store_id, variant.id))
            if target is None:
                target = VariantInventoryBalance(store_id=payload.to_store_id, variant_id=variant.id, on_hand=0, reorder_point=10)
                db.add(target)
                await db.flush()
                variant_map[(payload.to_store_id, variant.id)] = target
            source.on_hand -= item.quantity
            target.on_hand += item.quantity
            transfer_cost = await weighted_average_cost(db, context.store.id, product.id, variant.id)
            db.add(StockMovement(store_id=context.store.id, product_id=product.id, variant_id=variant.id, quantity=-item.quantity, movement_type="transfer_out", reason="stock_transfer", reference_id=reference, unit_cost=transfer_cost, created_by=context.user.id))
            db.add(StockMovement(store_id=payload.to_store_id, product_id=product.id, variant_id=variant.id, quantity=item.quantity, movement_type="transfer_in", reason="stock_transfer", reference_id=reference, unit_cost=transfer_cost, created_by=context.user.id))
            if source.on_hand <= (source.reorder_point or 10):
                await notify_company_managers(db, membership.company_id, context.store.id, "low_stock", f"Low stock: {label}", f"Only {source.on_hand} left (reorder point {source.reorder_point or 10})")
            moved.append({"product_id": str(product.id), "product_name": product.name, "variant_id": str(variant.id), "variant_name": variant.name, "quantity": item.quantity, "serials": [serial.serial_number for serial in serials_by_item.get((item.product_id, item.variant_id), [])]})
        else:
            source = balance_map[(context.store.id, product.id)]
            target = balance_map.get((payload.to_store_id, product.id))
            if target is None:
                target = InventoryBalance(store_id=payload.to_store_id, product_id=product.id, on_hand=0, reorder_point=10)
                db.add(target)
                await db.flush()
            source.on_hand -= item.quantity
            target.on_hand += item.quantity
            transfer_cost = await weighted_average_cost(db, context.store.id, product.id, None)
            db.add(StockMovement(store_id=context.store.id, product_id=product.id, quantity=-item.quantity, movement_type="transfer_out", reason="stock_transfer", reference_id=reference, unit_cost=transfer_cost, created_by=context.user.id))
            db.add(StockMovement(store_id=payload.to_store_id, product_id=product.id, quantity=item.quantity, movement_type="transfer_in", reason="stock_transfer", reference_id=reference, unit_cost=transfer_cost, created_by=context.user.id))
            if source.on_hand <= (source.reorder_point or 10):
                await notify_company_managers(db, membership.company_id, context.store.id, "low_stock", f"Low stock: {product.name}", f"Only {source.on_hand} left (reorder point {source.reorder_point or 10})")
            moved.append({"product_id": str(product.id), "product_name": product.name, "quantity": item.quantity, "serials": [serial.serial_number for serial in serials_by_item.get((item.product_id, item.variant_id), [])]})
    note = (payload.note or "").strip() or None
    await log_audit(db, membership, context.store.id, "stock_transferred_out", "inventory", entity_id=None, details={"reference": reference, "to_store_id": str(payload.to_store_id), "note": note}, user=context.user)
    await log_audit(db, membership, payload.to_store_id, "stock_transferred_in", "inventory", entity_id=None, details={"reference": reference, "from_store_id": str(context.store.id), "note": note}, user=context.user)
    await notify_company_managers(db, membership.company_id, payload.to_store_id, "stock_transfer", f"Incoming stock transfer", f"{len(moved)} item(s) in transit from {context.store.name}")
    await record_activity(db, "inventory.transferred", company_id=membership.company_id, store_id=context.store.id, details={"company": await _company_name(db, membership.company_id), "from_store": context.store.name, "to_store": to_store.name, "items": f"{len(moved)} item(s)", "reference": reference})
    await db.commit()
    return {"reference": reference, "from_store_id": str(context.store.id), "from_store_name": context.store.name, "to_store_id": str(payload.to_store_id), "to_store_name": to_store.name, "items": moved, "note": note}


async def order_paid_total(db: AsyncSession, order_id: UUID) -> Decimal:
    """Sum the settled payments on an order.

    A split cash + KHQR order settles in more than one payment row, so a single
    ``paid`` webhook is not enough to finalize it; completion waits until every
    tender has settled.
    """
    paid = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.order_id == order_id, Payment.status == "paid"))
    return Decimal(paid or 0)


async def settle_order_after_payment(db: AsyncSession, order: Order, approved_at: datetime | None = None) -> bool:
    """Finalize an order whose payment(s) have just settled.

    A full settlement completes the sale. A deposit reservation whose deposit is
    now covered opens for pickup instead: the balance is collected later through
    ``POST /orders/{id}/collect``, so the order never completes on the deposit
    alone. Safe to call repeatedly.
    """
    await db.flush()
    paid = await order_paid_total(db, order.id)
    if paid >= order.total:
        completed = await complete_order(db, order.id, approved_at)
        shortfall = getattr(completed, "stock_shortfall", None)
        if shortfall:
            order.stock_shortfall = shortfall
        return True
    if (
        order.status == "payment_pending"
        and order.pickup_at is not None
        and order.deposit is not None
        and order.deposit > 0
        and paid >= order.deposit
    ):
        order.status = "pending_pickup"
        return True
    return False


def order_read(order: Order) -> OrderRead:
    payment_tenders = [tender for tender in order.tenders if tender.kind == "payment"]
    change_tender = next((tender for tender in order.tenders if tender.kind == "change"), None)
    amount_paid = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
    # A balance only matters while an order is still collecting; terminal states
    # always read as fully settled so the UI never offers to collect.
    balance_due = order.total - amount_paid
    if balance_due < 0 or order.status in ("paid", "cancelled", "refunded", "payment_expired", "reservation_expired"):
        balance_due = Decimal("0.00")
    return OrderRead(
        id=order.id,
        store_id=order.store_id,
        order_number=order.order_number,
        status=order.status,
        source=order.source,
        customer_name=order.customer_name,
        currency_code=order.currency_code,
        subtotal=order.subtotal,
        discount=order.discount,
        tax=order.tax,
        total=order.total,
        tip=order.tip,
        loyalty_awarded=int(order.loyalty_awarded or 0),
        redeemed_points=int(order.redeemed_points or 0),
        order_type=order.order_type,
        table_id=order.table_id,
        deposit=order.deposit,
        amount_paid=amount_paid,
        balance_due=balance_due,
        pickup_at=order.pickup_at,
        pickup_note=order.pickup_note,
        reservation_expires_at=order.reservation_expires_at,
        stock_held=order.stock_held,
        delivery_status=order.delivery_status,
        driver_name=order.driver_name,
        delivery_address=order.delivery_address,
        delivery_notes=order.delivery_notes,
        assigned_at=order.assigned_at,
        delivered_at=order.delivered_at,
        created_at=order.created_at,
        paid_at=order.paid_at,
        recorded_at=order.recorded_at,
        refunded_amount=sum((refund.total for refund in order.refunds), Decimal("0.00")),
        customer=CustomerBriefRead(id=order.customer.id, name=order.customer.name, phone=order.customer.phone, email=order.customer.email) if order.customer else None,
        items=[{"id": item.id, "product_id": item.product_id, "variant_id": item.variant_id, "variant_name": item.variant_name, "attributes": item.attributes, "modifiers": item.modifiers, "serials": [serial.serial_number for serial in item.serials], "condition_grade": item.condition_grade, "product_name": item.product_name, "sku": item.sku, "unit_price": item.unit_price, "quantity": item.quantity, "line_total": item.line_total, "combo_id": item.combo_id, "combo_name": item.combo_name, "combo_components": item.combo_components, "seat": item.seat, "course": item.course} for item in order.items],
        payments=[PaymentRead.model_validate(payment) for payment in order.payments],
        tenders=[OrderTenderRead.model_validate(tender) for tender in order.tenders],
        tendered_base_amount=sum((tender.base_amount for tender in payment_tenders), Decimal("0.00")),
        change_amount=change_tender.amount if change_tender else Decimal("0.00"),
        change_currency_code=change_tender.currency_code if change_tender else None,
    )


async def order_by_id(db: AsyncSession, order_id: UUID, *, for_update: bool = False) -> Order:
    statement = select(Order).where(Order.id == order_id).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.refunds), selectinload(Order.customer))
    if for_update:
        # Serializes two managers settling the same stuck sale at once.
        statement = statement.with_for_update()
    result = await db.execute(statement)
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


# A missed sale is usually keyed the next working day; anything older is a data
# correction, and backdating moves revenue between tax periods.
SALE_BACKDATE_DAYS = 3


async def _backdated_sale_at(payload: OrderCreateRequest, context: StoreContext, db: AsyncSession) -> datetime | None:
    """Resolve ``sale_date`` into the instant the sale should carry.

    The time of day is kept so the sale sits inside the trading day rather than
    at midnight, which can fall outside a same-day report window in some
    timezones.
    """
    if payload.sale_date is None:
        return None
    permitted = context.membership.role in ("owner", "manager")
    if not permitted:
        permitted = "sales.backdate" in set(await member_permissions(db, context.membership))
    if not permitted:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role cannot backdate a sale")
    if not (payload.backdate_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Give a reason for the backdated sale")
    tz = _store_timezone(context.store)
    today = datetime.now(tz).date()
    if payload.sale_date > today:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A sale cannot be dated in the future")
    if payload.sale_date < today - timedelta(days=SALE_BACKDATE_DAYS):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"A sale can be dated at most {SALE_BACKDATE_DAYS} days back")
    return datetime.combine(payload.sale_date, datetime.now(tz).timetz()).astimezone(timezone.utc)


@router.post("/orders", response_model=OrderRead, status_code=status.HTTP_201_CREATED, tags=["orders"])
async def create_order(payload: OrderCreateRequest, context: StoreContext = Depends(get_store_context), _sales: Membership = sales_roles, db: AsyncSession = Depends(get_db)) -> OrderRead:
    if payload.client_order_id:
        # Idempotency key for offline replay: a repeated create returns the order
        # already made for this key instead of creating a duplicate.
        prior = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.client_order_id == payload.client_order_id).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.refunds), selectinload(Order.customer)))).scalar_one_or_none()
        if prior is not None:
            return order_read(prior)
    await ensure_transaction_available(db, context.membership.company_id)
    if payload.tenders and payload.payment_method:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Use tenders or payment_method, not both")
    if any(item.unit_price is not None for item in payload.items):
        # Re-pricing a line is a manager decision: a cashier must not be able to
        # change what a customer is charged. A custom role can be granted it.
        allowed = context.membership.role in ("owner", "manager")
        if not allowed:
            allowed = "sales.price_override" in set(await member_permissions(db, context.membership))
        if not allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role cannot set a line price")
    combo_ids = [item.combo_id for item in payload.items if item.combo_id]
    combos: dict[UUID, Combo] = {}
    if combo_ids:
        combo_rows = (await db.execute(select(Combo).where(Combo.id.in_(combo_ids), Combo.company_id == context.membership.company_id, Combo.is_active.is_(True)).options(selectinload(Combo.items), selectinload(Combo.groups).selectinload(ComboGroup.options)))).scalars().all()
        combos = {combo.id: combo for combo in combo_rows}
        if len(combos) != len(set(combo_ids)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more combos are not available")
    # A combo line sells its components, so load every direct product plus every
    # combo component and check stock for all of them together.
    product_ids = [item.product_id for item in payload.items if item.product_id]
    product_ids += [combo_item.product_id for combo in combos.values() for combo_item in combo.items]
    product_ids += [option.product_id for combo in combos.values() for group in combo.groups for option in group.options]
    product_ids = list(dict.fromkeys(product_ids))
    products_result = await db.execute(select(Product).where(Product.company_id == context.membership.company_id, Product.id.in_(product_ids), Product.is_active.is_(True)))
    products = {product.id: product for product in products_result.scalars().all()}
    if len(products) != len(set(product_ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more products are not available")
    base_currency = await require_enabled_currency(db, context.membership.company_id, context.store.currency_code)
    # A client can send any Decimal for a discount or a tip. On a currency with no
    # subunit a fractional amount is not money, and rounding it away later hides the
    # mistake; refuse it at the boundary, as exchange-rate amounts already are.
    for label, amount in (("Discount", payload.discount), ("Tip", payload.tip)):
        if amount and amount != round_currency(amount, base_currency.decimal_places):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{label} must use {base_currency.decimal_places} decimal place(s) for {base_currency.code}",
            )
    balances_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id.in_(product_ids)).with_for_update())
    balances = {balance.product_id: balance for balance in balances_result.scalars().all()}
    requested_serials = [value.strip() for item in payload.items for value in (item.serial_numbers or [])]
    if len(requested_serials) != len(set(requested_serials)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Each serial number can only be sold once per order")
    requested_variant_ids = [item.variant_id for item in payload.items if item.variant_id]
    requested_variant_ids += [combo_item.variant_id for combo in combos.values() for combo_item in combo.items if combo_item.variant_id]
    requested_variant_ids += [option.variant_id for combo in combos.values() for group in combo.groups for option in group.options if option.variant_id]
    requested_variant_ids = list(dict.fromkeys(requested_variant_ids))
    variants: dict[UUID, ProductVariant] = {}
    variant_balances: dict[UUID, VariantInventoryBalance] = {}
    if requested_variant_ids:
        variants_result = await db.execute(select(ProductVariant).where(ProductVariant.id.in_(requested_variant_ids), ProductVariant.is_active.is_(True)))
        variants = {variant.id: variant for variant in variants_result.scalars().all()}
        variant_balances_result = await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id.in_(requested_variant_ids)).with_for_update())
        variant_balances = {balance.variant_id: balance for balance in variant_balances_result.scalars().all()}
    group_ids = {product.modifier_group_id for product in products.values() if product.modifier_group_id}
    modifier_by_group_name: dict[tuple[UUID, str], Modifier] = {}
    if group_ids:
        modifier_rows = (await db.execute(select(Modifier).where(Modifier.group_id.in_(group_ids)))).scalars().all()
        modifier_by_group_name = {(row.group_id, row.name): row for row in modifier_rows}
    subtotal = Decimal("0.00")
    item_rows: list[OrderItem] = []
    line_serials: list[list[ProductSerial]] = []
    for requested in payload.items:
        if requested.combo_id:
            if requested.unit_price is not None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A combo line cannot be re-priced")
            combo = combos[requested.combo_id]

            def resolve_component(product_id, variant_id, quantity):
                component_product = products.get(product_id)
                if component_product is None:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Combo {combo.name} has an unavailable component")
                needed = quantity * requested.quantity
                if variant_id:
                    component_variant = variants.get(variant_id)
                    if not component_variant or component_variant.product_id != product_id:
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Combo {combo.name} has an unavailable variant")
                    component_balance = variant_balances.get(variant_id)
                    if not component_balance or component_balance.on_hand < needed:
                        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {component_product.name}")
                    component_unit_price = component_variant.price if component_variant.price is not None else component_product.price
                    return {"product_id": str(product_id), "variant_id": str(component_variant.id), "name": component_product.name, "variant_name": component_variant.name, "sku": component_variant.sku, "quantity": str(quantity), "unit_price": str(component_unit_price)}
                component_balance = balances.get(product_id)
                if not component_balance or component_balance.on_hand < needed:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {component_product.name}")
                return {"product_id": str(product_id), "variant_id": None, "name": component_product.name, "variant_name": None, "sku": component_product.sku, "quantity": str(quantity), "unit_price": str(component_product.price)}

            components: list[dict] = []
            for component in sorted(combo.items, key=lambda row: (row.position, str(row.id))):
                components.append(resolve_component(component.product_id, component.variant_id, component.quantity))

            groups_by_id = {group.id: group for group in combo.groups}
            selections_by_group: dict[UUID, list] = {}
            for selection in requested.combo_selections:
                if selection.group_id not in groups_by_id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Combo {combo.name} has no such choice group")
                selections_by_group.setdefault(selection.group_id, []).append(selection)

            extra_unit_price = Decimal("0.00")
            for group in sorted(combo.groups, key=lambda row: (row.position, str(row.id))):
                group_selections = selections_by_group.get(group.id, [])
                selected_total = sum((selection.quantity for selection in group_selections), Decimal("0"))
                if selected_total < group.min_select or selected_total > group.max_select:
                    expected = str(group.min_select) if group.min_select == group.max_select else f"{group.min_select}-{group.max_select}"
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Choose {expected} for {group.name}")
                options_by_id = {option.id: option for option in group.options}
                for selection in group_selections:
                    option = options_by_id.get(selection.option_id)
                    if option is None:
                        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"That option is not available for {group.name}")
                    record = resolve_component(option.product_id, option.variant_id, selection.quantity)
                    record["group_id"] = str(group.id)
                    record["group_name"] = group.name
                    components.append(record)
                    extra_unit_price += option.price_delta * selection.quantity

            if not components:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Combo {combo.name} has no components")
            lead_product_id = UUID(components[0]["product_id"])
            lead_product = products[lead_product_id]
            unit_price = combo.price + extra_unit_price
            line_total = (unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            subtotal += line_total
            item_rows.append(OrderItem(product_id=lead_product_id, product_name=combo.name, sku=(combo.sku or lead_product.sku), attributes=None, modifiers=None, unit_price=unit_price, quantity=requested.quantity, line_total=line_total, combo_id=combo.id, combo_name=combo.name, combo_components=components, seat=requested.seat, course=requested.course))
            line_serials.append([])
            continue
        product = products[requested.product_id]
        if product.track_serials and not requested.serial_numbers:
            # The serial is the unit. A tracked line without one cannot identify
            # what left the shelf, even if a legacy balance says stock exists.
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Select a serial number for {product.name}")
        if product.track_serials and not requested.variant_id and await product_has_variants(db, product.id):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Choose a variant for {product.name}")
        serials_for_line: list[ProductSerial] = []
        if requested.serial_numbers:
            await release_stale_reservations_for_serials(db, context.membership.company_id, [value.strip() for value in requested.serial_numbers])
            if len(requested.serial_numbers) != requested.quantity:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Provide one serial per unit for {product.name}")
            serial_rows = (await db.execute(select(ProductSerial).where(ProductSerial.company_id == context.membership.company_id, ProductSerial.product_id == product.id, ProductSerial.status == "in_stock", (ProductSerial.store_id == context.store.id) | (ProductSerial.store_id.is_(None)), ProductSerial.serial_number.in_([value.strip() for value in requested.serial_numbers])).with_for_update())).scalars().all()
            if len(serial_rows) != requested.quantity:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial not available for {product.name}")
            if requested.variant_id and any(serial.variant_id not in (None, requested.variant_id) for serial in serial_rows):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial does not match variant for {product.name}")
            serials_for_line = list(serial_rows)
        line_serials.append(serials_for_line)
        modifier_delta = sum((entry.price_delta for entry in requested.modifiers), Decimal("0.00"))
        modifier_snapshot = []
        for entry in requested.modifiers:
            record: dict = {"name": entry.name, "price_delta": str(entry.price_delta)}
            meta = modifier_by_group_name.get((product.modifier_group_id, entry.name)) if product.modifier_group_id else None
            if meta and meta.ingredient_product_id:
                record["ingredient_product_id"] = str(meta.ingredient_product_id)
                record["ingredient_quantity"] = meta.quantity
            modifier_snapshot.append(record)
        modifier_snapshot = modifier_snapshot or None
        if requested.variant_id:
            variant = variants.get(requested.variant_id)
            if not variant or variant.product_id != product.id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Variant not available for {product.name}")
            for serial in serials_for_line:
                if serial.variant_id is None:
                    serial.variant_id = variant.id
                    # A serial received without a variant was never counted into a
                    # variant balance; count it now so this sale can draw it down.
                    await adjust_serial_stock(db, context.store.id, product, variant.id, 1, "restock", "serial_attributed", context.user.id)
            variant_balance = variant_balances.get(variant.id)
            # A serial-tracked line is validated by the serials already selected
            # above; the balance is only the write model and may lag a repair.
            # A non-inventory line (a service such as repair labour) has no shelf
            # count to check.
            if product.track_inventory and not product.track_serials and (not variant_balance or variant_balance.on_hand < requested.quantity):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {product.name} · {variant.name}")
            unit_price = (requested.unit_price if requested.unit_price is not None else (variant.price if variant.price is not None else product.price)) + modifier_delta
            line_total = (unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            subtotal += line_total
            item_rows.append(OrderItem(product_id=product.id, product_name=product.name, sku=variant.sku, variant_id=variant.id, variant_name=variant.name, attributes=dict(variant.attributes) if variant.attributes else None, modifiers=modifier_snapshot, unit_price=unit_price, quantity=requested.quantity, line_total=line_total, seat=requested.seat, course=requested.course))
        else:
            balance = balances.get(product.id)
            if product.track_inventory and not product.track_serials and (not balance or balance.on_hand < requested.quantity):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {product.name}")
            unit_price = (requested.unit_price if requested.unit_price is not None else product.price) + modifier_delta
            line_total = (unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            subtotal += line_total
            item_rows.append(OrderItem(product_id=product.id, product_name=product.name, sku=product.sku, attributes=dict(product.attributes) if product.attributes else None, modifiers=modifier_snapshot, unit_price=unit_price, quantity=requested.quantity, line_total=line_total, seat=requested.seat, course=requested.course))
    # Loyalty redemption: deduct the customer's points and add their value to the
    # discount. The deduction rides this transaction, so an abandoned checkout
    # (which never creates an order) deducts nothing.
    redeem_points = int(payload.redeem_points or 0)
    effective_discount = payload.discount
    if redeem_points > 0:
        await require_plan_feature(db, context.membership.company_id, "loyalty")
        if not payload.customer_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Attach a customer to redeem points")
        loyalty_prefs = dict(context.store.preferences or {})
        redeem_rate = Decimal(str(loyalty_prefs.get("loyalty_pts_per_usd", 1)))
        if not loyalty_prefs.get("loyalty_enabled", True) or redeem_rate <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Loyalty is not enabled for this store")
        redeemed_customer = (await db.execute(select(Customer).where(Customer.id == payload.customer_id, Customer.company_id == context.membership.company_id).with_for_update())).scalar_one_or_none()
        if not redeemed_customer:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
        if redeemed_customer.points < redeem_points:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Customer only has {int(redeemed_customer.points)} points")
        # Never redeem more than the order is worth after any manual discount.
        max_redeemable = subtotal - payload.discount
        max_points = int(max_redeemable * redeem_rate) if max_redeemable > 0 else 0
        if redeem_points > max_points:
            redeem_points = max_points
        if redeem_points <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order total is too small to redeem points")
        redemption_value = (Decimal(redeem_points) / redeem_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        effective_discount = (payload.discount + redemption_value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        redeemed_customer.points = redeemed_customer.points - redeem_points
    if effective_discount > subtotal:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Discount cannot exceed subtotal")
    store_prefs = dict(context.store.preferences or {})
    tax_inclusive = bool(store_prefs.get("tax_inclusive", False))
    prefix = (str(store_prefs.get("receipt_prefix") or "CHM").strip().upper()[:6]) or "CHM"
    tax_rate = context.store.service_tax_rate
    if tax_inclusive:
        total = (subtotal - effective_discount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        tax = (total * tax_rate / (Decimal("100") + tax_rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        taxable = total - tax
    else:
        taxable = subtotal - effective_discount
        tax = (taxable * tax_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total = taxable + tax
    if any((products.get(row.product_id).tax_rate if products.get(row.product_id) else None) is not None for row in item_rows):
        tax = Decimal("0.00")
        total = Decimal("0.00")
        for row in item_rows:
            rate = products[row.product_id].tax_rate if row.product_id in products else None
            if rate is None:
                rate = context.store.service_tax_rate
            line_discount = (effective_discount * row.line_total / subtotal).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if subtotal > 0 and effective_discount > 0 else Decimal("0.00")
            base = row.line_total - line_discount
            if tax_inclusive:
                line_tax = (base * rate / (Decimal("100") + rate)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                total += base
            else:
                line_tax = (base * rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                total += base + line_tax
            tax += line_tax
        taxable = total - tax
    if payload.tip > 0 and not store_prefs.get("allow_tip", True):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tips are disabled for this store")
    if not store_prefs.get("charge_tax", True):
        tax = Decimal("0.00")
        total = (subtotal - effective_discount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = total + payload.tip
    # KHR has no subunit: a total of 3,666.30 is not chargeable. Round the figures
    # the customer is actually asked to pay, not just how they are displayed.
    subtotal = round_currency(subtotal, base_currency.decimal_places)
    tax = round_currency(tax, base_currency.decimal_places)
    total = round_currency(total, base_currency.decimal_places)

    tender_specs: list[OrderTenderRequest]
    if payload.tenders:
        tender_specs = payload.tenders
    elif payload.payment_method:
        tender_specs = [OrderTenderRequest(method=payload.payment_method, currency_code=context.store.currency_code, amount=total)]
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payment method or tenders are required")

    has_khqr = any(tender.method == "khqr" for tender in tender_specs)
    # A backdated sale must have settled in full now: a QR payment happens when
    # the provider says so, so it cannot be dated by hand. Validate before the
    # provider is contacted, so the caller gets the real reason.
    sale_at = await _backdated_sale_at(payload, context, db)
    if sale_at is not None and has_khqr:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only a sale paid in full now can be backdated")
    if has_khqr:
        await require_plan_feature(db, context.membership.company_id, "khqr_payments")
    pos_currency = (context.store.currency_code or "USD").upper()
    if any((tender.currency_code or pos_currency).upper() != pos_currency for tender in tender_specs):
        await require_plan_feature(db, context.membership.company_id, "multi_currency")
    khqr_tender_specs = [tender for tender in tender_specs if tender.method == "khqr"]
    if len(khqr_tender_specs) > 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Use at most one KHQR tender per order")
    merchant_link: str | None = None
    merchant_store_ref: str | None = None
    merchant_scope = "none"
    if has_khqr:
        # KHQR may be combined with cash/trade-in, but the QR itself must be a
        # single tender in the store's own currency, sized to the outstanding
        # balance (checked below). A KHR store pays KHR; the link for that
        # currency is what mints the code.
        pos_currency = (context.store.currency_code or "USD").upper()
        if (khqr_tender_specs[0].currency_code or "").upper() != pos_currency:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR must be paid in the store's currency ({pos_currency})")
        merchant_link, merchant_store_ref = _active_link_for(context.store, pos_currency)
        merchant_scope = "store"
        if not merchant_link:
            company_row = await get_company(db, context.membership.company_id)
            merchant_link, merchant_store_ref = _active_link_for(company_row, pos_currency)
            merchant_scope = "company"
        if not merchant_link:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR checkout is unavailable until the store or company has an active {pos_currency} ABA PayWay link")
    payment_tenders: list[OrderTender] = []
    tendered_base = Decimal("0.00")
    khqr_base = Decimal("0.00")
    non_khqr_base = Decimal("0.00")
    for tender in tender_specs:
        currency = await require_enabled_currency(db, context.membership.company_id, tender.currency_code)
        if tender.amount != round_currency(tender.amount, currency.decimal_places):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Amount must use {currency.decimal_places} decimal place(s) for {currency.code}")
        rate = await get_exchange_rate(db, context.membership.company_id, context.store.currency_code, tender.currency_code)
        base_amount = round_currency(tender.amount / rate, base_currency.decimal_places)
        tendered_base += base_amount
        if tender.method == "khqr":
            khqr_base += base_amount
        else:
            non_khqr_base += base_amount
        payment_tenders.append(OrderTender(order_id=None, kind="payment", method=tender.method, currency_code=tender.currency_code, amount=tender.amount, base_amount=base_amount, exchange_rate=rate))
    tendered_base = round_currency(tendered_base, base_currency.decimal_places)
    khqr_base = round_currency(khqr_base, base_currency.decimal_places)
    non_khqr_base = round_currency(non_khqr_base, base_currency.decimal_places)
    pickup_at = payload.pickup_at
    if pickup_at is not None and pickup_at.tzinfo is None:
        pickup_at = pickup_at.replace(tzinfo=timezone.utc)
    # A reservation pays a deposit now (less than the total) and collects later;
    # a pickup date with the full total is an ordinary prepaid sale.
    is_reservation = pickup_at is not None and tendered_base < total
    hold_stock = bool(is_reservation and payload.hold_stock)
    # A deposit is collected later, so it cannot carry a date the money did not
    # follow either.
    if sale_at is not None and is_reservation:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only a sale paid in full now can be backdated")
    if is_reservation:
        if tendered_base <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A reservation needs a deposit")
    elif not has_khqr and tendered_base < total:
        # A KHQR sale is checked against the outstanding total below, so the
        # generic "short" message is reserved for a plain under-tender.
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Payment is short by {total - tendered_base:.2f} {context.store.currency_code}")
    if has_khqr:
        # A QR can never produce change, so it must cover exactly what the
        # cash/trade-in tenders do not: the whole total for a sale, or just the
        # deposit for a reservation.
        khqr_target = tendered_base if is_reservation else total
        expected_khqr = round_currency(khqr_target - non_khqr_base, base_currency.decimal_places)
        if expected_khqr <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="KHQR is not needed; the other tenders already cover the total")
        if khqr_base != expected_khqr:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR must cover the remaining {expected_khqr} {context.store.currency_code}")
    change_base = tendered_base - total
    change_tender: OrderTender | None = None
    change_currency = payload.change_currency_code
    if change_base > 0:
        if not any(tender.method == "cash" for tender in tender_specs):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Change can only be returned when a cash tender is included")
        change_currency = change_currency or context.store.currency_code
        change_currency_row = await require_enabled_currency(db, context.membership.company_id, change_currency)
        change_rate = await get_exchange_rate(db, context.membership.company_id, context.store.currency_code, change_currency)
        change_amount = round_currency(change_base * change_rate, change_currency_row.decimal_places)
        change_tender = OrderTender(order_id=None, kind="change", method="cash", currency_code=change_currency, amount=change_amount, base_amount=change_base, exchange_rate=change_rate)
    if payload.table_id:
        await require_plan_feature(db, context.membership.company_id, "table_management")
        table_row = (await db.execute(select(DiningTable).where(DiningTable.id == payload.table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
        if not table_row:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Table not found")
    customer = None
    customer_name = (payload.customer_name or "").strip() or None
    if payload.customer_id:
        customer = (await db.execute(select(Customer).where(Customer.id == payload.customer_id, Customer.company_id == context.membership.company_id))).scalar_one_or_none()
        if not customer or not customer.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
        customer_name = customer.name.strip()
    order = Order(store_id=context.store.id, created_by=context.user.id, order_number=await next_document_number(db, store_id=context.store.id, scope="order", prefix=prefix), status="payment_pending", customer_id=customer.id if customer else None, customer_name=customer_name, tip=payload.tip, order_type=payload.order_type, table_id=payload.table_id, pickup_at=pickup_at, pickup_note=(payload.pickup_note or "").strip() or None, stock_held=hold_stock, currency_code=context.store.currency_code, subtotal=subtotal, discount=effective_discount, redeemed_points=redeem_points, client_order_id=(payload.client_order_id or None), tax=tax, total=total, items=item_rows, tenders=payment_tenders + ([change_tender] if change_tender else []))
    db.add(order)
    await db.flush()
    # Apply any trade-in credit to the accepted TradeIn records (one use each).
    for tender in tender_specs:
        if tender.method == "trade_in" and tender.trade_in_id:
            trade_in = (await db.execute(select(TradeIn).where(TradeIn.id == tender.trade_in_id, TradeIn.store_id == context.store.id).with_for_update())).scalar_one_or_none()
            if not trade_in or trade_in.status != "accepted" or trade_in.order_id is not None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in is not available for this sale")
            if Decimal(tender.amount) != trade_in.assessed_value:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in credit does not match the assessed value")
            trade_in.order_id = order.id
    for index, row in enumerate(item_rows):
        for serial in line_serials[index]:
            serial.order_item_id = row.id
            if has_khqr or hold_stock:
                # Hold the unit while the QR payment is pending, or for the life
                # of a deposit reservation, so it cannot be sold twice.
                serial.status = "reserved"
    payment_method = tender_specs[0].method if len(tender_specs) == 1 else "mixed"
    # A split sale must keep its tender breakdown: "mixed" alone cannot tell the
    # payment-method report how much was cash, KHQR or store credit.
    split_breakdown = (
        {"tenders": [{"method": tender.method, "currency_code": tender.currency_code, "amount": str(tender.amount), "base_amount": str(tender.base_amount)} for tender in payment_tenders if tender.kind == "payment"]}
        if payment_method == "mixed"
        else None
    )
    if is_reservation:
        # Take the deposit and leave the order open as a reservation to be
        # collected later. Held stock is drawn down now so the unit cannot be
        # sold twice while a QR deposit is pending or during the reservation.
        order.deposit = tendered_base
        grace_hours = int(store_prefs.get("reservation_grace_hours", 24) or 24)
        order.reservation_expires_at = pickup_at + timedelta(hours=grace_hours)
        if hold_stock:
            await hold_order_stock(db, order)
        if has_khqr:
            # The deposit QR settles asynchronously; the reservation opens for
            # pickup once the deposit is covered (settle_order_after_payment).
            if non_khqr_base > 0:
                cash_specs = [tender for tender in tender_specs if tender.method != "khqr"]
                cash_method = cash_specs[0].method if len(cash_specs) == 1 else "mixed"
                db.add(Payment(order_id=order.id, provider=cash_method, status="paid", amount=non_khqr_base, currency_code=order.currency_code, reference_id=order.order_number, approved_at=now_utc()))
            provider = await active_payment_provider(db)
            merchant_meta: dict = {"type": "reservation_deposit", "store_id": str(context.store.id), "merchant_connection": merchant_scope}
            if merchant_link:
                merchant_meta["merchant_aba_link"] = merchant_link
            if not merchant_store_ref:
                await db.rollback()
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="KHQR checkout is unavailable until the merchant's ChmabaPay store is active")
            try:
                provider_payment = await create_khqr_payment(
                    provider,
                    khqr_base,
                    order.order_number,
                    idempotency_key=order.order_number,
                    store_ref=merchant_store_ref,
                    currency=pos_currency,
                    metadata=merchant_meta,
                )
            except PaymentProviderError as exc:
                await db.rollback()
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
            db.add(Payment(order_id=order.id, provider=provider.name, status=provider_payment.status, amount=khqr_base, currency_code=provider_payment.currency, external_id=provider_payment.id, reference_id=provider_payment.reference_id or order.order_number, qr_string=provider_payment.qr_string, checkout_url=provider_payment.checkout_url, provider_metadata=provider_payment.metadata or merchant_meta))
        else:
            db.add(Payment(order_id=order.id, provider=payment_method, status="paid", amount=tendered_base, currency_code=order.currency_code, reference_id=order.order_number, provider_metadata=split_breakdown, approved_at=now_utc()))
            order.status = "pending_pickup"
    elif not has_khqr:
        db.add(Payment(order_id=order.id, provider=payment_method, status="paid", amount=total, currency_code=order.currency_code, reference_id=order.order_number, provider_metadata=split_breakdown, approved_at=now_utc()))
        await db.flush()
        await complete_order(db, order.id, completed_at_override=sale_at)
        if sale_at is not None:
            # A backdated sale moves revenue between report periods, so the
            # correction is recorded even though the cash is real.
            await log_audit(db, context.membership, context.store.id, "sale_backdated", "order", order.id, {"order_number": order.order_number, "sale_date": payload.sale_date.isoformat(), "reason": (payload.backdate_reason or "").strip()}, context.user)
    else:
        # Split or full KHQR: settle any cash/trade-in part immediately and let
        # the QR settle asynchronously. The webhook/reconcile completes the order
        # once every tender is paid.
        if non_khqr_base > 0:
            cash_specs = [tender for tender in tender_specs if tender.method != "khqr"]
            cash_method = cash_specs[0].method if len(cash_specs) == 1 else "mixed"
            db.add(Payment(order_id=order.id, provider=cash_method, status="paid", amount=non_khqr_base, currency_code=order.currency_code, reference_id=order.order_number, approved_at=now_utc()))
        provider = await active_payment_provider(db)
        merchant_meta: dict = {"type": "pos_order", "store_id": str(context.store.id), "merchant_connection": merchant_scope}
        if merchant_link:
            merchant_meta["merchant_aba_link"] = merchant_link
        if not merchant_store_ref:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="KHQR checkout is unavailable until the merchant's ChmabaPay store is active")
        try:
            provider_payment = await create_khqr_payment(
                provider,
                khqr_base,
                order.order_number,
                idempotency_key=order.order_number,
                store_ref=merchant_store_ref,
                currency=pos_currency,
                metadata=merchant_meta,
            )
        except PaymentProviderError as exc:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
        db.add(Payment(order_id=order.id, provider=provider.name, status=provider_payment.status, amount=khqr_base, currency_code=provider_payment.currency, external_id=provider_payment.id, reference_id=provider_payment.reference_id or order.order_number, qr_string=provider_payment.qr_string, checkout_url=provider_payment.checkout_url, provider_metadata=provider_payment.metadata or merchant_meta))
    await flag_discount_review(db, context, order, subtotal, payload.discount)
    await db.commit()
    return order_read(await order_by_id(db, order.id))


@router.get("/orders", response_model=list[OrderRead], tags=["orders"])
async def list_orders(
    context: StoreContext = Depends(get_store_context_read),
    _view: Membership = orders_view_roles,
    db: AsyncSession = Depends(get_db),
    order_status: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=80),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    order_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[OrderRead]:
    # Sweep lapsed reservations before listing so staff see accurate stock and
    # order states without a separate cron dependency.
    if await release_stale_reservations(db, context.membership.company_id):
        await db.commit()
    query = select(Order).where(
        Order.store_id == context.store.id,
    ).options(
        selectinload(Order.items),
        selectinload(Order.payments),
        selectinload(Order.tenders),
        selectinload(Order.refunds),
        selectinload(Order.customer),
    ).order_by(Order.created_at.desc()).limit(limit).offset(offset)

    if order_status:
        query = query.where(Order.status == order_status)
    if order_type:
        query = query.where(Order.order_type == order_type)
    if from_date:
        start_dt = datetime.combine(from_date, datetime.min.time()).replace(tzinfo=timezone.utc)
        query = query.where(Order.created_at >= start_dt)
    if to_date:
        end_dt = datetime.combine(to_date, datetime.max.time()).replace(tzinfo=timezone.utc)
        query = query.where(Order.created_at <= end_dt)
    if search:
        search_lk = f"%{search}%"
        # Match order_number OR customer name OR customer email OR customer phone
        query = query.where(
            or_(
                Order.order_number.ilike(search_lk),
                Order.customer.has(Customer.name.ilike(search_lk)),
                Order.customer.has(Customer.email.ilike(search_lk)),
                Order.customer.has(Customer.phone.ilike(search_lk)),
            )
        )

    orders = (await db.execute(query)).scalars().unique().all()
    return [order_read(order) for order in orders]


class OrdersSummaryRead(APIModel):
    orders_count: int
    paid_count: int
    payment_pending_count: int
    pending_pickup_count: int
    open_balance: Decimal
    gross_total: Decimal
    refunded_total: Decimal


@router.get("/orders/summary", response_model=OrdersSummaryRead, tags=["orders"])
async def orders_summary(
    context: StoreContext = Depends(get_store_context_read),
    _view: Membership = orders_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> OrdersSummaryRead:
    """Return period aggregates for the store's summary tiles."""
    query = select(Order).where(Order.store_id == context.store.id).options(
        selectinload(Order.payments),
        selectinload(Order.refunds),
    )

    if from_date:
        start_dt = datetime.combine(from_date, datetime.min.time()).replace(tzinfo=timezone.utc)
        query = query.where(Order.created_at >= start_dt)
    if to_date:
        end_dt = datetime.combine(to_date, datetime.max.time()).replace(tzinfo=timezone.utc)
        query = query.where(Order.created_at <= end_dt)

    orders = (await db.execute(query)).scalars().unique().all()

    # Mirror ``order_read`` so the tiles and the rows never disagree:
    # ``balance_due`` only counts while an order is still collecting, and
    # refunds are summed from the Refund rows rather than a stored column.
    settled_statuses = ("paid", "cancelled", "refunded", "payment_expired", "reservation_expired")
    paid_count = 0
    payment_pending_count = 0
    pending_pickup_count = 0
    open_balance = Decimal("0.00")
    gross_total = Decimal("0.00")
    refunded_total = Decimal("0.00")

    for order in orders:
        if order.status == "paid":
            paid_count += 1
            gross_total += order.total
        elif order.status == "payment_pending":
            payment_pending_count += 1
        elif order.status == "pending_pickup":
            pending_pickup_count += 1

        refunded = sum((refund.total for refund in order.refunds), Decimal("0.00"))
        refunded_total += refunded

        if order.status in settled_statuses:
            continue
        amount_paid = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
        balance_due = order.total - amount_paid
        if balance_due > 0:
            open_balance += balance_due

    return OrdersSummaryRead(
        orders_count=len(orders),
        paid_count=paid_count,
        payment_pending_count=payment_pending_count,
        pending_pickup_count=pending_pickup_count,
        open_balance=open_balance,
        gross_total=gross_total,
        refunded_total=refunded_total,
    )


# Delivery order statuses that are no longer a live drop-off, so they stay in
# Orders but leave the dispatch board. Cancelling or refunding an order does not
# touch ``delivery_status`` (only the delivery PATCH does), so the board filters
# on the order's own status instead of its dispatch state.
DELIVERY_BOARD_EXCLUDED_STATUSES = ("cancelled", "refunded", "payment_expired", "payment_failed", "reservation_expired")


@router.get("/deliveries", response_model=list[OrderRead], tags=["orders"])
async def list_deliveries(context: StoreContext = Depends(get_store_context_read), _delivery: Membership = delivery_roles, db: AsyncSession = Depends(get_db), delivery_status: str | None = Query(default=None, alias="status"), limit: int = Query(default=100, ge=1, le=200), _gate: None = Depends(requires_delivery_dispatch)) -> list[OrderRead]:
    """The delivery dispatch board: live delivery orders, newest first.

    A voided or lapsed order is excluded - a cancelled, refunded or expired
    delivery still lives in Orders, but there is nothing left to dispatch.
    """
    await require_plan_feature(db, context.membership.company_id, "table_management")
    statement = select(Order).where(Order.store_id == context.store.id, Order.order_type == "delivery", Order.status.notin_(DELIVERY_BOARD_EXCLUDED_STATUSES)).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.refunds), selectinload(Order.customer)).order_by(Order.created_at.desc()).limit(limit)
    if delivery_status:
        statement = statement.where(Order.delivery_status == delivery_status)
    orders = (await db.execute(statement)).scalars().unique().all()
    return [order_read(order) for order in orders]


@router.patch("/orders/{order_id}/delivery", response_model=OrderRead, tags=["orders"])
async def update_order_delivery(order_id: UUID, payload: DeliveryUpdateRequest, context: StoreContext = Depends(get_store_context), _delivery: Membership = delivery_roles, db: AsyncSession = Depends(get_db), _gate: None = Depends(requires_delivery_dispatch)) -> OrderRead:
    await require_plan_feature(db, context.membership.company_id, "table_management")
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.order_type != "delivery":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This order is not a delivery")
    if payload.driver_name is not None:
        order.driver_name = payload.driver_name.strip() or None
    if payload.delivery_address is not None:
        order.delivery_address = payload.delivery_address.strip() or None
    if payload.delivery_notes is not None:
        order.delivery_notes = payload.delivery_notes.strip() or None
    if payload.status is not None:
        order.delivery_status = payload.status
        if payload.status == "assigned" and order.assigned_at is None:
            order.assigned_at = now_utc()
        if payload.status == "delivered":
            order.delivered_at = now_utc()
    await db.commit()
    return order_read(await order_by_id(db, order.id))


@router.get("/orders/{order_id}", response_model=OrderRead, tags=["orders"])
async def get_order(order_id: UUID, context: StoreContext = Depends(get_store_context_read), db: AsyncSession = Depends(get_db)) -> OrderRead:
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status != "paid":
        try:
            if await reconcile_pending_order_payment(db, order):
                order = await order_by_id(db, order_id)
        except HTTPException as exc:
            # A late or duplicate settlement can hit a stock conflict while
            # completing an order another sale already consumed. Return the
            # order's current state instead of failing the read with a raw 409.
            if exc.status_code != status.HTTP_409_CONFLICT:
                raise
            await db.rollback()
            order = await order_by_id(db, order_id)
    return order_read(order)


async def release_order_serials(db: AsyncSession, order: Order, *, keep_link: bool = False) -> None:
    """Return serials held by a pending order to available stock.

    ``keep_link`` is used when a lapsed QR can still settle late: the unit goes
    back on the shelf, but the order keeps its claim on the serial so a late
    payment can mark that exact unit sold instead of leaving the paid order with
    no serial (and the unit sellable a second time). A genuine cancellation
    clears the link.
    """
    item_ids = [item.id for item in (order.items or [])]
    if not item_ids:
        return
    rows = (await db.execute(select(ProductSerial).where(ProductSerial.order_item_id.in_(item_ids), ProductSerial.status == "reserved"))).scalars().all()
    for serial in rows:
        serial.status = "in_stock"
        if not keep_link:
            serial.order_item_id = None


async def release_stale_serial_reservations(db: AsyncSession, company_id: UUID | None = None) -> int:
    """Free serials held by pending orders older than the QR window; mark those orders expired."""
    cutoff = now_utc() - timedelta(minutes=15)
    # Only pending KHQR orders expire on this short window; a deposit
    # reservation holds its serials until its own ``reservation_expires_at``.
    statement = (select(Order).join(OrderItem, OrderItem.order_id == Order.id).join(ProductSerial, ProductSerial.order_item_id == OrderItem.id).where(ProductSerial.status == "reserved", Order.status == "payment_pending", Order.created_at < cutoff).options(selectinload(Order.items)).distinct())
    if company_id:
        statement = statement.where(ProductSerial.company_id == company_id)
    orders = (await db.execute(statement)).scalars().all()
    for order in orders:
        # The QR can still settle late, so the serial stays claimed by the order
        # even though it is offered for sale again.
        order.status = "payment_expired"
        await release_order_serials(db, order, keep_link=True)
    return len(orders)


async def release_stale_reservations_for_serials(db: AsyncSession, company_id: UUID, serial_numbers: list[str]) -> None:
    """Free specific serials whose pending order is older than the QR window (caller commits)."""
    if not serial_numbers:
        return
    cutoff = now_utc() - timedelta(minutes=15)
    rows = (await db.execute(select(ProductSerial, Order).join(OrderItem, OrderItem.id == ProductSerial.order_item_id).join(Order, Order.id == OrderItem.order_id).where(ProductSerial.company_id == company_id, ProductSerial.status == "reserved", ProductSerial.serial_number.in_(serial_numbers), Order.status == "payment_pending", Order.created_at < cutoff))).all()
    for serial, order in rows:
        serial.status = "in_stock"
        # A late settlement may still arrive for this order; keep the claim so
        # the unit can be marked sold against it. A new sale immediately
        # reassigns ``order_item_id`` when it reserves the same serial.
        order.status = "payment_expired"


def reservation_refund_enabled(store: Store, override: bool | None) -> bool:
    """Whether a cancelled/expired reservation should refund its deposit.

    ``store.preferences['reservation_cancel_deposit']`` is ``refund`` by default
    and ``forfeit`` to keep the money; an explicit per-call override wins.
    """
    if override is not None:
        return override
    policy = str(dict(store.preferences or {}).get("reservation_cancel_deposit", "refund")).lower()
    return policy != "forfeit"


async def refund_reservation_deposit(db: AsyncSession, order: Order, reason: str, created_by: UUID | None = None) -> Decimal | None:
    """Record a refund of the deposit already collected on a reservation.

    Only the not-yet-refunded portion of paid tenders is refunded, so calling it
    twice can never over-refund. Held stock is restored separately by the caller
    (``release_order_stock``), so this only moves the money record.
    """
    paid = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
    already_refunded = sum((refund.total for refund in order.refunds), Decimal("0.00"))
    amount = (paid - already_refunded).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if amount <= 0:
        return None
    method = next((payment.provider for payment in order.payments if payment.status == "paid"), None) or "cash"
    db.add(Refund(store_id=order.store_id, order_id=order.id, created_by=created_by or order.created_by, method=method, reason=reason, currency_code=order.currency_code, subtotal=amount, tax=Decimal("0.00"), total=amount, items=[]))
    return amount


async def expire_unpaid_online_orders(db: AsyncSession, *, company_id: UUID | None = None, now: datetime | None = None) -> dict[str, int]:
    """Close prepaid online orders whose payment window lapsed, and tell the shopper.

    Without this, an unpaid prepaid order sits in ``payment_pending`` for ever: never
    fulfilled, never reported, and cluttering the till. Each store sets its own window; zero
    means never, which is the default, so no order starts disappearing because of a deploy.

    Only orders that actually raised an online payment are closed. A pay-at-counter order is
    unpaid by design and is left alone - its money arrives when the cashier takes it, which
    may well be tomorrow.
    """
    moment = now or now_utc()
    expired = 0
    notified = 0
    stores_statement = select(Store).where(Store.is_active.is_(True))
    if company_id is not None:
        stores_statement = stores_statement.where(Store.company_id == company_id)
    for store in (await db.execute(stores_statement)).scalars().all():
        minutes = int(dict(store.preferences or {}).get("unpaid_order_expiry_minutes") or 0)
        if minutes <= 0:
            continue
        cutoff = moment - timedelta(minutes=minutes)
        candidates = (await db.execute(select(Order).where(Order.store_id == store.id, Order.source == "online", Order.status == "payment_pending", Order.created_at < cutoff).options(selectinload(Order.payments)))).scalars().unique().all()
        for order in candidates:
            raised = [payment for payment in order.payments if payment.status == "pending" and payment.external_id]
            if not raised:
                # Nothing was ever asked for online, so this is a pay-at-counter order rather
                # than a lapsed one. Leave it: it is money owed, not money lost.
                continue
            for payment in raised:
                payment.status = "expired"
            order.status = "payment_expired"
            ticket = (await db.execute(select(HeldOrder).where(HeldOrder.order_id == order.id))).scalar_one_or_none()
            if ticket is not None:
                ticket.payment_status = "expired"
                # A sale that will never be paid is not work for the kitchen.
                ticket.status = "cancelled"
                recipient = (await db.execute(select(EmailSend.recipient_email).where(EmailSend.held_order_id == ticket.id, EmailSend.source == ONLINE_ORDER_ACK_SOURCE).limit(1))).scalar_one_or_none()
                if recipient:
                    notified += await queue_order_expired_notice(db, store, recipient=str(recipient), customer_name=order.customer_name, order_token=order.public_token, held_order_id=ticket.id)
            expired += 1
    return {"expired": expired, "notified": notified}


async def release_stale_reservations(db: AsyncSession, company_id: UUID | None = None) -> int:
    """Expire reservations whose pickup window lapsed and return their stock.

    Held inventory (and any ``reserved`` serials) is put back on the shelf so an
    abandoned reservation never blocks a sale, and the deposit is refunded when
    the store's ``reservation_cancel_deposit`` policy says so (the default). The
    order is closed as ``reservation_expired``.

    A deposit paid by KHQR that never settles is included too: it sits in
    ``payment_pending`` with stock held, so once the QR window lapses it is
    closed as ``payment_expired`` and its hold released.
    """
    now = now_utc()
    statement = (select(Order).where(Order.status == "pending_pickup", Order.reservation_expires_at.is_not(None), Order.reservation_expires_at < now).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.refunds)))
    if company_id:
        statement = statement.join(Store, Store.id == Order.store_id).where(Store.company_id == company_id)
    orders = list((await db.execute(statement)).scalars().unique().all())
    qr_cutoff = now - timedelta(minutes=15)
    stale_qr_statement = (
        select(Order)
        .where(Order.status == "payment_pending", Order.deposit.is_not(None), Order.deposit > 0, Order.pickup_at.is_not(None), Order.created_at < qr_cutoff)
        .options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.refunds))
    )
    if company_id:
        stale_qr_statement = stale_qr_statement.join(Store, Store.id == Order.store_id).where(Store.company_id == company_id)
    orders.extend((await db.execute(stale_qr_statement)).scalars().unique().all())
    if not orders:
        return 0
    store_ids = {order.store_id for order in orders}
    stores = {store.id: store for store in (await db.execute(select(Store).where(Store.id.in_(store_ids)))).scalars().all()}
    terminal_payment_statuses = {"paid", "failed", "expired", "superseded", "reversed"}
    released = 0
    for order in orders:
        if order.status == "pending_pickup":
            # A balance QR that is still open means the customer is mid-payment;
            # leave the reservation open so the settlement can complete.
            if any(payment.external_id and payment.status not in terminal_payment_statuses for payment in order.payments):
                continue
            order.status = "reservation_expired"
        else:
            # The deposit QR lapsed and will not be retried; close it out.
            order.status = "payment_expired"
        if order.stock_held:
            await release_order_stock(db, order, "reservation_expired")
            order.stock_held = False
        else:
            await release_order_serials(db, order, keep_link=order.status == "payment_expired")
        store = stores.get(order.store_id)
        if store and reservation_refund_enabled(store, None):
            await refund_reservation_deposit(db, order, "reservation_expired")
        released += 1
    return released


@router.post("/orders/{order_id}/cancel", response_model=OrderRead, tags=["orders"])
async def cancel_order(order_id: UUID, payload: OrderCancelRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = order_cancel_roles, db: AsyncSession = Depends(get_db)) -> OrderRead:
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status == "paid":
        # Voiding a paid order reverses a completed sale, so it runs through the
        # refund engine and is gated by the cancel_paid_order approval rule.
        policy = await load_approval_policy(db, membership.company_id)
        rule = policy.rules.get("cancel_paid_order")
        if not (policy.enabled and rule is not None and rule.mode != "off"):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Paid orders require a refund flow")
        gate = approval_gate(rule, order.total)
        if gate == "request":
            is_approver = membership.role in rule.approvers
            if not (is_approver and not (policy.maker_checker and membership.role != "owner")):
                return await _pending_approval_response(db, membership, store_id=context.store.id, action="cancel_paid_order", amount=order.total, payload={"order_id": str(order.id)}, user=context.user)
        await _void_paid_order(db, context, order)
        if gate == "review":
            await log_audit(db, membership, context.store.id, "cancel_paid_order_reviewed", "order", order.id, {"order_number": order.order_number, "mode": "review"}, user=context.user)
            await notify_company_managers(db, membership.company_id, context.store.id, "cancel_paid_order_review", f"Paid order void flagged: {order.order_number}", f"by {context.user.full_name}")
            await db.commit()
        return order_read(await order_by_id(db, order.id))
    if order.status in ("cancelled", "refunded", "reservation_expired", "payment_expired"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order is already closed")
    if order.stock_held:
        # A reservation drew stock down at deposit time; put it back.
        await release_order_stock(db, order, "reservation_cancelled")
        order.stock_held = False
    # Refund the deposit unless the store forfeits it (or the caller overrides).
    override = payload.refund_deposit if payload else None
    if reservation_refund_enabled(context.store, override):
        await refund_reservation_deposit(db, order, "reservation_cancelled", created_by=context.user.id)
    order.status = "cancelled"
    await release_order_serials(db, order)
    await db.commit()
    # ``expire_on_commit=False`` keeps the loaded collections, so refresh the
    # refunds we just added before rendering the response.
    await db.refresh(order, ["refunds"])
    return order_read(order)


# One provider call per open order, so the recheck stays bounded when a store
# has left several QR sales behind.
ORDER_RECHECK_LIMIT = 10
ORDER_RECHECK_WINDOW = timedelta(days=7)


@router.post("/orders/recheck-payments", tags=["orders"])
async def recheck_pending_order_payments(context: StoreContext = Depends(get_store_context), membership: Membership = orders_roles, db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    """Re-ask ChamaPay about this store's open KHQR payments.

    The Orders page calls this before it renders, so a payment that settled
    after the till stopped polling still completes without anybody touching it.
    Bounded: each open order costs one provider call.
    """
    rows = (
        await db.execute(
            select(Order.id, Order.created_at)
            .join(Payment, Payment.order_id == Order.id)
            .where(
                Order.store_id == context.store.id,
                Order.status.in_(["payment_pending", "payment_expired", "payment_failed"]),
                Order.created_at >= now_utc() - ORDER_RECHECK_WINDOW,
                Payment.external_id.is_not(None),
                Payment.status != "paid",
            )
            .distinct()
            .order_by(Order.created_at.desc())
            .limit(ORDER_RECHECK_LIMIT)
        )
    ).all()
    order_ids = [row[0] for row in rows]
    settled = 0
    for order_id in order_ids:
        # Loaded per iteration: a rolled-back conflict expires every instance, so
        # the next order must be read fresh rather than touched lazily.
        order = await order_by_id(db, order_id)
        try:
            if await reconcile_pending_order_payment(db, order):
                settled += 1
        except HTTPException as exc:
            await db.rollback()
            if exc.status_code != status.HTTP_409_CONFLICT:
                raise
        except PaymentProviderError:
            await db.rollback()
    return {"checked": len(order_ids), "settled": settled}


@router.post("/orders/{order_id}/mark-paid", response_model=OrderSettlementRead, tags=["orders"])
async def mark_order_paid(order_id: UUID, payload: OrderMarkPaidRequest | None = None, context: StoreContext = Depends(get_store_context), membership: Membership = manager_roles, db: AsyncSession = Depends(get_db)) -> OrderSettlementRead:
    """Record a pending KHQR payment that already took the customer's money.

    The webhook and the till's own poll normally settle a QR. When both miss -
    the tab was closed, the webhook was lost, or the provider's status endpoint
    disagreed - the sale would otherwise sit at ``payment_pending`` with the
    customer's money already gone. The provider is asked first; only when it
    still does not report PAID does the manager's confirmed override record the
    outstanding payment by hand. Restricted to owners and managers because it
    records money without a provider event.
    """
    order = await order_by_id(db, order_id, for_update=True)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status not in {"payment_pending", "payment_expired", "payment_failed"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only an order still waiting for payment can be marked as paid")
    try:
        if await reconcile_pending_order_payment(db, order):
            return OrderSettlementRead(order=order_read(await order_by_id(db, order.id)), settled_by="provider")
    except HTTPException as exc:
        # The provider has the money but the sale can no longer be fulfilled
        # (the last unit went to another sale). Completing anyway would sell
        # stock that is not there, so say what has to change first.
        if exc.status_code == status.HTTP_409_CONFLICT:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="ChamaPay shows this payment as paid, but the sale can no longer be completed because its stock has changed. Fix the stock, then mark it paid again.") from exc
        raise
    note = ((payload.note if payload else None) or "").strip() or None
    now = now_utc()
    override = {
        "manual_settlement": {
            "by": str(context.user.id),
            "email": context.user.email,
            "at": now.isoformat(),
            "note": note,
        }
    }
    unpaid = [payment for payment in order.payments if payment.status != "paid"]
    if unpaid:
        for payment in unpaid:
            payment.status = "paid"
            payment.approved_at = payment.approved_at or now
            payment.provider_metadata = {**(payment.provider_metadata or {}), **override}
    else:
        base_currency = await require_enabled_currency(db, context.membership.company_id, context.store.currency_code)
        paid_total = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
        balance = round_currency(order.total - paid_total, base_currency.decimal_places)
        if balance <= 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has no outstanding balance to record")
        db.add(
            Payment(
                order_id=order.id,
                provider="manual",
                status="paid",
                amount=balance,
                currency_code=order.currency_code,
                reference_id=f"manual-{order.order_number}",
                approved_at=now,
                provider_metadata=override,
            )
        )
    await db.flush()
    if not await settle_order_after_payment(db, order, now):
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The recorded payment still does not cover this order's total")
    if order.status == "paid":
        # A public order's kitchen ticket reads its own payment status; settling
        # only the sale would leave the board asking for money already taken.
        await mark_held_ticket_paid(db, order)
    await log_audit(db, membership, context.store.id, "order_marked_paid", "order", order.id, {"order_number": order.order_number, "amount": str(order.total), "note": note}, user=context.user)
    await record_activity(
        db,
        "order.marked_paid",
        company_id=membership.company_id,
        store_id=context.store.id,
        details={"company": await _company_name(db, membership.company_id), "store": context.store.name, "order_number": order.order_number, "amount": f"{order.total} {order.currency_code}", "note": note},
    )
    await db.commit()
    return OrderSettlementRead(order=order_read(await order_by_id(db, order.id)), settled_by="manual")


@router.post("/orders/{order_id}/collect", response_model=OrderRead, tags=["orders"])
async def collect_order(order_id: UUID, payload: OrderCollectRequest, context: StoreContext = Depends(get_store_context), _collect: Membership = collect_roles, db: AsyncSession = Depends(get_db)) -> OrderRead:
    """Settle a reservation's outstanding balance and complete the sale."""
    # Cash and accepted trade-in credit settle immediately. KHQR issues a balance
    # QR on the order and settles asynchronously through the webhook / reconcile
    # path, exactly like a normal KHQR sale.
    # Lock the order: two collections at once would each read the same balance,
    # add a payment and complete the sale, taking the money twice (and deadlocking
    # on the completion path). The second waits, then sees it is no longer
    # awaiting pickup and is refused.
    order = await order_by_id(db, order_id, for_update=True)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status != "pending_pickup":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Order is not awaiting pickup")
    base_currency = await require_enabled_currency(db, context.membership.company_id, context.store.currency_code)
    amount_paid = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
    balance = round_currency(order.total - amount_paid, base_currency.decimal_places)
    if balance <= 0:
        await complete_order(db, order.id)
        await db.commit()
        await db.refresh(order, ["payments", "tenders"])
        return order_read(order)

    has_khqr = any(tender.method == "khqr" for tender in payload.tenders)
    if has_khqr:
        await require_plan_feature(db, context.membership.company_id, "khqr_payments")
    pos_currency = (context.store.currency_code or "USD").upper()
    if any((tender.currency_code or pos_currency).upper() != pos_currency for tender in payload.tenders):
        await require_plan_feature(db, context.membership.company_id, "multi_currency")
    khqr_specs = [tender for tender in payload.tenders if tender.method == "khqr"]
    if len(khqr_specs) > 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Use at most one KHQR tender per order")
    # A balance QR settles asynchronously. If one is already open for this order,
    # never issue a second: a retried collect would otherwise add a duplicate
    # payment and over-collect. Re-show the existing QR, or refuse a non-QR
    # collection that would double up with it.
    pending_balance_qr = next(
        (payment for payment in order.payments if payment.status in {"pending", "scanned"} and str((payment.provider_metadata or {}).get("type") or "") == "reservation_balance"),
        None,
    )
    if pending_balance_qr is not None:
        if has_khqr:
            await db.refresh(order, ["payments", "tenders"])
            return order_read(order)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A balance QR is already pending for this order")
    merchant_link: str | None = None
    merchant_store_ref: str | None = None
    merchant_scope = "none"
    if has_khqr:
        # The QR must be a single tender in the store's own currency, sized to the
        # outstanding balance.
        pos_currency = (context.store.currency_code or "USD").upper()
        if (khqr_specs[0].currency_code or "").upper() != pos_currency:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR must be paid in the store's currency ({pos_currency})")
        merchant_link, merchant_store_ref = _active_link_for(context.store, pos_currency)
        merchant_scope = "store"
        if not merchant_link:
            company_row = await get_company(db, context.membership.company_id)
            merchant_link, merchant_store_ref = _active_link_for(company_row, pos_currency)
            merchant_scope = "company"
        if not merchant_link:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR checkout is unavailable until the store or company has an active {pos_currency} ABA PayWay link")

    # Cash and/or accepted trade-in credit settle immediately; a QR covers the
    # remainder and settles asynchronously through the webhook / reconcile path.
    payment_tenders: list[OrderTender] = []
    tendered_base = Decimal("0.00")
    khqr_base = Decimal("0.00")
    non_khqr_base = Decimal("0.00")
    for tender in payload.tenders:
        currency = await require_enabled_currency(db, context.membership.company_id, tender.currency_code)
        if tender.amount != round_currency(tender.amount, currency.decimal_places):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Amount must use {currency.decimal_places} decimal place(s) for {currency.code}")
        rate = await get_exchange_rate(db, context.membership.company_id, context.store.currency_code, tender.currency_code)
        base_amount = round_currency(tender.amount / rate, base_currency.decimal_places)
        tendered_base += base_amount
        if tender.method == "khqr":
            khqr_base += base_amount
        else:
            non_khqr_base += base_amount
        payment_tenders.append(OrderTender(order_id=order.id, kind="payment", method=tender.method, currency_code=tender.currency_code, amount=tender.amount, base_amount=base_amount, exchange_rate=rate))
    tendered_base = round_currency(tendered_base, base_currency.decimal_places)
    khqr_base = round_currency(khqr_base, base_currency.decimal_places)
    non_khqr_base = round_currency(non_khqr_base, base_currency.decimal_places)
    if has_khqr:
        # A QR cannot produce change, so it must cover exactly the remainder.
        expected_khqr = round_currency(balance - non_khqr_base, base_currency.decimal_places)
        if expected_khqr <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="KHQR is not needed; the other tenders already cover the balance")
        if khqr_base != expected_khqr:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"KHQR must cover the remaining {expected_khqr} {context.store.currency_code}")
    elif tendered_base < balance:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Payment is short by {balance - tendered_base:.2f} {context.store.currency_code}")
    # Claim any trade-in credits (one use each), mirroring create_order.
    for tender in payload.tenders:
        if tender.method == "trade_in" and tender.trade_in_id:
            trade_in = (await db.execute(select(TradeIn).where(TradeIn.id == tender.trade_in_id, TradeIn.store_id == context.store.id).with_for_update())).scalar_one_or_none()
            if not trade_in or trade_in.status != "accepted" or trade_in.order_id is not None:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in is not available for this sale")
            if Decimal(tender.amount) != trade_in.assessed_value:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trade-in credit does not match the assessed value")
            trade_in.order_id = order.id
    if has_khqr:
        # Take the cash/trade-in part now and issue a QR for the rest. The order
        # stays pending_pickup until the webhook/reconcile settles the QR.
        if non_khqr_base > 0:
            cash_specs = [tender for tender in payload.tenders if tender.method != "khqr"]
            cash_method = cash_specs[0].method if len(cash_specs) == 1 else "mixed"
            db.add(Payment(order_id=order.id, provider=cash_method, status="paid", amount=non_khqr_base, currency_code=order.currency_code, reference_id=order.order_number, approved_at=now_utc()))
        for tender in payment_tenders:
            db.add(tender)
        provider = await active_payment_provider(db)
        reference = f"{order.order_number}-BAL"
        merchant_meta: dict = {"type": "reservation_balance", "store_id": str(context.store.id), "merchant_connection": merchant_scope}
        if merchant_link:
            merchant_meta["merchant_aba_link"] = merchant_link
        if not merchant_store_ref:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="KHQR checkout is unavailable until the merchant's ChmabaPay store is active")
        try:
            provider_payment = await create_khqr_payment(provider, khqr_base, reference, idempotency_key=reference, store_ref=merchant_store_ref, currency=pos_currency, metadata=merchant_meta)
        except PaymentProviderError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
        db.add(Payment(order_id=order.id, provider=provider.name, status=provider_payment.status, amount=khqr_base, currency_code=provider_payment.currency, external_id=provider_payment.id, reference_id=provider_payment.reference_id or reference, qr_string=provider_payment.qr_string, checkout_url=provider_payment.checkout_url, provider_metadata=provider_payment.metadata or merchant_meta))
        await db.flush()
        await db.commit()
        await db.refresh(order, ["payments", "tenders"])
        return order_read(order)

    change_base = tendered_base - balance
    if change_base > 0:
        if not any(tender.method == "cash" for tender in payload.tenders):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Change can only be returned when a cash tender is included")
        change_currency = payload.change_currency_code or context.store.currency_code
        change_currency_row = await require_enabled_currency(db, context.membership.company_id, change_currency)
        change_rate = await get_exchange_rate(db, context.membership.company_id, context.store.currency_code, change_currency)
        change_amount = round_currency(change_base * change_rate, change_currency_row.decimal_places)
        payment_tenders.append(OrderTender(order_id=order.id, kind="change", method="cash", currency_code=change_currency, amount=change_amount, base_amount=change_base, exchange_rate=change_rate))
    for tender in payment_tenders:
        db.add(tender)
    payment_method = payload.tenders[0].method if len(payload.tenders) == 1 else "mixed"
    split_breakdown = (
        {"tenders": [{"method": tender.method, "currency_code": tender.currency_code, "amount": str(tender.amount), "base_amount": str(tender.base_amount)} for tender in payment_tenders if tender.kind == "payment"]}
        if payment_method == "mixed"
        else None
    )
    db.add(Payment(order_id=order.id, provider=payment_method, status="paid", amount=balance, currency_code=order.currency_code, reference_id=order.order_number, provider_metadata=split_breakdown, approved_at=now_utc()))
    await db.flush()
    await complete_order(db, order.id)
    await db.commit()
    await db.refresh(order, ["payments", "tenders"])
    return order_read(order)


@router.patch("/orders/{order_id}/pickup", response_model=OrderRead, tags=["orders"])
async def update_order_pickup(order_id: UUID, payload: OrderPickupUpdateRequest, context: StoreContext = Depends(get_store_context), _sales: Membership = sales_roles, db: AsyncSession = Depends(get_db)) -> OrderRead:
    """Reschedule a pending reservation's pickup window."""
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status != "pending_pickup":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only pending pickups can be rescheduled")
    pickup_at = payload.pickup_at
    if pickup_at.tzinfo is None:
        pickup_at = pickup_at.replace(tzinfo=timezone.utc)
    order.pickup_at = pickup_at
    order.pickup_note = (payload.pickup_note or "").strip() or None
    grace_hours = int(dict(context.store.preferences or {}).get("reservation_grace_hours", 24) or 24)
    order.reservation_expires_at = pickup_at + timedelta(hours=grace_hours)
    await db.commit()
    await db.refresh(order, ["payments", "tenders"])
    return order_read(order)


def held_order_read(held: HeldOrder, cashier_name: str | None = None, tax_rate: Decimal = Decimal("10.00"), tax_inclusive: bool = False) -> HeldOrderRead:
    items: list[HeldItemRead] = []
    subtotal = Decimal("0.00")
    item_count = Decimal("0")
    for raw in held.items or []:
        # Quantities are stored as decimal strings (weighed goods, partial
        # units); parse as Decimal so fractions never blow up serialisation.
        quantity = Decimal(str(raw.get("quantity", 0)))
        item_count += quantity
        unit_price = Decimal(str(raw.get("unit_price", "0")))
        line_total = Decimal(str(raw.get("line_total", "0")))
        subtotal += line_total
        items.append(HeldItemRead(
            product_id=UUID(raw["product_id"]),
            variant_id=UUID(raw["variant_id"]) if raw.get("variant_id") else None,
            variant_name=raw.get("variant_name"),
            attributes=raw.get("attributes"),
            modifiers=raw.get("modifiers"),
            line_key=raw.get("line_key") or str(raw["product_id"]),
            product_name=raw.get("product_name", ""),
            sku=raw.get("sku", ""),
            unit_price=unit_price,
            quantity=float(quantity),
            line_total=line_total,
            seat=raw.get("seat"),
            course=raw.get("course"),
            fired_at=raw.get("fired_at"),
        ))
    subtotal = subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax = Decimal("0.00") if tax_inclusive else (subtotal * tax_rate / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return HeldOrderRead(id=held.id, store_id=held.store_id, created_by=held.created_by, cashier_name=cashier_name, label=held.label, order_type=held.order_type, table_id=held.table_id, status=held.status, source=held.source, public_token=held.public_token, customer_note=held.customer_note, payment_status=held.payment_status, payment_qr_string=held.payment_qr_string, payment_checkout_url=held.payment_checkout_url, paid_at=held.paid_at, created_at=held.created_at, item_count=float(item_count), subtotal=subtotal, tax=tax, total=subtotal + tax, items=items)


@router.get("/held-orders", response_model=list[HeldOrderRead], tags=["orders"])
async def list_held_orders(context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> list[HeldOrderRead]:
    result = await db.execute(select(HeldOrder, User.full_name).outerjoin(User, User.id == HeldOrder.created_by).where(HeldOrder.store_id == context.store.id, HeldOrder.payment_status != "pending", HeldOrder.status != "cancelled").order_by(HeldOrder.created_at.desc()))
    return [held_order_read(held, cashier_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False))) for held, cashier_name in result.all()]


@router.post("/held-orders", response_model=HeldOrderRead, status_code=status.HTTP_201_CREATED, tags=["orders"])
async def create_held_order(payload: HeldOrderCreateRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    product_ids = [item.product_id for item in payload.items]
    products_result = await db.execute(select(Product).where(Product.company_id == context.membership.company_id, Product.id.in_(product_ids), Product.is_active.is_(True)))
    products = {product.id: product for product in products_result.scalars().all()}
    if len(products) != len(set(product_ids)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more products are not available")
    variant_ids = [item.variant_id for item in payload.items if item.variant_id]
    variants: dict[UUID, ProductVariant] = {}
    if variant_ids:
        variants = {variant.id: variant for variant in (await db.execute(select(ProductVariant).where(ProductVariant.id.in_(variant_ids), ProductVariant.is_active.is_(True)))).scalars().all()}
    balances_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id.in_(product_ids)))
    balances = {balance.product_id: balance for balance in balances_result.scalars().all()}
    variant_balances: dict[UUID, VariantInventoryBalance] = {}
    if variant_ids:
        variant_balances = {balance.variant_id: balance for balance in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()}
    snapshot: list[dict] = []
    for requested in payload.items:
        product = products[requested.product_id]
        variant = variants.get(requested.variant_id) if requested.variant_id else None
        if requested.variant_id and not variant:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Variant not available for {product.name}")
        base_price = variant.price if (variant and variant.price is not None) else product.price
        modifier_delta = sum((entry.price_delta for entry in requested.modifiers), Decimal("0.00"))
        unit_price = base_price + modifier_delta
        # Stock is tracked per variant when the line names one, else per product.
        if variant is not None:
            balance = variant_balances.get(variant.id)
        else:
            balance = balances.get(product.id)
        if not balance or balance.on_hand < requested.quantity:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {product.name}")
        line_total = (unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        snapshot.append({
            "line_key": held_line_key(product.id, variant.id if variant else None, requested.modifiers, requested.seat),
            "product_id": str(product.id),
            "product_name": product.name,
            "sku": variant.sku if variant else product.sku,
            "variant_id": str(variant.id) if variant else None,
            "variant_name": variant.name if variant else None,
            "attributes": dict(variant.attributes) if (variant and variant.attributes) else (dict(product.attributes) if product.attributes else None),
            "modifiers": [{"name": entry.name, "price_delta": str(entry.price_delta)} for entry in requested.modifiers] or None,
            "unit_price": str(unit_price),
            "quantity": str(requested.quantity),
            "line_total": str(line_total),
            "seat": requested.seat,
            "course": requested.course,
            "fired_at": None,
        })
    table = None
    if payload.table_id:
        table = (await db.execute(select(DiningTable).where(DiningTable.id == payload.table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
        if not table:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Table not found")
    held = HeldOrder(store_id=context.store.id, created_by=context.user.id, label=(payload.label or "").strip()[:120] or None, order_type=payload.order_type, table_id=payload.table_id, items=snapshot)
    db.add(held)
    if table is not None:
        # Opening a ticket seats the table; the status is freed again when the
        # last held order for it is settled or discarded.
        table.status = "occupied"
    await db.commit()
    return held_order_read(held, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.delete("/held-orders/{held_id}", tags=["orders"])
async def delete_held_order(held_id: UUID, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    result = await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))
    held = result.scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    table_id = held.table_id
    await db.delete(held)
    await db.flush()
    if table_id:
        still_open = (await db.execute(select(HeldOrder.id).where(HeldOrder.table_id == table_id).limit(1))).scalar_one_or_none()
        if still_open is None:
            table = (await db.execute(select(DiningTable).where(DiningTable.id == table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
            if table is not None and table.status == "occupied":
                table.status = "available"
    await db.commit()
    return {"ok": True}


@router.post("/held-orders/{held_id}/merge", response_model=HeldOrderRead, tags=["orders"])
async def merge_held_order(held_id: UUID, payload: HeldOrderMergeRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    if held_id == payload.into_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot merge a held order into itself")
    rows = (await db.execute(select(HeldOrder).where(HeldOrder.id.in_([held_id, payload.into_id]), HeldOrder.store_id == context.store.id))).scalars().all()
    by_id = {row.id: row for row in rows}
    source = by_id.get(held_id)
    target = by_id.get(payload.into_id)
    if not source or not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    # Fold the source lines into the target, summing quantities per product.
    merged: dict[str, dict] = {}
    keys: list[str] = []
    for row in (target, source):
        for item in row.items or []:
            key = str(item.get("line_key") or item.get("product_id"))
            if key in merged:
                quantity = Decimal(str(merged[key]["quantity"])) + Decimal(str(item.get("quantity", "0")))
                merged[key]["quantity"] = str(quantity)
                merged[key]["line_total"] = str((Decimal(str(merged[key]["unit_price"])) * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            else:
                merged[key] = dict(item)
                keys.append(key)
    target.items = [merged[key] for key in keys]
    source_table = source.table_id
    await db.delete(source)
    await db.flush()
    # Free the source table unless it is the target's (or another ticket's).
    if source_table and source_table != target.table_id:
        still_open = (await db.execute(select(HeldOrder.id).where(HeldOrder.table_id == source_table).limit(1))).scalar_one_or_none()
        if still_open is None:
            table = (await db.execute(select(DiningTable).where(DiningTable.id == source_table, DiningTable.store_id == context.store.id))).scalar_one_or_none()
            if table is not None and table.status == "occupied":
                table.status = "available"
    await db.commit()
    await db.refresh(target)
    return held_order_read(target, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.post("/held-orders/{held_id}/split", response_model=HeldOrderRead, status_code=status.HTTP_201_CREATED, tags=["orders"])
async def split_held_order(held_id: UUID, payload: HeldOrderSplitRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    source_items = {str(item.get("line_key") or item.get("product_id")): dict(item) for item in (held.items or [])}
    split_rows: list[dict] = []
    for requested in payload.items:
        key = held_line_key(requested.product_id, requested.variant_id, requested.modifiers, requested.seat)
        line = source_items.get(key)
        if not line:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An item is not on this held order")
        available = Decimal(str(line.get("quantity", "0")))
        if available < requested.quantity:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot split more than is on the held order")
        unit_price = Decimal(str(line.get("unit_price", "0")))
        moved = dict(line)
        moved["quantity"] = str(requested.quantity)
        moved["line_total"] = str((unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        split_rows.append(moved)
        remaining = available - requested.quantity
        if remaining <= 0:
            del source_items[key]
        else:
            line["quantity"] = str(remaining)
            line["line_total"] = str((unit_price * remaining).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            source_items[key] = line
    # The split keeps the source's line order; drop the lines that moved.
    held.items = [source_items[key] for key in (str(item.get("line_key") or item.get("product_id")) for item in (held.items or [])) if key in source_items]
    if payload.table_id:
        dest_table = (await db.execute(select(DiningTable).where(DiningTable.id == payload.table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
        if not dest_table:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Table not found")
        dest_table.status = "occupied"
    split = HeldOrder(store_id=context.store.id, created_by=context.user.id, order_type=held.order_type, table_id=payload.table_id, items=split_rows)
    db.add(split)
    if not held.items:
        # Everything moved off: retire the source and free its table if it was
        # not the split's destination.
        source_table = held.table_id
        await db.delete(held)
        await db.flush()
        if source_table and source_table != payload.table_id:
            still_open = (await db.execute(select(HeldOrder.id).where(HeldOrder.table_id == source_table).limit(1))).scalar_one_or_none()
            if still_open is None:
                src_table = (await db.execute(select(DiningTable).where(DiningTable.id == source_table, DiningTable.store_id == context.store.id))).scalar_one_or_none()
                if src_table is not None and src_table.status == "occupied":
                    src_table.status = "available"
    await db.commit()
    await db.refresh(split)
    return held_order_read(split, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.patch("/held-orders/{held_id}", response_model=HeldOrderRead, tags=["orders"])
async def update_held_order(held_id: UUID, payload: HeldOrderUpdateRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    # open | served — the kitchen marks a ticket served (or reopens it).
    held.status = payload.status
    await db.commit()
    await db.refresh(held)
    return held_order_read(held, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.post("/held-orders/{held_id}/fire", response_model=HeldOrderRead, tags=["orders"])
async def fire_held_order(held_id: UUID, payload: HeldOrderFireRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    fired_at = now_utc().isoformat()
    fired = False
    rows: list[dict] = []
    for raw in held.items or []:
        row = dict(raw)
        # Fire every unfired line in the requested course (or all when none).
        if not row.get("fired_at") and (payload.course is None or (row.get("course") or None) == payload.course):
            row["fired_at"] = fired_at
            fired = True
        rows.append(row)
    if not fired:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nothing to fire for that course")
    held.items = rows
    await db.commit()
    await db.refresh(held)
    return held_order_read(held, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.patch("/held-orders/{held_id}/items", response_model=HeldOrderRead, tags=["orders"])
async def update_held_order_line(held_id: UUID, payload: HeldLineUpdateRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    rows = [dict(raw) for raw in (held.items or [])]
    index = next((position for position, row in enumerate(rows) if str(row.get("line_key") or row.get("product_id")) == payload.line_key), None)
    if index is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found on this ticket")
    row = rows[index]
    # Seat is part of the identity, so re-keying must not collide with another line.
    new_key = held_line_key(UUID(row["product_id"]), UUID(row["variant_id"]) if row.get("variant_id") else None, row.get("modifiers"), payload.seat)
    if new_key != payload.line_key and any(str(other.get("line_key") or other.get("product_id")) == new_key for position, other in enumerate(rows) if position != index):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A line already exists for that seat")
    row["seat"] = payload.seat
    row["course"] = payload.course
    row["line_key"] = new_key
    held.items = rows
    await db.commit()
    await db.refresh(held)
    return held_order_read(held, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


@router.post("/held-orders/{held_id}/transfer", response_model=HeldOrderRead, tags=["orders"])
async def transfer_held_order(held_id: UUID, payload: HeldOrderTransferRequest, context: StoreContext = Depends(get_store_context), _held: Membership = held_order_roles, db: AsyncSession = Depends(get_db)) -> HeldOrderRead:
    await require_plan_feature(db, context.membership.company_id, "held_orders")
    held = (await db.execute(select(HeldOrder).where(HeldOrder.id == held_id, HeldOrder.store_id == context.store.id))).scalar_one_or_none()
    if not held:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Held order not found")
    if payload.table_id == held.table_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The ticket is already on that table")
    dest_table = None
    if payload.table_id:
        dest_table = (await db.execute(select(DiningTable).where(DiningTable.id == payload.table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
        if not dest_table:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Table not found")
    previous_table_id = held.table_id
    held.table_id = payload.table_id
    if dest_table is not None:
        dest_table.status = "occupied"
    await db.flush()
    # Free the previous table unless another open ticket still uses it (or it is
    # the destination).
    if previous_table_id and previous_table_id != payload.table_id:
        still_open = (await db.execute(select(HeldOrder.id).where(HeldOrder.table_id == previous_table_id).limit(1))).scalar_one_or_none()
        if still_open is None:
            prev_table = (await db.execute(select(DiningTable).where(DiningTable.id == previous_table_id, DiningTable.store_id == context.store.id))).scalar_one_or_none()
            if prev_table is not None and prev_table.status == "occupied":
                prev_table.status = "available"
    await db.commit()
    await db.refresh(held)
    return held_order_read(held, context.user.full_name, context.store.service_tax_rate, bool(dict(context.store.preferences or {}).get("tax_inclusive", False)))


def refund_read(refund: Refund, order: Order | None = None, cashier_name: str | None = None) -> RefundRead:
    items: list[RefundItemRead] = []
    subtotal = Decimal("0.00")
    item_count = Decimal("0")
    for raw in refund.items or []:
        quantity = Decimal(str(raw.get("quantity", 0)))
        item_count += quantity
        unit_price = Decimal(str(raw.get("unit_price", "0")))
        line_total = Decimal(str(raw.get("line_total", "0")))
        subtotal += line_total
        items.append(RefundItemRead(product_id=UUID(raw["product_id"]), order_item_id=UUID(str(raw["order_item_id"])) if raw.get("order_item_id") else None, variant_id=UUID(raw["variant_id"]) if raw.get("variant_id") else None, variant_name=raw.get("variant_name"), product_name=raw.get("product_name", ""), sku=raw.get("sku", ""), unit_price=unit_price, quantity=float(quantity), line_total=line_total))
    return RefundRead(
        id=refund.id,
        order_id=refund.order_id,
        order_number=order.order_number if order else None,
        cashier_name=cashier_name,
        method=refund.method,
        reason=refund.reason,
        currency_code=refund.currency_code,
        subtotal=subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        tax=refund.tax,
        total=refund.total,
        item_count=float(item_count),
        items=items,
        breakdown=refund.breakdown,
        created_at=refund.created_at,
    )


@router.get("/orders/{order_id}/refunds", response_model=list[RefundRead], tags=["orders"])
async def list_order_refunds(order_id: UUID, context: StoreContext = Depends(get_store_context_read), db: AsyncSession = Depends(get_db)) -> list[RefundRead]:
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    result = await db.execute(select(Refund, User.full_name).join(User, User.id == Refund.created_by).where(Refund.order_id == order.id).order_by(Refund.created_at.desc()))
    return [refund_read(refund, order, cashier_name) for refund, cashier_name in result.all()]


def _refund_amounts(order: Order, refund_subtotal: Decimal, places: int = 2) -> tuple[Decimal, Decimal, Decimal]:
    """The (discount_share, tax, total) to refund for a pre-tax ``refund_subtotal``.

    Prorates the order's captured discount and tax by the refunded line share, so
    a refund returns what the customer actually paid. Shared by ``_refund_order``
    and the approval gate so the gate never disagrees with the amount refunded.
    """
    order_subtotal = Decimal(str(order.subtotal or 0))
    ratio = (refund_subtotal / order_subtotal) if order_subtotal > 0 else Decimal("1.00")
    # Round each part in the store currency's precision, then derive the total
    # from the rounded parts: refunding half the tax on a 7,333 riel sale leaves
    # 333.5, and a cashier cannot hand back half a riel.
    subtotal = round_money(refund_subtotal, places)
    discount_share = round_money(Decimal(str(order.discount or 0)) * ratio, places)
    tax = round_money(Decimal(str(order.tax or 0)) * ratio, places)
    total = round_money(subtotal - discount_share + tax, places)
    return discount_share, tax, total


async def _restore_batch_quantity(db: AsyncSession, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal) -> None:
    """Return refunded units to their FEFO batch.

    Batches are consumed earliest-expiry-first on sale, so a full refund returns
    the units to the earliest-expiry batch. Products that are not batch-tracked
    (no batch rows) are left alone so no synthetic batch is created.
    """
    if not quantity or quantity <= 0:
        return
    batches = (await db.execute(select(ProductBatch).where(ProductBatch.store_id == store_id, ProductBatch.product_id == product_id, ProductBatch.variant_id == variant_id).order_by(ProductBatch.expiry_date.asc().nulls_last(), ProductBatch.created_at))).scalars().all()
    if batches:
        batches[0].quantity_on_hand = (batches[0].quantity_on_hand or Decimal("0")) + quantity


async def _refund_order(db: AsyncSession, context: StoreContext, membership: Membership, order_id: UUID, payload: RefundCreateRequest) -> RefundRead:
    await require_plan_feature(db, context.membership.company_id, "refunds")
    # Lock the order row: two cashiers refunding the same line at the same time
    # would both read the pre-refund quantities and refund it twice. The lock
    # serialises them, so the second sees the first refund and is refused.
    order = await order_by_id(db, order_id, for_update=True)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status != "paid":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only paid orders can be refunded")
    existing_refunds = (await db.execute(select(Refund).where(Refund.order_id == order.id))).scalars().all()
    items_by_id = {item.id: item for item in order.items}
    items_by_key: dict[tuple[UUID, UUID | None], list] = defaultdict(list)
    for item in order.items:
        items_by_key[(item.product_id, item.variant_id)].append(item)
    # Track refunded units per order line. Older refunds predate order_item_id in
    # the snapshot; attribute those by (product, variant) only when unambiguous.
    refunded_by_id: dict[UUID, Decimal] = defaultdict(int)
    for refund in existing_refunds:
        for raw in refund.items or []:
            quantity = Decimal(str(raw.get("quantity", 0)))
            if raw.get("order_item_id"):
                refunded_by_id[UUID(str(raw["order_item_id"]))] += quantity
                continue
            key = (UUID(raw["product_id"]), UUID(raw["variant_id"]) if raw.get("variant_id") else None)
            candidates = items_by_key.get(key, [])
            if len(candidates) == 1:
                refunded_by_id[candidates[0].id] += quantity
    snapshot: list[dict] = []
    subtotal = Decimal("0.00")
    for requested in payload.items:
        if requested.order_item_id is not None:
            order_item = items_by_id.get(requested.order_item_id)
        else:
            candidates = items_by_key.get((requested.product_id, requested.variant_id), [])
            if len(candidates) > 1:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Specify which line to refund; this product appears more than once")
            order_item = candidates[0] if candidates else None
        if not order_item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product is not part of this order")
        remaining = order_item.quantity - refunded_by_id.get(order_item.id, 0)
        if requested.quantity > remaining:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Only {remaining} of {order_item.product_name} can be refunded")
        requested_serials = [value.strip() for value in (requested.serial_numbers or []) if value.strip()]
        if requested_serials:
            if len(requested_serials) != int(requested.quantity):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Provide one serial per unit for {order_item.product_name}")
            on_order = set((await db.execute(select(ProductSerial.serial_number).where(ProductSerial.order_item_id == order_item.id, ProductSerial.status == "sold", ProductSerial.serial_number.in_(requested_serials)))).scalars().all())
            missing = [value for value in requested_serials if value not in on_order]
            if missing:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial not on this order: {', '.join(missing)}")
        line_total = (order_item.unit_price * requested.quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        subtotal += line_total
        snapshot.append({"product_id": str(order_item.product_id), "variant_id": str(order_item.variant_id) if order_item.variant_id else None, "variant_name": order_item.variant_name, "order_item_id": str(order_item.id), "product_name": order_item.product_name, "sku": order_item.sku, "unit_price": str(order_item.unit_price), "quantity": str(requested.quantity), "line_total": str(line_total), "serial_numbers": requested_serials, "unit_cost": str(order_item.cost_price) if order_item.cost_price is not None else None, "combo_components": order_item.combo_components})
    subtotal = subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Refund what the customer actually paid for these lines: prorate the order's
    # captured discount and tax by the refunded line share (shared with the
    # approval gate so the two always agree).
    order_subtotal = Decimal(str(order.subtotal or 0))
    _, tax, total = _refund_amounts(order, subtotal, await _store_money_places(db, context.store))
    previously_refunded = sum((existing.subtotal for existing in existing_refunds), Decimal("0.00"))
    is_full = order_subtotal > 0 and previously_refunded + subtotal >= order_subtotal
    method = payload.method
    if method == "original":
        first_tender = next((tender for tender in order.tenders if tender.kind == "payment"), None)
        method = first_tender.method if first_tender else (order.payments[0].provider if order.payments else "cash")
    for row in snapshot:
        refund_unit_cost = Decimal(str(row["unit_cost"])) if row.get("unit_cost") not in (None, "") else None
        if row.get("combo_components"):
            await restore_combo_components(db, context.store.id, row["combo_components"], Decimal(str(row["quantity"])), "refund", "order_refund", order.order_number, refund_unit_cost, context.user.id)
            continue
        if row.get("variant_id"):
            variant_id = UUID(row["variant_id"])
            balance_result = await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id == variant_id).with_for_update())
            balance = balance_result.scalar_one_or_none()
            if not balance:
                balance = VariantInventoryBalance(store_id=context.store.id, variant_id=variant_id, on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += Decimal(str(row["quantity"]))
            db.add(StockMovement(store_id=context.store.id, product_id=UUID(row["product_id"]), variant_id=variant_id, quantity=Decimal(str(row["quantity"])), movement_type="refund", reason="order_refund", reference_id=order.order_number, unit_cost=refund_unit_cost, created_by=context.user.id))
            if is_full:
                await _restore_batch_quantity(db, context.store.id, UUID(row["product_id"]), variant_id, Decimal(str(row["quantity"])))
        else:
            balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == UUID(row["product_id"])).with_for_update())
            balance = balance_result.scalar_one_or_none()
            if not balance:
                balance = InventoryBalance(store_id=context.store.id, product_id=UUID(row["product_id"]), on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += Decimal(str(row["quantity"]))
            db.add(StockMovement(store_id=context.store.id, product_id=UUID(row["product_id"]), quantity=Decimal(str(row["quantity"])), movement_type="refund", reason="order_refund", reference_id=order.order_number, unit_cost=refund_unit_cost, created_by=context.user.id))
            if is_full:
                await _restore_batch_quantity(db, context.store.id, UUID(row["product_id"]), None, Decimal(str(row["quantity"])))
    for row in snapshot:
        if row.get("order_item_id"):
            statement = select(ProductSerial).where(ProductSerial.order_item_id == UUID(row["order_item_id"]), ProductSerial.status == "sold")
            explicit_serials = row.get("serial_numbers") or []
            if explicit_serials:
                statement = statement.where(ProductSerial.serial_number.in_(explicit_serials))
            sold_serials = (await db.execute(statement.limit(int(Decimal(str(row["quantity"])))))).scalars().all()
            for serial in sold_serials:
                serial.status = "in_stock"
                serial.order_item_id = None
                serial.sold_at = None
                serial.customer_warranty_until = None
    if is_full:
        # A full refund reverses the whole sale: return the tip too and claw back
        # the loyalty points the sale earned (never below zero).
        tip = Decimal(str(order.tip or 0))
        if tip > 0:
            total = (total + tip).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if order.customer_id:
            prefs = dict(context.store.preferences or {})
            rate = Decimal(str(prefs.get("loyalty_pts_per_usd", 1)))
            if order.loyalty_awarded is not None:
                award = int(order.loyalty_awarded)
            else:
                award = int((Decimal(str(order.total)) - tip) * rate) if (prefs.get("loyalty_enabled", True) and rate > 0) else 0
            redeemed = int(order.redeemed_points or 0)
            if award > 0 or redeemed > 0:
                customer = (await db.execute(select(Customer).where(Customer.id == order.customer_id).with_for_update())).scalar_one_or_none()
                if customer:
                    # Claw back the points the sale earned and return any that were redeemed.
                    customer.points = max(0, customer.points - award) + redeemed
    refund_breakdown, split_method = refund_breakdown_from_payments(order.payments, total)
    if split_method:
        method = split_method
    refund = Refund(store_id=context.store.id, order_id=order.id, created_by=context.user.id, method=method, reason=(payload.reason or "").strip()[:255] or None, currency_code=order.currency_code, subtotal=subtotal, tax=tax, total=total, items=snapshot, breakdown=refund_breakdown)
    db.add(refund)
    if is_full:
        order.status = "refunded"
    await notify_company_managers(db, context.membership.company_id, context.store.id, "refund", f"Refund on {order.order_number}", f"{method.title()} refund of {total} {order.currency_code}")
    await queue_refund_note(db, context.store, order_number=order.order_number, total=total, currency_code=order.currency_code, method=method, actor=context.user.full_name)
    await log_audit(db, context.membership, context.store.id, "refunded", "order", order.id, {"order_number": order.order_number, "total": str(total), "method": method}, context.user)
    await record_activity(db, "order.refunded", company_id=context.membership.company_id, store_id=context.store.id, details={"company": await _company_name(db, context.membership.company_id), "store": context.store.name, "order_number": order.order_number, "amount": f"{total} {order.currency_code}", "method": method})
    # Authoritative activation milestone: a refund or full void. Non-raising and
    # on this transaction, so it rolls back with the refund row.
    emit(
        db,
        "order.refunded",
        company_id=context.membership.company_id,
        store_id=context.store.id,
        properties={"reason": (payload.reason or "").strip()[:80] or "unspecified", "currency": (order.currency_code or "USD")[:8]},
    )
    await db.commit()
    # Best-effort buyer confirmation in a second transaction so a mail problem
    # cannot undo the refund.
    try:
        company_name = await _company_name(db, context.membership.company_id)
        if await queue_refund_confirmation(db, order, context.store, company_name=company_name, amount=total, method=method):
            await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Could not queue the refund confirmation")
    return refund_read(refund, order, context.user.full_name)


async def _void_paid_order(db: AsyncSession, context: StoreContext, order: Order) -> RefundRead:
    """Void a paid order by refunding every remaining item (money, stock, serials)."""
    existing_refunds = (await db.execute(select(Refund).where(Refund.order_id == order.id))).scalars().all()
    items_by_key: dict[tuple[UUID, UUID | None], list] = defaultdict(list)
    for item in order.items:
        items_by_key[(item.product_id, item.variant_id)].append(item)
    refunded_by_id: dict[UUID, Decimal] = defaultdict(int)
    for refund in existing_refunds:
        for raw in refund.items or []:
            quantity = Decimal(str(raw.get("quantity", 0)))
            if raw.get("order_item_id"):
                refunded_by_id[UUID(str(raw["order_item_id"]))] += quantity
                continue
            key = (UUID(raw["product_id"]), UUID(raw["variant_id"]) if raw.get("variant_id") else None)
            candidates = items_by_key.get(key, [])
            if len(candidates) == 1:
                refunded_by_id[candidates[0].id] += quantity
    items = []
    for item in order.items:
        remaining = item.quantity - refunded_by_id.get(item.id, 0)
        if remaining > 0:
            items.append(RefundItemRequest(product_id=item.product_id, variant_id=item.variant_id, order_item_id=item.id, quantity=remaining))
    if not items:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This order has already been fully refunded")
    payload = RefundCreateRequest(method="original", reason="paid order void", items=items)
    result = await _refund_order(db, context, context.membership, order.id, payload)
    order.status = "cancelled"
    await db.commit()
    return result


async def load_approval_policy(db: AsyncSession, company_id: UUID) -> ApprovalPolicy:
    company = await get_company(db, company_id)
    stored = dict((company.settings or {}).get("approval_policy") or default_approval_policy())
    # Guarantee every gated action has a rule: a stored policy that omits one
    # (an older client, or hand-edited settings) must not silently fall open —
    # an enabled policy with no ``refund`` rule would run refunds ungated.
    rules = dict(stored.get("rules") or {})
    for action, rule in default_approval_policy()["rules"].items():
        rules.setdefault(action, rule)
    stored["rules"] = rules
    return ApprovalPolicy.model_validate(stored)


def approval_gate(rule, amount: Decimal) -> str:
    """How an action of the given amount is treated: allow, review or request."""
    if rule is None or rule.mode == "off":
        return "allow"
    if rule.threshold is not None and amount <= rule.threshold:
        return "allow"
    return "review" if rule.mode == "review" else "request"


async def flag_discount_review(db: AsyncSession, context: StoreContext, order: Order, subtotal: Decimal, discount: Decimal) -> None:
    """Flag an oversized discount for review. Discounts are never held: the sale cannot wait."""
    if discount <= 0 or subtotal <= 0:
        return
    policy = await load_approval_policy(db, context.membership.company_id)
    if not policy.enabled:
        return
    rule = policy.rules.get("discount")
    if rule is None or rule.mode == "off":
        return
    percent = (discount / subtotal * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rule.threshold is not None and percent <= rule.threshold:
        return
    await log_audit(db, context.membership, context.store.id, "discount_reviewed", "order", order.id, {"order_number": order.order_number, "discount": str(discount), "percent": str(percent), "mode": rule.mode}, context.user)
    await notify_company_managers(db, context.membership.company_id, context.store.id, "discount_review", f"Discount on {order.order_number}", f"{percent}% off ({discount} {order.currency_code}) by {context.user.full_name}")
    await record_activity(db, "order.discount_reviewed", company_id=context.membership.company_id, store_id=context.store.id, details={"company": await _company_name(db, context.membership.company_id), "store": context.store.name, "order_number": order.order_number, "percent": str(percent), "amount": f"{discount} {order.currency_code}"})


async def _apply_product_update(db: AsyncSession, *, store_id: UUID, membership: Membership, product: Product, payload, user: User) -> Product:
    """Apply a product update payload and audit any price/cost change.

    Shared by the catalog endpoint and the approval executor so an approved
    price/cost edit applies exactly what the requester sent.
    """
    if payload.track_serials is True and not product.track_serials:
        # Flipping the switch over unsynced stock creates the very divergence the
        # serial list is supposed to prevent.
        if not await serial_tracking_balances_match(db, store_id, product):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Stock and serials must agree before serial tracking can be turned on. Set stock to 0, or record a serial for every unit first.")
    price_before = product.price
    cost_before = product.cost_price
    for field in ("name", "sku", "price", "cost_price", "category_id", "description", "image", "barcode", "brand", "unit", "track_inventory", "track_serials", "attributes", "modifier_group_id", "tax_rate", "is_active"):
        value = getattr(payload, field)
        if value is not None:
            setattr(product, field, value.strip() if isinstance(value, str) and field in {"name", "sku", "barcode", "brand", "unit"} else value)
    if product.price != price_before or product.cost_price != cost_before:
        await log_audit(db, membership, store_id, "product_price_changed", "product", entity_id=product.id, details={"product": product.name, "price": str(product.price), "cost_price": str(product.cost_price) if product.cost_price is not None else None}, user=user)
    await db.commit()
    return product


async def _apply_inventory_change(db: AsyncSession, *, store_id: UUID, membership: Membership, product: Product, variant_id: UUID | None, quantity: Decimal, reason: str | None, user: User) -> InventoryRead:
    """Set a product or variant balance to ``quantity`` and record the movement.

    Shared by the inventory endpoint and the approval executor so an approved
    stock write-off applies exactly what the requester asked for.
    """
    if product.track_serials:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This product tracks serials. Add or remove a serial unit instead of adjusting the balance.")
    variant = None
    if variant_id:
        variant = (await db.execute(select(ProductVariant).where(ProductVariant.id == variant_id, ProductVariant.product_id == product.id))).scalar_one_or_none()
        if not variant:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Variant not found")
        balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id == variant.id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = VariantInventoryBalance(store_id=store_id, variant_id=variant.id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
    else:
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product.id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = InventoryBalance(store_id=store_id, product_id=product.id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
    difference = quantity - balance.on_hand
    # Value a downward adjustment at the unit's cost so profit and loss can
    # deduct the shrinkage; the basis is read before the balance moves.
    write_off_basis: Decimal | None = None
    if difference < 0:
        write_off_basis = await weighted_average_cost(db, store_id, product.id, variant.id if variant else None)
        if write_off_basis is None:
            write_off_basis = variant.cost_price if variant is not None else product.cost_price
    balance.on_hand = quantity
    if difference:
        details = {"product": product.name, "quantity": str(balance.on_hand), "reason": reason}
        if variant:
            details["variant"] = variant.name
        db.add(StockMovement(store_id=store_id, product_id=product.id, variant_id=variant.id if variant else None, quantity=difference, movement_type="manual_adjustment", reason=reason, unit_cost=write_off_basis, created_by=user.id))
        await log_audit(db, membership, store_id, "inventory_adjusted", "inventory", entity_id=product.id, details=details, user=user)
    if balance.on_hand <= (balance.reorder_point or 10):
        label = f"{product.name} · {variant.name}" if variant else product.name
        await notify_company_managers(db, membership.company_id, store_id, "low_stock", f"Low stock: {label}", f"Only {balance.on_hand} left (reorder point {balance.reorder_point or 10})")
    await db.commit()
    return await inventory_for_product(db, store_id, product)


async def _apply_points_change(db: AsyncSession, membership: Membership, customer: Customer, delta: int) -> dict:
    """Apply a loyalty-point delta, refusing to take a balance below zero."""
    updated = int(customer.points) + delta
    if updated < 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Customer only has {int(customer.points)} points")
    customer.points = updated
    await db.commit()
    return {"customer_id": str(customer.id), "points": updated}


async def _pending_approval_response(db: AsyncSession, membership: Membership, *, store_id: UUID, action: str, amount: Decimal, payload: dict, user: User, reason: str | None = None) -> JSONResponse:
    """Queue an approval request and return the 202 body the endpoints share."""
    policy = await load_approval_policy(db, membership.company_id)
    request = ApprovalRequest(company_id=membership.company_id, store_id=store_id, action=action, status="pending", amount=amount, reason=(reason or "").strip()[:255] or None, payload=payload, requested_by=user.id, expires_at=now_utc() + timedelta(minutes=policy.expiry_minutes))
    db.add(request)
    await notify_company_managers(db, membership.company_id, store_id, "approval_request", f"{action.replace('_', ' ').title()} needs approval", f"{amount} requested by {user.full_name}")
    await log_audit(db, membership, store_id, f"{action}_approval_requested", action, entity_id=None, details={"amount": str(amount)}, user=user)
    await record_activity(db, "approval.requested", company_id=membership.company_id, store_id=store_id, details={"company": await _company_name(db, membership.company_id), "action": action, "amount": str(amount)})
    await db.commit()
    await db.refresh(request)
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={"status": "pending_approval", "approval_request": ApprovalRequestRead.model_validate(request).model_dump(mode="json")})


async def restore_inventory(db: AsyncSession, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, movement_type: str, reason: str, reference_id: str | None, unit_cost: Decimal | None, created_by: UUID | None) -> None:
    """Return stock to the shelf, creating the balance row if this is its first receipt."""
    if variant_id:
        balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = VariantInventoryBalance(store_id=store_id, variant_id=variant_id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
    else:
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == store_id, InventoryBalance.product_id == product_id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = InventoryBalance(store_id=store_id, product_id=product_id, on_hand=0, reorder_point=10)
            db.add(balance)
            await db.flush()
    balance.on_hand += quantity
    db.add(StockMovement(store_id=store_id, product_id=product_id, variant_id=variant_id, quantity=quantity, movement_type=movement_type, reason=reason, reference_id=reference_id, unit_cost=unit_cost, created_by=created_by))


async def restore_combo_components(db: AsyncSession, store_id: UUID, combo_components: list, multiplier: Decimal, movement_type: str, reason: str, reference_id: str | None, unit_cost: Decimal | None, created_by: UUID | None) -> None:
    """Undo a combo sale by returning every component to stock (docs/combos-plan.md)."""
    for component in combo_components:
        product_id = UUID(component["product_id"])
        variant_id = UUID(component["variant_id"]) if component.get("variant_id") else None
        quantity = Decimal(str(component.get("quantity", "1"))) * multiplier
        await restore_inventory(db, store_id, product_id, variant_id, quantity, movement_type, reason, reference_id, unit_cost, created_by)


@router.post("/orders/{order_id}/refund", status_code=status.HTTP_201_CREATED, tags=["orders"])
async def create_order_refund(order_id: UUID, payload: RefundCreateRequest, context: StoreContext = Depends(get_store_context), membership: Membership = refund_roles, db: AsyncSession = Depends(get_db)):
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get("refund")
    order_items = {(line.product_id, line.variant_id): line for line in order.items}
    refund_subtotal = sum((order_items[(line.product_id, line.variant_id)].unit_price * line.quantity for line in payload.items if (line.product_id, line.variant_id) in order_items), Decimal("0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Gate on the amount actually refunded (post-discount, post-tax), not the gross.
    _, _, amount = _refund_amounts(order, refund_subtotal, await _store_money_places(db, context.store))
    gate = approval_gate(rule, amount) if policy.enabled else "allow"
    if gate == "allow":
        return await _refund_order(db, context, membership, order_id, payload)
    if gate == "review":
        result = await _refund_order(db, context, membership, order_id, payload)
        await log_audit(db, membership, context.store.id, "refund_reviewed", "order", order.id, {"order_number": order.order_number, "amount": str(amount), "mode": "review"}, user=context.user)
        await notify_company_managers(db, membership.company_id, context.store.id, "refund_review", f"Refund flagged on {order.order_number}", f"{amount} {order.currency_code} by {context.user.full_name}")
        await db.commit()
        return result
    is_approver = rule is not None and membership.role in rule.approvers
    if is_approver and not (policy.maker_checker and membership.role != "owner"):
        return await _refund_order(db, context, membership, order_id, payload)
    request = ApprovalRequest(company_id=membership.company_id, store_id=context.store.id, action="refund", status="pending", amount=amount, reason=(payload.reason or "").strip()[:255] or None, payload={"order_id": str(order.id), "items": [line.model_dump(mode="json") for line in payload.items], "method": payload.method, "reason": payload.reason}, requested_by=context.user.id, expires_at=now_utc() + timedelta(minutes=policy.expiry_minutes))
    db.add(request)
    await notify_company_managers(db, membership.company_id, context.store.id, "approval_request", f"Refund needs approval on {order.order_number}", f"{amount} {order.currency_code} requested by {context.user.full_name}")
    await log_audit(db, membership, context.store.id, "refund_approval_requested", "order", order.id, {"order_number": order.order_number, "amount": str(amount)}, context.user)
    await record_activity(db, "approval.requested", company_id=membership.company_id, store_id=context.store.id, details={"company": await _company_name(db, membership.company_id), "action": "refund", "order_number": order.order_number, "amount": f"{amount} {order.currency_code}"})
    await db.commit()
    await db.refresh(request)
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content={"status": "pending_approval", "approval_request": ApprovalRequestRead.model_validate(request).model_dump(mode="json")})


@router.get("/approvals", response_model=list[ApprovalRequestRead], tags=["approvals"])
async def list_approvals(membership: Membership = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "approvals.decide")), db: AsyncSession = Depends(get_db), status_filter: str = Query(default="pending", alias="status")) -> list[ApprovalRequestRead]:
    statement = select(ApprovalRequest).where(ApprovalRequest.company_id == membership.company_id).order_by(ApprovalRequest.created_at.desc()).limit(200)
    if status_filter:
        statement = statement.where(ApprovalRequest.status == status_filter)
    return [ApprovalRequestRead.model_validate(row) for row in (await db.execute(statement)).scalars().all()]


@router.post("/approvals/{request_id}/reject", response_model=ApprovalRequestRead, tags=["approvals"])
async def reject_approval(request_id: UUID, payload: ApprovalDecisionRequest, membership: Membership = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "approvals.decide")), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> ApprovalRequestRead:
    request = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == request_id, ApprovalRequest.company_id == membership.company_id))).scalar_one_or_none()
    if not request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if request.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This request has already been decided")
    if request.expires_at and request.expires_at < now_utc():
        request.status = "expired"
        request.decided_at = now_utc()
        await db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This request has expired")
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get(request.action)
    if rule is None or membership.role not in rule.approvers:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not allowed to reject this action")
    if policy.maker_checker and request.requested_by == membership.user_id and membership.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot reject your own request")
    request.status = "rejected"
    request.decided_by = membership.user_id
    request.decided_at = now_utc()
    request.decision_reason = (payload.reason or "").strip()[:255] or None
    if request.action == "expense" and (request.payload or {}).get("expense_id"):
        try:
            expense = await db.get(Expense, UUID(str((request.payload or {})["expense_id"])))
        except ValueError:
            expense = None
        if expense is not None and expense.company_id == membership.company_id:
            expense.status = "rejected"
    await log_audit(db, membership, request.store_id, "approval_rejected", "approval", request.id, {"action": request.action, "reason": request.decision_reason}, user)
    await record_activity(db, "approval.rejected", company_id=membership.company_id, store_id=request.store_id, details={"company": await _company_name(db, membership.company_id), "action": request.action})
    await db.commit()
    await db.refresh(request)
    return ApprovalRequestRead.model_validate(request)


@router.post("/approvals/{request_id}/approve", tags=["approvals"])
async def approve_approval(request_id: UUID, payload: ApprovalDecisionRequest, context: StoreContext = Depends(get_store_context), membership: Membership = Depends(require_roles_or_permission(("owner", "manager", "inventory_manager"), "approvals.decide")), db: AsyncSession = Depends(get_db)):
    request = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == request_id, ApprovalRequest.company_id == membership.company_id))).scalar_one_or_none()
    if not request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if request.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This request has already been decided")
    if request.expires_at and request.expires_at < now_utc():
        request.status = "expired"
        request.decided_at = now_utc()
        await db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This request has expired")
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get(request.action)
    if rule is None or membership.role not in rule.approvers:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not allowed to approve this action")
    if policy.maker_checker and request.requested_by == membership.user_id and membership.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot approve your own request")
    request_payload = request.payload or {}
    if request.action == "refund":
        store = await db.get(Store, request.store_id)
        refund_payload = RefundCreateRequest.model_validate({"items": request_payload.get("items") or [], "method": request_payload.get("method") or "original", "reason": request_payload.get("reason")})
        result = await _refund_order(db, StoreContext(user=context.user, membership=membership, store=store), membership, UUID(str(request_payload.get("order_id"))), refund_payload)
        body = result.model_dump(mode="json")
    elif request.action == "stock_write_off":
        product = (await db.execute(select(Product).where(Product.id == UUID(str(request_payload.get("product_id"))), Product.company_id == membership.company_id, Product.is_active.is_(True)))).scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The product no longer exists")
        variant_id = UUID(str(request_payload["variant_id"])) if request_payload.get("variant_id") else None
        result = await _apply_inventory_change(db, store_id=request.store_id, membership=membership, product=product, variant_id=variant_id, quantity=Decimal(str(request_payload.get("quantity"))), reason=(request_payload.get("reason") or "approved stock adjustment"), user=context.user)
        body = result.model_dump(mode="json")
    elif request.action == "loyalty_adjust":
        customer = (await db.execute(select(Customer).where(Customer.id == UUID(str(request_payload.get("customer_id"))), Customer.company_id == membership.company_id))).scalar_one_or_none()
        if not customer:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The customer no longer exists")
        body = await _apply_points_change(db, membership, customer, int(request_payload.get("delta") or 0))
    elif request.action == "price_cost_edit":
        product = (await db.execute(select(Product).where(Product.id == UUID(str(request_payload.get("product_id"))), Product.company_id == membership.company_id, Product.is_active.is_(True)))).scalar_one_or_none()
        if not product:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The product no longer exists")
        update_request = ProductUpdateRequest.model_validate(request_payload)
        await _apply_product_update(db, store_id=request.store_id, membership=membership, product=product, payload=update_request, user=context.user)
        body = {"product_id": str(product.id), "price": str(product.price), "cost_price": str(product.cost_price) if product.cost_price is not None else None}
    elif request.action == "cancel_paid_order":
        order = await order_by_id(db, UUID(str(request_payload.get("order_id"))))
        if order.store_id != request.store_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The order no longer exists")
        store = await db.get(Store, request.store_id)
        await _void_paid_order(db, StoreContext(user=context.user, membership=membership, store=store), order)
        body = {"order_id": str(order.id), "status": order.status}
    elif request.action == "expense":
        try:
            expense = await db.get(Expense, UUID(str(request_payload.get("expense_id"))))
        except ValueError:
            expense = None
        if expense is None or expense.company_id != membership.company_id:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The expense no longer exists")
        if expense.status != "pending":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This expense has already been decided")
        expense.status = "posted"
        expense.approved_by = membership.user_id
        expense.approved_at = now_utc()
        body = {"expense_id": str(expense.id), "status": expense.status, "amount": str(expense.amount), "currency_code": expense.currency_code}
    elif request.action == "repair_quote":
        try:
            repair_id = UUID(str(request_payload.get("repair_order_id")))
        except (TypeError, ValueError):
            repair_id = None
        repair = (
            await db.execute(
                select(RepairOrder)
                .where(RepairOrder.id == repair_id, RepairOrder.company_id == membership.company_id)
                .options(selectinload(RepairOrder.lines), selectinload(RepairOrder.events))
                .with_for_update()
            )
        ).scalar_one_or_none()
        if repair is None or repair.status != "quoted":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The repair job is no longer awaiting approval")
        current_total = await _repair_quote_total(db, repair.id)
        if request.amount is not None and Decimal(str(request.amount)) != current_total:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The quote total changed after the approval was requested")
        approval_note = ((request_payload.get("note") or "").strip() or "Customer approved the quote") + f" · approved by {context.user.full_name}"
        await _repair_transition(db, repair, from_statuses=("quoted",), to_status="approved", note=approval_note, actor_id=context.user.id, detail="approve the quote")
        repair.approved_at = now_utc()
        repair.approved_by = context.user.id
        body = {"repair_order_id": str(repair.id), "job_number": repair.job_number, "status": repair.status}
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported approval action")
    request.status = "approved"
    request.decided_by = membership.user_id
    request.decided_at = now_utc()
    request.decision_reason = (payload.reason or "").strip()[:255] or None
    await log_audit(db, membership, request.store_id, "approval_approved", "approval", request.id, {"action": request.action}, context.user)
    await record_activity(db, "approval.approved", company_id=membership.company_id, store_id=request.store_id, details={"company": await _company_name(db, membership.company_id), "action": request.action})
    await db.commit()
    return JSONResponse(content=body)


async def _subscription_with_effective_plan(db: AsyncSession, subscription: Subscription) -> SubscriptionRead:
    """Serialise a subscription with the terms actually in force today."""
    result = SubscriptionRead.model_validate(subscription)
    entitlement = await load_entitlement(db, subscription.company_id)
    result.effective_plan = PlanRead.model_validate(entitlement.plan)
    paid_through = subscription.ends_at
    if paid_through is not None:
        rows = (
            await db.execute(
                select(Subscription).where(
                    Subscription.company_id == subscription.company_id,
                    Subscription.status == "active",
                )
            )
        ).scalars().all()
        for row in sorted(rows, key=lambda item: item.starts_at):
            if row.id == subscription.id or row.ends_at is None:
                continue
            if row.starts_at <= paid_through and row.ends_at > paid_through:
                paid_through = row.ends_at
    result.paid_through = paid_through
    return result


@router.get("/billing/subscription", response_model=SubscriptionRead, tags=["billing"])
async def current_subscription(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> SubscriptionRead:
    rows = (await db.execute(select(Subscription).where(Subscription.company_id == membership.company_id, Subscription.status.in_(["active", "pending"])).order_by(Subscription.created_at.desc()))).scalars().all()
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    # Prefer the subscription actually in force (grace respected) over a newer
    # pending checkout or a lapsed row, so the reported plan matches entitlement.
    subscription = next((row for row in rows if is_in_force(row)), rows[0])
    return await _subscription_with_effective_plan(db, subscription)


@router.get("/billing/usage", response_model=BillingUsageRead, tags=["billing"])
async def billing_usage(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> BillingUsageRead:
    """Paid transactions consumed in the current plan's counting window."""
    usage = await transaction_usage(db, membership.company_id)
    return BillingUsageRead(
        plan_code=usage.plan.code,
        plan_name=usage.plan.name,
        billing_cycle=usage.billing_cycle,
        period_start=usage.period_start,
        period_end=usage.period_end,
        transaction_limit=usage.limit,
        transactions_used=usage.used,
        transactions_remaining=max(usage.limit - usage.used, 0),
    )


@router.put("/billing/schedule", response_model=SubscriptionRead, tags=["billing"])
async def schedule_plan_change(payload: BillingScheduleRequest, membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> SubscriptionRead:
    ent = await load_entitlement(db, membership.company_id)
    current = ent.subscription
    if current is None or current.plan_code == FREE_PLAN_CODE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An active paid plan is required to schedule a change")
    target = await get_plan(db, payload.plan_code)
    if target.code == current.plan_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This plan is already active")
    keep_store_ids = list(dict.fromkeys(payload.keep_store_ids))
    keep_member_ids = list(dict.fromkeys(payload.keep_member_ids))
    if len(keep_store_ids) > target.max_stores:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{target.name} allows at most {target.max_stores} store(s)")
    try:
        parsed_store_ids = [UUID(raw_id) for raw_id in keep_store_ids]
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more store identifiers are invalid")
    if keep_store_ids:
        valid_stores = await db.scalar(select(func.count(Store.id)).where(Store.company_id == membership.company_id, Store.id.in_(parsed_store_ids)))
        if valid_stores != len(parsed_store_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more stores are not part of this workspace")
    if len(keep_member_ids) > target.max_members:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{target.name} allows at most {target.max_members} team member(s)")
    try:
        parsed_member_ids = [UUID(raw_id) for raw_id in keep_member_ids]
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more team member identifiers are invalid")
    if keep_member_ids:
        valid_members = await db.scalar(select(func.count(Membership.id)).where(Membership.company_id == membership.company_id, Membership.id.in_(parsed_member_ids)))
        if valid_members != len(parsed_member_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more team members are not part of this workspace")
    current.scheduled_plan_code = target.code
    current.scheduled_store_ids = keep_store_ids or None
    current.scheduled_member_ids = keep_member_ids or None
    await db.commit()
    await db.refresh(current)
    return await _subscription_with_effective_plan(db, current)


@router.delete("/billing/schedule", response_model=SubscriptionRead, tags=["billing"])
async def clear_plan_schedule(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> SubscriptionRead:
    ent = await load_entitlement(db, membership.company_id)
    current = ent.subscription
    if current is None or ent.synthetic_free:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active plan to reschedule")
    current.scheduled_plan_code = None
    current.scheduled_store_ids = None
    current.scheduled_member_ids = None
    await db.commit()
    await db.refresh(current)
    return await _subscription_with_effective_plan(db, current)


async def _projected_billing_coverage(
    db: AsyncSession, company_id: UUID, plan_code: str, billing_cycle: str, approved: datetime
) -> tuple[datetime, datetime]:
    """What a checkout paid now would cover.

    Mirrors fulfilment's boundary rules so the modal's "Covers ..." line matches
    what the payment will actually buy: an early same-plan renewal stacks after
    the current (or already-queued) period, a scheduled switch starts at the end
    of the current period, and an upgrade starts today.
    """
    actives = (
        await db.execute(select(Subscription).where(Subscription.company_id == company_id, Subscription.status == "active"))
    ).scalars().all()
    governing = next((active for active in actives if is_in_force(active)), None)
    start = approved
    if governing is not None and governing.ends_at is not None and governing.ends_at > approved:
        if governing.plan_code == plan_code:
            queued = next(
                (
                    active
                    for active in actives
                    if active.plan_code == plan_code
                    and active.starts_at is not None
                    and active.starts_at > approved
                    and active.ends_at is not None
                ),
                None,
            )
            start = queued.ends_at if queued is not None else governing.ends_at
        elif governing.scheduled_plan_code == plan_code:
            start = governing.ends_at
    return start, period_end(start, billing_cycle)


@router.post("/billing/checkout", response_model=BillingCheckoutRead, status_code=status.HTTP_201_CREATED, tags=["billing"])
async def create_billing_checkout(payload: BillingCheckoutRequest, membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> BillingCheckoutRead:
    # Renewal must keep working for a plan the company is already on, even if an
    # admin has archived it. New purchases still require an active plan.
    plan = await get_plan(db, payload.plan_code, include_inactive=True)
    if plan.monthly_price <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Free plan does not need payment")
    ent = await load_entitlement(db, membership.company_id)
    if not plan.is_active:
        existing = {ent.subscription.plan_code if ent.subscription else None, ent.expired.plan_code if ent.expired else None}
        if plan.code not in existing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Plan not found")
    governing = ent.subscription
    if (
        governing is not None
        and governing.plan_code != FREE_PLAN_CODE
        and plan.code != FREE_PLAN_CODE
        and plan.monthly_price < ent.plan.monthly_price
        and governing.scheduled_plan_code != plan.code
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{plan.name} is a downgrade from your current {ent.plan.name} plan. Downgrades are scheduled for the end of your current period from Billing — nothing is charged today.",
        )
    billing_cycle = payload.billing_cycle
    total_amount = period_total(plan.monthly_price, billing_cycle)
    now = now_utc()

    # A double click (or a re-render) must not mint a second QR/payment for one
    # intent. Reuse a very recent open checkout for the same plan and cycle
    # instead of creating another row (which would show up as a second invoice).
    recent = (
        await db.execute(
            select(BillingPayment)
            .join(Subscription, Subscription.id == BillingPayment.subscription_id)
            .where(
                BillingPayment.company_id == membership.company_id,
                BillingPayment.plan_code == plan.code,
                BillingPayment.billing_cycle == billing_cycle,
                BillingPayment.status.in_(["pending", "scanned"]),
                BillingPayment.fulfilled_at.is_(None),
                BillingPayment.created_at >= now - timedelta(minutes=2),
                Subscription.status == "pending",
            )
            .order_by(BillingPayment.created_at.desc())
        )
    ).scalars().first()
    if recent is not None:
        recent_subscription = await db.get(Subscription, recent.subscription_id)
        if recent_subscription is not None:
            return BillingCheckoutRead(
                subscription=SubscriptionRead.model_validate(recent_subscription),
                payment=BillingPaymentRead.model_validate(recent),
            )

    pending_result = await db.execute(select(Subscription).where(Subscription.company_id == membership.company_id, Subscription.status == "pending").order_by(Subscription.created_at.desc()))
    for pending_subscription in pending_result.scalars().all():
        pending_subscription.status = "canceled"
        pending_subscription.ends_at = now
        # Close the superseded checkout's QR too. Otherwise the old payment stays
        # open at the provider, lingers in Payment history as a second "invoice",
        # and the Billing page keeps selecting it as the live checkout after a
        # different payment has already succeeded.
        superseded = (
            await db.execute(
                select(BillingPayment).where(
                    BillingPayment.subscription_id == pending_subscription.id,
                    BillingPayment.status.in_(["pending", "scanned"]),
                )
            )
        ).scalars().all()
        for old_payment in superseded:
            old_payment.status = "expired"
    subscription = Subscription(
        company_id=membership.company_id,
        plan_code=plan.code,
        billing_cycle=billing_cycle,
        status="pending",
        starts_at=now,
        plan_terms=plan_terms(plan),
    )
    db.add(subscription)
    await db.flush()
    covers_from, covers_until = await _projected_billing_coverage(db, membership.company_id, plan.code, billing_cycle, now)
    reference = f"plan-{membership.company_id}-{uuid.uuid4().hex}"
    provider_metadata = {"type": "subscription", "subscription_id": str(subscription.id), "plan_code": plan.code, "billing_cycle": billing_cycle}
    provider, provider_payment = await request_billing_payment(db, total_amount, reference, provider_metadata)
    provider_metadata["provider"] = provider
    payment = BillingPayment(subscription_id=subscription.id, company_id=membership.company_id, plan_code=plan.code, billing_cycle=billing_cycle, provider=provider, amount=total_amount, currency_code=provider_payment.currency, external_id=provider_payment.id, reference_id=provider_payment.reference_id or reference, status=provider_payment.status, qr_string=provider_payment.qr_string, checkout_url=provider_payment.checkout_url, covers_from=covers_from, covers_until=covers_until, provider_metadata=provider_metadata)
    db.add(payment)
    await db.commit()
    await db.refresh(subscription)
    await db.refresh(payment)
    return BillingCheckoutRead(subscription=SubscriptionRead.model_validate(subscription), payment=BillingPaymentRead.model_validate(payment))


@router.delete("/billing/checkout", response_model=SubscriptionRead, tags=["billing"])
async def cancel_pending_checkout(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db)) -> SubscriptionRead:
    """Cancel an unpaid pending checkout and fall back to the current plan.

    A pending checkout never takes a user off the plan they already paid for:
    cancelling marks pending subscriptions ``canceled``, expires their still-open
    payments (so a late webhook cannot activate them) and returns the governing
    subscription. When no paid plan is in force (a plan picked during onboarding
    that was never paid) the workspace falls back to the Free plan with its
    capacity enforced.
    """
    company_id = membership.company_id
    now = now_utc()
    pending_result = await db.execute(select(Subscription).where(Subscription.company_id == company_id, Subscription.status == "pending"))
    pending_rows = list(pending_result.scalars().all())
    if not pending_rows:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No pending checkout to cancel")
    for subscription in pending_rows:
        subscription.status = "canceled"
        subscription.ends_at = now
        open_payments = (
            await db.execute(
                select(BillingPayment).where(
                    BillingPayment.subscription_id == subscription.id,
                    BillingPayment.status.in_(["pending", "scanned"]),
                )
            )
        ).scalars().all()
        for payment in open_payments:
            payment.status = "expired"
    ent = await load_entitlement(db, company_id)
    if ent.subscription is not None and not ent.synthetic_free:
        governing = ent.subscription
    else:
        free_plan = await db.get(Plan, FREE_PLAN_CODE)
        if free_plan is None:
            raise LookupError("Free plan is not configured")
        paused_store_ids = await pause_stores_over_capacity(db, company_id, limit=free_plan.max_stores)
        revoked_member_ids = await revoke_staff_over_capacity(db, company_id)
        governing = Subscription(
            company_id=company_id,
            plan_code=FREE_PLAN_CODE,
            billing_cycle="monthly",
            status="active",
            starts_at=now,
            ends_at=None,
            paused_store_ids=paused_store_ids,
            paused_member_ids=revoked_member_ids,
        )
        db.add(governing)
        await db.flush()
        await record_capacity_actions(
            db, subscription=governing, resource_type="store", resource_ids=paused_store_ids, action="pause", reason="checkout_cancelled"
        )
        await record_capacity_actions(
            db, subscription=governing, resource_type="member", resource_ids=revoked_member_ids, action="pause", reason="checkout_cancelled"
        )
    await db.commit()
    await db.refresh(governing)
    return await _subscription_with_effective_plan(db, governing)


@router.get("/billing/payments", response_model=list[BillingPaymentRead], tags=["billing"])
async def billing_payments(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db), limit: int = Query(default=50, ge=1, le=100)) -> list[BillingPaymentRead]:
    query = select(BillingPayment).join(Subscription, Subscription.id == BillingPayment.subscription_id).where(Subscription.company_id == membership.company_id).order_by(BillingPayment.created_at.desc()).limit(limit)
    return [BillingPaymentRead.model_validate(payment) for payment in (await db.execute(query)).scalars().all()]


@router.get("/billing/receipts", response_model=list[BillingReceiptRead], tags=["billing"])
async def billing_receipts(membership: Membership = billing_manage_roles, db: AsyncSession = Depends(get_db), limit: int = Query(default=50, ge=1, le=100)) -> list[BillingReceiptRead]:
    query = select(BillingReceipt).where(BillingReceipt.company_id == membership.company_id).order_by(BillingReceipt.created_at.desc()).limit(limit)
    return [BillingReceiptRead.model_validate(receipt) for receipt in (await db.execute(query)).scalars().all()]


@router.get("/team", response_model=list[MembershipRead], tags=["team"])
async def list_team(membership: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> list[MembershipRead]:
    result = await db.execute(select(Membership).where(Membership.company_id == membership.company_id).options(selectinload(Membership.user)).order_by(Membership.created_at))
    memberships = result.scalars().all()
    output = []
    for member in memberships:
        output.append(MembershipRead(id=member.id, user_id=member.user_id, company_id=member.company_id, role=member.role, status=member.status, user=user_read(member.user), store_ids=await get_membership_stores(db, member.id)))
    return output


@router.post("/team/invitations", response_model=InvitationRead, status_code=status.HTTP_201_CREATED, tags=["team"])
async def invite_team_member(payload: InvitationCreateRequest, membership: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> InvitationRead:
    block_detail = await member_capacity_block_detail(db, membership.company_id, count_invited=True, action="invite team members")
    if block_detail:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=block_detail)
    if payload.store_ids:
        await require_plan_feature(db, membership.company_id, "roles_permissions")
        valid_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == membership.company_id, Store.id.in_(payload.store_ids), Store.is_active.is_(True)))
        if valid_count != len(set(payload.store_ids)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more stores are not available")
    await _validate_assignable_role(db, membership.company_id, payload.role)
    raw_token = create_opaque_token()
    invitation = Invitation(company_id=membership.company_id, email=payload.email.lower(), role=payload.role, store_ids=[str(store_id) for store_id in payload.store_ids], token_hash=hash_opaque_token(raw_token), expires_at=now_utc() + timedelta(days=7), invited_by=membership.user_id)
    db.add(invitation)
    company = await get_company(db, membership.company_id)
    await record_activity(db, "team.invited", company_id=membership.company_id, email=invitation.email, details={"company": company.name, "role": invitation.role})
    await queue_team_activity(db, membership.company_id, title=f"Team invite · {company.name}", detail=f"{invitation.email} was invited as {invitation.role}.")
    await db.commit()
    await db.refresh(invitation)
    await send_invitation_email(invitation.email, raw_token, company.name)
    return InvitationRead.model_validate({**invitation.__dict__, "dev_invitation_token": raw_token if settings.environment in {"development", "test"} else None})


@router.post("/team/invitations/accept", response_model=TokenResponse, tags=["team"])
async def accept_team_invitation(payload: InvitationAcceptRequest, response: Response, request: Request, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    result = await db.execute(select(Invitation).where(Invitation.token_hash == hash_opaque_token(payload.token)))
    invitation = result.scalar_one_or_none()
    if not invitation or invitation.accepted_at or invitation.expires_at < now_utc():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation is invalid or expired")
    existing_result = await db.execute(select(User).where(User.email == invitation.email))
    if existing_result.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists; sign in instead")
    block_detail = await member_capacity_block_detail(db, invitation.company_id, count_invited=False, action="accept team invitations")
    if block_detail:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=block_detail)
    user = User(email=invitation.email, full_name=payload.full_name.strip(), password_hash=hash_password(payload.password), is_email_verified=True)
    db.add(user)
    await db.flush()
    member = Membership(company_id=invitation.company_id, user_id=user.id, role=invitation.role, status="active")
    db.add(member)
    await db.flush()
    store_ids = [UUID(store_id) for store_id in invitation.store_ids]
    if not store_ids:
        stores_result = await db.execute(select(Store.id).where(Store.company_id == invitation.company_id, Store.is_active.is_(True)))
        store_ids = list(stores_result.scalars().all())
    for store_id in store_ids:
        db.add(MembershipStore(membership_id=member.id, store_id=store_id))
    invitation.accepted_at = now_utc()
    await record_activity(db, "team.invitation_accepted", user=user, company_id=invitation.company_id, details={"company": await _company_name(db, invitation.company_id), "role": invitation.role})
    await queue_team_activity(db, invitation.company_id, title="Team member joined", detail=f"{user.full_name} ({user.email}) joined as {invitation.role}.")
    session, refresh_token = await create_session(db, user, remember=True, request=request)
    cookie_max_age = session_cookie_max_age(session)
    await db.commit()
    await db.refresh(user)
    _set_refresh_cookie(response, refresh_token, max_age=cookie_max_age)
    return TokenResponse(
        access_token=create_token(user.id, session_id=session.id),
        expires_in=settings.jwt_access_ttl_minutes * 60,
        user=user_read(user),
    )


@router.patch("/team/{membership_id}", response_model=MembershipRead, tags=["team"])
async def update_team_member(membership_id: UUID, payload: MembershipUpdateRequest, actor: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> MembershipRead:
    result = await db.execute(select(Membership).where(Membership.id == membership_id, Membership.company_id == actor.company_id).options(selectinload(Membership.user)))
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found")
    if member.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Owner role cannot be changed")
    if payload.role is not None or payload.store_ids is not None:
        await require_plan_feature(db, actor.company_id, "roles_permissions")
    if payload.role is not None:
        await _validate_assignable_role(db, actor.company_id, payload.role)
        member.role = payload.role
    if payload.store_ids is not None:
        valid_count = await db.scalar(select(func.count(Store.id)).where(Store.company_id == actor.company_id, Store.id.in_(payload.store_ids), Store.is_active.is_(True)))
        if valid_count != len(set(payload.store_ids)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more stores are not available")
        old_links = (await db.execute(select(MembershipStore).where(MembershipStore.membership_id == member.id))).scalars().all()
        for link in old_links:
            await db.delete(link)
        for store_id in payload.store_ids:
            db.add(MembershipStore(membership_id=member.id, store_id=store_id))
    if payload.status is not None:
        if payload.status == "active" and member.status != "active" and member.role != "owner":
            ent = await load_entitlement(db, actor.company_id)
            active_count = await db.scalar(select(func.count(Membership.id)).where(Membership.company_id == actor.company_id, Membership.status == "active"))
            if ent.plan and active_count >= ent.plan.max_members:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{ent.plan.name} plan allows {ent.plan.max_members} active team member(s). Upgrade your plan to add more.")
        member.status = payload.status
    await queue_team_activity(db, actor.company_id, title="Team member updated", detail=f"{member.user.full_name} is now {member.role} ({member.status}).")
    await db.commit()
    return MembershipRead(id=member.id, user_id=member.user_id, company_id=member.company_id, role=member.role, status=member.status, user=user_read(member.user), store_ids=await get_membership_stores(db, member.id))


@router.delete("/team/{membership_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["team"])
async def remove_team_member(membership_id: UUID, actor: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> Response:
    result = await db.execute(select(Membership).where(Membership.id == membership_id, Membership.company_id == actor.company_id))
    member = result.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found")
    if member.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Owner cannot be removed")
    removed_user = await db.get(User, member.user_id)
    label = (removed_user.full_name or removed_user.email) if removed_user else "A team member"
    await queue_team_activity(db, actor.company_id, title="Team member removed", detail=f"{label} was removed from the team.")
    member.status = "revoked"
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def signature_failure_reason(raw_body: bytes, signature: str, secret: str | None, mode: str, environment: str) -> str | None:
    """Return why a ChmabaPay signature is rejected, or ``None`` when it is valid."""
    if not secret:
        if mode == "mock" and environment != "production":
            return None
        return "the webhook secret is not configured"
    if not signature:
        return "the signature header is missing"
    pieces = {part.split("=", 1)[0]: part.split("=", 1)[1] for part in signature.split(",") if "=" in part}
    timestamp = pieces.get("t")
    received = pieces.get("v1")
    if not timestamp or not received:
        return "the signature header is malformed"
    try:
        age = abs(now_utc().timestamp() - int(timestamp))
    except ValueError:
        return "the signature timestamp is invalid"
    if age >= 300:
        return "the signature timestamp is stale"
    expected = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(received, expected):
        return "the signature does not match the configured secret"
    return None


def signature_is_valid(raw_body: bytes, signature: str, secret: str | None, mode: str, environment: str) -> bool:
    return signature_failure_reason(raw_body, signature, secret, mode, environment) is None


TERMINAL_BILLING_PAYMENT_STATUSES = frozenset({"paid", "failed", "expired", "canceled"})


async def _issue_billing_receipt(
    db: AsyncSession,
    *,
    payment: BillingPayment,
    subscription: Subscription,
    period_start: datetime | None,
    period_end: datetime | None,
    paid_at: datetime,
) -> BillingReceipt:
    """Issue the immutable receipt for a fulfilled payment.

    Called only from :func:`fulfill_billing_payment`, which is itself guarded by
    ``BillingPayment.fulfilled_at`` — so exactly one receipt is ever created per
    payment. The number is drawn from ``billing_receipt_number_seq``.
    """
    sequence = await db.scalar(text("SELECT nextval('billing_receipt_number_seq')"))
    receipt = BillingReceipt(
        receipt_number=f"CHM-{paid_at.year}-{int(sequence):06d}",
        company_id=payment.company_id,
        subscription_id=subscription.id,
        billing_payment_id=payment.id,
        plan_code=payment.plan_code or subscription.plan_code,
        billing_cycle=payment.billing_cycle or subscription.billing_cycle,
        period_start=period_start,
        period_end=period_end,
        amount=payment.amount,
        currency_code=payment.currency_code,
        provider=payment.provider,
        paid_at=paid_at,
    )
    db.add(receipt)
    # Queue the receipt email in the same transaction as the receipt itself:
    # ``fulfill_billing_payment`` is idempotent, so this runs exactly once.
    await queue_billing_receipt_email(
        db,
        company_id=payment.company_id,
        plan_code=receipt.plan_code,
        amount=receipt.amount,
        currency_code=receipt.currency_code,
        receipt_number=receipt.receipt_number,
        period_end=receipt.period_end,
        paid_at=paid_at,
    )
    return receipt


async def _close_pending_subscription_after_terminal_payment(
    db: AsyncSession, payment: BillingPayment
) -> None:
    """Cancel a pending checkout once its only payment is terminal.

    A failed/expired QR must not leave a ``pending`` subscription behind: it
    would keep being reported as the company's plan and keep producing
    "complete your payment" messages for a checkout that can no longer be paid.
    If another open payment still exists for the same subscription, leave it
    alone - that row can still settle.
    """
    subscription = await db.get(Subscription, payment.subscription_id)
    if subscription is None or subscription.status != "pending":
        return
    other_open = await db.scalar(
        select(func.count(BillingPayment.id)).where(
            BillingPayment.subscription_id == subscription.id,
            BillingPayment.id != payment.id,
            BillingPayment.status.in_(["pending", "scanned"]),
        )
    )
    if other_open:
        return
    subscription.status = "canceled"
    subscription.ends_at = now_utc()


async def _record_late_billing_payment(
    db: AsyncSession, payment: BillingPayment, approved_at: datetime | None
) -> None:
    """Record a payment that arrived after its checkout was closed.

    Policy is manual review: entitlement is not changed and no receipt is
    issued, but the event must never be silent. Mark the payment once (so a
    webhook retry does not spam the activity feed) and surface it to the
    platform team for a refund or a manual grant.
    """
    metadata = dict(payment.provider_metadata or {})
    if metadata.get("late_paid_reported_at"):
        return
    reported_at = approved_at or now_utc()
    metadata["late_paid_reported_at"] = reported_at.isoformat()
    payment.provider_metadata = metadata
    logger.critical(
        "Late payment for terminal billing checkout: payment=%s company=%s plan=%s amount=%s %s status=%s",
        payment.id,
        payment.company_id,
        payment.plan_code,
        payment.amount,
        payment.currency_code,
        payment.status,
    )
    try:
        await record_activity(
            db,
            "billing.late_paid_unapplied",
            company_id=payment.company_id,
            details={
                "payment_id": str(payment.id),
                "external_id": payment.external_id,
                "plan_code": payment.plan_code,
                "billing_cycle": payment.billing_cycle,
                "amount": str(payment.amount),
                "currency": payment.currency_code,
                "checkout_status": payment.status,
                "approved_at": reported_at.isoformat(),
                "action": "manual review required: refund or grant the plan",
            },
        )
    except Exception:
        logger.exception("Could not record the late billing payment activity")


async def fulfill_billing_payment(provider_id: str, reference_id: str | None, approved_at: datetime | None, db: AsyncSession) -> bool:
    """Apply a confirmed provider payment to its pending subscription.

    Idempotent by construction: the payment row is locked and its
    ``fulfilled_at`` marker is set exactly once, so a webhook replayed any
    number of times (or racing a poll / mock completion) activates the plan
    exactly once. The purchase snapshot (plan, cycle, period) is frozen here.
    """
    query = select(BillingPayment).where(BillingPayment.external_id == provider_id)
    if reference_id:
        query = select(BillingPayment).where((BillingPayment.external_id == provider_id) | (BillingPayment.reference_id == reference_id))
    payment = (await db.execute(query.with_for_update())).scalars().first()
    if not payment:
        return False
    if payment.fulfilled_at is not None:
        return True
    # A payment that was already closed off (a canceled checkout that was expired,
    # or a failed charge) must not be revived into "paid" by a late provider
    # event: doing so records platform revenue and a paid receipt for a plan the
    # merchant never received. Refuse without mutating the record.
    if payment.status in {"expired", "canceled", "failed"}:
        await _close_pending_subscription_after_terminal_payment(db, payment)
        await _record_late_billing_payment(db, payment, approved_at)
        return True
    subscription_result = await db.execute(select(Subscription).where(Subscription.id == payment.subscription_id).with_for_update())
    subscription = subscription_result.scalar_one()
    purchase_plan = await db.get(Plan, subscription.plan_code)
    purchase_terms = subscription.plan_terms or (plan_terms(purchase_plan) if purchase_plan else None)
    approved = approved_at or now_utc()
    payment.status = "paid"
    payment.approved_at = approved
    payment.fulfilled_at = approved
    payment.company_id = subscription.company_id
    payment.plan_code = subscription.plan_code
    payment.billing_cycle = subscription.billing_cycle
    await record_activity(db, "billing.plan_paid", company_id=subscription.company_id, details={"plan": subscription.plan_code, "cycle": subscription.billing_cycle, "amount": f"{payment.amount} {payment.currency_code}"})
    # The owner has paid: any renewal or expiry nudge still in the bell is now
    # stale, so clear it before the branches below return on success.
    await reminders_service.clear_billing_notifications(db, subscription.company_id)
    # A successful payment supersedes every other open checkout for this
    # company. Close them too, so a stale QR cannot stay payable and the payment
    # modal does not keep showing an older pending checkout after the plan is
    # already active.
    await db.execute(
        update(BillingPayment)
        .where(
            BillingPayment.company_id == subscription.company_id,
            BillingPayment.id != payment.id,
            BillingPayment.status.in_(["pending", "scanned"]),
        )
        .values(status="expired")
    )
    if subscription.status != "pending":
        return True
    active_result = await db.execute(select(Subscription).where(Subscription.company_id == subscription.company_id, Subscription.status == "active"))
    actives = active_result.scalars().all()
    governing = next((active for active in actives if active.id != subscription.id and is_in_force(active)), None)
    if (
        governing is not None
        and governing.plan_code == subscription.plan_code
        and governing.ends_at is not None
        and governing.ends_at > approved
    ):
        governing.scheduled_plan_code = None
        governing.scheduled_store_ids = None
        governing.scheduled_member_ids = None
        queued = next(
            (
                active
                for active in actives
                if active.id != subscription.id
                and active.plan_code == subscription.plan_code
                and active.starts_at is not None
                and active.starts_at > approved
                and active.ends_at is not None
            ),
            None,
        )
        if queued is not None:
            previous_end = queued.ends_at
            # The new payment may have bought a different cycle than the one already
            # queued (e.g. an annual top-up after a monthly one). Keep the row's label
            # in step with the longer period it now covers, otherwise reminders and
            # the billing UI quote the old cycle for a period that is already paid.
            queued.billing_cycle = subscription.billing_cycle
            queued.ends_at = period_end(previous_end, subscription.billing_cycle)
            queued.plan_terms = purchase_terms
            queued.capacity_checked_at = None
            payment.subscription_id = queued.id
            payment.period_start = previous_end
            payment.period_end = queued.ends_at
            subscription.status = "canceled"
            subscription.ends_at = approved
            await _issue_billing_receipt(db, payment=payment, subscription=queued, period_start=previous_end, period_end=queued.ends_at, paid_at=approved)
        else:
            boundary = governing.ends_at
            subscription.status = "active"
            subscription.starts_at = boundary
            subscription.ends_at = period_end(boundary, subscription.billing_cycle)
            subscription.plan_terms = purchase_terms
            subscription.capacity_checked_at = None
            payment.period_start = boundary
            payment.period_end = subscription.ends_at
            await _issue_billing_receipt(db, payment=payment, subscription=subscription, period_start=boundary, period_end=subscription.ends_at, paid_at=approved)
        return True
    if (
        governing is not None
        and governing.plan_code != subscription.plan_code
        and governing.scheduled_plan_code == subscription.plan_code
        and governing.ends_at is not None
        and governing.ends_at > approved
    ):
        boundary = governing.ends_at
        subscription.status = "active"
        subscription.starts_at = boundary
        subscription.ends_at = period_end(boundary, subscription.billing_cycle)
        subscription.plan_terms = purchase_terms
        subscription.capacity_checked_at = None
        subscription.scheduled_store_ids = governing.scheduled_store_ids
        subscription.scheduled_member_ids = governing.scheduled_member_ids
        governing.scheduled_plan_code = None
        governing.scheduled_store_ids = None
        governing.scheduled_member_ids = None
        payment.period_start = boundary
        payment.period_end = subscription.ends_at
        await _issue_billing_receipt(db, payment=payment, subscription=subscription, period_start=boundary, period_end=subscription.ends_at, paid_at=approved)
        return True
    carried = timedelta(0)
    for active in actives:
        if active.id == subscription.id:
            continue
        # An early same-plan renewal leaves a future prepaid period behind.
        # Upgrading starts the new plan today; add the paid future time to the
        # new period instead of cancelling it with no credit.
        if active.starts_at and active.ends_at and active.starts_at > approved and active.ends_at > approved:
            carried += active.ends_at - active.starts_at
    paused_store_ids: list[str] = []
    paused_member_ids: list[str] = []
    keep_store_ids: list[str] = []
    keep_member_ids: list[str] = []
    for active in actives:
        if active.id == subscription.id:
            continue
        if active.paused_store_ids:
            paused_store_ids = list(active.paused_store_ids or [])
            paused_member_ids = list(active.paused_member_ids or [])
        if active.scheduled_plan_code == subscription.plan_code and not keep_store_ids:
            keep_store_ids = list(active.scheduled_store_ids or [])
            keep_member_ids = list(active.scheduled_member_ids or [])
        active.status = "canceled"
        active.ends_at = approved
    subscription.status = "active"
    subscription.starts_at = approved
    subscription.ends_at = period_end(approved, subscription.billing_cycle) + carried
    subscription.plan_terms = purchase_terms
    subscription.capacity_checked_at = None
    payment.period_start = approved
    payment.period_end = subscription.ends_at
    await _issue_billing_receipt(db, payment=payment, subscription=subscription, period_start=approved, period_end=subscription.ends_at, paid_at=approved)
    if subscription.plan_code != FREE_PLAN_CODE:
        capacity_plan = plan_from_terms(purchase_terms, code=subscription.plan_code) or purchase_plan
        if capacity_plan:
            if paused_store_ids or paused_member_ids:
                await restore_capacity(
                    db,
                    subscription.company_id,
                    plan=capacity_plan,
                    store_ids=paused_store_ids,
                    member_ids=paused_member_ids,
                    subscription=subscription,
                    reason="upgrade",
                )
            await enforce_plan_capacity(
                db,
                subscription.company_id,
                subscription=subscription,
                plan=capacity_plan,
                keep_store_ids=keep_store_ids,
                keep_member_ids=keep_member_ids,
                reason="upgrade",
            )
    return True


# Billing payment statuses that can still become ``paid`` via a late webhook
# or reconciliation. Terminal rows are never re-checked.
OPEN_BILLING_PAYMENT_STATUSES = frozenset({"pending", "scanned", "processing"})
# Skip very recent payments: their QR is still live and the webhook has not had
# a chance to arrive yet.
RECONCILE_MIN_AGE = timedelta(minutes=3)
RECONCILE_BATCH_LIMIT = 200


async def reconcile_pending_billing_payments(db: AsyncSession, *, limit: int = RECONCILE_BATCH_LIMIT) -> dict:
    """Re-check open plan payments with the provider and fulfill any that settled.

    A dropped ``payment.completed`` webhook must not leave a paying merchant
    unactivated. This asks the provider for the authoritative status of each open
    billing payment and routes a PAID result through
    :func:`fulfill_billing_payment`, which is idempotent (``fulfilled_at``), so it
    is safe to run alongside the webhook and repeatedly.
    """
    cutoff = now_utc() - RECONCILE_MIN_AGE
    rows = (
        await db.execute(
            select(BillingPayment)
            .where(
                BillingPayment.external_id.is_not(None),
                BillingPayment.fulfilled_at.is_(None),
                BillingPayment.status.in_(OPEN_BILLING_PAYMENT_STATUSES),
                BillingPayment.created_at <= cutoff,
            )
            .order_by(BillingPayment.created_at)
            .limit(limit)
        )
    ).scalars().all()
    if not rows:
        return {"checked": 0, "activated": 0, "closed": 0}
    provider = await active_payment_provider(db)
    reconcile = getattr(provider, "reconcile", None)
    if reconcile is None:
        return {"checked": 0, "activated": 0, "closed": 0}
    activated = 0
    closed = 0
    for payment in rows:
        try:
            result = await reconcile(payment.external_id)
        except PaymentProviderError:
            continue
        provider_status = str(result.get("status", "")).upper()
        if provider_status == "PAID":
            if await fulfill_billing_payment(payment.external_id, payment.reference_id, None, db):
                activated += 1
        elif provider_status in {"FAILED", "EXPIRED"} and payment.status not in TERMINAL_BILLING_PAYMENT_STATUSES:
            payment.status = "failed" if provider_status == "FAILED" else "expired"
            await _close_pending_subscription_after_terminal_payment(db, payment)
            closed += 1
            try:
                await queue_billing_failure_email(
                    db,
                    company_id=payment.company_id,
                    plan_code=payment.plan_code or "",
                    amount=payment.amount,
                    currency_code=payment.currency_code,
                    reason=payment.status,
                )
            except Exception:
                logger.exception("Could not queue the billing-failure email")
    if activated or closed:
        logger.warning("Billing reconcile self-healed payments: activated=%s closed=%s", activated, closed)
    await db.commit()
    return {"checked": len(rows), "activated": activated, "closed": closed}


async def reconcile_open_order_payments(db: AsyncSession, *, limit: int = RECONCILE_BATCH_LIMIT) -> dict:
    """Re-check open KHQR order payments in bulk (late settlement)."""
    cutoff = now_utc() - RECONCILE_MIN_AGE
    orders = (
        await db.execute(
            select(Order)
            .join(Payment, Payment.order_id == Order.id)
            .where(
                Order.status.notin_(["paid", "refunded", "cancelled", "reservation_expired"]),
                Payment.external_id.is_not(None),
                # ``expired`` payments are included: ChmabaPay can still settle
                # a QR after its expiry event, and without this a late payment
                # waits for someone to open Orders. Bounded to the same window
                # the Orders page uses so old QRs do not cost provider calls.
                Payment.status.in_(["pending", "expired"]),
                Order.created_at <= cutoff,
                Order.created_at >= now_utc() - ORDER_RECHECK_WINDOW,
            )
            .options(selectinload(Order.payments))
            .distinct()
            .order_by(Order.created_at)
            .limit(limit)
        )
    ).scalars().unique().all()
    activated = 0
    for order in orders:
        try:
            if await reconcile_pending_order_payment(db, order):
                activated += 1
        except HTTPException as exc:
            # Skip orders that cannot be fulfilled (e.g. stock consumed by a
            # concurrent sale) so one bad order does not abort the whole batch.
            if exc.status_code != status.HTTP_409_CONFLICT:
                raise
            await db.rollback()
    if activated:
        logger.warning("Order reconcile self-healed payments: activated=%s", activated)
    return {"checked": len(orders), "activated": activated}


async def reconcile_open_held_order_payments(db: AsyncSession, *, limit: int = RECONCILE_BATCH_LIMIT) -> dict:
    """Re-check pending online-order (held ticket) payments in bulk (late settlement)."""
    cutoff = now_utc() - RECONCILE_MIN_AGE
    held_orders = (
        await db.execute(
            select(HeldOrder)
            .where(
                HeldOrder.payment_status == "pending",
                HeldOrder.payment_external_id.is_not(None),
                HeldOrder.created_at <= cutoff,
            )
            .order_by(HeldOrder.created_at)
            .limit(limit)
        )
    ).scalars().all()
    provider = await active_payment_provider(db)
    reconcile = getattr(provider, "reconcile", None)
    if reconcile is None:
        return {"checked": 0, "paid": 0, "closed": 0}
    paid = 0
    closed = 0
    for held in held_orders:
        try:
            provider_status = await reconcile_held_order_payment(db, held, provider=provider)
        except HTTPException as exc:
            # The money arrived but the sale cannot be fulfilled (stock went to a
            # concurrent sale); the ticket inside the savepoint is still marked paid.
            if exc.status_code != status.HTTP_409_CONFLICT:
                raise
            await db.rollback()
            continue
        if provider_status == "PAID":
            paid += 1
        elif provider_status in {"FAILED", "EXPIRED"}:
            closed += 1
    if paid or closed:
        logger.warning("Held-order reconcile self-healed payments: paid=%s closed=%s", paid, closed)
    return {"checked": len(held_orders), "paid": paid, "closed": closed}


async def _system_reverse_order(db: AsyncSession, order: Order) -> None:
    """Record a provider-initiated reversal as a refund and return stock.

    Runs without a user session; the original cashier is recorded as the actor.
    Refunds the not-yet-refunded items and marks the order ``refunded``.
    """
    if order.status == "refunded":
        return
    existing_refunds = (await db.execute(select(Refund).where(Refund.order_id == order.id))).scalars().all()
    items_by_key: dict[tuple[UUID, UUID | None], list] = defaultdict(list)
    for item in order.items:
        items_by_key[(item.product_id, item.variant_id)].append(item)
    refunded_by_id: dict[UUID, Decimal] = defaultdict(int)
    for refund in existing_refunds:
        for raw in refund.items or []:
            quantity = Decimal(str(raw.get("quantity", 0)))
            if raw.get("order_item_id"):
                refunded_by_id[UUID(str(raw["order_item_id"]))] += quantity
                continue
            key = (UUID(raw["product_id"]), UUID(raw["variant_id"]) if raw.get("variant_id") else None)
            candidates = items_by_key.get(key, [])
            if len(candidates) == 1:
                refunded_by_id[candidates[0].id] += quantity
    snapshot: list[dict] = []
    subtotal = Decimal("0.00")
    for item in order.items:
        remaining = item.quantity - refunded_by_id.get(item.id, 0)
        if remaining <= 0:
            continue
        line_total = (item.unit_price * remaining).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        subtotal += line_total
        snapshot.append({"product_id": str(item.product_id), "variant_id": str(item.variant_id) if item.variant_id else None, "variant_name": item.variant_name, "order_item_id": str(item.id), "product_name": item.product_name, "sku": item.sku, "unit_price": str(item.unit_price), "quantity": str(remaining), "line_total": str(line_total), "unit_cost": str(item.cost_price) if item.cost_price is not None else None, "combo_components": item.combo_components})
    if not snapshot:
        order.status = "refunded"
        return
    subtotal = subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Return what the customer actually paid: prorate the captured discount and
    # tax by the reversed line share, consistent with _refund_order.
    ratio = (subtotal / order.subtotal) if order.subtotal else Decimal("0.00")
    discount_share = (Decimal(str(order.discount or 0)) * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tax = (Decimal(str(order.tax or 0)) * ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total = (subtotal - discount_share + tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # A provider reversal is a full reversal: return the tip and claw back loyalty.
    tip = Decimal(str(order.tip or 0))
    if tip > 0:
        total = (total + tip).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if order.customer_id:
        store = await db.get(Store, order.store_id)
        prefs = dict((store.preferences if store else None) or {})
        rate = Decimal(str(prefs.get("loyalty_pts_per_usd", 1)))
        if order.loyalty_awarded is not None:
            award = int(order.loyalty_awarded)
        else:
            award = int((Decimal(str(order.total)) - tip) * rate) if (prefs.get("loyalty_enabled", True) and rate > 0) else 0
        redeemed = int(order.redeemed_points or 0)
        if award > 0 or redeemed > 0:
            customer = (await db.execute(select(Customer).where(Customer.id == order.customer_id).with_for_update())).scalar_one_or_none()
            if customer:
                customer.points = max(0, customer.points - award) + redeemed
    for row in snapshot:
        reverse_unit_cost = Decimal(str(row["unit_cost"])) if row.get("unit_cost") not in (None, "") else None
        if row.get("combo_components"):
            await restore_combo_components(db, order.store_id, row["combo_components"], Decimal(str(row["quantity"])), "refund", "payment_reversed", order.order_number, reverse_unit_cost, order.created_by)
            continue
        if row.get("variant_id"):
            variant_id = UUID(row["variant_id"])
            balance_result = await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == order.store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())
            balance = balance_result.scalar_one_or_none()
            if not balance:
                balance = VariantInventoryBalance(store_id=order.store_id, variant_id=variant_id, on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += Decimal(str(row["quantity"]))
            db.add(StockMovement(store_id=order.store_id, product_id=UUID(row["product_id"]), variant_id=variant_id, quantity=Decimal(str(row["quantity"])), movement_type="refund", reason="payment_reversed", reference_id=order.order_number, unit_cost=reverse_unit_cost, created_by=order.created_by))
            await _restore_batch_quantity(db, order.store_id, UUID(row["product_id"]), variant_id, Decimal(str(row["quantity"])))
        else:
            balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == UUID(row["product_id"])).with_for_update())
            balance = balance_result.scalar_one_or_none()
            if not balance:
                balance = InventoryBalance(store_id=order.store_id, product_id=UUID(row["product_id"]), on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += Decimal(str(row["quantity"]))
            db.add(StockMovement(store_id=order.store_id, product_id=UUID(row["product_id"]), quantity=Decimal(str(row["quantity"])), movement_type="refund", reason="payment_reversed", reference_id=order.order_number, unit_cost=reverse_unit_cost, created_by=order.created_by))
            await _restore_batch_quantity(db, order.store_id, UUID(row["product_id"]), None, Decimal(str(row["quantity"])))
    for row in snapshot:
        if row.get("order_item_id"):
            sold_serials = (await db.execute(select(ProductSerial).where(ProductSerial.order_item_id == UUID(row["order_item_id"]), ProductSerial.status == "sold").limit(int(Decimal(str(row["quantity"])))))).scalars().all()
            for serial in sold_serials:
                serial.status = "in_stock"
                serial.order_item_id = None
                serial.sold_at = None
                serial.customer_warranty_until = None
    db.add(Refund(store_id=order.store_id, order_id=order.id, created_by=order.created_by, method="original", reason="ChmabaPay payment reversed", currency_code=order.currency_code, subtotal=subtotal, tax=tax, total=total, items=snapshot))
    order.status = "refunded"


@router.post("/webhooks/chamabapay", status_code=status.HTTP_200_OK, include_in_schema=True, tags=["payments"])
async def chamabapay_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Apply a signed ChmabaPay event to its billing or order payment.

    Signature uses the ``t=…,v1=…`` HMAC-SHA256 scheme. Events are
    ``payment.completed``/``expired``/``superseded``/``reversed``; the outcome is
    decided from ``data.payment.status``. A ``reversed`` payment records a refund
    and returns stock. A paid test-scan payment activates the merchant's ABA
    PayWay link (the link's scope and entity travel in ``reference_id``).

    The signature header is read from either ``X-ChmabaPay-Signature`` (the
    product's name) or the legacy ``X-ChamabaPay-Signature`` spelling.

    Returns ``{"status": "ok"}`` with HTTP 200 once the event is applied.
    """
    raw_body = await request.body()
    signature = request.headers.get("X-ChmabaPay-Signature") or request.headers.get("X-ChamabaPay-Signature") or ""
    cfg = await load_payment_settings(db)
    secret = cfg.get("chamabapay_webhook_secret")
    mode = cfg.get("chamabapay_mode") or settings.chamabapay_mode
    if not signature_is_valid(raw_body, signature, secret, mode, settings.environment):
        reason = signature_failure_reason(raw_body, signature, secret, mode, settings.environment)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid ChmabaPay signature: {reason}")
    try:
        event = ChmabaPayWebhookEvent.model_validate(json.loads(raw_body))
    except (ValueError, TypeError, ValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid ChmabaPay event") from exc
    provider_payment = event.data.payment
    provider_id = provider_payment.id
    provider_status = (provider_payment.status or "").lower()
    reference_id = provider_payment.reference_id
    if not provider_id or not provider_status:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Incomplete ChmabaPay payment")

    billing_query = select(BillingPayment).where((BillingPayment.external_id == provider_id) | (BillingPayment.reference_id == reference_id if reference_id else BillingPayment.external_id == provider_id))
    billing_payment = (await db.execute(billing_query)).scalars().first()
    if billing_payment and provider_payment.amount is not None and billing_payment.amount != provider_payment.amount:
        logger.warning(
            "ChmabaPay billing amount mismatch: payment=%s record=%s provider=%s currency=%s",
            billing_payment.id,
            billing_payment.amount,
            provider_payment.amount,
            provider_payment.currency,
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ChmabaPay payment amount does not match billing record")
    if billing_payment and provider_payment.currency and billing_payment.currency_code.upper() != provider_payment.currency.upper():
        logger.warning(
            "ChmabaPay billing currency mismatch: payment=%s record=%s provider=%s",
            billing_payment.id,
            billing_payment.currency_code,
            provider_payment.currency,
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ChmabaPay payment currency does not match billing record")
    if billing_payment and billing_payment.status not in TERMINAL_BILLING_PAYMENT_STATUSES:
        previous_status = billing_payment.status
        billing_payment.status = provider_status
        if provider_status in {"failed", "expired"} and provider_status != previous_status:
            try:
                await queue_billing_failure_email(
                    db,
                    company_id=billing_payment.company_id,
                    plan_code=billing_payment.plan_code or "",
                    amount=billing_payment.amount,
                    currency_code=billing_payment.currency_code,
                    reason=provider_status,
                )
            except Exception:
                logger.exception("Could not queue the billing-failure email")
        if provider_status in {"failed", "expired"}:
            await _close_pending_subscription_after_terminal_payment(db, billing_payment)
    if provider_status == "paid":
        await fulfill_billing_payment(provider_id, reference_id, provider_payment.approved_at, db)

    payment_query = select(Payment).where((Payment.external_id == provider_id) | (Payment.reference_id == reference_id if reference_id else Payment.external_id == provider_id)).options(selectinload(Payment.order).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.refunds)))
    payment = (await db.execute(payment_query)).scalars().first()
    if payment and provider_payment.amount is not None and payment.amount != provider_payment.amount:
        logger.warning(
            "ChmabaPay order amount mismatch: payment=%s record=%s provider=%s currency=%s",
            payment.id,
            payment.amount,
            provider_payment.amount,
            provider_payment.currency,
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ChmabaPay payment amount does not match order record")
    if payment and provider_payment.currency and payment.currency_code.upper() != provider_payment.currency.upper():
        logger.warning(
            "ChmabaPay order currency mismatch: payment=%s record=%s provider=%s",
            payment.id,
            payment.currency_code,
            provider_payment.currency,
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ChmabaPay payment currency does not match order record")
    if payment:
        # A provider can deliver events out of order, or retry an old expiry after
        # the sale was already settled. Never let a regressive event rewrite money
        # that is already recorded as paid: doing so would void a completed sale,
        # release its stock and make the receipt disagree with the payment.
        # Likewise, a duplicate "paid" event must not revive an order that staff
        # have already refunded or cancelled.
        terminal_order = payment.order.status in {"refunded", "cancelled"}
        regressive = provider_status in {"expired", "failed", "superseded"}
        already_settled = payment.status == "paid" or payment.order.status in {"paid", "refunded"}
        if terminal_order:
            logger.warning(
                "Ignoring %s for terminal order %s (order status %s, payment status %s)",
                provider_status,
                payment.order_id,
                payment.order.status,
                payment.status,
            )
        elif regressive and already_settled:
            logger.warning(
                "Ignoring late %s for settled order payment %s (order %s, payment status %s)",
                provider_status,
                payment.id,
                payment.order_id,
                payment.status,
            )
        else:
            payment.status = provider_status
            if provider_status == "paid":
                # A split cash + KHQR order settles across more than one payment row;
                # finalize only once every tender has been paid. A deposit QR opens
                # the reservation for pickup instead of completing it.
                await settle_order_after_payment(db, payment.order, now_utc())
                await _notify_stock_shortfall(db, payment.order)
            elif provider_status in {"expired", "failed", "superseded"}:
                if payment.order.status != "pending_pickup":
                    # A split order may already hold cash; refund that portion before
                    # voiding so the money record matches what was collected.
                    await db.flush()
                    if await order_paid_total(db, payment.order_id) > 0:
                        await refund_reservation_deposit(db, payment.order, f"payment_{provider_status}")
                    payment.order.status = f"payment_{provider_status}"
                    if payment.order.stock_held:
                        # A deposit reservation drew stock down at creation; put it back.
                        await release_order_stock(db, payment.order, f"payment_{provider_status}")
                        payment.order.stock_held = False
                    else:
                        # An expired QR can still settle late; keep the serial
                        # claim so that settlement marks this unit sold. A hard
                        # failure/supersede has no such path.
                        await release_order_serials(db, payment.order, keep_link=provider_status == "expired")
            elif provider_status == "reversed":
                await _system_reverse_order(db, payment.order)
    held_order = (await db.execute(select(HeldOrder).where(HeldOrder.payment_external_id == provider_id))).scalars().first()
    if held_order and not held_order.paid_at:
        if provider_status == "paid":
            held_order.payment_status = "paid"
            held_order.paid_at = provider_payment.approved_at or now_utc()
        elif provider_status in {"expired", "failed", "superseded"}:
            held_order.payment_status = provider_status
    if provider_status == "paid" and reference_id and reference_id.startswith(TEST_SCAN_REFERENCE_PREFIX):
        await _activate_link_from_test_scan_reference(db, reference_id, provider_id)
    await db.commit()
    return {"status": "ok"}


# A stand-in for the ChambaPay hosted checkout, because the mock has no real one. Without
# it the mock's checkout_url pointed at nothing: a shopper in mock mode who pressed
# "Complete payment" got a 404, so the only way to finish a payment was to call the
# completion endpoint by hand - fine for a test, useless for a person clicking through.
#
# Plain braces and a literal token rather than an f-string, so the CSS and JavaScript
# braces need no escaping and cannot be got wrong.
_MOCK_CHECKOUT_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Test payment</title>
</head>
<body style="margin:0;font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:#f4f4f7;color:#17181c">
<main style="max-width:420px;margin:12vh auto;padding:28px;background:#fff;border:1px solid #e9e9ef;border-radius:16px;text-align:center">
<p style="margin:0 0 4px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#a1a2ab">Development only</p>
<h1 style="margin:0 0 8px;font-size:19px">Test payment</h1>
<p style="margin:0 0 4px;font-size:13px;line-height:1.6;color:#5d5e68">This page stands in for the ChambaPay checkout. No money moves.</p>
<code style="display:block;margin:12px 0 18px;font-size:11px;color:#92939d;word-break:break-all">__PAYMENT_ID__</code>
<button id="pay" type="button" style="width:100%;height:44px;border:0;border-radius:12px;background:#6957f5;color:#fff;font-size:14px;font-weight:700;cursor:pointer">Pay now</button>
<p id="status" style="margin:14px 0 0;font-size:12px;color:#5d5e68"></p>
</main>
<script>
document.getElementById("pay").addEventListener("click", async function () {
  var button = this;
  var status = document.getElementById("status");
  button.disabled = true;
  status.textContent = "Completing\\u2026";
  try {
    var response = await fetch("/api/v1/mock/chamabapay/__PAYMENT_ID__/complete", { method: "POST" });
    status.textContent = response.ok
      ? "Paid. You can close this tab and go back to the shop."
      : "Could not complete the payment (" + response.status + ").";
  } catch (error) {
    status.textContent = "Could not complete the payment: " + error;
  }
});
</script>
</body>
</html>
"""


@router.get("/mock/chamabapay/{provider_payment_id}", response_class=HTMLResponse, tags=["development"])
async def mock_chamabapay_checkout(provider_payment_id: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """The mock's checkout page, so "Complete payment" leads somewhere real.

    Guarded exactly like the completion endpoint: development only, and only while the
    provider is actually in mock mode.
    """
    cfg = await load_payment_settings(db)
    if settings.environment == "production" or (cfg.get("chamabapay_mode") or settings.chamabapay_mode) != "mock":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock payment endpoint is disabled")
    return HTMLResponse(_MOCK_CHECKOUT_PAGE.replace("__PAYMENT_ID__", provider_payment_id))


@router.post("/mock/chamabapay/{provider_payment_id}/complete", status_code=status.HTTP_204_NO_CONTENT, tags=["development"])
async def complete_mock_chamabapay_payment(provider_payment_id: str, db: AsyncSession = Depends(get_db)) -> Response:
    """Dev-only completion for ChmabaPay mock payments (no sandbox exists)."""
    cfg = await load_payment_settings(db)
    if settings.environment == "production" or (cfg.get("chamabapay_mode") or settings.chamabapay_mode) != "mock":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Mock payment endpoint is disabled")
    order_payment_result = await db.execute(select(Payment).where(Payment.external_id == provider_payment_id))
    order_payment = order_payment_result.scalar_one_or_none()
    if order_payment:
        order_payment.status = "paid"
        await db.flush()
        order = await db.get(Order, order_payment.order_id)
        if order:
            await settle_order_after_payment(db, order, now_utc())
        # An online order is a held ticket that keeps its own payment reference, and the same
        # external id can belong to both. Settling only the Payment left the shopper's page
        # reading "pending" for a payment that had gone through, while the till - which
        # resolves the status through the payment - showed it as paid.
        #
        # The ticket is linked to its order now, so find it by that fact. The external id is
        # the fallback for tickets created before the link existed, and for any order that
        # has no ticket at all.
        held_also = (await db.execute(select(HeldOrder).where(HeldOrder.order_id == order_payment.order_id))).scalar_one_or_none()
        if held_also is None:
            held_also = (await db.execute(select(HeldOrder).where(HeldOrder.payment_external_id == provider_payment_id))).scalar_one_or_none()
        if held_also and not held_also.paid_at:
            held_also.payment_status = "paid"
            held_also.paid_at = now_utc()
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    held_result = await db.execute(select(HeldOrder).where(HeldOrder.payment_external_id == provider_payment_id))
    held_order = held_result.scalar_one_or_none()
    if held_order:
        held_order.payment_status = "paid"
        held_order.paid_at = now_utc()
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    billing_result = await db.execute(select(BillingPayment).where(BillingPayment.external_id == provider_payment_id))
    billing_payment = billing_result.scalar_one_or_none()
    if billing_payment:
        await fulfill_billing_payment(provider_payment_id, billing_payment.reference_id, now_utc(), db)
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")


@router.get("/reports/reservations", response_model=ReservationReport, tags=["reports"])
async def report_reservations(context: StoreContext = Depends(get_store_context_read), _membership: Membership = report_roles, db: AsyncSession = Depends(get_db)) -> ReservationReport:
    """Open deposit reservations: what is held and what is still owed.

    Lapsed reservations are swept first so the report reflects the current book.
    """
    if await release_stale_reservations(db, context.membership.company_id):
        await db.commit()
    orders = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.status == "pending_pickup").options(selectinload(Order.payments)).order_by(Order.pickup_at.asc().nulls_last(), Order.created_at.asc()))).scalars().unique().all()
    now = now_utc()
    rows: list[ReservationReportRow] = []
    deposits_held = Decimal("0.00")
    balances_due = Decimal("0.00")
    overdue_count = 0
    for order in orders:
        paid = sum((payment.amount for payment in order.payments if payment.status == "paid"), Decimal("0.00"))
        due = (order.total - paid).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if due < 0:
            due = Decimal("0.00")
        deposits_held += paid
        balances_due += due
        overdue = bool(order.reservation_expires_at and order.reservation_expires_at < now)
        overdue_count += 1 if overdue else 0
        payment_failed = any(payment.status in {"failed", "expired", "superseded"} for payment in order.payments)
        rows.append(ReservationReportRow(order_id=order.id, order_number=order.order_number, customer_name=order.customer_name, currency_code=order.currency_code, total=order.total, deposit=order.deposit, amount_paid=paid, balance_due=due, pickup_at=order.pickup_at, reservation_expires_at=order.reservation_expires_at, overdue=overdue, payment_failed=payment_failed, created_at=order.created_at))
    return ReservationReport(
        generated_at=now,
        open_count=len(rows),
        overdue_count=overdue_count,
        deposits_held=deposits_held.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        balances_due=balances_due.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        rows=rows,
    )


def _store_timezone(store: Store):
    """The store's timezone, falling back to the platform default / UTC."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(store.timezone or "Asia/Phnom_Penh")
    except Exception:
        return timezone.utc


def revenue_at(order: Order) -> datetime:
    """When a sale counts as revenue: when the money arrived, not when it was written down.

    For a counter sale those are the same moment. For an online order they are not: a
    pay-at-counter order placed at lunchtime may be collected the next morning, and counting it
    on the day it was written down puts the takings on the wrong day - the day the shop heard
    about a sale rather than the day it was paid for.

    ``paid_at`` is fallen back to ``created_at`` rather than trusted outright: orders written
    before it was always set have none, and treating those as unrecognised would drop real
    revenue out of every report. The same fallback is written as ``COALESCE`` in the SQL that
    selects the window, so the rows and the buckets agree.
    """
    return order.paid_at or order.created_at


def _local_day(store: Store, when: datetime) -> str:
    """The store-local calendar date for a UTC timestamp, as YYYY-MM-DD.

    Pairs with _report_window: because the report window is built in the store
    timezone, the per-day buckets must use the store-local day too, otherwise the
    first/last hours of each local day are attributed to the neighbouring day.
    """
    return when.astimezone(_store_timezone(store)).date().isoformat()


# The transaction table is a preview; the totals above it cover the whole window.
# 5,000 covers a busy month, so a normal CSV export stays complete.
REPORT_TRANSACTION_DETAIL_LIMIT = 5000


def _report_window(store: Store, from_date: date | None, to_date: date | None) -> tuple[date, date, datetime, datetime]:
    """Local-calendar day bounds for a report, in the store's timezone.

    Orders are stored in UTC, but a report "day" means the merchant's local day,
    so the window is built in the store timezone rather than UTC; otherwise the
    first/last hours of each local day land in the wrong bucket.
    """
    tz = _store_timezone(store)
    end_date = to_date or datetime.now(tz).date()
    start_date = from_date or end_date.replace(day=1)
    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="from_date must be before to_date")
    start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=tz)
    end_at = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=tz)
    return start_date, end_date, start_at, end_at


@router.get("/reports/summary", response_model=ReportSummary, tags=["reports"])
async def report_summary(
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> ReportSummary:
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    # Every figure below is money in the store's currency, so a KHR summary is
    # whole riel - a manager reading 3666.00 riel is being shown a subunit the
    # drawer cannot hold.
    places = await _store_money_places(db, context.store)
    # Load only the columns the aggregates need. Hydrating every Order with its
    # items, payments and refunds cost ~8s for 100k orders on its own; flat rows
    # and grouped queries produce the same figures, and the transaction table is
    # bounded below.
    paid_filter = (
        Order.store_id == context.store.id,
        Order.status == "paid",
        func.coalesce(Order.paid_at, Order.created_at) >= start_at,
        func.coalesce(Order.paid_at, Order.created_at) < end_at,
    )
    order_rows = (
        await db.execute(
            select(Order.id, Order.subtotal, Order.discount, Order.tax, Order.total, Order.created_at, Order.paid_at).where(*paid_filter)
        )
    ).all()
    gross = sum((row.subtotal for row in order_rows), Decimal("0.00"))
    discounts = sum((row.discount for row in order_rows), Decimal("0.00"))
    tax = sum((row.tax for row in order_rows), Decimal("0.00"))
    net = sum((row.total for row in order_rows), Decimal("0.00"))
    transactions_count = len(order_rows)
    daily = defaultdict(lambda: Decimal("0.00"))
    for row in order_rows:
        daily[_local_day(context.store, row.paid_at or row.created_at)] += row.total

    category = defaultdict(lambda: Decimal("0.00"))
    products: dict[str, dict] = {}
    combos: dict[str, dict] = {}
    items_sold = Decimal("0")
    item_totals = (
        await db.execute(
            select(OrderItem.product_id, func.min(OrderItem.product_name), func.sum(OrderItem.quantity), func.sum(OrderItem.line_total))
            .join(Order, Order.id == OrderItem.order_id)
            .where(*paid_filter, OrderItem.combo_id.is_(None), OrderItem.combo_name.is_(None))
            .group_by(OrderItem.product_id)
        )
    ).all()
    product_ids = [row[0] for row in item_totals]
    product_rows = (await db.execute(select(Product.id, Category.name).outerjoin(Category, Category.id == Product.category_id).where(Product.id.in_(product_ids)))).all() if product_ids else []
    category_names = {product_id: category_name or "Uncategorized" for product_id, category_name in product_rows}
    for product_id, product_name, quantity, amount in item_totals:
        category[category_names.get(product_id, "Uncategorized")] += amount
        row = products.setdefault(str(product_id), {"name": product_name, "quantity": 0, "amount": Decimal("0.00")})
        row["quantity"] += quantity
        row["amount"] += amount
        items_sold += quantity
    # A combo is credited to the combo, not to its lead component, so the product
    # and category breakdowns are not skewed by bundle sales.
    combo_totals = (
        await db.execute(
            select(OrderItem.combo_id, OrderItem.combo_name, func.min(OrderItem.product_name), func.sum(OrderItem.quantity), func.sum(OrderItem.line_total))
            .join(Order, Order.id == OrderItem.order_id)
            .where(*paid_filter, or_(OrderItem.combo_id.isnot(None), OrderItem.combo_name.isnot(None)))
            .group_by(OrderItem.combo_id, OrderItem.combo_name)
        )
    ).all()
    for combo_id, combo_name, product_name, quantity, amount in combo_totals:
        row = combos.setdefault(str(combo_id or combo_name), {"name": combo_name or product_name, "quantity": 0, "amount": Decimal("0.00")})
        row["quantity"] += quantity
        row["amount"] += amount
        items_sold += quantity

    methods = defaultdict(lambda: Decimal("0.00"))
    payment_rows = (
        await db.execute(
            select(Payment.provider, Payment.amount, Payment.provider_metadata)
            .join(Order, Order.id == Payment.order_id)
            .where(*paid_filter, Payment.status == "paid")
        )
    ).all()
    for provider, amount, metadata in payment_rows:
        parts = payment_parts(provider, amount, metadata)
        if parts:
            for method_name, part_amount in parts:
                methods[method_name] += part_amount
        else:
            methods[provider] += amount
    refund_agg = await db.execute(select(func.coalesce(func.sum(Refund.total), 0), func.count(Refund.id)).where(Refund.store_id == context.store.id, Refund.created_at >= start_at, Refund.created_at < end_at))
    refund_total, refund_count = refund_agg.one()
    refund_total = Decimal(str(refund_total))
    # A fully refunded order leaves the `paid` set above, so its revenue must be
    # added back before refunds are subtracted; otherwise the same money is
    # removed twice. Refunds of orders paid in an earlier period are allowed to
    # make this negative - that is the real cash position, not zero.
    refunded_revenue = await db.scalar(
        select(func.coalesce(func.sum(Order.total), 0)).where(
            Order.store_id == context.store.id,
            Order.status == "refunded",
            func.coalesce(Order.paid_at, Order.created_at) >= start_at,
            func.coalesce(Order.paid_at, Order.created_at) < end_at,
        )
    )
    refunded_revenue = Decimal(str(refunded_revenue))
    net_after_refunds = (net + refunded_revenue - refund_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    trade_in_agg = await db.execute(select(func.coalesce(func.sum(TradeIn.assessed_value), 0), func.count(TradeIn.id)).where(TradeIn.store_id == context.store.id, TradeIn.status == "accepted", TradeIn.created_at >= start_at, TradeIn.created_at < end_at))
    trade_in_value, trade_in_count = trade_in_agg.one()
    trade_in_value = Decimal(str(trade_in_value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Warranty cost is recognised when the claim is resolved — the day the cost
    # is incurred — not when it was filed or when the unit was first sold.
    warranty_agg = await db.execute(select(func.count(WarrantyClaim.id), func.coalesce(func.sum(WarrantyClaim.cost), 0)).where(WarrantyClaim.store_id == context.store.id, WarrantyClaim.resolved_at >= start_at, WarrantyClaim.resolved_at < end_at))
    warranty_claim_count, warranty_claim_cost = warranty_agg.one()
    warranty_claim_cost = Decimal(str(warranty_claim_cost))
    # Supplier credits reduce the warranty cost the shop actually bore, on the
    # day each credit was received.
    warranty_credit = await db.scalar(
        select(func.coalesce(func.sum(WarrantyClaim.supplier_credit), 0)).where(
            WarrantyClaim.store_id == context.store.id,
            WarrantyClaim.supplier_credit_at >= start_at,
            WarrantyClaim.supplier_credit_at < end_at,
        )
    )
    warranty_claim_cost = (warranty_claim_cost - Decimal(str(warranty_credit or 0))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Forward-looking run rate from the selected period. Estimates only; the UI
    # presents these separately from actuals.
    days_in_period = (end_date - start_date).days + 1
    average_daily_net = (net_after_refunds / days_in_period).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if days_in_period > 0 else Decimal("0.00")
    projected_next_30_days = (average_daily_net * 30).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    top_products = sorted(({"name": data["name"], "quantity": float(data["quantity"]), "amount": str(round_money(data["amount"], places))} for data in products.values()), key=lambda row: Decimal(row["amount"]), reverse=True)[:10]
    top_combos = sorted(({"name": data["name"], "quantity": float(data["quantity"]), "amount": str(round_money(data["amount"], places))} for data in combos.values()), key=lambda row: Decimal(row["amount"]), reverse=True)[:10]
    # The table under the report pages 10 rows at a time and the CSV export is an
    # explicit action, so returning every transaction in the window only inflates
    # the payload (35 MB for a year at 100k orders). Keep the latest page set and
    # report the true count alongside it.
    detail_rows = sorted(order_rows, key=lambda row: row.created_at, reverse=True)[:REPORT_TRANSACTION_DETAIL_LIMIT]
    detail_ids = [row.id for row in detail_rows]
    detail_orders = (
        await db.execute(
            select(Order)
            .where(Order.id.in_(detail_ids))
            .options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.refunds))
        )
    ).scalars().unique().all() if detail_ids else []
    detail_by_id = {order.id: order for order in detail_orders}
    transaction_rows: list[ReportTransactionRead] = []
    for row in detail_rows:
        order = detail_by_id.get(row.id)
        if order is None:
            continue
        paid_providers = {payment.provider for payment in order.payments if payment.status == "paid"}
        method = paid_providers.pop() if len(paid_providers) == 1 else ("mixed" if paid_providers else None)
        refunded = sum((refund.total for refund in order.refunds if start_at <= refund.created_at < end_at), Decimal("0.00")) if order.refunds else Decimal("0.00")
        transaction_rows.append(ReportTransactionRead(
            id=order.id,
            order_number=order.order_number,
            status=order.status,
            customer_name=order.customer_name,
            currency_code=order.currency_code,
            subtotal=order.subtotal,
            discount=order.discount,
            tax=order.tax,
            tip=order.tip,
            total=order.total,
            refunded_amount=refunded,
            items_count=len(order.items),
            units_count=float(sum((item.quantity for item in order.items), 0)),
            payment_method=method,
            created_at=order.created_at,
        ))
    return ReportSummary(
        from_date=start_date,
        to_date=end_date,
        gross_sales=round_money(gross, places),
        net_sales=round_money(net, places),
        tax=round_money(tax, places),
        discounts=round_money(discounts, places),
        transactions=transactions_count,
        refunds=round_money(refund_total, places),
        average_order=round_money(net / transactions_count, places) if transactions_count else round_money(Decimal("0"), places),
        items_sold=items_sold,
        refunds_count=int(refund_count),
        net_after_refunds=round_money(net_after_refunds, places),
        trade_in_value=round_money(trade_in_value, places),
        trade_in_count=int(trade_in_count),
        warranty_claim_count=int(warranty_claim_count),
        warranty_claim_cost=round_money(warranty_claim_cost, places),
        days_in_period=days_in_period,
        average_daily_net=round_money(average_daily_net, places),
        projected_next_30_days=round_money(projected_next_30_days, places),
        top_products=top_products,
        top_combos=top_combos,
        daily_sales=[{"date": key, "amount": round_money(amount, places)} for key, amount in sorted(daily.items())],
        category_sales=[{"category": key, "amount": round_money(amount, places)} for key, amount in sorted(category.items(), key=lambda item: item[1], reverse=True)],
        payment_methods=[{"method": key, "amount": round_money(amount, places)} for key, amount in sorted(methods.items(), key=lambda item: item[1], reverse=True)],
        transactions_detail=transaction_rows,
        transactions_detail_truncated=transactions_count > len(transaction_rows),
    )


@router.get("/reports/margin", response_model=MarginReport, tags=["reports"])
async def report_margin(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = report_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> MarginReport:
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    orders = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.status == "paid", func.coalesce(Order.paid_at, Order.created_at) >= start_at, func.coalesce(Order.paid_at, Order.created_at) < end_at).options(selectinload(Order.items)))).scalars().unique().all()
    product_ids = {item.product_id for order in orders for item in order.items}
    variant_ids = {item.variant_id for order in orders for item in order.items if item.variant_id}
    product_costs = {pid: cost for pid, cost in (await db.execute(select(Product.id, Product.cost_price).where(Product.id.in_(product_ids)))).all()} if product_ids else {}
    variant_costs = {vid: cost for vid, cost in (await db.execute(select(ProductVariant.id, ProductVariant.cost_price).where(ProductVariant.id.in_(variant_ids)))).all()} if variant_ids else {}
    # Which products/variants have at least one costed receipt. This separates a
    # sale that used an actual stock cost from one that fell back to the catalog.
    costed_product_ids = set((await db.execute(select(StockMovement.product_id).where(StockMovement.store_id == context.store.id, StockMovement.quantity > 0, StockMovement.unit_cost.is_not(None), StockMovement.product_id.in_(product_ids)).distinct())).scalars().all()) if product_ids else set()
    costed_variant_ids = set((await db.execute(select(StockMovement.variant_id).where(StockMovement.store_id == context.store.id, StockMovement.quantity > 0, StockMovement.unit_cost.is_not(None), StockMovement.variant_id.in_(variant_ids)).distinct())).scalars().all()) if variant_ids else set()
    product_categories = {pid: cat_id for pid, cat_id in (await db.execute(select(Product.id, Product.category_id).where(Product.id.in_(product_ids)))).all()} if product_ids else {}
    category_ids = {cid for cid in product_categories.values() if cid}
    category_names = {cid: name for cid, name in (await db.execute(select(Category.id, Category.name).where(Category.id.in_(category_ids)))).all()} if category_ids else {}
    rows: dict[str, dict] = {}
    combos: dict[str, dict] = {}
    by_variant: dict[str, dict] = {}
    by_category: dict[str, dict] = {}

    def line_cost_source(item: OrderItem) -> str | None:
        serials = list(item.serials or [])
        if serials and all(serial.cost_price is not None for serial in serials):
            return "serial"
        stock_source = "batch" if context.store.costing_method in ("fifo", "fefo") else "weighted_average"
        if item.variant_id and item.variant_id in costed_variant_ids:
            return stock_source
        if item.product_id in costed_product_ids:
            return stock_source
        if item.variant_id and variant_costs.get(item.variant_id) is not None:
            return "variant"
        if product_costs.get(item.product_id) is not None:
            return "product"
        return None

    for order in orders:
        order_subtotal = order.subtotal or Decimal("0.00")
        for item in order.items:
            # Attribute the order-level discount to each line by its share, so the
            # per-product revenue reflects what the customer actually paid.
            discount_share = (order.discount * item.line_total / order_subtotal) if order_subtotal > 0 and order.discount else Decimal("0.00")
            line_revenue = item.line_total - discount_share
            if item.combo_id or item.combo_name:
                # A combo's cost is frozen as the summed component cost on the line.
                combo_entry = combos.setdefault(str(item.combo_id or item.combo_name), {"name": item.combo_name or item.product_name, "quantity": Decimal("0"), "revenue": Decimal("0"), "cost": Decimal("0")})
                combo_entry["quantity"] += item.quantity
                combo_entry["revenue"] += line_revenue
                if item.cost_price is not None:
                    combo_entry["cost"] += item.cost_price * item.quantity
                continue
            entry = rows.setdefault(str(item.product_id), {"name": item.product_name, "sku": item.sku, "quantity": Decimal("0"), "revenue": Decimal("0"), "cost": Decimal("0"), "lines": []})
            entry["quantity"] += item.quantity
            entry["revenue"] += line_revenue
            if item.cost_price is not None:
                # Cost frozen at fulfillment — historical margin is immutable.
                line_cost = item.cost_price * item.quantity
            else:
                serials = list(item.serials or [])
                serial_costs = [Decimal(serial.cost_price or 0) + Decimal(serial.refurb_cost or 0) for serial in serials if serial.cost_price is not None or serial.refurb_cost is not None]
                if serials and len(serial_costs) == len(serials):
                    line_cost = sum(serial_costs, Decimal("0"))
                else:
                    unit_cost = variant_costs.get(item.variant_id) if item.variant_id else None
                    if unit_cost is None:
                        unit_cost = product_costs.get(item.product_id)
                    line_cost = (unit_cost or Decimal("0")) * item.quantity
            entry["cost"] += line_cost
            entry["lines"].append(
                {
                    "order_id": order.id,
                    "order_number": order.order_number,
                    "paid_at": order.paid_at or order.created_at,
                    "variant_name": item.variant_name,
                    "sku": item.sku,
                    "quantity": item.quantity,
                    "revenue": line_revenue,
                    "cost": line_cost,
                    "cost_source": line_cost_source(item),
                }
            )

            if item.variant_id:
                variant_entry = by_variant.setdefault(str(item.variant_id), {"product_id": item.product_id, "product_name": item.product_name, "variant_name": item.variant_name or item.product_name, "sku": item.sku, "quantity": Decimal("0"), "revenue": Decimal("0"), "cost": Decimal("0")})
                variant_entry["quantity"] += item.quantity
                variant_entry["revenue"] += line_revenue
                variant_entry["cost"] += line_cost

            category_id = product_categories.get(item.product_id)
            category_key = str(category_id) if category_id else "uncategorized"
            category_entry = by_category.setdefault(category_key, {"category_id": category_id, "name": category_names.get(category_id, "Uncategorized") if category_id else "Uncategorized", "quantity": Decimal("0"), "revenue": Decimal("0"), "cost": Decimal("0")})
            category_entry["quantity"] += item.quantity
            category_entry["revenue"] += line_revenue
            category_entry["cost"] += line_cost

    def margin_percent(margin: Decimal, revenue: Decimal) -> float:
        return float((margin / revenue * Decimal("100")).quantize(Decimal("0.01"))) if revenue > 0 else 0.0

    total_revenue = sum((entry["revenue"] for entry in rows.values()), Decimal("0")) + sum((entry["revenue"] for entry in combos.values()), Decimal("0"))
    total_cost = sum((entry["cost"] for entry in rows.values()), Decimal("0")) + sum((entry["cost"] for entry in combos.values()), Decimal("0"))
    total_margin = total_revenue - total_cost
    report_rows = []
    for product_id, entry in rows.items():
        margin = entry["revenue"] - entry["cost"]
        line_rows = []
        for line in sorted(entry["lines"], key=lambda row: row["paid_at"], reverse=True):
            line_margin = line["revenue"] - line["cost"]
            line_rows.append(
                MarginLineRow(
                    order_id=line["order_id"],
                    order_number=line["order_number"],
                    paid_at=line["paid_at"],
                    variant_name=line["variant_name"],
                    sku=line["sku"],
                    quantity=float(line["quantity"]),
                    revenue=line["revenue"].quantize(Decimal("0.01")),
                    cost=line["cost"].quantize(Decimal("0.01")),
                    margin=line_margin.quantize(Decimal("0.01")),
                    margin_percent=margin_percent(line_margin, line["revenue"]),
                    cost_source=line["cost_source"],
                )
            )
        report_rows.append(MarginReportRow(product_id=UUID(product_id), product_name=entry["name"], sku=entry["sku"], quantity=float(entry["quantity"]), revenue=entry["revenue"].quantize(Decimal("0.01")), cost=entry["cost"].quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=margin_percent(margin, entry["revenue"]), lines=line_rows))
    report_rows.sort(key=lambda row: row.margin, reverse=True)
    combo_rows = []
    for key, entry in combos.items():
        margin = entry["revenue"] - entry["cost"]
        try:
            combo_uuid = UUID(key)
        except ValueError:
            combo_uuid = None
        combo_rows.append(ComboMarginRow(combo_id=combo_uuid, combo_name=entry["name"], quantity=float(entry["quantity"]), revenue=entry["revenue"].quantize(Decimal("0.01")), cost=entry["cost"].quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=margin_percent(margin, entry["revenue"])))
    combo_rows.sort(key=lambda row: row.margin, reverse=True)
    variant_rows = []
    for variant_id, entry in by_variant.items():
        margin = entry["revenue"] - entry["cost"]
        variant_rows.append(VariantMarginRow(product_id=entry["product_id"], product_name=entry["product_name"], variant_id=UUID(variant_id), variant_name=entry["variant_name"], sku=entry["sku"], quantity=float(entry["quantity"]), revenue=entry["revenue"].quantize(Decimal("0.01")), cost=entry["cost"].quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=margin_percent(margin, entry["revenue"])))
    variant_rows.sort(key=lambda row: row.margin, reverse=True)
    category_rows = []
    for key, entry in by_category.items():
        margin = entry["revenue"] - entry["cost"]
        category_rows.append(CategoryMarginRow(category_id=entry["category_id"], category_name=entry["name"], quantity=float(entry["quantity"]), revenue=entry["revenue"].quantize(Decimal("0.01")), cost=entry["cost"].quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=margin_percent(margin, entry["revenue"])))
    category_rows.sort(key=lambda row: row.margin, reverse=True)
    return MarginReport(from_date=start_date, to_date=end_date, currency_code=context.store.currency_code, revenue=total_revenue.quantize(Decimal("0.01")), cost=total_cost.quantize(Decimal("0.01")), margin=total_margin.quantize(Decimal("0.01")), margin_percent=margin_percent(total_margin, total_revenue), rows=report_rows, combos=combo_rows, by_variant=variant_rows, by_category=category_rows)


_CUSTOM_REPORT_METRICS = {"revenue", "cost", "margin", "margin_percent", "quantity", "transactions", "items_sold", "avg_unit_price"}
_CUSTOM_REPORT_DIMENSIONS = {"product", "category", "variant", "day", "payment_method", "order_type", "source"}
_CUSTOM_REPORT_FILTERS = {"category", "product", "payment_method", "order_type", "source"}


def _aggregate_custom_report(orders, requested_metrics, requested_dims, product_categories, category_names, product_names, variant_names, filters):
    buckets: dict[str, dict] = {}

    def bucket_key(order, item):
        parts, label_parts = [], []
        for dim in requested_dims:
            if dim == "product":
                pid = item.product_id if item else None
                parts.append(str(pid)); label_parts.append(product_names.get(pid, item.product_name if item else "Unknown"))
            elif dim == "category":
                pid = item.product_id if item else None
                cid = product_categories.get(pid)
                parts.append(str(cid)); label_parts.append(category_names.get(cid, "Uncategorized") if cid else "Uncategorized")
            elif dim == "variant":
                vid = item.variant_id if item else None
                parts.append(str(vid)); label_parts.append(variant_names.get(vid, item.variant_name if item else "N/A") or "N/A")
            elif dim == "day":
                ts = order.paid_at or order.created_at
                parts.append(ts.date().isoformat()); label_parts.append(ts.date().isoformat())
            elif dim == "payment_method":
                methods = ",".join(sorted({t.method for t in order.tenders})) or "unknown"
                parts.append(methods); label_parts.append(methods)
            elif dim == "order_type":
                parts.append(order.order_type or "unknown"); label_parts.append(order.order_type or "unknown")
            elif dim == "source":
                parts.append(order.source or "pos"); label_parts.append(order.source or "pos")
        return ("|".join(parts), " · ".join(label_parts))

    def order_passes(order):
        if filters.get("payment_methods"):
            order_methods = {t.method for t in order.tenders}
            if not order_methods.intersection(filters["payment_methods"]):
                return False
        if filters.get("order_types") and (order.order_type or "takeaway") not in filters["order_types"]:
            return False
        if filters.get("sources") and (order.source or "pos") not in filters["sources"]:
            return False
        return True

    def item_passes(item):
        if filters.get("category_ids") and product_categories.get(item.product_id) not in filters["category_ids"]:
            return False
        if filters.get("product_ids") and item.product_id not in filters["product_ids"]:
            return False
        return True

    order_level_only = any(dim in ("payment_method", "order_type", "source", "day") for dim in requested_dims) and not any(dim in ("product", "category", "variant") for dim in requested_dims)

    for order in orders:
        if not order_passes(order):
            continue
        order_subtotal = order.subtotal or Decimal("0.00")
        if order_level_only:
            key, label = bucket_key(order, None)
            entry = buckets.setdefault(key, {"label": label, "revenue": Decimal("0"), "cost": Decimal("0"), "quantity": Decimal("0"), "transactions": set(), "units": Decimal("0"), "unit_prices": Decimal("0")})
            entry["revenue"] += order.subtotal - (order.discount or Decimal("0"))
            entry["transactions"].add(order.id)
            for item in order.items:
                if item.combo_id or item.combo_name or not item_passes(item):
                    continue
                if item.cost_price is not None:
                    entry["cost"] += item.cost_price * item.quantity
                entry["quantity"] += item.quantity
                entry["units"] += item.quantity
                entry["unit_prices"] += item.unit_price * item.quantity
            continue
        for item in order.items:
            if item.combo_id or item.combo_name or not item_passes(item):
                continue
            discount_share = (order.discount * item.line_total / order_subtotal) if order_subtotal > 0 and order.discount else Decimal("0.00")
            line_revenue = item.line_total - discount_share
            key, label = bucket_key(order, item)
            entry = buckets.setdefault(key, {"label": label, "revenue": Decimal("0"), "cost": Decimal("0"), "quantity": Decimal("0"), "transactions": set(), "units": Decimal("0"), "unit_prices": Decimal("0")})
            entry["revenue"] += line_revenue
            entry["quantity"] += item.quantity
            entry["units"] += item.quantity
            entry["unit_prices"] += item.unit_price * item.quantity
            if item.cost_price is not None:
                entry["cost"] += item.cost_price * item.quantity
            entry["transactions"].add(order.id)

    def margin_pct(margin, revenue):
        return float((margin / revenue * Decimal("100")).quantize(Decimal("0.01"))) if revenue > 0 else 0.0

    rows = []
    totals = {"revenue": Decimal("0"), "cost": Decimal("0"), "margin": Decimal("0"), "quantity": Decimal("0"), "items_sold": Decimal("0"), "transactions": 0}
    for key, entry in buckets.items():
        revenue = entry["revenue"]; cost = entry["cost"]; margin = revenue - cost
        qty = entry["quantity"]; units = entry["units"]; txns = len(entry["transactions"])
        avg_price = (entry["unit_prices"] / units).quantize(Decimal("0.01")) if units > 0 else Decimal("0.00")
        totals["revenue"] += revenue; totals["cost"] += cost; totals["margin"] += margin
        totals["quantity"] += qty; totals["items_sold"] += units; totals["transactions"] += txns
        rows.append(CustomReportRow(key=key, label=entry["label"], quantity=float(qty), revenue=revenue.quantize(Decimal("0.01")), cost=cost.quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=margin_pct(margin, revenue), transactions=txns, items_sold=float(units), avg_unit_price=avg_price))
    return rows, totals


@router.get("/reports/custom", response_model=CustomReportResponse, tags=["reports"])
async def report_custom(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = report_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    metrics: str = Query(default="revenue,quantity"),
    group_by: str = Query(default="product"),
    categories: str = Query(default=None),
    products: str = Query(default=None),
    payment_methods: str = Query(default=None),
    order_types: str = Query(default=None),
    sources: str = Query(default=None),
    sort_by: str = Query(default=None),
    sort_dir: str = Query(default="desc"),
    top_n: int | None = Query(default=None, ge=1, le=500),
    compare: bool = Query(default=False),
) -> CustomReportResponse:
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    requested_metrics = [m.strip() for m in metrics.split(",") if m.strip() in _CUSTOM_REPORT_METRICS] or ["revenue", "quantity"]
    requested_dims = [d.strip() for d in group_by.split(",") if d.strip() in _CUSTOM_REPORT_DIMENSIONS] or ["product"]
    filters = {
        "category_ids": set(categories.split(",")) if categories else set(),
        "product_ids": set(products.split(",")) if products else set(),
        "payment_methods": set(payment_methods.split(",")) if payment_methods else set(),
        "order_types": set(order_types.split(",")) if order_types else set(),
        "sources": set(sources.split(",")) if sources else set(),
    }
    sort_metric = sort_by if sort_by in _CUSTOM_REPORT_METRICS else requested_metrics[0]
    sort_key_map = {"revenue": "revenue", "cost": "cost", "margin": "margin", "quantity": "quantity", "transactions": "transactions", "items_sold": "items_sold", "avg_unit_price": "avg_unit_price", "margin_percent": "margin_percent"}
    sort_field = sort_key_map.get(sort_metric, "revenue")

    async def run_window(s_at, e_at):
        orders = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.status == "paid", func.coalesce(Order.paid_at, Order.created_at) >= s_at, func.coalesce(Order.paid_at, Order.created_at) < e_at).options(selectinload(Order.items), selectinload(Order.tenders)))).scalars().unique().all()
        pids = {item.product_id for order in orders for item in order.items}
        vids = {item.variant_id for order in orders for item in order.items if item.variant_id}
        prod_cats = {pid: cat for pid, cat in (await db.execute(select(Product.id, Product.category_id).where(Product.id.in_(pids)))).all()} if pids else {}
        cids = {c for c in prod_cats.values() if c}
        cat_names = {cid: name for cid, name in (await db.execute(select(Category.id, Category.name).where(Category.id.in_(cids)))).all()} if cids else {}
        prod_names = {pid: name for pid, name in (await db.execute(select(Product.id, Product.name).where(Product.id.in_(pids)))).all()} if pids else {}
        var_names = {vid: name for vid, name in (await db.execute(select(ProductVariant.id, ProductVariant.name).where(ProductVariant.id.in_(vids)))).all()} if vids else {}
        resolved_filters = dict(filters)
        if filters.get("category_ids"):
            name_to_id = {n.lower(): cid for cid, n in cat_names.items()}
            resolved = set()
            for raw in filters["category_ids"]:
                if raw in cids:
                    resolved.add(raw)
                elif name_to_id.get(raw.lower()):
                    resolved.add(name_to_id[raw.lower()])
            resolved_filters["category_ids"] = resolved
        if filters.get("product_ids"):
            name_to_id = {n.lower(): pid for pid, n in prod_names.items()}
            resolved = set()
            for raw in filters["product_ids"]:
                if raw in pids:
                    resolved.add(raw)
                elif name_to_id.get(raw.lower()):
                    resolved.add(name_to_id[raw.lower()])
            resolved_filters["product_ids"] = resolved
        return _aggregate_custom_report(orders, requested_metrics, requested_dims, prod_cats, cat_names, prod_names, var_names, resolved_filters)

    rows, totals = await run_window(start_at, end_at)
    rows.sort(key=lambda r: float(getattr(r, sort_field)), reverse=(sort_dir != "asc"))
    if top_n:
        rows = rows[:top_n]
    totals_out = {k: (v.quantize(Decimal("0.01")) if isinstance(v, Decimal) else Decimal(v)) for k, v in totals.items()}

    prev_rows, prev_totals = [], {}
    prev_start = prev_end = None
    if compare:
        window_days = (end_date - start_date).days + 1
        prev_end = start_date - timedelta(days=1)
        prev_start = prev_end - timedelta(days=window_days - 1)
        prev_start_at = datetime.combine(prev_start, datetime.min.time(), tzinfo=timezone.utc)
        prev_end_at = datetime.combine(prev_end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        prev_rows, prev_totals_raw = await run_window(prev_start_at, prev_end_at)
        prev_rows.sort(key=lambda r: float(getattr(r, sort_field)), reverse=(sort_dir != "asc"))
        if top_n:
            prev_rows = prev_rows[:top_n]
        prev_totals = {k: (v.quantize(Decimal("0.01")) if isinstance(v, Decimal) else Decimal(v)) for k, v in prev_totals_raw.items()}

    filters_out = {
        "categories": sorted(filters["category_ids"]),
        "products": sorted(filters["product_ids"]),
        "payment_methods": sorted(filters["payment_methods"]),
        "order_types": sorted(filters["order_types"]),
        "sources": sorted(filters["sources"]),
    }
    return CustomReportResponse(from_date=start_date, to_date=end_date, currency_code=context.store.currency_code, metrics=requested_metrics, group_by=requested_dims, sort_by=sort_metric, sort_dir=sort_dir, top_n=top_n, filters=filters_out, rows=rows, totals=totals_out, previous_from_date=prev_start, previous_to_date=prev_end, previous_rows=prev_rows, previous_totals=prev_totals)


@router.post("/reports/custom/ai", response_model=CustomReportAIResponse, tags=["reports"])
async def report_custom_ai(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = report_roles,
    db: AsyncSession = Depends(get_db),
    body: CustomReportAIRequest = Body(...),
) -> CustomReportAIResponse:
    """Turn a natural-language request into a custom-report configuration."""
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    today = date.today().isoformat()
    system = (
        "You are a reporting assistant for a point-of-sale system. Convert the user's request into a JSON report configuration. "
        "Available metrics: revenue, cost, margin, margin_percent, quantity, transactions, items_sold, avg_unit_price. "
        "Available group_by dimensions: product, category, variant, day, payment_method, order_type, source. "
        "Available filters (use only when mentioned): category, product, payment_method, order_type, source. "
        "sort_by must be one of the metrics, sort_dir is 'asc' or 'desc'. "
        "Return ONLY a JSON object with keys: metrics (array), group_by (array), filters (object mapping filter name to comma-joined values or omit), "
        "sort_by (string|null), sort_dir (string), top_n (number|null), from_date (string|null), to_date (string|null), explanation (string). "
        f"Today's date is {today}. Date format: YYYY-MM-DD."
    )
    try:
        result = await ai_service.complete_chat(db, system=system, messages=[{"role": "user", "content": body.query}], temperature=0.2, max_tokens=700)
        content = result["content"]
        import json as _json
        try:
            parsed = _json.loads(content)
        except Exception:
            match = re.search(r"\{[\s\S]*\}", content)
            parsed = _json.loads(match.group(0)) if match else {}
    except ai_service.AINotConfiguredError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=502, detail="AI provider failed to generate a report config.")

    metrics = [m for m in parsed.get("metrics", []) if m in _CUSTOM_REPORT_METRICS] or ["revenue"]
    group_by = [d for d in parsed.get("group_by", []) if d in _CUSTOM_REPORT_DIMENSIONS] or ["product"]
    sort_by = parsed.get("sort_by") if parsed.get("sort_by") in _CUSTOM_REPORT_METRICS else None
    sort_dir = "asc" if str(parsed.get("sort_dir", "desc")).lower() == "asc" else "desc"
    top_n = parsed.get("top_n") if isinstance(parsed.get("top_n"), int) and 1 <= parsed["top_n"] <= 500 else None
    raw_filters = parsed.get("filters", {}) or {}
    filters = {}
    for fk, fv in raw_filters.items():
        if fk in _CUSTOM_REPORT_FILTERS and fv:
            filters[fk] = str(fv)
    from_date = parsed.get("from_date") or None
    to_date = parsed.get("to_date") or None
    explanation = parsed.get("explanation", "") or ""
    return CustomReportAIResponse(metrics=metrics, group_by=group_by, filters=filters, sort_by=sort_by, sort_dir=sort_dir, top_n=top_n, from_date=from_date, to_date=to_date, explanation=explanation)


@router.post("/reports/custom/insights", response_model=CustomReportInsightsResponse, tags=["reports"])
async def report_custom_insights(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = report_roles,
    db: AsyncSession = Depends(get_db),
    body: CustomReportInsightsRequest = Body(...),
) -> CustomReportInsightsResponse:
    """Generate a short natural-language insight summary for a custom report."""
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    rows = body.rows or []
    if not rows:
        return CustomReportInsightsResponse(insights="No data available for this report yet.")
    metrics = body.metrics or []
    group_by = body.group_by or []
    primary = metrics[0] if metrics else "revenue"
    total_val = float(body.totals.get(primary, 0)) if body.totals else 0.0
    top = max(rows, key=lambda r: float(r.get(primary, 0) or 0), default=None)
    bottom = min(rows, key=lambda r: float(r.get(primary, 0) or 0), default=None) if len(rows) > 1 else None
    dim_label = ", ".join(group_by) if group_by else "segment"
    prev_total = None
    if body.previous_totals and primary in body.previous_totals:
        prev_total = float(body.previous_totals[primary] or 0)
    data_summary = f"Report grouped by {dim_label}. Primary metric: {primary}. Total {primary}: {total_val}. Rows: {len(rows)}."
    if top:
        data_summary += f" Top {dim_label}: {top.get('label', '')} ({top.get(primary, 0)})."
    if bottom:
        data_summary += f" Lowest {dim_label}: {bottom.get('label', '')} ({bottom.get(primary, 0)})."
    if prev_total is not None and prev_total > 0:
        change = ((total_val - prev_total) / prev_total) * 100
        data_summary += f" Previous period total: {prev_total}. Change: {change:+.1f}%."
    system = (
        "You are a retail analytics assistant. Given a report data summary, produce 2-3 concise, actionable insight bullets. "
        "Highlight the best performer, the weakest performer, and any notable trend. Keep each bullet under 15 words. "
        "Use plain language a store owner would understand. Return ONLY the bullet text separated by newlines."
    )
    try:
        result = await ai_service.complete_chat(db, system=system, messages=[{"role": "user", "content": data_summary}], temperature=0.3, max_tokens=300)
        insights = result["content"].strip()
    except ai_service.AINotConfiguredError:
        insights = _fallback_insights(rows, primary, dim_label, top, bottom, total_val, prev_total)
    except Exception:
        insights = _fallback_insights(rows, primary, dim_label, top, bottom, total_val, prev_total)
    return CustomReportInsightsResponse(insights=insights)


def _fallback_insights(rows, primary, dim_label, top, bottom, total_val, prev_total) -> str:
    bullets = []
    if top:
        bullets.append(f"Top {dim_label}: {top.get('label', '')} leads with {top.get(primary, 0)} {primary}.")
    if bottom and bottom.get("label") != top.get("label"):
        bullets.append(f"Lowest {dim_label}: {bottom.get('label', '')} at {bottom.get(primary, 0)} {primary}.")
    if prev_total is not None and prev_total > 0:
        change = ((total_val - prev_total) / prev_total) * 100
        direction = "up" if change >= 0 else "down"
        bullets.append(f"Total {primary} is {direction} {abs(change):.1f}% vs the previous period.")
    if not bullets:
        bullets.append(f"{len(rows)} {dim_label}(s) in this report.")
    return "\n".join(f"• {b}" for b in bullets)


@router.get("/reports/condition", response_model=ConditionReport, tags=["reports"])
async def report_condition(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = report_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> ConditionReport:
    """Condition breakdown for used / refurbished stock.

    Combines the margin of graded sales with a view of what is on hand by grade,
    the battery-health mix, and per-supplier outcomes.
    """
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)

    orders = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.status == "paid", func.coalesce(Order.paid_at, Order.created_at) >= start_at, func.coalesce(Order.paid_at, Order.created_at) < end_at).options(selectinload(Order.items)))).scalars().unique().all()
    product_ids = {item.product_id for order in orders for item in order.items}
    variant_ids = {item.variant_id for order in orders for item in order.items if item.variant_id}
    product_costs = {pid: cost for pid, cost in (await db.execute(select(Product.id, Product.cost_price).where(Product.id.in_(product_ids)))).all()} if product_ids else {}
    variant_costs = {vid: cost for vid, cost in (await db.execute(select(ProductVariant.id, ProductVariant.cost_price).where(ProductVariant.id.in_(variant_ids)))).all()} if variant_ids else {}
    graded: dict[str | None, dict] = {}
    for order in orders:
        order_subtotal = order.subtotal or Decimal("0.00")
        for item in order.items:
            discount_share = (order.discount * item.line_total / order_subtotal) if order_subtotal > 0 and order.discount else Decimal("0.00")
            entry = graded.setdefault(item.condition_grade, {"quantity": Decimal("0"), "revenue": Decimal("0"), "cost": Decimal("0")})
            entry["quantity"] += item.quantity
            entry["revenue"] += item.line_total - discount_share
            if item.cost_price is not None:
                # Cost frozen at fulfillment — historical margin is immutable.
                entry["cost"] += item.cost_price * item.quantity
                continue
            serial_costs = [Decimal(serial.cost_price or 0) + Decimal(serial.refurb_cost or 0) for serial in (item.serials or []) if serial.cost_price is not None or serial.refurb_cost is not None]
            if serial_costs and len(serial_costs) == len(item.serials or []):
                entry["cost"] += sum(serial_costs, Decimal("0"))
            else:
                unit_cost = variant_costs.get(item.variant_id) if item.variant_id else None
                if unit_cost is None:
                    unit_cost = product_costs.get(item.product_id)
                entry["cost"] += (unit_cost or Decimal("0")) * item.quantity

    def grade_margin_percent(margin: Decimal, revenue: Decimal) -> float:
        return float((margin / revenue * Decimal("100")).quantize(Decimal("0.01"))) if revenue > 0 else 0.0

    by_grade: list[ConditionGradeMarginRow] = []
    for grade, entry in graded.items():
        margin = entry["revenue"] - entry["cost"]
        by_grade.append(ConditionGradeMarginRow(condition_grade=grade, quantity=float(entry["quantity"]), revenue=entry["revenue"].quantize(Decimal("0.01")), cost=entry["cost"].quantize(Decimal("0.01")), margin=margin.quantize(Decimal("0.01")), margin_percent=grade_margin_percent(margin, entry["revenue"])))
    by_grade.sort(key=lambda row: row.margin, reverse=True)

    serials = (await db.execute(select(ProductSerial).where(ProductSerial.store_id == context.store.id))).scalars().all()
    on_hand: dict[str | None, dict] = {}
    supplier_stats: dict[UUID | None, dict] = {}
    battery_counts = {"unknown": 0, "below_80": 0, "80_to_89": 0, "90_to_100": 0}
    for serial in serials:
        stats = supplier_stats.setdefault(serial.supplier_id, {"units": 0, "in_stock": 0, "sold": 0, "returned": 0, "defective": 0})
        stats["units"] += 1
        if serial.status in stats:
            stats[serial.status] += 1
        if serial.status != "in_stock":
            continue
        row = on_hand.setdefault(serial.condition_grade, {"units": 0, "battery_total": 0, "battery_count": 0})
        row["units"] += 1
        if serial.battery_health is None:
            battery_counts["unknown"] += 1
        else:
            row["battery_total"] += serial.battery_health
            row["battery_count"] += 1
            if serial.battery_health < 80:
                battery_counts["below_80"] += 1
            elif serial.battery_health < 90:
                battery_counts["80_to_89"] += 1
            else:
                battery_counts["90_to_100"] += 1

    on_hand_rows = [ConditionOnHandRow(condition_grade=grade, units=row["units"], avg_battery_health=(row["battery_total"] / row["battery_count"]) if row["battery_count"] else None) for grade, row in on_hand.items()]
    on_hand_rows.sort(key=lambda row: row.units, reverse=True)

    supplier_names = await supplier_name_map(db, set(supplier_stats.keys()))
    supplier_rows = [ConditionSupplierRow(supplier_id=supplier_id, supplier_name=supplier_names.get(supplier_id) if supplier_id else None, **stats) for supplier_id, stats in supplier_stats.items()]
    supplier_rows.sort(key=lambda row: row.units, reverse=True)

    total_revenue = sum((row.revenue for row in by_grade), Decimal("0"))
    total_cost = sum((row.cost for row in by_grade), Decimal("0"))
    total_margin = total_revenue - total_cost
    return ConditionReport(
        from_date=start_date,
        to_date=end_date,
        currency_code=context.store.currency_code,
        revenue=total_revenue.quantize(Decimal("0.01")),
        cost=total_cost.quantize(Decimal("0.01")),
        margin=total_margin.quantize(Decimal("0.01")),
        margin_percent=grade_margin_percent(total_margin, total_revenue),
        by_grade=by_grade,
        on_hand_by_grade=on_hand_rows,
        battery=[
            ConditionBatteryBucket(label="Unknown", count=battery_counts["unknown"]),
            ConditionBatteryBucket(label="Below 80%", count=battery_counts["below_80"]),
            ConditionBatteryBucket(label="80-89%", count=battery_counts["80_to_89"]),
            ConditionBatteryBucket(label="90-100%", count=battery_counts["90_to_100"]),
        ],
        suppliers=supplier_rows,
    )


@router.get("/reports/consolidated", response_model=ConsolidatedReportRead, tags=["reports"])
async def consolidated_report(
    membership: Membership = manager_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    store_ids: list[UUID] | None = Query(default=None),
) -> ConsolidatedReportRead:
    await require_plan_feature(db, membership.company_id, "consolidated_reports")
    end_date = to_date or now_utc().date()
    start_date = from_date or end_date.replace(day=1)
    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="from_date must be before to_date")
    start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    end_at = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    store_query = select(Store).where(Store.company_id == membership.company_id, Store.is_active.is_(True))
    if membership.role != "owner":
        store_query = store_query.join(MembershipStore, MembershipStore.store_id == Store.id).where(MembershipStore.membership_id == membership.id)
    stores = (await db.execute(store_query.order_by(Store.created_at))).scalars().unique().all()
    if not stores:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active stores to report on")
    if store_ids:
        allowed_ids = {store.id for store in stores}
        requested = {store_id for store_id in store_ids}
        if not requested.issubset(allowed_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more selected stores are not available to report on")
        stores = [store for store in stores if store.id in requested]
    if not stores:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active stores match the selected report scope")
    company = await get_company(db, membership.company_id)
    base_code = (company.default_currency_code or "USD").upper()
    base_currency = await get_currency(db, base_code)
    store_scope = [store.id for store in stores]
    store_names = {store.id: store.name for store in stores}
    stores_by_id = {store.id: store for store in stores}
    quantum = Decimal("1") if base_currency.decimal_places == 0 else Decimal("1") / (Decimal("10") ** base_currency.decimal_places)
    rate_cache: dict[tuple[str, str], Decimal] = {}

    async def to_base(amount: Decimal, currency_code: str, at: datetime, frozen_rate: Decimal | None = None) -> Decimal:
        code = (currency_code or base_code).upper()
        if code == base_code:
            return amount
        if frozen_rate is not None:
            # The rate the sale was booked at. A report must not change because a
            # rate row was edited or backfilled after the fact.
            return (amount * frozen_rate).quantize(quantum, rounding=ROUND_HALF_UP)
        key = (code, as_utc(at).date().isoformat())
        rate = rate_cache.get(key)
        if rate is None:
            rate = await get_exchange_rate(db, membership.company_id, code, base_code, at)
            rate_cache[key] = rate
        return (amount * rate).quantize(quantum, rounding=ROUND_HALF_UP)

    scope_filter = (
        Order.store_id.in_(store_scope),
        Order.status == "paid",
        func.coalesce(Order.paid_at, Order.created_at) >= start_at,
        func.coalesce(Order.paid_at, Order.created_at) < end_at,
    )
    # Flat rows instead of hydrated Order objects: hydrating 100k orders with
    # items, payments and refunds took ~8s, and the currency conversions below
    # only need the values.
    order_rows = (
        await db.execute(
            select(
                Order.id, Order.store_id, Order.order_number, Order.status, Order.customer_name,
                Order.currency_code, Order.company_base_rate, Order.subtotal, Order.discount,
                Order.tax, Order.tip, Order.total, Order.created_at, Order.paid_at,
            ).where(*scope_filter)
        )
    ).all()
    items_by_order: dict[UUID, list] = defaultdict(list)
    for item_order_id, product_id, product_name, quantity, line_total in (
        await db.execute(
            select(OrderItem.order_id, OrderItem.product_id, OrderItem.product_name, OrderItem.quantity, OrderItem.line_total)
            .join(Order, Order.id == OrderItem.order_id)
            .where(*scope_filter)
        )
    ).all():
        items_by_order[item_order_id].append((product_id, product_name, quantity, line_total))
    payments_by_order: dict[UUID, list] = defaultdict(list)
    for payment_order_id, provider, amount, payment_currency, metadata in (
        await db.execute(
            select(Payment.order_id, Payment.provider, Payment.amount, Payment.currency_code, Payment.provider_metadata)
            .join(Order, Order.id == Payment.order_id)
            .where(*scope_filter, Payment.status == "paid")
        )
    ).all():
        payments_by_order[payment_order_id].append((provider, amount, payment_currency, metadata))
    refund_rows = (
        await db.execute(
            select(Refund.order_id, Refund.store_id, Refund.total, Refund.currency_code, Refund.created_at)
            .where(Refund.store_id.in_(store_scope), Refund.created_at >= start_at, Refund.created_at < end_at)
        )
    ).all()
    refunds_by_order: dict[UUID, list] = defaultdict(list)
    for refund_order_id, refund_store_id, refund_amount, refund_currency, refund_created in refund_rows:
        refunds_by_order[refund_order_id].append((refund_amount, refund_currency, refund_created))

    gross = Decimal("0.00")
    discounts = Decimal("0.00")
    tax = Decimal("0.00")
    net = Decimal("0.00")
    daily = defaultdict(lambda: Decimal("0.00"))
    category = defaultdict(lambda: Decimal("0.00"))
    methods = defaultdict(lambda: Decimal("0.00"))
    products: dict[str, dict] = {}
    items_sold = Decimal("0")
    per_store: dict[UUID, dict] = {store.id: {"transactions": 0, "net_sales": Decimal("0.00"), "gross_sales": Decimal("0.00"), "items_sold": Decimal("0")} for store in stores}
    product_ids = {item[0] for items in items_by_order.values() for item in items}
    product_rows = (await db.execute(select(Product.id, Category.name).outerjoin(Category, Category.id == Product.category_id).where(Product.id.in_(product_ids)))).all() if product_ids else []
    category_names = {product_id: category_name or "Uncategorized" for product_id, category_name in product_rows}
    for row in order_rows:
        at = row.paid_at or row.created_at
        order_base = {field: await to_base(getattr(row, field), row.currency_code, at, row.company_base_rate) for field in ("subtotal", "discount", "tax", "tip", "total")}
        daily[_local_day(stores_by_id[row.store_id], at)] += order_base["total"]
        gross += order_base["subtotal"]
        discounts += order_base["discount"]
        tax += order_base["tax"]
        net += order_base["total"]
        stats = per_store[row.store_id]
        stats["transactions"] += 1
        stats["net_sales"] += order_base["total"]
        stats["gross_sales"] += order_base["subtotal"]
        for product_id, product_name, quantity, line_total in items_by_order.get(row.id, []):
            converted = await to_base(line_total, row.currency_code, at, row.company_base_rate)
            category[category_names.get(product_id, "Uncategorized")] += converted
            product_row = products.setdefault(str(product_id), {"name": product_name, "quantity": 0, "amount": Decimal("0.00")})
            product_row["quantity"] += quantity
            product_row["amount"] += converted
            items_sold += quantity
            stats["items_sold"] += quantity
        for provider, amount, payment_currency, metadata in payments_by_order.get(row.id, []):
            # The frozen rate belongs to the order's currency only; a tender in
            # another currency still needs the table.
            payment_frozen = row.company_base_rate if (payment_currency or "").upper() == (row.currency_code or "").upper() else None
            parts = payment_parts(provider, amount, metadata)
            if parts:
                store_currency = stores_by_id[row.store_id].currency_code
                breakdown_frozen = row.company_base_rate if (store_currency or "").upper() == (row.currency_code or "").upper() else None
                for method_name, part_amount in parts:
                    methods[method_name] += await to_base(part_amount, store_currency, at, breakdown_frozen)
            else:
                methods[provider] += await to_base(amount, payment_currency, at, payment_frozen)

    # The table pages 10 rows at a time, so only the latest preview is converted.
    detail_rows = sorted(order_rows, key=lambda row: row.created_at, reverse=True)[:REPORT_TRANSACTION_DETAIL_LIMIT]
    transaction_rows: list[ReportTransactionRead] = []
    for row in detail_rows:
        at = row.paid_at or row.created_at
        order_base = {field: await to_base(getattr(row, field), row.currency_code, at, row.company_base_rate) for field in ("subtotal", "discount", "tax", "tip", "total")}
        providers = {payment[0] for payment in payments_by_order.get(row.id, [])}
        method = providers.pop() if len(providers) == 1 else ("mixed" if providers else None)
        refunded = Decimal("0.00")
        for refund_amount, refund_currency, refund_created in refunds_by_order.get(row.id, []):
            refund_frozen = row.company_base_rate if (refund_currency or "").upper() == (row.currency_code or "").upper() else None
            refunded += await to_base(refund_amount, refund_currency, refund_created, refund_frozen)
        order_items = items_by_order.get(row.id, [])
        transaction_rows.append(ReportTransactionRead(
            id=row.id,
            order_number=row.order_number,
            status=row.status,
            customer_name=row.customer_name,
            currency_code=base_code,
            store_id=row.store_id,
            store_name=store_names.get(row.store_id),
            subtotal=order_base["subtotal"],
            discount=order_base["discount"],
            tax=order_base["tax"],
            tip=order_base["tip"],
            total=order_base["total"],
            refunded_amount=refunded,
            items_count=len(order_items),
            units_count=float(sum((item[2] for item in order_items), 0)),
            payment_method=method,
            created_at=row.created_at,
        ))

    refund_total = Decimal("0.00")
    per_store_refunds_total: dict[UUID, Decimal] = defaultdict(lambda: Decimal("0.00"))
    per_store_refunds_count: dict[UUID, int] = defaultdict(int)
    for _order_id, refund_store_id, refund_amount, refund_currency, refund_created in refund_rows:
        amount = await to_base(refund_amount, refund_currency, refund_created)
        refund_total += amount
        per_store_refunds_total[refund_store_id] += amount
        per_store_refunds_count[refund_store_id] += 1
    refund_count = len(refund_rows)
    # Same correction as the single-store summary: add back fully refunded
    # orders that dropped out of the paid set, then subtract refunds once.
    refunded_rows = (
        await db.execute(
            select(Order.total, Order.currency_code, Order.company_base_rate, Order.created_at, Order.paid_at).where(
                Order.store_id.in_(store_scope),
                Order.status == "refunded",
                func.coalesce(Order.paid_at, Order.created_at) >= start_at,
                func.coalesce(Order.paid_at, Order.created_at) < end_at,
            )
        )
    ).all()
    refunded_revenue = Decimal("0.00")
    for row in refunded_rows:
        refunded_revenue += await to_base(row.total, row.currency_code, row.paid_at or row.created_at, row.company_base_rate)
    net_after_refunds = (net + refunded_revenue - refund_total).quantize(quantum, rounding=ROUND_HALF_UP)
    return ConsolidatedReportRead(
        from_date=start_date,
        to_date=end_date,
        stores_count=len(stores),
        transactions=len(order_rows),
        items_sold=items_sold,
        gross_sales=gross,
        discounts=discounts,
        tax=tax,
        net_sales=net,
        refunds=refund_total,
        refunds_count=int(refund_count),
        net_after_refunds=net_after_refunds,
        average_order=(net / len(order_rows)).quantize(quantum, rounding=ROUND_HALF_UP) if order_rows else Decimal("0.00"),
        base_currency_code=base_code,
        daily_sales=[{"date": key, "amount": amount} for key, amount in sorted(daily.items())],
        payment_methods=[{"method": key, "amount": amount} for key, amount in sorted(methods.items(), key=lambda item: item[1], reverse=True)],
        category_sales=[{"category": key, "amount": amount} for key, amount in sorted(category.items(), key=lambda item: item[1], reverse=True)],
        top_products=[{"name": data["name"], "quantity": float(data["quantity"]), "amount": str(data["amount"].quantize(quantum, rounding=ROUND_HALF_UP))} for data in sorted(products.values(), key=lambda row: row["amount"], reverse=True)[:10]],
        per_store=[
            ConsolidatedStoreReportRead(
                store_id=store.id,
                store_name=store.name,
                transactions=stats["transactions"],
                net_sales=stats["net_sales"].quantize(quantum, rounding=ROUND_HALF_UP),
                gross_sales=stats["gross_sales"].quantize(quantum, rounding=ROUND_HALF_UP),
                items_sold=stats["items_sold"],
                refunds=per_store_refunds_total[store.id].quantize(quantum, rounding=ROUND_HALF_UP),
                refunds_count=int(per_store_refunds_count[store.id]),
                average_order=(stats["net_sales"] / stats["transactions"]).quantize(quantum, rounding=ROUND_HALF_UP) if stats["transactions"] else Decimal("0.00"),
            )
            for store, stats in ((store, per_store[store.id]) for store in stores)
        ],
        transactions_detail=transaction_rows,
        transactions_detail_truncated=len(order_rows) > len(transaction_rows),
    )


PAYMENT_METHOD_LABELS = {
    "cash": "Cash",
    "khqr": "KHQR",
    "cutluy": "KHQR",
    "chamabapay": "KHQR",
    "card": "Card",
    "trade_in": "Trade-in",
    "mixed": "Mixed",
}


def _csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if any(character in text for character in ',"\n\r'):
        return '"' + text.replace('"', '""') + '"'
    return text


@router.get("/reports/transactions.csv", tags=["reports"])
async def report_transactions_csv(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    store_ids: list[UUID] | None = Query(default=None),
    include_store: bool = Query(default=False),
) -> StreamingResponse:
    """Every paid transaction in the window, streamed as CSV.

    The JSON report endpoints cap their preview so a big window cannot freeze the
    page; an export must still contain every row, so this streams them instead.
    """
    if store_ids:
        if membership.role not in {"owner", "manager"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only owners and managers can export several stores")
        scope_query = select(Store.id).where(Store.company_id == membership.company_id, Store.id.in_(store_ids))
        if membership.role != "owner":
            scope_query = scope_query.join(MembershipStore, MembershipStore.store_id == Store.id).where(MembershipStore.membership_id == membership.id)
        available = set((await db.execute(scope_query)).scalars().all())
        if available != set(store_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more selected stores are not available to report on")
        store_scope = list(dict.fromkeys(store_ids))
        include_store = True
        # Mirror the consolidated report's UTC day bounds for a multi-store view.
        end_date = to_date or now_utc().date()
        start_date = from_date or end_date.replace(day=1)
        if start_date > end_date:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="from_date must be before to_date")
        start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
        end_at = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    else:
        store_scope = [context.store.id]
        start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    store_names = {row.id: row.name for row in (await db.execute(select(Store.id, Store.name).where(Store.id.in_(store_scope)))).all()}
    paid_provider = (select(Payment.provider).where(Payment.order_id == Order.id, Payment.status == "paid").limit(1)).scalar_subquery()
    paid_count = (select(func.count(Payment.id)).where(Payment.order_id == Order.id, Payment.status == "paid")).scalar_subquery()
    statement = (
        select(Order.order_number, Order.store_id, Order.created_at, Order.customer_name, Order.total, paid_provider, paid_count)
        .where(
            Order.store_id.in_(store_scope),
            Order.status == "paid",
            func.coalesce(Order.paid_at, Order.created_at) >= start_at,
            func.coalesce(Order.paid_at, Order.created_at) < end_at,
        )
        .order_by(Order.created_at.desc(), Order.id)
    )

    async def rows():
        header = ["Order", "Date"]
        if include_store:
            header.append("Store")
        header.extend(["Customer", "Payment", "Total"])
        yield ",".join(header) + "\n"
        # A dedicated session: the request-scoped one is torn down when the
        # response starts, and a server-side cursor must outlive that.
        from app.db import SessionLocal

        async with SessionLocal() as stream_db:
            result = await stream_db.stream(statement)
            try:
                async for order_number, store_id, created_at, customer_name, total, provider, provider_count in result:
                    if provider_count and provider_count > 1:
                        method = "Mixed"
                    elif provider:
                        method = PAYMENT_METHOD_LABELS.get(provider, str(provider).title())
                    else:
                        method = ""
                    cells = [order_number, created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"), customer_name or "Walk-in customer", method, f"{total:.2f}"]
                    if include_store:
                        cells.insert(2, store_names.get(store_id, ""))
                    yield ",".join(_csv_cell(cell) for cell in cells) + "\n"
            finally:
                await result.close()

    filename = f"transactions-{start_date}-{end_date}.csv"
    return StreamingResponse(rows(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def customer_read(customer: Customer) -> CustomerRead:
    return CustomerRead(id=customer.id, name=customer.name, phone=customer.phone, email=customer.email, notes=customer.notes, points=customer.points, is_active=customer.is_active, created_at=customer.created_at, shopper_id=customer.shopper_id)


@router.get("/customers", response_model=list[CustomerRead], tags=["customers"])
async def list_customers(membership: Membership = customer_roles, db: AsyncSession = Depends(get_db), search: str | None = Query(default=None), limit: int = Query(default=50, ge=1, le=200), include_inactive: bool = False) -> list[CustomerRead]:
    query = select(Customer).where(Customer.company_id == membership.company_id)
    if not include_inactive:
        query = query.where(Customer.is_active.is_(True))
    if search:
        like = f"%{search.strip()}%"
        query = query.where(Customer.name.ilike(like) | Customer.phone.ilike(like) | Customer.email.ilike(like))
    query = query.order_by(Customer.created_at.desc()).limit(limit)
    customers = (await db.execute(query)).scalars().all()
    return [customer_read(customer) for customer in customers]


@router.post("/customers", response_model=CustomerRead, status_code=status.HTTP_201_CREATED, tags=["customers"])
async def create_customer(payload: CustomerCreateRequest, membership: Membership = customer_roles, db: AsyncSession = Depends(get_db)) -> CustomerRead:
    phone = (payload.phone or "").strip() or None
    email = (payload.email or "").strip().lower() or None
    if phone and email:
        # Same phone and same email is a duplicate record, not a second person:
        # history, points and statements would split across two rows.
        duplicate = (await db.execute(select(Customer.id).where(Customer.company_id == membership.company_id, Customer.phone == phone, func.lower(Customer.email) == email).limit(1))).scalar_one_or_none()
        if duplicate:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A customer with this phone and email already exists")
    customer = Customer(company_id=membership.company_id, name=payload.name.strip(), phone=phone, email=email, notes=(payload.notes or "").strip() or None)
    db.add(customer)
    await db.commit()
    await db.refresh(customer)
    return customer_read(customer)


@router.patch("/customers/{customer_id}", response_model=CustomerRead, tags=["customers"])
async def update_customer(customer_id: UUID, payload: CustomerUpdateRequest, membership: Membership = customer_roles, db: AsyncSession = Depends(get_db)) -> CustomerRead:
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.company_id == membership.company_id))).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    if payload.name is not None:
        customer.name = payload.name.strip()
    if payload.phone is not None:
        customer.phone = (payload.phone or "").strip() or None
    if payload.email is not None:
        customer.email = payload.email
    if payload.notes is not None:
        customer.notes = (payload.notes or "").strip() or None
    if payload.is_active is not None:
        customer.is_active = payload.is_active
    await db.commit()
    await db.refresh(customer)
    return customer_read(customer)


@router.get("/customers/{customer_id}", response_model=CustomerDetailRead, tags=["customers"])
async def get_customer_detail(customer_id: UUID, membership: Membership = Depends(get_current_membership), db: AsyncSession = Depends(get_db)) -> CustomerDetailRead:
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.company_id == membership.company_id))).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    # A customer can have bought at stores that price in different currencies, so
    # summing Order.total directly adds riel to dollars. Sum per currency, convert
    # each group to the company's base, and tell the client which currency the
    # figure is in - it is a lifetime total, so it uses the rate in force now.
    sums_result = await db.execute(
        select(Order.currency_code, func.count(Order.id), func.coalesce(func.sum(Order.total), 0))
        .join(Store, Store.id == Order.store_id)
        .where(Store.company_id == membership.company_id, Order.customer_id == customer_id, Order.status == "paid")
        .group_by(Order.currency_code)
    )
    company = await get_company(db, membership.company_id)
    base_code = (company.default_currency_code or "USD").upper()
    base_currency = await get_currency(db, base_code)
    orders_count = 0
    total_spent = Decimal("0")
    for code, count, amount in sums_result.all():
        orders_count += int(count)
        value = Decimal(str(amount))
        currency_code = (code or base_code).upper()
        if currency_code != base_code:
            value = value * await get_exchange_rate(db, membership.company_id, currency_code, base_code, now_utc())
        total_spent += value
    total_spent = round_currency(total_spent, base_currency.decimal_places)
    orders_result = await db.execute(select(Order).join(Store, Store.id == Order.store_id).where(Store.company_id == membership.company_id, Order.customer_id == customer_id).options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.refunds), selectinload(Order.customer)).order_by(Order.created_at.desc()).limit(100))
    orders = orders_result.scalars().unique().all()
    return CustomerDetailRead(customer=customer_read(customer), orders_count=int(orders_count), total_spent=total_spent, currency_code=base_code, orders=[order_read(order) for order in orders])


@router.post("/orders/{order_id}/email-receipt", tags=["orders"])
async def email_order_receipt(order_id: UUID, context: StoreContext = Depends(get_store_context), _sales: Membership = sales_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "email_receipts")
    order = await order_by_id(db, order_id)
    if order.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.status not in {"paid", "refunded", "pending_pickup"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only completed or pickup orders can be emailed")
    recipient = order.customer.email if order.customer else None
    if not recipient:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This order has no customer email to send to")
    company_name = (await db.execute(select(Company.name).where(Company.id == context.membership.company_id))).scalar_one()
    subject, body = receipt_body(order, context.store, company_name)
    sent = await send_email(recipient, subject, html_to_text(body), html=body, purpose="receipts")
    if not sent:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Could not send the receipt email")
    return {"ok": True, "email": recipient}


def shift_read(shift: Shift, cashier_name: str | None = None) -> ShiftRead:
    return ShiftRead(id=shift.id, store_id=shift.store_id, user_id=shift.user_id, cashier_name=cashier_name, status=shift.status, opening_float=shift.opening_float, opened_at=shift.opened_at, closed_at=shift.closed_at, sales_total=shift.sales_total, cash_received=shift.cash_received, cash_refunds=shift.cash_refunds, cash_expenses=shift.cash_expenses, cash_buybacks=shift.cash_buybacks, expected_cash=shift.expected_cash, counted_cash=shift.counted_cash, difference=shift.difference, orders_count=shift.orders_count, notes=shift.notes)


async def apply_shift_totals(db: AsyncSession, shift: Shift, end_at: datetime) -> None:
    # Include fully refunded orders: their cash came in during the shift, and the
    # matching refund is subtracted below, so both sides must be counted.
    orders = (await db.execute(select(Order).where(Order.store_id == shift.store_id, Order.created_by == shift.user_id, Order.status.in_(["paid", "refunded"]), func.coalesce(Order.recorded_at, Order.paid_at) >= shift.opened_at, func.coalesce(Order.recorded_at, Order.paid_at) < end_at).options(selectinload(Order.tenders)))).scalars().unique().all()
    sales_total = sum((order.total for order in orders), Decimal("0.00"))
    cash_received = sum((tender.base_amount for order in orders for tender in order.tenders if tender.kind == "payment" and tender.method == "cash"), Decimal("0.00"))
    refund_rows = (await db.execute(select(Refund).where(Refund.store_id == shift.store_id, Refund.created_by == shift.user_id, Refund.created_at >= shift.opened_at, Refund.created_at < end_at))).scalars().all()
    cash_refunds = sum((refund_cash_amount(refund) for refund in refund_rows), Decimal("0.00"))
    # Expenses and buybacks are scoped to the cashier and the shift window, like
    # sales and refunds. The business date (spent_on) is deliberately not used:
    # the drawer movement happened when the cost was recorded, even if it belongs
    # to last month.
    cash_expenses = await db.scalar(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.store_id == shift.store_id,
            Expense.created_by == shift.user_id,
            Expense.status == "posted",
            Expense.payment_method == "cash",
            Expense.created_at >= shift.opened_at,
            Expense.created_at < end_at,
        )
    )
    cash_expenses = Decimal(str(cash_expenses or 0))
    cash_buybacks = await db.scalar(
        select(func.coalesce(func.sum(TradeIn.assessed_value), 0)).where(
            TradeIn.store_id == shift.store_id,
            TradeIn.created_by == shift.user_id,
            TradeIn.status == "accepted",
            TradeIn.payout_method == "cash",
            TradeIn.created_at >= shift.opened_at,
            TradeIn.created_at < end_at,
        )
    )
    cash_buybacks = Decimal(str(cash_buybacks or 0))
    expected = shift.opening_float + cash_received - cash_refunds - cash_expenses - cash_buybacks
    # The drawer holds the store's currency, so a KHR Z-report is whole riel. A
    # 3666.00 expectation is a figure the cashier cannot count out.
    store_currency = (await db.execute(select(Store.currency_code).where(Store.id == shift.store_id))).scalar_one_or_none() or "USD"
    places = (await db.execute(select(Currency.decimal_places).where(Currency.code == store_currency))).scalar_one_or_none()
    places = 2 if places is None else places
    shift.sales_total = round_money(sales_total, places)
    shift.cash_received = round_money(cash_received, places)
    shift.cash_refunds = round_money(cash_refunds, places)
    shift.cash_expenses = round_money(cash_expenses, places)
    shift.cash_buybacks = round_money(cash_buybacks, places)
    shift.expected_cash = round_money(expected, places)
    shift.orders_count = len(orders)


@router.get("/shifts", response_model=list[ShiftRead], tags=["shifts"])
async def list_shifts(context: StoreContext = Depends(get_store_context), _shift: Membership = shift_roles, db: AsyncSession = Depends(get_db), limit: int = Query(default=50, ge=1, le=200)) -> list[ShiftRead]:
    result = await db.execute(select(Shift, User.full_name).join(User, User.id == Shift.user_id).where(Shift.store_id == context.store.id).order_by(Shift.opened_at.desc()).limit(limit))
    return [shift_read(shift, cashier_name) for shift, cashier_name in result.all()]


@router.get("/shifts/open", response_model=ShiftRead | None, tags=["shifts"])
async def get_open_shift(context: StoreContext = Depends(get_store_context), _shift: Membership = shift_roles, db: AsyncSession = Depends(get_db)) -> ShiftRead | None:
    shift = (await db.execute(select(Shift).where(Shift.store_id == context.store.id, Shift.user_id == context.user.id, Shift.status == "open"))).scalar_one_or_none()
    if shift:
        # Live totals: the stored row is only written at close, so a shift read
        # mid-service used to report 0.00 sales and a 0.00 expected drawer.
        await apply_shift_totals(db, shift, now_utc())
    return shift_read(shift, context.user.full_name) if shift else None


@router.post("/shifts/open", response_model=ShiftRead, status_code=status.HTTP_201_CREATED, tags=["shifts"])
async def open_shift(payload: ShiftOpenRequest, context: StoreContext = Depends(get_store_context), _shift: Membership = shift_roles, db: AsyncSession = Depends(get_db)) -> ShiftRead:
    await require_plan_feature(db, context.membership.company_id, "shift_management")
    existing = (await db.execute(select(Shift).where(Shift.store_id == context.store.id, Shift.user_id == context.user.id, Shift.status == "open"))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A shift is already open for this register")
    shift = Shift(store_id=context.store.id, user_id=context.user.id, status="open", opening_float=payload.opening_float, opened_at=now_utc())
    db.add(shift)
    emit(
        db,
        "shift.opened",
        user=context.user,
        company_id=context.membership.company_id,
        store_id=context.store.id,
        properties={"opening_float_present": payload.opening_float is not None},
    )
    await db.commit()
    return shift_read(shift, context.user.full_name)


@router.post("/shifts/{shift_id}/close", response_model=ShiftRead, tags=["shifts"])
async def close_shift(shift_id: UUID, payload: ShiftCloseRequest, context: StoreContext = Depends(get_store_context), _shift: Membership = shift_roles, db: AsyncSession = Depends(get_db)) -> ShiftRead:
    await require_plan_feature(db, context.membership.company_id, "shift_management")
    shift = (await db.execute(select(Shift).where(Shift.id == shift_id, Shift.store_id == context.store.id))).scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shift not found")
    if shift.status != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Shift is already closed")
    if shift.user_id != context.user.id and context.membership.role not in {"owner", "manager"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the cashier or a manager can close this shift")
    closed_at = now_utc()
    await apply_shift_totals(db, shift, closed_at)
    shift.closed_at = closed_at
    shift.status = "closed"
    shift.counted_cash = payload.counted_cash
    # Quantise to the drawer's own precision: on a riel drawer the difference is a
    # whole riel too, so an over/short of 0 is 0, not 0.00.
    shift.difference = (
        (payload.counted_cash - shift.expected_cash).quantize(shift.expected_cash, rounding=ROUND_HALF_UP)
        if payload.counted_cash is not None
        else None
    )
    shift.notes = (payload.notes or "").strip()[:255] or None
    await db.commit()
    # Best-effort closing summary (Z-report); never fail the close if mail is down.
    try:
        if await queue_shift_closed_note(db, context.store, shift, context.user.full_name):
            await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Could not queue the shift-close report")
    return shift_read(shift, context.user.full_name)


async def notify_company_managers(db: AsyncSession, company_id: UUID, store_id: UUID, kind: str, title: str, body: str) -> None:
    # Owners watch the whole company; managers only get events for the stores
    # they are linked to (MembershipStore), matching store-scoped access.
    manager_scope = select(MembershipStore.membership_id).where(MembershipStore.membership_id == Membership.id, MembershipStore.store_id == store_id).exists()
    users = (
        await db.execute(
            select(User.id)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.company_id == company_id,
                Membership.status == "active",
                Membership.role.in_(["owner", "manager"]),
                or_(Membership.role == "owner", manager_scope),
            )
        )
    ).scalars().all()
    for user_id in users:
        db.add(Notification(store_id=store_id, user_id=user_id, type=kind, title=title, body=body))


@router.get("/notifications", response_model=list[NotificationRead], tags=["notifications"])
async def list_notifications(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db), unread_only: bool = False, limit: int = Query(default=50, ge=1, le=200)) -> list[NotificationRead]:
    query = select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(limit)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    rows = (await db.execute(query)).scalars().all()
    return [NotificationRead(id=n.id, type=n.type, title=n.title, body=n.body, link=n.link, is_read=n.is_read, created_at=n.created_at) for n in rows]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationRead, tags=["notifications"])
async def mark_notification_read(notification_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> NotificationRead:
    notification = (await db.execute(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))).scalar_one_or_none()
    if not notification:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    notification.is_read = True
    await db.commit()
    return NotificationRead(id=notification.id, type=notification.type, title=notification.title, body=notification.body, link=notification.link, is_read=notification.is_read, created_at=notification.created_at)


@router.post("/notifications/read-all", tags=["notifications"])
async def mark_all_notifications_read(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = (await db.execute(select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)))).scalars().all()
    for notification in rows:
        notification.is_read = True
    await db.commit()
    return {"ok": True}


@router.patch("/auth/me", response_model=UserRead, tags=["auth"])
async def update_me(payload: ProfileUpdateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> UserRead:
    user.full_name = payload.full_name.strip()
    await db.commit()
    return user_read(user)


@router.patch("/auth/me/preferences", response_model=UserRead, tags=["auth"])
async def update_my_preferences(payload: PreferencesUpdateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> UserRead:
    current_prefs = dict(user.preferences or {})
    current_prefs.update(payload.preferences or {})
    user.preferences = current_prefs
    await db.commit()
    return user_read(user)


@router.post("/auth/change-password", tags=["auth"])
async def change_password(payload: ChangePasswordRequest, user: User = Depends(get_current_user), session_id: UUID = Depends(get_current_session_id), db: AsyncSession = Depends(get_db)) -> dict:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
    user.password_hash = hash_password(payload.new_password)
    # A link emailed before the change would let an old inbox reset the new
    # password, so spend any outstanding reset links along with the sessions.
    await db.execute(
        PasswordResetToken.__table__.update()
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now_utc())
    )
    # Changing a password ends every other sign-in; this device stays signed in.
    await revoke_user_sessions(db, user.id, keep_session_id=session_id)
    await db.commit()
    # Best-effort security notice; never fail the change if mail is down.
    try:
        await send_password_changed_email(user.email, user.full_name)
    except Exception:
        pass
    return {"ok": True}


async def log_audit(db: AsyncSession, membership: Membership, store_id: UUID | None, action: str, entity_type: str, entity_id: UUID | None = None, details: dict | None = None, user: User | None = None) -> None:
    actor = user
    db.add(TenantAuditLog(company_id=membership.company_id, store_id=store_id, actor_user_id=actor.id, actor_name=actor.full_name, action=action, entity_type=entity_type, entity_id=entity_id, details=details))


async def _company_name(db: AsyncSession, company_id: UUID) -> str | None:
    company = await db.get(Company, company_id)
    return company.name if company else None


@router.get("/audit-logs", tags=["audit"])
async def list_audit_logs(membership: Membership = Depends(require_roles("owner", "manager")), db: AsyncSession = Depends(get_db), limit: int = Query(default=100, ge=1, le=300)) -> list[dict]:
    rows = (await db.execute(select(TenantAuditLog).where(TenantAuditLog.company_id == membership.company_id).order_by(TenantAuditLog.created_at.desc()).limit(limit))).scalars().all()
    return [{"id": str(row.id), "action": row.action, "entity_type": row.entity_type, "entity_id": str(row.entity_id) if row.entity_id else None, "actor": row.actor_name, "details": row.details or {}, "created_at": row.created_at.isoformat()} for row in rows]


@router.post("/customers/{customer_id}/redeem", tags=["customers"], deprecated=True)
async def redeem_customer_points(customer_id: UUID, points: int, context: StoreContext = Depends(get_store_context), _membership: Membership = loyalty_redeem_roles, db: AsyncSession = Depends(get_db)) -> dict:
    """Deprecated — redeem points as part of an order instead.

    Deducting points here is not tied to an order, so the value may never be
    given. Pass `redeem_points` to `POST /orders` and the API applies the
    discount atomically with the sale (see the checkout flow).
    """
    await require_plan_feature(db, context.membership.company_id, "loyalty")
    if points < 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="points must be at least 1")
    rate = Decimal(dict(context.store.preferences or {}).get("loyalty_pts_per_usd", 1))
    if rate <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Loyalty is not enabled for this store")
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.company_id == context.membership.company_id).with_for_update())).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    if customer.points < points:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Customer only has {int(customer.points)} points")
    value = (Decimal(points) / rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    customer.points = customer.points - points
    await db.commit()
    return {"points_used": points, "discount_value": str(value), "points_left": int(customer.points)}


@router.get("/reports/gdt-csv", tags=["reports"])
async def export_gdt_csv(context: StoreContext = Depends(get_store_context_read), _membership: Membership = report_roles, db: AsyncSession = Depends(get_db), from_date: date | None = Query(default=None), to_date: date | None = Query(default=None)):
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    gdt_tz = _store_timezone(context.store)
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    orders = (await db.execute(select(Order).where(Order.store_id == context.store.id, Order.status == "paid", func.coalesce(Order.paid_at, Order.created_at) >= start_at, func.coalesce(Order.paid_at, Order.created_at) < end_at).options(selectinload(Order.customer)).order_by(Order.created_at))).scalars().unique().all()
    company_tax_id = (await db.execute(select(Company.tax_id).where(Company.id == context.membership.company_id))).scalar_one_or_none() or ""
    # The export is store-scoped, so one currency covers the file. Print amounts in
    # that currency's own precision: "3333.00 KHR" is a riel with a subunit it does
    # not have, and a tax file should not suggest one.
    export_currency = (context.store.currency_code or "USD").upper()
    export_places = (await db.execute(select(Currency.decimal_places).where(Currency.code == export_currency))).scalar_one_or_none()
    places = export_places if export_places is not None else 2
    lines = ["document_number,date,customer,tax_amount,total_amount,currency,tax_id"]
    for order in orders:
        customer = (order.customer.name if order.customer else (order.customer_name or "Walk-in")).replace('"', "'")
        lines.append(f'"{order.order_number}",{revenue_at(order).astimezone(gdt_tz).date().isoformat()},"{customer}",{round_money(order.tax, places)},{round_money(order.total, places)},{order.currency_code},"{company_tax_id}"')
    # Prefix a UTF-8 BOM so Excel detects the encoding and renders Khmer names.
    return Response(content="\ufeff" + "\n".join(lines), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=gdt-invoices.csv"})


@router.get("/suppliers", tags=["purchases"])
async def list_suppliers(membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(select(Supplier).where(Supplier.company_id == membership.company_id).order_by(Supplier.name))).scalars().all()
    return [{"id": str(row.id), "name": row.name, "contact_name": row.contact_name, "phone": row.phone, "email": row.email, "is_active": row.is_active} for row in rows]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED, tags=["purchases"])
async def create_supplier(payload: dict, membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, membership.company_id, "purchasing")
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name is required")
    row = Supplier(company_id=membership.company_id, name=name, contact_name=(payload.get("contact_name") or "").strip() or None, phone=(payload.get("phone") or "").strip() or None, email=(payload.get("email") or "").strip() or None)
    db.add(row)
    await db.commit()
    return {"id": str(row.id), "name": row.name, "contact_name": row.contact_name, "phone": row.phone, "email": row.email, "is_active": row.is_active}


def supplier_price_read(row: SupplierPrice, supplier_name: str | None = None) -> SupplierPriceRead:
    read = SupplierPriceRead.model_validate(row)
    read.supplier_name = supplier_name
    return read


async def load_supplier_prices(db: AsyncSession, company_id: UUID, product_id: UUID) -> list[SupplierPriceRead]:
    rows = (
        await db.execute(
            select(SupplierPrice, Supplier.name)
            .outerjoin(Supplier, Supplier.id == SupplierPrice.supplier_id)
            .where(SupplierPrice.company_id == company_id, SupplierPrice.product_id == product_id)
            .order_by(Supplier.name, SupplierPrice.variant_id)
        )
    ).all()
    return [supplier_price_read(row, name) for row, name in rows]


@router.get("/products/{product_id}/supplier-prices", response_model=list[SupplierPriceRead], tags=["purchases"])
async def list_product_supplier_prices(product_id: UUID, membership: Membership = purchasing_view_roles, db: AsyncSession = Depends(get_db)) -> list[SupplierPriceRead]:
    """Supplier cost quotes for one product, one row per variant/supplier."""
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return await load_supplier_prices(db, membership.company_id, product.id)


@router.put("/products/{product_id}/supplier-prices", response_model=list[SupplierPriceRead], tags=["purchases"])
async def set_product_supplier_prices(product_id: UUID, payload: SupplierPricesSetRequest, membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> list[SupplierPriceRead]:
    """Replace the supplier offers for a product.

    The payload is authoritative: any stored row whose target is absent is
    removed. A product with variants is priced per variant; a product without
    variants is priced at product level (``variant_id`` null). This is how the
    same specification bought from several suppliers is compared without
    duplicating the variant.
    """
    await require_plan_feature(db, membership.company_id, "purchasing")
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    variant_ids = {row.id for row in (await db.execute(select(ProductVariant).where(ProductVariant.product_id == product.id))).scalars().all()}
    supplier_ids = {item.supplier_id for item in payload.prices}
    if supplier_ids:
        found = set((await db.execute(select(Supplier.id).where(Supplier.company_id == membership.company_id, Supplier.id.in_(supplier_ids)))).scalars().all())
        missing = supplier_ids - found
        if missing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown supplier: {missing.pop()}")
    seen: set[tuple[UUID, UUID | None]] = set()
    for item in payload.prices:
        if item.variant_id is not None and item.variant_id not in variant_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant does not belong to this product")
        if item.variant_id is None and variant_ids:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This product has variants; set variant_id on every supplier price")
        target = (item.supplier_id, item.variant_id)
        if target in seen:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate supplier offer for the same target")
        seen.add(target)
    existing = (await db.execute(select(SupplierPrice).where(SupplierPrice.company_id == membership.company_id, SupplierPrice.product_id == product.id))).scalars().all()
    existing_by_target = {(row.supplier_id, row.variant_id): row for row in existing}
    kept: set[tuple[UUID, UUID | None]] = set()
    for item in payload.prices:
        row = existing_by_target.get((item.supplier_id, item.variant_id))
        if row is None:
            row = SupplierPrice(company_id=membership.company_id, supplier_id=item.supplier_id, product_id=product.id, variant_id=item.variant_id)
            db.add(row)
        row.unit_cost = item.unit_cost
        row.currency_code = item.currency_code.upper() if item.currency_code else None
        row.supplier_sku = item.supplier_sku.strip() if item.supplier_sku else None
        row.lead_time_days = item.lead_time_days
        row.min_order_qty = item.min_order_qty
        row.note = item.note.strip() if item.note else None
        kept.add((item.supplier_id, item.variant_id))
    for target, row in existing_by_target.items():
        if target not in kept:
            await db.delete(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate supplier price") from None
    return await load_supplier_prices(db, membership.company_id, product.id)


@router.get("/purchases", tags=["purchases"])
async def list_purchases(membership: Membership = purchasing_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db), limit: int = Query(default=50, ge=1, le=200)) -> list[dict]:
    result = await db.execute(select(PurchaseOrder, Supplier.name).outerjoin(Supplier, (Supplier.id == PurchaseOrder.supplier_id) & (Supplier.company_id == PurchaseOrder.company_id)).where(PurchaseOrder.store_id == context.store.id).order_by(PurchaseOrder.created_at.desc()).limit(limit))
    rows = []
    for po, supplier_name in result.all():
        rows.append({"id": str(po.id), "po_number": po.po_number, "status": po.status, "supplier": supplier_name, "note": po.note, "items": po.items or [], "created_at": po.created_at.isoformat(), "ordered_at": po.ordered_at.isoformat() if po.ordered_at else None, "received_at": po.received_at.isoformat() if po.received_at else None})
    return rows


@router.post("/purchases", status_code=status.HTTP_201_CREATED, tags=["purchases"])
async def create_purchase(payload: dict, membership: Membership = purchasing_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "purchasing")
    items = payload.get("items") or []
    if not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="At least one item is required")
    # A malformed id is a client error, not a server fault: the PO dialog once
    # sent ``variant_id: "undefined"`` (it read ``variant.id`` from a payload that
    # names the field ``variant_id``), and the UUID() call turned that into a 500.
    try:
        product_ids = [UUID(str(item["product_id"])) for item in items]
    except (KeyError, ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Each item needs a valid product_id") from None
    products = (await db.execute(select(Product).where(Product.company_id == context.membership.company_id, Product.id.in_(product_ids), Product.is_active.is_(True)))).scalars().all()
    by_id = {product.id: product for product in products}
    variant_rows = (await db.execute(select(ProductVariant).where(ProductVariant.product_id.in_(list(by_id))))).scalars().all() if by_id else []
    variants_by_id = {variant.id: variant for variant in variant_rows}
    variants_by_product: dict[UUID, list[ProductVariant]] = defaultdict(list)
    for variant in variant_rows:
        variants_by_product[variant.product_id].append(variant)
    snapshot = []
    for item in items:
        product = by_id.get(UUID(item["product_id"]))
        if not product:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        qty = int(item.get("quantity", 0))
        if qty <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="quantity must be positive")
        raw_variant_id = item.get("variant_id")
        variant = None
        if raw_variant_id not in (None, ""):
            try:
                variant_uuid = UUID(str(raw_variant_id))
            except (ValueError, TypeError):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid variant on the order") from None
            variant = variants_by_id.get(variant_uuid)
            if not variant or variant.product_id != product.id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Variant does not belong to this product")
        elif variants_by_product.get(product.id):
            # Mirrors stock receiving: a product sold in variants must be ordered by variant.
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Choose a variant for {product.name}")
        raw_unit_cost = item.get("unit_cost")
        unit_cost = Decimal(str(raw_unit_cost)) if raw_unit_cost not in (None, "") else None
        snapshot.append({"product_id": str(product.id), "product_name": product.name, "sku": product.sku, "variant_id": str(variant.id) if variant else None, "variant_name": variant.name if variant else None, "quantity": qty, "unit_cost": str(unit_cost) if unit_cost is not None else None})
    supplier_id = payload.get("supplier_id")
    if supplier_id:
        try:
            supplier_uuid = UUID(str(supplier_id))
        except (ValueError, TypeError):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid supplier") from None
        supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_uuid, Supplier.company_id == context.membership.company_id))).scalar_one_or_none()
        if not supplier:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
        if not supplier.is_active:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier is inactive; activate it before creating a purchase order")
        supplier_id = supplier.id
    else:
        supplier_id = None
    po = PurchaseOrder(company_id=context.membership.company_id, store_id=context.store.id, supplier_id=supplier_id, po_number=await next_document_number(db, store_id=context.store.id, scope="purchase_order", prefix="PO"), status="ordered", note=(payload.get("note") or "").strip()[:255] or None, items=snapshot, created_by=context.user.id, ordered_at=now_utc())
    db.add(po)
    try:
        await db.commit()
    except IntegrityError:
        # The per-store number is the only realistic unique violation here. Report
        # it as a retryable conflict instead of letting it surface as a bare 500.
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="That purchase order number was just used - try again.") from None
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status, "items": snapshot}


def _purchase_line_key(line: dict) -> tuple[str, str | None]:
    """Identity of a purchase-order line: the variant, or the product if it has none."""
    raw_variant_id = line.get("variant_id")
    return (str(line["product_id"]), str(raw_variant_id) if raw_variant_id else None)


@router.post("/purchases/{purchase_id}/receive", response_model=None, tags=["purchases"])
async def receive_purchase(purchase_id: UUID, payload: PurchaseOrderReceiveRequest | None = Body(default=None), context: StoreContext = Depends(get_store_context), membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> dict:
    """Receive some or all of a purchase order into stock.

    Without a body every outstanding unit is received, which is what a client
    that sends ``{}`` (the Android till, an older web bundle) still gets. A
    serial-tracked line can only be received with one serial per unit
    (``items[].serials``): the serial *is* the unit, so it is captured when the
    stock physically arrives rather than when the order was placed. Each serial
    keeps a link back to this order, which is how a received unit is traced to
    the supplier that sent it.
    """
    await require_plan_feature(db, context.membership.company_id, "purchasing")
    po = (await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == purchase_id, PurchaseOrder.store_id == context.store.id).with_for_update())).scalar_one_or_none()
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
    if po.status not in ("ordered", "partially_received"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only open purchase orders can be received")
    lines = [dict(line) for line in (po.items or [])]
    if not lines:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This purchase order has no items")
    outstanding = {_purchase_line_key(line): int(line["quantity"]) - int(line.get("received_quantity") or 0) for line in lines}

    requested: dict[tuple[str, str | None], PurchaseOrderReceiveItem] = {}
    for receipt in (payload.items if payload else []):
        key = (str(receipt.product_id), str(receipt.variant_id) if receipt.variant_id else None)
        if key not in outstanding:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That line is not on this purchase order")
        if int(receipt.quantity) > outstanding[key]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only {outstanding[key]} unit(s) are left on that line")
        requested[key] = receipt
    # No explicit selection means "receive everything still outstanding".
    if not requested:
        for line in lines:
            key = _purchase_line_key(line)
            if outstanding[key] > 0:
                requested[key] = PurchaseOrderReceiveItem(product_id=UUID(key[0]), variant_id=UUID(key[1]) if key[1] else None, quantity=outstanding[key])
    if not requested:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This purchase order has already been received")

    line_by_key = {_purchase_line_key(line): line for line in lines}
    product_ids = [UUID(line["product_id"]) for line in lines]
    products = {product.id: product for product in (await db.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all()} if product_ids else {}
    entry_supplier_ids = {entry.supplier_id for receipt in requested.values() for entry in (receipt.serials or []) if entry.supplier_id}
    if entry_supplier_ids:
        found = set((await db.execute(select(Supplier.id).where(Supplier.id.in_(entry_supplier_ids), Supplier.company_id == context.membership.company_id))).scalars().all())
        if entry_supplier_ids - found:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier not found")

    for key, receipt in requested.items():
        product = products.get(UUID(key[0]))
        line = line_by_key[key]
        quantity = int(receipt.quantity)
        variant_id = UUID(key[1]) if key[1] else None
        raw_unit_cost = line.get("unit_cost")
        unit_cost = Decimal(str(raw_unit_cost)) if raw_unit_cost not in (None, "", "0", "0.00") else None
        serials = list(receipt.serials or [])
        if product is not None and product.track_serials:
            if len(serials) != quantity:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Provide one serial per unit for {product.name}")
            numbers = [entry.serial_number.strip() for entry in serials]
            if any(not number for number in numbers):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Serial number is required")
            if len(set(numbers)) != len(numbers):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Duplicate serial numbers in request")
            clashes = (await db.execute(select(ProductSerial.serial_number).where(ProductSerial.company_id == context.membership.company_id, ProductSerial.serial_number.in_(numbers)))).scalars().all()
            if clashes:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Serial already exists: {clashes[0]}")
        # A per-unit cost beats the ordered cost; the ledger movement keeps the
        # average so stock still carries a cost when only the units were priced.
        movement_unit_cost = unit_cost
        entry_costs = [entry.unit_cost for entry in serials if entry.unit_cost is not None]
        if entry_costs:
            movement_unit_cost = (sum(entry_costs) / Decimal(len(entry_costs))).quantize(Decimal("0.01"))
        if variant_id:
            balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
            if not balance:
                balance = VariantInventoryBalance(store_id=context.store.id, variant_id=variant_id, on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += quantity
            db.add(StockMovement(store_id=context.store.id, product_id=UUID(key[0]), variant_id=variant_id, quantity=quantity, movement_type="purchase", reason="received_po", reference_id=po.po_number, unit_cost=movement_unit_cost, created_by=context.user.id))
        else:
            balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == UUID(key[0])).with_for_update())).scalar_one_or_none()
            if not balance:
                balance = InventoryBalance(store_id=context.store.id, product_id=UUID(key[0]), on_hand=0, reorder_point=10)
                db.add(balance)
                await db.flush()
            balance.on_hand += quantity
            db.add(StockMovement(store_id=context.store.id, product_id=UUID(key[0]), quantity=quantity, movement_type="purchase", reason="received_po", reference_id=po.po_number, unit_cost=movement_unit_cost, created_by=context.user.id))
        if product is not None and product.track_serials:
            for entry in serials:
                await create_received_serial(db, company_id=context.membership.company_id, store_id=context.store.id, product=product, variant_id=variant_id, serial_number=entry.serial_number.strip(), entry=entry, default_unit_cost=unit_cost, default_supplier_months=None, default_customer_months=None, user_id=context.user.id, purchase_order_id=po.id, default_supplier_id=po.supplier_id)
        line["received_quantity"] = int(line.get("received_quantity") or 0) + quantity
    po.items = lines
    still_outstanding = sum(int(line["quantity"]) - int(line.get("received_quantity") or 0) for line in lines)
    po.status = "received" if still_outstanding <= 0 else "partially_received"
    po.received_at = now_utc() if po.status == "received" else None
    await db.commit()
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status, "items": lines}


@router.patch("/purchases/{purchase_id}/lines/cost", tags=["purchases"])
async def correct_purchase_line_cost(purchase_id: UUID, payload: PurchaseOrderLineCostRequest, membership: Membership = purchasing_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    """Restate what one received line actually cost.

    A cost typed wrong when the order was placed (or received) is the basis the
    margin report freezes onto a sale, so a manager has to be able to fix it.
    This updates the line snapshot, the receipt's stock movement and - for a
    serialized line - every unit still on hand, so the next sale is costed
    correctly. Units already sold keep the cost their sale was posted with:
    rewriting that would restate a completed sale.
    """
    await require_plan_feature(db, context.membership.company_id, "purchasing")
    po = (await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == purchase_id, PurchaseOrder.store_id == context.store.id).with_for_update())).scalar_one_or_none()
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
    key = (str(payload.product_id), str(payload.variant_id) if payload.variant_id else None)
    lines = [dict(line) for line in (po.items or [])]
    line = next((entry for entry in lines if _purchase_line_key(entry) == key), None)
    if line is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That line is not on this purchase order")
    if int(line.get("received_quantity") or 0) <= 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a line with received units has a cost to correct")
    product = (await db.execute(select(Product).where(Product.id == payload.product_id, Product.company_id == context.membership.company_id))).scalar_one_or_none()
    previous_cost = line.get("unit_cost")
    updated_units = 0
    sold_units = 0
    if product is not None and product.track_serials:
        serials = (await db.execute(select(ProductSerial).where(ProductSerial.purchase_order_id == po.id, ProductSerial.product_id == payload.product_id, ProductSerial.variant_id == payload.variant_id, ProductSerial.store_id == context.store.id))).scalars().all()
        sold_units = sum(1 for serial in serials if serial.status == "sold")
        for serial in serials:
            if serial.status != "sold":
                serial.cost_price = payload.unit_cost
                updated_units += 1
        if updated_units == 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Every unit on this line has been sold; its cost is already frozen in those sales")
    # Weighted-average costing reads the receipt movement, so correcting the line
    # must correct the layer it left behind or the two figures would disagree.
    movements = (await db.execute(select(StockMovement).where(StockMovement.store_id == context.store.id, StockMovement.product_id == payload.product_id, StockMovement.variant_id == payload.variant_id, StockMovement.movement_type == "purchase", StockMovement.reference_id == po.po_number))).scalars().all()
    for movement in movements:
        movement.unit_cost = payload.unit_cost
    line["unit_cost"] = str(payload.unit_cost)
    po.items = lines
    await log_audit(db, membership, context.store.id, "purchase_cost_corrected", "purchase_order", entity_id=po.id, details={"po_number": po.po_number, "product": product.name if product else line.get("product_name"), "previous_unit_cost": previous_cost, "unit_cost": str(payload.unit_cost), "units_updated": updated_units, "units_sold": sold_units}, user=context.user)
    await db.commit()
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status, "items": lines, "units_updated": updated_units, "units_sold": sold_units}


@router.get("/products/export.csv", include_in_schema=False, tags=["catalog"])
async def export_products_csv(context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)):
    products = (await db.execute(select(Product).where(Product.company_id == context.membership.company_id, Product.is_active.is_(True)).order_by(Product.name))).scalars().all()
    product_ids = [product.id for product in products]
    balances = {b.product_id: b for b in (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id))).scalars().all()}
    variants_by_product: dict[UUID, list[ProductVariant]] = {}
    variant_balances: dict[UUID, VariantInventoryBalance] = {}
    if product_ids:
        variant_rows = (await db.execute(select(ProductVariant).where(ProductVariant.product_id.in_(product_ids)).order_by(ProductVariant.position, ProductVariant.name))).scalars().all()
        variant_ids = [variant.id for variant in variant_rows]
        variant_balances = {b.variant_id: b for b in (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id.in_(variant_ids)))).scalars().all()} if variant_ids else {}
        for variant in variant_rows:
            variants_by_product.setdefault(variant.product_id, []).append(variant)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["sku", "name", "price", "cost_price", "barcode", "brand", "unit", "stock", "reorder_point", "variants"])
    for product in products:
        balance = balances.get(product.id)
        product_variants = variants_by_product.get(product.id, [])
        variants_payload = json.dumps([{"sku": variant.sku, "name": variant.name, "price": str(variant.price) if variant.price is not None else None, "on_hand": float(variant_balances.get(variant.id).on_hand) if variant_balances.get(variant.id) else 0} for variant in product_variants]) if product_variants else ""
        writer.writerow([product.sku, product.name, str(product.price), str(product.cost_price) if product.cost_price is not None else "", product.barcode or "", product.brand or "", product.unit or "each", balance.on_hand if balance else 0, (balance.reorder_point if balance else 10), variants_payload])
    return Response(content=out.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=products.csv"})


@router.post("/products/import", tags=["catalog"])
async def import_products_csv(payload: dict, context: StoreContext = Depends(get_store_context), membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    reader = csv.DictReader(io.StringIO(payload.get("csv") or ""))
    created = updated = 0
    for row in reader:
        sku = (row.get("sku") or "").strip()
        name = (row.get("name") or "").strip()
        if not sku or not name:
            continue
        price = Decimal(str(row.get("price") or "0"))
        cost_raw = (row.get("cost_price") or "").strip()
        cost_price = Decimal(cost_raw) if cost_raw else None
        barcode = (row.get("barcode") or "").strip() or None
        brand = (row.get("brand") or "").strip() or None
        unit = (row.get("unit") or "").strip()
        if unit not in PRODUCT_UNITS:
            unit = "each"
        stock = Decimal(str(row.get("stock") or 0))
        reorder = int(float(row.get("reorder_point") or 10))
        product = (await db.execute(select(Product).where(Product.company_id == context.membership.company_id, Product.sku == sku))).scalar_one_or_none()
        if product:
            product.name = name
            product.price = price
            if cost_price is not None:
                product.cost_price = cost_price
            if barcode:
                product.barcode = barcode
            if brand:
                product.brand = brand
            product.unit = unit
            updated += 1
        else:
            product = Product(company_id=context.membership.company_id, name=name, sku=sku, price=price, cost_price=cost_price, barcode=barcode, brand=brand, unit=unit)
            db.add(product)
            await db.flush()
            created += 1
        variants_raw = (row.get("variants") or "").strip()
        if variants_raw:
            try:
                variant_specs = json.loads(variants_raw)
            except ValueError:
                variant_specs = []
            for spec in variant_specs if isinstance(variant_specs, list) else []:
                variant_sku = str(spec.get("sku") or "").strip()
                if not variant_sku:
                    continue
                variant = (await db.execute(select(ProductVariant).where(ProductVariant.product_id == product.id, ProductVariant.sku == variant_sku))).scalar_one_or_none()
                raw_price = spec.get("price")
                variant_price = Decimal(str(raw_price)) if raw_price not in (None, "") else None
                variant_name = str(spec.get("name") or variant_sku).strip()
                if variant is None:
                    variant = ProductVariant(product_id=product.id, sku=variant_sku, name=variant_name, price=variant_price)
                    db.add(variant)
                    await db.flush()
                    db.add(VariantInventoryBalance(store_id=context.store.id, variant_id=variant.id, on_hand=Decimal(str(spec.get("on_hand") or 0)), reorder_point=10))
                else:
                    variant.name = variant_name
                    variant.price = variant_price
                    variant_balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == context.store.id, VariantInventoryBalance.variant_id == variant.id))).scalar_one_or_none()
                    if variant_balance is None:
                        db.add(VariantInventoryBalance(store_id=context.store.id, variant_id=variant.id, on_hand=Decimal(str(spec.get("on_hand") or 0)), reorder_point=10))
                    elif spec.get("on_hand") is not None:
                        variant_balance.on_hand = Decimal(str(spec.get("on_hand") or 0))
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == context.store.id, InventoryBalance.product_id == product.id))).scalar_one_or_none()
        if not balance:
            balance = InventoryBalance(store_id=context.store.id, product_id=product.id, on_hand=0, reorder_point=10)
            db.add(balance)
        balance.reorder_point = reorder
        if stock:
            delta = stock - balance.on_hand
            balance.on_hand = stock
            if delta:
                db.add(StockMovement(store_id=context.store.id, product_id=product.id, quantity=delta, movement_type="manual_adjustment", reason="csv_import", created_by=context.user.id))
    await db.commit()
    return {"created": created, "updated": updated}

@router.post("/notifications/send-summary", tags=["notifications"])
async def send_daily_summary_email(membership: Membership = notifications_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    owner_emails = (await db.execute(select(User.email).join(Membership, Membership.user_id == User.id).where(Membership.company_id == context.membership.company_id, Membership.status == "active", Membership.role == "owner"))).scalars().all()
    today = now_utc().date()
    subject = f"Daily summary · {context.store.name}"
    body = await daily_summary_body(db, context.store, today)
    sent_any = False
    for email in owner_emails:
        if await send_email(email, subject, html_to_text(body), html=body, purpose="notifications"):
            sent_any = True
    if not sent_any:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Could not send summary email")
    return {"ok": True, "emails": list(owner_emails)}


@router.post("/notifications/send-low-stock", tags=["notifications"])
async def send_low_stock_email(membership: Membership = notifications_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    owner_emails = (await db.execute(select(User.email).join(Membership, Membership.user_id == User.id).where(Membership.company_id == context.membership.company_id, Membership.status == "active", Membership.role == "owner"))).scalars().all()
    low = await low_stock_items(db, store_id=context.store.id)
    note = await low_stock_body(db, context.store)
    if note is None:
        subject = f"Low stock alert · {context.store.name}"
        body = transactional_email(
            heading="Low stock alert",
            preview="Nothing needs restocking right now.",
            body='<p style="margin:0;">Nothing is at or below its reorder point right now. You are all set.</p>',
            badge="Inventory",
        )
    else:
        subject, body = note
    for email in owner_emails:
        await send_email(email, subject, html_to_text(body), html=body, purpose="notifications")
    return {"ok": True, "low_stock_items": len(low), "emails": list(owner_emails)}

@router.patch("/customers/{customer_id}/points", tags=["customers"])
async def adjust_customer_points(customer_id: UUID, payload: dict, membership: Membership = loyalty_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    membership = context.membership
    await require_plan_feature(db, membership.company_id, "loyalty")
    try:
        delta = int(payload.get("delta", 0))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="delta must be an integer")
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.company_id == membership.company_id).with_for_update())).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    policy = await load_approval_policy(db, membership.company_id)
    rule = policy.rules.get("loyalty_adjust")
    amount = Decimal(abs(delta))
    gate = approval_gate(rule, amount) if policy.enabled else "allow"
    if gate == "request":
        is_approver = rule is not None and membership.role in rule.approvers
        if not (is_approver and not (policy.maker_checker and membership.role != "owner")):
            return await _pending_approval_response(db, membership, store_id=context.store.id, action="loyalty_adjust", amount=amount, payload={"customer_id": str(customer.id), "delta": delta}, user=context.user, reason=payload.get("reason"))
    result = await _apply_points_change(db, membership, customer, delta)
    if gate == "review":
        await log_audit(db, membership, context.store.id, "loyalty_adjust_reviewed", "customer", entity_id=customer.id, details={"customer": customer.name, "delta": delta, "mode": "review"}, user=context.user)
        await notify_company_managers(db, membership.company_id, context.store.id, "loyalty_adjust_review", f"Loyalty adjustment flagged: {customer.name}", f"{delta} points by {context.user.full_name}")
        await db.commit()
    return result


@router.patch("/suppliers/{supplier_id}", tags=["purchases"])
async def update_supplier(supplier_id: UUID, payload: dict, membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, membership.company_id, "purchasing")
    supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.company_id == membership.company_id))).scalar_one_or_none()
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    if "name" in payload and payload["name"] is not None:
        supplier.name = str(payload["name"]).strip()[:180] or supplier.name
    supplier.contact_name = (str(payload.get("contact_name") or "").strip()[:160]) or None if "contact_name" in payload else supplier.contact_name
    supplier.phone = (str(payload.get("phone") or "").strip()[:40]) or None if "phone" in payload else supplier.phone
    supplier.email = (str(payload.get("email") or "").strip()[:320]) or None if "email" in payload else supplier.email
    if "is_active" in payload:
        supplier.is_active = bool(payload["is_active"])
    await db.commit()
    return {"id": str(supplier.id), "name": supplier.name, "contact_name": supplier.contact_name, "phone": supplier.phone, "email": supplier.email, "is_active": supplier.is_active}


@router.delete("/suppliers/{supplier_id}", tags=["purchases"])
async def delete_supplier(supplier_id: UUID, membership: Membership = purchasing_roles, db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, membership.company_id, "purchasing")
    supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.company_id == membership.company_id))).scalar_one_or_none()
    if not supplier:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found")
    has_purchase_history = (await db.execute(select(PurchaseOrder.id).where(PurchaseOrder.supplier_id == supplier.id).limit(1))).scalar_one_or_none() is not None
    has_offers = (await db.execute(select(SupplierPrice.id).where(SupplierPrice.supplier_id == supplier.id).limit(1))).scalar_one_or_none() is not None
    has_serial_history = (await db.execute(select(ProductSerial.id).where(ProductSerial.supplier_id == supplier.id).limit(1))).scalar_one_or_none() is not None
    if has_purchase_history or has_offers or has_serial_history:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Supplier has offers or stock history; deactivate it to preserve records")
    await db.delete(supplier)
    await db.commit()
    return {"ok": True}


@router.post("/purchases/{purchase_id}/cancel", tags=["purchases"])
async def cancel_purchase(purchase_id: UUID, membership: Membership = purchasing_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "purchasing")
    po = (await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == purchase_id, PurchaseOrder.store_id == context.store.id))).scalar_one_or_none()
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
    if po.status not in ("ordered", "partially_received"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only open purchase orders can be cancelled")
    # Cancelling a part-received order closes the remainder: the units already
    # received stay in stock (and stay linked to this order), only the
    # outstanding quantity is abandoned.
    po.status = "cancelled"
    await db.commit()
    return {"id": str(po.id), "po_number": po.po_number, "status": po.status}


@router.delete("/purchases/{purchase_id}", tags=["purchases"])
async def delete_purchase(purchase_id: UUID, membership: Membership = purchasing_roles, context: StoreContext = Depends(get_store_context), db: AsyncSession = Depends(get_db)) -> dict:
    await require_plan_feature(db, context.membership.company_id, "purchasing")
    po = (await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == purchase_id, PurchaseOrder.store_id == context.store.id))).scalar_one_or_none()
    if not po:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase order not found")
    if po.status in ("received", "partially_received"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A purchase order that has stock against it cannot be deleted")
    await db.delete(po)
    await db.commit()
    return {"ok": True}

@router.get("/team/invitations", tags=["team"])
async def list_team_invitations(membership: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = (await db.execute(select(Invitation).where(Invitation.company_id == membership.company_id, Invitation.accepted_at.is_(None)).order_by(Invitation.created_at.desc()))).scalars().all()
    return [{"id": str(inv.id), "email": inv.email, "role": inv.role, "store_ids": inv.store_ids, "status": "invited", "created_at": inv.created_at.isoformat()} for inv in rows]


@router.delete("/team/invitations/{invitation_id}", tags=["team"])
async def delete_team_invitation(invitation_id: UUID, membership: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    invitation = (await db.execute(select(Invitation).where(Invitation.id == invitation_id, Invitation.company_id == membership.company_id, Invitation.accepted_at.is_(None)))).scalar_one_or_none()
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    await db.delete(invitation)
    await db.commit()
    return {"ok": True}

@router.post("/team/invitations/{invitation_id}/accept-by-owner", status_code=status.HTTP_201_CREATED, tags=["team"])
async def accept_invitation_as_owner(invitation_id: UUID, membership: Membership = team_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    invitation = (await db.execute(select(Invitation).where(Invitation.id == invitation_id, Invitation.company_id == membership.company_id, Invitation.accepted_at.is_(None)))).scalar_one_or_none()
    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")
    user = (await db.execute(select(User).where(User.email == invitation.email))).scalar_one_or_none()
    if not user:
        temp_password = f"temp-{uuid.uuid4().hex[:10]}"
        user = User(email=invitation.email, full_name=invitation.email.split("@")[0], password_hash=hash_password(temp_password), is_email_verified=True)
        db.add(user)
        await db.flush()
    existing = (await db.execute(select(Membership).where(Membership.company_id == membership.company_id, Membership.user_id == user.id))).scalar_one_or_none()
    if not existing:
        existing = Membership(company_id=membership.company_id, user_id=user.id, role=invitation.role, status="active")
        db.add(existing)
        await db.flush()
    invitation.accepted_at = now_utc()
    for store_id in invitation.store_ids or []:
        try:
            store_uuid = UUID(store_id)
        except (TypeError, ValueError):
            continue
        link = (await db.execute(select(MembershipStore).where(MembershipStore.membership_id == existing.id, MembershipStore.store_id == store_uuid))).scalar_one_or_none()
        if not link:
            db.add(MembershipStore(membership_id=existing.id, store_id=store_uuid))
    await queue_team_activity(db, membership.company_id, title="Team member added", detail=f"{user.full_name} ({user.email}) was added as {invitation.role}.")
    await db.commit()
    return {"ok": True, "email": user.email, "role": invitation.role}

@router.delete("/products/{product_id}", tags=["catalog"])
async def delete_product(product_id: UUID, membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> dict:
    product = (await db.execute(select(Product).where(Product.id == product_id, Product.company_id == membership.company_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    has_orders = (await db.execute(select(func.count(OrderItem.id)).join(Order, Order.id == OrderItem.order_id).join(Store, Store.id == Order.store_id).where(OrderItem.product_id == product_id, Store.company_id == membership.company_id))).scalar_one()
    if has_orders:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Product has order history. Deactivate it instead of deleting.")
    await db.delete(product)
    await db.commit()
    return {"ok": True}


@router.post("/workspace/sample-products/clear", response_model=SampleProductsClearRead, tags=["catalog"])
async def clear_sample_products(membership: Membership = catalog_manage_roles, db: AsyncSession = Depends(get_db)) -> SampleProductsClearRead:
    """Remove the seeded demo products from the caller's company.

    An untouched sample is deleted so it leaves the catalogue entirely. A sample
    that was used in a real sale is only deactivated, because order history
    references it and must be preserved.
    """
    samples = (await db.execute(select(Product).where(Product.company_id == membership.company_id, Product.is_sample.is_(True)))).scalars().all()
    deleted = 0
    deactivated = 0
    for product in samples:
        has_orders = (await db.execute(select(func.count(OrderItem.id)).where(OrderItem.product_id == product.id))).scalar_one()
        if has_orders:
            if product.is_active:
                product.is_active = False
                deactivated += 1
        else:
            await db.delete(product)
            deleted += 1
    await db.commit()
    return SampleProductsClearRead(deleted=deleted, deactivated=deactivated)


@router.delete("/customers/{customer_id}", tags=["customers"])
async def delete_customer(customer_id: UUID, membership: Membership = customer_roles, db: AsyncSession = Depends(get_db)) -> dict:
    customer = (await db.execute(select(Customer).where(Customer.id == customer_id, Customer.company_id == membership.company_id))).scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    has_orders = (await db.execute(select(func.count(Order.id)).join(Store, Store.id == Order.store_id).where(Order.customer_id == customer_id, Store.company_id == membership.company_id))).scalar_one()
    if has_orders:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Customer has order history. You can deactivate instead.")
    await db.delete(customer)
    await db.commit()
    return {"ok": True}


def _unsubscribe_page(message: str, *, ok: bool) -> str:
    tone = "#2f7d32" if ok else "#c2564b"
    return (
        "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
        "<title>Chmaba email preferences</title></head>"
        "<body style=\"margin:0;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;"
        "background:#fafafd;color:#202128;display:flex;min-height:100vh;align-items:center;justify-content:center\">"
        "<main style=\"max-width:440px;padding:32px;text-align:center\">"
        "<p style=\"font-size:11px;font-weight:700;letter-spacing:.15em;text-transform:uppercase;color:#92939d;margin:0\">Chmaba</p>"
        f"<h1 style=\"font-size:20px;margin:12px 0 8px\">Email preferences</h1>"
        f"<p style=\"color:{tone};font-weight:600\">{message}</p>"
        "<p style=\"color:#92939d;font-size:12px;margin-top:16px\">You can keep using Chmaba as normal.</p>"
        "</main></body></html>"
    )


@router.get("/email/unsubscribe", tags=["email"], response_class=HTMLResponse)
@router.post("/email/unsubscribe", tags=["email"], response_class=HTMLResponse)
async def unsubscribe_from_email(token: str = Query(default=""), db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """One-click opt-out target for mailing ``List-Unsubscribe`` links.

    Public and idempotent: a valid token adds the address to the suppression
    list so no further onboarding mail is sent, and returns a small page. An
    invalid token is reported without ever touching the database.
    """
    email = mailing_service.read_unsubscribe_token(token) if token else None
    if email is None:
        return HTMLResponse(_unsubscribe_page("That unsubscribe link is not valid or has expired.", ok=False), status_code=status.HTTP_400_BAD_REQUEST)
    await mailing_service.suppress(db, email, reason="unsubscribed")
    return HTMLResponse(_unsubscribe_page("You will no longer receive onboarding emails from Chmaba.", ok=True))


@router.post("/webhooks/resend", tags=["webhooks"])
async def resend_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict:
    """Receive Resend delivery events. Public but signature-verified.

    Hard bounces and spam complaints suppress the address so it is never mailed
    again; other events are acknowledged and ignored.
    """
    payload = await request.body()
    settings_map = await mail_service.load_mail_settings(db)
    secret = (settings_map.get("resend_webhook_secret") or "").strip()
    if not secret:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Resend webhooks are not configured")
    if not mail_events.verify_svix_signature(
        secret=secret,
        payload=payload,
        svix_id=request.headers.get("svix-id"),
        svix_timestamp=request.headers.get("svix-timestamp"),
        svix_signature=request.headers.get("svix-signature"),
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")
    try:
        body = json.loads(payload or b"{}")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload")
    event_type = str(body.get("type") or "")
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    return await mail_events.apply_resend_event(db, event_type, data)


# ---------------------------------------------------------------------------
# Storefront chat
# ---------------------------------------------------------------------------
#
# One conversation per visitor per store. A guest proves ownership of the thread
# with an unguessable ``X-Chat-Token``; a signed-in shopper is recognised by
# their bearer token instead, and the two can coexist on the same endpoints. The
# seller side is store-scoped and never sees the visitor token.
#
# Realtime delivery is ``GET .../stream``: a cursor (``after_seq``) over the
# message identity column, polled inside the stream. That keeps the API a single
# process with no broker, and it means a reconnecting client misses nothing -
# whatever arrived while it was away is simply the next batch.

CHAT_STREAM_POLL_SECONDS = 1.5
CHAT_STREAM_MAX_SECONDS = 900
CHAT_THREAD_PAGE = 200
CHAT_QUICK_EMOJI = ["??", "??", "??", "??", "??", "??"]


async def _public_chat_store(db: AsyncSession, company_slug: str, store_slug: str) -> Store:
    store = await _resolve_public_store_by_slug(db, company_slug, store_slug)
    if store is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This store page is not available")
    if not bool(dict(store.preferences or {}).get("chat_enabled", True)):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat is not available for this store")
    return store


async def _customer_chat_conversation(
    db: AsyncSession,
    store: Store,
    *,
    chat_token: str | None,
    shopper: ShopperAccount | None,
    required: bool = False,
) -> StoreChatConversation | None:
    """The thread a customer request belongs to, or ``None`` for a new visitor.

    A token that names a conversation belonging to somebody else is refused rather
    than silently ignored, so a leaked token cannot be walked over into a new
    thread.
    """
    if chat_token:
        conversation = (
            await db.execute(
                select(StoreChatConversation).where(
                    StoreChatConversation.visitor_token == chat_token,
                    StoreChatConversation.store_id == store.id,
                )
            )
        ).scalar_one_or_none()
        if conversation is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This conversation is no longer available")
        if conversation.shopper_id and (shopper is None or conversation.shopper_id != shopper.id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This conversation is no longer available")
        return conversation
    if shopper is not None:
        return (
            await db.execute(
                select(StoreChatConversation)
                .where(StoreChatConversation.store_id == store.id, StoreChatConversation.shopper_id == shopper.id)
                .order_by(StoreChatConversation.last_message_at.desc().nulls_last(), StoreChatConversation.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    if required:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No conversation yet")
    return None


async def _chat_reply_target(
    db: AsyncSession,
    conversation: StoreChatConversation,
    message_id: UUID | None,
) -> StoreChatMessage | None:
    """The message a send is quoting, if any. It must be in this conversation."""
    if message_id is None:
        return None
    message = await db.get(StoreChatMessage, message_id)
    if message is None or message.conversation_id != conversation.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That message is not in this conversation")
    return message


def _chat_attachment_fields(payload: StoreChatSendRequest) -> dict:
    """Validate a send payload and return the attachment columns to store.

    A text message carries ``body``; every other kind carries exactly one
    attachment whose URL must point inside the platform media tree, so a caller
    cannot plant a link to somewhere else.
    """
    if payload.kind == "text":
        if not (payload.body or "").strip():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Write a message first")
        return {}
    if payload.kind == "order":
        if payload.order_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick an order to send")
        # The order is verified against the store by the caller.
        return {"order_id": payload.order_id}
    if payload.kind == "product":
        if payload.product_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Pick a product to send")
        # The product is verified against the company by the caller.
        return {"product_id": payload.product_id}
    if not payload.attachment_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="An attachment is required")
    if not payload.attachment_url.startswith(f"{settings.media_url_prefix}/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported attachment")
    return {
        "attachment_url": payload.attachment_url,
        "attachment_name": payload.attachment_name,
        "attachment_content_type": payload.attachment_content_type,
        "attachment_byte_size": payload.attachment_byte_size,
        "attachment_duration_ms": payload.attachment_duration_ms,
    }


async def _chat_order_number(db: AsyncSession, store_id: UUID, payload: StoreChatSendRequest) -> str | None:
    """The order number for an order card, refusing an order that is not this store's."""
    if payload.kind != "order":
        return None
    order = await db.scalar(select(Order).where(Order.id == payload.order_id, Order.store_id == store_id))
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order.order_number


async def _chat_product_name(db: AsyncSession, company_id: UUID, payload: StoreChatSendRequest) -> str | None:
    """The product name for a product card, refusing a product of another company."""
    if payload.kind != "product":
        return None
    product = await db.scalar(select(Product).where(Product.id == payload.product_id, Product.company_id == company_id))
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product.name


async def _chat_thread_messages(
    db: AsyncSession,
    conversation_id: UUID,
    limit: int = CHAT_THREAD_PAGE,
    before_seq: int | None = None,
) -> list[StoreChatMessage]:
    query = select(StoreChatMessage).where(StoreChatMessage.conversation_id == conversation_id)
    if before_seq is not None:
        # Scrollback: the page of messages immediately older than the cursor.
        query = query.where(StoreChatMessage.seq < before_seq)
    rows = (
        await db.execute(query.order_by(StoreChatMessage.seq.desc()).limit(limit))
    ).scalars().all()
    return list(reversed(list(rows)))


async def _chat_message_stream(
    *,
    after_seq: int,
    conversation_id: UUID | None = None,
    store_id: UUID | None = None,
    viewer_side: str = "customer",
):
    """Server-sent events over a message cursor.

    Each poll opens its own short-lived session so a held-open stream never
    occupies a connection from the request pool. An idle stream sends a heartbeat
    every poll, which is what stops an intermediary from closing it.
    """
    from app.db import SessionLocal

    cursor = max(after_seq, 0)
    if cursor == 0:
        # ``after_seq=0`` means "from now", not "replay everything". Both clients
        # load history over REST first, and replaying a store's whole chat history
        # here made every inbox open arrive as a burst of "unread" messages (and is
        # slow for a busy store). A caller that wants history uses the thread read,
        # then streams from its newest ``seq``.
        async with SessionLocal() as db:
            scope = select(func.max(StoreChatMessage.seq))
            if conversation_id is not None:
                scope = scope.where(StoreChatMessage.conversation_id == conversation_id)
            else:
                scope = scope.join(
                    StoreChatConversation, StoreChatConversation.id == StoreChatMessage.conversation_id
                ).where(StoreChatConversation.store_id == store_id)
            cursor = await db.scalar(scope) or 0
    deadline = time.monotonic() + CHAT_STREAM_MAX_SECONDS
    yield ": connected\n\n"
    while True:
        rows: list[StoreChatMessage] = []
        async with SessionLocal() as db:
            query = (
                select(StoreChatMessage)
                .where(StoreChatMessage.seq > cursor)
                .order_by(StoreChatMessage.seq.asc())
                .limit(50)
            )
            if conversation_id is not None:
                query = query.where(StoreChatMessage.conversation_id == conversation_id)
            else:
                query = query.join(
                    StoreChatConversation, StoreChatConversation.id == StoreChatMessage.conversation_id
                ).where(StoreChatConversation.store_id == store_id)
            rows = list((await db.execute(query)).scalars().all())
            if rows:
                cursor = rows[-1].seq
                reads = await store_chat_service.message_reads(db, rows, viewer_side)
                for message, read in zip(rows, reads):
                    payload = {"conversation_id": str(message.conversation_id), "message": read.model_dump(mode="json")}
                    yield f"id: {read.seq}\nevent: message\ndata: {json.dumps(payload)}\n\n"
        if time.monotonic() >= deadline:
            # Ask the client to reconnect with its cursor rather than proxy-drop it.
            yield "event: reconnect\ndata: {}\n\n"
            return
        if not rows:
            yield f"event: heartbeat\ndata: {json.dumps({'seq': cursor})}\n\n"
        await asyncio.sleep(CHAT_STREAM_POLL_SECONDS)


def _chat_stream_response(generator) -> StreamingResponse:
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


async def _chat_session_read(db: AsyncSession, conversation: StoreChatConversation) -> StoreChatSessionRead:
    """The widget's resume payload: the thread, its recent messages and unread count."""
    # Fetching the thread is what "delivered" means for the other side.
    conversation.customer_delivered_at = utcnow()
    await db.commit()
    summary = (await store_chat_service.conversation_summaries(db, [conversation], "customer"))[0]
    messages = await _chat_thread_messages(db, conversation.id)
    has_more = False
    if len(messages) >= CHAT_THREAD_PAGE:
        has_more = bool(
            await db.scalar(
                select(StoreChatMessage.id)
                .where(StoreChatMessage.conversation_id == conversation.id, StoreChatMessage.seq < messages[0].seq)
                .limit(1)
            )
        )
    return StoreChatSessionRead(
        conversation=summary,
        visitor_token=conversation.visitor_token,
        guest_name=conversation.guest_name,
        unread_count=conversation.customer_unread_count or 0,
        messages=await store_chat_service.message_reads(db, messages, "customer"),
        has_more=has_more,
    )


@router.get("/public/store/{company_slug}/{store_slug}/chat/session", response_model=StoreChatSessionRead, tags=["public"])
async def public_chat_session(
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatSessionRead:
    """Resume the widget on load: the thread plus its recent messages."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper)
    if conversation is None:
        return StoreChatSessionRead()
    return await _chat_session_read(db, conversation)


@router.post(
    "/public/store/{company_slug}/{store_slug}/chat/claim",
    response_model=StoreChatSessionRead,
    tags=["public"],
)
async def public_chat_claim(
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatSessionRead:
    """Make the visitor's existing thread the signed-in shopper's own.

    Sending a message already does this; claiming lets the account page adopt the
    thread the moment the shopper signs in, before they type anything. The guest
    name/phone are kept when the account has nothing better, so the seller still
    knows who they are talking to.
    """
    if shopper is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to keep this conversation")
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper)
    if conversation is None:
        return StoreChatSessionRead()
    if conversation.shopper_id is None:
        conversation.shopper_id = shopper.id
        conversation.guest_name = conversation.guest_name or shopper.full_name
        conversation.guest_email = conversation.guest_email or shopper.email
        conversation.guest_phone = conversation.guest_phone or shopper.phone
    return await _chat_session_read(db, conversation)


@router.post(
    "/public/store/{company_slug}/{store_slug}/chat/messages",
    response_model=StoreChatSendRead,
    status_code=status.HTTP_201_CREATED,
    tags=["public"],
)
async def public_chat_send(
    payload: StoreChatSendRequest,
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatSendRead:
    """Send a customer message, opening the thread on the first one."""
    store = await _public_chat_store(db, company_slug, store_slug)
    attachment = _chat_attachment_fields(payload)
    order_number = await _chat_order_number(db, store.id, payload)
    product_name = await _chat_product_name(db, store.company_id, payload)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper)
    if conversation is None:
        # A guest must leave a way to be reached: the store cannot reply otherwise.
        # A signed-in shopper already has an account, so this is only for guests.
        if shopper is None and not ((payload.name or "").strip() and (payload.phone or "").strip()):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please share your name and phone number so the store can get back to you",
            )
        conversation = StoreChatConversation(
            company_id=store.company_id,
            store_id=store.id,
            shopper_id=shopper.id if shopper else None,
            visitor_token=secrets.token_urlsafe(32),
            guest_name=((payload.name or "").strip() or (shopper.full_name if shopper else None)),
            guest_email=((payload.email or "").strip() or (shopper.email if shopper else None)),
            guest_phone=((payload.phone or "").strip() or (shopper.phone if shopper else None)),
        )
        db.add(conversation)
        await db.flush()
    elif shopper is not None and conversation.shopper_id is None:
        # A guest who signs in keeps their thread; ownership moves with them.
        conversation.shopper_id = shopper.id
        conversation.guest_name = conversation.guest_name or shopper.full_name
        conversation.guest_email = conversation.guest_email or shopper.email
    # Sending a message means the customer is in the thread and has read the store's.
    conversation.customer_read_at = utcnow()
    conversation.customer_delivered_at = utcnow()
    first_unread = (conversation.seller_unread_count or 0) == 0
    reply_to = await _chat_reply_target(db, conversation, payload.reply_to_message_id)
    message = await store_chat_service.append_message(
        db,
        conversation,
        sender_type="customer",
        kind=payload.kind,
        body=payload.body,
        order_number=order_number,
        product_name=product_name,
        sender_shopper_id=shopper.id if shopper else None,
        reply_to_message_id=reply_to.id if reply_to else None,
        **attachment,
    )
    if first_unread:
        await store_chat_service.notify_sellers(
            db,
            conversation,
            store_chat_service.display_name(conversation, shopper),
            store_chat_service.preview(payload.kind, payload.body, payload.attachment_name, order_number, product_name),
        )
    await db.commit()
    summary = (await store_chat_service.conversation_summaries(db, [conversation], "customer"))[0]
    reads = await store_chat_service.message_reads(db, [message], "customer")
    return StoreChatSendRead(conversation=summary, message=reads[0], visitor_token=conversation.visitor_token)


@router.get(
    "/public/store/{company_slug}/{store_slug}/chat/messages",
    response_model=list[StoreChatMessageRead],
    tags=["public"],
)
async def public_chat_messages(
    company_slug: str,
    store_slug: str,
    after_seq: int = Query(default=0, ge=0),
    before_seq: int | None = Query(default=None, ge=0),
    limit: int = Query(default=100, ge=1, le=CHAT_THREAD_PAGE),
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> list[StoreChatMessageRead]:
    """Messages after a cursor (polling), or older than one (scrollback)."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    conversation.customer_delivered_at = utcnow()
    await db.commit()
    if before_seq is not None:
        # Scrollback: the page immediately older than the cursor, oldest first.
        older = (
            await db.execute(
                select(StoreChatMessage)
                .where(StoreChatMessage.conversation_id == conversation.id, StoreChatMessage.seq < before_seq)
                .order_by(StoreChatMessage.seq.desc())
                .limit(limit)
            )
        ).scalars().all()
        return await store_chat_service.message_reads(db, list(reversed(list(older))), "customer")
    rows = (
        await db.execute(
            select(StoreChatMessage)
            .where(StoreChatMessage.conversation_id == conversation.id, StoreChatMessage.seq > after_seq)
            .order_by(StoreChatMessage.seq.asc())
            .limit(limit)
        )
    ).scalars().all()
    return await store_chat_service.message_reads(db, list(rows), "customer")


@router.post("/public/store/{company_slug}/{store_slug}/chat/read", response_model=StoreChatUnreadRead, tags=["public"])
async def public_chat_read(
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatUnreadRead:
    """Clear the customer's unread badge for this thread."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    conversation.customer_unread_count = 0
    conversation.customer_read_at = utcnow()
    conversation.customer_delivered_at = utcnow()
    await db.commit()
    return StoreChatUnreadRead(unread=0)


@router.post("/public/store/{company_slug}/{store_slug}/chat/typing", response_model=StoreChatTypingRead, tags=["public"])
async def public_chat_typing(
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatTypingRead:
    """Record that the customer is typing, and report whether the store is."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    store_chat_service.mark_typing(conversation.id, "customer")
    return StoreChatTypingRead(typing=store_chat_service.is_typing(conversation.id, "seller"))


@router.get("/public/store/{company_slug}/{store_slug}/chat/typing", response_model=StoreChatTypingRead, tags=["public"])
async def public_chat_typing_state(
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatTypingRead:
    """Whether the store is typing right now."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    return StoreChatTypingRead(typing=store_chat_service.is_typing(conversation.id, "seller"))


@router.post(
    "/public/store/{company_slug}/{store_slug}/chat/upload",
    response_model=StoreChatUploadRead,
    status_code=status.HTTP_201_CREATED,
    tags=["public"],
)
async def public_chat_upload(
    company_slug: str,
    store_slug: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> StoreChatUploadRead:
    """Store an image, voice clip or document and return its URL.

    The bytes are content-addressed and unguessable, and nothing is attached to a
    thread until a message references the URL, so an abandoned draft leaves no
    trace beyond the file itself.
    """
    store = await _public_chat_store(db, company_slug, store_slug)
    suffix, content, kind = await read_chat_upload(file)
    url = store_image(content, suffix, store.company_id)
    return StoreChatUploadRead(
        url=url,
        kind=kind,
        content_type=file.content_type,
        byte_size=len(content),
        original_filename=file.filename,
    )


@router.get("/public/store/{company_slug}/{store_slug}/chat/stream", tags=["public"])
async def public_chat_stream(
    company_slug: str,
    store_slug: str,
    after_seq: int = Query(default=0, ge=0),
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Server-sent events for a customer thread."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    return _chat_stream_response(
        _chat_message_stream(after_seq=after_seq, conversation_id=conversation.id, viewer_side="customer")
    )


@router.post(
    "/public/store/{company_slug}/{store_slug}/chat/messages/{message_id}/reactions",
    response_model=StoreChatMessageRead,
    tags=["public"],
)
async def public_chat_react(
    message_id: UUID,
    payload: StoreChatReactionRequest,
    company_slug: str,
    store_slug: str,
    chat_token: str | None = Header(default=None, alias="X-Chat-Token"),
    shopper: ShopperAccount | None = Depends(get_optional_shopper),
    db: AsyncSession = Depends(get_db),
) -> StoreChatMessageRead:
    """Toggle the customer's reaction to one message."""
    store = await _public_chat_store(db, company_slug, store_slug)
    conversation = await _customer_chat_conversation(db, store, chat_token=chat_token, shopper=shopper, required=True)
    message = (
        await db.execute(
            select(StoreChatMessage).where(StoreChatMessage.id == message_id, StoreChatMessage.conversation_id == conversation.id)
        )
    ).scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    existing = (
        await db.execute(
            select(StoreChatReaction).where(
                StoreChatReaction.message_id == message.id,
                StoreChatReaction.reactor_type == "customer",
                StoreChatReaction.emoji == payload.emoji,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
    else:
        db.add(
            StoreChatReaction(
                message_id=message.id,
                reactor_type="customer",
                reactor_shopper_id=shopper.id if shopper else None,
                emoji=payload.emoji,
            )
        )
    await db.commit()
    return (await store_chat_service.message_reads(db, [message], "customer"))[0]


@router.get(
    "/public/auth/chat/conversations",
    response_model=list[StoreChatConversationSummary],
    tags=["public"],
)
async def shopper_chat_conversations(
    shopper: ShopperAccount = Depends(get_current_shopper),
    db: AsyncSession = Depends(get_db),
) -> list[StoreChatConversationSummary]:
    """Every store conversation a signed-in customer has had, newest activity first."""
    conversations = (
        await db.execute(
            select(StoreChatConversation)
            .where(StoreChatConversation.shopper_id == shopper.id)
            .order_by(StoreChatConversation.last_message_at.desc().nulls_last(), StoreChatConversation.created_at.desc())
            .limit(50)
        )
    ).scalars().all()
    return await store_chat_service.conversation_summaries(db, list(conversations), "customer")


# --- Seller inbox ----------------------------------------------------------


@router.get("/store-chat/conversations", response_model=list[StoreChatConversationSummary], tags=["store-chat"])
async def list_store_chat_conversations(
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
    state: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[StoreChatConversationSummary]:
    """The store's inbox: one row per customer thread, newest first."""
    # Lazy idle sweep: a thread nobody has touched for days closes itself, so the
    # "Open" list means something. Idempotent, so it rides on the list read.
    closed = await store_chat_service.close_idle_conversations(db, context.store.id)
    if closed:
        await db.commit()
    query = (
        select(StoreChatConversation)
        .outerjoin(ShopperAccount, ShopperAccount.id == StoreChatConversation.shopper_id)
        .where(StoreChatConversation.store_id == context.store.id)
    )
    if state in {"open", "closed"}:
        query = query.where(StoreChatConversation.status == state)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.where(
            or_(
                StoreChatConversation.guest_name.ilike(needle),
                StoreChatConversation.seller_label.ilike(needle),
                StoreChatConversation.guest_email.ilike(needle),
                StoreChatConversation.guest_phone.ilike(needle),
                StoreChatConversation.last_message_preview.ilike(needle),
                ShopperAccount.full_name.ilike(needle),
                ShopperAccount.email.ilike(needle),
            )
        )
    query = query.order_by(StoreChatConversation.last_message_at.desc().nulls_last(), StoreChatConversation.created_at.desc()).limit(limit).offset(offset)
    conversations = (await db.execute(query)).scalars().all()
    return await store_chat_service.conversation_summaries(db, list(conversations), "seller")


@router.get("/store-chat/unread-count", response_model=StoreChatUnreadRead, tags=["store-chat"])
async def store_chat_unread_count(
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatUnreadRead:
    """Unread customer messages for the store, for the sidebar badge."""
    total = await db.scalar(
        select(func.coalesce(func.sum(StoreChatConversation.seller_unread_count), 0)).where(
            StoreChatConversation.store_id == context.store.id,
            StoreChatConversation.seller_unread_count > 0,
        )
    )
    return StoreChatUnreadRead(unread=int(total or 0))


@router.get("/store-chat/analytics", response_model=StoreChatAnalyticsRead, tags=["store-chat"])
async def store_chat_analytics(
    days: int = Query(default=30, ge=1, le=365),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatAnalyticsRead:
    """Conversation volume and first-reply speed for the last N days."""
    return StoreChatAnalyticsRead(**await store_chat_service.conversation_analytics(db, context.store.id, days=days))


@router.get("/store-chat/export", tags=["store-chat"])
async def store_chat_export(
    days: int = Query(default=90, ge=1, le=3650),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """A CSV of the store's conversations and messages, for record-keeping.

    Chat holds customer-identifying content, so this is the way to take it out.
    Nothing is deleted automatically; retention is a policy the store decides.
    """
    rows = await store_chat_service.export_rows(db, context.store.id, days=days)
    fields = [
        "conversation_id",
        "customer",
        "status",
        "conversation_started",
        "seq",
        "sender",
        "sent_at",
        "kind",
        "body",
        "attachment",
        "order_number",
        "product_name",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="store-chat-export.csv"'},
    )


async def _clear_chat_notifications(db: AsyncSession, conversation_id: UUID, user_id: UUID) -> None:
    """Mark this user's notifications for a thread read, so the bell matches the inbox."""
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == user_id,
            Notification.conversation_id == conversation_id,
            Notification.is_read.is_(False),
        )
        .values(is_read=True)
    )


async def _seller_conversation(db: AsyncSession, context: StoreContext, conversation_id: UUID) -> StoreChatConversation:
    conversation = (
        await db.execute(
            select(StoreChatConversation).where(
                StoreChatConversation.id == conversation_id,
                StoreChatConversation.store_id == context.store.id,
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


@router.get("/store-chat/conversations/{conversation_id}", response_model=StoreChatThreadRead, tags=["store-chat"])
async def store_chat_thread(
    conversation_id: UUID,
    before_seq: int | None = Query(default=None, ge=0),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatThreadRead:
    """Open a thread. Opening the live view is what clears the store's unread badge."""
    conversation = await _seller_conversation(db, context, conversation_id)
    if before_seq is None:
        # A scrollback page must not silently mark new messages read.
        conversation.seller_unread_count = 0
        conversation.seller_read_at = utcnow()
        conversation.seller_delivered_at = utcnow()
        await _clear_chat_notifications(db, conversation.id, context.user.id)
        await db.commit()
    summary = (await store_chat_service.conversation_summaries(db, [conversation], "seller"))[0]
    messages = await _chat_thread_messages(db, conversation.id, before_seq=before_seq)
    has_more = False
    if len(messages) >= CHAT_THREAD_PAGE:
        has_more = bool(
            await db.scalar(
                select(StoreChatMessage.id)
                .where(StoreChatMessage.conversation_id == conversation.id, StoreChatMessage.seq < messages[0].seq)
                .limit(1)
            )
        )
    return StoreChatThreadRead(
        **summary.model_dump(),
        messages=await store_chat_service.message_reads(db, messages, "seller"),
        orders=await store_chat_service.conversation_orders(db, conversation.id),
        media=await store_chat_service.conversation_media(db, conversation.id),
        links=await store_chat_service.conversation_links(db, conversation.id),
        has_more=has_more,
        internal_notes=conversation.internal_notes,
    )


@router.post(
    "/store-chat/conversations/{conversation_id}/messages",
    response_model=StoreChatSendRead,
    status_code=status.HTTP_201_CREATED,
    tags=["store-chat"],
)
async def store_chat_reply(
    conversation_id: UUID,
    payload: StoreChatSendRequest,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatSendRead:
    """Reply to a customer from the inbox."""
    conversation = await _seller_conversation(db, context, conversation_id)
    # Replying means it was seen: clear the bell for this thread.
    await _clear_chat_notifications(db, conversation.id, context.user.id)
    conversation.seller_read_at = utcnow()
    conversation.seller_delivered_at = utcnow()
    attachment = _chat_attachment_fields(payload)
    order_number = await _chat_order_number(db, context.store.id, payload)
    product_name = await _chat_product_name(db, context.store.company_id, payload)
    reply_to = await _chat_reply_target(db, conversation, payload.reply_to_message_id)
    message = await store_chat_service.append_message(
        db,
        conversation,
        sender_type="seller",
        kind=payload.kind,
        body=payload.body,
        order_number=order_number,
        product_name=product_name,
        sender_user_id=context.user.id,
        reply_to_message_id=reply_to.id if reply_to else None,
        **attachment,
    )
    # Tell the customer, if they left an address, that there is a reply.
    await store_chat_service.notify_customer_of_reply(
        db, conversation, store_chat_service.preview(payload.kind, payload.body, payload.attachment_name, order_number, product_name)
    )
    await db.commit()
    summary = (await store_chat_service.conversation_summaries(db, [conversation], "seller"))[0]
    reads = await store_chat_service.message_reads(db, [message], "seller")
    return StoreChatSendRead(conversation=summary, message=reads[0])


@router.post("/store-chat/conversations/{conversation_id}/read", response_model=StoreChatUnreadRead, tags=["store-chat"])
async def store_chat_mark_read(
    conversation_id: UUID,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatUnreadRead:
    conversation = await _seller_conversation(db, context, conversation_id)
    conversation.seller_unread_count = 0
    conversation.seller_read_at = utcnow()
    conversation.seller_delivered_at = utcnow()
    await _clear_chat_notifications(db, conversation.id, context.user.id)
    await db.commit()
    return StoreChatUnreadRead(unread=0)


@router.post("/store-chat/conversations/{conversation_id}/typing", response_model=StoreChatTypingRead, tags=["store-chat"])
async def store_chat_typing(
    conversation_id: UUID,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatTypingRead:
    """Record that the seller is typing, and report whether the customer is."""
    conversation = await _seller_conversation(db, context, conversation_id)
    store_chat_service.mark_typing(conversation.id, "seller")
    return StoreChatTypingRead(typing=store_chat_service.is_typing(conversation.id, "customer"))


@router.get("/store-chat/conversations/{conversation_id}/typing", response_model=StoreChatTypingRead, tags=["store-chat"])
async def store_chat_typing_state(
    conversation_id: UUID,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatTypingRead:
    """Whether the customer is typing right now."""
    conversation = await _seller_conversation(db, context, conversation_id)
    return StoreChatTypingRead(typing=store_chat_service.is_typing(conversation.id, "customer"))


@router.patch(
    "/store-chat/conversations/{conversation_id}",
    response_model=StoreChatConversationSummary,
    tags=["store-chat"],
)
async def store_chat_update(
    conversation_id: UUID,
    payload: StoreChatConversationUpdateRequest,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatConversationSummary:
    """Update a thread: close/reopen it, name it, claim it, or note on it."""
    conversation = await _seller_conversation(db, context, conversation_id)
    provided = payload.model_fields_set
    if payload.status is not None:
        conversation.status = payload.status
    if payload.seller_label is not None:
        # An empty label clears it rather than storing whitespace.
        conversation.seller_label = payload.seller_label.strip() or None
    if "assigned_user_id" in provided:
        if payload.assigned_user_id is None:
            conversation.assigned_user_id = None
        else:
            # Only someone who can see this store's inbox may be assigned to it.
            store_scope = select(MembershipStore.membership_id).where(
                MembershipStore.membership_id == Membership.id, MembershipStore.store_id == context.store.id
            ).exists()
            allowed = (
                await db.execute(
                    select(Membership.id).where(
                        Membership.user_id == payload.assigned_user_id,
                        Membership.company_id == context.store.company_id,
                        Membership.status == "active",
                        or_(Membership.role == "owner", store_scope),
                    )
                )
            ).scalar_one_or_none()
            if allowed is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="That person cannot be assigned to this store",
                )
            conversation.assigned_user_id = payload.assigned_user_id
    if "internal_notes" in provided:
        conversation.internal_notes = (payload.internal_notes or "").strip() or None
    await db.commit()
    return (await store_chat_service.conversation_summaries(db, [conversation], "seller"))[0]


@router.post(
    "/store-chat/conversations/{conversation_id}/upload",
    response_model=StoreChatUploadRead,
    status_code=status.HTTP_201_CREATED,
    tags=["store-chat"],
)
async def store_chat_upload(
    conversation_id: UUID,
    file: UploadFile = File(...),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatUploadRead:
    await _seller_conversation(db, context, conversation_id)
    suffix, content, kind = await read_chat_upload(file)
    url = store_image(content, suffix, context.store.company_id)
    return StoreChatUploadRead(
        url=url,
        kind=kind,
        content_type=file.content_type,
        byte_size=len(content),
        original_filename=file.filename,
    )


@router.post(
    "/store-chat/conversations/{conversation_id}/messages/{message_id}/reactions",
    response_model=StoreChatMessageRead,
    tags=["store-chat"],
)
async def store_chat_react(
    conversation_id: UUID,
    message_id: UUID,
    payload: StoreChatReactionRequest,
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StoreChatMessageRead:
    conversation = await _seller_conversation(db, context, conversation_id)
    message = (
        await db.execute(
            select(StoreChatMessage).where(StoreChatMessage.id == message_id, StoreChatMessage.conversation_id == conversation.id)
        )
    ).scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    existing = (
        await db.execute(
            select(StoreChatReaction).where(
                StoreChatReaction.message_id == message.id,
                StoreChatReaction.reactor_type == "seller",
                StoreChatReaction.emoji == payload.emoji,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
    else:
        db.add(
            StoreChatReaction(
                message_id=message.id,
                reactor_type="seller",
                reactor_user_id=context.user.id,
                emoji=payload.emoji,
            )
        )
    await db.commit()
    return (await store_chat_service.message_reads(db, [message], "seller"))[0]


@router.get("/store-chat/stream", tags=["store-chat"])
async def store_chat_stream(
    after_seq: int = Query(default=0, ge=0),
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Server-sent events for every thread in the store."""
    return _chat_stream_response(_chat_message_stream(after_seq=after_seq, store_id=context.store.id, viewer_side="seller"))


# --- Canned replies --------------------------------------------------------

MAX_CANNED_REPLIES = 50


async def _canned_reply(db: AsyncSession, context: StoreContext, reply_id: UUID) -> StoreChatCannedReply:
    reply = (
        await db.execute(
            select(StoreChatCannedReply).where(
                StoreChatCannedReply.id == reply_id,
                StoreChatCannedReply.store_id == context.store.id,
            )
        )
    ).scalar_one_or_none()
    if reply is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quick reply not found")
    return reply


@router.get("/store-chat/canned-replies", response_model=list[StoreChatCannedReplyRead], tags=["store-chat"])
async def list_canned_replies(
    context: StoreContext = Depends(get_store_context_read),
    db: AsyncSession = Depends(get_db),
) -> list[StoreChatCannedReplyRead]:
    """The store's saved replies, in the order they were added."""
    rows = (
        await db.execute(
            select(StoreChatCannedReply)
            .where(StoreChatCannedReply.store_id == context.store.id)
            .order_by(StoreChatCannedReply.position, StoreChatCannedReply.created_at)
        )
    ).scalars().all()
    return [StoreChatCannedReplyRead.model_validate(row) for row in rows]


@router.post(
    "/store-chat/canned-replies",
    response_model=StoreChatCannedReplyRead,
    status_code=status.HTTP_201_CREATED,
    tags=["store-chat"],
)
async def create_canned_reply(
    payload: StoreChatCannedReplyWrite,
    context: StoreContext = Depends(get_store_context),
    db: AsyncSession = Depends(get_db),
) -> StoreChatCannedReplyRead:
    label, body = payload.label.strip(), payload.body.strip()
    if not label or not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A quick reply needs a label and a message")
    count = await db.scalar(select(func.count(StoreChatCannedReply.id)).where(StoreChatCannedReply.store_id == context.store.id))
    if (count or 0) >= MAX_CANNED_REPLIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can save up to {MAX_CANNED_REPLIES} quick replies",
        )
    reply = StoreChatCannedReply(
        company_id=context.store.company_id,
        store_id=context.store.id,
        label=label,
        body=body,
        position=count or 0,
    )
    db.add(reply)
    await db.commit()
    await db.refresh(reply)
    return StoreChatCannedReplyRead.model_validate(reply)


@router.patch("/store-chat/canned-replies/{reply_id}", response_model=StoreChatCannedReplyRead, tags=["store-chat"])
async def update_canned_reply(
    reply_id: UUID,
    payload: StoreChatCannedReplyWrite,
    context: StoreContext = Depends(get_store_context),
    db: AsyncSession = Depends(get_db),
) -> StoreChatCannedReplyRead:
    label, body = payload.label.strip(), payload.body.strip()
    if not label or not body:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A quick reply needs a label and a message")
    reply = await _canned_reply(db, context, reply_id)
    reply.label = label
    reply.body = body
    await db.commit()
    await db.refresh(reply)
    return StoreChatCannedReplyRead.model_validate(reply)


@router.delete("/store-chat/canned-replies/{reply_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["store-chat"])
async def delete_canned_reply(
    reply_id: UUID,
    context: StoreContext = Depends(get_store_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    reply = await _canned_reply(db, context, reply_id)
    await db.delete(reply)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _budget_month(store: Store, month: str | None) -> tuple[str, date, date]:
    """The first and last day of the budget's month, in the store's calendar."""
    if month:
        try:
            parsed = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="month must look like YYYY-MM") from None
        start = parsed.replace(day=1)
    else:
        start = datetime.now(_store_timezone(store)).date().replace(day=1)
    end = expenses_service.next_occurrence(start, "monthly") - timedelta(days=1)
    return start.strftime("%Y-%m"), start, end


async def _expense_budget_report(db: AsyncSession, context: StoreContext, label: str, start: date, end: date) -> ExpenseBudgetReport:
    """Budgets and the posted spend they compare against, for one month.

    The actual side uses the same store + company-wide scope as profit and loss,
    so a shared cost is compared with the same budget the store sees in its
    statement. Categories are returned even without a budget, because the editor
    needs every category to set one.
    """
    scope = expenses_service.expense_scope(context.membership.company_id, context.store.id)
    actual_rows = (
        await db.execute(
            select(Expense.category_id, func.coalesce(func.sum(Expense.amount), 0))
            .where(*scope, Expense.status == "posted", Expense.spent_on >= start, Expense.spent_on <= end)
            .group_by(Expense.category_id)
        )
    ).all()
    actual = {category_id: Decimal(str(total)) for category_id, total in actual_rows}
    budget_rows = (
        await db.execute(
            select(ExpenseBudget).where(
                ExpenseBudget.company_id == context.membership.company_id,
                ExpenseBudget.store_id == context.store.id,
                ExpenseBudget.period_start == start,
            )
        )
    ).scalars().all()
    budgets = {row.category_id: row.amount for row in budget_rows}
    category_ids = set(actual) | set(budgets)
    if category_ids:
        categories = (
            await db.execute(
                select(ExpenseCategory).where(
                    ExpenseCategory.company_id == context.membership.company_id,
                    or_(ExpenseCategory.is_active.is_(True), ExpenseCategory.id.in_(category_ids)),
                )
            )
        ).scalars().all()
    else:
        categories = (
            await db.execute(
                select(ExpenseCategory).where(
                    ExpenseCategory.company_id == context.membership.company_id,
                    ExpenseCategory.is_active.is_(True),
                )
            )
        ).scalars().all()
    # A category referenced by an actual or a budget is always present (both
    # foreign keys cascade), but never invent a name if one somehow is not.
    rows: list[ExpenseBudgetRow] = []
    for category in sorted(categories, key=lambda row: (not row.is_active, row.name)):
        amount = budgets.get(category.id, Decimal("0.00"))
        spent = actual.get(category.id, Decimal("0.00"))
        variance = amount - spent
        rows.append(
            ExpenseBudgetRow(
                category_id=category.id,
                category_name=category.name,
                amount=amount,
                actual=spent,
                variance=variance,
                variance_percent=float((spent / amount * Decimal("100")).quantize(Decimal("0.01"))) if amount > 0 else 0.0,
                over_budget=bool(amount > 0 and spent > amount),
                is_active=category.is_active,
            )
        )
    total_budget = sum((row.amount for row in rows), Decimal("0.00"))
    total_actual = sum((row.actual for row in rows), Decimal("0.00"))
    unallocated = sum((row.actual for row in rows if row.amount <= 0), Decimal("0.00"))
    return ExpenseBudgetReport(
        month=label,
        from_date=start,
        to_date=end,
        currency_code=context.store.currency_code,
        total_budget=total_budget,
        total_actual=total_actual,
        unallocated_actual=unallocated,
        over_budget=any(row.over_budget for row in rows),
        rows=rows,
    )


@router.get("/expense-budgets", response_model=ExpenseBudgetReport, tags=["expenses"])
async def get_expense_budgets(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    month: str | None = Query(default=None, min_length=7, max_length=7),
) -> ExpenseBudgetReport:
    label, start, end = _budget_month(context.store, month)
    return await _expense_budget_report(db, context, label, start, end)


@router.put("/expense-budgets", response_model=ExpenseBudgetReport, tags=["expenses"])
async def set_expense_budgets(
    payload: ExpenseBudgetSetRequest,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseBudgetReport:
    """Set (or clear) this store's monthly budgets.

    The items are authoritative for the categories they name: amount zero deletes
    that budget and a positive amount upserts it. Categories the payload does not
    mention keep their stored budget, so a partial client cannot erase a plan it
    never loaded.
    """
    label, start, _end = _budget_month(context.store, payload.month)
    seen: set[UUID] = set()
    for item in payload.items:
        if item.category_id in seen:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Each category may appear once")
        seen.add(item.category_id)
    if seen:
        found = set((await db.execute(select(ExpenseCategory.id).where(ExpenseCategory.company_id == context.membership.company_id, ExpenseCategory.id.in_(seen)))).scalars().all())
        missing = seen - found
        if missing:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown expense category")
    existing = {
        row.category_id: row
        for row in (
            await db.execute(
                select(ExpenseBudget).where(
                    ExpenseBudget.company_id == context.membership.company_id,
                    ExpenseBudget.store_id == context.store.id,
                    ExpenseBudget.period_start == start,
                )
            )
        ).scalars().all()
    }
    for item in payload.items:
        row = existing.pop(item.category_id, None)
        if item.amount <= 0:
            if row is not None:
                await db.delete(row)
            continue
        if row is None:
            row = ExpenseBudget(
                company_id=context.membership.company_id,
                store_id=context.store.id,
                category_id=item.category_id,
                period_start=start,
                amount=item.amount,
                currency_code=context.store.currency_code,
                created_by=context.user.id,
            )
            db.add(row)
        else:
            row.amount = item.amount
            row.currency_code = context.store.currency_code
    await log_audit(
        db,
        context.membership,
        context.store.id,
        "expense_budgets_updated",
        "expense_budget",
        entity_id=None,
        details={"month": label, "categories": len(payload.items)},
        user=context.user,
    )
    await db.commit()
    return await _expense_budget_report(db, context, label, start, _end)



EXPENSE_STATUS_LABELS = {"draft": "Draft", "pending": "Pending approval", "posted": "Posted", "rejected": "Rejected", "void": "Void"}


async def _expense_reads(db: AsyncSession, rows: list[Expense]) -> list[ExpenseRead]:
    """Serialise expenses with the names a list needs, in a few batched lookups."""
    if not rows:
        return []
    category_ids = {row.category_id for row in rows}
    store_ids = {row.store_id for row in rows if row.store_id}
    user_ids = {row.created_by for row in rows} | {row.approved_by for row in rows if row.approved_by}
    category_names = dict((await db.execute(select(ExpenseCategory.id, ExpenseCategory.name).where(ExpenseCategory.id.in_(category_ids)))).all())
    store_names = dict((await db.execute(select(Store.id, Store.name).where(Store.id.in_(store_ids)))).all()) if store_ids else {}
    user_names = dict((await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()) if user_ids else {}
    reads = []
    for row in rows:
        reads.append(
            ExpenseRead(
                id=row.id,
                store_id=row.store_id,
                store_name=store_names.get(row.store_id),
                category_id=row.category_id,
                category_name=category_names.get(row.category_id, "Uncategorized"),
                spent_on=row.spent_on,
                amount=row.amount,
                tax_amount=row.tax_amount,
                currency_code=row.currency_code,
                payee=row.payee,
                payment_method=row.payment_method,
                reference=row.reference,
                note=row.note,
                receipt_url=row.receipt_url,
                status=row.status,
                approval_request_id=row.approval_request_id,
                recurrence=row.recurrence,
                next_due_on=row.next_due_on,
                recurrence_end_on=row.recurrence_end_on,
                source_expense_id=row.source_expense_id,
                created_by=row.created_by,
                created_by_name=user_names.get(row.created_by),
                approved_by=row.approved_by,
                approved_at=row.approved_at,
                voided_at=row.voided_at,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )
    return reads


async def _expense_read(db: AsyncSession, row: Expense) -> ExpenseRead:
    return (await _expense_reads(db, [row]))[0]


async def _expense_category_read(db: AsyncSession, row: ExpenseCategory) -> ExpenseCategoryRead:
    count = await db.scalar(select(func.count(Expense.id)).where(Expense.category_id == row.id)) or 0
    return ExpenseCategoryRead(id=row.id, name=row.name, is_active=row.is_active, expense_count=int(count), created_at=row.created_at)


async def _queue_expense_approval(db: AsyncSession, context: StoreContext, expense: Expense, reason: str | None = None) -> ApprovalRequest:
    """Hold a new expense for a manager instead of posting it.

    The expense row already exists with ``status='pending'`` so the merchant
    sees what is waiting, and the request carries only the id: approving must
    not re-send an amount the approver never saw.
    """
    policy = await load_approval_policy(db, context.membership.company_id)
    request = ApprovalRequest(
        company_id=context.membership.company_id,
        store_id=expense.store_id,
        action="expense",
        status="pending",
        amount=expense.amount,
        reason=(reason or expense.note or "").strip()[:255] or None,
        payload={"expense_id": str(expense.id)},
        requested_by=context.user.id,
        expires_at=now_utc() + timedelta(minutes=policy.expiry_minutes),
    )
    db.add(request)
    await db.flush()
    expense.approval_request_id = request.id
    label = expense.payee or "Expense"
    await notify_company_managers(db, context.membership.company_id, expense.store_id, "expense_approval", f"{label} needs approval", f"{expense.amount} {expense.currency_code} by {context.user.full_name}")
    await log_audit(db, context.membership, expense.store_id, "expense_approval_requested", "expense", entity_id=expense.id, details={"amount": str(expense.amount), "payee": expense.payee}, user=context.user)
    await record_activity(db, "expense.approval_requested", company_id=context.membership.company_id, store_id=expense.store_id, details={"company": await _company_name(db, context.membership.company_id), "amount": f"{expense.amount} {expense.currency_code}"})
    return request


async def _apply_expense_posting(db: AsyncSession, context: StoreContext, expense: Expense) -> None:
    """Post an expense through the company approval policy, or queue it."""
    policy = await load_approval_policy(db, context.membership.company_id)
    rule = policy.rules.get("expense")
    gate = approval_gate(rule, expense.amount) if policy.enabled else "allow"
    if gate == "request":
        is_approver = rule is not None and context.membership.role in rule.approvers
        if not (is_approver and not (policy.maker_checker and context.membership.role != "owner")):
            expense.status = "pending"
            await db.flush()
            await _queue_expense_approval(db, context, expense)
            return
    expense.status = "posted"
    expense.approved_by = context.user.id
    expense.approved_at = now_utc()
    expense.approval_request_id = None
    await log_audit(db, context.membership, expense.store_id, "expense_posted", "expense", entity_id=expense.id, details={"amount": str(expense.amount), "payee": expense.payee, "category_id": str(expense.category_id)}, user=context.user)
    if gate == "review":
        await notify_company_managers(db, context.membership.company_id, expense.store_id, "expense_review", f"Expense flagged for review: {expense.payee or 'Expense'}", f"{expense.amount} {expense.currency_code} by {context.user.full_name}")


@router.get("/expense-categories", response_model=list[ExpenseCategoryRead], tags=["expenses"])
async def list_expense_categories(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    include_archived: bool = Query(default=False),
) -> list[ExpenseCategoryRead]:
    statement = select(ExpenseCategory).where(ExpenseCategory.company_id == context.membership.company_id)
    if not include_archived:
        statement = statement.where(ExpenseCategory.is_active.is_(True))
    rows = (await db.execute(statement.order_by(ExpenseCategory.name))).scalars().all()
    return [await _expense_category_read(db, row) for row in rows]


@router.post("/expense-categories", response_model=ExpenseCategoryRead, status_code=status.HTTP_201_CREATED, tags=["expenses"])
async def create_expense_category(
    payload: ExpenseCategoryCreateRequest,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseCategoryRead:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name is required")
    existing = (await db.execute(select(ExpenseCategory).where(ExpenseCategory.company_id == context.membership.company_id, func.lower(ExpenseCategory.name) == name.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A category with this name already exists")
    row = ExpenseCategory(company_id=context.membership.company_id, name=name)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return await _expense_category_read(db, row)


@router.patch("/expense-categories/{category_id}", response_model=ExpenseCategoryRead, tags=["expenses"])
async def update_expense_category(
    category_id: UUID,
    payload: ExpenseCategoryUpdateRequest,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseCategoryRead:
    row = (await db.execute(select(ExpenseCategory).where(ExpenseCategory.id == category_id, ExpenseCategory.company_id == context.membership.company_id))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense category not found")
    if payload.name is not None:
        name = payload.name.strip()
        if not name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="name is required")
        duplicate = (await db.execute(select(ExpenseCategory.id).where(ExpenseCategory.company_id == context.membership.company_id, func.lower(ExpenseCategory.name) == name.lower(), ExpenseCategory.id != row.id))).scalar_one_or_none()
        if duplicate:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A category with this name already exists")
        row.name = name
    if payload.is_active is not None:
        row.is_active = payload.is_active
    await db.commit()
    await db.refresh(row)
    return await _expense_category_read(db, row)


@router.delete("/expense-categories/{category_id}", tags=["expenses"])
async def delete_expense_category(
    category_id: UUID,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (await db.execute(select(ExpenseCategory).where(ExpenseCategory.id == category_id, ExpenseCategory.company_id == context.membership.company_id))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense category not found")
    used = await db.scalar(select(func.count(Expense.id)).where(Expense.category_id == row.id)) or 0
    used_bills = await db.scalar(select(func.count(SupplierBill.id)).where(SupplierBill.category_id == row.id)) or 0
    if used or used_bills:
        # Archive rather than delete: old expenses must keep their label in
        # reports that are already closed for the month.
        row.is_active = False
        await db.commit()
        return {"ok": True, "archived": True}
    await db.delete(row)
    await db.commit()
    return {"ok": True, "archived": False}


@router.get("/expenses", response_model=ExpenseListRead, tags=["expenses"])
async def list_expenses(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    category_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ExpenseListRead:
    start_date, end_date, _start_at, _end_at = _report_window(context.store, from_date, to_date)
    scope = expenses_service.expense_scope(context.membership.company_id, context.store.id)
    window = (Expense.spent_on >= start_date, Expense.spent_on <= end_date)
    filters = [*scope, *window]
    if category_id:
        filters.append(Expense.category_id == category_id)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        filters.append(or_(Expense.payee.ilike(needle), Expense.note.ilike(needle), Expense.reference.ilike(needle)))
    summary_rows = (
        await db.execute(select(Expense.status, func.coalesce(func.sum(Expense.amount), 0), func.count(Expense.id)).where(*filters).group_by(Expense.status))
    ).all()
    summary = ExpenseSummary()
    for status_value, total, count in summary_rows:
        summary.count += int(count)
        if status_value == "posted":
            summary.posted_total = Decimal(str(total))
            summary.posted_count = int(count)
        elif status_value == "pending":
            summary.pending_total = Decimal(str(total))
            summary.pending_count = int(count)
        elif status_value == "draft":
            summary.draft_total = Decimal(str(total))
            summary.draft_count = int(count)
    if status_filter and status_filter in EXPENSE_STATUSES:
        filters.append(Expense.status == status_filter)
    rows = (
        await db.execute(select(Expense).where(*filters).order_by(Expense.spent_on.desc(), Expense.created_at.desc()).offset(offset).limit(limit + 1))
    ).scalars().all()
    has_more = len(rows) > limit
    items = await _expense_reads(db, rows[:limit])
    return ExpenseListRead(items=items, summary=summary, has_more=has_more)


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED, tags=["expenses"])
async def create_expense(
    payload: ExpenseCreateRequest,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    category = (await db.execute(select(ExpenseCategory).where(ExpenseCategory.id == payload.category_id, ExpenseCategory.company_id == context.membership.company_id, ExpenseCategory.is_active.is_(True)))).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose an active expense category")
    if payload.store_id is not None and payload.store_id != context.store.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Record the expense from the store it belongs to")
    # Omitting store_id means "this store"; sending null explicitly records a
    # company-wide cost shared by every location.
    store_id = payload.store_id if "store_id" in payload.model_fields_set else context.store.id
    if payload.recurrence != "none" and payload.recurrence_end_on is not None and payload.recurrence_end_on < payload.spent_on:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The repeat cannot end before the first date")
    expense = Expense(
        company_id=context.membership.company_id,
        store_id=store_id,
        category_id=category.id,
        spent_on=payload.spent_on,
        amount=payload.amount,
        tax_amount=payload.tax_amount,
        currency_code=context.store.currency_code,
        payee=(payload.payee or "").strip() or None,
        payment_method=payload.payment_method,
        reference=(payload.reference or "").strip() or None,
        note=(payload.note or "").strip() or None,
        receipt_url=(payload.receipt_url or "").strip() or None,
        status="draft",
        recurrence=payload.recurrence,
        next_due_on=expenses_service.next_occurrence(payload.spent_on, payload.recurrence) if payload.recurrence != "none" else None,
        recurrence_end_on=payload.recurrence_end_on,
        created_by=context.user.id,
    )
    db.add(expense)
    await db.flush()
    if payload.submit:
        await _apply_expense_posting(db, context, expense)
    await db.commit()
    await db.refresh(expense)
    return await _expense_read(db, expense)


@router.get("/expenses/{expense_id}", response_model=ExpenseRead, tags=["expenses"])
async def get_expense(
    expense_id: UUID,
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = (await db.execute(select(Expense).where(Expense.id == expense_id, Expense.company_id == context.membership.company_id))).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    return await _expense_read(db, expense)


@router.patch("/expenses/{expense_id}", response_model=ExpenseRead, tags=["expenses"])
async def update_expense(
    expense_id: UUID,
    payload: ExpenseUpdateRequest,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = (await db.execute(select(Expense).where(Expense.id == expense_id, Expense.company_id == context.membership.company_id))).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    if expense.status in ("posted", "void"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Posted expenses cannot be edited; void it and record the corrected amount")
    if expense.status == "pending":
        # Editing withdraws the request rather than leaving an approver to act
        # on figures that no longer exist. The expense returns to a draft and
        # can be resubmitted under the same policy.
        if expense.approval_request_id:
            request = await db.get(ApprovalRequest, expense.approval_request_id)
            if request and request.status == "pending":
                request.status = "expired"
                request.decided_at = now_utc()
        expense.status = "draft"
        expense.approval_request_id = None
    if payload.category_id is not None:
        category = (await db.execute(select(ExpenseCategory).where(ExpenseCategory.id == payload.category_id, ExpenseCategory.company_id == context.membership.company_id, ExpenseCategory.is_active.is_(True)))).scalar_one_or_none()
        if not category:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose an active expense category")
        expense.category_id = category.id
    for field in ("spent_on", "amount", "tax_amount", "payment_method"):
        value = getattr(payload, field)
        if value is not None:
            setattr(expense, field, value)
    for field in ("payee", "reference", "note", "receipt_url"):
        value = getattr(payload, field)
        if value is not None:
            setattr(expense, field, value.strip() or None)
    if payload.recurrence is not None:
        expense.recurrence = payload.recurrence
        expense.next_due_on = expenses_service.next_occurrence(expense.spent_on, payload.recurrence) if payload.recurrence != "none" else None
    if "recurrence_end_on" in payload.model_fields_set:
        expense.recurrence_end_on = payload.recurrence_end_on
    if expense.tax_amount > expense.amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tax cannot be greater than the amount")
    if expense.recurrence_end_on is not None and expense.recurrence_end_on < expense.spent_on:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The repeat cannot end before the first date")
    if payload.submit:
        await _apply_expense_posting(db, context, expense)
    await db.commit()
    await db.refresh(expense)
    return await _expense_read(db, expense)


@router.post("/expenses/{expense_id}/submit", response_model=ExpenseRead, tags=["expenses"])
async def submit_expense(
    expense_id: UUID,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = (await db.execute(select(Expense).where(Expense.id == expense_id, Expense.company_id == context.membership.company_id))).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    if expense.status not in ("draft", "rejected"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a draft or rejected expense can be submitted")
    await _apply_expense_posting(db, context, expense)
    await db.commit()
    await db.refresh(expense)
    return await _expense_read(db, expense)


@router.post("/expenses/{expense_id}/void", response_model=ExpenseRead, tags=["expenses"])
async def void_expense(
    expense_id: UUID,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> ExpenseRead:
    expense = (await db.execute(select(Expense).where(Expense.id == expense_id, Expense.company_id == context.membership.company_id))).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    if expense.status != "posted":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a posted expense can be voided")
    expense.status = "void"
    expense.voided_at = now_utc()
    # Stop a recurring bill as well: voiding this month's rent should not let
    # the worker post it again next month.
    expense.next_due_on = None
    await log_audit(db, context.membership, expense.store_id, "expense_voided", "expense", entity_id=expense.id, details={"amount": str(expense.amount), "payee": expense.payee}, user=context.user)
    await db.commit()
    await db.refresh(expense)
    return await _expense_read(db, expense)


@router.delete("/expenses/{expense_id}", tags=["expenses"])
async def delete_expense(
    expense_id: UUID,
    context: StoreContext = Depends(get_store_context),
    _membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> dict:
    expense = (await db.execute(select(Expense).where(Expense.id == expense_id, Expense.company_id == context.membership.company_id))).scalar_one_or_none()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found")
    if expense.status not in ("draft", "rejected"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only a draft or rejected expense can be deleted")
    await db.delete(expense)
    await db.commit()
    return {"ok": True}


async def _warranty_and_writeoff_events(db: AsyncSession, store_id: UUID, start_at: datetime, end_at: datetime) -> tuple[Decimal, Decimal, Decimal, list[tuple[datetime, str, Decimal]]]:
    """Warranty claims resolved, supplier credits received and stock written off.

    Warranty cost is recognised when the claim is resolved - the day the cost is
    incurred - never on the original sale date and not on the day the fault was
    reported. A supplier credit is recognised when it is received. Write-offs
    are scrapped units at their book basis plus downward manual adjustments on
    non-serialised stock.
    """
    events: list[tuple[datetime, str, Decimal]] = []
    warranty_rows = (
        await db.execute(
            select(WarrantyClaim.resolved_at, WarrantyClaim.cost).where(
                WarrantyClaim.store_id == store_id,
                WarrantyClaim.resolved_at.is_not(None),
                WarrantyClaim.resolved_at >= start_at,
                WarrantyClaim.resolved_at < end_at,
                WarrantyClaim.cost.is_not(None),
            )
        )
    ).all()
    warranty_total = Decimal("0.00")
    for resolved_at, cost in warranty_rows:
        amount = Decimal(str(cost))
        if amount <= 0:
            continue
        warranty_total += amount
        events.append((resolved_at, "warranty", amount))

    # What the supplier reimbursed is recognised when it is received, so a
    # credit that arrives later lands in its own period. The claim's gross cost
    # stays in the period it was resolved.
    credit_rows = (
        await db.execute(
            select(WarrantyClaim.supplier_credit_at, WarrantyClaim.supplier_credit).where(
                WarrantyClaim.store_id == store_id,
                WarrantyClaim.supplier_credit_at.is_not(None),
                WarrantyClaim.supplier_credit_at >= start_at,
                WarrantyClaim.supplier_credit_at < end_at,
                WarrantyClaim.supplier_credit.is_not(None),
            )
        )
    ).all()
    credits_total = Decimal("0.00")
    for credited_at, credit in credit_rows:
        amount = Decimal(str(credit))
        if amount <= 0:
            continue
        credits_total += amount
        events.append((credited_at, "warranty_credit", amount))

    writeoff_total = Decimal("0.00")
    scrapped_rows = (
        await db.execute(
            select(ProductSerial.scrapped_at, ProductSerial.write_off_cost).where(
                ProductSerial.store_id == store_id,
                ProductSerial.scrapped_at.is_not(None),
                ProductSerial.scrapped_at >= start_at,
                ProductSerial.scrapped_at < end_at,
            )
        )
    ).all()
    for scrapped_at, cost in scrapped_rows:
        amount = Decimal(str(cost or 0))
        if amount <= 0:
            continue
        writeoff_total += amount
        events.append((scrapped_at, "writeoff", amount))

    # Non-serialised stock written down through a manual adjustment. Serialised
    # units are counted above: parking one as defective is not a loss, scrapping
    # it is.
    movement_rows = (
        await db.execute(
            select(StockMovement.created_at, StockMovement.quantity, StockMovement.unit_cost, Product.cost_price, ProductVariant.cost_price)
            .join(Product, Product.id == StockMovement.product_id)
            .outerjoin(ProductVariant, ProductVariant.id == StockMovement.variant_id)
            .where(
                StockMovement.store_id == store_id,
                StockMovement.created_at >= start_at,
                StockMovement.created_at < end_at,
                StockMovement.quantity < 0,
                StockMovement.movement_type.in_(("manual_adjustment", "write_off")),
                StockMovement.reason != "serial_status",
                Product.track_serials.is_(False),
            )
        )
    ).all()
    for created_at, quantity, unit_cost, product_cost, variant_cost in movement_rows:
        basis = unit_cost if unit_cost is not None else (variant_cost if variant_cost is not None else product_cost)
        amount = abs(Decimal(str(quantity))) * Decimal(str(basis or 0))
        if amount <= 0:
            continue
        writeoff_total += amount
        events.append((created_at, "writeoff", amount))
    return warranty_total, credits_total, writeoff_total, events


@router.get("/reports/profit-loss", response_model=ProfitLossReport, tags=["reports"])
async def report_profit_loss(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    compare: bool = Query(default=True),
) -> ProfitLossReport:
    """Revenue, cost of goods, operating expenses and the profit left over.

    Revenue and cost of goods come from the same paid-order set the margin
    report uses; expenses are the posted rows whose ``spent_on`` falls in the
    window, and unpaid supplier bills issued in the window are accrued as a
    separate line. A purchase order is intentionally absent: stock is an asset,
    and counting it here as well as in cost of goods would double the deduction.
    """
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    places = await _store_money_places(db, context.store)
    figures = await expenses_service.period_figures(db, context.store, start_at, end_at)
    posted = await expenses_service.posted_expenses(db, context.membership.company_id, context.store.id, start_date, end_date)
    open_bills = list(
        (
            await db.execute(
                select(SupplierBill).where(
                    SupplierBill.company_id == context.membership.company_id,
                    SupplierBill.store_id == context.store.id,
                    SupplierBill.status == "open",
                    SupplierBill.issued_on >= start_date,
                    SupplierBill.issued_on <= end_date,
                )
            )
        ).scalars().all()
    )
    accrued_bills = sum((bill.amount for bill in open_bills), Decimal("0.00"))
    category_ids = {row.category_id for row in posted}
    category_names = dict((await db.execute(select(ExpenseCategory.id, ExpenseCategory.name).where(ExpenseCategory.id.in_(category_ids)))).all()) if category_ids else {}

    def money(value: Decimal) -> Decimal:
        return round_money(value, places)

    def percent(numerator: Decimal, denominator: Decimal) -> float:
        return float((numerator / denominator * Decimal("100")).quantize(Decimal("0.01"))) if denominator else 0.0

    expenses_total = sum((row.amount for row in posted), Decimal("0.00"))
    warranty_cost, warranty_credits, write_off_cost, cost_events = await _warranty_and_writeoff_events(db, context.store.id, start_at, end_at)
    gross_profit = figures.net_revenue - figures.cost_of_goods
    contribution_profit = gross_profit - warranty_cost + warranty_credits - write_off_cost
    net_profit = contribution_profit - expenses_total - accrued_bills

    by_category: dict[str, dict] = {}
    by_vendor: dict[str, dict] = {}
    by_method: dict[str, dict] = {}
    for row in posted:
        category = by_category.setdefault(str(row.category_id), {"id": row.category_id, "name": category_names.get(row.category_id, "Uncategorized"), "amount": Decimal("0"), "count": 0})
        category["amount"] += row.amount
        category["count"] += 1
        vendor = by_vendor.setdefault(row.payee or "Unassigned", {"amount": Decimal("0"), "count": 0})
        vendor["amount"] += row.amount
        vendor["count"] += 1
        method = by_method.setdefault(row.payment_method or "other", {"amount": Decimal("0"), "count": 0})
        method["amount"] += row.amount
        method["count"] += 1

    category_rows = [
        ProfitLossCategoryRow(
            category_id=entry["id"],
            category_name=entry["name"],
            amount=money(entry["amount"]),
            count=entry["count"],
            share_percent=percent(entry["amount"], expenses_total),
        )
        for entry in sorted(by_category.values(), key=lambda item: item["amount"], reverse=True)
    ]
    vendor_rows = [
        ProfitLossVendorRow(payee=name, amount=money(entry["amount"]), count=entry["count"])
        for name, entry in sorted(by_vendor.items(), key=lambda item: item[1]["amount"], reverse=True)[:10]
    ]
    method_rows = [
        ProfitLossMethodRow(method=name, amount=money(entry["amount"]), count=entry["count"])
        for name, entry in sorted(by_method.items(), key=lambda item: item[1]["amount"], reverse=True)
    ]

    # A month is read day by day; a longer window would turn into a forest of
    # bars, so it rolls up to months instead.
    span_days = (end_date - start_date).days + 1
    granularity = "day" if span_days <= 62 else "month"

    def bucket_key(when: datetime) -> str:
        return _local_day(context.store, when) if granularity == "day" else when.astimezone(_store_timezone(context.store)).strftime("%Y-%m")

    buckets: dict[str, dict] = {}
    for sale in figures.sales:
        key = bucket_key(sale.at)
        entry = buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})
        entry["revenue"] += sale.revenue
        entry["cost"] += sale.cost
    for refunded in figures.refunded_orders:
        key = bucket_key(refunded.at)
        buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})["revenue"] += refunded.amount
    for refund in figures.refund_events:
        key = bucket_key(refund.at)
        buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})["revenue"] -= refund.amount
    for row in posted:
        key = row.spent_on.isoformat() if granularity == "day" else row.spent_on.strftime("%Y-%m")
        buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})["expenses"] += row.amount
    for event_at, kind, amount in cost_events:
        key = bucket_key(event_at)
        entry = buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})
        bucket = {"warranty": "warranty", "warranty_credit": "warranty_credits", "writeoff": "writeoffs"}[kind]
        entry[bucket] = entry.get(bucket, Decimal("0")) + amount
    for bill in open_bills:
        key = bill.issued_on.isoformat() if granularity == "day" else bill.issued_on.strftime("%Y-%m")
        entry = buckets.setdefault(key, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})
        entry["accrued_bills"] = entry.get("accrued_bills", Decimal("0")) + bill.amount

    periods: list[str] = []
    if granularity == "day":
        cursor = start_date
        while cursor <= end_date:
            periods.append(cursor.isoformat())
            cursor += timedelta(days=1)
    else:
        cursor = start_date.replace(day=1)
        while cursor <= end_date:
            periods.append(cursor.strftime("%Y-%m"))
            cursor = expenses_service.next_occurrence(cursor, "monthly")
    series = []
    for period in periods:
        entry = buckets.get(period, {"revenue": Decimal("0"), "cost": Decimal("0"), "expenses": Decimal("0")})
        warranty_in_period = entry.get("warranty", Decimal("0"))
        credits_in_period = entry.get("warranty_credits", Decimal("0"))
        writeoffs_in_period = entry.get("writeoffs", Decimal("0"))
        accrued_in_period = entry.get("accrued_bills", Decimal("0"))
        series.append(
            ProfitLossPoint(
                period=period,
                label=period if granularity == "day" else period,
                revenue=money(entry["revenue"]),
                cost_of_goods=money(entry["cost"]),
                warranty_claims=money(warranty_in_period),
                warranty_supplier_credits=money(credits_in_period),
                write_offs=money(writeoffs_in_period),
                expenses=money(entry["expenses"]),
                accrued_bills=money(accrued_in_period),
                net_profit=money(entry["revenue"] - entry["cost"] - warranty_in_period + credits_in_period - writeoffs_in_period - entry["expenses"] - accrued_in_period),
            )
        )

    previous = None
    if compare:
        previous_end = start_date - timedelta(days=1)
        previous_start = previous_end - timedelta(days=span_days - 1)
        previous_start_at = datetime.combine(previous_start, datetime.min.time(), tzinfo=_store_timezone(context.store))
        previous_end_at = datetime.combine(previous_end + timedelta(days=1), datetime.min.time(), tzinfo=_store_timezone(context.store))
        previous_figures = await expenses_service.period_figures(db, context.store, previous_start_at, previous_end_at)
        previous_expenses = await expenses_service.posted_expenses(db, context.membership.company_id, context.store.id, previous_start, previous_end)
        previous_expense_total = sum((row.amount for row in previous_expenses), Decimal("0.00"))
        previous_accrued = Decimal("0.00")
        for bill in (
            await db.execute(
                select(SupplierBill).where(
                    SupplierBill.company_id == context.membership.company_id,
                    SupplierBill.store_id == context.store.id,
                    SupplierBill.status == "open",
                    SupplierBill.issued_on >= previous_start,
                    SupplierBill.issued_on <= previous_end,
                )
            )
        ).scalars().all():
            previous_accrued += bill.amount
        previous_gross = previous_figures.net_revenue - previous_figures.cost_of_goods
        previous_warranty, previous_credits, previous_writeoffs, _ = await _warranty_and_writeoff_events(db, context.store.id, previous_start_at, previous_end_at)
        previous_contribution = previous_gross - previous_warranty + previous_credits - previous_writeoffs
        previous = ProfitLossComparison(
            from_date=previous_start,
            to_date=previous_end,
            revenue=money(previous_figures.net_revenue),
            cost_of_goods=money(previous_figures.cost_of_goods),
            gross_profit=money(previous_gross),
            warranty_claims=money(previous_warranty),
            warranty_supplier_credits=money(previous_credits),
            write_offs=money(previous_writeoffs),
            contribution_profit=money(previous_contribution),
            expenses=money(previous_expense_total),
            accrued_bills=money(previous_accrued),
            net_profit=money(previous_contribution - previous_expense_total - previous_accrued),
        )

    return ProfitLossReport(
        from_date=start_date,
        to_date=end_date,
        currency_code=context.store.currency_code,
        gross_sales=money(figures.gross_sales),
        refunds=money(figures.refunds),
        net_revenue=money(figures.net_revenue),
        cost_of_goods=money(figures.cost_of_goods),
        gross_profit=money(gross_profit),
        gross_margin_percent=percent(gross_profit, figures.net_revenue),
        warranty_claims=money(warranty_cost),
        warranty_supplier_credits=money(warranty_credits),
        write_offs=money(write_off_cost),
        contribution_profit=money(contribution_profit),
        contribution_margin_percent=percent(contribution_profit, figures.net_revenue),
        expenses_total=money(expenses_total),
        accrued_bills=money(accrued_bills),
        accrued_bill_count=len(open_bills),
        net_profit=money(net_profit),
        net_margin_percent=percent(net_profit, figures.net_revenue),
        expense_count=len(posted),
        by_category=category_rows,
        by_vendor=vendor_rows,
        by_payment_method=method_rows,
        series=series,
        series_granularity=granularity,
        previous=previous,
    )

async def _cash_flow_figures(db: AsyncSession, store: Store, start_at: datetime, end_at: datetime) -> dict:
    """Cash that entered and left the drawer in a window.

    Only cash counts. A KHQR, bank or card settlement is real revenue but not a
    drawer movement, so it belongs in profit and loss rather than here. Purchase
    orders are absent on purpose: the API does not track supplier payments, and
    inventing them from the order total would claim cash left before it did.
    """
    sales_rows = (
        await db.execute(
            select(OrderTender.base_amount, func.coalesce(Order.recorded_at, Order.paid_at, Order.created_at))
            .join(Order, Order.id == OrderTender.order_id)
            .where(
                Order.store_id == store.id,
                Order.status.in_(("paid", "refunded")),
                OrderTender.kind == "payment",
                OrderTender.method == "cash",
                func.coalesce(Order.recorded_at, Order.paid_at, Order.created_at) >= start_at,
                func.coalesce(Order.recorded_at, Order.paid_at, Order.created_at) < end_at,
            )
        )
    ).all()
    sales = [(at, Decimal(str(amount or 0))) for amount, at in sales_rows]
    refunds = [
        (refund.created_at, amount)
        for refund in (await db.execute(select(Refund).where(Refund.store_id == store.id, Refund.created_at >= start_at, Refund.created_at < end_at))).scalars().all()
        if (amount := refund_cash_amount(refund)) > 0
    ]
    expenses = [
        (created_at, Decimal(str(amount or 0)))
        for created_at, amount in (
            await db.execute(
                select(Expense.created_at, Expense.amount).where(
                    Expense.store_id == store.id,
                    Expense.status == "posted",
                    Expense.payment_method == "cash",
                    Expense.created_at >= start_at,
                    Expense.created_at < end_at,
                )
            )
        ).all()
    ]
    buybacks = [
        (created_at, Decimal(str(amount or 0)))
        for created_at, amount in (
            await db.execute(
                select(TradeIn.created_at, TradeIn.assessed_value).where(
                    TradeIn.store_id == store.id,
                    TradeIn.status == "accepted",
                    TradeIn.payout_method == "cash",
                    TradeIn.created_at >= start_at,
                    TradeIn.created_at < end_at,
                )
            )
        ).all()
    ]
    cash_sales = sum((amount for _at, amount in sales), Decimal("0.00"))
    cash_refunds = sum((amount for _at, amount in refunds), Decimal("0.00"))
    cash_expenses = sum((amount for _at, amount in expenses), Decimal("0.00"))
    cash_buybacks = sum((amount for _at, amount in buybacks), Decimal("0.00"))
    return {
        "sales": sales,
        "refunds": refunds,
        "expenses": expenses,
        "buybacks": buybacks,
        "cash_sales": cash_sales,
        "cash_refunds": cash_refunds,
        "cash_expenses": cash_expenses,
        "cash_buybacks": cash_buybacks,
        "cash_in": cash_sales,
        "cash_out": cash_refunds + cash_expenses + cash_buybacks,
    }


@router.get("/reports/cash-flow", response_model=CashFlowReport, tags=["reports"])
async def report_cash_flow(
    context: StoreContext = Depends(get_store_context_read),
    _membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    compare: bool = Query(default=True),
) -> CashFlowReport:
    """Cash in minus cash out, day by day, for the selected window."""
    await require_plan_feature(db, context.membership.company_id, "advanced_reports")
    start_date, end_date, start_at, end_at = _report_window(context.store, from_date, to_date)
    places = await _store_money_places(db, context.store)
    figures = await _cash_flow_figures(db, context.store, start_at, end_at)

    def money(value: Decimal) -> Decimal:
        return round_money(value, places)

    buckets: dict[str, dict[str, Decimal]] = {}
    for event_at, amount in figures["sales"]:
        day = _local_day(context.store, event_at)
        buckets.setdefault(day, {"in": Decimal("0"), "out": Decimal("0")})["in"] += amount
    for key in ("refunds", "expenses", "buybacks"):
        for event_at, amount in figures[key]:
            day = _local_day(context.store, event_at)
            buckets.setdefault(day, {"in": Decimal("0"), "out": Decimal("0")})["out"] += amount
    series: list[CashFlowPoint] = []
    cursor = start_date
    while cursor <= end_date:
        day = cursor.isoformat()
        entry = buckets.get(day, {"in": Decimal("0"), "out": Decimal("0")})
        series.append(
            CashFlowPoint(
                date=day,
                cash_in=money(entry["in"]),
                cash_out=money(entry["out"]),
                net_cash=money(entry["in"] - entry["out"]),
            )
        )
        cursor += timedelta(days=1)

    previous = None
    if compare:
        span_days = (end_date - start_date).days + 1
        previous_end = start_date - timedelta(days=1)
        previous_start = previous_end - timedelta(days=span_days - 1)
        previous_start_at = datetime.combine(previous_start, datetime.min.time(), tzinfo=_store_timezone(context.store))
        previous_end_at = datetime.combine(previous_end + timedelta(days=1), datetime.min.time(), tzinfo=_store_timezone(context.store))
        previous_figures = await _cash_flow_figures(db, context.store, previous_start_at, previous_end_at)
        previous = CashFlowComparison(
            from_date=previous_start,
            to_date=previous_end,
            cash_sales=money(previous_figures["cash_sales"]),
            cash_refunds=money(previous_figures["cash_refunds"]),
            cash_expenses=money(previous_figures["cash_expenses"]),
            cash_buybacks=money(previous_figures["cash_buybacks"]),
            cash_in=money(previous_figures["cash_in"]),
            cash_out=money(previous_figures["cash_out"]),
            net_cash=money(previous_figures["cash_in"] - previous_figures["cash_out"]),
        )

    return CashFlowReport(
        from_date=start_date,
        to_date=end_date,
        currency_code=context.store.currency_code,
        cash_sales=money(figures["cash_sales"]),
        cash_refunds=money(figures["cash_refunds"]),
        cash_expenses=money(figures["cash_expenses"]),
        cash_buybacks=money(figures["cash_buybacks"]),
        cash_in=money(figures["cash_in"]),
        cash_out=money(figures["cash_out"]),
        net_cash=money(figures["cash_in"] - figures["cash_out"]),
        series=series,
        previous=previous,
    )

@router.get("/reports/profit-loss.csv", tags=["reports"])
async def report_profit_loss_csv(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> Response:
    """The profit-and-loss statement as a spreadsheet row set.

    The JSON card is for reading; this is for the accountant. It reuses the same
    computation rather than rebuilding the figures, so the two cannot disagree.
    """
    report = await report_profit_loss(
        context=context,
        _membership=membership,
        db=db,
        from_date=from_date,
        to_date=to_date,
        compare=False,
    )
    lines: list[str] = []

    def row(*cells: object) -> None:
        lines.append(",".join(_csv_cell(cell) for cell in cells))

    row("Chmaba profit & loss", report.from_date, report.to_date)
    row("Currency", report.currency_code)
    row()
    row("Statement")
    row("Gross sales", report.gross_sales)
    row("Refunds", report.refunds)
    row("Revenue (net of refunds)", report.net_revenue)
    row("Cost of goods sold", report.cost_of_goods)
    row("Gross profit", report.gross_profit)
    row("Gross margin %", f"{report.gross_margin_percent:.2f}")
    row("Warranty claims", report.warranty_claims)
    row("Supplier warranty credits", report.warranty_supplier_credits)
    row("Stock written off", report.write_offs)
    row("Contribution", report.contribution_profit)
    row("Contribution margin %", f"{report.contribution_margin_percent:.2f}")
    row("Operating expenses", report.expenses_total)
    row("Unpaid bills (accrued)", report.accrued_bills, report.accrued_bill_count)
    row("Net profit", report.net_profit)
    row("Net margin %", f"{report.net_margin_percent:.2f}")
    row()
    row("Operating expenses by category", "Amount", "Count")
    for category in report.by_category:
        row(category.category_name, category.amount, category.count)
    row()
    row("Top vendors", "Amount", "Count")
    for vendor in report.by_vendor:
        row(vendor.payee, vendor.amount, vendor.count)
    row()
    row("Expenses by payment method", "Amount", "Count")
    for method in report.by_payment_method:
        row(method.method, method.amount, method.count)
    content = "\ufeff" + "\n".join(lines) + "\n"
    filename = f"profit-loss-{report.from_date}-{report.to_date}.csv"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/reports/expenses.csv", tags=["reports"])
async def report_expenses_csv(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
) -> Response:
    """Every expense in the window, one row per record, for the accountant."""
    start_date, end_date, _start_at, _end_at = _report_window(context.store, from_date, to_date)
    if status_filter and status_filter not in EXPENSE_STATUSES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown expense status")
    statement = (
        select(Expense, ExpenseCategory.name, Store.name)
        .join(ExpenseCategory, ExpenseCategory.id == Expense.category_id)
        .outerjoin(Store, Store.id == Expense.store_id)
        .where(
            *expenses_service.expense_scope(membership.company_id, context.store.id),
            Expense.spent_on >= start_date,
            Expense.spent_on <= end_date,
        )
        .order_by(Expense.spent_on, Expense.created_at)
    )
    if status_filter:
        statement = statement.where(Expense.status == status_filter)
    rows = (await db.execute(statement)).all()
    lines = [",".join(_csv_cell(cell) for cell in ("Date", "Category", "Store", "Paid to", "Payment method", "Amount", "Tax included", "Currency", "Status", "Reference", "Note", "Recurring"))]
    for expense, category_name, store_name in rows:
        lines.append(",".join(_csv_cell(cell) for cell in (
            expense.spent_on,
            category_name,
            store_name or "Company-wide",
            expense.payee or "",
            expense.payment_method,
            expense.amount,
            expense.tax_amount,
            expense.currency_code,
            expense.status,
            expense.reference or "",
            expense.note or "",
            expense.recurrence if expense.recurrence != "none" else "",
        )))
    content = "\ufeff" + "\n".join(lines) + "\n"
    filename = f"expenses-{start_date}-{end_date}.csv"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

@router.get("/reports/consolidated/profit-loss", response_model=ConsolidatedProfitLossReport, tags=["reports"])
async def consolidated_profit_loss(
    membership: Membership = manager_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    store_ids: list[UUID] | None = Query(default=None),
) -> ConsolidatedProfitLossReport:
    """Profit and loss across stores, translated into the company base currency.

    Each store's own statement is computed in its own currency first, then its
    revenue uses the rate frozen on the sale (like the consolidated sales report),
    while cost, warranty, write-offs and expenses use the rate effective on the
    day the cost belongs to. Company-wide expenses are not allocated to stores;
    they appear once in the company total.
    """
    await require_plan_feature(db, membership.company_id, "consolidated_reports")
    end_date = to_date or now_utc().date()
    start_date = from_date or end_date.replace(day=1)
    if start_date > end_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="from_date must be before to_date")
    start_at = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    end_at = datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    store_query = select(Store).where(Store.company_id == membership.company_id, Store.is_active.is_(True))
    if membership.role != "owner":
        store_query = store_query.join(MembershipStore, MembershipStore.store_id == Store.id).where(MembershipStore.membership_id == membership.id)
    stores = (await db.execute(store_query.order_by(Store.created_at))).scalars().unique().all()
    if not stores:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active stores to report on")
    if store_ids:
        allowed_ids = {store.id for store in stores}
        requested = set(store_ids)
        if not requested.issubset(allowed_ids):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="One or more selected stores are not available to report on")
        stores = [store for store in stores if store.id in requested]
    if not stores:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active stores match the selected report scope")
    company = await get_company(db, membership.company_id)
    base_code = (company.default_currency_code or "USD").upper()
    base_currency = await get_currency(db, base_code)
    quantum = Decimal("1") if base_currency.decimal_places == 0 else Decimal("1") / (Decimal("10") ** base_currency.decimal_places)
    rate_cache: dict[tuple[str, str], Decimal] = {}

    def money(value: Decimal) -> Decimal:
        return value.quantize(quantum, rounding=ROUND_HALF_UP)

    async def to_base(amount: Decimal, currency_code: str | None, at: datetime, frozen_rate: Decimal | None = None) -> Decimal:
        code = (currency_code or base_code).upper()
        if code == base_code:
            return amount
        if frozen_rate is not None:
            return (amount * frozen_rate).quantize(quantum, rounding=ROUND_HALF_UP)
        key = (code, as_utc(at).date().isoformat())
        rate = rate_cache.get(key)
        if rate is None:
            rate = await get_exchange_rate(db, membership.company_id, code, base_code, at)
            rate_cache[key] = rate
        return (amount * rate).quantize(quantum, rounding=ROUND_HALF_UP)

    async def expense_total(rows: list[Expense]) -> Decimal:
        total = Decimal("0.00")
        for expense in rows:
            if expense.amount <= 0:
                continue
            # End of the expense's local business day, so a rate entered during
            # that day is available for a cost dated the same day.
            at = datetime.combine(expense.spent_on, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=1) - timedelta(seconds=1)
            total += await to_base(expense.amount, expense.currency_code, at)
        return total

    per_store: list[ConsolidatedStoreProfitLoss] = []
    totals = {"revenue": Decimal("0"), "cost_of_goods": Decimal("0"), "warranty": Decimal("0"), "credits": Decimal("0"), "write_offs": Decimal("0"), "store_expenses": Decimal("0"), "accrued_bills": Decimal("0")}
    for store in stores:
        figures = await expenses_service.period_figures(db, store, start_at, end_at)
        revenue = Decimal("0")
        cost = Decimal("0")
        for sale in figures.sales:
            revenue += await to_base(sale.revenue, sale.currency_code or store.currency_code, sale.at, sale.base_rate)
            cost += await to_base(sale.cost, store.currency_code, sale.at)
        for event in figures.refunded_orders:
            revenue += await to_base(event.amount, event.currency_code or store.currency_code, event.at, event.base_rate)
        for event in figures.refund_events:
            revenue -= await to_base(event.amount, event.currency_code or store.currency_code, event.at)
        _, _, _, cost_events = await _warranty_and_writeoff_events(db, store.id, start_at, end_at)
        warranty = Decimal("0")
        credits = Decimal("0")
        write_offs = Decimal("0")
        for event_at, kind, amount in cost_events:
            if amount <= 0:
                continue
            converted = await to_base(amount, store.currency_code, event_at)
            if kind == "warranty":
                warranty += converted
            elif kind == "warranty_credit":
                credits += converted
            elif kind == "writeoff":
                write_offs += converted
        store_expenses = await expense_total(
            list(
                (
                    await db.execute(
                        select(Expense).where(
                            Expense.company_id == membership.company_id,
                            Expense.store_id == store.id,
                            Expense.status == "posted",
                            Expense.spent_on >= start_date,
                            Expense.spent_on <= end_date,
                        )
                    )
                ).scalars().all()
            )
        )
        gross = revenue - cost
        contribution = gross - warranty + credits - write_offs
        accrued_bills = Decimal("0.00")
        for bill in (
            await db.execute(
                select(SupplierBill).where(
                    SupplierBill.company_id == membership.company_id,
                    SupplierBill.store_id == store.id,
                    SupplierBill.status == "open",
                    SupplierBill.issued_on >= start_date,
                    SupplierBill.issued_on <= end_date,
                )
            )
        ).scalars().all():
            if bill.amount <= 0:
                continue
            at = datetime.combine(bill.issued_on, datetime.min.time(), tzinfo=timezone.utc) + timedelta(days=1) - timedelta(seconds=1)
            accrued_bills += await to_base(bill.amount, bill.currency_code, at)
        net = contribution - store_expenses - accrued_bills
        per_store.append(
            ConsolidatedStoreProfitLoss(
                store_id=store.id,
                store_name=store.name,
                currency_code=store.currency_code,
                revenue=money(revenue),
                cost_of_goods=money(cost),
                gross_profit=money(gross),
                warranty_claims=money(warranty),
                warranty_supplier_credits=money(credits),
                write_offs=money(write_offs),
                contribution_profit=money(contribution),
                expenses=money(store_expenses),
                accrued_bills=money(accrued_bills),
                net_profit=money(net),
            )
        )
        totals["revenue"] += revenue
        totals["cost_of_goods"] += cost
        totals["warranty"] += warranty
        totals["credits"] += credits
        totals["write_offs"] += write_offs
        totals["store_expenses"] += store_expenses
        totals["accrued_bills"] += accrued_bills

    company_expenses = await expense_total(
        list(
            (
                await db.execute(
                    select(Expense).where(
                        Expense.company_id == membership.company_id,
                        Expense.store_id.is_(None),
                        Expense.status == "posted",
                        Expense.spent_on >= start_date,
                        Expense.spent_on <= end_date,
                    )
                )
            ).scalars().all()
        )
    )
    gross_total = totals["revenue"] - totals["cost_of_goods"]
    contribution_total = gross_total - totals["warranty"] + totals["credits"] - totals["write_offs"]
    expenses_total = totals["store_expenses"] + company_expenses
    net_total = contribution_total - expenses_total - totals["accrued_bills"]
    return ConsolidatedProfitLossReport(
        from_date=start_date,
        to_date=end_date,
        base_currency_code=base_code,
        stores_count=len(stores),
        revenue=money(totals["revenue"]),
        cost_of_goods=money(totals["cost_of_goods"]),
        gross_profit=money(gross_total),
        warranty_claims=money(totals["warranty"]),
        warranty_supplier_credits=money(totals["credits"]),
        write_offs=money(totals["write_offs"]),
        contribution_profit=money(contribution_total),
        store_expenses=money(totals["store_expenses"]),
        company_expenses=money(company_expenses),
        expenses_total=money(expenses_total),
        accrued_bills=money(totals["accrued_bills"]),
        net_profit=money(net_total),
        per_store=per_store,
    )

SUPPLIER_BILL_STATUSES = ("open", "paid", "void")


async def _supplier_bill_reads(db: AsyncSession, context: StoreContext, bills: list[SupplierBill], as_of: date | None = None) -> list[SupplierBillRead]:
    if not bills:
        return []
    category_ids = {bill.category_id for bill in bills}
    store_ids = {bill.store_id for bill in bills}
    category_names = dict((await db.execute(select(ExpenseCategory.id, ExpenseCategory.name).where(ExpenseCategory.id.in_(category_ids)))).all())
    store_names = dict((await db.execute(select(Store.id, Store.name).where(Store.id.in_(store_ids)))).all())
    today = as_of or datetime.now(_store_timezone(context.store)).date()
    reads: list[SupplierBillRead] = []
    for bill in bills:
        open_bill = bill.status == "open"
        overdue_days = max(0, (today - bill.due_on).days) if open_bill else 0
        reads.append(
            SupplierBillRead(
                id=bill.id,
                store_id=bill.store_id,
                store_name=store_names.get(bill.store_id),
                supplier_id=bill.supplier_id,
                vendor_name=bill.vendor_name,
                category_id=bill.category_id,
                category_name=category_names.get(bill.category_id, "Uncategorized"),
                invoice_number=bill.invoice_number,
                issued_on=bill.issued_on,
                due_on=bill.due_on,
                amount=bill.amount,
                tax_amount=bill.tax_amount,
                currency_code=bill.currency_code,
                status=bill.status,
                paid_on=bill.paid_on,
                payment_method=bill.payment_method,
                expense_id=bill.expense_id,
                notes=bill.notes,
                days_overdue=overdue_days,
                is_overdue=bool(open_bill and bill.due_on < today),
                created_at=bill.created_at,
            )
        )
    return reads


async def _supplier_bill_read(db: AsyncSession, context: StoreContext, bill: SupplierBill) -> SupplierBillRead:
    return (await _supplier_bill_reads(db, context, [bill]))[0]


async def _bill_vendor(db: AsyncSession, membership: Membership, supplier_id: UUID | None, vendor_name: str | None) -> tuple[UUID | None, str]:
    if supplier_id is not None:
        supplier = (await db.execute(select(Supplier).where(Supplier.id == supplier_id, Supplier.company_id == membership.company_id))).scalar_one_or_none()
        if not supplier:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown supplier")
        return supplier.id, (vendor_name or "").strip()[:180] or supplier.name
    name = (vendor_name or "").strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Enter a vendor or choose a supplier")
    return None, name[:180]


async def _bill_category(db: AsyncSession, membership: Membership, category_id: UUID) -> ExpenseCategory:
    category = (
        await db.execute(
            select(ExpenseCategory).where(
                ExpenseCategory.id == category_id,
                ExpenseCategory.company_id == membership.company_id,
                ExpenseCategory.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not category:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose an active expense category")
    return category


@router.get("/supplier-bills", response_model=list[SupplierBillRead], tags=["bills"])
async def list_supplier_bills(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
) -> list[SupplierBillRead]:
    statement = select(SupplierBill).where(
        SupplierBill.company_id == membership.company_id,
        SupplierBill.store_id == context.store.id,
    )
    if status_filter:
        if status_filter not in SUPPLIER_BILL_STATUSES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown bill status")
        statement = statement.where(SupplierBill.status == status_filter)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        statement = statement.where(or_(SupplierBill.vendor_name.ilike(needle), SupplierBill.invoice_number.ilike(needle)))
    bills = (await db.execute(statement.order_by(SupplierBill.due_on.asc(), SupplierBill.created_at.desc()).limit(300))).scalars().all()
    return await _supplier_bill_reads(db, context, list(bills))


@router.post("/supplier-bills", response_model=SupplierBillRead, status_code=status.HTTP_201_CREATED, tags=["bills"])
async def create_supplier_bill(
    payload: SupplierBillCreateRequest,
    context: StoreContext = Depends(get_store_context),
    membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> SupplierBillRead:
    category = await _bill_category(db, membership, payload.category_id)
    supplier_id, vendor_name = await _bill_vendor(db, membership, payload.supplier_id, payload.vendor_name)
    invoice_number = payload.invoice_number.strip()
    if not invoice_number:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invoice_number is required")
    bill = SupplierBill(
        company_id=membership.company_id,
        store_id=context.store.id,
        supplier_id=supplier_id,
        vendor_name=vendor_name,
        category_id=category.id,
        invoice_number=invoice_number[:80],
        issued_on=payload.issued_on,
        due_on=payload.due_on,
        amount=payload.amount,
        tax_amount=payload.tax_amount,
        currency_code=context.store.currency_code,
        status="open",
        notes=(payload.notes or "").strip() or None,
        created_by=context.user.id,
    )
    db.add(bill)
    await db.flush()
    await log_audit(db, membership, context.store.id, "supplier_bill_recorded", "supplier_bill", entity_id=bill.id, details={"vendor": bill.vendor_name, "invoice": bill.invoice_number, "amount": str(bill.amount), "due_on": bill.due_on.isoformat()}, user=context.user)
    await db.commit()
    await db.refresh(bill)
    return await _supplier_bill_read(db, context, bill)


@router.patch("/supplier-bills/{bill_id}", response_model=SupplierBillRead, tags=["bills"])
async def update_supplier_bill(
    bill_id: UUID,
    payload: SupplierBillUpdateRequest,
    context: StoreContext = Depends(get_store_context),
    membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> SupplierBillRead:
    bill = (await db.execute(select(SupplierBill).where(SupplierBill.id == bill_id, SupplierBill.company_id == membership.company_id, SupplierBill.store_id == context.store.id))).scalar_one_or_none()
    if not bill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
    if bill.status != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only an open bill can be edited")
    if payload.category_id is not None:
        category = await _bill_category(db, membership, payload.category_id)
        bill.category_id = category.id
    if payload.vendor_name is not None:
        name = payload.vendor_name.strip()
        if not name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="vendor_name cannot be empty")
        bill.vendor_name = name[:180]
    if payload.invoice_number is not None:
        number = payload.invoice_number.strip()
        if not number:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invoice_number cannot be empty")
        bill.invoice_number = number[:80]
    if payload.issued_on is not None:
        bill.issued_on = payload.issued_on
    if payload.due_on is not None:
        bill.due_on = payload.due_on
    if payload.amount is not None:
        bill.amount = payload.amount
    if payload.tax_amount is not None:
        bill.tax_amount = payload.tax_amount
    if "notes" in payload.model_fields_set:
        bill.notes = (payload.notes or "").strip()[:500] or None
    if bill.due_on < bill.issued_on:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="due_on cannot be before issued_on")
    if bill.tax_amount > bill.amount:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="tax_amount cannot be greater than amount")
    await db.commit()
    await db.refresh(bill)
    return await _supplier_bill_read(db, context, bill)


@router.post("/supplier-bills/{bill_id}/pay", response_model=SupplierBillRead, tags=["bills"])
async def pay_supplier_bill(
    bill_id: UUID,
    payload: SupplierBillPayRequest,
    context: StoreContext = Depends(get_store_context),
    membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> SupplierBillRead:
    """Pay a bill and record the cost in the expense ledger.

    The expense is dated on the bill's issue date, so it replaces the bill's
    accrued line in the period the cost belongs to. The cash-flow statement reads
    the expense's entry time, so the cash leaves the drawer on the payment date.
    Paying the bill therefore reclassifies the cost without counting it twice.
    """
    bill = (await db.execute(select(SupplierBill).where(SupplierBill.id == bill_id, SupplierBill.company_id == membership.company_id, SupplierBill.store_id == context.store.id))).scalar_one_or_none()
    if not bill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
    if bill.status != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only an open bill can be paid")
    reference = (payload.reference or "").strip()[:80] or bill.invoice_number
    expense = Expense(
        company_id=membership.company_id,
        store_id=bill.store_id,
        category_id=bill.category_id,
        spent_on=bill.issued_on,
        amount=bill.amount,
        tax_amount=bill.tax_amount,
        currency_code=bill.currency_code,
        payee=bill.vendor_name,
        payment_method=payload.payment_method,
        reference=reference,
        note=bill.notes,
        status="posted",
        created_by=context.user.id,
        approved_by=context.user.id,
        approved_at=now_utc(),
    )
    db.add(expense)
    await db.flush()
    bill.status = "paid"
    bill.paid_on = payload.paid_on
    bill.payment_method = payload.payment_method
    bill.expense_id = expense.id
    await log_audit(db, membership, context.store.id, "supplier_bill_paid", "supplier_bill", entity_id=bill.id, details={"vendor": bill.vendor_name, "invoice": bill.invoice_number, "amount": str(bill.amount), "paid_on": payload.paid_on.isoformat(), "expense_id": str(expense.id)}, user=context.user)
    await db.commit()
    await db.refresh(bill)
    return await _supplier_bill_read(db, context, bill)


@router.post("/supplier-bills/{bill_id}/void", response_model=SupplierBillRead, tags=["bills"])
async def void_supplier_bill(
    bill_id: UUID,
    context: StoreContext = Depends(get_store_context),
    membership: Membership = expenses_manage_roles,
    db: AsyncSession = Depends(get_db),
) -> SupplierBillRead:
    bill = (await db.execute(select(SupplierBill).where(SupplierBill.id == bill_id, SupplierBill.company_id == membership.company_id, SupplierBill.store_id == context.store.id))).scalar_one_or_none()
    if not bill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
    if bill.status != "open":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only an open bill can be voided")
    bill.status = "void"
    await log_audit(db, membership, context.store.id, "supplier_bill_voided", "supplier_bill", entity_id=bill.id, details={"vendor": bill.vendor_name, "invoice": bill.invoice_number, "amount": str(bill.amount)}, user=context.user)
    await db.commit()
    await db.refresh(bill)
    return await _supplier_bill_read(db, context, bill)


@router.get("/reports/bills-due", response_model=BillsDueReport, tags=["bills"])
async def report_bills_due(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    as_of_date: date | None = Query(default=None),
    horizon_days: int = Query(default=30, ge=1, le=365),
) -> BillsDueReport:
    """Open bills, what is overdue, and what falls due inside the horizon."""
    today = as_of_date or datetime.now(_store_timezone(context.store)).date()
    bills = list(
        (
            await db.execute(
                select(SupplierBill).where(
                    SupplierBill.company_id == membership.company_id,
                    SupplierBill.store_id == context.store.id,
                    SupplierBill.status == "open",
                ).order_by(SupplierBill.due_on.asc(), SupplierBill.created_at.asc())
            )
        ).scalars().all()
    )
    reads = await _supplier_bill_reads(db, context, bills, today)
    places = await _store_money_places(db, context.store)
    horizon_end = today + timedelta(days=horizon_days)

    def money(value: Decimal) -> Decimal:
        return round_money(value, places)

    buckets: dict[str, dict] = {label: {"amount": Decimal("0"), "count": 0} for label in ("Current", "1-30 days", "31-60 days", "61-90 days", "90+ days")}
    vendors: dict[str, dict] = {}
    total_open = Decimal("0")
    total_overdue = Decimal("0")
    total_due_soon = Decimal("0")
    overdue_count = 0
    due_soon_count = 0
    for bill in bills:
        total_open += bill.amount
        overdue = bill.due_on < today
        if overdue:
            total_overdue += bill.amount
            overdue_count += 1
            days = (today - bill.due_on).days
            label = "1-30 days" if days <= 30 else "31-60 days" if days <= 60 else "61-90 days" if days <= 90 else "90+ days"
        else:
            label = "Current"
            if bill.due_on <= horizon_end:
                total_due_soon += bill.amount
                due_soon_count += 1
        buckets[label]["amount"] += bill.amount
        buckets[label]["count"] += 1
        vendor = vendors.setdefault(bill.vendor_name, {"open": Decimal("0"), "overdue": Decimal("0"), "count": 0})
        vendor["open"] += bill.amount
        if overdue:
            vendor["overdue"] += bill.amount
        vendor["count"] += 1
    return BillsDueReport(
        as_of_date=today,
        horizon_days=horizon_days,
        currency_code=context.store.currency_code,
        total_open=money(total_open),
        open_count=len(bills),
        total_overdue=money(total_overdue),
        overdue_count=overdue_count,
        total_due_soon=money(total_due_soon),
        due_soon_count=due_soon_count,
        aging=[BillAgingBucket(label=label, amount=money(entry["amount"]), count=entry["count"]) for label, entry in buckets.items()],
        by_vendor=[
            BillVendorRow(vendor_name=name, open_total=money(entry["open"]), overdue_total=money(entry["overdue"]), count=entry["count"])
            for name, entry in sorted(vendors.items(), key=lambda item: item[1]["open"], reverse=True)
        ],
        bills=reads,
    )

@router.get("/reports/consolidated/profit-loss.csv", tags=["reports"])
async def report_consolidated_profit_loss_csv(
    membership: Membership = manager_roles,
    db: AsyncSession = Depends(get_db),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    store_ids: list[UUID] | None = Query(default=None),
) -> Response:
    """The consolidated statement, translated to the base currency, as CSV."""
    report = await consolidated_profit_loss(membership=membership, db=db, from_date=from_date, to_date=to_date, store_ids=store_ids)
    lines: list[str] = []

    def row(*cells: object) -> None:
        lines.append(",".join(_csv_cell(cell) for cell in cells))

    row("Chmaba consolidated profit & loss", report.from_date, report.to_date)
    row("Base currency", report.base_currency_code)
    row("Stores", report.stores_count)
    row()
    row("Statement")
    row("Revenue", report.revenue)
    row("Cost of goods sold", report.cost_of_goods)
    row("Gross profit", report.gross_profit)
    row("Warranty claims", report.warranty_claims)
    row("Supplier warranty credits", report.warranty_supplier_credits)
    row("Stock written off", report.write_offs)
    row("Contribution", report.contribution_profit)
    row("Store expenses", report.store_expenses)
    row("Company-wide expenses", report.company_expenses)
    row("Operating expenses", report.expenses_total)
    row("Unpaid bills (accrued)", report.accrued_bills)
    row("Net profit", report.net_profit)
    row()
    row("By store", "Revenue", "Cost of goods", "Gross profit", "Warranty", "Credits", "Write-offs", "Expenses", "Unpaid bills", "Net profit")
    for store in report.per_store:
        row(
            store.store_name,
            store.revenue,
            store.cost_of_goods,
            store.gross_profit,
            store.warranty_claims,
            store.warranty_supplier_credits,
            store.write_offs,
            store.expenses,
            store.accrued_bills,
            store.net_profit,
        )
    content = "\ufeff" + "\n".join(lines) + "\n"
    filename = f"consolidated-profit-loss-{report.from_date}-{report.to_date}.csv"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/reports/bills-due.csv", tags=["reports"])
async def report_bills_due_csv(
    context: StoreContext = Depends(get_store_context_read),
    membership: Membership = expenses_view_roles,
    db: AsyncSession = Depends(get_db),
    as_of_date: date | None = Query(default=None),
    horizon_days: int = Query(default=30, ge=1, le=365),
) -> Response:
    """The open-bill aging schedule as CSV."""
    report = await report_bills_due(context=context, membership=membership, db=db, as_of_date=as_of_date, horizon_days=horizon_days)
    lines: list[str] = []

    def row(*cells: object) -> None:
        lines.append(",".join(_csv_cell(cell) for cell in cells))

    row("Chmaba bills due", report.as_of_date)
    row("Currency", report.currency_code)
    row("Horizon days", report.horizon_days)
    row()
    row("Summary")
    row("Open bills", report.total_open, report.open_count)
    row("Overdue", report.total_overdue, report.overdue_count)
    row("Due within horizon", report.total_due_soon, report.due_soon_count)
    row()
    row("Aging", "Amount", "Count")
    for bucket in report.aging:
        row(bucket.label, bucket.amount, bucket.count)
    row()
    row("By vendor", "Open total", "Overdue total", "Count")
    for vendor in report.by_vendor:
        row(vendor.vendor_name, vendor.open_total, vendor.overdue_total, vendor.count)
    row()
    row("Open bills", "Invoice", "Category", "Issued", "Due", "Days overdue", "Amount", "Currency", "Status")
    for bill in report.bills:
        row(
            bill.vendor_name,
            bill.invoice_number,
            bill.category_name,
            bill.issued_on,
            bill.due_on,
            bill.days_overdue,
            bill.amount,
            bill.currency_code,
            "overdue" if bill.is_overdue else "open",
        )
    content = "\ufeff" + "\n".join(lines) + "\n"
    filename = f"bills-due-{report.as_of_date}.csv"
    return Response(content=content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
