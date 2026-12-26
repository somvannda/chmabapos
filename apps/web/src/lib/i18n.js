// Minimal en/km strings for the guided setup surfaces: the onboarding
// quick-questions step and the setup coach. The chosen language is shared with
// the support/help surfaces through localStorage("chmaba.support.lang"), so a
// merchant picks it once and it applies everywhere.
//
// Kept dependency-free and pure so it can be unit-tested with node:test.

export const SUPPORTED_LANGUAGES = ["en", "km"];

const STRINGS = {
  en: {
    "questions.badge": "A QUICK CHECK",
    "questions.title": "How do you run your store?",
    "questions.subtitle": "Two quick questions so we can recommend the right plan. You can change everything later.",
    "questions.stores": "How many stores will you run?",
    "questions.team": "Who sells with you?",
    "questions.optional": "Anything else you sell?",
    "questions.optionalTag": "Optional",
    "questions.back": "Back",
    "questions.continue": "Continue",
    "band.store.1": "Just one store",
    "band.store.2": "2 stores",
    "band.store.3-5": "3–5 stores",
    "band.store.6-10": "6–10 stores",
    "band.store.11+": "11 stores or more",
    "band.team.1": "Just me",
    "band.team.2-8": "2–8 people",
    "band.team.9-40": "9–40 people",
    "band.team.41+": "41 people or more",
    "cap.unit_of_measure": "Sell by weight or volume (kg, g, l, ml)",
    "cap.serials": "Track IMEI, serial numbers or warranty",
    "cap.batches": "Track batches or expiry dates",
    "cap.tables": "Serve dine-in tables (floor plan)",
    "coach.progress": "Guided setup",
    "coach.showMe": "Show me",
    "coach.openRegister": "Open register",
    "coach.readGuide": "Read guide",
    "coach.dismiss": "Dismiss setup guide",
    "coach.doneTitle": "You are all set",
    "coach.doneBody": "Your store is ready and your first sale is done. Nice work.",
    "coach.doneDismiss": "Dismiss",
    "video.watch": "Watch",
    "video.watchNote": "{time}, just press play",
    "video.try": "Try it yourself",
    "video.tryNote": "You tap the buttons. Nothing is really sold.",
    "video.step": "Tap {n} of {total}",
    "video.tapHere": "Tap here",
    "video.type": "Type {value}",
    "video.miss": "Not there. Tap the glowing box.",
    "video.show": "Show me",
    "video.stop": "Stop trying",
    "video.done": "You did it yourself!",
    "video.doneBody": "{total} taps, one finished sale. You are ready for a real customer.",
    "video.again": "Try again",
    "video.failed": "The practice steps did not load. You can still watch the video.",
    "setup.title": "Let's get your shop ready",
    "setup.subtitle": "Follow the steps in order. We show you where to tap on every screen.",
    "setup.done": "{done} of {total} done",
    "setup.minutes": "About {n} min",
    "setup.start": "Start this step",
    "setup.watch": "Watch the video",
    "setup.guide": "Read the guide",
    "setup.hide": "Hide for now",
    "setup.resume": "Continue setup",
    "setup.resumeBody": "Your shop setup is not finished yet.",
    "setup.finished": "Done",
    "setup.telegram": "News and how-to videos on Telegram",
    "setup.help": "Stuck? Ask us in chat",
    "coach.next": "Next step",
    "coach.goThere": "Take me there",
    "coach.elsewhere": "This step is on another screen.",
    "tour.first-sale.1": "Tap any product to add it to the order.",
    "tour.first-sale.1b": "Choose the options, then press Add item.",
    "tour.first-sale.2": "Press Charge.",
    "tour.first-sale.3": "Check the amount, then press Complete sale.",
    "tour.add-product.1": "Press Add product.",
    "tour.add-product.2": "Type the product name.",
    "tour.add-product.3": "Type the selling price.",
    "tour.add-product.5": "Type how many you have. For drinks or food made to order, untick Track inventory instead.",
    "tour.add-product.4": "Press Add product to save it.",
    "tour.store-details.1": "Type your shop address. It prints on receipts.",
    "tour.store-details.2": "Check Service tax, then press Save changes. Use 0 if you do not charge tax.",
    "tour.add-tables.1": "Type a table name, such as T2.",
    "tour.add-tables.2": "Press Add table.",
    "tour.open-shift.1": "Press the Open shift button.",
    "tour.open-shift.2": "Count the cash in the drawer and type the amount.",
    "tour.open-shift.3": "Press Open shift.",
    "tour.payments.1": "Paste your ABA PayWay link.",
    "tour.payments.2": "Press Save link. We connect it, usually within 24 hours.",
    "tour.add-store.1": "Press Add store.",
    "tour.team.1": "Press Invite teammate.",
    "tour.team.2": "Type their email address.",
    "tour.team.3": "Choose a role, then press Send invitation.",
  },
  km: {
    "questions.badge": "សំណួរខ្លីៗ",
    "questions.title": "តើអ្នកប្រតិបត្តិហាងយ៉ាងដូចម្តេច?",
    "questions.subtitle": "សួរខ្លីៗពីរប្រយោគ ដើម្បីយើងណែនាំគម្រោងឲ្យសមស្រប។ អ្នកអាចកែប្រែពេលក្រោយបាន។",
    "questions.stores": "តើអ្នកនឹងបើកប៉ុន្មានហាង?",
    "questions.team": "តើនរណាលក់ជាមួយអ្នក?",
    "questions.optional": "តើអ្នកលក់អ្វីផ្សេងទៀត?",
    "questions.optionalTag": "ស្រេចចិត្ត",
    "questions.back": "ត្រឡប់ក្រោយ",
    "questions.continue": "បន្ត",
    "band.store.1": "ហាងតែមួយ",
    "band.store.2": "2 ហាង",
    "band.store.3-5": "3–5 ហាង",
    "band.store.6-10": "6–10 ហាង",
    "band.store.11+": "11 ហាង ឬច្រើនជាង",
    "band.team.1": "ខ្លួនខ្ញុំតែម្នាក់",
    "band.team.2-8": "2–8 នាក់",
    "band.team.9-40": "9–40 នាក់",
    "band.team.41+": "41 នាក់ ឬច្រើនជាង",
    "cap.unit_of_measure": "លក់តាមទម្ងន់ ឬបរិមាណ (kg, g, l, ml)",
    "cap.serials": "តាមដាន IMEI លេខសេរៀល ឬការធានា",
    "cap.batches": "តាមដានឡូ ឬកាលបរិច្ឆេទផុតកំណត់",
    "cap.tables": "បម្រើតុអង្គុយក្នុងហាង (ផែនការជាន់)",
    "coach.progress": "ការដំឡើងណែនាំ",
    "coach.showMe": "បង្ហាញខ្ញុំ",
    "coach.openRegister": "បើកគ្រឿងគិតលុយ",
    "coach.readGuide": "អានការណែនាំ",
    "coach.dismiss": "បិទការណែនាំដំឡើង",
    "coach.doneTitle": "រួចរាល់ទាំងអស់",
    "coach.doneBody": "ហាងរបស់អ្នករួចរាល់ ហើយការលក់ដំបូងបានសម្រេច។ អស្ចារ្យណាស់។",
    "coach.doneDismiss": "បិទ",
    "video.watch": "មើលវីដេអូ",
    "video.watchNote": "{time} គ្រាន់តែចុចចាក់",
    "video.try": "សាកល្បងដោយខ្លួនឯង",
    "video.tryNote": "អ្នកចុចប៊ូតុងដោយខ្លួនឯង។ មិនមែនការលក់ពិតទេ។",
    "video.step": "ចុចទី {n} ក្នុងចំណោម {total}",
    "video.tapHere": "ចុចទីនេះ",
    "video.type": "វាយ {value}",
    "video.miss": "មិនមែនទីនោះទេ។ សូមចុចប្រអប់ដែលភ្លឺ។",
    "video.show": "បង្ហាញខ្ញុំ",
    "video.stop": "ឈប់សាកល្បង",
    "video.done": "អ្នកធ្វើបានដោយខ្លួនឯង!",
    "video.doneBody": "ចុច {total} ដង លក់បានមួយ។ អ្នករួចរាល់សម្រាប់អតិថិជនពិតហើយ។",
    "video.again": "សាកម្តងទៀត",
    "video.failed": "មិនអាចផ្ទុកជំហានសាកល្បងបានទេ។ អ្នកនៅតែអាចមើលវីដេអូបាន។",
    "setup.title": "តោះរៀបចំហាងរបស់អ្នក",
    "setup.subtitle": "សូមធ្វើតាមលំដាប់។ យើងនឹងបង្ហាញកន្លែងដែលត្រូវចុចនៅគ្រប់អេក្រង់។",
    "setup.done": "រួចរាល់ {done} ក្នុងចំណោម {total}",
    "setup.minutes": "ប្រហែល {n} នាទី",
    "setup.start": "ចាប់ផ្តើមជំហាននេះ",
    "setup.watch": "មើលវីដេអូ",
    "setup.guide": "អានការណែនាំ",
    "setup.hide": "លាក់សិន",
    "setup.resume": "បន្តការរៀបចំ",
    "setup.resumeBody": "ការរៀបចំហាងរបស់អ្នកមិនទាន់រួចរាល់ទេ។",
    "setup.finished": "រួចរាល់",
    "setup.telegram": "ព័ត៌មាន និងវីដេអូណែនាំតាម Telegram",
    "setup.help": "មានបញ្ហា? សួរយើងតាមការជជែក",
    "coach.next": "ជំហានបន្ទាប់",
    "coach.goThere": "នាំខ្ញុំទៅ",
    "coach.elsewhere": "ជំហាននេះនៅអេក្រង់ផ្សេង។",
    "tour.first-sale.1": "ចុចលើទំនិញណាមួយ ដើម្បីបន្ថែមទៅការបញ្ជាទិញ។",
    "tour.first-sale.1b": "ជ្រើសរើសជម្រើស រួចចុច Add item។",
    "tour.first-sale.2": "ចុច Charge ដើម្បីគិតលុយ។",
    "tour.first-sale.3": "ពិនិត្យចំនួនទឹកប្រាក់ រួចចុច Complete sale។",
    "tour.add-product.1": "ចុច Add product។",
    "tour.add-product.2": "វាយឈ្មោះទំនិញ។",
    "tour.add-product.3": "វាយតម្លៃលក់។",
    "tour.add-product.5": "វាយចំនួនដែលមាន។ សម្រាប់ភេសជ្ជៈ ឬម្ហូបធ្វើតាមការកម្ម៉ង់ សូមដោះធីក Track inventory ជំនួសវិញ។",
    "tour.add-product.4": "ចុច Add product ដើម្បីរក្សាទុក។",
    "tour.store-details.1": "វាយអាសយដ្ឋានហាង។ វានឹងបង្ហាញលើវិក្កយបត្រ។",
    "tour.store-details.2": "ពិនិត្យ Service tax រួចចុច Save changes។ វាយ 0 ប្រសិនបើអ្នកមិនយកពន្ធ។",
    "tour.add-tables.1": "វាយឈ្មោះតុ ឧទាហរណ៍ T2។",
    "tour.add-tables.2": "ចុច Add table។",
    "tour.open-shift.1": "ចុចប៊ូតុង Open shift។",
    "tour.open-shift.2": "រាប់សាច់ប្រាក់ក្នុងថត រួចវាយចំនួន។",
    "tour.open-shift.3": "ចុច Open shift។",
    "tour.payments.1": "បិទភ្ជាប់តំណ ABA PayWay របស់អ្នក។",
    "tour.payments.2": "ចុច Save link។ យើងនឹងភ្ជាប់ឲ្យ ជាធម្មតាក្នុងរយៈពេល 24 ម៉ោង។",
    "tour.add-store.1": "ចុច Add store។",
    "tour.team.1": "ចុច Invite teammate។",
    "tour.team.2": "វាយអ៊ីមែលរបស់គេ។",
    "tour.team.3": "ជ្រើសរើសតួនាទី រួចចុច Send invitation។",
    "step.store-details.title": "បំពេញព័ត៌មានហាង",
    "step.store-details.description": "អាសយដ្ឋាន និងពន្ធ ដែលបង្ហាញលើវិក្កយបត្រ។",
    "step.add-tables.title": "រៀបចំតុ",
    "step.add-tables.description": "ដាក់ឈ្មោះជាន់ និងតុ ដើម្បីទទួលការបញ្ជាទិញក្នុងហាង។",
    "step.first-sale.title": "លក់ដំបូងរបស់អ្នក",
    "step.first-sale.description": "សាកល្បងគ្រឿងគិតលុយជាមួយទំនិញគំរូ — ចំណាយពេលប្រហែល ៣០ វិនាទី។",
    "step.add-product.title.menu": "បន្ថែមមុខម្ហូបរបស់អ្នក",
    "step.add-product.title.mart": "បន្ថែមទំនិញជាមួយបាកូដ",
    "step.add-product.title.electronics": "បន្ថែមទំនិញជាមួយលេខសេរៀល",
    "step.add-product.title.shop": "បន្ថែមទំនិញដំបូងរបស់អ្នក",
    "step.add-product.description": "បន្ថែមទំនិញផ្ទាល់ខ្លួនរបស់អ្នកជំនួសទំនិញគំរូ។",
    "step.open-shift.title": "បើកវេនគិតលុយ",
    "step.open-shift.description": "ចាប់ផ្តើមវេនគិតលុយ ដើម្បីតាមដានសាច់ប្រាក់បានត្រឹមត្រូវ។",
    "step.payments.title": "រៀបចំការទូទាត់ KHQR",
    "step.payments.description": "បន្ថែមតំណទូទាត់ដើម្បីទទួលការទូទាត់តាម QR។",
    "step.add-store.title": "បន្ថែមហាងទីពីរ",
    "step.add-store.description": "ដំណើរការសាខាផ្សេងទៀតពីកន្លែងតែមួយ។",
    "step.team.title": "អញ្ជើញសមាជិកក្រុម",
    "step.team.description": "ផ្តល់សិទ្ធិឱ្យមិត្តរួមការងារជាម្ចាស់ អ្នកគ្រប់គ្រង ឬអ្នកគិតលុយ។",
  },
};

