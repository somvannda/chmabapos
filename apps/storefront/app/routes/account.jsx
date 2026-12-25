import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";

import {
  claimChatThread,
  createShopperAddress,
  deleteShopperAccount,
  deleteShopperAddress,
  downloadShopperExport,
  fetchChatMessages,
  fetchMyChatConversations,
  fetchChatSession,
  fetchMyOrders,
  fetchPublicConfig,
  fetchShopperAddresses,
  fetchShopperMe,
  googleShopperSignIn,
  logoutShopper,
  markChatRead,
  reactToChatMessage,
  requestShopperCode,
  sendChatMessage,
  telegramShopperSignIn,
  updateShopperAddress,
  updateShopperProfile,
  uploadChatFile,
  verifyShopperCode,
} from "../lib/api";
import { storedChatThreads } from "../lib/chat";
import ChatThread from "../components/ChatThread";

function mergeMessages(existing, incoming) {
  const byId = new Map(existing.map((message) => [message.id, message]));
  for (const message of incoming) byId.set(message.id, message);
  return Array.from(byId.values()).sort((a, b) => a.seq - b.seq);
}

function highestSeq(messages) {
  return (messages || []).reduce((max, message) => Math.max(max, message.seq), 0);
}

const TOKEN_KEY = "chmaba.shopper_token";
// Both are optional. A provider whose value is blank simply does not offer a
// button, so the page never shows one that cannot work.
const BUILD_GOOGLE_CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID || "").trim();
const TELEGRAM_BOT_USERNAME = (import.meta.env.VITE_TELEGRAM_BOT_USERNAME || "").trim();

export function meta() {
  // One person's orders: useful to them, not content to index.
  return [{ title: "Your orders" }, { name: "robots", content: "noindex" }];
}

