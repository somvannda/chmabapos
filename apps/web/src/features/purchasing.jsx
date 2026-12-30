import { Fragment, useCallback, useState, useEffect } from "react";
import { AlertTriangle, Check, Edit3, Eye, Package, Plus, Search, ShieldCheck, ToggleLeft, ToggleRight, Trash2, Truck, UserPlus, Users, X } from "lucide-react";
import { api } from "../api";
import { formatDateTime } from "../lib/dateFormat";
import { hasLineCost, purchaseOrderTotals, receivedLineCost } from "../lib/purchaseOrderDetail";
import { subscribeStoreDataChanged } from "../lib/storeEvents";
import { Modal, Field, Button, Dropdown, Badge, IconButton, formatCurrencyAmount } from "../components/ui";
import { SmallStat, ConfirmDialog } from "./widgets";

function SuppliersFormModal({ token, supplier, onClose, onSaved, notify }) {  const [form, setForm] = useState({ name: supplier?.name || "", contact_name: supplier?.contact_name || "", phone: supplier?.phone || "", email: supplier?.email || "", is_active: supplier?.is_active !== false });
const [busy, setBusy] = useState(false);
const [error, setError] = useState("");  const submit = async () => { if (!form.name.trim()) return; setBusy(true); setError(""); try { if (supplier) { await api.updateSupplier(token, supplier.id, { name: form.name.trim(), contact_name: form.contact_name.trim() || null, phone: form.phone.trim() || null, email: form.email.trim() || null, is_active: form.is_active }); notify("Supplier updated"); } else { await api.createSupplier(token, { name: form.name.trim(), contact_name: form.contact_name.trim() || null, phone: form.phone.trim() || null, email: form.email.trim() || null }); notify("Supplier added"); } onSaved(); } catch (requestError) { setError(requestError.message || "Could not save supplier"); } finally { setBusy(false); } };  return <Modal open onClose={onClose} title={supplier ? `Edit ${supplier.name}` : "Add supplier"} description={supplier ? "Update this supplier's details." : "Add someone you buy stock from."} width="max-w-[560px]" dismissOnBackdrop={false}><div className="space-y-3"><Field label="Name" required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /><div className="grid gap-3 sm:grid-cols-2"><Field label="Contact person" value={form.contact_name} onChange={(event) => setForm({ ...form, contact_name: event.target.value })} /><Field label="Phone" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /></div><Field label="Email" type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} />{supplier && <label className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] px-4 py-3"><input type="checkbox" checked={form.is_active} onChange={(event) => setForm({ ...form, is_active: event.target.checked })} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-semibold text-[#4f5059]">Active supplier</span></label>}{error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}</div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || !form.name.trim()}>{busy ? "Saving..." : supplier ? "Save changes" : "Add supplier"} <Check size={15} /></Button></div></Modal>;}

function PurchaseOrderCreateModal({ token, storeId, onClose, onSaved, notify }) {
  const [products, setProducts] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [form, setForm] = useState({ product_id: "", variant_id: "", quantity: "1", supplier_id: "", unit_cost: "", selling_price: "", note: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    (async () => {
      try {
        const [p, s] = await Promise.all([api.inventory(token, storeId), api.suppliers(token)]);
        setProducts(p);
        setSuppliers(s.filter((supplier) => supplier.is_active !== false));
      } catch { /* ignore */ }
    })();
  }, [token, storeId]);
  const selectedProduct = products.find((product) => String(product.product_id) === form.product_id);
  const tracksSerials = Boolean(selectedProduct?.track_serials);
  const costMissing = tracksSerials && String(form.unit_cost).trim() === "";
  const costHint = costMissing ? "Required for serialized stock - this becomes each received unit's cost" : "What you pay per unit; frozen onto the stock you receive";
  const submit = async () => {
    if (!form.product_id || !(Number(form.quantity) > 0)) return;
    const selected = products.find((p) => String(p.product_id) === form.product_id);
    if (selected?.variants?.length && !form.variant_id) { setError("Choose a variant"); return; }
    if (tracksSerials && String(form.unit_cost).trim() === "") { setError("Enter the unit cost for serialized stock so each received unit has a cost basis"); return; }
    const rawSelling = String(form.selling_price).trim();
    if (rawSelling !== "" && (!Number.isFinite(Number(rawSelling)) || Number(rawSelling) < 0)) { setError("Enter a valid selling price or leave it blank"); return; }
    setBusy(true);
    setError("");
    try {
      await api.createPurchase(token, storeId, {
        supplier_id: form.supplier_id || null,
        note: form.note.trim() || null,
        items: [{ product_id: form.product_id, variant_id: form.variant_id || null, quantity: Number(form.quantity), unit_cost: form.unit_cost === "" ? null : Number(form.unit_cost), selling_price: rawSelling === "" ? null : Number(rawSelling) }],
      });
      notify("Purchase order created");
      onSaved();
    } catch (requestError) {
      setError(requestError.message || "Could not create purchase order");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title="New purchase order" description="Order stock from a supplier. Stock updates only when you receive it." width="max-w-[560px]" dismissOnBackdrop={false}>
    <div className="space-y-3">
      <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Product</span><Dropdown value={form.product_id} onChange={(v) => setForm({ ...form, product_id: v, variant_id: "" })} placeholder="Select product" options={products.map((product) => ({ value: String(product.product_id), label: product.product_name + " (" + product.on_hand + " in stock)" }))} /></label>
      {(() => {
        const selected = products.find((p) => String(p.product_id) === form.product_id);
        const variants = selected?.variants || [];
        return variants.length ? <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Variant</span><Dropdown value={form.variant_id} onChange={(v) => setForm({ ...form, variant_id: v })} placeholder="Select variant" options={variants.map((variant) => ({ value: String(variant.variant_id), label: variant.name + (variant.sku ? " \u00b7 " + variant.sku : "") }))} /></label> : null;
      })()}
      <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Supplier</span><Dropdown value={form.supplier_id} onChange={(v) => setForm({ ...form, supplier_id: v })} options={[{ value: "", label: "No supplier" }, ...suppliers.map((supplier) => ({ value: String(supplier.id), label: supplier.name }))]} /></label>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Quantity" type="number" min="1" value={form.quantity} onChange={(event) => setForm({ ...form, quantity: event.target.value })} />
        <Field label="Unit cost" type="number" min="0" step="0.01" placeholder="What you pay per unit" value={form.unit_cost} onChange={(event) => setForm({ ...form, unit_cost: event.target.value })} hint={costHint} />
        <Field label="Selling price (optional)" type="number" min="0" step="0.01" placeholder="Defaults to catalog price" value={form.selling_price} onChange={(event) => setForm({ ...form, selling_price: event.target.value })} hint="Applies only to stock received from this order; the variant price is not changed." />
      </div>
      <Field label="Note (optional)" value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} />
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    </div>
    <div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || !form.product_id || !(Number(form.quantity) > 0) || costMissing}>{busy ? "Creating..." : "Create purchase order"} <Plus size={15} /></Button></div>
  </Modal>;
}

