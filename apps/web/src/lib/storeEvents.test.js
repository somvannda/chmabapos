import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  runStoreEventStream,
  storeChangeFromEvent,
  storeEventsUrl,
  storeReadyCursor,
} from "./storeEvents.js";

test("storeEventsUrl points at the SSE stream and clamps the cursor", () => {
  assert.equal(
    storeEventsUrl("https://shop.example/api/v1/", 42),
    "https://shop.example/api/v1/store-events/stream?after_seq=42",
  );
  assert.equal(storeEventsUrl("https://shop.example/api/v1", -3), "https://shop.example/api/v1/store-events/stream?after_seq=0");
});

test("SSE frames parse ready cursor and changed mutations only", () => {
  assert.equal(storeReadyCursor({ event: "ready", data: '{"seq": 7}' }), 7);
  assert.equal(storeReadyCursor({ event: "heartbeat", data: "{}" }), null);
  assert.deepEqual(
    storeChangeFromEvent({ event: "changed", data: '{"seq":8,"path":"/api/v1/purchases/x/receive","method":"POST"}' }),
    { seq: 8, path: "/api/v1/purchases/x/receive", method: "POST" },
  );
  assert.equal(storeChangeFromEvent({ event: "changed", data: "not json" }), null);
  assert.equal(storeChangeFromEvent({ event: "heartbeat", data: "{}" }), null);
});

test("runStoreEventStream resumes from the last seen seq and reports changes", async () => {
  const controller = new AbortController();
  const urls = [];
  const seen = [];
  const body = [
    "event: ready\ndata: {\"seq\":5}\n\n",
    "id: 6\nevent: changed\ndata: {\"seq\":6,\"path\":\"/api/v1/purchases/1/receive\",\"method\":\"POST\"}\n\n",
  ].join("");
  const fetchImpl = async (url) => {
    urls.push(url);
    return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
  };
  await runStoreEventStream({
    baseUrl: "https://shop.example/api/v1",
    token: "token",
    storeId: "store-1",
    signal: controller.signal,
    fetchImpl,
    retryMs: 1,
    sleep: async () => {},
    onChanged: (change) => {
      seen.push(change);
      controller.abort();
    },
  });
  assert.equal(urls[0], "https://shop.example/api/v1/store-events/stream?after_seq=0");
  assert.deepEqual(seen, [{ seq: 6, path: "/api/v1/purchases/1/receive", method: "POST" }]);
});

test("workspace and purchasing wire live refresh, and API records store events", () => {
  const workspace = readFileSync(new URL("../features/workspace.jsx", import.meta.url), "utf8");
  const purchasing = readFileSync(new URL("../features/purchasing.jsx", import.meta.url), "utf8");
  const apiV1 = readFileSync(new URL("../../../../chmabapos_api/app/api/v1.py", import.meta.url), "utf8");
  const main = readFileSync(new URL("../../../../chmabapos_api/app/main.py", import.meta.url), "utf8");
  assert.match(workspace, /runStoreEventStream\(/);
  assert.match(workspace, /onChanged=\{\(\) => refreshOperationalData\(\)\}/);
  assert.match(purchasing, /subscribeStoreDataChanged/);
  assert.match(purchasing, /await load\(\); onChanged\?\.\(\)/);
  assert.match(apiV1, /@router\.get\("\/store-events\/stream"/);
  assert.match(main, /record_store_events/);
  assert.match(main, /STORE_EVENT_PREFIXES/);
});
