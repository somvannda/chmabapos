import { useState, useEffect } from "react";
import { Banknote, BarChart3, Bookmark, Check, ChevronLeft, ChevronRight, CircleDollarSign, Clock3, Copy, Download, Eye, LineChart, Lightbulb, Package, PieChart, QrCode, Receipt, RefreshCw, RotateCcw, Save, Settings2, Sparkles, Table, Tag, TrendingUp, Trash2, WalletCards, X } from "lucide-react";
import { api } from "../api";
import { formatDateTime } from "../lib/dateFormat";
import { Button, Badge, formatCurrencyAmount, IconButton } from "../components/ui";
import { MetricCard } from "./widgets";
import { allowsCapability } from "../lib/capabilities";

const MARGIN_COST_SOURCE_LABELS = {
  serial: "Serial cost",
  weighted_average: "Weighted average",
  batch: "Batch cost",
  variant: "Variant cost",
  product: "Product cost",
};

function PaymentBreakdown() {  return <section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Payment methods</h3><p className="mt-1 text-[11px] text-[#999aa4]">784 transactions</p></div><WalletCards size={17} className="text-[#a1a2ab]" /></div><div className="mt-6 space-y-5">{[{ label: "KHQR", value: "$4,110.20", percent: "47.5%", color: "bg-[#6957f5]", icon: QrCode }, { label: "Cash", value: "$2,768.80", percent: "32.0%", color: "bg-[#c4f27c]", icon: Banknote }].map(({ label, value, percent, color, icon: Icon }) => <div key={label}><div className="flex items-center gap-2"><div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#f6f6f9] text-[#747580]"><Icon size={14} /></div><span className="text-xs font-bold">{label}</span><span className="ml-auto text-xs font-extrabold">{value}</span><span className="w-10 text-right text-[10px] text-[#999aa4]">{percent}</span></div><div className="ml-9 mt-2 h-1.5 overflow-hidden rounded-full bg-[#f0f0f4]"><div className={`h-full rounded-full ${color}`} style={{ width: percent }} /></div></div>)}</div></section>;}

function HourlySales() {  const values = [18, 24, 35, 60, 82, 90, 78, 62, 48, 33, 24, 14];  return <section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Busy hours</h3><p className="mt-1 text-[11px] text-[#999aa4]">Average transactions by hour</p></div><Clock3 size={17} className="text-[#a1a2ab]" /></div><div className="mt-7 flex h-[145px] items-end gap-2 border-b border-[#e9e9ef] px-1">{values.map((value, index) => <div key={index} className="group relative flex h-full flex-1 items-end"><div style={{ height: `${value}%` }} className={`w-full rounded-t-md ${value > 70 ? "bg-[#6957f5]" : "bg-[#dcd9fb]"}`}><span className="absolute -top-5 left-1/2 hidden -translate-x-1/2 text-[9px] font-bold group-hover:block">{value}</span></div></div>)}</div><div className="mt-2 flex justify-between text-[10px] text-[#a1a2ab]"><span>7 AM</span><span>9 AM</span><span>11 AM</span><span>1 PM</span><span>3 PM</span><span>5 PM</span><span>7 PM</span></div></section>;}

function ConditionReportSection({ condition, currency }) {
  const grades = condition.by_grade || [];
  const onHand = condition.on_hand_by_grade || [];
  const batteries = condition.battery || [];
  const suppliers = condition.suppliers || [];
  const batteryTotal = batteries.reduce((sum, row) => sum + Number(row.count || 0), 0);
  return <section className="card-border mt-5 rounded-2xl bg-white p-5 sm:p-6"><div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="text-sm font-extrabold">Condition &amp; graded stock</h3><p className="mt-1 text-[11px] text-[#999aa4]">Graded (used / refurbished) sales, on-hand units, the battery-health mix and supplier outcomes.</p></div><Badge tone="violet" dot>{condition.from_date} → {condition.to_date}</Badge></div><div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">{[{ label: "Graded revenue", value: formatCurrencyAmount(Number(condition.revenue || 0), currency) }, { label: "Cost of graded", value: formatCurrencyAmount(Number(condition.cost || 0), currency) }, { label: "Graded margin", value: formatCurrencyAmount(Number(condition.margin || 0), currency) }, { label: "Margin %", value: `${Number(condition.margin_percent || 0).toFixed(1)}%` }].map((stat) => <div key={stat.label} className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{stat.label}</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{stat.value}</p></div>)}</div><div className="mt-5 grid gap-5 lg:grid-cols-2"><div><p className="text-xs font-extrabold text-[#34353d]">Margin by grade</p>{grades.length === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No graded sales in this period.</p> : <div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Grade</th><th className="py-2 pr-3 text-right">Qty</th><th className="py-2 pr-3 text-right">Revenue</th><th className="py-2 pr-3 text-right">Margin</th><th className="py-2 text-right">%</th></tr></thead><tbody>{grades.map((row, index) => <tr key={`${row.condition_grade ?? "unassessed"}-${index}`} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold capitalize text-[#34353d]">{row.condition_grade || "Unassessed"}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.quantity}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.revenue), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(row.margin), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{Number(row.margin_percent).toFixed(1)}%</td></tr>)}</tbody></table></div>}</div><div><p className="text-xs font-extrabold text-[#34353d]">On hand by grade</p>{onHand.length === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No serial stock on hand.</p> : <div className="mt-3 space-y-2">{onHand.map((row, index) => <div key={`${row.condition_grade ?? "unassessed"}-${index}`} className="flex items-center justify-between rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-2.5 text-xs"><span className="font-semibold capitalize text-[#34353d]">{row.condition_grade || "Unassessed"}</span><span className="flex items-center gap-3 text-[#6b6c76]"><span className="font-extrabold text-[#303139]">{row.units} unit(s)</span><span className="text-[10px] text-[#92939d]">{row.avg_battery_health != null ? `${Math.round(row.avg_battery_health)}% battery` : "battery n/a"}</span></span></div>)}</div>}</div></div><div className="mt-5 grid gap-5 lg:grid-cols-2"><div><p className="text-xs font-extrabold text-[#34353d]">Battery health mix</p>{batteryTotal === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No battery data captured.</p> : <div className="mt-3 space-y-3">{batteries.map((row) => <div key={row.label}><div className="flex items-center justify-between text-xs"><span className="font-bold text-[#4d4e57]">{row.label}</span><span className="font-extrabold">{row.count} <span className="text-[10px] font-semibold text-[#999aa4]">({((Number(row.count) / batteryTotal) * 100).toFixed(0)}%)</span></span></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${(Number(row.count) / batteryTotal) * 100}%` }} /></div></div>)}</div>}</div><div><p className="text-xs font-extrabold text-[#34353d]">Supplier outcomes</p>{suppliers.length === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No supplier-linked serials yet.</p> : <div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Supplier</th><th className="py-2 pr-3 text-right">Units</th><th className="py-2 pr-3 text-right">In stock</th><th className="py-2 pr-3 text-right">Sold</th><th className="py-2 pr-3 text-right">Returned</th><th className="py-2 text-right">Defective</th></tr></thead><tbody>{suppliers.map((row, index) => <tr key={`${row.supplier_id ?? "none"}-${index}`} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]">{row.supplier_name || "Unassigned"}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.units}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.in_stock}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.sold}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.returned}</td><td className="py-2 text-right text-[#c2564b]">{row.defective}</td></tr>)}</tbody></table></div>}</div></div></section>;
}

function CashFlowSection({ report, currency }) {
  const money = (value) => formatCurrencyAmount(Number(value || 0), currency);
  const net = Number(report.net_cash || 0);
  const points = report.series || [];
  const maxAbs = Math.max(...points.map((point) => Math.abs(Number(point.net_cash) || 0)), 1);
  const change = report.previous && Number(report.previous.net_cash) !== 0
    ? ((net - Number(report.previous.net_cash)) / Math.abs(Number(report.previous.net_cash))) * 100
    : null;
  const rows = [
    { label: "Cash sales", value: money(report.cash_sales), detail: "Cash tenders on paid sales" },
    { label: "Cash refunds", value: `− ${money(report.cash_refunds)}`, detail: "Refunds paid out in cash" },
    { label: "Cash expenses", value: `− ${money(report.cash_expenses)}`, detail: "Posted expenses paid from the drawer" },
    { label: "Cash buybacks", value: `− ${money(report.cash_buybacks)}`, detail: "Buybacks paid to the customer" },
  ];
  return <section className="card-border mt-5 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><WalletCards size={16} className="text-[#6957f5]" /> Cash flow</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">Money that actually moved through the drawer. KHQR, bank and card settlements are not cash movements.</p>
      </div>
      <div className="flex items-center gap-2">
        {report.previous && <Badge tone={change == null ? "neutral" : change >= 0 ? "green" : "red"}>{change == null ? "New" : `${change >= 0 ? "▲" : "▼"} ${Math.abs(change).toFixed(1)}% vs previous`}</Badge>}
        <Badge tone="violet" dot>Cash only</Badge>
      </div>
    </div>
    <div className="mt-4 grid gap-3 sm:grid-cols-3">
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">Cash in</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{money(report.cash_in)}</p></div>
      <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">Cash out</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{money(report.cash_out)}</p></div>
      <div className={`rounded-xl border p-4 ${net < 0 ? "border-[#ffd7d2] bg-[#fff5f3]" : "border-[#e9e9ef] bg-[#fafafd]"}`}><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">Net cash</p><p className={`mt-1 text-lg font-extrabold tracking-[-.03em] ${net < 0 ? "text-[#c2564b]" : "text-[#4d7a1f]"}`}>{money(report.net_cash)}</p></div>
    </div>
    <div className="mt-4 grid gap-5 lg:grid-cols-2">
      <div className="space-y-1">
        {rows.map((row) => <div key={row.label} className="flex items-start justify-between gap-4 rounded-xl px-3 py-2.5"><div><p className="text-xs font-semibold text-[#4f5059]">{row.label}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{row.detail}</p></div><p className="shrink-0 text-sm font-semibold text-[#6b6c76]">{row.value}</p></div>)}
      </div>
      {points.length > 1 && <div>
        <p className="text-xs font-extrabold text-[#34353d]">Net cash by day</p>
        <div className="mt-3 flex h-24 items-end gap-1">
          {points.map((point) => {
            const value = Number(point.net_cash) || 0;
            const height = Math.max(2, (Math.abs(value) / maxAbs) * 100);
            return <div key={point.date} className="group relative flex h-full flex-1 items-end" title={`${point.date}: ${money(value)}`}><div className={`w-full rounded-t-sm ${value < 0 ? "bg-[#f2b8b2]" : "bg-[#c4f27c]"}`} style={{ height: `${height}%` }} /></div>;
          })}
        </div>
      </div>}
    </div>
  </section>;
}

function ConsolidatedCashFlowSection({ report }) {
  const currency = report.base_currency_code || "USD";
  const money = (value) => formatCurrencyAmount(Number(value || 0), currency);
  const net = Number(report.net_cash || 0);
  const stores = report.per_store || [];
  const stats = [
    { label: "Cash in", value: money(report.cash_in) },
    { label: "Cash out", value: money(report.cash_out) },
    { label: "Net cash", value: money(report.net_cash), tone: net < 0 ? "text-[#c2564b]" : "text-[#4d7a1f]" },
  ];
  return <section className="card-border mt-5 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><WalletCards size={16} className="text-[#6957f5]" /> Cash flow — all stores</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">{stores.length} store{stores.length === 1 ? "" : "s"} · cash only · amounts in {currency} at the rate on each movement's day</p>
      </div>
      <Badge tone="violet" dot>Cash only</Badge>
    </div>
    <div className="mt-4 grid gap-3 sm:grid-cols-3">
      {stats.map((stat) => <div key={stat.label} className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{stat.label}</p><p className={`mt-1 text-lg font-extrabold tracking-[-.03em] ${stat.tone || "text-[#303139]"}`}>{stat.value}</p></div>)}
    </div>
    {stores.length > 0 && <div className="mt-5 overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">
            <th className="py-2 pr-3">Store</th>
            <th className="py-2 pr-3 text-right">Cash sales</th>
            <th className="py-2 pr-3 text-right">Refunds</th>
            <th className="py-2 pr-3 text-right">Expenses</th>
            <th className="py-2 pr-3 text-right">Buybacks</th>
            <th className="py-2 pr-3 text-right">Cash in</th>
            <th className="py-2 pr-3 text-right">Cash out</th>
            <th className="py-2 text-right">Net cash</th>
          </tr>
        </thead>
        <tbody>
          {stores.map((store) => <tr key={store.store_id} className="border-b border-[#f5f5f8]">
            <td className="py-2 pr-3 font-semibold text-[#34353d]">{store.store_name}<span className="ml-1.5 text-[10px] font-normal text-[#a1a2ab]">{store.currency_code}</span></td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_sales)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_refunds)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_expenses)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_buybacks)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_in)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cash_out)}</td>
            <td className={`py-2 text-right font-extrabold ${Number(store.net_cash) < 0 ? "text-[#c2564b]" : "text-[#303139]"}`}>{money(store.net_cash)}</td>
          </tr>)}
        </tbody>
      </table>
    </div>}
    <p className="mt-3 text-[10px] text-[#92939d]">Company-wide costs without a store are not attributed to a drawer and are excluded. Digital settlements are not cash movements.</p>
  </section>;
}