export function getStoredLanguage(fallback = "en") {
  try {
    const value = localStorage.getItem("chmaba.support.lang");
    return SUPPORTED_LANGUAGES.includes(value) ? value : fallback;
  } catch {
    return fallback;
  }
}

export function setStoredLanguage(value) {
  if (!SUPPORTED_LANGUAGES.includes(value)) return;
  try {
    localStorage.setItem("chmaba.support.lang", value);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
}

export function translate(key, language = "en", values = {}) {
  const table = STRINGS[language] || STRINGS.en;
  const text = table[key] ?? STRINGS.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in values ? String(values[name]) : match));
}

// The add-product step's title depends on the business type, which the backend
// already encodes in _FIRST_STEP_TITLES; mirror that grouping for translation.
const ADD_PRODUCT_TITLE_BY_VERTICAL = {
  coffee: "menu",
  restaurant: "menu",
  mart: "mart",
  electronics: "electronics",
  shop: "shop",
  general: "shop",
};

// Localized text for a setup-journey step, keyed by the step's stable id.
// Falls back to the step's own (English) title/description from the API when
// there is no translation, so an unknown or newly added step never renders blank.
export function stepText(step, language = "en", vertical = "general") {
  const fallback = { title: step?.title, description: step?.description };
  if (!step?.id) return fallback;
  const titleKey = step.id === "add-product"
    ? `step.add-product.title.${ADD_PRODUCT_TITLE_BY_VERTICAL[vertical] || "shop"}`
    : `step.${step.id}.title`;
  const descriptionKey = `step.${step.id}.description`;
  const title = translate(titleKey, language);
  const description = translate(descriptionKey, language);
  return {
    title: title === titleKey ? fallback.title : title,
    description: description === descriptionKey ? fallback.description : description,
  };
}
