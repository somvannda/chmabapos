// One-minute videos of the real app, recorded by scripts/guide-videos.
// Keyed by guide slug. A guide without an entry simply shows no player, so a
// new video only needs its files and one line here.
export const GUIDE_VIDEOS = {
  "ring-up-your-first-sale": { seconds: 52 },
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
