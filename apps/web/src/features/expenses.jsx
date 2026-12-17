import { useEffect, useRef, useState } from "react";
import { Ban, CalendarDays, Check, CircleDollarSign, Clock3, Download, Edit3, FileText, Paperclip, Plus, RefreshCw, Repeat, Search, Send, Settings2, Target, Trash2, TrendingUp, Upload } from "lucide-react";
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
const RECURRENCES = [
  { value: "none", label: "Does not repeat" },
  { value: "weekly", label: "Every week" },
  { value: "monthly", label: "Every month" },
  { value: "quarterly", label: "Every quarter" },
  { value: "yearly", label: "Every year" },
];
const STATUS_META = {
  posted: { label: "Posted", tone: "green" },
  pending: { label: "Waiting for approval", tone: "yellow" },
  draft: { label: "Draft", tone: "neutral" },
  rejected: { label: "Rejected", tone: "red" },
  void: { label: "Void", tone: "neutral" },
};

const localIso = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-${String(value.getDate()).padStart(2, "0")}`;
const monthLabel = (month) => new Date(`${month}-01T00:00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });
const PRESETS = [
  { label: "This month", range: () => { const now = new Date(); return { from: localIso(new Date(now.getFullYear(), now.getMonth(), 1)), to: localIso(now) }; } },
  { label: "Last month", range: () => { const now = new Date(); const first = new Date(now.getFullYear(), now.getMonth() - 1, 1); const last = new Date(now.getFullYear(), now.getMonth(), 0); return { from: localIso(first), to: localIso(last) }; } },
  { label: "Last 30 days", range: () => { const to = new Date(); const from = new Date(); from.setDate(to.getDate() - 29); return { from: localIso(from), to: localIso(to) }; } },
  { label: "This year", range: () => { const now = new Date(); return { from: localIso(new Date(now.getFullYear(), 0, 1)), to: localIso(now) }; } },
  { label: "All time", range: () => ({ from: "1970-01-01", to: null }) },
];

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, tone: "neutral" };
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

