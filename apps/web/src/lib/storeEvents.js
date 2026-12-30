// Live store change stream helpers.
//
// The API appends a StoreEvent cursor on every successful mutation against
// store data. The workspace tails it over SSE and broadcasts a DOM event so
// every mounted view can refetch after stock, catalog or order changes without
// a manual page reload.
//
// Pure helpers live here (no React) so they can be unit-tested with node:test.

import { parseSseChunk } from "./inbox.js";

export const STORE_DATA_CHANGED_EVENT = "chmaba:store-data-changed";
export const STORE_EVENTS_RETRY_MS = 2500;

export function storeEventsUrl(baseUrl, afterSeq = 0) {
  const base = String(baseUrl || "").replace(/\/$/, "");
  const seq = Math.max(0, Math.floor(Number(afterSeq) || 0));
  return `${base}/store-events/stream?after_seq=${seq}`;
}

/** Parse one SSE frame from the store events stream. */
export function storeChangeFromEvent(event) {
  if (!event || event.event !== "changed" || !event.data) return null;
  try {
    const payload = JSON.parse(event.data);
    return {
      seq: Number(payload.seq) || 0,
      path: String(payload.path || ""),
      method: String(payload.method || ""),
    };
  } catch {
    return null;
  }
}

export function storeReadyCursor(event) {
  if (!event || event.event !== "ready" || !event.data) return null;
  try {
    return Math.max(0, Number(JSON.parse(event.data).seq) || 0);
  } catch {
    return null;
  }
}

export function notifyStoreDataChanged(detail = {}) {
  if (typeof window === "undefined" || typeof window.dispatchEvent !== "function") return;
  try {
    window.dispatchEvent(new CustomEvent(STORE_DATA_CHANGED_EVENT, { detail }));
  } catch {
    /* older runtimes without CustomEvent: no local fan-out */
  }
}

export function subscribeStoreDataChanged(handler) {
  if (typeof window === "undefined" || typeof window.addEventListener !== "function") return () => {};
  const listener = (event) => handler?.(event?.detail || {});
  window.addEventListener(STORE_DATA_CHANGED_EVENT, listener);
  return () => window.removeEventListener(STORE_DATA_CHANGED_EVENT, listener);
}

/** Tail the store change stream until the signal aborts, reconnecting with the last seq. */
export async function runStoreEventStream({
  baseUrl,
  token,
  storeId,
  signal,
  onChanged,
  fetchImpl = globalThis.fetch,
  retryMs = STORE_EVENTS_RETRY_MS,
  sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
}) {
  let cursor = 0;
  while (!signal?.aborted) {
    try {
      const response = await fetchImpl(storeEventsUrl(baseUrl, cursor), {
        headers: { Authorization: `Bearer ${token}`, "X-Store-ID": storeId, Accept: "text/event-stream" },
        signal,
      });
      if (!response.ok || !response.body) throw new Error("stream unavailable");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (!signal?.aborted) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const { events, rest } = parseSseChunk(buffer);
        buffer = rest;
        for (const event of events) {
          const ready = storeReadyCursor(event);
          if (ready !== null) cursor = ready;
          const change = storeChangeFromEvent(event);
          if (!change) continue;
          if (change.seq) cursor = change.seq;
          onChanged?.(change);
        }
      }
    } catch (error) {
      if (error?.name === "AbortError" || signal?.aborted) return;
    }
    if (signal?.aborted) return;
    await sleep(retryMs);
  }
}
