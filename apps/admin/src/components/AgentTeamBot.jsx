import { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Download, Eye, Send } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { api } from "../api";

// The Telegram bot and email parts of the AI team page. Shops always write to
// the bot first; emails go only to shops that said yes.

const PANEL = "rounded-2xl border border-[#e9e9ef] bg-white";
const INPUT = "w-full min-w-0 rounded-xl border border-[#dfdfe8] bg-white px-3 text-base text-[#292a31] outline-none focus:border-[#887bf3] sm:text-xs";
const PLACES = [
  { key: "website", label: "Website" },
  { key: "facebook", label: "Facebook" },
  { key: "card", label: "Printed card" },
];
const when = (value) => (value ? new Date(value).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

function Problem({ children }) {
  return children ? <p role="alert" className="mt-3 break-words rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs leading-5 text-[#c2564b]">{children}</p> : null;
}

function Switch({ on, label, onChange, disabled }) {
  return <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled} onClick={onChange} className={`relative h-6 w-11 shrink-0 rounded-full transition disabled:opacity-50 ${on ? "bg-[#6957f5]" : "bg-[#c9c9d2]"}`}><span className={`absolute top-1 h-4 w-4 rounded-full bg-[#ffffff] transition-all ${on ? "left-6" : "left-1"}`} /></button>;
}