// The storefront is server-rendered, so this page cannot read localStorage while
// rendering - that would produce markup the client immediately disagrees with. It
// therefore starts as the signed-out form and upgrades itself once mounted, which
// is the only way to be both SSR-correct and signed-in when a token exists.
//
// The provider scripts are treated the same way: Google Identity and the Telegram
// widget are both injected after mount, because neither can run during a server
// render.
export default function Account() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [checking, setChecking] = useState(true);
  const [shopper, setShopper] = useState(null);
  const [orders, setOrders] = useState([]);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [stage, setStage] = useState("email");
  const [mode, setMode] = useState(searchParams.get("mode") === "signup" ? "signup" : "signin");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState(() => {
    const requested = searchParams.get("tab");
    return requested === "messages" || requested === "profile" ? requested : "orders";
  });
  const [conversations, setConversations] = useState([]);
  const [activeChat, setActiveChat] = useState(null);
  const [threadMessages, setThreadMessages] = useState([]);
  const [threadBusy, setThreadBusy] = useState(false);
  const [profileName, setProfileName] = useState("");
  const [profilePhone, setProfilePhone] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileMessage, setProfileMessage] = useState("");
  const [marketingOptIn, setMarketingOptIn] = useState(false);
  const [addresses, setAddresses] = useState([]);
  const [addressForm, setAddressForm] = useState(null);
  const [addressBusy, setAddressBusy] = useState(false);
  const [addressError, setAddressError] = useState("");
  const [accountBusy, setAccountBusy] = useState(false);
  const [accountError, setAccountError] = useState("");
  const [deleteConfirm, setDeleteConfirm] = useState("");
  // The client ID is public. Prefer the build-time value when one exists, but
  // fall back to the API's configuration so enabling Google is a server env
  // change, not a second copy compiled into the storefront.
  const [googleClientId, setGoogleClientId] = useState(BUILD_GOOGLE_CLIENT_ID);
  const tokenRef = useRef("");

  const googleRef = useRef(null);
  const telegramRef = useRef(null);
  const googleReady = useRef(false);

  const loadConversations = async (token) => {
    const chats = await fetchMyChatConversations(token);
    setConversations(Array.isArray(chats) ? chats : []);
  };

  // The account sections live in the URL (?tab=profile), so the header menu, a
  // refresh and the desktop sidebar all land on the same section.
  useEffect(() => {
    const requested = searchParams.get("tab");
    setTab(["orders", "messages", "addresses", "profile"].includes(requested) ? requested : "orders");
  }, [searchParams]);

  const goTab = (next) => {
    setTab(next);
    const params = new URLSearchParams(searchParams);
    if (next === "orders") params.delete("tab");
    else params.set("tab", next);
    setSearchParams(params, { replace: true });
  };

  // The profile form is a copy of the account: loading or refreshing the shopper
  // (sign-in, profile save) resets it to what the server actually holds.
  useEffect(() => {
    if (!shopper) return;
    setProfileName(shopper.full_name || "");
    setProfilePhone(shopper.phone || "");
    setMarketingOptIn(Boolean(shopper.marketing_opt_in));
  }, [shopper]);

  const saveProfile = async (event) => {
    event.preventDefault();
    setProfileBusy(true);
    setProfileMessage("");
    try {
      const updated = await updateShopperProfile(
        { full_name: profileName, phone: profilePhone, marketing_opt_in: marketingOptIn },
        tokenRef.current
      );
      if (updated) setShopper(updated);
      window.dispatchEvent(new Event("chmaba:shopper-changed"));
      setProfileMessage("Saved");
    } catch (saveError) {
      setProfileMessage(saveError instanceof Response ? await saveError.text() : "Could not save your profile");
    } finally {
      setProfileBusy(false);
    }
  };

  const emptyAddress = () => ({
    label: "",
    recipient_name: shopper?.full_name || "",
    phone: shopper?.phone || "",
    line1: "",
    line2: "",
    city: "",
    state: "",
    postal_code: "",
    country: "KH",
    is_default: addresses.length === 0,
  });

  const editAddress = (address) => ({
    id: address.id,
    label: address.label || "",
    recipient_name: address.recipient_name || "",
    phone: address.phone || "",
    line1: address.line1 || "",
    line2: address.line2 || "",
    city: address.city || "",
    state: address.state || "",
    postal_code: address.postal_code || "",
    country: address.country || "KH",
    is_default: Boolean(address.is_default),
  });

  const reloadAddresses = async () => {
    const saved = await fetchShopperAddresses(tokenRef.current);
    setAddresses(Array.isArray(saved) ? saved : []);
  };

  const saveAddress = async (event) => {
    event.preventDefault();
    if (!addressForm) return;
    setAddressBusy(true);
    setAddressError("");
    try {
      const payload = {
        label: addressForm.label?.trim() || null,
        recipient_name: addressForm.recipient_name.trim(),
        phone: addressForm.phone?.trim() || null,
        line1: addressForm.line1.trim(),
        line2: addressForm.line2?.trim() || null,
        city: addressForm.city?.trim() || null,
        state: addressForm.state?.trim() || null,
        postal_code: addressForm.postal_code?.trim() || null,
        country: (addressForm.country || "KH").trim().toUpperCase(),
        is_default: Boolean(addressForm.is_default),
      };
      if (addressForm.id) await updateShopperAddress(addressForm.id, payload, tokenRef.current);
      else await createShopperAddress(payload, tokenRef.current);
      await reloadAddresses();
      setAddressForm(null);
    } catch (saveError) {
      setAddressError(saveError instanceof Response ? await saveError.text() : "Could not save that address");
    } finally {
      setAddressBusy(false);
    }
  };

  const removeAddress = async (address) => {
    if (typeof window !== "undefined" && !window.confirm("Remove this address?")) return;
    setAddressBusy(true);
    setAddressError("");
    try {
      await deleteShopperAddress(address.id, tokenRef.current);
      await reloadAddresses();
    } catch (removeError) {
      setAddressError(removeError instanceof Response ? await removeError.text() : "Could not remove that address");
    } finally {
      setAddressBusy(false);
    }
  };

  const exportData = async () => {
    setAccountBusy(true);
    setAccountError("");
    try {
      const blob = await downloadShopperExport(tokenRef.current);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "chmaba-account-export.json";
      link.click();
      URL.revokeObjectURL(url);
    } catch (exportError) {
      setAccountError(exportError instanceof Response ? await exportError.text() : "Could not prepare your export");
    } finally {
      setAccountBusy(false);
    }
  };

  const deleteAccount = async () => {
    if (!shopper?.email || deleteConfirm.trim().toLowerCase() !== shopper.email.trim().toLowerCase()) {
      setAccountError("Type your email exactly to confirm.");
      return;
    }
    setAccountBusy(true);
    setAccountError("");
    try {
      await deleteShopperAccount(deleteConfirm.trim(), tokenRef.current);
      window.localStorage.removeItem(TOKEN_KEY);
      tokenRef.current = "";
      setShopper(null);
      window.dispatchEvent(new Event("chmaba:shopper-changed"));
      window.location.href = "/";
    } catch (deleteError) {
      setAccountError(deleteError instanceof Response ? await deleteError.text() : "Could not delete the account");
      setAccountBusy(false);
    }
  };

  // A guest thread lives under a visitor token in this browser. Signing in
  // adopts every one of them, across stores, so the thread is already in the
  // account before the shopper sends another message or returns to that store.
  const claimStoredThreads = async (token) => {
    const threads = storedChatThreads(typeof window === "undefined" ? null : window.localStorage);
    if (!threads.length) return;
    await Promise.all(
      threads.map(({ companySlug, storeSlug, visitorToken }) =>
        claimChatThread(companySlug, storeSlug, { token, chatToken: visitorToken }).catch(() => null)
      )
    );
  };

  const completeSignIn = async (result) => {
    window.localStorage.setItem(TOKEN_KEY, result.access_token);
    tokenRef.current = result.access_token;
    setShopper(result.shopper);
    window.dispatchEvent(new Event("chmaba:shopper-changed"));
    setError("");
    await claimStoredThreads(result.access_token);
    const [history, chats, savedAddresses] = await Promise.all([
      fetchMyOrders(result.access_token),
      fetchMyChatConversations(result.access_token).catch(() => []),
      fetchShopperAddresses(result.access_token).catch(() => []),
    ]);
    setOrders(Array.isArray(history) ? history : []);
    setConversations(Array.isArray(chats) ? chats : []);
    setAddresses(Array.isArray(savedAddresses) ? savedAddresses : []);
  };

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const token = window.localStorage.getItem(TOKEN_KEY);
        tokenRef.current = token || "";
        if (token) {
          await claimStoredThreads(token);
          const [me, history, chats, savedAddresses] = await Promise.all([
            fetchShopperMe(token),
            fetchMyOrders(token),
            fetchMyChatConversations(token).catch(() => []),
            fetchShopperAddresses(token).catch(() => []),
          ]);
          if (active) {
            setShopper(me);
            setOrders(Array.isArray(history) ? history : []);
            setConversations(Array.isArray(chats) ? chats : []);
            setAddresses(Array.isArray(savedAddresses) ? savedAddresses : []);
          }
        }
      } catch {
        // A revoked or expired token just means signed out. That is not an error
        // worth showing someone.
        window.localStorage.removeItem(TOKEN_KEY);
      } finally {
        if (active) setChecking(false);
      }
    })();
    return () => { active = false; };
  }, []);

  // Google Identity, loaded only when configured and only while signed out.
  useEffect(() => {
    if (googleClientId) return undefined;
    let active = true;
    fetchPublicConfig()
      .then((config) => {
        if (active && config?.google_client_id) setGoogleClientId(config.google_client_id);
      })
      .catch(() => {
        // No runtime config: leave the button off rather than show one that fails.
      });
    return () => { active = false; };
  }, [googleClientId]);

  useEffect(() => {
    if (shopper || stage !== "email" || !googleClientId || googleReady.current) return undefined;
    let cancelled = false;
    let resizeHandler = null;
    const configure = () => {
      if (cancelled || !window.google?.accounts?.id || !googleRef.current) return;
      window.google.accounts.id.initialize({
        client_id: googleClientId,
        callback: async (response) => {
          setBusy(true);
          setError("");
          try {
            await completeSignIn(await googleShopperSignIn(response.credential));
          } catch {
            setError("Google sign-in failed. Please try again.");
          } finally {
            setBusy(false);
          }
        },
      });
      const renderButton = () => {
        const width = Math.min(320, Math.max(180, Math.floor(googleRef.current?.clientWidth || 320)));
        window.google.accounts.id.renderButton(googleRef.current, { theme: "outline", size: "large", width });
      };
      renderButton();
      resizeHandler = renderButton;
      window.addEventListener("resize", renderButton);
      googleReady.current = true;
    };
    const existing = document.getElementById("gsi-client");
    if (existing) {
      configure();
    } else {
      const script = document.createElement("script");
      script.id = "gsi-client";
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.defer = true;
      script.onload = configure;
      document.head.appendChild(script);
    }
    return () => {
      cancelled = true;
      if (resizeHandler) window.removeEventListener("resize", resizeHandler);
    };
  }, [shopper, stage, googleClientId]);

  // Telegram Login Widget. Its callback has to be a *global* function, which is
  // how the widget is designed, so it is installed only while the button is on
  // screen and removed again afterwards.
  useEffect(() => {
    if (shopper || stage !== "email" || !TELEGRAM_BOT_USERNAME) return undefined;
    window.onTelegramAuth = async (user) => {
      setBusy(true);
      setError("");
      try {
        await completeSignIn(await telegramShopperSignIn(user));
      } catch {
        setError("Telegram sign-in failed. Please try again.");
      } finally {
        setBusy(false);
      }
    };
    const script = document.createElement("script");
    script.src = "https://telegram.org/js/telegram-widget.js?22";
    script.async = true;
    script.setAttribute("data-telegram-login", TELEGRAM_BOT_USERNAME);
    script.setAttribute("data-size", "large");
    script.setAttribute("data-radius", "12");
    script.setAttribute("data-onauth", "onTelegramAuth(user)");
    script.setAttribute("data-request-access", "write");
    telegramRef.current?.appendChild(script);
    return () => {
      delete window.onTelegramAuth;
    };
  }, [shopper, stage]);

  const sendCode = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await requestShopperCode(email.trim());
      setStage("code");
    } catch (requestError) {
      setError(requestError instanceof Response ? await requestError.text() : "Could not send the code");
    } finally {
      setBusy(false);
    }
  };

  const verify = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await completeSignIn(
        await verifyShopperCode(
          email.trim(),
          code.trim(),
          mode === "signup" ? { fullName, phone } : {}
        )
      );
      setCode("");
      setStage("email");
      setMode("signin");
      setFullName("");
      setPhone("");
    } catch (requestError) {
      // The API returns one message for every failure, so there is nothing more
      // specific to say - and saying more would help someone guess codes.
      setError(
        requestError instanceof Response && requestError.status === 400
          ? "That code is not valid."
          : "Could not sign in. Please try again."
      );
    } finally {
      setBusy(false);
    }
  };

  const signOut = () => {
    const token = tokenRef.current;
    window.localStorage.removeItem(TOKEN_KEY);
    tokenRef.current = "";
    setShopper(null);
    setOrders([]);
    setConversations([]);
    setActiveChat(null);
    setThreadMessages([]);
    setTab("orders");
    setProfileName("");
    setProfilePhone("");
    setProfileMessage("");
    setMarketingOptIn(false);
    setAddresses([]);
    setAddressForm(null);
    setDeleteConfirm("");
    setAccountError("");
    window.dispatchEvent(new Event("chmaba:shopper-changed"));
    // Revoke the session server-side too; the local token is gone even if this fails.
    if (token) logoutShopper(token).catch(() => {});
  };

  // Keep a ref of the thread so the polling effect can ask "what arrived after
  // the last message I have?" without re-subscribing on every message.
  const threadRef = useRef([]);
  useEffect(() => { threadRef.current = threadMessages; }, [threadMessages]);

  const openConversation = async (conversation) => {
    setActiveChat(conversation);
    setThreadMessages([]);
    setConversations((previous) =>
      previous.map((item) => (item.id === conversation.id ? { ...item, unread_count: 0 } : item))
    );
    markChatRead(conversation.company_slug, conversation.store_slug, { token: tokenRef.current }).catch(() => {});
    try {
      const session = await fetchChatSession(conversation.company_slug, conversation.store_slug, { token: tokenRef.current });
      setThreadMessages(session?.messages || []);
    } catch {
      setThreadMessages([]);
    }
  };

  // A signed-in inbox still polls: it is one thread on screen at a time, and a
  // poll every few seconds keeps it current without holding a stream open on the
  // account page too.
  useEffect(() => {
    if (!activeChat) return undefined;
    const timer = window.setInterval(async () => {
      if (document.hidden) return;
      try {
        const incoming = await fetchChatMessages(activeChat.company_slug, activeChat.store_slug, {
          afterSeq: highestSeq(threadRef.current),
          token: tokenRef.current,
        });
        if (Array.isArray(incoming) && incoming.length) {
          setThreadMessages((previous) => mergeMessages(previous, incoming));
        }
      } catch {
        // The next tick retries.
      }
    }, 8000);
    return () => window.clearInterval(timer);
  }, [activeChat]);

  const sendThreadText = async (text, replyToMessageId = null) => {
    if (!activeChat) return false;
    setThreadBusy(true);
    try {
      const result = await sendChatMessage(
        activeChat.company_slug,
        activeChat.store_slug,
        { kind: "text", body: text, reply_to_message_id: replyToMessageId || undefined },
        { token: tokenRef.current }
      );
      if (result?.message) setThreadMessages((previous) => mergeMessages(previous, [result.message]));
      return true;
    } catch {
      return false;
    } finally {
      setThreadBusy(false);
    }
  };

  const sendThreadAttachment = async ({ kind, file, durationMs, caption, replyToMessageId = null }) => {
    if (!activeChat) return false;
    setThreadBusy(true);
    try {
      const uploaded = await uploadChatFile(activeChat.company_slug, activeChat.store_slug, file, { token: tokenRef.current });
      if (!uploaded) return false;
      const result = await sendChatMessage(
        activeChat.company_slug,
        activeChat.store_slug,
        {
          kind: uploaded.kind || kind,
          body: caption?.trim() || undefined,
          reply_to_message_id: replyToMessageId || undefined,
          attachment_url: uploaded.url,
          attachment_name: uploaded.original_filename,
          attachment_content_type: uploaded.content_type || file.type,
          attachment_byte_size: uploaded.byte_size,
          attachment_duration_ms: durationMs ?? null,
        },
        { token: tokenRef.current }
      );
      if (result?.message) setThreadMessages((previous) => mergeMessages(previous, [result.message]));
      return true;
    } catch {
      // The composer keeps the staged file so it can be retried.
      return false;
    } finally {
      setThreadBusy(false);
    }
  };

  const reactThread = async (message, emoji) => {
    if (!activeChat) return;
    try {
      const updated = await reactToChatMessage(activeChat.company_slug, activeChat.store_slug, message.id, emoji, { token: tokenRef.current });
      if (updated) setThreadMessages((previous) => mergeMessages(previous, [updated]));
    } catch {
      // A failed reaction is not worth surfacing.
    }
  };

  if (checking) {
    return <main className="mx-auto max-w-[560px] px-5 py-20 text-center text-sm text-muted">Loading…</main>;
  }

  if (shopper) {
    const unreadChats = conversations.reduce((sum, item) => sum + (item.unread_count || 0), 0);
    return (
      <div className="min-h-[100dvh] bg-page px-4 py-8 sm:px-5 sm:py-10">
        <main className="mx-auto max-w-[1040px]">
          <div className="grid gap-6 md:grid-cols-[220px_minmax(0,1fr)]">
            <aside className="hidden md:block">
              <div className="sticky top-24 rounded-2xl border border-line bg-surface p-2">
                <div className="px-2.5 py-2">
                  <p className="text-[10px] font-bold uppercase tracking-wide text-muted">Your account</p>
                  <p className="mt-1 truncate text-sm font-extrabold text-ink">{shopper.full_name || "Customer"}</p>
                  <p className="truncate text-[11px] text-muted">{shopper.email || shopper.phone || "Signed in"}</p>
                </div>
                <nav className="mt-1 space-y-0.5">
                  {[
                    { key: "orders", label: "Orders" },
                    { key: "messages", label: unreadChats ? `Messages · ${unreadChats}` : "Messages" },
                    { key: "addresses", label: "Addresses" },
                    { key: "profile", label: "Profile" },
                  ].map((item) => (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => goTab(item.key)}
                      className={`flex w-full items-center rounded-lg px-2.5 py-2 text-left text-xs font-bold transition ${
                        tab === item.key ? "bg-brand-soft text-brand" : "text-ink-soft hover:bg-surface-sunken"
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </nav>
                <button
                  type="button"
                  onClick={signOut}
                  className="mt-2 w-full border-t border-line px-2.5 py-2 pt-3 text-left text-xs font-semibold text-danger"
                >
                  Sign out
                </button>
              </div>
            </aside>

            <section className="min-w-0">
          <h1 className="text-xl font-extrabold tracking-[-.03em] text-ink">
            {activeChat ? activeChat.store_name || "Messages" : tab === "profile" ? "Your profile" : tab === "addresses" ? "Your addresses" : tab === "messages" ? "Your messages" : "Your orders"}
          </h1>
          <p className="mt-1 break-all text-xs text-muted">{shopper.email || "Signed in with Telegram"}</p>

          {activeChat ? (
            <div className="mt-5">
              <button
                type="button"
                onClick={() => {
                  setActiveChat(null);
                  loadConversations(tokenRef.current).catch(() => {});
                }}
                className="mb-3 inline-flex items-center gap-1 text-xs font-bold text-brand"
              >
                ← All messages
              </button>
              <div className="flex h-[min(560px,calc(100dvh-16rem))] min-h-[320px] max-w-[720px] flex-col overflow-hidden rounded-2xl border border-line bg-page sm:h-[560px]">
                <ChatThread
                  messages={threadMessages}
                  viewer="customer"
                  busy={threadBusy}
                  onSendText={sendThreadText}
                  onSendAttachment={sendThreadAttachment}
                  onReact={reactThread}
                  emptyText="No messages in this thread yet."
                  footerText="Replies from the store arrive here."
                />
              </div>
            </div>
          ) : (
            <>
              <div className="mt-4 grid grid-cols-2 gap-1 rounded-xl bg-surface-sunken p-1 sm:grid-cols-4 md:hidden">
                <button
                  type="button"
                  onClick={() => goTab("orders")}
                  className={`min-w-0 rounded-lg px-3 py-2 text-xs font-bold ${tab === "orders" ? "bg-surface text-ink shadow-[0_1px_2px_rgba(28,31,42,.08)]" : "text-muted"}`}
                >
                  Orders
                </button>
                <button
                  type="button"
                  onClick={() => goTab("messages")}
                  className={`min-w-0 truncate rounded-lg px-3 py-2 text-xs font-bold ${tab === "messages" ? "bg-surface text-ink shadow-[0_1px_2px_rgba(28,31,42,.08)]" : "text-muted"}`}
                >
                  Messages{unreadChats ? ` · ${unreadChats}` : ""}
                </button>
                <button
                  type="button"
                  onClick={() => goTab("addresses")}
                  className={`min-w-0 rounded-lg px-3 py-2 text-xs font-bold ${tab === "addresses" ? "bg-surface text-ink shadow-[0_1px_2px_rgba(28,31,42,.08)]" : "text-muted"}`}
                >
                  Addresses
                </button>
                <button
                  type="button"
                  onClick={() => goTab("profile")}
                  className={`min-w-0 rounded-lg px-3 py-2 text-xs font-bold ${tab === "profile" ? "bg-surface text-ink shadow-[0_1px_2px_rgba(28,31,42,.08)]" : "text-muted"}`}
                >
                  Profile
                </button>
              </div>

              {tab === "profile" ? (
                <form onSubmit={saveProfile} className="mt-6 space-y-3 rounded-2xl border border-line bg-surface p-4">
                  <div>
                    <label htmlFor="profile-name" className="block text-[11px] font-semibold text-muted">
                      Full name
                    </label>
                    <input
                      id="profile-name"
                      value={profileName}
                      onChange={(event) => setProfileName(event.target.value)}
                      maxLength={160}
                      placeholder="Your name"
                      className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="profile-phone" className="block text-[11px] font-semibold text-muted">
                      Phone
                    </label>
                    <input
                      id="profile-phone"
                      type="tel"
                      value={profilePhone}
                      onChange={(event) => setProfilePhone(event.target.value)}
                      maxLength={40}
                      placeholder="+855 12 345 678"
                      className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                    />
                  </div>
                  <div>
                    <label htmlFor="profile-email" className="block text-[11px] font-semibold text-muted">
                      Email
                    </label>
                    <input
                      id="profile-email"
                      value={shopper.email || ""}
                      disabled
                      placeholder="Signed in with Telegram"
                      className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-muted outline-none disabled:opacity-70 sm:text-sm"
                    />
                    <p className="mt-1 text-[10px] text-muted">Your email is your sign-in identity.</p>
                  </div>
                  <label className="flex items-start gap-2 text-xs text-ink-soft">
                    <input
                      type="checkbox"
                      checked={marketingOptIn}
                      onChange={(event) => setMarketingOptIn(event.target.checked)}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-brand"
                    />
                    <span>Email me offers and updates from Chmaba. You can turn this off any time.</span>
                  </label>
                  {profileMessage ? (
                    <p className={`text-xs font-semibold ${profileMessage === "Saved" ? "text-success" : "text-danger"}`}>
                      {profileMessage}
                    </p>
                  ) : null}
                  <button
                    type="submit"
                    disabled={profileBusy}
                    className="min-h-11 w-full rounded-xl bg-brand px-4 py-2.5 text-sm font-bold text-white disabled:opacity-60 sm:w-auto"
                  >
                    {profileBusy ? "Saving…" : "Save profile"}
                  </button>
                </form>
              ) : null}

              {tab === "profile" ? (
                <div className="mt-4 space-y-4">
                  <div className="rounded-2xl border border-line bg-surface p-4">
                    <p className="text-sm font-extrabold text-ink">Your data</p>
                    <p className="mt-1 text-[11px] leading-4 text-muted">
                      Download a copy of your profile, addresses, orders and conversations as JSON.
                    </p>
                    <button
                      type="button"
                      onClick={exportData}
                      disabled={accountBusy}
                      className="mt-3 min-h-11 rounded-xl border border-line px-4 py-2 text-xs font-bold text-ink-soft disabled:opacity-60"
                    >
                      {accountBusy ? "Preparing…" : "Download my data"}
                    </button>
                  </div>
                  <div className="rounded-2xl border border-danger/40 bg-surface p-4">
                    <p className="text-sm font-extrabold text-danger">Delete account</p>
                    <p className="mt-1 text-[11px] leading-4 text-muted">
                      This removes your account, addresses and sessions. Orders and store conversations stay for the
                      store's records, without your name, email or phone.
                    </p>
                    <input
                      value={deleteConfirm}
                      onChange={(event) => setDeleteConfirm(event.target.value)}
                      placeholder="Type your email to confirm"
                      className="mt-3 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                    />
                    {accountError ? <p className="mt-2 text-xs font-semibold text-danger">{accountError}</p> : null}
                    <button
                      type="button"
                      onClick={deleteAccount}
                      disabled={accountBusy}
                      className="mt-3 min-h-11 rounded-xl bg-danger px-4 py-2 text-xs font-bold text-white disabled:opacity-60"
                    >
                      {accountBusy ? "Working…" : "Delete my account"}
                    </button>
                  </div>
                </div>
              ) : null}

              {tab === "addresses" ? (
                <div className="mt-6 space-y-3">
                  {addressError ? <p className="text-xs font-semibold text-danger">{addressError}</p> : null}

                  {addressForm ? (
                    <form onSubmit={saveAddress} className="space-y-3 rounded-2xl border border-line bg-surface p-4">
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div>
                          <label htmlFor="address-label" className="block text-[11px] font-semibold text-muted">Label</label>
                          <input
                            id="address-label"
                            value={addressForm.label}
                            onChange={(event) => setAddressForm({ ...addressForm, label: event.target.value })}
                            placeholder="Home or Office"
                            maxLength={60}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="address-recipient" className="block text-[11px] font-semibold text-muted">Recipient</label>
                          <input
                            id="address-recipient"
                            required
                            value={addressForm.recipient_name}
                            onChange={(event) => setAddressForm({ ...addressForm, recipient_name: event.target.value })}
                            maxLength={160}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="address-phone" className="block text-[11px] font-semibold text-muted">Phone</label>
                          <input
                            id="address-phone"
                            type="tel"
                            value={addressForm.phone}
                            onChange={(event) => setAddressForm({ ...addressForm, phone: event.target.value })}
                            maxLength={40}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="address-country" className="block text-[11px] font-semibold text-muted">Country code</label>
                          <input
                            id="address-country"
                            value={addressForm.country}
                            onChange={(event) => setAddressForm({ ...addressForm, country: event.target.value.toUpperCase().slice(0, 2) })}
                            maxLength={2}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base uppercase text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                      </div>
                      <div>
                        <label htmlFor="address-line1" className="block text-[11px] font-semibold text-muted">Address</label>
                        <input
                          id="address-line1"
                          required
                          value={addressForm.line1}
                          onChange={(event) => setAddressForm({ ...addressForm, line1: event.target.value })}
                          placeholder="Street, building, unit"
                          maxLength={200}
                          className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                        />
                        <input
                          value={addressForm.line2}
                          onChange={(event) => setAddressForm({ ...addressForm, line2: event.target.value })}
                          placeholder="Additional line (optional)"
                          maxLength={200}
                          className="mt-2 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                        />
                      </div>
                      <div className="grid gap-3 sm:grid-cols-3">
                        <div>
                          <label htmlFor="address-city" className="block text-[11px] font-semibold text-muted">City</label>
                          <input
                            id="address-city"
                            value={addressForm.city}
                            onChange={(event) => setAddressForm({ ...addressForm, city: event.target.value })}
                            maxLength={120}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="address-state" className="block text-[11px] font-semibold text-muted">Province / state</label>
                          <input
                            id="address-state"
                            value={addressForm.state}
                            onChange={(event) => setAddressForm({ ...addressForm, state: event.target.value })}
                            maxLength={120}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="address-postal" className="block text-[11px] font-semibold text-muted">Postal code</label>
                          <input
                            id="address-postal"
                            value={addressForm.postal_code}
                            onChange={(event) => setAddressForm({ ...addressForm, postal_code: event.target.value })}
                            maxLength={30}
                            className="mt-1 h-11 w-full rounded-xl border border-line bg-page px-3 text-base text-ink outline-none focus:border-brand sm:text-sm"
                          />
                        </div>
                      </div>
                      <label className="flex items-center gap-2 text-xs text-ink-soft">
                        <input
                          type="checkbox"
                          checked={Boolean(addressForm.is_default)}
                          onChange={(event) => setAddressForm({ ...addressForm, is_default: event.target.checked })}
                          className="h-4 w-4 accent-brand"
                        />
                        Use as my default address
                      </label>
                      <div className="flex gap-2">
                        <button
                          type="submit"
                          disabled={addressBusy}
                          className="min-h-11 w-full rounded-xl bg-brand px-4 py-2.5 text-sm font-bold text-white disabled:opacity-60 sm:w-auto"
                        >
                          {addressBusy ? "Saving…" : "Save address"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setAddressForm(null)}
                          className="rounded-xl border border-line px-4 py-2.5 text-sm font-bold text-ink-soft"
                        >
                          Cancel
                        </button>
                      </div>
                    </form>
                  ) : (
                    <button
                      type="button"
                      onClick={() => { setAddressError(""); setAddressForm(emptyAddress()); }}
                      className="min-h-11 rounded-xl bg-brand px-4 py-2.5 text-sm font-bold text-white"
                    >
                      Add address
                    </button>
                  )}

                  {addresses.length === 0 && !addressForm ? (
                    <p className="rounded-2xl border border-line bg-surface p-8 text-center text-sm text-muted">
                      No saved addresses yet.
                    </p>
                  ) : null}

                  <ul className="space-y-2">
                    {addresses.map((address) => (
                      <li key={address.id} className="rounded-2xl border border-line bg-surface p-4">
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0 flex-1">
                            <p className="flex flex-wrap items-center gap-2 break-words text-sm font-bold text-ink-soft">
                              {address.label || "Address"}
                              {address.is_default ? (
                                <span className="rounded-full bg-brand-soft px-2 py-0.5 text-[10px] font-bold text-brand">Default</span>
                              ) : null}
                            </p>
                            <p className="mt-0.5 break-words text-[11px] text-muted">
                              {address.recipient_name}{address.phone ? ` · ${address.phone}` : ""}
                            </p>
                            <p className="break-words text-[11px] text-muted">{address.line1}{address.line2 ? `, ${address.line2}` : ""}</p>
                            <p className="break-words text-[11px] text-muted">
                              {[address.city, address.state, address.postal_code, address.country].filter(Boolean).join(", ")}
                            </p>
                          </div>
                          <div className="flex shrink-0 gap-1">
                            <button
                              type="button"
                              onClick={() => setAddressForm(editAddress(address))}
                              className="inline-flex min-h-9 items-center rounded-lg px-2 text-xs font-bold text-brand"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => removeAddress(address)}
                              className="inline-flex min-h-9 items-center rounded-lg px-2 text-xs font-bold text-danger"
                            >
                              Remove
                            </button>
                          </div>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {tab === "orders" ? (
                orders.length === 0 ? (
                  <p className="mt-8 rounded-2xl border border-line bg-surface p-8 text-center text-sm text-muted">
                    No orders yet. Orders you place while signed in appear here.
                  </p>
                ) : (
                  <ul className="mt-6 space-y-2">
                    {orders.map((order) => (
                      <li
                        key={order.public_token || `${order.created_at}-${order.label}`}
                        className="rounded-xl border border-line bg-surface p-4"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-bold text-ink-soft">{order.store_name}</p>
                            <p className="mt-0.5 text-[11px] text-muted">
                              {order.label || "Order"} · {new Date(order.created_at).toLocaleDateString()}
                            </p>
                          </div>
                          <span className="shrink-0 text-sm font-extrabold text-ink">{order.subtotal}</span>
                        </div>
                        <div className="mt-2 flex items-center gap-3">
                          <span className="rounded-lg bg-surface-sunken px-2 py-1 text-[10px] font-bold text-ink-soft">
                            {order.status}
                          </span>
                          {order.public_token ? (
                            <Link to={`/order/${order.public_token}`} className="text-[11px] font-semibold text-brand">
                              Track this order
                            </Link>
                          ) : null}
                        </div>
                      </li>
                    ))}
                  </ul>
                )
              ) : tab !== "messages" ? null : conversations.length === 0 ? (
                <p className="mt-8 rounded-2xl border border-line bg-surface p-8 text-center text-sm text-muted">
                  No conversations yet. Chat with a store from its page and it appears here.
                </p>
              ) : (
                <ul className="mt-6 space-y-2">
                  {conversations.map((item) => (
                    <li key={item.id}>
                      <button
                        type="button"
                        onClick={() => openConversation(item)}
                        className="w-full rounded-xl border border-line bg-surface p-4 text-left transition hover:border-brand"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="truncate text-sm font-bold text-ink-soft">{item.store_name || "Store"}</p>
                            <p className="mt-0.5 truncate text-[11px] text-muted">
                              {item.last_message_preview || "No messages yet"}
                            </p>
                          </div>
                          {item.unread_count ? (
                            <span className="shrink-0 rounded-full bg-brand px-2 py-0.5 text-[10px] font-extrabold text-white">
                              {item.unread_count}
                            </span>
                          ) : (
                            <span className="shrink-0 text-[10px] text-muted">
                              {item.last_message_at ? new Date(item.last_message_at).toLocaleDateString() : ""}
                            </span>
                          )}
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          <button
            type="button"
            onClick={signOut}
            className="mt-6 rounded-xl border border-line px-4 py-2 text-xs font-bold text-ink-soft md:hidden"
          >
            Sign out
          </button>
            </section>
          </div>
        </main>
      </div>
    );
  }

  const hasProviders = Boolean(googleClientId || TELEGRAM_BOT_USERNAME);

  return (
    <div className="min-h-[100dvh] bg-page px-5 py-12">
      <main className="mx-auto max-w-[420px]">
        <h1 className="text-xl font-extrabold tracking-[-.03em] text-ink">
          {mode === "signup" ? "Create your account" : "Your orders"}
        </h1>
        <p className="mt-1 text-sm text-muted">
          {mode === "signup"
            ? "One account for every store on Chmaba. No password needed."
            : "Sign in to see your orders. No password needed."}
        </p>

        <div className="mt-5 flex rounded-xl border border-line bg-surface p-1">
          <button
            type="button"
            onClick={() => { setMode("signin"); setStage("email"); setCode(""); setError(""); }}
            className={`flex-1 rounded-lg px-3 py-2 text-xs font-bold transition ${
              mode === "signin" ? "bg-brand text-white" : "text-muted hover:text-ink"
            }`}
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => { setMode("signup"); setStage("email"); setCode(""); setError(""); }}
            className={`flex-1 rounded-lg px-3 py-2 text-xs font-bold transition ${
              mode === "signup" ? "bg-brand text-white" : "text-muted hover:text-ink"
            }`}
          >
            Create account
          </button>
        </div>

        {hasProviders ? (
          <div className="mt-6 space-y-3">
            {googleClientId ? <div ref={googleRef} className="flex justify-center" /> : null}
            {TELEGRAM_BOT_USERNAME ? <div ref={telegramRef} className="flex justify-center" /> : null}
            <p className="text-center text-[10px] uppercase tracking-wide text-muted">or use your email</p>
          </div>
        ) : null}

        <form onSubmit={stage === "email" ? sendCode : verify} className="mt-4 space-y-3">
          {mode === "signup" ? (
            <>
              <input
                required
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
                placeholder="Your full name"
                maxLength={160}
                disabled={stage === "code"}
                className="h-11 w-full rounded-xl border border-line bg-surface px-3.5 text-base text-ink outline-none focus:border-brand disabled:opacity-60"
              />
              <input
                type="tel"
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
                placeholder="Phone number (optional)"
                maxLength={40}
                disabled={stage === "code"}
                className="h-11 w-full rounded-xl border border-line bg-surface px-3.5 text-base text-ink outline-none focus:border-brand disabled:opacity-60"
              />
            </>
          ) : null}
          <input
            type="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="you@example.com"
            disabled={stage === "code"}
            className="h-11 w-full rounded-xl border border-line bg-surface px-3.5 text-base text-ink outline-none focus:border-brand disabled:opacity-60"
          />
          {stage === "code" ? (
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              required
              value={code}
              onChange={(event) => setCode(event.target.value)}
              placeholder="6-digit code"
              className="h-11 w-full rounded-xl border border-line bg-surface px-3.5 text-base tracking-[.3em] text-ink outline-none focus:border-brand sm:text-sm"
            />
          ) : null}
          {error ? <p className="text-xs font-semibold text-danger">{error}</p> : null}
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-brand px-4 py-2.5 text-sm font-bold text-white disabled:opacity-60"
          >
            {busy ? "Working…" : stage === "email" ? "Send me a code" : mode === "signup" ? "Create account" : "Sign in"}
          </button>
        </form>

        {stage === "code" ? (
          <button type="button" onClick={() => setStage("email")} className="mt-3 text-xs font-semibold text-brand">
            Use a different email
          </button>
        ) : null}

        <p className="mt-8 text-center text-[10px] text-muted">Powered by Chmaba</p>
      </main>
    </div>
  );
}
