import { useState, useEffect, useRef } from "react";
import { AlertTriangle, ArrowRightLeft, Boxes, Check, CircleDollarSign, Download, Edit3, Eye, Grid2X2, History, List, Package, Plus, RefreshCw, Search, Settings2, Shuffle, Tag, ToggleLeft, ToggleRight, Trash2, TrendingUp, Truck, WalletCards, X } from "lucide-react";
import { Modal, Field, Dropdown, IconButton, Button, ProductMark, formatCurrencyAmount, Badge } from "../components/ui";
import { SmallStat, ConfirmDialog, MetricCard } from "./widgets";

import { MediaLibraryGrid } from "./media";
import { api } from "../api";
import { formatDate, formatDateTime } from "../lib/dateFormat";
import { slugifySku, isParentSkuLocked, suggestVariantSku } from "../lib/sku";
import { useCapabilities, allowsCapability } from "../lib/capabilities";
import { emptyModifierRow, modifierRowFrom, buildModifierGroupPayload } from "../lib/modifiers";
import { isPendingApproval } from "../lib/approvals";
import { expiryStatus } from "../lib/batchExpiry";
import { analytics, filledFieldCount, safeTrack } from "../lib/analytics";

function ProductFormModal({ token, storeId, product, categories, modifierGroups = [], onCreate, onUpdate, onClose, notify, loading, onUploadImage, onSupplierOffers, entry = "catalog" }) {
  const isEdit = Boolean(product);
  const capabilities = useCapabilities(token, storeId);
  // A pack is surfaced when the store enables it. `null` means the API did not
  // report capabilities (e.g. mid-rollout), so show everything rather than hide
  // data. A product that already uses a pack keeps its field visible so it stays
  // editable even if the pack was later turned off.
  const show = (key, used = false) => used || allowsCapability(capabilities, key);
  const [form, setForm] = useState({
    name: product?.name || "",
    sku: product?.sku || "",
    categoryId: product?.category_id || "",
    price: product ? String(product.price) : "",
    costPrice: product?.cost_price != null ? String(product.cost_price) : "",
    taxRate: product?.tax_rate != null ? String(product.tax_rate) : "",
    stock: product?.on_hand != null ? String(product.on_hand) : "",
    reorderPoint: product?.reorder_point != null ? String(product.reorder_point) : "10",
    image: product?.image || "",
    description: product?.description || "",
    barcode: product?.barcode || "",
    brand: product?.brand || "",
    unit: product?.unit || "each",
    trackInventory: product?.track_inventory !== false,
    trackSerials: product?.track_serials === true,
    modifierGroupId: product?.modifier_group_id || "",
  });
  const [attributes, setAttributes] = useState(() => {
    const raw = product?.attributes && typeof product.attributes === "object" ? product.attributes : {};
    return Object.entries(raw).map(([key, value]) => ({ key, value: value == null ? "" : String(value) }));
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [imageFile, setImageFile] = useState(null);
  const [showLibrary, setShowLibrary] = useState(false);
  // A product with variants sells by its variants, so the parent SKU becomes a
  // base/grouping code: auto-derive it from the name until variants exist, then
  // lock it so it cannot drift.
  const skuLockedByVariants = Boolean(isEdit) && isParentSkuLocked((product?.variants || []).length);
  const [skuTouched, setSkuTouched] = useState(Boolean(product?.sku));

  // --- Capture completion ----------------------------------------------------
  // Field names only. Nothing typed here is read into a prop value: the events
  // carry a field name, a duration and a count, never the contents.
  const formKey = isEdit ? "product_edit" : "product_create";
  const fieldFocusAt = useRef({});
  const lastField = useRef("");
  const completedFields = useRef(new Set());
  const savedRef = useRef(false);
  const latestForm = useRef({ form: {}, attributes: [] });
  latestForm.current = { form, attributes };
  const track = (name, props) => safeTrack(analytics, name, props);
  const markCompleted = (field, value) => {
    if (completedFields.current.has(field)) return;
    const present = typeof value === "boolean" ? value : String(value ?? "").trim() !== "";
    if (!present) return;
    completedFields.current.add(field);
    const started = fieldFocusAt.current[field];
    track("ui.form_field_completed", { form: formKey, field, duration_ms: started ? Math.max(Date.now() - started, 0) : undefined });
  };
  const onFormFocus = (event) => {
    const field = event.target?.name;
    if (!field) return;
    lastField.current = field;
    fieldFocusAt.current[field] = Date.now();
    track("ui.form_field_focused", { form: formKey, field });
  };
  const onFormChange = (event) => {
    const field = event.target?.name;
    if (!field) return;
    lastField.current = field;
    markCompleted(field, event.target.type === "checkbox" ? event.target.checked : event.target.value);
  };
  useEffect(() => {
    if (!isEdit) track("product.create_opened", { entry });
  }, []);
  useEffect(() => () => {
    // Closing the modal without saving is the drop-off the funnel is looking
    // for: which field they last touched, and how much they had filled in.
    if (savedRef.current) return;
    const { form: finalForm, attributes: finalAttributes } = latestForm.current;
    track("ui.form_abandoned", {
      form: formKey,
      last_field: lastField.current || "none",
      filled_fields: filledFieldCount({
        name: finalForm.name,
        sku: finalForm.sku,
        price: finalForm.price,
        cost_price: finalForm.costPrice,
        tax_rate: finalForm.taxRate,
        category: finalForm.categoryId,
        unit: finalForm.unit,
        modifier_group: finalForm.modifierGroupId,
        opening_stock: finalForm.stock,
        reorder_point: finalForm.reorderPoint,
        description: finalForm.description,
        image: finalForm.image,
        barcode: finalForm.barcode,
        brand: finalForm.brand,
        attributes: finalAttributes.length,
      }),
    });
  }, []);

  const updateName = (value) => {
    setForm((current) => {
      if (skuTouched || skuLockedByVariants) return { ...current, name: value };
      return { ...current, name: value, sku: slugifySku(value) };
    });
  };

  const units = ["each", "kg", "g", "l", "ml", "pack", "box", "dozen"];
  const childrenByParent = categories.filter((item) => item.parent_id).reduce((acc, item) => { (acc[item.parent_id] = acc[item.parent_id] || []).push(item); return acc; }, {});
  const categoryOptions = [{ value: "", label: "Uncategorized" }, ...categories.filter((item) => !item.parent_id).flatMap((parent) => [{ value: String(parent.id), label: parent.name }, ...(childrenByParent[parent.id] || []).map((child) => ({ value: String(child.id), label: `— ${child.name}` }))])];

  const [suggestions, setSuggestions] = useState({ keys: [], values: {}, brands: [], names: [], skus: [] });
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const found = await api.attributeSuggestions(token);
        if (active) setSuggestions({ keys: found?.keys || [], values: found?.values || {}, brands: found?.brands || [], names: found?.names || [], skus: found?.skus || [] });
      } catch { /* suggestions are optional */ }
    })();
    return () => { active = false; };
  }, [token]);
  const allAttrValues = [...new Set(Object.values(suggestions.values).flat())].sort();
  const readImage = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => { setForm({ ...form, image: String(reader.result) }); setImageFile(file); };
    reader.readAsDataURL(file);
  };

  const updateAttribute = (index, patch) => setAttributes(attributes.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const addAttribute = () => setAttributes([...attributes, { key: "", value: "" }]);
  const removeAttribute = (index) => setAttributes(attributes.filter((_, i) => i !== index));

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    const attributesObject = attributes.reduce((acc, row) => {
      const key = row.key.trim();
      if (key) acc[key] = row.value;
      return acc;
    }, {});
    // Images are uploaded after save via the dedicated endpoint; never send the
    // local base64 data URL (the image column only stores a short URL).
    const hasLocalImage = Boolean(imageFile) || String(form.image || "").startsWith("data:");
    const payload = {
      name: form.name.trim(),
      sku: form.sku.trim(),
      price: Number(form.price),
      cost_price: form.costPrice === "" ? null : Number(form.costPrice),
      tax_rate: form.taxRate === "" ? null : Number(form.taxRate),
      category_id: form.categoryId || null,
      image: hasLocalImage ? null : (form.image || null),
      description: form.description.trim() || null,
      barcode: form.barcode.trim() || null,
      brand: form.brand.trim() || null,
      unit: form.unit,
      track_inventory: form.trackInventory,
      track_serials: form.trackSerials,
      attributes: Object.keys(attributesObject).length ? attributesObject : null,
      modifier_group_id: form.modifierGroupId || null,
    };
    try {
      const saved = isEdit
        ? await onUpdate(product.id, { ...payload })
        : await onCreate({ ...payload, opening_stock: form.trackSerials ? 0 : (Number(form.stock) || 0), reorder_point: Number(form.reorderPoint) || 10 });
      if (isPendingApproval(saved)) { onClose(); return; }
      if (saved) {
        savedRef.current = true;
        if (imageFile) {
          const uploaded = await onUploadImage?.(saved.id, imageFile);
          if (uploaded) saved.image = uploaded.image;
        }
        notify(isEdit ? `${saved.name} updated` : `${saved.name} added`);
        onClose();
      }
    } catch (requestError) {
      const missing = !form.name.trim() ? "name" : !form.sku.trim() ? "sku" : !(Number(form.price) >= 0) ? "price" : "server";
      track("ui.form_validation_failed", { form: formKey, field: missing, rule: requestError?.status === 400 ? "invalid" : "request_failed" });
      setError(requestError.message || "Could not save product");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open onClose={onClose} title={isEdit ? `Edit ${product.name}` : "Add product"} description={isEdit ? "Update product details and image." : "Add a new product to your catalog."} width="max-w-[820px]" dismissOnBackdrop={false}><form onSubmit={submit} onFocus={onFormFocus} onChange={onFormChange} className="space-y-3">
    <div className="grid gap-3 sm:grid-cols-2"><Field label="Name" name="name" required value={form.name} onChange={(event) => updateName(event.target.value)} list="chmaba-product-names" />{skuLockedByVariants ? <Field label="SKU" name="sku" value={form.sku} disabled hint="Locked while this product has variants." /> : <Field label="SKU" name="sku" required value={form.sku} onChange={(event) => { setSkuTouched(true); setForm({ ...form, sku: event.target.value }); }} list="chmaba-product-skus" />}</div>
    <div className="grid gap-3 sm:grid-cols-3"><Field label="Price" name="price" type="number" min="0" step="0.01" required value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} /><Field label="Cost price" name="cost_price" type="number" min="0" step="0.01" value={form.costPrice} onChange={(event) => setForm({ ...form, costPrice: event.target.value })} /><Field label="Tax rate %" name="tax_rate" type="number" min="0" step="0.01" value={form.taxRate} onChange={(event) => setForm({ ...form, taxRate: event.target.value })} placeholder="Store default" /></div>
    {isEdit && onSupplierOffers && <p className="text-[11px] leading-4 text-[#92939d]">Offers are specific to a supplier and product variant. Without a matching offer, enter the actual cost on the purchase order. <button type="button" onClick={() => onSupplierOffers(product)} className="font-semibold text-[#6957f5]">Manage supplier offers</button></p>}
    <div className="grid gap-3 sm:grid-cols-2">{show("barcode", Boolean(product?.barcode)) && <Field label="Barcode" name="barcode" value={form.barcode} onChange={(event) => setForm({ ...form, barcode: event.target.value })} placeholder="Scan or type" />}{show("brand", Boolean(product?.brand)) && <Field label="Brand" name="brand" value={form.brand} onChange={(event) => setForm({ ...form, brand: event.target.value })} placeholder="e.g. Apple" list="chmaba-brands" />}</div>
    <div className="grid gap-3 sm:grid-cols-3"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Category</span><Dropdown value={form.categoryId} onChange={(v) => { markCompleted("category", v); setForm({ ...form, categoryId: v }); }} options={categoryOptions} /></label>{show("unit_of_measure", Boolean(form.unit && form.unit !== "each")) && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Unit</span><Dropdown value={form.unit} onChange={(v) => { markCompleted("unit", v); setForm({ ...form, unit: v }); }} options={units.map((value) => ({ value, label: value }))} /></label>}{show("modifiers", Boolean(product?.modifier_group_id)) && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Modifier group</span><Dropdown value={form.modifierGroupId} onChange={(v) => { markCompleted("modifier_group", v); setForm({ ...form, modifierGroupId: v }); }} options={[{ value: "", label: "None" }, ...modifierGroups.map((group) => ({ value: String(group.id), label: group.name }))]} /></label>}</div>
    <div className="grid gap-3 sm:grid-cols-2">{!isEdit && !form.trackSerials ? <Field label="Opening stock" name="opening_stock" type="number" min="0" value={form.stock} onChange={(event) => setForm({ ...form, stock: event.target.value })} /> : !isEdit ? <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-2.5 text-[11px] leading-4 text-[#92939d]">Serial-tracked products start at 0. Add units and their serials from <span className="font-semibold text-[#4f5059]">Inventory → Receive stock</span>.</div> : <Field label="In stock" name="opening_stock" value={form.stock} disabled />}<Field label="Reorder point" name="reorder_point" type="number" min="0" value={form.reorderPoint} onChange={(event) => setForm({ ...form, reorderPoint: event.target.value })} /></div>
    <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Description</span><textarea name="description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} rows={2} className="w-full rounded-xl border border-[#dfdfe8] px-3.5 py-2.5 text-sm outline-none focus:border-[#887bf3]" /></label>
    <div className="flex flex-wrap gap-4"><label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" name="track_inventory" checked={form.trackInventory} onChange={(event) => setForm({ ...form, trackInventory: event.target.checked })} /> Track inventory</label>{show("serials", form.trackSerials) && <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" name="track_serials" checked={form.trackSerials} onChange={(event) => setForm({ ...form, trackSerials: event.target.checked })} /> Track serials / IMEI</label>}</div>
    <div className="rounded-xl border border-[#e9e9ef] p-3"><div className="flex items-center justify-between"><span className="text-xs font-semibold text-[#4f5059]">Attributes</span><button type="button" onClick={addAttribute} className="text-xs font-semibold text-[#6957f5]">+ Add</button></div>{attributes.length === 0 ? <p className="mt-2 text-[11px] text-[#92939d]">Optional fields like model, color, warranty.</p> : <div className="mt-2 space-y-2">{attributes.map((row, index) => <div key={index} className="flex items-center gap-2"><input name="attribute_key" value={row.key} onChange={(event) => updateAttribute(index, { key: event.target.value })} placeholder="Key" list="chmaba-attr-keys" className="h-9 min-w-0 flex-1 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><input name="attribute_value" value={row.value} onChange={(event) => updateAttribute(index, { value: event.target.value })} placeholder="Value" list={`chmaba-attr-${index}`} className="h-9 min-w-0 flex-1 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><IconButton label="Remove attribute" onClick={() => removeAttribute(index)}><Trash2 size={15} /></IconButton></div>)}</div>}</div>
    <div className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] p-3">{form.image ? <img src={form.image} alt="preview" className="h-12 w-12 rounded-lg object-cover" /> : <Package size={18} className="text-[#a1a2ab]" />}<label className="text-xs font-semibold text-[#6957f5]"><input type="file" accept="image/*" className="hidden" onChange={readImage} /><span className="cursor-pointer">Upload product image</span></label><button type="button" onClick={() => setShowLibrary((current) => !current)} className="text-xs font-semibold text-[#6957f5]">{showLibrary ? "Hide library" : "Choose from library"}</button>{form.image && <IconButton label="Remove image" onClick={() => setForm({ ...form, image: "" })}><Trash2 size={15} /></IconButton>}</div>
    {showLibrary && <div className="rounded-xl border border-[#e9e9ef] p-3"><MediaLibraryGrid token={token} notify={notify} maxHeightClass="max-h-[240px]" onPick={(url) => { setForm((current) => ({ ...current, image: url })); setShowLibrary(false); }} /></div>}
    {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="flex gap-2 pt-2"><Button variant="outline" className="flex-1" type="button" onClick={onClose}>Cancel</Button><Button className="flex-1" type="submit" disabled={busy || !form.name.trim() || !form.sku.trim() || !(Number(form.price) >= 0)}>{busy ? "Saving..." : isEdit ? "Save product" : "Add product"} <Check size={15} /></Button></div>
    <datalist id="chmaba-product-names">{suggestions.names.map((name) => <option key={name} value={name} />)}</datalist><datalist id="chmaba-product-skus">{suggestions.skus.map((sku) => <option key={sku} value={sku} />)}</datalist><datalist id="chmaba-brands">{suggestions.brands.map((brand) => <option key={brand} value={brand} />)}</datalist><datalist id="chmaba-attr-keys">{suggestions.keys.map((key) => <option key={key} value={key} />)}</datalist>{attributes.map((row, index) => <datalist key={`dl-${index}`} id={`chmaba-attr-${index}`}>{(suggestions.values[row.key] || allAttrValues).map((value) => <option key={value} value={value} />)}</datalist>)}
  </form></Modal>;
}

function LiveCatalogView({ products, combos = [], categories, setProducts, setCategories, notify, token, storeId, planFeatures = [], hasMore = false, loadingMore = false, onLoadMore, onCreateProduct, onUpdateProduct, onCreateCategory, onDeleteProduct, onSetVariants, onAddSerials, onLoadSerials, onUpdateSerial, onDeleteSerial, onLoadTickets, onCreateTicket, onLoadModifierGroups, onCreateModifierGroup, onUpdateModifierGroup, onDeleteModifierGroup, onLoadCombos, onCreateCombo, onUpdateCombo, onDeleteCombo, onAddBatches, onLoadBatches, onUploadImage, onUploadVariantImage, loading, error, baseCurrency = "USD", storeDefaultReorder = 10 }) {  const [query, setQuery] = useState("");  const capabilities = useCapabilities(token, storeId);  const showModifiers = allowsCapability(capabilities, "modifiers");  const showBatches = allowsCapability(capabilities, "batches") && planFeatures.includes("batches_expiry");  const showSerials = allowsCapability(capabilities, "serials") && planFeatures.includes("serials_warranty");
const [category, setCategory] = useState("all");
const [formOpen, setFormOpen] = useState(false);
const [editProduct, setEditProduct] = useState(null);
const [viewProduct, setViewProduct] = useState(null);
const [variantsProduct, setVariantsProduct] = useState(null);
const [serialsProduct, setSerialsProduct] = useState(null);
const [batchesProduct, setBatchesProduct] = useState(null);
const [supplierOffersProduct, setSupplierOffersProduct] = useState(null);
const [modifiersOpen, setModifiersOpen] = useState(false);
  const [combosOpen, setCombosOpen] = useState(false);  const [warrantyOpen, setWarrantyOpen] = useState(false);
const [modifierGroups, setModifierGroups] = useState([]);
useEffect(() => { (async () => { const rows = await onLoadModifierGroups?.(); setModifierGroups(Array.isArray(rows) ? rows : []); })(); }, [modifiersOpen]);
const [deleteTarget, setDeleteTarget] = useState(null);
const [toggleTarget, setToggleTarget] = useState(null);  const childrenByParent = categories.filter((item) => item.parent_id).reduce((acc, item) => { (acc[item.parent_id] = acc[item.parent_id] || []).push(item); return acc; }, {});  const categoryOptions = [{ value: "all", label: "All products" }, ...categories.filter((item) => !item.parent_id).flatMap((parent) => [{ value: String(parent.id), label: parent.name }, ...(childrenByParent[parent.id] || []).map((child) => ({ value: String(child.id), label: `— ${child.name}` }))])];  const categoryIncludes = (id) => (childrenByParent[id] ? [id, ...childrenByParent[id].map((child) => String(child.id))] : [String(id)]);  const categoryById = categories.reduce((acc, item) => { acc[String(item.id)] = item; return acc; }, {});  const categoryLabel = (categoryId) => { const cat = categoryById[String(categoryId)]; if (!cat) return ""; const parent = cat.parent_id ? categoryById[String(cat.parent_id)] : null; return parent ? `${parent.name} › ${cat.name}` : cat.name; };  const filtered = products.filter((product) => (category === "all" || categoryIncludes(category).includes(String(product.categoryId))) && `${product.name} ${product.sku}`.toLowerCase().includes(query.toLowerCase()));  const activeCount = products.filter((p) => p.is_active !== false).length;  const lowCount = products.filter((p) => p.stock <= (p.reorder_point || 10)).length;  const sampleCount = products.filter((product) => product.is_sample).length;  const realActiveCount = products.filter((product) => product.is_active !== false && !product.is_sample).length;  const activeUnits = products.filter((product) => product.is_active !== false).reduce((sum, product) => sum + (Number(product.stock) || 0), 0);
  const unitPriceOf = (product, variant) => variant?.price != null ? Number(variant.price) : Number(product?.price) || 0;
  const unitCostOf = (product, variant) => variant?.cost_price != null ? Number(variant.cost_price) : (product?.cost_price != null ? Number(product.cost_price) : 0);
  const retailValueOf = (product) => product?.variants?.length ? product.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0) * unitPriceOf(product, variant), 0) : (Number(product?.stock) || 0) * (Number(product?.price) || 0);
  const costValueOf = (product) => product?.variants?.length ? product.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0) * unitCostOf(product, variant), 0) : (Number(product?.stock) || 0) * (Number(product?.cost_price) || 0);
  const potentialMarginOf = (product) => retailValueOf(product) - costValueOf(product);
  const [clearingSamples, setClearingSamples] = useState(false);  const clearSamples = async () => { if (clearingSamples) return; setClearingSamples(true); try { const result = await api.clearSampleProducts(token); const removed = (result.deleted || 0) + (result.deactivated || 0); notify(removed > 0 ? `Removed ${removed} sample item${removed === 1 ? "" : "s"}` : "No sample items to remove"); setProducts?.((current) => current.filter((product) => !product.is_sample)); } catch (error) { notify(error.message || "Could not remove sample items"); } finally { setClearingSamples(false); } };  const performToggle = async () => { const item = toggleTarget; if (!item) return; setToggleTarget(null); const updated = await onUpdateProduct(item.id, { is_active: item.activate }); if (updated) notify(item.activate ? `${updated.name} activated` : `${updated.name} deactivated`); };const performDelete = async () => { const target = deleteTarget; if (!target) return; setDeleteTarget(null); await onDeleteProduct?.(target.id); };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Products</h2><p className="mt-1 text-sm text-[#898a95]">Live products from your Chmaba workspace.</p></div><div className="flex items-center gap-2"><Button data-coach="catalog-add-product" onClick={() => { setEditProduct(null); setFormOpen(true); }}><Plus size={16} /> Add product</Button>{showModifiers && <Button variant="outline" onClick={() => setModifiersOpen(true)}><Settings2 size={16} /> Modifier groups</Button>}{planFeatures.includes("combos") && <Button variant="outline" onClick={() => setCombosOpen(true)}><Settings2 size={16} /> Combos</Button>}<Button variant="outline" onClick={() => setWarrantyOpen(true)}><History size={16} /> Warranty claims</Button>{sampleCount > 0 && <Button variant="outline" onClick={clearSamples} disabled={clearingSamples}>{clearingSamples ? "Removing..." : `Remove ${sampleCount} sample${sampleCount === 1 ? "" : "s"}`}</Button>}</div></div>{sampleCount > 0 && realActiveCount === 0 ? <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#f0e0b8] bg-[#fffdf5] px-3.5 py-3"><div className="min-w-0"><p className="text-xs font-bold text-[#6b5316]">Your catalogue is still the sample items</p><p className="mt-0.5 text-[11px] text-[#8a6a1f]">Samples let you try the register, but they are not your shop. Add your first real product so sales, stock and reports reflect what you sell.</p></div><Button size="sm" onClick={() => { setEditProduct(null); setFormOpen(true); }} className="shrink-0">Add first product</Button></div> : null}{error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}{hasMore && <div className="mt-5 flex justify-center"><Button variant="outline" onClick={onLoadMore} disabled={loadingMore}>{loadingMore ? "Loading..." : "Load more products"}</Button></div>}<div className="mt-7 grid gap-3 sm:grid-cols-2 lg:grid-cols-4"><SmallStat label="Total products" value={products.length} detail="In your catalog" icon={Package} tone="violet" /><SmallStat label="Active" value={activeCount} detail="Available for sale" icon={Tag} tone="green" /><SmallStat label="Active units" value={activeUnits.toLocaleString()} detail="Sellable units across active products" icon={Boxes} tone="violet" /><SmallStat label="Low stock" value={lowCount} detail="At or below reorder point" icon={AlertTriangle} tone="yellow" /></div><div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between"><div className="relative min-w-0 flex-1 xl:max-w-[380px]"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name or SKU..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" /></div><div className="flex items-center gap-1 overflow-x-auto rounded-xl bg-[#f6f6f9] p-1">{categoryOptions.map((option) => <button key={option.value} onClick={() => setCategory(option.value)} className={`whitespace-nowrap rounded-lg px-3 py-1.5 text-[11px] font-bold ${category === option.value ? "bg-white text-[#4d4e57] shadow-sm" : "text-[#92939d]"}`}>{option.label}</button>)}</div></div><div className="app-scrollbar mt-5 overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-2 font-bold">Product</th><th className="px-4 py-3 font-bold">SKU</th><th className="px-4 py-3 font-bold">Category</th><th className="px-4 py-3 font-bold">Price</th><th className="px-4 py-3 font-bold">Stock</th><th className="px-4 py-3 font-bold">Reorder at</th><th className="px-4 py-3 font-bold">Potential margin</th><th className="px-4 py-3 font-bold">Status</th><th className="w-36 px-2 py-3 text-right font-bold">Actions</th></tr></thead><tbody>{filtered.length === 0 ? <tr><td colSpan="9" className="py-14 text-center text-sm text-[#92939d]">No products found.</td></tr> : filtered.map((product) => <tr key={product.id} className={`border-b border-[#f2f2f5] last:border-0 ${product.is_active === false ? "opacity-60" : ""}`}><td className="py-3.5 pl-2"><div className="flex items-center gap-3">{product.image ? <img src={product.image} alt={product.name} className="h-9 w-9 rounded-lg object-cover" /> : <ProductMark product={product} size="sm" />}<p className="text-xs font-extrabold text-[#34353d]">{product.name}{product.is_sample ? <span className="ml-2 inline-block rounded-full bg-[#f0efff] px-1.5 py-0.5 align-middle text-[9px] font-extrabold uppercase tracking-wide text-[#6957f5] dark:bg-[#2a2b3a] dark:text-[#a99cff]">Sample</span> : null}</p></div></td><td className="px-4 py-3.5 text-xs text-[#777883]">{product.sku}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{categoryLabel(product.categoryId) || "—"}</td><td className="px-4 py-3.5 text-xs font-extrabold">{formatCurrencyAmount(product.price, baseCurrency)}</td><td className="px-4 py-3.5"><Badge tone={product.stock <= (product.reorder_point || 10) ? "yellow" : "green"}>{product.stock} in stock</Badge></td><td className="px-4 py-3.5 text-xs text-[#777883]">{product.reorder_point ?? 10}</td><td className="px-4 py-3.5 text-xs font-bold text-[#4d7a1f]">{formatCurrencyAmount(potentialMarginOf(product), baseCurrency)}</td><td className="px-4 py-3.5"><Badge tone={product.is_active === false ? "neutral" : "green"}>{product.is_active === false ? "Inactive" : "Active"}</Badge></td><td className="px-2 py-3.5"><div className="flex items-center justify-end gap-1"><IconButton label="View product" onClick={() => setViewProduct(product)}><Eye size={15} /></IconButton><IconButton label="Manage variants" onClick={() => setVariantsProduct(product)}><Boxes size={15} /></IconButton>{showSerials && <IconButton label="Manage serials" onClick={() => setSerialsProduct(product)}><List size={15} /></IconButton>}{showBatches && <IconButton label="Manage batches" onClick={() => setBatchesProduct(product)}><Truck size={15} /></IconButton>}<IconButton label="Supplier offers" onClick={() => setSupplierOffersProduct(product)}><CircleDollarSign size={15} /></IconButton><IconButton label={product.is_active === false ? "Activate" : "Deactivate"} onClick={() => setToggleTarget({ id: product.id, name: product.name, activate: product.is_active === false })}>{product.is_active === false ? <ToggleLeft size={15} /> : <ToggleRight size={15} />}</IconButton><IconButton label="Edit product" onClick={() => { setEditProduct(product); setFormOpen(true); }}><Edit3 size={15} /></IconButton><IconButton label="Delete product" onClick={() => setDeleteTarget(product)}><Trash2 size={15} /></IconButton></div></td></tr>)}</tbody></table></div></div>{formOpen && <ProductFormModal categories={categories} product={editProduct} modifierGroups={modifierGroups} onCreate={onCreateProduct} onUpdate={onUpdateProduct} onClose={() => setFormOpen(false)} notify={notify} loading={loading} onUploadImage={onUploadImage} token={token} onSupplierOffers={(target) => setSupplierOffersProduct(target)} />}{modifiersOpen && <ModifiersModal groups={modifierGroups} products={products} onLoad={onLoadModifierGroups} onCreate={onCreateModifierGroup} onUpdate={onUpdateModifierGroup} onDelete={onDeleteModifierGroup} onClose={() => setModifiersOpen(false)} notify={notify} />}{combosOpen && <CombosModal combos={combos} products={products} onLoad={onLoadCombos} onCreate={onCreateCombo} onUpdate={onUpdateCombo} onDelete={onDeleteCombo} onClose={() => setCombosOpen(false)} notify={notify} />}{warrantyOpen && <WarrantyClaimsModal token={token} storeId={storeId} notify={notify} baseCurrency={baseCurrency} onClose={() => setWarrantyOpen(false)} />}{batchesProduct && <BatchesModal product={batchesProduct} onLoad={onLoadBatches} onAdd={onAddBatches} onClose={() => setBatchesProduct(null)} notify={notify} />}{supplierOffersProduct && <SupplierOffersModal product={supplierOffersProduct} token={token} onClose={() => setSupplierOffersProduct(null)} notify={notify} />}{serialsProduct && <SerialsModal product={serialsProduct} token={token} storeId={storeId} onLoad={onLoadSerials} onAdd={onAddSerials} onUpdate={onUpdateSerial} onDelete={onDeleteSerial} onLoadTickets={onLoadTickets} onCreateTicket={onCreateTicket} onClose={() => setSerialsProduct(null)} notify={notify} baseCurrency={baseCurrency} />}{variantsProduct && <VariantsModal product={variantsProduct} token={token} onSave={onSetVariants} onUploadImage={onUploadVariantImage} onClose={() => setVariantsProduct(null)} notify={notify} />}{viewProduct && <Modal open onClose={() => setViewProduct(null)} title={viewProduct.name} description={`${viewProduct.sku} · ${viewProduct.category || "Uncategorized"}`} width="max-w-[480px]"><div className="flex items-start gap-4">{viewProduct.image ? <img src={viewProduct.image} alt={viewProduct.name} className="h-24 w-24 rounded-xl object-cover" /> : <ProductMark product={viewProduct} size="lg" />}<div className="min-w-0 flex-1 space-y-2 text-xs"><div className="flex justify-between"><span className="text-[#92939d]">Price</span><span className="font-extrabold">{formatCurrencyAmount(viewProduct.price, baseCurrency)}</span></div>{viewProduct.cost_price != null && <div className="flex justify-between"><span className="text-[#92939d]">Cost price</span><span className="font-extrabold">{formatCurrencyAmount(viewProduct.cost_price, baseCurrency)}</span></div>}<div className="flex justify-between"><span className="text-[#92939d]">In stock</span><span className="font-extrabold">{viewProduct.stock}</span></div><div className="flex justify-between"><span className="text-[#92939d]">Reorder point</span><span className="font-extrabold">{viewProduct.reorder_point ?? 10}</span></div><div className="flex justify-between"><span className="text-[#92939d]">Status</span><Badge tone={viewProduct.is_active === false ? "neutral" : "green"}>{viewProduct.is_active === false ? "Inactive" : "Active"}</Badge></div></div></div><dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 rounded-xl bg-[#fafafd] p-3 text-xs">{viewProduct.barcode && <div><dt className="text-[#92939d]">Barcode</dt><dd className="font-semibold text-[#4d4e57]">{viewProduct.barcode}</dd></div>}{viewProduct.brand && <div><dt className="text-[#92939d]">Brand</dt><dd className="font-semibold text-[#4d4e57]">{viewProduct.brand}</dd></div>}<div><dt className="text-[#92939d]">Unit</dt><dd className="font-semibold text-[#4d4e57]">{viewProduct.unit || "each"}</dd></div><div><dt className="text-[#92939d]">Tracks serials</dt><dd className="font-semibold text-[#4d4e57]">{viewProduct.track_serials ? "Yes" : "No"}</dd></div>{viewProduct.attributes && Object.entries(viewProduct.attributes).map(([key, value]) => <div key={key}><dt className="text-[#92939d]">{key}</dt><dd className="font-semibold text-[#4d4e57]">{String(value)}</dd></div>)}</dl>{viewProduct.description ? <p className="mt-4 rounded-xl bg-[#fafafd] p-3 text-xs leading-5 text-[#656670]">{viewProduct.description}</p> : null}<div className="mt-5 flex justify-end"><Button onClick={() => setViewProduct(null)}>Close</Button></div></Modal>}{toggleTarget && <ConfirmDialog open title={toggleTarget.activate ? `Activate ${toggleTarget.name}?` : `Deactivate ${toggleTarget.name}?`} message={toggleTarget.activate ? "The product can be sold again." : "Deactivated products are hidden from new sales and POS."} confirmLabel={toggleTarget.activate ? "Activate" : "Deactivate"} onConfirm={performToggle} onCancel={() => setToggleTarget(null)} />}{deleteTarget && <ConfirmDialog open title={`Delete ${deleteTarget.name}?`} message="This permanently deletes the product and its stock." confirmLabel="Delete product" onConfirm={performDelete} onCancel={() => setDeleteTarget(null)} />}</div>;}

function RowAction({ label, hint, onClick, children }) {
  if (hint) {
    return <span title={hint} className="inline-flex"><IconButton label={hint} disabled>{children}</IconButton></span>;
  }
  return <IconButton label={label} onClick={onClick}>{children}</IconButton>;
}

function LiveInventoryView({ inventory, onAdjust, onRestock, notify, loading, error, baseCurrency = "USD", token, storeId, onSync, stores = [], hasMore = false, loadingMore = false, onLoadMore, onTransfer, onTransferVariant }) {  const [filter, setFilter] = useState("All stock");
const [adjustProduct, setAdjustProduct] = useState(null);
const [adjustValue, setAdjustValue] = useState(0);
const [adjustVariant, setAdjustVariant] = useState("");
const [adjustReason, setAdjustReason] = useState("");
const [restockProduct, setRestockProduct] = useState(null);
const [restockQty, setRestockQty] = useState(1);
const [restockVariant, setRestockVariant] = useState("");
const [restockSerials, setRestockSerials] = useState("");
const [restockUnitCost, setRestockUnitCost] = useState("");
const [restockGrade, setRestockGrade] = useState("");
const [restockBattery, setRestockBattery] = useState("");
const [restockUnitDetails, setRestockUnitDetails] = useState({});
const [restockSupplierWarranty, setRestockSupplierWarranty] = useState("");
const [restockCustomerWarranty, setRestockCustomerWarranty] = useState("");
const [supplier, setSupplier] = useState("");
const [reference, setReference] = useState("");
const [suppliers, setSuppliers] = useState([]);
useEffect(() => { let active = true; (async () => { try { const rows = await api.suppliers(token); if (active) setSuppliers(rows); } catch { /* suppliers are optional */ } })(); return () => { active = false; }; }, [token]);
const [transferProduct, setTransferProduct] = useState(null);
const [transferTo, setTransferTo] = useState("");
const [transferQty, setTransferQty] = useState(1);
const [transferVariant, setTransferVariant] = useState("");
const [transferNote, setTransferNote] = useState("");
const [transferSerials, setTransferSerials] = useState([]);
const [transferSerialOptions, setTransferSerialOptions] = useState([]);
const [transferSerialLoading, setTransferSerialLoading] = useState(false);
useEffect(() => {
  let active = true;
  if (!transferProduct?.track_serials) {
    setTransferSerialOptions([]);
    setTransferSerials([]);
    return () => { active = false; };
  }
  (async () => {
    setTransferSerialLoading(true);
    setTransferSerials([]);
    try {
      const params = { status: "in_stock", store_id: storeId };
      if (transferVariant) params.variant_id = transferVariant;
      const rows = await api.productSerials(token, storeId, transferProduct.product_id, params);
      if (active) setTransferSerialOptions(rows);
    } catch {
      if (active) setTransferSerialOptions([]);
    } finally {
      if (active) setTransferSerialLoading(false);
    }
  })();
  return () => { active = false; };
}, [transferProduct, transferVariant, token, storeId]);
const [variantTransferProduct, setVariantTransferProduct] = useState(null);
const [variantTransferFrom, setVariantTransferFrom] = useState("");
const [variantTransferTo, setVariantTransferTo] = useState("");
const [variantTransferQty, setVariantTransferQty] = useState(1);
const [variantTransferReason, setVariantTransferReason] = useState("");
const [serialLookupOpen, setSerialLookupOpen] = useState(false);
const [stockHistoryOpen, setStockHistoryOpen] = useState(false);
  const filtered = inventory.filter((product) => filter === "All stock" || (filter === "Low stock" ? stateOf(product) !== "healthy" : stateOf(product) === "healthy"));  const saveAdjustment = async () => { const result = await onAdjust(adjustProduct.product_id, { quantity: Number(adjustValue), reason: adjustReason.trim() || "manual_adjustment", variant_id: adjustVariant || null }); if (result) { setAdjustProduct(null); setAdjustVariant(""); setAdjustReason(""); } };const saveRestock = async () => { const tracked = Boolean(restockProduct?.track_serials); const serialNumbers = tracked ? restockSerials.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean) : []; if (restockProduct?.variants?.length && !restockVariant) { notify("Choose a variant to receive into"); return; } if (tracked && serialNumbers.length !== Number(restockQty)) { notify(`Enter ${restockQty} serial number(s)`); return; } const result = await onRestock(restockProduct.product_id, { quantity: Number(restockQty), supplier: supplier.trim() || null, reference: reference.trim() || null, variant_id: restockVariant || null, serials: tracked && serialNumbers.length ? serialNumbers.map((serial_number) => ({ serial_number, condition_grade: restockGrade || null, battery_health: restockBattery !== "" ? Number(restockBattery) : null, unit_cost: (restockUnitDetails[serial_number]?.cost ?? "") !== "" ? Number(restockUnitDetails[serial_number].cost) : null, supplier_id: restockUnitDetails[serial_number]?.supplier || null })) : null, unit_cost: restockUnitCost !== "" ? Number(restockUnitCost) : null, supplier_warranty_months: tracked && restockSupplierWarranty !== "" ? Number(restockSupplierWarranty) : null, customer_warranty_months: tracked && restockCustomerWarranty !== "" ? Number(restockCustomerWarranty) : null });     if (result) { setRestockProduct(null); setRestockQty(1); setSupplier(""); setReference(""); setRestockVariant(""); setRestockSerials(""); setRestockUnitCost(""); setRestockGrade(""); setRestockBattery(""); setRestockUnitDetails({}); setRestockSupplierWarranty(""); setRestockCustomerWarranty(""); } };const saveTransfer = async () => { if (!transferProduct || !transferTo) return; const tracked = Boolean(transferProduct.track_serials); if (tracked && transferSerials.length === 0) { notify("Select the serials to transfer"); return; } const result = await onTransfer({ to_store_id: transferTo, note: transferNote.trim() || null, items: [{ product_id: transferProduct.product_id, variant_id: transferVariant || null, quantity: tracked ? transferSerials.length : Number(transferQty), serial_numbers: tracked ? transferSerials : null }] }); if (result) { setTransferProduct(null); setTransferTo(""); setTransferQty(1); setTransferVariant(""); setTransferNote(""); setTransferSerials([]); } };const saveVariantTransfer = async () => { if (!variantTransferProduct || !variantTransferFrom || !variantTransferTo || variantTransferFrom === variantTransferTo) { notify("Choose two different variants"); return; } const result = await onTransferVariant(variantTransferProduct.product_id, { from_variant_id: variantTransferFrom, to_variant_id: variantTransferTo, quantity: Number(variantTransferQty), reason: variantTransferReason.trim() || "variant_transfer" }); if (result) { setVariantTransferProduct(null); setVariantTransferFrom(""); setVariantTransferTo(""); setVariantTransferQty(1); setVariantTransferReason(""); } };const addSupplier = async () => { const name = supplier.trim(); if (!name) return; try { const created = await api.createSupplier(token, { name }); setSuppliers((current) => [...current.filter((row) => row.id !== created.id), created].sort((a, b) => a.name.localeCompare(b.name))); setSupplier(created.name); notify("Supplier added"); } catch (error) { notify(error.message || "Could not add supplier"); } };const restockStock = restockProduct?.variants?.length ? (restockProduct.variants.find((variant) => variant.variant_id === restockVariant)?.on_hand ?? 0) : restockProduct?.on_hand;const stockOf = (item) => item?.variants?.length ? item.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0), 0) : (Number(item?.on_hand) || 0);const unitPriceOf = (item, variant) => variant?.price != null ? Number(variant.price) : Number(item?.price) || 0;const unitCostOf = (item, variant) => variant?.cost_price != null ? Number(variant.cost_price) : (item?.cost_price != null ? Number(item.cost_price) : 0);const retailValueOf = (item) => item?.variants?.length ? item.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0) * unitPriceOf(item, variant), 0) : (Number(item?.on_hand) || 0) * (Number(item?.price) || 0);const costValueOf = (item) => item?.variants?.length ? item.variants.reduce((sum, variant) => sum + (Number(variant.on_hand) || 0) * unitCostOf(item, variant), 0) : (Number(item?.on_hand) || 0) * (Number(item?.cost_price) || 0);const costKnown = (item) => item?.variants?.length ? item.variants.every((variant) => variant.cost_price != null || item.cost_price != null) : item?.cost_price != null;const stateOf = (item) => { const quantity = stockOf(item); return quantity === 0 ? "out" : quantity <= (item.reorder_point || 10) ? "low" : "healthy"; };const lowStock = inventory.filter((item) => stateOf(item) !== "healthy").length;const potentialRevenue = inventory.reduce((sum, item) => sum + retailValueOf(item), 0);const stockAtCost = inventory.reduce((sum, item) => sum + costValueOf(item), 0);const potentialMargin = potentialRevenue - stockAtCost;const missingCost = inventory.filter((item) => !costKnown(item)).length;const downloadInventoryCsv = () => { const csvEscape = (value) => String(value ?? "").replaceAll(",", " "); const rows = []; rows.push("Chmaba inventory valuation"); rows.push(""); rows.push(`Currency,${baseCurrency}`); rows.push(`Products,${inventory.length}`); rows.push(`Total units,${inventory.reduce((sum, item) => sum + stockOf(item), 0)}`); rows.push(`Potential revenue,${potentialRevenue.toFixed(2)}`); rows.push(`Stock at cost,${stockAtCost.toFixed(2)}`); rows.push(`Potential margin,${potentialMargin.toFixed(2)}`); if (missingCost > 0) rows.push(`Products missing cost,${missingCost}`); rows.push(""); rows.push("Product,SKU,On hand,Reorder point,Unit price,Unit cost,Potential revenue,Potential margin,Status"); filtered.forEach((item) => rows.push([csvEscape(item.product_name), csvEscape(item.sku), stockOf(item), item.reorder_point, Number(item.price || 0).toFixed(2), item.cost_price != null ? Number(item.cost_price).toFixed(2) : "", retailValueOf(item).toFixed(2), (retailValueOf(item) - costValueOf(item)).toFixed(2), stateOf(item)].join(","))); const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = "chmaba-inventory-valuation.csv"; link.click(); URL.revokeObjectURL(link.href); notify("Inventory valuation exported as CSV"); };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Inventory health</h2><p className="mt-1 text-sm text-[#898a95]">Live stock balances for your selected store.</p></div><Button variant="outline" onClick={() => setSerialLookupOpen(true)}><Search size={15} /> Find a serial</Button><Button variant="outline" onClick={() => setStockHistoryOpen(true)}><History size={15} /> Stock history</Button><Button variant="outline" onClick={() => notify("Inventory is up to date") }><RefreshCw size={15} /> Sync inventory</Button><Button variant="outline" onClick={downloadInventoryCsv}><Download size={15} /> Export CSV</Button></div>{error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}{hasMore && <div className="mt-5 flex justify-center"><Button variant="outline" onClick={onLoadMore} disabled={loadingMore}>{loadingMore ? "Loading..." : "Load more inventory"}</Button></div>}<div className="mt-7 grid gap-3 sm:grid-cols-2 xl:grid-cols-5"><MetricCard label="Potential revenue" value={formatCurrencyAmount(potentialRevenue, baseCurrency)} change="Live" direction="up" tone="violet" icon={CircleDollarSign} detail="If stock sells at list price" /><MetricCard label="Potential margin" value={formatCurrencyAmount(potentialMargin, baseCurrency)} change="Live" direction="up" tone="lime" icon={TrendingUp} detail="Revenue less stock cost" /><MetricCard label="Stock at cost" value={formatCurrencyAmount(stockAtCost, baseCurrency)} change="Live" direction="up" tone="peach" icon={WalletCards} detail="Capital tied up in stock" /><MetricCard label="Total units" value={inventory.reduce((sum, item) => sum + stockOf(item), 0).toLocaleString()} change="Live" direction="up" tone="yellow" icon={Boxes} detail="Across active products" /><MetricCard label="Needs attention" value={lowStock} change="View items" direction="alert" tone="yellow" icon={AlertTriangle} detail="Low or out of stock" /></div>{missingCost > 0 && <p className="mt-3 text-[11px] font-semibold text-[#b18020]">Cost price is missing for {missingCost} product(s); their margin counts as zero. Add a cost price to sharpen this valuation.</p>}<BatchExpiryCard token={token} storeId={storeId} notify={notify} /><div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center"><div><h3 className="text-sm font-extrabold">Stock levels</h3><p className="mt-1 text-[11px] text-[#999aa4]">Store inventory ledger · live data</p></div><div className="flex rounded-lg bg-[#f5f5f8] p-1">{["All stock", "Low stock"].map((item) => <button key={item} onClick={() => setFilter(item)} className={`rounded-md px-3 py-1.5 text-[10px] font-bold ${filter === item ? "bg-white text-[#4d4e57] shadow-sm" : "text-[#9697a0]"}`}>{item}</button>)}</div></div><div className="app-scrollbar mt-5 overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-2 font-bold">Product</th><th className="px-4 py-3 font-bold">On hand</th><th className="px-4 py-3 font-bold">Reorder point</th><th className="px-4 py-3 font-bold">Potential revenue</th><th className="px-4 py-3 font-bold">Potential margin</th><th className="px-4 py-3 font-bold">Status</th><th className="px-4 py-3 text-right font-bold">Action</th></tr></thead><tbody>{filtered.map((product) => <tr key={product.product_id} className="border-b border-[#f2f2f5] last:border-0"><td className="py-3.5 pl-2"><div className="flex items-center gap-3">{product.image ? <img src={product.image} alt={product.product_name} className="h-8 w-8 shrink-0 rounded-lg object-cover" /> : <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#ded9fb] text-[9px] font-extrabold text-[#5144c7]">{product.product_name.slice(0, 2).toUpperCase()}</div>}<div><p className="text-xs font-bold">{product.product_name}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{product.sku}</p></div></div></td><td className="px-4 py-3.5"><div className="flex items-center gap-3"><span className={`w-8 text-xs font-extrabold ${stateOf(product) === "healthy" ? "text-[#36373f]" : "text-[#bd8624]"}`}>{stockOf(product)}</span><div className="h-1.5 w-20 overflow-hidden rounded-full bg-[#eff0f3]"><div className={`h-full rounded-full ${stateOf(product) === "healthy" ? "bg-[#8cc762]" : "bg-[#e1b350]"}`} style={{ width: `${Math.min(stockOf(product) / Math.max(product.reorder_point * 5, 1) * 100, 100)}%` }} /></div></div></td><td className="px-4 py-3.5 text-xs text-[#777883]">{product.reorder_point}</td><td className="px-4 py-3.5 text-xs font-bold">{formatCurrencyAmount(retailValueOf(product), baseCurrency)}</td><td className="px-4 py-3.5 text-xs font-bold text-[#4d7a1f]">{formatCurrencyAmount(retailValueOf(product) - costValueOf(product), baseCurrency)}</td><td className="px-4 py-3.5"><Badge tone={stateOf(product) === "healthy" ? "green" : stateOf(product) === "out" ? "red" : "yellow"} dot>{stateOf(product) === "healthy" ? "Healthy" : stateOf(product) === "out" ? "Out of stock" : "Low stock"}</Badge></td><td className="px-4 py-3.5 text-right"><div className="flex items-center justify-end gap-1.5"><RowAction label="Transfer to another store" hint={stores.length === 0 ? "Add another store to transfer" : stockOf(product) <= 0 ? "No stock to transfer" : null} onClick={() => { setTransferProduct(product); setTransferTo(stores[0].id); setTransferQty(1); setTransferVariant(product.variants?.[0]?.variant_id || ""); setTransferNote(""); setTransferSerials([]); }}><ArrowRightLeft size={15} /></RowAction><IconButton label="Receive stock" onClick={() => { setRestockProduct(product); setRestockVariant(product.variants?.[0]?.variant_id || ""); }}><Truck size={15} /></IconButton><RowAction label="Move stock between variants" hint={product.track_serials ? "Serial-tracked — use serials" : (product.variants?.length || 0) < 2 ? "Add a second variant to move stock" : null} onClick={() => { setVariantTransferProduct(product); setVariantTransferFrom(product.variants[0]?.variant_id || ""); setVariantTransferTo(product.variants[1]?.variant_id || ""); setVariantTransferQty(1); setVariantTransferReason(""); }}><Shuffle size={15} /></RowAction>{product.track_serials ? <RowAction hint="Serial-tracked: add or remove units from Serials"><Settings2 size={15} /></RowAction> : <IconButton label="Adjust stock" onClick={() => { setAdjustProduct(product); setAdjustValue(product.on_hand); setAdjustVariant(product.variants?.[0]?.variant_id || ""); setAdjustReason(""); }}><Settings2 size={15} /></IconButton>}</div></td></tr>)}</tbody></table></div></div><Modal open={Boolean(adjustProduct)} onClose={() => setAdjustProduct(null)} title="Adjust stock" description={adjustProduct ? `Update ${adjustProduct.product_name} balance.` : ""} dismissOnBackdrop={false}><div className="flex items-center gap-3 rounded-xl bg-[#f7f7fa] p-3"><div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#ded9fb] text-[10px] font-extrabold text-[#5144c7]">{adjustProduct?.product_name.slice(0, 2).toUpperCase()}</div><div><p className="text-xs font-bold">{adjustProduct?.product_name}</p><p className="mt-0.5 text-[10px] text-[#92939d]">Current stock: {adjustProduct?.on_hand} units</p></div></div>{adjustProduct?.variants?.length > 0 && <label className="mt-4 block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Variant</span><Dropdown value={adjustVariant} onChange={(v) => { setAdjustVariant(v); const match = adjustProduct.variants.find((item) => item.variant_id === v); if (match) setAdjustValue(match.on_hand); }} options={adjustProduct.variants.map((variant) => ({ value: String(variant.variant_id), label: `${variant.name} (${variant.on_hand})` }))} /></label>}<label className="mt-5 block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">New quantity</span><input type="number" min="0" value={adjustValue} onChange={(event) => setAdjustValue(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label><div className="mt-4"><Field label="Reason (optional)" value={adjustReason} onChange={(event) => setAdjustReason(event.target.value)} placeholder="e.g. correct miscount" /></div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setAdjustProduct(null)}>Cancel</Button><Button className="flex-1" onClick={saveAdjustment} disabled={loading}>{loading ? "Saving..." : "Save adjustment"} <Check size={15} /></Button></div></Modal><Modal open={Boolean(variantTransferProduct)} onClose={() => setVariantTransferProduct(null)} title="Move stock between variants" description={variantTransferProduct ? `Move units between ${variantTransferProduct.product_name} variants — the combined total stays the same.` : ""} width="max-w-[560px]" dismissOnBackdrop={false}><div className="flex items-center gap-3 rounded-xl bg-[#eef8f1] p-3"><div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#d9f0e2] text-[#2f7d4f]"><ArrowRightLeft size={16} /></div><div className="min-w-0 flex-1"><p className="text-xs font-bold">{variantTransferProduct?.product_name}</p><p className="mt-0.5 text-[10px] text-[#92939d]">The source loses units, the destination gains them.</p></div></div><div className="mt-4 grid gap-4 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">From variant</span><Dropdown value={variantTransferFrom} onChange={(v) => setVariantTransferFrom(v)} options={(variantTransferProduct?.variants || []).map((variant) => ({ value: String(variant.variant_id), label: `${variant.name} (${variant.on_hand})` }))} /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">To variant</span><Dropdown value={variantTransferTo} onChange={(v) => setVariantTransferTo(v)} options={(variantTransferProduct?.variants || []).map((variant) => ({ value: String(variant.variant_id), label: `${variant.name} (${variant.on_hand})` }))} /></label></div><div className="mt-4 grid gap-4 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Quantity</span><input type="number" min="1" value={variantTransferQty} onChange={(event) => setVariantTransferQty(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label><Field label="Reason (optional)" value={variantTransferReason} onChange={(event) => setVariantTransferReason(event.target.value)} placeholder="e.g. correct miscount" /></div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setVariantTransferProduct(null)}>Cancel</Button><Button className="flex-1" onClick={saveVariantTransfer} disabled={loading || variantTransferFrom === variantTransferTo || !(Number(variantTransferQty) > 0)}>{loading ? "Moving..." : "Move stock"} <Check size={15} /></Button></div></Modal><Modal open={Boolean(restockProduct)} onClose={() => setRestockProduct(null)} title="Receive stock" description={restockProduct ? `Restock ${restockProduct.product_name}.` : ""} width="max-w-[560px]" dismissOnBackdrop={false}><div className="flex items-center gap-3 rounded-xl bg-[#f7f7fa] p-3"><div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#eaf4ff] text-[#3579b8]"><Truck size={16} /></div><div className="min-w-0 flex-1"><p className="text-xs font-bold">{restockProduct?.product_name}</p><p className="mt-0.5 text-[10px] text-[#92939d]">Current stock: {restockStock ?? 0} units</p></div></div>{restockProduct?.variants?.length > 0 && <label className="mt-4 block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Variant</span><Dropdown value={restockVariant} onChange={(v) => setRestockVariant(v)} options={restockProduct.variants.map((variant) => ({ value: String(variant.variant_id), label: `${variant.name} (${variant.on_hand})` }))} /></label>}<div className="mt-5 space-y-4"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Quantity to receive</span><input type="number" min="1" value={restockQty} onChange={(event) => setRestockQty(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label><div className="grid gap-4 sm:grid-cols-2"><Field label="Supplier" value={supplier} onChange={(event) => setSupplier(event.target.value)} placeholder="e.g. Bean Brothers" list="chmaba-suppliers" /><Field label="Reference" value={reference} onChange={(event) => setReference(event.target.value)} placeholder="PO or invoice #" /></div><datalist id="chmaba-suppliers">{suppliers.map((row) => <option key={row.id} value={row.name} />)}</datalist>{supplier.trim() && !suppliers.some((row) => row.name.toLowerCase() === supplier.trim().toLowerCase()) && <button type="button" onClick={addSupplier} className="mt-1.5 text-xs font-semibold text-[#6957f5]">+ Add "{supplier.trim()}" as a new supplier</button>}{restockProduct?.track_serials && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Serial numbers (one per unit)</span><textarea value={restockSerials} onChange={(event) => setRestockSerials(event.target.value)} rows={3} placeholder="Scan or type one serial per unit" className="w-full rounded-xl border border-[#dfdfe8] px-3.5 py-2.5 text-sm outline-none focus:border-[#887bf3]" /></label>}{restockProduct?.track_serials && <div className="grid gap-2 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Condition grade</span><select value={restockGrade} onChange={(event) => setRestockGrade(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]"><option value="">Unassessed</option><option value="premium">Premium</option><option value="excellent">Excellent</option><option value="good">Good</option><option value="fair">Fair</option><option value="parts">Parts</option></select></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Battery health (%)</span><input value={restockBattery} onChange={(event) => setRestockBattery(event.target.value)} type="number" min="0" max="100" placeholder="e.g. 92" className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label></div>}{restockProduct?.track_serials && <div className="rounded-xl border border-[#ececf1] p-3"><p className="mb-2 text-xs font-semibold text-[#4f5059]">Per-unit cost and supplier (optional)</p>{restockSerials.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean).length === 0 ? <p className="text-[10px] text-[#92939d]">Add serial numbers above to set per-unit cost and supplier.</p> : <div className="space-y-1.5">{restockSerials.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean).map((value) => { const detail = restockUnitDetails[value] || {}; return <div key={value} className="grid grid-cols-[minmax(0,1fr)_5rem_minmax(0,1fr)] items-center gap-2"><span className="min-w-0 truncate text-[11px] font-semibold text-[#4d4e57]">{value}</span><input value={detail.cost ?? ""} onChange={(event) => setRestockUnitDetails((current) => ({ ...current, [value]: { ...current[value], cost: event.target.value } }))} type="number" min="0" step="0.01" placeholder="Cost" className="h-8 rounded-lg border border-[#dfdfe8] px-2 text-[11px] outline-none focus:border-[#887bf3]" /><select value={detail.supplier ?? ""} onChange={(event) => setRestockUnitDetails((current) => ({ ...current, [value]: { ...current[value], supplier: event.target.value } }))} className="h-8 rounded-lg border border-[#dfdfe8] px-2 text-[11px] text-[#4f5059] outline-none focus:border-[#887bf3]"><option value="">Batch supplier</option>{suppliers.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></div>; })}</div>}</div>}{restockProduct?.track_serials && <div className="grid gap-2 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Supplier warranty (months)</span><input value={restockSupplierWarranty} onChange={(event) => setRestockSupplierWarranty(event.target.value)} type="number" min="0" placeholder="e.g. 12" className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Customer warranty (months)</span><input value={restockCustomerWarranty} onChange={(event) => setRestockCustomerWarranty(event.target.value)} type="number" min="0" placeholder="Defaults to supplier" className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label></div>}<label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Unit cost (optional)</span><input value={restockUnitCost} onChange={(event) => setRestockUnitCost(event.target.value)} type="number" min="0" step="0.01" placeholder="Cost per unit" className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label></div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setRestockProduct(null)}>Cancel</Button><Button className="flex-1" onClick={saveRestock} disabled={loading || !(Number(restockQty) > 0)}>{loading ? "Saving..." : "Receive stock"} <Check size={15} /></Button></div></Modal>{serialLookupOpen && <SerialLookupModal token={token} storeId={storeId} onClose={() => setSerialLookupOpen(false)} />}{stockHistoryOpen && <StockHistoryModal token={token} storeId={storeId} inventory={inventory} onClose={() => setStockHistoryOpen(false)} />}<Modal open={Boolean(transferProduct)} onClose={() => setTransferProduct(null)} title="Transfer stock" description={transferProduct ? `Move ${transferProduct.product_name} to another store.` : ""} width="max-w-[560px]" dismissOnBackdrop={false}><div className="flex items-center gap-3 rounded-xl bg-[#f7f7fa] p-3"><div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#efe9ff] text-[#6957f5]"><ArrowRightLeft size={16} /></div><div className="min-w-0 flex-1"><p className="text-xs font-bold">{transferProduct?.product_name}</p><p className="mt-0.5 text-[10px] text-[#92939d]">Current stock: {transferProduct?.on_hand} units</p></div></div><div className="mt-5 space-y-4">{transferProduct?.variants?.length > 0 && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Variant</span><Dropdown value={transferVariant} onChange={setTransferVariant} options={transferProduct.variants.map((variant) => ({ value: String(variant.variant_id), label: `${variant.name} (${variant.on_hand})` }))} /></label>}<label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Destination store</span><Dropdown value={transferTo} onChange={setTransferTo} options={stores.map((store) => ({ value: store.id, label: store.name }))} /></label>{transferProduct?.track_serials ? <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Serials to move ({transferSerials.length} selected)</span><div className="app-scrollbar max-h-44 overflow-y-auto rounded-xl border border-[#dfdfe8] p-1.5">{transferSerialLoading ? <p className="px-2 py-2 text-[11px] text-[#92939d]">Loading serials...</p> : transferSerialOptions.length === 0 ? <p className="px-2 py-2 text-[11px] text-[#92939d]">No in-stock serials for this selection at this store.</p> : transferSerialOptions.map((serial) => { const checked = transferSerials.includes(serial.serial_number); return <label key={serial.id} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-[#f7f7fa]"><input type="checkbox" checked={checked} onChange={() => setTransferSerials((current) => checked ? current.filter((value) => value !== serial.serial_number) : [...current, serial.serial_number])} /><span className="font-semibold text-[#4d4e57]">{serial.serial_number}</span>{serial.imei ? <span className="text-[#92939d]">· {serial.imei}</span> : null}</label>; })}</div></label> : <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Quantity to transfer</span><input type="number" min="1" max={(transferVariant ? transferProduct?.variants?.find((variant) => variant.variant_id === transferVariant)?.on_hand : transferProduct?.on_hand) || 1} value={transferQty} onChange={(event) => setTransferQty(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label>}<label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Note (optional)</span><input value={transferNote} onChange={(event) => setTransferNote(event.target.value)} placeholder="e.g. rebalance the other branch" className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" /></label></div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setTransferProduct(null)}>Cancel</Button><Button className="flex-1" onClick={saveTransfer} disabled={loading || !transferTo || (transferProduct?.track_serials ? transferSerials.length === 0 : !(Number(transferQty) > 0))}>{loading ? "Saving..." : "Transfer stock"} <ArrowRightLeft size={14} /></Button></div></Modal></div>;}

function LiveCategoriesView({ token, notify }) {  const [categories, setCategories] = useState([]);
const [modal, setModal] = useState({ open: false, category: null });
const [deleteTarget, setDeleteTarget] = useState(null);
const [toggleTarget, setToggleTarget] = useState(null);  const load = async () => { try { setCategories(await api.categories(token)); } catch { /* ignore */ } };  useEffect(() => { load(); }, [token]);  const parents = categories.filter((category) => !category.parent_id);  const childrenOf = (parentId) => categories.filter((category) => category.parent_id === parentId);  const parentName = (parentId) => categories.find((category) => category.id === parentId)?.name || "—";  const performDelete = async () => { const target = deleteTarget; setDeleteTarget(null); try { await api.deleteCategory(token, target.id); notify("Category deleted"); await load(); } catch (error) { notify(error.message || "Could not delete category"); } };const performToggle = async () => { const item = toggleTarget; if (!item) return; setToggleTarget(null); try { await api.updateCategory(token, item.id, { is_active: item.activate }); notify(item.activate ? "Category activated" : "Category deactivated"); await load(); } catch (error) { notify(error.message || "Could not update category"); } };const allRows = [...parents.map((parent) => ({ ...parent, kind: "Category" })), ...categories.filter((category) => category.parent_id).map((child) => ({ ...child, kind: "Subcategory" }))];  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Categories</h2><p className="mt-1 text-sm text-[#898a95]">Organize products into categories and subcategories.</p></div><Button onClick={() => setModal({ open: true, category: null })}><Plus size={16} /> Add category</Button></div><div className="mt-7 grid gap-3 sm:grid-cols-3"><SmallStat label="Categories" value={categories.length} detail="Total categories & subcategories" icon={Tag} tone="violet" /><SmallStat label="Top-level" value={parents.length} detail="Main categories" icon={Grid2X2} tone="green" /><SmallStat label="Subcategories" value={categories.filter((category) => category.parent_id).length} detail="Under a parent" icon={List} tone="yellow" /></div><div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="app-scrollbar overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-2 font-bold">Name</th><th className="px-4 py-3 font-bold">Type</th><th className="px-4 py-3 font-bold">Parent</th><th className="px-4 py-3 font-bold">Subcategories</th><th className="px-4 py-3 font-bold">Status</th><th className="w-32 px-2 py-3 text-right font-bold">Actions</th></tr></thead><tbody>{allRows.length === 0 ? <tr><td colSpan="6" className="py-14 text-center text-sm text-[#92939d]">No categories yet. Add your first above.</td></tr> : allRows.map((category) => <tr key={category.id} className={`border-b border-[#f2f2f5] last:border-0 ${category.is_active === false ? "opacity-60" : ""}`}><td className="py-3.5 pl-2 text-xs font-extrabold text-[#34353d]">{category.name}</td><td className="px-4 py-3.5"><Badge tone={category.kind === "Category" ? "violet" : "blue"}>{category.kind}</Badge></td><td className="px-4 py-3.5 text-xs text-[#777883]">{category.kind === "Subcategory" ? parentName(category.parent_id) : "—"}</td><td className="px-4 py-3.5 text-xs text-[#777883]">{category.kind === "Category" ? childrenOf(category.id).length : "—"}</td><td className="px-4 py-3.5"><Badge tone={category.is_active === false ? "neutral" : "green"}>{category.is_active === false ? "Inactive" : "Active"}</Badge></td><td className="px-2 py-3.5"><div className="flex items-center justify-end gap-1"><IconButton label={category.is_active === false ? "Activate" : "Deactivate"} onClick={() => setToggleTarget({ id: category.id, name: category.name, activate: category.is_active === false })}>{category.is_active === false ? <ToggleLeft size={15} /> : <ToggleRight size={15} />}</IconButton><IconButton label="Rename category" onClick={() => setModal({ open: true, category })}><Edit3 size={15} /></IconButton><IconButton label="Delete category" onClick={() => setDeleteTarget(category)}><Trash2 size={15} /></IconButton></div></td></tr>)}</tbody></table></div></div>{modal.open && <CategoryFormModal token={token} category={modal.category} parentOptions={parents} onClose={() => setModal({ open: false, category: null })} onSaved={async () => { setModal({ open: false, category: null }); await load(); }} notify={notify} />}{toggleTarget && <ConfirmDialog open title={toggleTarget.activate ? `Activate ${toggleTarget.name}?` : `Deactivate ${toggleTarget.name}?`} message={toggleTarget.activate ? "This category can be used on products again." : "Deactivated categories stay for history but can't be assigned to new products."} confirmLabel={toggleTarget.activate ? "Activate" : "Deactivate"} onConfirm={performToggle} onCancel={() => setToggleTarget(null)} />}{deleteTarget && <ConfirmDialog open title={`Delete ${deleteTarget.name}?`} message="Products in this category become uncategorized, and subcategories become top-level." confirmLabel="Delete category" onConfirm={performDelete} onCancel={() => setDeleteTarget(null)} />}</div>;}

function CategoryFormModal({ token, category, parentOptions, onClose, onSaved, notify }) {  const [name, setName] = useState(category?.name || "");
const [parentId, setParentId] = useState(category?.parent_id || "");
const [busy, setBusy] = useState(false);
const [error, setError] = useState("");  const submit = async () => { if (!name.trim()) return; setBusy(true); setError(""); try { if (category) { await api.updateCategory(token, category.id, { name: name.trim() }); notify("Category updated"); } else { await api.createCategory(token, { name: name.trim(), parent_id: parentId || null }); notify("Category added"); } onSaved(); } catch (requestError) { setError(requestError.message || "Could not save category"); } finally { setBusy(false); } };  return <Modal open onClose={onClose} title={category ? "Rename category" : "Add category"} description={category ? "Give this category a new name." : "Create a top-level or sub-category."} width="max-w-[520px]" dismissOnBackdrop={false}><div className="space-y-3"><Field label="Name" required value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Coffee" />{!category && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Parent category (optional)</span><Dropdown value={parentId} onChange={(v) => setParentId(v)} options={[{ value: "", label: "Top-level" }, ...parentOptions.map((parent) => ({ value: String(parent.id), label: parent.name }))]} /></label>}{error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}</div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || !name.trim()}>{busy ? "Saving..." : category ? "Save changes" : "Add category"} <Check size={15} /></Button></div></Modal>;}

function VariantsModal({ product, token, onSave, onUploadImage, onClose, notify }) {
  const existing = Array.isArray(product?.variants) ? product.variants : [];
  const [suggestions, setSuggestions] = useState({ keys: [], values: {}, variant_names: [], variant_skus: [] });
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const found = await api.attributeSuggestions(token);
        if (active) setSuggestions({ keys: found?.keys || [], values: found?.values || {}, variant_names: found?.variant_names || [], variant_skus: found?.variant_skus || [] });
      } catch { /* suggestions are optional */ }
    })();
    return () => { active = false; };
  }, [token]);
  const allAttrValues = [...new Set(Object.values(suggestions.values).flat())].sort();
  const attrsToRows = (attributes) => {
    const raw = attributes && typeof attributes === "object" ? attributes : {};
    return Object.entries(raw).map(([key, value]) => ({ key, value: value == null ? "" : String(value) }));
  };
  const [rows, setRows] = useState(() => existing.map((variant) => ({
    id: variant.id,
    sku: variant.sku,
    skuTouched: Boolean(variant.sku),
    name: variant.name,
    image: variant.image || "",
    imageFile: null,
    price: variant.price != null ? String(variant.price) : "",
    costPrice: variant.cost_price != null ? String(variant.cost_price) : "",
    barcode: variant.barcode || "",
    openingStock: "",
    reorderPoint: variant.reorder_point != null ? String(variant.reorder_point) : "10",
    attributes: attrsToRows(variant.attributes),
    isNew: false,
  })));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [libraryRow, setLibraryRow] = useState(null);
  const baseSku = product?.sku || product?.name || "";
  const update = (index, patch) => setRows(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  // Mirror the product form: derive the SKU from the name until the cashier
  // edits the SKU by hand, so existing or entered codes are never clobbered.
  const updateName = (index, value) => setRows(rows.map((row, i) => {
    if (i !== index) return row;
    const next = { ...row, name: value };
    if (!row.skuTouched) next.sku = suggestVariantSku(baseSku, value);
    return next;
  }));
  const add = () => setRows([...rows, { sku: "", skuTouched: false, name: "", image: "", imageFile: null, price: "", costPrice: "", barcode: "", openingStock: "", reorderPoint: "10", attributes: [], isNew: true }]);
  const remove = (index) => setRows(rows.filter((_, i) => i !== index));
  const readImage = (index, file) => { if (!file) return; const reader = new FileReader(); reader.onload = () => update(index, { image: String(reader.result), imageFile: file }); reader.readAsDataURL(file); };
  const updateAttribute = (rowIndex, attrIndex, patch) => setRows(rows.map((row, i) => (i === rowIndex ? { ...row, attributes: row.attributes.map((attr, j) => (j === attrIndex ? { ...attr, ...patch } : attr)) } : row)));
  const addAttribute = (rowIndex) => setRows(rows.map((row, i) => (i === rowIndex ? { ...row, attributes: [...row.attributes, { key: "", value: "" }] } : row)));
  const removeAttribute = (rowIndex, attrIndex) => setRows(rows.map((row, i) => (i === rowIndex ? { ...row, attributes: row.attributes.filter((_, j) => j !== attrIndex) } : row)));
  // Two variants with the same name and attributes are almost always the same
  // sellable item entered twice (for example to record a second supplier).
  // Warn, but let the save through: the operator may have a real reason.
  const duplicateWarnings = (() => {
    const groups = {};
    rows.forEach((row, index) => {
      const attributes = (row.attributes || [])
        .map((attr) => `${(attr.key || "").trim().toLowerCase()}=${(attr.value || "").trim().toLowerCase()}`)
        .filter((pair) => pair !== "=")
        .sort()
        .join("|");
      const name = (row.name || "").trim().toLowerCase();
      if (!attributes && !name) return;
      const key = `${name}::${attributes}`;
      (groups[key] = groups[key] || []).push(index + 1);
    });
    return Object.values(groups).filter((indexes) => indexes.length > 1);
  })();
  const submit = async () => {
    setBusy(true);
    setError("");
    const variants = rows.map((row) => {
      const attributes = row.attributes.reduce((acc, attr) => {
        const key = attr.key.trim();
        if (key) acc[key] = attr.value;
        return acc;
      }, {});
      return {
        id: row.id,
        sku: row.sku.trim(),
        name: row.name.trim(),
        image: (Boolean(row.imageFile) || String(row.image || "").startsWith("data:")) ? null : (row.image || null),
        barcode: row.barcode.trim() || null,
        price: row.price === "" ? null : Number(row.price),
        cost_price: row.costPrice === "" ? null : Number(row.costPrice),
        attributes: Object.keys(attributes).length ? attributes : null,
        opening_stock: product?.track_serials ? 0 : (Number(row.openingStock) || 0),
        reorder_point: Number(row.reorderPoint) || 10,
      };
    });
    if (variants.some((variant) => !variant.sku || !variant.name)) {
      setError("Each variant needs a SKU and a name");
      setBusy(false);
      return;
    }
    const seenSkus = new Set();
    const duplicateSku = variants.find((variant) => {
      if (seenSkus.has(variant.sku)) return true;
      seenSkus.add(variant.sku);
      return false;
    });
    if (duplicateSku) {
      setError(`Duplicate variant SKU: ${duplicateSku.sku}`);
      setBusy(false);
      return;
    }
    try {
      const saved = await onSave?.(product.id, { variants });
      if (saved) {
        // Local files upload after save, once each variant has an id.
        for (const row of rows.filter((item) => item.imageFile)) {
          const variantId = row.id || saved.variants?.find((item) => item.sku === row.sku.trim())?.id;
          if (variantId) await onUploadImage?.(product.id, variantId, row.imageFile);
        }
        onClose();
      }
    } catch (requestError) {
      setError(requestError.message || "Could not save variants");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title={`Variants · ${product.name}`} description="Sell one product in several combinations (e.g. color or storage), each with its own stock." width="max-w-[820px]" dismissOnBackdrop={false}><div className="space-y-3">
    {rows.length === 0 ? <p className="text-xs text-[#92939d]">No variants yet. Add one below.</p> : rows.map((row, index) => <div key={index} className="rounded-xl border border-[#e9e9ef] p-3">
      <div className="flex items-center justify-between"><span className="text-[11px] font-bold text-[#4f5059]">Variant {index + 1}</span><IconButton label="Remove variant" onClick={() => remove(index)}><Trash2 size={15} /></IconButton></div>
      <div className="mt-2 flex items-center gap-3 rounded-lg border border-[#ececf2] p-2">
        {row.image ? <img src={row.image} alt="" className="h-10 w-10 rounded-lg object-cover" /> : product?.image ? <img src={product.image} alt="" className="h-10 w-10 rounded-lg object-cover opacity-50" /> : <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-[#fafafd] text-[#a1a2ab]"><Package size={15} /></span>}
        <label className="text-[11px] font-semibold text-[#6957f5]"><input type="file" accept="image/*" className="hidden" onChange={(event) => readImage(index, event.target.files?.[0])} /><span className="cursor-pointer">{row.image ? "Replace image" : "Add image"}</span></label><button type="button" onClick={() => setLibraryRow((current) => (current === index ? null : index))} className="text-[11px] font-semibold text-[#6957f5]">{libraryRow === index ? "Hide" : "Choose"}</button>
        {!row.image && product?.image && <span className="text-[10px] text-[#92939d]">Uses product image</span>}
        {row.image && <IconButton label="Remove variant image" onClick={() => update(index, { image: "", imageFile: null })}><Trash2 size={13} /></IconButton>}
      </div>
      {libraryRow === index && <div className="mt-2 rounded-lg border border-[#e9e9ef] p-3"><MediaLibraryGrid token={token} notify={notify} maxHeightClass="max-h-[220px]" onPick={(url) => { setRows((current) => current.map((item, i) => (i === index ? { ...item, image: url, imageFile: null } : item))); setLibraryRow(null); }} /></div>}
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <input value={row.name} onChange={(event) => updateName(index, event.target.value)} placeholder="Name (e.g. 256GB · Midnight)" list="chmaba-variant-names" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
        <input value={row.sku} onChange={(event) => update(index, { sku: event.target.value, skuTouched: true })} placeholder="SKU" list="chmaba-variant-skus" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        <input value={row.price} onChange={(event) => update(index, { price: event.target.value })} placeholder="Price override" type="number" min="0" step="0.01" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
        <input value={row.costPrice} onChange={(event) => update(index, { costPrice: event.target.value })} placeholder="Cost price" type="number" min="0" step="0.01" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
        <input value={row.reorderPoint} onChange={(event) => update(index, { reorderPoint: event.target.value })} placeholder="Reorder point" type="number" min="0" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
      </div>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <input value={row.barcode} onChange={(event) => update(index, { barcode: event.target.value })} placeholder="Barcode" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />
        {!row.isNew ? <div className="flex h-10 items-center rounded-lg bg-[#fafafd] px-3 text-[11px] text-[#92939d]">In stock: {product?.variants?.find((item) => item.id === row.id)?.on_hand ?? 0}</div> : product?.track_serials ? <div className="flex h-10 items-center rounded-lg bg-[#fafafd] px-3 text-[11px] text-[#92939d]">Starts at 0 — add serials via Receive stock</div> : <input value={row.openingStock} onChange={(event) => update(index, { openingStock: event.target.value })} placeholder="Opening stock" type="number" min="0" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" />}
      </div>
      <div className="mt-2 rounded-lg bg-[#fafafd] p-2">
        <div className="flex items-center justify-between"><span className="text-[10px] font-bold text-[#4f5059]">Attributes (e.g. Color, Storage, RAM)</span><button type="button" onClick={() => addAttribute(index)} className="text-[10px] font-semibold text-[#6957f5]">+ Add</button></div>
        {row.attributes.length === 0 ? <p className="mt-1 text-[10px] text-[#92939d]">Optional labeled details, shown separately on receipts.</p> : <div className="mt-1 space-y-1">{row.attributes.map((attr, attrIndex) => <div key={attrIndex} className="flex items-center gap-1">
          <input value={attr.key} onChange={(event) => updateAttribute(index, attrIndex, { key: event.target.value })} placeholder="Key" list="chmaba-vattr-keys" className="h-8 min-w-0 flex-1 rounded-md border border-[#e7e7ed] px-2 text-[11px] outline-none focus:border-[#887bf3]" />
          <input value={attr.value} onChange={(event) => updateAttribute(index, attrIndex, { value: event.target.value })} placeholder="Value" list={`chmaba-vattr-${index}`} className="h-8 min-w-0 flex-1 rounded-md border border-[#e7e7ed] px-2 text-[11px] outline-none focus:border-[#887bf3]" />
          <IconButton label="Remove attribute" onClick={() => removeAttribute(index, attrIndex)}><Trash2 size={13} /></IconButton>
        </div>)}</div>}
      </div>
    </div>)}
    <button type="button" onClick={add} className="text-xs font-semibold text-[#6957f5]">+ Add variant</button>
    {duplicateWarnings.length > 0 && <p className="flex items-start gap-2 rounded-xl border border-[#f0d9a8] bg-[#fffaf0] px-3 py-2 text-xs text-[#9e7628]"><AlertTriangle size={14} className="mt-0.5 shrink-0" /><span>Variant{duplicateWarnings.flat().length === 1 ? "" : "s"} {duplicateWarnings.map((group) => group.join(" & ")).join(", ")} share the same name and attributes. If they differ only by supplier or cost, keep one variant and set supplier offers instead.</span></p>}
    {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
  </div><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy}>{busy ? "Saving..." : "Save variants"} <Check size={15} /></Button></div><datalist id="chmaba-variant-names">{suggestions.variant_names.map((name) => <option key={name} value={name} />)}</datalist><datalist id="chmaba-variant-skus">{suggestions.variant_skus.map((sku) => <option key={sku} value={sku} />)}</datalist><datalist id="chmaba-vattr-keys">{suggestions.keys.map((key) => <option key={key} value={key} />)}</datalist>{rows.map((row, index) => <datalist key={`vdl-${index}`} id={`chmaba-vattr-${index}`}>{allAttrValues.map((value) => <option key={value} value={value} />)}</datalist>)}</Modal>;
}

const SERIAL_GRADE_OPTIONS = [
  { value: "", label: "Unassessed" },
  { value: "premium", label: "Premium" },
  { value: "excellent", label: "Excellent" },
  { value: "good", label: "Good" },
  { value: "fair", label: "Fair" },
  { value: "parts", label: "Parts" },
];

function SerialsModal({ product, token, storeId, onLoad, onAdd, onUpdate, onDelete, onLoadTickets, onCreateTicket, onClose, notify, baseCurrency = "USD" }) {
  const variants = Array.isArray(product?.variants) ? product.variants : [];
  const [serials, setSerials] = useState([]);
  const [text, setText] = useState("");
  const [variantId, setVariantId] = useState("");
  const [warranty, setWarranty] = useState("");
  const [customerWarranty, setCustomerWarranty] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conditionEdit, setConditionEdit] = useState(null);
  const [gradeDraft, setGradeDraft] = useState("");
  const [batteryDraft, setBatteryDraft] = useState("");
  const [photoBusy, setPhotoBusy] = useState(null);
  const [serialEdit, setSerialEdit] = useState(null);
  const [serialDraft, setSerialDraft] = useState("");
  const [costEdit, setCostEdit] = useState(null);
  const [costDraft, setCostDraft] = useState("");
  const [variantEdit, setVariantEdit] = useState(null);
  const [variantDraft, setVariantDraft] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      const rows = await onLoad?.(product.id);
      if (active) { setSerials(Array.isArray(rows) ? rows : []); setLoading(false); }
    })();
    return () => { active = false; };
  }, [product.id]);
  const add = async () => {
    const numbers = text.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean);
    if (numbers.length === 0) return;
    // Stock for a product sold in variants is kept per variant, so a unit with no
    // variant is counted nowhere and the stock figure would not move. Ask for the
    // variant up front instead of creating a unit that silently misses the shelf.
    if (variants.length > 0 && !variantId) {
      setError("Choose a variant first: this product keeps its stock per variant.");
      return;
    }
    setBusy(true);
    setError("");
    const supplierWarrantyMonths = warranty === "" ? null : Number(warranty);
    const customerWarrantyMonths = customerWarranty === "" ? null : Number(customerWarranty);
    try {
      const created = await onAdd?.(product.id, { serials: numbers.map((serial_number) => ({ serial_number, variant_id: variantId || null, supplier_warranty_months: supplierWarrantyMonths, customer_warranty_months: customerWarrantyMonths })) });
      if (created) { setSerials((current) => [...created, ...current]); setText(""); notify(`${created.length} serial(s) added`); }
    } catch (requestError) {
      setError(requestError.message || "Could not add serials");
    } finally {
      setBusy(false);
    }
  };
  const variantName = (id) => variants.find((variant) => variant.id === id)?.name;
  const startCondition = (serial) => { setConditionEdit(serial.id); setGradeDraft(serial.condition_grade || ""); setBatteryDraft(serial.battery_health ?? ""); };
  const uploadPhoto = async (serial, file) => { setPhotoBusy(serial.id); setError(""); try { const photos = await api.uploadSerialPhoto(token, storeId, serial.id, file); setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, photos } : row))); } catch (requestError) { setError(requestError.message || "Could not upload photo"); } finally { setPhotoBusy(null); } };
  const removePhoto = async (serial, photoId) => { setError(""); try { await api.deleteSerialPhoto(token, storeId, photoId); setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, photos: (row.photos || []).filter((photo) => photo.id !== photoId) } : row))); } catch (requestError) { setError(requestError.message || "Could not remove photo"); } };
  const saveCondition = async (serial) => { setBusy(true); setError(""); try { const updated = await onUpdate?.(serial.id, { condition_grade: gradeDraft || null, battery_health: batteryDraft === "" ? null : Number(batteryDraft) }); if (updated) setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, ...updated } : row))); setConditionEdit(null); notify?.("Condition updated"); } catch (requestError) { setError(requestError.message || "Could not update condition"); } finally { setBusy(false); } };
  const [openTickets, setOpenTickets] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [repairOrders, setRepairOrders] = useState([]);
  const [claims, setClaims] = useState([]);
  const [ticketsLoading, setTicketsLoading] = useState(false);
  const [ticketForm, setTicketForm] = useState({ summary: "" });
  const changeStatus = async (serial, status) => { if (!status || status === serial.status) return; setBusy(true); setError(""); try { const updated = await onUpdate?.(serial.id, { status }); if (updated) setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, ...updated } : row))); } catch (requestError) { setError(requestError.message || "Could not update serial"); } finally { setBusy(false); } };
  const startSerial = (serial) => { setSerialEdit(serial.id); setSerialDraft(serial.serial_number); };
  const saveSerial = async (serial) => { const next = serialDraft.trim(); if (!next || next === serial.serial_number) { setSerialEdit(null); return; } setBusy(true); setError(""); try { const updated = await onUpdate?.(serial.id, { serial_number: next }); if (updated) { setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, ...updated } : row))); setSerialEdit(null); notify?.("Serial number updated"); } } catch (requestError) { setError(requestError.message || "Could not update serial number"); } finally { setBusy(false); } };
  // The receipt cost is this unit's cost basis on its sale, so a mistyped figure
  // has to be editable per unit even when the batch was received in one go.
  const startCost = (serial) => { setCostEdit(serial.id); setCostDraft(serial.cost_price != null ? String(serial.cost_price) : ""); };
  const saveCost = async (serial) => {
    const value = costDraft.trim();
    if (value === "" || Number.isNaN(Number(value)) || Number(value) < 0) { setError("Enter a valid unit cost"); return; }
    setBusy(true);
    setError("");
    try {
      const updated = await onUpdate?.(serial.id, { cost_price: Number(value) });
      if (updated) { setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, ...updated } : row))); setCostEdit(null); notify?.("Unit cost updated"); }
    } catch (requestError) {
      setError(requestError.message || "Could not update unit cost");
    } finally {
      setBusy(false);
    }
  };
  const startVariant = (serial) => { setVariantEdit(serial.id); setVariantDraft(serial.variant_id || ""); };
  const saveVariant = async (serial) => { const next = variantDraft || null; if (next === (serial.variant_id || null)) { setVariantEdit(null); return; } setBusy(true); setError(""); try { const updated = await onUpdate?.(serial.id, { variant_id: next }); if (updated) { setSerials((current) => current.map((row) => (row.id === serial.id ? { ...row, ...updated } : row))); setVariantEdit(null); notify?.("Variant updated"); } } catch (requestError) { setError(requestError.message || "Could not update variant"); } finally { setBusy(false); } };
  const removeSerial = async (serial) => { if (!onDelete) return; setBusy(true); setError(""); try { const ok = await onDelete(serial.id); if (ok !== false) setSerials((current) => current.filter((row) => row.id !== serial.id)); } catch (requestError) { setError(requestError.message || "Could not remove serial"); } finally { setBusy(false); } };
  const viewTickets = async (serial) => { if (openTickets === serial.id) { setOpenTickets(null); return; } setOpenTickets(serial.id); setTicketsLoading(true); setRepairOrders([]); setClaims([]); try { const detail = await api.serialDetail(token, serial.id); setTickets(detail.service_tickets || []); setRepairOrders(detail.repair_orders || []); setClaims(detail.warranty_claims || []); } catch { setTickets([]); setRepairOrders([]); setClaims([]); } finally { setTicketsLoading(false); } };
  const addTicket = async (serial) => { const summary = ticketForm.summary.trim(); if (!summary) return; setBusy(true); try { const created = await onCreateTicket?.(serial.id, { ticket_type: "repair", summary }); if (created) { setTickets((current) => [created, ...current]); setTicketForm({ summary: "" }); } } catch (requestError) { setError(requestError.message || "Could not create ticket"); } finally { setBusy(false); } };
  return <Modal open onClose={onClose} title={`Serials · ${product.name}`} description="Track individual units by serial number or IMEI." width="max-w-[520px]" dismissOnBackdrop={false}><div className="space-y-3">
    <div className="flex items-center gap-3 rounded-xl bg-[#f7f7fa] px-3 py-2 text-[11px]"><span className="font-bold text-[#2f7d4f]">{serials.filter((row) => row.status === "in_stock").length} in stock</span><span className="text-[#92939d]">{serials.filter((row) => row.status === "sold").length} sold</span><span className="ml-auto text-[#92939d]">Counted from these units</span></div>
    {variants.length > 0 && <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Variant (color / storage)</span><Dropdown value={variantId} onChange={setVariantId} placeholder="Select variant" options={variants.map((variant) => ({ value: String(variant.id), label: variant.name }))} /><span className="mt-1 block text-[10px] text-[#92939d]">Stock is counted per variant, so each unit needs one.</span></label>}
    <div className="grid gap-2 sm:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Supplier warranty months</span><input value={warranty} onChange={(event) => setWarranty(event.target.value)} type="number" min="0" placeholder="e.g. 12" className="h-10 w-full rounded-xl border border-[#dfdfe8] px-3 text-sm outline-none focus:border-[#887bf3]" /><span className="mt-1 block text-[10px] text-[#92939d]">From the supplier, counted from receipt.</span></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Customer warranty months</span><input value={customerWarranty} onChange={(event) => setCustomerWarranty(event.target.value)} type="number" min="0" placeholder="Defaults to supplier" className="h-10 w-full rounded-xl border border-[#dfdfe8] px-3 text-sm outline-none focus:border-[#887bf3]" /><span className="mt-1 block text-[10px] text-[#92939d]">Promised to the buyer, starts at sale.</span></label></div>
    <textarea value={text} onChange={(event) => setText(event.target.value)} rows={3} placeholder="One serial or IMEI per line" className="w-full rounded-xl border border-[#dfdfe8] px-3.5 py-2.5 text-sm outline-none focus:border-[#887bf3]" />
    <div className="flex justify-end"><Button onClick={add} disabled={busy || !text.trim()}>{busy ? "Adding..." : "Add serials"} <Check size={15} /></Button></div>
    {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="rounded-xl border border-[#ececf1] p-3">
      <p className="mb-2 text-xs font-semibold text-[#4f5059]">Condition (grade and battery)</p>
      {serials.length === 0 ? <p className="text-[10px] text-[#92939d]">Add a unit to grade it.</p> : <div className="space-y-1">{serials.map((serial) => (
        <div key={`cond-${serial.id}`} className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="min-w-0 flex-1 truncate font-semibold text-[#4d4e57]">{serial.serial_number}</span>
          {conditionEdit === serial.id ? <><Dropdown value={gradeDraft} onChange={setGradeDraft} triggerClass="h-7 rounded-lg border border-[#e1e1e8] bg-white px-2 text-[10px] font-bold text-[#292a31]" options={SERIAL_GRADE_OPTIONS} /><input value={batteryDraft} onChange={(event) => setBatteryDraft(event.target.value)} type="number" min="0" max="100" placeholder="Battery %" className="h-7 w-20 rounded-lg border border-[#dfdfe8] px-2 text-[10px] outline-none focus:border-[#887bf3]" /><button type="button" onClick={() => saveCondition(serial)} disabled={busy} className="rounded-md px-2 py-1 text-[10px] font-bold text-[#2f7d4f] hover:bg-[#eafaf0]">Save</button><button type="button" onClick={() => setConditionEdit(null)} className="rounded-md px-2 py-1 text-[10px] font-bold text-[#92939d] hover:bg-[#f4f4f7]">Cancel</button></> : <><span className="text-[10px] font-semibold text-[#9e7628]">{serial.condition_grade || "unassessed"}</span>{serial.battery_health != null && <span className="text-[10px] text-[#92939d]">{serial.battery_health}%</span>}<button type="button" onClick={() => startCondition(serial)} className="rounded-md px-2 py-1 text-[10px] font-bold text-[#6957f5] hover:bg-[#f0eefe]">Grade</button></>}
        </div>
      ))}</div>}
    </div>
    <div className="rounded-xl border border-[#ececf1] p-3">
      <p className="mb-2 text-xs font-semibold text-[#4f5059]">Photos (this exact unit)</p>
      {serials.length === 0 ? <p className="text-[10px] text-[#92939d]">Add a unit to attach photos.</p> : <div className="space-y-2">{serials.map((serial) => (
        <div key={`photos-${serial.id}`} className="rounded-lg bg-[#fafafd] p-2">
          <div className="flex items-center justify-between gap-2">
            <span className="min-w-0 truncate text-[11px] font-semibold text-[#4d4e57]">{serial.serial_number}</span>
            <label className="cursor-pointer rounded-md px-2 py-1 text-[10px] font-bold text-[#6957f5] hover:bg-[#f0eefe]">{photoBusy === serial.id ? "Uploading..." : "Add photo"}<input type="file" accept="image/*" className="hidden" onChange={(event) => { const file = event.target.files?.[0]; event.target.value = ""; if (file) uploadPhoto(serial, file); }} /></label>
          </div>
          {(serial.photos || []).length > 0 && <div className="mt-1.5 flex flex-wrap gap-1.5">{(serial.photos || []).map((photo) => (
            <div key={photo.id} className="group relative">
              <img src={photo.url} alt={serial.serial_number} className="h-14 w-14 rounded-md border border-[#e7e7ed] object-cover" />
              <button type="button" onClick={() => removePhoto(serial, photo.id)} className="absolute -right-1.5 -top-1.5 hidden rounded-full bg-[#c2564b] px-1.5 text-[9px] font-bold text-white group-hover:block">x</button>
            </div>
          ))}</div>}
        </div>
      ))}</div>}
    </div>
    <div className="max-h-72 space-y-1 overflow-y-auto">{loading ? <p className="text-xs text-[#92939d]">Loading...</p> : serials.length === 0 ? <p className="text-xs text-[#92939d]">No serials tracked yet.</p> : serials.map((serial) => <div key={serial.id} className="rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><div className="flex items-center justify-between gap-2"><span className="min-w-0">{serialEdit === serial.id ? <span className="inline-flex items-center gap-1"><input value={serialDraft} onChange={(event) => setSerialDraft(event.target.value)} autoFocus className="h-6 w-36 rounded-md border border-[#dfdfe8] px-1.5 text-[11px] outline-none focus:border-[#887bf3]" /><button type="button" onClick={() => saveSerial(serial)} disabled={busy} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#2f7d4f] hover:bg-[#eafaf0]">Save</button><button type="button" onClick={() => setSerialEdit(null)} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#92939d] hover:bg-[#f4f4f7]">Cancel</button></span> : serial.status === "in_stock" ? <button type="button" onClick={() => startSerial(serial)} title="Update serial number" className="group inline-flex min-w-0 items-center gap-1 font-semibold text-[#4d4e57] transition hover:text-[#6957f5]"><span className="truncate border-b border-dashed border-transparent group-hover:border-[#6957f5]">{serial.serial_number}</span><Edit3 size={11} className="shrink-0 text-[#aaabb4] transition group-hover:text-[#6957f5]" /></button> : <span className="font-semibold text-[#4d4e57]">{serial.serial_number}</span>}{serial.status === "in_stock" && variants.length > 0 ? (variantEdit === serial.id ? <span className="ml-2 inline-flex items-center gap-1 align-middle"><Dropdown value={variantDraft} onChange={setVariantDraft} triggerClass="h-6 rounded-lg border border-[#e1e1e8] bg-white px-1.5 text-[10px] font-bold text-[#292a31]" options={[{ value: "", label: "No variant (not counted)" }, ...variants.map((variant) => ({ value: String(variant.id), label: variant.name }))]} /><button type="button" onClick={() => saveVariant(serial)} disabled={busy} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#2f7d4f] hover:bg-[#eafaf0]">Save</button><button type="button" onClick={() => setVariantEdit(null)} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#92939d] hover:bg-[#f4f4f7]">Cancel</button></span> : <button type="button" onClick={() => startVariant(serial)} title="Change variant" className="ml-2 text-[10px] text-[#92939d] underline decoration-dotted hover:text-[#6957f5]">{variantName(serial.variant_id) || "No variant"}</button>) : (variantName(serial.variant_id) && <span className="ml-2 text-[10px] text-[#92939d]">{variantName(serial.variant_id)}</span>)}{costEdit === serial.id ? <span className="ml-2 inline-flex items-center gap-1 align-middle"><input value={costDraft} onChange={(event) => setCostDraft(event.target.value)} type="number" min="0" step="0.01" autoFocus aria-label={`Unit cost for ${serial.serial_number}`} className="h-6 w-20 rounded-md border border-[#dfdfe8] px-1.5 text-[10px] outline-none focus:border-[#887bf3]" /><button type="button" onClick={() => saveCost(serial)} disabled={busy} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#2f7d4f] hover:bg-[#eafaf0]">Save</button><button type="button" onClick={() => setCostEdit(null)} className="rounded-md px-1.5 py-0.5 text-[10px] font-bold text-[#92939d] hover:bg-[#f4f4f7]">Cancel</button></span> : <button type="button" onClick={() => startCost(serial)} title="Update unit cost" className="ml-2 text-[10px] text-[#92939d] underline decoration-dotted hover:text-[#6957f5]">{serial.cost_price != null ? formatCurrencyAmount(serial.cost_price, baseCurrency) : "set cost"}</button>}{serial.refurb_cost != null && Number(serial.refurb_cost) > 0 && <span className="ml-2 text-[10px] font-semibold text-[#9e7628]">+ refurb {formatCurrencyAmount(serial.refurb_cost, baseCurrency)}</span>}{serial.supplier_warranty_until && <span className="ml-2 text-[10px] font-semibold text-[#9e7628]">Supplier to {formatDate(serial.supplier_warranty_until)}</span>}{serial.customer_warranty_until && <span className="ml-2 text-[10px] font-semibold text-[#2f7d4f]">Customer to {formatDate(serial.customer_warranty_until)}</span>}</span><span className="flex shrink-0 items-center gap-1"><Dropdown value={serial.status} onChange={(value) => changeStatus(serial, value)} triggerClass="h-7 rounded-lg border border-[#e1e1e8] bg-white px-2 text-[10px] font-bold text-[#292a31]" options={[{ value: "in_stock", label: "In stock" }, { value: "sold", label: "Sold", disabled: true }, { value: "returned", label: "Returned" }, { value: "defective", label: "Defective" }, { value: "scrapped", label: "Scrapped" }]} /><button type="button" onClick={() => viewTickets(serial)} className="rounded-md px-2 py-1 text-[10px] font-bold text-[#6957f5] hover:bg-[#f0eefe]">{openTickets === serial.id ? "Hide service" : "Service"}</button>{onDelete && !["sold", "reserved"].includes(serial.status) && <button type="button" onClick={() => removeSerial(serial)} disabled={busy} title="Remove serial" className="rounded-md px-2 py-1 text-[10px] font-bold text-[#c2564b] hover:bg-[#fff0ee]">Remove</button>}</span></div>{openTickets === serial.id && <div className="mt-2 space-y-2 border-t border-[#ececf1] pt-2">{ticketsLoading ? <p className="text-[10px] text-[#92939d]">Loading tickets...</p> : tickets.length === 0 ? <p className="text-[10px] text-[#92939d]">No service tickets yet.</p> : <div className="space-y-1">{tickets.map((ticket) => <div key={ticket.id} className="flex items-center justify-between rounded-md bg-white px-2 py-1 text-[10px]"><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{ticket.summary}</span><span className="ml-2 shrink-0 text-[#92939d]">{ticket.ticket_type} / {ticket.status}</span></div>)}</div>}{!ticketsLoading && repairOrders.length > 0 && <div className="space-y-1"><p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Repair orders</p>{repairOrders.map((job) => <div key={job.id} className="flex items-center justify-between rounded-md bg-white px-2 py-1 text-[10px]"><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{job.job_number} · {job.issue}</span><span className="ml-2 shrink-0 text-[#92939d]">{job.status.replaceAll("_", " ")}</span></div>)}</div>}{!ticketsLoading && claims.length > 0 && <div className="space-y-1"><p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Warranty claims</p>{claims.map((claim) => <div key={claim.id} className="flex items-center justify-between rounded-md bg-white px-2 py-1 text-[10px]"><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{claim.claim_number} · {claim.issue}</span><span className="ml-2 shrink-0 text-[#92939d]">{claim.status}</span></div>)}</div>}<div className="flex gap-1"><input value={ticketForm.summary} onChange={(event) => setTicketForm({ summary: event.target.value })} placeholder="New ticket summary" className="h-8 min-w-0 flex-1 rounded-md border border-[#dfdfe8] px-2 text-[11px] outline-none focus:border-[#887bf3]" /><Button onClick={() => addTicket(serial)} disabled={busy || !ticketForm.summary.trim()}>Add</Button></div></div>}</div>)}</div>
  </div><div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div></Modal>;
}

const STOCK_MOVEMENT_LABELS = {
  opening_balance: "Opening balance",
  restock: "Received",
  purchase: "Purchase received",
  manual_adjustment: "Manual adjustment",
  warranty_replacement: "Warranty replacement (out)",
  write_off: "Written off",
  variant_transfer_in: "Moved in (variant)",
  variant_transfer_out: "Moved out (variant)",
  transfer_in: "Transfer in (store)",
  transfer_out: "Transfer out (store)",
  sale: "Sold",
  refund: "Refunded",
  repair_reservation: "Reserved for repair",
  repair_reservation_release: "Repair reservation released",
  repair_consumed: "Consumed by repair",
  repair_returned: "Returned from repair",
};

function StockHistoryModal({ token, storeId, inventory, onClose }) {
  const [productId, setProductId] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      setError("");
      try {
        const data = await api.inventoryMovements(token, storeId, productId ? { product_id: productId } : {});
        if (active) setRows(data);
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load stock history");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [token, storeId, productId]);
  return <Modal open onClose={onClose} title="Stock history" description="Every change to on-hand stock, newest first." width="max-w-[880px]" dismissOnBackdrop={false}><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Filter by product</span><Dropdown value={productId} onChange={setProductId} placeholder="All products" options={[{ value: "", label: "All products" }, ...inventory.map((product) => ({ value: String(product.product_id), label: product.product_name }))]} /></label>{error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}<div className="app-scrollbar mt-4 max-h-[460px] overflow-y-auto rounded-xl border border-[#e9e9ef]"><table className="mobile-table w-full border-collapse text-left text-xs"><thead><tr className="border-b border-[#f0f0f3] text-[10px] font-bold uppercase tracking-[.08em] text-[#92939d]"><th className="px-3 py-2">When</th><th className="px-3 py-2">Item</th><th className="px-3 py-2 text-right">Change</th><th className="px-3 py-2">Type</th><th className="px-3 py-2">Reason</th><th className="px-3 py-2">By</th></tr></thead><tbody>{loading ? <tr><td colSpan={6} className="px-3 py-8 text-center text-[#92939d]">Loading history...</td></tr> : rows.length === 0 ? <tr><td colSpan={6} className="px-3 py-8 text-center text-[#92939d]">No stock changes yet.</td></tr> : rows.map((row) => { const qty = Number(row.quantity); return <tr key={row.id} className="border-b border-[#f5f5f7]"><td className="whitespace-nowrap px-3 py-2 text-[#92939d]">{formatDateTime(row.created_at)}</td><td className="px-3 py-2 font-semibold text-[#4d4e57]">{row.product_name}{row.variant_name ? ` · ${row.variant_name}` : ""}</td><td className={`px-3 py-2 text-right font-extrabold ${qty < 0 ? "text-[#c2564b]" : "text-[#2f7d4f]"}`}>{qty > 0 ? `+${qty}` : qty}</td><td className="px-3 py-2 text-[#4d4e57]">{STOCK_MOVEMENT_LABELS[row.movement_type] || row.movement_type}</td><td className="px-3 py-2 text-[#92939d]">{row.reason || "—"}{row.reference_id ? ` · ${row.reference_id}` : ""}</td><td className="px-3 py-2 text-[#92939d]">{row.actor || "—"}</td></tr>; })}</tbody></table></div><div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div></Modal>;
}

function SerialRepairIntakeModal({ serial, token, storeId, notify, onCreated, onClose }) {
  const [device, setDevice] = useState(`${serial.product_name}${serial.variant_name ? ` ${serial.variant_name}` : ""}`.trim());
  const [issue, setIssue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const warrantyUntil = serial.customer_warranty_until ? new Date(serial.customer_warranty_until) : null;
  const inWarranty = serial.status === "sold" && warrantyUntil !== null && !Number.isNaN(warrantyUntil.getTime()) && warrantyUntil.getTime() > Date.now();
  const shopOwned = ["in_stock", "returned", "defective"].includes(serial.status);
  const submit = async (event) => {
    event.preventDefault();
    if (!device.trim() || !issue.trim()) return;
    setBusy(true);
    setError("");
    try {
      const body = { device_description: device.trim(), issue: issue.trim(), serial_id: serial.id };
      if (serial.status === "sold" && serial.customer_id) body.customer_id = serial.customer_id;
      const job = await api.createRepairOrder(token, storeId, body);
      notify?.(`Repair ${job.job_number} opened`);
      onCreated(job);
    } catch (requestError) {
      setError(requestError.message || "Could not open the repair order");
    } finally {
      setBusy(false);
    }
  };
  return <Modal open onClose={onClose} title="New repair order" description={`Prefilled from serial ${serial.serial_number}`} width="max-w-[540px]" dismissOnBackdrop={false}>
    <form onSubmit={submit} className="space-y-3">
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
      <div className="rounded-xl bg-[#f7f7fa] px-3 py-2 text-xs">
        <p className="font-extrabold text-[#34353d]">{serial.serial_number}</p>
        <p className="mt-0.5 text-[#777883]">{serial.product_name}{serial.variant_name ? ` \u00b7 ${serial.variant_name}` : ""} \u00b7 {String(serial.status).replace("_", " ")}</p>
        {serial.status === "sold" && serial.customer_name && <p className="mt-1 text-[#4d4e57]">Customer: <span className="font-semibold">{serial.customer_name}</span>{serial.order_number ? ` \u00b7 sold on ${serial.order_number}` : ""}</p>}
        {serial.status === "sold" && !serial.customer_name && <p className="mt-1 text-[#777883]">Walk-in sale{serial.order_number ? ` \u00b7 ${serial.order_number}` : ""}</p>}
      </div>
      {inWarranty && <p className="rounded-lg border border-[#f0e0b8] bg-[#fffdf5] px-3 py-2 text-[11px] font-semibold leading-5 text-[#8a6a1f]">Inside customer warranty until {formatDate(serial.customer_warranty_until)}. Consider a warranty claim instead; a paid repair can still be opened and linked to a claim later.</p>}
      {serial.status === "sold" && !inWarranty && <p className="rounded-lg bg-[#fafafd] px-3 py-2 text-[11px] text-[#777883]">Customer warranty: {serial.customer_warranty_until ? `expired ${formatDate(serial.customer_warranty_until)}` : "not recorded"}.</p>}
      {shopOwned && <p className="rounded-lg border border-[#dcd9fb] bg-[#faf9ff] px-3 py-2 text-[11px] font-semibold leading-5 text-[#5b4dc9]">Shop-owned unit: this opens a refurbishment job. Returning it to stock consumes the parts and adds their cost to the unit&apos;s refurb cost; no customer invoice is created.</p>}
      <Field label="Device" value={device} onChange={(event) => setDevice(event.target.value)} />
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Reported issue</span>
        <textarea value={issue} onChange={(event) => setIssue(event.target.value)} rows={3} placeholder="e.g. No power, not charging" className="w-full rounded-xl border border-[#dfdfe8] px-3.5 py-2.5 text-sm outline-none transition placeholder:text-[#aaabb4] focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10" />
      </label>
      <div className="flex gap-2 pt-1">
        <Button type="button" variant="outline" className="flex-1" onClick={onClose}>Cancel</Button>
        <Button type="submit" className="flex-1" disabled={busy || !device.trim() || !issue.trim()}>{busy ? "Opening..." : "Open repair order"}</Button>
      </div>
    </form>
  </Modal>;
}

function SerialLookupModal({ token, storeId, notify, onClose }) {
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [repairOrders, setRepairOrders] = useState([]);
  const [claims, setClaims] = useState([]);
  const [ticketsLoading, setTicketsLoading] = useState(false);
  const [ticketForm, setTicketForm] = useState({ ticket_type: "repair", summary: "", cost: "" });
  const [ticketBusy, setTicketBusy] = useState(false);
  const [ticketError, setTicketError] = useState("");
  const [intakeSerial, setIntakeSerial] = useState(null);
  const search = async () => {
    setLoading(true);
    setError("");
    setOpenId(null);
    try {
      const term = query.trim();
      setRows(await api.serialLookup(token, term ? { query: term } : {}));
    } catch (requestError) {
      setError(requestError.message || "Could not search serials");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { search(); }, []);
  const loadTickets = async (serialId) => {
    setTicketsLoading(true);
    setTicketError("");
    try {
      const detail = await api.serialDetail(token, serialId);
      setTickets(detail.service_tickets || []);
      setRepairOrders(detail.repair_orders || []);
      setClaims(detail.warranty_claims || []);
    } catch (requestError) {
      setTicketError(requestError.message || "Could not load service history");
    } finally {
      setTicketsLoading(false);
    }
  };
  const toggleOpen = (serialId) => {
    if (openId === serialId) { setOpenId(null); return; }
    setOpenId(serialId);
    setTickets([]);
    setRepairOrders([]);
    setClaims([]);
    setTicketForm({ ticket_type: "repair", summary: "", cost: "" });
    loadTickets(serialId);
  };
  const addTicket = async () => {
    if (!ticketForm.summary.trim()) return;
    setTicketBusy(true);
    setTicketError("");
    try {
      await api.createSerialTicket(token, storeId, openId, { ticket_type: ticketForm.ticket_type, summary: ticketForm.summary.trim(), cost: ticketForm.cost === "" ? null : Number(ticketForm.cost) });
      setTicketForm({ ticket_type: "repair", summary: "", cost: "" });
      await loadTickets(openId);
    } catch (requestError) {
      setTicketError(requestError.message || "Could not add ticket");
    } finally {
      setTicketBusy(false);
    }
  };
  const resolveTicket = async (ticketId) => {
    try {
      await api.updateSerialTicket(token, storeId, ticketId, { status: "resolved" });
      await loadTickets(openId);
    } catch (requestError) {
      setTicketError(requestError.message || "Could not update ticket");
    }
  };
  const handleCreated = (job) => {
    const serialId = intakeSerial?.id || job.serial_id;
    setIntakeSerial(null);
    if (serialId) {
      setOpenId(serialId);
      setTickets([]);
      setRepairOrders([]);
      setClaims([]);
      loadTickets(serialId);
    }
  };
  const tone = { in_stock: "green", sold: "blue", returned: "yellow", defective: "red", scrapped: "neutral" };
  if (intakeSerial) return <SerialRepairIntakeModal serial={intakeSerial} token={token} storeId={storeId} notify={notify} onClose={() => setIntakeSerial(null)} onCreated={handleCreated} />;
  return <Modal open onClose={onClose} title="Find a serial" description="Search by serial number or IMEI to see the unit, its sale, warranty and service history." width="max-w-[620px]">
    <div className="flex gap-2">
      <input autoFocus value={query} onChange={(event) => { setQuery(event.target.value); setError(""); }} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); search(); } }} placeholder="Serial or IMEI" className="h-11 min-w-0 flex-1 rounded-xl border border-[#dfdfe8] px-3.5 text-sm outline-none focus:border-[#887bf3]" />
      <Button onClick={search} disabled={loading}>{loading ? "Searching..." : "Search"}</Button>
    </div>
    {error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="mt-4 max-h-80 space-y-2 overflow-y-auto">
      {rows.length === 0 ? <p className="text-xs text-[#92939d]">{loading ? "Loading..." : "No serials found."}</p> : rows.map((row) => <div key={row.id} className="rounded-xl border border-[#ececf1] p-3 text-xs">
        <div className="flex items-center justify-between gap-3"><span className="font-bold text-[#34353d]">{row.serial_number}</span><Badge tone={tone[row.status] || "yellow"}>{row.status.replace("_", " ")}</Badge></div>
        <p className="mt-1 text-[#6b6c76]">{row.product_name}{row.variant_name ? ` · ${row.variant_name}` : ""}</p>
        {(row.condition_grade || row.battery_health != null) && <p className="text-[#92939d]">Condition: {row.condition_grade || "unassessed"}{row.battery_health != null ? ` · battery ${row.battery_health}%` : ""}</p>}
        {(row.photos || []).length > 0 && <div className="mt-1.5 flex flex-wrap gap-1.5">{(row.photos || []).map((photo) => <img key={photo.id} src={photo.url} alt={row.serial_number} className="h-12 w-12 rounded-md border border-[#e7e7ed] object-cover" />)}</div>}
        {row.imei && <p className="text-[#92939d]">IMEI: {row.imei}</p>}
        {row.order_number && <p className="text-[#92939d]">Sold on {row.order_number}{row.customer_name ? ` · ${row.customer_name}` : ""}</p>}
        {row.supplier_warranty_until && <p className="text-[#92939d]">Supplier warranty until {formatDate(row.supplier_warranty_until)}</p>}
        {row.customer_warranty_until && <p className="text-[#92939d]">Customer warranty until {formatDate(row.customer_warranty_until)}</p>}
        <button type="button" onClick={() => toggleOpen(row.id)} className="mt-2 text-[11px] font-semibold text-[#6957f5]">{openId === row.id ? "Hide service history" : "Service history"}</button>
        {["sold", "in_stock", "returned", "defective"].includes(row.status) && <button type="button" onClick={() => setIntakeSerial(row)} className="mt-2 ml-3 text-[11px] font-semibold text-[#6957f5]">New repair order</button>}
        {openId === row.id && <div className="mt-2 border-t border-[#f0f0f3] pt-2">
          {ticketsLoading ? <p className="text-[#92939d]">Loading...</p> : tickets.length === 0 ? <p className="text-[#92939d]">No service history yet.</p> : <div className="space-y-1">{tickets.map((ticket) => <div key={ticket.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-2 py-1.5"><span className="min-w-0"><span className="font-semibold text-[#4d4e57]">{ticket.summary}</span> <span className="text-[#92939d]">{ticket.ticket_type} · {ticket.status}{ticket.cost != null ? ` · ${ticket.cost}` : ""}</span></span>{ticket.status !== "resolved" && <button type="button" onClick={() => resolveTicket(ticket.id)} className="shrink-0 text-[10px] font-semibold text-[#3579b8]">Resolve</button>}</div>)}</div>}
          {!ticketsLoading && repairOrders.length > 0 && <div className="mt-2 space-y-1">
            <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Repair orders</p>
            {repairOrders.map((job) => <div key={job.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-2 py-1.5"><span className="min-w-0"><span className="font-semibold text-[#4d4e57]">{job.job_number}</span> <span className="text-[#92939d]">{job.issue}</span></span><Badge tone={["collected", "returned_to_stock"].includes(job.status) ? "green" : ["declined", "cancelled"].includes(job.status) ? "neutral" : job.status === "warranty" ? "blue" : "violet"}>{job.status.replaceAll("_", " ")}</Badge></div>)}
          </div>}
          {!ticketsLoading && claims.length > 0 && <div className="mt-2 space-y-1">
            <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Warranty claims</p>
            {claims.map((claim) => <div key={claim.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-2 py-1.5"><span className="min-w-0"><span className="font-semibold text-[#4d4e57]">{claim.claim_number}</span> <span className="text-[#92939d]">{claim.issue}</span></span><Badge tone={claim.status === "repaired" || claim.status === "replaced" ? "green" : claim.status === "denied" ? "yellow" : "violet"}>{claim.status}</Badge></div>)}
          </div>}
          <div className="mt-2 space-y-1">
            <div className="flex gap-1">
              <select value={ticketForm.ticket_type} onChange={(event) => setTicketForm({ ...ticketForm, ticket_type: event.target.value })} className="h-8 rounded-md border border-[#e7e7ed] px-2 text-[11px] text-[#4f5059]"><option value="repair">Repair</option><option value="warranty">Warranty</option><option value="inspection">Inspection</option></select>
              <input value={ticketForm.cost} onChange={(event) => setTicketForm({ ...ticketForm, cost: event.target.value })} placeholder="Cost" type="number" min="0" step="0.01" className="h-8 w-20 rounded-md border border-[#e7e7ed] px-2 text-[11px] outline-none focus:border-[#887bf3]" />
            </div>
            <input value={ticketForm.summary} onChange={(event) => setTicketForm({ ...ticketForm, summary: event.target.value })} placeholder="What needs doing?" className="h-8 w-full rounded-md border border-[#e7e7ed] px-2 text-[11px] outline-none focus:border-[#887bf3]" />
            <div className="flex justify-end"><Button size="xs" onClick={addTicket} disabled={ticketBusy || !ticketForm.summary.trim()}>{ticketBusy ? "Adding..." : "Add ticket"}</Button></div>
          </div>
          {ticketError && <p className="mt-1 text-[10px] text-[#c2564b]">{ticketError}</p>}
        </div>}
      </div>)}
    </div>
    <div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div>
  </Modal>;
}

function CombosModal({ combos, products = [], onLoad, onCreate, onUpdate, onDelete, onClose, notify }) {
  const [rows, setRows] = useState(Array.isArray(combos) ? combos : []);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    (async () => { const loaded = await onLoad?.(); if (active && Array.isArray(loaded)) setRows(loaded); })();
    return () => { active = false; };
  }, []);
  const productOptions = products.filter((product) => product.is_active !== false);
  const startNew = () => setForm({ id: null, name: "", sku: "", price: "", is_active: true, items: [{ product_id: "", quantity: "1" }], groups: [] });
  const startEdit = (combo) => setForm({ id: combo.id, name: combo.name, sku: combo.sku || "", price: String(combo.price), is_active: combo.is_active !== false, items: (combo.items || []).map((item) => ({ product_id: String(item.product_id), quantity: String(item.quantity) })), groups: (combo.groups || []).map((group) => ({ name: group.name, min_select: String(group.min_select), max_select: String(group.max_select), is_required: group.is_required !== false, options: (group.options || []).map((option) => ({ product_id: String(option.product_id), price_delta: String(option.price_delta) })) })) });
  const updateItem = (index, patch) => setForm((current) => ({ ...current, items: current.items.map((row, i) => (i === index ? { ...row, ...patch } : row)) }));
  const addItem = () => setForm((current) => ({ ...current, items: [...current.items, { product_id: "", quantity: "1" }] }));
  const removeItem = (index) => setForm((current) => ({ ...current, items: current.items.filter((_, i) => i !== index) }));
  const updateGroup = (index, patch) => setForm((current) => ({ ...current, groups: current.groups.map((row, i) => (i === index ? { ...row, ...patch } : row)) }));
  const addGroup = () => setForm((current) => ({ ...current, groups: [...current.groups, { name: "", min_select: "1", max_select: "1", is_required: true, options: [{ product_id: "", price_delta: "0.00" }] }] }));
  const removeGroup = (index) => setForm((current) => ({ ...current, groups: current.groups.filter((_, i) => i !== index) }));
  const updateGroupOption = (groupIndex, optionIndex, patch) => setForm((current) => ({ ...current, groups: current.groups.map((group, i) => i === groupIndex ? { ...group, options: group.options.map((option, j) => j === optionIndex ? { ...option, ...patch } : option) } : group) }));
  const addGroupOption = (groupIndex) => setForm((current) => ({ ...current, groups: current.groups.map((group, i) => i === groupIndex ? { ...group, options: [...group.options, { product_id: "", price_delta: "0.00" }] } : group) }));
  const removeGroupOption = (groupIndex, optionIndex) => setForm((current) => ({ ...current, groups: current.groups.map((group, i) => i === groupIndex ? { ...group, options: group.options.filter((_, j) => j !== optionIndex) } : group) }));
  const save = async () => {
    if (!form?.name.trim()) return;
    const items = form.items.filter((row) => row.product_id).map((row) => ({ product_id: row.product_id, quantity: Number(row.quantity) || 1 }));
    const groups = form.groups.map((group) => ({ name: group.name.trim(), min_select: Number(group.min_select) || 0, max_select: Number(group.max_select) || 1, is_required: group.is_required !== false, options: group.options.filter((option) => option.product_id).map((option) => ({ product_id: option.product_id, price_delta: Number(option.price_delta) || 0 })) })).filter((group) => group.name && group.options.length);
    if (!items.length && !groups.length) { notify("Add at least one item or choice group"); return; }
    setBusy(true);
    const body = { name: form.name.trim(), sku: form.sku.trim() || null, price: Number(form.price) || 0, is_active: form.is_active, items, groups };
    const saved = form.id ? await onUpdate?.(form.id, body) : await onCreate?.(body);
    setBusy(false);
    if (saved) { setRows((current) => (form.id ? current.map((row) => (row.id === saved.id ? saved : row)) : [...current, saved])); setForm(null); }
  };
  const remove = async (combo) => { const ok = await onDelete?.(combo.id); if (ok) setRows((current) => current.filter((row) => row.id !== combo.id)); };
  return <Modal open onClose={onClose} title="Combos" description="Bundles sold for one price; the components keep their own stock." width="max-w-[680px]" dismissOnBackdrop={false}>{form ? <div className="space-y-3"><Field label="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="e.g. Meal deal" /><div className="grid grid-cols-2 gap-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">SKU</span><input value={form.sku} onChange={(event) => setForm({ ...form, sku: event.target.value })} placeholder="optional" className="h-10 w-full rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Price</span><input value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} type="number" min="0" step="0.01" placeholder="0.00" className="h-10 w-full rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /></label></div><div className="space-y-2">{form.items.map((row, index) => <div key={index} className="grid grid-cols-[1fr_84px_auto] gap-2"><select value={row.product_id} onChange={(event) => updateItem(index, { product_id: event.target.value })} className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]"><option value="">Select product</option>{productOptions.map((product) => <option key={product.id} value={String(product.id)}>{product.name}</option>)}</select><input value={row.quantity} onChange={(event) => updateItem(index, { quantity: event.target.value })} type="number" min="1" step="1" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><IconButton label="Remove product" onClick={() => removeItem(index)}><Trash2 size={15} /></IconButton></div>)}<button type="button" onClick={addItem} className="text-xs font-semibold text-[#6957f5]">+ Add product</button></div><div className="space-y-2 rounded-xl border border-[#e9e9ef] p-3"><div className="flex items-center justify-between"><span className="text-xs font-extrabold text-[#2f2f38]">Choice groups</span><button type="button" onClick={addGroup} className="text-xs font-semibold text-[#6957f5]">+ Add group</button></div>{form.groups.map((group, groupIndex) => <div key={groupIndex} className="space-y-2 rounded-lg bg-[#fafafd] p-2"><div className="grid grid-cols-[1fr_64px_64px_auto] gap-2"><input value={group.name} onChange={(event) => updateGroup(groupIndex, { name: event.target.value })} placeholder="Group name" className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><input value={group.min_select} onChange={(event) => updateGroup(groupIndex, { min_select: event.target.value })} type="number" min="0" title="Minimum choices" className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><input value={group.max_select} onChange={(event) => updateGroup(groupIndex, { max_select: event.target.value })} type="number" min="1" title="Maximum choices" className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><IconButton label="Remove group" onClick={() => removeGroup(groupIndex)}><Trash2 size={15} /></IconButton></div>{group.options.map((option, optionIndex) => <div key={optionIndex} className="grid grid-cols-[1fr_84px_auto] gap-2"><select value={option.product_id} onChange={(event) => updateGroupOption(groupIndex, optionIndex, { product_id: event.target.value })} className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]"><option value="">Select option</option>{productOptions.map((product) => <option key={product.id} value={String(product.id)}>{product.name}</option>)}</select><input value={option.price_delta} onChange={(event) => updateGroupOption(groupIndex, optionIndex, { price_delta: event.target.value })} type="number" step="0.01" placeholder="+0.00" className="h-9 min-w-0 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /><IconButton label="Remove option" onClick={() => removeGroupOption(groupIndex, optionIndex)}><Trash2 size={15} /></IconButton></div>)}<button type="button" onClick={() => addGroupOption(groupIndex)} className="text-xs font-semibold text-[#6957f5]">+ Add option</button></div>)}</div><div className="flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setForm(null)}>Cancel</Button><Button className="flex-1" onClick={save} disabled={busy || !form.name.trim()}>{busy ? "Saving..." : "Save combo"}</Button></div></div> : <div className="space-y-2">{rows.length === 0 ? <p className="text-xs text-[#92939d]">No combos yet.</p> : rows.map((combo) => <div key={combo.id} className="flex items-center justify-between rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><span className="min-w-0 truncate"><span className="font-semibold text-[#4d4e57]">{combo.name}</span> <span className="text-[#92939d]">· {Number(combo.price).toFixed(2)} · {(combo.items || []).length + (combo.groups || []).length} part(s)</span></span><span className="flex items-center gap-1"><IconButton label="Edit combo" onClick={() => startEdit(combo)}><Edit3 size={15} /></IconButton><IconButton label="Delete combo" onClick={() => remove(combo)}><Trash2 size={15} /></IconButton></span></div>)}<Button size="sm" className="mt-2" onClick={startNew}><Plus size={14} /> New combo</Button></div>}</Modal>;
}

function WarrantyClaimsModal({ token, storeId, notify, onClose, baseCurrency = "USD" }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(null);
  const [filing, setFiling] = useState(false);
  const [resolve, setResolve] = useState(null);
  const [units, setUnits] = useState([]);
  const [unitsLoading, setUnitsLoading] = useState(false);
  const [credit, setCredit] = useState(null);
  const load = async () => { try { setRows(await api.warrantyClaims(token, storeId)); } catch { /* keep prior rows */ } finally { setLoading(false); } };
  useEffect(() => { load(); }, [token, storeId]);
  const fileClaim = async () => {
    if (!form?.serial.trim() || !form.issue.trim()) return;
    setFiling(true);
    try {
      const hits = await api.serialLookup(token, { query: form.serial.trim() });
      const serial = (hits || []).find((row) => String(row.serial_number).toLowerCase() === form.serial.trim().toLowerCase());
      if (!serial) { notify("No serial matches that number"); return; }
      const claim = await api.createWarrantyClaim(token, storeId, { serial_id: serial.id, issue: form.issue.trim(), description: form.description.trim() || null, claimed_at: form.claimed_at || null });
      notify(`Claim ${claim.claim_number} filed`);
      setForm(null);
      await load();
    } catch (error) {
      notify(error.message || "Could not file the claim");
    } finally {
      setFiling(false);
    }
  };
  const decide = async (claim, approve) => {
    setBusy(true);
    try {
      await api.decideWarrantyClaim(token, storeId, claim.id, { approve, resolution: approve ? (claim.resolution || "repair") : null });
      notify(approve ? "Claim approved" : "Claim denied");
      await load();
    } catch (error) {
      notify(error.message || "Could not update the claim");
    } finally {
      setBusy(false);
    }
  };
  // The replacement is an existing unit of the same product and variant, so the
  // shelf count and the unit's own cost stay true. A hand-typed serial number
  // would mint a second machine that never existed in stock.
  const openResolve = async (claim) => {
    setResolve({ id: claim.id, resolution: claim.resolution === "replace" ? "replace" : "repair", cost: claim.cost != null ? String(claim.cost) : "", replacement_serial_id: "", warranty_policy: "carry_over", warranty_months: "" });
    setUnits([]);
    if (!claim.product_id) return;
    setUnitsLoading(true);
    try {
      const list = await api.productSerials(token, storeId, claim.product_id, { status: "in_stock", variant_id: claim.variant_id || undefined });
      setUnits((list || []).filter((row) => (claim.variant_id ? row.variant_id === claim.variant_id : !row.variant_id)));
    } catch {
      setUnits([]);
    } finally {
      setUnitsLoading(false);
    }
  };
  const resolveClaim = async () => {
    if (!resolve) return;
    if (resolve.resolution === "replace" && !resolve.replacement_serial_id) { notify("Choose the replacement unit from stock"); return; }
    setBusy(true);
    try {
      const body = { resolution: resolve.resolution, cost: resolve.cost === "" ? null : Number(resolve.cost) };
      if (resolve.resolution === "replace") {
        body.replacement_serial_id = resolve.replacement_serial_id;
        body.warranty_policy = resolve.warranty_policy;
        if (resolve.warranty_policy === "reset") body.warranty_months = resolve.warranty_months === "" ? null : Number(resolve.warranty_months);
      }
      await api.resolveWarrantyClaim(token, storeId, resolve.id, body);
      notify("Claim resolved");
      setResolve(null);
      await load();
    } catch (error) {
      notify(error.message || "Could not resolve the claim");
    } finally {
      setBusy(false);
    }
  };
  const saveCredit = async (claim) => {
    if (!credit) return;
    setBusy(true);
    try {
      await api.recordWarrantySupplierCredit(token, storeId, claim.id, { amount: credit.amount === "" ? 0 : Number(credit.amount) });
      notify("Supplier credit saved");
      setCredit(null);
      await load();
    } catch (error) {
      notify(error.message || "Could not save the supplier credit");
    } finally {
      setBusy(false);
    }
  };
  const statusTone = { open: "violet", approved: "violet", repaired: "green", replaced: "green", refunded: "blue", denied: "yellow" };
  const fieldClass = "h-9 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]";
  return <Modal open onClose={onClose} title="Warranty claims" description="File, decide and resolve warranty claims on sold serials. A replacement is an exchange, not a new sale." width="max-w-[720px]" dismissOnBackdrop={false}>
    {form ? <div className="space-y-3"><Field label="Serial number" value={form.serial} onChange={(event) => setForm({ ...form, serial: event.target.value })} placeholder="Type the sold unit's serial" /><Field label="Issue" value={form.issue} onChange={(event) => setForm({ ...form, issue: event.target.value })} placeholder="e.g. Battery swelling" /><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Claim date</span><input type="date" value={form.claimed_at} onChange={(event) => setForm({ ...form, claimed_at: event.target.value })} className="h-10 w-full rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><span className="mt-1 block text-[10px] text-[#92939d]">Leave empty for today. A late filing can be backdated up to 7 days so it reports in the right period.</span></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Details</span><textarea value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} rows={3} className="w-full rounded-lg border border-[#dfdfe8] px-3 py-2 text-xs outline-none focus:border-[#887bf3]" /></label><div className="flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setForm(null)}>Cancel</Button><Button className="flex-1" onClick={fileClaim} disabled={filing || !form.serial.trim() || !form.issue.trim()}>{filing ? "Filing..." : "File claim"}</Button></div></div> : <div className="space-y-3"><div className="flex justify-end"><Button onClick={() => setForm({ serial: "", issue: "", description: "", claimed_at: "" })}><Plus size={14} /> File claim</Button></div>{loading ? <p className="py-8 text-center text-xs text-[#92939d]">Loading...</p> : rows.length === 0 ? <p className="py-8 text-center text-xs text-[#92939d]">No warranty claims yet.</p> : <div className="space-y-2">{rows.map((claim) => <div key={claim.id} className="rounded-xl border border-[#e9e9ef] p-3 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-extrabold text-[#34353d]">{claim.claim_number} · {claim.serial_number || "—"}</p>
          <p className="mt-0.5 text-[10px] text-[#92939d]">{claim.product_name || "Unknown product"}{claim.variant_name ? ` · ${claim.variant_name}` : ""}</p>
        </div>
        <Badge tone={statusTone[claim.status] || "neutral"}>{claim.status}</Badge>
      </div>
      <p className="mt-1 text-[#777883]">{claim.issue}</p>
      {claim.cost != null && <p className="mt-1 text-[10px] font-semibold text-[#9e7628]">Cost {formatCurrencyAmount(Number(claim.cost), baseCurrency)}</p>}
      {claim.supplier_credit != null && Number(claim.supplier_credit) > 0 && <p className="mt-1 text-[10px] font-semibold text-[#2f7d4f]">Supplier credit − {formatCurrencyAmount(Number(claim.supplier_credit), baseCurrency)}</p>}
      {["repaired", "replaced"].includes(claim.status) && (credit?.id === claim.id ? <div className="mt-2 flex items-center gap-2"><input value={credit.amount} onChange={(event) => setCredit({ ...credit, amount: event.target.value })} type="number" min="0" step="0.01" placeholder="Supplier credit" className={`${fieldClass} w-40`} /><Button onClick={() => saveCredit(claim)} disabled={busy}>Save</Button><Button variant="outline" onClick={() => setCredit(null)}>Cancel</Button></div> : <button type="button" onClick={() => setCredit({ id: claim.id, amount: claim.supplier_credit != null ? String(claim.supplier_credit) : "" })} className="mt-2 text-[10px] font-bold text-[#6957f5] hover:underline">{claim.supplier_credit != null ? "Edit supplier credit" : "Add supplier credit"}</button>)}
      {claim.replacement_serial_number && <p className="mt-1 text-[10px] text-[#4d4e57]">Replaced with <span className="font-bold">{claim.replacement_serial_number}</span>{claim.warranty_until ? ` · warranty to ${formatDate(claim.warranty_until)}` : ""}{claim.warranty_policy ? ` (${claim.warranty_policy === "reset" ? "restarted at the swap" : "original expiry kept"})` : ""}</p>}
      {claim.status === "open" && <div className="mt-2 flex gap-2"><Button variant="outline" onClick={() => decide(claim, true)} disabled={busy}>Approve</Button><Button variant="outline" onClick={() => decide(claim, false)} disabled={busy}>Deny</Button></div>}
      {claim.status === "approved" && (resolve?.id === claim.id ? <div className="mt-2 space-y-2">
        <div className="grid grid-cols-2 gap-2">
          <select value={resolve.resolution} onChange={(event) => setResolve({ ...resolve, resolution: event.target.value })} className={fieldClass}>
            <option value="repair">Repair</option>
            <option value="replace">Replace with a unit from stock</option>
          </select>
          <input value={resolve.cost} onChange={(event) => setResolve({ ...resolve, cost: event.target.value })} type="number" min="0" step="0.01" placeholder="Cost" className={fieldClass} />
        </div>
        {resolve.resolution === "replace" && <>
          <select value={resolve.replacement_serial_id} onChange={(event) => setResolve({ ...resolve, replacement_serial_id: event.target.value })} className={`${fieldClass} w-full`}>
            <option value="">{unitsLoading ? "Loading stock..." : units.length ? "Choose the replacement unit" : "No unit in stock for this product"}</option>
            {units.map((unit) => <option key={unit.id} value={unit.id}>{unit.serial_number}</option>)}
          </select>
          <div className="grid grid-cols-2 gap-2">
            <select value={resolve.warranty_policy} onChange={(event) => setResolve({ ...resolve, warranty_policy: event.target.value })} className={fieldClass}>
              <option value="carry_over">Keep the original warranty end</option>
              <option value="reset">Restart warranty at the swap</option>
            </select>
            {resolve.warranty_policy === "reset" && <input value={resolve.warranty_months} onChange={(event) => setResolve({ ...resolve, warranty_months: event.target.value })} type="number" min="0" step="1" placeholder="Months" className={fieldClass} />}
          </div>
          <p className="text-[10px] text-[#92939d]">The returned unit is marked defective and never returns to sellable stock.</p>
        </>}
        <p className="text-[10px] text-[#92939d]">To refund instead, record the refund on the order (Orders → Refund) and close the claim from there.</p>
        <div className="flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setResolve(null)}>Cancel</Button><Button className="flex-1" onClick={resolveClaim} disabled={busy}>Resolve</Button></div>
      </div> : <div className="mt-2"><Button variant="outline" onClick={() => openResolve(claim)}>Resolve</Button></div>)}
    </div>)}</div>}</div>}
  </Modal>;
}

function ModifiersModal({ groups, products = [], onLoad, onCreate, onUpdate, onDelete, onClose, notify }) {
  const ingredientOptions = [{ value: "", label: "No ingredient (add-on only)" }, ...products.filter((product) => product.is_active !== false).map((product) => ({ value: String(product.id), label: product.name }))];
  const [rows, setRows] = useState(Array.isArray(groups) ? groups : []);
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    (async () => { const loaded = await onLoad?.(); if (active && Array.isArray(loaded)) setRows(loaded); })();
    return () => { active = false; };
  }, []);
  const startNew = () => setForm({ id: null, name: "", modifiers: [emptyModifierRow()] });
  const startEdit = (group) => setForm({ id: group.id, name: group.name, modifiers: (group.modifiers || []).map(modifierRowFrom) });
  const updateModifier = (index, patch) => setForm((current) => ({ ...current, modifiers: current.modifiers.map((row, i) => (i === index ? { ...row, ...patch } : row)) }));
  const addModifier = () => setForm((current) => ({ ...current, modifiers: [...current.modifiers, emptyModifierRow()] }));
  const removeModifier = (index) => setForm((current) => ({ ...current, modifiers: current.modifiers.filter((_, i) => i !== index) }));
  const save = async () => {
    if (!form?.name.trim()) return;
    setBusy(true);
    const body = buildModifierGroupPayload(form);
    const saved = form.id ? await onUpdate?.(form.id, body) : await onCreate?.(body);
    setBusy(false);
    if (saved) { setRows((current) => (form.id ? current.map((row) => (row.id === saved.id ? saved : row)) : [...current, saved])); setForm(null); }
  };
  const remove = async (group) => { const ok = await onDelete?.(group.id); if (ok) setRows((current) => current.filter((row) => row.id !== group.id)); };
  return <Modal open onClose={onClose} title="Modifier groups" description="Add-ons like milk or extra shots." width="max-w-[640px]" dismissOnBackdrop={false}>{form ? <div className="space-y-3"><Field label="Group name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="e.g. Milk" /><div className="space-y-2">{form.modifiers.map((row, index) => <div key={index} className="rounded-xl border border-[#ececf1] p-2.5"><div className="grid grid-cols-[1fr_90px_auto] gap-2"><input value={row.name} onChange={(event) => updateModifier(index, { name: event.target.value })} placeholder="Option" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><input value={row.price_delta} onChange={(event) => updateModifier(index, { price_delta: event.target.value })} placeholder="+0.00" type="number" step="0.01" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><IconButton label="Remove option" onClick={() => removeModifier(index)}><Trash2 size={15} /></IconButton></div><div className="mt-2 grid grid-cols-[1fr_96px] gap-2"><Dropdown value={row.ingredient_product_id || ""} onChange={(value) => updateModifier(index, { ingredient_product_id: value })} options={ingredientOptions} triggerClass="h-10 w-full text-xs font-normal" /><input value={row.quantity} onChange={(event) => updateModifier(index, { quantity: event.target.value })} placeholder="Qty" type="number" min="1" step="1" disabled={!row.ingredient_product_id} className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3] disabled:bg-[#f6f6f9] disabled:text-[#b3b4bd]" /></div><p className="mt-1.5 text-[10px] leading-4 text-[#92939d]">{row.ingredient_product_id ? `Deducts ${Number(row.quantity) > 0 ? Number(row.quantity) : 1} × this item from stock when sold` : "Add an ingredient to deplete its stock automatically when this option is chosen."}</p></div>)}<button type="button" onClick={addModifier} className="text-xs font-semibold text-[#6957f5]">+ Add option</button></div><div className="flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setForm(null)}>Cancel</Button><Button className="flex-1" onClick={save} disabled={busy || !form.name.trim()}>{busy ? "Saving..." : "Save group"}</Button></div></div> : <div className="space-y-2">{rows.length === 0 ? <p className="text-xs text-[#92939d]">No modifier groups yet.</p> : rows.map((group) => <div key={group.id} className="flex items-center justify-between rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><span className="font-semibold text-[#4d4e57]">{group.name} <span className="font-normal text-[#92939d]">({(group.modifiers || []).length})</span></span><span className="flex items-center gap-1"><IconButton label="Edit group" onClick={() => startEdit(group)}><Edit3 size={15} /></IconButton><IconButton label="Delete group" onClick={() => remove(group)}><Trash2 size={15} /></IconButton></span></div>)}<button type="button" onClick={startNew} className="text-xs font-semibold text-[#6957f5]">+ Add group</button></div>}</Modal>;
}

function BatchExpiryCard({ token, storeId, notify }) {
  const capabilities = useCapabilities(token, storeId);
  const show = allowsCapability(capabilities, "batches");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const load = async () => {
    if (!show) return;
    setLoading(true);
    setError("");
    try { setRows(await api.expiringBatches(token, storeId, { days: 30 })); }
    catch (requestError) { setError(requestError.message || "Could not load expiring batches"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, [token, storeId, show]);
  if (!show) return null;
  const expired = rows.filter((row) => Number(row.days_until_expiry) < 0).length;
  const soon = rows.filter((row) => Number(row.days_until_expiry) >= 0).length;
  if (!loading && !error && rows.length === 0) return null;
  return <section className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-extrabold">Expiring batches</h3><p className="mt-1 text-[11px] text-[#999aa4]">Batches with stock left that expire within 30 days, or already have.</p></div><div className="flex items-center gap-2">{expired > 0 && <Badge tone="red" dot>{expired} expired</Badge>}{soon > 0 && <Badge tone="yellow" dot>{soon} soon</Badge>}<IconButton label="Refresh expiring batches" onClick={load}><RefreshCw size={15} /></IconButton></div></div>{error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}{loading && rows.length === 0 ? <p className="mt-4 text-xs text-[#92939d]">Checking batches...</p> : <div className="app-scrollbar mt-4 max-h-64 space-y-1.5 overflow-y-auto">{rows.map((row) => { const status = expiryStatus(row.days_until_expiry); return <div key={row.id} className="flex items-center justify-between gap-3 rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><span className="min-w-0 truncate"><span className="font-semibold text-[#4d4e57]">{row.product_name}{row.variant_name ? ` · ${row.variant_name}` : ""}</span><span className="ml-2 text-[#92939d]">{row.batch_code || "no code"}</span></span><span className="flex shrink-0 items-center gap-3"><span className="text-[#92939d]">{row.quantity_on_hand} left</span><Badge tone={status.tone}>{status.label}</Badge></span></div>; })}</div>}</section>;
}

function BatchesModal({ product, onLoad, onAdd, onClose, notify }) {
  const [batches, setBatches] = useState([]);
  const [code, setCode] = useState("");
  const [expiry, setExpiry] = useState("");
  const [qty, setQty] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { let active = true; (async () => { const rows = await onLoad?.(product.id); if (active) setBatches(Array.isArray(rows) ? rows : []); })(); return () => { active = false; }; }, [product.id]);
  const add = async () => {
    setBusy(true); setError("");
    try {
      const created = await onAdd?.(product.id, { batches: [{ batch_code: code.trim() || null, expiry_date: expiry || null, quantity_on_hand: Number(qty) || 0 }] });
      if (created) { setBatches((current) => [...created, ...current]); setCode(""); setExpiry(""); setQty(""); notify(`${created.length} batch(es) added`); }
    } catch (requestError) { setError(requestError.message || "Could not add batch"); } finally { setBusy(false); }
  };
  return <Modal open onClose={onClose} title={`Batches · ${product.name}`} description="Track stock by batch and expiry date." width="max-w-[560px]" dismissOnBackdrop={false}><div className="grid grid-cols-[1fr_130px_90px] gap-2"><input value={code} onChange={(event) => setCode(event.target.value)} placeholder="Batch code" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><input value={expiry} onChange={(event) => setExpiry(event.target.value)} type="date" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /><input value={qty} onChange={(event) => setQty(event.target.value)} placeholder="Qty" type="number" min="0" className="h-10 min-w-0 rounded-lg border border-[#dfdfe8] px-3 text-xs outline-none focus:border-[#887bf3]" /></div><div className="mt-2 flex justify-end"><Button onClick={add} disabled={busy || !qty}>{busy ? "Adding..." : "Add batch"} <Check size={15} /></Button></div>{error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}<div className="mt-4 max-h-56 space-y-1 overflow-y-auto">{batches.length === 0 ? <p className="text-xs text-[#92939d]">No batches tracked yet.</p> : batches.map((batch) => <div key={batch.id} className="flex items-center justify-between rounded-lg bg-[#fafafd] px-3 py-2 text-xs"><span className="font-semibold text-[#4d4e57]">{batch.batch_code || "—"}</span><span className="text-[#92939d]">{batch.expiry_date || "no expiry"} · {batch.quantity_on_hand} left</span></div>)}</div><div className="mt-5 flex justify-end"><Button variant="outline" onClick={onClose}>Close</Button></div></Modal>;
}

function SupplierOffersModal({ product, token, onClose, notify }) {
  const variants = Array.isArray(product?.variants) ? product.variants : [];
  const targets = variants.length
    ? variants.map((variant, index) => ({
      id: String(variant.id),
      label: variant.name?.trim() || `Variant ${index + 1}`,
      sku: variant.sku || "",
    }))
    : [{ id: "", label: product?.name || "Product", sku: product?.sku || "" }];
  const targetLabel = (variantId) => targets.find((target) => target.id === String(variantId || ""))?.label || "Unknown item";
  const offerKey = (offer) => `${offer.supplier_id}|${offer.variant_id || "product"}`;
  const [suppliers, setSuppliers] = useState([]);
  const [offers, setOffers] = useState([]);
  const [draft, setDraft] = useState({ supplier_id: "", variant_id: targets[0]?.id || "", unit_cost: "", supplier_sku: "", lead_time_days: "", min_order_qty: "" });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setOffers([]);
    setDraft({ supplier_id: "", variant_id: targets[0]?.id || "", unit_cost: "", supplier_sku: "", lead_time_days: "", min_order_qty: "" });
    (async () => {
      try {
        const [supplierRows, offerRows] = await Promise.all([
          api.suppliers(token),
          api.productSupplierPrices(token, product.id),
        ]);
        if (!active) return;
        setSuppliers(supplierRows);
        setOffers(offerRows.map((offer) => ({
          key: offerKey(offer),
          supplier_id: String(offer.supplier_id),
          supplier_name: offer.supplier_name || "",
          variant_id: offer.variant_id ? String(offer.variant_id) : "",
          unit_cost: String(offer.unit_cost ?? ""),
          currency_code: offer.currency_code || null,
          supplier_sku: offer.supplier_sku || "",
          lead_time_days: offer.lead_time_days == null ? "" : String(offer.lead_time_days),
          min_order_qty: offer.min_order_qty == null ? "" : String(offer.min_order_qty),
          note: offer.note || "",
        })));
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load supplier offers");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [token, product.id]);

  const activeSuppliers = suppliers.filter((supplier) => supplier.is_active !== false);
  const supplierNames = new Map(suppliers.map((supplier) => [String(supplier.id), supplier.name]));
  const setOffer = (key, patch) => setOffers((current) => current.map((offer) => offer.key === key ? { ...offer, ...patch } : offer));
  const addOffer = () => {
    setError("");
    const unitCost = Number(draft.unit_cost);
    if (!draft.supplier_id || (variants.length > 0 && !draft.variant_id) || draft.unit_cost === "" || !Number.isFinite(unitCost) || unitCost < 0) {
      setError("Choose a supplier and item, then enter a valid unit cost.");
      return;
    }
    const offer = {
      ...draft,
      supplier_name: supplierNames.get(String(draft.supplier_id)) || "",
      variant_id: draft.variant_id || "",
    };
    const key = offerKey(offer);
    if (offers.some((item) => item.key === key)) {
      setError("An offer already exists for this supplier and item. Update the saved offer instead.");
      return;
    }
    setOffers((current) => [...current, { ...offer, key }]);
    setDraft((current) => ({ ...current, supplier_id: "", unit_cost: "", supplier_sku: "", lead_time_days: "", min_order_qty: "" }));
  };
  const removeOffer = (key) => setOffers((current) => current.filter((offer) => offer.key !== key));
  const submit = async () => {
    setError("");
    for (const offer of offers) {
      const cost = Number(offer.unit_cost);
      const lead = offer.lead_time_days === "" ? null : Number(offer.lead_time_days);
      const minimum = offer.min_order_qty === "" ? null : Number(offer.min_order_qty);
      if (offer.unit_cost === "" || !Number.isFinite(cost) || cost < 0 ||
        (lead !== null && (!Number.isInteger(lead) || lead < 0)) ||
        (minimum !== null && (!Number.isInteger(minimum) || minimum < 1))) {
        setError("Check each offer's cost, lead time, and minimum quantity.");
        return;
      }
    }
    setBusy(true);
    try {
      await api.setProductSupplierPrices(token, product.id, {
        prices: offers.map((offer) => ({
          supplier_id: offer.supplier_id,
          variant_id: offer.variant_id || null,
          unit_cost: Number(offer.unit_cost),
          currency_code: offer.currency_code,
          supplier_sku: offer.supplier_sku.trim() || null,
          lead_time_days: offer.lead_time_days === "" ? null : Number(offer.lead_time_days),
          min_order_qty: offer.min_order_qty === "" ? null : Number(offer.min_order_qty),
          note: offer.note || null,
        })),
      });
      notify("Supplier offers saved");
      onClose();
    } catch (requestError) {
      setError(requestError.message || "Could not save supplier offers");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open onClose={onClose} title={`Supplier offers · ${product?.name || ""}`} description="Each offer is for this product or exact variant and supplier. Purchase orders use only the selected supplier's matching offer." width="max-w-[1040px]" dismissOnBackdrop={false}>
    {loading ? <p className="py-8 text-center text-xs text-[#92939d]">Loading offers...</p> : suppliers.length === 0 ? <p className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-xs text-[#92939d]">Add a supplier first on the Suppliers page.</p> : <div className="max-h-[65vh] space-y-4 overflow-y-auto pr-1">
      <section className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3">
        <h3 className="mb-3 text-xs font-extrabold">Add supplier offer</h3>
        {activeSuppliers.length === 0 ? <p className="text-xs text-[#92939d]">All suppliers are inactive. Activate a supplier before adding an offer.</p> : <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[1.1fr_1.1fr_0.7fr_1fr_0.65fr_auto] xl:items-end">
          <label className="block"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Supplier</span><select value={draft.supplier_id} onChange={(event) => setDraft({ ...draft, supplier_id: event.target.value })} className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]"><option value="">Select supplier</option>{activeSuppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}</select></label>
          {variants.length > 0 ? <label className="block"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Product variant</span><select value={draft.variant_id} onChange={(event) => setDraft({ ...draft, variant_id: event.target.value })} className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]"><option value="">Select variant</option>{targets.map((target) => <option key={target.id} value={target.id}>{target.label}{target.sku ? ` · ${target.sku}` : ""}</option>)}</select></label> : <div><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Product</span><p className="flex h-10 items-center truncate rounded-lg border border-[#e9e9ef] bg-white px-2 text-xs text-[#777883]">{product?.name}</p></div>}
          <label className="block"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Unit cost</span><input value={draft.unit_cost} onChange={(event) => setDraft({ ...draft, unit_cost: event.target.value })} type="number" min="0" step="0.01" placeholder="Cost" className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          <label className="block"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Supplier SKU</span><input value={draft.supplier_sku} onChange={(event) => setDraft({ ...draft, supplier_sku: event.target.value })} placeholder="Optional" className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          <label className="block"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Lead days</span><input value={draft.lead_time_days} onChange={(event) => setDraft({ ...draft, lead_time_days: event.target.value })} type="number" min="0" step="1" placeholder="Optional" className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
          <Button variant="outline" onClick={addOffer}><Plus size={14} /> Add offer</Button>
          <label className="block sm:max-w-40"><span className="mb-1.5 block text-[10px] font-semibold text-[#4f5059]">Minimum qty</span><input value={draft.min_order_qty} onChange={(event) => setDraft({ ...draft, min_order_qty: event.target.value })} type="number" min="1" step="1" placeholder="Optional" className="h-10 w-full rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" /></label>
        </div>}
      </section>
      <section>
        <div className="mb-2 flex items-center justify-between"><h3 className="text-xs font-extrabold">Saved offers</h3><span className="text-[10px] text-[#92939d]">{offers.length} offer{offers.length === 1 ? "" : "s"}</span></div>
        {offers.length === 0 ? <p className="rounded-xl border border-dashed border-[#dfdfe8] px-3 py-6 text-center text-xs text-[#92939d]">No saved offers yet. Add one above.</p> : <div className="app-scrollbar overflow-x-auto rounded-xl border border-[#e9e9ef]">
          <table className="w-full min-w-[880px] border-collapse text-left">
            <thead><tr className="border-b border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#92939d]"><th className="px-3 py-2">Item / variant</th><th className="px-3 py-2">Supplier</th><th className="px-3 py-2">Unit cost</th><th className="px-3 py-2">Supplier SKU</th><th className="px-3 py-2">Lead days</th><th className="px-3 py-2">Minimum qty</th><th className="px-3 py-2 text-right">Action</th></tr></thead>
            <tbody>{offers.map((offer) => <tr key={offer.key} className="border-b border-[#f5f5f8] last:border-0">
              <td className="px-3 py-2"><span className="text-xs font-semibold text-[#4d4e57]">{targetLabel(offer.variant_id)}</span><span className="mt-0.5 block text-[10px] text-[#92939d]">{targets.find((target) => target.id === String(offer.variant_id || ""))?.sku || product?.sku || "—"}</span></td>
              <td className="px-3 py-2"><span className="text-xs font-semibold text-[#4d4e57]">{supplierNames.get(String(offer.supplier_id)) || offer.supplier_name || "Unknown supplier"}</span>{suppliers.find((supplier) => String(supplier.id) === String(offer.supplier_id))?.is_active === false && <span className="ml-1.5 text-[10px] text-[#92939d]">Inactive</span>}</td>
              <td className="px-3 py-2"><input aria-label={`${offer.supplier_name || "Supplier"} unit cost for ${targetLabel(offer.variant_id)}`} value={offer.unit_cost} onChange={(event) => setOffer(offer.key, { unit_cost: event.target.value })} type="number" min="0" step="0.01" className="h-9 w-28 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></td>
              <td className="px-3 py-2"><input aria-label={`${offer.supplier_name || "Supplier"} SKU for ${targetLabel(offer.variant_id)}`} value={offer.supplier_sku} onChange={(event) => setOffer(offer.key, { supplier_sku: event.target.value })} placeholder="Optional" className="h-9 w-32 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></td>
              <td className="px-3 py-2"><input aria-label={`${offer.supplier_name || "Supplier"} lead days for ${targetLabel(offer.variant_id)}`} value={offer.lead_time_days} onChange={(event) => setOffer(offer.key, { lead_time_days: event.target.value })} type="number" min="0" step="1" placeholder="—" className="h-9 w-20 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></td>
              <td className="px-3 py-2"><input aria-label={`${offer.supplier_name || "Supplier"} minimum qty for ${targetLabel(offer.variant_id)}`} value={offer.min_order_qty} onChange={(event) => setOffer(offer.key, { min_order_qty: event.target.value })} type="number" min="1" step="1" placeholder="—" className="h-9 w-20 rounded-lg border border-[#dfdfe8] px-2 text-xs outline-none focus:border-[#887bf3]" /></td>
              <td className="px-3 py-2 text-right"><button type="button" aria-label={`Remove ${offer.supplier_name || "supplier"} offer for ${targetLabel(offer.variant_id)}`} onClick={() => removeOffer(offer.key)} className="rounded-lg p-2 text-[#92939d] hover:bg-[#fff4f2] hover:text-[#c2564b]"><X size={14} /></button></td>
            </tr>)}</tbody>
          </table>
        </div>}
      </section>
      <p className="text-[10px] text-[#92939d]">Quotes are independent per supplier and item. Removing an offer does not change costs on existing purchase orders.</p>
    </div>}
    {error && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}
    <div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={onClose}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || loading || suppliers.length === 0}>{busy ? "Saving..." : "Save offers"} <Check size={15} /></Button></div>
  </Modal>;
}

export {
  ProductFormModal,
  VariantsModal,
  SerialsModal,
  SerialLookupModal,
  ModifiersModal,
  CombosModal,
  WarrantyClaimsModal,
  BatchesModal,
  SupplierOffersModal,
  LiveCatalogView,
  LiveInventoryView,
  LiveCategoriesView,
  CategoryFormModal,
};