function ConsolidatedProfitLossSection({ report }) {
  const currency = report.base_currency_code || "USD";
  const money = (value) => formatCurrencyAmount(Number(value || 0), currency);
  const net = Number(report.net_profit || 0);
  const stores = report.per_store || [];
  const stats = [
    { label: "Revenue", value: money(report.revenue) },
    { label: "Gross profit", value: money(report.gross_profit) },
    { label: "Operating expenses", value: money(report.expenses_total) },
    { label: "Net profit", value: money(report.net_profit), tone: net < 0 ? "text-[#c2564b]" : "text-[#4d7a1f]" },
  ];
  return <section className="card-border mt-5 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><CircleDollarSign size={16} className="text-[#6957f5]" /> Profit &amp; loss — all stores</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">{stores.length} store{stores.length === 1 ? "" : "s"} · amounts in {currency} · translated at the rate effective when each sale or cost occurred</p>
      </div>
      <Badge tone={net >= 0 ? "green" : "red"} dot>{net >= 0 ? "Profit" : "Loss"}</Badge>
    </div>
    <div className="mt-4 grid gap-3 sm:grid-cols-4">
      {stats.map((stat) => <div key={stat.label} className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{stat.label}</p><p className={`mt-1 text-lg font-extrabold tracking-[-.03em] ${stat.tone || "text-[#303139]"}`}>{stat.value}</p></div>)}
    </div>
    {stores.length > 0 && <div className="mt-5 overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">
            <th className="py-2 pr-3">Store</th>
            <th className="py-2 pr-3 text-right">Revenue</th>
            <th className="py-2 pr-3 text-right">Cost of goods</th>
            <th className="py-2 pr-3 text-right">Gross profit</th>
            <th className="py-2 pr-3 text-right">Warranty</th>
            <th className="py-2 pr-3 text-right">Credits</th>
            <th className="py-2 pr-3 text-right">Write-offs</th>
            <th className="py-2 pr-3 text-right">Expenses</th>
            <th className="py-2 pr-3 text-right">Unpaid bills</th>
            <th className="py-2 text-right">Net profit</th>
          </tr>
        </thead>
        <tbody>
          {stores.map((store) => <tr key={store.store_id} className="border-b border-[#f5f5f8]">
            <td className="py-2 pr-3 font-semibold text-[#34353d]">{store.store_name}<span className="ml-1.5 text-[10px] font-normal text-[#a1a2ab]">{store.currency_code}</span></td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.revenue)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.cost_of_goods)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.gross_profit)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.warranty_claims)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.warranty_supplier_credits)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.write_offs)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.expenses)}</td>
            <td className="py-2 pr-3 text-right text-[#6b6c76]">{money(store.accrued_bills)}</td>
            <td className={`py-2 text-right font-extrabold ${Number(store.net_profit) < 0 ? "text-[#c2564b]" : "text-[#303139]"}`}>{money(store.net_profit)}</td>
          </tr>)}
        </tbody>
      </table>
    </div>}
    {Number(report.company_expenses || 0) > 0 && <p className="mt-3 text-[10px] text-[#92939d]">Includes {money(report.company_expenses)} of company-wide expenses not allocated to a store.</p>}
  </section>;
}

