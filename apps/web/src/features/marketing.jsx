import { TELEGRAM_CHANNEL_URL } from "../lib/telegram";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, BarChart3, Boxes, Building2, Check, CircleHelp, Coffee, LayoutDashboard, Mail, Package, ScanLine, ShieldCheck, ShoppingCart, Smartphone, Star, Store, TrendingUp, UserRound, UtensilsCrossed } from "lucide-react";
import { Button, Logo, money, ProductMark, ThemeToggle } from "../components/ui";
import { api } from "../api";
import { storefrontDirectoryUrl } from "../lib/storefront";
import { ChmabaFooter, ChmabaHeader } from "../../../../packages/ui/chrome.jsx";

const INITIAL_PRODUCTS = [  { id: 1, name: "Iced Latte", category: "Coffee", price: 4.5, stock: 42, sku: "COF-001", status: "In stock", color: "#d7c0a2", letter: "IL" },  { id: 2, name: "Matcha Cloud", category: "Tea", price: 5.25, stock: 18, sku: "TEA-004", status: "In stock", color: "#b9d7a2", letter: "MC" },  { id: 3, name: "Butter Croissant", category: "Bakery", price: 3.2, stock: 7, sku: "BAK-002", status: "Low stock", color: "#f0c986", letter: "BC" },  { id: 4, name: "Yuzu Sparkler", category: "Cold drinks", price: 4.75, stock: 26, sku: "COL-011", status: "In stock", color: "#f2c1a3", letter: "YS" },  { id: 5, name: "House Americano", category: "Coffee", price: 3.5, stock: 64, sku: "COF-002", status: "In stock", color: "#b79a83", letter: "HA" },  { id: 6, name: "Chocolate Cookie", category: "Bakery", price: 2.4, stock: 4, sku: "BAK-008", status: "Low stock", color: "#c99e83", letter: "CC" },  { id: 7, name: "Strawberry Fizz", category: "Cold drinks", price: 4.25, stock: 31, sku: "COL-006", status: "In stock", color: "#e9aab6", letter: "SF" },  { id: 8, name: "Earl Grey", category: "Tea", price: 3.75, stock: 22, sku: "TEA-001", status: "In stock", color: "#b3b6d9", letter: "EG" },  { id: 9, name: "Cinnamon Roll", category: "Bakery", price: 3.8, stock: 12, sku: "BAK-004", status: "In stock", color: "#d6a16f", letter: "CR" },  { id: 10, name: "Vanilla Cold Brew", category: "Coffee", price: 5.1, stock: 16, sku: "COF-014", status: "In stock", color: "#a9c7bf", letter: "VC" },];

const MARKET_NAV = [  { id: "product", label: "Product" },  { id: "how", label: "How it works" },  { id: "businesses", label: "Who it's for" },  { id: "plans", label: "Plans" },  { id: "stories", label: "Customers" },];

// Thin wrapper over the shared chrome: it supplies everything specific to this
// site - where the nav anchors point, where the directory is, that signing in opens
// a modal rather than navigating, and the theme toggle - so the markup itself lives
// in packages/ui and the storefront renders the same header.
function scrollTopOnHome(event) { if (window.location.pathname === "/") { event.preventDefault(); window.scrollTo({ top: 0, behavior: "smooth" }); } }

function MarketingHeader({ onSignIn, onSignUp, onSection }) { const storesUrl = storefrontDirectoryUrl(); const nav = [...MARKET_NAV.map(({ id, label }) => ({ id, label, href: `/#${id}` })), { label: "Guides", href: "/guides" }, ...(storesUrl ? [{ label: "Stores", href: storesUrl, external: true }] : [])]; return <ChmabaHeader homeHref="/" onHomeClick={scrollTopOnHome} nav={nav} onNavClick={(event, item) => { if (item.id) onSection?.(event, item.id); }} actions={<ThemeToggle />} signIn={{ label: "Sign in", onClick: onSignIn }} cta={{ label: "Start free", onClick: onSignUp }} />;}

function SiteFooter({ onOpenLegal }) {  const storesUrl = storefrontDirectoryUrl();  const links = [...(storesUrl ? [{ label: "Stores", href: storesUrl, external: true, strong: true }] : []), { label: "Guides", href: "/guides" }, { label: "Telegram", href: TELEGRAM_CHANNEL_URL, external: true }, ...[{ label: "Privacy", path: "/privacy" }, { label: "Terms", path: "/terms" }, { label: "Contact", path: "/contact" }, { label: "Refund policy", path: "/refund-policy" }].map(({ label, path }) => ({ label, href: path, onClick: (event) => { if (onOpenLegal) { event.preventDefault(); onOpenLegal(path); } } }))];  return <ChmabaFooter homeHref="/" onHomeClick={scrollTopOnHome} links={links} />;}

function MarketingHero({ badge, title, lead }) {  return (    <div className="mx-auto max-w-[820px] text-center">      <p className="text-xs font-bold uppercase tracking-[.16em] text-[#6957f5]">{badge}</p>      <h1 className="mt-4 text-4xl font-extrabold tracking-[-.055em] text-[#17181c] dark:text-[#e4e4e8] sm:text-5xl">{title}</h1>      {lead && <p className="mx-auto mt-4 max-w-[560px] text-sm leading-6 text-[#747580] dark:text-[#9c9ca6]">{lead}</p>}    </div>  );}

function LegalSection({ heading, body }) {  return (    <section className="rounded-2xl border border-[#e9e9ef] bg-white p-6 sm:p-8 dark:border-[#2a2b30]">      <h2 className="text-base font-extrabold tracking-[-.02em] text-[#202128] dark:text-[#e4e4e8]">{heading}</h2>      {body.map((paragraph, index) => <p key={index} className="mt-3 text-sm leading-6 text-[#6c6d77] dark:text-[#a5a5ae]">{paragraph}</p>)}    </section>  );}

