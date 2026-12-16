import { useEffect, useState } from "react";
import { AlertTriangle, Ban, CalendarDays, Check, CircleDollarSign, Clock3, Download, Edit3, Plus, RefreshCw, Search } from "lucide-react";
import { api } from "../api";
import { formatDate } from "../lib/dateFormat";
import { Button, Badge, Field, Modal, Dropdown, IconButton, formatCurrencyAmount } from "../components/ui";
import { ConfirmDialog, SmallStat } from "./widgets";

const PAYMENT_METHODS = [
  { value: "cash", label: "Cash" },
  { value: "khqr", label: "KHQR / bank transfer" },
  { value: "bank", label: "Bank account" },
  { value: "card", label: "Card" },
  { value: "other", label: "Other" },
];
const METHOD_LABELS = Object.fromEntries(PAYMENT_METHODS.map((row) => [row.value, row.label]));
const STATUS_TABS = [
  { key: "open", label: "Open" },
  { key: "overdue", label: "Overdue" },
  { key: "all", label: "All" },
  { key: "paid", label: "Paid" },
  { key: "void", label: "Void" },
];

const localIso = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
const addDays = (iso, days) => {
  const date = new Date(`${iso}T00:00:00`);
  date.setDate(date.getDate() + days);
  return localIso(date);
};

function dueInfo(bill, todayIso) {
  if (bill.status === "paid") return { label: `Paid ${formatDate(bill.paid_on)}`, tone: "green" };
  if (bill.status === "void") return { label: "Void", tone: "neutral" };
  if (bill.is_overdue) return { label: `Overdue ${bill.days_overdue}d`, tone: "red" };
  const days = Math.round((new Date(`${bill.due_on}T00:00:00`) - new Date(`${todayIso}T00:00:00`)) / 86400000);
  if (days <= 0) return { label: "Due today", tone: "yellow" };
  return { label: `Due in ${days}d`, tone: days <= 7 ? "yellow" : "blue" };
}

