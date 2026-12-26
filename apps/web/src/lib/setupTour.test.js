import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

import { SETUP_TOUR, currentHint, outlineFor } from "./setupTour.js";
import { translate } from "./i18n.js";
import { guideForStep, guideVideo } from "./guideVideos.js";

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
