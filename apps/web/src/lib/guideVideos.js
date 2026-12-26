// One-minute videos of the real app, recorded by scripts/guide-videos.
// Keyed by guide slug. A guide without an entry simply shows no player, so a
// new video only needs its files and one line here.
export const GUIDE_VIDEOS = {
  "plan-your-coffee-shop": { seconds: 47 },
  "create-your-workspace": { seconds: 52 },
  "build-your-coffee-menu": { seconds: 48 },
  "sizes-milk-and-extras": { seconds: 43 },
  "price-for-margin": { seconds: 35 },
  "payments-receipts-and-display": { seconds: 36 },
  "ring-up-your-first-sale": { seconds: 52 },
  "holds-splits-and-refunds": { seconds: 41 },
  "keep-stock-honest": { seconds: 40 },
  "open-and-close-the-day": { seconds: 39 },
  "train-your-team": { seconds: 36 },
  "coffee-shop-launch-checklist": { seconds: 39 },
  "plan-your-restaurant": { seconds: 39 },
  "create-your-restaurant-workspace": { seconds: 43 },
  "build-a-menu-the-kitchen-can-run": { seconds: 39 },
  "set-up-tables-and-qr-ordering": { seconds: 37 },
  "take-a-dine-in-order": { seconds: 38 },
  "run-the-kitchen-and-deliveries": { seconds: 37 },
  "close-the-day-and-read-reports": { seconds: 44 },
  "train-your-team-and-launch": { seconds: 42 },
  "plan-your-mart": { seconds: 43 },
  "create-your-mart-workspace": { seconds: 40 },
  "build-your-mart-catalogue": { seconds: 44 },
  "receive-stock-and-track-expiry": { seconds: 48 },
  "sell-and-reconcile-your-mart": { seconds: 49 },
  "plan-your-electronics-store": { seconds: 39 },
  "create-your-electronics-workspace": { seconds: 39 },
  "build-a-serial-tracked-catalogue": { seconds: 38 },
  "sell-service-and-trade-in": { seconds: 46 },
  "warranty-claims-and-paid-repairs": { seconds: 44 },
  "plan-your-retail-shop": { seconds: 39 },
  "create-your-retail-workspace": { seconds: 41 },
  "build-your-retail-catalogue": { seconds: 37 },
  "sell-and-close-your-retail-shop": { seconds: 51 },
  "take-orders-online": { seconds: 40 },
  "get-paid-with-khqr": { seconds: 39 },
  "set-up-staff-access": { seconds: 39 },
  "buy-stock-from-suppliers": { seconds: 44 },
};

export function guideVideo(slug) {
  const entry = slug ? GUIDE_VIDEOS[slug] : null;
  if (!entry) return null;
  const base = `/guide-videos/${slug}`;
  return { ...entry, slug, src: `${base}.mp4`, poster: `${base}.jpg`, taps: `${base}.json`, captions: { en: `${base}.en.vtt`, km: `${base}.km.vtt` } };
}

/** The tap the viewer owes: the next one, once the video has reached it. */
export function dueTap(taps, time, done) {
  const tap = taps[done];
  return tap && time >= tap.at - 0.02 ? tap : null;
}

// The setup steps are the same everywhere, but some are filmed per business.
const STEP_GUIDES = {
  "add-product": { coffee: "build-your-coffee-menu", restaurant: "build-a-menu-the-kitchen-can-run", mart: "build-your-mart-catalogue", electronics: "build-a-serial-tracked-catalogue", default: "build-your-retail-catalogue" },
  "first-sale": { default: "ring-up-your-first-sale" },
  "store-details": { restaurant: "create-your-restaurant-workspace", mart: "create-your-mart-workspace", electronics: "create-your-electronics-workspace", coffee: "create-your-workspace", default: "create-your-retail-workspace" },
  "open-shift": { default: "open-and-close-the-day" },
  "add-tables": { default: "set-up-tables-and-qr-ordering" },
  payments: { default: "get-paid-with-khqr" },
  team: { default: "set-up-staff-access" },
};

const GUIDE_CATEGORY = {
  "ring-up-your-first-sale": "coffee-shop", "open-and-close-the-day": "coffee-shop", "build-your-coffee-menu": "coffee-shop", "create-your-workspace": "coffee-shop",
  "build-a-menu-the-kitchen-can-run": "restaurant", "set-up-tables-and-qr-ordering": "restaurant", "create-your-restaurant-workspace": "restaurant",
  "build-your-mart-catalogue": "mart", "create-your-mart-workspace": "mart",
  "build-a-serial-tracked-catalogue": "electronics", "create-your-electronics-workspace": "electronics",
  "build-your-retail-catalogue": "general-retail", "create-your-retail-workspace": "general-retail",
  "get-paid-with-khqr": "every-shop", "set-up-staff-access": "every-shop",
};

/** The guide that teaches a setup step for this business type: { slug, path }. */
export function guideForStep(stepId, vertical = "general") {
  const options = STEP_GUIDES[stepId];
  if (!options) return null;
  const slug = options[vertical] || options.default;
  return { slug, path: `/guides/${GUIDE_CATEGORY[slug]}/${slug}` };
}