function PurchaseOrderEditModal({ token, storeId, order, onClose, onSaved, notify }) {
  const [suppliers, setSuppliers] = useState([]);
  const [products, setProducts] = useState([]);
  const [form, setForm] = useState({ supplier_id: order.supplier_id || "", note: order.note || "" });
  const [rows, setRows] = useState(() => (order.items || []).map((item) => ({
    key: `${item.product_id}|${item.variant_id || ""}`,
    product_id: item.product_id,
    variant_id: item.variant_id || "",
    product_name: item.product_name,
    variant_name: item.variant_name || "",
    sku: item.sku || "",
    quantity: String(item.quantity),
    unit_cost: item.unit_cost == null ? "" : String(item.unit_cost),
    selling_price: item.selling_price == null ? "" : String(item.selling_price),
    received_quantity: Number(item.received_quantity || 0),
  })));
  const [draft, setDraft] = useState({ product_id: "", variant_id: "", quantity: "1", unit_cost: "", selling_price: "" });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [supplierRows, inventoryRows] = await Promise.all([api.suppliers(token), api.inventory(token, storeId)]);
        if (!active) return;
        setSuppliers(Array.isArray(supplierRows) ? supplierRows : []);
        setProducts(Array.isArray(inventoryRows) ? inventoryRows : []);
      } catch { /* details still edit without add-line options */ } finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [token, storeId]);
  const supplierOptions = [{ value: "", label: "No supplier" }, ...suppliers.map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name + (supplier.is_active === false ? " (inactive)" : ""),
  }))];
  if (order.supplier_id && !suppliers.some((supplier) => String(supplier.id) === String(order.supplier_id))) {
    supplierOptions.push({ value: String(order.supplier_id), label: order.supplier || "Current supplier" });
  }
  const draftProduct = products.find((product) => String(product.product_id) === draft.product_id);
  const draftVariants = draftProduct?.variants || [];
  const draftTracksSerials = Boolean(draftProduct?.track_serials);
  const updateRow = (key, patch) => setRows((current) => current.map((row) => (row.key === key ? { ...row, ...patch } : row)));
  const removeRow = (row) => {
    if (row.received_quantity > 0) {
      setError("Removing a received line is not allowed; received units stay on the order.");
      return;
    }
    setRows((current) => current.filter((item) => item.key !== row.key));
  };
  const addLine = () => {
    setError("");
    if (!draft.product_id) { setError("Choose a product to add a line."); return; }
    const product = products.find((item) => String(item.product_id) === draft.product_id);
    if (product?.variants?.length && !draft.variant_id) { setError("Choose a variant."); return; }
    const quantity = Number(draft.quantity);
    if (!Number.isInteger(quantity) || quantity <= 0) { setError("Quantity must be a whole number greater than zero."); return; }
    const rawCost = String(draft.unit_cost).trim();
    if (draftTracksSerials && rawCost === "") { setError("Enter the unit cost for serialized stock."); return; }
    if (rawCost !== "" && (!Number.isFinite(Number(rawCost)) || Number(rawCost) < 0)) { setError("Enter a valid unit cost."); return; }
    const rawSelling = String(draft.selling_price).trim();
    if (rawSelling !== "" && (!Number.isFinite(Number(rawSelling)) || Number(rawSelling) < 0)) { setError("Enter a valid selling price or leave it blank."); return; }
    const key = `${draft.product_id}|${draft.variant_id || ""}`;
    if (rows.some((row) => row.key === key)) { setError("That product and variant is already on the order; change its quantity instead."); return; }
    const variant = draftVariants.find((item) => String(item.variant_id) === String(draft.variant_id));
    setRows((current) => [...current, {
      key,
      product_id: draft.product_id,
      variant_id: draft.variant_id || "",
      product_name: product?.product_name || "",
      variant_name: variant?.name || "",
      sku: variant?.sku || product?.sku || "",
      quantity: String(quantity),
      unit_cost: rawCost,
      selling_price: rawSelling,
      received_quantity: 0,
    }]);
    setDraft({ product_id: "", variant_id: "", quantity: "1", unit_cost: "", selling_price: "" });
  };
  const submit = async () => {
    setError("");
    if (rows.length === 0) { setError("An order needs at least one line."); return; }
    const items = [];
    for (const row of rows) {
      const quantity = Number(row.quantity);
      if (!Number.isInteger(quantity) || quantity <= 0) { setError(`Enter a positive whole quantity for ${row.product_name}.`); return; }
      if (quantity < row.received_quantity) { setError(`${row.product_name} cannot be less than the ${row.received_quantity} unit(s) already received.`); return; }
      const rawCost = String(row.unit_cost).trim();
      if (rawCost === "" || !Number.isFinite(Number(rawCost)) || Number(rawCost) < 0) { setError(`Enter a valid unit cost for ${row.product_name}.`); return; }
      const rawSelling = String(row.selling_price).trim();
      if (rawSelling !== "" && (!Number.isFinite(Number(rawSelling)) || Number(rawSelling) < 0)) { setError(`Enter a valid selling price for ${row.product_name} or leave it blank.`); return; }
      items.push({ product_id: row.product_id, variant_id: row.variant_id || null, quantity, unit_cost: Number(rawCost), selling_price: rawSelling === "" ? null : Number(rawSelling) });
    }
    setBusy(true);
    try {
      const updated = await api.updatePurchase(token, storeId, order.id, {
        supplier_id: form.supplier_id || null,
        note: form.note.trim() || null,
        items,
      });
      notify("Purchase order updated");
      onSaved(updated);
    } catch (requestError) {
      setError(requestError.message || "Could not update purchase order");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title={`Edit ${order.po_number}`} description="Change the supplier, note or lines before receiving. Received units keep their quantity and cost basis." width="max-w-[780px]" dismissOnBackdrop={false}>
    <div className="max-h-[65vh] space-y-4 overflow-y-auto pr-1">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Supplier</span><Dropdown value={form.supplier_id} onChange={(v) => setForm({ ...form, supplier_id: v })} options={supplierOptions} /></label>
        <Field label="Note (optional)" value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} />
      </div>
      <section>
        <div className="mb-2 flex items-center justify-between"><h3 className="text-xs font-extrabold">Order lines</h3><span className="text-[10px] text-[#92939d]">{rows.length} line{rows.length === 1 ? "" : "s"}</span></div>
        <div className="space-y-2">
          {rows.map((row) => <div key={row.key} className="rounded-xl border border-[#e9e9ef] p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-extrabold text-[#34353d]">{row.product_name}{row.variant_name ? ` \u00b7 ${row.variant_name}` : ""}</p>
                <p className="mt-0.5 text-[10px] text-[#92939d]">{row.sku || "No SKU"}{row.received_quantity > 0 ? ` \u00b7 ${row.received_quantity} already received` : ""}</p>
                {row.received_quantity > 0 && <p className="mt-1 text-[10px] leading-4 text-[#9e7628]">Received units cannot be removed or reduced. Correct their cost from the order detail after saving.</p>}
              </div>
              <button type="button" aria-label={`Remove ${row.product_name}`} title={row.received_quantity > 0 ? "A line with received units cannot be removed" : "Remove line"} disabled={row.received_quantity > 0} onClick={() => removeRow(row)} className="rounded-lg p-2 text-[#92939d] transition hover:bg-[#fff4f2] hover:text-[#c2564b] disabled:cursor-not-allowed disabled:opacity-35"><Trash2 size={14} /></button>
            </div>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Ordered quantity</span><input type="number" min={Math.max(1, row.received_quantity)} step="1" value={row.quantity} onChange={(event) => updateRow(row.key, { quantity: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
              <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Unit cost</span><input type="number" min="0" step="0.01" value={row.unit_cost} disabled={row.received_quantity > 0} title={row.received_quantity > 0 ? "Use Correct cost on the received line" : undefined} onChange={(event) => updateRow(row.key, { unit_cost: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3] disabled:bg-[#f5f5f8] disabled:text-[#92939d]" /></label>
              <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Selling price</span><input type="number" min="0" step="0.01" placeholder="Catalog price" value={row.selling_price} disabled={row.received_quantity > 0} title={row.received_quantity > 0 ? "Received units keep the selling price they arrived with" : "Optional; applies only to stock received from this order"} onChange={(event) => updateRow(row.key, { selling_price: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3] disabled:bg-[#f5f5f8] disabled:text-[#92939d]" /></label>
            </div>
          </div>)}
        </div>
      </section>
      <section className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3">
        <h3 className="mb-3 text-xs font-extrabold">Add a line</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Product</span><Dropdown value={draft.product_id} onChange={(v) => setDraft({ ...draft, product_id: v, variant_id: "" })} placeholder={loading ? "Loading products..." : "Select product"} options={products.map((product) => ({ value: String(product.product_id), label: product.product_name }))} /></label>
          {draftVariants.length > 0 && <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Variant</span><Dropdown value={draft.variant_id} onChange={(v) => setDraft({ ...draft, variant_id: v })} placeholder="Select variant" options={draftVariants.map((variant) => ({ value: String(variant.variant_id), label: variant.name }))} /></label>}
          <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Quantity</span><input type="number" min="1" step="1" value={draft.quantity} onChange={(event) => setDraft({ ...draft, quantity: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Unit cost</span><input type="number" min="0" step="0.01" placeholder={draftTracksSerials ? "Required" : "Optional"} value={draft.unit_cost} onChange={(event) => setDraft({ ...draft, unit_cost: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          <label className="block"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Selling price</span><input type="number" min="0" step="0.01" placeholder="Catalog price" value={draft.selling_price} onChange={(event) => setDraft({ ...draft, selling_price: event.target.value })} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
        </div>
        <div className="mt-3 flex justify-end"><Button size="sm" variant="outline" onClick={addLine}><Plus size={14} /> Add line</Button></div>
      </section>
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    </div>
    <div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || loading || rows.length === 0}>{busy ? "Saving..." : "Save changes"} <Check size={15} /></Button></div>
  </Modal>;
}

function LiveSuppliersView({ token, notify }) {  const [suppliers, setSuppliers] = useState([]);
const [query, setQuery] = useState("");
const [modal, setModal] = useState({ open: false, supplier: null });
const [deleteTarget, setDeleteTarget] = useState(null);
const [toggleTarget, setToggleTarget] = useState(null);  const load = async () => { try { setSuppliers(await api.suppliers(token)); } catch { /* ignore */ } };  useEffect(() => { load(); }, [token]);  const filtered = suppliers.filter((supplier) => `${supplier.name} ${supplier.contact_name || ""} ${supplier.phone || ""} ${supplier.email || ""}`.toLowerCase().includes(query.toLowerCase()));  const activeCount = suppliers.filter((supplier) => supplier.is_active !== false).length;  const performToggle = async () => { const item = toggleTarget; if (!item) return; setToggleTarget(null); try { await api.updateSupplier(token, item.id, { is_active: item.activate }); notify(item.activate ? `${item.name} activated` : `${item.name} deactivated`); await load(); } catch (error) { notify(error.message || "Could not update supplier"); } };const performDelete = async () => { const target = deleteTarget; if (!target) return; setDeleteTarget(null); try { await api.deleteSupplier(token, target.id); notify(`${target.name} removed`); await load(); } catch (error) { notify(error.message || "Could not remove supplier"); } };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Suppliers</h2><p className="mt-1 text-sm text-[#898a95]">Everyone you buy stock from. Use them when creating purchase orders.</p></div><Button onClick={() => setModal({ open: true, supplier: null })}><UserPlus size={15} /> Add supplier</Button></div><div className="mt-7 grid gap-3 sm:grid-cols-3"><SmallStat label="Suppliers" value={suppliers.length} detail={query.trim() ? "Filtered results" : "Company-wide records"} icon={Users} tone="violet" /><SmallStat label="Active" value={activeCount} detail="Currently active" icon={ShieldCheck} tone="green" /><SmallStat label="Inactive" value={suppliers.length - activeCount} detail="Deactivated" icon={AlertTriangle} tone="yellow" /></div><div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="relative max-w-[380px]"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search suppliers by name, contact, phone..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" /></div><div className="app-scrollbar mt-5 overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-2 font-bold">Name</th><th className="px-4 py-3 font-bold">Contact</th><th className="px-4 py-3 font-bold">Phone</th><th className="px-4 py-3 font-bold">Email</th><th className="px-4 py-3 font-bold">Status</th><th className="w-36 px-2 py-3 text-right font-bold">Actions</th></tr></thead><tbody>{filtered.length === 0 ? <tr><td colSpan="6" className="py-14 text-center text-sm text-[#92939d]">{suppliers.length === 0 ? "No suppliers yet. Add your first above." : "No suppliers match your search."}</td></tr> : filtered.map((supplier) => <tr key={supplier.id} className={`border-b border-[#f2f2f5] last:border-0 ${supplier.is_active === false ? "opacity-60" : ""}`}><td className="py-3.5 pl-2 text-xs font-extrabold text-[#34353d]">{supplier.name}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{supplier.contact_name || "—"}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{supplier.phone || "—"}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{supplier.email || "—"}</td><td className="px-4 py-3.5"><Badge tone={supplier.is_active === false ? "neutral" : "green"}>{supplier.is_active === false ? "Inactive" : "Active"}</Badge></td><td className="px-2 py-3.5"><div className="flex items-center justify-end gap-1"><IconButton label={supplier.is_active === false ? "Activate" : "Deactivate"} onClick={() => setToggleTarget({ id: supplier.id, name: supplier.name, activate: supplier.is_active === false })}>{supplier.is_active === false ? <ToggleLeft size={15} /> : <ToggleRight size={15} />}</IconButton><IconButton label="Edit supplier" onClick={() => setModal({ open: true, supplier })}><Edit3 size={15} /></IconButton><IconButton label="Delete supplier" onClick={() => setDeleteTarget(supplier)}><Trash2 size={15} /></IconButton></div></td></tr>)}</tbody></table></div></div>{modal.open && <SuppliersFormModal token={token} supplier={modal.supplier} onClose={() => setModal({ open: false, supplier: null })} onSaved={async () => { setModal({ open: false, supplier: null }); await load(); }} notify={notify} />}{toggleTarget && <ConfirmDialog open title={toggleTarget.activate ? `Activate ${toggleTarget.name}?` : `Deactivate ${toggleTarget.name}?`} message={toggleTarget.activate ? "This supplier can be used on new purchase orders again." : "Deactivated suppliers are hidden from new purchase orders but their history stays."} confirmLabel={toggleTarget.activate ? "Activate" : "Deactivate"} onConfirm={performToggle} onCancel={() => setToggleTarget(null)} />}{deleteTarget && <ConfirmDialog open title={`Delete ${deleteTarget.name}?`} message="This permanently removes the supplier and its purchase history." confirmLabel="Delete supplier" onConfirm={performDelete} onCancel={() => setDeleteTarget(null)} />}</div>;}

function ReceivePurchaseModal({ token, storeId, order, onClose, onReceived, notify }) {
  const [rows, setRows] = useState(() => (order.items || []).map((item, index) => {
    const received = Number(item.received_quantity || 0);
    const remaining = Math.max(0, Number(item.quantity) - received);
    return {
      key: `${item.product_id}|${item.variant_id || "product"}|${index}`,
      productId: item.product_id,
      variantId: item.variant_id || null,
      name: `${item.product_name}${item.variant_name ? ` · ${item.variant_name}` : ""}`,
      remaining,
      qty: String(remaining),
      unitCost: item.unit_cost == null ? "" : String(item.unit_cost),
      serials: Array.from({ length: remaining }, () => ({ serial_number: "", imei: "" })),
      trackSerials: false,
    };
  }));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // A serial-tracked line needs one serial per unit. Which lines those are lives
  // on the product, not the order, so read it from inventory once.
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const inventory = await api.inventory(token, storeId);
        if (!active) return;
        const tracksSerials = new Map(inventory.map((row) => [String(row.product_id), Boolean(row.track_serials)]));
        setRows((current) => current.map((row) => ({ ...row, trackSerials: tracksSerials.get(String(row.productId)) || false })));
      } catch { /* serial entry still falls back to the server's own check */ }
    })();
    return () => { active = false; };
  }, [token, storeId]);
  const setQty = (key, value) => setRows((current) => current.map((row) => (row.key === key ? { ...row, qty: value } : row)));
  const setUnitCost = (key, value) => setRows((current) => current.map((row) => (row.key === key ? { ...row, unitCost: value } : row)));
  const setSerial = (key, index, patch) => setRows((current) => current.map((row) => {
    if (row.key !== key) return row;
    return { ...row, serials: row.serials.map((entry, position) => (position === index ? { ...entry, ...patch } : entry)) };
  }));
  const submit = async () => {
    const items = [];
    for (const row of rows) {
      const quantity = Math.min(row.remaining, Math.max(0, Number(row.qty) || 0));
      if (quantity === 0) continue;
      const line = { product_id: row.productId, variant_id: row.variantId, quantity };
      if (row.trackSerials) {
        const unitCost = String(row.unitCost || "").trim();
        if (!unitCost || Number.isNaN(Number(unitCost))) { setError(`Enter the unit cost for ${row.name} so every received unit has a cost basis`); return; }
        const serials = row.serials.slice(0, quantity).map((entry) => ({ serial_number: (entry.serial_number || "").trim(), imei: (entry.imei || "").trim() || null, unit_cost: unitCost }));
        if (serials.some((entry) => !entry.serial_number)) { setError(`Enter a serial for every unit of ${row.name}`); return; }
        line.serials = serials;
      }
      items.push(line);
    }
    if (!items.length) { setError("Choose at least one unit to receive"); return; }
    setBusy(true);
    setError("");
    try {
      const result = await api.receivePurchase(token, storeId, order.id, { items });
      notify(result?.status === "received" ? `${order.po_number} received — stock added` : `${order.po_number} partly received`);
      onReceived();
    } catch (requestError) {
      setError(requestError.message || "Could not receive order");
    } finally {
      setBusy(false);
    }
  };
  const outstanding = rows.filter((row) => row.remaining > 0);
  return <Modal open onClose={onClose} title={`Receive ${order.po_number}`} description="Enter what actually arrived. Only the units you enter are added to stock." width="max-w-[720px]" dismissOnBackdrop={false}>
    <div className="space-y-3">
      {outstanding.length === 0 ? <p className="py-8 text-center text-xs text-[#92939d]">Everything on this order has been received.</p> : outstanding.map((row) => <div key={row.key} className="rounded-xl border border-[#e9e9ef] p-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:gap-3">
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-extrabold text-[#34353d]" title={row.name}>{row.name}</p>
            <p className="mt-0.5 text-[11px] text-[#92939d]">{row.remaining} still outstanding{row.trackSerials ? " · one serial per unit" : ""}</p>
          </div>
          <label className="block w-24 shrink-0"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Receiving</span><input type="number" min="0" max={row.remaining} value={row.qty} onChange={(event) => setQty(row.key, event.target.value)} className="h-9 w-full rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          {row.trackSerials && <label className="block w-28 shrink-0"><span className="mb-1 block text-[11px] font-semibold text-[#4f5059]">Unit cost</span><input type="number" min="0" step="0.01" value={row.unitCost} onChange={(event) => setUnitCost(row.key, event.target.value)} placeholder="Required" className="h-9 w-full rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></label>}
        </div>
        {row.trackSerials && Number(row.qty) > 0 && <div className="mt-2 space-y-2">{Array.from({ length: Math.min(row.remaining, Math.max(0, Number(row.qty) || 0)) }, (_, index) => <div key={index} className="grid gap-2 sm:grid-cols-2"><input value={row.serials[index]?.serial_number || ""} onChange={(event) => setSerial(row.key, index, { serial_number: event.target.value })} placeholder={`Serial ${index + 1}`} className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><input value={row.serials[index]?.imei || ""} onChange={(event) => setSerial(row.key, index, { imei: event.target.value })} placeholder="IMEI (optional)" className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></div>)}</div>}
      </div>)}
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    </div>
    <div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || outstanding.length === 0}>{busy ? "Receiving..." : "Receive stock"} <Check size={15} /></Button></div>
  </Modal>;
}

const purchaseStatusTone = (status) => (status === "received" ? "green" : status === "cancelled" ? "neutral" : status === "partially_received" ? "violet" : "yellow");
const purchaseStatusLabel = (status) => (status === "partially_received" ? "part received" : status);

/**
 * What a purchase order asked for and what actually arrived, including the unit
 * cost each received unit carries. That cost is the basis the margin report
 * freezes onto a sale, so this is where a surprising cost can be traced back to.
 */
function PurchaseOrderDetailModal({ order, onClose, baseCurrency = "USD", token, storeId, onChanged, notify }) {
  const items = order.items || [];
  const amount = (value) => formatCurrencyAmount(Number(value) || 0, baseCurrency);
  const { orderedUnits, receivedUnits, orderValue, receivedValue, anyCost, missingCost } = purchaseOrderTotals(items);
  // Which physical units arrived on this order. The line snapshot carries the
  // cost, but a serialised product's truth is on the unit itself: its receipt
  // cost, supplier, warranty and whether it has since been sold.
  const [serialsByProduct, setSerialsByProduct] = useState({});
  const [serialsLoading, setSerialsLoading] = useState(false);
  const [costEdit, setCostEdit] = useState(null);
  const [costDraft, setCostDraft] = useState("");
  const [costBusy, setCostBusy] = useState(false);
  const [costError, setCostError] = useState("");
  const productKey = [...new Set(items.map((item) => item.product_id).filter(Boolean))].join("|");
  const loadSerials = useCallback(async () => {
    const productIds = productKey ? productKey.split("|") : [];
    if (!productIds.length || !token || !storeId) return;
    setSerialsLoading(true);
    const entries = await Promise.all(productIds.map(async (productId) => {
      try {
        return [productId, await api.productSerials(token, storeId, productId, { store_id: storeId })];
      } catch {
        // A plan without serial tracking still gets the line-level detail.
        return [productId, []];
      }
    }));
    setSerialsByProduct(Object.fromEntries(entries));
    setSerialsLoading(false);
  }, [productKey, token, storeId]);
  useEffect(() => {
    loadSerials();
  }, [loadSerials]);
  const serialsFor = (item) => (serialsByProduct[item.product_id] || []).filter((serial) => String(serial.purchase_order_id || "") === String(order.id) && String(serial.variant_id || "") === String(item.variant_id || ""));
  const lineKey = (item) => `${item.product_id}|${item.variant_id || "product"}`;
  const startCost = (item) => {
    setCostEdit(lineKey(item));
    setCostDraft(item.unit_cost == null ? "" : String(item.unit_cost));
    setCostError("");
  };
  // A mistyped cost is corrected on the line, not re-keyed per unit: the server
  // restates the line snapshot, the receipt movement and every unit still on
  // hand, and leaves already-sold units with the cost their sale was posted at.
  const saveCost = async (item) => {
    const value = costDraft.trim();
    if (value === "" || Number.isNaN(Number(value)) || Number(value) < 0) {
      setCostError("Enter the corrected unit cost");
      return;
    }
    setCostBusy(true);
    setCostError("");
    try {
      const updated = await api.correctPurchaseLineCost(token, storeId, order.id, { product_id: item.product_id, variant_id: item.variant_id || null, unit_cost: Number(value) });
      setCostEdit(null);
      if (updated?.units_sold) notify?.(`Unit cost corrected; ${updated.units_sold} sold unit${updated.units_sold === 1 ? " keeps" : "s keep"} the cost its sale was posted at`);
      else notify?.("Unit cost corrected");
      await loadSerials();
      await onChanged?.(updated);
    } catch (requestError) {
      setCostError(requestError.message || "Could not correct the unit cost");
    } finally {
      setCostBusy(false);
    }
  };
  return <Modal open onClose={onClose} title={order.po_number} description="Ordered lines, received units and the cost they carry." width="max-w-[880px]" dismissOnBackdrop={false}>
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <Badge tone={purchaseStatusTone(order.status)}>{purchaseStatusLabel(order.status)}</Badge>
      <span className="text-xs font-extrabold text-[#34353d]">{order.supplier || "No supplier"}</span>
      <span className="text-[11px] text-[#92939d]">Created {formatDateTime(order.created_at)}</span>
      {order.received_at && <span className="text-[11px] text-[#92939d]">· Received {formatDateTime(order.received_at)}</span>}
    </div>
    <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] px-3 py-2.5"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Ordered</p><p className="mt-1 text-sm font-extrabold text-[#34353d]">{orderedUnits} unit{orderedUnits === 1 ? "" : "s"}</p></div>
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] px-3 py-2.5"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Received</p><p className="mt-1 text-sm font-extrabold text-[#34353d]">{receivedUnits} unit{receivedUnits === 1 ? "" : "s"}</p></div>
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] px-3 py-2.5"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Order value</p><p className="mt-1 text-sm font-extrabold text-[#34353d]">{anyCost ? amount(orderValue) : "—"}</p></div>
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] px-3 py-2.5"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Received value</p><p className="mt-1 text-sm font-extrabold text-[#34353d]">{anyCost ? amount(receivedValue) : "—"}</p></div>
    </div>
    <div className="app-scrollbar mt-4 overflow-x-auto rounded-xl border border-[#e9e9ef]">
      <table className="mobile-table w-full border-collapse text-left">
        <thead><tr className="border-b border-[#f0f0f3] bg-[#fcfcfd] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="px-3 py-2.5 font-bold">Product</th><th className="px-3 py-2.5 font-bold">SKU</th><th className="px-3 py-2.5 text-right font-bold">Ordered</th><th className="px-3 py-2.5 text-right font-bold">Received</th><th className="px-3 py-2.5 text-right font-bold">Unit cost</th><th className="px-3 py-2.5 text-right font-bold">Selling price</th><th className="px-3 py-2.5 text-right font-bold">Received cost</th></tr></thead>
        <tbody>
          {items.length === 0 ? <tr><td colSpan="7" className="px-3 py-10 text-center text-xs text-[#92939d]">This order has no lines.</td></tr> : items.map((item, index) => {
            const ordered = Number(item.quantity) || 0;
            const received = Number(item.received_quantity) || 0;
            const costed = hasLineCost(item);
            const units = serialsFor(item);
            const editing = costEdit === lineKey(item);
            return <Fragment key={`${item.product_id || index}-${index}`}>
              <tr className="border-b border-[#f2f2f5] last:border-0">
                <td className="px-3 py-3"><p className="text-xs font-extrabold text-[#34353d]">{item.product_name}</p>{item.variant_name && <p className="mt-0.5 text-[10px] text-[#92939d]">{item.variant_name}</p>}</td>
                <td className="px-3 py-3 text-[11px] text-[#777883]">{item.sku || "—"}</td>
                <td className="px-3 py-3 text-right text-xs font-semibold text-[#4f5059]">{ordered}</td>
                <td className="px-3 py-3 text-right text-xs font-semibold"><span className={received >= ordered ? "text-[#4f8b32]" : received > 0 ? "text-[#ad7d1c]" : "text-[#a1a2ab]"}>{received}</span></td>
                <td className="px-3 py-3 text-right text-xs font-extrabold text-[#34353d]">
                  {editing ? <span className="inline-flex items-center justify-end gap-1">
                    <input type="number" min="0" step="0.01" value={costDraft} onChange={(event) => setCostDraft(event.target.value)} autoFocus aria-label={`Corrected unit cost for ${item.product_name}`} className="h-7 w-24 rounded-md border border-[#dfdfe8] px-1.5 text-right text-[11px] outline-none focus:border-[#887bf3]" />
                    <button type="button" onClick={() => saveCost(item)} disabled={costBusy} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#2f7d4f] hover:bg-[#eafaf0]">{costBusy ? "Saving..." : "Save"}</button>
                    <button type="button" onClick={() => setCostEdit(null)} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#92939d] hover:bg-[#f4f4f7]">Cancel</button>
                  </span> : <span className="inline-flex items-center justify-end gap-1.5">
                    {costed ? amount(item.unit_cost) : <span className="font-semibold text-[#ad7d1c]">Not recorded</span>}
                    {received > 0 && token && storeId && <button type="button" onClick={() => startCost(item)} title="Correct unit cost (stock quantity unchanged)" className="rounded-md p-1 text-[#aaabb4] transition hover:bg-[#f0eefe] hover:text-[#6957f5]"><Edit3 size={11} /></button>}
                  </span>}
                </td>
                <td className="px-3 py-3 text-right text-xs font-extrabold text-[#34353d]">{item.selling_price != null && item.selling_price !== "" ? amount(item.selling_price) : <span className="font-semibold text-[#a1a2ab]">Catalog</span>}</td>
                <td className="px-3 py-3 text-right text-xs font-extrabold text-[#34353d]">{receivedLineCost(item) != null && received > 0 ? amount(receivedLineCost(item)) : "—"}</td>
              </tr>
              {units.length > 0 && <tr className="border-b border-[#f2f2f5] bg-[#fcfcfd] last:border-0"><td colSpan="7" className="px-3 pb-3 pt-0">
                <div className="rounded-lg border border-[#ececf2] bg-white p-2.5">
                  <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Units received</p>
                  <div className="mt-2 grid gap-1.5 sm:grid-cols-2">
                    {units.map((serial) => <div key={serial.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md bg-[#f7f7fa] px-2 py-1.5 text-[10px]">
                      <span className="font-extrabold text-[#34353d]">{serial.serial_number}</span>
                      <Badge tone={serial.status === "sold" ? "neutral" : serial.status === "reserved" ? "yellow" : "green"}>{String(serial.status || "in_stock").replace("_", " ")}</Badge>
                      <span className="font-extrabold text-[#4f5059]">{serial.cost_price != null ? amount(serial.cost_price) : costed ? amount(item.unit_cost) : "cost not recorded"}</span>
                      {serial.selling_price != null && <span className="text-[#6957f5]">sells {amount(serial.selling_price)}</span>}
                      <span className="text-[#777883]">{serial.supplier_name || order.supplier || "No supplier"}</span>
                      {serial.imei && <span className="text-[#92939d]">IMEI {serial.imei}</span>}
                      {serial.condition_grade && <span className="text-[#92939d]">{serial.condition_grade}{serial.battery_health != null ? ` · ${serial.battery_health}% battery` : ""}</span>}
                      {serial.supplier_warranty_months ? <span className="text-[#92939d]">{serial.supplier_warranty_months}mo supplier warranty</span> : null}
                    </div>)}
                  </div>
                </div>
              </td></tr>}
            </Fragment>;
          })}
        </tbody>
      </table>
    </div>
    {items.some((item) => Number(item.received_quantity) > 0) && <p className="mt-3 text-[11px] leading-5 text-[#92939d]">Correcting a received line's cost restates units still on hand and future margin. Stock quantity does not change, and sold units keep the cost their sale was posted with.</p>}
    {costError && <p className="mt-3 flex items-start gap-2 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-[11px] leading-5 text-[#c2564b]"><AlertTriangle size={14} className="mt-0.5 shrink-0" /><span>{costError}</span></p>}
    {serialsLoading && <p className="mt-2 text-[11px] text-[#92939d]">Loading received units…</p>}
    {missingCost && <p className="mt-3 flex items-start gap-2 rounded-xl border border-[#ffe9bd] bg-[#fff9ea] px-3 py-2.5 text-[11px] leading-5 text-[#96691b]"><AlertTriangle size={14} className="mt-0.5 shrink-0" /><span>A line has no recorded unit cost. Sales of that unit fall back to the product or variant cost when margin is calculated.</span></p>}
    {order.note && <div className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] px-3 py-2.5"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Note</p><p className="mt-1 text-xs leading-5 text-[#4f5059]">{order.note}</p></div>}
    <div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div>
  </Modal>;
}

function LivePurchasingView({ token, storeId, notify, baseCurrency = "USD", onChanged }) {  const [orders, setOrders] = useState([]);
const [detailOrder, setDetailOrder] = useState(null);
const [createOpen, setCreateOpen] = useState(false);
const [confirmAction, setConfirmAction] = useState(null);  const [receiveOrder, setReceiveOrder] = useState(null);  const [editOrder, setEditOrder] = useState(null);  const load = async () => { try { setOrders(await api.purchases(token, storeId)); } catch { /* ignore */ } };  useEffect(() => { load(); }, [token, storeId]);  useEffect(() => subscribeStoreDataChanged(() => { if (!document.hidden) load(); }), [token, storeId]);  const performCancel = async () => { const order = confirmAction?.order; if (!order) return; setConfirmAction(null); try { await api.cancelPurchase(token, storeId, order.id); notify(`${order.po_number} cancelled`); await load(); onChanged?.(); } catch (error) { notify(error.message || "Could not cancel order"); } };const performDelete = async () => { const order = confirmAction?.order; if (!order) return; setConfirmAction(null); try { await api.deletePurchase(token, storeId, order.id); notify(`${order.po_number} deleted`); await load(); onChanged?.(); } catch (error) { notify(error.message || "Could not delete order"); } };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Purchase orders</h2><p className="mt-1 text-sm text-[#898a95]">Order from suppliers and receive stock. Receiving adds the items to inventory.</p></div><Button onClick={() => setCreateOpen(true)}><Plus size={16} /> New purchase order</Button></div><div className="mt-7 grid gap-3 sm:grid-cols-3"><SmallStat label="Open orders" value={orders.filter((order) => order.status === "ordered" || order.status === "partially_received").length} detail="Waiting to be received" icon={Truck} tone="violet" /><SmallStat label="Received" value={orders.filter((order) => order.status === "received").length} detail="Stock added" icon={Package} tone="green" /><SmallStat label="Cancelled" value={orders.filter((order) => order.status === "cancelled").length} detail="Voided orders" icon={X} tone="yellow" /></div><div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="app-scrollbar overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-2 font-bold">Order</th><th className="px-4 py-3 font-bold">Status</th><th className="px-4 py-3 font-bold">Supplier</th><th className="px-4 py-3 font-bold">Items</th><th className="px-4 py-3 font-bold">Created</th><th className="w-28 px-2 py-3 text-right font-bold">Actions</th></tr></thead><tbody>{orders.length === 0 ? <tr><td colSpan="6" className="py-14 text-center text-sm text-[#92939d]">No purchase orders yet. Create your first above.</td></tr> : orders.map((order) => <tr key={order.id} onClick={() => setDetailOrder(order)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setDetailOrder(order); } }} tabIndex={0} title="View purchase order details" className="cursor-pointer border-b border-[#f2f2f5] transition last:border-0 hover:bg-[#fafafd] focus:bg-[#fafafd] focus:outline-none"><td className="py-3.5 pl-2 text-xs font-extrabold text-[#34353d]">{order.po_number}</td><td className="px-4 py-3.5"><Badge tone={order.status === "received" ? "green" : order.status === "cancelled" ? "neutral" : order.status === "partially_received" ? "violet" : "yellow"}>{order.status === "partially_received" ? "part received" : order.status}</Badge></td><td className="px-4 py-3.5 text-xs text-[#777883]">{order.supplier || "—"}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{(order.items || []).map((item, index) => <span key={index} className="mr-1 inline-block rounded-md bg-[#f5f5f8] px-2 py-1 text-[10px]">{item.received_quantity ? `${item.received_quantity}/${item.quantity}` : item.quantity}× {item.product_name}</span>)}</td><td className="px-4 py-3.5 text-xs text-[#92939d]">{formatDateTime(order.created_at)}</td><td className="px-2 py-3.5"><div className="flex items-center justify-end gap-1"><IconButton label="View details" onClick={(event) => { event.stopPropagation(); setDetailOrder(order); }}><Eye size={15} /></IconButton>{(order.status === "ordered" || order.status === "partially_received") && <IconButton label="Edit order" onClick={(event) => { event.stopPropagation(); setEditOrder(order); }}><Edit3 size={15} /></IconButton>}{order.status === "ordered" || order.status === "partially_received" ? <IconButton label="Receive stock" onClick={(event) => { event.stopPropagation(); setReceiveOrder(order); }}><Truck size={15} /></IconButton> : null}{(order.status === "ordered" || order.status === "partially_received") && <IconButton label="Cancel order" onClick={(event) => { event.stopPropagation(); setConfirmAction({ type: "cancel", order }); }}><X size={15} /></IconButton>}{order.status !== "received" && order.status !== "partially_received" && <IconButton label="Delete order" onClick={(event) => { event.stopPropagation(); setConfirmAction({ type: "delete", order }); }}><Trash2 size={15} /></IconButton>}</div></td></tr>)}</tbody></table></div></div>{editOrder && <PurchaseOrderEditModal token={token} storeId={storeId} order={editOrder} notify={notify} onClose={() => setEditOrder(null)} onSaved={async (updated) => { setEditOrder(null); if (updated?.id && updated.items) setDetailOrder((current) => (current && current.id === updated.id ? { ...current, ...updated } : current)); await load(); onChanged?.(); }} />}{receiveOrder && <ReceivePurchaseModal token={token} storeId={storeId} order={receiveOrder} notify={notify} onClose={() => setReceiveOrder(null)} onReceived={async () => { setReceiveOrder(null); await load(); onChanged?.(); }} />}{createOpen && <PurchaseOrderCreateModal token={token} storeId={storeId} notify={notify} onClose={() => setCreateOpen(false)} onSaved={async () => { setCreateOpen(false); await load(); onChanged?.(); }} />}{confirmAction && <ConfirmDialog open title={confirmAction.type === "delete" ? `Delete ${confirmAction.order.po_number}?` : `Cancel ${confirmAction.order.po_number}?`} message={confirmAction.type === "delete" ? "This permanently deletes the purchase order." : confirmAction.order.status === "partially_received" ? "Units already received stay in stock; the rest of the order will not be received." : "The order will be marked cancelled and will not receive stock."} confirmLabel={confirmAction.type === "delete" ? "Delete order" : "Cancel order"} onConfirm={confirmAction.type === "delete" ? performDelete : performCancel} onCancel={() => setConfirmAction(null)} />}{detailOrder && <PurchaseOrderDetailModal order={detailOrder} onClose={() => setDetailOrder(null)} baseCurrency={baseCurrency} token={token} storeId={storeId} notify={notify} onChanged={async (updated) => { if (updated?.id && updated.items) setDetailOrder((current) => (current && current.id === updated.id ? { ...current, status: updated.status, items: updated.items } : current)); await load(); onChanged?.(); }} />}</div>;}

function SuppliersModal({ onClose, token, notify }) {  const [rows, setRows] = useState([]);
const [loading, setLoading] = useState(true);
const [form, setForm] = useState({ name: "", contact_name: "", phone: "", email: "" });  const load = async () => { try { setRows(await api.suppliers(token)); } catch { /* ignore */ } finally { setLoading(false); } };  useEffect(() => { load(); }, [token]);  const add = async () => { if (!form.name.trim()) return; try { await api.createSupplier(token, form); notify("Supplier added"); setForm({ name: "", contact_name: "", phone: "", email: "" }); await load(); } catch (error) { notify(error.message || "Could not add supplier"); } };  return <Modal open onClose={onClose} title="Suppliers" description="People you buy stock from." width="max-w-[640px]" dismissOnBackdrop={false}><div className="space-y-2"><div className="grid gap-2 sm:grid-cols-2"><Field label="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /><Field label="Contact" value={form.contact_name} onChange={(event) => setForm({ ...form, contact_name: event.target.value })} /></div><div className="grid gap-2 sm:grid-cols-2"><Field label="Phone" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /><Field label="Email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></div><Button size="sm" onClick={add} disabled={!form.name.trim()}><UserPlus size={14} /> Add supplier</Button></div>{loading ? <p className="py-8 text-center text-xs text-[#92939d]">Loading...</p> : rows.length === 0 ? <p className="py-8 text-center text-xs text-[#92939d]">No suppliers yet.</p> : <div className="mt-3 space-y-2">{rows.map((supplier) => <div key={supplier.id} className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] p-3"><div className="min-w-0 flex-1"><p className="text-xs font-extrabold">{supplier.name}</p><p className="mt-0.5 text-[10px] text-[#92939d]">{supplier.contact_name || "—"} · {supplier.phone || "no phone"}</p></div>{supplier.email && <span className="text-[10px] text-[#92939d]">{supplier.email}</span>}</div>)}</div>}<div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div></Modal>;}

function PurchaseOrderModal({ onClose, token, storeId, notify, onChanged }) {  const [orders, setOrders] = useState([]);
const [products, setProducts] = useState([]);
const [suppliers, setSuppliers] = useState([]);
const [loading, setLoading] = useState(true);
const [productId, setProductId] = useState("");
const [variantId, setVariantId] = useState("");
const [qty, setQty] = useState("1");
const [supplierId, setSupplierId] = useState("");  const [receiving, setReceiving] = useState(false);  const load = async () => { setLoading(true); try { const [o, p, s] = await Promise.all([api.purchases(token, storeId), api.inventory(token, storeId), api.suppliers(token)]); setOrders(o); setProducts(p); setSuppliers(s); } catch { /* ignore */ } finally { setLoading(false); } };  useEffect(() => { load(); }, [token, storeId]);  const create = async () => { if (!productId || !(Number(qty) > 0)) return; const selected = products.find((product) => String(product.product_id) === productId); if (selected?.variants?.length && !variantId) { notify("Choose a variant"); return; } try { await api.createPurchase(token, storeId, { supplier_id: supplierId || null, items: [{ product_id: productId, variant_id: variantId || null, quantity: Number(qty) }] }); notify("Purchase order created"); setProductId(""); setVariantId(""); setQty("1"); await load(); } catch (error) { notify(error.message || "Could not create purchase order"); } };const receive = async (order) => { if (receiving) return; setReceiving(true); try { await api.receivePurchase(token, storeId, order.id); notify(`${order.po_number} received`); await load(); onChanged?.(); } catch (error) { notify(error.message || "Could not receive order"); } finally { setReceiving(false); } };  return <Modal open onClose={onClose} title="Purchase orders" description="Order from suppliers, then receive stock into inventory." width="max-w-[880px]" dismissOnBackdrop={false}><div className="rounded-xl border border-[#e9e9ef] p-4"><div className="flex flex-wrap items-end gap-2"><label className="block min-w-[180px] flex-1"><span className="mb-1 block text-[10px] font-semibold text-[#92939d]">Product</span><Dropdown value={productId} onChange={(v) => { setProductId(v); setVariantId(""); }} placeholder="Select product" triggerClass="h-10 w-full rounded-lg border border-[#e1e1e8] bg-white px-2 text-xs text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={products.map((product) => ({ value: String(product.product_id), label: product.product_name + " (" + product.on_hand + " in stock)" }))} /></label>{(() => { const selected = products.find((product) => String(product.product_id) === productId); const variants = selected?.variants || []; return variants.length ? <label className="block min-w-[160px] flex-1"><span className="mb-1 block text-[10px] font-semibold text-[#92939d]">Variant</span><Dropdown value={variantId} onChange={setVariantId} placeholder="Select variant" triggerClass="h-10 w-full rounded-lg border border-[#e1e1e8] bg-white px-2 text-xs text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={variants.map((variant) => ({ value: String(variant.variant_id), label: variant.name + (variant.sku ? " · " + variant.sku : "") }))} /></label> : null; })()}<label className="block w-20"><span className="mb-1 block text-[10px] font-semibold text-[#92939d]">Qty</span><input type="number" min="1" value={qty} onChange={(event) => setQty(event.target.value)} className="h-10 w-full rounded-lg border border-[#e1e1e8] bg-white px-2 text-xs outline-none" /></label><label className="block min-w-[160px] flex-1"><span className="mb-1 block text-[10px] font-semibold text-[#92939d]">Supplier</span><Dropdown value={supplierId} onChange={(v) => setSupplierId(v)} triggerClass="h-10 w-full rounded-lg border border-[#e1e1e8] bg-white px-2 text-xs text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8]" options={[{ value: "", label: "No supplier" }, ...suppliers.map((supplier) => ({ value: String(supplier.id), label: supplier.name }))]} /></label><Button size="sm" onClick={create}><Plus size={14} /> Create order</Button></div></div>{loading ? <p className="py-8 text-center text-xs text-[#92939d]">Loading...</p> : orders.length === 0 ? <p className="py-8 text-center text-xs text-[#92939d]">No purchase orders yet.</p> : <div className="mt-4 space-y-2">{orders.map((order) => <div key={order.id} className="rounded-xl border border-[#e9e9ef] p-3"><div className="flex items-center gap-3"><p className="text-xs font-extrabold">{order.po_number}</p><Badge tone={order.status === "received" ? "green" : "yellow"}>{order.status}</Badge><span className="text-[10px] text-[#92939d]">{order.supplier || "No supplier"}</span></div><div className="mt-2 flex flex-wrap gap-2 text-[10px] text-[#777883]">{(order.items || []).map((item, index) => <span key={index} className="rounded-md bg-[#f5f5f8] px-2 py-1">{item.quantity}× {item.product_name}</span>)}</div>{order.status === "ordered" && <div className="mt-3 flex justify-end"><Button size="xs" onClick={() => receive(order)}><Truck size={13} /> Receive stock</Button></div>}</div>)}</div>}<div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div></Modal>;}

export {
  SuppliersFormModal,
  PurchaseOrderCreateModal,
  PurchaseOrderEditModal,
  LiveSuppliersView,
  LivePurchasingView,
  SuppliersModal,
  PurchaseOrderModal,
};