export function BotChats({ token, notify, ui, team, refreshTeam, onSetup }) {
  const { Badge, Button } = ui;
  const [chats, setChats] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef(null);
  const open = chats?.find((chat) => chat.id === openId) || null;

  const load = useCallback(async () => {
    try {
      const rows = await api.adminBotChats(token);
      setChats(rows);
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Could not load the chats");
    }
  }, [token]);
  const loadMessages = useCallback(async (id) => {
    if (!id) return;
    try {
      setMessages(await api.adminLeadMessages(token, id));
    } catch (requestError) {
      setError(requestError.message || "Could not load the messages");
    }
  }, [token]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => { setMessages([]); setText(""); loadMessages(openId); }, [openId, loadMessages]);
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      load();
      loadMessages(openId);
    }, 8000);
    return () => clearInterval(timer);
  }, [load, loadMessages, openId]);
  useEffect(() => { endRef.current?.scrollIntoView({ block: "nearest" }); }, [messages.length]);

  const act = async (work, message) => {
    setBusy(true);
    setError("");
    try {
      await work();
      if (message) notify(message);
      await Promise.all([load(), loadMessages(openId), refreshTeam()]);
      return true;
    } catch (requestError) {
      setError(requestError.message || "That did not work. Try again.");
      return false;
    } finally {
      setBusy(false);
    }
  };
  const reply = async (event) => {
    event.preventDefault();
    if (await act(() => api.adminReplyToLead(token, openId, text.trim()))) setText("");
  };

  if (!chats) return error ? <Problem>{error}</Problem> : <p className="mt-6 text-sm text-[#92939d]">Loading...</p>;
  if (chats.length === 0) {
    return (
      <div className={`${PANEL} mt-4 px-4 py-10 text-center text-sm text-[#777883] sm:mt-5`}>
        <p>{team.bot.enabled ? "No shop has written to the bot yet. Share its link or QR code." : "The Telegram bot is off."}</p>
        <Button variant="soft" size="sm" className="mt-4" onClick={onSetup}>{team.bot.enabled ? "Get the link" : "Set up the bot"}</Button>
      </div>
    );
  }
  const stateBadge = (chat) => chat.needs_person ? <Badge tone="red">Needs you</Badge> : chat.bot_state === "stopped" ? <Badge>Stopped</Badge> : chat.bot_state === "person" ? <Badge tone="blue">With your team</Badge> : <Badge tone="green">Bot answers</Badge>;
  return (
    <>
      <Problem>{error}</Problem>
      <div className={`${PANEL} mt-4 overflow-hidden sm:mt-5 md:grid md:h-[620px] md:grid-cols-[300px_minmax(0,1fr)]`}>
        <ul className={`divide-y divide-[#f0f0f3] overflow-y-auto md:border-r md:border-[#f0f0f3] ${open ? "hidden md:block" : ""}`}>
          {chats.map((chat) => (
            <li key={chat.id}>
              <button type="button" aria-current={chat.id === openId} onClick={() => setOpenId(chat.id)} className={`w-full px-4 py-3.5 text-left ${chat.id === openId ? "bg-[#f8f7ff]" : "hover:bg-[#fafafd]"}`}>
                <span className="flex items-center justify-between gap-2"><span className="truncate text-sm font-bold">{chat.name}</span>{stateBadge(chat)}</span>
                <span className="mt-1 block text-xs text-[#777883]">{when(chat.last_shop_message_at)}{chat.came_from ? `, from ${chat.came_from}` : ""}</span>
              </button>
            </li>
          ))}
        </ul>
        {open ? (
          <div className="flex min-h-[420px] flex-col md:min-h-0">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#f0f0f3] px-4 py-3">
              <div className="min-w-0">
                <button type="button" onClick={() => setOpenId(null)} className="mb-1 text-xs font-bold text-[#6957f5] md:hidden">All chats</button>
                <p className="truncate text-sm font-extrabold">{open.name}</p>
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-[#777883]">{open.phone && <a href={`tel:${open.phone}`} className="font-semibold text-[#6957f5]">{open.phone}</a>}{open.telegram && <span>@{open.telegram}</span>}{open.email_consent_at && <span>Agreed to emails</span>}</p>
              </div>
              {open.bot_state === "person" && <Button variant="outline" size="sm" disabled={busy} onClick={() => act(() => api.adminSetLeadBot(token, open.id, "active"), "The bot answers this shop again")}>Give back to the bot</Button>}
              {open.bot_state === "active" && <Button variant="outline" size="sm" disabled={busy} onClick={() => act(() => api.adminSetLeadBot(token, open.id, "person"), "You have this chat now")}>Take over</Button>}
            </div>
            <div className="max-h-[55vh] flex-1 space-y-2.5 overflow-y-auto bg-[#fafafd] p-4 md:max-h-none">
              {messages.map((message) => (
                <div key={message.id} className={`flex ${message.author === "shop" ? "" : "justify-end"}`}>
                  <div className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-6 ${message.author === "shop" ? "bg-white text-[#292a31]" : message.author === "bot" ? "bg-[#f0efff] text-[#3f3796] dark:text-[#cfc9ff]" : "bg-[#6957f5] text-white"}`}>
                    <p className="whitespace-pre-wrap break-words">{message.body}</p>
                    <p className="mt-1 text-[11px] opacity-70">{message.author === "shop" ? "Shop" : message.author === "bot" ? "Bot" : "Your team"}, {when(message.created_at)}</p>
                  </div>
                </div>
              ))}
              <div ref={endRef} />
            </div>
            {open.bot_state === "stopped" ? <p className="px-4 py-4 text-xs text-[#777883]">This shop asked us to stop or blocked the bot. You cannot message it here.</p> : (
              <form onSubmit={reply} className="flex items-end gap-2 border-t border-[#f0f0f3] p-3">
                <textarea aria-label={`Reply to ${open.name}`} rows={2} maxLength={4000} value={text} onChange={(event) => setText(event.target.value)} placeholder="Write a reply. The bot then leaves this chat to you." className={`${INPUT} py-2.5 sm:text-sm`} />
                <Button type="submit" disabled={busy || !text.trim()}><Send size={15} /> Send</Button>
              </form>
            )}
          </div>
        ) : <p className="hidden items-center justify-center text-sm text-[#777883] md:flex">Choose a chat</p>}
      </div>
    </>
  );
}

function BotLink({ username, notify, place }) {
  const url = `https://t.me/${username}?start=${place.key}`;
  const boxRef = useRef(null);
  const copy = () => navigator.clipboard.writeText(url).then(() => notify("Link copied")).catch(() => notify("Your browser blocked copying"));
  const download = () => {
    const svg = boxRef.current?.querySelector("svg");
    if (!svg) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }));
    link.download = `chmaba-telegram-${place.key}.svg`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  return (
    <div className="flex items-center gap-3 rounded-xl border border-[#e9e9ef] p-3">
      <div ref={boxRef} className="shrink-0 rounded-lg bg-[#ffffff] p-1.5"><QRCodeSVG value={url} size={72} marginSize={1} /></div>
      <div className="min-w-0">
        <p className="text-xs font-bold">{place.label}</p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1.5 text-xs font-bold text-[#6957f5]">
          <button type="button" onClick={copy} className="inline-flex items-center gap-1.5"><Copy size={13} /> Copy link</button>
          <button type="button" onClick={download} className="inline-flex items-center gap-1.5"><Download size={13} /> QR code</button>
        </div>
      </div>
    </div>
  );
}

export function BotSettings({ token, notify, ui, team, refreshTeam }) {
  const { Badge, Button } = ui;
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { connected, enabled, username, platform_bot_available: canReuse } = team.bot;
  const save = async (body, message) => {
    setBusy(true);
    setError("");
    try {
      await api.adminUpdateSalesBot(token, body);
      setValue("");
      notify(message);
      await refreshTeam();
    } catch (requestError) {
      setError(requestError.message || "Could not save the bot");
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className={`${PANEL} mt-4 p-4 sm:p-5`}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="flex flex-wrap items-center gap-2 text-sm font-extrabold">Telegram sales bot {connected && <Badge tone="green">@{username}</Badge>}</h3>
          <p className="mt-1 text-xs leading-5 text-[#777883]">Answers shops that write to it, day and night, without your approval. It passes buyers and hard questions to you.</p>
        </div>
        <Switch on={enabled} disabled={busy || !connected} label="Telegram sales bot" onChange={() => save({ enabled: !enabled }, enabled ? "Bot switched off" : "Bot switched on")} />
      </div>
      {!connected && canReuse && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-[#f8f7ff] p-4">
          <p className="min-w-0 flex-1 basis-[240px] text-xs leading-5 text-[#4d4e57]"><span className="font-bold">Use the bot you already have.</span> Your team alerts and shopper sign-in keep working.</p>
          <Button size="sm" disabled={busy} onClick={() => save({ use_platform_bot: true }, "Bot connected. Now switch it on.")}>{busy ? "Working..." : "Use this bot"}</Button>
        </div>
      )}
      <form onSubmit={(event) => { event.preventDefault(); save({ token: value.trim() }, "Bot connected"); }} className="mt-4 flex flex-wrap items-end gap-3">
        <label className="w-full min-w-0 text-xs font-bold sm:w-auto sm:flex-1">{!connected && canReuse ? "Or use another bot" : "Bot token"}
          <input type="password" autoComplete="off" value={value} onChange={(event) => setValue(event.target.value)} placeholder={connected ? "Paste a new token to change the bot" : "Paste the token from @BotFather"} className={`${INPUT} mt-2 h-11 font-normal sm:h-10`} />
        </label>
        <Button type="submit" disabled={busy || !value.trim()}>{busy ? "Working..." : "Connect"}</Button>
        {connected && <Button type="button" variant="outline" disabled={busy} onClick={() => save({ token: "" }, "Bot removed")}>Remove</Button>}
      </form>
      <Problem>{error}</Problem>
      {enabled && username && <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{PLACES.map((place) => <BotLink key={place.key} username={username} notify={notify} place={place} />)}</div>}
    </section>
  );
}

export function GroupApprovals({ token, notify, ui, team, refreshTeam }) {
  const { Badge, Button } = ui;
  const [error, setError] = useState("");
  const on = team.config.telegram_approvals;
  const linked = team.my_telegram_connected;
  const possible = team.bot.connected && team.group_ready;
  const toggle = async () => {
    try {
      await api.adminUpdateAgentConfig(token, { telegram_approvals: !on });
      setError("");
      notify(on ? "Group approvals switched off" : "New drafts will appear in your group");
      await refreshTeam();
    } catch (requestError) {
      setError(requestError.message || "Could not save the setting");
    }
  };
  const connect = async () => {
    const tab = window.open("", "_blank");
    try {
      const link = await api.adminTelegramLink(token);
      if (tab) { tab.opener = null; tab.location.href = link.url; }
      setError("");
    } catch (requestError) {
      tab?.close();
      setError(requestError.message || "Could not make the link");
    }
  };
  return (
    <section className={`${PANEL} mt-4 p-4 sm:p-5`}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="text-sm font-extrabold">Approve in your Telegram group</h3>
          <p className="mt-1 text-xs leading-5 text-[#777883]">Posts each draft to your operations group with Approve and Dismiss buttons. Everyone in the group can read the drafts. Only admins who connected their Telegram can press the buttons.</p>
        </div>
        <Switch on={on} disabled={!possible && !on} label="Approve in your Telegram group" onChange={toggle} />
      </div>
      {!team.bot.connected && <p className="mt-3 text-xs font-semibold text-[#8a6a1f]">Connect the Telegram bot above first.</p>}
      {team.bot.connected && !team.group_ready && <p className="mt-3 text-xs font-semibold text-[#8a6a1f]">The operations group is not set on this server (TELEGRAM_CHAT_ID).</p>}
      {team.bot.connected && (
        <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-[#f8f7ff] p-4 text-xs">
          <span className="min-w-0 flex-1 basis-[220px] leading-5 text-[#4d4e57]"><span className="font-bold">Your Telegram</span> {linked ? <Badge tone="green">Connected</Badge> : "is not connected, so the buttons will not work for you yet."}</span>
          {!linked && <><Button size="sm" onClick={connect}>Connect my Telegram</Button><Button variant="outline" size="sm" onClick={refreshTeam}>Check again</Button></>}
        </div>
      )}
      <Problem>{error}</Problem>
    </section>
  );
}

export function EmailSeries({ token, notify, ui }) {
  const { Button, Modal } = ui;
  const [series, setSeries] = useState(null);
  const [draft, setDraft] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const accept = (next) => { setSeries(next); setDraft(next.steps); };
  useEffect(() => {
    api.adminLeadSeries(token).then(accept).catch((requestError) => setError(requestError.message || "Could not load the emails"));
  }, [token]);
  const save = async (enabled, message) => {
    setBusy(true);
    setError("");
    try {
      accept(await api.adminSaveLeadSeries(token, { enabled, steps: draft }));
      notify(message);
    } catch (requestError) {
      setError(requestError.message || "Could not save the emails");
    } finally {
      setBusy(false);
    }
  };
  const show = async (step) => {
    try {
      setPreview(await api.adminPreviewLeadStep(token, step));
    } catch (requestError) {
      setError(requestError.message || "Could not show the preview");
    }
  };
  if (!series) return error ? <Problem>{error}</Problem> : null;
  const change = (index, values) => setDraft(draft.map((step, position) => (position === index ? { ...step, ...values } : step)));
  const dirty = JSON.stringify(draft) !== JSON.stringify(series.steps);
  return (
    <section className={`${PANEL} mt-4 p-4 sm:p-5`}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h3 className="text-sm font-extrabold">Emails to shops that agreed</h3>
          <p className="mt-1 text-xs leading-5 text-[#777883]">Three emails, sent through Mailing. They stop when the shop signs up, talks to your team or opts out. Switching this on approves the emails below.</p>
          <p className="mt-2 text-xs font-semibold text-[#4d4e57]">{series.agreed} agreed, {series.sent} emails sent, {series.clicked} clicked</p>
        </div>
        <Switch on={series.enabled} disabled={busy} label="Emails to shops that agreed" onChange={() => save(!series.enabled, series.enabled ? "Emails switched off" : "Emails switched on")} />
      </div>
      <div className="mt-4 space-y-2">
        {draft.map((step, index) => (
          <details key={step.id} className="rounded-xl border border-[#e9e9ef] px-4 py-3">
            <summary className="cursor-pointer text-xs font-bold">Day {step.day}: <span className="font-semibold text-[#4d4e57]">{step.subject}</span></summary>
            <div className="mt-4 grid gap-3 sm:grid-cols-[110px_minmax(0,1fr)]">
              <label className="text-xs font-semibold text-[#4f5059]">Days after yes<input type="number" min={0} max={60} value={step.day} onChange={(event) => change(index, { day: Math.max(0, Math.min(60, Number(event.target.value) || 0)) })} className={`${INPUT} mt-1.5 h-10`} /></label>
              <label className="text-xs font-semibold text-[#4f5059]">Subject<input value={step.subject} maxLength={200} onChange={(event) => change(index, { subject: event.target.value })} className={`${INPUT} mt-1.5 h-10`} /></label>
            </div>
            <label className="mt-3 block text-xs font-semibold text-[#4f5059]">Message<textarea rows={8} maxLength={4000} value={step.body} onChange={(event) => change(index, { body: event.target.value })} className={`${INPUT} mt-1.5 py-2.5 leading-6 sm:text-sm`} /></label>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-[#777883]">{"{{name}}"} is the shop. {"{{benefit}}"} and {"{{benefit_km}}"} fit its trade.</p>
              <Button variant="outline" size="sm" onClick={() => show(step)}><Eye size={14} /> Preview</Button>
            </div>
          </details>
        ))}
      </div>
      <Problem>{error}</Problem>
      {dirty && <div className="mt-4 flex justify-end gap-2"><Button variant="outline" size="sm" onClick={() => setDraft(series.steps)}>Undo</Button><Button size="sm" disabled={busy} onClick={() => save(series.enabled, "Emails saved")}>Save emails</Button></div>}
      <Modal open={Boolean(preview)} title={preview?.subject || ""} onClose={() => setPreview(null)} width="max-w-2xl">
        {preview && <iframe title="Email preview" sandbox="" srcDoc={preview.html} className="h-[60vh] w-full rounded-xl border border-[#e9e9ef] bg-[#ffffff]" />}
      </Modal>
    </section>
  );
}
