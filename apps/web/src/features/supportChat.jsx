import { useCallback, useEffect, useRef, useState } from "react";
import { Check, CheckCheck, FileText, ImagePlus, LifeBuoy, Loader2, Paperclip, Plus, Send, Sparkles, Trash2, UserRound, X } from "lucide-react";

import { api } from "../api";
import { Button } from "../components/ui";
import { formatDateTime } from "../lib/dateFormat";
import { highestSeq, linkify, mergeMessages, parseSseChunk } from "../lib/inbox";

// The merchant's live support inbox: threads on the left, the open conversation
// on the right. The assistant answers until the merchant asks for a human, then
// the same thread continues with an agent - no ticket to re-explain the issue.
const LIST_POLL_MS = 12000;
const THREAD_POLL_MS = 15000;
const MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024;
const ACCEPTED_FILES = "image/png,image/jpeg,image/webp,image/gif,.pdf,.txt,.csv,.doc,.docx,.xls,.xlsx";

const STATUS_META = {
  ai: { label: "Assistant", className: "bg-[#ece9ff] text-[#5b4be3]" },
  waiting: { label: "Waiting", className: "bg-[#fff6df] text-[#ad7d1c]" },
  live: { label: "Live", className: "bg-[#edf9e4] text-[#4f8b32]" },
  resolved: { label: "Resolved", className: "bg-[#f1f1f5] text-[#686974]" },
  closed: { label: "Closed", className: "bg-[#f1f1f5] text-[#686974]" },
};

function statusMeta(status) {
  return STATUS_META[status] || STATUS_META.ai;
}

function conversationTitle(conversation) {
  return conversation?.subject || conversation?.last_message_preview || "Support conversation";
}

