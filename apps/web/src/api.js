import { ApiError, createApiClient } from "@chmaba/api-client";
import { AUTH_EXPIRED_EVENT, isSessionExpired } from "./lib/authSession";
import { createRefreshCoordinator } from "./lib/refreshCoordinator";
import { analytics, networkEndpointKey, networkErrorCode, safeTrack } from "./lib/analytics";

const API_BASE_URL = (import.meta.env.VITE_API_URL || `${window.location.origin}/api/v1`).replace(/\/$/, "");

// Kept for existing callers; the shared client throws the same error type.
export const APIError = ApiError;

function formatErrorDetail(detail, status) {
  if (Array.isArray(detail)) {
    const messages = detail.map((entry) => {
      if (typeof entry === "string") return entry;
      const loc = Array.isArray(entry?.loc)
        ? entry.loc.filter((part) => !["body", "query", "path"].includes(part)).join(".")
        : "";
      const message = entry?.msg || entry?.message || "Invalid value";
      return loc ? `${loc}: ${message}` : message;
    }).filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  if (detail && typeof detail === "object") return detail.message || detail.msg || `Request failed (${status})`;
  return detail || `Request failed (${status})`;
}

const client = createApiClient({
  baseUrl: API_BASE_URL,
  formatError: (body, status) => formatErrorDetail(body?.detail, status),
  onUnauthorized: (status, token) => {
    // A 401 on a request that carried a token means the stored session is no
    // longer valid (expired/signed out elsewhere). Tell the app so it can
    // return to sign-in once instead of leaving stale screens retrying.
    if (isSessionExpired(status, token) && typeof window !== "undefined") {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
  },
  onRequestError: ({ method, path, status, body }) => {
    // A request key and a machine code: the path has its ids masked and its
    // query dropped, and the message is never read (it can quote an email).
    safeTrack(analytics, "error.network", {
      endpoint_key: networkEndpointKey(method, path),
      status,
      error_code: networkErrorCode(status, body),
      retry: false,
    });
  },
});

const request = client.request;

// Collapse the burst of 401s that follows an expired access token into one
// rotation; a second concurrent refresh would present the pre-rotation cookie
// and make the server revoke the whole session. See lib/refreshCoordinator.js.
const refreshSession = createRefreshCoordinator(() => request("/auth/refresh", { method: "POST" }));

const json = (method, body) => ({ method, body: JSON.stringify(body) });

export const api = {
  baseUrl: API_BASE_URL,
  register: (body) => request("/auth/register", json("POST", body)),
  verifyEmail: (token, verificationId) => request("/auth/verify-email", json("POST", { token, verification_id: verificationId || undefined })),
  resendVerification: (email) => request("/auth/resend-verification", json("POST", { email })),
  login: (body) => request("/auth/login", json("POST", body)),
  refreshSession,
  logout: () => request("/auth/logout", { method: "POST" }),
  requestPasswordReset: (email, turnstileToken) => request("/auth/request-password-reset", json("POST", { email, turnstile_token: turnstileToken || undefined })),
  resetPassword: (body) => request("/auth/reset-password", json("POST", body)),
  validateResetToken: (token) => request("/auth/reset-password/validate", json("POST", { token })),
  me: (token) => request("/auth/me", { token }),
  updateProfile: (token, body) => request("/auth/me", { ...json("PATCH", body), token }),
  updatePreferences: (token, preferences) => request("/auth/me/preferences", { ...json("PATCH", { preferences }), token }),
  changePassword: (token, body) => request("/auth/change-password", { ...json("POST", body), token }),
  setupWorkspace: (token, body) => request("/workspaces/setup", { ...json("POST", body), token }),
  currentWorkspace: (token, storeId) => request("/workspaces/current", { token, storeId }),
  workspaces: (token) => request("/workspaces", { token }),
  switchWorkspace: (token, companyId) => request("/workspaces/switch", { ...json("POST", { company_id: companyId }), token }),
  updateCompany: (token, body) => request("/company", { ...json("PATCH", body), token }),
  approvalPolicy: (token) => request("/approval-policy", { token }),
  updateApprovalPolicy: (token, body) => request("/approval-policy", { ...json("PUT", body), token }),
  verifyCompanyPaymentLink: (token) => request("/company/payment-link/verify", { ...json("POST", {}), token }),
  testScanCompanyPaymentLink: (token) => request("/company/payment-link/test-scan", { ...json("POST", {}), token }),
  testScanCompanyPaymentLinkStatus: (token, body) => request("/company/payment-link/test-scan/status", { ...json("POST", body), token }),
  stores: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/stores${query.toString() ? `?${query}` : ""}`, { token });
  },
  updateStore: (token, storeId, body) => request(`/stores/${storeId}`, { ...json("PATCH", body), token }),
  setStorePublicOrder: (token, storeId, body) => request(`/stores/${storeId}/public-order`, { ...json("PATCH", body), token }),
  // Accent presets for the store-page editor, served so the UI cannot offer one
  // the API would reject (see app/storefront.py).
  storefrontAccents: (token) => request("/storefront/accents", { token }),
  publicMenu: (storeToken) => request(`/public/order/${storeToken}`, {}),
  publicSubmitOrder: (storeToken, body) => request(`/public/order/${storeToken}`, { ...json("POST", body) }),
  publicOrderPayment: (storeToken, heldId) => request(`/public/order/${storeToken}/payment/${heldId}`, {}),
  publicRepairStatus: (repairToken) => request(`/public/repairs/${repairToken}`, {}),
  verifyStorePaymentLink: (token, storeId) => request(`/stores/${storeId}/payment-link/verify`, { ...json("POST", {}), token }),
  testScanStorePaymentLink: (token, storeId) => request(`/stores/${storeId}/payment-link/test-scan`, { ...json("POST", {}), token }),
  testScanStorePaymentLinkStatus: (token, storeId, body) => request(`/stores/${storeId}/payment-link/test-scan/status`, { ...json("POST", body), token }),
  createStore: (token, body) => request("/stores", { ...json("POST", body), token }),
  plans: () => request("/plans"),
  planFeatures: () => request("/plans/features"),
  recommendedPlan: (params = {}) => request(`/plans/recommended?${new URLSearchParams(params)}`),
  supportArticles: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/support/articles${query.toString() ? `?${query}` : ""}`, { token });
  },
  supportStarterPrompts: (token, language) => request(`/support/starter-prompts?language=${language || "en"}`, { token }),
  supportChat: (token, body, storeId) => request("/support/chat", { ...json("POST", body), token, storeId }),
  setupChecklist: (token, storeId) => request("/setup/checklist", { token, storeId }),
  supportConversations: (token) => request("/support/conversations", { token }),
  supportConversation: (token, id) => request(`/support/conversations/${id}`, { token }),
  supportDeleteConversation: (token, id) => request(`/support/conversations/${id}`, { method: "DELETE", token }),
  supportEscalate: (token, body, storeId) => request("/support/escalate", { ...json("POST", body), token, storeId }),
  supportChatConversations: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/support/chat/conversations${query.toString() ? `?${query}` : ""}`, { token });
  },
  supportChatThread: (token, id, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/support/chat/conversations/${id}${query.toString() ? `?${query}` : ""}`, { token });
  },
  supportChatStart: (token, body, storeId) => request("/support/chat/conversations", { ...json("POST", body), token, storeId }),
  supportChatSend: (token, id, body) => request(`/support/chat/conversations/${id}/messages`, { ...json("POST", body), token }),
  supportChatDeleteMessage: (token, id, messageId) => request(`/support/chat/conversations/${id}/messages/${messageId}`, { method: "DELETE", token }),
  supportChatHandoff: (token, id, body = {}) => request(`/support/chat/conversations/${id}/handoff`, { ...json("POST", body), token }),
  supportChatClose: (token, id) => request(`/support/chat/conversations/${id}/close`, { ...json("POST", {}), token }),
  supportChatMarkRead: (token, id) => request(`/support/chat/conversations/${id}/read`, { ...json("POST", {}), token }),
  supportChatDelivered: (token, id) => request(`/support/chat/conversations/${id}/delivered`, { ...json("POST", {}), token }),
  supportChatTyping: (token, id) => request(`/support/chat/conversations/${id}/typing`, { ...json("POST", {}), token }),
  supportChatTypingState: (token, id) => request(`/support/chat/conversations/${id}/typing`, { token }),
  supportChatUnreadCount: (token) => request("/support/chat/unread-count", { token }),
  supportChatAvailability: (token) => request("/support/chat/availability", { token }),
  supportChatUpload: (token, file) => { const form = new FormData(); form.append("file", file); return request("/support/chat/upload", { method: "POST", body: form, token }); },
  supportTickets: (token) => request("/support/tickets", { token }),
  supportTicket: (token, id) => request(`/support/tickets/${id}`, { token }),
  supportReplyTicket: (token, id, body) => request(`/support/tickets/${id}/reply`, { ...json("POST", body), token }),
  supportAiDraftTicket: (token, id, body) => request(`/support/tickets/${id}/ai-draft`, { ...json("POST", body), token }),
  uploadSupportAttachment: (token, file) => { const form = new FormData(); form.append("file", file); return request("/support/attachments", { method: "POST", body: form, token }); },
  supportFeedback: (token, body) => request("/support/feedback", { ...json("POST", body), token }),
  publicSalesBot: () => request("/public/sales-bot"),
  supportTelegramLink: (token) => request("/support/telegram-link", { method: "POST", token }),
  publicStats: () => request("/public/stats"),
  publicGuides: () => request("/public/guides"),
  publicGuideCategory: (categorySlug) => request(`/public/guides/${encodeURIComponent(categorySlug)}`),
  publicGuide: (categorySlug, guideSlug) => request(`/public/guides/${encodeURIComponent(categorySlug)}/${encodeURIComponent(guideSlug)}`),
  currencies: () => request("/currencies"),
  companyCurrencies: (token) => request("/settings/currencies", { token }),
  updateCompanyCurrencies: (token, body) => request("/settings/currencies", { ...json("PUT", body), token }),
  sessionPolicy: (token) => request("/settings/session", { token }),
  updateSessionPolicy: (token, body) => request("/settings/session", { ...json("PUT", body), token }),
  exchangeRates: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/exchange-rates${query.toString() ? `?${query}` : ""}`, { token });
  },
  quoteExchangeRate: (token, params) => {
    const { storeId, ...queryParams } = params;
    return request(`/exchange-rates/quote?${new URLSearchParams(queryParams)}`, { token, storeId });
  },
  createExchangeRate: (token, body) => request("/exchange-rates", { ...json("POST", body), token }),
  updateExchangeRate: (token, id, body) => request(`/exchange-rates/${id}`, { ...json("PATCH", body), token }),
  categories: (token) => request("/categories", { token }),
  createCategory: (token, body) => request("/categories", { ...json("POST", body), token }),
  updateCategory: (token, id, body) => request(`/categories/${id}`, { ...json("PATCH", body), token }),
  deleteCategory: (token, id) => request(`/categories/${id}`, { method: "DELETE", token }),
  products: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/products${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  createProduct: (token, storeId, body) => request("/products", { ...json("POST", body), token, storeId }),
  updateProduct: (token, storeId, id, body) => request(`/products/${id}`, { ...json("PATCH", body), token, storeId }),
  setProductVariants: (token, storeId, id, body) => request(`/products/${id}/variants`, { ...json("PUT", body), token, storeId }),
  productSerials: (token, storeId, id, params = {}) => { const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== "")); return request(`/products/${id}/serials${query.toString() ? `?${query}` : ""}`, { token, storeId }); },
  addProductSerials: (token, storeId, id, body) => request(`/products/${id}/serials`, { ...json("POST", body), token, storeId }),
  serialLookup: (token, params = {}) => { const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== "")); return request(`/serials?${query}`, { token }); },
  posSearch: (token, storeId, params = {}) => { const { signal, ...rest } = params; const query = new URLSearchParams(Object.entries(rest).filter(([, value]) => value !== undefined && value !== null && value !== "")); return request(`/pos/search?${query}`, { token, storeId, signal }); },
  attributeSuggestions: (token) => request("/catalog/attribute-suggestions", { token }),
  serialDetail: (token, serialId) => request(`/serials/${serialId}`, { token }),
  serialTickets: (token, serialId) => request(`/serials/${serialId}/tickets`, { token }),
  createSerialTicket: (token, storeId, serialId, body) => request(`/serials/${serialId}/tickets`, { ...json("POST", body), token, storeId }),
  updateSerialTicket: (token, storeId, ticketId, body) => request(`/tickets/${ticketId}`, { ...json("PATCH", body), token, storeId }),
  updateProductSerial: (token, storeId, id, body) => request(`/serials/${id}`, { ...json("PATCH", body), token, storeId }),
  deleteProductSerial: (token, storeId, id) => request(`/serials/${id}`, { method: "DELETE", token, storeId }),
  productBatches: (token, storeId, id) => request(`/products/${id}/batches`, { token, storeId }),
  uploadProductImage: (token, storeId, id, file) => { const form = new FormData(); form.append("file", file); return request(`/products/${id}/image`, { method: "POST", body: form, token, storeId }); },
  uploadVariantImage: (token, storeId, productId, variantId, file) => { const form = new FormData(); form.append("file", file); return request(`/products/${productId}/variants/${variantId}/image`, { method: "POST", body: form, token, storeId }); },
  serialPhotos: (token, storeId, serialId) => request(`/serials/${serialId}/photos`, { token, storeId }),
  uploadSerialPhoto: (token, storeId, serialId, file) => { const form = new FormData(); form.append("file", file); return request(`/serials/${serialId}/photos`, { method: "POST", body: form, token, storeId }); },
  deleteSerialPhoto: (token, storeId, photoId) => request(`/serial-photos/${photoId}`, { method: "DELETE", token, storeId }),
  mediaAssets: (token, params = {}) => { const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== "")); return request(`/media/assets${query.toString() ? `?${query}` : ""}`, { token }); },
  uploadMediaAsset: (token, file) => { const form = new FormData(); form.append("file", file); return request("/media/assets", { method: "POST", body: form, token }); },
  deleteMediaAsset: (token, id) => request(`/media/assets/${id}`, { method: "DELETE", token }),
  addProductBatches: (token, storeId, id, body) => request(`/products/${id}/batches`, { ...json("POST", body), token, storeId }),
  modifierGroups: (token) => request("/modifier-groups", { token }),
  createModifierGroup: (token, body) => request("/modifier-groups", { ...json("POST", body), token }),
  updateModifierGroup: (token, id, body) => request(`/modifier-groups/${id}`, { ...json("PATCH", body), token }),
  deleteModifierGroup: (token, id) => request(`/modifier-groups/${id}`, { method: "DELETE", token }),
  combos: (token) => request("/combos", { token }),
  createCombo: (token, body) => request("/combos", { ...json("POST", body), token }),
  updateCombo: (token, id, body) => request(`/combos/${id}`, { ...json("PATCH", body), token }),
  deleteCombo: (token, id) => request(`/combos/${id}`, { method: "DELETE", token }),
  deleteProduct: (token, storeId, id) => request(`/products/${id}`, { method: "DELETE", token, storeId }),
  clearSampleProducts: (token) => request("/workspace/sample-products/clear", { ...json("POST", {}), token }),
  // Options are named: a bare truthy argument once meant "low stock only", so the
  // paging object passed by the workspace silently hid every healthy item.
  inventory: (token, storeId, { lowStock = false, limit, offset } = {}) => {
    const query = new URLSearchParams();
    if (lowStock) query.set("low_stock", "true");
    if (limit) query.set("limit", String(limit));
    if (offset) query.set("offset", String(offset));
    return request(`/inventory${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  inventoryMovements: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/inventory/movements${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  transferStock: (token, storeId, body) => request("/inventory/transfers", { ...json("POST", body), token, storeId }),
  adjustInventory: (token, storeId, productId, body) => request(`/inventory/${productId}`, { ...json("PATCH", body), token, storeId }),
  expiringBatches: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/inventory/expiring-batches${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  restockInventory: (token, storeId, productId, body) => request(`/inventory/${productId}/restock`, { ...json("POST", body), token, storeId }),
  transferVariantStock: (token, storeId, productId, body) => request(`/inventory/${productId}/variant-transfer`, { ...json("POST", body), token, storeId }),
  createOrder: (token, storeId, body) => request("/orders", { ...json("POST", body), token, storeId }),
  orders: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/orders${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  ordersSummary: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/orders/summary${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  cancelOrder: (token, storeId, id, body = {}) => request(`/orders/${id}/cancel`, { ...json("POST", body), token, storeId }),
  markOrderPaid: (token, storeId, id, body = {}) => request(`/orders/${id}/mark-paid`, { ...json("POST", body), token, storeId }),
  recheckPendingPayments: (token, storeId) => request("/orders/recheck-payments", { ...json("POST", {}), token, storeId }),
  collectOrder: (token, storeId, id, body) => request(`/orders/${id}/collect`, { ...json("POST", body), token, storeId }),
  updateOrderPickup: (token, storeId, id, body) => request(`/orders/${id}/pickup`, { ...json("PATCH", body), token, storeId }),
  order: (token, storeId, id) => request(`/orders/${id}`, { token, storeId }),
  completeMockPayment: (externalId) => request(`/mock/chamabapay/${externalId}/complete`, { ...json("POST", {}) }),
  heldOrders: (token, storeId) => request("/held-orders", { token, storeId }),
  createHeldOrder: (token, storeId, body) => request("/held-orders", { ...json("POST", body), token, storeId }),
  deleteHeldOrder: (token, storeId, id) => request(`/held-orders/${id}`, { method: "DELETE", token, storeId }),
  mergeHeldOrder: (token, storeId, id, body) => request(`/held-orders/${id}/merge`, { ...json("POST", body), token, storeId }),
  splitHeldOrder: (token, storeId, id, body) => request(`/held-orders/${id}/split`, { ...json("POST", body), token, storeId }),
  updateHeldOrder: (token, storeId, id, body) => request(`/held-orders/${id}`, { ...json("PATCH", body), token, storeId }),
  transferHeldOrder: (token, storeId, id, body) => request(`/held-orders/${id}/transfer`, { ...json("POST", body), token, storeId }),
  fireHeldOrder: (token, storeId, id, body = {}) => request(`/held-orders/${id}/fire`, { ...json("POST", body), token, storeId }),
  updateHeldOrderLine: (token, storeId, id, body) => request(`/held-orders/${id}/items`, { ...json("PATCH", body), token, storeId }),
  tradeIns: (token, storeId) => request("/trade-ins", { token, storeId }),
  createTradeIn: (token, storeId, body) => request("/trade-ins", { ...json("POST", body), token, storeId }),
  voidTradeIn: (token, storeId, id) => request(`/trade-ins/${id}/void`, { ...json("POST", {}), token, storeId }),
  warrantyClaims: (token, storeId) => request("/warranty-claims", { token, storeId }),
  createWarrantyClaim: (token, storeId, body) => request("/warranty-claims", { ...json("POST", body), token, storeId }),
  decideWarrantyClaim: (token, storeId, id, body) => request(`/warranty-claims/${id}/decide`, { ...json("POST", body), token, storeId }),
  resolveWarrantyClaim: (token, storeId, id, body) => request(`/warranty-claims/${id}/resolve`, { ...json("POST", body), token, storeId }),
  recordWarrantySupplierCredit: (token, storeId, id, body) => request(`/warranty-claims/${id}/supplier-credit`, { ...json("POST", body), token, storeId }),
  repairOrders: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/repair-orders${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  repairOrder: (token, storeId, id) => request(`/repair-orders/${id}`, { token, storeId }),
  createRepairOrder: (token, storeId, body) => request("/repair-orders", { ...json("POST", body), token, storeId }),
  updateRepairOrder: (token, storeId, id, body) => request(`/repair-orders/${id}`, { ...json("PATCH", body), token, storeId }),
  addRepairOrderLine: (token, storeId, id, body) => request(`/repair-orders/${id}/lines`, { ...json("POST", body), token, storeId }),
  removeRepairOrderLine: (token, storeId, id, lineId) => request(`/repair-orders/${id}/lines/${lineId}`, { method: "DELETE", token, storeId }),
  repairOrderAction: (token, storeId, id, action, body = {}) => request(`/repair-orders/${id}/${action}`, { ...json("POST", body), token, storeId }),
  diningAreas: (token, storeId) => request("/dining/areas", { token, storeId }),
  createDiningArea: (token, storeId, body) => request("/dining/areas", { ...json("POST", body), token, storeId }),
  updateDiningArea: (token, storeId, id, body) => request(`/dining/areas/${id}`, { ...json("PATCH", body), token, storeId }),
  deleteDiningArea: (token, storeId, id) => request(`/dining/areas/${id}`, { method: "DELETE", token, storeId }),
  diningTables: (token, storeId) => request("/dining/tables", { token, storeId }),
  createDiningTable: (token, storeId, body) => request("/dining/tables", { ...json("POST", body), token, storeId }),
  updateDiningTable: (token, storeId, id, body) => request(`/dining/tables/${id}`, { ...json("PATCH", body), token, storeId }),
  deleteDiningTable: (token, storeId, id) => request(`/dining/tables/${id}`, { method: "DELETE", token, storeId }),
  rotateDiningTableQr: (token, storeId, id) => request(`/dining/tables/${id}/rotate-qr`, { ...json("POST", {}), token, storeId }),
  diningReservations: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/dining/reservations${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  createReservation: (token, storeId, body) => request("/dining/reservations", { ...json("POST", body), token, storeId }),
  updateReservation: (token, storeId, id, body) => request(`/dining/reservations/${id}`, { ...json("PATCH", body), token, storeId }),
  deleteReservation: (token, storeId, id) => request(`/dining/reservations/${id}`, { method: "DELETE", token, storeId }),
  orderRefunds: (token, storeId, orderId) => request(`/orders/${orderId}/refunds`, { token, storeId }),
  refundOrder: (token, storeId, orderId, body) => request(`/orders/${orderId}/refund`, { ...json("POST", body), token, storeId }),
  deliveries: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/deliveries${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  updateDelivery: (token, storeId, orderId, body) => request(`/orders/${orderId}/delivery`, { ...json("PATCH", body), token, storeId }),
  approvals: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/approvals${query.toString() ? `?${query}` : ""}`, { token });
  },
  approveApproval: (token, storeId, id, body = {}) => request(`/approvals/${id}/approve`, { ...json("POST", body), token, storeId }),
  rejectApproval: (token, id, body = {}) => request(`/approvals/${id}/reject`, { ...json("POST", body), token }),
  emailReceipt: (token, storeId, orderId) => request(`/orders/${orderId}/email-receipt`, { ...json("POST", {}), token, storeId }),
  qzCertificate: (token) => request("/printing/qz/certificate", { token }),
  qzSign: (token, toSign) => request("/printing/qz/sign", { ...json("POST", { request: toSign }), token }),
  customers: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/customers${query.toString() ? `?${query}` : ""}`, { token });
  },
  currentShift: (token, storeId) => request("/shifts/open", { token, storeId }),
  openShift: (token, storeId, body) => request("/shifts/open", { ...json("POST", body), token, storeId }),
  closeShift: (token, storeId, id, body) => request(`/shifts/${id}/close`, { ...json("POST", body), token, storeId }),
  shifts: (token, storeId) => request("/shifts", { token, storeId }),
  notifications: (token) => request("/notifications", { token }),
  markNotificationRead: (token, id) => request(`/notifications/${id}/read`, { ...json("PATCH", {}), token }),
  markAllNotificationsRead: (token) => request("/notifications/read-all", { ...json("POST", {}), token }),
  storeChatConversations: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/store-chat/conversations${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  storeChatThread: (token, storeId, id, params = {}) => {
    const query = params.before_seq != null ? `?before_seq=${Number(params.before_seq) || 0}` : "";
    return request(`/store-chat/conversations/${id}${query}`, { token, storeId });
  },
  storeChatReply: (token, storeId, id, body) => request(`/store-chat/conversations/${id}/messages`, { ...json("POST", body), token, storeId }),
  storeChatMarkRead: (token, storeId, id) => request(`/store-chat/conversations/${id}/read`, { ...json("POST", {}), token, storeId }),
  storeChatSetStatus: (token, storeId, id, status) => request(`/store-chat/conversations/${id}`, { ...json("PATCH", { status }), token, storeId }),
  storeChatUpdate: (token, storeId, id, patch) => request(`/store-chat/conversations/${id}`, { ...json("PATCH", patch), token, storeId }),
  storeChatReact: (token, storeId, id, messageId, emoji) => request(`/store-chat/conversations/${id}/messages/${messageId}/reactions`, { ...json("POST", { emoji }), token, storeId }),
  storeChatUpload: (token, storeId, id, file) => {
    const form = new FormData();
    form.append("file", file, file.name || "upload");
    return request(`/store-chat/conversations/${id}/upload`, { method: "POST", body: form, token, storeId });
  },
  storeChatUnreadCount: (token, storeId) => request("/store-chat/unread-count", { token, storeId }),
  storeChatAnalytics: (token, storeId, days = 30) => request(`/store-chat/analytics?days=${Number(days) || 30}`, { token, storeId }),
  storeChatTyping: (token, storeId, id) => request(`/store-chat/conversations/${id}/typing`, { ...json("POST", {}), token, storeId }),
  storeChatTypingState: (token, storeId, id) => request(`/store-chat/conversations/${id}/typing`, { token, storeId }),
  storeChatCannedReplies: (token, storeId) => request("/store-chat/canned-replies", { token, storeId }),
  storeChatCannedReplyCreate: (token, storeId, body) => request("/store-chat/canned-replies", { ...json("POST", body), token, storeId }),
  storeChatCannedReplyDelete: (token, storeId, id) => request(`/store-chat/canned-replies/${id}`, { method: "DELETE", token, storeId }),
  createCustomer: (token, body) => request("/customers", { ...json("POST", body), token }),
  updateCustomer: (token, id, body) => request(`/customers/${id}`, { ...json("PATCH", body), token }),
  deleteCustomer: (token, id) => request(`/customers/${id}`, { method: "DELETE", token }),
  customerDetail: (token, id) => request(`/customers/${id}`, { token }),
  adjustCustomerPoints: (token, id, delta) => request(`/customers/${id}/points`, { ...json("PATCH", { delta }), token }),
  reportSummary: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/summary${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  reportTransactionsCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (Array.isArray(value)) value.forEach((entry) => query.append(key, entry));
      else if (value !== undefined && value !== null && value !== "") query.append(key, value);
    });
    return request(`/reports/transactions.csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  marginReport: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/margin${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  customReport: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/custom${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  customReportAI: (token, storeId, query) => request("/reports/custom/ai", { token, storeId, ...json("POST", { query }) }),
  customReportInsights: (token, storeId, payload) => request("/reports/custom/insights", { token, storeId, ...json("POST", payload) }),
  conditionReport: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/condition${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  reservationsReport: (token, storeId) => request("/reports/reservations", { token, storeId }),
  profitLoss: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/profit-loss${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  cashFlow: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/cash-flow${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  profitLossCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/profit-loss.csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  expensesCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/expenses.csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  consolidatedProfitLoss: (token, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else query.append(key, value);
    });
    const queryString = query.toString();
    return request(`/reports/consolidated/profit-loss${queryString ? `?${queryString}` : ""}`, { token });
  },
  consolidatedProfitLossCsv: (token, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else query.append(key, value);
    });
    const queryString = query.toString();
    return request(`/reports/consolidated/profit-loss.csv${queryString ? `?${queryString}` : ""}`, { token });
  },
  consolidatedCashFlow: (token, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else query.append(key, value);
    });
    const queryString = query.toString();
    return request(`/reports/consolidated/cash-flow${queryString ? `?${queryString}` : ""}`, { token });
  },
  consolidatedCashFlowCsv: (token, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else query.append(key, value);
    });
    const queryString = query.toString();
    return request(`/reports/consolidated/cash-flow.csv${queryString ? `?${queryString}` : ""}`, { token });
  },
  expenseCategories: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/expense-categories${query.toString() ? `?${query}` : ""}`, { token });
  },
  createExpenseCategory: (token, body) => request("/expense-categories", { ...json("POST", body), token }),
  updateExpenseCategory: (token, id, body) => request(`/expense-categories/${id}`, { ...json("PATCH", body), token }),
  deleteExpenseCategory: (token, id) => request(`/expense-categories/${id}`, { method: "DELETE", token }),
  expenses: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/expenses${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  expense: (token, storeId, id) => request(`/expenses/${id}`, { token, storeId }),
  createExpense: (token, storeId, body) => request("/expenses", { ...json("POST", body), token, storeId }),
  updateExpense: (token, storeId, id, body) => request(`/expenses/${id}`, { ...json("PATCH", body), token, storeId }),
  deleteExpense: (token, storeId, id) => request(`/expenses/${id}`, { method: "DELETE", token, storeId }),
  submitExpense: (token, storeId, id) => request(`/expenses/${id}/submit`, { ...json("POST", {}), token, storeId }),
  voidExpense: (token, storeId, id) => request(`/expenses/${id}/void`, { ...json("POST", {}), token, storeId }),
  expenseBudgets: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/expense-budgets${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  setExpenseBudgets: (token, storeId, body) => request("/expense-budgets", { ...json("PUT", body), token, storeId }),
  expenseBudgetCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/expense-budget.csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  supplierBills: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/supplier-bills${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  createSupplierBill: (token, storeId, body) => request("/supplier-bills", { ...json("POST", body), token, storeId }),
  updateSupplierBill: (token, storeId, id, body) => request(`/supplier-bills/${id}`, { ...json("PATCH", body), token, storeId }),
  paySupplierBill: (token, storeId, id, body) => request(`/supplier-bills/${id}/pay`, { ...json("POST", body), token, storeId }),
  voidSupplierBill: (token, storeId, id) => request(`/supplier-bills/${id}/void`, { ...json("POST", {}), token, storeId }),
  billsDue: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/bills-due${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  billsDueCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/bills-due.csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  consolidatedReport: (token, params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value === undefined || value === null || value === "") return;
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else query.append(key, value);
    });
    const queryString = query.toString();
    return request(`/reports/consolidated${queryString ? `?${queryString}` : ""}`, { token });
  },
  team: (token) => request("/team", { token }),
  invite: (token, body) => request("/team/invitations", { ...json("POST", body), token }),
  teamInvitations: (token) => request("/team/invitations", { token }),
  deleteInvitation: (token, id) => request(`/team/invitations/${id}`, { method: "DELETE", token }),
  acceptTeamInvitation: (token, id) => request(`/team/invitations/${id}/accept-by-owner`, { ...json("POST", {}), token }),
  acceptInvitation: (body) => request("/team/invitations/accept", json("POST", body)),
  updateTeamMember: (token, membershipId, body) => request(`/team/${membershipId}`, { ...json("PATCH", body), token }),
  removeTeamMember: (token, membershipId) => request(`/team/${membershipId}`, { method: "DELETE", token }),
  permissions: (token) => request("/permissions", { token }),
  roles: (token) => request("/roles", { token }),
  createRole: (token, body) => request("/roles", { ...json("POST", body), token }),
  updateRole: (token, roleId, body) => request(`/roles/${roleId}`, { ...json("PATCH", body), token }),
  deleteRole: (token, roleId) => request(`/roles/${roleId}`, { method: "DELETE", token }),
  subscription: (token) => request("/billing/subscription", { token }),
  billingPayments: (token) => request("/billing/payments", { token }),
  billingReceipts: (token) => request("/billing/receipts", { token }),
  billingUsage: (token) => request("/billing/usage", { token }),
  billingCheckout: (token, body) => request("/billing/checkout", { ...json("POST", body), token }),
  billingCheckoutCancel: (token) => request("/billing/checkout", { method: "DELETE", token }),
  billingSchedule: (token, body) => request("/billing/schedule", { ...json("PUT", body), token }),
  billingScheduleClear: (token) => request("/billing/schedule", { method: "DELETE", token }),
  adminOverview: (token) => request("/admin/overview", { token }),
  adminUsers: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/users${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateUser: (token, id, body) => request(`/admin/users/${id}`, { ...json("PATCH", body), token }),
  adminCompanies: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/companies${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateCompany: (token, id, body) => request(`/admin/companies/${id}`, { ...json("PATCH", body), token }),
  adminStores: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/stores${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateStore: (token, id, body) => request(`/admin/stores/${id}`, { ...json("PATCH", body), token }),
  adminSubscriptions: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/subscriptions${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminPaymentLinks: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/payment-links${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdatePaymentLink: (token, scope, id, body) => request(`/admin/payment-links/${scope}/${id}`, { ...json("PATCH", body), token }),
  auditLogs: (token) => request("/audit-logs", { token }),
  gdtCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/gdt-csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },  suppliers: (token) => request("/suppliers", { token }),
  updateSupplier: (token, id, body) => request(`/suppliers/${id}`, { ...json("PATCH", body), token }),
  deleteSupplier: (token, id) => request(`/suppliers/${id}`, { method: "DELETE", token }),  purchases: (token, storeId) => request("/purchases", { token, storeId }),  createPurchase: (token, storeId, body) => request("/purchases", { ...json("POST", body), token, storeId }),  receivePurchase: (token, storeId, id, body = {}) => request(`/purchases/${id}/receive`, { ...json("POST", body), token, storeId }),
  updatePurchase: (token, storeId, id, body) => request(`/purchases/${id}`, { ...json("PATCH", body), token, storeId }),
  cancelPurchase: (token, storeId, id) => request(`/purchases/${id}/cancel`, { ...json("POST", {}), token, storeId }),
  correctPurchaseLineCost: (token, storeId, id, body) => request(`/purchases/${id}/lines/cost`, { ...json("PATCH", body), token, storeId }),
  deletePurchase: (token, storeId, id) => request(`/purchases/${id}`, { method: "DELETE", token, storeId }),  createSupplier: (token, body) => request("/suppliers", { ...json("POST", body), token }),
  adminAuditLogs: (token, limit = 50) => request(`/admin/audit-logs?limit=${limit}`, { token }),
  adminPlans: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/plans${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminCreatePlan: (token, body) => request("/admin/plans", { ...json("POST", body), token }),
  adminUpdatePlan: (token, code, body) => request(`/admin/plans/${code}`, { ...json("PATCH", body), token }),
};
