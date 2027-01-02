import { useState, useEffect, useRef } from "react";
import { AlignCenter, AlignLeft, AlignRight, Apple, Bell, BookOpen, Boxes, Building2, CalendarDays, Check, CheckCircle2, CircleDollarSign, Coffee, Download, ExternalLink, GripVertical, Image, Layers, LockKeyhole, Mail, Monitor, Pill, Plus, QrCode, Receipt, RefreshCw, RotateCcw, ShieldCheck, ShoppingCart, Shirt, Smartphone, Sparkles, Store, Trash2, UtensilsCrossed, Users, Wrench } from "lucide-react";
import { Field, Dropdown, Button, Badge, formatCurrencyAmount, Modal } from "../components/ui";
import { api } from "../api";
import { DATE_FORMAT_OPTIONS, TIME_FORMAT_OPTIONS, formatDate, formatDateWith, formatTimeWith } from "../lib/dateFormat";
import { countryOptions } from "../lib/countries";
import { MediaLibraryGrid, MediaLibraryModal } from "./media";
import { BUSINESS_TYPES, CAPABILITY_KEYS, CAPABILITY_PACKS } from "../lib/capabilities";
import { canEditSettingsSection } from "../lib/roleViews";
import { legacyOrderUrl, STOREFRONT_HOST, storefrontUrl } from "../lib/storefront";
import { slugProblem, slugifyName } from "../lib/storefrontSlug";
import { acceptOrdersPatch, defaultListedInDirectory, listingPatch, orderingPatch, storeListingState, storeListingSummary, storefrontGapNote } from "../lib/storeListing";
import { shrinkForUpload } from "../lib/imageUpload";
import { QRCodeSVG } from "qrcode.react";
import { tableQrSheetHtml } from "../lib/tableQrSheet";
import { analytics, lengthBucket, safeTrack } from "../lib/analytics";
import { StoreQrModal } from "./storeQr";
import {
  buildReceiptDemo,
  RECEIPT_SECTIONS,
  RECEIPT_LANG,
  RECEIPT_TRANSLATIONS,
  tLabel,
  RECEIPT_ALIGN,
  RECEIPT_SIZE,
  RECEIPT_SPAN,
  RECEIPT_FONTS,
  RECEIPT_FONT_STACKS,
  RECEIPT_ZOOM,
  normalizeLayoutSection,
  getReceiptLayout,
  ReceiptSheetBody,
  ReceiptLiveSheet,
  LabelInput,
  ReceiptsPane,
  ProfessionalSection,
  ReceiptProfessionalBody,
  ClassicSection,
  ReceiptClassicBody,
  ReceiptModal,
} from "./receipts";

