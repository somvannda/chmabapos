import { useEffect, useMemo, useState } from "react";
import { Check, Plus, RefreshCw, Trash2, Wrench } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api";
import { formatDate, formatDateTime } from "../lib/dateFormat";
import { Badge, Button, Field, Modal, formatCurrencyAmount } from "../components/ui";
import { SmallStat } from "./widgets";

const STATUS_META = {
  intake: { label: "Intake", tone: "yellow" },
  quoted: { label: "Quoted", tone: "violet" },
  approved: { label: "Approved", tone: "violet" },
  in_progress: { label: "In progress", tone: "blue" },
  ready: { label: "Ready", tone: "green" },
  collected: { label: "Collected", tone: "neutral" },
  returned_to_stock: { label: "Back in stock", tone: "green" },
  warranty: { label: "Warranty", tone: "blue" },
  declined: { label: "Declined", tone: "red" },
  cancelled: { label: "Cancelled", tone: "neutral" },
};
const ACTIVE_STATUSES = ["intake", "quoted", "approved", "in_progress", "ready"];
const FILTERS = ["", "intake", "quoted", "in_progress", "ready", "collected", "returned_to_stock", "warranty"];
const FIELD = "h-9 rounded-lg border border-[#dfdfe8] bg-white px-2.5 text-xs outline-none focus:border-[#887bf3]";

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, tone: "neutral" };
  return <Badge tone={meta.tone}>{meta.label}</Badge>;
}

function asList(value) {
  return Array.isArray(value) ? value : value?.items || [];
}