function ProfitLossSection({ report, currency }) {
  const money = (value) => formatCurrencyAmount(Number(value || 0), currency);
  const percentChange = (current, previous) => {
    const currentValue = Number(current) || 0;
    const previousValue = Number(previous) || 0;
    if (!previousValue) return currentValue === 0 ? 0 : null;
    return ((currentValue - previousValue) / Math.abs(previousValue)) * 100;
  };
  const change = report.previous ? percentChange(report.net_profit, report.previous.net_profit) : null;
  const categories = report.by_category || [];
  const series = report.series || [];
  const maxSeries = Math.max(...series.map((point) => Math.abs(Number(point.net_profit) || 0)), 1);
  const statement = [
    { label: "Revenue (net of refunds)", value: money(report.net_revenue), detail: `${money(report.gross_sales)} sales − ${money(report.refunds)} refunds`, strong: false },
    { label: "Cost of goods sold", value: `− ${money(report.cost_of_goods)}`, detail: "The cost frozen on each sold unit", strong: false },
    { label: "Gross profit", value: money(report.gross_profit), detail: `${Number(report.gross_margin_percent || 0).toFixed(1)}% of revenue`, strong: true },
    { label: "Warranty claims", value: `− ${money(report.warranty_claims)}`, detail: "Repairs and replacements, on the day the claim is resolved", strong: false },
    ...(Number(report.warranty_supplier_credits || 0) > 0 ? [{ label: "Supplier warranty credits", value: `+ ${money(report.warranty_supplier_credits)}`, detail: "Credits received from suppliers for warranty work", strong: false }] : []),
    { label: "Stock written off", value: `− ${money(report.write_offs)}`, detail: "Scrapped units and stock adjustments", strong: false },
    { label: "Contribution", value: money(report.contribution_profit), detail: `${Number(report.contribution_margin_percent || 0).toFixed(1)}% of revenue — after warranty and write-offs`, strong: true },
    { label: "Operating expenses", value: `− ${money(report.expenses_total)}`, detail: `${report.expense_count || 0} posted cost${Number(report.expense_count) === 1 ? "" : "s"}`, strong: false },
    { label: "Unpaid bills (accrued)", value: `− ${money(report.accrued_bills)}`, detail: `${report.accrued_bill_count || 0} open bill${Number(report.accrued_bill_count) === 1 ? "" : "s"} issued this period`, strong: false },
    { label: "Net profit", value: money(report.net_profit), detail: `${Number(report.net_margin_percent || 0).toFixed(1)}% of revenue`, strong: true },
  ];
  return <section className="card-border mt-5 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><CircleDollarSign size={16} className="text-[#6957f5]" /> Profit &amp; loss</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">Revenue − cost of goods − warranty claims − stock written off − operating expenses and unpaid bills. Stock purchases are not counted here; their cost enters when the unit is sold.</p>
      </div>
      <div className="flex items-center gap-2">
        {report.previous && <Badge tone={change == null ? "neutral" : change >= 0 ? "green" : "red"}>{change == null ? "New" : `${change >= 0 ? "▲" : "▼"} ${Math.abs(change).toFixed(1)}% vs previous`}</Badge>}
        <Badge tone={Number(report.net_profit) >= 0 ? "green" : "red"} dot>{Number(report.net_profit) >= 0 ? "Profit" : "Loss"}</Badge>
      </div>
    </div>
    <div className="mt-5 grid gap-5 lg:grid-cols-[1.15fr_0.85fr]">
      <div className="space-y-1">
        {statement.map((row) => <div key={row.label} className={`flex items-start justify-between gap-4 rounded-xl px-3 py-2.5 ${row.strong ? "bg-[#fafafd]" : ""}`}><div><p className={`text-xs ${row.strong ? "font-extrabold text-[#303139]" : "font-semibold text-[#4f5059]"}`}>{row.label}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{row.detail}</p></div><p className={`shrink-0 text-sm ${row.strong ? "font-extrabold text-[#303139]" : "font-semibold text-[#6b6c76]"} ${row.label === "Net profit" && Number(report.net_profit) < 0 ? "text-[#c2564b]" : ""}`}>{row.value}</p></div>)}
      </div>
      <div>
        <p className="text-xs font-extrabold text-[#34353d]">Where the money went</p>
        {categories.length === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No operating expenses recorded in this period. Add them in Expenses so this statement shows the full picture.</p> : <div className="mt-3 space-y-2">
          {categories.slice(0, 7).map((row) => <div key={row.category_id || row.category_name}>
            <div className="flex items-center justify-between gap-3 text-xs"><span className="truncate font-semibold text-[#4f5059]">{row.category_name}</span><span className="shrink-0 font-extrabold text-[#303139]">{money(row.amount)}<span className="ml-1 text-[10px] font-semibold text-[#a1a2ab]">{Number(row.share_percent || 0).toFixed(0)}%</span></span></div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${Math.max(2, Number(row.share_percent || 0))}%` }} /></div>
          </div>)}
        </div>}
      </div>
    </div>
    {series.length > 1 && <div className="mt-5 border-t border-[#f0f0f3] pt-4">
      <div className="flex items-center justify-between"><p className="text-xs font-extrabold text-[#34353d]">Net profit by {report.series_granularity === "month" ? "month" : "day"}</p><p className="text-[10px] text-[#a1a2ab]">{report.from_date} → {report.to_date}</p></div>
      <div className="mt-3 flex h-24 items-end gap-1">
        {series.map((point) => {
          const value = Number(point.net_profit) || 0;
          const height = Math.max(2, (Math.abs(value) / maxSeries) * 100);
          return <div key={point.period} className="group relative flex h-full flex-1 items-end" title={`${point.period}: ${money(value)}`}>
            <div className={`w-full rounded-t-sm ${value < 0 ? "bg-[#f2b8b2]" : "bg-[#c4f27c]"}`} style={{ height: `${height}%` }} />
          </div>;
        })}
      </div>
    </div>}
  </section>;
}

function ReservationsReportSection({ reservations, currency }) {
  const rows = reservations?.rows || [];
  if (!rows.length) return null;
  const stats = [{ label: "Open pickups", value: reservations.open_count }, { label: "Deposits held", value: formatCurrencyAmount(Number(reservations.deposits_held || 0), currency) }, { label: "Balances due", value: formatCurrencyAmount(Number(reservations.balances_due || 0), currency) }, { label: "Overdue", value: reservations.overdue_count }];
  return <section className="mt-6 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="flex items-center justify-between"><h3 className="text-lg font-extrabold tracking-[-.03em]">Reservations</h3><span className="text-[11px] font-semibold text-[#92939d]">Open pickups</span></div><div className="mt-4 grid gap-3 sm:grid-cols-4">{stats.map((stat) => <div key={stat.label} className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{stat.label}</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{stat.value}</p></div>)}</div><div className="mt-4 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Order</th><th className="py-2 pr-3">Customer</th><th className="py-2 pr-3">Pickup</th><th className="py-2 pr-3 text-right">Deposit</th><th className="py-2 pr-3 text-right">Balance</th><th className="py-2 text-right">Total</th></tr></thead><tbody>{rows.map((row) => <tr key={row.order_id} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]">{row.order_number}{row.overdue && <span className="ml-2 rounded bg-[#fff5f3] px-1.5 py-0.5 text-[9px] font-bold text-[#c2564b]">Overdue</span>}{row.payment_failed && <span className="ml-2 rounded bg-[#fff5f3] px-1.5 py-0.5 text-[9px] font-bold text-[#c2564b]">Payment failed</span>}</td><td className="py-2 pr-3 text-[#6b6c76]">{row.customer_name || "Walk-in"}</td><td className="py-2 pr-3 text-[#6b6c76]">{row.pickup_at ? formatDateTime(row.pickup_at) : "—"}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.amount_paid), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#b7791f]">{formatCurrencyAmount(Number(row.balance_due), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.total), currency)}</td></tr>)}</tbody></table></div></section>;
}

const CUSTOM_METRICS = [
  { key: "revenue", label: "Revenue", kind: "money" },
  { key: "cost", label: "Cost", kind: "money" },
  { key: "margin", label: "Margin", kind: "money" },
  { key: "margin_percent", label: "Margin %", kind: "percent" },
  { key: "quantity", label: "Quantity", kind: "number" },
  { key: "transactions", label: "Transactions", kind: "number" },
  { key: "items_sold", label: "Items sold", kind: "number" },
  { key: "avg_unit_price", label: "Avg unit price", kind: "money" },
];
const CUSTOM_DIMENSIONS = [
  { key: "product", label: "Product" },
  { key: "category", label: "Category" },
  { key: "variant", label: "Variant" },
  { key: "day", label: "Day" },
  { key: "payment_method", label: "Payment method" },
  { key: "order_type", label: "Order type" },
  { key: "source", label: "Source" },
];
const CUSTOM_PRESETS = [
  { label: "Today", range: () => { const d = new Date(); const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; return { from: iso(d), to: iso(d) }; } },
  { label: "Last 7 days", range: () => { const to = new Date(); const from = new Date(); from.setDate(to.getDate() - 6); const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; return { from: iso(from), to: iso(to) }; } },
  { label: "Last 30 days", range: () => { const to = new Date(); const from = new Date(); from.setDate(to.getDate() - 29); const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; return { from: iso(from), to: iso(to) }; } },
  { label: "This month", range: () => { const d = new Date(); const iso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`; return { from: iso(new Date(d.getFullYear(), d.getMonth(), 1)), to: iso(d) }; } },
  { label: "All time", range: () => ({ from: "1970-01-01", to: null }) },
];
const CHART_TYPES = [
  { key: "table", label: "Table", icon: Table },
  { key: "bar", label: "Bar", icon: BarChart3 },
  { key: "line", label: "Line", icon: LineChart },
  { key: "donut", label: "Donut", icon: PieChart },
];
const CUSTOM_TEMPLATES = [
  { key: "best-sellers", label: "Best sellers", metrics: ["revenue", "quantity"], dimensions: ["product"], sortBy: "revenue", sortDir: "desc", topN: "10", compare: false },
  { key: "loss-leaders", label: "Loss leaders", metrics: ["revenue", "margin", "margin_percent"], dimensions: ["product"], sortBy: "margin_percent", sortDir: "asc", topN: "10", compare: false },
  { key: "payment-mix", label: "Payment mix", metrics: ["revenue", "transactions"], dimensions: ["payment_method"], sortBy: "revenue", sortDir: "desc", topN: "", compare: false },
  { key: "category-margin", label: "Category margin", metrics: ["revenue", "margin", "margin_percent"], dimensions: ["category"], sortBy: "revenue", sortDir: "desc", topN: "", compare: false },
  { key: "hourly-trends", label: "Daily trends", metrics: ["revenue", "transactions"], dimensions: ["day"], sortBy: "revenue", sortDir: "asc", topN: "", compare: true },
  { key: "source-split", label: "Source split", metrics: ["revenue", "quantity"], dimensions: ["source"], sortBy: "revenue", sortDir: "desc", topN: "", compare: false },
];

function formatMetric(value, kind, currency) {
  if (value == null || value === "") return "—";
  if (kind === "money") return formatCurrencyAmount(Number(value), currency);
  if (kind === "percent") return `${Number(value).toFixed(1)}%`;
  return Number(value).toLocaleString();
}

function CustomReportBuilder({ token, storeId, currency, notify }) {
  const [metrics, setMetrics] = useState(["revenue", "quantity"]);
  const [dimensions, setDimensions] = useState(["product"]);
  const [period, setPeriod] = useState(CUSTOM_PRESETS[3].range());
  const [periodLabel, setPeriodLabel] = useState("This month");
  const [chartType, setChartType] = useState("bar");
  const [filters, setFilters] = useState({ category: "", product: "", payment_method: "", order_type: "", source: "" });
  const [sortBy, setSortBy] = useState("revenue");
  const [sortDir, setSortDir] = useState("desc");
  const [topN, setTopN] = useState("");
  const [compare, setCompare] = useState(false);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [savedName, setSavedName] = useState("");
  const [savedConfigs, setSavedConfigs] = useState([]);
  const [aiQuery, setAiQuery] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [aiExplanation, setAiExplanation] = useState("");
  const [insights, setInsights] = useState("");
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [showPct, setShowPct] = useState(false);
  const [linkCopied, setLinkCopied] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem("chmaba.custom_reports");
      setSavedConfigs(raw ? JSON.parse(raw) : []);
    } catch {
      setSavedConfigs([]);
    }
  }, []);

  const toggle = (list, setList, key) => {
    if (list.includes(key)) {
      if (list.length === 1) return;
      setList(list.filter((k) => k !== key));
    } else {
      setList([...list, key]);
    }
  };

  const buildParams = (m = metrics, d = dimensions, p = period, f = filters, sb = sortBy, sd = sortDir, tn = topN, cmp = compare) => {
    const params = { metrics: m.join(","), group_by: d.join(","), sort_by: sb, sort_dir: sd };
    if (p.from) params.from_date = p.from;
    if (p.to) params.to_date = p.to;
    if (f.category) params.categories = f.category;
    if (f.product) params.products = f.product;
    if (f.payment_method) params.payment_methods = f.payment_method;
    if (f.order_type) params.order_types = f.order_type;
    if (f.source) params.sources = f.source;
    if (tn && !isNaN(parseInt(tn, 10))) params.top_n = parseInt(tn, 10);
    if (cmp) params.compare = "true";
    return params;
  };

  const load = async (m, d, p, f, sb, sd, tn, cmp) => {
    setLoading(true);
    setError("");
    try {
      const result = await api.customReport(token, storeId, buildParams(m, d, p, f, sb, sd, tn, cmp));
      setData(result);
    } catch (e) {
      setError(e.message || "Could not load custom report");
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (token && storeId) load();
  }, [token, storeId]);

  useEffect(() => {
    if (token && storeId) {
      const t = setTimeout(() => load(metrics, dimensions, period, filters, sortBy, sortDir, topN, compare), 350);
      return () => clearTimeout(t);
    }
  }, [metrics, dimensions, period, filters, sortBy, sortDir, topN, compare]);

  const saveConfig = () => {
    const name = savedName.trim() || `Report ${savedConfigs.length + 1}`;
    const config = { id: Date.now().toString(), name, metrics, dimensions, chartType, period, periodLabel, filters, sortBy, sortDir, topN, compare };
    const next = [...savedConfigs, config];
    setSavedConfigs(next);
    localStorage.setItem("chmaba.custom_reports", JSON.stringify(next));
    setSavedName("");
    notify(`Saved report "${name}"`);
  };

  const loadConfig = (config) => {
    setMetrics(config.metrics);
    setDimensions(config.dimensions);
    setChartType(config.chartType);
    setPeriod(config.period);
    setPeriodLabel(config.periodLabel);
    setFilters(config.filters || { category: "", product: "", payment_method: "", order_type: "", source: "" });
    setSortBy(config.sortBy || "revenue");
    setSortDir(config.sortDir || "desc");
    setTopN(config.topN || "");
    setCompare(config.compare || false);
    load(config.metrics, config.dimensions, config.period, config.filters || {}, config.sortBy || "revenue", config.sortDir || "desc", config.topN || "", config.compare || false);
  };

  const deleteConfig = (id) => {
    const next = savedConfigs.filter((c) => c.id !== id);
    setSavedConfigs(next);
    localStorage.setItem("chmaba.custom_reports", JSON.stringify(next));
  };

  const pinToDashboard = () => {
    try {
      const raw = localStorage.getItem("chmaba.pinned_reports") || "[]";
      const pinned = JSON.parse(raw);
      if (pinned.find((p) => p.id === savedName.trim() || p.metrics.join() === metrics.join())) {
        notify("A similar report is already pinned.");
        return;
      }
      pinned.push({ id: Date.now().toString(), name: savedName.trim() || "Custom report", metrics, dimensions, chartType, period, periodLabel, filters, sortBy, sortDir, topN, compare });
      localStorage.setItem("chmaba.pinned_reports", JSON.stringify(pinned));
      notify("Pinned to dashboard.");
    } catch {
      notify("Could not pin report.");
    }
  };

  const exportCSV = () => {
    if (!data?.rows?.length) return;
    const headers = ["Label", ...metrics.map((m) => CUSTOM_METRICS.find((x) => x.key === m)?.label || m)];
    const rows = data.rows.map((r) => [r.label, ...metrics.map((m) => {
      const raw = r[m];
      return typeof raw === "string" ? `"${raw.replace(/"/g, '""')}"` : raw;
    })]);
    const csv = [headers, ...rows].map((row) => row.join(",")).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `custom-report-${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runAI = async () => {
    const q = aiQuery.trim();
    if (!q) return;
    setAiLoading(true);
    setAiExplanation("");
    try {
      const result = await api.customReportAI(token, storeId, q);
      if (result.metrics) setMetrics(result.metrics);
      if (result.group_by) setDimensions(result.group_by);
      if (result.filters) {
        setFilters({
          category: result.filters.category || "",
          product: result.filters.product || "",
          payment_method: result.filters.payment_method || "",
          order_type: result.filters.order_type || "",
          source: result.filters.source || "",
        });
      }
      if (result.sort_by) { setSortBy(result.sort_by); setSortDir(result.sort_dir); }
      if (result.top_n) setTopN(String(result.top_n));
      if (result.from_date || result.to_date) {
        setPeriod({ from: result.from_date || period.from, to: result.to_date || period.to });
        setPeriodLabel("Custom");
      }
      setAiExplanation(result.explanation || "");
      load(result.metrics, result.group_by, { from: result.from_date || period.from, to: result.to_date || period.to }, result.filters ? { category: result.filters.category || "", product: result.filters.product || "", payment_method: result.filters.payment_method || "", order_type: result.filters.order_type || "", source: result.filters.source || "" } : {}, result.sort_by || sortBy, result.sort_dir || sortDir, result.top_n ? String(result.top_n) : "", compare);
    } catch (e) {
      setError(e.message || "AI could not build the report.");
    } finally {
      setAiLoading(false);
    }
  };

  const runInsights = async () => {
    if (!data?.rows?.length) { notify("Load a report first to get insights."); return; }
    setInsightsLoading(true);
    setInsights("");
    try {
      const result = await api.customReportInsights(token, storeId, { metrics, group_by: dimensions, rows: data.rows, totals: data.totals, previous_rows: data.previous_rows || null, previous_totals: data.previous_totals || null, from_date: period.from, to_date: period.to });
      setInsights(result.insights || "");
    } catch (e) {
      setInsights("");
      notify(e.message || "Could not generate insights.");
    } finally {
      setInsightsLoading(false);
    }
  };

  const applyTemplate = (tpl) => {
    setMetrics(tpl.metrics);
    setDimensions(tpl.dimensions);
    setSortBy(tpl.sortBy);
    setSortDir(tpl.sortDir);
    setTopN(tpl.topN);
    setCompare(tpl.compare);
    setInsights("");
    load(tpl.metrics, tpl.dimensions, period, filters, tpl.sortBy, tpl.sortDir, tpl.topN, tpl.compare);
  };

  const copyShareLink = async () => {
    const config = { m: metrics, d: dimensions, p: period, pl: periodLabel, f: filters, sb: sortBy, sd: sortDir, tn: topN, c: compare, ct: chartType };
    const hash = btoa(unescape(encodeURIComponent(JSON.stringify(config))));
    const url = `${window.location.origin}${window.location.pathname}#report=${hash}`;
    try {
      await navigator.clipboard.writeText(url);
      setLinkCopied(true);
      notify("Share link copied to clipboard.");
      setTimeout(() => setLinkCopied(false), 2000);
    } catch {
      notify("Could not copy link.");
    }
  };

  const rows = data?.rows || [];
  const totals = data?.totals || {};
  const prevRows = data?.previous_rows || [];
  const prevTotals = data?.previous_totals || {};
  const primaryMetric = metrics[0];
  const primaryKind = CUSTOM_METRICS.find((m) => m.key === primaryMetric)?.kind || "money";
  const maxValue = Math.max(...rows.map((r) => Number(r[primaryMetric])), 0);

  const pctChange = (cur, prev) => {
    const c = Number(cur) || 0;
    const p = Number(prev) || 0;
    if (p === 0) return c === 0 ? 0 : null;
    return ((c - p) / p) * 100;
  };
  const ChangeBadge = ({ value }) => {
    if (value == null) return <span className="text-[10px] text-[#bdbec7]">—</span>;
    const up = value >= 0;
    return <span className={`inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-extrabold ${up ? "bg-[#e8f7e4] text-[#2e9e4f]" : "bg-[#ffecea] text-[#d8524a]"}`}>{up ? "▲" : "▼"} {Math.abs(value).toFixed(1)}%</span>;
  };

  const renderChart = () => {
    if (!rows.length) return <p className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-8 text-center text-[11px] text-[#92939d]">No data for this selection.</p>;
    const metricColors = ["#6957f5", "#c4f27c", "#ff8fab", "#ffd166", "#8ecae6", "#b7b2ff", "#a3b18a", "#ffb4a2"];
    if (chartType === "table") {
      const grandTotal = Number(totals[primaryMetric]) || 0;
      return <div className="overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">{dimensions.map((d) => CUSTOM_DIMENSIONS.find((x) => x.key === d)?.label || d).join(" / ")}</th>{metrics.map((m) => <th key={m} className="py-2 pr-3 text-right">{CUSTOM_METRICS.find((x) => x.key === m)?.label}</th>)}{showPct && <th className="py-2 pr-3 text-right">% of total</th>}{compare && <th className="py-2 pr-3 text-right">Δ</th>}</tr></thead><tbody>{rows.map((row) => { const prev = prevRows.find((p) => p.key === row.key); const pct = grandTotal > 0 ? ((Number(row[primaryMetric]) || 0) / grandTotal) * 100 : 0; return <tr key={row.key} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]">{row.label}</td>{metrics.map((m) => <td key={m} className="py-2 pr-3 text-right text-[#6b6c76]">{formatMetric(row[m], CUSTOM_METRICS.find((x) => x.key === m)?.kind, currency)}</td>)}{showPct && <td className="py-2 pr-3 text-right text-[11px] font-bold text-[#6957f5]">{pct.toFixed(1)}%</td>}{compare && <td className="py-2 pr-3 text-right"><ChangeBadge value={pctChange(row[primaryMetric], prev?.[primaryMetric])} /></td>}</tr>; })}</tbody>{totals[primaryMetric] != null && <tfoot><tr className="border-t-2 border-[#17181c] text-[11px] font-extrabold"><td className="py-2 pr-3">Total</td>{metrics.map((m) => <td key={m} className="py-2 pr-3 text-right text-[#17181c]">{formatMetric(totals[m], CUSTOM_METRICS.find((x) => x.key === m)?.kind, currency)}</td>)}{showPct && <td className="py-2 pr-3 text-right text-[#17181c]">100%</td>}{compare && <td className="py-2 pr-3 text-right"><ChangeBadge value={pctChange(totals[primaryMetric], prevTotals[primaryMetric])} /></td>}</tr></tfoot>}</table></div>;
    }
    if (chartType === "bar") {
      const useMetrics = metrics.length > 1 ? metrics : [primaryMetric];
      const maxAcross = Math.max(...rows.flatMap((r) => useMetrics.map((m) => Number(r[m]) || 0)), 0);
      return <div className="space-y-3">{rows.slice(0, 15).map((row) => { const prev = prevRows.find((p) => p.key === row.key); return <div key={row.key}><div className="flex items-center justify-between text-xs"><span className="truncate font-semibold text-[#34353d]">{row.label}</span><span className="ml-3 flex shrink-0 items-center gap-1.5"><span className="font-extrabold">{formatMetric(row[primaryMetric], primaryKind, currency)}</span>{compare && <ChangeBadge value={pctChange(row[primaryMetric], prev?.[primaryMetric])} />}</span></div>{useMetrics.length > 1 ? <div className="mt-1.5 space-y-1">{useMetrics.map((m, mi) => { const val = Number(row[m]) || 0; const pct = maxAcross ? (val / maxAcross) * 100 : 0; const kind = CUSTOM_METRICS.find((x) => x.key === m)?.kind || "money"; return <div key={m} className="flex items-center gap-2"><span className="w-20 shrink-0 truncate text-[10px] text-[#858690]">{CUSTOM_METRICS.find((x) => x.key === m)?.label}</span><div className="h-2 flex-1 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: metricColors[mi % metricColors.length] }} /></div><span className="w-16 shrink-0 text-right text-[10px] font-bold text-[#4f5059]">{formatMetric(val, kind, currency)}</span></div>; })}</div> : (() => { const val = Number(row[primaryMetric]) || 0; const pct = maxValue ? (val / maxValue) * 100 : 0; return <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#6957f5] transition-all" style={{ width: `${pct}%` }} /></div>; })()}</div>; })}</div>;
    }
    if (chartType === "line") {
      const w = 100, h = 36, pad = 4;
      const pts = rows.slice(0, 30).map((row, i) => { const x = pad + (i / Math.max(rows.length - 1, 1)) * (w - pad * 2); const y = h - pad - (maxValue ? (Number(row[primaryMetric]) / maxValue) * (h - pad * 2) : 0); return `${x.toFixed(2)},${y.toFixed(2)}`; }).join(" ");
      return <svg viewBox={`0 0 ${w} ${h}`} className="w-full" style={{ height: 160 }} preserveAspectRatio="none"><polyline points={pts} fill="none" stroke="#6957f5" strokeWidth="0.6" vectorEffect="non-scaling-stroke" /><polyline points={`${pad},${h - pad} ${pts} ${w - pad},${h - pad}`} fill="#edeaff" stroke="none" opacity="0.5" /></svg>;
    }
    if (chartType === "donut") {
      const total = rows.reduce((s, r) => s + (Number(r[primaryMetric]) || 0), 0);
      let acc = 0;
      const colors = ["#6957f5", "#c4f27c", "#ffd166", "#ff8fab", "#8ecae6", "#b7b2ff", "#a3b18a", "#ffb4a2"];
      const segs = rows.slice(0, 8).map((row, i) => { const frac = total ? (Number(row[primaryMetric]) / total) : 0; const start = acc; acc += frac; return { row, start, frac, color: colors[i % colors.length] }; });
      const r = 16, c = 24, stroke = 10;
      return <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-start"><svg viewBox="0 0 48 48" className="w-44 shrink-0">{segs.map((seg) => { const c1 = 2 * Math.PI * seg.start; const c2 = 2 * Math.PI * (seg.start + seg.frac); const large = seg.frac > 0.5 ? 1 : 0; const x1 = c + r * Math.cos(c1 - Math.PI / 2); const y1 = c + r * Math.sin(c1 - Math.PI / 2); const x2 = c + r * Math.cos(c2 - Math.PI / 2); const y2 = c + r * Math.sin(c2 - Math.PI / 2); if (seg.frac >= 0.999) return <circle key={seg.row.key} cx={c} cy={c} r={r} fill="none" stroke={seg.color} strokeWidth={stroke} />; return <path key={seg.row.key} d={`M ${x1} ${y1} A ${r} ${r} 0 ${large} 1 ${x2} ${y2}`} fill="none" stroke={seg.color} strokeWidth={stroke} />; })}</svg><div className="w-full space-y-1.5">{segs.map((seg) => <div key={seg.row.key} className="flex items-center gap-2 text-xs"><span className="h-2.5 w-2.5 rounded-full" style={{ background: seg.color }} /><span className="truncate font-semibold text-[#34353d]">{seg.row.label}</span><span className="ml-auto font-extrabold">{formatMetric(seg.row[primaryMetric], primaryKind, currency)}</span></div>)}</div></div>;
    }
    return null;
  };

  const filterFields = [
    { key: "category", label: "Category", placeholder: "e.g. Electronics" },
    { key: "product", label: "Product", placeholder: "e.g. T-Shirt" },
    { key: "payment_method", label: "Payment", placeholder: "e.g. cash,card" },
    { key: "order_type", label: "Order type", placeholder: "e.g. dine_in" },
    { key: "source", label: "Source", placeholder: "e.g. pos,online" },
  ];

  return <section className="card-border mt-6 rounded-2xl bg-white p-5 sm:p-6">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h3 className="flex items-center gap-2 text-sm font-extrabold"><Settings2 size={16} className="text-[#6957f5]" /> Custom report</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">Describe it in plain English, or build it manually. Save, export, and pin any view.</p>
      </div>
      <div className="flex gap-1.5 rounded-xl border border-[#e4e4eb] p-1">{CHART_TYPES.map(({ key, label, icon: Icon }) => <button key={key} onClick={() => setChartType(key)} className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-bold transition ${chartType === key ? "bg-[#17181c] text-white" : "text-[#858690] hover:bg-[#efeff4]"}`}><Icon size={13} /> <span className="hidden sm:inline">{label}</span></button>)}</div>
    </div>

    <div className="mt-4 flex flex-col gap-2 rounded-xl border border-[#e4e4eb] bg-[#fbfbfd] p-3 sm:flex-row">
      <input value={aiQuery} onChange={(e) => setAiQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && runAI()} placeholder="Ask Chmaba: e.g. top 5 products by margin in Electronics this month" className="flex-1 rounded-lg border border-[#e4e4eb] bg-white px-3 py-2 text-xs outline-none focus:border-[#6957f5]" />
      <Button size="sm" onClick={runAI} disabled={aiLoading}>{aiLoading ? "Building…" : <>✨ Build with AI</>}</Button>
    </div>
    {aiExplanation && <p className="mt-2 rounded-lg bg-[#edeaff] px-3 py-2 text-[11px] text-[#5a4bc7]">{aiExplanation}</p>}

    <div className="mt-4">
      <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Quick templates</p>
      <div className="mt-2 flex flex-wrap gap-1.5">{CUSTOM_TEMPLATES.map((tpl) => <button key={tpl.key} onClick={() => applyTemplate(tpl)} className="rounded-full px-3 py-1.5 text-[11px] font-bold transition bg-[#f6f6f9] text-[#6b6c76] hover:bg-[#6957f5] hover:text-white">{tpl.label}</button>)}</div>
    </div>

    <div className="mt-5 grid gap-5 lg:grid-cols-2">
      <div>
        <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Metrics</p>
        <div className="mt-2 flex flex-wrap gap-1.5">{CUSTOM_METRICS.map((m) => <button key={m.key} onClick={() => toggle(metrics, setMetrics, m.key)} className={`rounded-full px-3 py-1.5 text-[11px] font-bold transition ${metrics.includes(m.key) ? "bg-[#6957f5] text-white" : "bg-[#f6f6f9] text-[#6b6c76] hover:bg-[#efeff4]"}`}>{m.label}</button>)}</div>
      </div>
      <div>
        <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Group by</p>
        <div className="mt-2 flex flex-wrap gap-1.5">{CUSTOM_DIMENSIONS.map((d) => <button key={d.key} onClick={() => toggle(dimensions, setDimensions, d.key)} className={`rounded-full px-3 py-1.5 text-[11px] font-bold transition ${dimensions.includes(d.key) ? "bg-[#17181c] text-white" : "bg-[#f6f6f9] text-[#6b6c76] hover:bg-[#efeff4]"}`}>{d.label}</button>)}</div>
      </div>
    </div>

    <div className="mt-5">
      <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Filters</p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {filterFields.map((f) => <div key={f.key}><label className="text-[10px] font-bold text-[#858690]">{f.label}</label><input value={filters[f.key]} onChange={(e) => setFilters({ ...filters, [f.key]: e.target.value })} placeholder={f.placeholder} className="mt-0.5 w-full rounded-lg border border-[#e4e4eb] px-2.5 py-1.5 text-[11px] outline-none focus:border-[#6957f5]" /></div>)}
      </div>
    </div>

    <div className="mt-4 flex flex-wrap items-center gap-3">
      <div className="flex items-center gap-1.5 text-[11px]"><span className="font-bold text-[#858690]">Sort</span><select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="rounded-lg border border-[#e4e4eb] bg-white px-2 py-1 text-[11px] outline-none">{CUSTOM_METRICS.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}</select><button onClick={() => setSortDir(sortDir === "desc" ? "asc" : "desc")} className="rounded-lg border border-[#e4e4eb] px-2 py-1 text-[11px] font-bold">{sortDir === "desc" ? "↓ Desc" : "↑ Asc"}</button></div>
      <div className="flex items-center gap-1.5 text-[11px]"><span className="font-bold text-[#858690]">Top</span><input value={topN} onChange={(e) => setTopN(e.target.value)} placeholder="all" className="w-16 rounded-lg border border-[#e4e4eb] px-2 py-1 text-[11px] outline-none" /></div>
      <label className="flex items-center gap-1.5 text-[11px] font-bold text-[#858690]"><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} className="h-3.5 w-3.5 accent-[#6957f5]" /> Compare to previous period</label>
      {chartType === "table" && <label className="flex items-center gap-1.5 text-[11px] font-bold text-[#858690]"><input type="checkbox" checked={showPct} onChange={(e) => setShowPct(e.target.checked)} className="h-3.5 w-3.5 accent-[#6957f5]" /> % of total</label>}
      <Button size="sm" variant="outline" onClick={runInsights} disabled={insightsLoading || !rows.length}>{insightsLoading ? "Analyzing…" : <><Lightbulb size={13} /> Insights</>}</Button>
      <Button size="sm" variant="outline" onClick={copyShareLink}>{linkCopied ? <><Check size={13} /> Copied</> : <><Copy size={13} /> Share</>}</Button>
    </div>

    <div className="mt-4 flex flex-wrap items-center gap-2">
      {CUSTOM_PRESETS.map((p) => <button key={p.label} onClick={() => { const r = p.range(); setPeriod(r); setPeriodLabel(p.label); load(metrics, dimensions, r, filters, sortBy, sortDir, topN, compare); }} className={`rounded-lg px-3 py-1.5 text-[11px] font-bold transition ${periodLabel === p.label ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#efeff4]"}`}>{p.label}</button>)}
      <span className="ml-auto text-[11px] text-[#92939d]">{period.from} to {period.to || "now"}{loading && " · loading..."}{compare && data?.previous_from_date ? ` (vs ${data.previous_from_date}–${data.previous_to_date})` : ""}</span>
    </div>

    <div className="mt-4 flex flex-wrap items-center gap-2">
      <input value={savedName} onChange={(e) => setSavedName(e.target.value)} placeholder="Name this report…" className="min-w-[180px] flex-1 rounded-lg border border-[#e4e4eb] px-3 py-2 text-xs outline-none focus:border-[#6957f5]" />
      <Button size="sm" variant="outline" onClick={saveConfig}><Save size={13} /> Save</Button>
      <Button size="sm" variant="outline" onClick={exportCSV}><Download size={13} /> CSV</Button>
      <Button size="sm" variant="outline" onClick={pinToDashboard}><Bookmark size={13} /> Pin</Button>
      {savedConfigs.length > 0 && <div className="flex flex-wrap items-center gap-1.5">{savedConfigs.map((c) => <span key={c.id} className="flex items-center gap-1 rounded-lg bg-[#f6f6f9] py-1 pl-2 pr-1 text-[11px]"><button onClick={() => loadConfig(c)} className="font-bold text-[#34353d] hover:text-[#6957f5]">{c.name}</button><IconButton label={`Delete ${c.name}`} onClick={() => deleteConfig(c.id)}><Trash2 size={11} /></IconButton></span>)}</div>}
    </div>

    {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

    {insights && <div className="mt-4 rounded-xl border border-[#dcd9fb] bg-[#faf9ff] p-4"><div className="flex items-center gap-2"><Sparkles size={14} className="text-[#6957f5]" /><p className="text-[11px] font-extrabold uppercase tracking-wide text-[#6957f5]">AI insights</p></div><div className="mt-2.5 space-y-1.5">{insights.split("\n").filter(Boolean).map((line, i) => <p key={i} className="text-xs leading-relaxed text-[#34353d]">{line}</p>)}</div></div>}

    <div className="mt-5">
      <div className="mb-3 flex items-center justify-between">
        <p className="text-xs font-extrabold text-[#34353d]">{CUSTOM_METRICS.find((m) => m.key === primaryMetric)?.label} by {dimensions.map((d) => CUSTOM_DIMENSIONS.find((x) => x.key === d)?.label).join(", ")}{topN && !isNaN(parseInt(topN, 10)) ? ` · top ${parseInt(topN, 10)}` : ""}</p>
        <button onClick={() => load(metrics, dimensions, period, filters, sortBy, sortDir, topN, compare)} className="text-[11px] font-bold text-[#6957f5] hover:underline">Refresh</button>
      </div>
      {renderChart()}
    </div>
  </section>;
}

function LiveReportsView({ report, workspace, notify, token, storeId, onOpenOrder, canConsolidate = false, stores = [] }) {  const [selectedStoreIds, setSelectedStoreIds] = useState([]);
const [period, setPeriod] = useState({ label: "This month", from: null, to: null });
const [data, setData] = useState(null);
const [loading, setLoading] = useState(false);
const [mode, setMode] = useState("store");
const [error, setError] = useState("");  const [margin, setMargin] = useState(null);  const [marginView, setMarginView] = useState("product");  const [profitLoss, setProfitLoss] = useState(null);  const [cashFlow, setCashFlow] = useState(null);  const [consolidatedPnl, setConsolidatedPnl] = useState(null);  const [consolidatedCashFlow, setConsolidatedCashFlow] = useState(null);  const [condition, setCondition] = useState(null);  const [reservations, setReservations] = useState(null);  const localIso = (x) => `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}-${String(x.getDate()).padStart(2, "0")}`;  const presets = [    { label: "Today", range: () => { const d = new Date(); return { from: localIso(d), to: localIso(d) }; } },    { label: "Last 7 days", range: () => { const to = new Date(); const from = new Date(); from.setDate(to.getDate() - 6); return { from: localIso(from), to: localIso(to) }; } },    { label: "Last 30 days", range: () => { const to = new Date(); const from = new Date(); from.setDate(to.getDate() - 29); return { from: localIso(from), to: localIso(to) }; } },    { label: "This month", range: () => { const d = new Date(); return { from: localIso(new Date(d.getFullYear(), d.getMonth(), 1)), to: localIso(d) }; } },    { label: "All time", range: () => ({ from: "1970-01-01", to: null }) },  ];  const load = async (range, nextMode, storeIds) => { const activeMode = nextMode || mode; const params = {}; if (range?.from) params.from_date = range.from; if (range?.to) params.to_date = range.to; if (activeMode === "consolidated" && storeIds && storeIds.length) params.store_ids = storeIds; setLoading(true); setError(""); try { const next = activeMode === "consolidated" ? await api.consolidatedReport(token, params) : await api.reportSummary(token, storeId, params); setData(next); setTxPage(1); if (activeMode !== "consolidated") { setConsolidatedPnl(null); setConsolidatedCashFlow(null); try { setMargin(await api.marginReport(token, storeId, params)); } catch { setMargin(null); } try { setProfitLoss(await api.profitLoss(token, storeId, params)); } catch { setProfitLoss(null); } try { setCashFlow(await api.cashFlow(token, storeId, params)); } catch { setCashFlow(null); } if (allowsCapability(workspace?.capabilities, "serials")) { try { setCondition(await api.conditionReport(token, storeId, params)); } catch { setCondition(null); } } else { setCondition(null); } try { setReservations(await api.reservationsReport(token, storeId)); } catch { setReservations(null); } } else { setCondition(null); setReservations(null); setProfitLoss(null); setCashFlow(null); setConsolidatedPnl(null); setConsolidatedCashFlow(null); try { setConsolidatedPnl(await api.consolidatedProfitLoss(token, params)); } catch { setConsolidatedPnl(null); } try { setConsolidatedCashFlow(await api.consolidatedCashFlow(token, params)); } catch { setConsolidatedCashFlow(null); } } } catch (requestError) { setError(requestError.message || "Could not load report"); } finally { setLoading(false); } };  useEffect(() => { const month = presets[3].range(); setPeriod({ ...month, label: "This month" }); load(month); }, [token, storeId]);  const summary = data || report || {};const currency = mode === "consolidated" ? summary.base_currency_code || workspace?.store?.currency_code || "USD" : workspace?.store?.currency_code || "USD";const downloadCsv = async () => { const rows = []; rows.push(`Chmaba sales report,${summary.from_date || ""},${summary.to_date || ""}`); rows.push(""); rows.push(`Currency,${currency}`); rows.push(`Transactions,${summary.transactions ?? 0}`); rows.push(`Items sold,${summary.items_sold ?? 0}`); rows.push(`Gross sales,${Number(summary.gross_sales || 0).toFixed(2)}`); rows.push(`Net after refunds,${Number(summary.net_after_refunds || 0).toFixed(2)}`); rows.push(`Refunds,${Number(summary.refunds || 0).toFixed(2)}`); if (mode !== "consolidated") { rows.push(""); rows.push("Projection (estimate)"); rows.push(`Days in period,${summary.days_in_period ?? 0}`); rows.push(`Average daily net,${Number(summary.average_daily_net || 0).toFixed(2)}`); rows.push(`Projected next 30 days,${Number(summary.projected_next_30_days || 0).toFixed(2)}`); } rows.push(""); rows.push("Daily sales"); rows.push("Date,Amount"); (summary.daily_sales || []).forEach((day) => rows.push(`${day.date},${Number(day.amount).toFixed(2)}`)); if ((summary.per_store || []).length) { rows.push(""); rows.push("By store"); rows.push("Store,Transactions,Items sold,Gross,Net after refunds,Refunds,Average order"); (summary.per_store || []).forEach((row) => rows.push([row.store_name, row.transactions, row.items_sold, Number(row.gross_sales || 0).toFixed(2), (Number(row.net_sales || 0) - Number(row.refunds || 0)).toFixed(2), Number(row.refunds || 0).toFixed(2), Number(row.average_order || 0).toFixed(2)].join(","))); } rows.push(""); rows.push("Transactions detail");  const hasStore = mode === "consolidated";  const detailParams = { from_date: summary.from_date, to_date: summary.to_date, include_store: hasStore };  if (hasStore) { const scope = selectedStoreIds.length ? selectedStoreIds : stores.map((store) => store.id); if (scope.length) detailParams.store_ids = scope; }  try { const detail = await api.reportTransactionsCsv(token, storeId, detailParams); rows.push(String(detail).trim()); } catch (requestError) { notify(requestError.message || "Could not export every transaction"); rows.push(`Note,Preview only - latest ${transactions.length} of ${transactionsReported} transactions`); rows.push(`Order,Date,${hasStore ? "Store," : ""}Customer,Payment,Total`); transactions.forEach((tx) => rows.push([tx.order_number, new Date(tx.created_at).toISOString(), hasStore ? (tx.store_name || "").replaceAll(",", " ") : null, (tx.customer_name || "Walk-in customer").replaceAll(",", " "), methodLabels[tx.payment_method] || tx.payment_method || "", Number(tx.total).toFixed(2)].filter((value) => value !== null).join(","))); }  const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" });  const link = document.createElement("a");  link.href = URL.createObjectURL(blob);  link.download = "chmaba-report.csv";  link.click();  URL.revokeObjectURL(link.href);  notify("Report exported as CSV");  };
const downloadConsolidatedCashFlowCsv = async () => { try { const params = { from_date: summary.from_date, to_date: summary.to_date }; if (selectedStoreIds.length) params.store_ids = selectedStoreIds; const csv = await api.consolidatedCashFlowCsv(token, params); const blob = new Blob([csv], { type: "text/csv;charset=utf-8" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `consolidated-cash-flow-${summary.from_date}-${summary.to_date}.csv`; link.click(); URL.revokeObjectURL(link.href); notify("Consolidated cash flow exported"); } catch (requestError) { notify(requestError.message || "Export failed"); } };
const downloadConsolidatedProfitLossCsv = async () => { try { const params = { from_date: summary.from_date, to_date: summary.to_date }; if (selectedStoreIds.length) params.store_ids = selectedStoreIds; const csv = await api.consolidatedProfitLossCsv(token, params); const blob = new Blob([csv], { type: "text/csv;charset=utf-8" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `consolidated-profit-loss-${summary.from_date}-${summary.to_date}.csv`; link.click(); URL.revokeObjectURL(link.href); notify("Consolidated profit & loss exported"); } catch (requestError) { notify(requestError.message || "Export failed"); } };
const downloadProfitLossCsv = async () => { try { const csv = await api.profitLossCsv(token, storeId, { from_date: summary.from_date, to_date: summary.to_date }); const blob = new Blob([csv], { type: "text/csv;charset=utf-8" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = `profit-loss-${summary.from_date}-${summary.to_date}.csv`; link.click(); URL.revokeObjectURL(link.href); notify("Profit & loss exported"); } catch (requestError) { notify(requestError.message || "Export failed"); } };
const downloadGdt = async () => { try { const csv = await api.gdtCsv(token, storeId, { from_date: summary.from_date, to_date: summary.to_date }); const blob = new Blob([csv], { type: "text/csv;charset=utf-8" }); const link = document.createElement("a"); link.href = URL.createObjectURL(blob); link.download = "gdt-invoices.csv"; link.click(); URL.revokeObjectURL(link.href); notify("GDT CSV exported"); } catch (requestError) { notify(requestError.message || "Export failed"); } };const daily = summary.daily_sales || [];  const products = summary.top_products || [];  const categories = summary.category_sales || [];  const comboRows = summary.top_combos || [];  const comboTotal = comboRows.reduce((sum, item) => sum + Number(item.amount), 0);  const payments = summary.payment_methods || [];  const marginRows = margin?.rows || [];  const marginSaleRows = marginRows.flatMap((row) => (row.lines || []).map((line) => ({ ...line, product_name: row.product_name }))).sort((a, b) => String(b.paid_at || "").localeCompare(String(a.paid_at || "")));
  const marginVariants = margin?.by_variant || [];
  const marginCategories = margin?.by_category || [];  const maxDaily = Math.max(...daily.map((item) => Number(item.amount)), 1);  const maxProduct = Math.max(...products.map((item) => Number(item.amount)), 1);  const maxCategory = Math.max(...categories.map((item) => Number(item.amount)), 1);  const paymentTotal = payments.reduce((sum, item) => sum + Number(item.amount), 0) || 1;  const methodLabels = { cash: "Cash", khqr: "KHQR", cutluy: "KHQR", chamabapay: "KHQR", mixed: "Mixed" };  const transactions = summary.transactions_detail || [];  const transactionsReported = Number(summary.transactions ?? transactions.length);  const transactionsTruncated = Boolean(summary.transactions_detail_truncated);  const TX_PAGE_SIZE = 10;  const [txPage, setTxPage] = useState(1);  const txTotal = transactions.length;  const txPages = Math.max(1, Math.ceil(txTotal / TX_PAGE_SIZE));  const txIndex = Math.min(txPage, txPages);  const txRows = transactions.slice((txIndex - 1) * TX_PAGE_SIZE, txIndex * TX_PAGE_SIZE);  const viewTransaction = async (tx) => { if (!onOpenOrder) return; try { const order = await api.order(token, tx.store_id || storeId, tx.id); onOpenOrder(order); } catch (requestError) { notify(requestError.message || "Could not open receipt"); } };  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Reports</h2><p className="mt-1 text-sm text-[#898a95]">{mode === "consolidated" ? (selectedStoreIds.length ? `Live sales across ${selectedStoreIds.length} selected stores.` : "Live sales across every store in your workspace.") : <>Live sales, refunds, and top movers for {workspace?.store?.name}.</>}</p></div><div className="flex flex-wrap items-center gap-2"><Button variant="outline" size="sm" onClick={() => load(period, mode, selectedStoreIds)} disabled={loading}><RefreshCw size={14} /> Refresh</Button>{canConsolidate && <Button variant="outline" size="sm" onClick={downloadGdt} disabled={loading || mode === "consolidated"}><Download size={14} /> GDT CSV</Button>}{profitLoss && mode !== "consolidated" && <Button variant="outline" size="sm" onClick={downloadProfitLossCsv} disabled={loading}><Download size={14} /> P&L CSV</Button>}{canConsolidate && mode === "consolidated" && <Button variant="outline" size="sm" onClick={downloadConsolidatedProfitLossCsv} disabled={loading}><Download size={14} /> Consolidated P&L CSV</Button>}{canConsolidate && mode === "consolidated" && <Button variant="outline" size="sm" onClick={downloadConsolidatedCashFlowCsv} disabled={loading}><Download size={14} /> Cash flow CSV</Button>}<Button size="sm" onClick={downloadCsv} disabled={loading}><Download size={14} /> Export CSV</Button></div></div><div className="mt-5 flex flex-wrap items-center gap-2">{presets.map((preset) => <button key={preset.label} onClick={() => { const range = preset.range(); setPeriod({ ...range, label: preset.label }); load(range, mode, selectedStoreIds); }} className={`rounded-lg px-3 py-2 text-xs font-bold transition ${period?.label === preset.label ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#efeff4]"}`}>{preset.label}</button>)}<span className="ml-1 flex overflow-hidden rounded-lg border border-[#e4e4eb] text-[11px] font-bold">{canConsolidate && <><button type="button" onClick={() => { setMode("store"); load(period, "store"); }} className={`px-3 py-2 transition ${mode === "store" ? "bg-[#17181c] text-white" : "bg-white text-[#858690]"}`}>This store</button><button type="button" onClick={() => { setMode("consolidated"); setSelectedStoreIds([]); load(period, "consolidated", []); }} className={`px-3 py-2 transition ${mode === "consolidated" ? "bg-[#17181c] text-white" : "bg-white text-[#858690]"}`}>All stores</button></>}</span><span className="ml-auto text-[11px] text-[#92939d]">{summary.from_date ? `${summary.from_date} to ${summary.to_date}` : "All time"}{loading && " · loading..."}</span></div>{error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}{mode === "consolidated" && canConsolidate && stores.length > 1 && <div className="mt-4 flex flex-wrap items-center gap-1.5"><span className="text-[11px] font-bold uppercase tracking-wide text-[#92939d]">Stores</span><button type="button" onClick={() => { setSelectedStoreIds([]); load(period, "consolidated", []); }} className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${selectedStoreIds.length === 0 ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#efeff4]"}`}>All</button>{stores.map((store) => { const active = selectedStoreIds.length > 0 && selectedStoreIds.includes(store.id); return <button key={store.id} type="button" onClick={() => { const next = active ? selectedStoreIds.filter((id) => id !== store.id) : [...selectedStoreIds, store.id]; const final = next.length ? next : []; setSelectedStoreIds(final); load(period, "consolidated", final); }} className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${active ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#efeff4]"}`}>{store.name}</button>; })}<span className="ml-1 text-[11px] text-[#92939d]">{selectedStoreIds.length ? `${selectedStoreIds.length} of ${stores.length} selected` : `All ${stores.length} stores`} · shown in {currency}</span></div>}{mode === "consolidated" && consolidatedPnl && <ConsolidatedProfitLossSection report={consolidatedPnl} />}{mode === "consolidated" && consolidatedCashFlow && <ConsolidatedCashFlowSection report={consolidatedCashFlow} />}{mode === "consolidated" && (summary.per_store || []).length > 0 && <section className="card-border mt-5 overflow-hidden rounded-2xl bg-white"><div className="flex items-center justify-between p-5 sm:p-6"><div><h3 className="text-sm font-extrabold">Performance by store</h3><p className="mt-1 text-[11px] text-[#999aa4]">{summary.per_store.length} store(s) included · amounts in {currency}</p></div><Badge tone="violet" dot>Consolidated</Badge></div><div className="app-scrollbar overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] bg-[#fcfcfd] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-6 font-bold">Store</th><th className="px-4 py-3 text-right font-bold">Transactions</th><th className="px-4 py-3 text-right font-bold">Items sold</th><th className="px-4 py-3 text-right font-bold">Gross</th><th className="px-4 py-3 text-right font-bold">Net after refunds</th><th className="px-4 py-3 text-right font-bold">Refunds</th><th className="px-4 py-3 text-right font-bold">Avg order</th></tr></thead><tbody>{(summary.per_store || []).map((row) => { const netAfter = (Number(row.net_sales) || 0) - (Number(row.refunds) || 0); return <tr key={row.store_id} className="border-b border-[#f2f2f5] last:border-0"><td className="py-3 pl-6"><p className="text-xs font-extrabold text-[#34353d]">{row.store_name}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{row.transactions} paid order(s)</p></td><td className="px-4 py-3.5 text-right text-xs font-extrabold text-[#303139]">{row.transactions}</td><td className="px-4 py-3.5 text-right text-xs font-bold text-[#5f6069]">{row.items_sold}</td><td className="px-4 py-3.5 text-right text-xs font-extrabold text-[#303139]">{formatCurrencyAmount(Number(row.gross_sales || 0), currency)}</td><td className="px-4 py-3.5 text-right text-xs font-extrabold text-[#303139]">{formatCurrencyAmount(netAfter, currency)}</td><td className="px-4 py-3.5 text-right text-xs font-bold text-[#5f6069]">{formatCurrencyAmount(Number(row.refunds || 0), currency)} <span className="text-[10px] font-semibold text-[#a1a1aa]">({row.refunds_count ?? 0})</span></td><td className="px-4 py-3.5 text-right text-xs font-bold text-[#5f6069]">{formatCurrencyAmount(Number(row.average_order || 0), currency)}</td></tr>; })}</tbody></table></div></section>}<div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-5"><MetricCard label="Gross sales" value={formatCurrencyAmount(Number(summary.gross_sales || 0), currency)} change="Live" direction="up" tone="violet" icon={CircleDollarSign} detail="Paid orders, pre-tax" /><MetricCard label="Net after refunds" value={formatCurrencyAmount(Number(summary.net_after_refunds || 0), currency)} change="Live" direction="up" tone="lime" icon={TrendingUp} detail="Sales minus refunds" /><MetricCard label="Transactions" value={summary.transactions ?? 0} change="Live" direction="up" tone="peach" icon={Receipt} detail="Paid orders" /><MetricCard label="Items sold" value={summary.items_sold ?? 0} change="Live" direction="up" tone="yellow" icon={Package} detail="Units sold" /><MetricCard label="Refunds" value={formatCurrencyAmount(Number(summary.refunds || 0), currency)} change={`${summary.refunds_count ?? 0} refunds`} direction="alert" tone="yellow" icon={RotateCcw} detail="Returned to customers" /><MetricCard label="Combo sales" value={formatCurrencyAmount(comboTotal, currency)} change={`${comboRows.length} combo${comboRows.length === 1 ? "" : "s"}`} direction="up" tone="violet" icon={Tag} detail="Bundle revenue" /><MetricCard label="Trade-ins" value={formatCurrencyAmount(Number(summary.trade_in_value || 0), currency)} change={`${summary.trade_in_count ?? 0} device(s)`} direction="up" tone="peach" icon={Package} detail="Devices taken in" /><MetricCard label="Warranty claims" value={formatCurrencyAmount(Number(summary.warranty_claim_cost || 0), currency)} change={`${summary.warranty_claim_count ?? 0} claim(s)`} direction="alert" tone="yellow" icon={RefreshCw} detail="Cost borne this period" /></div>{mode !== "consolidated" && <section className="mt-5 rounded-2xl border border-dashed border-[#dcd9fb] bg-[#faf9ff] p-4 sm:p-5"><div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between"><div><h3 className="text-sm font-extrabold">Projection</h3><p className="mt-1 text-[11px] text-[#999aa4]">Estimate from {summary.days_in_period ?? 0} day(s) of paid sales · not an actual</p></div><div className="flex flex-wrap gap-6"><div><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Average daily net</p><p className="mt-1 text-lg font-extrabold text-[#34353d]">{formatCurrencyAmount(Number(summary.average_daily_net || 0), currency)}</p></div><div><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Projected next 30 days</p><p className="mt-1 text-lg font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(summary.projected_next_30_days || 0), currency)}</p></div></div></div></section>}{daily.length === 0 && products.length === 0 ? <div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-14 text-center text-sm text-[#92939d]">No paid sales in this period.</div> : <div className="mt-5 grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-[1.3fr_1fr_1fr_1fr]"><section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Sales by day</h3><p className="mt-1 text-[11px] text-[#999aa4]">Order totals per day</p></div><Badge tone="green" dot>Live</Badge></div><div className="mt-6 space-y-3">{daily.map((item) => <div key={item.date} className="flex items-center gap-3"><span className="w-20 text-[10px] font-semibold text-[#777883]">{item.date.slice(5)}</span><div className="h-2 flex-1 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#b9b2fa]" style={{ width: `${(Number(item.amount) / maxDaily) * 100}%` }} /></div><span className="w-20 text-right text-[11px] font-extrabold text-[#303139]">{formatCurrencyAmount(Number(item.amount), currency)}</span></div>)}</div></section><section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Top products</h3><p className="mt-1 text-[11px] text-[#999aa4]">Best sellers this period</p></div><Package size={17} className="text-[#a1a2ab]" /></div><div className="mt-5 space-y-4">{products.map((product, index) => <div key={product.name} className="flex items-center gap-3"><span className="w-4 text-center text-[10px] font-bold text-[#b2b2ba]">{index + 1}</span><div className="min-w-0 flex-1"><p className="truncate text-xs font-bold text-[#303139]">{product.name}</p><div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#c4d9a9]" style={{ width: `${(Number(product.amount) / maxProduct) * 100}%` }} /></div></div><div className="text-right"><p className="text-xs font-extrabold">{product.quantity}</p><p className="mt-0.5 text-[10px] text-[#a1a1aa]">sold</p></div></div>)}</div></section>{daily.length > 0 && <><section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Sales by category</h3><p className="mt-1 text-[11px] text-[#999aa4]">Where revenue came from</p></div><Tag size={16} className="text-[#a1a2ab]" /></div><div className="mt-5 space-y-4">{categories.map((item) => <div key={item.category}><div className="flex items-center justify-between text-xs"><span className="font-bold text-[#4d4e57]">{item.category}</span><span className="font-extrabold">{formatCurrencyAmount(Number(item.amount), currency)}</span></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${(Number(item.amount) / maxCategory) * 100}%` }} /></div></div>)}</div></section><section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Payment methods</h3><p className="mt-1 text-[11px] text-[#999aa4]">How customers paid</p></div><WalletCards size={17} className="text-[#a1a2ab]" /></div><div className="mt-5 space-y-4">{payments.map((item) => <div key={item.method}><div className="flex items-center justify-between text-xs"><span className="font-bold text-[#4d4e57]">{methodLabels[item.method] || item.method}</span><span className="font-extrabold">{formatCurrencyAmount(Number(item.amount), currency)} <span className="text-[10px] font-semibold text-[#999aa4]">({((Number(item.amount) / paymentTotal) * 100).toFixed(1)}%)</span></span></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-[#f0f0f4]"><div className="h-full rounded-full bg-[#c4f27c]" style={{ width: `${(Number(item.amount) / paymentTotal) * 100}%` }} /></div></div>)}</div></section></>}</div>}{transactions.length > 0 && <section className="card-border mt-5 overflow-hidden rounded-2xl bg-white"><div className="flex items-center justify-between p-5 sm:p-6"><div><h3 className="text-sm font-extrabold tracking-[-.025em]">Transaction details</h3><p className="mt-1 text-[11px] text-[#999aa4]">{transactionsReported} paid transaction(s) in this period{transactionsTruncated ? ` ? latest ${transactions.length} shown` : ""}</p></div><Button variant="outline" size="sm" onClick={downloadCsv}><Download size={13} /> Export</Button></div><div className="app-scrollbar overflow-x-auto"><table className="mobile-table w-full border-collapse text-left"><thead><tr className="border-y border-[#f0f0f3] bg-[#fcfcfd] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-3 pl-6 font-bold">Order</th><th className="px-4 py-3 font-bold">Customer</th>{mode === "consolidated" && <th className="px-4 py-3 font-bold">Store</th>}<th className="px-4 py-3 font-bold">Items</th><th className="px-4 py-3 font-bold">Payment</th><th className="px-4 py-3 font-bold">Status</th><th className="px-4 py-3 text-right font-bold">Total</th>{onOpenOrder && <th className="w-12 px-4 py-3" />}</tr></thead><tbody>{txRows.map((tx) => <tr key={tx.id} className="border-b border-[#f2f2f5] last:border-0"><td className="py-3.5 pl-6"><p className="text-xs font-extrabold text-[#34353d]">{tx.order_number}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{formatDateTime(tx.created_at)}</p></td><td className="px-4 py-3.5 text-xs font-medium text-[#656670]">{tx.customer_name || "Walk-in customer"}</td>{mode === "consolidated" && <td className="px-4 py-3.5 text-xs font-bold text-[#4d4e57]">{tx.store_name || "—"}</td>}<td className="px-4 py-3.5 text-xs text-[#777883]">{tx.items_count} item(s){tx.units_count > tx.items_count && <span className="mt-0.5 block text-[10px] text-[#a1a2ab]">{tx.units_count} units</span>}</td><td className="px-4 py-3.5 text-xs font-semibold capitalize text-[#777883]">{methodLabels[tx.payment_method] || tx.payment_method || "Paid"}</td><td className="px-4 py-3.5">{Number(tx.refunded_amount) > 0 ? <Badge tone="violet" dot>Partially refunded</Badge> : <Badge tone="green" dot>Paid</Badge>}</td><td className="px-4 py-3.5 text-right text-xs font-extrabold text-[#303139]">{formatCurrencyAmount(Number(tx.total), tx.currency_code || currency)}</td>{onOpenOrder && <td className="px-4 py-3.5"><div className="flex items-center justify-end"><IconButton label="View receipt" onClick={() => viewTransaction(tx)}><Eye size={15} /></IconButton></div></td>}</tr>)}</tbody></table></div>{txPages > 1 && <div className="flex items-center justify-between border-t border-[#f0f0f3] px-5 py-3"><p className="text-[11px] text-[#92939d]">{txTotal} transaction(s) · showing {(txIndex - 1) * TX_PAGE_SIZE + 1}-{Math.min(txIndex * TX_PAGE_SIZE, txTotal)}</p><div className="flex items-center gap-1"><button type="button" onClick={() => setTxPage(txIndex - 1)} disabled={txIndex <= 1} aria-label="Previous page" className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#e4e4eb] bg-white text-[#6f707a] transition hover:bg-[#f5f5f8] disabled:cursor-not-allowed disabled:opacity-40"><ChevronLeft size={14} /></button><button type="button" onClick={() => setTxPage(txIndex + 1)} disabled={txIndex >= txPages} aria-label="Next page" className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#e4e4eb] bg-white text-[#6f707a] transition hover:bg-[#f5f5f8] disabled:cursor-not-allowed disabled:opacity-40"><ChevronRight size={14} /></button></div></div>}</section>}{mode !== "consolidated" && profitLoss && <ProfitLossSection report={profitLoss} currency={currency} />}{mode !== "consolidated" && cashFlow && <CashFlowSection report={cashFlow} currency={currency} />}{mode !== "consolidated" && marginRows.length > 0 && <section className="card-border rounded-2xl bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Profit margin</h3><p className="mt-1 text-[11px] text-[#999aa4]">Revenue, cost and margin this period — by product, category and variant.</p></div><TrendingUp size={17} className="text-[#a1a2ab]" /></div><div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">{[{ label: "Revenue", value: formatCurrencyAmount(Number(margin?.revenue || 0), currency), tone: "violet" }, { label: "Cost", value: formatCurrencyAmount(Number(margin?.cost || 0), currency), tone: "peach" }, { label: "Margin", value: formatCurrencyAmount(Number(margin?.margin || 0), currency), tone: "lime" }, { label: "Margin %", value: `${Number(margin?.margin_percent || 0).toFixed(1)}%`, tone: "yellow" }].map((stat) => <div key={stat.label} className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4"><p className="text-[10px] font-semibold uppercase tracking-wide text-[#92939d]">{stat.label}</p><p className="mt-1 text-lg font-extrabold tracking-[-.03em] text-[#303139]">{stat.value}</p></div>)}</div><div className="mt-5 grid gap-5 lg:grid-cols-2"><div><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs font-extrabold text-[#34353d]">Margin by product</p><div className="flex overflow-hidden rounded-lg border border-[#e4e4eb] text-[10px] font-bold"><button type="button" onClick={() => setMarginView("product")} className={`px-2.5 py-1.5 transition ${marginView === "product" ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#f5f5f8]"}`}>By product</button><button type="button" onClick={() => setMarginView("sale")} className={`px-2.5 py-1.5 transition ${marginView === "sale" ? "bg-[#17181c] text-white" : "bg-white text-[#858690] hover:bg-[#f5f5f8]"}`}>Each sale</button></div></div><div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Product</th><th className="py-2 pr-3 text-right">Qty</th><th className="py-2 pr-3 text-right">Revenue</th><th className="py-2 pr-3 text-right">Cost</th><th className="py-2 pr-3 text-right">Margin</th><th className="py-2 text-right">%</th></tr></thead><tbody>{marginView === "product" ? marginRows.map((row) => <tr key={row.product_id} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]"><p>{row.product_name}</p>{(row.lines || []).length > 1 && <p className="mt-0.5 text-[10px] font-medium text-[#a1a2ab]">{row.lines.length} sales</p>}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.quantity}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.revenue), currency)}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.cost), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(row.margin), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{Number(row.margin_percent).toFixed(1)}%</td></tr>) : marginSaleRows.length === 0 ? <tr><td colSpan="6" className="py-4 text-center text-[11px] text-[#92939d]">No sale lines in this period.</td></tr> : marginSaleRows.map((line) => <tr key={`${line.order_id}-${line.sku}-${line.variant_name || ""}-${line.paid_at}`} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]"><p>{line.product_name}{line.variant_name ? ` · ${line.variant_name}` : ""}</p><p className="mt-0.5 text-[10px] font-medium text-[#a1a2ab]">{line.order_number} · {formatDateTime(line.paid_at)} · {MARGIN_COST_SOURCE_LABELS[line.cost_source] || "Cost source unknown"}</p></td><td className="py-2 pr-3 text-right text-[#6b6c76]">{line.quantity}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(line.revenue), currency)}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(line.cost), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(line.margin), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{Number(line.margin_percent).toFixed(1)}%</td></tr>)}</tbody></table></div></div><div><p className="text-xs font-extrabold text-[#34353d]">Margin by category</p>{marginCategories.length === 0 ? <p className="mt-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-4 text-[11px] text-[#92939d]">No category data.</p> : <div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Category</th><th className="py-2 pr-3 text-right">Qty</th><th className="py-2 pr-3 text-right">Revenue</th><th className="py-2 pr-3 text-right">Cost</th><th className="py-2 pr-3 text-right">Margin</th><th className="py-2 text-right">%</th></tr></thead><tbody>{marginCategories.map((row, index) => <tr key={`${row.category_id ?? "uncategorized"}-${index}`} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]">{row.category_name}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.quantity}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.revenue), currency)}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.cost), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(row.margin), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{Number(row.margin_percent).toFixed(1)}%</td></tr>)}</tbody></table></div>}</div></div>{marginVariants.length > 0 && <div className="mt-5"><p className="text-xs font-extrabold text-[#34353d]">Margin by variant</p><div className="mt-3 overflow-x-auto"><table className="w-full border-collapse text-left text-xs"><thead><tr className="border-y border-[#f0f0f3] text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]"><th className="py-2 pr-3">Product</th><th className="py-2 pr-3">Variant</th><th className="py-2 pr-3 text-right">Qty</th><th className="py-2 pr-3 text-right">Revenue</th><th className="py-2 pr-3 text-right">Cost</th><th className="py-2 pr-3 text-right">Margin</th><th className="py-2 text-right">%</th></tr></thead><tbody>{marginVariants.map((row) => <tr key={row.variant_id} className="border-b border-[#f5f5f8]"><td className="py-2 pr-3 font-semibold text-[#34353d]">{row.product_name}</td><td className="py-2 pr-3 text-[#6b6c76]">{row.variant_name}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{row.quantity}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.revenue), currency)}</td><td className="py-2 pr-3 text-right text-[#6b6c76]">{formatCurrencyAmount(Number(row.cost), currency)}</td><td className="py-2 pr-3 text-right font-extrabold text-[#4d7a1f]">{formatCurrencyAmount(Number(row.margin), currency)}</td><td className="py-2 text-right text-[#6b6c76]">{Number(row.margin_percent).toFixed(1)}%</td></tr>)}</tbody></table></div></div>}<p className="mt-3 text-[10px] text-[#999aa4]">Cost is frozen when the sale completes: the sold unit's serial receipt cost first, then the store's costing method (FIFO/FEFO or weighted-average receipts), then the variant or product cost.</p></section>}{mode !== "consolidated" && condition && <ConditionReportSection condition={condition} currency={currency} />}{mode !== "consolidated" && reservations && <ReservationsReportSection reservations={reservations} currency={currency} />}<CustomReportBuilder token={token} storeId={storeId} currency={currency} notify={notify} /></div>;}

export {
  PaymentBreakdown,
  HourlySales,
  LiveReportsView,
};