function timeLabel(value) {
  if (!value) return "";
  try {
    return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

function AttachmentBubble({ attachment }) {
  if (!attachment?.url) return null;
  const isImage = (attachment.content_type || "").startsWith("image/");
  if (isImage) {
    return <a href={attachment.url} target="_blank" rel="noreferrer" className="mt-1.5 block">
      <img src={attachment.url} alt={attachment.name || "Attachment"} className="max-h-56 rounded-xl border border-black/5 object-cover" />
    </a>;
  }
  return <a href={attachment.url} target="_blank" rel="noreferrer" className="mt-1.5 flex items-center gap-2 rounded-xl bg-black/5 px-2.5 py-2 text-xs font-semibold">
    <FileText size={14} />
    <span className="min-w-0 flex-1 truncate">{attachment.name || "Attachment"}</span>
  </a>;
}

function merchantMessageReceipt(message, thread) {
  if (message.author_type !== "merchant" || message.deleted_at) return null;
  const created = new Date(message.created_at).getTime();
  const delivered = thread?.agent_delivered_at ? new Date(thread.agent_delivered_at).getTime() : 0;
  const read = thread?.agent_read_at ? new Date(thread.agent_read_at).getTime() : 0;
  if (read && read >= created) return { label: "Seen", className: "text-[#4f8b32]", double: true };
  if (delivered && delivered >= created) return { label: "Delivered", className: "text-[#777883]", double: true };
  return { label: "Sent", className: "text-[#a3a4ad]", double: false };
}

function MessageBubble({ message, thread, onDelete, deletingId, currentUserId }) {
  const receipt = merchantMessageReceipt(message, thread);
  if (message.author_type === "system") {
    return <p className="mx-auto max-w-[80%] rounded-full bg-[#f4f4f8] px-3 py-1 text-center text-[10px] font-semibold text-[#777883] dark:bg-[#2a2b32] dark:text-[#a9aab3]">{message.body}</p>;
  }
  const mine = message.author_type === "merchant";
  const assistant = message.author_type === "assistant";
  const agent = message.author_type === "agent";
  return <div className={`flex ${mine ? "justify-end" : "justify-start"}`}>
    <div className="max-w-[85%]">
      {!mine && <p className={`mb-1 flex items-center gap-1 text-[9px] font-bold uppercase tracking-wide ${agent ? "text-[#4f8b32]" : "text-[#6957f5]"}`}>
        {assistant ? <Sparkles size={10} /> : <UserRound size={10} />}
        {message.author_name || (assistant ? "Chmaba assistant" : "Support")}
      </p>}
      <div className={`rounded-2xl px-3.5 py-2.5 text-[12px] leading-5 ${
        message.deleted_at
          ? "border border-dashed border-[#d9d9e3] bg-transparent text-[#92939d] dark:border-[#3a3b43]"
          : mine
            ? "bg-[#6957f5] text-white"
            : agent
              ? "rounded-tl-sm bg-[#edf9e4] text-[#31471f] dark:bg-[#223019] dark:text-[#c3e3ab]"
              : "rounded-tl-sm bg-[#f4f4f8] text-[#454652] dark:bg-[#2a2b32] dark:text-[#d3d4dc]"
      }`}>
        {message.deleted_at
          ? <p className="italic">This message was deleted.</p>
          : <>
              {message.body ? <p className="whitespace-pre-wrap break-words">{linkify(message.body).map((part, index) => part.type === "link" ? <a key={`${part.href}-${index}`} href={part.href} target="_blank" rel="noreferrer" className="font-semibold underline underline-offset-2">{part.value}</a> : part.value)}</p> : null}
              <AttachmentBubble attachment={message.attachment} />
            </>}
      </div>
      <div className={`mt-1 flex items-center gap-2 text-[9px] text-[#a3a4ad] ${mine ? "justify-end" : ""}`}>
        <span>{timeLabel(message.created_at)}</span>
        {mine && receipt && (
          <span className={`inline-flex items-center gap-0.5 ${receipt.className}`}>
            {receipt.double ? <CheckCheck size={10} /> : <Check size={10} />}
            {receipt.label}
          </span>
        )}
        {mine && !message.deleted_at && message.author_user_id === currentUserId && (
          <button type="button" onClick={() => onDelete?.(message)} disabled={deletingId === message.id} className="inline-flex items-center gap-0.5 font-semibold hover:text-[#c2564b] disabled:opacity-50">
            <Trash2 size={10} /> Delete
          </button>
        )}
      </div>
    </div>
  </div>;
}

function EmptyConversation({ onStart, busy, disabled }) {
  return <div className="flex h-full flex-col items-center justify-center p-8 text-center">
    <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#ece9ff] text-[#6957f5]"><LifeBuoy size={22} /></span>
    <h3 className="mt-3 text-base font-extrabold text-[#202128] dark:text-[#e4e4e8]">Chat with Chmaba support</h3>
    <p className="mt-1 max-w-[340px] text-xs leading-5 text-[#898a95] dark:text-[#9a9aa4]">
      Ask about billing, setup, a bug, or anything else. The assistant answers instantly, and a teammate can join the same conversation.
    </p>
    <Button className="mt-4" onClick={onStart} disabled={busy || disabled}>
      {busy ? <><Loader2 size={13} className="animate-spin" /> Starting...</> : <><Plus size={14} /> Start a conversation</>}
    </Button>
  </div>;
}

function SupportChatView({ token, workspace, notify, initialConversationId, user }) {
  const storeId = workspace?.store?.id;
  const [conversations, setConversations] = useState([]);
  const [selectedId, setSelectedId] = useState(initialConversationId || null);
  const [thread, setThread] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [ctrlEnter, setCtrlEnter] = useState(() => {
    try { return localStorage.getItem("chmaba.support.ctrlEnter") === "1"; } catch { return false; }
  });
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [listing, setListing] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [typing, setTyping] = useState(false);
  const [availability, setAvailability] = useState({ online: false, agents_online: 0 });
  const [telegram, setTelegram] = useState(null);
  useEffect(() => { api.supportTelegramLink(token).then(setTelegram).catch(() => {}); }, [token]);
  // The link expires after 30 minutes, so ask for a fresh one on each click.
  const connectTelegram = () => {
    const tab = window.open("", "_blank");
    api.supportTelegramLink(token)
      .then((link) => { if (link.url && tab) { tab.opener = null; tab.location.href = link.url; } else tab?.close(); })
      .catch(() => tab?.close());
  };
  const [confirmHuman, setConfirmHuman] = useState(false);
  const [handoffDetail, setHandoffDetail] = useState("");

  const threadRef = useRef(null);
  const cursorRef = useRef(0);
  const scrollRef = useRef(null);
  const fileRef = useRef(null);
  const composerRef = useRef(null);
  const typingSentRef = useRef(0);

  threadRef.current = thread;

  const scrollToEnd = useCallback(() => {
    window.requestAnimationFrame(() => {
      if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    });
  }, []);

  const toggleCtrlEnter = (value) => {
    setCtrlEnter(value);
    try { localStorage.setItem("chmaba.support.ctrlEnter", value ? "1" : "0"); } catch { /* ignore */ }
  };

  // Three comfortable lines, growing to eight before the composer scrolls.
  useEffect(() => {
    const element = composerRef.current;
    if (!element) return;
    element.style.height = "auto";
    const full = element.scrollHeight;
    element.style.height = `${Math.min(Math.max(full, 76), 200)}px`;
    element.style.overflowY = full > 200 ? "auto" : "hidden";
  }, [input]);

  const loadList = useCallback(async () => {
    if (!token) return [];
    try {
      const rows = await api.supportChatConversations(token, { limit: 50 });
      setConversations(Array.isArray(rows) ? rows : []);
      return rows || [];
    } catch {
      return [];
    }
  }, [token]);

  const openThread = useCallback(async (id, options = {}) => {
    if (!token || !id) return;
    setSelectedId(id);
    if (!options.keepSelection) setLoadingThread(true);
    setError("");
    try {
      const detail = await api.supportChatThread(token, id);
      setThread(detail);
      setMessages(detail.messages || []);
      cursorRef.current = highestSeq(detail.messages || []);
      scrollToEnd();
      if (options.fromNotification) notify?.("Support conversation opened");
    } catch (requestError) {
      setError(requestError.message || "Could not open this conversation");
    } finally {
      setLoadingThread(false);
    }
  }, [token, notify, scrollToEnd]);

  useEffect(() => {
    let active = true;
    (async () => {
      const rows = await loadList();
      if (!active) return;
      const target = initialConversationId
        || (selectedId && rows.some((row) => row.id === selectedId) ? selectedId : null)
        || rows[0]?.id
        || null;
      if (target) await openThread(target, { fromNotification: Boolean(initialConversationId) });
      setListing(false);
    })();
    return () => { active = false; };
    // The first selection is intentionally a one-time decision; later changes
    // come from the list or a notification.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, initialConversationId]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) loadList();
    }, LIST_POLL_MS);
    return () => window.clearInterval(timer);
  }, [loadList]);

  // Presence is a heartbeat from the admin inbox, not a promise of staffing.
  // Refresh it so the hand-off wording reflects who is actually there.
  useEffect(() => {
    if (!token) return undefined;
    let active = true;
    const load = () => {
      api.supportChatAvailability(token)
        .then((result) => { if (active) setAvailability(result || { online: false, agents_online: 0 }); })
        .catch(() => {});
    };
    load();
    const timer = window.setInterval(() => { if (!document.hidden) load(); }, 60000);
    return () => { active = false; window.clearInterval(timer); };
  }, [token]);

  // Live updates for the open thread. The cursor starts at the last message the
  // REST read returned, so nothing is replayed as a duplicate.
  useEffect(() => {
    if (!token || !selectedId) return undefined;
    const controller = new AbortController();
    let active = true;
    const query = new URLSearchParams({ after_seq: String(cursorRef.current || 0) });
    (async () => {
      try {
        const response = await fetch(`${api.baseUrl}/support/chat/conversations/${selectedId}/stream?${query}`, {
          headers: { Authorization: `Bearer ${token}` },
          credentials: "include",
          signal: controller.signal,
        });
        if (!response.ok || !response.body) return;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done || !active) break;
          buffer += decoder.decode(value, { stream: true });
          const { events, rest } = parseSseChunk(buffer);
          buffer = rest;
          for (const event of events) {
            if (!event.data || event.data === "[DONE]") continue;
            let payload;
            try { payload = JSON.parse(event.data); } catch { continue; }
            if (event.event === "receipt") {
              setThread((current) => current ? {
                ...current,
                agent_delivered_at: payload?.delivered_at || null,
                agent_read_at: payload?.read_at || null,
              } : current);
              continue;
            }
            if (!payload?.message) continue;
            cursorRef.current = Math.max(cursorRef.current, payload.message.seq || 0);
            setMessages((current) => mergeMessages(current, [payload.message]));
            setThread((current) => current ? {
              ...current,
              last_message_at: payload.message.created_at,
              last_message_preview: payload.message.deleted_at
                ? "Message deleted"
                : (payload.message.body || payload.message.attachment?.name || current.last_message_preview),
              last_message_author: payload.message.author_type,
            } : current);
            if (["agent", "assistant"].includes(payload.message.author_type)) {
              // A hidden tab still receives the stream, so it can honestly report
              // delivery. Read is stamped only when the tab is actually visible.
              if (document.visibilityState === "visible") {
                api.supportChatMarkRead(token, selectedId).catch(() => {});
              } else {
                api.supportChatDelivered(token, selectedId).catch(() => {});
              }
              loadList();
            }
            scrollToEnd();
          }
        }
      } catch {
        /* a dropped stream reconnects on the next selection */
      }
    })();
    return () => { active = false; controller.abort(); };
  }, [token, selectedId, loadList, scrollToEnd]);

  // Returning to a hidden tab turns delivered messages into read ones.
  useEffect(() => {
    if (!token || !selectedId) return undefined;
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        api.supportChatMarkRead(token, selectedId).catch(() => {});
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [token, selectedId]);

  // A long-lived stream can be cut by a proxy; reconnect on the same cursor.
  useEffect(() => {
    const timer = window.setInterval(() => {
      if (document.hidden || !selectedId) return;
      const currentCursor = cursorRef.current;
      api.supportChatTypingState(token, selectedId)
        .then((result) => setTyping(Boolean(result?.typing)))
        .catch(() => {});
      // A cheap re-read keeps the thread correct if the stream was interrupted.
      if (currentCursor > 0 && Math.random() < 0.25) {
        api.supportChatThread(token, selectedId, { before_seq: undefined })
          .then((detail) => {
            if (detail?.messages?.length && highestSeq(detail.messages) > currentCursor) {
              setMessages((current) => mergeMessages(current, detail.messages));
              cursorRef.current = Math.max(cursorRef.current, highestSeq(detail.messages));
            }
          })
          .catch(() => {});
      }
    }, THREAD_POLL_MS);
    return () => window.clearInterval(timer);
  }, [token, selectedId]);

  const refreshList = async () => {
    const rows = await loadList();
    return rows;
  };

  const createConversation = async () => {
    if (creating) return null;
    setCreating(true);
    setError("");
    try {
      const detail = await api.supportChatStart(token, {}, storeId);
      setThread(detail);
      setMessages(detail.messages || []);
      setSelectedId(detail.id);
      cursorRef.current = highestSeq(detail.messages || []);
      await loadList();
      return detail;
    } catch (requestError) {
      setError(requestError.message || "Could not start a conversation");
      return null;
    } finally {
      setCreating(false);
    }
  };

  const streamAssistant = async (id, text) => {
    const response = await fetch(`${api.baseUrl}/support/chat/conversations/${id}/ask`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
        ...(storeId ? { "X-Store-ID": storeId } : {}),
      },
      credentials: "include",
      body: JSON.stringify({ message: text, language: "en" }),
    });
    if (!response.ok) {
      let detail = "The assistant could not answer right now.";
      try {
        const payload = await response.json();
        if (payload?.detail) detail = payload.detail;
      } catch { /* keep the default */ }
      throw new Error(detail);
    }
    if (!response.body) throw new Error("The assistant is unavailable right now.");
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let answer = "";
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseSseChunk(buffer);
      buffer = rest;
      for (const event of events) {
        if (!event.data || event.data === "[DONE]") continue;
        let payload;
        try { payload = JSON.parse(event.data); } catch { continue; }
        if (payload?.error) throw new Error(payload.error);
        if (payload?.delta) {
          answer += payload.delta;
          setMessages((current) => current.map((message, index) => (
            index === current.length - 1 ? { ...message, body: answer } : message
          )));
          scrollToEnd();
        }
      }
    }
  };

  const uploadFiles = async () => {
    const uploaded = [];
    for (const item of files) {
      const asset = await api.supportChatUpload(token, item.file);
      uploaded.push(asset);
    }
    return uploaded;
  };

  const clearFiles = () => setFiles((current) => {
    current.forEach((item) => URL.revokeObjectURL(item.url));
    return [];
  });

  const send = async () => {
    if (busy || threadRef.current?.status === "closed") return;
    const text = input.trim();
    if (!text && !files.length) return;
    setError("");
    setBusy(true);
    let id = selectedId;
    try {
      if (!id) {
        const started = await createConversation();
        if (!started) return;
        id = started.id;
      }
      const currentStatus = threadRef.current?.status || "ai";
      if (currentStatus === "ai" && !files.length) {
        // The assistant answers in the same thread. A local pair keeps the
        // streaming answer visible before the persisted rows arrive.
        setMessages((current) => [
          ...current,
          { id: `local-user-${Date.now()}`, seq: Number.MAX_SAFE_INTEGER - 2, author_type: "merchant", kind: "text", body: text, author_name: "You", created_at: new Date().toISOString() },
          { id: `local-assistant-${Date.now()}`, seq: Number.MAX_SAFE_INTEGER - 1, author_type: "assistant", kind: "text", body: "", author_name: "Chmaba assistant", created_at: new Date().toISOString() },
        ]);
        setInput("");
        scrollToEnd();
        await streamAssistant(id, text);
      } else {
        if (currentStatus === "ai" && files.length) {
          // A screenshot or document needs a person to look at it.
          await api.supportChatHandoff(token, id, {});
        }
        if (files.length) {
          const uploaded = await uploadFiles();
          for (const asset of uploaded) {
            await api.supportChatSend(token, id, {
              kind: asset.kind === "image" ? "image" : "file",
              attachment_url: asset.url,
              attachment_name: asset.original_filename,
              attachment_content_type: asset.content_type,
              attachment_byte_size: asset.byte_size,
            });
          }
          clearFiles();
        }
        if (text) {
          setInput("");
          await api.supportChatSend(token, id, { body: text });
        }
      }
      setTyping(false);
      await openThread(id, { keepSelection: true });
      await refreshList();
    } catch (requestError) {
      setError(requestError.message || "Could not send your message");
      if (id) await openThread(id, { keepSelection: true });
    } finally {
      setBusy(false);
    }
  };

  const requestHuman = () => {
    if (!thread || busy) return;
    setError("");
    setConfirmHuman(true);
  };

  const connectHuman = async () => {
    if (!thread || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.supportChatHandoff(token, thread.id, {});
      setThread((current) => current ? { ...current, ...result.conversation } : result.conversation);
      setHandoffDetail(result.detail || "");
      setConfirmHuman(false);
      notify?.(result.online ? "A support teammate has been notified" : "Support is offline; your message is queued");
      await refreshList();
    } catch (requestError) {
      setError(requestError.message || "Could not notify support");
    } finally {
      setBusy(false);
    }
  };

  const closeConversation = async () => {
    if (!thread || busy) return;
    setBusy(true);
    try {
      const updated = await api.supportChatClose(token, thread.id);
      setThread((current) => current ? { ...current, ...updated } : current);
      notify?.("Conversation closed");
      await refreshList();
    } catch (requestError) {
      setError(requestError.message || "Could not close the conversation");
    } finally {
      setBusy(false);
    }
  };

  const deleteMessage = async (message) => {
    if (!selectedId || deletingId) return;
    if (!window.confirm("Delete this message? Everyone will see that it was deleted.")) return;
    setDeletingId(message.id);
    setError("");
    try {
      const result = await api.supportChatDeleteMessage(token, selectedId, message.id);
      setMessages((current) => current.map((item) => item.id === result.message.id ? result.message : item));
      setThread((current) => current ? { ...current, ...result.conversation } : current);
      notify?.("Message deleted");
      await refreshList();
    } catch (requestError) {
      setError(requestError.message || "Could not delete the message");
    } finally {
      setDeletingId(null);
    }
  };

  const pickFiles = (event) => {
    const chosen = Array.from(event.target.files || []);
    event.target.value = "";
    const next = [...files];
    for (const file of chosen) {
      if (file.size > MAX_ATTACHMENT_BYTES) continue;
      next.push({ file, url: URL.createObjectURL(file) });
    }
    setFiles(next.slice(0, 5));
  };

  const removeFile = (index) => {
    const item = files[index];
    if (item?.url) URL.revokeObjectURL(item.url);
    setFiles(files.filter((_, position) => position !== index));
  };

  const onComposerChange = (value) => {
    setInput(value);
    const now = Date.now();
    if (selectedId && value.trim() && now - typingSentRef.current > 2500) {
      typingSentRef.current = now;
      api.supportChatTyping(token, selectedId).catch(() => {});
    }
  };

  const meta = statusMeta(thread?.status);
  const canAskAssistant = !thread || thread.status === "ai";
  const isResolved = thread?.status === "resolved";
  const isClosed = thread?.status === "closed";

  return <div className="h-full overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white dark:border-[#2a2b30] dark:bg-[#1f2025]">
    <div className="grid h-full min-h-[420px] lg:grid-cols-[300px_minmax(0,1fr)] lg:min-h-0">
      <aside className={`${selectedId ? "hidden lg:flex" : "flex"} min-h-0 flex-col border-b border-[#f0f0f3] dark:border-[#2a2b30] lg:border-b-0 lg:border-r`}>
        <div className="flex items-center justify-between border-b border-[#f0f0f3] px-4 py-3 dark:border-[#2a2b30]">
          <div>
            <p className="text-sm font-extrabold text-[#202128] dark:text-[#e4e4e8]">Conversations</p>
            <p className="mt-0.5 text-[10px] text-[#92939d]">{conversations.length} total</p>
          </div>
          <Button size="xs" variant="soft" onClick={async () => { await createConversation(); }} disabled={creating}>
            {creating ? <Loader2 size={12} className="animate-spin" /> : <Plus size={12} />} New
          </Button>
        </div>
        <div className="min-h-0 max-h-[60dvh] flex-1 overflow-y-auto app-scrollbar lg:max-h-none">
          {listing ? <p className="p-4 text-xs text-[#92939d]">Loading...</p>
            : conversations.length === 0
              ? <p className="p-4 text-xs text-[#92939d]">No conversations yet.</p>
              : conversations.map((conversation) => {
                const status = statusMeta(conversation.status);
                return <button
                  key={conversation.id}
                  type="button"
                  onClick={() => openThread(conversation.id)}
                  className={`flex w-full flex-col gap-1 border-b border-[#f0f0f3] px-4 py-3 text-left transition hover:bg-[#fafafd] dark:border-[#2a2b30] dark:hover:bg-[#26272d] ${selectedId === conversation.id ? "bg-[#f7f5ff] dark:bg-[#26272d]" : ""}`}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="min-w-0 flex-1 truncate text-xs font-bold text-[#303139] dark:text-[#e4e4e8]">{conversationTitle(conversation)}</span>
                    {conversation.unread_count > 0 && <span className="flex h-4 min-w-4 items-center justify-center rounded-full bg-[#6957f5] px-1 text-[9px] font-extrabold text-white">{conversation.unread_count > 9 ? "9+" : conversation.unread_count}</span>}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className={`rounded-full px-1.5 py-0.5 text-[9px] font-bold ${status.className}`}>{status.label}</span>
                    <span className="truncate text-[10px] text-[#92939d]">{conversation.last_message_preview || "No messages yet"}</span>
                  </span>
                </button>;
              })}
        </div>
      </aside>

      <section className={`${selectedId ? "flex" : "hidden lg:flex"} min-h-0 min-w-0 flex-col`}>
        {!selectedId ? (
          <EmptyConversation onStart={createConversation} busy={creating} disabled={!token} />
        ) : (
          <>
            <header className="border-b border-[#f0f0f3] px-4 py-3 dark:border-[#2a2b30]">
              <button type="button" onClick={() => setSelectedId(null)} className="mb-2 inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#e4e4eb] px-2.5 text-[11px] font-bold text-[#62636d] lg:hidden dark:border-[#363740] dark:text-[#b6b7c0]">← All conversations</button>
              <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-sm font-extrabold text-[#202128] dark:text-[#e4e4e8]">
                  <span className="truncate">{conversationTitle(thread)}</span>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-[9px] font-bold ${meta.className}`}>{meta.label}</span>
                </p>
                <p className="mt-0.5 text-[10px] text-[#92939d]">
                  {thread?.reference}
                  {thread?.assigned_admin_name ? ` · ${thread.assigned_admin_name}` : ""}
                  {thread?.created_at ? ` · opened ${formatDateTime(thread.created_at)}` : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {telegram?.url && !telegram.connected && <Button size="xs" variant="ghost" onClick={connectTelegram}>Get replies on Telegram</Button>}
                {canAskAssistant && (
                  <span className={`flex items-center gap-1 text-[9px] font-bold ${availability.online ? "text-[#4f8b32]" : "text-[#92939d]"}`}>
                    <span className={`h-1.5 w-1.5 rounded-full ${availability.online ? "bg-[#7cc551]" : "bg-[#b0b1ba]"}`} />
                    {availability.online ? "Support online" : "Support offline"}
                  </span>
                )}
                {canAskAssistant && <Button size="xs" variant="outline" onClick={requestHuman} disabled={busy}>
                  <UserRound size={12} /> Talk to a human
                </Button>}
                {!isClosed && <Button size="xs" variant="ghost" onClick={closeConversation} disabled={busy}>Close</Button>}
              </div>
              </div>
            </header>

            {thread?.status === "waiting" && <p className="border-b border-[#f0f0f3] bg-[#fffaf0] px-4 py-2 text-[11px] font-semibold leading-5 text-[#8a661a] dark:border-[#2a2b30] dark:bg-[#2a2518] dark:text-[#d8b45f]">
              {handoffDetail || (availability.online
                ? "A support teammate has been notified. You can keep typing - they will see everything here, including the assistant's answers."
                : "Our support team is offline right now. Your message is queued and we will reply here as soon as we are back.")}
            </p>}
            {thread?.status === "live" && <p className="border-b border-[#f0f0f3] bg-[#f6fbf2] px-4 py-2 text-[11px] font-semibold text-[#4f7a33] dark:border-[#2a2b30] dark:bg-[#202a1b] dark:text-[#b7d8a0]">
              You are chatting with {thread?.assigned_admin_name || "Chmaba support"}. Replies arrive here in real time.
            </p>}
            {isResolved && <p className="border-b border-[#f0f0f3] bg-[#fafafd] px-4 py-2 text-[11px] font-semibold text-[#777883] dark:border-[#2a2b30] dark:bg-[#26272d] dark:text-[#a9aab3]">
              This conversation is resolved. Send a message to reopen it.
            </p>}
            {isClosed && <p className="border-b border-[#f0f0f3] bg-[#fafafd] px-4 py-2 text-[11px] font-semibold text-[#777883] dark:border-[#2a2b30] dark:bg-[#26272d] dark:text-[#a9aab3]">
              This conversation is closed by support. Start a new chat if you still need help.
            </p>}

            {confirmHuman && (
              <div className="border-b border-[#e6e5f3] bg-[#faf9ff] px-4 py-3 dark:border-[#3a334f] dark:bg-[#26232f]">
                <p className="text-xs font-extrabold text-[#303139] dark:text-[#e4e4e8]">Still need a human?</p>
                <p className="mt-1 text-[11px] leading-5 text-[#777883] dark:text-[#a9aab3]">
                  The assistant may already have your answer. {availability.online
                    ? "A teammate is online now."
                    : "Our support team is offline right now, so a reply may take longer."}
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Button size="xs" variant="outline" onClick={() => setConfirmHuman(false)}>Keep chatting</Button>
                  <Button size="xs" onClick={connectHuman} disabled={busy}>
                    {busy ? "Connecting..." : availability.online ? "Still need a human" : "Leave a message for the team"}
                  </Button>
                </div>
              </div>
            )}

            <div ref={scrollRef} className="app-scrollbar min-h-[300px] flex-1 space-y-3 overflow-y-auto px-4 py-4 lg:min-h-0">
              {loadingThread && messages.length === 0 ? <p className="text-xs text-[#92939d]">Loading conversation...</p> : null}
              {messages.length === 0 && !loadingThread ? <div className="mx-auto max-w-[360px] rounded-2xl bg-[#faf9ff] p-4 text-center dark:bg-[#26272d]">
                <Sparkles size={16} className="mx-auto text-[#6957f5]" />
                <p className="mt-2 text-xs font-bold text-[#303139] dark:text-[#e4e4e8]">How can we help?</p>
                <p className="mt-1 text-[11px] leading-5 text-[#898a95]">Describe the issue below. Billing, setup, a bug - anything.</p>
              </div> : null}
              {messages.map((message) => <MessageBubble key={message.id || message.seq} message={message} thread={thread} onDelete={deleteMessage} deletingId={deletingId} currentUserId={user?.id} />)}
              {typing && <p className="text-[10px] font-semibold text-[#92939d]">Support is typing...</p>}
            </div>

            <div className="border-t border-[#f0f0f3] p-3 dark:border-[#2a2b30]">
              {isClosed ? (
                <div className="py-2 text-center">
                  <p className="text-xs font-extrabold text-[#303139] dark:text-[#e4e4e8]">This conversation is closed</p>
                  <p className="mt-1 text-[11px] leading-5 text-[#898a95] dark:text-[#9a9aa4]">Start a new chat and our support team will pick it up.</p>
                  <Button size="sm" className="mt-3" onClick={createConversation} disabled={creating}>
                    {creating ? <><Loader2 size={12} className="animate-spin" /> Starting...</> : <><Plus size={12} /> Start a new chat</>}
                  </Button>
                </div>
              ) : <>
              {error && <p className="mb-2 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-[11px] text-[#c2564b] dark:border-[#4a2a28] dark:bg-[#2a1d1b]">{error}</p>}
              {files.length > 0 && <div className="mb-2 flex flex-wrap gap-2">
                {files.map((item, index) => <span key={item.url} className="relative inline-block">
                  <img src={item.url} alt="" className="h-12 w-12 rounded-lg border border-[#e6e6ed] object-cover dark:border-[#363740]" />
                  <button type="button" onClick={() => removeFile(index)} className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#17181c] text-white"><X size={10} /></button>
                </span>)}
              </div>}
              <div className="flex items-end gap-2">
                <button type="button" onClick={() => fileRef.current?.click()} disabled={busy} aria-label="Attach a file" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[#e6e6ed] text-[#777883] transition hover:border-[#bdb9ee] hover:text-[#6957f5] disabled:opacity-50 dark:border-[#363740]">
                  <Paperclip size={15} />
                </button>
                <textarea
                  ref={composerRef}
                  value={input}
                  onChange={(event) => onComposerChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key !== "Enter") return;
                    const withModifier = event.ctrlKey || event.metaKey;
                    const shouldSend = ctrlEnter ? withModifier : (!event.shiftKey && !withModifier);
                    if (shouldSend) {
                      event.preventDefault();
                      send();
                    }
                  }}
                  rows={3}
                  placeholder={canAskAssistant ? "Ask the assistant, or describe the issue..." : "Write a message to support..."}
                  className="min-h-[76px] max-h-[200px] w-full resize-none overflow-hidden rounded-xl border border-[#e6e6ed] bg-white px-3 py-2 text-xs leading-5 text-[#303139] outline-none focus:border-[#bdb9ee] dark:border-[#363740] dark:bg-[#1a1b1f] dark:text-[#e4e4e8]"
                />
                <Button onClick={send} disabled={busy || (!input.trim() && !files.length)} className="h-10 shrink-0">
                  {busy ? <Loader2 size={14} className="animate-spin" /> : <Send size={14} />}
                </Button>
              </div>
              <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <p className="text-[10px] text-[#92939d]">
                    {canAskAssistant ? "The assistant answers instantly. Ask for a human whenever you want." : "Messages go straight to the support team."}
                  </p>
                  <label className="flex cursor-pointer items-center gap-1 text-[10px] font-semibold text-[#92939d]">
                    <input type="checkbox" checked={ctrlEnter} onChange={(event) => toggleCtrlEnter(event.target.checked)} className="h-3 w-3 accent-[#6957f5]" />
                    Ctrl+Enter to send
                  </label>
                </div>
                {canAskAssistant && <label className="flex cursor-pointer items-center gap-1 text-[10px] font-semibold text-[#6957f5]">
                  <ImagePlus size={11} /> Screenshot
                  <input ref={fileRef} type="file" accept={ACCEPTED_FILES} multiple className="hidden" onChange={pickFiles} />
                </label>}
                {!canAskAssistant && <input ref={fileRef} type="file" accept={ACCEPTED_FILES} multiple className="hidden" onChange={pickFiles} />}
              </div>
              </>}
            </div>
          </>
        )}
      </section>
    </div>
  </div>;
}

export { SupportChatView };
