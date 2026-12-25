import { useEffect, useState } from "react";
import { CheckCircle2, CircleDashed, Clock3, Phone, Wrench } from "lucide-react";
import { api } from "../api";
import { formatDate } from "../lib/dateFormat";
import { Badge, Button, formatCurrencyAmount } from "../components/ui";

const STEPS = [
  { key: "intake", label: "Received", detail: "We have your device" },
  { key: "quoted", label: "Quoted", detail: "Waiting for your approval" },
  { key: "approved", label: "Approved", detail: "You approved the quote" },
  { key: "in_progress", label: "In repair", detail: "On the bench" },
  { key: "ready", label: "Ready", detail: "Ready for collection" },
  { key: "collected", label: "Collected", detail: "All done" },
];
const CLOSED = { declined: "Quote declined", cancelled: "Repair cancelled", warranty: "Warranty repair", returned_to_stock: "Completed" };
const stepIndex = (status) => STEPS.findIndex((step) => step.key === status);

export function RepairStatusPage({ token, onHome }) {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.publicRepairStatus(token)
      .then((row) => { if (active) setStatus(row); })
      .catch((requestError) => { if (active) setError(requestError.message || "This repair link is not valid"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  const current = status ? stepIndex(status.status) : -1;
  const closed = status ? CLOSED[status.status] : "";

  return <div className="flex min-h-[100dvh] items-center justify-center bg-[#f6f6f9] p-4 sm:p-8">
    <div className="w-full max-w-xl rounded-3xl border border-[#e9e9ef] bg-white p-6 shadow-sm sm:p-8">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-[#f0efff] text-[#6957f5]"><Wrench size={18} /></div>
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[.15em] text-[#a1a2ab]">Repair status</p>
          <h1 className="text-xl font-extrabold tracking-[-.03em] text-[#17181c]">{status?.store_name || "Your repair"}</h1>
        </div>
      </div>

      {loading ? <p className="py-16 text-center text-sm text-[#92939d]">Loading...</p> : error ? <div className="mt-8 rounded-2xl border border-[#ffd7d2] bg-[#fff5f3] p-5 text-center"><p className="text-sm font-bold text-[#c2564b]">{error}</p><p className="mt-1 text-xs text-[#a5716b]">Ask the shop for a fresh link.</p><Button className="mt-4" variant="outline" onClick={onHome}>Go to Chmaba</Button></div> : <div className="mt-8">
        <div className="flex items-start justify-between gap-3 rounded-2xl bg-[#fafafd] p-4">
          <div className="min-w-0">
            <p className="text-sm font-extrabold text-[#303139]">{status.device_description}</p>
            <p className="mt-1 text-xs text-[#777883]">{status.issue}</p>
            <p className="mt-2 text-[10px] font-semibold uppercase tracking-wide text-[#a1a2ab]">Job {status.job_number}</p>
          </div>
          {closed ? <Badge tone="red">{closed}</Badge> : <Badge tone={status.status === "ready" ? "green" : status.status === "collected" ? "neutral" : "violet"} dot>{STEPS[current]?.label || status.status}</Badge>}
        </div>

        {!closed && <div className="mt-6 space-y-1">
          {STEPS.map((step, index) => {
            const done = current >= index;
            const active = current === index;
            return <div key={step.key} className="flex items-start gap-3 rounded-xl px-2 py-2">
              <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${done ? "bg-[#eff9e5] text-[#4d7a1f]" : "bg-[#f4f4f7] text-[#b7b8c2]"}`}>
                {done ? <CheckCircle2 size={14} /> : <CircleDashed size={14} />}
              </span>
              <div className="min-w-0">
                <p className={`text-xs ${active ? "font-extrabold text-[#17181c]" : done ? "font-bold text-[#34353d]" : "font-semibold text-[#92939d]"}`}>{step.label}</p>
                <p className="mt-0.5 text-[11px] text-[#a1a2ab]">{step.detail}</p>
              </div>
            </div>;
          })}
        </div>}

        <div className="mt-6 grid gap-2 rounded-2xl border border-[#e9e9ef] p-4 text-xs sm:grid-cols-2">
          {status.quote_total != null && <div className="flex items-center justify-between gap-2"><span className="text-[#92939d]">Quoted</span><span className="font-extrabold text-[#303139]">{formatCurrencyAmount(Number(status.quote_total), status.currency_code)}</span></div>}
          {status.promised_at && <div className="flex items-center justify-between gap-2"><span className="text-[#92939d]">Promised</span><span className="font-bold text-[#4d4e57]">{formatDate(status.promised_at)}</span></div>}
          {status.completed_at && <div className="flex items-center justify-between gap-2"><span className="text-[#92939d]">Ready</span><span className="font-bold text-[#4d4e57]">{formatDate(status.completed_at)}</span></div>}
          {status.collected_at && <div className="flex items-center justify-between gap-2"><span className="text-[#92939d]">Collected</span><span className="font-bold text-[#4d4e57]">{formatDate(status.collected_at)}</span></div>}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <p className="flex items-center gap-1.5 text-[11px] text-[#92939d]"><Clock3 size={13} /> Received {formatDate(status.received_at)}</p>
          {status.store_phone && <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[#4d4e57]"><Phone size={13} /> {status.store_phone}</p>}
        </div>
      </div>}
    </div>
  </div>;
}