function SettingsEditor({ title, fields, setFields, company = false, companySlug = "", onSave, loading }) {  const update = (field, value) => setFields((current) => ({ ...current, [field]: value }));  const slugValue = fields.slug || "";  const slugIssue = slugValue ? slugProblem(slugValue, { company }) : "";  const nameSuggestion = slugifyName(fields.name);  const slugPrefix = `${STOREFRONT_HOST}/${company ? "" : `${(companySlug || "").trim() || "your-business"}/`}`;  const slugPreview = `${slugPrefix}${slugValue || "your-address"}`;  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">{title}</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Changes save directly to your workspace.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]">{company ? <Building2 size={17} /> : <Store size={17} />}</div></div><div className="mt-7 space-y-4"><div className="grid gap-4 sm:grid-cols-2"><Field label={company ? "Company name" : "Store name"} value={fields.name} onChange={(event) => update("name", event.target.value)} />{company ? <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Country</span><Dropdown value={fields.country || ""} onChange={(v) => update("country", v)} options={countryOptions(fields.country)} placeholder="Select a country" /><span className="mt-1.5 block text-[11px] leading-4 text-[#92939d]">Used on receipts and reports.</span></label> : <Field label="Phone" value={fields.phone} onChange={(event) => update("phone", event.target.value)} />}</div><Field data-coach={company ? undefined : "store-address"} label="Address" value={fields.address} onChange={(event) => update("address", event.target.value)} />{!company && <Field label="Contact email" type="email" value={fields.email || ""} onChange={(event) => update("email", event.target.value)} />}{company && <><div className="grid gap-4 sm:grid-cols-2"><Field label="Business email" type="email" value={fields.email || ""} onChange={(event) => update("email", event.target.value)} /><Field label="Phone" value={fields.phone || ""} onChange={(event) => update("phone", event.target.value)} /></div><Field label="Tax ID (GDT)" value={fields.tax_id || ""} onChange={(event) => update("tax_id", event.target.value)} placeholder="e.g. 000 123 456 789" /><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Business type</span><Dropdown value={fields.vertical || "general"} onChange={(v) => update("vertical", v)} options={BUSINESS_TYPES} /><span className="mt-1.5 block text-[11px] leading-4 text-[#92939d]">Sets your default feature packs and how-to guidance. You can still override packs below.</span></label></>}{!company && <><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Timezone</span><Dropdown value={fields.timezone} onChange={(v) => update("timezone", v)} options={[{ value: "Asia/Phnom_Penh", label: "Asia/Phnom_Penh" }, { value: "Asia/Bangkok", label: "Asia/Bangkok" }, { value: "Asia/Singapore", label: "Asia/Singapore" }]} /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Service tax (%)</span><input data-coach="store-tax" type="number" min="0" max="100" step="0.01" value={fields.service_tax_rate} onChange={(event) => update("service_tax_rate", event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label></>}<div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><div className="flex flex-wrap items-center justify-between gap-2"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Web address</span>{nameSuggestion && nameSuggestion !== slugValue && <button type="button" onClick={() => update("slug", nameSuggestion)} className="text-[11px] font-bold text-[#6957f5] hover:underline">Use {company ? "business" : "store"} name</button>}</div><div className="mt-2 flex flex-col overflow-hidden rounded-lg border border-[#dfdfe8] bg-white focus-within:border-[#887bf3] sm:flex-row sm:items-stretch"><span className="flex shrink-0 items-center whitespace-nowrap border-b border-[#eeeeF2] bg-[#f7f7fa] px-3 py-2 text-[11px] font-semibold text-[#92939d] sm:border-b-0 sm:border-r sm:py-0">{slugPrefix}</span><input value={slugValue} onChange={(event) => update("slug", event.target.value.toLowerCase())} placeholder="your-address" aria-label="Web address" className="h-10 min-w-0 flex-1 px-3 text-xs outline-none" /></div><p className="mt-1.5 break-all text-[11px] font-semibold text-[#4f5059]">{slugPreview}</p>{slugIssue ? <p className="mt-1 text-[10px] font-semibold text-[#c2564b]">{slugIssue}</p> : <p className="mt-1 text-[10px] text-[#92939d]">Customers open your {company ? "stores" : "store page"} at this address. Old links keep working after a change.</p>}</div></div><div className="mt-8 flex justify-end border-t border-[#eeeeF2] pt-5"><Button data-coach={company ? undefined : "store-save"} onClick={onSave} disabled={loading || Boolean(slugIssue)}>{loading ? "Saving..." : "Save changes"} <Check size={14} /></Button></div></div>;}

function SettingsPanel({ section, notify }) {  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-6 text-center text-sm text-[#92939d]">{section}</div>;}

function MediaLibraryPane({ token, notify }) {  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Media library</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Images you have uploaded, reusable across products and variants.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Image size={17} /></div></div><div className="mt-6 border-t border-[#eeeeF2] pt-5"><MediaLibraryGrid token={token} notify={notify} maxHeightClass="max-h-[560px]" /></div></div>;}

function DateFormatCard({ workspace, onUpdateCompany, notify, loading }) {
  const company = workspace?.company || {};
  const [dateFormat, setDateFormat] = useState(company.date_format || "");
  const [timeFormat, setTimeFormat] = useState(company.time_format || "");
  useEffect(() => { setDateFormat(company.date_format || ""); }, [company.date_format]);
  useEffect(() => { setTimeFormat(company.time_format || ""); }, [company.time_format]);
  const sample = new Date();
  const preview = `${formatDateWith(sample, dateFormat)} ${formatTimeWith(sample, timeFormat)}`;
  const save = async () => {
    const result = await onUpdateCompany({ date_format: dateFormat, time_format: timeFormat });
    if (result) notify("Date & time format saved");
  };
  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Date & time</h3><p className="mt-1 max-w-xl text-xs leading-5 text-[#92939d]">Choose how dates and times appear across the app and on printed receipts. This applies to everyone in your workspace.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><CalendarDays size={17} /></div></div><div className="mt-6 grid gap-4 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Date format</span><Dropdown value={dateFormat} onChange={setDateFormat} options={DATE_FORMAT_OPTIONS} /><span className="mt-1.5 block text-[11px] leading-4 text-[#92939d]">Example: {formatDateWith(sample, dateFormat)}</span></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Time format</span><Dropdown value={timeFormat} onChange={setTimeFormat} options={TIME_FORMAT_OPTIONS} /><span className="mt-1.5 block text-[11px] leading-4 text-[#92939d]">Example: {formatTimeWith(sample, timeFormat)}</span></label></div><div className="mt-5 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-4 py-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Preview</p><p className="mt-1 text-sm font-extrabold text-[#303139]">{preview}</p></div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save date & time"} <Check size={14} /></Button></div></div>;
}

function StoreNotificationsCard({ workspace, onUpdateStore, notify, loading }) {  const prefs = workspace?.store?.preferences || {};const notifications = prefs.notifications || {};const options = [{ key: "sale_alert", label: "Email me on every sale", detail: "Email owners each time an order is completed" }, { key: "customer_receipt", label: "Email customers their receipt", detail: "Sent when the order has a customer email" }, { key: "daily_summary", label: "Daily sales summary", detail: "Sent to owner email at end of day" }, { key: "weekly_report", label: "Weekly sales summary", detail: "Every Monday with the week's totals" }, { key: "monthly_report", label: "Monthly sales summary", detail: "On the 1st with the previous month's totals" }, { key: "operations_digest", label: "Operations summary", detail: "Daily digest of approvals, reviews and transfers" }, { key: "warranty_expiry", label: "Warranty reminders", detail: "Weekly list of customer warranties about to expire" }, { key: "low_stock_alerts", label: "Low stock alerts", detail: "When a product drops below reorder point" }, { key: "online_order", label: "New online orders", detail: "When a customer submits an order from your online menu or QR" }, { key: "refund_activity", label: "Refund activity", detail: "When a manager records a refund" }, { key: "shift_reminders", label: "Shift reminders", detail: "When a shift has been open a long time" }, { key: "shift_report", label: "Shift close summary", detail: "Closing totals when a shift ends" }, { key: "team_activity", label: "Team activity", detail: "Member and permission changes" }];  const [form, setForm] = useState({ ...Object.fromEntries(options.map((option) => [option.key, Boolean(notifications[option.key])])), sale_alert_frequency: notifications.sale_alert_frequency === "daily" ? "daily" : "every_sale" });  const save = async () => { const updated = await onUpdateStore({ preferences: { ...prefs, notifications: { ...form } } }); if (updated) notify("Notification preferences saved"); };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Notifications</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Choose what gets pushed to this store.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Bell size={17} /></div></div><div className="mt-6 space-y-1">{form.sale_alert && <div className="flex items-center gap-3 border-b border-[#f0f0f3] py-4"><div className="flex-1"><p className="text-xs font-bold text-[#303139]">Sale alert frequency</p><p className="mt-1 text-[10px] text-[#92939d]">Every sale or one digest per day</p></div><select value={form.sale_alert_frequency || "every_sale"} onChange={(event) => setForm({ ...form, sale_alert_frequency: event.target.value })} className="h-9 rounded-xl border border-[#dfdfe8] bg-white px-2 text-xs font-semibold text-[#4f5059] outline-none focus:border-[#887bf3]"><option value="every_sale">Every sale</option><option value="daily">Daily digest</option></select></div>}{options.map((option) => <div key={option.key} className="flex items-center gap-3 border-b border-[#f0f0f3] py-4 last:border-0"><div className="flex-1"><p className="text-xs font-bold text-[#303139]">{option.label}</p><p className="mt-1 text-[10px] text-[#92939d]">{option.detail}</p></div><input type="checkbox" checked={Boolean(form[option.key])} onChange={(event) => setForm({ ...form, [option.key]: event.target.checked })} className="h-4 w-4 accent-[#6957f5]" /></div>)}</div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save preferences"} <Check size={14} /></Button></div></div>;}
function SettingsLoyaltyCard({ workspace, onUpdateStore, notify, loading }) {  const prefs = workspace?.store?.preferences || {};const [enabled, setEnabled] = useState(prefs.loyalty_enabled !== false);  const [rate, setRate] = useState(String(prefs.loyalty_pts_per_usd ?? 1));  const save = async () => { const updated = await onUpdateStore({ preferences: { ...prefs, loyalty_enabled: enabled, loyalty_pts_per_usd: Number(rate) || 0 } }); if (updated) notify("Loyalty settings saved"); };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Loyalty & rewards</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Control earning and value of customer points for this store.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Sparkles size={17} /></div></div><div className="mt-6 space-y-4"><label className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Enable loyalty points <span className="block text-[10px] font-normal text-[#92939d]">Award points on paid orders for attached customers.</span></span></label><label className="block max-w-xs"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Points per {workspace?.store?.currency_code || "USD"} spent</span><input type="number" min="0" step="1" value={rate} onChange={(event) => setRate(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" disabled={!enabled} /></label></div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save preferences"} <Check size={14} /></Button></div></div>;}

function PosPrefsPane({ workspace, onUpdateStore, notify, loading }) {  const prefs = workspace?.store?.preferences || {};const [form, setForm] = useState({ allow_discounts: prefs.allow_discounts !== false, allow_tip: prefs.allow_tip !== false, sale_sound: Boolean(prefs.sale_sound), chat_sound: Boolean(prefs.chat_sound), require_open_shift: Boolean(prefs.require_open_shift), auto_print_receipt: prefs.auto_print_receipt !== false, default_tender_method: prefs.default_tender_method === "khqr" ? "khqr" : "cash", print_method: ["browser", "kiosk", "qz"].includes(prefs.print_method) ? prefs.print_method : "browser", print_printers: { receipt: "", invoice: "", "z-report": "", ...(prefs.print_printers || {}) }, print_cash_drawer: Boolean(prefs.print_cash_drawer) });  const save = async () => { const updated = await onUpdateStore({ preferences: { ...prefs, ...form } }); if (updated) notify("POS preferences saved"); };const options = [{ key: "allow_discounts", label: "Allow discounts", detail: "Show the discount control on the register" }, { key: "allow_tip", label: "Allow tips", detail: "Let cashiers add an optional tip at checkout" }, { key: "sale_sound", label: "Sale completion sound", detail: "Play a short confirmation beep when a sale completes" }, { key: "chat_sound", label: "New message sound", detail: "Play a chime when a customer sends a chat message" }, { key: "auto_print_receipt", label: "Auto-print receipt", detail: "Print automatically after each sale, with no print dialog" }, { key: "require_open_shift", label: "Require an open shift to sell", detail: "Block charging until a register shift is opened" }];  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Point of sale</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Register behaviour applied immediately.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><ShoppingCart size={17} /></div></div><div className="mt-6 space-y-1">{options.map((option) => <div key={option.key} className="flex items-center gap-3 border-b border-[#f0f0f3] py-4 last:border-0"><div className="flex-1"><p className="text-xs font-bold text-[#303139]">{option.label}</p><p className="mt-1 text-[10px] text-[#92939d]">{option.detail}</p></div><input type="checkbox" checked={Boolean(form[option.key])} onChange={(event) => setForm({ ...form, [option.key]: event.target.checked })} className="h-4 w-4 accent-[#6957f5]" /></div>)}</div><div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#f0f0f3] pt-5"><div className="flex-1"><p className="text-xs font-bold text-[#303139]">Default tender at checkout</p><p className="mt-1 text-[10px] text-[#92939d]">Preselect Cash or KHQR when the payment dialog opens</p></div><Dropdown value={form.default_tender_method} onChange={(value) => setForm({ ...form, default_tender_method: value })} triggerClass="h-10 w-32 rounded-xl border border-[#dfdfe8] bg-white px-3 text-xs font-semibold text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={[{ value: "cash", label: "Cash" }, { value: "khqr", label: "KHQR" }]} /></div><div className="mt-6 border-t border-[#f0f0f3] pt-5"><div className="flex items-start justify-between gap-3"><div className="flex-1"><p className="text-xs font-bold text-[#303139]">Receipt printing</p><p className="mt-1 text-[10px] text-[#92939d]">How receipts reach the printer. QZ Tray targets a named printer and needs the local service installed — see the printing guide.</p></div><Dropdown value={form.print_method} onChange={(value) => setForm({ ...form, print_method: value })} triggerClass="h-10 w-40 rounded-xl border border-[#dfdfe8] bg-white px-3 text-xs font-semibold text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={[{ value: "browser", label: "Browser dialog" }, { value: "kiosk", label: "Kiosk printing" }, { value: "qz", label: "QZ Tray" }]} /></div>{form.print_method === "qz" && <div className="mt-4"><div className="grid gap-3 sm:grid-cols-3">{[{ key: "receipt", label: "Receipt printer" }, { key: "invoice", label: "Invoice printer" }, { key: "z-report", label: "Z-report printer" }].map((printer) => <Field key={printer.key} label={printer.label} placeholder="OS default" value={form.print_printers[printer.key] || ""} onChange={(event) => setForm({ ...form, print_printers: { ...form.print_printers, [printer.key]: event.target.value } })} />)}</div><label className="mt-4 flex items-center gap-3"><input type="checkbox" checked={Boolean(form.print_cash_drawer)} onChange={(event) => setForm({ ...form, print_cash_drawer: event.target.checked })} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-bold text-[#303139]">Open the cash drawer on cash sales</span></label></div>}</div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save preferences"} <Check size={14} /></Button></div></div>;}

function CustomerDisplayPane({ workspace, onUpdateStore, notify, loading }) {  const prefs = workspace?.store?.preferences || {};const [enabled, setEnabled] = useState(prefs.customer_display_enabled !== false);  useEffect(() => { setEnabled(prefs.customer_display_enabled !== false); }, [prefs.customer_display_enabled]);  const save = async () => { const updated = await onUpdateStore({ preferences: { ...prefs, customer_display_enabled: enabled } }); if (updated) notify("Customer display settings saved"); };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Customer display</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">A second screen for the customer showing the order, the KHQR code, and a thank-you note.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Monitor size={17} /></div></div><label className="mt-6 flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Enable the customer display<span className="block text-[10px] font-normal text-[#92939d]">Shows the Open customer display button on the register and shares the order with the second screen.</span></span></label><div className="mt-4 rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4 text-[11px] leading-5 text-[#858690]">The display shows the store logo, name and address; the items being sold with a running total; and the KHQR code while payment is pending. It opens as a separate window — use <span className="font-semibold text-[#5a5b64]">Open customer display</span> on the register, then move that window to the second monitor.</div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save settings"} <Check size={14} /></Button></div></div>;}

function InventoryPrefsPane({ workspace, onUpdateStore, notify, loading }) {  const prefs = workspace?.store?.preferences || {};const [reorder, setReorder] = useState(String(prefs.default_reorder_point ?? 10));  const [costingMethod, setCostingMethod] = useState(prefs.costing_method || "wac");  const save = async () => { const updated = await onUpdateStore({ preferences: { ...prefs, default_reorder_point: Number(reorder) || 10, costing_method: costingMethod } }); if (updated) notify("Inventory defaults saved"); };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Inventory defaults</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Defaults applied when adding new products and how each sale's cost of goods is calculated.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Boxes size={17} /></div></div><div className="mt-6 space-y-4"><label className="block max-w-xs"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Default reorder point</span><input type="number" min="0" step="1" value={reorder} onChange={(event) => setReorder(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label><label className="block max-w-xs"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Costing method</span><Dropdown value={costingMethod} onChange={(v) => setCostingMethod(v)} options={[{ value: "wac", label: "Weighted average (WAC)" }, { value: "fifo", label: "First in, first out (FIFO)" }, { value: "fefo", label: "First expired, first out (FEFO)" }]} /><span className="mt-1.5 block text-[11px] leading-4 text-[#92939d]">WAC averages all receipt costs; FIFO prices sales from the oldest received batch; FEFO from the soonest-expiring batch. Applies to non-serial stock only.</span></label><div className="rounded-xl border border-[#eee9f5] bg-gradient-to-br from-[#f8f6ff] to-white p-4"><div className="flex items-center gap-2"><div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#efeaff] text-[#7c5cff]"><Sparkles size={14} /></div><div><p className="text-xs font-bold text-[#3a3a44]">Recommended by business type</p><p className="text-[11px] leading-4 text-[#8c8d99]">Pick the method that matches how your stock moves.</p></div></div><div className="mt-3.5 space-y-3">{[{ Icon: Coffee, label: "Café / coffee shop", subs: [{ name: "Coffee bar", method: "FEFO", note: "Milk, pastries and syrups expire fast." }, { name: "Bakery", method: "FEFO", note: "Rotate by bake/expiry date to avoid waste." }, { name: "Juice & smoothie bar", method: "FEFO", note: "Fresh produce must move first-expired first." }] }, { Icon: UtensilsCrossed, label: "Restaurant / food service", subs: [{ name: "Full-service restaurant", method: "FEFO", note: "Perishables and prepped food rotate by expiry." }, { name: "Fast food / QSR", method: "FEFO", note: "High turnover with short shelf-life ingredients." }, { name: "Cloud kitchen", method: "FEFO", note: "Same perishable rotation, no front-of-house." }] }, { Icon: ShoppingCart, label: "Mart / grocery", subs: [{ name: "Supermarket", method: "WAC", note: "Stable margins across frequent reorders; use FEFO for fresh aisles." }, { name: "Convenience store", method: "WAC", note: "Mostly shelf-stable; averaging keeps margins steady." }, { name: "Fresh / wet market", method: "FEFO", note: "Produce, meat and seafood expire daily." }] }, { Icon: Smartphone, label: "Electronics store", subs: [{ name: "Mobile phones (IMEI)", method: "FIFO", note: "Serial-tracked units always use specific-ID cost." }, { name: "Computers & accessories", method: "FIFO", note: "Sell oldest received first to avoid ageing stock." }, { name: "Home appliances", method: "FIFO", note: "Low expiry risk; rotate by receipt date." }] }, { Icon: Store, label: "General retail shop", subs: [{ name: "Fashion & apparel", method: "FIFO", note: "Clear seasonal stock before it goes stale." }, { name: "Pharmacy & beauty", method: "FEFO", note: "Expiry dates are regulated and critical." }, { name: "Hardware & tools", method: "WAC", note: "Bulk items with no expiry; averaging works best." }, { name: "Stationery & books", method: "WAC", note: "Long shelf life, frequent small reorders." }] }, { Icon: Layers, label: "Other / general", subs: [{ name: "Mixed or unknown", method: "WAC", note: "The safest default; change later as your stock profile becomes clear." }] }].map((group) => <div key={group.label} className="rounded-lg border border-[#f0eef5] bg-white p-3"><div className="flex items-center gap-2"><div className="flex h-6 w-6 items-center justify-center rounded-md bg-[#f4f1fb] text-[#7c5cff]"><group.Icon size={13} /></div><p className="text-xs font-bold text-[#3a3a44]">{group.label}</p></div><div className="mt-2 space-y-1.5">{group.subs.map((sub) => <div key={sub.name} className="flex items-start justify-between gap-2 pl-8"><div className="min-w-0 flex-1"><p className="truncate text-[11.5px] font-semibold text-[#4f5059]">{sub.name}</p><p className="text-[10px] leading-3.5 text-[#92939d]">{sub.note}</p></div><span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold ${sub.method === "FEFO" ? "bg-[#fff0ed] text-[#d6553a]" : sub.method === "FIFO" ? "bg-[#eef4ff] text-[#3a6fd6]" : "bg-[#f1f0f5] text-[#6b6c78]"}`}>{sub.method}</span></div>)}</div></div>)}</div></div></div><div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5"><Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save preferences"} <Check size={14} /></Button></div></div>;}

function WorkspaceOverviewPane({ workspace, token }) {  const [subscription, setSubscription] = useState(null);  useEffect(() => { if (!token) return; api.subscription(token).then(setSubscription).catch(() => {}); }, [token]);  const planName = { free: "Free", starter: "Starter", pro: "Pro" };const company = workspace?.company;  const store = workspace?.store;  const rows = [["Company name", company?.name], ["Company created", company?.created_at ? formatDate(company.created_at) : "—"], ["Store", store?.name], ["Store currency", store?.currency_code], ["Service tax", store ? `${store.service_tax_rate ?? 10}%` : "—"], ["Timezone", store?.timezone || "—"], ["Your role", workspace?.membership_role || "owner"], ["Plan", subscription ? `${planName[subscription.plan_code] || subscription.plan_code} (${subscription.status})` : "—"], ["Renews / ends", subscription?.ends_at ? `Ends ${formatDate(subscription.ends_at)}` + (subscription?.in_grace && subscription?.grace_ends_at ? ` · usable until ${formatDate(subscription.grace_ends_at)}` : "") : "—"]];  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">About this workspace</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Identity and plan facts — read-only.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Store size={17} /></div></div><div className="mt-6 overflow-hidden rounded-xl border border-[#eeeeF2]">{rows.map(([label, value]) => <div key={label} className="flex items-center justify-between border-b border-[#f0f0f3] px-4 py-3 text-xs last:border-0"><span className="text-[#92939d]">{label}</span><span className="font-bold text-[#4d4e57]">{value || "—"}</span></div>)}</div></div>;}

function AccountSecurityPane({ user, token, notify }) {  const [name, setName] = useState(user?.full_name || "");  const [currentPassword, setCurrentPassword] = useState("");  const [newPassword, setNewPassword] = useState("");  const [confirmPassword, setConfirmPassword] = useState("");  const [saving, setSaving] = useState(false);  const saveName = async () => { setSaving(true); try { await api.updateProfile(token, { full_name: name.trim() }); notify("Name updated"); } catch (error) { notify(error.message || "Could not update name"); } finally { setSaving(false); } };const changePassword = async () => { if (newPassword.length < 8) { notify("New password must be at least 8 characters"); return; } if (newPassword !== confirmPassword) { notify("New passwords do not match"); return; } setSaving(true); try { await api.changePassword(token, { current_password: currentPassword, new_password: newPassword }); notify("Password changed"); setCurrentPassword(""); setNewPassword(""); setConfirmPassword(""); } catch (error) { notify(error.message || "Could not change password"); } finally { setSaving(false); } };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Account & security</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Your sign-in identity and password.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><ShieldCheck size={17} /></div></div><div className="mt-6 space-y-4"><div className="grid gap-4 sm:grid-cols-2"><Field label="Display name" value={name} onChange={(event) => setName(event.target.value)} /><div className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Email</span><div className="flex h-11 items-center gap-2 rounded-xl border border-[#dfdfe8] bg-[#f7f7fa] px-3.5 text-sm font-semibold text-[#5a5b64]">{user?.email} {user?.is_email_verified ? <Badge tone="green">Verified</Badge> : <Badge tone="yellow">Unverified</Badge>}</div><span className="mt-1.5 block text-[10px] text-[#92939d]">Member since {user?.created_at ? formatDate(user.created_at) : "—"}</span></div></div><div className="flex justify-end"><Button size="sm" onClick={saveName} disabled={saving || !name.trim()}>{saving ? "Saving..." : "Save name"} <Check size={14} /></Button></div></div><div className="mt-7 border-t border-[#eeeeF2] pt-6"><h4 className="text-xs font-extrabold">Change password</h4><div className="mt-4 grid gap-4 sm:grid-cols-2"><Field label="Current password" type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /><Field label="New password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></div><Field label="Confirm new password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /><p className="mt-2 text-[11px] text-[#92939d]">Use at least 8 characters. After changing it, you'll sign in with the new password.</p><div className="mt-4 flex justify-end"><Button size="sm" onClick={changePassword} disabled={saving || !currentPassword || newPassword.length < 8 || newPassword !== confirmPassword}>{saving ? "Saving..." : "Change password"} <LockKeyhole size={14} /></Button></div></div><div className="mt-7 border-t border-[#eeeeF2] pt-5"><div className="flex items-center gap-2 rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4 text-xs"><LockKeyhole size={14} className="text-[#92939d]" /><span className="font-bold text-[#4d4e57]">Two-factor authentication</span><Badge tone="neutral">Coming soon</Badge></div></div></div>;}

function CurrenciesManagerPane({ workspace, currencies, companyCurrencies, rates: initialRates, onUpdateCurrencies, onCreateRate, token, notify, loading }) {  const activeCurrencyRows = (companyCurrencies || []).map((item) => ({ code: item.currency.code, name: item.currency.name, symbol: item.currency.symbol, decimal_places: item.currency.decimal_places, enabled: item.is_enabled, primary: item.is_primary }));  const allCodes = currencies.map((currency) => currency.code);  const [rows, setRows] = useState(activeCurrencyRows.length ? activeCurrencyRows : allCodes.map((code, index) => ({ code, name: currencies[index].name, symbol: currencies[index].symbol, decimal_places: currencies[index].decimal_places, enabled: code === "USD", primary: code === "USD" })));  const [primaryCode, setPrimaryCode] = useState(rows.find((row) => row.primary)?.code || rows[0]?.code || "USD");  const [rates, setRates] = useState(initialRates || []);  const [add, setAdd] = useState({ base: "USD", quote: "", rate: "" });  const refreshRates = async () => { try { setRates(await api.exchangeRates(token)); } catch { /* ignore */ } };const toggleEnabled = (code) => { if (code === primaryCode) return; setRows((current) => current.map((row) => row.code === code ? { ...row, enabled: !row.enabled } : row)); };const saveCurrencies = async () => { const enabled = rows.filter((row) => row.enabled).map((row) => row.code); const result = await onUpdateCurrencies({ primary_code: primaryCode, enabled_codes: [...new Set([primaryCode, ...enabled])] }); if (result) notify("Currencies saved"); };const toggleRate = async (rate) => { try { const updated = await api.updateExchangeRate(token, rate.id, { is_active: !rate.is_active }); setRates((current) => current.map((item) => item.id === rate.id ? updated : item)); notify(updated.is_active ? "Rate activated" : "Rate deactivated"); } catch (error) { notify(error.message || "Could not update rate"); } };const addRate = async () => { const result = await onCreateRate({ base_currency_code: add.base, quote_currency_code: add.quote, rate: Number(add.rate) }); if (result) { setAdd({ ...add, rate: "", quote: "" }); await refreshRates(); } };  return <div className="space-y-5"><div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Accepted currencies</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Enable currencies your counter accepts. One stays primary for reporting.</p></div><Button size="sm" onClick={saveCurrencies} disabled={loading}><Check size={14} /> Save currencies</Button></div><div className="mt-6 grid gap-2 sm:grid-cols-2">{rows.map((row) => <button key={row.code} onClick={() => toggleEnabled(row.code)} disabled={row.code === primaryCode} className={`flex items-center gap-3 rounded-xl border p-3 text-left transition ${row.enabled ? "border-[#bcb5f5] bg-[#faf9ff]" : "border-[#e7e7ed] bg-white opacity-60"}`}><span className={`flex h-5 w-5 items-center justify-center rounded-md border ${row.enabled ? "border-[#6957f5] bg-[#6957f5] text-white" : "border-[#d5d5df]"}`}>{row.enabled && <Check size={13} />}</span><span className="flex-1"><span className="block text-xs font-bold">{row.name}</span><span className="mt-0.5 block text-[10px] text-[#999aa4]">{row.code} · {row.symbol}</span></span>{row.primary && <Badge tone="violet">PRIMARY</Badge>}</button>)}</div><div className="mt-6 border-t border-[#eeeeF2] pt-5"><p className="text-xs font-extrabold">Primary currency</p><div className="mt-3 flex flex-wrap gap-2">{rows.filter((row) => row.enabled).map((row) => <button key={row.code} onClick={() => setPrimaryCode(row.code)} className={`rounded-lg px-3 py-2 text-xs font-bold ${primaryCode === row.code ? "bg-[#17181c] text-white" : "bg-[#f3f3f6] text-[#777883]"}`}>{row.code}</button>)}</div></div></div><div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex flex-wrap items-end justify-between gap-3"><div><h3 className="text-sm font-extrabold">Exchange rates</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">1 base currency equals the quote amount.</p></div><form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); addRate(); }}><Dropdown value={add.base} onChange={(v) => setAdd({ ...add, base: v })} triggerClass="h-10 rounded-xl border border-[#dfdfe8] bg-white px-2 text-xs font-semibold text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={[{ value: "USD", label: "USD" }, { value: "KHR", label: "KHR" }, { value: "THB", label: "THB" }]} /><Dropdown value={add.quote} onChange={(v) => setAdd({ ...add, quote: v })} triggerClass="h-10 rounded-xl border border-[#dfdfe8] bg-white px-2 text-xs font-semibold text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={[{ value: "", label: "Quote" }, { value: "USD", label: "USD" }, { value: "KHR", label: "KHR" }, { value: "THB", label: "THB" }]} /><input value={add.rate} onChange={(event) => setAdd({ ...add, rate: event.target.value })} placeholder="Rate" className="h-10 w-28 rounded-xl border border-[#dfdfe8] px-3 text-xs outline-none" /><Button size="sm" type="submit" disabled={!add.quote || !add.rate}><Plus size={14} /> Add</Button></form></div>{rates.length === 0 ? <p className="mt-5 rounded-xl bg-[#fafafd] p-6 text-center text-xs text-[#92939d]">No rates yet. Add one above.</p> : <div className="mt-5 overflow-hidden rounded-xl border border-[#eeeeF2]">{rates.map((rate) => <div key={rate.id} className="flex items-center gap-3 border-b border-[#f0f0f3] px-4 py-3 last:border-0"><div className="min-w-0 flex-1"><p className="text-xs font-extrabold">1 {rate.base_currency_code} = {Number(rate.rate).toLocaleString()} {rate.quote_currency_code}</p></div><Badge tone={rate.is_active ? "green" : "neutral"}>{rate.is_active ? "Active" : "Inactive"}</Badge><Button variant="outline" size="xs" onClick={() => toggleRate(rate)}>{rate.is_active ? "Deactivate" : "Activate"}</Button></div>)}</div>}</div></div>;}

const APPROVAL_ACTION_ROWS = [
  { key: "refund", label: "Refund", thresholdLabel: "Amount over", unit: "$" },
  { key: "discount", label: "Discount / price override", thresholdLabel: "Percent over", unit: "%" },
  { key: "cancel_paid_order", label: "Cancel or void a paid order", thresholdLabel: null, unit: "" },
  { key: "price_cost_edit", label: "Price or cost edit", thresholdLabel: null, unit: "" },
  { key: "stock_write_off", label: "Large stock adjustment / write-off", thresholdLabel: "Units over", unit: "units" },
  { key: "loyalty_adjust", label: "Loyalty point adjustment", thresholdLabel: "Points over", unit: "pts" },
  { key: "expense", label: "Expense above a threshold", thresholdLabel: "Amount over", unit: "" },
  { key: "repair_quote", label: "High-value repair quote", thresholdLabel: "Amount over", unit: "$" },
];

const APPROVAL_MODE_OPTIONS = [
  { value: "off", label: "Off" },
  { value: "review", label: "Review (allow, then flag)" },
  { value: "approval", label: "Approval (block until approved)" },
];

function ApprovalPolicyPane({ token, notify, memberRole }) {
  const editable = memberRole === "owner";
  const [state, setState] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const load = async () => {
    setLoading(true);
    try { setState(await api.approvalPolicy(token)); setError(""); }
    catch (requestError) { setError(requestError.message || "Could not load the approval policy"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, [token]);
  const policy = state?.policy;
  const setPolicy = (patch) => setState((current) => ({ ...current, policy: { ...current.policy, ...patch } }));
  const setRule = (action, patch) => setState((current) => ({ ...current, policy: { ...current.policy, rules: { ...current.policy.rules, [action]: { ...current.policy.rules[action], ...patch } } } }));
  const toggleApprover = (action, role) => setState((current) => {
    const rule = current.policy.rules[action];
    const approvers = rule.approvers.includes(role) ? rule.approvers.filter((value) => value !== role) : [...rule.approvers, role];
    return { ...current, policy: { ...current.policy, rules: { ...current.policy.rules, [action]: { ...rule, approvers } } } };
  });
  const save = async () => {
    setSaving(true);
    try { const saved = await api.updateApprovalPolicy(token, policy); setState(saved); notify("Approval policy saved"); }
    catch (requestError) { notify(requestError.message || "Could not save the approval policy"); }
    finally { setSaving(false); }
  };
  if (loading) return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-6 text-sm text-[#92939d]">Loading approval policy...</div>;
  if (error) return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-6 text-sm text-[#c2564b]">{error}</div>;
  if (!state?.available) return <div className="rounded-2xl border-2 border-dashed border-[#d9d9e3] bg-[#fafafd] p-5 sm:p-6"><div className="flex items-start gap-3"><div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><ShieldCheck size={18} /></div><div><div className="flex flex-wrap items-center gap-2"><h3 className="text-sm font-extrabold">Approval policy</h3><Badge tone="violet">Not active yet</Badge></div><p className="mt-2 max-w-xl text-xs font-semibold leading-5 text-[#4f5059]">Approval controls switch on automatically once your workspace has a team.</p><p className="mt-1 max-w-xl text-xs leading-5 text-[#898a95]">Add a teammate with the Manager, Inventory manager or Cashier role, then come back to turn on approval rules for refunds, discounts, voids and more. While you work solo there is nothing to approve.</p></div></div></div>;
  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-sm font-extrabold">Approval policy</h3><p className="mt-1 max-w-xl text-[11px] leading-5 text-[#92939d]">Decide what a cashier or manager can do on their own. Selling is never blocked. <span className="font-semibold text-[#4f5059]">Review</span> lets the action happen and flags it; <span className="font-semibold text-[#4f5059]">Approval</span> holds it until an allowed role approves. This applies to every store.</p></div><label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" disabled={!editable} checked={policy.enabled} onChange={(event) => setPolicy({ enabled: event.target.checked })} /> Turn approval controls on</label></div><div className="mt-5 app-scrollbar overflow-x-auto"><table className="mobile-table w-full min-w-[640px] border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-[.08em] text-[#92939d]"><th className="px-2 py-2">Action</th><th className="px-2 py-2">Mode</th><th className="px-2 py-2">Threshold</th><th className="px-2 py-2">Who can approve</th></tr></thead><tbody>{APPROVAL_ACTION_ROWS.map((row) => { const rule = policy.rules[row.key] || { mode: "off", threshold: null, approvers: ["owner", "manager"] }; return <tr key={row.key} className="border-b border-[#f5f5f7]"><td className="px-2 py-3 font-semibold text-[#4d4e57]">{row.label}</td><td className="px-2 py-3"><div className="w-56"><Dropdown value={rule.mode} onChange={(value) => setRule(row.key, { mode: value })} options={APPROVAL_MODE_OPTIONS} /></div></td><td className="px-2 py-3">{row.thresholdLabel ? <div className="flex items-center gap-1.5"><input type="number" min="0" value={rule.threshold ?? ""} onChange={(event) => setRule(row.key, { threshold: event.target.value === "" ? null : event.target.value })} className="h-9 w-24 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><span className="text-[10px] text-[#92939d]">{row.thresholdLabel} {row.unit}</span></div> : <span className="text-[10px] text-[#92939d]">Always</span>}</td><td className="px-2 py-3"><div className="flex flex-col gap-1">{state.has_manager && <label className="flex items-center gap-1.5"><input type="checkbox" checked={rule.approvers.includes("manager")} onChange={() => toggleApprover(row.key, "manager")} /> Manager</label>}{state.has_inventory_manager && <label className="flex items-center gap-1.5"><input type="checkbox" checked={rule.approvers.includes("inventory_manager")} onChange={() => toggleApprover(row.key, "inventory_manager")} /> Inventory mgr</label>}<label className="flex items-center gap-1.5"><input type="checkbox" checked={rule.approvers.includes("owner")} onChange={() => toggleApprover(row.key, "owner")} /> Owner</label></div></td></tr>; })}<tr><td className="px-2 py-3 font-semibold text-[#4d4e57]">Settings &amp; permissions</td><td className="px-2 py-3 text-[#92939d]">Owner only</td><td className="px-2 py-3 text-[#92939d]">Always</td><td className="px-2 py-3 text-[#92939d]">Owner</td></tr></tbody></table></div><div className="mt-5 grid gap-3 sm:grid-cols-2"><label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" checked={policy.maker_checker} onChange={(event) => setPolicy({ maker_checker: event.target.checked })} /> A manager cannot approve their own request</label><label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" checked={policy.notify_in_app} onChange={(event) => setPolicy({ notify_in_app: event.target.checked })} /> Notify approvers in-app</label><label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" checked={policy.notify_telegram} onChange={(event) => setPolicy({ notify_telegram: event.target.checked })} /> Also send to Telegram</label><label className="block text-xs font-semibold text-[#4f5059]"><span className="mb-1.5 block">Requests expire after (minutes)</span><input type="number" min="5" max="1440" value={policy.expiry_minutes} onChange={(event) => setPolicy({ expiry_minutes: Number(event.target.value) })} className="h-9 w-28 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></label></div><div className="mt-5 flex flex-wrap items-center justify-between gap-3"><p className="text-[11px] text-[#92939d]">These rules apply as soon as you save. Discount approval is coming next; for now that row is only stored.</p>{editable && <Button onClick={save} disabled={saving}>{saving ? "Saving..." : "Save policy"}</Button>}</div></div>;
}

function FeaturePacksCard({ workspace, onUpdateStore, notify, loading }) {
  const prefs = workspace?.store?.preferences || {};
  const capabilities = Array.isArray(workspace?.capabilities) ? workspace.capabilities : null;
  const defaults = Array.isArray(workspace?.capability_defaults) ? workspace.capability_defaults : [];
  const rawOverrides = prefs.capability_overrides && typeof prefs.capability_overrides === "object" ? prefs.capability_overrides : {};
  const clean = (value) => (Array.isArray(value) ? value.filter((key) => CAPABILITY_KEYS.includes(key)) : []);
  const packForm = (enabled) => Object.fromEntries(CAPABILITY_PACKS.map((pack) => [pack.key, enabled.includes(pack.key)]));
  const [form, setForm] = useState(() => packForm(capabilities === null ? CAPABILITY_KEYS : capabilities));
  const [added, setAdded] = useState(() => clean(rawOverrides.added));
  const [removed, setRemoved] = useState(() => clean(rawOverrides.removed));

  const toggle = (key, nextOn) => {
    setForm((current) => ({ ...current, [key]: nextOn }));
    setAdded((current) => (nextOn ? (current.includes(key) ? current : [...current, key]) : current.filter((item) => item !== key)));
    setRemoved((current) => (nextOn ? current.filter((item) => item !== key) : (current.includes(key) ? current : [...current, key])));
  };

  const reset = () => {
    setForm(packForm(defaults));
    setAdded([]);
    setRemoved([]);
  };

  const save = async () => {
    const updated = await onUpdateStore({ preferences: { ...prefs, capability_overrides: { added, removed }, capabilities: null } });
    if (updated) notify("Feature packs saved");
  };

  const typeLabel = (BUSINESS_TYPES.find((item) => item.value === (workspace?.company?.vertical || "general")) || {}).label || "your business type";
  const sourceFor = (key, isOn) => {
    if (isOn) return added.includes(key) ? "Added by you" : `On by default for ${typeLabel}`;
    return removed.includes(key) ? "Turned off by you" : "Off";
  };
  const noneEnabled = CAPABILITY_PACKS.every((pack) => !form[pack.key]);

  return (
    <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7">
      <div className="flex items-start justify-between">
        <div>
          <h3 className="text-sm font-extrabold">Feature packs</h3>
          <p className="mt-1 max-w-xl text-xs leading-5 text-[#92939d]">Your business type turns these on by default. Toggle them to surface the fields this store needs — for example a café that also sells packaged drinks can enable barcodes.</p>
        </div>
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Layers size={17} /></div>
      </div>
      <div className="mt-6 space-y-1">
        {CAPABILITY_PACKS.map((pack) => {
          const isOn = Boolean(form[pack.key]);
          return (
            <div key={pack.key} className="flex items-center gap-3 border-b border-[#f0f0f3] py-4 last:border-0">
              <div className="flex-1">
                <p className="text-xs font-bold text-[#303139]">{pack.label}</p>
                <p className="mt-1 text-[10px] text-[#92939d]">{pack.detail}</p>
                <p className="mt-1 text-[10px] font-semibold text-[#8b7cf0]">{sourceFor(pack.key, isOn)}</p>
              </div>
              <input type="checkbox" checked={isOn} onChange={(event) => toggle(pack.key, event.target.checked)} className="h-4 w-4 accent-[#6957f5]" />
            </div>
          );
        })}
      </div>
      {noneEnabled && <p className="mt-4 rounded-xl border border-[#e6e5f3] bg-[#faf9ff] px-3 py-2.5 text-[11px] leading-5 text-[#696a76]">Your business type uses the core POS with no extra packs. Tick any that fit how you sell.</p>}
      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[#eeeeF2] pt-5">
        <Button variant="outline" onClick={reset} disabled={loading}>Reset to business-type defaults</Button>
        <Button onClick={save} disabled={loading}>{loading ? "Saving..." : "Save feature packs"} <Check size={14} /></Button>
      </div>
    </div>
  );
}

function SessionPolicyPane({ token, notify, memberRole = "owner" }) {
  const isOwner = memberRole === "owner";
  const [policy, setPolicy] = useState(null);
  const [value, setValue] = useState("default");
  const [saving, setSaving] = useState(false);
  const load = async () => {
    try {
      const data = await api.sessionPolicy(token);
      setPolicy(data);
      setValue(data.company_ttl_minutes ? String(data.company_ttl_minutes) : "default");
    } catch (error) {
      notify(error.message || "Could not load session settings");
    }
  };
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  const maxMinutes = policy?.max_ttl_minutes || 43200;
  const presets = [
    { value: "default", label: "Platform default" },
    { value: "60", label: "1 hour" },
    { value: "480", label: "8 hours" },
    { value: "720", label: "12 hours" },
    { value: "1440", label: "24 hours" },
    { value: "10080", label: "7 days" },
    { value: "43200", label: "30 days" },
  ].filter((option) => option.value === "default" || Number(option.value) <= maxMinutes);
  const options = presets.some((option) => option.value === value)
    ? presets
    : [...presets, { value, label: `${Math.round(Number(value) / 60)} hours` }];
  const save = async () => {
    setSaving(true);
    try {
      const data = await api.updateSessionPolicy(token, { ttl_minutes: value === "default" ? null : Number(value) });
      setPolicy(data);
      setValue(data.company_ttl_minutes ? String(data.company_ttl_minutes) : "default");
      notify("Sign-in session length saved");
    } catch (error) {
      notify(error.message || "Could not save session settings");
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7">
      <div className="flex items-start justify-between">
        <div>
          <h3 className="text-sm font-extrabold">Cashier sessions</h3>
          <p className="mt-1 max-w-xl text-xs leading-5 text-[#92939d]">How long a normal sign-in lasts for your team before it expires. Cashiers can still choose "Remember me" to stay signed in longer.</p>
        </div>
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><LockKeyhole size={17} /></div>
      </div>
      <div className="mt-6 max-w-sm">
        <label className="block">
          <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Session length</span>
          <Dropdown value={value} onChange={setValue} options={options} disabled={!isOwner} />
        </label>
        <p className="mt-2 text-[10px] leading-4 text-[#a1a2ab]">The platform sets the maximum allowed length. Shorter sessions are safer on shared registers.</p>
      </div>
      {isOwner ? (
        <div className="mt-6 flex justify-end border-t border-[#eeeeF2] pt-5">
          <Button onClick={save} disabled={saving || !policy}>{saving ? "Saving..." : "Save session length"} <Check size={14} /></Button>
        </div>
      ) : (
        <p className="mt-6 border-t border-[#eeeeF2] pt-5 text-[10px] text-[#a1a2ab]">Only the company owner can change this.</p>
      )}
    </div>
  );
}

function TablesCard({ token, storeId, notify }) {
  const [areas, setAreas] = useState([]);
  const [tables, setTables] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [areaName, setAreaName] = useState("");
  const [form, setForm] = useState({ name: "", area_id: "", seats: "2" });
  const load = async () => {
    if (!storeId) return;
    try {
      const [areaRows, tableRows] = await Promise.all([api.diningAreas(token, storeId), api.diningTables(token, storeId)]);
      setAreas(Array.isArray(areaRows) ? areaRows : []);
      setTables(Array.isArray(tableRows) ? tableRows : []);
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Could not load the floor");
    }
  };
  useEffect(() => { load(); }, [token, storeId]);
  const addArea = async () => {
    const name = areaName.trim();
    if (!name) return;
    setBusy(true);
    try {
      await api.createDiningArea(token, storeId, { name });
      setAreaName("");
      await load();
      notify("Area added");
    } catch (requestError) {
      notify(requestError.message || "Could not add area");
    } finally {
      setBusy(false);
    }
  };
  const removeArea = async (area) => {
    setBusy(true);
    try {
      await api.deleteDiningArea(token, storeId, area.id);
      await load();
      notify("Area removed");
    } catch (requestError) {
      notify(requestError.message || "Could not remove area");
    } finally {
      setBusy(false);
    }
  };
  const addTable = async () => {
    if (!form.name.trim()) return;
    setBusy(true);
    try {
      await api.createDiningTable(token, storeId, { name: form.name.trim(), area_id: form.area_id || null, seats: Number(form.seats) || 2 });
      setForm({ name: "", area_id: form.area_id, seats: "2" });
      await load();
      notify("Table added");
    } catch (requestError) {
      notify(requestError.message || "Could not add table");
    } finally {
      setBusy(false);
    }
  };
  const removeTable = async (table) => {
    setBusy(true);
    try {
      await api.deleteDiningTable(token, storeId, table.id);
      await load();
      notify("Table removed");
    } catch (requestError) {
      notify(requestError.message || "Could not remove table");
    } finally {
      setBusy(false);
    }
  };
  const areaLabel = (id) => areas.find((area) => area.id === id)?.name || "Main";
  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Tables</h3><p className="mt-1 max-w-xl text-xs leading-5 text-[#92939d]">Set up the dining floor — group tables into areas, then add the tables your team seats guests at. Used by the restaurant floor view.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Users size={17} /></div></div>
    {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="mt-6 border-t border-[#eeeeF2] pt-5"><p className="text-xs font-bold text-[#4f5059]">Areas</p><p className="mt-1 text-[10px] text-[#92939d]">Optional zones like Ground floor or Terrace. Tables with no area show under Main.</p><div className="mt-3 flex flex-wrap items-center gap-2">{areas.length === 0 && <span className="text-[11px] text-[#a1a2ab]">No areas yet.</span>}{areas.map((area) => <span key={area.id} className="flex items-center gap-1.5 rounded-full bg-[#f3f2ff] px-3 py-1 text-[11px] font-semibold text-[#5b4bd6]">{area.name}<button type="button" onClick={() => removeArea(area)} disabled={busy} className="text-[#8a7df0] hover:text-[#c2564b]" aria-label={`Remove ${area.name}`}><Trash2 size={12} /></button></span>)}</div><div className="mt-3 flex gap-2"><input value={areaName} onChange={(event) => setAreaName(event.target.value)} placeholder="e.g. Terrace" className="h-10 min-w-0 flex-1 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><Button size="sm" onClick={addArea} disabled={busy || !areaName.trim()}>Add area</Button></div></div>
    <div className="mt-6 border-t border-[#eeeeF2] pt-5"><p className="text-xs font-bold text-[#4f5059]">Tables</p><div className="mt-3 grid gap-2 sm:grid-cols-[1fr_90px_1fr_auto]"><input data-coach="table-name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Table name (T1)" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><input value={form.seats} onChange={(event) => setForm({ ...form, seats: event.target.value })} type="number" min="1" placeholder="Seats" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><Dropdown value={form.area_id} onChange={(value) => setForm({ ...form, area_id: value })} options={[{ value: "", label: "Main (no area)" }, ...areas.map((area) => ({ value: String(area.id), label: area.name }))]} /><Button size="sm" data-coach="settings-tables" onClick={addTable} disabled={busy || !form.name.trim()}>Add table</Button></div><div className="mt-4 space-y-1">{tables.length === 0 ? <p className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-center text-[11px] text-[#92939d]">No tables yet. Add your first above.</p> : tables.map((table) => <div key={table.id} className="flex items-center justify-between rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><span className="font-semibold text-[#4d4e57]">{table.name} <span className="font-normal text-[#92939d]">· {table.seats} seats · {areaLabel(table.area_id)} · {table.status}</span></span><button type="button" onClick={() => removeTable(table)} disabled={busy} className="text-[#a1a2ab] hover:text-[#c2564b]" aria-label={`Remove ${table.name}`}><Trash2 size={14} /></button></div>)}</div></div>
  </div>;
}

function OnlineOrderingCard({ workspace, token, storeId, notify, onRefreshWorkspace, loading }) {
  const store = workspace?.store || {};
  const enabled = Boolean(store.public_order_enabled);
  const publicToken = store.public_order_token || "";
  const [busy, setBusy] = useState(false);
  const [tables, setTables] = useState([]);
  const [origin, setOrigin] = useState("");
  useEffect(() => { if (typeof window !== "undefined") setOrigin(window.location.origin); }, []);
  useEffect(() => {
    if (!storeId) return;
    loadTables();
  }, [storeId, token, enabled]);
  // Refreshed after a rotation so the grid shows the new code immediately.
  const loadTables = async () => {
    if (!storeId) return;
    try { const rows = await api.diningTables(token, storeId); setTables(Array.isArray(rows) ? rows : []); } catch { /* ignore */ }
  };
  const [confirmRotate, setConfirmRotate] = useState(null);
  const [rotating, setRotating] = useState(false);
  const rotateQr = async (table) => {
    setRotating(true);
    try {
      await api.rotateDiningTableQr(token, storeId, table.id);
      await loadTables();
      notify?.(`New QR code for ${table.name}. The old code no longer works.`);
    } catch (error) {
      notify?.(error.message || "Could not rotate the QR code");
    } finally {
      setRotating(false);
      setConfirmRotate(null);
    }
  };
  // The sheet is assembled from the codes already rendered on this page, so what
  // prints is exactly what is shown.
  const qrSheetHtml = () => tableQrSheetHtml({
    storeName: workspace?.store?.name || workspace?.company?.name || "",
    printedAt: new Date().toLocaleString(),
    tables: tables.map((table) => ({
      id: table.id,
      name: table.name,
      qrSvg: typeof document === "undefined" ? "" : document.querySelector(`[data-qr-for="${table.id}"] svg`)?.outerHTML || "",
    })),
  });
  const printQrSheet = () => {
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;";
    document.body.appendChild(frame);
    const doc = frame.contentWindow.document;
    doc.open();
    doc.write(qrSheetHtml());
    doc.close();
    frame.contentWindow.focus();
    frame.contentWindow.print();
    window.setTimeout(() => document.body.removeChild(frame), 1000);
  };
  const downloadQrSheet = () => {
    const blob = new Blob([qrSheetHtml()], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "table-qr-codes.html";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };
  const canonicalUrl = storefrontUrl(workspace?.company?.slug, store.slug);
  const legacyUrl = legacyOrderUrl(publicToken, origin);
  // Prefer the branded store page and fall back to the legacy tokenised link
  // until the storefront host is configured.
  const publicUrl = canonicalUrl || legacyUrl;
  const requirePayment = Boolean((store.preferences || {}).public_order_require_payment);
  const toggleRequirePayment = async () => {
    setBusy(true);
    try {
      await api.setStorePublicOrder(token, storeId, { enabled: true, require_online_payment: !requirePayment });
      await onRefreshWorkspace?.();
      notify?.(!requirePayment ? "Online payment required before the order is confirmed" : "Customers can now pay at the counter");
    } catch (error) {
      notify?.(error.message || "Could not update online payment");
    } finally {
      setBusy(false);
    }
  };
  const chatEnabled = (store.preferences || {}).chat_enabled !== false;
  const toggleChat = async () => {
    setBusy(true);
    try {
      await api.setStorePublicOrder(token, storeId, { enabled, chat_enabled: !chatEnabled });
      await onRefreshWorkspace?.();
      notify?.(!chatEnabled ? "Customer chat turned on" : "Customer chat turned off");
    } catch (error) {
      notify?.(error.message || "Could not update customer chat");
    } finally {
      setBusy(false);
    }
  };
  const toggleReplyEmail = async () => {
    setBusy(true);
    try {
      const chatReplyEmail = (store.preferences || {}).chat_reply_email !== false;
      await api.setStorePublicOrder(token, storeId, { enabled, chat_reply_email: !chatReplyEmail });
      await onRefreshWorkspace?.();
      notify?.(!chatReplyEmail ? "Reply emails turned on" : "Reply emails turned off");
    } catch (error) {
      notify?.(error.message || "Could not update reply emails");
    } finally {
      setBusy(false);
    }
  };
  const toggle = async () => {
    setBusy(true);
    try {
      await api.setStorePublicOrder(token, storeId, { enabled: !enabled });
      await onRefreshWorkspace?.();
      notify?.(!enabled ? "Online ordering enabled" : "Online ordering disabled");
    } catch (error) {
      notify?.(error.message || "Could not update online ordering");
    } finally {
      setBusy(false);
    }
  };
  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Online ordering</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Customers order from a public link or a QR at the table; tickets land on the kitchen board.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><QrCode size={17} /></div></div><label className="mt-6 flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={enabled} onChange={toggle} disabled={busy || loading} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Enable online ordering<span className="block text-[10px] font-normal text-[#92939d]">Turns on the public menu and order submission for this store.</span></span></label>{enabled && <div className="mt-5 space-y-4"><label className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={requirePayment} onChange={toggleRequirePayment} disabled={busy || loading} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Require payment before the order is confirmed<span className="block text-[10px] font-normal text-[#92939d]">Customers scan a KHQR and pay online; the ticket reaches the kitchen once paid.</span></span></label><label className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={chatEnabled} onChange={toggleChat} disabled={busy || loading} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Customer chat<span className="block text-[10px] font-normal text-[#92939d]">Let shoppers message the store from the store page. Replies arrive in Inbox.</span></span></label><label className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={(store.preferences || {}).chat_reply_email !== false} onChange={toggleReplyEmail} disabled={busy || loading} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Email the customer when you reply<span className="block text-[10px] font-normal text-[#92939d]">If a shopper left an email, tell them there is a reply. At most one per quiet hour.</span></span></label>{publicUrl && <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Store page link</p><div className="mt-2 flex items-center gap-2"><input readOnly value={publicUrl} className="h-10 min-w-0 flex-1 rounded-lg border border-[#dfdfe8] bg-white px-3 text-xs" /><Button variant="outline" onClick={() => { navigator.clipboard?.writeText(publicUrl); notify?.("Link copied"); }}>Copy</Button></div>{canonicalUrl && legacyUrl && <p className="mt-2 text-[10px] leading-4 text-[#92939d]">The previous tokenised <span className="font-semibold">/order/…</span> link still works — share either one.</p>}</div>}{tables.length > 0 && <div><div className="flex items-center justify-between gap-2"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Table QR codes</p><div className="flex gap-2"><Button variant="outline" size="sm" onClick={printQrSheet}>Print codes</Button><Button variant="outline" size="sm" onClick={downloadQrSheet}>Download</Button></div></div><div className="mt-3 grid gap-3 sm:grid-cols-3 lg:grid-cols-4">{tables.map((table) => <div key={table.id} className="rounded-xl border border-[#e9e9ef] p-3 text-center"><div data-qr-for={table.id}>{table.qr_token ? <QRCodeSVG value={`${origin}/order/${table.qr_token}`} size={96} className="mx-auto" /> : <p className="py-6 text-[10px] text-[#92939d]">No code</p>}</div><p className="mt-2 text-xs font-bold text-[#4d4e57]">{table.name}</p>{confirmRotate === table.id ? <div className="mt-2 space-y-1"><p className="text-[10px] leading-4 text-[#c2564b]">The printed code stops working. Continue?</p><div className="flex justify-center gap-1"><Button variant="outline" size="sm" disabled={rotating} onClick={() => setConfirmRotate(null)}>Cancel</Button><Button size="sm" disabled={rotating} onClick={() => rotateQr(table)}>{rotating ? "Rotating..." : "Rotate"}</Button></div></div> : <button type="button" onClick={() => setConfirmRotate(table.id)} className="mt-2 text-[10px] font-bold text-[#6957f5] hover:underline">Rotate code</button>}</div>)}</div></div>}</div>}<div className="mt-6 rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4 text-[11px] leading-5 text-[#858690]">The public page is a separate, unauthenticated surface. Orders arrive as open tickets with an <span className="font-semibold text-[#5a5b64]">Online</span> or <span className="font-semibold text-[#5a5b64]">QR</span> badge; settle them at the register as usual.</div></div>;}

// Branding for the public store page. Accents come from the API so the editor
// cannot offer a preset the API would reject; the API also guarantees every
// preset is readable, so there is no free colour picker here on purpose.
const STORE_DISPLAY_FIELDS = [
  { key: "sku", label: "SKU", detail: "Your own product code." },
  { key: "brand", label: "Brand", detail: "The brand or maker." },
  { key: "unit", label: "Unit", detail: "How it is sold - each, kg, box." },
  { key: "barcode", label: "Barcode", detail: "The barcode number." },
  { key: "attributes", label: "Specs", detail: "The attribute fields you filled in, such as colour, size or storage." },
  { key: "serials", label: "Serial numbers", detail: "Masked to the first two and last three characters - AB******789 - never the full serial." },
];

const STORE_DAYS = [["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"], ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"]];

function StorefrontBrandingCard({ workspace, token, storeId, onUpdateStore, notify, loading }) {
  const store = workspace?.store || {};
  const saved = store.storefront || {};
  const savedSocials = saved.socials || {};
  const savedPolicies = saved.policies || {};
  const [accents, setAccents] = useState([]);
  // Which image field the media library is currently choosing for, or null.
  const [picker, setPicker] = useState(null);
  // Which image field is mid-upload, plus any message to show under that field.
  const [uploading, setUploading] = useState("");
  const [uploadError, setUploadError] = useState({});
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(() => ({
    tagline: saved.tagline || "",
    listed: Boolean(store.listed_in_directory),
    // Only an explicit false pauses ordering; anything else means open.
    acceptOrders: saved.accept_orders !== false,
    accent: saved.accent || "violet",
    banner: saved.banner || "",
    logo: saved.logo || "",
    cover: saved.cover || "",
    // Which extra product fields shoppers may see. Absent means the API defaults,
    // which are all off.
    display: saved.display || {},
    telegram: savedSocials.telegram || "",
    instagram: savedSocials.instagram || "",
    facebook: savedSocials.facebook || "",
    returns: savedPolicies.returns || "",
    delivery: savedPolicies.delivery || "",
    hours: Array.isArray(saved.hours) ? saved.hours : [],
  }));
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const rows = await api.storefrontAccents(token);
        if (active) setAccents(Array.isArray(rows) ? rows : []);
      } catch { /* keep the empty state; accent still saves as-is */ }
    })();
    return () => { active = false; };
  }, [token]);
  const setField = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const hourFor = (day) => form.hours.find((row) => row.day === day);
  const setHour = (day, patch) => setForm((current) => {
    const rest = current.hours.filter((row) => row.day !== day);
    const next = { day, open: "09:00", close: "21:00", closed: false, ...(hourFor(day) || {}), ...patch };
    // Keep Monday-first order so the list reads like a shop sign.
    const order = STORE_DAYS.map(([key]) => key);
    return { ...current, hours: [...rest, next].sort((a, b) => order.indexOf(a.day) - order.indexOf(b.day)) };
  });
  const save = async () => {
    setBusy(true);
    try {
      const trimmed = (value) => value.trim() || null;
      const result = await onUpdateStore?.({
        listed_in_directory: form.listed,
        storefront: {
          tagline: trimmed(form.tagline),
          accent: form.accent || null,
          banner: trimmed(form.banner),
          logo: trimmed(form.logo),
          cover: trimmed(form.cover),
          accept_orders: form.acceptOrders,
          socials: { telegram: form.telegram.trim(), instagram: form.instagram.trim(), facebook: form.facebook.trim() },
          policies: { returns: form.returns.trim(), delivery: form.delivery.trim() },
          hours: form.hours,
          display: form.display || {},
        },
      });
      if (result) notify?.("Store page saved");
    } catch (error) {
      notify?.(error.message || "Could not save the store page");
    } finally {
      setBusy(false);
    }
  };
  // Uploading replaces the old paste-a-URL flow: the file goes to the same media
  // store product images use and the returned URL is kept on the form, so the
  // merchant never handles a link.
  const uploadImage = async (field, file, input) => {
    if (!file) return;
    setUploading(field);
    setUploadError((current) => ({ ...current, [field]: "" }));
    try {
      // Shrink before sending: a photo off a phone is several megabytes and thousands
      // of pixels wide, for something the page paints at a few hundred. Doing it here
      // means a normal picture of a shopfront simply works.
      const asset = await api.uploadMediaAsset(token, await shrinkForUpload(file, { surface: field }));
      setField(field, asset.url);
      notify?.("Image uploaded");
    } catch (uploadFailure) {
      setUploadError((current) => ({ ...current, [field]: uploadFailure.message || "Could not upload the image" }));
    } finally {
      setUploading("");
      // Allow the same file to be chosen again after a failure.
      if (input) input.value = "";
    }
  };
  const storeLink = storefrontUrl(workspace?.company?.slug, store.slug);
  const inputClass = "h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-3 text-xs outline-none focus:border-[#887bf3]";
  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-7"><div className="flex items-start justify-between"><div><h3 className="text-sm font-extrabold">Store page</h3><p className="mt-1 text-xs leading-5 text-[#92939d]">Branding customers see on your public page.</p></div><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Store size={17} /></div></div>
    <div className="mt-6 space-y-4">
      <label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Tagline</span><input value={form.tagline} onChange={(event) => setField("tagline", event.target.value)} maxLength={140} placeholder="Roasted daily in Phnom Penh" className={`mt-1.5 ${inputClass}`} /></label>
      <label className="flex items-start gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={form.listed} onChange={(event) => setField("listed", event.target.checked)} className="mt-0.5 h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">List this store in the public directory<span className="block text-[10px] font-normal text-[#92939d]">Shows the store on the Stores page so shoppers can discover it. Turn this off to keep the page reachable only by its own link.</span></span></label>
      <label className="flex items-start gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={form.acceptOrders} onChange={(event) => setField("acceptOrders", event.target.checked)} className="mt-0.5 h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Accept online orders<span className="block text-[10px] font-normal text-[#92939d]">Turn this off when the kitchen is at capacity. The menu still shows, but customers cannot place an order.</span></span></label>
      <label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Announcement banner</span><input value={form.banner} onChange={(event) => setField("banner", event.target.value)} maxLength={160} placeholder="Free delivery over $10" className={`mt-1.5 ${inputClass}`} /></label>
      <div><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Accent</span><div className="mt-2 flex flex-wrap gap-2">{accents.length === 0 ? <span className="text-[11px] text-[#92939d]">Loading accents...</span> : accents.map((preset) => <button key={preset.key} type="button" onClick={() => setField("accent", preset.key)} aria-pressed={form.accent === preset.key} className={form.accent === preset.key ? "flex items-center gap-2 rounded-lg border-2 border-[#6957f5] px-2.5 py-1.5 text-[11px] font-bold" : "flex items-center gap-2 rounded-lg border-2 border-[#e9e9ef] px-2.5 py-1.5 text-[11px] font-semibold text-[#4f5059]"}><span className="h-3.5 w-3.5 rounded-full" style={{ backgroundColor: `rgb(${preset.brand})` }} />{preset.label}</button>)}</div><p className="mt-1.5 text-[10px] text-[#92939d]">Presets are contrast-checked, so your page stays readable.</p></div>
      <div className="grid gap-4 sm:grid-cols-2">{[["logo", "Logo", "Square mark shown on the directory card and your store page. Scaled down automatically, so any photo works."], ["cover", "Cover image", "Wide banner behind your logo on the store page. Scaled down automatically, so any photo works."]].map(([field, label, hint]) => <div key={field}><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">{label}</span><div className="mt-1.5 flex h-24 w-full items-center justify-center overflow-hidden rounded-xl border border-dashed border-[#dfdfe8] bg-[#fafafd]">{form[field] ? <img src={form[field]} alt="" className="h-full w-full object-cover" /> : <span className="flex flex-col items-center gap-1 text-[#c4c4ce]"><Image size={18} /><span className="text-[10px] font-semibold">No image yet</span></span>}</div><div className="mt-2 flex flex-wrap items-center gap-2"><label className={uploading === field ? "cursor-default rounded-lg bg-[#f0efff] px-3 py-1.5 text-[11px] font-bold text-[#a1a2ab]" : "cursor-pointer rounded-lg bg-[#f0efff] px-3 py-1.5 text-[11px] font-bold text-[#6957f5] hover:bg-[#e7e5ff]"}><input type="file" accept="image/*" className="hidden" disabled={Boolean(uploading)} onChange={(event) => uploadImage(field, event.target.files?.[0], event.target)} />{uploading === field ? "Uploading…" : "Upload"}</label><Button variant="outline" size="sm" type="button" onClick={() => setPicker(field)}>Library</Button>{form[field] && <button type="button" onClick={() => setField(field, "")} className="text-[11px] font-semibold text-[#92939d] hover:text-[#c2564b]">Remove</button>}</div><p className="mt-1 text-[10px] text-[#92939d]">{hint}</p>{uploadError[field] && <p className="mt-1 text-[10px] font-semibold text-[#c2564b]">{uploadError[field]}</p>}</div>)}</div>
      {picker && <MediaLibraryModal token={token} notify={notify} onClose={() => setPicker(null)} onPick={(url) => { setField(picker, url); setPicker(null); }} />}
      <div className="grid gap-4 sm:grid-cols-3"><label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Telegram</span><input value={form.telegram} onChange={(event) => setField("telegram", event.target.value)} placeholder="@shop" className={`mt-1.5 ${inputClass}`} /></label><label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Instagram</span><input value={form.instagram} onChange={(event) => setField("instagram", event.target.value)} placeholder="shop" className={`mt-1.5 ${inputClass}`} /></label><label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Facebook</span><input value={form.facebook} onChange={(event) => setField("facebook", event.target.value)} placeholder="shop" className={`mt-1.5 ${inputClass}`} /></label></div>
      <div><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Opening hours</span><div className="mt-2 space-y-1.5">{STORE_DAYS.map(([day, label]) => { const row = hourFor(day); return <div key={day} className="flex items-center gap-2"><span className="w-20 text-[11px] font-semibold text-[#4f5059]">{label}</span><input type="checkbox" checked={Boolean(row?.closed)} onChange={(event) => setHour(day, { closed: event.target.checked })} className="h-3.5 w-3.5 accent-[#6957f5]" aria-label={`${label} closed`} /><input type="time" value={row?.open || "09:00"} onChange={(event) => setHour(day, { open: event.target.value })} disabled={Boolean(row?.closed)} className="h-9 rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs disabled:opacity-40" /><span className="text-[11px] text-[#92939d]">to</span><input type="time" value={row?.close || "21:00"} onChange={(event) => setHour(day, { close: event.target.value })} disabled={Boolean(row?.closed)} className="h-9 rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs disabled:opacity-40" /><span className="text-[10px] text-[#a1a2ab]">tick = closed</span></div>; })}</div><p className="mt-1.5 text-[10px] text-[#92939d]">Leave every day unticked and untouched to hide the open/closed status.</p></div>
      <div className="rounded-xl border border-[#e9e9ef] p-4">
        <p className="text-xs font-bold text-[#4f5059]">What shoppers see on a product</p>
        <p className="mt-1 text-[11px] leading-4 text-[#92939d]">Name, photo, description, price and variants are always shown. Everything below is your choice, and stays hidden until you turn it on.</p>
        <div className="mt-3 space-y-1">
          {STORE_DISPLAY_FIELDS.map((field) => (
            <label key={field.key} className="flex items-start gap-3 border-b border-[#f0f0f3] py-2.5 last:border-0">
              <input type="checkbox" checked={Boolean((form.display || {})[field.key])} onChange={(event) => setField("display", { ...(form.display || {}), [field.key]: event.target.checked })} className="mt-0.5 h-4 w-4 accent-[#6957f5]" />
              <span className="text-xs font-semibold text-[#4f5059]">{field.label}<span className="block text-[10px] font-normal text-[#92939d]">{field.detail}</span></span>
            </label>
          ))}
        </div>
      </div>
      <div className="grid gap-4 sm:grid-cols-2"><label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Returns policy</span><textarea value={form.returns} onChange={(event) => setField("returns", event.target.value)} rows={2} className="mt-1.5 w-full rounded-lg border border-[#dfdfe8] bg-white px-3 py-2 text-xs outline-none focus:border-[#887bf3]" /></label><label className="block"><span className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Delivery policy</span><textarea value={form.delivery} onChange={(event) => setField("delivery", event.target.value)} rows={2} className="mt-1.5 w-full rounded-lg border border-[#dfdfe8] bg-white px-3 py-2 text-xs outline-none focus:border-[#887bf3]" /></label></div>
    </div>
    <div className="mt-6 flex flex-wrap items-center gap-2"><Button onClick={save} disabled={busy || loading}>{busy ? "Saving..." : "Save store page"}</Button>{storeLink && <Button variant="outline" onClick={() => window.open(storeLink, "_blank", "noopener,noreferrer")}><ExternalLink size={14} /> Preview</Button>}</div>
  </div>;
}

// One storefront switch in the All stores list. A switch whose prerequisite is
// missing is disabled rather than hidden and keeps its reason visible, so the
// merchant sees what to turn on first instead of hunting for a control that
// "disappeared" (see lib/storeListing.js). The help line is a real line of text
// rather than a hover tooltip on purpose: this screen is used on tablets, where
// a `title` tooltip never appears, and the merchants who most need the
// explanation are the ones who would not think to hover.
function StorefrontSwitch({ label, help, checked, disabled, reason, busy, onChange }) {
  const muted = Boolean(disabled) || Boolean(busy);
  return <label className={muted ? "flex items-start gap-2 text-[11px] font-semibold text-[#b3b4bd]" : "flex items-start gap-2 text-[11px] font-semibold text-[#4f5059]"} title={reason || undefined}><input type="checkbox" checked={Boolean(checked)} disabled={muted} onChange={(event) => onChange(event.target.checked)} className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-[#6957f5]" /><span><span className="block">{label}{reason && <span className="font-normal text-[#b3b4bd]"> - {reason}</span>}</span>{help && <span className="mt-0.5 block max-w-[46ch] text-[10px] font-normal leading-4 text-[#92939d]">{help}</span>}</span></label>;
}

function LiveSettingsView({ workspace, stores = [], currencies, companyCurrencies, rates, onUpdateCurrencies, onCreateRate, onUpdateCompany, onUpdateStore, onVerifyCompanyLink, onVerifyStoreLink, onRefreshWorkspace, onCreateStore, onToggleStoreActive, user, token, notify, loading, error, memberRole = "owner" }) {  const [section, setSection] = useState(() => { try { const wanted = sessionStorage.getItem("chmaba.settings.openSection"); if (wanted) { sessionStorage.removeItem("chmaba.settings.openSection"); return wanted; } } catch { /* ignore storage failures */ } return "Company profile"; });
  // The setup coach can ask for a section while Settings is already open.
  useEffect(() => {
    const open = (event) => { if (event.detail) { setSection(event.detail); try { sessionStorage.removeItem("chmaba.settings.openSection"); } catch { /* ignore storage failures */ } } };
    window.addEventListener("chmaba:open-settings-section", open);
    return () => window.removeEventListener("chmaba:open-settings-section", open);
  }, []);
  // Fail-open: only hide the Tables section when the API explicitly reports a
  // capability list that omits "tables".
  const tablesEnabled = !Array.isArray(workspace?.capabilities) || workspace.capabilities.includes("tables");  const [allStores, setAllStores] = useState([]);  const fetchAllStores = async () => { try { const rows = await api.stores(token, { include_inactive: true }); setAllStores(rows); } catch (requestError) { setAllStores(stores); } };  useEffect(() => { if (memberRole === "owner") fetchAllStores(); }, [token, memberRole]);
  // The storefront switches save through owner-gated endpoints - `settings_manage_roles`
  // on PATCH /stores/{id} and PATCH /stores/{id}/public-order - so the card that
  // hosts them is owner-only too: a manager must not be handed a switch that
  // would fail on save. `canEditSettingsSection` already keeps the whole pane
  // read-only for a non-owner; this is the same predicate the card uses.
  const canManageStorefront = canEditSettingsSection(memberRole, "Store settings");
  // Which control is mid-save, keyed `<store id>:<kind>` so one row saving never
  // disables another row's switches.
  const [storeControlBusy, setStoreControlBusy] = useState("");
  const applyStoreUpdate = async (store, updated) => {
    // `PATCH /stores/{id}` answers with the whole store, so the row is replaced
    // rather than merged: the next accept-orders save needs the fresh branding.
    setAllStores((rows) => rows.map((row) => (row.id === store.id ? updated : row)));
    // The active store also feeds the Online ordering and Store page cards.
    if (store.id === workspace?.store?.id) await onRefreshWorkspace?.();
  };
  const setStoreOrdering = async (store, enabled) => {
    if (!canManageStorefront) return;
    setStoreControlBusy(`${store.id}:ordering`);
    try {
      // This endpoint answers with the public-order settings only, not a store.
      await api.setStorePublicOrder(token, store.id, orderingPatch(enabled));
      await applyStoreUpdate(store, { ...store, public_order_enabled: Boolean(enabled) });
      notify?.(enabled ? `${store.name} can now take online orders` : `Online ordering turned off for ${store.name}`);
    } catch (error) {
      notify?.(error.message || "Could not update online ordering");
    } finally {
      setStoreControlBusy("");
    }
  };
  const setStoreListed = async (store, listed) => {
    if (!canManageStorefront) return;
    setStoreControlBusy(`${store.id}:listed`);
    try {
      await applyStoreUpdate(store, await api.updateStore(token, store.id, listingPatch(listed)));
      notify?.(listed ? `${store.name} is listed in the directory` : `${store.name} is no longer listed`);
    } catch (error) {
      notify?.(error.message || "Could not update the directory listing");
    } finally {
      setStoreControlBusy("");
    }
  };
  const setStoreAcceptOrders = async (store, accept) => {
    if (!canManageStorefront) return;
    setStoreControlBusy(`${store.id}:accept`);
    try {
      await applyStoreUpdate(store, await api.updateStore(token, store.id, acceptOrdersPatch(store.storefront, accept)));
      notify?.(accept ? `${store.name} is accepting orders again` : `${store.name} is paused - the menu stays up, ordering is off`);
    } catch (error) {
      notify?.(error.message || "Could not update the order pause");
    } finally {
      setStoreControlBusy("");
    }
  };
  // Turning the master switch off is the only one of the three that breaks
  // printed table QR codes, so it asks first. Pausing orders does not - it is
  // meant to be flipped at a busy moment, and a dialog there would just be in
  // the way.
  const [hidePageTarget, setHidePageTarget] = useState(null);
  const [qrStore, setQrStore] = useState(null);
  const requestStoreOrdering = (store, enabled) => {
    if (enabled) { setStoreOrdering(store, true); return; }
    setHidePageTarget(store);
  };
const [storeModalOpen, setStoreModalOpen] = useState(false);
const [companyForm, setCompanyForm] = useState({ name: workspace?.company?.name || "", slug: workspace?.company?.slug || "", country: workspace?.company?.country || "", address: workspace?.company?.address || "", phone: workspace?.company?.phone || "", email: workspace?.company?.email || "", tax_id: workspace?.company?.tax_id || "", vertical: workspace?.company?.vertical || "general" });
const [storeForm, setStoreForm] = useState({ name: workspace?.store?.name || "", slug: workspace?.store?.slug || "", address: workspace?.store?.address || "", phone: workspace?.store?.phone || "", email: workspace?.store?.email || "", timezone: workspace?.store?.timezone || "Asia/Phnom_Penh", service_tax_rate: workspace?.store?.service_tax_rate ?? 10 });
const [newStore, setNewStore] = useState({ name: "", slug: "", listed_in_directory: defaultListedInDirectory(workspace?.company?.vertical), address: "", phone: "", timezone: "Asia/Phnom_Penh", currency_code: workspace?.store?.currency_code || "USD" });  // An empty address means "generate one from the name" server-side, so it is left
  // out of the body rather than sent as "" (which the API would reject).
  const addressBody = (body) => (body && body.slug ? body : { ...body, slug: undefined });  const saveCompany = async () => { const result = await onUpdateCompany(addressBody({ ...companyForm, email: companyForm.email?.trim() || null, phone: companyForm.phone?.trim() || null })); if (result) notify("Company profile saved"); };const saveStore = async () => { const result = await onUpdateStore(addressBody({ ...storeForm, service_tax_rate: Number(storeForm.service_tax_rate) })); if (result) notify("Store settings saved"); };const submitNewStore = async (event) => { event.preventDefault(); const result = await onCreateStore(addressBody(newStore)); if (result) { setNewStore({ name: "", slug: "", listed_in_directory: defaultListedInDirectory(workspace?.company?.vertical), address: "", phone: "", timezone: "Asia/Phnom_Penh", currency_code: workspace?.store?.currency_code || "USD" }); setStoreModalOpen(false); } };const sections = [{ label: "Company profile", icon: Building2 }, { label: "Date & time", icon: CalendarDays }, { label: "Store settings", icon: Store }, { label: "Bank & KHQR", icon: QrCode }, { label: "Receipts", icon: Receipt }, { label: "Currencies", icon: CircleDollarSign }, { label: "Notifications", icon: Bell }, { label: "Loyalty & rewards", icon: Sparkles }, { label: "POS preferences", icon: ShoppingCart }, { label: "Customer display", icon: Monitor }, { label: "Inventory defaults", icon: Boxes }, { label: "Feature packs", icon: Layers }, { label: "Online ordering", icon: QrCode }, { label: "Store page", icon: Store }, ...(tablesEnabled ? [{ label: "Tables", icon: Users }] : []), { label: "Media library", icon: Image }, { label: "Cashier sessions", icon: LockKeyhole }, { label: "Security", icon: ShieldCheck }, { label: "Approval policy", icon: ShieldCheck }, { label: "About this workspace", icon: Users }];  const renderSettings = () => { switch (section) { case "Tables": return <TablesCard token={token} storeId={workspace?.store?.id} notify={notify} />; case "Online ordering": return <OnlineOrderingCard workspace={workspace} token={token} storeId={workspace?.store?.id} notify={notify} onRefreshWorkspace={onRefreshWorkspace} />; case "Store page": return <StorefrontBrandingCard workspace={workspace} token={token} storeId={workspace?.store?.id} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "Feature packs": return <FeaturePacksCard workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "Media library": return <MediaLibraryPane token={token} notify={notify} />; case "Approval policy": return <ApprovalPolicyPane token={token} notify={notify} memberRole={memberRole} />; case "Currencies": return <CurrenciesManagerPane workspace={workspace} currencies={currencies} companyCurrencies={companyCurrencies} rates={rates} onUpdateCurrencies={onUpdateCurrencies} onCreateRate={onCreateRate} token={token} notify={notify} loading={loading} />; case "Company profile": return <SettingsEditor title="Company profile" fields={companyForm} setFields={setCompanyForm} company onSave={saveCompany} loading={loading} />; case "Date & time": return <DateFormatCard workspace={workspace} onUpdateCompany={onUpdateCompany} notify={notify} loading={loading} />; case "Store settings": return <div className="space-y-5"><SettingsEditor title="Store settings" fields={storeForm} setFields={setStoreForm} companySlug={workspace?.company?.slug || ""} onSave={saveStore} loading={loading} />{canManageStorefront && <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">All stores</h3><p className="mt-1 text-[11px] text-[#999aa4]">Turn each location's storefront on or off, list it in the public directory, or pause its orders. The last active store stays on.</p></div><Button variant="outline" size="sm" onClick={fetchAllStores} disabled={loading}><RefreshCw size={13} /> Refresh</Button></div><div className="mt-4 space-y-2">{allStores.map((store) => { const isCurrent = store.id === workspace?.store?.id; const activeNow = Boolean(store.is_active); const activeTotal = allStores.filter((candidate) => candidate.is_active).length; const storeLink = storefrontUrl(workspace?.company?.slug, store.slug) || (store.public_order_enabled ? legacyOrderUrl(store.public_order_token) : ""); const listing = storeListingState(store); const summary = storeListingSummary(listing); const gapNote = storefrontGapNote(store, { listed: listing.listed }); const hoursNote = listing.ordering ? (store.is_open === true ? "Open now" : store.is_open === false ? "Closed now" : "No opening hours set") : ""; const busyKey = (kind) => storeControlBusy === `${store.id}:${kind}`; return <div key={store.id} className="rounded-xl bg-[#fafafd] px-3 py-3"><div className="flex items-center gap-3"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f0eff5] text-[#6957f5]"><Store size={14} /></span><div className="min-w-0 flex-1"><p className="text-xs font-extrabold">{store.name}{isCurrent && <span className="ml-2 text-[9px] font-bold uppercase tracking-wide text-[#6957f5]">Current</span>}</p><p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{activeNow ? "Active" : "Deactivated"} · {store.address || "No address on file"}</p></div>{storeLink && <Button variant="outline" size="xs" disabled={loading} onClick={() => window.open(storeLink, "_blank", "noopener,noreferrer")}><ExternalLink size={12} /> Store link</Button>}{storeLink && <Button variant="outline" size="xs" disabled={loading} onClick={() => setQrStore(store)}><QrCode size={12} /> QR</Button>}{activeNow ? (activeTotal > 1 ? <Button variant="outline" size="xs" disabled={loading} onClick={() => onToggleStoreActive?.(store.id, false)}>Deactivate</Button> : <span className="text-[10px] font-semibold text-[#a1a2ab]">Last active</span>) : <Button size="xs" disabled={loading} onClick={() => onToggleStoreActive?.(store.id, true)}><RotateCcw size={12} /> Reactivate</Button>}</div><div className="mt-2.5 border-t border-[#f0f0f3] pt-2.5"><div className="flex flex-wrap items-center gap-2"><Badge tone={summary.tone} dot>{summary.label}</Badge>{hoursNote && <span className="text-[10px] font-semibold text-[#a1a2ab]">{hoursNote}</span>}</div><div className="mt-3"><StorefrontSwitch label="Public storefront" help="The store's public page and online ordering. Off hides it everywhere, including its table QR codes." checked={listing.ordering} disabled={!listing.canToggleOrdering} busy={busyKey("ordering")} onChange={(next) => requestStoreOrdering(store, next)} /><div className="ml-[22px] mt-3 flex flex-wrap items-start gap-x-5 gap-y-3 border-l-2 border-[#eeeeF2] pl-3.5"><StorefrontSwitch label="Listed in directory" help="Adds it to the public Stores page. Off keeps it reachable only by its own link." checked={listing.listed} disabled={!listing.canList} reason={listing.listBlockedReason} busy={busyKey("listed")} onChange={(next) => setStoreListed(store, next)} /><StorefrontSwitch label="Accepting orders" help="A pause for a busy kitchen. The menu stays up, ordering is off." checked={listing.acceptOrders} disabled={!listing.canAcceptOrders} reason={listing.acceptBlockedReason} busy={busyKey("accept")} onChange={(next) => setStoreAcceptOrders(store, next)} /></div></div>{gapNote && <p className="mt-3 text-[10px] font-semibold text-[#ad7d1c]">{gapNote}</p>}</div></div>; })}</div></div>}{hidePageTarget && <Modal open onClose={() => setHidePageTarget(null)} title="Hide this store's public page?" description={`${hidePageTarget.name} will stop taking orders from its public page, and its table QR codes will stop working.`} width="max-w-[470px]" dismissOnBackdrop={false}><p className="text-xs leading-5 text-[#4f5059]">It also disappears from the public Stores page. Counter sales in the POS are unaffected, and you can turn the page back on at any time.</p><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setHidePageTarget(null)}>Keep it public</Button><Button variant="danger" className="flex-1" onClick={() => { const target = hidePageTarget; setHidePageTarget(null); setStoreOrdering(target, false); }}>Hide the page</Button></div></Modal>}{qrStore && <StoreQrModal store={qrStore} link={storefrontUrl(workspace?.company?.slug, qrStore.slug) || (qrStore.public_order_enabled ? legacyOrderUrl(qrStore.public_order_token) : "")} onClose={() => setQrStore(null)} notify={notify} />}</div>; case "Bank & KHQR": return <BankKhqrPane workspace={workspace} stores={stores} onUpdateCompany={onUpdateCompany} onUpdateStore={onUpdateStore} onVerifyCompanyLink={onVerifyCompanyLink} onVerifyStoreLink={onVerifyStoreLink} onRefreshWorkspace={onRefreshWorkspace} memberRole={memberRole} token={token} notify={notify} loading={loading} />; case "Notifications": return <StoreNotificationsCard workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "Receipts": return <ReceiptsPane workspace={workspace} onUpdateStore={onUpdateStore} onUpdateCompany={onUpdateCompany} notify={notify} loading={loading} />; case "Loyalty & rewards": return <SettingsLoyaltyCard workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "POS preferences": return <PosPrefsPane workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "Customer display": return <CustomerDisplayPane workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "Inventory defaults": return <InventoryPrefsPane workspace={workspace} onUpdateStore={onUpdateStore} notify={notify} loading={loading} />; case "About this workspace": return <WorkspaceOverviewPane workspace={workspace} token={token} />; case "Cashier sessions": return <SessionPolicyPane token={token} notify={notify} memberRole={memberRole} />; case "Security": return <AccountSecurityPane user={user} token={token} notify={notify} />; default: return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-6 text-sm text-[#92939d]">Select a section to configure.</div>; } };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Settings</h2><p className="mt-1 text-sm text-[#898a95]">Live company, store, and currency configuration.</p></div>{memberRole === "owner" && <Button variant="outline" data-coach="settings-add-store" onClick={() => setStoreModalOpen(true)}><Plus size={15} /> Add store</Button>}</div><div className="mt-7 grid gap-5 lg:grid-cols-[230px_1fr]"><aside className="flex gap-1 overflow-x-auto rounded-2xl border border-[#e9e9ef] bg-white p-2 lg:block lg:h-fit">{sections.filter(({ label }) => label !== "Approval policy" || memberRole === "owner").map(({ label, icon: Icon }) => <button key={label} onClick={() => setSection(label)} className={`flex shrink-0 items-center gap-2.5 rounded-xl px-3 py-2.5 text-left text-xs font-semibold transition lg:w-full ${section === label ? "bg-[#f0efff] text-[#6957f5]" : "text-[#7d7e88] hover:bg-[#f7f7fa]"}`}><Icon size={15} />{label}</button>)}</aside>{canEditSettingsSection(memberRole, section) ? renderSettings() : <><div className="mb-4 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-4 py-3 text-[11px] leading-5 text-[#858690]">Only the workspace owner can change these settings. You can review them here.</div><fieldset disabled className="m-0 min-w-0 border-0 p-0">{renderSettings()}</fieldset></>}</div><Modal open={storeModalOpen} onClose={() => setStoreModalOpen(false)} title="Add store" description="Your active plan controls how many stores you can add." width="max-w-[560px]" dismissOnBackdrop={false}><form onSubmit={submitNewStore} className="space-y-4"><Field label="Store name" required placeholder="e.g. Riverside store" value={newStore.name} onChange={(event) => setNewStore({ ...newStore, name: event.target.value })} /><div><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Web address</span><div className="flex flex-col overflow-hidden rounded-xl border border-[#dfdfe8] bg-white focus-within:border-[#887bf3] sm:flex-row sm:items-stretch"><span className="flex shrink-0 items-center whitespace-nowrap border-b border-[#eeeeF2] bg-[#f7f7fa] px-3 py-2 text-[11px] font-semibold text-[#92939d] sm:border-b-0 sm:border-r sm:py-0">{STOREFRONT_HOST}/{(workspace?.company?.slug || "").trim() || "your-business"}/</span><input value={newStore.slug} onChange={(event) => setNewStore({ ...newStore, slug: event.target.value.toLowerCase() })} placeholder="riverside" aria-label="Store web address" className="h-11 min-w-0 flex-1 px-3 text-xs outline-none" /></div><p className="mt-1 text-[10px] text-[#92939d]">Leave blank to use the store name. Old links keep working after a change.</p></div><label className="flex items-start gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={Boolean(newStore.listed_in_directory)} onChange={(event) => setNewStore({ ...newStore, listed_in_directory: event.target.checked })} className="mt-0.5 h-4 w-4 shrink-0 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">List this store in the public directory<span className="block text-[10px] font-normal text-[#92939d]">Shows it on the public Stores page. It appears once online ordering is on, and you can change this any time in Settings.</span></span></label><Field label="Address" placeholder="Street, city" value={newStore.address} onChange={(event) => setNewStore({ ...newStore, address: event.target.value })} /><div className="grid gap-4 sm:grid-cols-2"><Field label="Phone" placeholder="+855 ..." value={newStore.phone} onChange={(event) => setNewStore({ ...newStore, phone: event.target.value })} /><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Currency</span><Dropdown value={newStore.currency_code} onChange={(v) => setNewStore({ ...newStore, currency_code: v })} options={[{ value: "USD", label: "USD" }, { value: "KHR", label: "KHR" }, { value: "THB", label: "THB" }]} /></label></div><div className="flex gap-2 pt-2"><Button variant="outline" className="flex-1" type="button" onClick={() => setStoreModalOpen(false)}>Cancel</Button><Button className="flex-1" type="submit" disabled={loading}>{loading ? "Creating..." : "Create store"} <Check size={15} /></Button></div></form></Modal></div>;}

function BankKhqrPane({ workspace, stores = [], onUpdateCompany, onUpdateStore, onVerifyCompanyLink, onVerifyStoreLink, onRefreshWorkspace, memberRole = "owner", notify, loading, token }) {  const isOwner = memberRole === "owner";  const company = workspace?.company || {};  const currentStore = workspace?.store || {};  const [companyLink, setCompanyLink] = useState(company.aba_payway_link || "");  const [storeLink, setStoreLink] = useState(currentStore.aba_payway_link || "");  const [companyLinkKhr, setCompanyLinkKhr] = useState(company.aba_payway_links?.KHR?.link || "");  const [storeLinkKhr, setStoreLinkKhr] = useState(currentStore.aba_payway_links?.KHR?.link || "");  const [busy, setBusy] = useState("");  const [scan, setScan] = useState(null);  const scanRef = useRef(null);  const scanTimerRef = useRef(null);  // Telemetry is best-effort and value-free: a scope, a paste length bucket, a
  // verification outcome. The link itself is never read.
  const track = (name, props) => safeTrack(analytics, name, props);  const reportVerification = (scope, result) => { if (!result) { track("payments.khqr_verify_failed", { reason: "request_failed" }); return; } if (result.ok) track("payments.khqr_verified", { scope }); else track("payments.khqr_verify_failed", { reason: result.aba_payway_status || "invalid" }); };  useEffect(() => { track("payments.khqr_section_opened", { scope: "settings" }); }, []);  useEffect(() => { setCompanyLink(company.aba_payway_link || ""); }, [company.aba_payway_link]);  useEffect(() => { setStoreLink(currentStore.aba_payway_link || ""); }, [currentStore.id, currentStore.aba_payway_link]);  useEffect(() => { setCompanyLinkKhr(company.aba_payway_links?.KHR?.link || ""); }, [company.aba_payway_links]);  useEffect(() => { setStoreLinkKhr(currentStore.aba_payway_links?.KHR?.link || ""); }, [currentStore.id, currentStore.aba_payway_links]);  const linkTone = (status) => status === "active" ? "green" : status === "pending" ? "yellow" : status === "error" ? "red" : "neutral";  const linkLabel = (status) => status === "active" ? "Verified" : status === "pending" ? "Saved" : status === "error" ? "Invalid" : "Not connected";  const companyPending = company.aba_payway_status === "pending";  const storePending = currentStore.aba_payway_status === "pending";  const pending = companyPending || storePending;  const saveCompany = async () => {    if (!isOwner) return;    setBusy("company");    try {      const result = await onUpdateCompany({ aba_payway_links: { USD: companyLink.trim() || null, KHR: companyLinkKhr.trim() || null } });      if (result) notify(result.aba_payway_status === "pending" ? "ABA PayWay link pending validation" : "Company KHQR link updated");    } finally { setBusy(""); }  };  const saveStore = async () => {    if (!isOwner) return;    setBusy("store");    try {      const result = await onUpdateStore({ aba_payway_links: { USD: storeLink.trim() || null, KHR: storeLinkKhr.trim() || null } });      if (result) notify(result.aba_payway_status === "pending" ? "Store ABA PayWay link pending validation" : "Store KHQR link updated");    } finally { setBusy(""); }  };  const testCompany = async () => {    if (!isOwner || busy !== "" || loading || !onVerifyCompanyLink) return;    setBusy("company-verify");    try { reportVerification("company", await onVerifyCompanyLink()); } finally { setBusy(""); }  };  const testStore = async () => {    if (!isOwner || busy !== "" || loading || !onVerifyStoreLink) return;    setBusy("store-verify");    try { reportVerification("store", await onVerifyStoreLink()); } finally { setBusy(""); }  };  const stopScan = () => { if (scanTimerRef.current) { window.clearInterval(scanTimerRef.current); scanTimerRef.current = null; } };  const closeScan = () => { stopScan(); scanRef.current = null; setScan(null); };  const runTestScan = async (scope) => {    if (!isOwner || busy !== "" || loading) return;    setBusy(`${scope}-scan`);    try {      const result = scope === "company" ? await api.testScanCompanyPaymentLink(token) : await api.testScanStorePaymentLink(token, currentStore.id);      const context = { scope, ...result, status: "PENDING", paid: false };      scanRef.current = context;      setScan(context);      track("payments.khqr_test_scan", { result: "started" });      notify("Scan the QR with a banking app to send a $0.10 test payment");      stopScan();      scanTimerRef.current = window.setInterval(async () => {        const current = scanRef.current;        if (!current || current.paid) { stopScan(); return; }        try {          const statusBody = { payment_public_id: current.payment_public_id };          const statusResult = current.scope === "company" ? await api.testScanCompanyPaymentLinkStatus(token, statusBody) : await api.testScanStorePaymentLinkStatus(token, currentStore.id, statusBody);          scanRef.current = { ...current, status: statusResult.status, paid: statusResult.paid };          setScan((prev) => prev ? { ...prev, status: statusResult.status, paid: statusResult.paid } : prev);          if (statusResult.paid || statusResult.status === "FAILED" || statusResult.status === "UNKNOWN") {
            if (statusResult.paid) await onRefreshWorkspace?.();            track("payments.khqr_test_scan", { result: statusResult.paid ? "paid" : "failed" });            stopScan();            if (statusResult.paid) notify("Test payment received — your ABA link works");          }        } catch { /* polling failures are non-fatal */ }      }, 4000);    } catch (error) { track("payments.khqr_test_scan", { result: "failed" }); notify(error.message || "Could not start the test payment"); } finally { setBusy(""); }  };  const linkField = (value, setValue, placeholder, coach) => <div className="flex flex-col gap-2 sm:flex-row"><input data-coach={coach} value={value} onChange={(event) => setValue(event.target.value)} onPaste={(event) => { const text = event.clipboardData?.getData("text") || ""; if (text) track("payments.khqr_link_pasted", { length_bucket: lengthBucket(text.length) }); }} placeholder={placeholder} disabled={!isOwner || busy !== ""} className="h-11 min-w-0 flex-1 rounded-xl border border-[#dfe0e8] bg-white px-3.5 text-sm outline-none transition placeholder:text-[#aaabb4] focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10" /><Button size="sm" onClick={() => { if (value.trim()) window.open(value.trim(), "_blank", "noopener,noreferrer"); }} disabled={!value.trim()} variant="outline"><ExternalLink size={14} /> Open</Button></div>;  const editableActions = (save, verify, scan, target) => <div className="mt-3 flex flex-wrap gap-2" {...(target === "company" ? { "data-coach": "settings-khqr" } : {})}><Button size="sm" disabled={!isOwner || busy !== "" || loading} onClick={save}>{busy === target ? "Saving..." : "Save link"}</Button><Button size="sm" variant="outline" disabled={!isOwner || busy !== "" || loading || (target === "company" ? !companyLink : !storeLink)} onClick={() => { if (target === "company") { setCompanyLink(""); saveCompany(); } else { setStoreLink(""); saveStore(); } }}>Remove</Button><Button size="sm" variant="outline" disabled={!isOwner || busy !== "" || loading || (target === "company" ? !company.aba_payway_link : !currentStore.aba_payway_link)} onClick={verify}><RefreshCw size={14} className={busy === `${target}-verify` ? "animate-spin" : ""} />{busy === `${target}-verify` ? "Testing..." : "Test connection"}</Button><Button size="sm" variant="outline" disabled={!isOwner || busy !== "" || loading || (target === "company" ? !company.aba_payway_link : !currentStore.aba_payway_link)} onClick={scan}><QrCode size={14} /> Test $0.10</Button></div>;  return <div className="space-y-5"><div className="rounded-2xl bg-[#17181c] p-5 text-white sm:p-6"><div className="flex items-start gap-4"><div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#c4f27c] text-[#17181c]"><QrCode size={18} /></div><div className="min-w-0"><h3 className="text-sm font-extrabold tracking-[-.02em]">Receive KHQR payments from your customers</h3><p className="mt-2 text-xs leading-5 text-[#a9aab2]">Connect your ABA PayWay payment link so your checkout can generate a KHQR that pays straight into your ABA account. After you submit, we link your store on ChmabaPay automatically — usually within 24 hours (often sooner) your checkout will be able to generate KHQR and the money will go into your account.</p></div></div></div>{pending && <div className="flex items-start gap-3 rounded-2xl border border-[#d7e8c9] bg-[#f6fbf1] p-4 text-xs text-[#465142]"><ShieldCheck size={16} className="mt-0.5 shrink-0 text-[#67a53c]" /><p>Your payment link is validated automatically. Once linked on ChmabaPay, your checkout posts will generate KHQR and payments will be deposited directly into your ABA account.</p></div>}<div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-extrabold">Company-wide KHQR</h3><p className="mt-1 text-[11px] text-[#999aa4]">One ABA PayWay link used by all stores in {company.name || "your workspace"}.</p></div><Badge tone={linkTone(company.aba_payway_status)} dot>{linkLabel(company.aba_payway_status)}</Badge></div><p className="mt-4 text-[10px] font-bold uppercase tracking-[.12em] text-[#a1a2ab]">ABA PayWay link</p><div className="mt-2">{linkField(companyLink, setCompanyLink, "https://link.payway.com.kh/ABAPAYpe518710Y", "khqr-link")}</div><p className="mt-3 text-[10px] font-bold uppercase tracking-[.12em] text-[#a1a2ab]">KHR link · {linkLabel(company.aba_payway_links?.KHR?.status || "none")}</p><div className="mt-2">{linkField(companyLinkKhr, setCompanyLinkKhr, "https://link.payway.com.kh/ABAPAYpe518710Y")}</div>{isOwner && editableActions(saveCompany, testCompany, () => runTestScan("company"), "company")}{!isOwner && <p className="mt-3 text-[11px] text-[#999aa4]">Only the workspace owner can change payment links.</p>}{company.aba_payway_status === "active" && company.aba_payway_link && <p className="mt-3 flex items-center gap-1.5 text-[11px] font-semibold text-[#67a53c]"><CheckCircle2 size={13} /> KHQR checkout is live for this workspace.</p>}</div><div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-extrabold">Store-level KHQR</h3><p className="mt-1 text-[11px] text-[#999aa4]">Optional. Set a different ABA account per store so each location receives its own payments.</p></div><Badge tone={currentStore.aba_payway_link ? linkTone(currentStore.aba_payway_status) : "neutral"} dot>{currentStore.aba_payway_link ? linkLabel(currentStore.aba_payway_status) : "Uses company link"}</Badge></div><p className="mt-4 text-[10px] font-bold uppercase tracking-[.12em] text-[#a1a2ab]">Current store · {currentStore.name}</p><div className="mt-2">{linkField(storeLink, setStoreLink, "https://link.payway.com.kh/ABAPAYpe518710Y")}</div><p className="mt-3 text-[10px] font-bold uppercase tracking-[.12em] text-[#a1a2ab]">KHR link · {currentStore.aba_payway_links?.KHR?.link ? linkLabel(currentStore.aba_payway_links?.KHR?.status || "none") : "Uses company link"}</p><div className="mt-2">{linkField(storeLinkKhr, setStoreLinkKhr, "https://link.payway.com.kh/ABAPAYpe518710Y")}</div>{isOwner && editableActions(saveStore, testStore, () => runTestScan("store"), "store")}{!isOwner && <p className="mt-3 text-[11px] text-[#999aa4]">Only the workspace owner can change payment links.</p>}{currentStore.aba_payway_status === "active" && currentStore.aba_payway_link && <p className="mt-3 flex items-center gap-1.5 text-[11px] font-semibold text-[#67a53c]"><CheckCircle2 size={13} /> This store has its own live KHQR.</p>}</div>{stores.length > 1 && <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><h3 className="text-sm font-extrabold">All stores</h3><p className="mt-1 text-[11px] text-[#999aa4]">Switch store from the top bar to configure a different location.</p><div className="mt-4 space-y-2">{stores.map((store) => <div key={store.id} className="flex items-center gap-3 rounded-xl bg-[#fafafd] px-3 py-3"><span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#f0eff5] text-[#6957f5]"><Store size={14} /></span><div className="min-w-0 flex-1"><p className="text-xs font-extrabold">{store.name}</p><p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{store.aba_payway_link || "Uses company-wide KHQR"}</p></div><Badge tone={store.aba_payway_link ? linkTone(store.aba_payway_status) : "neutral"} dot>{store.aba_payway_link ? linkLabel(store.aba_payway_status) : "Company"}</Badge></div>)}</div></div>}{scan && <Modal open onClose={closeScan} title={scan.scope === "company" ? "Test company payment" : "Test store payment"} description={"Scan this QR with any banking app to send a real " + scan.amount + " " + scan.currency + " test payment to your ABA account."} width="max-w-[420px]"><div className="text-center"><div className="mx-auto flex h-[210px] w-[210px] items-center justify-center rounded-2xl border-[7px] border-white bg-white p-3 shadow-sm"><QRCodeSVG value={scan.qr_string} size={190} includeMargin level="M" /></div><div className="mt-4 flex justify-center"><Badge tone={scan.paid ? "green" : scan.status === "FAILED" ? "red" : "yellow"} dot>{scan.paid ? "Payment received" : scan.status === "FAILED" ? "Failed" : "Waiting for payment"}</Badge></div><p className="mt-3 text-[11px] leading-5 text-[#92939d]">{scan.paid ? "Your ABA link is working — the test payment settled into your account." : "This is a real $0.10 USD test. We check every few seconds; the QR expires shortly."}</p></div></Modal>}</div>;}

export {
  SettingsEditor,
  SettingsPanel,
  buildReceiptDemo,
  RECEIPT_SECTIONS,
  RECEIPT_LANG,
  RECEIPT_TRANSLATIONS,
  tLabel,
  RECEIPT_ALIGN,
  RECEIPT_SIZE,
  RECEIPT_SPAN,
  RECEIPT_FONTS,
  RECEIPT_FONT_STACKS,
  RECEIPT_ZOOM,
  normalizeLayoutSection,
  getReceiptLayout,
  ReceiptSheetBody,
  ReceiptLiveSheet,
  LabelInput,
  ReceiptsPane,
  StoreNotificationsCard,
  SettingsLoyaltyCard,
  PosPrefsPane,
  InventoryPrefsPane,
  WorkspaceOverviewPane,
  AccountSecurityPane,
  CurrenciesManagerPane,
  ProfessionalSection,
  ReceiptProfessionalBody,
  ClassicSection,
  ReceiptClassicBody,
  ReceiptModal,
  LiveSettingsView,
  BankKhqrPane,
};
