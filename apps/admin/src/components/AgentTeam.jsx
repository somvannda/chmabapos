import { useCallback, useEffect, useState } from "react";
import { Copy, ExternalLink, MapPin, Play, Plus, Search, Send, Trash2, Upload, X } from "lucide-react";
import { api } from "../api";
import { BotChats, BotSettings, EmailSeries, GroupApprovals } from "./AgentTeamBot";
import { ChannelPosts } from "./ChannelPosts";

// The AI team page: approve what agents drafted, work the lead list, and
// switch agents on or off. Only support and the Telegram bot can answer by
// themselves, when those are on.

const AGENTS = [
  { key: "activation", name: "Activation", job: "Helps merchants who signed up but do not sell yet.", when: "Daily from 8:00", limit: "Drafts a day" },
  { key: "support", name: "Support", job: "Drafts replies to chats waiting for a person.", when: "Every 15 minutes", limit: "Drafts a day" },
  { key: "leads", name: "Lead finder", job: "Finds shops on Google Maps.", when: "Weekly", limit: "New shops a day" },
  { key: "sales", name: "Sales", job: "Drafts first messages and follow-ups for your best leads.", when: "Daily from 8:00", limit: "Drafts a day" },
  { key: "manager", name: "Manager", job: "Sends a daily summary to your Telegram operations group.", when: "Daily from 8:00", limit: null },
];
const AGENT_NAMES = Object.fromEntries(AGENTS.map((agent) => [agent.key, agent.name]));
const VERTICALS = { electronics: "Phones and electronics", coffee: "Cafés", restaurant: "Restaurants", mart: "Marts", shop: "Retail shops", general: "Other" };
const LEAD_STATUS = {
  new: { label: "New", tone: "violet" },
  contacted: { label: "Contacted", tone: "blue" },
  replied: { label: "Replied", tone: "yellow" },
  demo: { label: "Demo booked", tone: "yellow" },
  won: { label: "Won", tone: "green" },
  lost: { label: "Lost", tone: "neutral" },
  do_not_contact: { label: "Do not contact", tone: "red" },
};
const CHANNELS = { support_chat: "Support chat and email", telegram: "Telegram or phone", telegram_bot: "Telegram bot", facebook: "Facebook", email: "Email", phone: "Phone call", google_maps: "See Google Maps", visit: "Visit" };
const EMPTY_LEAD = { name: "", vertical: "electronics", phone: "", telegram: "", facebook: "", email: "", area: "", address: "", notes: "" };
const PANEL = "rounded-2xl border border-[#e9e9ef] bg-white";
const INPUT = "h-11 min-w-0 rounded-xl border border-[#dfdfe8] bg-white px-3 text-base text-[#292a31] outline-none focus:border-[#887bf3] sm:h-10 sm:text-xs";
const CONTACT_LINK = "inline-flex items-center gap-1 rounded-lg bg-[#f5f3ff] px-2.5 py-1.5 font-semibold text-[#5b4be3] sm:px-3 sm:py-2 lg:bg-transparent lg:px-0 lg:py-0 lg:text-[#6957f5]";