function BillFormModal({ token, storeId, bill, categories, suppliers, currency, onClose, onSaved, notify }) {
  const today = localIso(new Date());
  const [form, setForm] = useState({
    supplier_id: bill?.supplier_id || "",
    vendor_name: bill?.vendor_name || "",
    invoice_number: bill?.invoice_number || "",
    category_id: bill?.category_id || categories[0]?.id || "",
    issued_on: bill?.issued_on || today,
    due_on: bill?.due_on || addDays(today, 14),
    amount: bill?.amount != null ? String(bill.amount) : "",
    tax_amount: bill?.tax_amount != null && Number(bill.tax_amount) > 0 ? String(bill.tax_amount) : "",
    notes: bill?.notes || "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const editing = Boolean(bill);
  const set = (patch) => setForm((current) => ({ ...current, ...patch }));

  const pickSupplier = (supplierId) => {
    const supplier = suppliers.find((row) => row.id === supplierId);
    set({ supplier_id: supplierId, vendor_name: supplier ? supplier.name : form.vendor_name });
  };

  const submit = async () => {
    const amount = Number(form.amount);
    if (!form.category_id || !(amount > 0)) return;
    if (!form.vendor_name.trim()) { setError("Enter the vendor or choose a supplier."); return; }
    if (!form.invoice_number.trim()) { setError("Enter the invoice number."); return; }
    if (form.due_on < form.issued_on) { setError("The due date cannot be before the issue date."); return; }
    if (Number(form.tax_amount || 0) > amount) { setError("Tax cannot be greater than the amount."); return; }
    setBusy(true);
    setError("");
    const common = {
      category_id: form.category_id,
      invoice_number: form.invoice_number.trim(),
      issued_on: form.issued_on,
      due_on: form.due_on,
      amount: form.amount,
      tax_amount: form.tax_amount || "0",
      notes: form.notes.trim() || null,
    };
    try {
      if (editing) {
        await api.updateSupplierBill(token, storeId, bill.id, { ...common, vendor_name: form.vendor_name.trim() });
        notify("Bill updated");
      } else {
        await api.createSupplierBill(token, storeId, {
          ...common,
          supplier_id: form.supplier_id || null,
          vendor_name: form.vendor_name.trim(),
        });
        notify("Bill recorded");
      }
      onSaved();
    } catch (requestError) {
      setError(requestError.message || "Could not save the bill");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open onClose={onClose} title={editing ? "Edit bill" : "Record a vendor bill"} description={`Amounts are recorded in ${currency}. A bill becomes an expense when it is paid.`} width="max-w-[620px]" dismissOnBackdrop={false}>
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Supplier on file (optional)</span>
          <Dropdown value={form.supplier_id} onChange={pickSupplier} options={[{ value: "", label: "No linked supplier" }, ...suppliers.map((supplier) => ({ value: supplier.id, label: supplier.name }))]} />
        </label>
        <Field label="Vendor" required value={form.vendor_name} onChange={(event) => set({ vendor_name: event.target.value })} placeholder="Who the bill is from" />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Invoice number" required value={form.invoice_number} onChange={(event) => set({ invoice_number: event.target.value })} placeholder="e.g. INV-0042" />
        <label className="block">
          <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Category</span>
          <Dropdown value={form.category_id} onChange={(value) => set({ category_id: value })} options={categories.map((row) => ({ value: row.id, label: row.name }))} placeholder="Choose a category" />
        </label>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Issued on" type="date" required value={form.issued_on} onChange={(event) => set({ issued_on: event.target.value })} />
        <Field label="Due on" type="date" required value={form.due_on} onChange={(event) => set({ due_on: event.target.value })} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Amount" type="number" min="0" step="0.01" required value={form.amount} onChange={(event) => set({ amount: event.target.value })} />
        <Field label="Tax included (optional)" type="number" min="0" step="0.01" value={form.tax_amount} onChange={(event) => set({ tax_amount: event.target.value })} hint="The part of the amount that is tax." />
      </div>
      <Field label="Note (optional)" value={form.notes} onChange={(event) => set({ notes: event.target.value })} placeholder="What the bill covers" />
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    </div>
    <div className="mt-5 flex gap-2">
      <Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
      <Button className="flex-1" onClick={submit} disabled={busy || !form.category_id || !(Number(form.amount) > 0)}><Check size={15} /> {busy ? "Saving..." : editing ? "Save changes" : "Record bill"}</Button>
    </div>
  </Modal>;
}

function PayBillModal({ token, storeId, bill, currency, onClose, onPaid, notify }) {
  const today = localIso(new Date());
  const [form, setForm] = useState({ paid_on: today, payment_method: "cash", reference: bill.invoice_number || "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      await api.paySupplierBill(token, storeId, bill.id, { paid_on: form.paid_on, payment_method: form.payment_method, reference: form.reference.trim() || null });
      notify("Bill paid and recorded as an expense");
      onPaid();
    } catch (requestError) {
      setError(requestError.message || "Could not pay the bill");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title="Pay bill" description="Paying records a posted expense for the bill's issue date; cash flow sees the payment on this date." width="max-w-[500px]" dismissOnBackdrop={false}>
    <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3.5">
      <div className="flex items-center justify-between gap-3"><p className="text-xs font-extrabold text-[#303139]">{bill.vendor_name}</p><p className="text-sm font-extrabold text-[#303139]">{formatCurrencyAmount(Number(bill.amount), currency)}</p></div>
      <p className="mt-1 text-[11px] text-[#92939d]">{bill.invoice_number} · {bill.category_name} · due {formatDate(bill.due_on)}{bill.is_overdue ? ` · ${bill.days_overdue} day${bill.days_overdue === 1 ? "" : "s"} overdue` : ""}</p>
    </div>
    <div className="mt-4 space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Paid on" type="date" required value={form.paid_on} onChange={(event) => setForm({ ...form, paid_on: event.target.value })} />
        <label className="block">
          <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Payment method</span>
          <Dropdown value={form.payment_method} onChange={(value) => setForm({ ...form, payment_method: value })} options={PAYMENT_METHODS} />
        </label>
      </div>
      <Field label="Reference (optional)" value={form.reference} onChange={(event) => setForm({ ...form, reference: event.target.value })} placeholder="Transfer or cheque number" />
      <p className="rounded-xl bg-[#f0efff] px-3 py-2 text-[11px] leading-5 text-[#5a4bc7]">This creates one posted expense for {formatCurrencyAmount(Number(bill.amount), currency)} in {bill.category_name}, dated on the bill's issue date. It replaces the accrued bill in that period, so the cost is not counted twice.</p>
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    </div>
    <div className="mt-5 flex gap-2">
      <Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
      <Button className="flex-1" onClick={submit} disabled={busy || !form.paid_on}><Check size={15} /> {busy ? "Paying..." : "Pay bill"}</Button>
    </div>
  </Modal>;
}

export function LiveBillsView({ token, storeId, workspace, notify }) {
  const currency = workspace?.store?.currency_code || "USD";
  const todayIso = localIso(new Date());
  const [bills, setBills] = useState([]);
  const [report, setReport] = useState(null);
  const [categories, setCategories] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [statusFilter, setStatusFilter] = useState("open");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [formOpen, setFormOpen] = useState(null);
  const [payTarget, setPayTarget] = useState(null);
  const [voidTarget, setVoidTarget] = useState(null);

  const load = async (status = statusFilter, applySearch = true) => {
    setLoading(true);
    setError("");
    const params = {};
    if (status === "open" || status === "overdue") params.status = "open";
    else if (status === "paid" || status === "void") params.status = status;
    if (applySearch && search.trim()) params.search = search.trim();
    try {
      const [list, due] = await Promise.all([
        api.supplierBills(token, storeId, params),
        api.billsDue(token, storeId),
      ]);
      setBills(status === "overdue" ? list.filter((bill) => bill.is_overdue) : list);
      setReport(due);
    } catch (requestError) {
      setError(requestError.message || "Could not load bills");
    } finally {
      setLoading(false);
    }
  };

  const loadOptions = async () => {
    try {
      const [supplierRows, categoryRows] = await Promise.all([api.suppliers(token), api.expenseCategories(token)]);
      setSuppliers(supplierRows.filter((row) => row.is_active !== false));
      setCategories(categoryRows.filter((row) => row.is_active));
    } catch { /* vendor name can still be typed */ }
  };

  useEffect(() => { loadOptions(); }, [token, storeId]);
  useEffect(() => { load(statusFilter, true); }, [token, storeId, statusFilter]);

  const chooseTab = (key) => {
    setStatusFilter(key);
  };

  const voidBill = async () => {
    const target = voidTarget;
    setVoidTarget(null);
    if (!target) return;
    try {
      await api.voidSupplierBill(token, storeId, target.id);
      notify("Bill voided");
      await load(statusFilter, true);
    } catch (requestError) {
      notify(requestError.message || "Could not void the bill");
    }
  };

  const aging = report?.aging || [];
  const reportCurrency = currency;

  const exportDues = async () => {
    try {
      const csv = await api.billsDueCsv(token, storeId);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `bills-due-${report?.as_of_date || todayIso}.csv`;
      link.click();
      URL.revokeObjectURL(link.href);
      notify("Bills due exported");
    } catch (requestError) {
      notify(requestError.message || "Could not export bills");
    }
  };

  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Bills</h2>
        <p className="mt-1 text-sm text-[#898a95]">Vendor invoices, due dates and what is overdue. Paying a bill records it as an expense.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={exportDues}><Download size={15} /> Export</Button>
        <Button variant="outline" onClick={() => load(statusFilter, true)} disabled={loading}><RefreshCw size={15} /> Refresh</Button>
        <Button onClick={() => setFormOpen({ bill: null })}><Plus size={15} /> Record bill</Button>
      </div>
    </div>

    <div className="mt-5 grid gap-3 sm:grid-cols-3">
      <SmallStat label="Open bills" value={formatCurrencyAmount(Number(report?.total_open || 0), reportCurrency)} detail={`${report?.open_count || 0} unpaid bill${report?.open_count === 1 ? "" : "s"}`} icon={CircleDollarSign} tone="violet" />
      <SmallStat label="Overdue" value={formatCurrencyAmount(Number(report?.total_overdue || 0), reportCurrency)} detail={`${report?.overdue_count || 0} past the due date`} icon={AlertTriangle} tone="yellow" />
      <SmallStat label="Due in 30 days" value={formatCurrencyAmount(Number(report?.total_due_soon || 0), reportCurrency)} detail={`${report?.due_soon_count || 0} coming up`} icon={Clock3} tone="green" />
    </div>

    {aging.length > 0 && <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
      {aging.map((bucket) => <div key={bucket.label} className={`rounded-xl border px-3 py-2.5 ${bucket.label !== "Current" && Number(bucket.amount) > 0 ? "border-[#ffd7d2] bg-[#fff5f3]" : "border-[#e9e9ef] bg-white"}`}>
        <p className="text-[9px] font-bold uppercase tracking-wide text-[#92939d]">{bucket.label}</p>
        <p className={`mt-1 text-sm font-extrabold ${bucket.label !== "Current" && Number(bucket.amount) > 0 ? "text-[#c2564b]" : "text-[#303139]"}`}>{formatCurrencyAmount(Number(bucket.amount || 0), reportCurrency)}</p>
        <p className="text-[9px] text-[#a1a2ab]">{bucket.count} bill{bucket.count === 1 ? "" : "s"}</p>
      </div>)}
    </div>}

    <div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex gap-1 rounded-xl border border-[#e4e4eb] p-1">
          {STATUS_TABS.map((tab) => <button key={tab.key} onClick={() => chooseTab(tab.key)} className={`rounded-lg px-3 py-1.5 text-[11px] font-bold transition ${statusFilter === tab.key ? "bg-[#17181c] text-white" : "text-[#858690] hover:bg-[#efeff4]"}`}>{tab.label}</button>)}
        </div>
        <div className="relative min-w-[180px] flex-1 sm:max-w-[320px]">
          <Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" />
          <input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => event.key === "Enter" && load(statusFilter, true)} placeholder="Search vendor or invoice number..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" />
        </div>
        <Button size="sm" variant="outline" onClick={() => load(statusFilter, true)} disabled={loading}>Apply</Button>
      </div>

      {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

      <div className="app-scrollbar mt-5 overflow-x-auto">
        <table className="mobile-table w-full border-collapse text-left">
          <thead>
            <tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">
              <th className="py-3 pl-2 font-bold">Vendor</th>
              <th className="px-3 py-3 font-bold">Invoice</th>
              <th className="px-3 py-3 font-bold">Category</th>
              <th className="px-3 py-3 font-bold">Issued</th>
              <th className="px-3 py-3 font-bold">Due</th>
              <th className="px-3 py-3 text-right font-bold">Amount</th>
              <th className="px-3 py-3 font-bold">Status</th>
              <th className="w-32 px-2 py-3 text-right font-bold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {bills.length === 0 ? <tr><td colSpan="8" className="py-16 text-center text-sm text-[#92939d]">{loading ? "Loading bills..." : statusFilter === "open" ? "No open bills. Record a bill to track its due date." : "No bills in this view."}</td></tr> : bills.map((bill) => {
              const info = dueInfo(bill, todayIso);
              return <tr key={bill.id} className={`border-b border-[#f2f2f5] last:border-0 ${bill.status === "void" ? "opacity-60" : ""}`}>
                <td className="py-3.5 pl-2 text-xs font-extrabold text-[#34353d]">{bill.vendor_name}</td>
                <td className="px-3 py-3.5 text-xs text-[#6b6c76]">{bill.invoice_number}</td>
                <td className="px-3 py-3.5 text-xs text-[#6b6c76]">{bill.category_name}</td>
                <td className="px-3 py-3.5 text-xs text-[#6b6c76]">{formatDate(bill.issued_on)}</td>
                <td className="px-3 py-3.5 text-xs font-semibold text-[#4f5059]">{formatDate(bill.due_on)}</td>
                <td className="px-3 py-3.5 text-right text-xs font-extrabold text-[#303139]">{formatCurrencyAmount(Number(bill.amount), bill.currency_code || currency)}</td>
                <td className="px-3 py-3.5"><Badge tone={info.tone}>{info.label}</Badge>{bill.status === "paid" && bill.payment_method && <p className="mt-1 text-[10px] text-[#92939d]">{METHOD_LABELS[bill.payment_method] || bill.payment_method}</p>}</td>
                <td className="px-2 py-3.5">
                  <div className="flex items-center justify-end gap-1">
                    {bill.status === "open" && <>
                      <Button size="xs" onClick={() => setPayTarget(bill)}>Pay</Button>
                      <IconButton label="Edit bill" onClick={() => setFormOpen({ bill })}><Edit3 size={15} /></IconButton>
                      <IconButton label="Void bill" onClick={() => setVoidTarget(bill)}><Ban size={15} /></IconButton>
                    </>}
                    {bill.status === "paid" && <span className="pr-2 text-[10px] font-semibold text-[#4d7a1f]">In expenses</span>}
                  </div>
                </td>
              </tr>;
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-4 flex items-center gap-1.5 text-[10px] text-[#a1a2ab]"><CalendarDays size={12} /> As of {report?.as_of_date || todayIso} · unpaid bills are accrued in profit &amp; loss for the period they were issued.</p>
    </div>

    {formOpen && <BillFormModal token={token} storeId={storeId} bill={formOpen.bill} categories={categories} suppliers={suppliers} currency={currency} onClose={() => setFormOpen(null)} onSaved={async () => { setFormOpen(null); await load(statusFilter, true); }} notify={notify} />}
    {payTarget && <PayBillModal token={token} storeId={storeId} bill={payTarget} currency={currency} onClose={() => setPayTarget(null)} onPaid={async () => { setPayTarget(null); await load(statusFilter, true); }} notify={notify} />}
    {voidTarget && <ConfirmDialog open title="Void this bill?" message="It will be removed from the open bills and the due report. No expense is created." confirmLabel="Void bill" onConfirm={voidBill} onCancel={() => setVoidTarget(null)} />}
  </div>;
}