const PRIVACY_SECTIONS = [  { heading: "1. Who we are", body: ["Chmaba is an all-in-one point-of-sale and store management platform for small businesses, provided by Chmaba Technologies. This website is published at chmaba.com, and these references to “Chmaba”, “we”, “our” and “us” mean Chmaba Technologies."] },  { heading: "2. Information we collect", body: ["When you create an account we collect your name, email address and password, plus the company and store details you add to your workspace.", "To run your business on Chmaba we store the operational data you enter — products, prices, stock, sales, orders, customers, suppliers and reports. This data belongs to you and is processed only to provide the service.", "Banking and QR payments (for example via ChmabaPay / Bakong KHQR) are handled directly by those payment providers under their own privacy policies."] },  { heading: "3. How we use your information", body: ["We use your information to operate and improve Chmaba: to authenticate you, display your workspace, send service and billing messages, keep the platform secure, and provide support when you contact us.", "With your consent we may send occasional product updates. You can opt out at any time.", "We never sell your personal data or your business data."] },  { heading: "4. Sharing and processors", body: ["We share data only with the trusted processors needed to run the service, such as cloud hosting and infrastructure providers, email delivery services, and payment providers you choose (for example ChmabaPay).", "Payment transactions are governed by the provider you are redirected to. Please review their privacy terms before paying.", "Where required by law, we may disclose information to regulators or law enforcement.", "We use Cloudflare Turnstile on our sign-up and sign-in forms to distinguish people from automated bots. Cloudflare processes that verification under its Turnstile Privacy Addendum."] },  { heading: "5. Data retention and security", body: ["We keep your data for as long as your workspace is active, and for a reasonable period afterwards to honour legal and tax obligations.", "We use encryption in transit, strong access controls and regular backups to protect your data. No method of transmission or storage is completely secure, but we work hard to keep your information safe."] },  { heading: "6. Your rights and controls", body: ["You can view, correct or export most of your data directly from your workspace at any time.", "To request account deletion, a full export, or to exercise any privacy right, email privacy@chmaba.com and we will respond within a reasonable time.", "You can delete your workspace from Settings, which removes your business data from the live service."] },  { heading: "7. Cookies and local storage", body: ["Chmaba uses local storage to remember your theme preference and signed-in session on this device.", "We do not use advertising cookies or cross-site tracking cookies on chmaba.com."] },  { heading: "8. Children", body: ["Chmaba is intended for business use by adults. We do not knowingly collect personal information from children under 16."] },  { heading: "9. Changes to this policy", body: ["We may update this Privacy Policy from time to time. We will post the updated version on this page with a new “last updated” date, and notify you by email if the changes are significant."] },];

const TERMS_SECTIONS = [  { heading: "1. Agreement", body: ["These Terms of Service (“Terms”) govern your access to and use of the Chmaba platform available at chmaba.com and its subdomains. By creating an account you agree to these Terms."] },  { heading: "2. The service", body: ["Chmaba is a point-of-sale and store management platform offering POS, orders, customers, products, inventory, suppliers, purchasing, reporting, team access and billing features. The specific features available depend on the plan you are on.", "We may change, add or retire features over time, and will give reasonable notice for changes that materially reduce the service you are paying for."] },  { heading: "3. Accounts", body: ["You must provide accurate account information and keep your login secure. You are responsible for activity under your account and for the access you grant to your team members.", "You must be at least 16 years old and, if you are acting for a business, authorised to bind that business to these Terms."] },  { heading: "4. Plans, billing and payments", body: ["Chmaba offers a free plan plus paid Starter and Pro plans billed monthly, semi-annually or annually. Prices are shown on our pricing page and may change with notice before renewal. All fees are paid in advance.", "Payments are processed securely by ChmabaPay (including Bakong KHQR). Plans are prepaid: each period is paid in advance and renewals are manual - we email reminders before a period ends.", "You can downgrade or cancel at any time from Billing & plans in your workspace. Changes take effect at the end of the current period, which you keep full access to until then. Plan payments are non-refundable unless covered by our Refund Policy, and QR (KHQR) payments cannot be reversed — see chmaba.com/refund-policy.", "Store-sale payments are collected directly by you through the payment providers you choose (for example your own ABA, Bakong or ChmabaPay account). Chmaba is not a payment service provider and never receives, holds or settles your sale proceeds."] },  { heading: "5. Acceptable use", body: ["You agree not to misuse the service: no unlawful activity, no attempts to disrupt or probe the platform, no reselling the service, and no storing content that breaches the rights of others or applicable law.", "Transaction limits per plan exist to keep the platform fair and reliable. If you exceed your plan’s limits, we may ask you to upgrade."] },  { heading: "6. Your data", body: ["You keep all rights to the business data you enter into Chmaba. We only use it to provide the service to you.", "You are responsible for ensuring you have the right to process any customer or third-party data you store in your workspace, and for complying with applicable data protection law."] },  { heading: "7. Intellectual property", body: ["The Chmaba software, branding and content on this site are owned by Chmaba Technologies and protected by intellectual property laws. We grant you a limited, non-exclusive, non-transferable right to use the service during your subscription."] },  { heading: "8. Disclaimers and limitation of liability", body: ["The service is provided “as is” and “as available”. To the maximum extent permitted by law, we disclaim all warranties, express or implied, including merchantability and fitness for a particular purpose.", "We are not liable for indirect, incidental or consequential damages, or for loss of profits, data or goodwill, arising from your use of Chmaba. Our total liability is limited to the amounts you paid us in the twelve months before the claim.", "You are responsible for reconciling your own sales, tax and accounting records."] },  { heading: "9. Termination", body: ["You may stop using Chmaba and close your account at any time. We may suspend or terminate access if you breach these Terms, if payment is not received, or as required by law.", "On termination you may export your data until your access ends. Clauses that by their nature should survive — including data, intellectual property, disclaimers and liability limits — continue to apply."] },  { heading: "10. Changes to these Terms", body: ["We may update these Terms from time to time. Continued use of Chmaba after changes are posted means you accept the updated Terms. If you do not agree, you should stop using the service."] },  { heading: "11. Contact", body: ["Questions about these Terms can be sent to legal@chmaba.com or Chmaba Technologies, chmaba.com."] },];