function NewRepairModal({ token, storeId, customers, onCreated, onClose, notify }) {
  const [form, setForm] = useState({ customer_id: "", device_description: "", issue: "", serial_number: "", imei: "", accessories: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (patch) => setForm((current) => ({ ...current, ...patch }));
  const submit = async (event) => {
    event.preventDefault();
    if (!form.device_description.trim() || !form.issue.trim()) return;
    setBusy(true);
    setError("");
    try {
      const body = {
        device_description: form.device_description.trim(),
        issue: form.issue.trim(),
        serial_number: form.serial_number.trim() || undefined,
        imei: form.imei.trim() || undefined,
        accessories: form.accessories.split(",").map((item) => item.trim()).filter(Boolean),
      };
      if (form.customer_id) body.customer_id = form.customer_id;
      const job = await api.createRepairOrder(token, storeId, body);
      notify(`Repair ${job.job_number} opened`);
      onCreated(job);
    } catch (requestError) {
      setError(requestError.message || "Could not open the repair order");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title="New repair order" description="Record what arrived and what the customer reported." width="max-w-[540px]" dismissOnBackdrop={false}>
    <form onSubmit={submit} className="space-y-3">
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
      <Field label="Device" value={form.device_description} onChange={(event) => set({ device_description: event.target.value })} placeholder='e.g. MacBook Pro 14"' />
      <Field label="Reported issue" value={form.issue} onChange={(event) => set({ issue: event.target.value })} placeholder="e.g. No power, not charging" />
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <Field label="Serial number (optional)" value={form.serial_number} onChange={(event) => set({ serial_number: event.target.value })} placeholder="If printed on the unit" />
        <Field label="IMEI (optional)" value={form.imei} onChange={(event) => set({ imei: event.target.value })} />
      </div>
      <Field label="Accessories (optional)" value={form.accessories} onChange={(event) => set({ accessories: event.target.value })} placeholder="charger, box" />
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Customer (optional)</span>
        <select value={form.customer_id} onChange={(event) => set({ customer_id: event.target.value })} className={`${FIELD} w-full`}>
          <option value="">Walk-in</option>
          {customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name}</option>)}
        </select>
      </label>
      <div className="flex gap-2 pt-1">
        <Button type="button" variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
        <Button type="submit" className="flex-1" disabled={busy || !form.device_description.trim() || !form.issue.trim()}>{busy ? "Opening..." : "Open repair order"}</Button>
      </div>
    </form>
  </Modal>;
}

function RepairJobModal({ token, storeId, job, products, currency, defaultLabourId = "", warrantyClaims = [], onChanged, onClose, notify }) {
  const [diagnosis, setDiagnosis] = useState(job.diagnosis || "");
  const [line, setLine] = useState({ kind: "labour", description: "", quantity: "1", unit_price: "", product_id: "" });
  const [collecting, setCollecting] = useState(false);
  const [collectMethod, setCollectMethod] = useState("cash");
  const [warrantyClaimId, setWarrantyClaimId] = useState("");
  const [pendingInvoice, setPendingInvoice] = useState(null);
  const [labourId, setLabourId] = useState(defaultLabourId);
  const [serialNumber, setSerialNumber] = useState("");
  const [serialOptions, setSerialOptions] = useState([]);
  const [serialsLoading, setSerialsLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const linesEditable = ["intake", "quoted"].includes(job.status);
  const active = ACTIVE_STATUSES.includes(job.status);
  const eligibleClaims = (warrantyClaims || []).filter((claim) => claim.serial_id && claim.serial_id === job.serial_id && ["open", "approved", "repaired"].includes(claim.status));
  const lineTotal = (job.lines || []).reduce((sum, item) => sum + Number(item.line_total || 0), 0);
  const total = job.quote_total != null ? Number(job.quote_total) : lineTotal;
  const selectedPart = products.find((product) => product.id === line.product_id);
  const needsSerial = line.kind === "part" && selectedPart?.track_serials === true;
  useEffect(() => {
    if (!needsSerial || !line.product_id) { setSerialOptions([]); return undefined; }
    let active = true;
    setSerialsLoading(true);
    api.productSerials(token, storeId, line.product_id, { status: "in_stock" })
      .then((rows) => { if (active) setSerialOptions(rows || []); })
      .catch(() => { if (active) setSerialOptions([]); })
      .finally(() => { if (active) setSerialsLoading(false); });
    return () => { active = false; };
  }, [needsSerial, line.product_id, token, storeId]);
  const awaitingQr = job.status === "ready" && Boolean(job.order_id) && !job.shop_owned;
  const qrValue = ((pendingInvoice?.payments || []).map((payment) => payment.qr_string).find(Boolean)) || "";
  useEffect(() => {
    if (!awaitingQr) { setPendingInvoice(null); return undefined; }
    let active = true;
    const refresh = async () => {
      try {
        const invoice = await api.order(token, storeId, job.order_id);
        if (!active) return;
        setPendingInvoice(invoice);
        if (invoice.status === "paid") {
          const next = await api.repairOrder(token, storeId, job.id);
          if (active) onChanged(next);
        }
      } catch { /* keep the panel as it is */ }
    };
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => { active = false; clearInterval(timer); };
  }, [awaitingQr, job.id, job.order_id, token, storeId]);

  const run = async (fn, message, after) => {
    setBusy(true);
    setError("");
    try {
      const next = await fn();
      if (message) notify(message);
      onChanged(next);
      after?.();
    } catch (requestError) {
      setError(requestError.message || "Could not update the repair order");
    } finally {
      setBusy(false);
    }
  };

  const saveDiagnosis = () => run(() => api.updateRepairOrder(token, storeId, job.id, { diagnosis }), "Diagnosis saved");
  const addLine = async (event) => {
    event.preventDefault();
    if (!line.description.trim() || line.unit_price === "") return;
    if (line.kind === "part" && !line.product_id) { setError("Choose the part product"); return; }
    if (needsSerial && !serialNumber) { setError("Choose the serial number of the part unit"); return; }
    await run(
      () => api.addRepairOrderLine(token, storeId, job.id, {
        kind: line.kind,
        description: line.description.trim(),
        quantity: needsSerial ? 1 : Number(line.quantity) || 1,
        unit_price: Number(line.unit_price),
        product_id: line.kind === "part" ? line.product_id : null,
        serial_number: needsSerial ? serialNumber : null,
      }),
      "Line added",
      () => { setLine({ kind: "labour", description: "", quantity: "1", unit_price: "", product_id: "" }); setSerialNumber(""); },
    );
  };
  const act = async (action, message, body = {}) => {
    setBusy(true);
    setError("");
    try {
      const result = await api.repairOrderAction(token, storeId, job.id, action, body);
      if (result?.status === "pending_approval") {
        // A high-value quote above the approval threshold waits for a manager;
        // the job stays quoted until the approval request is decided.
        notify("Quote sent for manager approval");
        const fresh = await api.repairOrder(token, storeId, job.id).catch(() => null);
        if (fresh) onChanged(fresh);
        return;
      }
      if (message) notify(message);
      onChanged(result);
    } catch (requestError) {
      setError(requestError.message || "Could not update the repair order");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open onClose={onClose} title={`${job.job_number} · ${job.device_description}`} description={job.customer_name || "Walk-in customer"} width="max-w-[760px]" dismissOnBackdrop={false}>
    <div className="space-y-4 text-xs">
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={job.status} />
        <span className="text-[#777883]">Received {formatDateTime(job.received_at)}</span>
        {job.serial_number && <span className="text-[#777883]">· Serial {job.serial_number}</span>}
        {job.promised_at && <span className="text-[#777883]">· Promised {formatDate(job.promised_at)}</span>}
      </div>
      {job.shop_owned && <p className="rounded-lg bg-[#f6f4ff] px-3 py-2 text-[11px] font-semibold text-[#5b4dc9]">Shop-owned unit: no customer invoice. Returning it to stock consumes the parts and adds their cost to the unit&apos;s refurb cost.</p>}
      <div className="grid gap-3 rounded-xl bg-[#fafafd] p-3 sm:grid-cols-2">
        <div><p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Reported issue</p><p className="mt-1 font-semibold text-[#34353d]">{job.issue}</p></div>
        <div><p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Accessories</p><p className="mt-1 text-[#4d4e57]">{(job.accessories || []).join(", ") || "None recorded"}</p></div>
      </div>
      <div>
        <label className="mb-1 block text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Diagnosis</label>
        <div className="flex gap-2">
          <input value={diagnosis} onChange={(event) => setDiagnosis(event.target.value)} disabled={!active} placeholder="What the technician found" className={`${FIELD} min-w-0 flex-1`} />
          {active && <Button variant="outline" onClick={saveDiagnosis} disabled={busy}>Save</Button>}
        </div>
      </div>
      <div>
        <div className="flex items-center justify-between">
          <p className="font-extrabold text-[#34353d]">Quote lines</p>
          <p className="font-extrabold">Total {formatCurrencyAmount(total, currency)}</p>
        </div>
        <div className="mt-2 space-y-1">
          {(job.lines || []).length === 0 ? <p className="rounded-lg bg-[#fafafd] px-3 py-2 text-[#92939d]">No lines yet.</p> : (job.lines || []).map((item) => (
            <div key={item.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-3 py-2">
              <span className="min-w-0">
                <span className="rounded bg-white px-1.5 py-0.5 text-[9px] font-bold uppercase text-[#777883]">{item.kind}</span>
                <span className="ml-1 font-semibold text-[#34353d]">{item.description}</span>{item.serial_number ? <span className="ml-1 text-[10px] font-semibold text-[#777883]">#{item.serial_number}</span> : null}
                <span className="text-[#92939d]"> × {Number(item.quantity)} · {formatCurrencyAmount(Number(item.unit_price), currency)}</span>
              </span>
              <span className="flex shrink-0 items-center gap-2">
                <span className="font-extrabold">{formatCurrencyAmount(Number(item.line_total), currency)}</span>
                {linesEditable && <button type="button" onClick={() => run(() => api.removeRepairOrderLine(token, storeId, job.id, item.id), "Line removed")} disabled={busy} className="rounded p-1 text-[#c2564b] hover:bg-[#fff0ee]" aria-label={`Remove ${item.description}`}><Trash2 size={13} /></button>}
              </span>
            </div>
          ))}
        </div>
        {linesEditable && <form onSubmit={addLine} className="mt-2 grid gap-2 rounded-xl border border-dashed border-[#dcd9fb] p-2 sm:grid-cols-[92px_1fr_64px_88px_auto]">
          <select value={line.kind} onChange={(event) => setLine({ ...line, kind: event.target.value })} className={FIELD}>
            <option value="labour">Labour</option>
            <option value="part">Part</option>
            <option value="fee">Fee</option>
          </select>
          <input value={line.description} onChange={(event) => setLine({ ...line, description: event.target.value })} placeholder="Description" className={`${FIELD} min-w-0`} />
          <input value={needsSerial ? "1" : line.quantity} onChange={(event) => setLine({ ...line, quantity: event.target.value })} type="number" min="1" step="1" placeholder="Qty" disabled={needsSerial} className={`${FIELD} disabled:opacity-50`} />
          <input value={line.unit_price} onChange={(event) => setLine({ ...line, unit_price: event.target.value })} type="number" min="0" step="0.01" placeholder="Price" className={FIELD} />
          <Button type="submit" disabled={busy}><Plus size={13} /> Add</Button>
          {line.kind === "part" && <select value={line.product_id} onChange={(event) => { const product = products.find((entry) => entry.id === event.target.value); setLine({ ...line, product_id: event.target.value, description: line.description || product?.name || "", quantity: product?.track_serials ? "1" : line.quantity }); setSerialNumber(""); }} className={`${FIELD} sm:col-span-5`}>
            <option value="">Choose the part product</option>
            {products.filter((product) => product.track_inventory !== false || product.track_serials === true).map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}
          </select>}
          {needsSerial && <select value={serialNumber} onChange={(event) => setSerialNumber(event.target.value)} className={`${FIELD} sm:col-span-5`}>
            <option value="">{serialsLoading ? "Loading stock..." : serialOptions.length ? "Choose the part unit serial" : "No unit in stock for this part"}</option>
            {serialOptions.map((unit) => <option key={unit.id} value={unit.serial_number}>{unit.serial_number}</option>)}
          </select>}
        </form>}
      </div>
      {active && !job.shop_owned && eligibleClaims.length > 0 && <div className="flex flex-wrap items-center gap-2 rounded-xl border border-dashed border-[#ddd6fe] p-2">
        <select value={warrantyClaimId} onChange={(event) => setWarrantyClaimId(event.target.value)} className={`${FIELD} min-w-[200px]`}>
          <option value="">Warranty claim…</option>
          {eligibleClaims.map((claim) => <option key={claim.id} value={claim.id}>{claim.claim_number} · {claim.issue}</option>)}
        </select>
        <Button variant="outline" onClick={() => act("warranty", "Repair closed as warranty work", { claim_id: warrantyClaimId })} disabled={busy || !warrantyClaimId}>Close as warranty</Button>
      </div>}
      <div className="flex flex-wrap gap-2 border-t border-[#f0f0f3] pt-3">
        {job.status === "intake" && <Button onClick={() => act("quote", "Quote submitted")} disabled={busy || (job.lines || []).length === 0}>Submit quote</Button>}
        {job.status === "quoted" && <><Button onClick={() => act("approve", "Customer approved")} disabled={busy}><Check size={14} /> Approve</Button><Button variant="outline" onClick={() => act("decline", "Quote declined")} disabled={busy}>Decline</Button></>}
        {job.status === "approved" && <Button onClick={() => act("start", "Repair started")} disabled={busy}>Start repair</Button>}
        {job.status === "in_progress" && <Button onClick={() => act("ready", "Repair marked ready")} disabled={busy}>Mark ready</Button>}
        {job.status === "ready" && job.shop_owned && <Button onClick={() => act("return-to-stock", "Unit returned to stock")} disabled={busy}>Return to stock</Button>}
        {job.status === "ready" && !job.shop_owned && !awaitingQr && (collecting ? <div className="flex w-full flex-wrap items-center gap-2 rounded-xl border border-dashed border-[#dcd9fb] p-2">
          <select value={labourId} onChange={(event) => setLabourId(event.target.value)} className={`${FIELD} min-w-[180px]`}>
            <option value="">Repair labour product…</option>
            {products.filter((product) => product.track_inventory === false).map((product) => <option key={product.id} value={product.id}>{product.name}</option>)}
          </select>
          <select value={collectMethod} onChange={(event) => setCollectMethod(event.target.value)} className={FIELD}>
            <option value="cash">Cash</option>
            <option value="card">Card</option>
            <option value="bank">Bank transfer</option>
            <option value="khqr">KHQR</option>
          </select>
          <Button onClick={() => run(() => api.repairOrderAction(token, storeId, job.id, "collect", { labour_product_id: labourId || null, payment_method: collectMethod }), collectMethod === "khqr" ? "QR payment requested" : "Repair collected", () => setCollecting(false))} disabled={busy}>Confirm collection</Button>
          <Button variant="outline" onClick={() => setCollecting(false)}>Cancel</Button>
        </div> : <Button onClick={() => setCollecting(true)} disabled={busy}>Collect payment</Button>)}
        {awaitingQr && <div className="w-full rounded-xl border border-dashed border-[#dcd9fb] bg-[#faf9ff] p-3">
          <div className="flex items-center justify-between gap-2">
            <p className="font-extrabold text-[#34353d]">Awaiting KHQR payment</p>
            <p className="font-extrabold text-[#303139]">{pendingInvoice ? formatCurrencyAmount(Number(pendingInvoice.total || 0), currency) : "\u2026"}</p>
          </div>
          {qrValue ? <div className="mt-3 flex flex-col items-center gap-2"><QRCodeSVG value={qrValue} size={168} /><p className="text-center text-[10px] text-[#92939d]">Scan to pay invoice {pendingInvoice?.order_number}. This job is collected automatically once the payment settles.</p></div> : <p className="mt-2 text-[10px] text-[#92939d]">Preparing the payment QR for invoice {pendingInvoice?.order_number || "\u2026"}\u2026</p>}
          <p className="mt-2 text-[10px] text-[#92939d]">To take payment another way, cancel invoice {pendingInvoice?.order_number || "this invoice"} from Orders first.</p>
        </div>}
        {active && <Button variant="outline" onClick={() => act("cancel", "Job cancelled")} disabled={busy}>Cancel job</Button>}
        <Button variant="outline" className="ml-auto" onClick={onClose}>Close</Button>
      </div>
      <div>
        <p className="font-extrabold text-[#34353d]">History</p>
        <div className="mt-2 space-y-1">
          {(job.events || []).map((event) => <div key={event.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-3 py-1.5 text-[10px]">
            <span className="font-semibold text-[#4d4e57]">{event.from_status ? `${event.from_status} → ` : ""}{event.to_status}{event.note ? ` · ${event.note}` : ""}</span>
            <span className="shrink-0 text-[#92939d]">{formatDateTime(event.created_at)}</span>
          </div>)}
        </div>
      </div>
    </div>
  </Modal>;
}

export function LiveRepairsView({ token, storeId, workspace, notify }) {
  const currency = workspace?.store?.currency_code || "USD";
  const defaultLabourId = workspace?.store?.preferences?.repair_service_product_id || "";
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [creating, setCreating] = useState(false);
  const [products, setProducts] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [claims, setClaims] = useState([]);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setRows(asList(await api.repairOrders(token, storeId, { limit: 200 })));
    } catch (requestError) {
      setError(requestError.message || "Could not load repair orders");
    } finally {
      setLoading(false);
    }
  };
  const loadPickers = async () => {
    try {
      const [productRows, customerRows, claimRows] = await Promise.all([api.products(token, storeId, { limit: 500 }), api.customers(token, { limit: 500 }), api.warrantyClaims(token, storeId).catch(() => [])]);
      setProducts(asList(productRows));
      setCustomers(asList(customerRows));
      setClaims(asList(claimRows));
    } catch { /* the pickers simply stay empty */ }
  };
  useEffect(() => { load(); }, [token, storeId]);
  useEffect(() => { loadPickers(); }, [token, storeId]);

  const counts = useMemo(() => rows.reduce((acc, row) => { acc[row.status] = (acc[row.status] || 0) + 1; return acc; }, {}), [rows]);
  const visible = useMemo(() => (filter ? rows.filter((row) => row.status === filter) : rows), [rows, filter]);
  const openJob = async (id) => {
    try { setSelected(await api.repairOrder(token, storeId, id)); } catch (requestError) { notify(requestError.message || "Could not open the repair order"); }
  };
  const changed = (job) => { setSelected(job); load(); };

  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Repairs</h2>
        <p className="mt-1 text-sm text-[#898a95]">Devices in the shop: intake, quote, repair and collection.</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={load} disabled={loading}><RefreshCw size={15} /> Refresh</Button>
        <Button onClick={() => setCreating(true)}><Plus size={15} /> New repair order</Button>
      </div>
    </div>

    <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <SmallStat label="In intake" value={counts.intake || 0} detail="Not quoted yet" icon={Wrench} tone="yellow" />
      <SmallStat label="Waiting for approval" value={(counts.quoted || 0) + (counts.approved || 0)} detail="Quoted or approved" icon={Wrench} tone="violet" />
      <SmallStat label="In progress" value={counts.in_progress || 0} detail="On the bench" icon={Wrench} tone="violet" />
      <SmallStat label="Ready" value={counts.ready || 0} detail="Waiting for collection" icon={Wrench} tone="green" />
    </div>

    <div className="mt-5 flex flex-wrap items-center gap-1 overflow-x-auto rounded-xl bg-[#f6f6f9] p-1">
      {FILTERS.map((value) => <button key={value || "all"} onClick={() => setFilter(value)} className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-[11px] font-bold ${filter === value ? "bg-white text-[#4d4e57] shadow-sm" : "text-[#92939d]"}`}>{value ? STATUS_META[value].label : `All ${rows.length}`}</button>)}
    </div>

    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

    <div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
      {loading ? <p className="py-14 text-center text-sm text-[#92939d]">Loading...</p> : visible.length === 0 ? <p className="py-14 text-center text-sm text-[#92939d]">No repair orders {filter ? `in ${STATUS_META[filter].label.toLowerCase()}` : "yet"}.</p> : <div className="app-scrollbar overflow-x-auto">
        <table className="mobile-table w-full border-collapse text-left">
          <thead><tr className="border-b border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-5">Job</th><th className="px-4 py-3">Device</th><th className="px-4 py-3">Customer</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Quote</th><th className="px-4 py-3">Received</th></tr></thead>
          <tbody>
            {visible.map((row) => <tr key={row.id} onClick={() => openJob(row.id)} className="cursor-pointer border-b border-[#f2f2f5] last:border-0 hover:bg-[#fafafd]">
              <td className="py-3 pl-5 text-xs font-extrabold text-[#34353d]">{row.job_number}</td>
              <td className="px-4 py-3 text-xs text-[#4d4e57]"><p className="font-semibold">{row.device_description}</p><p className="mt-0.5 text-[10px] text-[#92939d]">{row.issue}</p></td>
              <td className="px-4 py-3 text-xs text-[#6b6c76]">{row.customer_name || "Walk-in"}</td>
              <td className="px-4 py-3"><StatusBadge status={row.status} /></td>
              <td className="px-4 py-3 text-right text-xs font-extrabold text-[#303139]">{row.quote_total != null ? formatCurrencyAmount(Number(row.quote_total), currency) : "—"}</td>
              <td className="px-4 py-3 text-[10px] text-[#a1a2ab]">{formatDateTime(row.received_at)}</td>
            </tr>)}
          </tbody>
        </table>
      </div>}
    </div>

    {creating && <NewRepairModal token={token} storeId={storeId} customers={customers} notify={notify} onClose={() => setCreating(false)} onCreated={(job) => { setCreating(false); changed(job); }} />}
    {selected && <RepairJobModal token={token} storeId={storeId} job={selected} products={products} currency={currency} defaultLabourId={defaultLabourId} warrantyClaims={claims} notify={notify} onChanged={changed} onClose={() => setSelected(null)} />}
  </div>;
}