const when = (value) => (value ? new Date(value).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

// Where the person opens the conversation they send by hand.
function openLink(channel, lead) {
  if (!lead) return null;
  if (channel === "telegram") {
    if (lead.telegram) return { href: `https://t.me/${lead.telegram}`, label: "Open Telegram" };
    if (lead.phone) return { href: `https://t.me/${lead.phone}`, label: "Try on Telegram" };
  }
  if (channel === "facebook" && lead.facebook) return { href: lead.facebook, label: "Open Facebook page" };
  if (channel === "email" && lead.email) return { href: `mailto:${lead.email}`, label: "Open email" };
  if (lead.phone) return { href: `tel:${lead.phone}`, label: `Call ${lead.phone}` };
  return null;
}

function ErrorNote({ children }) {
  if (!children) return null;
  return <p role="alert" className="mt-4 break-words rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs leading-5 text-[#c2564b]">{children}</p>;
}

// Google lets us show a shop's details live but not save them, so they load on
// request and live only in this component.
function GoogleDetails({ lead, token }) {
  const [place, setPlace] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = async () => {
    setBusy(true);
    setError("");
    try {
      setPlace(await api.adminLeadGoogleDetails(token, lead.id));
    } catch (requestError) {
      setError(requestError.message || "Could not load the shop from Google Maps");
    } finally {
      setBusy(false);
    }
  };
  if (!place) {
    return (
      <div>
        <button type="button" disabled={busy} onClick={load} className="inline-flex items-center gap-1.5 text-xs font-bold text-[#6957f5] disabled:opacity-60"><MapPin size={13} /> {busy ? "Loading..." : "Show shop details"}</button>
        {error && <p role="alert" className="mt-1 text-xs text-[#c2564b]">{error}</p>}
      </div>
    );
  }
  return (
    <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3 text-xs text-[#4d4e57]">
      <p className="text-sm font-bold">{place.name || "No name"}{place.closed && <span className="ml-2 text-[#c2564b]">Closed</span>}</p>
      {place.address && <p className="mt-1">{place.address}</p>}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 font-semibold text-[#6957f5]">
        {place.phone ? <a href={`tel:${place.phone}`}>{place.phone}</a> : <span className="font-normal text-[#777883]">No phone listed</span>}
        {place.mobile && <a href={`https://t.me/${place.phone}`} target="_blank" rel="noopener noreferrer">Try on Telegram</a>}
        {place.website && <a href={place.website} target="_blank" rel="noopener noreferrer">{place.facebook ? "Facebook" : "Website"}</a>}
        {place.maps_url && <a href={place.maps_url} target="_blank" rel="noopener noreferrer">Open the map</a>}
      </div>
      <p translate="no" className="mt-2 whitespace-nowrap text-[12px] text-[#5e5e5e] dark:text-[#ffffff]">Google Maps</p>
    </div>
  );
}

function DraftCard({ action, token, notify, ui, onDone, onNavigate }) {
  const { Badge, Button } = ui;
  const [body, setBody] = useState(action.body);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const isLead = Boolean(action.lead);
  const ready = action.status === "ready";
  const link = openLink(action.channel, action.lead);

  const act = async (work, message) => {
    setBusy(true);
    setError("");
    try {
      await work();
      notify(message);
      await onDone();
    } catch (requestError) {
      setError(requestError.message || "That did not work. Try again.");
      setBusy(false);
    }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(action.body);
      notify("Message copied");
    } catch {
      setError("Your browser blocked copying. Select the text and copy it.");
    }
  };

  return (
    <article className={`${PANEL} p-4 sm:p-5`}>
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="break-words text-sm font-extrabold leading-5">{action.title}</p>
          <p className="mt-1 break-words text-xs leading-5 text-[#777883]">
            {isLead ? `${VERTICALS[action.lead.vertical] || "Shop"} · ${action.lead.area || "Cambodia"}` : `${action.company_name || "Merchant"} · ${action.recipient || ""}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5 sm:gap-2">
          <Badge tone="violet">{AGENT_NAMES[action.agent]}</Badge>
          <Badge>{CHANNELS[action.channel] || action.channel}</Badge>
          {action.source === "template" && <Badge tone="yellow">Template, not AI</Badge>}
        </div>
      </div>
      <p className="mt-3 break-words text-xs font-semibold leading-5 text-[#4d4e57]">{action.reason}</p>
      {action.lead?.on_google && <div className="mt-3"><GoogleDetails lead={action.lead} token={token} /></div>}
      {action.evidence.length > 0 && (
        <details className="mt-2 text-xs text-[#777883]">
          <summary className="cursor-pointer py-1 font-semibold text-[#6957f5]">What this is based on</summary>
          <ul className="mt-2 space-y-1 break-words">{action.evidence.map((line) => <li key={line}>{line}</li>)}</ul>
        </details>
      )}
      {ready ? (
        <p className="mt-4 whitespace-pre-wrap break-words rounded-xl bg-[#fafafd] p-3.5 text-base leading-7 text-[#292a31] sm:p-4 sm:text-sm sm:leading-6">{action.body}</p>
      ) : (
        <textarea aria-label={`Message to ${action.title}`} value={body} maxLength={4000} onChange={(event) => setBody(event.target.value)} rows={Math.min(14, Math.max(5, body.split("\n").length + Math.ceil(body.length / 110)))} className="mt-4 min-h-[150px] w-full resize-y rounded-xl border border-[#dfdfe8] bg-white p-3.5 text-base leading-6 text-[#292a31] outline-none focus:border-[#887bf3] max-sm:max-h-[70vh] max-sm:[field-sizing:content] sm:min-h-[120px] sm:p-4 sm:text-sm sm:leading-6" />
      )}
      <ErrorNote>{error}</ErrorNote>
      <div className="mt-4 grid gap-2 sm:flex sm:flex-wrap sm:items-center sm:justify-end">
        {action.conversation_id && <Button variant="ghost" size="sm" className="w-full sm:w-auto" onClick={() => onNavigate?.("support")}>Open support</Button>}
        <Button variant="outline" size="sm" className="w-full sm:w-auto" disabled={busy} onClick={() => act(() => api.adminDismissAgentAction(token, action.id), "Draft dismissed")}><X size={14} /> Dismiss</Button>
        {ready ? (
          <>
            <Button variant="outline" size="sm" className="w-full sm:w-auto" onClick={copy}><Copy size={14} /> Copy message</Button>
            {link && <a href={link.href} target="_blank" rel="noopener noreferrer" className="inline-flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-[#f0efff] px-3 text-sm font-semibold text-[#5b4be3] sm:h-9 sm:w-auto sm:text-xs"><ExternalLink size={14} /> {link.label}</a>}
            <Button size="sm" className="w-full sm:w-auto" disabled={busy} onClick={() => act(() => api.adminMarkAgentActionSent(token, action.id), "Marked as sent. A follow-up is planned.")}><Send size={14} /> I sent it</Button>
          </>
        ) : (
          <Button size="sm" className="w-full sm:w-auto" disabled={busy || !body.trim()} onClick={() => act(() => api.adminApproveAgentAction(token, action.id, body), isLead && action.channel !== "telegram_bot" ? "Approved. Find it under Ready to send." : "Message sent")}>
            <Send size={14} /> {busy ? "Working..." : isLead && action.channel !== "telegram_bot" ? "Approve" : "Approve and send"}
          </Button>
        )}
      </div>
    </article>
  );
}

function Drafts({ status, empty, token, notify, ui, refreshTeam, onNavigate, stamp }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    try {
      setRows(await api.adminAgentActions(token, status));
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Could not load drafts");
    }
  }, [token, status]);
  useEffect(() => { load(); }, [load, stamp]);
  const done = async () => { await load(); await refreshTeam(); };
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!rows) return <p className="mt-6 text-sm text-[#92939d]">Loading...</p>;
  if (rows.length === 0) return <p className={`${PANEL} mt-4 px-4 py-10 text-center text-sm text-[#777883] sm:mt-5 sm:px-5`}>{empty}</p>;
  return <div className="mt-4 space-y-3 sm:mt-5 sm:space-y-4">{rows.map((action) => <DraftCard key={action.id} action={action} token={token} notify={notify} ui={ui} onDone={done} onNavigate={onNavigate} />)}</div>;
}

function History({ token, ui, stamp }) {
  const { Badge } = ui;
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api.adminAgentActions(token, "history").then(setRows).catch((requestError) => setError(requestError.message || "Could not load history"));
  }, [token, stamp]);
  if (error) return <ErrorNote>{error}</ErrorNote>;
  if (!rows) return <p className="mt-6 text-sm text-[#92939d]">Loading...</p>;
  if (rows.length === 0) return <p className={`${PANEL} mt-4 px-4 py-10 text-center text-sm text-[#777883] sm:mt-5 sm:px-5`}>Nothing has been sent or dismissed yet.</p>;
  return (
    <div className={`${PANEL} mt-4 divide-y divide-[#f0f0f3] sm:mt-5`}>
      {rows.map((action) => (
        <details key={action.id} className="px-4 py-4 text-xs sm:px-5">
          <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1.5">
            <Badge tone={action.status === "sent" ? "green" : "neutral"}>{action.status}</Badge>
            {action.kind === "support_auto_reply" && <Badge tone="violet">Answered by itself</Badge>}
            <span className="min-w-0 break-words font-bold">{action.title}</span>
            <span className="break-words text-[#777883]">{AGENT_NAMES[action.agent]} · {when(action.sent_at || action.decided_at)}</span>
          </summary>
          <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-[#4d4e57] sm:text-xs sm:leading-5">{action.body}</p>
        </details>
      ))}
    </div>
  );
}

function Leads({ token, notify, ui, refreshTeam, stamp }) {
  const { Badge, Button, Dropdown, Field, Modal } = ui;
  const [filters, setFilters] = useState({ status: "", vertical: "", search: "", page: 1 });
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(null);
  const [formError, setFormError] = useState("");
  const [importText, setImportText] = useState(null);
  const [importResult, setImportResult] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.adminLeads(token, { ...filters, search: filters.search.trim() }));
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Could not load leads");
    }
  }, [token, filters]);
  useEffect(() => {
    const timer = setTimeout(load, filters.search ? 250 : 0);
    return () => clearTimeout(timer);
  }, [load, filters.search, stamp]);

  const filter = (changes) => setFilters((current) => ({ ...current, page: 1, ...changes }));
  const refresh = async () => { await load(); await refreshTeam(); };
  const setStatus = async (lead, status) => {
    try {
      await api.adminUpdateLead(token, lead.id, { status });
      notify(`${lead.name}: ${LEAD_STATUS[status].label}`);
      await refresh();
    } catch (requestError) {
      setError(requestError.message || "Could not update the lead");
    }
  };
  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setFormError("");
    const { id, on_google: _onGoogle, email_consent, ...body } = draft;
    try {
      if (id) await api.adminUpdateLead(token, id, { ...body, email_consent });
      else await api.adminCreateLead(token, body);
      notify(id ? "Lead updated" : "Lead added");
      setDraft(null);
      await refresh();
    } catch (requestError) {
      setFormError(requestError.message || "Could not save the lead");
    } finally {
      setBusy(false);
    }
  };
  const runImport = async () => {
    setBusy(true);
    setFormError("");
    try {
      const result = await api.adminImportLeads(token, importText);
      setImportResult(result);
      notify(`${result.created} shops added`);
      await refresh();
    } catch (requestError) {
      setFormError(requestError.message || "Could not import the list");
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    setBusy(true);
    try {
      await api.adminDeleteLead(token, confirm.id);
      notify("Lead deleted");
      setConfirm(null);
      await refresh();
    } catch (requestError) {
      setFormError(requestError.message || "Could not delete the lead");
    } finally {
      setBusy(false);
    }
  };
  const edit = (lead) => { setFormError(""); setDraft({ id: lead.id, on_google: lead.on_google, email_consent: Boolean(lead.email_consent_at), ...Object.fromEntries(Object.keys(EMPTY_LEAD).map((key) => [key, lead[key] || ""])) }); };
  const field = (key) => ({ value: draft[key], onChange: (event) => setDraft({ ...draft, [key]: event.target.value }) });
  const verticalOptions = Object.entries(VERTICALS).map(([value, label]) => ({ value, label }));

  return (
    <>
      <div className="mt-4 flex flex-col gap-2 sm:mt-5 sm:flex-row sm:flex-wrap sm:items-center">
        <label className="relative w-full min-w-0 sm:min-w-[200px] sm:flex-1 sm:max-w-[320px]">
          <Search size={14} className="absolute left-3 top-[15px] text-[#92939d] sm:top-3" />
          <input aria-label="Search leads" placeholder="Search name, phone or address" value={filters.search} onChange={(event) => filter({ search: event.target.value })} className={`${INPUT} w-full pl-9`} />
        </label>
        <div className="grid grid-cols-1 gap-2 min-[360px]:grid-cols-2 sm:flex sm:items-center">
          <div className="min-w-0 sm:w-[156px]"><Dropdown value={filters.status} onChange={(status) => filter({ status })} triggerClass={`${INPUT} w-full`} options={[{ value: "", label: "Every status" }, ...Object.entries(LEAD_STATUS).map(([value, item]) => ({ value, label: item.label }))]} /></div>
          <div className="min-w-0 sm:w-[184px]"><Dropdown value={filters.vertical} onChange={(vertical) => filter({ vertical })} triggerClass={`${INPUT} w-full`} align="right" options={[{ value: "", label: "Every shop type" }, ...verticalOptions]} /></div>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:flex lg:ml-auto">
          <Button variant="outline" size="sm" className="min-h-11 w-full sm:min-h-0 sm:w-auto" onClick={() => { setFormError(""); setImportResult(null); setImportText(""); }}><Upload size={14} /> Paste a list</Button>
          <Button size="sm" className="min-h-11 w-full sm:min-h-0 sm:w-auto" onClick={() => { setFormError(""); setDraft({ ...EMPTY_LEAD }); }}><Plus size={14} /> Add shop</Button>
        </div>
      </div>
      <ErrorNote>{error}</ErrorNote>
      {!data ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data.items.length === 0 ? (
        <p className={`${PANEL} mt-4 px-4 py-10 text-center text-sm text-[#777883] sm:mt-5 sm:px-5`}>{filters.search || filters.status || filters.vertical ? "No shop matches these filters." : "No leads yet. Run the lead finder, or add shops you know."}</p>
      ) : (
        <div className={`${PANEL} mt-4 divide-y divide-[#f0f0f3] sm:mt-5`}>
          {data.items.map((lead) => (
            <div key={lead.id} className="grid gap-x-3 gap-y-3 px-4 py-4 text-xs sm:grid-cols-[minmax(0,1fr)_auto] sm:gap-x-5 sm:px-5 lg:flex lg:flex-wrap lg:items-center lg:gap-x-5">
              <div className="flex min-w-0 items-start gap-3 sm:col-start-1 sm:row-start-1 lg:flex-1 lg:basis-[220px]">
                <div className="flex h-12 w-12 shrink-0 flex-col items-center justify-center rounded-xl bg-[#f7f6ff] text-center" title={lead.score_reasons.join("\n")}>
                  <p className="text-lg font-extrabold leading-none">{lead.score}</p>
                  <p className="mt-1 text-[10px] font-semibold uppercase tracking-wide text-[#777883]">score</p>
                </div>
                <div className="min-w-0 flex-1">
                  <button type="button" onClick={() => edit(lead)} className="break-words text-left text-sm font-bold leading-5 hover:text-[#6957f5]">{lead.name}</button>
                  <p className="mt-1 break-words text-[#777883]">{VERTICALS[lead.vertical]} · {lead.address || lead.area || "No address"}</p>
                  {lead.on_google && <div className="mt-2"><GoogleDetails lead={lead} token={token} /></div>}
                  {lead.notes && <p className="mt-1 line-clamp-2 break-words text-[#4d4e57]">{lead.notes}</p>}
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-xs sm:col-start-1 sm:row-start-2 lg:min-w-[150px] lg:gap-x-3 lg:gap-y-1">
                {lead.phone && <a href={`tel:${lead.phone}`} className={CONTACT_LINK}>{lead.phone}</a>}
                {lead.in_bot && <span className="rounded-lg bg-[#edf9e4] px-2 py-1 text-[11px] font-semibold text-[#4f8b32]">In the bot</span>}
                {lead.email_consent_at && <span className="rounded-lg bg-[#eaf4ff] px-2 py-1 text-[11px] font-semibold text-[#3579b8]">{lead.email_clicked_at ? "Clicked an email" : "Agreed to emails"}</span>}
                {lead.telegram && <a href={`https://t.me/${lead.telegram}`} target="_blank" rel="noopener noreferrer" className={CONTACT_LINK}>Telegram</a>}
                {lead.facebook && <a href={lead.facebook} target="_blank" rel="noopener noreferrer" className={CONTACT_LINK}>Facebook</a>}
                {lead.email && <a href={`mailto:${lead.email}`} className={CONTACT_LINK}>Email</a>}
              </div>
              <div className="flex items-start gap-2 sm:col-start-2 sm:row-start-1 sm:row-span-2 sm:w-[190px] lg:row-auto lg:w-[170px]">
                <div className="min-w-0 flex-1">
                  <Dropdown value={lead.status} onChange={(status) => setStatus(lead, status)} triggerClass={`${INPUT} w-full`} align="right" options={Object.entries(LEAD_STATUS).map(([value, item]) => ({ value, label: item.label }))} />
                  {lead.last_contacted_at && <p className="mt-1.5 break-words text-[11px] leading-4 text-[#777883]">Messaged {lead.contact_count} time{lead.contact_count === 1 ? "" : "s"}{lead.next_follow_up_at ? `, follow up ${when(lead.next_follow_up_at)}` : ""}</p>}
                </div>
                <button type="button" aria-label={`Delete ${lead.name}`} onClick={() => { setFormError(""); setConfirm(lead); }} className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-[#92939d] transition hover:bg-[#fff1ee] hover:text-[#c2564b] lg:h-9 lg:w-9"><Trash2 size={15} /></button>
              </div>
            </div>
          ))}
        </div>
      )}
      {data && data.total > 0 && (
        <div className="mt-3 flex flex-col gap-3 text-xs text-[#777883] sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <span className="leading-5">{data.total} shops</span>
          {data.pages > 1 && <span className="flex items-center justify-between gap-2 sm:justify-start"><Button variant="outline" size="sm" className="min-h-10 sm:min-h-0" disabled={data.page <= 1} onClick={() => filter({ page: data.page - 1 })}>Previous</Button>{data.page} of {data.pages}<Button variant="outline" size="sm" className="min-h-10 sm:min-h-0" disabled={data.page >= data.pages} onClick={() => filter({ page: data.page + 1 })}>Next</Button></span>}
        </div>
      )}

      <Modal open={Boolean(draft)} title={draft?.id ? "Edit shop" : "Add shop"} onClose={() => setDraft(null)}>
        {draft && (
          <form onSubmit={save} className="space-y-4">
            {draft.on_google && <p className="rounded-xl bg-[#fafafd] p-3 text-xs leading-5 text-[#4d4e57]">Google does not allow copying its listings into your own list. After you talk to the shop, type the name and number the owner gives you.</p>}
            <Field label="Shop name" required maxLength={160} {...field("name")} />
            <div><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Shop type</span><Dropdown value={draft.vertical} onChange={(vertical) => setDraft({ ...draft, vertical })} options={verticalOptions} /></div>
            <div className="grid gap-3 sm:grid-cols-2 sm:gap-4">
              <Field label="Phone" {...field("phone")} />
              <Field label="Telegram username" {...field("telegram")} />
              <Field label="Facebook page" {...field("facebook")} />
              <Field label="Email" {...field("email")} />
              <Field label="City" {...field("area")} />
              <Field label="Address" {...field("address")} />
            </div>
            <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Notes</span><textarea rows={3} maxLength={4000} className="w-full rounded-xl border border-[#dfdfe8] bg-white p-3 text-base text-[#292a31] sm:text-sm" {...field("notes")} /></label>
            {draft.id && <label className="flex cursor-pointer items-start gap-2.5 text-xs leading-5 text-[#4d4e57]"><input type="checkbox" checked={draft.email_consent} onChange={(event) => setDraft({ ...draft, email_consent: event.target.checked })} className="mt-0.5 h-4 w-4 accent-[#6957f5]" /><span><span className="font-semibold">The shop agreed to get emails</span><br />Tick this only if they told you yes. It adds them to Mailing.</span></label>}
            <ErrorNote>{formError}</ErrorNote>
            <div className="flex gap-2"><Button type="button" variant="outline" className="flex-1 sm:flex-none" onClick={() => setDraft(null)}>Cancel</Button><Button type="submit" className="flex-1 sm:flex-none" disabled={busy}>{busy ? "Saving..." : "Save"}</Button></div>
          </form>
        )}
      </Modal>
      <Modal open={importText !== null} title="Paste a list of shops" description="Copy rows from a spreadsheet, or paste CSV. The first row must name the columns." onClose={() => setImportText(null)}>
        <textarea aria-label="Shop list" rows={9} value={importText || ""} onChange={(event) => setImportText(event.target.value)} placeholder={"name,type,phone,telegram,facebook,area\nDara Phone,electronics,012 345 678,,,Phnom Penh"} className="w-full rounded-xl border border-[#dfdfe8] bg-white p-3 font-mono text-base leading-6 sm:text-xs sm:leading-4" />
        <p className="mt-2 text-xs text-[#777883]">Types: electronics, coffee, restaurant, mart, shop.</p>
        {importResult && <div className="mt-3 rounded-xl bg-[#fafafd] p-3 text-xs"><p className="font-bold">{importResult.created} added, {importResult.skipped} skipped</p>{importResult.errors.map((line) => <p key={line} className="mt-1 break-words text-[#777883]">{line}</p>)}</div>}
        <ErrorNote>{formError}</ErrorNote>
        <div className="mt-4 flex gap-2"><Button variant="outline" className="flex-1 sm:flex-none" onClick={() => setImportText(null)}>Close</Button><Button className="flex-1 sm:flex-none" disabled={busy || !importText?.trim()} onClick={runImport}>{busy ? "Adding..." : "Add shops"}</Button></div>
      </Modal>
      <Modal open={Boolean(confirm)} title={`Delete ${confirm?.name || ""}?`} description="This also deletes its drafts and history. The lead finder may add it again. To stop that, set it to Do not contact instead." onClose={() => setConfirm(null)}>
        <ErrorNote>{formError}</ErrorNote>
        <div className="flex gap-2"><Button variant="outline" className="flex-1 sm:flex-none" onClick={() => setConfirm(null)}>Cancel</Button><Button variant="danger" className="flex-1 sm:flex-none" disabled={busy} onClick={remove}>Delete</Button></div>
      </Modal>
    </>
  );
}

function Settings({ team, ui, token, notify, refreshTeam, onRun, running }) {
  const { Badge, Button, Dropdown } = ui;
  const [error, setError] = useState("");
  const [limits, setLimits] = useState({});
  const [googleKey, setGoogleKey] = useState("");
  const config = team.config;
  const save = async (changes, message = "Settings saved") => {
    try {
      await api.adminUpdateAgentConfig(token, changes);
      setError("");
      notify(message);
      await refreshTeam();
    } catch (requestError) {
      setError(requestError.message || "Could not save settings");
    }
  };
  const saveKey = async (event) => {
    event.preventDefault();
    try {
      await api.adminSaveGoogleKey(token, googleKey.trim());
      setGoogleKey("");
      setError("");
      notify("Google Maps key saved");
      await refreshTeam();
    } catch (requestError) {
      setError(requestError.message || "Could not save the key");
    }
  };
  const toggle = (key, value) => {
    const next = config[key].includes(value) ? config[key].filter((item) => item !== value) : [...config[key], value];
    if (next.length === 0) { setError("Keep at least one selected."); return; }
    save({ [key]: next });
  };
  const chip = (key, value, label) => {
    const on = config[key].includes(value);
    return <button key={value} type="button" aria-pressed={on} onClick={() => toggle(key, value)} className={`inline-flex min-h-10 items-center justify-center rounded-lg px-3 py-2 text-xs font-semibold transition sm:min-h-0 ${on ? "bg-[#6957f5] text-white" : "bg-[#f5f5f8] text-[#5b5c66]"}`}>{label}</button>;
  };
  return (
    <>
      <ErrorNote>{error}</ErrorNote>
      <div className={`${PANEL} mt-4 divide-y divide-[#f0f0f3] sm:mt-5`}>
        {AGENTS.map((agent) => {
          const setting = config.agents[agent.key];
          const last = team.last_runs[agent.key];
          const busy = running.has(agent.key) || last?.status === "running";
          return (
            <section key={agent.key} className="grid gap-4 px-4 py-4 sm:px-5 sm:py-5 md:grid-cols-[minmax(0,1fr)_auto] md:items-start md:gap-x-6">
              <div className="min-w-0 md:col-start-1 md:row-start-1">
                <h3 className="text-sm font-extrabold">{agent.name}</h3>
                <p className="mt-1 break-words text-xs leading-5 text-[#777883]">{agent.job} {setting.always ? (agent.key === "support" ? "Always on, checks every few seconds" : "Always on, works every hour up to its limit") : agent.when}.</p>
                {agent.key !== "manager" && (
                  <label className="mt-3 flex w-fit cursor-pointer items-center gap-2 text-xs font-semibold text-[#4f5059]">
                    <input type="checkbox" checked={setting.always} onChange={() => save({ agents: { [agent.key]: { always: !setting.always } } })} className="h-4 w-4 accent-[#6957f5]" /> Work 24/7
                  </label>
                )}
                {agent.key === "support" && (
                  <label className="mt-2 flex w-fit max-w-[520px] cursor-pointer items-start gap-2 text-xs font-semibold text-[#4f5059]">
                    <input type="checkbox" checked={config.auto_reply} onChange={() => save({ auto_reply: !config.auto_reply })} className="mt-0.5 h-4 w-4 accent-[#6957f5]" />
                    <span>Answer by itself when a help guide covers the question<span className="mt-1 block font-normal leading-5 text-[#777883]">Sends without your approval, as "Chmaba assistant". Payments, account, security, complaints, photos and anything unclear still wait for you.</span></span>
                  </label>
                )}
                {last && (
                  <div className="mt-3 text-xs">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                      <Badge tone={last.status === "ok" ? "green" : last.status === "failed" ? "red" : "neutral"}>{busy ? "Working" : last.status === "ok" ? "Finished" : last.status}</Badge>
                      <span className="text-[#777883]">{when(last.finished_at || last.started_at)}</span>
                    </div>
                    {!busy && <p className="mt-2 whitespace-pre-line break-words leading-5 text-[#4d4e57]">{last.summary}</p>}
                  </div>
                )}
              </div>
              <div className="flex flex-wrap items-end gap-x-4 gap-y-3 md:col-start-2 md:row-start-1 md:flex-nowrap md:items-start">
                {agent.limit && (
                  <label className="text-xs font-semibold text-[#4f5059]">{agent.limit}
                    <input type="number" min={1} max={100} value={limits[agent.key] ?? setting.limit} onChange={(event) => setLimits({ ...limits, [agent.key]: event.target.value })} onBlur={() => { const value = Number(limits[agent.key]); setLimits(({ [agent.key]: _, ...rest }) => rest); if (value >= 1 && value <= 100 && value !== setting.limit) save({ agents: { [agent.key]: { limit: Math.round(value) } } }); }} className={`${INPUT} mt-1.5 block w-[96px]`} />
                  </label>
                )}
                <div className="flex items-center gap-2 pt-1">
                  <Button variant="outline" size="sm" className="min-h-11 sm:min-h-0" disabled={busy} onClick={() => onRun(agent.key)}><Play size={13} /> {busy ? "Working..." : "Run now"}</Button>
                  <button type="button" role="switch" aria-checked={setting.enabled} aria-label={`Run ${agent.name} on schedule`} onClick={() => save({ agents: { [agent.key]: { enabled: !setting.enabled } } }, `${agent.name} ${setting.enabled ? "switched off" : "switched on"}`)} className={`relative h-6 w-11 shrink-0 rounded-full transition after:absolute after:-inset-2 after:content-[''] ${setting.enabled ? "bg-[#6957f5]" : "bg-[#c9c9d2]"}`}><span className={`absolute top-1 h-4 w-4 rounded-full bg-[#ffffff] transition-all ${setting.enabled ? "left-6" : "left-1"}`} /></button>
                </div>
              </div>
            </section>
          );
        })}
      </div>
      <BotSettings team={team} token={token} notify={notify} ui={ui} refreshTeam={refreshTeam} />
      <GroupApprovals team={team} token={token} notify={notify} ui={ui} refreshTeam={refreshTeam} />
      <EmailSeries token={token} notify={notify} ui={ui} />
      <form onSubmit={saveKey} className={`${PANEL} mt-4 flex flex-wrap items-end gap-3 p-4 sm:p-5`}>
        <label className="w-full min-w-0 sm:w-auto sm:flex-1 text-xs font-bold">Google Maps key {team.google_ready && <Badge tone="green">Saved</Badge>}
          <input type="password" autoComplete="off" value={googleKey} onChange={(event) => setGoogleKey(event.target.value)} placeholder={team.google_ready ? "Paste a new key to replace it" : "Paste your Places API key"} className={`${INPUT} mt-2 block w-full font-normal`} />
        </label>
        <Button type="submit" disabled={!googleKey.trim()}>Save key</Button>
        <p className="w-full text-xs leading-5 text-[#777883]">Create it in Google Cloud with "Places API (New)" switched on, and restrict it to that API.</p>
      </form>
      <div className={`${PANEL} mt-4 grid gap-5 p-4 sm:grid-cols-2 sm:gap-6 sm:p-5 md:grid-cols-3`}>
        <div><p className="mb-2 text-xs font-bold">Message language</p><Dropdown value={config.language} onChange={(language) => save({ language })} options={[{ value: "both", label: "Khmer and English" }, { value: "km", label: "Khmer only" }, { value: "en", label: "English only" }]} /></div>
        <div><p className="mb-2 text-xs font-bold">Cities to search</p><div className="flex flex-wrap gap-1.5 sm:gap-2">{team.areas.map((area) => chip("areas", area.key, area.label))}</div></div>
        <div className="sm:col-span-2 md:col-span-1"><p className="mb-2 text-xs font-bold">Shop types to find</p><div className="flex flex-wrap gap-1.5 sm:gap-2">{Object.entries(VERTICALS).filter(([key]) => key !== "general").map(([key, label]) => chip("verticals", key, label))}</div></div>
      </div>
    </>
  );
}

export function AgentTeam({ token, notify, onNavigate, ui }) {
  const { AdminPageHeader } = ui;
  const [team, setTeam] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState("pending");
  const [running, setRunning] = useState(() => new Set());
  const [stamp, setStamp] = useState(0);

  const refreshTeam = useCallback(async () => {
    try {
      const next = await api.adminAgentTeam(token);
      setTeam(next);
      setError("");
      return next;
    } catch (requestError) {
      setError(requestError.message || "Could not load the AI team");
      return null;
    }
  }, [token]);
  useEffect(() => { refreshTeam(); }, [refreshTeam]);

  // Poll only while something is working, then reload the open list once.
  const working = running.size > 0 || Object.values(team?.last_runs || {}).some((run) => run.status === "running");
  useEffect(() => {
    if (!working) return undefined;
    const timer = setInterval(async () => {
      const next = await refreshTeam();
      if (next && !Object.values(next.last_runs).some((run) => run.status === "running")) {
        setRunning(new Set());
        setStamp((value) => value + 1);
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [working, refreshTeam]);

  const onRun = async (agent) => {
    setRunning((current) => new Set(current).add(agent));
    try {
      await api.adminRunAgent(token, agent);
      await refreshTeam();
    } catch (requestError) {
      setRunning((current) => { const next = new Set(current); next.delete(agent); return next; });
      setError(requestError.message || "Could not start the agent");
    }
  };

  const pending = Object.values(team?.pending || {}).reduce((sum, value) => sum + value, 0);
  const tabs = [
    { key: "pending", label: "To approve", count: pending },
    { key: "ready", label: "Ready to send", count: team?.ready },
    { key: "bot", label: "Bot chats", count: team?.bot_waiting },
    { key: "leads", label: "Leads", count: Object.values(team?.leads || {}).reduce((sum, value) => sum + value, 0) },
    { key: "channel", label: "Channel" },
    { key: "history", label: "History" },
    { key: "team", label: "Agents and settings" },
  ];
  const shared = { token, notify, ui, refreshTeam, stamp, onNavigate };
  const allOff = team && !Object.values(team.config.agents).some((agent) => agent.enabled);

  return (
    <div className="mx-auto max-w-[1160px] p-4 pb-10 sm:p-5 lg:p-8">
      <AdminPageHeader title="AI team" description={team?.config.auto_reply ? "Agents find shops and draft messages. Support answers guide questions by itself; other messages wait for you." : team?.bot.enabled ? "Agents find shops and draft messages for you to approve. The Telegram bot answers shops that write to it." : "Agents find shops and draft messages. Nothing goes to a merchant or a lead until you approve it."} />
      <ErrorNote>{error}</ErrorNote>
      {team && !team.ai_ready && <p className="mt-4 break-words rounded-xl border border-[#f4e3b8] bg-[#fff7e6] px-3 py-2.5 text-xs leading-5 text-[#8a6a1f]">No AI key is set, so drafts use fixed templates and support replies are off. <button type="button" className="font-bold underline" onClick={() => onNavigate?.("settings")}>Add a key in Settings</button></p>}
      {team && !team.worker_enabled && <p className="mt-4 break-words rounded-xl border border-[#f4e3b8] bg-[#fff7e6] px-3 py-2.5 text-xs leading-5 text-[#8a6a1f]">Schedules are stopped on the server (AGENT_TEAM_WORKER_ENABLED is false). Run now still works.</p>}
      {allOff && tab !== "team" && <p className="mt-4 break-words rounded-xl border border-[#e4e1fb] bg-[#f8f7ff] px-3 py-2.5 text-xs leading-5 text-[#4f5059]">Every agent is off. <button type="button" className="font-bold text-[#6957f5] underline" onClick={() => setTab("team")}>Run one or switch it on</button></p>}
      <div role="tablist" aria-label="AI team" className="mt-5 grid grid-cols-2 gap-1.5 rounded-2xl bg-[#f5f5f8] p-1.5 sm:mt-6 sm:grid-cols-3 lg:flex lg:gap-1 lg:overflow-x-auto lg:rounded-none lg:border-b lg:border-[#e9e9ef] lg:bg-transparent lg:p-0">
        {tabs.map((item) => (
          <button key={item.key} type="button" role="tab" aria-selected={tab === item.key} onClick={() => setTab(item.key)} className={`inline-flex min-h-11 items-center justify-center whitespace-nowrap rounded-xl px-2.5 py-2 text-xs font-bold transition sm:min-h-10 lg:-mb-px lg:min-h-0 lg:rounded-none lg:border-b-2 lg:px-3 lg:py-2.5 ${tab === item.key ? "bg-white text-[#6957f5] shadow-sm lg:border-[#6957f5] lg:bg-transparent lg:shadow-none" : "text-[#777883] hover:text-[#4f5059] lg:border-transparent"}`}>{item.label}{item.count ? ` (${item.count})` : ""}</button>
        ))}
      </div>
      {tab === "pending" && <Drafts key="pending" status="pending" empty="No drafts are waiting for you." {...shared} />}
      {tab === "ready" && <Drafts key="ready" status="ready" empty="Approved lead messages appear here for you to send by hand." {...shared} />}
      {tab === "bot" && team && <BotChats team={team} onSetup={() => setTab("team")} {...shared} />}
      {tab === "leads" && <Leads {...shared} />}
      {tab === "channel" && <ChannelPosts {...shared} />}
      {tab === "history" && <History {...shared} />}
      {tab === "team" && team && <Settings team={team} onRun={onRun} running={running} {...shared} />}
    </div>
  );
}
