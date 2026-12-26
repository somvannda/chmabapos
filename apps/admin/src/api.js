import { ApiError, createApiClient } from "@chmaba/api-client";
import { AUTH_EXPIRED_EVENT, isSessionExpired } from "./lib/authSession";
import { createRefreshCoordinator } from "./lib/refreshCoordinator";

const API_BASE_URL = (import.meta.env.VITE_API_URL || `${window.location.origin}/api/v1`).replace(/\/$/, "");

// Kept as a named export for existing callers; it is the shared client's error.
export const APIError = ApiError;

const client = createApiClient({
  baseUrl: API_BASE_URL,
  onUnauthorized: (status, token) => {
    // A 401 on a request that carried a token means the short-lived access
    // token aged out (or the session was revoked). Let the shell decide whether
    // to refresh or return to sign-in instead of leaving stale views retrying.
    if (isSessionExpired(status, token) && typeof window !== "undefined") {
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
  },
});
const request = client.request;

// One rotation at a time so a burst of 401s cannot replay the pre-rotation
// cookie and revoke the session. See lib/refreshCoordinator.js.
const refreshSession = createRefreshCoordinator(() => request("/auth/refresh", { method: "POST" }));

const json = (method, body) => ({ method, body: JSON.stringify(body) });

export const api = {
  baseUrl: API_BASE_URL,
  register: (body) => request("/auth/register", json("POST", body)),
  verifyEmail: (token, verificationId) => request("/auth/verify-email", json("POST", { token, verification_id: verificationId || undefined })),
  login: (body) => request("/auth/login", json("POST", body)),
  refreshSession,
  logout: () => request("/auth/logout", { method: "POST" }),
  requestPasswordReset: (email) => request("/auth/request-password-reset", json("POST", { email })),
  resetPassword: (body) => request("/auth/reset-password", json("POST", body)),
  me: (token) => request("/auth/me", { token }),
  updateProfile: (token, body) => request("/auth/me", { ...json("PATCH", body), token }),
  updatePreferences: (token, preferences) => request("/auth/me/preferences", { ...json("PATCH", { preferences }), token }),
  changePassword: (token, body) => request("/auth/change-password", { ...json("POST", body), token }),
  setupWorkspace: (token, body) => request("/workspaces/setup", { ...json("POST", body), token }),
  currentWorkspace: (token, storeId) => request("/workspaces/current", { token, storeId }),
  updateCompany: (token, body) => request("/company", { ...json("PATCH", body), token }),
  stores: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/stores${query.toString() ? `?${query}` : ""}`, { token });
  },
  updateStore: (token, storeId, body) => request(`/stores/${storeId}`, { ...json("PATCH", body), token }),
  createStore: (token, body) => request("/stores", { ...json("POST", body), token }),
  plans: () => request("/plans"),
  currencies: () => request("/currencies"),
  companyCurrencies: (token) => request("/settings/currencies", { token }),
  updateCompanyCurrencies: (token, body) => request("/settings/currencies", { ...json("PUT", body), token }),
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
  deleteProduct: (token, storeId, id) => request(`/products/${id}`, { method: "DELETE", token, storeId }),
  inventory: (token, storeId, lowStock = false) => request(`/inventory${lowStock ? "?low_stock=true" : ""}`, { token, storeId }),
  transferStock: (token, storeId, body) => request("/inventory/transfers", { ...json("POST", body), token, storeId }),
  adjustInventory: (token, storeId, productId, body) => request(`/inventory/${productId}`, { ...json("PATCH", body), token, storeId }),
  restockInventory: (token, storeId, productId, body) => request(`/inventory/${productId}/restock`, { ...json("POST", body), token, storeId }),
  createOrder: (token, storeId, body) => request("/orders", { ...json("POST", body), token, storeId }),
  orders: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/orders${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },
  cancelOrder: (token, storeId, id) => request(`/orders/${id}/cancel`, { ...json("POST", {}), token, storeId }),
  order: (token, storeId, id) => request(`/orders/${id}`, { token, storeId }),
  completeMockPayment: (externalId) => request(`/mock/chamabapay/${externalId}/complete`, { ...json("POST", {}) }),
  heldOrders: (token, storeId) => request("/held-orders", { token, storeId }),
  createHeldOrder: (token, storeId, body) => request("/held-orders", { ...json("POST", body), token, storeId }),
  deleteHeldOrder: (token, storeId, id) => request(`/held-orders/${id}`, { method: "DELETE", token, storeId }),
  orderRefunds: (token, storeId, orderId) => request(`/orders/${orderId}/refunds`, { token, storeId }),
  refundOrder: (token, storeId, orderId, body) => request(`/orders/${orderId}/refund`, { ...json("POST", body), token, storeId }),
  emailReceipt: (token, storeId, orderId) => request(`/orders/${orderId}/email-receipt`, { ...json("POST", {}), token, storeId }),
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
  createCustomer: (token, body) => request("/customers", { ...json("POST", body), token }),
  updateCustomer: (token, id, body) => request(`/customers/${id}`, { ...json("PATCH", body), token }),
  deleteCustomer: (token, id) => request(`/customers/${id}`, { method: "DELETE", token }),
  customerDetail: (token, id) => request(`/customers/${id}`, { token }),
  reportSummary: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/summary${query.toString() ? `?${query}` : ""}`, { token, storeId });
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
  subscription: (token) => request("/billing/subscription", { token }),
  billingPayments: (token) => request("/billing/payments", { token }),
  billingCheckout: (token, body) => request("/billing/checkout", { ...json("POST", body), token }),
  adminOverview: (token) => request("/admin/overview", { token }),
  adminFunnel: (token, days) => request(`/admin/funnel${days ? `?days=${days}` : ""}`, { token }),
  adminJourneyFunnel: (token, days) => request(`/admin/journeys/funnel${days ? `?days=${days}` : ""}`, { token }),
  adminJourneyFunnelCsv: async (token, days = 30) => {
    const response = await fetch(`${API_BASE_URL}/admin/journeys/funnel/export?days=${days}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) throw new Error(`Could not export the funnel (${response.status})`);
    return response.blob();
  },
  adminJourneyStalled: (token, days = 30, limit = 100) => request(`/admin/journeys/stalled?days=${days}&limit=${limit}`, { token }),
  adminJourneyBreakdown: (token, by, days = 30) => request(`/admin/journeys/funnel/breakdown?by=${encodeURIComponent(by)}&days=${days}`, { token }),
  adminJourneyHealth: (token, hours = 24) => request(`/admin/journeys/health?hours=${hours}`, { token }),
  adminJourneyWhy: (token, stage, days = 30) => request(`/admin/journeys/why?stage=${encodeURIComponent(stage)}&days=${days}`, { token }),
  adminJourneySessions: (token, stage, days = 30, limit = 50) => request(`/admin/journeys/sessions?stage=${encodeURIComponent(stage)}&days=${days}&limit=${limit}`, { token }),
  adminJourneySession: (token, id) => request(`/admin/journeys/sessions/${encodeURIComponent(id)}`, { token }),
  adminJourneyDigest: (token, days = 30) => request(`/admin/journeys/digest?days=${days}`, { token }),
  adminRunJourneyDigest: (token, days = 30) => request(`/admin/journeys/digest/run?days=${days}`, { ...json("POST", {}), token }),
  adminJourneyDigestDecision: (token, id, body) => request(`/admin/journeys/digest/${encodeURIComponent(id)}/decision`, { ...json("PATCH", body), token }),
  adminJourneyStepReview: (token, days = 30) => request(`/admin/journeys/step-review?days=${days}`, { token }),
  adminRunJourneyStepReview: (token, days = 30) => request(`/admin/journeys/step-review/run?days=${days}`, { ...json("POST", {}), token }),
  adminJourneyStepReviewDecision: (token, id, body) => request(`/admin/journeys/step-review/${encodeURIComponent(id)}/decision`, { ...json("PATCH", body), token }),
  adminJourneyExperiments: (token) => request("/admin/journeys/experiments", { token }),
  adminCreateJourneyExperiment: (token, body) => request("/admin/journeys/experiments", { ...json("POST", body), token }),
  adminSalesAnalytics: (token, days) => request(`/admin/sales-analytics${days ? `?days=${days}` : ""}`, { token }),
  adminRetention: (token, weeks) => request(`/admin/retention${weeks ? `?weeks=${weeks}` : ""}`, { token }),
  adminAttention: (token) => request("/admin/attention", { token }),
  adminSystemHealth: (token) => request("/admin/system-health", { token }),
  adminRunSystemHealth: (token) => request("/admin/system-health/run", { ...json("POST", {}), token }),
  adminSearch: (token, q) => request(`/admin/search?q=${encodeURIComponent(q)}`, { token }),
  adminExportUsersCsv: (token) => request("/admin/export/users.csv", { token }),
  adminExportCompaniesCsv: (token) => request("/admin/export/companies.csv", { token }),
  adminUsers: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/users${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateUser: (token, id, body) => request(`/admin/users/${id}`, { ...json("PATCH", body), token }),
  adminUserDetail: (token, id) => request(`/admin/users/${id}`, { token }),
  adminCompanies: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/companies${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateCompany: (token, id, body) => request(`/admin/companies/${id}`, { ...json("PATCH", body), token }),
  adminCompanyDetail: (token, id) => request(`/admin/companies/${id}`, { token }),
  adminStores: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/stores${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdateStore: (token, id, body) => request(`/admin/stores/${id}`, { ...json("PATCH", body), token }),
  adminSubscriptions: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/subscriptions${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminCompanySubscription: (token, companyId) => request(`/admin/companies/${companyId}/subscription`, { token }),
  adminManageCompanySubscription: (token, companyId, body) => request(`/admin/companies/${companyId}/subscription`, { ...json("POST", body), token }),
  adminBillingPayments: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/billing-payments${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminBillingAnalytics: (token) => request("/admin/billing-analytics", { token }),
  adminRefundBillingPayment: (token, paymentId, body) => request(`/admin/billing-payments/${paymentId}/refund`, { ...json("POST", body), token }),
  adminPaymentLinks: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/payment-links${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminUpdatePaymentLink: (token, scope, id, body) => request(`/admin/payment-links/${scope}/${id}`, { ...json("PATCH", body), token }),
  adminVerifyPaymentLink: (token, scope, id, body = {}) => request(`/admin/payment-links/${scope}/${id}/verify`, { ...json("POST", body), token }),
  adminSetPaymentLink: (token, scope, id, body) => request(`/admin/payment-links/${scope}/${id}/link`, { ...json("PUT", body), token }),
  adminRunPaymentTest: (token) => request("/admin/system-health/payment-test", { ...json("POST", {}), token }),
  chamabapaySettings: (token) => request("/admin/chamabapay-settings", { token }),
  updateChamabapaySettings: (token, body) => request("/admin/chamabapay-settings", { ...json("PATCH", body), token }),
  revealChamabapaySecret: (token, field) => request("/admin/chamabapay-settings/reveal", { ...json("POST", { field }), token }),
  gdtCsv: (token, storeId, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/reports/gdt-csv${query.toString() ? `?${query}` : ""}`, { token, storeId });
  },  suppliers: (token) => request("/suppliers", { token }),
  updateSupplier: (token, id, body) => request(`/suppliers/${id}`, { ...json("PATCH", body), token }),
  deleteSupplier: (token, id) => request(`/suppliers/${id}`, { method: "DELETE", token }),  purchases: (token, storeId) => request("/purchases", { token, storeId }),  createPurchase: (token, storeId, body) => request("/purchases", { ...json("POST", body), token, storeId }),  receivePurchase: (token, storeId, id) => request(`/purchases/${id}/receive`, { ...json("POST", {}), token, storeId }),
  cancelPurchase: (token, storeId, id) => request(`/purchases/${id}/cancel`, { ...json("POST", {}), token, storeId }),
  deletePurchase: (token, storeId, id) => request(`/purchases/${id}`, { method: "DELETE", token, storeId }),  createSupplier: (token, body) => request("/suppliers", { ...json("POST", body), token }),  adminActivity: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/activity${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminPlans: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/plans${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminCreatePlan: (token, body) => request("/admin/plans", { ...json("POST", body), token }),
  adminUpdatePlan: (token, code, body) => request(`/admin/plans/${code}`, { ...json("PATCH", body), token }),
  // The canonical capability catalog, so the plan editor cannot drift from the
  // keys the API actually gates on.
  planFeatures: () => request("/plans/features"),
  adminMailSettings: (token) => request("/admin/mail-settings", { token }),
  adminUpdateMailSettings: (token, body) => request("/admin/mail-settings", { ...json("PATCH", body), token }),
  adminSessionSettings: (token) => request("/admin/session-settings", { token }),
  adminUpdateSessionSettings: (token, body) => request("/admin/session-settings", { ...json("PATCH", body), token }),
  adminRevealMailSecret: (token, field = "api_key") => request("/admin/mail-settings/reveal", { ...json("POST", { field }), token }),
  adminTestMail: (token, to) => request("/admin/mail-settings/test", { ...json("POST", { to }), token }),
  adminAiSettings: (token) => request("/admin/ai-settings", { token }),
  adminUpdateAiSettings: (token, body) => request("/admin/ai-settings", { ...json("PATCH", body), token }),
  adminRevealAiSecret: (token) => request("/admin/ai-settings/reveal", { ...json("POST", {}), token }),
  adminTestAi: (token) => request("/admin/ai-settings/test", { ...json("POST", {}), token }),
  adminMailingDraft: (token, body) => request("/admin/mailing/draft", { ...json("POST", body), token }),
  adminMailingAudience: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/mailing/audience${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminMailingDrip: (token) => request("/admin/mailing/drip", { token }),
  adminUpdateMailingDrip: (token, body) => request("/admin/mailing/drip", { ...json("PUT", body), token }),
  adminRunMailingDrip: (token) => request("/admin/mailing/drip/run", { ...json("POST", {}), token }),
  adminRunMailingQueue: (token) => request("/admin/mailing/queue/run", { ...json("POST", {}), token }),
  adminMailingTokens: (token) => request("/admin/mailing/tokens", { token }),
  adminUploadMailingImage: (token, file) => {
    const body = new FormData();
    body.append("file", file);
    return request("/admin/mailing/images", { method: "POST", body, token });
  },
  adminMailingTemplates: (token) => request("/admin/mailing/templates", { token }),
  adminContacts: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/contacts${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminAgentTeam: (token) => request("/admin/agents", { token }),
  adminUpdateAgentConfig: (token, body) => request("/admin/agents/config", { ...json("PATCH", body), token }),
  adminSaveGoogleKey: (token, key) => request("/admin/agents/google-key", { ...json("PUT", { key }), token }),
  adminLeadGoogleDetails: (token, id) => request(`/admin/agents/leads/${id}/google`, { token }),
  adminUpdateSalesBot: (token, body) => request("/admin/agents/bot", { ...json("PATCH", body), token }),
  adminTelegramLink: (token) => request("/admin/agents/telegram-link", { method: "POST", token }),
  adminChannel: (token) => request("/admin/agents/channel", { token }),
  adminPostToChannel: (token, { text, silent, video, width, height, duration }) => {
    const form = new FormData();
    form.append("text", text);
    form.append("silent", String(silent));
    if (video) form.append("video", video, "video.mp4");
    for (const [key, value] of Object.entries({ width, height, duration })) if (value) form.append(key, String(value));
    return request("/admin/agents/channel/posts", { method: "POST", body: form, token });
  },
  adminBotChats: (token) => request("/admin/agents/bot/chats", { token }),
  adminLeadMessages: (token, id) => request(`/admin/agents/leads/${id}/messages`, { token }),
  adminReplyToLead: (token, id, body) => request(`/admin/agents/leads/${id}/messages`, { ...json("POST", { body }), token }),
  adminSetLeadBot: (token, id, state) => request(`/admin/agents/leads/${id}/bot`, { ...json("POST", { state }), token }),
  adminLeadSeries: (token) => request("/admin/agents/email-series", { token }),
  adminSaveLeadSeries: (token, body) => request("/admin/agents/email-series", { ...json("PUT", body), token }),
  adminPreviewLeadStep: (token, step) => request("/admin/agents/email-series/preview", { ...json("POST", step), token }),
  adminRunAgent: (token, agent) => request(`/admin/agents/${agent}/run`, { method: "POST", token }),
  adminAgentActions: (token, status) => request(`/admin/agents/actions?status=${status}`, { token }),
  adminApproveAgentAction: (token, id, body) => request(`/admin/agents/actions/${id}/approve`, { ...json("POST", { body }), token }),
  adminDismissAgentAction: (token, id) => request(`/admin/agents/actions/${id}/dismiss`, { method: "POST", token }),
  adminMarkAgentActionSent: (token, id) => request(`/admin/agents/actions/${id}/sent`, { method: "POST", token }),
  adminLeads: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/agents/leads?${query}`, { token });
  },
  adminCreateLead: (token, body) => request("/admin/agents/leads", { ...json("POST", body), token }),
  adminUpdateLead: (token, id, body) => request(`/admin/agents/leads/${id}`, { ...json("PATCH", body), token }),
  adminDeleteLead: (token, id) => request(`/admin/agents/leads/${id}`, { method: "DELETE", token }),
  adminImportLeads: (token, text) => request("/admin/agents/leads/import", { ...json("POST", { text }), token }),
  adminContactSummary: (token) => request("/admin/contacts/summary", { token }),
  adminContact: (token, id) => request(`/admin/contacts/${id}`, { token }),
  adminBulkContacts: (token, body) => request("/admin/contacts/bulk", { ...json("POST", body), token }),
  adminExportContacts: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/contacts/export${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminCreateContact: (token, body) => request("/admin/contacts", { ...json("POST", body), token }),
  adminUpdateContact: (token, id, body) => request(`/admin/contacts/${id}`, { ...json("PATCH", body), token }),
  adminDeleteContact: (token, id) => request(`/admin/contacts/${id}`, { method: "DELETE", token }),
  adminImportContacts: (token, file, updateExisting = true, consentConfirmed = false) => {
    const body = new FormData();
    body.append("file", file);
    body.append("update_existing", updateExisting ? "true" : "false");
    body.append("consent_confirmed", consentConfirmed ? "true" : "false");
    return request("/admin/contacts/import", { method: "POST", body, token });
  },
  adminCreateContactCategory: (token, body) => request("/admin/contact-categories", { ...json("POST", body), token }),
  adminUpdateContactCategory: (token, id, body) => request(`/admin/contact-categories/${id}`, { ...json("PATCH", body), token }),
  adminDeleteContactCategory: (token, id) => request(`/admin/contact-categories/${id}`, { method: "DELETE", token }),
  adminMailingEmails: (token) => request("/admin/mailing/emails", { token }),
  adminMailingEmailPreview: (token, key) => request(`/admin/mailing/emails/${encodeURIComponent(key)}/preview`, { token }),
  adminCreateMailingTemplate: (token, body) => request("/admin/mailing/templates", { ...json("POST", body), token }),
  adminUpdateMailingTemplate: (token, id, body) => request(`/admin/mailing/templates/${id}`, { ...json("PATCH", body), token }),
  adminDeleteMailingTemplate: (token, id) => request(`/admin/mailing/templates/${id}`, { method: "DELETE", token }),
  adminSendMailing: (token, body) => request("/admin/mailing/send", { ...json("POST", body), token }),
  adminMailingCampaigns: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/mailing/campaigns${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminMailingCampaign: (token, id) => request(`/admin/mailing/campaigns/${id}`, { token }),
  adminUpdateMailingCampaign: (token, id, body) => request(`/admin/mailing/campaigns/${id}`, { ...json("PATCH", body), token }),
  adminCancelMailingCampaign: (token, id) => request(`/admin/mailing/campaigns/${id}/cancel`, { ...json("POST", {}), token }),
  adminMailingSends: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/mailing/sends${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminMailingTracking: (token) => request("/admin/mailing/tracking", { token }),
  adminMailingSuppressions: (token, limit = 100) => request(`/admin/mailing/suppressions?limit=${limit}`, { token }),
  adminDeleteMailingSuppression: (token, id) => request(`/admin/mailing/suppressions/${id}`, { method: "DELETE", token }),
  adminSupportInsights: (token, windowDays = 30) => request(`/admin/support/insights?window_days=${windowDays}`, { token }),
  adminSupportChatConversations: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/support/chat/conversations${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminSupportChatUnread: (token) => request("/admin/support/chat/unread-count", { token }),
  adminSupportChatPresence: (token) => request("/admin/support/chat/presence", { ...json("POST", {}), token }),
  adminSupportChatThread: (token, id, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/support/chat/conversations/${id}${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminSupportChatReply: (token, id, body) => request(`/admin/support/chat/conversations/${id}/messages`, { ...json("POST", body), token }),
  adminSupportChatDeleteMessage: (token, id, messageId) => request(`/admin/support/chat/conversations/${id}/messages/${messageId}`, { method: "DELETE", token }),
  adminSupportChatRecipients: (token, q = "") => request(`/admin/support/chat/recipients${q ? `?q=${encodeURIComponent(q)}` : ""}`, { token }),
  adminStartSupportChat: (token, body) => request("/admin/support/chat/conversations", { ...json("POST", body), token }),
  adminSuggestSupportOutreach: (token, body) => request("/admin/support/chat/outreach/suggest", { ...json("POST", body), token }),
  adminDraftSupportOutreach: (token, body) => request("/admin/support/chat/outreach/draft", { ...json("POST", body), token }),
  adminSupportOutreachGuides: (token, companyId) => request(`/admin/support/chat/outreach/guides?company_id=${encodeURIComponent(companyId)}`, { token }),
  adminUpdateSupportChat: (token, id, body) => request(`/admin/support/chat/conversations/${id}`, { ...json("PATCH", body), token }),
  adminSupportChatMarkRead: (token, id) => request(`/admin/support/chat/conversations/${id}/read`, { ...json("POST", {}), token }),
  adminSupportChatDelivered: (token, id) => request(`/admin/support/chat/conversations/${id}/delivered`, { ...json("POST", {}), token }),
  adminSupportChatTyping: (token, id) => request(`/admin/support/chat/conversations/${id}/typing`, { ...json("POST", {}), token }),
  adminSupportChatTypingState: (token, id) => request(`/admin/support/chat/conversations/${id}/typing`, { token }),
  adminSupportChatAiSuggest: (token, id) => request(`/admin/support/chat/conversations/${id}/ai-suggest`, { method: "POST", token }),
  adminSupportChatUpload: (token, id, file) => { const form = new FormData(); form.append("file", file); form.append("conversation_id", id); return request("/admin/support/chat/upload", { method: "POST", body: form, token }); },
  adminHelpArticles: (token) => request("/admin/help/articles", { token }),
  adminCreateHelpArticle: (token, body) => request("/admin/help/articles", { ...json("POST", body), token }),
  adminUpdateHelpArticle: (token, id, body) => request(`/admin/help/articles/${id}`, { ...json("PATCH", body), token }),
  adminDeleteHelpArticle: (token, id) => request(`/admin/help/articles/${id}`, { method: "DELETE", token }),
  adminGuideCategories: (token) => request("/admin/guide-categories", { token }),
  adminCreateGuideCategory: (token, body) => request("/admin/guide-categories", { ...json("POST", body), token }),
  adminUpdateGuideCategory: (token, id, body) => request(`/admin/guide-categories/${id}`, { ...json("PATCH", body), token }),
  adminDeleteGuideCategory: (token, id) => request(`/admin/guide-categories/${id}`, { method: "DELETE", token }),
  adminGuides: (token, params = {}) => {
    const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ""));
    return request(`/admin/guides${query.toString() ? `?${query}` : ""}`, { token });
  },
  adminCreateGuide: (token, body) => request("/admin/guides", { ...json("POST", body), token }),
  adminUpdateGuide: (token, id, body) => request(`/admin/guides/${id}`, { ...json("PATCH", body), token }),
  adminDeleteGuide: (token, id) => request(`/admin/guides/${id}`, { method: "DELETE", token }),
  adminSupportTickets: (token, status) => request(`/admin/support/tickets${status ? `?status=${status}` : ""}`, { token }),
  adminSupportTicket: (token, id) => request(`/admin/support/tickets/${id}`, { token }),
  adminUpdateSupportTicket: (token, id, body) => request(`/admin/support/tickets/${id}`, { ...json("PATCH", body), token }),
  adminReplySupportTicket: (token, id, body) => request(`/admin/support/tickets/${id}/reply`, { ...json("POST", body), token }),
  adminAiDraftSupportTicket: (token, id, body) => request(`/admin/support/tickets/${id}/ai-draft`, { ...json("POST", body), token }),
  adminAiSuggestSupportTicket: (token, id) => request(`/admin/support/tickets/${id}/ai-suggest`, { method: "POST", token }),
  adminUploadSupportAttachment: (token, ticketId, file) => { const form = new FormData(); form.append("file", file); form.append("ticket_id", ticketId); return request("/admin/support/attachments", { method: "POST", body: form, token }); },
};