function ExpenseFormModal({ token, storeId, currency, categories, expense, stores = [], onClose, onSaved, notify }) {
  const today = localIso(new Date());
  const [form, setForm] = useState({
    spent_on: expense?.spent_on || today,
    amount: expense?.amount != null ? String(expense.amount) : "",
    tax_amount: expense?.tax_amount != null ? String(expense.tax_amount) : "",
    category_id: expense?.category_id || categories[0]?.id || "",
    payee: expense?.payee || "",
    payment_method: expense?.payment_method || "cash",
    reference: expense?.reference || "",
    note: expense?.note || "",
    receipt_url: expense?.receipt_url || "",
    recurrence: expense?.recurrence || "none",
    recurrence_end_on: expense?.recurrence_end_on || "",
    company_wide: expense ? expense.store_id === null : false,
    allocations: expense?.allocations?.length
      ? Object.fromEntries(expense.allocations.map((row) => [row.store_id, String(Number(row.percent))]))
      : {},
  });
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef(null);
  const editing = Boolean(expense);
  const lockedForApproval = expense?.status === "pending";
  const set = (patch) => setForm((current) => ({ ...current, ...patch }));

  const uploadReceipt = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const asset = await api.uploadMediaAsset(token, file);
      set({ receipt_url: asset.url });
      notify("Receipt attached");
    } catch (requestError) {
      setError(requestError.message || "Could not upload the receipt");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const submit = async (postNow) => {
    if (!form.category_id || !(Number(form.amount) > 0)) return;
    const allocationRows = Object.entries(form.allocations || {})
      .map(([id, percent]) => ({ store_id: id, percent: String(percent).trim() }))
      .filter((row) => row.percent !== "" && Number(row.percent) > 0);
    const allocationTotal = allocationRows.reduce((sum, row) => sum + (Number(row.percent) || 0), 0);
    if (form.company_wide && allocationRows.length && Math.abs(allocationTotal - 100) > 0.001) {
      setError("Allocated percentages must total 100%.");
      return;
    }
    setBusy(true);
    setError("");
    const body = {
      spent_on: form.spent_on,
      amount: form.amount,
      tax_amount: form.tax_amount || "0",
      category_id: form.category_id,
      payee: form.payee.trim() || null,
      payment_method: form.payment_method,
      reference: form.reference.trim() || null,
      note: form.note.trim() || null,
      receipt_url: form.receipt_url || null,
      recurrence: form.recurrence,
      recurrence_end_on: form.recurrence === "none" ? null : form.recurrence_end_on || null,
      submit: postNow,
    };
    if (form.company_wide) body.allocations = allocationRows;
    try {
      if (editing) {
        await api.updateExpense(token, storeId, expense.id, body);
        notify(postNow ? "Expense submitted" : "Expense saved");
      } else {
        body.store_id = form.company_wide ? null : storeId;
        await api.createExpense(token, storeId, body);
        notify(postNow ? "Expense recorded" : "Draft saved");
      }
      onSaved();
    } catch (requestError) {
      setError(requestError.message || "Could not save the expense");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open
      onClose={onClose}
      title={editing ? "Edit expense" : "Record an expense"}
      description={editing ? "Only drafts and rejected rows can be changed. A posted expense is corrected by voiding it and recording the replacement." : `Amounts are recorded in ${currency}.`}
      width="max-w-[620px]"
      dismissOnBackdrop={false}
    >
      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Date" type="date" required value={form.spent_on} onChange={(event) => set({ spent_on: event.target.value })} hint="The day the cost belongs to, not the day you enter it." />
          <Field label="Amount" type="number" min="0" step="0.01" required value={form.amount} onChange={(event) => set({ amount: event.target.value })} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Category</span>
            <Dropdown value={form.category_id} onChange={(value) => set({ category_id: value })} options={categories.map((row) => ({ value: row.id, label: row.name }))} placeholder="Choose a category" />
          </label>
          <Field label="Tax included (optional)" type="number" min="0" step="0.01" value={form.tax_amount} onChange={(event) => set({ tax_amount: event.target.value })} hint="The part of the amount that is tax." />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Paid to" value={form.payee} onChange={(event) => set({ payee: event.target.value })} placeholder="Landlord, supplier, staff..." />
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Payment method</span>
            <Dropdown value={form.payment_method} onChange={(value) => set({ payment_method: value })} options={PAYMENT_METHODS} />
          </label>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Reference (optional)" value={form.reference} onChange={(event) => set({ reference: event.target.value })} placeholder="Invoice or receipt number" />
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Repeat</span>
            <Dropdown value={form.recurrence} onChange={(value) => set({ recurrence: value })} options={RECURRENCES} />
          </label>
        </div>
        {form.recurrence !== "none" && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Repeat until (optional)" type="date" value={form.recurrence_end_on} onChange={(event) => set({ recurrence_end_on: event.target.value })} hint="Leave empty to repeat indefinitely." />
            <p className="self-end rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-2 text-[11px] leading-5 text-[#858690]">
              The next bill is posted automatically on its date, so the month's profit stays complete without a manual entry.
            </p>
          </div>
        )}
        <Field label="Note (optional)" value={form.note} onChange={(event) => set({ note: event.target.value })} placeholder="What was this for?" />
        {stores.length > 1 && !editing && (
          <label className="flex items-start gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3">
            <input type="checkbox" checked={form.company_wide} onChange={(event) => set({ company_wide: event.target.checked })} className="mt-0.5 h-4 w-4 accent-[#6957f5]" />
            <span>
              <span className="block text-xs font-semibold text-[#4f5059]">Company-wide cost</span>
              <span className="mt-0.5 block text-[11px] text-[#92939d]">Shared by every store, such as head-office rent or an accountant.</span>
            </span>
          </label>
        )}
        {form.company_wide && stores.length > 1 && (
          <div className="rounded-xl border border-[#e9e9ef] px-4 py-3">
            <p className="text-xs font-semibold text-[#4f5059]">Split across stores (optional)</p>
            <p className="mt-0.5 text-[11px] text-[#92939d]">Leave every store blank to charge each one the full amount. Or enter percentages totalling 100%, so each store's profit, loss and budget count only its share.</p>
            <div className="mt-3 space-y-2">
              {stores.map((store) => (
                <div key={store.id} className="flex items-center gap-3">
                  <span className="min-w-0 flex-1 truncate text-xs text-[#4f5059]">{store.name}</span>
                  <input
                    value={(form.allocations || {})[store.id] || ""}
                    onChange={(event) => set({ allocations: { ...(form.allocations || {}), [store.id]: event.target.value } })}
                    inputMode="decimal"
                    placeholder="—"
                    aria-label={`Share for ${store.name}`}
                    className="h-8 w-20 rounded-lg border border-[#e3e3ea] px-2 text-right text-xs outline-none focus:border-[#887bf3]"
                  />
                  <span className="text-xs text-[#92939d]">%</span>
                </div>
              ))}
            </div>
            {(() => {
              const total = Object.values(form.allocations || {}).reduce((sum, value) => sum + (Number(value) || 0), 0);
              if (total <= 0) return null;
              const wrong = Math.abs(total - 100) > 0.001;
              return <p className={`mt-2 text-[10px] font-semibold ${wrong ? "text-[#c2564b]" : "text-[#4d7a1f]"}`}>Allocated total: {total}%{wrong ? " (must be 100%)" : ""}</p>;
            })()}
          </div>
        )}
        <div className="rounded-xl border border-[#e9e9ef] px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <p className="text-xs font-semibold text-[#4f5059]">Receipt</p>
              <p className="mt-0.5 text-[11px] text-[#92939d]">{form.receipt_url ? "Attached. Upload another to replace it." : "Optional photo of the bill, kept with the record."}</p>
            </div>
            <div className="flex items-center gap-2">
              {form.receipt_url && (
                <a href={form.receipt_url} target="_blank" rel="noreferrer" className="text-[11px] font-bold text-[#6957f5] underline">View</a>
              )}
              <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={uploadReceipt} />
              <Button size="sm" variant="outline" onClick={() => fileRef.current?.click()} disabled={uploading}>
                <Upload size={13} /> {uploading ? "Uploading..." : form.receipt_url ? "Replace" : "Upload"}
              </Button>
            </div>
          </div>
        </div>
        {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
      </div>
      <div className="mt-5 flex flex-wrap gap-2">
        <Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
        {!lockedForApproval && (
          <Button variant="outline" className="flex-1" onClick={() => submit(false)} disabled={busy || !form.category_id || !(Number(form.amount) > 0)}>
            <FileText size={14} /> {busy ? "Saving..." : "Save draft"}
          </Button>
        )}
        <Button className="flex-1" onClick={() => submit(!lockedForApproval)} disabled={busy || !form.category_id || !(Number(form.amount) > 0)}>
          <Check size={15} /> {busy ? "Saving..." : lockedForApproval ? "Save changes" : editing ? "Save & post" : "Record expense"}
        </Button>
      </div>
    </Modal>
  );
}

function CategoryManagerModal({ token, onClose, onChanged, notify }) {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState("");
  const [editing, setEditing] = useState({ id: null, name: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      setRows(await api.expenseCategories(token, { include_archived: true }));
    } catch { /* keep the last list */ }
  };
  useEffect(() => { load(); }, [token]);

  const add = async () => {
    if (!name.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.createExpenseCategory(token, { name: name.trim() });
      setName("");
      await load();
      onChanged?.();
      notify("Category added");
    } catch (requestError) {
      setError(requestError.message || "Could not add the category");
    } finally {
      setBusy(false);
    }
  };
  const rename = async (row) => {
    if (!editing.name.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api.updateExpenseCategory(token, row.id, { name: editing.name.trim() });
      setEditing({ id: null, name: "" });
      await load();
      onChanged?.();
      notify("Category renamed");
    } catch (requestError) {
      setError(requestError.message || "Could not rename the category");
    } finally {
      setBusy(false);
    }
  };
  const toggle = async (row) => {
    setBusy(true);
    setError("");
    try {
      if (row.is_active) await api.deleteExpenseCategory(token, row.id);
      else await api.updateExpenseCategory(token, row.id, { is_active: true });
      await load();
      onChanged?.();
      notify(row.is_active ? "Category archived" : "Category restored");
    } catch (requestError) {
      setError(requestError.message || "Could not update the category");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open onClose={onClose} title="Expense categories" description="The buckets your profit and loss statement groups costs by. Archived categories stay on past expenses." width="max-w-[560px]">
      <div className="flex gap-2">
        <input value={name} onChange={(event) => setName(event.target.value)} onKeyDown={(event) => event.key === "Enter" && add()} placeholder="New category, e.g. Insurance" className="h-10 flex-1 rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] px-3 text-xs outline-none focus:border-[#887bf3]" />
        <Button onClick={add} disabled={busy || !name.trim()}><Plus size={14} /> Add</Button>
      </div>
      {error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
      <div className="mt-4 max-h-[360px] divide-y divide-[#f0f0f3] overflow-y-auto">
        {rows.map((row) => (
          <div key={row.id} className="flex items-center gap-2 py-2.5">
            {editing.id === row.id ? (
              <>
                <input value={editing.name} onChange={(event) => setEditing({ id: row.id, name: event.target.value })} className="h-9 flex-1 rounded-lg border border-[#e3e3ea] px-2.5 text-xs outline-none focus:border-[#887bf3]" />
                <Button size="sm" onClick={() => rename(row)} disabled={busy || !editing.name.trim()}>Save</Button>
                <Button size="sm" variant="outline" onClick={() => setEditing({ id: null, name: "" })}>Cancel</Button>
              </>
            ) : (
              <>
                <div className="min-w-0 flex-1">
                  <p className={`truncate text-xs font-bold ${row.is_active ? "text-[#34353d]" : "text-[#a1a2ab] line-through"}`}>{row.name}</p>
                  <p className="text-[10px] text-[#92939d]">{row.expense_count} expense{row.expense_count === 1 ? "" : "s"}{row.is_active ? "" : " · archived"}</p>
                </div>
                <IconButton label="Rename" onClick={() => setEditing({ id: row.id, name: row.name })}><Edit3 size={14} /></IconButton>
                <IconButton label={row.is_active ? "Archive" : "Restore"} onClick={() => toggle(row)} disabled={busy}>{row.is_active ? <Ban size={14} /> : <Repeat size={14} />}</IconButton>
              </>
            )}
          </div>
        ))}
      </div>
      <div className="mt-5 flex"><Button variant="outline" className="flex-1" onClick={onClose}>Done</Button></div>
    </Modal>
  );
}

function BudgetCard({ budget, currency, onEdit, onExport }) {
  const budgetTotal = Number(budget.total_budget || 0);
  const tracked = (budget.rows || []).filter((row) => Number(row.amount) > 0);
  const spent = tracked.reduce((sum, row) => sum + Number(row.actual || 0), 0);
  const remaining = budgetTotal - spent;
  const over = spent > budgetTotal;
  const percent = budgetTotal > 0 ? Math.min(100, (spent / budgetTotal) * 100) : 0;
  const unallocated = Number(budget.unallocated_actual || 0);

  if (budgetTotal <= 0) {
    return <section className="card-border mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white p-4 sm:px-6">
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Target size={17} /></div>
        <div>
          <p className="text-xs font-extrabold text-[#34353d]">No budget for {monthLabel(budget.month)}</p>
          <p className="mt-0.5 text-[11px] text-[#92939d]">Set a monthly limit per category to spot overspending before month end.</p>
        </div>
      </div>
      <Button size="sm" variant="outline" onClick={onEdit}>Set budget</Button>
    </section>;
  }

  return <section className="card-border mt-4 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><Target size={16} className="text-[#6957f5]" /> Budget vs actual</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">{monthLabel(budget.month)} · posted expenses only</p>
      </div>
      <div className="flex gap-2">
        <Button size="sm" variant="outline" onClick={onExport}><Download size={13} /> CSV</Button>
        <Button size="sm" variant="outline" onClick={onEdit}><Settings2 size={13} /> Edit budget</Button>
      </div>
    </div>
    <div className="mt-4 grid gap-3 sm:grid-cols-3">
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">Budget</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{formatCurrencyAmount(budgetTotal, currency)}</p></div>
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">Spent</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{formatCurrencyAmount(spent, currency)}</p></div>
      <div className={`rounded-xl border p-4 ${over ? "border-[#ffd7d2] bg-[#fff5f3]" : "border-[#e9e9ef] bg-[#fafafd]"}`}><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{over ? "Over budget" : "Left"}</p><p className={`mt-1 text-lg font-extrabold tracking-[-.03em] ${over ? "text-[#c2564b]" : "text-[#4d7a1f]"}`}>{formatCurrencyAmount(Math.abs(remaining), currency)}</p></div>
    </div>
    <div className="mt-4 h-2 overflow-hidden rounded-full bg-[#f0f0f4]"><div className={`h-full rounded-full ${over ? "bg-[#dc6b60]" : "bg-[#6957f5]"}`} style={{ width: `${over ? 100 : Math.max(2, percent)}%` }} /></div>
    {unallocated > 0 && <p className="mt-2 text-[10px] text-[#92939d]">{formatCurrencyAmount(unallocated, currency)} of spend is in categories without a budget.</p>}
    <div className="mt-4 space-y-3">
      {tracked.slice(0, 6).map((row) => {
        const actual = Number(row.actual || 0);
        const amount = Number(row.amount || 0);
        const rowPercent = amount > 0 ? Math.min(100, (actual / amount) * 100) : 0;
        return <div key={row.category_id}>
          <div className="flex items-center justify-between gap-3 text-xs">
            <span className="truncate font-semibold text-[#4f5059]">{row.category_name}</span>
            <span className="shrink-0 font-extrabold text-[#303139]">{formatCurrencyAmount(actual, currency)}<span className="ml-1 text-[10px] font-semibold text-[#a1a2ab]">of {formatCurrencyAmount(amount, currency)}</span></span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-[#f0f0f4]"><div className={`h-full rounded-full ${row.over_budget ? "bg-[#dc6b60]" : "bg-[#6957f5]"}`} style={{ width: `${Math.max(2, rowPercent)}%` }} /></div>
        </div>;
      })}
    </div>
  </section>;
}

function BudgetModal({ token, storeId, currency, month, onClose, onSaved, notify }) {
  const [rows, setRows] = useState([]);
  const [values, setValues] = useState({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const report = await api.expenseBudgets(token, storeId, { month });
        if (!active) return;
        setRows(report.rows || []);
        setValues(Object.fromEntries((report.rows || []).map((row) => [row.category_id, Number(row.amount) > 0 ? String(row.amount) : ""])));
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load the budget");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [token, storeId, month]);

  const total = rows.reduce((sum, row) => sum + (Number(values[row.category_id]) || 0), 0);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await api.setExpenseBudgets(token, storeId, {
        month,
        items: rows.map((row) => ({ category_id: row.category_id, amount: String(Number(values[row.category_id]) || 0) })),
      });
      notify("Budget saved");
      onSaved();
    } catch (requestError) {
      setError(requestError.message || "Could not save the budget");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open onClose={onClose} title={`Budget for ${monthLabel(month)}`} description={`Set a monthly limit per category. Amounts are in ${currency}. A blank or zero budget means no limit.`} width="max-w-[600px]" dismissOnBackdrop={false}>
    {loading ? <p className="py-8 text-center text-xs text-[#92939d]">Loading the budget...</p> : <div className="max-h-[420px] space-y-2 overflow-y-auto">
      {rows.map((row) => <div key={row.category_id} className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-3 py-2.5">
        <div className="min-w-0 flex-1">
          <p className={`truncate text-xs font-bold ${row.is_active ? "text-[#34353d]" : "text-[#a1a2ab] line-through"}`}>{row.category_name}</p>
          <p className="mt-0.5 text-[10px] text-[#92939d]">Spent {formatCurrencyAmount(Number(row.actual || 0), currency)} so far</p>
        </div>
        <input value={values[row.category_id] || ""} onChange={(event) => setValues({ ...values, [row.category_id]: event.target.value })} inputMode="decimal" placeholder="No budget" aria-label={`Budget for ${row.category_name}`} className="h-9 w-28 rounded-lg border border-[#e3e3ea] px-2.5 text-right text-xs outline-none focus:border-[#887bf3]" />
      </div>)}
    </div>}
    {error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#f0f0f3] pt-4">
      <p className="text-xs font-bold text-[#4f5059]">Total budget <span className="ml-1 text-[#303139]">{formatCurrencyAmount(total, currency)}</span></p>
      <div className="flex gap-2">
        <Button variant="outline" onClick={onClose}>Cancel</Button>
        <Button onClick={save} disabled={busy || loading}>{busy ? "Saving..." : "Save budget"} <Check size={14} /></Button>
      </div>
    </div>
  </Modal>;
}

export function LiveExpensesView({ token, storeId, workspace, stores = [], notify, onNavigate }) {
  const currency = workspace?.store?.currency_code || "USD";
  const initial = PRESETS[0].range();
  const [period, setPeriod] = useState({ ...initial, label: "This month" });
  const [data, setData] = useState(null);
  const [categories, setCategories] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modal, setModal] = useState(null);
  const [categoriesOpen, setCategoriesOpen] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [budgets, setBudgets] = useState(null);
  const [budgetOpen, setBudgetOpen] = useState(false);
  const PAGE = 50;
  const budgetPeriod = ["This month", "Last month"].includes(period.label);
  const budgetMonth = budgetPeriod && period.from ? period.from.slice(0, 7) : localIso(new Date()).slice(0, 7);

  const loadCategories = async () => {
    try { setCategories(await api.expenseCategories(token)); } catch { /* the form still shows what it has */ }
  };
  const loadBudgets = async () => {
    if (!budgetPeriod || !period.from) { setBudgets(null); return; }
    try { setBudgets(await api.expenseBudgets(token, storeId, { month: period.from.slice(0, 7) })); } catch { setBudgets(null); }
  };
  const load = async (range = period, offset = 0, append = false) => {
    setLoading(true);
    setError("");
    const params = { from_date: range.from, to_date: range.to || undefined, limit: PAGE, offset };
    if (statusFilter) params.status = statusFilter;
    if (search.trim()) params.search = search.trim();
    try {
      const next = await api.expenses(token, storeId, params);
      setData((current) => (append && current ? { ...next, items: [...current.items, ...next.items] } : next));
    } catch (requestError) {
      setError(requestError.message || "Could not load expenses");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadCategories(); }, [token, storeId]);
  useEffect(() => { load(period, 0); }, [token, storeId, statusFilter, period.from, period.to]);
  useEffect(() => { loadBudgets(); }, [token, storeId, period.from, period.to, period.label]);

  const refresh = async () => { await Promise.all([loadCategories(), load(period, 0), loadBudgets()]); };
  const summary = data?.summary || {};
  const items = data?.items || [];
  const totalPosted = Number(summary.posted_total || 0);

  const choosePreset = (preset) => {
    const range = preset.range();
    setPeriod({ ...range, label: preset.label });
  };

  const exportCsv = async () => {
    try {
      const csv = await api.expensesCsv(token, storeId, { from_date: period.from, to_date: period.to || undefined, status: statusFilter || undefined });
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `expenses-${period.from}-${period.to || "all"}.csv`;
      link.click();
      URL.revokeObjectURL(link.href);
      notify("Expenses exported");
    } catch (requestError) {
      notify(requestError.message || "Could not export expenses");
    }
  };

  const downloadBudgetCsv = async () => {
    try {
      const csv = await api.expenseBudgetCsv(token, storeId, { month: budgetMonth });
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `budget-vs-actual-${budgetMonth}.csv`;
      link.click();
      URL.revokeObjectURL(link.href);
      notify("Budget exported");
    } catch (requestError) {
      notify(requestError.message || "Could not export the budget");
    }
  };

  const act = async (kind, expense) => {
    setConfirm(null);
    try {
      if (kind === "void") { await api.voidExpense(token, storeId, expense.id); notify("Expense voided"); }
      if (kind === "delete") { await api.deleteExpense(token, storeId, expense.id); notify("Draft deleted"); }
      if (kind === "submit") { const posted = await api.submitExpense(token, storeId, expense.id); notify(posted.status === "pending" ? "Sent for approval" : "Expense posted"); }
      await load(period, 0);
    } catch (requestError) {
      notify(requestError.message || "Could not update the expense");
    }
  };

  return (
    <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-2xl font-extrabold tracking-[-.05em]">Expenses</h2>
          <p className="mt-1 text-sm text-[#898a95]">Rent, wages, utilities and every other cost — the missing half of profit.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setBudgetOpen(true)}><Target size={15} /> Budget</Button>
          <Button variant="outline" onClick={exportCsv}><Download size={15} /> Export</Button>
          <Button variant="outline" onClick={() => setCategoriesOpen(true)}><Settings2 size={15} /> Categories</Button>
          <Button variant="outline" onClick={refresh} disabled={loading}><RefreshCw size={15} /> Refresh</Button>
          <Button onClick={() => setModal({ expense: null })}><Plus size={15} /> Record expense</Button>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-2">
        {PRESETS.map((preset) => (
          <button key={preset.label} onClick={() => choosePreset(preset)} className={`rounded-lg px-3 py-2 text-xs font-bold transition ${period.label === preset.label ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#efeff4]"}`}>{preset.label}</button>
        ))}
        <span className="ml-auto flex items-center gap-1.5 text-[11px] text-[#92939d]"><CalendarDays size={13} /> {period.from} → {period.to || "today"}</span>
      </div>

      <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <SmallStat label="Posted this period" value={formatCurrencyAmount(totalPosted, currency)} detail={`${summary.posted_count || 0} recorded cost${summary.posted_count === 1 ? "" : "s"}`} icon={CircleDollarSign} tone="violet" />
        <SmallStat label="Waiting for approval" value={formatCurrencyAmount(Number(summary.pending_total || 0), currency)} detail={`${summary.pending_count || 0} not counted yet`} icon={Clock3} tone="yellow" />
        <SmallStat label="Drafts" value={formatCurrencyAmount(Number(summary.draft_total || 0), currency)} detail={`${summary.draft_count || 0} unfinished`} icon={FileText} tone="violet" />
        <button onClick={() => onNavigate?.("reports")} className="card-border rounded-2xl bg-[#17181c] p-4 text-left text-white transition hover:bg-[#22232a]">
          <div className="flex items-center gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#c4f27c] text-[#1d2817]"><TrendingUp size={17} /></div><div><p className="text-[11px] font-semibold text-[#a9aaB4]">Profit &amp; loss</p><p className="mt-0.5 text-xl font-extrabold tracking-[-.05em]">Open report</p></div></div>
          <p className="mt-3 text-[10px] text-[#9a9ba4]">Revenue − cost of goods − these expenses.</p>
        </button>
      </div>

      {budgetPeriod && budgets && <BudgetCard budget={budgets} currency={currency} onEdit={() => setBudgetOpen(true)} onExport={downloadBudgetCsv} />}

      <div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative max-w-[360px] flex-1">
            <Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" />
            <input value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => event.key === "Enter" && load(period, 0)} placeholder="Search payee, note or reference..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" />
          </div>
          <div className="sm:w-[190px]">
            <Dropdown value={statusFilter} onChange={setStatusFilter} options={[{ value: "", label: "All statuses" }, ...Object.entries(STATUS_META).map(([value, meta]) => ({ value, label: meta.label }))]} />
          </div>
          <Button size="sm" variant="outline" onClick={() => load(period, 0)} disabled={loading}>Apply</Button>
        </div>

        {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

        <div className="app-scrollbar mt-5 overflow-x-auto">
          <table className="mobile-table w-full border-collapse text-left">
            <thead>
              <tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">
                <th className="py-3 pl-2 font-bold">Date</th>
                <th className="px-3 py-3 font-bold">Category</th>
                <th className="px-3 py-3 font-bold">Paid to</th>
                <th className="px-3 py-3 font-bold">Method</th>
                <th className="px-3 py-3 font-bold">Store</th>
                <th className="px-3 py-3 text-right font-bold">Amount</th>
                <th className="px-3 py-3 font-bold">Status</th>
                <th className="w-32 px-2 py-3 text-right font-bold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.length === 0 ? (
                <tr><td colSpan="8" className="py-16 text-center text-sm text-[#92939d]">{loading ? "Loading expenses..." : "No expenses in this period. Record the first one above."}</td></tr>
              ) : items.map((expense) => (
                <tr key={expense.id} className={`border-b border-[#f2f2f5] last:border-0 ${["void", "rejected"].includes(expense.status) ? "opacity-60" : ""}`}>
                  <td className="py-3.5 pl-2 text-xs font-semibold text-[#4f5059]">{formatDate(expense.spent_on)}</td>
                  <td className="px-3 py-3.5 text-xs font-extrabold text-[#34353d]">
                    {expense.category_name}
                    {expense.recurrence !== "none" && <span className="ml-1.5 inline-flex items-center gap-1 rounded-full bg-[#f0efff] px-1.5 py-0.5 text-[9px] font-bold text-[#6957f5]"><Repeat size={9} /> repeats</span>}
                    {expense.receipt_url && <a href={expense.receipt_url} target="_blank" rel="noreferrer" aria-label="View receipt" className="ml-1.5 inline-flex align-middle text-[#92939d] hover:text-[#6957f5]"><Paperclip size={12} /></a>}
                  </td>
                  <td className="px-3 py-3.5 text-xs text-[#777883]">{expense.payee || "—"}</td>
                  <td className="px-3 py-3.5 text-xs text-[#777883]">{METHOD_LABELS[expense.payment_method] || expense.payment_method}</td>
                  <td className="px-3 py-3.5 text-xs text-[#777883]">
                    <div>{expense.store_name || <span className="font-semibold text-[#6957f5]">Company-wide</span>}</div>
                    {expense.allocations?.length ? <div className="mt-0.5 text-[10px] text-[#a1a2ab]">{expense.allocations.map((row) => `${row.store_name || "Store"} ${Number(row.percent)}%`).join(" · ")}</div> : null}
                  </td>
                  <td className="px-3 py-3.5 text-right text-xs font-extrabold text-[#303139]">{formatCurrencyAmount(Number(expense.amount), expense.currency_code || currency)}</td>
                  <td className="px-3 py-3.5"><StatusBadge status={expense.status} /></td>
                  <td className="px-2 py-3.5">
                    <div className="flex items-center justify-end gap-1">
                      {["draft", "rejected", "pending"].includes(expense.status) && (
                        <IconButton label={expense.status === "pending" ? "Edit (withdraws approval)" : "Edit"} onClick={() => setModal({ expense })}><Edit3 size={15} /></IconButton>
                      )}
                      {["draft", "rejected"].includes(expense.status) && (
                        <IconButton label="Post expense" onClick={() => act("submit", expense)}><Send size={15} /></IconButton>
                      )}
                      {expense.status === "posted" && (
                        <IconButton label="Void expense" onClick={() => setConfirm({ kind: "void", expense })}><Ban size={15} /></IconButton>
                      )}
                      {["draft", "rejected"].includes(expense.status) && (
                        <IconButton label="Delete" onClick={() => setConfirm({ kind: "delete", expense })}><Trash2 size={15} /></IconButton>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data?.has_more && (
          <div className="mt-4 flex justify-center"><Button variant="outline" size="sm" onClick={() => load(period, items.length, true)} disabled={loading}>{loading ? "Loading..." : "Load more"}</Button></div>
        )}
      </div>

      {modal && (
        <ExpenseFormModal
          token={token}
          storeId={storeId}
          currency={currency}
          categories={categories}
          stores={stores}
          expense={modal.expense}
          onClose={() => setModal(null)}
          onSaved={async () => { setModal(null); await refresh(); }}
          notify={notify}
        />
      )}
      {budgetOpen && (
        <BudgetModal token={token} storeId={storeId} currency={currency} month={budgetMonth} onClose={() => setBudgetOpen(false)} onSaved={async () => { setBudgetOpen(false); await loadBudgets(); }} notify={notify} />
      )}
      {categoriesOpen && (
        <CategoryManagerModal token={token} onClose={() => setCategoriesOpen(false)} onChanged={loadCategories} notify={notify} />
      )}
      {confirm?.kind === "void" && (
        <ConfirmDialog open title="Void this expense?" message="It stops counting in profit and loss, and its repeat schedule is cancelled. The record stays in the history." confirmLabel="Void expense" onConfirm={() => act("void", confirm.expense)} onCancel={() => setConfirm(null)} />
      )}
      {confirm?.kind === "delete" && (
        <ConfirmDialog open title="Delete this draft?" message="A draft has never counted in a report, so removing it loses no history." confirmLabel="Delete draft" onConfirm={() => act("delete", confirm.expense)} onCancel={() => setConfirm(null)} />
      )}
    </div>
  );
}
