import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

import { SETUP_TOUR, currentHint, outlineFor } from "./setupTour.js";
import { translate } from "./i18n.js";
import { GUIDE_VIDEOS, dueTap, guideForStep, guideVideo } from "./guideVideos.js";

const page = (elements) => ({ querySelector: (selector) => elements[selector] || null });
const always = (element) => !element.disabled;
const key = (stepId, elements) => currentHint(stepId, page(elements), always)?.hint.key || null;
const charge = '[data-coach="pos-charge"]';
const product = '[data-coach="pos-product"]:not(:disabled)';
const name = '[data-coach="product-form"] input[name="name"]';
const price = '[data-coach="product-form"] input[name="price"]';

test("the first sale moves from product to charge to payment", () => {
  assert.equal(key("first-sale", { [product]: {}, [charge]: { disabled: true } }), "tour.first-sale.1");
  assert.equal(key("first-sale", { [product]: {}, [charge]: {} }), "tour.first-sale.2");
  assert.equal(key("first-sale", { [charge]: {}, '[data-coach="pos-new-sale"]': {} }), "tour.first-sale.3");
});

test("an empty field comes before the button that needs it", () => {
  const save = { '[data-coach="product-save"]': {} };
  assert.equal(key("add-product", { ...save, [name]: { value: "" }, [price]: { value: "" } }), "tour.add-product.2");
  assert.equal(key("add-product", { ...save, [name]: { value: "Latte" }, [price]: { value: " " } }), "tour.add-product.3");
  assert.equal(key("add-product", { ...save, [name]: { value: "Latte" }, [price]: { value: "2" } }), "tour.add-product.4");
});

test("an item without stock is caught before it is saved, unless it is made to order", () => {
  const form = { '[data-coach="product-save"]': {}, [name]: { value: "Rice" }, [price]: { value: "2" }, '[data-coach="product-form"] input[name="opening_stock"]': { value: "" } };
  assert.equal(key("add-product", form), "tour.add-product.5");
  assert.equal(key("add-product", { ...form, '[data-coach="product-form"] input[name="track_inventory"]:not(:checked)': {} }), "tour.add-product.4");
});

test("a screen without the control gives no hint", () => {
  assert.equal(key("first-sale", {}), null);
  assert.equal(key("unknown-step", { [charge]: {} }), null);
});

test("every hint is written in both languages and points at a real control", () => {
  const dir = new URL("../features/", import.meta.url);
  const source = readdirSync(dir).filter((file) => file.endsWith(".jsx")).map((file) => readFileSync(new URL(file, dir), "utf8")).join("\n");
  for (const [stepId, step] of Object.entries(SETUP_TOUR)) {
    assert.ok(outlineFor(stepId).length > 0, stepId);
    for (const hint of step.hints) {
      assert.notEqual(translate(hint.key, "en"), hint.key, hint.key);
      assert.notEqual(translate(hint.key, "km"), translate(hint.key, "en"), hint.key);
      const anchor = hint.selector.match(/data-coach="([^"]+)"/)[1];
      assert.ok(source.includes(`"${anchor}"`), `${anchor} is not in any screen`);
    }
  }
});

test("the signup answers all have labels", () => {
  const onboarding = readFileSync(new URL("../features/onboarding.jsx", import.meta.url), "utf8");
  for (const [constant, prefix] of [["STORE_BANDS", "band.store."], ["TEAM_BANDS", "band.team."]]) {
    const bands = JSON.parse(onboarding.match(new RegExp(`const ${constant} = (\\[[^\\]]+\\])`))[1]);
    for (const band of bands) for (const language of ["en", "km"]) assert.notEqual(translate(prefix + band, language), prefix + band, `${prefix}${band} ${language}`);
  }
});

test("a step links to the guide of its business type", () => {
  assert.equal(guideForStep("add-product", "mart").path, "/guides/mart/build-your-mart-catalogue");
  assert.equal(guideForStep("add-product", "other").slug, "build-your-retail-catalogue");
  assert.equal(guideForStep("nope"), null);
  assert.equal(guideVideo("no-such-guide"), null);
});

test("practice waits for the next tap, in order", () => {
  const taps = [{ at: 2 }, { at: 5 }];
  assert.equal(dueTap(taps, 1.5, 0), null);
  assert.equal(dueTap(taps, 2, 0), taps[0]);
  assert.equal(dueTap(taps, 2.1, 1), null);
  assert.equal(dueTap(taps, 9, 2), null);
});

test("every listed video has its files, and its taps are on the picture", () => {
  const folder = new URL("../../public/guide-videos/", import.meta.url);
  const files = readdirSync(folder);
  for (const slug of Object.keys(GUIDE_VIDEOS)) {
    for (const ending of ["mp4", "jpg", "json", "en.vtt", "km.vtt"]) assert.ok(files.includes(`${slug}.${ending}`), `${slug}.${ending}`);
    const { seconds, taps } = JSON.parse(readFileSync(new URL(`${slug}.json`, folder), "utf8"));
    assert.equal(GUIDE_VIDEOS[slug].seconds, seconds, `${slug} length`);
    assert.ok(taps.length > 0, slug);
    taps.forEach((tap, index) => {
      assert.ok(tap.at < seconds && (index === 0 || tap.at > taps[index - 1].at), `${slug} tap ${index + 1} order`);
      assert.ok(tap.x + tap.w / 2 > 0 && tap.x + tap.w / 2 < 100 && tap.y + tap.h / 2 > 0 && tap.y + tap.h / 2 < 100, `${slug} tap ${index + 1} place`);
      assert.ok(tap.en && /[\u1780-\u17FF]/.test(tap.km), `${slug} tap ${index + 1} words`);
    });
  }
});