const REFUND_SECTIONS = [  { heading: "1. Who this policy applies to", body: ["This Refund Policy covers paid Chmaba plans (Starter and Pro) purchased through the platform.", "It does not apply to QR (KHQR / Bakong) payments, which are one-time bank transfers and cannot be reversed."] },  { heading: "2. Plan payments are prepaid", body: ["Paid plans are billed in advance for the period you choose (monthly, semi-annual or annual). All fees are paid up front and are non-refundable, except where required by applicable consumer law.", "Downgrading or cancelling a plan does not create a refund. Your plan stays fully usable until the end of the period you paid for; see the Terms of Service."] },  { heading: "3. What is not refundable", body: ["QR (KHQR) payments cannot be refunded because they are instant bank transfers that cannot be reversed. Please check the amount carefully before you scan.", "Plan time you have already used is not refunded on a pro-rata basis.", "Fees for a period you have already been given access to are not refunded."] },  { heading: "4. If something goes wrong", body: ["If you believe you were charged in error, contact us at support@chmaba.com and we will investigate and correct any genuine mistake, including issuing a refund where one is due.", "Where a refund is approved it is returned to the original payment method in the same currency where possible. Allow 5-10 business days for the money to appear on your statement."] },  { heading: "5. Chargebacks and disputes", body: ["If you believe a charge is incorrect, contact us first at support@chmaba.com and we will sort it out before you raise it with your bank.", "We may suspend a workspace while a payment dispute is being investigated."] },  { heading: "6. Your legal rights", body: ["Nothing in this policy reduces any rights you have under consumer law where those rights cannot be excluded. Where the law gives you a longer period or a different remedy, it applies instead of this policy."] },  { heading: "7. How to request a review", body: ["Email support@chmaba.com from the address on your Chmaba account. Let us know which workspace and which payment you want reviewed, and when you paid.", "QR (KHQR) payments cannot be reversed - see section 3.", "If support cannot resolve a billing question, email legal@chmaba.com."] }]; function MarketingPage({ page, onSignIn, onSignUp, onSection, onOpenLegal }) {  const meta = {    privacy: { badge: "Legal", title: "Privacy Policy", lead: "How Chmaba collects, uses and protects your information when you use chmaba.com." },    terms: { badge: "Legal", title: "Terms of Service", lead: "The rules that govern your use of Chmaba and chmaba.com." },    contact: { badge: "Get in touch", title: "Contact Chmaba", lead: "Questions, feedback or a hand getting set up — we are here to help." },    "refund-policy": { badge: "Legal", title: "Refund Policy", lead: "How refunds work for Chmaba plan purchases and payments." },  }[page] || { badge: "Legal", title: page, lead: "" };  const lastUpdated = page === "terms" ? "Last updated: 12 June 2024" : page === "contact" ? "" : page === "refund-policy" ? "Last updated: 9 September 2026" : "Last updated: 12 June 2024";  return (    <div className="min-h-screen overflow-x-clip bg-[#fafafd] text-[#17181c]">      <MarketingHeader onSignIn={onSignIn} onSignUp={onSignUp} onSection={onSection} />      <main className="mx-auto w-full max-w-[1240px] px-5 pb-16 pt-12 sm:pt-16 lg:px-8">        <MarketingHero badge={meta.badge} title={meta.title} lead={meta.lead} />        <div className="mt-10 flex justify-center">          <div className="inline-flex items-center gap-2 rounded-full border border-[#e4e4eb] bg-white px-3 py-1 text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d] dark:border-[#2a2b30]"><span className="h-1.5 w-1.5 rounded-full bg-[#b1e86c]" />chmaba.com</div>        </div>        {page === "contact" ? <ContactChannels onOpenLegal={onOpenLegal} /> : <div className="mt-10 space-y-4">{(page === "privacy" ? PRIVACY_SECTIONS : page === "refund-policy" ? REFUND_SECTIONS : TERMS_SECTIONS).map((section) => <LegalSection key={section.heading} heading={section.heading} body={section.body} />)}<p className="pt-2 text-center text-[10px] text-[#999aa4]">{lastUpdated}</p></div>}      </main>      <SiteFooter onOpenLegal={onOpenLegal} />    </div>  );}

// Shown only while the sales bot is switched on in the admin panel.
function TelegramContact() {
  const [username, setUsername] = useState(null);
  useEffect(() => { api.publicSalesBot().then((bot) => setUsername(bot?.username || null)).catch(() => {}); }, []);
  if (!username) return null;
  return (
    <a href={`https://t.me/${username}?start=website`} target="_blank" rel="noopener noreferrer" className="mb-4 flex flex-col gap-4 rounded-2xl bg-[#6957f5] p-6 text-white transition hover:bg-[#5845e7] sm:flex-row sm:items-center sm:justify-between">
      <span>
        <span className="block text-base font-extrabold">Ask us on Telegram · សួរយើងតាម Telegram</span>
        <span className="mt-1.5 block text-sm leading-6">Our assistant answers in Khmer and English, day and night.</span>
      </span>
      <span className="inline-flex h-11 shrink-0 items-center justify-center rounded-xl bg-white px-5 text-sm font-bold text-[#4a3bd8] dark:bg-[#ffffff]">Open Telegram</span>
    </a>
  );
}

function ContactChannels({ onOpenLegal }) {  const channels = [    { icon: Mail, title: "General enquiries", email: "hello@chmaba.com", note: "New to Chmaba? Ask us anything about the platform, pricing or getting started." },    { icon: UserRound, title: "Sales", email: "sales@chmaba.com", note: "Interested in Starter or Pro for a team? Tell us about your store and we will point you the right way." },    { icon: CircleHelp, title: "Support", email: "support@chmaba.com", note: "Already using Chmaba? Our team replies to support requests during business hours." },    { icon: ShieldCheck, title: "Privacy & legal", email: "legal@chmaba.com", note: "For privacy requests, data export or deletion, and legal questions." },  ];  return (    <div className="mx-auto mt-10 max-w-[820px]">      <TelegramContact /><div className="grid gap-4 sm:grid-cols-2">        {channels.map(({ icon: Icon, title, email, note }) => (          <div key={email} className="flex flex-col rounded-2xl border border-[#e9e9ef] bg-white p-6 dark:border-[#2a2b30]">            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5] dark:bg-[#2b2850]"><Icon size={18} /></div>            <p className="mt-5 text-sm font-extrabold">{title}</p>            <p className="mt-2 flex-1 text-xs leading-5 text-[#898a95] dark:text-[#9c9ca6]">{note}</p>            <a href={`mailto:${email}`} className="mt-4 text-sm font-bold text-[#6957f5] hover:underline">{email}</a>          </div>        ))}      </div>      <div className="mt-8 rounded-2xl border border-[#e9e9ef] bg-white p-6 text-center sm:p-8 dark:border-[#2a2b30]">        <Building2 size={20} className="mx-auto text-[#a1a2ab]" />        <p className="mt-4 text-sm font-extrabold">Chmaba Technologies</p>        <p className="mt-2 text-xs leading-6 text-[#898a95] dark:text-[#9c9ca6]">Operations across Southeast Asia, with the platform available worldwide.<br />General and press enquiries: hello@chmaba.com</p>        <div className="mt-5 flex justify-center gap-6 text-xs font-semibold"><button type="button" onClick={(event) => { event.preventDefault(); onOpenLegal("/privacy"); }} className="text-[#6957f5] hover:underline">Privacy</button><button type="button" onClick={(event) => { event.preventDefault(); onOpenLegal("/terms"); }} className="text-[#6957f5] hover:underline">Terms</button></div>      </div>    </div>  );}

const BUSINESS_TYPES_SERVED = [
  { icon: Coffee, name: "Café / coffee shop", tag: "Sizes, milk, add-ons, recipes", points: ["Variants for size, milk and pack", "Modifiers & add-ons with price deltas", "Recipe-based stock depletion (ingredients deduct automatically)", "Combos & meal deals, including choose-your-own sets", "Rich held tickets — park a drink, resume it later", "Customer display & branded receipts"] },
  { icon: UtensilsCrossed, name: "Restaurant / food service", tag: "Floor, kitchen, tickets, online", points: ["Dining areas, tables and a live Floor map", "Kitchen display with served tracking", "Split, merge and transfer open tickets", "Seat & course routing with fire-by-course", "Order types: dine-in, takeaway, delivery", "Online ordering & QR-at-table, payable by KHQR"] },
  { icon: ShoppingCart, name: "Mart / grocery", tag: "Weighed goods, barcodes, expiry", points: ["Scan barcodes and track brands", "Sell by weight or volume (kg / g / l / ml) at the till", "Variants for pack sizes", "Batches & expiry with earliest-expiry-first", "Expiry alerts before stock quietly goes off", "Suppliers, purchase orders and reorder points"] },
  { icon: Smartphone, name: "Electronics store", tag: "Serials, warranty, trade-in", points: ["Track every unit by serial / IMEI", "Supplier and customer warranty per device", "Condition grading and a condition report", "Service tickets per unit", "Trade-in / buyback as sale credit", "Variants, brand and barcode scanning"] },
  { icon: Store, name: "General retail shop", tag: "The dependable core POS", points: ["Fast selling with barcode & SKU search", "Variants for size, colour and pack", "Cash, KHQR and mixed tenders", "Discounts, tips and flexible tax", "Refunds, held orders and shifts", "Customers, loyalty points and receipts"] },
  { icon: Boxes, name: "Other / general", tag: "Start simple, add packs anytime", points: ["The full core POS, nothing you don't need", "Turn on variants, barcodes, serials, batches, tables or modifiers later", "One store or many, one owner or a whole team", "Multi-currency & exchange rates", "Reports, roles and approvals", "AI help assistant and support built in"] },
];

function WhoWeServe({ onSignUp }) {
  return (
    <section id="businesses" className="border-t border-[#eaeaef] bg-[#fafafd] px-5 py-20 lg:px-8 lg:py-24 dark:border-[#2a2b30] dark:bg-[#141519]">
      <div className="mx-auto max-w-[1240px]">
        <div className="max-w-[660px]">
          <p className="text-xs font-bold uppercase tracking-[.16em] text-[#6957f5]">Who it's for</p>
          <h2 className="mt-4 text-4xl font-extrabold leading-tight tracking-[-.055em] text-[#191a1f] dark:text-[#e4e4e8] sm:text-5xl">One POS. Every kind of store.<br />Ready on day one.</h2>
          <p className="mt-5 text-base leading-7 text-[#747580] dark:text-[#9c9ca6]">Chmaba ships real, working workflows for the business you actually run — sell by weight, run a kitchen, track IMEI and warranties, or just ring up sales fast. Pick your type and the right feature packs arrive switched on.</p>
        </div>
        <div className="mt-12 grid gap-5 md:grid-cols-2 xl:grid-cols-3">
          {BUSINESS_TYPES_SERVED.map(({ icon: Icon, name, tag, points }) => (
            <div key={name} className="flex flex-col rounded-2xl border border-[#e9e9ef] bg-white p-6 dark:border-[#2a2b30] dark:bg-[#1a1b20]">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5] dark:bg-[#2b2850]"><Icon size={19} /></div>
              <p className="mt-5 text-lg font-extrabold tracking-[-.02em] text-[#191a1f] dark:text-[#e4e4e8]">{name}</p>
              <p className="mt-1 text-xs font-semibold text-[#92939d]">{tag}</p>
              <ul className="mt-5 flex-1 space-y-2">
                {points.map((point) => <li key={point} className="flex items-start gap-2 text-[13px] leading-5 text-[#565762] dark:text-[#a9aab3]"><span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded bg-[#eef7e8] text-[10px] font-bold text-[#5c9c39]">✓</span>{point}</li>)}
              </ul>
              <p className="mt-5 inline-flex items-center gap-2 text-[11px] font-extrabold text-[#3f6b28]"><span className="rounded-full bg-[#eef7e8] px-2 py-0.5">Ready</span> real workflows today</p>
            </div>
          ))}
        </div>
        <div className="mt-8 flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-[#17181c] px-6 py-6 text-white sm:px-8">
          <div className="max-w-[720px]"><p className="text-lg font-extrabold tracking-[-.03em]">Six trades, one dependable platform.</p><p className="mt-1 text-sm text-[#a9aab2]">Set up your store in minutes — free, no payment details needed. Table reservations, delivery dispatch and offline mode are ready today; hardware scale integration is on the roadmap.</p></div>
          <Button onClick={onSignUp}>Open your workspace</Button>
        </div>
      </div>
    </section>
  );
}

// A real merchant, so the page shows their shop and their face. Both images are
// optional and each degrades on its own: a missing photo falls back to the store
// logo, a missing logo to a small AI Store tile. Nothing renders broken.
function MerchantAvatar({ photo, logo, label }) {
  const [photoFailed, setPhotoFailed] = useState(!photo);
  const [logoFailed, setLogoFailed] = useState(!logo);
  if (!photoFailed) {
    return (
      <span className="relative shrink-0">
        <img src={photo} alt={label} className="h-11 w-11 rounded-full object-cover" onError={() => setPhotoFailed(true)} />
        {!logoFailed && <img src={logo} alt="" aria-hidden="true" className="absolute -bottom-1 -right-1 h-[18px] w-[18px] rounded-[5px] object-cover ring-2 ring-white" onError={() => setLogoFailed(true)} />}
      </span>
    );
  }
  if (!logoFailed) {
    return <img src={logo} alt={label} className="h-11 w-11 shrink-0 rounded-xl object-cover" onError={() => setLogoFailed(true)} />;
  }
  return (
    <span className="flex h-11 w-11 shrink-0 flex-col items-center justify-center rounded-xl bg-[#0a72b9] font-extrabold leading-none text-white" aria-hidden="true">
      <span className="text-[17px]">ai</span>
      <span className="mt-[2px] text-[6px] uppercase tracking-[.14em]">store</span>
    </span>
  );
}

function LandingPage({ onSignIn, onSignUp, onDemo, onSection, onOpenLegal }) {
  const landingProducts = INITIAL_PRODUCTS.slice(0, 4);
  const BILLING_CYCLES = [
    { key: "monthly", label: "Monthly", multiplier: 1, discount: 0, badge: null, billedLabel: "billed monthly" },
    { key: "semi_annual", label: "Semi-annual", multiplier: 6, discount: 0.15, badge: "Save 15%", billedLabel: "billed every 6 months" },
    { key: "annual", label: "Annual", multiplier: 12, discount: 0.2, badge: "Save 20%", billedLabel: "billed annually" },
  ];
  const [billingCycle, setBillingCycle] = useState("monthly");
  const [plans, setPlans] = useState([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansError, setPlansError] = useState("");
  const [stats, setStats] = useState(null);
  const [catalog, setCatalog] = useState([]);
  useEffect(() => {
    let active = true;
    api.plans().then((rows) => { if (active) setPlans(rows || []); }).catch((err) => { if (active) setPlansError(err.message || "Could not load plans"); }).finally(() => { if (active) setPlansLoading(false); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    // The canonical capability catalog, so the comparison table labels every row
    // exactly as the API gates it.
    let active = true;
    api.planFeatures().then((rows) => { if (active) setCatalog(Array.isArray(rows) ? rows : []); }).catch(() => {});
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    api.publicStats().then((data) => { if (active) setStats(data); }).catch(() => {});
    return () => { active = false; };
  }, []);
  const activeMeta = BILLING_CYCLES.find((item) => item.key === billingCycle) || BILLING_CYCLES[0];
  const moneyUsd = (value) => `$${value.toFixed(2)}`;
  const planIsFree = (plan) => Number(plan?.monthly_price || 0) <= 0;
  const planPerMonth = (plan) => (Number(plan?.monthly_price) || 0) * (1 - activeMeta.discount);
  const planPriceLabel = (plan) => planIsFree(plan) ? "$0" : moneyUsd(planPerMonth(plan));
  const planTotal = (plan) => planIsFree(plan) ? null : (planPerMonth(plan) * activeMeta.multiplier).toFixed(2);
  const planFeatures = (plan) => plan?.marketing_features || [];
  const featuredPlanCode = plans.some((plan) => plan.code === "starter") ? "starter" : (plans.find((plan) => Number(plan.monthly_price) > 0) || plans[0])?.code;
  const formatCount = (value) => new Intl.NumberFormat("en-US").format(Number(value) || 0);
  const statItems = [
    { key: "stores", icon: Store, value: stats ? `${formatCount(stats.active_stores)}+` : "—", label: "Active stores" },
    { key: "sales", icon: ShoppingCart, value: stats ? formatCount(stats.completed_sales) : "—", label: "Sales recorded" },
    { key: "value", icon: TrendingUp, value: stats ? money(Number(stats.value_processed), stats.currency_code) : "—", label: "Value processed" },
    { key: "products", icon: Package, value: stats ? formatCount(stats.active_products) : "—", label: "Active products" },
  ];
  return (    <div className="min-h-screen overflow-x-clip bg-[#fafafd] text-[#17181c]">      <MarketingHeader onSignIn={onSignIn} onSignUp={onSignUp} onSection={onSection} />      <main>        <section className="relative mx-auto grid max-w-[1240px] items-center gap-10 px-5 pb-16 pt-14 lg:grid-cols-[.84fr_1.16fr] lg:px-8 lg:pb-28 lg:pt-20">          <div className="relative z-10 animate-fade-up">            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-[#dfdff0] bg-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-[.12em] text-[#6658df] shadow-sm"><span className="h-1.5 w-1.5 rounded-full bg-[#b1e86c]" /> Built for busy counters</div>            <h1 className="max-w-[570px] text-[52px] font-extrabold leading-[1.02] tracking-[-.065em] text-[#17181c] sm:text-[68px]">Your store,<br /><span className="text-[#6957f5]">in a better flow.</span></h1>            <p className="mt-6 max-w-[470px] text-[16px] leading-7 text-[#747580]">Chmaba brings sales, stock, and your whole team into one calm workspace. Record sales in seconds. Understand your business tomorrow.</p>            <div className="mt-8 flex flex-wrap items-center gap-3">              <Button size="lg" onClick={onSignUp}>Create your workspace <ArrowRight size={16} /></Button>              <Button size="lg" variant="outline" onClick={onDemo}>See live demo <ArrowUpRight size={16} /></Button>            </div>            <div className="mt-8 flex items-center gap-4 text-xs text-[#898a94]"><div className="flex -space-x-2">{["#f2c1a3", "#b9d7a2", "#b3b6d9", "#d7c0a2"].map((color, index) => <span key={color} className="flex h-7 w-7 items-center justify-center rounded-full border-2 border-[#fafafd] text-[9px] font-bold text-[#44424a]" style={{ backgroundColor: color }}>{["ML", "AK", "SD", "RN"][index]}</span>)}</div><span>{stats ? <><strong className="font-bold text-[#44454f]">{formatCount(stats.active_stores)}+</strong> independent stores run on Chmaba</> : "Independent stores run on Chmaba"}</span></div>          </div>          <div className="relative animate-fade-up [animation-delay:120ms]">            <div className="absolute -right-10 -top-12 h-60 w-60 rounded-full bg-[#c4f27c]/30 blur-3xl" />            <div className="absolute -bottom-16 left-0 h-52 w-52 rounded-full bg-[#ada3ff]/20 blur-3xl" />            <div className="relative overflow-hidden rounded-[24px] border border-[#e5e3f3] bg-white p-2 shadow-panel">              <div className="flex h-10 items-center justify-between rounded-t-[17px] border-b border-[#eeeeF3] bg-white px-4"><div className="flex gap-1.5"><span className="h-2 w-2 rounded-full bg-[#f4b3aa]" /><span className="h-2 w-2 rounded-full bg-[#f5d78b]" /><span className="h-2 w-2 rounded-full bg-[#b9e68c]" /></div><div className="flex items-center gap-2 text-[9px] font-semibold text-[#a1a1aa]"><span className="h-1.5 w-1.5 rounded-full bg-[#7abd4e]" /> All systems operational</div><span className="w-8" /></div>              <div className="grid grid-cols-[66px_1fr] bg-[#fafafd] p-2">                <div className="flex min-h-[380px] flex-col items-center gap-6 rounded-[13px] bg-[#17181c] py-4"><div className="flex h-6 w-6 items-center justify-center rounded-lg bg-[#c4f27c] text-[9px] font-extrabold">k</div><div className="flex flex-col gap-4 text-[#777982]"><LayoutDashboard size={14} /><ShoppingCart size={14} className="text-[#c4f27c]" /><Package size={14} /><BarChart3 size={14} /></div><div className="mt-auto h-5 w-5 rounded-full bg-[#322f3b]" /></div>                <div className="min-w-0 p-4 sm:p-6"><div className="flex items-center justify-between"><div><p className="text-[9px] font-semibold text-[#9b9ca5]">Tuesday, 08 October 2024</p><h3 className="mt-1 text-[18px] font-extrabold tracking-[-.05em] text-[#22232a]">Good morning, Nadia</h3></div><div className="flex h-7 w-7 items-center justify-center rounded-full bg-[#f0efff] text-[9px] font-bold text-[#6957f5]">NS</div></div><div className="mt-5 grid grid-cols-3 gap-2"><div className="rounded-xl bg-[#6957f5] p-3 text-white"><p className="text-[8px] opacity-70">Sales today</p><p className="mt-2 text-[17px] font-extrabold">$1,284</p><p className="mt-1 text-[8px] text-[#d7d2ff]">+18.4%</p></div><div className="rounded-xl border border-[#ececf1] bg-white p-3"><p className="text-[8px] text-[#999aa4]">Orders</p><p className="mt-2 text-[17px] font-extrabold text-[#282930]">128</p><p className="mt-1 text-[8px] text-[#70a94b]">+12.6%</p></div><div className="rounded-xl border border-[#ececf1] bg-white p-3"><p className="text-[8px] text-[#999aa4]">Avg. order</p><p className="mt-2 text-[17px] font-extrabold text-[#282930]">$10.04</p><p className="mt-1 text-[8px] text-[#70a94b]">+4.2%</p></div></div><div className="mt-3 grid gap-3 sm:grid-cols-[1.25fr_.75fr]"><div className="rounded-xl border border-[#ececf1] bg-white p-3"><div className="flex items-center justify-between"><p className="text-[10px] font-bold">Sales overview</p><span className="text-[8px] text-[#999aa4]">Last 7 days</span></div><div className="mt-5 flex h-[112px] items-end gap-1.5 border-b border-[#efeff2] px-1">{[38, 58, 43, 72, 54, 86, 68, 93, 78, 100, 76, 87, 62, 82].map((height, index) => <div key={index} className={`w-full rounded-t-[3px] ${index > 10 ? "bg-[#6957f5]" : "bg-[#dcd9fb]"}`} style={{ height: `${height}%` }} />)}</div><div className="mt-2 flex justify-between text-[7px] text-[#b0b0b8]"><span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span><span>Sun</span></div></div><div className="rounded-xl border border-[#ececf1] bg-white p-3"><div className="flex items-center justify-between"><p className="text-[10px] font-bold">Top items</p><ArrowUpRight size={11} className="text-[#999aa4]" /></div><div className="mt-4 space-y-3">{landingProducts.map((product, index) => <div key={product.id} className="flex items-center gap-2"><ProductMark product={product} size="sm" /><div className="min-w-0 flex-1"><p className="truncate text-[9px] font-bold">{product.name}</p><p className="text-[8px] text-[#a1a1aa]">{[38, 31, 22, 18][index]} sold</p></div><span className="text-[9px] font-bold">{money(product.price)}</span></div>)}</div></div></div></div>              </div>            </div>            <div className="absolute -bottom-5 -left-8 hidden rounded-2xl border border-[#e9e8f0] bg-white p-3 shadow-soft sm:flex sm:items-center sm:gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#ecf9df] text-[#68a33e]"><Check size={17} /></div><div><p className="text-[10px] font-extrabold">Sale recorded</p><p className="mt-0.5 text-[9px] text-[#999aa4]">Order #1048 · $24.50</p></div></div>          </div>        </section>        <section className="mx-auto max-w-[1240px] px-5 pb-12 lg:px-8">
          <div className="grid gap-6 rounded-2xl border border-[#e9e9ef] bg-white p-6 sm:grid-cols-2 lg:grid-cols-4">
            {statItems.map(({ key, icon: Icon, value, label }) => (
              <div key={key} className="flex flex-col items-center text-center">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Icon size={18} /></div>
                <p className="mt-3 text-3xl font-extrabold tracking-[-.05em] text-[#252331]">{value}</p>
                <p className="mt-1 text-[11px] font-semibold uppercase tracking-[.12em] text-[#898a94]">{label}</p>
              </div>
            ))}
          </div>
        </section>        <section id="product" className="border-y border-[#eaeaef] bg-white px-5 py-6 lg:px-8"><div className="mx-auto flex max-w-[1240px] flex-wrap items-center justify-between gap-4"><p className="text-xs font-bold uppercase tracking-[.16em] text-[#a1a1aa]">One workspace. Every moving part.</p><div className="flex flex-wrap gap-5 text-xs font-semibold text-[#777883]"><span className="flex items-center gap-2"><ShoppingCart size={14} className="text-[#6957f5]" /> Fast sales entry</span><span className="flex items-center gap-2"><Boxes size={14} className="text-[#6957f5]" /> Live inventory</span><span className="flex items-center gap-2"><BarChart3 size={14} className="text-[#6957f5]" /> Clear reports</span><span className="flex items-center gap-2"><ShieldCheck size={14} className="text-[#6957f5]" /> Safe by design</span></div></div></section>        <section id="how" className="mx-auto max-w-[1240px] px-5 py-20 lg:px-8 lg:py-28"><div className="max-w-[580px]"><p className="text-xs font-bold uppercase tracking-[.16em] text-[#6957f5]">From first sale to full picture</p><h2 className="mt-4 text-4xl font-extrabold leading-tight tracking-[-.055em] text-[#191a1f] sm:text-5xl">Less admin. More time<br />behind the counter.</h2></div><div className="mt-12 grid gap-5 md:grid-cols-3"><FeatureCard number="01" icon={Store} title="Set up in minutes" text="Create your company, add your first store, and invite your team without a training manual." color="lavender" /><FeatureCard number="02" icon={ScanLine} title="Record sales without friction" text="A register built for real counters. Cash or KHQR - log the sale in seconds and keep the line moving." color="peach" /><FeatureCard number="03" icon={TrendingUp} title="Know what works" text="See sales, stock, and product trends in one honest view. No spreadsheet archaeology." color="lime" /></div></section>                <WhoWeServe onSignUp={onSignUp} />        <section id="plans" className="bg-[#17181c] px-5 py-20 text-white lg:px-8 lg:py-24">
          <div className="mx-auto max-w-[1240px]">
            <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
              <div>
                <p className="text-xs font-bold uppercase tracking-[.16em] text-[#c4f27c]">Plans that grow with you</p>
                <h2 className="mt-4 text-4xl font-extrabold tracking-[-.055em] sm:text-5xl">Start small.<br />Stay in control.</h2>
              </div>
              <p className="max-w-[300px] text-sm leading-6 text-[#96979f]">Every plan includes the essentials. Upgrade when your store is ready, not before.</p>
            </div>
            <div className="mt-8 flex justify-center">
              <div className="inline-flex rounded-xl border border-[#3b3c42] bg-[#212227] p-1">
                {BILLING_CYCLES.map((item) => (
                  <button key={item.key} onClick={() => setBillingCycle(item.key)} className={`relative rounded-lg px-4 py-2 text-xs font-bold transition ${billingCycle === item.key ? "bg-[#c4f27c] text-[#17181c]" : "text-[#96979f] hover:text-white"}`}>
                    {item.label}
                    {item.badge && <span className={`ml-1.5 text-[9px] ${billingCycle === item.key ? "text-[#3e562b]" : "text-[#c4f27c]"}`}>{item.badge}</span>}
                  </button>
                ))}
              </div>
            </div>
            <div className="mt-10 grid gap-4 lg:grid-cols-3">
              {plansLoading && plans.length === 0 ? (
                <p className="py-10 text-center text-sm text-[#96979f]">Loading plans...</p>
              ) : plans.length === 0 ? (
                <p className="py-10 text-center text-sm text-[#96979f]">{plansError || "Plans are temporarily unavailable."}</p>
              ) : plans.map((plan) => {
                const featured = plan.code === featuredPlanCode;
                const free = planIsFree(plan);
                const features = planFeatures(plan);
                const headline = features.slice(0, 9);
                return (
                  <PlanCard key={plan.code} name={plan.name} price={planPriceLabel(plan)} suffix={free ? undefined : "/mo"} total={planTotal(plan)} billingLabel={activeMeta.billedLabel} description={plan.description || "Everything you need to run your store."} features={headline} moreCount={Math.max(features.length - headline.length, 0)} featured={featured} dark={!featured} onSelect={onSignUp} />
                );
              })}
            </div>
            {plans.length > 0 && catalog.length > 0 && (
              <PlanComparison plans={plans} catalog={catalog} featuredPlanCode={featuredPlanCode} onSelect={onSignUp} />
            )}
            <p className="mt-8 text-center text-xs leading-5 text-[#96979f]">Money from your counter sales goes straight to your own ABA, Bakong or ChmabaPay account - Chmaba never holds or settles it. We only bill you for your Chmaba subscription.</p>
          </div>
        </section>
<section id="stories" className="mx-auto max-w-[1240px] px-5 py-20 lg:px-8 lg:py-24"><div className="grid items-center gap-12 lg:grid-cols-[.8fr_1.2fr]"><div><div className="mb-5 flex gap-1 text-[#f1ad56]">{[1, 2, 3, 4, 5].map((item) => <Star key={item} size={15} className="fill-[#f1ad56]" />)}</div><blockquote className="text-lg font-medium leading-[1.6] tracking-[-.01em] text-[#24252c] sm:text-xl">“Chmaba keeps our sales records, margins and projected income in one place, and KHQR payments settle at the counter without friction. We close every day knowing exactly where the business stands.”</blockquote><div className="mt-7 flex items-center gap-3"><MerchantAvatar photo="/ai-store-owner.jpg" logo="/ai-store-logo.png" label="AI Store" /><div><p className="text-sm font-bold">Kong Somvannda</p><p className="text-xs text-[#92939d]">Owner, AI Store</p></div></div></div><div className="landing-grid relative overflow-hidden rounded-[24px] bg-[#f0efff] p-8 sm:p-12"><div className="relative z-10 max-w-[380px]"><p className="text-xs font-bold uppercase tracking-[.14em] text-[#6957f5]">Ready when you are</p><h3 className="mt-4 text-3xl font-extrabold tracking-[-.055em] text-[#252331]">Your next good day starts here.</h3><p className="mt-4 text-sm leading-6 text-[#747580]">Set up your first store free. No payment details needed.</p><Button className="mt-7" onClick={onSignUp}>Open your workspace <ArrowRight size={16} /></Button></div><div className="absolute -right-12 -top-10 h-44 w-44 rounded-full border-[22px] border-[#c9c1ff]" /><div className="absolute -bottom-20 right-16 h-44 w-44 rounded-full bg-[#c4f27c]" /></div></div></section>      </main>      <footer className="border-t border-[#eaeaef] px-5 py-7 lg:px-8"><div className="mx-auto flex max-w-[1240px] flex-col gap-4 text-xs text-[#92939d] sm:flex-row sm:items-center sm:justify-between"><Logo /><span>&copy; {new Date().getFullYear()} Chmaba Technologies. Built with ❤️ for better days.</span><div className="flex gap-5"><a href="/guides" className="hover:text-[#17181c]">Guides</a><a href="/privacy" onClick={(event) => { event.preventDefault(); onOpenLegal("/privacy"); }} className="hover:text-[#17181c]">Privacy</a><a href="/terms" onClick={(event) => { event.preventDefault(); onOpenLegal("/terms"); }} className="hover:text-[#17181c]">Terms</a><a href="/contact" onClick={(event) => { event.preventDefault(); onOpenLegal("/contact"); }} className="hover:text-[#17181c]">Contact</a><a href="/refund-policy" onClick={(event) => { event.preventDefault(); onOpenLegal("/refund-policy"); }} className="hover:text-[#17181c]">Refund policy</a></div></div></footer>    </div>  );}

function FeatureCard({ number, icon: Icon, title, text, color }) {  const colors = { lavender: "bg-[#f0efff] text-[#6957f5]", peach: "bg-[#fff1e9] text-[#c87448]", lime: "bg-[#eff9e6] text-[#65a33c]" };  return <div className="group rounded-2xl border border-[#e9e9ef] bg-white p-6 transition hover:-translate-y-1 hover:shadow-soft"><div className="flex items-center justify-between"><div className={`flex h-11 w-11 items-center justify-center rounded-xl ${colors[color]}`}><Icon size={19} /></div><span className="text-xs font-bold text-[#c2c2c9]">{number}</span></div><h3 className="mt-9 text-base font-extrabold tracking-[-.025em]">{title}</h3><p className="mt-2 text-sm leading-6 text-[#7f808a]">{text}</p></div>;}

function PlanCard({ name, price, suffix, total, billingLabel, description, features, featured, dark, moreCount = 0, onSelect }) {  return <div className={`relative flex h-full flex-col rounded-2xl p-6 ${featured ? "bg-[#c4f27c] text-[#1c2818]" : dark ? "border border-[#3b3c42] bg-[#212227]" : "border border-[#e8e8ee] bg-white text-[#22232a]"}`}>    {featured && <span className="absolute right-5 top-5 rounded-full bg-[#17181c] px-2.5 py-1 text-[10px] font-bold text-[#c4f27c]">MOST POPULAR</span>}    <p className={`text-sm font-bold ${featured ? "text-[#40522f]" : dark ? "text-[#c4f27c]" : "text-[#6957f5]"}`}>{name}</p><p className={`mt-5 text-4xl font-extrabold tracking-[-.06em] ${featured ? "text-[#172015]" : "text-white"}`}>{price}<span className={`ml-1 text-xs font-medium ${featured ? "text-[#526242]" : "text-[#96979f]"}`}>{suffix}</span></p>{total && <p className={`mt-1 text-[10px] ${featured ? "text-[#526242]" : "text-[#96979f]"}`}>${total} {billingLabel}</p>}<p className={`mt-2 text-xs ${featured ? "text-[#526242]" : "text-[#96979f]"}`}>{description}</p><div className={`my-6 h-px ${featured ? "bg-[#a9da6b]" : "bg-[#3b3c42]"}`} />    <div className="mb-8 space-y-3">{features.map((feature) => <div key={feature} className={`flex items-center gap-2 text-xs ${featured ? "text-[#3e5130]" : "text-[#c9c9cf]"}`}><Check size={14} className={featured ? "text-[#4d7835]" : "text-[#c4f27c]"} />{feature}</div>)}{moreCount > 0 && <p className={`text-[10px] font-semibold ${featured ? "text-[#526242]" : "text-[#96979f]"}`}>+{moreCount} more in the comparison below</p>}</div><Button variant={featured ? "dark" : dark ? "outline-dark" : "outline"} className="mt-auto w-full" onClick={onSelect}>Choose {name}</Button>  </div>;}

// A paid card now derives up to twenty capability bullets, which is a wall of
// text. The cards keep the headline rows and the matrix carries the full list,
// both fed by the API so neither can drift from what is enforced.
function PlanComparison({ plans, catalog, featuredPlanCode, onSelect }) {
  const limitRows = [
    { label: "Stores", value: (plan) => (Number(plan.max_stores) <= 1 ? "1" : `Up to ${plan.max_stores}`) },
    { label: "Team members", value: (plan) => (Number(plan.max_members) <= 1 ? "Owner only" : `Up to ${plan.max_members}`) },
    { label: "Sales per month", value: (plan) => Number(plan.transaction_limit || 0).toLocaleString() },
  ];
  const rows = [
    ...limitRows,
    ...catalog.map((feature) => ({ label: feature.label, value: (plan) => Boolean((plan.capabilities || {})[feature.key]) })),
  ];
  return (
    <div className="mt-14">
      <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-end">
        <h3 className="text-lg font-extrabold tracking-[-.03em]">Compare every plan</h3>
        <p className="text-xs text-[#96979f]">Allowances are per month; a longer billing cycle buys more months, not a bigger monthly allowance.</p>
      </div>
      <div className="app-scrollbar mt-5 overflow-x-auto rounded-2xl border border-[#3b3c42]">
        <table className="w-full min-w-[560px] border-collapse text-left text-xs">
          <thead>
            <tr className="bg-[#212227]">
              <th scope="col" className="sticky left-0 z-10 bg-[#212227] px-4 py-3 text-[10px] font-bold uppercase tracking-wide text-[#96979f]">Feature</th>
              {plans.map((plan) => (
                <th key={plan.code} scope="col" className={`px-4 py-3 text-center text-[11px] font-bold ${plan.code === featuredPlanCode ? "text-[#c4f27c]" : "text-white"}`}>
                  {plan.name}
                  {plan.code === featuredPlanCode && <span className="mt-0.5 block text-[9px] font-semibold uppercase tracking-wide text-[#c4f27c]">Most popular</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={row.label} className={`border-t border-[#2c2d33] ${index === limitRows.length - 1 ? "border-b-2 border-b-[#4a4b52]" : ""}`}>
                <th scope="row" className="sticky left-0 z-10 bg-[#17181c] px-4 py-2.5 text-left font-medium text-[#c9c9cf]">{row.label}</th>
                {plans.map((plan) => {
                  const value = row.value(plan);
                  return (
                    <td key={plan.code} className={`px-4 py-2.5 text-center ${plan.code === featuredPlanCode ? "bg-[#1e2119]" : ""}`}>
                      {typeof value === "boolean" ? (
                        value ? <Check size={14} className="mx-auto text-[#c4f27c]" aria-label="Included" /> : <span className="text-[#5b5c64]" aria-label="Not included">&ndash;</span>
                      ) : (
                        <span className="font-semibold text-[#e7e7ea]">{value}</span>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-7 flex justify-center">
        <Button onClick={onSelect}>Start free, upgrade when you are ready</Button>
      </div>
    </div>
  );
}

export {
  INITIAL_PRODUCTS,
  MARKET_NAV,
  MarketingHeader,
  SiteFooter,
  MarketingHero,
  LegalSection,
  PRIVACY_SECTIONS,
  TERMS_SECTIONS,
  MarketingPage,
  ContactChannels,
  LandingPage,
  FeatureCard,
  PlanCard,
};
