import { createContext, useContext, useEffect, useMemo, useRef, useState, useCallback } from "react";
import {  Activity,  AlignCenter,  AlignLeft,  AlignRight,  AlertTriangle,  ArrowDownRight,  ArrowLeft,  ArrowRight,  ArrowRightLeft,  ArrowUpRight,  Archive,  Banknote,  BarChart3,  Bell,  BookOpen,  Boxes,  Building2,  CalendarDays,  Check,  CheckCheck,  CheckCircle2,  ChevronDown,  ChevronLeft,  ChevronRight,  CircleHelp,  CircleDollarSign,  Clock3,  Coffee,  Copy,  Download,  Edit3,  ExternalLink,  Eye,  EyeOff,  Filter,  ImagePlus,  Grid2X2,  GripVertical,  Landmark,  LayoutDashboard,  List,  Loader2,  LockKeyhole,  LogOut,  Mail,  MapPin,  Menu,  MessageSquare,  Minus,  MoreHorizontal,  Package,  Percent,  Pencil,  Plus,  QrCode,  Receipt,  RefreshCw,  RotateCcw,  Search,  ScanLine,  Send,  Settings2,  ShieldCheck,  ShoppingBag,  ShoppingCart,  Smartphone,  SunMedium,  Moon,  Sparkles,  Store,  Tag,  ToggleLeft,  ToggleRight,  Trash2,  TrendingUp,  Truck,  Upload,  UserPlus,  UserRound,  Users,  UtensilsCrossed,  WalletCards,  X,} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { api, APIError } from "./api";
import { RichBody as SupportRichBody, RichTextEditor as SupportRichEditor, plainTextToHtml as supportPlainTextToHtml } from "./components/RichTextEditor";
import { PromptDialog } from "./components/PromptDialog";
import { AgentTeam } from "./components/AgentTeam";
import { linkify } from "./lib/linkify";
import { adminPath, parseRoute, userPath, usernameFor, viewFromPath } from "./routing";
import { Listbox, Transition } from "@headlessui/react";
const STORAGE_KEY = "chmaba-theme";
const SELECT_TRIGGER = "h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-base text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8] sm:text-sm";
function Dropdown({ value, onChange, options = [], placeholder = "Select", disabled = false, triggerClass = SELECT_TRIGGER, chevron = true, panel = "", align = "left" }) {
  const current = options.find((option) => String(option.value) === String(value));
  return (
    <div className="relative">
      <Listbox value={value} onChange={onChange} disabled={disabled}>
        {({ open }) => (
          <>
            <Listbox.Button className={`flex min-w-0 items-center justify-between gap-2 outline-none transition ${disabled ? "cursor-not-allowed opacity-50" : ""} ${triggerClass}`}>
              <span className={`${current ? "" : "opacity-60"} truncate`}>{current ? current.label : placeholder}</span>
              {chevron && <ChevronDown size={13} className={`shrink-0 text-[#92939d] transition-transform duration-150 ${open ? "rotate-180" : ""}`} />}
            </Listbox.Button>
            <Transition leave="transition ease-in duration-75" leaveFrom="opacity-100" leaveTo="opacity-0">
              <Listbox.Options className={`absolute ${align === "right" ? "right-0" : "left-0"} top-full z-40 mt-1.5 max-h-64 w-max min-w-[180px] max-w-[min(92vw,340px)] overflow-auto rounded-xl border border-[#e6e6ed] bg-white p-1 shadow-[0_18px_44px_rgba(20,21,28,.16)] dark:border-[#363740] dark:bg-[#232429] ${panel}`}>
                {options.map((option) => (
                  <Listbox.Option key={String(option.value)} value={option.value} disabled={option.disabled} className={({ active }) => `flex cursor-pointer items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-xs font-semibold ${active ? "bg-[#f3f1ff] text-[#4a3bd8] dark:bg-[#2c2b36] dark:text-[#b9afff]" : "text-[#4f5059] dark:text-[#c8c9d0]"} ${option.disabled ? "cursor-not-allowed opacity-40" : ""}`}>
                    {({ selected }) => (
                      <>
                        <span className="min-w-0">{option.label}</span>
                        {selected && <Check size={13} className="shrink-0 text-[#6957f5]" />}
                      </>
                    )}
                  </Listbox.Option>
                ))}
              </Listbox.Options>
            </Transition>
          </>
        )}
      </Listbox>
    </div>
  );
}
const ThemeContext = createContext({ theme: "light", toggleTheme: () => {}, applyUserTheme: () => {} });const useTheme = () => useContext(ThemeContext);

function ThemeProvider({ children }) {  const [theme, setTheme] = useState(() => {    try {      const stored = localStorage.getItem(STORAGE_KEY);      if (stored === "dark" || stored === "light") return stored;    } catch { /* ignore */ }    return "light";  });  const applyUserTheme = useCallback((value) => {    if (value !== "dark" && value !== "light") return;    setTheme(value);    try { localStorage.setItem(STORAGE_KEY, value); } catch { /* ignore */ }  }, []);  const persistUserTheme = useCallback((next) => {    try {      const storedToken = window.localStorage.getItem("chmaba.access_token");      if (storedToken) api.updatePreferences(storedToken, { theme: next }).catch(() => { /* ignore */ });    } catch { /* ignore */ }  }, []);  const toggleTheme = useCallback(() => {    const next = theme === "dark" ? "light" : "dark";    setTheme(next);    try { localStorage.setItem(STORAGE_KEY, next); } catch { /* ignore */ }    persistUserTheme(next);  }, [theme, persistUserTheme]);  useEffect(() => {    const root = document.documentElement;    if (theme === "dark") {      root.classList.add("dark");    } else {      root.classList.remove("dark");    }  }, [theme]);  const value = useMemo(() => ({ theme, toggleTheme, applyUserTheme }), [theme, toggleTheme, applyUserTheme]);  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;}function ThemeToggle() {  const { theme, toggleTheme } = useTheme();  return <button type="button" aria-label="Toggle dark mode" title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} onClick={toggleTheme} className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#70717a] transition hover:bg-[#f0f0f5] hover:text-[#272831] dark:text-[#9a9aa4] dark:hover:bg-[#2a2b32] dark:hover:text-[#e4e4e8]">{theme === "dark" ? <SunMedium size={17} /> : <Moon size={17} />}</button>;}



// Left menu. Groups run from "what is happening right now" to "how the platform
// is administered", and Settings closes the menu. `ADMIN_NAV_ITEMS` stays the
// flat list used for lookups (header title) and must stay derived from the groups.
const ADMIN_NAV_GROUPS = [
  {
    title: "Monitor",
    items: [
      { id: "overview", label: "Overview", icon: LayoutDashboard },
      { id: "attention", label: "Needs attention", icon: AlertTriangle },
      { id: "health", label: "System health", icon: Activity },
    ],
  },
  {
    title: "Growth",
    items: [
      { id: "agents", label: "AI team", icon: Sparkles },
      { id: "funnel", label: "Funnel", icon: TrendingUp },
      { id: "journeys", label: "Journeys", icon: Activity },
      { id: "analytics", label: "Sales analytics", icon: BarChart3 },
      { id: "retention", label: "Retention", icon: Clock3 },
    ],
  },
  {
    title: "Directory",
    items: [
      { id: "search", label: "Search", icon: Search },
      { id: "users", label: "Users", icon: Users },
      { id: "contacts", label: "Contacts", icon: UserRound },
      { id: "companies", label: "Companies", icon: Building2 },
      { id: "stores", label: "Stores", icon: Store },
    ],
  },
  {
    title: "Billing",
    items: [
      { id: "subscriptions", label: "Subscriptions", icon: WalletCards },
      { id: "plans", label: "Plans", icon: Package },
      { id: "billing-payments", label: "Billing payments", icon: Receipt },
      { id: "payments", label: "Payment links", icon: QrCode },
    ],
  },
  {
    title: "Platform",
    items: [
      { id: "audit", label: "Activity", icon: ShieldCheck },
      { id: "mailing", label: "Mailing", icon: Mail },
      { id: "support", label: "Support", icon: CircleHelp },
      { id: "help", label: "Knowledge base", icon: CircleHelp },
      { id: "guides", label: "User guides", icon: BookOpen },
      { id: "settings", label: "Settings", icon: Settings2 },
    ],
  },
];
const ADMIN_NAV_ITEMS = ADMIN_NAV_GROUPS.flatMap((group) => group.items);
const money = (value, currency = "USD") => {  if (currency === "KHR") return `${Math.round(value * 4000).toLocaleString()}áŸ›`;  return `$${value.toFixed(2)}`;};

// Shared title row for admin pages: title/description left, actions right.
// The action group is not allowed to shrink, so a primary button can never be
// pushed onto a second line by itself; on narrow screens the whole group moves
// below the title and stays right-aligned. See AGENTS.md, "Admin page headers".
function AdminPageHeader({ title, description, actions, children }) {
  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
      <div className="min-w-0">
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">{title}</h2>
        {description && <p className="mt-1 max-w-[760px] text-sm text-[#898a95]">{description}</p>}
        {children}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center justify-start gap-2 sm:justify-end lg:shrink-0">
          {actions}
        </div>
      )}
    </div>
  );
}

function Button({ children, variant = "primary", size = "md", className = "", ...props }) {  const variants = {    primary: "bg-[#6957f5] text-white shadow-[0_7px_16px_rgba(105,87,245,.2)] hover:bg-[#5845e7]",    dark: "bg-[#17181c] text-white hover:bg-[#2d2e34]",    soft: "bg-[#f0efff] text-[#5b4be3] hover:bg-[#e7e4ff]",    outline: "border border-[#dedee7] bg-white text-[#282930] hover:border-[#bdbbc9] hover:bg-[#fafafd]",    "outline-dark": "border border-[#4a4b51] bg-transparent text-white hover:border-[#5c5d66] hover:bg-[#303137]",    ghost: "text-[#696a74] hover:bg-[#f2f2f6] hover:text-[#24252b]",    danger: "bg-[#fff0ee] text-[#d0574b] hover:bg-[#ffe5e2]",    lime: "bg-[#c4f27c] text-[#1b2715] hover:bg-[#b8ea6d]",  };const sizes = {    xs: "h-8 rounded-lg px-2.5 text-xs",    sm: "h-9 rounded-lg px-3 text-xs",    md: "h-10 rounded-xl px-4 text-sm",    lg: "h-12 rounded-xl px-5 text-sm",  };  return (    <button className={`inline-flex items-center justify-center gap-2 font-semibold transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${sizes[size]} ${className}`} {...props}>      {children}    </button>  );}function IconButton({ label, children, className = "", ...props }) {  return (    <button aria-label={label} title={label} className={`inline-flex h-9 w-9 items-center justify-center rounded-lg text-[#70717a] transition hover:bg-[#f0eff5] hover:text-[#272831] ${className}`} {...props}>      {children}    </button>  );}function Badge({ children, tone = "neutral", dot = false }) {  const tones = {    neutral: "bg-[#f1f1f5] text-[#686974]",    green: "bg-[#edf9e4] text-[#4f8b32]",    yellow: "bg-[#fff6df] text-[#ad7d1c]",    red: "bg-[#fff0ee] text-[#c2564b]",    violet: "bg-[#f0efff] text-[#6555df]",    blue: "bg-[#eaf4ff] text-[#3579b8]",  };const dots = { green: "bg-[#77bb4b]", yellow: "bg-[#dca93c]", red: "bg-[#dc6b60]", violet: "bg-[#7969ec]", blue: "bg-[#63a2d8]", neutral: "bg-[#9899a4]" };  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1 text-[11px] font-semibold ${tones[tone]}`}>{dot && <span className={`h-1.5 w-1.5 rounded-full ${dots[tone]}`} />}{children}</span>;}function Field({ label, hint, ...props }) {  return (    <label className="block">      <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">{label}</span>      <input className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-base text-[#22232a] outline-none transition placeholder:text-[#aaabb4] focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10 sm:text-sm" {...props} />      {hint && <span className="mt-1.5 block text-[11px] text-[#92939d]">{hint}</span>}    </label>  );}function Modal({ open, title, description, onClose, children, width = "max-w-lg" }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#17181c]/45 p-0 backdrop-blur-[3px] sm:items-center sm:p-4" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className={`max-h-[92dvh] w-full overflow-y-auto rounded-t-2xl bg-white shadow-[0_24px_80px_rgba(20,21,28,.22)] sm:max-h-[92vh] sm:rounded-2xl ${width}`}>
        <div className="flex items-start justify-between gap-3 border-b border-[#eeeeF2] px-4 py-4 sm:px-5">
          <div className="min-w-0">
            <h2 className="break-words text-base font-bold text-[#202128]">{title}</h2>
            {description && <p className="mt-1 break-words text-xs leading-5 text-[#898a95]">{description}</p>}
          </div>
          <IconButton label="Close" onClick={onClose} className="shrink-0"><X size={17} /></IconButton>
        </div>
        <div className="p-4 sm:p-5">{children}</div>
      </div>
    </div>
  );
}function Logo({ light = false }) {  return (    <div className="flex items-center gap-2.5">      <div className={`relative flex h-8 w-8 items-center justify-center overflow-hidden rounded-[10px] ${light ? "bg-[#c4f27c]" : "bg-[#17181c]"}`}>        <span className={`absolute h-3 w-3 rounded-full border-[2.5px] ${light ? "border-[#17181c]" : "border-white"}`} />        <span className={`absolute -right-0.5 top-1.5 h-3 w-3 rounded-full border-[2.5px] ${light ? "border-[#17181c]" : "border-white"}`} />      </div>      <span className={`text-[19px] font-extrabold tracking-[-.04em] ${light ? "text-white" : "text-[#17181c]"}`}>chmaba</span>    </div>  );}







function AdminSidebar({ active, onNavigate, onSignOut, user }) {  return <aside className="fixed inset-y-0 left-0 z-20 hidden w-[252px] flex-col bg-[#17181c] px-3.5 py-5 text-white lg:flex"><div className="px-3"><Logo light /></div><nav aria-label="Admin" className="app-scrollbar-dark mt-6 min-h-0 flex-1 overflow-y-auto px-2 pb-2">{ADMIN_NAV_GROUPS.map((group, index) => <div key={group.title} className={index === 0 ? "" : "mt-4"}><p className="mb-1 px-2 text-[10px] font-bold uppercase tracking-[.15em] text-[#686970]">{group.title}</p><div className="space-y-0.5">{group.items.map(({ id, label, icon: Icon }) => <button key={id} onClick={() => onNavigate(id)} className={`flex h-9 w-full items-center gap-3 rounded-xl px-3 text-left text-[12px] font-semibold transition ${active === id ? "bg-[#6957f5] text-white shadow-[0_7px_18px_rgba(105,87,245,.25)]" : "text-[#8b8c95] hover:bg-[#292a30] hover:text-white"}`}><Icon size={16} /><span>{label}</span>{active === id && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-[#c4f27c]" />}</button>)}</div></div>)}</nav><div className="mt-auto"><div className="mb-3 rounded-xl border border-[#33343a] bg-[#202126] p-3"><div className="flex items-center gap-2"><div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#c4f27c] text-[10px] font-extrabold text-[#1d2817]">PA</div><div><p className="text-[11px] font-bold">Platform admin</p><p className="mt-0.5 text-[9px] text-[#85868e]">{user?.email}</p></div></div></div><button onClick={onSignOut} className="flex w-full items-center gap-2 px-2 text-[11px] font-semibold text-[#777880] hover:text-white"><LogOut size={15} /> Sign out</button><p className="mt-3 px-2 text-[9px] leading-4 text-[#55565e]">build {__APP_VERSION__} · {new Date(__BUILD_TIME__).toLocaleString()}</p></div></aside>;}function AdminHeader({ active, onMenu, onSignOut, user }) {  const current = ADMIN_NAV_ITEMS.find((item) => item.id === active);  return <header className="flex min-h-[74px] items-center justify-between gap-3 border-b border-[#e9e9ef] bg-[#fafafd]/90 px-4 backdrop-blur dark:border-[#2a2b30] dark:bg-[#1a1b1f]/90 sm:px-5 lg:px-8"><div className="flex min-w-0 items-center gap-3"><IconButton label="Open admin menu" onClick={onMenu} className="shrink-0 lg:hidden"><Menu size={19} /></IconButton><div className="min-w-0"><p className="truncate text-[9px] font-bold uppercase tracking-[.15em] text-[#6957f5] sm:text-[10px]">Chmaba control room</p><h1 className="mt-1 truncate text-[17px] font-extrabold tracking-[-.04em] sm:text-[18px]">{current?.label || "Overview"}</h1></div></div><div className="flex shrink-0 items-center gap-2"><ThemeToggle /><div className="hidden sm:block"><Badge tone="violet">SUPER ADMIN</Badge></div><div className="hidden h-8 w-8 items-center justify-center rounded-full bg-[#ded9fb] text-[10px] font-bold text-[#5144c7] sm:flex">{user?.full_name?.slice(0, 2).toUpperCase() || "PA"}</div><IconButton label="Sign out" onClick={onSignOut} className="lg:hidden"><LogOut size={16} /></IconButton></div></header>;}function AdminMobileMenu({ active, open, onClose, onNavigate }) {  return <><div className={`fixed inset-0 z-30 bg-[#17181c]/35 transition lg:hidden ${open ? "visible opacity-100" : "invisible opacity-0"}`} onClick={onClose} /><aside className={`fixed inset-y-0 left-0 z-40 flex w-[252px] flex-col bg-[#17181c] px-3.5 py-5 text-white transition-transform duration-300 lg:hidden ${open ? "translate-x-0" : "-translate-x-full"}`}><div className="flex items-center justify-between px-3"><Logo light /><IconButton label="Close admin menu" onClick={onClose} className="text-[#898a94] hover:bg-[#292a30] hover:text-white"><X size={17} /></IconButton></div><div className="app-scrollbar-dark mt-6 min-h-0 flex-1 space-y-4 overflow-y-auto px-2 pb-2">{ADMIN_NAV_GROUPS.map((group) => <div key={group.title}><p className="mb-1 px-2 text-[10px] font-bold uppercase tracking-[.15em] text-[#686970]">{group.title}</p><div className="space-y-0.5">{group.items.map(({ id, label, icon: Icon }) => <button key={id} onClick={() => { onNavigate(id); onClose(); }} className={`flex h-9 w-full items-center gap-3 rounded-xl px-3 text-left text-[12px] font-semibold ${active === id ? "bg-[#6957f5] text-white" : "text-[#8b8c95]"}`}><Icon size={16} />{label}</button>)}</div></div>)}</div></aside></>;}function AdminMetric({ label, value, detail, icon: Icon, tone = "violet" }) {  const tones = { violet: "bg-[#f0efff] text-[#6957f5]", green: "bg-[#eff9e5] text-[#67a53c]", peach: "bg-[#fff1e9] text-[#cb784d]", yellow: "bg-[#fff5dc] text-[#b18020]" };  return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5 shadow-[0_8px_24px_rgba(28,31,42,.04)]"><div className="flex items-start justify-between"><div><p className="text-xs font-semibold text-[#858690]">{label}</p><p className="mt-2 text-[25px] font-extrabold tracking-[-.055em]">{value}</p></div><div className={`flex h-9 w-9 items-center justify-center rounded-xl ${tones[tone]}`}><Icon size={17} /></div></div><p className="mt-3 text-[10px] text-[#a4a5ad]">{detail}</p></div>;}function AdminOverview({ overview, companies, activities, attention, health, onNavigate, loading }) {  const latest = (activities || []).slice(0, 8);  const healthTone = !health || health.stale ? "neutral" : health.overall_status === "ok" ? "green" : health.overall_status === "degraded" ? "yellow" : health.overall_status === "down" ? "red" : "neutral";  const healthLabel = !health ? "Health unknown" : health.stale ? "Health check stale" : health.overall_status === "ok" ? "All systems operational" : health.overall_status === "degraded" ? "Degraded dependencies" : health.overall_status === "down" ? "Platform outage" : "Health unknown";  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><div className="flex items-center gap-2 text-xs text-[#92939d]"><span className="h-2 w-2 rounded-full bg-[#6957f5]" /> Platform-wide visibility</div><h2 className="mt-2 text-2xl font-extrabold tracking-[-.05em]">Good morning, platform team</h2><p className="mt-1 text-sm text-[#898a95]">Keep Chmaba healthy across every tenant and store.</p></div><button type="button" onClick={() => onNavigate("health")} title="Open system health"><Badge tone={healthTone} dot>{healthLabel}</Badge></button></div>{attention && attention.items.some((item) => item.count > 0) && <div className="mt-5 rounded-2xl border border-[#f3c9c3] bg-[#fff8f7] p-4"><div className="flex items-center justify-between gap-3"><div className="flex items-center gap-2 text-xs font-bold text-[#c2564b]"><AlertTriangle size={14} /> Needs attention</div><button onClick={() => onNavigate("attention")} className="text-[11px] font-bold text-[#6957f5]">Open</button></div><div className="mt-3 flex flex-wrap gap-2">{attention.items.filter((item) => item.count > 0).map((item) => <span key={item.kind} className="inline-flex items-center gap-2 rounded-xl border border-[#f3d3cf] bg-white px-3 py-1.5 text-[11px]"><span className="text-[#5b5c66]">{item.label}</span><span className="font-bold text-[#c2564b]">{item.count}</span></span>)}</div></div>}<div className="mt-7 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><AdminMetric label="Total users" value={overview?.users ?? "-"} detail={`${overview?.active_users ?? 0} active users`} icon={Users} /><AdminMetric label="Companies" value={overview?.companies ?? "-"} detail={`${overview?.active_companies ?? 0} active tenants`} icon={Building2} tone="green" /><AdminMetric label="Stores" value={overview?.stores ?? "-"} detail={`${overview?.active_stores ?? 0} active locations`} icon={Store} tone="peach" /><AdminMetric label="Paid subscriptions" value={overview?.paid_subscriptions ?? "-"} detail={`${overview?.pending_subscriptions ?? 0} pending payment`} icon={WalletCards} tone="yellow" /></div><div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4"><AdminMetric label="Sales (30d)" value={overview ? money(Number(overview.gmv_30d || 0), overview.gmv_currency) : "-"} detail={`${overview?.orders_30d ?? 0} orders · ${overview?.orders_total ?? 0} all time`} icon={TrendingUp} tone="green" /><AdminMetric label="Plan revenue (30d)" value={overview ? money(Number(overview.platform_revenue_30d || 0), "USD") : "-"} detail={`${overview ? money(Number(overview.platform_revenue_total || 0), "USD") : "-"} all time`} icon={CircleDollarSign} tone="violet" /><AdminMetric label="Recurring (MRR)" value={overview ? money(Number(overview.mrr || 0), "USD") : "-"} detail="Active paid plans, list price" icon={BarChart3} tone="peach" /><AdminMetric label="Active users (30d)" value={overview?.active_users_30d ?? "-"} detail={`${overview?.new_users_30d ?? 0} new signups this month`} icon={Users} tone="yellow" /></div><div className="mt-5 grid gap-5 xl:grid-cols-[1.1fr_.9fr]"><section className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Latest companies</h3><p className="mt-1 text-[11px] text-[#999aa4]">Newest tenant workspaces</p></div><button onClick={() => onNavigate("companies")} className="text-[11px] font-bold text-[#6957f5]">View all</button></div><div className="mt-5 space-y-2">{companies.slice(0, 5).map((company) => <div key={company.id} className="flex items-center gap-3 rounded-xl bg-[#fafafd] px-3 py-3"><div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#ded9fb] text-[10px] font-extrabold text-[#5144c7]">{company.name.slice(0, 2).toUpperCase()}</div><div className="min-w-0 flex-1"><p className="truncate text-xs font-bold">{company.name}</p><p className="mt-1 text-[10px] text-[#999aa4]">{company.store_count} store(s) · {company.member_count} member(s)</p></div><Badge tone={company.is_active ? "green" : "red"} dot>{company.is_active ? "Active" : "Suspended"}</Badge></div>)}{companies.length === 0 && <p className="py-10 text-center text-xs text-[#999aa4]">No companies yet.</p>}</div></section><section className="rounded-2xl border border-[#e9e9ef] bg-white p-5 sm:p-6"><div className="flex items-center justify-between"><div><h3 className="text-sm font-extrabold">Recent activity</h3><p className="mt-1 text-[11px] text-[#999aa4]">Platform events and admin actions</p></div><button onClick={() => onNavigate("audit")} className="text-[11px] font-bold text-[#6957f5]">View all</button></div><div className="mt-5 space-y-4">{latest.map((item) => <div key={`${item.source}-${item.id}`} className="flex gap-3"><div className={`mt-1 h-2 w-2 shrink-0 rounded-full ${item.source === "admin" ? "bg-[#dc6b60]" : "bg-[#6957f5]"}`} /><div className="min-w-0"><p className="truncate text-xs font-bold">{item.title}</p><p className="mt-1 text-[10px] text-[#999aa4]">{item.actor_email || "system"} · {new Date(item.created_at).toLocaleString()}</p></div></div>)}{latest.length === 0 && <p className="py-10 text-center text-xs text-[#999aa4]">No activity yet.</p>}</div></section></div>{loading && <p className="mt-5 text-xs text-[#999aa4]">Refreshing platform data...</p>}</div>;}function AdminUsers({ users, onUpdate, loading, token, canManage = true }) {  const [search, setSearch] = useState("");  const [selected, setSelected] = useState(null);  const [detail, setDetail] = useState(null);  const [detailLoading, setDetailLoading] = useState(false);  const [detailError, setDetailError] = useState("");  const filtered = users.filter((user) => `${user.full_name} ${user.email}`.toLowerCase().includes(search.toLowerCase()));  const openDetail = async (user) => { setSelected(user); setDetail(null); setDetailError(""); setDetailLoading(true); try { setDetail(await api.adminUserDetail(token, user.id)); } catch (requestError) { setDetailError(requestError.message || "Could not load user"); } finally { setDetailLoading(false); } };  const exportCsv = async () => { try { downloadCsv("users.csv", await api.adminExportUsersCsv(token)); } catch (requestError) { setDetailError(requestError.message || "Could not export users"); } };  return <><AdminTablePage title="Users" description="All accounts across Chmaba." extra={<Button variant="outline" size="sm" onClick={exportCsv}>Export CSV</Button>} search={search} setSearch={setSearch} loading={loading} gridTemplate="1.6fr .5fr .8fr .7fr .8fr .7fr" minWidth={860} columns={<> <span>User</span><span>Companies</span><span>Role</span><span>Last login</span><span>Status</span><span>Action</span></>} rows={filtered.map((user) => <div key={user.id} className="grid min-w-[860px] grid-cols-[1.6fr_.5fr_.8fr_.7fr_.8fr_.7fr] items-center gap-3 border-t border-[#f0f0f3] px-4 py-4 text-xs"><button type="button" onClick={() => openDetail(user)} className="flex items-center gap-3 text-left"><div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#ded9fb] text-[10px] font-bold text-[#5144c7]">{user.full_name.slice(0, 2).toUpperCase()}</div><div><p className="font-bold hover:text-[#6957f5]">{user.full_name}</p><p className="mt-1 text-[10px] text-[#999aa4]">{user.email}</p></div></button><span className="text-[#777883]">{user.company_count}</span><span>{user.platform_role ? <Badge tone="violet">{user.platform_role}</Badge> : <span className="text-[#999aa4]">Tenant user</span>}</span><span className="text-[#777883]">{user.last_login ? new Date(user.last_login).toLocaleString() : <span className="text-[#c0c1c9]">never</span>}</span><Badge tone={user.is_active ? (user.is_email_verified ? "green" : "yellow") : "red"} dot>{user.is_active ? (user.is_email_verified ? "Active" : "Unverified") : "Suspended"}</Badge><div className="flex gap-2"><Button variant="outline" size="xs" onClick={() => openDetail(user)}>View</Button><Button variant={user.is_active ? "danger" : "soft"} size="xs" disabled={!canManage || user.platform_role === "super_admin"} onClick={() => onUpdate(user.id, { is_active: !user.is_active })}>{user.is_active ? "Suspend" : "Restore"}</Button></div></div>)} />{selected && <Modal open title={selected.full_name || "User"} description={selected.email} onClose={() => setSelected(null)} width="max-w-[760px]"><div className="space-y-5 p-5">{detailError && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{detailError}</p>}{detailLoading ? <p className="py-8 text-center text-xs text-[#999aa4]">Loading profile...</p> : detail && <><div className="grid gap-3 sm:grid-cols-4"><div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Companies</p><p className="mt-1 text-lg font-extrabold">{detail.company_count}</p></div><div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Status</p><p className="mt-1 text-xs font-bold">{detail.is_active ? (detail.is_email_verified ? "Active" : "Active · unverified") : "Suspended"}</p></div><div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Email</p><p className="mt-1 text-xs font-bold">{detail.is_email_verified ? "Verified" : "Unverified"}</p></div><div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Last login</p><p className="mt-1 text-xs font-bold">{detail.last_login ? new Date(detail.last_login).toLocaleString() : "never"}</p></div></div><div><p className="text-sm font-extrabold">Companies &amp; roles</p>{detail.memberships.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No workspace memberships.</p> : <div className="mt-2 space-y-2">{detail.memberships.map((membership) => <div key={membership.company_id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><div className="min-w-0"><p className="truncate font-bold text-[#4d4e57]">{membership.company_name}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">joined {new Date(membership.created_at).toLocaleDateString()}</p></div><div className="flex items-center gap-2"><Badge tone="violet">{membership.role}</Badge><Badge tone={membership.status === "active" ? "green" : "neutral"}>{membership.status}</Badge></div></div>)}</div>}</div><div><p className="text-sm font-extrabold">Sessions</p>{detail.sessions.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No sign-ins recorded.</p> : <div className="mt-2 space-y-2">{detail.sessions.map((session) => <div key={session.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><div className="min-w-0"><p className="truncate text-[#4d4e57]">{session.user_agent || "Unknown device"}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">{session.ip_address || "no ip"} · last used {new Date(session.last_used_at).toLocaleString()}</p></div><Badge tone={session.active ? "green" : "neutral"}>{session.active ? "active" : session.revoked_at ? "revoked" : "expired"}</Badge></div>)}</div>}</div><div><p className="text-sm font-extrabold">Recent activity</p>{detail.recent_activity.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No activity recorded.</p> : <div className="mt-2 space-y-2">{detail.recent_activity.map((item) => <div key={item.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{item.title}</span><span className="shrink-0 text-[10px] text-[#999aa4]">{new Date(item.created_at).toLocaleString()}</span></div>)}</div>}</div></>}</div></Modal>}</>;}function AdminCompanies({ companies, onUpdate, loading, token }) {  const [search, setSearch] = useState("");  const [selected, setSelected] = useState(null);  const [detailError, setDetailError] = useState("");  const filtered = companies.filter((company) => company.name.toLowerCase().includes(search.toLowerCase()));  const openDetail = (company) => setSelected(company);  const exportCsv = async () => { try { downloadCsv("companies.csv", await api.adminExportCompaniesCsv(token)); } catch (requestError) { setDetailError(requestError.message || "Could not export companies"); } };  return <><AdminTablePage title="Companies" description="Tenant workspaces and plan state." extra={<div className="flex items-center gap-3">{detailError && <span className="text-xs text-[#c2564b]">{detailError}</span>}<Button variant="outline" size="sm" onClick={exportCsv}>Export CSV</Button></div>} search={search} setSearch={setSearch} loading={loading} gridTemplate="1.5fr .6fr .7fr .8fr .8fr .7fr" minWidth={850} columns={<><span>Company</span><span>Stores</span><span>Members</span><span>Plan</span><span>Status</span><span>Action</span></>} rows={filtered.map((company) => <div key={company.id} className="grid min-w-[850px] grid-cols-[1.5fr_.6fr_.7fr_.8fr_.8fr_.7fr] items-center gap-3 border-t border-[#f0f0f3] px-4 py-4 text-xs"><button type="button" onClick={() => openDetail(company)} className="text-left"><p className="font-bold hover:text-[#6957f5]">{company.name}</p><p className="mt-1 text-[10px] text-[#999aa4]">{company.country} · {company.default_currency_code}</p></button><span>{company.store_count}</span><span>{company.member_count}</span><span className="capitalize">{company.plan_code || "-"}</span><Badge tone={company.is_active ? "green" : "red"} dot>{company.is_active ? "Active" : "Suspended"}</Badge><div className="flex gap-2"><Button variant="outline" size="xs" onClick={() => openDetail(company)}>View</Button><Button variant={company.is_active ? "danger" : "soft"} size="xs" onClick={() => onUpdate(company.id, { is_active: !company.is_active })}>{company.is_active ? "Suspend" : "Restore"}</Button></div></div>)} />{selected && <CompanyDetailModal company={selected} token={token} onClose={() => setSelected(null)} />}</>;}function AdminStores({ stores, onUpdate, loading }) {  const [search, setSearch] = useState("");  const filtered = stores.filter((store) => `${store.name} ${store.company_name}`.toLowerCase().includes(search.toLowerCase()));  return <AdminTablePage title="Stores" description="Every location across tenant workspaces." search={search} setSearch={setSearch} loading={loading} gridTemplate="1.4fr 1.2fr .6fr .8fr .8fr .8fr" minWidth={860} columns={<><span>Store</span><span>Company</span><span>Currency</span><span>Status</span><span>Directory</span><span>Action</span></>} rows={filtered.map((store) => <div key={store.id} className="grid min-w-[860px] grid-cols-[1.4fr_1.2fr_.6fr_.8fr_.8fr_.8fr] items-center gap-3 border-t border-[#f0f0f3] px-4 py-4 text-xs"><div><p className="font-bold">{store.name}</p><p className="mt-1 text-[10px] text-[#999aa4]">{store.address || "No address"}</p></div><span className="text-[#777883]">{store.company_name}</span><span className="font-bold">{store.currency_code}</span><Badge tone={store.is_active ? "green" : "red"} dot>{store.is_active ? "Active" : "Suspended"}</Badge>{store.listed_in_directory ? <span className="font-bold">Listed</span> : <span className="text-[10px] text-[#999aa4]">Not listed</span>}<div className="flex items-center gap-2"><Button variant={store.is_active ? "danger" : "soft"} size="xs" onClick={() => onUpdate(store.id, { is_active: !store.is_active })}>{store.is_active ? "Suspend" : "Restore"}</Button><Button variant="outline" size="xs" onClick={() => onUpdate(store.id, { listed_in_directory: !store.listed_in_directory })}>{store.listed_in_directory ? "Unlist" : "List"}</Button></div></div>)} />;}function AdminSubscriptions({ subscriptions, plans = [], token, notify, onRefresh, loading, canManage = false }) {
  const [filter, setFilter] = useState("all");
  const [managing, setManaging] = useState(null);
  const [action, setAction] = useState("extend");
  const [planCode, setPlanCode] = useState("");
  const [cycle, setCycle] = useState("monthly");
  const [days, setDays] = useState("30");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const filtered = filter === "all" ? subscriptions : subscriptions.filter((subscription) => subscription.status === filter);
  const activePlans = plans.filter((plan) => plan.is_active !== false);
  const canExtend = managing?.status === "active" && managing?.plan_code !== "free";
  const openManage = (row) => {
    setManaging(row);
    setAction(row.status === "active" && row.plan_code !== "free" ? "extend" : "grant");
    setPlanCode((activePlans.find((plan) => Number(plan.monthly_price) > 0) || activePlans[0])?.code || row.plan_code || "");
    setCycle("monthly");
    setDays("30");
    setReason("");
    setError("");
  };
  const submit = async () => {
    if (!managing) return;
    setBusy(true);
    setError("");
    try {
      const body = { action, reason: reason.trim() || null };
      if (action === "grant") { body.plan_code = planCode; body.billing_cycle = cycle; }
      if (action === "extend") body.days = Number(days) || 0;
      await api.adminManageCompanySubscription(token, managing.company_id, body);
      notify?.(action === "grant" ? "Plan granted" : action === "extend" ? "Plan extended" : "Plan revoked");
      setManaging(null);
      await onRefresh?.();
    } catch (requestError) {
      setError(requestError.message || "Could not change the subscription");
    } finally {
      setBusy(false);
    }
  };
  return <>
    <AdminTablePage title="Subscriptions" description="Plan status across all companies. Super admins can grant, extend or revoke a plan." loading={loading} gridTemplate="1.4fr .7fr .8fr .9fr .9fr .8fr" minWidth={820} extra={<div className="flex rounded-lg bg-[#f5f5f8] p-1">{["all", "active", "pending", "expired", "canceled"].map((value) => <button key={value} onClick={() => setFilter(value)} className={`rounded-md px-3 py-1.5 text-[10px] font-bold capitalize ${filter === value ? "bg-white text-[#4d4e57] shadow-sm" : "text-[#9697a0]"}`}>{value}</button>)}</div>} columns={<><span>Company</span><span>Plan</span><span>Status</span><span>Starts</span><span>Ends</span><span className="text-right">Actions</span></>} rows={filtered.map((subscription) => <div key={subscription.id} className="grid min-w-[820px] grid-cols-[1.4fr_.7fr_.8fr_.9fr_.9fr_.8fr] items-center gap-3 border-t border-[#f0f0f3] px-4 py-4 text-xs"><span className="font-bold">{subscription.company_name}</span><span className="capitalize">{subscription.plan_code}</span><Badge tone={subscription.status === "active" ? "green" : subscription.status === "pending" ? "yellow" : "neutral"} dot>{subscription.status}</Badge><span className="text-[#777883]">{new Date(subscription.starts_at).toLocaleDateString()}</span><span className="text-[#777883]">{subscription.ends_at ? new Date(subscription.ends_at).toLocaleDateString() : "-"}</span><span className="text-right"><Button variant="outline" size="xs" disabled={!canManage} onClick={() => openManage(subscription)}>Manage</Button></span></div>)} />
    <Modal open={Boolean(managing)} onClose={() => setManaging(null)} title="Manage subscription" description={managing ? `${managing.company_name} · currently ${managing.plan_code} (${managing.status})` : ""} width="max-w-[560px]">
      {managing && <div className="space-y-4 p-5">
        <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Action</span><Dropdown value={action} onChange={setAction} options={[{ value: "grant", label: "Grant a plan (no payment)" }, ...(canExtend ? [{ value: "extend", label: "Extend the current plan" }] : []), { value: "revoke", label: "Revoke and move to Free" }]} /></label>
        {action === "grant" && <><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Plan</span><Dropdown value={planCode} onChange={setPlanCode} options={activePlans.map((plan) => ({ value: plan.code, label: `${plan.name} · $${Number(plan.monthly_price).toFixed(2)}/mo` }))} /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Billing cycle</span><Dropdown value={cycle} onChange={setCycle} options={[{ value: "monthly", label: "Monthly" }, { value: "semi_annual", label: "Semi-annual" }, { value: "annual", label: "Annual" }]} /></label></>}
        {action === "extend" && <Field label="Additional days" type="number" min="1" max="3650" value={days} onChange={(event) => setDays(event.target.value)} />}
        {action === "revoke" && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs leading-5 text-[#a1443c]">This closes the current plan and moves the workspace to Free. Stores and staff beyond Free limits are paused; data is kept.</p>}
        <Field label="Reason (audited)" value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. support correction" />
        {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
        <div className="flex gap-2 pt-1"><Button variant="outline" className="flex-1" onClick={() => setManaging(null)} disabled={busy}>Cancel</Button><Button className="flex-1" onClick={submit} disabled={busy || (action === "grant" && !planCode) || (action === "extend" && !(Number(days) > 0))}>{busy ? "Saving..." : "Apply"}</Button></div>
      </div>}
    </Modal>
  </>;
}
function AdminAudit({ token }) {  const [rows, setRows] = useState([]);  const [source, setSource] = useState("all");  const [search, setSearch] = useState("");  const [loading, setLoading] = useState(true);  const [error, setError] = useState("");  useEffect(() => { let active = true; setLoading(true); const timer = setTimeout(async () => { try { const params = { limit: 150 }; if (source !== "all") params.source = source; if (search.trim()) params.search = search.trim(); const data = await api.adminActivity(token, params); if (active) { setRows(data); setError(""); } } catch (requestError) { if (active) setError(requestError.message || "Could not load activity"); } finally { if (active) setLoading(false); } }, search ? 300 : 0); return () => { active = false; clearTimeout(timer); }; }, [token, source, search]);  const TABS = [["all", "Everything"], ["platform", "Platform events"], ["admin", "Admin actions"]];  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Activity</h2><p className="mt-1 text-sm text-[#898a95]">Every event on the platform — signups, logins, sales, refunds, team changes — alongside platform-admin actions.</p></div></div><div className="mt-6 flex flex-wrap items-center gap-3"><div className="flex max-w-full flex-wrap gap-1 rounded-xl border border-[#e4e4eb] bg-[#f5f5f8] p-1">{TABS.map(([id, label]) => <button key={id} type="button" onClick={() => setSource(id)} className={`min-h-10 whitespace-nowrap rounded-lg px-3.5 py-2 text-xs font-bold transition sm:min-h-0 ${source === id ? "bg-[#6957f5] text-white shadow-sm" : "text-[#747580] hover:text-[#202128]"}`}>{label}</button>)}</div><div className="relative w-full max-w-[320px]"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search email, action or type..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" /></div>{loading && <span className="text-[10px] font-semibold text-[#999aa4]">Refreshing...</span>}</div>{error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}<div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white"><div className="app-scrollbar mt-5 overflow-x-auto"><table className="w-full min-w-[760px] text-left text-xs"><thead><tr className="border-b border-[#eeeeF2] text-[10px] uppercase tracking-[.12em] text-[#92939d]"><th className="px-4 py-3">Event</th><th className="px-4 py-3">Source</th><th className="px-4 py-3">Who</th><th className="px-4 py-3">Details</th><th className="px-4 py-3">Time</th></tr></thead><tbody>{rows.length === 0 ? <tr><td colSpan={5} className="px-4 py-8 text-center text-[#999aa4]">{loading ? "Loading..." : "No activity found."}</td></tr> : rows.map((row) => <tr key={`${row.source}-${row.id}`} className="border-b border-[#f0f0f3] last:border-0"><td className="px-4 py-3"><p className="font-bold text-[#3d3e47]">{row.title}</p><p className="mt-0.5 text-[10px] text-[#a1a2ab]">{row.event_type}</p></td><td className="px-4 py-3"><Badge tone={row.source === "admin" ? "red" : "violet"}>{row.source === "admin" ? "Admin" : "Platform"}</Badge></td><td className="px-4 py-3 text-[#777883]">{row.actor_email || (row.entity_type ? `entity: ${row.entity_type}` : "system")}</td><td className="max-w-[320px] truncate px-4 py-3 text-[#999aa4]">{row.details ? JSON.stringify(row.details) : "-"}</td><td className="whitespace-nowrap px-4 py-3 text-[#777883]">{new Date(row.created_at).toLocaleString()}</td></tr>)}</tbody></table></div></div></div>;}

function publicSiteBase() {
  const configured = import.meta.env.VITE_PUBLIC_SITE_URL;
  if (configured) return configured.replace(/\/$/, "");
  if (window.location.port === "5174") return "http://localhost:5173";
  // In production the CMS is on admin.chmaba.com while the library is on the
  // main origin, so "view live" must not point back at the admin host.
  if (window.location.hostname.startsWith("admin.")) {
    return `${window.location.protocol}//${window.location.hostname.slice("admin.".length)}`;
  }
  return window.location.origin;
}

function AdminGuideCategoryGlyph({ name }) {
  const Icon = { Coffee, Store, UtensilsCrossed, ShoppingCart, Smartphone, ShoppingBag, Boxes }[name] || Store;
  return <Icon size={19} />;
}

function AdminGuides({ token, notify }) {
  const [tab, setTab] = useState("guides");
  const [guides, setGuides] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [draft, setDraft] = useState(null);
  const [categoryDraft, setCategoryDraft] = useState(null);
  const [saving, setSaving] = useState(false);

  const publicBase = publicSiteBase();
  const publicUrl = (guide) => `${publicBase}/guides/${guide.category_slug}/${guide.slug}`;

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [guideRows, categoryRows] = await Promise.all([
        api.adminGuides(token),
        api.adminGuideCategories(token),
      ]);
      setGuides(Array.isArray(guideRows) ? guideRows : []);
      setCategories(Array.isArray(categoryRows) ? categoryRows : []);
    } catch (requestError) {
      setError(requestError.message || "Could not load the guides library");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token]);

  const inputClass = "h-10 w-full rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs text-[#303139] outline-none transition focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10";
  const textareaClass = "w-full rounded-xl border border-[#e4e4eb] bg-white p-3 text-xs leading-5 text-[#303139] outline-none transition focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10";
  const labelClass = "mb-1 block text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]";
  const cardClass = "rounded-2xl border border-[#e9e9ef] bg-white";

  const freshSection = () => ({ heading: "", body: "", steps: "", tip: "" });
  const splitLines = (value) => (value || "").split("\n").map((line) => line.trim()).filter(Boolean);
  const splitParagraphs = (value) => (value || "").split(/\n\s*\n/).map((line) => line.trim()).filter(Boolean);

  const newGuide = () => setDraft({
    is_new: true,
    category_id: categories[0]?.id || "",
    slug: "",
    title: "",
    summary: "",
    group_title: "Start here",
    level: "beginner",
    estimated_minutes: 10,
    hero_image_url: "",
    intro: "",
    learning_points: "",
    requirements: "",
    sections: [freshSection()],
    takeaways: "",
    seo_title: "",
    seo_description: "",
    status: "draft",
    is_featured: false,
    position: guides.length ? Math.max(...guides.map((row) => Number(row.position) || 0)) + 1 : 1,
  });

  const editGuide = (guide) => setDraft({
    ...guide,
    is_new: false,
    hero_image_url: guide.hero_image_url || "",
    intro: guide.intro || "",
    learning_points: (guide.learning_points || []).join("\n"),
    requirements: (guide.requirements || []).join("\n"),
    takeaways: (guide.takeaways || []).join("\n"),
    seo_title: guide.seo_title || "",
    seo_description: guide.seo_description || "",
    sections: (guide.sections || []).map((section) => ({
      heading: section.heading || "",
      body: (section.body || []).join("\n\n"),
      steps: (section.steps || []).join("\n"),
      tip: section.tip || "",
    })),
  });

  const setField = (field) => (event) => setDraft((current) => ({ ...current, [field]: event.target.value }));
  const setSection = (index, field, value) => setDraft((current) => ({
    ...current,
    sections: current.sections.map((section, sectionIndex) => sectionIndex === index ? { ...section, [field]: value } : section),
  }));
  const moveSection = (index, direction) => setDraft((current) => {
    const next = [...current.sections];
    const target = index + direction;
    if (target < 0 || target >= next.length) return current;
    [next[index], next[target]] = [next[target], next[index]];
    return { ...current, sections: next };
  });

  const saveGuide = async (forcedStatus) => {
    if (!draft) return;
    if (!draft.category_id) { setError("Choose a category before saving"); return; }
    if (!draft.title.trim() || !draft.summary.trim()) { setError("A title and summary are required"); return; }
    const sections = draft.sections
      .map((section) => ({
        heading: section.heading.trim(),
        body: splitParagraphs(section.body),
        steps: splitLines(section.steps),
        tip: section.tip.trim() || null,
      }))
      .filter((section) => section.heading);
    if (sections.length === 0) { setError("Add at least one section with a heading"); return; }
    const body = {
      category_id: draft.category_id,
      slug: draft.slug.trim() || null,
      title: draft.title.trim(),
      summary: draft.summary.trim(),
      group_title: draft.group_title.trim() || "Start here",
      level: draft.level,
      estimated_minutes: Math.max(1, Number(draft.estimated_minutes) || 10),
      hero_image_url: draft.hero_image_url.trim() || null,
      intro: draft.intro,
      learning_points: splitLines(draft.learning_points),
      requirements: splitLines(draft.requirements),
      sections,
      takeaways: splitLines(draft.takeaways),
      seo_title: draft.seo_title.trim() || null,
      seo_description: draft.seo_description.trim() || null,
      status: forcedStatus || draft.status,
      is_featured: Boolean(draft.is_featured),
      position: Number(draft.position) || 0,
    };
    setSaving(true);
    setError("");
    try {
      if (draft.is_new) {
        await api.adminCreateGuide(token, body);
        notify?.(body.status === "published" ? "Guide published" : "Guide saved as draft");
      } else {
        await api.adminUpdateGuide(token, draft.id, body);
        notify?.(body.status === "published" ? "Guide updated and live" : "Guide updated");
      }
      setDraft(null);
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not save the guide");
    } finally {
      setSaving(false);
    }
  };

  const quickStatus = async (guide, nextStatus) => {
    try {
      await api.adminUpdateGuide(token, guide.id, { status: nextStatus });
      notify?.(nextStatus === "published" ? "Guide published" : nextStatus === "archived" ? "Guide archived" : "Guide moved to draft");
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not update the guide");
    }
  };

  const removeGuide = async (guide) => {
    if (!window.confirm(`Delete “${guide.title}”? The public page will stop working. Archive it instead if you may need it again.`)) return false;
    try {
      await api.adminDeleteGuide(token, guide.id);
      notify?.("Guide deleted");
      await load();
      return true;
    } catch (requestError) {
      setError(requestError.message || "Could not delete the guide");
      return false;
    }
  };

  const newCategory = () => setCategoryDraft({ is_new: true, slug: "", name: "", description: "", icon: "Coffee", accent: "#b46b3e", position: categories.length + 1, is_active: true });
  const editCategory = (category) => setCategoryDraft({ ...category, is_new: false });

  const saveCategory = async () => {
    if (!categoryDraft.name.trim()) { setError("A category name is required"); return; }
    setSaving(true);
    setError("");
    const body = {
      slug: categoryDraft.slug.trim() || null,
      name: categoryDraft.name.trim(),
      description: categoryDraft.description.trim(),
      icon: categoryDraft.icon,
      accent: categoryDraft.accent,
      position: Number(categoryDraft.position) || 0,
      is_active: Boolean(categoryDraft.is_active),
    };
    try {
      if (categoryDraft.is_new) {
        await api.adminCreateGuideCategory(token, body);
        notify?.("Category created");
      } else {
        await api.adminUpdateGuideCategory(token, categoryDraft.id, body);
        notify?.("Category updated");
      }
      setCategoryDraft(null);
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not save the category");
    } finally {
      setSaving(false);
    }
  };

  const removeCategory = async (category) => {
    if (!window.confirm(`Delete “${category.name}”? If it still contains guides the API will refuse.`)) return;
    try {
      await api.adminDeleteGuideCategory(token, category.id);
      notify?.("Category deleted");
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not delete the category");
    }
  };

  if (draft) {
    const published = draft.status === "published" && !draft.is_new;
    return <div className="mx-auto max-w-[1200px] p-5 lg:p-8">
      <AdminPageHeader
        title={draft.is_new ? "New guide" : `Edit guide`}
        description={draft.is_new ? "Write a step-by-step setup guide. Drafts stay private until published." : `${draft.title || "Untitled guide"} · ${draft.slug || "slug will be generated"}`}
        actions={<>
          <Button variant="outline" onClick={() => { setDraft(null); setError(""); }}><ArrowLeft size={15} /> Back to guides</Button>
          {published && <Button variant="outline" onClick={() => window.open(publicUrl(draft), "_blank")}>Open live page <ExternalLink size={14} /></Button>}
          <Button variant="soft" onClick={() => saveGuide("draft")} disabled={saving}>{saving ? "Saving..." : "Save draft"}</Button>
          <Button onClick={() => saveGuide("published")} disabled={saving}>{saving ? "Publishing..." : "Publish"}</Button>
        </>}
      />
      {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <div className="space-y-5">
          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">The basics</h3>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label className="sm:col-span-2"><span className={labelClass}>Title</span><input className={inputClass} value={draft.title} onChange={setField("title")} placeholder="Ring up your first coffee sale" /></label>
              <label className="sm:col-span-2"><span className={labelClass}>Summary</span><textarea rows={3} className={textareaClass} value={draft.summary} onChange={setField("summary")} placeholder="One or two sentences that tell the reader what they will finish." /></label>
              <label><span className={labelClass}>Category</span><select className={inputClass} value={draft.category_id} onChange={setField("category_id")}>{categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
              <label><span className={labelClass}>Stage</span><input className={inputClass} value={draft.group_title} onChange={setField("group_title")} list="guide-stages" placeholder="Start here" /><datalist id="guide-stages">{[...new Set([...guides.map((guide) => guide.group_title), "Start here", "Set up your menu", "Sell every day", "Run your shop", "Train & go live"])].map((stage) => <option key={stage} value={stage} />)}</datalist></label>
              <label><span className={labelClass}>Slug</span><input className={inputClass} value={draft.slug} onChange={setField("slug")} placeholder="ring-up-your-first-sale" /></label>
              <label><span className={labelClass}>Level</span><select className={inputClass} value={draft.level} onChange={setField("level")}><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></label>
              <label><span className={labelClass}>Reading time (minutes)</span><input type="number" min="1" className={inputClass} value={draft.estimated_minutes} onChange={setField("estimated_minutes")} /></label>
              <label><span className={labelClass}>Position</span><input type="number" className={inputClass} value={draft.position} onChange={setField("position")} /></label>
            </div>
            <label className="mt-3 block"><span className={labelClass}>Intro (blank line between paragraphs)</span><textarea rows={4} className={textareaClass} value={draft.intro} onChange={setField("intro")} /></label>
          </section>

          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">Guide sections</h3>
            <p className="mt-1 text-xs text-[#92939d]">Each section is one step in the player. Body paragraphs are separated by a blank line; steps are one per line.</p>
            <div className="mt-4 space-y-4">
              {draft.sections.map((section, index) => <div key={index} className="rounded-xl border border-[#ececf3] bg-[#fcfcfd] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Step {index + 1}</p>
                  <div className="flex items-center gap-1">
                    <IconButton label="Move step up" onClick={() => moveSection(index, -1)} disabled={index === 0}><ArrowUpRight size={14} className="-rotate-45" /></IconButton>
                    <IconButton label="Move step down" onClick={() => moveSection(index, 1)} disabled={index === draft.sections.length - 1}><ArrowUpRight size={14} className="rotate-45" /></IconButton>
                    <IconButton label="Remove step" onClick={() => setDraft((current) => ({ ...current, sections: current.sections.filter((_, sectionIndex) => sectionIndex !== index) }))} disabled={draft.sections.length === 1}><Trash2 size={14} /></IconButton>
                  </div>
                </div>
                <label className="mt-3 block"><span className={labelClass}>Heading</span><input className={inputClass} value={section.heading} onChange={(event) => setSection(index, "heading", event.target.value)} /></label>
                <label className="mt-3 block"><span className={labelClass}>Body</span><textarea rows={4} className={textareaClass} value={section.body} onChange={(event) => setSection(index, "body", event.target.value)} /></label>
                <label className="mt-3 block"><span className={labelClass}>Action steps (one per line)</span><textarea rows={4} className={textareaClass} value={section.steps} onChange={(event) => setSection(index, "steps", event.target.value)} /></label>
                <label className="mt-3 block"><span className={labelClass}>Tip (optional)</span><input className={inputClass} value={section.tip} onChange={(event) => setSection(index, "tip", event.target.value)} /></label>
              </div>)}
            </div>
            <Button variant="outline" className="mt-4" onClick={() => setDraft((current) => ({ ...current, sections: [...current.sections, freshSection()] }))}><Plus size={14} /> Add section</Button>
          </section>

          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">Outcomes and takeaways</h3>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label><span className={labelClass}>What you will learn (one per line)</span><textarea rows={5} className={textareaClass} value={draft.learning_points} onChange={setField("learning_points")} /></label>
              <label><span className={labelClass}>Before you start (one per line)</span><textarea rows={5} className={textareaClass} value={draft.requirements} onChange={setField("requirements")} /></label>
              <label className="sm:col-span-2"><span className={labelClass}>Takeaways (one per line)</span><textarea rows={4} className={textareaClass} value={draft.takeaways} onChange={setField("takeaways")} /></label>
            </div>
          </section>

          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">Search preview</h3>
            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label><span className={labelClass}>SEO title</span><input className={inputClass} value={draft.seo_title} onChange={setField("seo_title")} /></label>
              <label><span className={labelClass}>SEO description</span><input className={inputClass} value={draft.seo_description} onChange={setField("seo_description")} /></label>
            </div>
          </section>
        </div>

        <aside className="space-y-5">
          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">Publishing</h3>
            <label className="mt-4 block"><span className={labelClass}>Status</span><select className={inputClass} value={draft.status} onChange={setField("status")}><option value="draft">Draft — private</option><option value="published">Published — live</option><option value="archived">Archived — hidden</option></select></label>
            <label className="mt-3 flex items-center gap-2 text-xs font-semibold text-[#4f5059]"><input type="checkbox" checked={Boolean(draft.is_featured)} onChange={(event) => setDraft((current) => ({ ...current, is_featured: event.target.checked }))} /> Feature on the guides index</label>
            <label className="mt-3 block"><span className={labelClass}>Hero image URL (optional)</span><input className={inputClass} value={draft.hero_image_url} onChange={setField("hero_image_url")} placeholder="https://..." /></label>
            <p className="mt-3 text-[11px] leading-5 text-[#92939d]">Sections become steps. The public reader shows one step at a time and saves progress in the reader's browser.</p>
          </section>
          <section className={`${cardClass} p-5`}>
            <h3 className="text-sm font-extrabold">Preview</h3>
            <p className="mt-2 text-xs leading-5 text-[#92939d]">{draft.is_new ? "Save the guide before previewing it on the public site." : draft.status === "published" ? "This guide is live. Open the page to check the reader." : "Drafts are not visible on the public site. Publish to preview the live page."}</p>
            {!draft.is_new && draft.status === "published" && <Button variant="outline" className="mt-3 w-full" onClick={() => window.open(publicUrl(draft), "_blank")}>Open public guide <ExternalLink size={14} /></Button>}
            {!draft.is_new && <Button variant="danger" className="mt-3 w-full" onClick={async () => { const row = guides.find((guide) => guide.id === draft.id); if (row && await removeGuide(row)) setDraft(null); }}><Trash2 size={14} /> Delete guide</Button>}
          </section>
        </aside>
      </div>
    </div>;
  }

  const filteredGuides = guides.filter((guide) => {
    if (status !== "all" && guide.status !== status) return false;
    if (categoryFilter !== "all" && guide.category_id !== categoryFilter) return false;
    const query = search.trim().toLowerCase();
    if (!query) return true;
    return `${guide.title} ${guide.summary} ${guide.slug} ${guide.category_name}`.toLowerCase().includes(query);
  });

  const publishedCount = guides.filter((guide) => guide.status === "published").length;
  const draftCount = guides.filter((guide) => guide.status === "draft").length;
  const tabs = [["guides", `Guides · ${guides.length}`], ["categories", `Categories · ${categories.length}`]];

  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <AdminPageHeader
      title="User guides"
      description="Write, publish and organise the public step-by-step setup library at /guides."
      actions={<>
        <Button variant="outline" onClick={() => window.open(`${publicBase}/guides`, "_blank")}>View public library <ExternalLink size={14} /></Button>
        {tab === "guides" ? <Button onClick={newGuide}><Plus size={15} /> New guide</Button> : <Button onClick={newCategory}><Plus size={15} /> New category</Button>}
      </>}
    >
      <div className="mt-3 inline-flex rounded-xl border border-[#e4e4eb] bg-[#f5f5f8] p-1">{tabs.map(([id, label]) => <button key={id} type="button" onClick={() => setTab(id)} className={`rounded-lg px-3.5 py-2 text-xs font-bold transition ${tab === id ? "bg-[#6957f5] text-white shadow-sm" : "text-[#747580] hover:text-[#202128]"}`}>{label}</button>)}</div>
    </AdminPageHeader>

    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

    {tab === "guides" ? <>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[["Guides", guides.length, "in the library", BookOpen], ["Published", publishedCount, "visible on the public site", CheckCircle2], ["Drafts", draftCount, "private until published", Pencil], ["Categories", categories.length, "business setup paths", Store]].map(([label, value, detail, Icon]) => <div key={label} className="rounded-2xl border border-[#e9e9ef] bg-white p-4"><div className="flex items-start justify-between"><div><p className="text-[11px] font-semibold text-[#858690]">{label}</p><p className="mt-1.5 text-2xl font-extrabold tracking-[-.05em]">{value}</p></div><span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Icon size={16} /></span></div><p className="mt-2 text-[10px] text-[#a1a2ab]">{detail}</p></div>)}
      </div>

      <div className="mt-5 flex flex-col gap-3 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:flex-row sm:items-center">
        <div className="relative min-w-0 flex-1"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search title, summary or slug..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" /></div>
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="h-10 rounded-xl border border-[#e3e3ea] bg-white px-3 text-xs font-semibold text-[#4f5059]"><option value="all">All statuses</option><option value="published">Published</option><option value="draft">Draft</option><option value="archived">Archived</option></select>
        <select value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)} className="h-10 rounded-xl border border-[#e3e3ea] bg-white px-3 text-xs font-semibold text-[#4f5059]"><option value="all">All categories</option>{categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select>
        {loading && <span className="text-[10px] font-semibold text-[#999aa4]">Refreshing...</span>}
      </div>

      <div className={`${cardClass} mt-5 overflow-hidden`}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[980px] text-left text-xs">
            <thead><tr className="border-b border-[#eeeeF2] text-[10px] uppercase tracking-[.12em] text-[#92939d]"><th className="px-4 py-3">Guide</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Stage</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Steps</th><th className="px-4 py-3">Views</th><th className="px-4 py-3">Updated</th><th className="px-4 py-3">Actions</th></tr></thead>
            <tbody>{filteredGuides.length === 0 ? <tr><td colSpan={8} className="px-4 py-10 text-center text-[#999aa4]">{loading ? "Loading guides..." : "No guides match this filter."}</td></tr> : filteredGuides.map((guide) => <tr key={guide.id} className="border-b border-[#f0f0f3] last:border-0">
              <td className="max-w-[360px] px-4 py-3"><button type="button" onClick={() => editGuide(guide)} className="text-left"><p className="truncate font-bold text-[#303139] hover:text-[#6957f5]">{guide.title}</p><p className="mt-0.5 truncate text-[10px] text-[#a1a2ab]">/guides/{guide.category_slug}/{guide.slug}</p></button></td>
              <td className="px-4 py-3 text-[#777883]">{guide.category_name}</td>
              <td className="px-4 py-3 text-[#777883]">{guide.group_title}</td>
              <td className="px-4 py-3"><Badge tone={guide.status === "published" ? "green" : guide.status === "draft" ? "yellow" : "neutral"} dot>{guide.status}</Badge></td>
              <td className="px-4 py-3 text-[#777883]">{(guide.sections || []).length}</td>
              <td className="px-4 py-3 text-[#777883]">{Number(guide.view_count || 0).toLocaleString()}</td>
              <td className="whitespace-nowrap px-4 py-3 text-[#999aa4]">{new Date(guide.updated_at).toLocaleDateString()}</td>
              <td className="px-4 py-3"><div className="flex items-center gap-1.5">
                <Button variant="outline" size="xs" onClick={() => editGuide(guide)}>Edit</Button>
                {guide.status === "published" ? <Button variant="ghost" size="xs" onClick={() => window.open(publicUrl(guide), "_blank")}>View</Button> : <Button variant="ghost" size="xs" onClick={() => quickStatus(guide, "published")}>Publish</Button>}
                {guide.status === "published" ? <Button variant="ghost" size="xs" onClick={() => quickStatus(guide, "draft")}>Unpublish</Button> : null}
                <IconButton label="Delete guide" onClick={() => removeGuide(guide)}><Trash2 size={14} /></IconButton>
              </div></td>
            </tr>)}</tbody>
          </table>
        </div>
      </div>
    </> : <>
      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {categories.map((category) => <div key={category.id} className={`${cardClass} p-5`}>
          <div className="flex items-start justify-between gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl text-white" style={{ backgroundColor: category.accent || "#b46b3e" }}><AdminGuideCategoryGlyph name={category.icon} /></span>
            <Badge tone={category.is_active ? "green" : "neutral"} dot>{category.is_active ? "Active" : "Hidden"}</Badge>
          </div>
          <p className="mt-4 text-sm font-extrabold">{category.name}</p>
          <p className="mt-1 text-[10px] font-semibold text-[#a1a2ab]">/guides/{category.slug}</p>
          <p className="mt-2 min-h-[40px] text-xs leading-5 text-[#898a95]">{category.description || "No description yet."}</p>
          <div className="mt-4 flex items-center justify-between border-t border-[#f0f0f3] pt-3">
            <span className="text-[10px] font-bold text-[#92939d]">{category.guide_count} guide(s) · position {category.position}</span>
            <div className="flex gap-1"><Button variant="outline" size="xs" onClick={() => editCategory(category)}>Edit</Button><Button variant="ghost" size="xs" onClick={() => removeCategory(category)}>Delete</Button></div>
          </div>
        </div>)}
        <button type="button" onClick={newCategory} className="flex min-h-[190px] flex-col items-center justify-center rounded-2xl border border-dashed border-[#dcdce6] bg-[#fafafd] p-5 text-center transition hover:border-[#b9afff] hover:bg-[#f7f5ff]"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#f0efff] text-[#6957f5]"><Plus size={18} /></span><span className="mt-3 text-sm font-extrabold text-[#4f5059]">New category</span><span className="mt-1 text-xs text-[#92939d]">Add another business setup path.</span></button>
      </div>
      <p className="mt-4 text-[11px] leading-5 text-[#92939d]">A category appears publicly only when it is active and contains at least one published guide. Deleting a category with guides is refused so the content cannot disappear by accident.</p>
    </>}

    <Modal open={Boolean(categoryDraft)} onClose={() => setCategoryDraft(null)} title={categoryDraft?.is_new ? "New category" : "Edit category"} description="Categories group setup paths such as Coffee shop, Restaurant or Mart." width="max-w-xl">
      {categoryDraft && <div className="grid gap-3 sm:grid-cols-2">
        <label className="sm:col-span-2"><span className={labelClass}>Name</span><input className={inputClass} value={categoryDraft.name} onChange={(event) => setCategoryDraft((current) => ({ ...current, name: event.target.value }))} placeholder="Coffee shop" /></label>
        <label><span className={labelClass}>Slug</span><input className={inputClass} value={categoryDraft.slug} onChange={(event) => setCategoryDraft((current) => ({ ...current, slug: event.target.value }))} placeholder="coffee-shop" /></label>
        <label><span className={labelClass}>Position</span><input type="number" className={inputClass} value={categoryDraft.position} onChange={(event) => setCategoryDraft((current) => ({ ...current, position: event.target.value }))} /></label>
        <label className="sm:col-span-2"><span className={labelClass}>Description</span><textarea rows={3} className={textareaClass} value={categoryDraft.description} onChange={(event) => setCategoryDraft((current) => ({ ...current, description: event.target.value }))} /></label>
        <label><span className={labelClass}>Icon</span><select className={inputClass} value={categoryDraft.icon} onChange={(event) => setCategoryDraft((current) => ({ ...current, icon: event.target.value }))}>{["Coffee", "Store", "UtensilsCrossed", "ShoppingCart", "Smartphone", "ShoppingBag", "Boxes"].map((icon) => <option key={icon} value={icon}>{icon}</option>)}</select></label>
        <label><span className={labelClass}>Accent</span><div className="flex items-center gap-2"><input type="color" value={categoryDraft.accent} onChange={(event) => setCategoryDraft((current) => ({ ...current, accent: event.target.value }))} className="h-10 w-12 cursor-pointer rounded-lg border border-[#e4e4eb] bg-white p-1" /><input className={inputClass} value={categoryDraft.accent} onChange={(event) => setCategoryDraft((current) => ({ ...current, accent: event.target.value }))} /></div></label>
        <label className="flex items-center gap-2 pt-5 text-xs font-semibold sm:col-span-2"><input type="checkbox" checked={Boolean(categoryDraft.is_active)} onChange={(event) => setCategoryDraft((current) => ({ ...current, is_active: event.target.checked }))} /> Active — show this category publicly when it has published guides</label>
        {error && <p className="sm:col-span-2 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
        <div className="flex gap-2 pt-1 sm:col-span-2"><Button variant="outline" className="flex-1" onClick={() => setCategoryDraft(null)} disabled={saving}>Cancel</Button><Button className="flex-1" onClick={saveCategory} disabled={saving}>{saving ? "Saving..." : "Save category"}</Button></div>
      </div>}
    </Modal>
  </div>;
}

function AdminHelpContent({ token, notify }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [previewVertical, setPreviewVertical] = useState("general");
  const [previewLanguage, setPreviewLanguage] = useState("en");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setRows(await api.adminHelpArticles(token));
    } catch (requestError) {
      setError(requestError.message || "Could not load help content");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token]);

  const newDraft = () => setDraft({
    is_new: true, id: "", section_id: "general", section_title: "General", section_title_km: "",
    section_blurb: "", section_blurb_km: "", title: "", title_km: "", steps: "", steps_km: "",
    tip: "", tip_km: "", verticals: "general", roles: "owner,manager", position: 0, is_active: true,
  });
  const editDraft = (row) => setDraft({
    ...row, is_new: false,
    section_title_km: row.section_title_km || "", section_blurb_km: row.section_blurb_km || "",
    title_km: row.title_km || "", steps_km: (row.steps_km || []).join("\n"), tip_km: row.tip_km || "",
    steps: (row.steps || []).join("\n"), verticals: (row.verticals || []).join(", "), roles: (row.roles || []).join(", "),
  });

  const set = (field) => (event) => setDraft((current) => ({ ...current, [field]: event.target.value }));
  const splitList = (value) => value.split(",").map((item) => item.trim()).filter(Boolean);
  const splitLines = (value) => value.split("\n").map((item) => item.trim()).filter(Boolean);

  const save = async () => {
    const steps = splitLines(draft.steps);
    if (!draft.title.trim() || steps.length === 0) {
      setError("A title and at least one step are required");
      return;
    }
    const stepsKm = splitLines(draft.steps_km);
    const body = {
      section_id: draft.section_id.trim() || "general",
      section_title: draft.section_title.trim() || "General",
      section_title_km: draft.section_title_km.trim() || null,
      section_blurb: draft.section_blurb.trim() || " ",
      section_blurb_km: draft.section_blurb_km.trim() || null,
      title: draft.title.trim(),
      title_km: draft.title_km.trim() || null,
      steps,
      steps_km: stepsKm.length ? stepsKm : null,
      tip: draft.tip.trim() || null,
      tip_km: draft.tip_km.trim() || null,
      verticals: splitList(draft.verticals),
      roles: splitList(draft.roles),
      position: Number(draft.position) || 0,
      is_active: draft.is_active !== false,
    };
    setSaving(true);
    setError("");
    try {
      if (draft.is_new) {
        await api.adminCreateHelpArticle(token, { id: draft.id.trim(), ...body });
        notify?.("Help article created");
      } else {
        await api.adminUpdateHelpArticle(token, draft.id, body);
        notify?.("Help article updated");
      }
      setDraft(null);
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not save the article");
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (row) => {
    try {
      await api.adminUpdateHelpArticle(token, row.id, { is_active: !row.is_active });
      notify?.(row.is_active ? "Help article deactivated" : "Help article restored");
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not update status");
    }
  };

  const inputClass = "h-10 w-full rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs text-[#303139] outline-none";
  const textareaClass = "w-full rounded-xl border border-[#e4e4eb] bg-white p-3 text-xs text-[#303139] outline-none";
  const labelClass = "mb-1 block text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]";

  return <div className="mx-auto max-w-[1200px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Help content</h2>
        <p className="mt-1 text-sm text-[#898a95]">Edit the in-app guides. Changes apply to the help center and the assistant immediately.</p>
      </div>
      <Button onClick={newDraft}>New article</Button>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

    {draft && <section className="mt-6 rounded-2xl border border-[#e9e9ef] bg-white p-5">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-extrabold">{draft.is_new ? "New article" : `Edit ${draft.id}`}</h3>
        <button onClick={() => setDraft(null)} className="text-[11px] font-bold text-[#777883] hover:text-[#303139]">Cancel</button>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {draft.is_new && <label><span className={labelClass}>Id (slug)</span><input className={inputClass} value={draft.id} onChange={set("id")} placeholder="inventory.restock" /></label>}
        <label><span className={labelClass}>Section id</span><input className={inputClass} value={draft.section_id} onChange={set("section_id")} /></label>
        <label><span className={labelClass}>Section title</span><input className={inputClass} value={draft.section_title} onChange={set("section_title")} /></label>
        <label><span className={labelClass}>Section title (Khmer)</span><input className={inputClass} value={draft.section_title_km} onChange={set("section_title_km")} /></label>
        <label><span className={labelClass}>Section blurb</span><input className={inputClass} value={draft.section_blurb} onChange={set("section_blurb")} /></label>
        <label><span className={labelClass}>Section blurb (Khmer)</span><input className={inputClass} value={draft.section_blurb_km} onChange={set("section_blurb_km")} /></label>
        <label><span className={labelClass}>Title</span><input className={inputClass} value={draft.title} onChange={set("title")} /></label>
        <label><span className={labelClass}>Title (Khmer)</span><input className={inputClass} value={draft.title_km} onChange={set("title_km")} /></label>
        <label className="sm:col-span-2"><span className={labelClass}>Steps (one per line)</span><textarea rows={5} className={textareaClass} value={draft.steps} onChange={set("steps")} /></label>
        <label className="sm:col-span-2"><span className={labelClass}>Steps (Khmer, one per line)</span><textarea rows={4} className={textareaClass} value={draft.steps_km} onChange={set("steps_km")} /></label>
        <label><span className={labelClass}>Tip</span><input className={inputClass} value={draft.tip} onChange={set("tip")} /></label>
        <label><span className={labelClass}>Tip (Khmer)</span><input className={inputClass} value={draft.tip_km} onChange={set("tip_km")} /></label>
        <label><span className={labelClass}>Verticals (comma-separated)</span><input className={inputClass} value={draft.verticals} onChange={set("verticals")} /></label>
        <label><span className={labelClass}>Roles (comma-separated)</span><input className={inputClass} value={draft.roles} onChange={set("roles")} /></label>
        <label><span className={labelClass}>Position</span><input className={inputClass} value={draft.position} onChange={set("position")} /></label>
        <label className="flex items-center gap-2 pt-5 text-xs font-semibold"><input type="checkbox" checked={draft.is_active !== false} onChange={(event) => setDraft((current) => ({ ...current, is_active: event.target.checked }))} /> Active</label>
      </div>
      {(() => {
        const km = previewLanguage === "km";
        const previewTitle = (km ? draft.title_km : "") || draft.title || "(untitled)";
        const previewSteps = splitLines(km ? (draft.steps_km || "") : (draft.steps || ""));
        const previewTip = (km ? draft.tip_km : "") || draft.tip;
        const applies = splitList(draft.verticals).includes(previewVertical);
        return (
          <div className="mt-4 rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-4">
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Preview</p>
              <select value={previewVertical} onChange={(event) => setPreviewVertical(event.target.value)} className="h-8 rounded-lg border border-[#e4e4eb] bg-white px-2 text-[10px] font-semibold text-[#4f5059]">
                {["general", "coffee", "restaurant", "mart", "electronics", "shop"].map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
              <select value={previewLanguage} onChange={(event) => setPreviewLanguage(event.target.value)} className="h-8 rounded-lg border border-[#e4e4eb] bg-white px-2 text-[10px] font-semibold text-[#4f5059]">
                <option value="en">EN</option>
                <option value="km">ខ្មែរ</option>
              </select>
              <span className={`text-[10px] font-semibold ${applies ? "text-[#4f8b32]" : "text-[#c2564b]"}`}>{applies ? "Shown for this business type" : "Hidden for this business type"}</span>
            </div>
            <div className="mt-3 rounded-2xl border border-[#e9e9ef] bg-white p-4">
              <p className="text-sm font-extrabold text-[#202128]">{previewTitle}</p>
              <ol className="mt-3 space-y-1.5">
                {previewSteps.map((step, index) => (
                  <li key={index} className="flex gap-2 text-[11px] leading-5 text-[#5d5e68]">
                    <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#ece9ff] text-[9px] font-extrabold text-[#6957f5]">{index + 1}</span>
                    <span>{step}</span>
                  </li>
                ))}
              </ol>
              {previewTip && <p className="mt-3 rounded-lg border border-[#e6e5f3] bg-[#faf9ff] p-2 text-[10px] leading-4 text-[#696a76]">Tip: {previewTip}</p>}
            </div>
          </div>
        );
      })()}
      <div className="mt-4 flex items-center gap-3">
        <Button onClick={save} disabled={saving}>{saving ? "Saving..." : "Save"}</Button>
        <span className="text-[10px] text-[#92939d]">Title and at least one step are required. Khmer fields fall back to English when empty.</span>
      </div>
    </section>}

    <div className="mt-6 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
      <div className="flex items-center justify-between border-b border-[#eeeeF2] px-4 py-3">
        <p className="text-sm font-extrabold">Articles</p>
        <p className="text-[10px] text-[#92939d]">{rows.length} total</p>
      </div>
      {loading ? <p className="p-6 text-sm text-[#92939d]">Loading...</p> : rows.map((row) => <div key={row.id} className="flex flex-col gap-2 border-t border-[#f0f0f3] px-4 py-3 text-xs sm:flex-row sm:items-center sm:gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${row.is_active ? "bg-[#76bc4b]" : "bg-[#c8c9d0]"}`} />
          <span className="min-w-0 flex-1">
            <span className="block break-words font-bold" title={row.title}>{row.title}</span>
            <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[10px] text-[#777883]">
              <span className="break-all" title={row.id}>{row.id}</span>
              <span className="hidden sm:inline">{row.section_id}</span>
            </span>
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5 pl-5 sm:pl-0">
          <button onClick={() => editDraft(row)} className="min-h-9 rounded-lg border border-[#e4e4eb] px-2.5 py-1 text-[10px] font-bold text-[#62636d] hover:border-[#bdb9ee] hover:text-[#6957f5]">Edit</button>
          <button onClick={() => toggleActive(row)} className="min-h-9 rounded-lg border border-[#e4e4eb] px-2.5 py-1 text-[10px] font-bold text-[#62636d] hover:border-[#bdb9ee] hover:text-[#6957f5]">{row.is_active ? "Deactivate" : "Restore"}</button>
        </div>
      </div>)}
    </div>
  </div>;
}

const TICKET_BADGE = {
  open: "bg-[#fff6df] text-[#ad7d1c]",
  pending: "bg-[#eaf4ff] text-[#3579b8]",
  resolved: "bg-[#edf9e4] text-[#4f8b32]",
  closed: "bg-[#f1f1f5] text-[#686974]",
};

const SUPPORT_MAX_ATTACHMENTS = 5;
const SUPPORT_MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024;
const SUPPORT_IMAGE_ACCEPT = "image/png,image/jpeg,image/webp,image/gif";

function SupportAttachmentPicker({ items, onChange, disabled }) {
  const inputRef = useRef(null);
  const pick = (event) => {
    const chosen = Array.from(event.target.files || []);
    event.target.value = "";
    if (!chosen.length) return;
    const next = [...items];
    for (const file of chosen) {
      if (next.length >= SUPPORT_MAX_ATTACHMENTS) break;
      if (file.size > SUPPORT_MAX_ATTACHMENT_BYTES) continue;
      next.push({ file, url: URL.createObjectURL(file) });
    }
    onChange(next);
  };
  const remove = (index) => {
    const item = items[index];
    if (item?.url) URL.revokeObjectURL(item.url);
    onChange(items.filter((_, position) => position !== index));
  };
  return <div className="mt-1.5">
    <div className="flex flex-wrap items-center gap-2">
      {items.map((item, index) => <span key={item.url} className="relative inline-block">
        <img src={item.url} alt="" className="h-12 w-12 rounded-lg border border-[#e4e4eb] object-cover" />
        <button type="button" onClick={() => remove(index)} disabled={disabled} className="absolute -right-1.5 -top-1.5 flex h-4 w-4 items-center justify-center rounded-full bg-[#17181c] text-white disabled:opacity-50"><X size={10} /></button>
      </span>)}
      {items.length < SUPPORT_MAX_ATTACHMENTS && <button type="button" disabled={disabled} onClick={() => inputRef.current?.click()} className="flex h-12 items-center gap-1.5 rounded-lg border border-dashed border-[#d9d9e3] px-3 text-[11px] font-semibold text-[#6957f5] disabled:opacity-50"><ImagePlus size={14} /> Add image</button>}
    </div>
    <p className="mt-1 text-[10px] text-[#92939d]">{items.length}/{SUPPORT_MAX_ATTACHMENTS} images · up to 5MB each</p>
    <input ref={inputRef} type="file" accept={SUPPORT_IMAGE_ACCEPT} multiple className="hidden" onChange={pick} />
  </div>;
}

function SupportAttachmentStrip({ items }) {
  if (!items?.length) return null;
  return <div className="mt-2 flex flex-wrap gap-2">
    {items.map((item) => <a key={item.id} href={item.url} target="_blank" rel="noreferrer" title={item.original_filename || "Attachment"}>
      <img src={item.url} alt={item.original_filename || "Attachment"} className="h-16 w-16 rounded-lg border border-black/5 object-cover" />
    </a>)}
  </div>;
}

function AdminSupportTickets({ token, notify, onOpenTicket }) {
  const [tickets, setTickets] = useState([]);
  const [filter, setFilter] = useState("open");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setTickets(await api.adminSupportTickets(token, filter === "all" ? "" : filter));
    } catch (requestError) {
      setError(requestError.message || "Could not load support tickets");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, filter]);

  return <div className="mt-6 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#eeeeF2] px-4 py-3">
      <p className="text-sm font-extrabold">Support requests</p>
      <div className="flex flex-wrap items-center gap-1.5">
        {["open", "pending", "resolved", "closed", "all"].map((value) => (
          <button key={value} onClick={() => setFilter(value)} className={`rounded-lg px-2.5 py-1 text-[10px] font-bold capitalize ${filter === value ? "bg-[#6957f5] text-white" : "border border-[#e4e4eb] text-[#62636d] hover:border-[#bdb9ee]"}`}>{value}</button>
        ))}
      </div>
    </div>
    {error && <p className="border-b border-[#f0f0f3] px-4 py-2 text-[11px] text-[#c2564b]">{error}</p>}
    {loading
      ? <p className="p-6 text-xs text-[#92939d]">Loading...</p>
      : tickets.length === 0
        ? <p className="p-6 text-xs text-[#92939d]">No {filter === "all" ? "" : `${filter} `}tickets.</p>
        : tickets.map((ticket) => (
          <button key={ticket.id} onClick={() => onOpenTicket(ticket.id)} className="flex w-full items-center gap-3 border-t border-[#f0f0f3] px-4 py-3 text-left text-xs hover:bg-[#fafafd]">
            <span className="shrink-0 font-mono text-[10px] text-[#777883]">{ticket.reference}</span>
            <span className="min-w-0 flex-1 truncate" title={ticket.question}>{ticket.question}</span>
            <span className={`shrink-0 rounded-full px-2 py-0.5 text-[9px] font-bold capitalize ${TICKET_BADGE[ticket.status] || "bg-[#f1f1f5] text-[#686974]"}`}>{ticket.status}</span>
            <span className="hidden shrink-0 text-[#b0b1ba] sm:block">{new Date(ticket.created_at).toLocaleDateString()}</span>
          </button>
        ))}
  </div>;
}

// True when a composed reply has no visible text (ignores empty markup).
function isBlankHtml(html) {
  return !(html || "").replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();
}

function AdminSupportTicketDetail({ token, notify, ticketId, onBack }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [suggestBusy, setSuggestBusy] = useState(false);
  const [aiNotice, setAiNotice] = useState("");
  const [replyFiles, setReplyFiles] = useState([]);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setDetail(await api.adminSupportTicket(token, ticketId));
    } catch (requestError) {
      setError(requestError.message || "Could not load the ticket");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, ticketId]);

  const setStatus = async (status) => {
    if (!detail) return;
    setBusy(true);
    setError("");
    try {
      const updated = await api.adminUpdateSupportTicket(token, detail.id, { status });
      setDetail((current) => (current ? { ...current, ...updated } : current));
      notify?.(`${updated.reference} marked ${status}`);
    } catch (requestError) {
      setError(requestError.message || "Could not update the ticket");
    } finally {
      setBusy(false);
    }
  };

  const uploadAttachments = async () => {
    const ids = [];
    for (const item of replyFiles) {
      const asset = await api.adminUploadSupportAttachment(token, detail.id, item.file);
      ids.push(asset.id);
    }
    return ids;
  };

  const clearReplyFiles = () => setReplyFiles((current) => {
    current.forEach((item) => URL.revokeObjectURL(item.url));
    return [];
  });

  const aiRewrite = async () => {
    if (aiBusy || !detail) return;
    setAiBusy(true);
    setError("");
    try {
      const result = await api.adminAiDraftSupportTicket(token, detail.id, { body: reply });
      setReply(supportPlainTextToHtml(result.body));
    } catch (requestError) {
      setError(requestError.message || "The assistant could not write a draft right now.");
    } finally {
      setAiBusy(false);
    }
  };

  const aiSuggest = async () => {
    if (suggestBusy || !detail) return;
    setSuggestBusy(true);
    setError("");
    setAiNotice("");
    try {
      const result = await api.adminAiSuggestSupportTicket(token, detail.id);
      setReply(supportPlainTextToHtml(result.body));
      setAiNotice(
        result.matched
          ? "Drafted from your knowledge base. Review before sending."
          : "The assistant found no matching guide. Review carefully, or add a guide on the Knowledge base page.",
      );
    } catch (requestError) {
      setError(requestError.message || "The assistant could not suggest a reply right now.");
    } finally {
      setSuggestBusy(false);
    }
  };

  const sendReply = async () => {
    if (!detail || isBlankHtml(reply) || busy) return;
    setBusy(true);
    setError("");
    try {
      const attachmentIds = await uploadAttachments();
      setDetail(await api.adminReplySupportTicket(token, detail.id, { body: reply, attachment_ids: attachmentIds }));
      setReply("");
      setAiNotice("");
      clearReplyFiles();
      notify?.("Reply sent to the merchant");
    } catch (requestError) {
      setError(requestError.message || "Could not send the reply");
    } finally {
      setBusy(false);
    }
  };

  const label = (authorType) => (authorType === "system" ? "Assistant context" : authorType === "agent" ? "Support team" : "Merchant");

  const backButton = <button onClick={onBack} className="inline-flex items-center gap-1.5 text-xs font-bold text-[#777883] transition hover:text-[#303139]"><ArrowLeft size={14} /> All tickets</button>;

  if (loading) return <div className="mx-auto max-w-[1000px] p-5 lg:p-8">{backButton}<p className="mt-6 text-sm text-[#92939d]">Loading...</p></div>;
  if (!detail) return <div className="mx-auto max-w-[1000px] p-5 lg:p-8">{backButton}{error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}</div>;

  return <div className="mx-auto max-w-[1000px] p-5 lg:p-8">
    {backButton}
    <div className="mt-4 flex flex-wrap items-start justify-between gap-3 border-b border-[#f0f0f3] pb-4">
      <div>
        <p className="flex items-center gap-2 text-lg font-extrabold tracking-[-.03em]">{detail.reference} <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold capitalize ${TICKET_BADGE[detail.status] || "bg-[#f1f1f5] text-[#686974]"}`}>{detail.status}</span></p>
        <p className="mt-0.5 text-[11px] text-[#92939d]">Opened {new Date(detail.created_at).toLocaleString()}</p>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {["open", "pending", "resolved", "closed"].map((value) => (
          <button key={value} disabled={busy || detail.status === value} onClick={() => setStatus(value)} className={`rounded-lg px-2.5 py-1 text-[10px] font-bold capitalize disabled:opacity-40 ${detail.status === value ? "bg-[#17181c] text-white" : "border border-[#e4e4eb] text-[#62636d] hover:border-[#bdb9ee]"}`}>{value}</button>
        ))}
      </div>
    </div>

    {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-xs text-[#c2564b]">{error}</p>}

    <div className="mt-5 space-y-3">
      <div className="rounded-xl bg-[#f0efff] p-4 text-xs text-[#3f3a6b]">
        <p className="mb-1 text-[9px] font-bold uppercase tracking-wide text-[#92939d]">Merchant</p>
        <LinkifiedText text={detail.question} className="whitespace-pre-wrap" />
        <SupportAttachmentStrip items={detail.attachments} />
      </div>
      {(detail.messages || []).map((message) => (
        <div key={message.id} className={`rounded-xl p-4 text-xs ${message.author_type === "system" ? "border border-dashed border-[#e4e4eb] bg-white text-[#92939d]" : message.author_type === "agent" ? "bg-[#edf9e4] text-[#38571f]" : "bg-[#f7f7fa] text-[#454652]"}`}>
          <p className="mb-1 text-[9px] font-bold uppercase tracking-wide opacity-70">{label(message.author_type)} · {new Date(message.created_at).toLocaleString()}</p>
          <SupportRichBody html={message.body} />
          <SupportAttachmentStrip items={message.attachments} />
        </div>
      ))}
    </div>

    <div className="mt-6 rounded-2xl border border-[#e9e9ef] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-xs font-extrabold">Reply to the merchant</p>
          <p className="mt-0.5 text-[10px] text-[#92939d]">Emailed to them. Use the assistant to rewrite, or draft from your knowledge base.</p>
        </div>
        <button type="button" disabled={busy || suggestBusy} onClick={aiSuggest} className="inline-flex items-center gap-1.5 rounded-lg border border-[#dcd9fb] bg-[#f7f5ff] px-2.5 py-1.5 text-[10px] font-bold text-[#5b4be3] disabled:opacity-50">{suggestBusy ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />} Suggest from assistant</button>
      </div>
      {aiNotice && <p className="mt-2 rounded-xl border border-[#e6e5f3] bg-[#faf9ff] px-3 py-2 text-[11px] text-[#5d5e68]">{aiNotice}</p>}
      <div className="mt-3">
        <SupportRichEditor value={reply} onChange={setReply} disabled={busy} placeholder="Reply to the merchant (emailed to them)..." minHeight={120} onAiAction={aiRewrite} aiBusy={aiBusy} aiLabel="Rewrite with AI" />
        <SupportAttachmentPicker items={replyFiles} onChange={setReplyFiles} disabled={busy} />
      </div>
      <div className="mt-3 flex justify-end">
        <button disabled={busy || isBlankHtml(reply)} onClick={sendReply} className="rounded-xl bg-[#6957f5] px-4 py-2.5 text-xs font-bold text-white disabled:opacity-50">{busy ? "Sending..." : "Send reply"}</button>
      </div>
    </div>
  </div>;
}

const SUPPORT_CHAT_BADGE = {
  ai: "bg-[#f0efff] text-[#5b4be3]",
  waiting: "bg-[#fff6df] text-[#ad7d1c]",
  live: "bg-[#edf9e4] text-[#4f8b32]",
  resolved: "bg-[#f1f1f5] text-[#686974]",
  closed: "bg-[#f1f1f5] text-[#686974]",
};

const SUPPORT_CHAT_LABEL = { ai: "Assistant", waiting: "Waiting", live: "Live", resolved: "Resolved", closed: "Closed" };

// WhatsApp-style receipts for the agent's own messages. The conversation stamps
// are the source of truth: a message is delivered or read when its created_at is
// at or before the merchant's delivered/read mark.
function supportMessageReceipt(message, thread) {
  if (message.author_type !== "agent") return null;
  const created = new Date(message.created_at).getTime();
  const delivered = thread?.merchant_delivered_at ? new Date(thread.merchant_delivered_at).getTime() : 0;
  const read = thread?.merchant_read_at ? new Date(thread.merchant_read_at).getTime() : 0;
  if (read && read >= created) return { label: "Seen", className: "text-[#4f8b32]", double: true };
  if (delivered && delivered >= created) return { label: "Delivered", className: "text-[#777883]", double: true };
  return { label: "Sent", className: "text-[#a3a4ad]", double: false };
}

// The support stream uses the same event framing as the merchant inbox, so the
// parser is local and dependency-free: frames end at a blank line and may arrive
// split across chunks.
function parseAdminSse(buffer) {
  const events = [];
  let rest = buffer;
  let boundary = rest.indexOf("\n\n");
  while (boundary !== -1) {
    const frame = rest.slice(0, boundary);
    rest = rest.slice(boundary + 2);
    let eventName = "message";
    let data = "";
    for (const rawLine of frame.split("\n")) {
      const line = rawLine.replace(/\r$/, "");
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      if (line.startsWith("data:")) data += (data ? "\n" : "") + line.slice(5).replace(/^ /, "");
    }
    if (data) {
      try { events.push({ event: eventName, data: JSON.parse(data) }); } catch { /* ignore a malformed frame */ }
    }
    boundary = rest.indexOf("\n\n");
  }
  return { events, rest };
}

function LinkifiedText({ text, className = "" }) {
  return <p className={className}>{linkify(text).map((part, index) => part.type === "link"
    ? <a key={`${index}-${part.href}`} href={part.href} target="_blank" rel="noreferrer" className="font-semibold underline underline-offset-2 break-all">{part.value}</a>
    : part.value)}</p>;
}

function AdminSupportNewChat({ token, onClose, onStarted }) {
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outreachContext, setOutreachContext] = useState(null);
  const [outreachGuides, setOutreachGuides] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [suggesting, setSuggesting] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [aiNotice, setAiNotice] = useState("");
  const [aiError, setAiError] = useState("");
  const selectedKey = selected ? `${selected.user_id}:${selected.company_id}` : "";
  const selectedRef = useRef(null);
  selectedRef.current = selected;

  useEffect(() => {
    const timer = window.setTimeout(() => setAppliedQuery(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      setError("");
      try {
        const data = await api.adminSupportChatRecipients(token, appliedQuery);
        if (!active) return;
        const list = Array.isArray(data) ? data : [];
        setRows(list);
        setSelected((current) => {
          if (!current) return null;
          const match = list.find((row) => row.user_id === current.user_id && row.company_id === current.company_id);
          if (!match) return null;
          // Keep the same object while the target is unchanged, so a search
          // refresh cannot discard a subject/message the agent is writing.
          return match.user_id === current.user_id && match.company_id === current.company_id ? current : match;
        });
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load merchants");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, [token, appliedQuery]);

  useEffect(() => {
    setSubject("");
    setBody("");
    setOutreachContext(null);
    setOutreachGuides([]);
    setSubjects([]);
    setAiNotice("");
    setAiError("");
  }, [selectedKey]);

  useEffect(() => {
    if (!selected) return undefined;
    let active = true;
    api.adminSupportOutreachGuides(token, selected.company_id)
      .then((rows) => { if (active) setOutreachGuides(Array.isArray(rows) ? rows : []); })
      .catch(() => { if (active) setOutreachGuides([]); });
    return () => { active = false; };
  }, [token, selected?.company_id]);

  const loadSuggestions = useCallback(async () => {
    if (!selected) return;
    const key = `${selected.user_id}:${selected.company_id}`;
    const stillCurrent = () => {
      const current = selectedRef.current;
      return Boolean(current && `${current.user_id}:${current.company_id}` === key);
    };
    setSuggesting(true);
    setAiError("");
    setAiNotice("");
    try {
      const data = await api.adminSuggestSupportOutreach(token, {
        user_id: selected.user_id,
        company_id: selected.company_id,
        store_id: selected.store_id || null,
      });
      if (!stillCurrent()) return;
      setOutreachContext(data.context || null);
      setSubjects(Array.isArray(data.subjects) ? data.subjects : []);
      setAiNotice(data.notice || (data.source === "ai" ? "Subjects suggested from the merchant's current stage." : ""));
    } catch (requestError) {
      if (!stillCurrent()) return;
      setOutreachContext(null);
      setSubjects([]);
      setAiError(requestError.message || "Could not read this merchant's stage");
    } finally {
      if (stillCurrent()) setSuggesting(false);
    }
  }, [token, selected]);

  useEffect(() => {
    if (selected) loadSuggestions();
  }, [selected, loadSuggestions]);

  const guideUrl = (guide) => `${publicSiteBase()}/guides/${guide.category_slug}/${guide.slug}`;

  const insertGuide = (guide) => {
    const url = guideUrl(guide);
    if (body.includes(url)) return;
    const block = `Setup guide: ${guide.title}\n${guide.summary}\n${url}`;
    setBody((current) => (current.trim() ? `${current.trim()}\n\n${block}` : block));
    setAiNotice(`Added the “${guide.title}” guide.`);
  };

  const chooseSubject = async (value) => {
    if (!selected || drafting) return;
    const key = `${selected.user_id}:${selected.company_id}`;
    const stillCurrent = () => {
      const current = selectedRef.current;
      return Boolean(current && `${current.user_id}:${current.company_id}` === key);
    };
    setSubject(value);
    setBody("");
    setDrafting(true);
    setAiError("");
    setAiNotice("");
    try {
      const draft = await api.adminDraftSupportOutreach(token, {
        user_id: selected.user_id,
        company_id: selected.company_id,
        store_id: selected.store_id || null,
        subject: value,
      });
      if (!stillCurrent()) return;
      setSubject(draft.subject || value);
      setBody(draft.body || "");
      setAiNotice(draft.notice || "Drafted from this merchant's current stage. Review it before sending.");
    } catch (requestError) {
      if (!stillCurrent()) return;
      setAiError(requestError.message || "Could not draft the message");
    } finally {
      if (stillCurrent()) setDrafting(false);
    }
  };

  const send = async () => {
    if (!selected || !body.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.adminStartSupportChat(token, {
        user_id: selected.user_id,
        company_id: selected.company_id,
        store_id: selected.store_id || null,
        subject: subject.trim() || null,
        body: body.trim(),
      });
      onStarted?.(result);
    } catch (requestError) {
      setError(requestError.message || "Could not start the conversation");
    } finally {
      setBusy(false);
    }
  };

  return <Modal open title="New chat with a merchant" description="Start a conversation with any store owner or manager, even if they have never messaged support. They get an in-app notification and an email." onClose={onClose} width="max-w-[660px]">
    <div className="space-y-4">
      {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-[11px] text-[#c2564b]">{error}</p>}
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Find a store owner</span>
        <div className="relative">
          <Search size={14} className="absolute left-3 top-3 text-[#92939d]" />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search name, email, company or store"
            className="h-10 w-full rounded-xl border border-[#dfdfe8] bg-white pl-9 pr-3 text-xs outline-none focus:border-[#887bf3]"
          />
        </div>
      </label>
      <div className="max-h-56 overflow-y-auto rounded-xl border border-[#e9e9ef]">
        {loading ? <p className="p-4 text-xs text-[#92939d]">Loading merchants...</p>
          : rows.length === 0 ? <p className="p-4 text-xs text-[#92939d]">No matching store owners.</p>
            : rows.map((row) => {
              const active = Boolean(selected && selected.user_id === row.user_id && selected.company_id === row.company_id);
              return <button
                key={`${row.user_id}-${row.company_id}`}
                type="button"
                onClick={() => setSelected(row)}
                className={`flex w-full items-start justify-between gap-3 border-b border-[#f0f0f3] px-3 py-2.5 text-left last:border-0 ${active ? "bg-[#f7f5ff]" : "hover:bg-[#fafafd]"}`}
              >
                <span className="min-w-0">
                  <span className="flex items-center gap-2 text-xs font-bold">
                    <span className="truncate">{row.name || row.email}</span>
                    <span className="shrink-0 rounded-full bg-[#f1f1f5] px-1.5 py-0.5 text-[9px] font-bold capitalize text-[#777883]">{row.role}</span>
                  </span>
                  <span className="mt-0.5 block truncate text-[10px] text-[#92939d]">{row.email} · {row.company_name}{row.store_name ? ` · ${row.store_name}` : ""}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1.5">
                  {row.open_conversation_id && <span className="rounded-full bg-[#edf9e4] px-1.5 py-0.5 text-[9px] font-bold text-[#4f8b32]">Open chat</span>}
                  {active && <Check size={14} className="text-[#6957f5]" />}
                </span>
              </button>;
            })}
      </div>
      {selected && <p className="rounded-xl border border-[#e6e5f3] bg-[#faf9ff] px-3 py-2 text-[11px] text-[#5d5e68]">To <span className="font-bold">{selected.name || selected.email}</span>{selected.open_conversation_id ? " — this continues their open conversation." : " — a new conversation will be created."}</p>}
      {selected && <div className="rounded-xl border border-[#e9e9ef] bg-[#fcfcfd] p-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-[9px] font-bold uppercase tracking-[.12em] text-[#92939d]">Where this merchant is now</p>
            <p className="mt-1 text-xs font-extrabold">{suggesting ? "Reading their workspace..." : outreachContext?.stage_label || "Stage unavailable"}</p>
            {outreachContext?.stage_detail && <p className="mt-0.5 text-[11px] text-[#62636d]">{outreachContext.stage_detail}</p>}
            {outreachContext?.next_step && <p className="mt-1 text-[10px] font-semibold text-[#5b4be3]">Next step: {outreachContext.next_step}</p>}
          </div>
          <button type="button" onClick={loadSuggestions} disabled={suggesting} className="shrink-0 rounded-lg border border-[#e4e4eb] p-1.5 text-[#62636d] disabled:opacity-50" aria-label="Refresh suggestions" title="Refresh suggestions">
            {suggesting ? <Loader2 size={12} className="animate-spin" /> : <RefreshCw size={12} />}
          </button>
        </div>
        {outreachContext?.lines?.length ? <ul className="mt-2 grid gap-1 border-t border-[#eeeeF2] pt-2 text-[10px] text-[#777883]">{outreachContext.lines.map((line, index) => <li key={`${index}-${line}`} className="truncate" title={line}>{line}</li>)}</ul> : null}
        {aiError && <p className="mt-2 rounded-lg bg-[#fff5f3] px-2 py-1.5 text-[10px] text-[#c2564b]">{aiError}</p>}
      </div>}
      {selected && <div>
        <div className="flex items-center justify-between gap-2">
          <span className="block text-xs font-semibold text-[#4f5059]">Suggested subjects</span>
          <span className="text-[10px] text-[#92939d]">{suggesting ? "Thinking..." : `${subjects.length} idea${subjects.length === 1 ? "" : "s"}`}</span>
        </div>
        {subjects.length > 0 && <div className="mt-1.5 flex flex-wrap gap-1.5">
          {subjects.map((idea) => <button
            key={idea}
            type="button"
            disabled={drafting}
            onClick={() => chooseSubject(idea)}
            className={`rounded-full border px-2.5 py-1.5 text-[11px] font-semibold transition disabled:opacity-50 ${subject === idea ? "border-[#6957f5] bg-[#f0efff] text-[#5b4be3]" : "border-[#e4e4eb] bg-white text-[#62636d] hover:border-[#bdb9ee]"}`}
          >
            {idea}
          </button>)}
        </div>}
        {aiNotice && <p className="mt-1.5 text-[10px] text-[#777883]">{aiNotice}</p>}
        {drafting && <p className="mt-1.5 inline-flex items-center gap-1.5 text-[10px] font-semibold text-[#5b4be3]"><Loader2 size={11} className="animate-spin" /> Writing the message from this subject...</p>}
      </div>}
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Subject (optional)</span>
        <input value={subject} onChange={(event) => setSubject(event.target.value)} maxLength={200} placeholder="e.g. Checking in on your store" className="h-10 w-full rounded-xl border border-[#dfdfe8] bg-white px-3 text-xs outline-none focus:border-[#887bf3]" />
      </label>
      <label className="block">
        <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Message</span>
        <textarea value={body} onChange={(event) => setBody(event.target.value)} rows={5} maxLength={4000} spellCheck={false} placeholder="Write the first message, or pick a subject above to draft it with AI..." className="w-full resize-y rounded-xl border border-[#dfdfe8] bg-white px-3 py-2 text-xs leading-5 outline-none focus:border-[#887bf3]" />
        <span className="mt-1 block text-[10px] text-[#92939d]">AI drafts from the merchant's current stage. Review and edit before sending.</span>
      </label>
      {selected && outreachGuides.length > 0 && <div>
        <div className="flex items-center justify-between gap-2">
          <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Setup guides</p>
          <span className="text-[9px] text-[#92939d]">Click a guide to add it and its link</span>
        </div>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {outreachGuides.map((guide) => {
            const url = guideUrl(guide);
            const added = body.includes(url);
            return <button
              key={guide.id}
              type="button"
              disabled={added || drafting}
              onClick={() => insertGuide(guide)}
              title={`${guide.category_name} · ${guide.estimated_minutes} min read`}
              className={`inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1.5 text-[11px] font-semibold transition disabled:opacity-70 ${added ? "border-[#cfe8bd] bg-[#edf9e4] text-[#4f8b32]" : "border-[#e4e4eb] bg-white text-[#62636d] hover:border-[#bdb9ee]"}`}
            >
              {added ? <Check size={11} className="shrink-0" /> : <BookOpen size={11} className="shrink-0" />}
              <span className="min-w-0 truncate">{guide.title}</span>
            </button>;
          })}
        </div>
      </div>}
      <p className="text-[10px] text-[#92939d]">Sending queues an email to {selected ? selected.email : "the merchant"}. Emails are grouped within a 10-minute window so a burst does not spam them.</p>
      <div className="flex items-center justify-end gap-2 border-t border-[#f0f0f3] pt-3">
        <Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button onClick={send} disabled={!selected || !body.trim() || busy}>{busy ? <><Loader2 size={14} className="animate-spin" /> Sending...</> : <><Send size={14} /> Send message</>}</Button>
      </div>
    </div>
  </Modal>;
}

function AdminSupportChat({ token, notify, initialConversationId }) {
  const [rows, setRows] = useState([]);
  const [composeOpen, setComposeOpen] = useState(false);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [appliedQuery, setAppliedQuery] = useState("");
  const [selectedId, setSelectedId] = useState(initialConversationId || null);
  const [thread, setThread] = useState(null);
  const [messages, setMessages] = useState([]);
  const [reply, setReply] = useState("");
  const [ctrlEnter, setCtrlEnter] = useState(() => {
    try { return localStorage.getItem("chmaba.admin.supportCtrlEnter") === "1"; } catch { return false; }
  });
  const [notes, setNotes] = useState("");
  const [notesOpen, setNotesOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [deletingMessageId, setDeletingMessageId] = useState(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiNotice, setAiNotice] = useState("");
  const [notesBusy, setNotesBusy] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [threadLoading, setThreadLoading] = useState(false);
  const cursorRef = useRef(0);
  const scrollRef = useRef(null);
  const replyRef = useRef(null);
  const threadRef = useRef(null);
  threadRef.current = thread;

  // Grow the composer with its content: three lines when empty, up to eight
  // before it scrolls. A long assistant suggestion must be reviewable without
  // wrestling a 40px box.
  useEffect(() => {
    const element = replyRef.current;
    if (!element) return;
    element.style.height = "auto";
    const full = element.scrollHeight;
    element.style.height = `${Math.min(Math.max(full, 76), 200)}px`;
    // Do not reserve a scrollbar while the content still fits; only the capped
    // eight-line box scrolls.
    element.style.overflowY = full > 200 ? "auto" : "hidden";
  }, [reply]);

  // This page is what makes the merchant-facing "support online" true. Ping
  // while it is open and visible; presence expires after two minutes without a
  // ping, so closing the tab puts the team back offline.
  useEffect(() => {
    if (!token) return undefined;
    const beat = () => {
      if (!document.hidden) api.adminSupportChatPresence(token).catch(() => {});
    };
    beat();
    const timer = window.setInterval(beat, 30000);
    const onVisible = () => { if (!document.hidden) beat(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [token]);

  useEffect(() => {
    if (!token || !selectedId) return undefined;
    const onVisible = () => {
      if (document.visibilityState === "visible") {
        api.adminSupportChatMarkRead(token, selectedId).catch(() => {});
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [token, selectedId]);

  const scrollToEnd = () => {
    window.requestAnimationFrame(() => {
      if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    });
  };

  const toggleCtrlEnter = (value) => {
    setCtrlEnter(value);
    try { localStorage.setItem("chmaba.admin.supportCtrlEnter", value ? "1" : "0"); } catch { /* ignore */ }
  };

  const loadList = useCallback(async () => {
    if (!token) return [];
    const params = filter === "mine"
      ? { assigned: "me" }
      : filter === "offline"
        ? { offline: 1 }
        : ["waiting", "live", "ai"].includes(filter)
          ? { status: filter }
          : {};
    if (appliedQuery) params.q = appliedQuery;
    try {
      const data = await api.adminSupportChatConversations(token, params);
      setRows(Array.isArray(data) ? data : []);
      return data || [];
    } catch (requestError) {
      setError(requestError.message || "Could not load support conversations");
      return [];
    }
  }, [token, filter, appliedQuery]);

  useEffect(() => {
    const timer = window.setTimeout(() => setAppliedQuery(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  const openThread = useCallback(async (id) => {
    if (!token || !id) return;
    setSelectedId(id);
    setThreadLoading(true);
    setError("");
    setAiNotice("");
    try {
      const detail = await api.adminSupportChatThread(token, id);
      setThread(detail);
      setMessages(detail.messages || []);
      setNotes(detail.internal_notes || "");
      cursorRef.current = (detail.messages || []).reduce((max, message) => Math.max(max, message.seq || 0), 0);
      setNotesOpen(false);
      scrollToEnd();
    } catch (requestError) {
      setError(requestError.message || "Could not open the conversation");
    } finally {
      setThreadLoading(false);
    }
  }, [token]);

  useEffect(() => {
    let active = true;
    (async () => {
      setLoading(true);
      const data = await loadList();
      if (!active) return;
      setLoading(false);
      const target = initialConversationId || (selectedId && data.some((row) => row.id === selectedId) ? selectedId : null) || data[0]?.id;
      if (target) openThread(target);
      // The first open is a one-time decision; the list and filters drive later ones.
      // eslint-disable-next-line react-hooks/exhaustive-deps
    })();
    return () => { active = false; };
  }, [loadList]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      if (!document.hidden) loadList();
    }, 8000);
    return () => window.clearInterval(timer);
  }, [loadList]);

  useEffect(() => {
    if (!token || !selectedId) return undefined;
    let active = true;
    let retry = null;
    let controller = null;

    const connect = async () => {
      controller = new AbortController();
      try {
        const response = await fetch(
          `${api.baseUrl}/admin/support/chat/conversations/${selectedId}/stream?after_seq=${cursorRef.current || 0}`,
          { headers: { Authorization: `Bearer ${token}` }, credentials: "include", signal: controller.signal },
        );
        if (!response.ok || !response.body) return;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done || !active) break;
          buffer += decoder.decode(value, { stream: true });
          const parsed = parseAdminSse(buffer);
          buffer = parsed.rest;
          for (const frame of parsed.events) {
            if (frame.event === "receipt") {
              setThread((current) => current ? {
                ...current,
                merchant_delivered_at: frame.data?.delivered_at || null,
                merchant_read_at: frame.data?.read_at || null,
              } : current);
              continue;
            }
            const message = frame.data?.message;
            if (!message) continue;
            cursorRef.current = Math.max(cursorRef.current, message.seq || 0);
            setMessages((current) => {
              const byId = new Map(current.map((item) => [item.id, item]));
              byId.set(message.id, message);
              return Array.from(byId.values()).sort((a, b) => a.seq - b.seq);
            });
            setThread((current) => current ? {
              ...current,
              last_message_at: message.created_at,
              last_message_preview: message.deleted_at
                ? "Message deleted"
                : (message.body || message.attachment?.name || current.last_message_preview),
              last_message_author: message.author_type,
            } : current);
            if (message.author_type === "merchant") {
              // A hidden admin tab reports delivery only; read is stamped when
              // the inbox is actually visible.
              if (document.visibilityState === "visible") {
                api.adminSupportChatMarkRead(token, selectedId).catch(() => {});
              } else {
                api.adminSupportChatDelivered(token, selectedId).catch(() => {});
              }
              loadList();
            }
            scrollToEnd();
          }
        }
      } catch {
        /* reconnect below while this thread is still open */
      }
      if (active) retry = window.setTimeout(connect, 1500);
    };
    connect();
    return () => {
      active = false;
      controller?.abort();
      if (retry) window.clearTimeout(retry);
    };
  }, [token, selectedId, loadList]);

  const setStatus = async (status) => {
    if (!thread || busy) return;
    setBusy(true);
    setError("");
    try {
      const updated = await api.adminUpdateSupportChat(token, thread.id, { status });
      setThread((current) => current ? { ...current, ...updated } : current);
      notify?.(`${thread.reference} ${status === "live" ? "taken over" : status}`);
      await loadList();
    } catch (requestError) {
      setError(requestError.message || "Could not update the conversation");
    } finally {
      setBusy(false);
    }
  };

  const closeThread = async () => {
    if (!thread || busy) return;
    if (!window.confirm("Close this conversation? The merchant will not be able to reply here and must start a new chat.")) return;
    await setStatus("closed");
  };

  const togglePriority = async () => {
    if (!thread || busy) return;
    setBusy(true);
    try {
      const updated = await api.adminUpdateSupportChat(token, thread.id, { priority: !thread.priority });
      setThread((current) => current ? { ...current, ...updated } : current);
      await loadList();
    } catch (requestError) {
      setError(requestError.message || "Could not update priority");
    } finally {
      setBusy(false);
    }
  };

  const saveNotes = async () => {
    if (!thread || notesBusy) return;
    setNotesBusy(true);
    try {
      const updated = await api.adminUpdateSupportChat(token, thread.id, { internal_notes: notes.trim() || null });
      setThread((current) => current ? { ...current, ...updated, internal_notes: notes.trim() || null } : current);
      notify?.("Internal note saved");
    } catch (requestError) {
      setError(requestError.message || "Could not save the note");
    } finally {
      setNotesBusy(false);
    }
  };

  const suggest = async () => {
    if (!thread || aiBusy) return;
    setAiBusy(true);
    setError("");
    setAiNotice("");
    try {
      const result = await api.adminSupportChatAiSuggest(token, thread.id);
      setReply(result.body || "");
      setAiNotice(
        result.matched
          ? "Drafted from the knowledge base. Review before sending."
          : "No guide matched this question. Review carefully, or add a guide under Knowledge base.",
      );
    } catch (requestError) {
      setError(requestError.message || "The assistant could not draft a reply");
    } finally {
      setAiBusy(false);
    }
  };

  const sendReply = async () => {
    const text = reply.trim();
    if (!thread || !text || busy || thread.status === "closed") return;
    setBusy(true);
    setError("");
    try {
      const result = await api.adminSupportChatReply(token, thread.id, { body: text });
      setMessages((current) => {
        const byId = new Map(current.map((item) => [item.id, item]));
        byId.set(result.message.id, result.message);
        return Array.from(byId.values()).sort((a, b) => a.seq - b.seq);
      });
      setThread((current) => current ? { ...current, ...result.conversation } : current);
      setReply("");
      setAiNotice("");
      notify?.("Reply sent to the merchant");
      scrollToEnd();
      await loadList();
    } catch (requestError) {
      setError(requestError.message || "Could not send the reply");
    } finally {
      setBusy(false);
    }
  };

  const deleteMessage = async (message) => {
    if (!thread || deletingMessageId) return;
    if (!window.confirm("Delete this message? Both sides will see that it was deleted.")) return;
    setDeletingMessageId(message.id);
    setError("");
    try {
      const result = await api.adminSupportChatDeleteMessage(token, thread.id, message.id);
      setMessages((current) => current.map((item) => item.id === result.message.id ? result.message : item));
      setThread((current) => current ? { ...current, ...result.conversation } : current);
      notify?.("Message deleted");
      await loadList();
    } catch (requestError) {
      setError(requestError.message || "Could not delete the message");
    } finally {
      setDeletingMessageId(null);
    }
  };

  const startConversation = (result) => {
    setComposeOpen(false);
    setFilter("all");
    setSelectedId(result.conversation.id);
    setThread(result.conversation);
    setMessages([result.message]);
    cursorRef.current = result.message.seq || 0;
    notify?.("Message sent to the merchant");
    openThread(result.conversation.id);
    loadList();
  };

  const meta = SUPPORT_CHAT_LABEL[thread?.status] || "Assistant";
  const metaClass = SUPPORT_CHAT_BADGE[thread?.status] || SUPPORT_CHAT_BADGE.ai;
  const closedThread = thread?.status === "closed";

  return <div className="h-full overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
    <div className="grid h-full min-h-[420px] xl:grid-cols-[340px_minmax(0,1fr)] lg:min-h-0">
      <aside className={`${selectedId ? "hidden xl:flex" : "flex"} min-h-0 flex-col border-b border-[#eeeeF2] xl:border-b-0 xl:border-r`}>
        <div className="border-b border-[#eeeeF2] px-4 py-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <p className="text-sm font-extrabold">Live chat</p>
              <p className="mt-0.5 text-[10px] text-[#92939d]">{rows.length} conversation{rows.length === 1 ? "" : "s"}</p>
            </div>
            <div className="flex items-center gap-1.5">
              <button type="button" onClick={() => setComposeOpen(true)} className="inline-flex items-center gap-1 rounded-lg bg-[#6957f5] px-2 py-1 text-[10px] font-bold text-white hover:bg-[#5845e7]"><Plus size={11} /> New chat</button>
              <button type="button" onClick={() => loadList()} className="rounded-lg border border-[#e4e4eb] px-2 py-1 text-[10px] font-bold text-[#62636d]">Refresh</button>
            </div>
          </div>
          <div className="mt-2 flex flex-wrap gap-1">
            {[["all", "All"], ["waiting", "Waiting"], ["live", "Live"], ["ai", "Assistant"], ["resolved", "Resolved"], ["closed", "Closed"], ["offline", "Offline"], ["mine", "Mine"]].map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => setFilter(value)}
                className={`rounded-lg px-2 py-1 text-[10px] font-bold ${filter === value ? "bg-[#6957f5] text-white" : "border border-[#e4e4eb] text-[#62636d] hover:border-[#bdb9ee]"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="mt-2 flex items-center gap-1.5 rounded-lg border border-[#e4e4eb] px-2">
            <Search size={12} className="shrink-0 text-[#92939d]" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search reference, subject, message"
              className="h-8 w-full bg-transparent text-[10px] text-[#303139] outline-none placeholder:text-[#a0a1aa]"
            />
            {query && <button type="button" onClick={() => setQuery("")} aria-label="Clear search" className="text-[#92939d] hover:text-[#303139]"><X size={12} /></button>}
          </div>
        </div>
        <div className="min-h-0 max-h-[60dvh] flex-1 overflow-y-auto lg:max-h-none">
          {loading ? <p className="p-4 text-xs text-[#92939d]">Loading...</p>
            : rows.length === 0
              ? <p className="p-4 text-xs text-[#92939d]">No conversations in this view.</p>
              : rows.map((row) => (
                <button
                  key={row.id}
                  type="button"
                  onClick={() => openThread(row.id)}
                  className={`flex w-full flex-col gap-1 border-b border-[#f0f0f3] px-4 py-3 text-left transition hover:bg-[#fafafd] ${selectedId === row.id ? "bg-[#f7f5ff]" : ""}`}
                >
                  <span className="flex items-center gap-2">
                    {row.priority && <span className="shrink-0 text-[10px] text-[#c2564b]" title="Priority">●</span>}
                    <span className="min-w-0 flex-1 truncate text-xs font-bold">{row.subject || row.last_message_preview || row.reference}</span>
                    {row.unread_count > 0 && <span className="flex h-4 min-w-4 items-center justify-center rounded-full bg-[#6957f5] px-1 text-[9px] font-extrabold text-white">{row.unread_count > 9 ? "9+" : row.unread_count}</span>}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className={`shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-bold ${SUPPORT_CHAT_BADGE[row.status] || SUPPORT_CHAT_BADGE.ai}`}>{SUPPORT_CHAT_LABEL[row.status] || row.status}</span>
                    {row.offline_request && <span className="shrink-0 rounded-full bg-[#f1f1f5] px-1.5 py-0.5 text-[9px] font-bold text-[#777883]" title="Arrived while the team was offline">Offline request</span>}
                    <span className="truncate text-[10px] text-[#92939d]">{row.company_name || "Workspace"}{row.store_name ? ` · ${row.store_name}` : ""}</span>
                  </span>
                  <span className="truncate text-[10px] text-[#a3a4ad]">{row.last_message_preview || "No messages yet"}</span>
                </button>
              ))}
        </div>
      </aside>

      <section className={`${selectedId ? "flex" : "hidden xl:flex"} min-h-0 min-w-0 flex-col`}>
        {!selectedId ? <div className="flex h-full items-center justify-center p-8 text-center">
          <div>
            <MessageSquare size={24} className="mx-auto text-[#b0b1ba]" />
            <p className="mt-2 text-sm font-bold">Pick a conversation</p>
            <p className="mt-1 text-xs text-[#92939d]">The merchant's assistant history is in the thread.</p>
          </div>
        </div> : <>
          <header className="border-b border-[#eeeeF2] px-4 py-3">
            <button type="button" onClick={() => setSelectedId(null)} className="mb-2 inline-flex min-h-9 items-center gap-1 rounded-lg border border-[#e4e4eb] px-2.5 text-[10px] font-bold text-[#62636d] xl:hidden">← All conversations</button>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-sm font-extrabold">
                  <span className="truncate">{thread?.subject || thread?.last_message_preview || thread?.reference || "Conversation"}</span>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-[9px] font-bold ${metaClass}`}>{meta}</span>
                  {thread?.priority ? <span className="shrink-0 text-[9px] font-bold text-[#c2564b]">Priority</span> : null}
                  {thread?.offline_request ? <span className="shrink-0 rounded-full bg-[#f1f1f5] px-2 py-0.5 text-[9px] font-bold text-[#777883]">Offline request</span> : null}
                </p>
                <p className="mt-0.5 text-[10px] text-[#92939d]">
                  {thread?.reference} · {thread?.company_name || "Workspace"}{thread?.store_name ? ` · ${thread.store_name}` : ""}
                  {thread?.merchant_name ? ` · ${thread.merchant_name}` : ""}{thread?.merchant_email ? ` (${thread.merchant_email})` : ""}
                  {thread?.assigned_admin_name ? ` · assigned to ${thread.assigned_admin_name}` : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <button type="button" disabled={busy} onClick={() => setStatus("live")} className="rounded-lg border border-[#dcd9fb] bg-[#f7f5ff] px-2.5 py-1.5 text-[10px] font-bold text-[#5b4be3] disabled:opacity-50">Take over</button>
                <button type="button" disabled={busy} onClick={togglePriority} className="rounded-lg border border-[#e4e4eb] px-2.5 py-1.5 text-[10px] font-bold text-[#62636d] disabled:opacity-50">{thread?.priority ? "Unprioritise" : "Prioritise"}</button>
                <button type="button" disabled={busy} onClick={() => setNotesOpen((value) => !value)} className="rounded-lg border border-[#e4e4eb] px-2.5 py-1.5 text-[10px] font-bold text-[#62636d] disabled:opacity-50">Notes</button>
                {["resolved", "closed"].includes(thread?.status)
                  ? <button type="button" disabled={busy} onClick={() => setStatus("live")} className="rounded-lg border border-[#e4e4eb] px-2.5 py-1.5 text-[10px] font-bold text-[#62636d] disabled:opacity-50">Reopen</button>
                  : <button type="button" disabled={busy} onClick={() => setStatus("resolved")} className="rounded-lg border border-[#e4e4eb] px-2.5 py-1.5 text-[10px] font-bold text-[#62636d] disabled:opacity-50">Resolve</button>}
                {thread?.status !== "closed" && <button type="button" disabled={busy} onClick={closeThread} className="rounded-lg border border-[#f2cfcb] bg-[#fff7f5] px-2.5 py-1.5 text-[10px] font-bold text-[#c2564b] disabled:opacity-50">Close</button>}
              </div>
            </div>
            {notesOpen && <div className="mt-2 rounded-xl border border-[#eeeeF2] bg-[#fafafd] p-2.5">
              <p className="text-[10px] font-bold uppercase tracking-wide text-[#92939d]">Internal note (never shown to the merchant)</p>
              <textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={2} className="mt-1 w-full rounded-lg border border-[#e4e4eb] bg-white p-2 text-[11px] outline-none" />
              <div className="mt-1 flex justify-end"><button type="button" disabled={notesBusy} onClick={saveNotes} className="rounded-lg bg-[#17181c] px-2.5 py-1 text-[10px] font-bold text-white disabled:opacity-50">{notesBusy ? "Saving..." : "Save note"}</button></div>
            </div>}
          </header>

          {thread?.status === "waiting" && <p className="border-b border-[#eeeeF2] bg-[#fffaf0] px-4 py-2 text-[11px] font-semibold text-[#8a661a]">The merchant asked for a human. Join and reply below.</p>}
          {thread?.status === "ai" && <p className="border-b border-[#eeeeF2] bg-[#faf9ff] px-4 py-2 text-[11px] font-semibold text-[#5b4be3]">The assistant is answering. You can take over at any time.</p>}
          {closedThread && <p className="border-b border-[#f4d9d5] bg-[#fff7f5] px-4 py-2 text-[11px] font-semibold text-[#a1443c]">This conversation is closed. The merchant must start a new chat. Reopen it to continue here.</p>}

          {error && <p className="mx-4 mt-2 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-[11px] text-[#c2564b]">{error}</p>}

          <div ref={scrollRef} className="min-h-[300px] flex-1 space-y-3 overflow-y-auto px-4 py-4 lg:min-h-0">
            {threadLoading && messages.length === 0 ? <p className="text-xs text-[#92939d]">Loading conversation...</p> : null}
            {messages.map((message) => {
              const receipt = supportMessageReceipt(message, thread);
              return (
              <div key={message.id || message.seq} className={`flex ${message.author_type === "merchant" ? "justify-start" : message.author_type === "agent" ? "justify-end" : "justify-start"}`}>
                <div className="max-w-[85%]">
                  <div className={`mb-1 flex flex-wrap items-center gap-1 text-[9px] font-bold uppercase tracking-wide ${
                    message.author_type === "merchant" ? "text-[#62636d]" : message.author_type === "agent" ? "text-[#4f8b32]" : message.author_type === "assistant" ? "text-[#6957f5]" : "text-[#92939d]"
                  }`}>
                    {message.author_type === "merchant" ? (thread?.merchant_name || message.author_name || "Merchant")
                      : message.author_type === "agent" ? (message.author_name || "Support")
                        : message.author_type === "assistant" ? "Assistant"
                          : "System"}
                    <span className="ml-1 font-normal normal-case text-[#b0b1ba]">{new Date(message.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
                    {receipt && <span className={`ml-1.5 inline-flex items-center gap-0.5 ${receipt.className}`}>
                      {receipt.double ? <CheckCheck size={10} /> : <Check size={10} />}
                      {receipt.label}
                    </span>}
                    {!message.deleted_at && ["merchant", "agent"].includes(message.author_type) && (
                      <button type="button" onClick={() => deleteMessage(message)} disabled={deletingMessageId === message.id} title="Delete message" className="ml-1.5 inline-flex text-[#b0b1ba] hover:text-[#c2564b] disabled:opacity-50">
                        <Trash2 size={10} />
                      </button>
                    )}
                  </div>
                  <div className={`rounded-2xl px-3.5 py-2.5 text-[12px] leading-5 ${
                    message.deleted_at ? "border border-dashed border-[#d9d9e3] bg-transparent text-[#92939d]"
                      : message.author_type === "agent" ? "bg-[#edf9e4] text-[#31471f]"
                        : message.author_type === "assistant" ? "bg-[#f4f4f8] text-[#454652]"
                          : message.author_type === "system" ? "bg-[#fafafd] text-[#777883]"
                            : "bg-[#f0efff] text-[#3f3a6b]"
                  }`}>
                    {message.deleted_at
                      ? <p className="italic">This message was deleted.</p>
                      : <>
                          {message.body ? <LinkifiedText text={message.body} className="whitespace-pre-wrap break-words" /> : null}
                          {message.attachment?.url ? <a href={message.attachment.url} target="_blank" rel="noreferrer" className="mt-1 block text-[11px] font-bold underline">{message.attachment.name || "Attachment"}</a> : null}
                        </>}
                  </div>
                </div>
              </div>
              );
            })}
          </div>

          <div className="border-t border-[#eeeeF2] p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <p className="text-[10px] text-[#92939d]">Replies arrive in the merchant's Support chat, ring their in-app bell and send an email.</p>
                <label className="flex cursor-pointer items-center gap-1.5 text-[10px] font-semibold text-[#62636d]">
                  <input type="checkbox" checked={ctrlEnter} onChange={(event) => toggleCtrlEnter(event.target.checked)} className="h-3 w-3 accent-[#6957f5]" />
                  Ctrl+Enter to send
                </label>
              </div>
              <button type="button" disabled={aiBusy || busy || closedThread} onClick={suggest} className="inline-flex items-center gap-1.5 rounded-lg border border-[#dcd9fb] bg-[#f7f5ff] px-2.5 py-1.5 text-[10px] font-bold text-[#5b4be3] disabled:opacity-50">{aiBusy ? <Loader2 size={12} className="animate-spin" /> : <Sparkles size={12} />} Suggest from assistant</button>
            </div>
            {aiNotice && <p className="mt-2 rounded-xl border border-[#e6e5f3] bg-[#faf9ff] px-3 py-2 text-[11px] text-[#5d5e68]">{aiNotice}</p>}
            <div className="mt-2 flex items-end gap-2">
              <textarea
                ref={replyRef}
                value={reply}
                onChange={(event) => setReply(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  const withModifier = event.ctrlKey || event.metaKey;
                  const shouldSend = ctrlEnter ? withModifier : (!event.shiftKey && !withModifier);
                  if (shouldSend) { event.preventDefault(); sendReply(); }
                }}
                rows={3}
                spellCheck={false}
                disabled={closedThread}
                placeholder={closedThread ? "Reopen this conversation to reply..." : "Reply to the merchant..."}
                className="min-h-[76px] max-h-[200px] w-full resize-none overflow-hidden rounded-xl border border-[#e4e4eb] bg-white px-3 py-2 text-xs leading-5 outline-none focus:border-[#bdb9ee] disabled:bg-[#fafafd] disabled:text-[#92939d]"
              />
              <button type="button" disabled={busy || !reply.trim() || closedThread} onClick={sendReply} className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#6957f5] text-white disabled:opacity-50" aria-label="Send reply">
                {busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
              </button>
            </div>
          </div>
        </>}
      </section>
    </div>
    {composeOpen && <AdminSupportNewChat token={token} onClose={() => setComposeOpen(false)} onStarted={startConversation} />}
  </div>;
}

function AdminSupportInsights({ token, notify }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [windowDays, setWindowDays] = useState(30);
  const [activeTicketId, setActiveTicketId] = useState(null);
  // Live chat is the front door; the assistant insights and email tickets stay
  // one tab away. A Telegram handoff link seeds ?conversation=<id>.
  const [tab, setTab] = useState("chat");
  const [initialConversationId] = useState(() => new URLSearchParams(window.location.search).get("conversation") || "");
  const tabs = <div className="flex items-center gap-1 rounded-xl bg-[#f4f4f8] p-1">
    {[["chat", "Live chat"], ["insights", "Tickets & insights"]].map(([id, label]) => (
      <button
        key={id}
        type="button"
        onClick={() => setTab(id)}
        className={`rounded-lg px-3 py-1.5 text-[11px] font-bold transition ${tab === id ? "bg-white text-[#303139] shadow-sm" : "text-[#777883] hover:text-[#303139]"}`}
      >
        {label}
      </button>
    ))}
  </div>;
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.adminSupportInsights(token, windowDays));
    } catch (requestError) {
      setError(requestError.message || "Could not load support insights");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, windowDays]);
  const rate = data?.satisfaction_rate;
  const stat = (label, value, detail) => (
    <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
      <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">{label}</p>
      <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{value}</p>
      {detail && <p className="mt-1 text-[11px] text-[#92939d]">{detail}</p>}
    </div>
  );
  if (activeTicketId) return <AdminSupportTicketDetail token={token} notify={notify} ticketId={activeTicketId} onBack={() => setActiveTicketId(null)} />;
  if (tab === "chat") return <div className="mx-auto flex max-w-[1460px] flex-col p-5 lg:h-[calc(100vh-74px)] lg:p-8">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Support</h2>
        <p className="mt-1 text-sm text-[#898a95]">Live merchant conversations, with the assistant's history in the same thread.</p>
      </div>
      {tabs}
    </div>
    <div className="mt-5 min-h-0 flex-1"><AdminSupportChat token={token} notify={notify} initialConversationId={initialConversationId} /></div>
  </div>;
  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Support insights</h2>
        <p className="mt-1 text-sm text-[#898a95]">How the in-app assistant answers questions, and where it falls short.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {tabs}
        <select value={windowDays} onChange={(event) => setWindowDays(Number(event.target.value))} className="h-10 rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs font-semibold text-[#4f5059]">
          {[7, 30, 90, 365].map((days) => <option key={days} value={days}>Last {days} days</option>)}
        </select>
      </div>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data && <>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {stat("Helpful", data.feedback_up)}
        {stat("Not helpful", data.feedback_down)}
        {stat("Satisfaction", rate == null ? "-" : `${Math.round(rate * 100)}%`, `${data.feedback_up + data.feedback_down} rated`)}
        {stat("Escalations", data.escalations, "Talk to a human")}
      </div>
      <div className="mt-6 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
        <div className="flex items-center justify-between border-b border-[#eeeeF2] px-4 py-3">
          <div>
            <p className="text-sm font-extrabold">AI usage</p>
            <p className="text-[10px] text-[#92939d]">Tokens the assistant consumed in this window.</p>
          </div>
          <p className="text-[10px] text-[#92939d]">{data.ai_calls} calls · {data.ai_prompt_tokens + data.ai_completion_tokens} tokens · ~${Number(data.ai_estimated_cost_usd || 0).toFixed(4)}</p>
        </div>
        {(data.ai_by_model || []).length === 0
          ? <p className="p-6 text-xs text-[#92939d]">No usage in this window.</p>
          : data.ai_by_model.map((row) => (
            <div key={`${row.provider}-${row.model}`} className="flex items-center gap-3 border-t border-[#f0f0f3] px-4 py-3 text-xs">
              <span className="shrink-0 font-mono text-[10px] text-[#777883]">{row.provider}</span>
              <span className="min-w-0 flex-1 truncate" title={row.model}>{row.model}</span>
              <span className="shrink-0 text-[#92939d]">{row.calls} calls</span>
              <span className="shrink-0 font-bold text-[#777883]">{row.prompt_tokens + row.completion_tokens} tok</span>
            </div>
          ))}
      </div>
      <AdminSupportTickets token={token} notify={notify} onOpenTicket={setActiveTicketId} />
      <div className="mt-6 grid gap-5 xl:grid-cols-2">
        <div className="overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
          <div className="border-b border-[#eeeeF2] px-4 py-3">
            <p className="text-sm font-extrabold">Questions needing attention</p>
            <p className="text-[10px] text-[#92939d]">Ranked by down-votes, then volume.</p>
          </div>
          {data.top_questions.length === 0
            ? <p className="p-6 text-xs text-[#92939d]">No feedback yet in this window.</p>
            : data.top_questions.map((row) => (
              <div key={row.question} className="flex items-center justify-between gap-3 border-t border-[#f0f0f3] px-4 py-3 text-xs">
                <span className="min-w-0 flex-1 truncate" title={row.question}>{row.question}</span>
                <span className="shrink-0 text-[#777883]">{row.total} asked</span>
                <span className={`shrink-0 font-bold ${row.down > 0 ? "text-[#c2564b]" : "text-[#92939d]"}`}>{row.down} down</span>
              </div>
            ))}
        </div>
        <div className="overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
          <div className="border-b border-[#eeeeF2] px-4 py-3">
            <p className="text-sm font-extrabold">Not covered</p>
            <p className="text-[10px] text-[#92939d]">Questions no guide matched — content to add.</p>
          </div>
          {(data.uncovered_questions || []).length === 0
            ? <p className="p-6 text-xs text-[#92939d]">Nothing uncovered in this window.</p>
            : data.uncovered_questions.map((row) => (
              <div key={row.question} className="flex items-center justify-between gap-3 border-t border-[#f0f0f3] px-4 py-3 text-xs">
                <span className="min-w-0 flex-1 truncate" title={row.question}>{row.question}</span>
                <span className="shrink-0 font-bold text-[#c2564b]">×{row.total}</span>
              </div>
            ))}
        </div>
        <div className="overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
          <div className="border-b border-[#eeeeF2] px-4 py-3">
            <p className="text-sm font-extrabold">Recent feedback</p>
            <p className="text-[10px] text-[#92939d]">Latest ratings across all workspaces.</p>
          </div>
          {data.recent_feedback.length === 0
            ? <p className="p-6 text-xs text-[#92939d]">No feedback yet.</p>
            : data.recent_feedback.map((row, index) => (
              <div key={index} className="flex items-center gap-3 border-t border-[#f0f0f3] px-4 py-3 text-xs">
                <span className={`shrink-0 font-bold ${row.rating === "up" ? "text-[#6daf43]" : "text-[#c2564b]"}`}>{row.rating === "up" ? "Helpful" : "Not helpful"}</span>
                <span className="min-w-0 flex-1 truncate" title={row.question}>{row.question}</span>
                <span className="shrink-0 text-[#b0b1ba]">{new Date(row.created_at).toLocaleDateString()}</span>
              </div>
            ))}
        </div>
      </div>
    </>}
  </div>;
}

function AdminChmabaPaySettings({ token, notify, canManage = true }) {  const [settings, setSettings] = useState(null);  const [form, setForm] = useState({ mode: "mock", api_url: "", platform_store_id: "", api_key: "", webhook_secret: "" });  const [loading, setLoading] = useState(true);  const [saving, setSaving] = useState(false);  const [reveal, setReveal] = useState({ api_key: false, webhook_secret: false });  const [revealTarget, setRevealTarget] = useState(null);  const load = async (silent = false) => {    if (!silent) setLoading(true);    try {      const data = await api.chamabapaySettings(token);      setSettings(data);      setForm((current) => ({ ...current, mode: data.mode, api_url: data.api_url, platform_store_id: data.platform_store_id || "" }));    } catch (error) { notify(error.message || "Could not load ChmabaPay settings"); } finally { if (!silent) setLoading(false); }  };  useEffect(() => { load(); }, [token]);  const setField = (name, value) => setForm((current) => ({ ...current, [name]: value }));  const save = async () => {    if (!settings) return;    setSaving(true);    const body = { mode: form.mode, api_url: form.api_url.trim(), platform_store_id: form.platform_store_id.trim() };    if (form.api_key.trim()) body.api_key = form.api_key.trim();    if (form.webhook_secret.trim()) body.webhook_secret = form.webhook_secret.trim();    try {      await api.updateChamabapaySettings(token, body);      notify("ChmabaPay integration settings saved");      setForm((current) => ({ ...current, api_key: "", webhook_secret: "" }));      await load(true);    } catch (error) { notify(error.message || "Could not save ChmabaPay settings"); } finally { setSaving(false); }  };  const requestReveal = (secretKey, fieldName, label) => setRevealTarget({ secretKey, fieldName, label });  const performReveal = async (secretKey, fieldName) => {    try {      const res = await api.revealChamabapaySecret(token, fieldName);      setForm((current) => ({ ...current, [secretKey]: res.value || "" }));      setReveal((current) => ({ ...current, [secretKey]: true }));      notify("Secret revealed");    } catch (error) { notify(error.message || "Could not reveal secret"); }  };  const removeField = async (name, key) => {    setSaving(true);    try {      await api.updateChamabapaySettings(token, { [key]: "" });      await load(true);      notify("Field cleared");    } catch (error) { notify(error.message || "Could not update field"); } finally { setSaving(false); }  };  if (loading && !settings) return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex h-64 items-center justify-center text-xs text-[#999aa4]">Loading ChmabaPay settings...</div></div>;  const secretField = (label, key, secretKey, value, setValue, existing, placeholder, hint) => {    const shown = existing;    return <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">{label}</span><div className="flex gap-2"><div className="relative min-w-0 flex-1"><input type={reveal[secretKey] ? "text" : "password"} value={value} onChange={(event) => setValue(event.target.value)} placeholder={shown ? placeholder : "Enter the secret to store it in the platform database"} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 pr-12 text-sm outline-none focus:border-[#887bf3]" autoComplete="new-password" /></div><Button variant="outline" type="button" onClick={() => setReveal((current) => ({ ...current, [secretKey]: !current[secretKey] }))}>{reveal[secretKey] ? <Eye size={14} /> : <EyeOff size={14} />}</Button></div>{hint && <span className="mt-1.5 block text-[10px] leading-4 text-[#999aa4]">{hint}</span>}</label><div className="mt-3 flex items-center gap-2"><span className="text-[10px] font-semibold">{existing ? "Currently set (stored in database)." : "Not set - falling back to environment config."}</span>{existing && <button className="text-[10px] font-bold text-[#5b4be3] hover:underline disabled:opacity-40" disabled={!canManage} onClick={() => requestReveal(secretKey, key, label)}>Reveal</button>}{existing && <button className="text-[10px] font-bold text-[#c2564b] hover:underline" onClick={() => removeField(label, key)}>Remove override</button>}</div></div>;  };  const textRow = (label, name, placeholder, hint) => <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">{label}</span><input value={form[name]} onChange={(event) => setField(name, event.target.value)} placeholder={placeholder} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />{hint && <span className="mt-1.5 block text-[10px] leading-4 text-[#999aa4]">{hint}</span>}</label>;  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">ChmabaPay integration</h2><p className="mt-1 text-sm text-[#898a95]">Platform-level ChmabaPay account used to collect Chmaba plan payments and to broker merchant KHQR.</p></div><div className="flex items-center gap-2"><Badge tone={settings.mode === "live" ? "green" : "yellow"} dot>{settings.mode === "live" ? "Live mode" : "Test mode"}</Badge>{settings.environment === "production" && <Badge tone="red">Production</Badge>}</div></div><div className="mt-5 rounded-2xl border border-[#e3e8dc] bg-[#f8fcf4] px-4 py-3 text-xs leading-5 text-[#465142]"><p><span className="font-extrabold">How this is used:</span> plan billing and merchant KHQR go through ChmabaPay at <span className="font-mono text-[11px]">{settings.api_url}</span>. Register the webhook endpoint below in the ChmabaPay dashboard so Chmaba is notified when a payment settles (webhook POST with <span className="font-mono text-[11px]">X-ChmabaPay-Signature</span>).</p></div><div className="mt-5 grid gap-5 lg:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Mode</span><Dropdown value={form.mode} onChange={(v) => setField("mode", v)} options={[{ value: "mock", label: "Test mode (no real charges)" }, { value: "live", label: "Live (real ChmabaPay)" }]} /></label>{textRow("API URL", "api_url", "https://pay.chmaba.com", "ChmabaPay base URL.")}<div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">{secretField("API key", "api_key", "api_key", form.api_key, (value) => setField("api_key", value), settings.api_key_set, (settings.api_key_preview || "(stored)"), "Server-side key (ck_live_...). Authenticates every store on the ChmabaPay account.")}</div><div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">{secretField("Webhook signing secret", "webhook_secret", "webhook_secret", form.webhook_secret, (value) => setField("webhook_secret", value), settings.webhook_secret_set, (settings.webhook_secret_preview || "(stored)"), "Used to verify X-ChmabaPay-Signature on incoming webhooks.")}</div>{textRow("Platform store id", "platform_store_id", "st_...", "Optional. Auto-detected from the ChmabaPay internal store that collects Chmaba plan fees.")}{settings.resolved_platform_store_id && <p className="mt-1 text-[10px] text-[#84907e]">Effective (used for plan fees): {settings.resolved_platform_store_id}</p>}</div><div className="mt-5 grid gap-5 lg:grid-cols-2"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Current webhook endpoint</span><div className="flex items-center gap-2"><code className="min-w-0 flex-1 truncate rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] px-3.5 py-2.5 text-xs text-[#4d4e57]">{`${api.baseUrl}/webhooks/chamabapay`}</code><Button variant="outline" size="sm" onClick={() => { if (typeof navigator !== "undefined") navigator.clipboard?.writeText(`${api.baseUrl}/webhooks/chamabapay`).then(() => notify("Webhook URL copied")).catch(() => {}); }}><Copy size={13} /></Button></div><span className="mt-1.5 block text-[10px] leading-4 text-[#999aa4]">Register this URL in the ChmabaPay dashboard. Use your public API domain in production.</span></label></div><div className="mt-6 flex gap-2"><Button onClick={save} disabled={saving || !canManage}><Check size={15} /> Save integration settings</Button></div><Modal open={Boolean(revealTarget)} title="Reveal stored secret?" description="It will be shown in the field for this session only." onClose={() => setRevealTarget(null)} width="max-w-[420px]"><p className="rounded-xl bg-[#fafafd] p-4 text-sm leading-6 text-[#4d4e57]">Reveal the stored {revealTarget?.label || "secret"}? Only continue if you have permission to view it.</p><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" onClick={() => setRevealTarget(null)}>Cancel</Button><Button className="flex-1" onClick={() => { const target = revealTarget; setRevealTarget(null); if (target) performReveal(target.secretKey, target.fieldName); }}>Reveal</Button></div></Modal></div>;}function AdminPayments({ token, notify, user }) {  const [tab, setTab] = useState("links");  return <div><div className="mx-auto max-w-[1460px] px-5 pt-6 lg:px-8"><div className="flex w-full flex-col gap-1 rounded-xl border border-[#e4e4eb] bg-[#f5f5f8] p-1 sm:inline-flex sm:w-auto sm:flex-row"><button onClick={() => setTab("links")} className={`flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 py-2 text-xs font-bold transition sm:min-h-0 ${tab === "links" ? "bg-[#6957f5] text-white shadow-sm" : "text-[#747580] hover:text-[#202128]"}`}><QrCode size={14} /> Merchant KHQR links</button><button onClick={() => setTab("chamabapay")} className={`flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 py-2 text-xs font-bold transition sm:min-h-0 ${tab === "chamabapay" ? "bg-[#6957f5] text-white shadow-sm" : "text-[#747580] hover:text-[#202128]"}`}><Landmark size={14} /> ChmabaPay integration</button></div></div>{tab === "chamabapay" ? <AdminChmabaPaySettings token={token} notify={notify} canManage={user?.platform_role === "super_admin"} /> : <AdminPaymentLinkManager token={token} notify={notify} canManage={user?.platform_role === "super_admin"} />}</div>;}function AdminPaymentLinkManager({ token, notify, canManage = false }) {
  const [companies, setCompanies] = useState([]);
  const [stores, setStores] = useState([]);
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [busyId, setBusyId] = useState("");
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(null);
  const [draftLink, setDraftLink] = useState("");
  const [savingLink, setSavingLink] = useState(false);
  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.adminPaymentLinks(token, { ...(filter !== "all" ? { status: filter } : {}), ...(search.trim() ? { search: search.trim() } : {}) });
      setCompanies(data.companies || []);
      setStores(data.stores || []);
    } catch (error) { notify(error.message || "Could not load payment links"); } finally { if (!silent) setLoading(false); }
  };
  useEffect(() => { const timer = window.setTimeout(() => load(), 350); return () => window.clearTimeout(timer); }, [filter, search, token]);
  const setStatus = async (scope, id, currency, status, name) => {
    setBusyId(`status:${scope}:${id}:${currency}`);
    try {
      await api.adminUpdatePaymentLink(token, scope, id, { aba_payway_status: status, currency });
      notify(status === "active" ? `${name} ${currency} approved - KHQR checkout enabled` : `${name} ${currency} moved back to pending review`);
      await load(true);
    } catch (error) { notify(error.message || "Could not update payment link"); } finally { setBusyId(""); }
  };
  // Re-verify is the only action that actually asks ChmabaPay to validate a saved
  // link. Approving only moves the review label, so a link in "Failed verification"
  // can be cleared purely by fixing the link at the provider - never by approving it.
  const verify = async (scope, id, currency, name) => {
    setBusyId(`verify:${scope}:${id}:${currency || "all"}`);
    try {
      const result = await api.adminVerifyPaymentLink(token, scope, id, currency ? { currency } : {});
      const outcome = (result.results || []).map((item) => `${item.currency}: ${item.message}`).join(" ");
      notify(`${name} - ${outcome || "link re-verified"}`);
      await load(true);
    } catch (error) { notify(error.message || "Could not re-verify the payment link"); } finally { setBusyId(""); }
  };
  // Correcting the URL itself is a super-admin action: it decides where the
  // merchant's money is deposited. The backend audits the previous URL, and the
  // new one is validated by ChmabaPay before it is saved.
  const openEdit = (row, entry) => { setEditing({ scope: row.scope, id: row.id, currency: entry.currency, name: row.displayName }); setDraftLink(entry.link || ""); };
  const saveLink = async () => {
    const target = editing;
    const link = draftLink.trim();
    if (!target || !link) return;
    setSavingLink(true);
    try {
      const result = await api.adminSetPaymentLink(token, target.scope, target.id, { currency: target.currency, link });
      const outcome = (result.results || []).map((item) => item.message).join(" ");
      notify(`${target.name} ${target.currency} - ${outcome || "link saved"}`);
      setEditing(null);
      await load(true);
    } catch (error) { notify(error.message || "Could not save the payment link"); } finally { setSavingLink(false); }
  };
  const tone = (status) => status === "active" ? "green" : status === "pending" ? "yellow" : status === "error" ? "red" : "neutral";
  const label = (status) => status === "active" ? "Active" : status === "pending" ? "Pending review" : status === "error" ? "Failed verification" : "Not connected";
  const allLinks = [...companies, ...stores].flatMap((item) => item.links || []);
  const countOf = (status) => allLinks.filter((entry) => entry.status === status).length;
  const entriesFor = (row) => (row.links && row.links.length ? row.links : row.aba_payway_link ? [{ currency: "USD", link: row.aba_payway_link, status: row.aba_payway_status }] : []);
  const linkCell = (link) => link ? <div className="min-w-0"><p className="truncate font-mono text-[11px] text-[#4d4e57]" title={link}>{link}</p><a href={link} target="_blank" rel="noopener noreferrer" className="mt-1 inline-flex items-center gap-1 text-[10px] font-semibold text-[#6957f5] hover:underline">Open link <ExternalLink size={10} /></a></div> : <span className="text-[#999aa4]">-</span>;
  const currencyRow = (row, entry) => <div key={entry.currency} className="grid grid-cols-[52px_minmax(0,1fr)] items-center gap-2 rounded-xl border border-[#f0f0f3] bg-[#fcfcfd] px-3 py-2 sm:grid-cols-[52px_minmax(0,1fr)_auto_auto]">
    <span className="inline-flex h-6 items-center justify-center rounded-md bg-white text-[10px] font-extrabold tracking-[.06em] text-[#4d4e57] ring-1 ring-[#e9e9ef]">{entry.currency}</span>
    {linkCell(entry.link)}
    <span className="col-start-2 sm:col-start-auto"><Badge tone={tone(entry.status)} dot>{label(entry.status)}</Badge></span>
    <div className="col-span-2 flex flex-wrap items-center justify-end gap-1.5 sm:col-span-1">
      {canManage && <Button size="xs" variant="ghost" disabled={savingLink} onClick={() => openEdit(row, entry)}><Settings2 size={12} /> Edit</Button>}
      <Button size="xs" variant="outline" disabled={busyId === `verify:${row.scope}:${row.id}:${entry.currency}`} onClick={() => verify(row.scope, row.id, entry.currency, row.displayName)}><RefreshCw size={12} /> Re-verify</Button>
      {entry.status === "pending" && <Button size="xs" disabled={busyId === `status:${row.scope}:${row.id}:${entry.currency}`} onClick={() => setStatus(row.scope, row.id, entry.currency, "active", row.displayName)}><Check size={12} /> Approve</Button>}
      {entry.status === "active" && <Button size="xs" variant="outline" disabled={busyId === `status:${row.scope}:${row.id}:${entry.currency}`} onClick={() => setStatus(row.scope, row.id, entry.currency, "pending", row.displayName)}><RefreshCw size={12} /> Set pending</Button>}
    </div>
  </div>;
  const linkRow = (row) => <div key={row.id} className="border-t border-[#f0f0f3] px-1 py-3.5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="break-words text-xs font-bold">{row.displayName}</p>
        <p className="mt-0.5 text-[10px] text-[#999aa4]">{row.scope === "store" ? "Store-level connection" : `Company-wide - ${row.store_count} store(s)`}</p>
      </div>
      {entriesFor(row).length > 1 && <Button size="xs" variant="outline" disabled={busyId === `verify:${row.scope}:${row.id}:all`} onClick={() => verify(row.scope, row.id, null, row.displayName)}><RefreshCw size={12} /> Re-verify all</Button>}
    </div>
    <div className="mt-2 space-y-1.5">{entriesFor(row).map((entry) => currencyRow(row, entry))}</div>
  </div>;
  const group = (title, blurb, rows) => <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div><h3 className="text-sm font-extrabold">{title}</h3><p className="mt-1 text-[11px] text-[#999aa4]">{blurb}</p></div><div className="mt-4"><div>{rows.length === 0 ? <div className="flex h-28 items-center justify-center text-xs text-[#999aa4]">No links {filter === "all" ? "submitted yet" : `with status "${filter}"`}.</div> : rows.map(linkRow)}</div></div></div>;
  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Payment links</h2><p className="mt-1 text-sm text-[#898a95]">Merchant ABA PayWay links submitted for ChmabaPay KHQR checkout, per currency.</p></div><div className="flex flex-wrap items-center gap-2">{countOf("active") > 0 && <Badge tone="green" dot>{countOf("active")} active</Badge>}{countOf("pending") > 0 && <Badge tone="yellow" dot>{countOf("pending")} pending</Badge>}{countOf("error") > 0 && <Badge tone="red" dot>{countOf("error")} failed</Badge>}</div></div><div className="mt-5 rounded-2xl border border-[#e3e8dc] bg-[#f8fcf4] px-4 py-3 text-xs leading-5 text-[#465142]"><p><span className="font-extrabold">How to enable a merchant's KHQR:</span> the merchant submits their ABA PayWay link in Settings -&gt; Bank &amp; KHQR and it is registered with ChmabaPay automatically. A merchant can hold a USD and a KHR link at once; each is listed on its own row. <span className="font-semibold">Re-verify</span> asks ChmabaPay to validate a saved link again - that is what clears a failed one. <span className="font-semibold">Approve</span> only moves the review label. Super admins can correct the URL itself with <span className="font-semibold">Edit</span>.</p></div><div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><div className="flex flex-wrap rounded-lg bg-[#f2f2f5] p-1">{["all", "pending", "active", "error"].map((value) => <button key={value} onClick={() => setFilter(value)} className={`rounded-md px-3 py-1.5 text-[10px] font-bold capitalize ${filter === value ? "bg-white text-[#4d4e57] shadow-sm" : "text-[#9697a0]"}`}>{value === "all" ? "All" : value === "error" ? "Failed" : value}</button>)}</div><div className="relative w-full sm:max-w-[340px]"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search company or store..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" /></div></div>{loading ? <p className="mt-8 text-center text-xs text-[#999aa4]">Loading payment links...</p> : <div className="mt-5 space-y-5">{group("Company-wide links", "One ABA account shared by every store in the workspace.", companies.map((item) => ({ ...item, scope: "company", displayName: item.name })))}{group("Store-level links", "Per-store ABA accounts that override the company-wide link.", stores.map((item) => ({ ...item, scope: "store", displayName: `${item.company_name} / ${item.name}` })))}</div>}<Modal open={Boolean(editing)} title={editing ? `Change the ${editing.currency} ABA PayWay link` : "Change ABA PayWay link"} description={editing ? `${editing.name} - the new link is registered with ChmabaPay before it is saved, and the previous URL stays in the audit log.` : ""} onClose={() => { if (!savingLink) setEditing(null); }} width="max-w-[520px]"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">{editing?.currency || ""} link</span><input value={draftLink} onChange={(event) => setDraftLink(event.target.value)} placeholder="https://link.payway.com.kh/ABAPAY..." className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 font-mono text-xs outline-none focus:border-[#887bf3]" autoFocus /></label><p className="mt-2 text-[11px] leading-4 text-[#92939d]">Paste the share link exactly as ABA PayWay shows it. Only change a link the merchant has confirmed - this decides where their money is deposited.</p><div className="mt-5 flex gap-2"><Button variant="outline" className="flex-1" disabled={savingLink} onClick={() => setEditing(null)}>Cancel</Button><Button className="flex-1" disabled={savingLink || !draftLink.trim()} onClick={saveLink}>{savingLink ? "Verifying..." : "Save and verify"}</Button></div></Modal></div>;}
function AdminBillingPayments({ token }) {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [analytics, setAnalytics] = useState(null);
  const [selectedCompany, setSelectedCompany] = useState(null);
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const params = {};
      if (status) params.status = status;
      if (search.trim()) params.search = search.trim();
      const [data, summary] = await Promise.all([
        api.adminBillingPayments(token, params),
        api.adminBillingAnalytics(token),
      ]);
      setRows(data);
      setAnalytics(summary);
    } catch (requestError) {
      setError(requestError.message || "Could not load billing payments");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    const timer = setTimeout(() => { load(); }, search.trim() ? 250 : 0);
    return () => clearTimeout(timer);
  }, [token, status, search]);
  const [refundRow, setRefundRow] = useState(null);
  const [refundStep, setRefundStep] = useState(null);
  const startRefund = (row) => setRefundRow(row);
  const submitRefundAmount = (raw) => {
    const row = refundRow;
    setRefundRow(null);
    if (!row) return;
    setRefundStep({ row, raw });
  };
  const submitRefundReason = async (reason) => {
    const pending = refundStep;
    setRefundStep(null);
    if (!pending) return;
    setError("");
    setNotice("");
    try {
      await api.adminRefundBillingPayment(token, pending.row.id, { amount: Number(pending.raw), reason: (reason || "").trim() || null });
      setNotice(`Refund recorded for ${pending.row.company_name || "the payment"}`);
      await load();
    } catch (requestError) {
      setError(requestError.message || "Could not record the refund");
    }
  };
  const statuses = ["", "pending", "paid", "failed", "expired", "canceled"];
  const breakdown = Object.fromEntries((analytics?.status_breakdown || []).map((item) => [item.status, item]));
  const usdShown = rows.filter((row) => row.currency_code === "USD").reduce((sum, row) => sum + Number(row.amount || 0), 0);
  const dateText = (value) => (value ? new Date(value).toLocaleDateString() : "");
  const periodText = (row) => row.period_start && row.period_end ? `${dateText(row.period_start)} → ${dateText(row.period_end)}` : row.period_end ? `ends ${dateText(row.period_end)}` : "-";
  const waitingText = (row) => {
    if (row.status !== "pending") return "";
    const hours = (Date.now() - new Date(row.created_at).getTime()) / 3600000;
    return Number.isFinite(hours) && hours >= 24 ? `${Math.floor(hours / 24)}d waiting` : "";
  };
  const openCompany = (row) => {
    if (!row.company_id) return;
    setSelectedCompany({ id: row.company_id, name: row.company_name || "Company" });
  };
  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <AdminPageHeader
      title="Billing payments"
      description="Plan-fee payments, the owner to contact, and whether the subscription it paid for is still active. Paid charges can be corrected with a recorded refund."
      actions={<Button variant="outline" size="sm" onClick={load} disabled={loading}>{loading ? "Refreshing..." : "Refresh"}</Button>}
    />
    {analytics && <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4">
        <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">MRR</p>
        <p className="mt-1.5 text-xl font-extrabold tracking-[-.04em]">{money(Number(analytics.mrr || 0), "USD")}</p>
        <p className="mt-1 text-[10px] text-[#92939d]">ARR {money(Number(analytics.arr || 0), "USD")} · {analytics.active_subscriptions} active</p>
      </div>
      <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4">
        <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Plan revenue (30d)</p>
        <p className="mt-1.5 text-xl font-extrabold tracking-[-.04em]">{money(Number(analytics.revenue_30d || 0), "USD")}</p>
        <p className="mt-1 text-[10px] text-[#92939d]">{money(Number(analytics.revenue_total || 0), "USD")} all time</p>
      </div>
      <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4">
        <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Payment success</p>
        <p className="mt-1.5 text-xl font-extrabold tracking-[-.04em]">{analytics.payment_success_rate == null ? "-" : `${Math.round(analytics.payment_success_rate * 100)}%`}</p>
        <p className="mt-1 text-[10px] text-[#92939d]">{analytics.payments_paid}/{analytics.payments_total} paid · {analytics.payments_pending} pending · {analytics.pending_subscriptions} pending subs</p>
      </div>
      <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4">
        <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Refunds</p>
        <p className="mt-1.5 text-xl font-extrabold tracking-[-.04em]">{money(Number(analytics.refunds_total || 0), "USD")}</p>
        <p className="mt-1 text-[10px] text-[#92939d]">Net {money(Number(analytics.revenue_total || 0) - Number(analytics.refunds_total || 0), "USD")} all time</p>
      </div>
    </div>}
    {analytics && analytics.plan_mix.length > 0 && <div className="mt-3 flex flex-wrap gap-2">{analytics.plan_mix.map((plan) => <span key={plan.plan_code} className="inline-flex items-center gap-2 rounded-xl border border-[#e9e9ef] bg-white px-3 py-2 text-xs"><span className="font-bold capitalize text-[#4d4e57]">{plan.plan_code}</span><span className="text-[#92939d]">{plan.subscriptions} subs</span><span className="font-semibold text-[#6957f5]">{money(Number(plan.mrr || 0), "USD")}</span></span>)}</div>}
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {notice && <p className="mt-5 rounded-xl border border-[#dfe8d7] bg-[#f6fbf3] px-3 py-2.5 text-xs text-[#4f9b3a]">{notice}</p>}
    <div className="mt-6 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
      <div className="flex flex-col gap-3 border-b border-[#f0f0f3] px-4 py-4 xl:flex-row xl:items-center xl:justify-between">
        <div className="flex flex-wrap gap-1.5">{statuses.map((value) => {
          const summary = value ? breakdown[value] : null;
          return <button key={value || "all"} type="button" onClick={() => setStatus(value)} className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[11px] font-bold capitalize transition ${status === value ? "bg-[#6957f5] text-white" : "bg-[#f5f5f8] text-[#6d6e78] hover:bg-[#ececf2]"}`}>{value || "All"}{summary && <span className={status === value ? "text-white/80" : "text-[#a1a2ab]"}>{summary.payments}</span>}</button>;
        })}</div>
        <div className="relative w-full max-w-[340px]">
          <Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Company, owner email, or reference..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" />
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[1120px] text-left text-xs">
          <thead>
            <tr className="border-b border-[#eeeeF2] text-[10px] uppercase tracking-[.12em] text-[#92939d]">
              <th className="px-4 py-3">Customer &amp; owner</th>
              <th className="px-4 py-3">Plan &amp; period</th>
              <th className="px-4 py-3">Amount &amp; reference</th>
              <th className="px-4 py-3">Payment</th>
              <th className="px-4 py-3">Access</th>
              <th className="px-4 py-3">Created</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>{loading ? <tr><td colSpan={7} className="px-4 py-6 text-center text-[#999aa4]">Loading...</td></tr> : rows.length === 0 ? <tr><td colSpan={7} className="px-4 py-6 text-center text-[#999aa4]">No payments match.</td></tr> : rows.map((row) => {
            const waiting = waitingText(row);
            return <tr key={row.id} className={`border-b border-[#f0f0f3] align-top last:border-0 ${waiting ? "bg-[#fffbf2]" : ""}`}>
              <td className="px-4 py-3">
                <button type="button" onClick={() => openCompany(row)} disabled={!row.company_id} className="max-w-[260px] text-left">
                  <p className={`truncate font-bold text-[#4d4e57] ${row.company_id ? "hover:text-[#6957f5]" : ""}`}>{row.company_name || row.company_id || "-"}</p>
                  {row.company_owner_name || row.company_owner_email ? <>
                    <p className="mt-1 truncate text-[10px] font-semibold text-[#777883]">{row.company_owner_name || "Owner"}</p>
                    {row.company_owner_email && <p className="truncate text-[10px] text-[#999aa4]">{row.company_owner_email}</p>}
                  </> : <p className="mt-1 text-[10px] text-[#a1a2ab]">No owner on record</p>}
                </button>
                {row.company_is_active === false && <Badge tone="red">suspended</Badge>}
              </td>
              <td className="px-4 py-3">
                <p className="font-semibold capitalize text-[#4d4e57]">{row.plan_code || "-"}{row.billing_cycle ? ` / ${row.billing_cycle}` : ""}</p>
                <p className="mt-1 text-[10px] text-[#999aa4]">{periodText(row)}</p>
              </td>
              <td className="px-4 py-3">
                <p className="font-bold text-[#4d4e57]">{money(Number(row.amount), row.currency_code)}</p>
                <p className="mt-1 text-[10px] capitalize text-[#999aa4]">{row.provider || "manual"}</p>
                <p className="mt-0.5 max-w-[190px] truncate font-mono text-[10px] text-[#777883]" title={row.reference_id}>{row.reference_id}</p>
              </td>
              <td className="px-4 py-3">
                <Badge tone={row.status === "paid" ? "green" : row.status === "pending" ? "yellow" : row.status === "failed" ? "red" : "neutral"}>{row.status}</Badge>
                {waiting && <p className="mt-1 text-[10px] font-semibold text-[#ad7d1c]">{waiting}</p>}
              </td>
              <td className="px-4 py-3">
                {row.subscription_status ? <Badge tone={row.subscription_status === "active" ? "green" : row.subscription_status === "pending" ? "yellow" : "neutral"}>{row.subscription_status}</Badge> : <span className="text-[#c0c1c9]">-</span>}
                <p className="mt-1 text-[10px] text-[#999aa4]">{row.subscription_ends_at ? `ends ${dateText(row.subscription_ends_at)}` : "no end date"}</p>
              </td>
              <td className="px-4 py-3">
                <p className="text-[#777883]">{new Date(row.created_at).toLocaleString()}</p>
                <p className="mt-1 text-[10px] text-[#999aa4]">{row.fulfilled_at ? `fulfilled ${new Date(row.fulfilled_at).toLocaleString()}` : row.approved_at ? `approved ${new Date(row.approved_at).toLocaleString()}` : "not fulfilled"}</p>
              </td>
              <td className="px-4 py-3 text-right">{row.status === "paid" ? <Button variant="outline" size="xs" onClick={() => startRefund(row)}>Record refund</Button> : <span className="text-[#c0c1c9]">-</span>}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#f0f0f3] px-4 py-3 text-[10px] text-[#999aa4]">
        <span>{loading ? "Refreshing..." : `${rows.length} shown · ${money(usdShown, "USD")} USD`}</span>
        <span>Latest 100 matches. Search by company, owner, or reference to find older payments.</span>
      </div>
    </div>
    {refundRow && <PromptDialog open title="Record refund" description={`Refund for ${refundRow.company_name || "this payment"}.`} label={`Amount (max ${refundRow.amount})`} type="number" defaultValue={String(refundRow.amount || "")} confirmLabel="Next" required onConfirm={submitRefundAmount} onCancel={() => setRefundRow(null)} />}
    {refundStep && <PromptDialog open title="Refund reason" description="Optional note stored with the refund." label="Reason" placeholder="e.g. duplicate charge" confirmLabel="Record refund" onConfirm={submitRefundReason} onCancel={() => setRefundStep(null)} />}
    {selectedCompany && <CompanyDetailModal company={selectedCompany} token={token} onClose={() => setSelectedCompany(null)} />}
  </div>;}

function CompanyDetailModal({ company, token, onClose }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setDetail(null);
    setError("");
    setLoading(true);
    api.adminCompanyDetail(token, company.id)
      .then((data) => { if (active) setDetail(data); })
      .catch((requestError) => { if (active) setError(requestError.message || "Could not load company"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token, company.id]);
  const owner = detail?.members?.find((member) => member.role === "owner");
  const description = company.country ? `${company.country} · ${company.default_currency_code}` : "Owner, people, plan and money.";
  return <Modal open title={company.name || "Company"} description={description} onClose={onClose} width="max-w-[780px]">
    <div className="space-y-5 p-5">{error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}{loading ? <p className="py-8 text-center text-xs text-[#999aa4]">Loading health...</p> : detail && <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Stores</p><p className="mt-1 text-lg font-extrabold">{detail.store_count}</p></div>
        <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Members</p><p className="mt-1 text-lg font-extrabold">{detail.member_count}</p></div>
        <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Customers</p><p className="mt-1 text-lg font-extrabold">{detail.customer_count}</p></div>
        <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Sales</p><p className="mt-1 text-lg font-extrabold">{money(Number(detail.gmv_total || 0), detail.gmv_currency)}</p></div>
        <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Plan fees</p><p className="mt-1 text-lg font-extrabold">{money(Number(detail.revenue_total || 0), "USD")}</p></div>
      </div>
      <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2.5 text-xs">
        <Badge tone={detail.is_active ? "green" : "red"} dot>{detail.is_active ? "Active" : "Suspended"}</Badge>
        <span className="text-[#777883]">Plan <strong className="capitalize text-[#4d4e57]">{detail.plan_code || "-"}</strong>{detail.billing_cycle ? ` / ${detail.billing_cycle}` : ""}</span>
        <Badge tone={detail.subscription_status === "active" ? "green" : detail.subscription_status === "pending" ? "yellow" : "neutral"}>{detail.subscription_status || "no subscription"}</Badge>
        <span className="text-[#777883]">{detail.orders_total} paid orders</span>
        <span className="text-[#999aa4]">Last activity {detail.last_activity ? new Date(detail.last_activity).toLocaleString() : "never"}</span>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3 py-2.5">
        <div className="min-w-0">
          <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Owner</p>
          {owner ? <>
            <p className="mt-0.5 truncate text-xs font-bold text-[#4d4e57]">{owner.full_name}</p>
            <a href={`mailto:${owner.email}`} className="mt-0.5 block truncate text-[10px] text-[#6957f5] hover:underline">{owner.email}</a>
          </> : <p className="mt-0.5 text-xs text-[#999aa4]">No owner membership on record.</p>}
        </div>
        {owner && <a href={`mailto:${owner.email}`} className="inline-flex h-8 items-center rounded-lg border border-[#dedee7] bg-white px-2.5 text-xs font-semibold text-[#282930] hover:border-[#bdbbc9]">Email owner</a>}
      </div>
      <div>
        <p className="text-sm font-extrabold">Stores</p>{detail.stores.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No stores.</p> : <div className="mt-2 space-y-2">{detail.stores.map((store) => <div key={store.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><div className="min-w-0"><p className="truncate font-bold text-[#4d4e57]">{store.name}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">{store.currency_code} · opened {new Date(store.created_at).toLocaleDateString()}</p></div><Badge tone={store.is_active ? "green" : "red"}>{store.is_active ? "active" : "paused"}</Badge></div>)}</div>}
      </div>
      <div>
        <p className="text-sm font-extrabold">Members &amp; roles</p>{detail.members.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No members.</p> : <div className="mt-2 space-y-2">{detail.members.map((member) => <div key={member.user_id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><div className="min-w-0"><p className="truncate font-bold text-[#4d4e57]">{member.full_name}</p><p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{member.email}</p></div><div className="flex items-center gap-2"><Badge tone="violet">{member.role}</Badge><Badge tone={member.status === "active" ? "green" : "neutral"}>{member.status}</Badge></div></div>)}</div>}
      </div>
      <div>
        <p className="text-sm font-extrabold">Recent activity</p>{detail.recent_activity.length === 0 ? <p className="mt-2 text-xs text-[#999aa4]">No activity recorded.</p> : <div className="mt-2 space-y-2">{detail.recent_activity.map((item) => <div key={item.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{item.title}</span><span className="shrink-0 text-[10px] text-[#999aa4]">{new Date(item.created_at).toLocaleString()}</span></div>)}</div>}
      </div>
    </>}</div>
  </Modal>;
}

function AdminTablePage({ title, description, search, setSearch, columns, rows, extra, loading, gridTemplate = "repeat(5, minmax(0, 1fr))", minWidth = 720 }) {  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">{title}</h2><p className="mt-1 text-sm text-[#898a95]">{description}</p></div>{extra}</div><div className="mt-7 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6"><div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">{setSearch && <div className="relative w-full max-w-[380px]"><Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${title.toLowerCase()}...`} className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" />{}</div>}{loading && <span className="text-[10px] font-semibold text-[#999aa4]">Refreshing...</span>}</div><div className="app-scrollbar mt-5 overflow-x-auto"><div className="grid gap-3 bg-[#fafafd] px-4 py-3 text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]" style={{ gridTemplateColumns: gridTemplate, minWidth }}>{columns}</div>{rows}{rows.length === 0 && <p className="py-14 text-center text-xs text-[#999aa4]">No records found.</p>}</div></div></div>;}function AdminPlans({ plans, featureCatalog = [], onSave, loading, canManage = true }) {  // The API's capability catalog is the source of truth, so a new gate appears in this editor automatically. The inline list is only a fallback for a failed request.
  const FEATURE_OPTIONS = featureCatalog.length ? featureCatalog.map((item) => [item.key, item.label]) : [["inventory_management", "Inventory management"], ["held_orders", "Hold & resume orders"], ["refunds", "Refunds"], ["khqr_payments", "KHQR / online payments"], ["multi_currency", "Multi-currency & exchange rates"], ["shift_management", "Shift management"], ["email_receipts", "Email receipts"], ["purchasing", "Suppliers & purchase orders"], ["advanced_reports", "Advanced reports & exports"], ["roles_permissions", "Staff accounts & store access"], ["table_management", "Restaurant mode (tables, kitchen, delivery)"], ["loyalty", "Customer loyalty points"], ["online_ordering", "Online ordering & QR menu"], ["delivery_dispatch", "Delivery dispatch board"], ["combos", "Combos & meal deals"], ["serials_warranty", "Serials, warranty & trade-in"], ["batches_expiry", "Batches & expiry"], ["consolidated_reports", "Multi-store consolidated reports"], ["custom_roles", "Custom roles & approvals"], ["priority_support", "Priority support"]];  const empty = { code: "", name: "", description: "", monthly_price: 0, max_stores: 1, max_members: 1, transaction_limit: 0, capabilities: {}, is_active: true, active_subscriptions: 0 };  const [editing, setEditing] = useState(null);  const [draft, setDraft] = useState(empty);  const [isNew, setIsNew] = useState(false);  const [saving, setSaving] = useState(false);  const marketingBullets = (plan) => { const features = []; features.push(Number(plan.max_stores) > 1 ? `Up to ${plan.max_stores} stores` : "1 store"); features.push(Number(plan.max_members) > 1 ? `Up to ${plan.max_members} team members` : "1 owner account"); if (Number(plan.transaction_limit) > 0) features.push(`${Number(plan.transaction_limit).toLocaleString()} transactions per month`); if (Number(plan.monthly_price) <= 0) features.push("Basic POS with cash", "Barcode & SKU search", "Receipt printing & templates", "Customer management", "Weekly sales reports"); FEATURE_OPTIONS.forEach(([key, label]) => { if (plan.capabilities[key]) features.push(label); }); return features; };  const openCreate = () => { setDraft(empty); setIsNew(true); setEditing({ code: "" }); };  const openEdit = (plan) => { setDraft({ code: plan.code, name: plan.name || "", description: plan.description || "", monthly_price: Number(plan.monthly_price || 0), max_stores: plan.max_stores, max_members: plan.max_members, transaction_limit: plan.transaction_limit, capabilities: { ...(plan.capabilities || {}) }, is_active: plan.is_active, active_subscriptions: Number(plan.active_subscriptions || 0) }); setIsNew(false); setEditing({ code: plan.code }); };  const setCap = (key, value) => setDraft((current) => ({ ...current, capabilities: { ...current.capabilities, [key]: value } }));  const codeValid = !isNew || /^[a-z0-9]+(?:[-_][a-z0-9]+)*$/.test(draft.code.trim()); const priceValid = !isNew || Number(draft.monthly_price) > 0; const save = async () => { if (!draft.name.trim() || !codeValid || !priceValid) return; setSaving(true); try { const body = { code: draft.code.trim(), name: draft.name.trim(), description: draft.description.trim() || null, monthly_price: Number(draft.monthly_price) || 0, max_stores: Number(draft.max_stores) || 1, max_members: Number(draft.max_members) || 1, transaction_limit: Number(draft.transaction_limit) || 0, capabilities: draft.capabilities, is_active: draft.is_active }; await onSave(isNew ? { create: true, ...body } : { code: draft.code, ...body }); setEditing(null); } catch (requestError) { /* surface via parent */ } finally { setSaving(false); } };  const bullets = marketingBullets(draft);
  const BILLING_CYCLES = [
    { key: "monthly", label: "Monthly", multiplier: 1, discount: 0, badge: null, billedLabel: "billed monthly" },
    { key: "semi_annual", label: "Semi-annual", multiplier: 6, discount: 0.15, badge: "Save 15%", billedLabel: "billed every 6 months" },
    { key: "annual", label: "Annual", multiplier: 12, discount: 0.2, badge: "Save 20%", billedLabel: "billed annually" },
  ];
  const [billingCycle, setBillingCycle] = useState("monthly");
  const cycle = BILLING_CYCLES.find((item) => item.key === billingCycle) || BILLING_CYCLES[0];
  const moneyUsd = (value) => `$${value.toFixed(2)}`;
  const perMonth = (plan) => (Number(plan?.monthly_price) || 0) * (1 - cycle.discount);
  const planPriceText = (plan) => Number(plan?.monthly_price) > 0 ? moneyUsd(perMonth(plan)) : "$0.00";
  const planTotalText = (plan) => Number(plan?.monthly_price) > 0 ? `${moneyUsd(perMonth(plan) * cycle.multiplier)} ${cycle.billedLabel}` : "Free forever";  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8"><div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end"><div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Plans & features</h2><p className="mt-1 text-sm text-[#898a95]">Pricing, limits, and included features for every tier.</p></div><Button size="sm" disabled={!canManage} onClick={openCreate}><Plus size={15} /> New plan</Button></div>{loading && <p className="mt-4 text-xs text-[#999aa4]">Refreshing...</p>}<div className="mt-6 flex flex-wrap items-center justify-center gap-3">
  <div className="inline-flex rounded-xl border border-[#e4e4eb] bg-[#f5f5f8] p-1">
    {BILLING_CYCLES.map((item) => (
      <button key={item.key} type="button" onClick={() => setBillingCycle(item.key)} className={`relative rounded-lg px-4 py-2 text-xs font-bold transition ${billingCycle === item.key ? "bg-[#6957f5] text-white shadow-sm" : "text-[#747580] hover:text-[#202128]"}`}>
        {item.label}
        {item.badge && <span className={`ml-1.5 text-[9px] ${billingCycle === item.key ? "text-[#c4f27c]" : "text-[#6957f5]"}`}>{item.badge}</span>}
      </button>
    ))}
  </div>
</div>
<div className="mt-7 grid gap-4 lg:grid-cols-3">
  {plans.map((plan) => {
    const enabled = plan.is_active !== false;
    const features = (plan.marketing_features && plan.marketing_features.length) ? plan.marketing_features : marketingBullets(plan);
    const subtitle = plan.description || (Number(plan.transaction_limit || 0) > 0 ? `${Number(plan.transaction_limit).toLocaleString()} transactions${Number(plan.monthly_price) > 0 ? " / billing period" : ""}` : "");
    return (
      <div key={plan.code} className={`flex flex-col rounded-2xl border p-5 ${enabled ? "border-[#e8e8ee] bg-white" : "border-[#e7e0da] bg-[#faf6f2]"}`}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-extrabold">{plan.name}</p>
              {!enabled && <Badge tone="neutral">archived</Badge>}
            </div>
            <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-wide text-[#a1a2ab]">{plan.code}</p>
            {subtitle && <p className="mt-1.5 text-xs leading-5 text-[#6d6e78]">{subtitle}</p>}
          </div>
          <div className="shrink-0 text-right">
            <p className="text-2xl font-extrabold tracking-[-.05em] text-[#202128]">{planPriceText(plan)}<span className="ml-1 text-[11px] font-medium text-[#92939d]">/mo</span></p>
            <p className="mt-1 text-[10px] text-[#92939d]">{planTotalText(plan)}</p>
          </div>
        </div>
        <div className="my-5 h-px bg-[#eeeeF2]" />
        <div className="flex-1 space-y-2.5">
          {features.map((feature) => (
            <p key={feature} className={`flex items-start gap-2 text-xs ${enabled ? "text-[#6c6d77]" : "text-[#a29b94]"}`}><Check size={13} className="mt-0.5 shrink-0 text-[#65a33c]" />{feature}</p>
          ))}
        </div>
        <div className="mt-6 flex gap-2 border-t border-[#f0f0f3] pt-4">
          <Button variant="outline" size="sm" className="flex-1" disabled={!canManage} onClick={() => openEdit(plan)}><Edit3 size={13} /> Edit</Button>
          <Button variant={enabled ? "ghost" : "soft"} size="sm" className="flex-1" disabled={!canManage || plan.code === "free"} title={plan.code === "free" ? "The Free plan is the fallback and must stay active" : undefined} onClick={() => onSave({ code: plan.code, is_active: !enabled })}>{plan.code === "free" ? "Required" : enabled ? "Archive" : "Restore"}</Button>
        </div>
      </div>
    );
  })}
</div><Modal open={Boolean(editing)} title={isNew ? "Create plan" : `Edit ${editing?.code} plan`} description={isNew ? "Set pricing, limits, and capabilities - marketing bullets update automatically." : `${draft.active_subscriptions || 0} active subscriber(s) keep their current terms until renewal. Edits apply to new purchases and renewals.`} onClose={() => setEditing(null)} width="max-w-[680px]"><div className="space-y-4 p-5"><div className="grid gap-3 sm:grid-cols-[.7fr_1.3fr]">{isNew && <Field label="Code" required placeholder="e.g. enterprise" pattern="[a-z0-9]+(?:[-_][a-z0-9]+)*" title="Lowercase letters, numbers, hyphens or underscores; start and end with a letter or number." value={draft.code} onChange={(event) => setDraft({ ...draft, code: event.target.value.toLowerCase().trim() })} />}<Field label="Name" required placeholder="e.g. Enterprise" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} /></div><div className="grid gap-3 sm:grid-cols-4"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Price / month</span><input type="number" min="0" step="0.01" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" value={draft.monthly_price} onChange={(event) => setDraft({ ...draft, monthly_price: Number(event.target.value) })} /><span className="mt-1 block text-[10px] text-[#92939d]">Paid plans need a price above zero.</span></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Max stores</span><input type="number" min="1" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" value={draft.max_stores} onChange={(event) => setDraft({ ...draft, max_stores: Number(event.target.value) })} /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Max members</span><input type="number" min="1" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" value={draft.max_members} onChange={(event) => setDraft({ ...draft, max_members: Number(event.target.value) })} /></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Tx limit / period</span><input type="number" min="0" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" value={draft.transaction_limit} onChange={(event) => setDraft({ ...draft, transaction_limit: Number(event.target.value) })} /></label></div><Field label="Tagline (optional)" placeholder="A short one-liner shown on pricing." value={draft.description || ""} onChange={(event) => setDraft({ ...draft, description: event.target.value })} /><div><p className="mb-2 text-xs font-semibold text-[#4f5059]">Included capabilities</p><div className="grid gap-1.5 sm:grid-cols-2">{FEATURE_OPTIONS.map(([key, label]) => { const on = Boolean(draft.capabilities[key]); return <button key={key} type="button" onClick={() => setCap(key, !on)} className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left text-xs transition ${on ? "border-[#bcdc9f] bg-[#f4fbee]" : "border-[#e4e4eb] bg-[#fafafd] text-[#8b8c96]"}`}><span className="font-medium">{label}</span>{on ? <ToggleRight size={18} className="text-[#68a83d]" /> : <ToggleLeft size={18} className="text-[#b9bac2]" />}</button>; })}</div></div><div><p className="mb-2 text-xs font-semibold text-[#4f5059]">Marketing bullets (auto-generated)</p><div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] px-3.5 py-3">{bullets.map((feature) => <p key={feature} className="flex items-center gap-2 py-0.5 text-xs text-[#4f5059]"><Check size={13} className="text-[#68a83d]" />{feature}</p>)}{bullets.length === 0 && <p className="text-[11px] text-[#a3a4ac]">Nothing to advertise yet.</p>}</div></div><div className="flex items-center gap-2"><input id="plan-active" type="checkbox" checked={draft.is_active !== false} onChange={(event) => setDraft({ ...draft, is_active: event.target.checked })} className="h-4 w-4 accent-[#6957f5]" /><label htmlFor="plan-active" className="text-xs font-semibold text-[#4f5059]">Plan is active & available for signup</label></div><div className="flex justify-end gap-2 border-t border-[#eeeeF2] pt-4"><Button variant="outline" onClick={() => setEditing(null)}>Cancel</Button><Button onClick={save} disabled={saving || !canManage || !draft.name.trim() || !codeValid || !priceValid}><Check size={15} /> {saving ? "Saving..." : isNew ? "Create plan" : "Save changes"}</Button></div></div></Modal></div>;}
const MAILING_ALLOWED_TAGS = new Set(["P", "BR", "STRONG", "B", "EM", "I", "U", "A", "UL", "OL", "LI", "H2", "H3", "BLOCKQUOTE", "IMG"]);
const MAILING_ALLOWED_ATTRS = { A: new Set(["href"]), IMG: new Set(["src", "alt"]) };

// One-click next steps for the composer. The workspace links use per-recipient
// tokens, so every merchant lands on their own catalog/help page; the guides
// are the public library and work for contacts who have no workspace yet.
const MAILING_GUIDE_BASE = "https://chmaba.com/guides";
const MAILING_RECOMMENDED_LINKS = [
  { label: "Add your first product", href: "{{catalog_url}}", note: "Opens this recipient's catalog" },
  { label: "Open your workspace", href: "{{workspace_url}}", note: "This recipient's dashboard" },
  { label: "Setup guides", href: "{{help_url}}", note: "Help inside their workspace" },
  { label: "Get paid with KHQR", href: `${MAILING_GUIDE_BASE}/every-shop/get-paid-with-khqr`, note: "Guide" },
  { label: "Take orders online", href: `${MAILING_GUIDE_BASE}/every-shop/take-orders-online`, note: "Guide" },
  { label: "Set up staff access", href: `${MAILING_GUIDE_BASE}/every-shop/set-up-staff-access`, note: "Guide" },
];

function escapeHtmlText(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function plainTextToHtml(text) {
  return text
    .split(/\n{2,}/)
    .map((block) => `<p>${escapeHtmlText(block).replace(/\n/g, "<br>")}</p>`)
    .join("");
}

/* Roughly what a text-only mail client shows, for the pre-send preview. */
function htmlToPlainText(html) {
  const doc = new DOMParser().parseFromString(html || "", "text/html");
  doc.querySelectorAll("br").forEach((node) => node.replaceWith("\n"));
  doc.querySelectorAll("p, li, h2, h3, blockquote").forEach((node) => node.append("\n"));
  return (doc.body.textContent || "").replace(/\n{3,}/g, "\n\n").trim();
}

/* Keep pasted content to the small, email-safe tag set the sender expects. */
function sanitizeRichHtml(html) {
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
  const root = doc.body.firstElementChild;
  if (!root) return "";
  const clean = (node) => {
    [...node.childNodes].forEach((child) => {
      if (child.nodeType === 3) return;
      if (child.nodeType !== 1) { node.removeChild(child); return; }
      clean(child);
      if (!MAILING_ALLOWED_TAGS.has(child.tagName)) {
        while (child.firstChild) node.insertBefore(child.firstChild, child);
        node.removeChild(child);
        return;
      }
      [...child.attributes].forEach((attribute) => {
        const allowed = MAILING_ALLOWED_ATTRS[child.tagName];
        if (!allowed || !allowed.has(attribute.name)) child.removeAttribute(attribute.name);
      });
      if (child.tagName === "A") {
        const href = child.getAttribute("href") || "";
        if (!/^(https?:|mailto:)/i.test(href)) child.removeAttribute("href");
      }
      if (child.tagName === "IMG") {
        const src = child.getAttribute("src") || "";
        if (!/^https?:\/\//i.test(src)) {
          node.removeChild(child);
          return;
        }
        if (!child.getAttribute("alt")) child.setAttribute("alt", "");
        child.setAttribute("style", "max-width:100%;height:auto;border:0");
      }
    });
  };
  clean(root);
  return root.innerHTML;
}

const EDITOR_BUTTON = "flex h-8 min-w-[2rem] items-center justify-center rounded-lg px-2 text-xs font-bold text-[#5b5c66] transition hover:bg-[#eeeef5] hover:text-[#272831]";

function RichTextEditor({ value, onChange, apiRef, onUploadImage }) {
  const ref = useRef(null);
  const lastValue = useRef(null);
  const [focused, setFocused] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef(null);
  const savedRange = useRef(null);
  const [linkOpen, setLinkOpen] = useState(false);

  useEffect(() => {
    if (!ref.current) return;
    const next = value || "";
    if (next !== lastValue.current) {
      ref.current.innerHTML = next;
      lastValue.current = next;
    }
  }, [value]);

  const emit = () => {
    if (!ref.current) return;
    const html = ref.current.innerHTML;
    lastValue.current = html;
    onChange(html);
  };

  const insertToken = (text) => {
    ref.current?.focus();
    document.execCommand("insertText", false, text);
    emit();
  };

  const insertHtml = (html) => {
    const el = ref.current;
    if (!el) return;
    el.focus();
    const selection = window.getSelection();
    // Clicking a chip can leave the caret outside the editor; append in that
    // case so the link still lands somewhere visible instead of being lost.
    if (selection && selection.rangeCount && el.contains(selection.anchorNode)) {
      document.execCommand("insertHTML", false, html);
    } else {
      el.insertAdjacentHTML("beforeend", html);
    }
    emit();
  };

  useEffect(() => {
    if (apiRef) apiRef.current = { insertToken, insertHtml };
  });

  const pickImage = () => fileRef.current?.click();

  const handleImageChosen = async (event) => {
    const file = event.target.files && event.target.files[0];
    event.target.value = "";
    if (!file || !onUploadImage) return;
    setUploading(true);
    try {
      const result = await onUploadImage(file);
      if (result && result.url) {
        ref.current?.focus();
        document.execCommand("insertHTML", false, `<img src="${result.url}" alt="" style="max-width:100%;height:auto;border:0">`);
        emit();
      }
    } finally {
      setUploading(false);
    }
  };

  const exec = (command, argument = null) => {
    ref.current?.focus();
    document.execCommand(command, false, argument);
    emit();
  };

  const setBlock = (tag) => {
    ref.current?.focus();
    document.execCommand("formatBlock", false, tag);
    emit();
  };

  const addLink = () => {
    // Stash the caret/selection so it survives the dialog taking focus.
    const selection = window.getSelection();
    savedRange.current = selection && selection.rangeCount ? selection.getRangeAt(0).cloneRange() : null;
    setLinkOpen(true);
  };

  const applyLink = (url) => {
    setLinkOpen(false);
    const trimmed = (url || "").trim();
    if (!trimmed) return;
    if (ref.current && savedRange.current && window.getSelection()) {
      ref.current.focus();
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(savedRange.current);
    }
    exec("createLink", trimmed);
  };

  const handlePaste = (event) => {
    event.preventDefault();
    const clipboard = event.clipboardData;
    const pastedHtml = clipboard.getData("text/html");
    const pastedText = clipboard.getData("text/plain");
    const safe = pastedHtml ? sanitizeRichHtml(pastedHtml) : plainTextToHtml(pastedText);
    document.execCommand("insertHTML", false, safe);
    emit();
  };

  const tools = [
    { label: "Bold", text: <strong>B</strong>, run: () => exec("bold") },
    { label: "Italic", text: <em>I</em>, run: () => exec("italic") },
    { label: "Underline", text: <span className="underline">U</span>, run: () => exec("underline") },
    { divider: true },
    { label: "Heading", text: "H2", run: () => setBlock("<h2>") },
    { label: "Subheading", text: "H3", run: () => setBlock("<h3>") },
    { label: "Paragraph", text: "Text", run: () => setBlock("<p>") },
    { divider: true },
    { label: "Bulleted list", text: "\u2022 List", run: () => exec("insertUnorderedList") },
    { label: "Numbered list", text: "1. List", run: () => exec("insertOrderedList") },
    { divider: true },
    { label: "Insert image", text: uploading ? "..." : "Image", run: pickImage },
    { label: "Add link", text: "Link", run: addLink },
    { label: "Clear formatting", text: "Clear", run: () => exec("removeFormat") },
  ];

  return (
    <div className={`overflow-hidden rounded-xl border bg-white transition ${focused ? "border-[#887bf3]" : "border-[#dfdfe8]"}`}>
      <div className="flex flex-wrap items-center gap-0.5 border-b border-[#eeeef2] bg-[#fafafd] px-1.5 py-1.5">
        {tools.map((tool, index) =>
          tool.divider ? (
            <span key={`divider-${index}`} className="mx-1 h-5 w-px bg-[#e4e4eb]" />
          ) : (
            <button key={tool.label} type="button" title={tool.label} aria-label={tool.label} className={EDITOR_BUTTON} onMouseDown={(event) => event.preventDefault()} onClick={tool.run}>
              {tool.text}
            </button>
          )
        )}
      </div>
      <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/gif,image/webp" className="hidden" onChange={handleImageChosen} />
      <div
        ref={ref}
        contentEditable
        suppressContentEditableWarning
        role="textbox"
        aria-multiline="true"
        data-placeholder="Write your email here..."
        onInput={emit}
        onFocus={() => setFocused(true)}
        onBlur={() => { setFocused(false); emit(); }}
        onPaste={handlePaste}
        className="mailing-editor max-h-[420px] min-h-[220px] overflow-auto px-3.5 py-3 text-sm leading-6 text-[#2b2c33] outline-none"
      />
      {linkOpen && (
        <PromptDialog
          open
          title="Add link"
          label="Link URL"
          defaultValue="https://"
          placeholder="https://example.com"
          confirmLabel="Add link"
          required
          onConfirm={applyLink}
          onCancel={() => setLinkOpen(false)}
        />
      )}
    </div>
  );
}

function useRunner() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const run = useCallback(async (label, action) => {
    setBusy(label);
    setError("");
    try {
      return await action();
    } catch (requestError) {
      setError(requestError.message || "Something went wrong");
      return null;
    } finally {
      setBusy("");
    }
  }, []);
  return { busy, error, run, setError };
}

function SettingsCard({ title, description, badge, icon: Icon, children }) {
  return (
    <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5 dark:border-[#2c2d34] dark:bg-[#202126]">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          {Icon && (
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#f0efff] text-[#6555df] dark:bg-[#2c2b36] dark:text-[#b9afff]">
              <Icon size={15} />
            </span>
          )}
          <div>
            <p className="text-sm font-extrabold text-[#17181c] dark:text-[#e9e9ee]">{title}</p>
            <p className="mt-0.5 text-xs text-[#898a95] dark:text-[#8b8c95]">{description}</p>
          </div>
        </div>
        {badge}
      </div>
      {children}
    </section>
  );
}

function SettingsLoading() {
  return (
    <div className="mt-4 space-y-3">
      <div className="h-11 w-full animate-pulse rounded-xl bg-[#f1f1f5] dark:bg-[#2a2b31]" />
      <div className="h-11 w-2/3 animate-pulse rounded-xl bg-[#f1f1f5] dark:bg-[#2a2b31]" />
    </div>
  );
}

const SETTINGS_ERROR = "mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b] dark:border-[#4a2b2b] dark:bg-[#2a1f1f] dark:text-[#e08b82]";
const SETTINGS_LABEL = "mb-1.5 block text-xs font-semibold text-[#4f5059] dark:text-[#b9bac3]";
const SETTINGS_INPUT = "h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm text-[#292a31] outline-none transition focus:border-[#887bf3] focus:ring-2 focus:ring-[#887bf3]/15 dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8] dark:placeholder:text-[#6f7079] dark:focus:border-[#887bf3]";

function MailSettingsPanel({ token, user, notify }) {
  const { busy, error, run } = useRunner();
  const canManage = user?.platform_role === "super_admin";
  const [mail, setMail] = useState(null);
  const [draft, setDraft] = useState({ provider: "smtp", resend_api_key: "", resend_webhook_secret: "", from_address: "", from_name: "", reply_to: "", support_inbox: "", senders: [] });
  const [testTo, setTestTo] = useState("");

  const applyRow = useCallback((row) => {
    setMail(row);
    setDraft((current) => ({ provider: row.provider || "smtp", from_address: row.from_address || "", from_name: row.from_name || "", reply_to: row.reply_to || "", support_inbox: row.support_inbox || "", senders: row.senders || [], resend_api_key: current.resend_api_key, resend_webhook_secret: current.resend_webhook_secret }));
  }, []);

  useEffect(() => {
    let active = true;
    run("load", () => api.adminMailSettings(token)).then((row) => { if (active && row) applyRow(row); });
    return () => { active = false; };
  }, [token, run, applyRow]);

  const save = async () => {
    const body = { provider: draft.provider };
    if (draft.from_address) body.from_address = draft.from_address;
    if (draft.from_name !== "") body.from_name = draft.from_name;
    if (draft.reply_to !== "") body.reply_to = draft.reply_to;
    if (draft.support_inbox !== "") body.support_inbox = draft.support_inbox;
    body.senders = draft.senders
      .map((sender) => ({ name: (sender.name || "").trim() || null, address: (sender.address || "").trim(), reply_to: (sender.reply_to || "").trim() || null }))
      .filter((sender) => sender.address);
    if (draft.resend_api_key) body.resend_api_key = draft.resend_api_key;
    if (draft.resend_webhook_secret) body.resend_webhook_secret = draft.resend_webhook_secret;
    const saved = await run("save", () => api.adminUpdateMailSettings(token, body));
    if (saved) { applyRow(saved); notify("Sending settings saved"); }
  };

  const reveal = async (field) => {
    const result = await run(`reveal-${field}`, () => api.adminRevealMailSecret(token, field));
    if (result && result.value) setDraft((current) => ({ ...current, [field === "webhook_secret" ? "resend_webhook_secret" : "resend_api_key"]: result.value }));
  };

  const sendTest = async () => {
    if (!testTo.trim()) return;
    const result = await run("test", () => api.adminTestMail(token, testTo.trim()));
    if (result) notify(result.sent ? `Test email sent via ${result.provider}` : `Test failed (${result.provider}): ${result.detail || "unknown error"}`);
  };

  const updateSender = (index, patch) => setDraft((current) => ({ ...current, senders: current.senders.map((sender, position) => (position === index ? { ...sender, ...patch } : sender)) }));
  const addSender = () => setDraft((current) => ({ ...current, senders: [...current.senders, { name: "", address: "", reply_to: "" }] }));
  const removeSender = (index) => setDraft((current) => ({ ...current, senders: current.senders.filter((_, position) => position !== index) }));

  return (
    <SettingsCard
      icon={Mail}
      title="Email sending"
      description="How Chmaba delivers mail. Resend uses its API; SMTP uses the server relay."
      badge={mail ? <Badge tone={mail.provider === "resend" ? "violet" : "neutral"}>{mail.provider === "resend" ? "Resend" : "SMTP"}</Badge> : null}
    >
      {error && <p className={SETTINGS_ERROR}>{error}</p>}
      {!mail ? (
        <SettingsLoading />
      ) : (
        <>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="block">
              <span className={SETTINGS_LABEL}>Provider</span>
              <Dropdown value={draft.provider} onChange={(value) => setDraft({ ...draft, provider: value })} options={(mail.providers || []).map((provider) => ({ value: provider.code, label: provider.label }))} placeholder="Choose a provider" />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>From address</span>
              <input value={draft.from_address} onChange={(event) => setDraft({ ...draft, from_address: event.target.value })} placeholder="no-reply@chmaba.com" className={SETTINGS_INPUT} />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>From name</span>
              <input value={draft.from_name} onChange={(event) => setDraft({ ...draft, from_name: event.target.value })} placeholder="Chmaba POS" className={SETTINGS_INPUT} />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>Reply-to</span>
              <input value={draft.reply_to} onChange={(event) => setDraft({ ...draft, reply_to: event.target.value })} placeholder="support@chmaba.com" className={SETTINGS_INPUT} />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>Support inbox</span>
              <input value={draft.support_inbox} onChange={(event) => setDraft({ ...draft, support_inbox: event.target.value })} placeholder="support@chmaba.com" className={SETTINGS_INPUT} />
              <span className="mt-1.5 block text-[11px] text-[#92939d]">Merchant replies to support tickets are emailed here.</span>
            </label>
          </div>
          <div className="mt-4 rounded-xl border border-[#f0f0f3] bg-[#fafafd] p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="text-xs font-semibold text-[#4f5059]">Other sender addresses</p>
                <p className="mt-0.5 text-[11px] text-[#92939d]">The composer can send as any of these. Each address must be verified with the mail provider for its domain.</p>
              </div>
              <Button variant="outline" size="sm" onClick={addSender} disabled={draft.senders.length >= 10}><Plus size={13} /> Add sender</Button>
            </div>
            {draft.senders.length > 0 && (
              <div className="mt-3 space-y-2">
                {draft.senders.map((sender, index) => (
                  <div key={index} className="grid gap-2 sm:grid-cols-[.8fr_1fr_1fr_auto]">
                    <input value={sender.name || ""} onChange={(event) => updateSender(index, { name: event.target.value })} placeholder="Display name" className={SETTINGS_INPUT} />
                    <input value={sender.address || ""} onChange={(event) => updateSender(index, { address: event.target.value })} placeholder="hello@chmaba.com" className={SETTINGS_INPUT} />
                    <input value={sender.reply_to || ""} onChange={(event) => updateSender(index, { reply_to: event.target.value })} placeholder="Replies to (defaults to address)" className={SETTINGS_INPUT} />
                    <Button variant="ghost" size="sm" onClick={() => removeSender(index)} aria-label="Remove sender"><Trash2 size={14} /></Button>
                  </div>
                ))}
              </div>
            )}
          </div>
          {draft.provider === "resend" && (
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className={SETTINGS_LABEL}>Resend API key</span>
                <div className="flex gap-2">
                  <input value={draft.resend_api_key} onChange={(event) => setDraft({ ...draft, resend_api_key: event.target.value })} placeholder={mail.api_key_preview || "re_..."} className={SETTINGS_INPUT} />
                  {mail.api_key_set && <Button variant="outline" size="sm" disabled={busy === "reveal-api_key" || !canManage} onClick={() => reveal("api_key")}><Eye size={14} /> Reveal</Button>}
                </div>
                <span className="mt-1.5 block text-[11px] text-[#92939d]">{mail.api_key_set ? "Stored. Paste a new key to replace it." : "No key stored yet."}</span>
              </label>
              <label className="block">
                <span className={SETTINGS_LABEL}>Resend webhook secret</span>
                <div className="flex gap-2">
                  <input value={draft.resend_webhook_secret} onChange={(event) => setDraft({ ...draft, resend_webhook_secret: event.target.value })} placeholder={mail.webhook_secret_preview || "whsec_..."} className={SETTINGS_INPUT} />
                  {mail.webhook_secret_set && <Button variant="outline" size="sm" disabled={busy === "reveal-webhook_secret" || !canManage} onClick={() => reveal("webhook_secret")}><Eye size={14} /> Reveal</Button>}
                </div>
                <span className="mt-1.5 block text-[11px] text-[#92939d]">Bounces and spam complaints suppress the address automatically.</span>
              </label>
            </div>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button size="sm" disabled={busy === "save" || !canManage} onClick={save}>Save</Button>
            <span className="text-[11px] text-[#92939d]">
              {draft.provider === "resend" ? "Delivered through api.resend.com" : `Relay ${mail.smtp_host}:${mail.smtp_port}${mail.smtp_use_ssl ? " (TLS)" : mail.smtp_use_tls ? " (STARTTLS)" : ""}`}
            </span>
          </div>
          <div className="mt-4 flex flex-wrap items-end gap-2 border-t border-[#f0f0f3] pt-4">
            <label className="block min-w-[240px] flex-1">
              <span className={SETTINGS_LABEL}>Send a test email to</span>
              <input value={testTo} onChange={(event) => setTestTo(event.target.value)} placeholder="you@example.com" className={SETTINGS_INPUT} />
            </label>
            <Button variant="outline" size="sm" disabled={busy === "test" || !canManage} onClick={sendTest}>{busy === "test" ? "Sending..." : "Send test"}</Button>
          </div>
          {!canManage && <p className="mt-2 text-[11px] text-[#ad7d1c]">Changing sending settings is limited to super admins.</p>}
        </>
      )}
    </SettingsCard>
  );
}

function AiWritingPanel({ token, user, notify }) {
  const { busy, error, run } = useRunner();
  const canManage = user?.platform_role === "super_admin";
  const [settings, setSettings] = useState(null);
  const [draft, setDraft] = useState({ provider: "", model: "", base_url: "", api_key: "", prices: "" });

  const applyRow = useCallback((row) => {
    setSettings(row);
    setDraft((current) => ({
      provider: row.provider || "",
      model: row.model || "",
      base_url: row.base_url || "",
      api_key: current.api_key,
      prices: row.prices && Object.keys(row.prices).length ? JSON.stringify(row.prices, null, 2) : "",
    }));
  }, []);

  useEffect(() => {
    let active = true;
    run("load", () => api.adminAiSettings(token)).then((row) => { if (active && row) applyRow(row); });
    return () => { active = false; };
  }, [token, run, applyRow]);

  const save = async () => {
    const body = {};
    if (draft.provider) body.provider = draft.provider;
    if (draft.model) body.model = draft.model;
    if (draft.base_url) body.base_url = draft.base_url;
    if (draft.api_key) body.api_key = draft.api_key;
    if (draft.prices.trim()) {
      try {
        const parsed = JSON.parse(draft.prices);
        body.prices = parsed && Object.keys(parsed).length ? parsed : null;
      } catch {
        notify("Cost prices must be valid JSON");
        return;
      }
    }
    const saved = await run("save", () => api.adminUpdateAiSettings(token, body));
    if (saved) { applyRow(saved); notify("AI settings saved"); }
  };

  const reveal = async () => {
    const result = await run("reveal", () => api.adminRevealAiSecret(token));
    if (result && result.value) setDraft((current) => ({ ...current, api_key: result.value }));
  };

  const testConnection = async () => {
    const result = await run("test", () => api.adminTestAi(token));
    if (result) notify(result.ok ? `AI OK: ${result.provider}${result.model ? ` / ${result.model}` : ""}` : `AI test failed: ${result.detail || "unknown error"}`);
  };

  return (
    <SettingsCard
      icon={Sparkles}
      title="AI writing"
      description="Powers the 'Draft with AI' button in Mailing. The key is stored server-side and only used to draft copy."
      badge={settings?.api_key_set ? <Badge tone="green">configured</Badge> : <Badge tone="yellow">not configured</Badge>}
    >
      {error && <p className={SETTINGS_ERROR}>{error}</p>}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block">
          <span className={SETTINGS_LABEL}>Provider</span>
          <Dropdown value={draft.provider} onChange={(value) => setDraft({ ...draft, provider: value })} options={(settings?.providers || []).map((provider) => ({ value: provider.code, label: provider.label }))} placeholder="Choose a provider" />
        </label>
        <label className="block">
          <span className={SETTINGS_LABEL}>Model</span>
          <input value={draft.model} onChange={(event) => setDraft({ ...draft, model: event.target.value })} placeholder="Provider default" className={SETTINGS_INPUT} />
        </label>
        <label className="block lg:col-span-2">
          <span className={SETTINGS_LABEL}>API key</span>
          <div className="flex gap-2">
            <input value={draft.api_key} onChange={(event) => setDraft({ ...draft, api_key: event.target.value })} placeholder={settings?.api_key_preview || "Paste the provider key"} className={SETTINGS_INPUT} />
            {settings?.api_key_set && <Button variant="outline" size="sm" disabled={busy === "reveal" || !canManage} onClick={reveal}><Eye size={14} /> Reveal</Button>}
          </div>
        </label>
      </div>
      <label className="mt-3 block">
        <span className={SETTINGS_LABEL}>Cost prices — USD per 1K tokens (optional)</span>
        <textarea
          value={draft.prices}
          onChange={(event) => setDraft({ ...draft, prices: event.target.value })}
          rows={6}
          spellCheck={false}
          placeholder='{"gpt-4o-mini": [0.00015, 0.0006]}'
          className="w-full rounded-xl border border-[#e4e4eb] bg-white p-3 font-mono text-[11px] text-[#303139] outline-none dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#d4d5db]"
        />
        <span className="mt-1 block text-[10px] text-[#92939d]">JSON map of model name → [input, output]. Used only for the AI usage cost estimate. Leave blank to use built-in defaults.</span>
      </label>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button size="sm" disabled={busy === "save" || !canManage} onClick={save}>Save</Button>
        <Button variant="outline" size="sm" disabled={busy === "test"} onClick={testConnection}>{busy === "test" ? "Testing..." : "Test AI"}</Button>
        <span className="text-[11px] text-[#92939d]">Supports ChatGPT (OpenAI), DeepSeek and Claude (Anthropic).</span>
      </div>
      {!canManage && <p className="mt-2 text-[11px] text-[#ad7d1c]">Changing AI settings is limited to super admins.</p>}
    </SettingsCard>
  );
}

function PaymentSettingsPanel({ token, notify }) {
  const { busy, error, run } = useRunner();
  const [settings, setSettings] = useState(null);
  const [draft, setDraft] = useState({ mode: "mock", api_url: "", api_key: "", webhook_secret: "", platform_store_id: "" });

  const applyRow = useCallback((row) => {
    setSettings(row);
    setDraft((current) => ({ mode: row.mode || "mock", api_url: row.api_url || "", platform_store_id: row.platform_store_id || "", api_key: current.api_key, webhook_secret: current.webhook_secret }));
  }, []);

  useEffect(() => {
    let active = true;
    run("load", () => api.chamabapaySettings(token)).then((row) => { if (active && row) applyRow(row); });
    return () => { active = false; };
  }, [token, run, applyRow]);

  const save = async () => {
    const body = { mode: draft.mode };
    if (draft.api_url) body.api_url = draft.api_url;
    if (draft.platform_store_id !== "") body.platform_store_id = draft.platform_store_id;
    if (draft.api_key) body.api_key = draft.api_key;
    if (draft.webhook_secret) body.webhook_secret = draft.webhook_secret;
    const saved = await run("save", () => api.updateChamabapaySettings(token, body));
    if (saved) { applyRow(saved); notify("Payment settings saved"); }
  };

  const reveal = async (field) => {
    const result = await run(`reveal-${field}`, () => api.revealChamabapaySecret(token, field));
    if (result && result.value) setDraft((current) => ({ ...current, [field]: result.value }));
  };

  return (
    <SettingsCard
      icon={WalletCards}
      title="ChmabaPay"
      description="Payment gateway used for plan fees and KHQR checkout."
      badge={settings ? <Badge tone={settings.mode === "live" ? "green" : "yellow"}>{settings.mode === "live" ? "live" : "mock"}</Badge> : null}
    >
      {error && <p className={SETTINGS_ERROR}>{error}</p>}
      {!settings ? (
        <SettingsLoading />
      ) : (
        <>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <label className="block">
              <span className={SETTINGS_LABEL}>Mode</span>
              <Dropdown value={draft.mode} onChange={(value) => setDraft({ ...draft, mode: value })} options={[{ value: "mock", label: "Mock (local)" }, { value: "live", label: "Live" }]} placeholder="Choose a mode" />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>API URL</span>
              <input value={draft.api_url} onChange={(event) => setDraft({ ...draft, api_url: event.target.value })} placeholder="https://pay.chmaba.com/api" className={SETTINGS_INPUT} />
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>Platform store ID</span>
              <input value={draft.platform_store_id} onChange={(event) => setDraft({ ...draft, platform_store_id: event.target.value })} placeholder="Chmaba's own store" className={SETTINGS_INPUT} />
            </label>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className={SETTINGS_LABEL}>API key</span>
              <div className="flex gap-2">
                <input value={draft.api_key} onChange={(event) => setDraft({ ...draft, api_key: event.target.value })} placeholder={settings.api_key_preview || "ck_live_..."} className={SETTINGS_INPUT} />
                {settings.api_key_set && <Button variant="outline" size="sm" disabled={busy === "reveal-api_key"} onClick={() => reveal("api_key")}><Eye size={14} /> Reveal</Button>}
              </div>
            </label>
            <label className="block">
              <span className={SETTINGS_LABEL}>Webhook secret</span>
              <div className="flex gap-2">
                <input value={draft.webhook_secret} onChange={(event) => setDraft({ ...draft, webhook_secret: event.target.value })} placeholder={settings.webhook_secret_preview || "whsec_..."} className={SETTINGS_INPUT} />
                {settings.webhook_secret_set && <Button variant="outline" size="sm" disabled={busy === "reveal-webhook_secret"} onClick={() => reveal("webhook_secret")}><Eye size={14} /> Reveal</Button>}
              </div>
            </label>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button size="sm" disabled={busy === "save"} onClick={save}>Save</Button>
            <span className="text-[11px] text-[#92939d]">Environment: {settings.environment}</span>
          </div>
        </>
      )}
    </SettingsCard>
  );
}

function SessionSettingsPanel({ token, user, notify }) {
  const { busy, error, run } = useRunner();
  const canManage = user?.platform_role === "super_admin";
  const [settings, setSettings] = useState(null);
  const [draft, setDraft] = useState({ default_ttl_minutes: "", max_ttl_minutes: "" });

  const applyRow = useCallback((row) => {
    setSettings(row);
    setDraft({ default_ttl_minutes: String(row.default_ttl_minutes), max_ttl_minutes: String(row.max_ttl_minutes) });
  }, []);

  useEffect(() => {
    let active = true;
    run("load", () => api.adminSessionSettings(token)).then((row) => { if (active && row) applyRow(row); });
    return () => { active = false; };
  }, [token, run, applyRow]);

  const save = async () => {
    const body = {};
    if (draft.default_ttl_minutes !== "") body.default_ttl_minutes = Number(draft.default_ttl_minutes);
    if (draft.max_ttl_minutes !== "") body.max_ttl_minutes = Number(draft.max_ttl_minutes);
    const row = await run("save", () => api.adminUpdateSessionSettings(token, body));
    if (row) { applyRow(row); notify("Session settings saved"); }
  };

  const asHours = (minutes) => Math.round((Number(minutes) || 0) / 60 * 10) / 10;
  const asDays = (minutes) => Math.round((Number(minutes) || 0) / 1440 * 10) / 10;

  return (
    <SettingsCard
      icon={LockKeyhole}
      title="Sign-in session length"
      description="Default and maximum length of a normal sign-in. Company owners can set their own value within the maximum."
      badge={settings ? <Badge tone="violet">{asHours(settings.default_ttl_minutes)}h default</Badge> : null}
    >
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <label className="block">
          <span className={SETTINGS_LABEL}>Default session length (minutes)</span>
          <input
            type="number"
            min="1"
            max={settings?.absolute_max_ttl_minutes || undefined}
            value={draft.default_ttl_minutes}
            disabled={!canManage || busy !== ""}
            onChange={(event) => setDraft({ ...draft, default_ttl_minutes: event.target.value })}
            className={SETTINGS_INPUT}
          />
          <span className="mt-1 block text-[10px] text-[#92939d]">{asHours(draft.default_ttl_minutes)} hours</span>
        </label>
        <label className="block">
          <span className={SETTINGS_LABEL}>Maximum session length (minutes)</span>
          <input
            type="number"
            min="1"
            max={settings?.absolute_max_ttl_minutes || undefined}
            value={draft.max_ttl_minutes}
            disabled={!canManage || busy !== ""}
            onChange={(event) => setDraft({ ...draft, max_ttl_minutes: event.target.value })}
            className={SETTINGS_INPUT}
          />
          <span className="mt-1 block text-[10px] text-[#92939d]">{asDays(draft.max_ttl_minutes)} days · platform ceiling {asDays(settings?.absolute_max_ttl_minutes)} days</span>
        </label>
      </div>
      {error && <p className={SETTINGS_ERROR}>{error}</p>}
      <div className="mt-4 flex items-center justify-between gap-3">
        <p className="text-[11px] text-[#92939d]">A normal sign-in lasts the default; "Remember me" stays longer.</p>
        <Button disabled={!canManage || busy !== "" || !settings} onClick={save}>
          {busy === "save" ? "Saving..." : "Save session settings"}
        </Button>
      </div>
      {!canManage && <p className="mt-2 text-[11px] text-[#ad7d1c]">Changing session settings is limited to super admins.</p>}
    </SettingsCard>
  );
}

const SETTINGS_TABS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "email", label: "Email sending", icon: Mail },
  { id: "ai", label: "AI writing", icon: Sparkles },
  { id: "payments", label: "Payments", icon: WalletCards },
  { id: "sessions", label: "Sessions", icon: LockKeyhole },
];

function SettingsOverview({ token, onOpenTab }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [mail, ai, session, payment] = await Promise.all([
          api.adminMailSettings(token),
          api.adminAiSettings(token),
          api.adminSessionSettings(token),
          api.chamabapaySettings(token),
        ]);
        if (active) setRows({ mail, ai, session, payment });
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load settings status");
      }
    })();
    return () => { active = false; };
  }, [token]);

  if (error) return <p className={SETTINGS_ERROR}>{error}</p>;
  if (!rows) {
    return (
      <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5 dark:border-[#2c2d34] dark:bg-[#202126]">
        <SettingsLoading />
      </section>
    );
  }

  const asHours = (minutes) => Math.round((Number(minutes) || 0) / 60 * 10) / 10;
  const asDays = (minutes) => Math.round((Number(minutes) || 0) / 1440 * 10) / 10;
  const cards = [
    {
      id: "email",
      icon: Mail,
      title: "Email sending",
      badge: <Badge tone={rows.mail?.provider === "resend" ? "violet" : "neutral"}>{rows.mail?.provider === "resend" ? "Resend" : "SMTP"}</Badge>,
      lines: [
        rows.mail?.from_address || "No from address",
        rows.mail?.provider === "resend"
          ? (rows.mail?.api_key_set ? "API key stored" : "No API key stored")
          : `Relay ${rows.mail?.smtp_host || "—"}${rows.mail?.smtp_port ? `:${rows.mail.smtp_port}` : ""}`,
      ],
    },
    {
      id: "ai",
      icon: Sparkles,
      title: "AI writing",
      badge: rows.ai?.api_key_set ? <Badge tone="green">configured</Badge> : <Badge tone="yellow">not configured</Badge>,
      lines: [
        `${rows.ai?.provider || "No provider"}${rows.ai?.model ? ` · ${rows.ai.model}` : ""}`,
        rows.ai?.api_key_set ? "API key stored" : "No API key stored",
      ],
    },
    {
      id: "payments",
      icon: WalletCards,
      title: "ChmabaPay",
      badge: <Badge tone={rows.payment?.mode === "live" ? "green" : "yellow"}>{rows.payment?.mode === "live" ? "live" : "mock"}</Badge>,
      lines: [rows.payment?.api_url || "No API URL", `Store ${rows.payment?.platform_store_id || "—"}`],
    },
    {
      id: "sessions",
      icon: LockKeyhole,
      title: "Sign-in sessions",
      badge: <Badge tone="violet">{asHours(rows.session?.default_ttl_minutes)}h default</Badge>,
      lines: [`Maximum ${asHours(rows.session?.max_ttl_minutes)}h`, `Platform ceiling ${asDays(rows.session?.absolute_max_ttl_minutes)} days`],
    },
  ];

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {cards.map(({ id, icon: Icon, title, badge, lines }) => (
        <section key={id} className="flex flex-col rounded-2xl border border-[#e9e9ef] bg-white p-5 dark:border-[#2c2d34] dark:bg-[#202126]">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#f0efff] text-[#6555df] dark:bg-[#2c2b36] dark:text-[#b9afff]"><Icon size={16} /></span>
              <p className="text-sm font-extrabold text-[#17181c] dark:text-[#e9e9ee]">{title}</p>
            </div>
            {badge}
          </div>
          <ul className="mt-4 space-y-1.5">
            {lines.map((line, index) => <li key={`${id}-${index}`} className="truncate text-xs text-[#6f7079] dark:text-[#a4a5ae]">{line}</li>)}
          </ul>
          <button type="button" onClick={() => onOpenTab(id)} className="mt-4 inline-flex items-center gap-1.5 self-start text-xs font-bold text-[#6555df] transition hover:text-[#4a3bd8] dark:text-[#b9afff] dark:hover:text-[#cfc7ff]">
            Manage <ArrowRight size={13} />
          </button>
        </section>
      ))}
    </div>
  );
}

function AdminSettings({ token, user, notify }) {
  const [tab, setTab] = useState("overview");
  const [visited, setVisited] = useState({});
  const openTab = useCallback((id) => {
    setTab(id);
    setVisited((current) => ({ ...current, [id]: true }));
  }, []);

  return (
    <div className="mx-auto max-w-[1100px] p-5 lg:p-8">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em] dark:text-[#f2f2f5]">Settings</h2>
        <p className="mt-1 text-sm text-[#898a95] dark:text-[#8b8c95]">Platform integrations and API keys. Secrets are stored server-side and shown masked.</p>
      </div>

      <div role="tablist" aria-label="Settings sections" className="mt-6 flex flex-wrap gap-2">
        {SETTINGS_TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => openTab(id)}
            className={`inline-flex h-10 shrink-0 items-center gap-2 rounded-xl px-3.5 text-xs font-semibold transition ${tab === id ? "bg-[#6957f5] text-white shadow-[0_7px_16px_rgba(105,87,245,.2)]" : "border border-[#e6e6ed] bg-white text-[#5b5c66] hover:border-[#c9c9d4] hover:bg-[#fafafd] dark:border-[#2f3038] dark:bg-[#202126] dark:text-[#c2c3cc] dark:hover:bg-[#26272e]"}`}
          >
            <Icon size={15} />
            {label}
          </button>
        ))}
      </div>

      <div className="mt-5">
        {tab === "overview" && <SettingsOverview token={token} onOpenTab={openTab} />}
        {visited.email && <div className={tab === "email" ? "" : "hidden"}><MailSettingsPanel token={token} user={user} notify={notify} /></div>}
        {visited.ai && <div className={tab === "ai" ? "" : "hidden"}><AiWritingPanel token={token} user={user} notify={notify} /></div>}
        {visited.payments && <div className={tab === "payments" ? "" : "hidden"}><PaymentSettingsPanel token={token} notify={notify} /></div>}
        {visited.sessions && <div className={tab === "sessions" ? "" : "hidden"}><SessionSettingsPanel token={token} user={user} notify={notify} /></div>}
      </div>
    </div>
  );
}

const MAILING_SENDS_PAGE_SIZE = 25;
const MAILING_CAMPAIGNS_PAGE_SIZE = 25;

const CAMPAIGN_STATUS_TONE = {
  scheduled: "yellow",
  sending: "yellow",
  sent: "green",
  canceled: "neutral",
};

const MAILING_STATUS_TONE = {
  sent: "green",
  delivered: "green",
  opened: "violet",
  clicked: "violet",
  queued: "yellow",
  delayed: "yellow",
  failed: "red",
  bounced: "red",
  complained: "red",
  skipped: "neutral",
};

const CONTACT_PAGE_SIZE = 50;
const CONTACT_COLORS = ["violet", "blue", "green", "yellow", "red", "neutral"];
const CONTACT_COLOR_DOTS = {
  violet: "bg-[#6957f5]",
  blue: "bg-[#63a2d8]",
  green: "bg-[#77bb4b]",
  yellow: "bg-[#dca93c]",
  red: "bg-[#dc6b60]",
  neutral: "bg-[#9899a4]",
};
const EMPTY_CONTACT = { id: null, name: "", email: "", phone: "", company: "", category_id: "", source: "manual", notes: "", consent_confirmed: false, consent_at: null, consent_source: null };
const EMPTY_CATEGORY = { id: null, name: "", color: "violet", description: "" };

function AdminContacts({ token, notify, onNavigate }) {
  const [summary, setSummary] = useState({ total: 0, uncategorized: 0, categories: [] });
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("");
  const [engagement, setEngagement] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importFile, setImportFile] = useState(null);
  const [importUpdate, setImportUpdate] = useState(true);
  const [importConsent, setImportConsent] = useState(false);
  const [importBusy, setImportBusy] = useState(false);
  const [importResult, setImportResult] = useState(null);
  const [categoryOpen, setCategoryOpen] = useState(false);
  const [categoryDraft, setCategoryDraft] = useState(EMPTY_CATEGORY);
  const [categoryBusy, setCategoryBusy] = useState(false);
  const [selected, setSelected] = useState(() => new Set());
  const [bulkCategory, setBulkCategory] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadSummary = useCallback(async () => {
    try {
      setSummary(await api.adminContactSummary(token));
    } catch (requestError) {
      setError(requestError.message || "Could not load contact categories");
    }
  }, [token]);

  const loadRows = useCallback(async (targetPage) => {
    setLoading(true);
    try {
      const params = { page: targetPage, limit: CONTACT_PAGE_SIZE };
      if (search.trim()) params.search = search.trim();
      if (filter === "uncategorized") params.uncategorized = true;
      else if (filter === "registered") params.registered = true;
      else if (filter.startsWith("consent:")) params.consent = filter.split(":")[1];
      else if (filter) params.category_id = filter;
      if (engagement) params.engagement = engagement;
      const result = await api.adminContacts(token, params);
      setRows(result.items || []);
      setTotal(result.total || 0);
      setPages(result.pages || 1);
      setPage(result.page || targetPage);
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Could not load contacts");
    } finally {
      setLoading(false);
    }
  }, [token, search, filter, engagement]);

  useEffect(() => { loadSummary(); }, [loadSummary]);
  useEffect(() => {
    const timer = setTimeout(() => loadRows(page), search ? 250 : 0);
    return () => clearTimeout(timer);
  }, [page, search, filter, engagement, loadRows]);

  // A selection belongs to one page/filter; changing either starts a new one.
  useEffect(() => { setSelected(new Set()); }, [page, search, filter, engagement]);

  const refresh = async () => {
    await loadSummary();
    await loadRows(page);
  };

  const changeFilter = (value) => { setFilter(value); setPage(1); };
  const changeSearch = (value) => { setSearch(value); setPage(1); };
  const changeEngagement = (value) => { setEngagement(value); setPage(1); };

  const openNew = () => { setError(""); setDraft({ ...EMPTY_CONTACT }); };
  const openEdit = (row) => setDraft({
    id: row.id,
    name: row.name || "",
    email: row.email || "",
    phone: row.phone || "",
    company: row.company || "",
    category_id: row.category_id || "",
    source: row.source || "",
    notes: row.notes || "",
    consent_confirmed: Boolean(row.consent_at),
    consent_at: row.consent_at || null,
    consent_source: row.consent_source || null,
  });

  const saveContact = async () => {
    if (!draft.email.trim()) { setError("Email is required."); return; }
    setSaving(true);
    setError("");
    const body = {
      email: draft.email.trim(),
      name: draft.name.trim(),
      phone: draft.phone.trim(),
      company: draft.company.trim(),
      category_id: draft.category_id || null,
      source: draft.source.trim() || "manual",
      notes: draft.notes.trim(),
      consent_confirmed: Boolean(draft.consent_confirmed),
    };
    try {
      if (draft.id) await api.adminUpdateContact(token, draft.id, body);
      else await api.adminCreateContact(token, body);
      const targetPage = draft.id ? page : 1;
      notify(draft.id ? "Contact updated" : "Contact added");
      setDraft(null);
      setPage(targetPage);
      await loadSummary();
      await loadRows(targetPage);
    } catch (requestError) {
      setError(requestError.message || "Could not save the contact");
    } finally {
      setSaving(false);
    }
  };

  const saveCategory = async () => {
    if (!categoryDraft.name.trim()) { setError("Give the category a name."); return; }
    setCategoryBusy(true);
    setError("");
    const body = {
      name: categoryDraft.name.trim(),
      color: categoryDraft.color,
      description: categoryDraft.description.trim() || null,
    };
    try {
      if (categoryDraft.id) await api.adminUpdateContactCategory(token, categoryDraft.id, body);
      else await api.adminCreateContactCategory(token, body);
      notify(categoryDraft.id ? "Category updated" : "Category added");
      setCategoryDraft({ ...EMPTY_CATEGORY });
      await refresh();
    } catch (requestError) {
      setError(requestError.message || "Could not save the category");
    } finally {
      setCategoryBusy(false);
    }
  };

  const runDelete = async () => {
    if (!confirm) return;
    setSaving(true);
    setError("");
    try {
      if (confirm.kind === "bulk-delete") {
        const result = await api.adminBulkContacts(token, { action: "delete", contact_ids: confirm.ids });
        notify(`${result.updated} contact${result.updated === 1 ? "" : "s"} deleted`);
        setSelected(new Set());
        setDetail(null);
      } else if (confirm.kind === "category") {
        await api.adminDeleteContactCategory(token, confirm.id);
        notify("Category deleted - its contacts are now uncategorised");
        if (filter === confirm.id) setFilter("");
      } else {
        await api.adminDeleteContact(token, confirm.id);
        notify("Contact deleted");
      }
      setConfirm(null);
      await loadSummary();
      await loadRows(1);
    } catch (requestError) {
      setError(requestError.message || "Could not delete");
    } finally {
      setSaving(false);
    }
  };

  const runImport = async () => {
    if (!importFile) { setError("Choose a CSV file first."); return; }
    setImportBusy(true);
    setImportResult(null);
    setError("");
    try {
      const result = await api.adminImportContacts(token, importFile, importUpdate, importConsent);
      setImportResult(result);
      notify(`Imported ${result.created} new, updated ${result.updated}${result.consented ? `, consent recorded for ${result.consented}` : ""}`);
      await loadSummary();
      await loadRows(1);
    } catch (requestError) {
      setError(requestError.message || "Could not import contacts");
    } finally {
      setImportBusy(false);
    }
  };

  const openImport = () => {
    setImportOpen(true);
    setImportFile(null);
    setImportResult(null);
    setImportConsent(false);
    setError("");
  };

  const exportContacts = async () => {
    setError("");
    try {
      const params = {};
      if (search.trim()) params.search = search.trim();
      if (filter === "uncategorized") params.uncategorized = true;
      else if (filter === "registered") params.registered = true;
      else if (filter.startsWith("consent:")) params.consent = filter.split(":")[1];
      else if (filter) params.category_id = filter;
      if (engagement) params.engagement = engagement;
      const csv = await api.adminExportContacts(token, params);
      downloadCsv(`contacts-${new Date().toISOString().slice(0, 10)}.csv`, csv);
      notify("Contacts exported");
    } catch (requestError) {
      setError(requestError.message || "Could not export contacts");
    }
  };

  const toggleSelect = (id) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAllOnPage = () => {
    setSelected((current) => {
      if (rows.length > 0 && rows.every((row) => current.has(row.id))) return new Set();
      return new Set(rows.map((row) => row.id));
    });
  };

  const openContact = async (row) => {
    setDetail({ ...row, sends: [] });
    setDetailLoading(true);
    setError("");
    try {
      setDetail(await api.adminContact(token, row.id));
    } catch (requestError) {
      setError(requestError.message || "Could not load the contact");
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const runBulk = async (action) => {
    const ids = [...selected];
    if (ids.length === 0) return;
    if (action === "category" && !bulkCategory) { setError("Choose a category first."); return; }
    if (action === "delete") {
      setConfirm({ kind: "bulk-delete", ids, label: `${ids.length} contact${ids.length === 1 ? "" : "s"}` });
      return;
    }
    setBulkBusy(true);
    setError("");
    try {
      const result = await api.adminBulkContacts(token, {
        action,
        contact_ids: ids,
        ...(action === "category" ? { category_id: bulkCategory } : {}),
      });
      notify(
        action === "category"
          ? `${result.updated} contact${result.updated === 1 ? "" : "s"} moved`
          : `${result.updated} contact${result.updated === 1 ? "" : "s"} unsubscribed`
      );
      setSelected(new Set());
      setDetail(null);
      await loadSummary();
      await loadRows(page);
    } catch (requestError) {
      setError(requestError.message || "Could not update the selected contacts");
    } finally {
      setBulkBusy(false);
    }
  };

  const unsubscribeContact = async (contact) => {
    setBulkBusy(true);
    setError("");
    try {
      const result = await api.adminBulkContacts(token, { action: "unsubscribe", contact_ids: [contact.id] });
      notify(`${result.updated} contact${result.updated === 1 ? "" : "s"} unsubscribed`);
      setDetail(null);
      await loadSummary();
      await loadRows(page);
    } catch (requestError) {
      setError(requestError.message || "Could not unsubscribe the contact");
    } finally {
      setBulkBusy(false);
    }
  };

  const categoryOptions = [
    { value: "", label: "No category" },
    ...(summary.categories || []).map((category) => ({ value: category.id, label: `${category.name} (${category.contact_count})` })),
  ];
  const filterChips = [
    { value: "", label: "All", count: summary.total },
    { value: "uncategorized", label: "Uncategorised", count: summary.uncategorized },
    { value: "registered", label: "Customers", count: summary.registered },
    { value: "consent:opted_in", label: "Consent on file", count: summary.opted_in },
    { value: "consent:unknown", label: "No consent", count: summary.unknown },
    { value: "consent:opted_out", label: "Unsubscribed", count: summary.opted_out },
    ...(summary.categories || []).map((category) => ({ value: category.id, label: category.name, count: category.contact_count })),
  ];
  const grid = ".35fr 1.3fr 1fr .85fr 1.05fr .8fr .95fr .7fr .5fr";

  return (
    <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
      <AdminPageHeader
        title="Contacts"
        description="Leads, potential leads and partners the platform team tracks outside the app. Import a CSV, group by category, then target it from Mailing."
        actions={<>
          <Button variant="outline" size="sm" onClick={() => onNavigate?.("mailing")}><Mail size={15} /> Send a campaign</Button>
          <Button variant="outline" size="sm" onClick={openImport}><Upload size={15} /> Import CSV</Button>
          <Button variant="outline" size="sm" onClick={() => { setCategoryOpen(true); setCategoryDraft({ ...EMPTY_CATEGORY }); setError(""); }}><Settings2 size={15} /> Categories</Button>
          <Button size="sm" onClick={openNew}><Plus size={15} /> New contact</Button>
        </>}
      />

      {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

      <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
          <p className="text-xs font-semibold text-[#858690]">Total contacts</p>
          <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{summary.total}</p>
        </div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
          <p className="text-xs font-semibold text-[#858690]">Uncategorised</p>
          <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{summary.uncategorized}</p>
        </div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
          <p className="text-xs font-semibold text-[#858690]">Customers</p>
          <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{summary.registered}</p>
        </div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
          <p className="text-xs font-semibold text-[#858690]">Categories</p>
          <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{summary.categories.length}</p>
        </div>
      </div>

      <div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap gap-1.5">
            {filterChips.map((chip) => (
              <button
                key={chip.value || "all"}
                type="button"
                onClick={() => changeFilter(chip.value)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition ${filter === chip.value ? "bg-[#6957f5] text-white" : "bg-[#f5f5f8] text-[#5b5c66] hover:bg-[#ececf2]"}`}
              >
                {chip.label}
                <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${filter === chip.value ? "bg-white/20" : "bg-white text-[#91929c]"}`}>{chip.count}</span>
              </button>
            ))}
          </div>
          <div className="flex w-full flex-col gap-2 sm:flex-row sm:items-center lg:w-auto">
            <div className="relative w-full max-w-[320px]">
              <Search size={15} className="absolute left-3.5 top-3 text-[#a1a2ab]" />
              <input value={search} onChange={(event) => changeSearch(event.target.value)} placeholder="Search name, email, phone or company..." className="h-10 w-full rounded-xl border border-[#e3e3ea] bg-[#fcfcfd] pl-10 pr-3 text-xs outline-none focus:border-[#887bf3]" />
            </div>
            <select value={engagement} onChange={(event) => changeEngagement(event.target.value)} className="h-10 rounded-xl border border-[#e3e3ea] bg-white px-3 text-xs font-semibold text-[#4f5059] outline-none focus:border-[#887bf3]">
              <option value="">Any engagement</option>
              <option value="never">Never contacted</option>
              <option value="unopened">Sent, never opened</option>
              <option value="opened">Opened</option>
              <option value="clicked">Clicked</option>
            </select>
            <Button variant="outline" size="sm" onClick={exportContacts}><Download size={15} /> Export CSV</Button>
          </div>
        </div>

        {selected.size > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-[#e6e2ff] bg-[#f7f5ff] px-3 py-2">
            <span className="text-[11px] font-bold text-[#6555df]">{selected.size} selected</span>
            <div className="min-w-[190px]">
              <Dropdown
                value={bulkCategory}
                onChange={setBulkCategory}
                options={categoryOptions}
                placeholder="Move to category"
                triggerClass="h-8 w-full rounded-lg border border-[#ded9f7] bg-white px-2.5 text-xs"
              />
            </div>
            <Button variant="outline" size="xs" disabled={bulkBusy || !bulkCategory} onClick={() => runBulk("category")}>Move</Button>
            <Button variant="outline" size="xs" disabled={bulkBusy} onClick={() => runBulk("unsubscribe")}>Unsubscribe</Button>
            <Button variant="danger" size="xs" disabled={bulkBusy} onClick={() => runBulk("delete")}>Delete</Button>
            <Button variant="ghost" size="xs" onClick={() => setSelected(new Set())}>Clear</Button>
          </div>
        )}

        <div className="mt-5 space-y-2 lg:hidden">
          {rows.map((row) => (
            <div key={row.id} className="rounded-2xl border border-[#e9e9ef] bg-white p-3">
              <div className="flex items-start gap-3">
                <input
                  type="checkbox"
                  aria-label={`Select ${row.email}`}
                  checked={selected.has(row.id)}
                  onChange={() => toggleSelect(row.id)}
                  className="mt-1.5 shrink-0"
                />
                <button type="button" onClick={() => openContact(row)} className="min-w-0 flex-1 text-left">
                  <p className="break-words text-sm font-bold text-[#3d3e47]">{row.name || row.email}</p>
                  {row.name && <p className="mt-0.5 break-all text-[11px] text-[#999aa4]">{row.email}</p>}
                  <p className="mt-1 break-words text-[11px] text-[#777883]">{row.company || "-"}</p>
                  <span className="mt-2 flex flex-wrap items-center gap-1.5">
                    {row.category_name ? <Badge tone={row.category_color || "neutral"}>{row.category_name}</Badge> : <span className="text-[10px] text-[#999aa4]">Uncategorised</span>}
                    {row.is_registered && <Badge tone="violet">Customer</Badge>}
                    <Badge tone={row.suppressed ? "red" : "green"}>{row.suppressed ? "Unsubscribed" : "Subscribed"}</Badge>
                    {row.consent_status === "opted_in"
                      ? <Badge tone="green">Consent on file</Badge>
                      : row.consent_status === "opted_out"
                        ? <Badge tone="neutral">Opted out</Badge>
                        : <Badge tone="yellow">No consent</Badge>}
                  </span>
                  <span className="mt-2 block text-[10px] leading-4 text-[#999aa4]">
                    {row.sends ?? 0} send{(row.sends ?? 0) === 1 ? "" : "s"}
                    {row.last_sent_at ? ` · last ${new Date(row.last_sent_at).toLocaleDateString()}` : " · never mailed"}
                    {row.last_opened_at ? ` · read ${new Date(row.last_opened_at).toLocaleDateString()}` : " · no read"}
                    {row.last_clicked_at ? ` · clicked ${new Date(row.last_clicked_at).toLocaleDateString()}` : ""}
                    {" · added "}{new Date(row.created_at).toLocaleDateString()}
                  </span>
                </button>
                <div className="flex shrink-0 flex-col gap-1">
                  <IconButton label="Edit contact" onClick={() => openEdit(row)}><Pencil size={14} /></IconButton>
                  <IconButton label="Delete contact" onClick={() => setConfirm({ kind: "contact", id: row.id, label: row.name || row.email })}><Trash2 size={14} /></IconButton>
                </div>
              </div>
            </div>
          ))}
          {rows.length === 0 && <p className="rounded-2xl border border-[#e9e9ef] bg-white py-12 text-center text-xs text-[#999aa4]">{loading ? "Loading contacts..." : "No contacts found."}</p>}
        </div>

        <div className="app-scrollbar mt-5 hidden overflow-x-auto lg:block">
          <div className="grid gap-3 bg-[#fafafd] px-4 py-3 text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]" style={{ gridTemplateColumns: grid, minWidth: 1240 }}>
            <span>
              <input
                type="checkbox"
                aria-label="Select all contacts on this page"
                checked={rows.length > 0 && rows.every((row) => selected.has(row.id))}
                onChange={toggleAllOnPage}
              />
            </span>
            <span>Contact</span><span>Company</span><span>Category</span><span>Engagement</span><span>Status</span><span>Consent</span><span>Added</span><span>Action</span>
          </div>
          {rows.map((row) => (
            <div
              key={row.id}
              onClick={() => openContact(row)}
              className="grid cursor-pointer items-center gap-3 border-t border-[#f0f0f3] px-4 py-3 text-xs transition hover:bg-[#fafafd]"
              style={{ gridTemplateColumns: grid, minWidth: 1240 }}
            >
              <span onClick={(event) => event.stopPropagation()}>
                <input
                  type="checkbox"
                  aria-label={`Select ${row.email}`}
                  checked={selected.has(row.id)}
                  onChange={() => toggleSelect(row.id)}
                />
              </span>
              <div className="min-w-0">
                <p className="truncate font-bold text-[#3d3e47]">{row.name || row.email}</p>
                {row.name && <p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{row.email}</p>}
                {row.is_registered && <Badge tone="violet">Customer</Badge>}
              </div>
              <span className="truncate text-[#777883]">{row.company || "-"}</span>
              <span>{row.category_name ? <Badge tone={row.category_color || "neutral"}>{row.category_name}</Badge> : <span className="text-[10px] text-[#999aa4]">Uncategorised</span>}</span>
              <div className="text-[11px] leading-4 text-[#777883]">
                <p>{row.sends ?? 0} send{(row.sends ?? 0) === 1 ? "" : "s"}</p>
                <p className="text-[10px] text-[#999aa4]">{row.last_sent_at ? `last ${new Date(row.last_sent_at).toLocaleDateString()}` : "never mailed"}</p>
                <p className="text-[10px] text-[#999aa4]">
                  {row.last_opened_at ? `read ${new Date(row.last_opened_at).toLocaleDateString()}` : "no read"}
                  {row.last_clicked_at ? ` · clicked ${new Date(row.last_clicked_at).toLocaleDateString()}` : ""}
                </p>
              </div>
              <span><Badge tone={row.suppressed ? "red" : "green"}>{row.suppressed ? "Unsubscribed" : "Subscribed"}</Badge></span>
              <span>
                {row.consent_status === "opted_in"
                  ? <Badge tone="green">Consent on file</Badge>
                  : row.consent_status === "opted_out"
                    ? <Badge tone="neutral">Opted out</Badge>
                    : <Badge tone="yellow">No consent</Badge>}
              </span>
              <span className="whitespace-nowrap text-[#999aa4]">{new Date(row.created_at).toLocaleDateString()}</span>
              <div className="flex items-center gap-1" onClick={(event) => event.stopPropagation()}>
                <IconButton label="Edit contact" onClick={() => openEdit(row)}><Pencil size={14} /></IconButton>
                <IconButton label="Delete contact" onClick={() => setConfirm({ kind: "contact", id: row.id, label: row.name || row.email })}><Trash2 size={14} /></IconButton>
              </div>
            </div>
          ))}
          {rows.length === 0 && <p className="py-14 text-center text-xs text-[#999aa4]">{loading ? "Loading contacts..." : "No contacts found."}</p>}
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#f0f0f3] pt-3">
          <p className="text-[11px] text-[#898a95]">
            {total === 0 ? "No contacts to show." : `Showing ${(page - 1) * CONTACT_PAGE_SIZE + 1}-${Math.min(page * CONTACT_PAGE_SIZE, total)} of ${total}`}
          </p>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="xs" disabled={page <= 1 || loading} onClick={() => setPage((current) => Math.max(1, current - 1))}>Previous</Button>
            <span className="text-[11px] font-semibold text-[#5b5c66]">Page {page} of {pages}</span>
            <Button variant="outline" size="xs" disabled={page >= pages || loading} onClick={() => setPage((current) => Math.min(pages, current + 1))}>Next</Button>
          </div>
        </div>
      </div>

      <Modal open={Boolean(draft)} title={draft?.id ? "Edit contact" : "New contact"} description={draft?.id ? "Update the details or move this person to another category." : "Add someone the team wants to track."} onClose={() => setDraft(null)} width="max-w-[640px]">
        {draft && (
          <div className="space-y-4 p-5">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Full name" placeholder="Sokha Chan" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} />
              <Field label="Email" required type="email" placeholder="sokha@example.com" value={draft.email} onChange={(event) => setDraft({ ...draft, email: event.target.value })} />
              <Field label="Phone" placeholder="+855 12 345 678" value={draft.phone} onChange={(event) => setDraft({ ...draft, phone: event.target.value })} />
              <Field label="Company" placeholder="Sokha Retail" value={draft.company} onChange={(event) => setDraft({ ...draft, company: event.target.value })} />
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Category</span>
                <Dropdown value={draft.category_id} onChange={(value) => setDraft({ ...draft, category_id: value })} options={categoryOptions} placeholder="No category" />
              </label>
              <Field label="Source" placeholder="manual, event, website..." value={draft.source} onChange={(event) => setDraft({ ...draft, source: event.target.value })} />
            </div>
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Notes</span>
              <textarea rows={3} value={draft.notes} onChange={(event) => setDraft({ ...draft, notes: event.target.value })} placeholder="Context, next steps, who introduced them..." className="w-full resize-y rounded-xl border border-[#dfdfe8] bg-white px-3.5 py-2.5 text-sm outline-none focus:border-[#887bf3]" />
            </label>
            <label className="flex items-start gap-2 rounded-xl border border-[#f0f0f3] bg-[#fafafd] px-3 py-2.5">
              <input type="checkbox" className="mt-0.5" checked={Boolean(draft.consent_confirmed)} onChange={(event) => setDraft({ ...draft, consent_confirmed: event.target.checked })} />
              <span className="text-xs text-[#4f5059]">
                <strong>This person agreed to receive marketing email</strong>
                <span className="mt-0.5 block text-[10px] text-[#92939d]">
                  {draft.consent_at
                    ? `Recorded ${new Date(draft.consent_at).toLocaleDateString()}${draft.consent_source ? ` (${draft.consent_source})` : ""}.`
                    : "No consent recorded yet. Only tick this if you can show they opted in."}
                </span>
              </span>
            </label>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setDraft(null)}>Cancel</Button>
              <Button size="sm" disabled={saving} onClick={saveContact}>{saving ? "Saving..." : draft.id ? "Save changes" : "Add contact"}</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(detail)}
        title={detail ? detail.name || detail.email : "Contact"}
        description={detail ? detail.email : undefined}
        onClose={() => setDetail(null)}
        width="max-w-[760px]"
      >
        {detail && (
          <div className="space-y-4 p-5">
            <div className="flex flex-wrap items-center gap-2">
              {detail.category_name ? <Badge tone={detail.category_color || "neutral"}>{detail.category_name}</Badge> : <span className="text-[11px] text-[#999aa4]">Uncategorised</span>}
              <Badge tone={detail.suppressed ? "red" : "green"}>{detail.suppressed ? "Unsubscribed" : "Subscribed"}</Badge>
              {detail.is_registered && <Badge tone="violet">Customer account</Badge>}
              <Badge tone={detail.consent_status === "opted_in" ? "green" : detail.consent_status === "opted_out" ? "neutral" : "yellow"}>
                {detail.consent_status === "opted_in" ? "Consent on file" : detail.consent_status === "opted_out" ? "Opted out" : "No consent"}
              </Badge>
              <span className="text-[11px] text-[#898a95]">{detail.sends ?? 0} send{(detail.sends ?? 0) === 1 ? "" : "s"}</span>
            </div>

            <div className="grid gap-2 text-[11px] text-[#5b5c66] sm:grid-cols-2">
              <span><strong className="text-[#3d3e47]">Company</strong> {detail.company || "—"}</span>
              <span><strong className="text-[#3d3e47]">Phone</strong> {detail.phone || "—"}</span>
              <span><strong className="text-[#3d3e47]">Source</strong> {detail.source || "—"}</span>
              <span><strong className="text-[#3d3e47]">Consent</strong> {detail.consent_at ? `${new Date(detail.consent_at).toLocaleDateString()}${detail.consent_source ? ` (${detail.consent_source})` : ""}` : "Not recorded"}</span>
              <span><strong className="text-[#3d3e47]">Added</strong> {new Date(detail.created_at).toLocaleString()}</span>
              <span><strong className="text-[#3d3e47]">Last sent</strong> {detail.last_sent_at ? new Date(detail.last_sent_at).toLocaleString() : "Never"}</span>
              <span><strong className="text-[#3d3e47]">Last read</strong> {detail.last_opened_at ? new Date(detail.last_opened_at).toLocaleString() : "—"}</span>
              <span><strong className="text-[#3d3e47]">Last click</strong> {detail.last_clicked_at ? new Date(detail.last_clicked_at).toLocaleString() : "—"}</span>
            </div>

            {detail.notes && <p className="whitespace-pre-wrap rounded-xl border border-[#f0f0f3] bg-[#fafafd] px-3 py-2.5 text-xs text-[#4f5059]">{detail.notes}</p>}

            <div>
              <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Send history</p>
              <div className="mt-2 max-h-[280px] space-y-2 overflow-auto">
                {detailLoading && <p className="py-4 text-center text-[11px] text-[#999aa4]">Loading history...</p>}
                {!detailLoading && (detail.sends || []).length === 0 && <p className="py-4 text-center text-[11px] text-[#999aa4]">No emails sent to this contact yet.</p>}
                {(detail.sends || []).map((send) => (
                  <div key={send.id} className="rounded-xl border border-[#f0f0f3] px-3 py-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="truncate text-xs font-bold text-[#3d3e47]">{send.subject}</p>
                      <Badge tone={MAILING_STATUS_TONE[send.status] || "neutral"}>{send.status}</Badge>
                    </div>
                    <p className="mt-0.5 text-[10px] text-[#999aa4]">
                      {new Date(send.created_at).toLocaleString()} · {send.campaign_name || (send.source === "drip" ? "Automated drip" : "Direct")}
                      {send.opened_at ? " · read" : ""}{send.clicked_at ? " · clicked" : ""}
                    </p>
                    {(send.clicks || []).length > 0 ? (
                      <div className="mt-1 space-y-0.5">
                        {(send.clicks || []).map((click, index) => (
                          <a key={`${click.url}-${index}`} href={click.url} target="_blank" rel="noreferrer" title={click.url} className="flex items-baseline gap-1.5 text-[10px] font-semibold text-[#6957f5] hover:underline">
                            <span className="truncate">{click.url}</span>
                            <span className="shrink-0 text-[9px] font-normal text-[#999aa4]">{new Date(click.clicked_at).toLocaleString()}</span>
                          </a>
                        ))}
                      </div>
                    ) : send.clicked_url ? (
                      <a href={send.clicked_url} target="_blank" rel="noreferrer" title={send.clicked_url} className="mt-1 block truncate text-[10px] font-semibold text-[#6957f5] hover:underline">{send.clicked_url}</a>
                    ) : null}
                    {send.error && <p className="mt-1 text-[10px] text-[#c2564b]">{send.error}</p>}
                  </div>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2">
              {!detail.suppressed && <Button variant="outline" size="sm" disabled={bulkBusy} onClick={() => unsubscribeContact(detail)}>Unsubscribe</Button>}
              <Button variant="outline" size="sm" onClick={() => { setDetail(null); openEdit(detail); }}>Edit contact</Button>
              <Button size="sm" onClick={() => setDetail(null)}>Close</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={categoryOpen} title="Contact categories" description="Group contacts into lead stages. Deleting a category keeps its contacts." onClose={() => setCategoryOpen(false)} width="max-w-[640px]">
        <div className="space-y-4 p-5">
          <div className="space-y-2">
            {summary.categories.map((category) => (
              <div key={category.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2.5">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${CONTACT_COLOR_DOTS[category.color] || CONTACT_COLOR_DOTS.neutral}`} />
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-[#3d3e47]">{category.name}</p>
                    <p className="mt-0.5 text-[10px] text-[#999aa4]">{category.contact_count} contact{category.contact_count === 1 ? "" : "s"}{category.description ? ` - ${category.description}` : ""}</p>
                  </div>
                </div>
                <div className="flex items-center gap-1">
                  <IconButton label="Edit category" onClick={() => setCategoryDraft({ id: category.id, name: category.name, color: category.color, description: category.description || "" })}><Pencil size={14} /></IconButton>
                  <IconButton label="Delete category" onClick={() => setConfirm({ kind: "category", id: category.id, label: category.name })}><Trash2 size={14} /></IconButton>
                </div>
              </div>
            ))}
            {summary.categories.length === 0 && <p className="py-6 text-center text-xs text-[#999aa4]">No categories yet.</p>}
          </div>

          <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3">
            <p className="text-xs font-bold text-[#3d3e47]">{categoryDraft.id ? "Edit category" : "Add a category"}</p>
            <div className="mt-3 grid gap-3 sm:grid-cols-[1.2fr_.7fr]">
              <Field label="Name" placeholder="Potential lead" value={categoryDraft.name} onChange={(event) => setCategoryDraft({ ...categoryDraft, name: event.target.value })} />
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Colour</span>
                <Dropdown value={categoryDraft.color} onChange={(value) => setCategoryDraft({ ...categoryDraft, color: value })} options={CONTACT_COLORS.map((color) => ({ value: color, label: color }))} />
              </label>
            </div>
            <Field label="Description" placeholder="What this group means" value={categoryDraft.description} onChange={(event) => setCategoryDraft({ ...categoryDraft, description: event.target.value })} />
            <div className="mt-3 flex justify-end gap-2">
              {categoryDraft.id && <Button variant="ghost" size="sm" onClick={() => setCategoryDraft({ ...EMPTY_CATEGORY })}>Cancel edit</Button>}
              <Button size="sm" disabled={categoryBusy} onClick={saveCategory}>{categoryBusy ? "Saving..." : categoryDraft.id ? "Save category" : "Add category"}</Button>
            </div>
          </div>
        </div>
      </Modal>

      <Modal open={importOpen} title="Import contacts" description="Upload a CSV with one contact per row." onClose={() => setImportOpen(false)} width="max-w-[620px]">
        <div className="space-y-4 p-5">
          <p className="rounded-xl border border-[#e6e2ff] bg-[#f7f5ff] px-3 py-2.5 text-[11px] leading-5 text-[#5b4be3]">Columns: <strong>email</strong> (required), name, phone, company, category, source, notes. Unknown categories are created automatically. Existing emails are skipped unless you choose to update them.</p>
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">CSV file</span>
            <input type="file" accept=".csv,text/csv" onChange={(event) => setImportFile(event.target.files?.[0] || null)} className="block w-full rounded-xl border border-[#dfdfe8] bg-white px-3 py-2.5 text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-[#f0efff] file:px-3 file:py-1.5 file:text-[11px] file:font-semibold file:text-[#5b4be3]" />
          </label>
          <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
            <input type="checkbox" checked={importUpdate} onChange={(event) => setImportUpdate(event.target.checked)} />
            Update people who are already in the list
          </label>
          <label className="flex items-start gap-2 rounded-xl border border-[#f0f0f3] bg-[#fafafd] px-3 py-2.5">
            <input type="checkbox" className="mt-0.5" checked={importConsent} onChange={(event) => setImportConsent(event.target.checked)} />
            <span className="text-xs text-[#4f5059]">
              <strong>These contacts agreed to receive marketing email</strong>
              <span className="mt-0.5 block text-[10px] text-[#92939d]">Records consent and its source for anyone who does not have it yet. Leave unticked if you cannot show where the list opted in.</span>
            </span>
          </label>
          <button type="button" onClick={() => downloadCsv("contacts-template.csv", "email,name,phone,company,category,notes\n")} className="text-[11px] font-semibold text-[#6957f5] hover:underline">Download a blank CSV template</button>
          {importResult && (
            <div className="rounded-xl border border-[#e9e9ef] bg-[#fafafd] p-3 text-xs">
              <p className="font-bold text-[#3d3e47]">Import complete</p>
              <p className="mt-1 text-[#5b5c66]">{importResult.created} created - {importResult.updated} updated - {importResult.skipped} skipped - {importResult.invalid} invalid{importResult.categories_created ? ` - ${importResult.categories_created} new categor${importResult.categories_created === 1 ? "y" : "ies"}` : ""}{importResult.consented ? ` - consent recorded for ${importResult.consented}` : ""}</p>
              {importResult.errors?.length > 0 && <ul className="mt-2 space-y-1 text-[11px] text-[#c2564b]">{importResult.errors.map((rowError) => <li key={rowError}>{rowError}</li>)}</ul>}
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setImportOpen(false)}>Close</Button>
            <Button size="sm" disabled={importBusy || !importFile} onClick={runImport}>{importBusy ? "Importing..." : "Import contacts"}</Button>
          </div>
        </div>
      </Modal>

      <Modal open={Boolean(confirm)} title={confirm?.kind === "bulk-delete" ? "Delete contacts?" : confirm?.kind === "category" ? "Delete category?" : "Delete contact?"} onClose={() => setConfirm(null)} width="max-w-md">
        {confirm && (
          <div className="space-y-4 p-5">
            <p className="text-sm leading-6 text-[#5b5c66]">
              {confirm.kind === "bulk-delete"
                ? `Delete ${confirm.label}? Their delivery history stays, but the contacts cannot be recovered.`
                : confirm.kind === "category"
                  ? `Delete “${confirm.label}”? Its contacts stay in the list and become uncategorised.`
                  : `Delete “${confirm.label}”? This cannot be undone.`}
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setConfirm(null)}>Cancel</Button>
              <Button variant="danger" size="sm" disabled={saving} onClick={runDelete}>{saving ? "Deleting..." : "Delete"}</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

const MAILING_DRAFT_KEY = "chmaba.mailing.draft.v1";
const EMPTY_MAILING_COMPOSE = { subject: "", body_html: "", template_id: null, name: "", sender_email: "", reply_to: "" };

function mailingDraftStorageKey(email) {
  return `${MAILING_DRAFT_KEY}:${(email || "team").toLowerCase()}`;
}

function readMailingDraft(email) {
  try {
    const raw = window.localStorage.getItem(mailingDraftStorageKey(email));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || !parsed.compose) return null;
    return parsed;
  } catch {
    return null;
  }
}

function AdminMailing({ token, user, notify, onNavigate }) {
  const [restoredDraft] = useState(() => readMailingDraft(user?.email));
  const [instruction, setInstruction] = useState("");
  const [bodyAiInstruction, setBodyAiInstruction] = useState("");
  const [bodyAiBusy, setBodyAiBusy] = useState(false);
  const [audience, setAudience] = useState(() => restoredDraft?.audience || "no_workspace");
  const [minAgeHours, setMinAgeHours] = useState(() => restoredDraft?.minAgeHours ?? "24");
  const [maxAgeDays, setMaxAgeDays] = useState(() => restoredDraft?.maxAgeDays ?? "");
  const [requireConsent, setRequireConsent] = useState(() => Boolean(restoredDraft?.requireConsent));
  const [draftSavedAt, setDraftSavedAt] = useState(() => (restoredDraft?.savedAt ? new Date(restoredDraft.savedAt) : null));
  const [scheduleAt, setScheduleAt] = useState("");
  const [customWindow, setCustomWindow] = useState(false);
  const [windowStart, setWindowStart] = useState("8");
  const [windowEnd, setWindowEnd] = useState("20");
  const [windowWeekdays, setWindowWeekdays] = useState(true);
  const [windowTimezone, setWindowTimezone] = useState("Asia/Phnom_Penh");
  const [preview, setPreview] = useState({ segments: [], recipients: [] });
  const [templates, setTemplates] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [catalogPreview, setCatalogPreview] = useState(null);
  const [catalogBusy, setCatalogBusy] = useState("");
  const [sends, setSends] = useState([]);
  const [sendsPage, setSendsPage] = useState(1);
  const [sendsTotal, setSendsTotal] = useState(0);
  const [sendsPages, setSendsPages] = useState(1);
  const [sendsLoading, setSendsLoading] = useState(false);
  const [campaigns, setCampaigns] = useState([]);
  const [campaignsPage, setCampaignsPage] = useState(1);
  const [campaignsTotal, setCampaignsTotal] = useState(0);
  const [campaignsPages, setCampaignsPages] = useState(1);
  const [campaignsLoading, setCampaignsLoading] = useState(false);
  const [campaignPreview, setCampaignPreview] = useState(null);
  const [campaignBusy, setCampaignBusy] = useState("");
  const [campaignEdit, setCampaignEdit] = useState(null);
  const [campaignSaving, setCampaignSaving] = useState(false);
  const [compareSelection, setCompareSelection] = useState([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [logCampaign, setLogCampaign] = useState(null);
  const [tracking, setTracking] = useState(null);
  const [trackingBusy, setTrackingBusy] = useState(false);
  const [trackingError, setTrackingError] = useState("");
  const [suppressions, setSuppressions] = useState([]);
  const [mailSettings, setMailSettings] = useState(null);
  const [compose, setCompose] = useState(() => ({ ...EMPTY_MAILING_COMPOSE, ...(restoredDraft?.compose || {}) }));
  const [tab, setTab] = useState("compose");
  const [htmlMode, setHtmlMode] = useState(false);
  const [previewMode, setPreviewMode] = useState("html");
  const [previewSend, setPreviewSend] = useState(null);
  const [mergeTokens, setMergeTokens] = useState([]);
  const [drip, setDrip] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const editorApi = useRef(null);
  const dripEditors = useRef({});
  const canSend = user?.platform_role === "super_admin";

  const senderIdentities = useMemo(() => {
    if (!mailSettings) return [];
    const list = [
      { name: mailSettings.from_name || "", address: mailSettings.from_address || "", reply_to: mailSettings.reply_to || "" },
      ...(mailSettings.senders || []),
    ];
    const seen = new Set();
    return list.filter((item) => {
      const key = (item.address || "").trim().toLowerCase();
      if (!key || seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }, [mailSettings]);

  useEffect(() => {
    if (!senderIdentities.length) return;
    setCompose((current) => {
      const match = senderIdentities.find((item) => item.address === current.sender_email);
      if (match) return current;
      const primary = senderIdentities[0];
      return { ...current, sender_email: primary.address, reply_to: primary.reply_to || primary.address };
    });
  }, [senderIdentities]);

  useEffect(() => {
    const key = mailingDraftStorageKey(user?.email);
    const empty = !compose.subject.trim() && !compose.body_html.trim() && !compose.template_id;
    const timer = setTimeout(() => {
      try {
        if (empty) {
          window.localStorage.removeItem(key);
          setDraftSavedAt(null);
          return;
        }
        const savedAt = Date.now();
        window.localStorage.setItem(key, JSON.stringify({ compose, audience, minAgeHours, maxAgeDays, requireConsent, savedAt }));
        setDraftSavedAt(new Date(savedAt));
      } catch {
        /* storage full or unavailable: sending still works */
      }
    }, 400);
    return () => clearTimeout(timer);
  }, [compose, audience, minAgeHours, maxAgeDays, requireConsent, user?.email]);

  const discardDraft = () => {
    try {
      window.localStorage.removeItem(mailingDraftStorageKey(user?.email));
    } catch {
      /* ignore */
    }
    setCompose({ ...EMPTY_MAILING_COMPOSE });
    setAudience("no_workspace");
    setMinAgeHours("24");
    setMaxAgeDays("");
    setRequireConsent(false);
    setDraftSavedAt(null);
    setInstruction("");
    setBodyAiInstruction("");
    notify("Draft discarded");
  };

  const loadAudience = useCallback(async () => {
    try {
      const params = { audience };
      if (minAgeHours !== "") params.min_age_hours = minAgeHours;
      if (maxAgeDays !== "") params.max_age_days = maxAgeDays;
      setPreview(await api.adminMailingAudience(token, params));
    } catch (requestError) {
      setError(requestError.message || "Could not load the audience");
    }
  }, [token, audience, minAgeHours, maxAgeDays]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [templateRows, catalogRows, suppressionRows, tokenRows, dripRow, mailRow] = await Promise.all([
          api.adminMailingTemplates(token),
          api.adminMailingEmails(token),
          api.adminMailingSuppressions(token, 100),
          api.adminMailingTokens(token),
          api.adminMailingDrip(token),
          api.adminMailSettings(token).catch(() => null),
        ]);
        if (!active) return;
        setTemplates(templateRows);
        setCatalog(catalogRows);
        setSuppressions(suppressionRows);
        setMergeTokens(tokenRows);
        setDrip(dripRow);
        setMailSettings(mailRow);
      } catch (requestError) {
        if (active) setError(requestError.message || "Could not load mailing data");
      }
    })();
    return () => { active = false; };
  }, [token]);

  useEffect(() => { loadAudience(); }, [loadAudience]);

  const loadSends = useCallback(async (page = 1) => {
    setSendsLoading(true);
    try {
      const params = { page, limit: MAILING_SENDS_PAGE_SIZE };
      if (logCampaign) params.campaign_id = logCampaign.id;
      const result = await api.adminMailingSends(token, params);
      setSends(result.items || []);
      setSendsTotal(result.total || 0);
      setSendsPages(result.pages || 1);
      setSendsPage(result.page || page);
    } catch (requestError) {
      setError(requestError.message || "Could not load the delivery log");
    } finally {
      setSendsLoading(false);
    }
  }, [token, logCampaign]);

  const loadCampaigns = useCallback(async (page = 1) => {
    setCampaignsLoading(true);
    try {
      const result = await api.adminMailingCampaigns(token, { page, limit: MAILING_CAMPAIGNS_PAGE_SIZE });
      setCampaigns(result.items || []);
      setCampaignsTotal(result.total || 0);
      setCampaignsPages(result.pages || 1);
      setCampaignsPage(result.page || page);
    } catch (requestError) {
      setError(requestError.message || "Could not load campaigns");
    } finally {
      setCampaignsLoading(false);
    }
  }, [token]);

  const openCampaignPreview = async (campaign) => {
    setCampaignBusy(campaign.id);
    setError("");
    try {
      setCampaignPreview(await api.adminMailingCampaign(token, campaign.id));
    } catch (requestError) {
      setError(requestError.message || "Could not load the campaign");
    } finally {
      setCampaignBusy("");
    }
  };

  const viewCampaignSends = (campaign) => {
    setLogCampaign(campaign);
    setSendsPage(1);
    setTab("log");
  };

  const cancelCampaign = async (campaign) => {
    setCampaignBusy(campaign.id);
    setError("");
    try {
      await api.adminCancelMailingCampaign(token, campaign.id);
      notify("Campaign cancelled");
      await loadCampaigns(campaignsPage);
    } catch (requestError) {
      setError(requestError.message || "Could not cancel the campaign");
    } finally {
      setCampaignBusy("");
    }
  };

  const toggleCompare = (campaign) => {
    if (compareSelection.some((item) => item.id === campaign.id)) {
      setCompareSelection(compareSelection.filter((item) => item.id !== campaign.id));
      return;
    }
    if (compareSelection.length >= 2) {
      setError("Pick two campaigns to compare.");
      return;
    }
    setError("");
    setCompareSelection([...compareSelection, campaign]);
  };

  const cloneCampaign = async (campaign) => {
    setCampaignBusy(campaign.id);
    setError("");
    try {
      const detail = await api.adminMailingCampaign(token, campaign.id);
      setCompose({ subject: detail.subject, body_html: detail.body_html || "", template_id: null, name: "" });
      setAudience(detail.audience);
      setRequireConsent(Boolean(detail.require_consent));
      setMinAgeHours(detail.min_age_hours == null ? "" : String(detail.min_age_hours));
      setMaxAgeDays(detail.max_age_days == null ? "" : String(detail.max_age_days));
      setScheduleAt("");
      if (detail.send_window) {
        setCustomWindow(true);
        setWindowStart(String(detail.send_window.start_hour));
        setWindowEnd(String(detail.send_window.end_hour));
        setWindowWeekdays(Boolean(detail.send_window.weekdays_only));
        setWindowTimezone(detail.send_window.timezone || "Asia/Phnom_Penh");
      } else {
        setCustomWindow(false);
      }
      setTab("compose");
      window.scrollTo({ top: 0, behavior: "smooth" });
      notify("Campaign loaded as a new draft");
    } catch (requestError) {
      setError(requestError.message || "Could not clone the campaign");
    } finally {
      setCampaignBusy("");
    }
  };

  const openCampaignEdit = async (campaign) => {
    setCampaignBusy(campaign.id);
    setError("");
    try {
      const detail = await api.adminMailingCampaign(token, campaign.id);
      setCampaignEdit({
        id: detail.id,
        subject: detail.subject,
        body_html: detail.body_html || "",
        audience: detail.audience,
        scheduled_at: detail.scheduled_at ? toDateTimeLocal(detail.scheduled_at) : "",
      });
    } catch (requestError) {
      setError(requestError.message || "Could not load the campaign");
    } finally {
      setCampaignBusy("");
    }
  };

  const saveCampaignEdit = async () => {
    if (!campaignEdit?.subject.trim() || !campaignEdit.body_html.trim()) {
      setError("Subject and body are required.");
      return;
    }
    setCampaignSaving(true);
    setError("");
    try {
      const body = {
        subject: campaignEdit.subject.trim(),
        body_html: campaignEdit.body_html,
        audience: campaignEdit.audience,
      };
      if (campaignEdit.scheduled_at) body.scheduled_at = new Date(campaignEdit.scheduled_at).toISOString();
      await api.adminUpdateMailingCampaign(token, campaignEdit.id, body);
      notify("Campaign updated");
      setCampaignEdit(null);
      await loadCampaigns(campaignsPage);
    } catch (requestError) {
      setError(requestError.message || "Could not update the campaign");
    } finally {
      setCampaignSaving(false);
    }
  };

  // The log is paged on the server, so it is fetched when the tab is opened and
  // again whenever the operator walks to another page or filters by campaign.
  useEffect(() => {
    if (tab !== "log") return;
    loadSends(sendsPage);
  }, [tab, sendsPage, loadSends]);

  useEffect(() => {
    if (tab !== "campaigns") return;
    loadCampaigns(campaignsPage);
  }, [tab, campaignsPage, loadCampaigns]);

  const checkTracking = useCallback(async () => {
    setTrackingBusy(true);
    setTrackingError("");
    try {
      setTracking(await api.adminMailingTracking(token));
    } catch (requestError) {
      setTrackingError(requestError.message || "Could not check the tracking setup");
    } finally {
      setTrackingBusy(false);
    }
  }, [token]);

  // Read and click tracking is a Resend setting, so the answer is only fetched
  // when someone actually opens the delivery log.
  useEffect(() => {
    if (tab === "log" && !tracking) checkTracking();
  }, [tab, tracking, checkTracking]);

  const run = async (label, action, successMessage) => {
    setBusy(label);
    setError("");
    try {
      const result = await action();
      if (successMessage) notify(successMessage);
      return result;
    } catch (requestError) {
      setError(requestError.message || "Something went wrong");
      return null;
    } finally {
      setBusy("");
    }
  };

  const refreshTemplates = async () => { try { setTemplates(await api.adminMailingTemplates(token)); } catch { /* keep the current list on a transient read failure */ } };
  const refreshSends = async () => { try { const page = tab === "log" ? sendsPage : 1; const params = { page, limit: MAILING_SENDS_PAGE_SIZE }; if (logCampaign) params.campaign_id = logCampaign.id; const result = await api.adminMailingSends(token, params); setSends(result.items || []); setSendsTotal(result.total || 0); setSendsPages(result.pages || 1); setSendsPage(result.page || page); } catch { /* keep the current list on a transient read failure */ } };
  const refreshSuppressions = async () => { try { setSuppressions(await api.adminMailingSuppressions(token, 100)); } catch { /* keep the current list on a transient read failure */ } };

  const draftWithAi = async () => {
    if (!instruction.trim()) { setError("Tell the AI what the email should say."); return; }
    const result = await run("draft", () => api.adminMailingDraft(token, { instruction, audience }));
    if (result) setCompose((current) => ({ ...current, subject: result.subject, body_html: result.body_html }));
  };

  const editBodyWithAi = async (hint) => {
    const direction = (hint || bodyAiInstruction).trim();
    if (!direction) { setError("Tell the AI how to change the body."); return; }
    if (!compose.body_html.trim()) { setError("Write the body first, then ask AI to improve it."); return; }
    setBodyAiBusy(true);
    setError("");
    try {
      const result = await api.adminMailingDraft(token, {
        instruction: `Edit only the email body. Keep the subject exactly as: "${compose.subject}". Keep the same meaning, existing links, calls to action and merge tokens exactly as written. ${direction}. Return the full email with that same subject. Current body HTML:\n${compose.body_html}`,
        audience,
      });
      setCompose((current) => ({ ...current, body_html: result.body_html }));
      notify("Body updated with AI - review before sending");
    } catch (requestError) {
      setError(requestError.message || "Could not edit the body with AI");
    } finally {
      setBodyAiBusy(false);
    }
  };

  const saveTemplate = async () => {
    if (!compose.subject.trim() || !compose.body_html.trim()) { setError("Subject and body are required to save a template."); return; }
    const body = { name: compose.name.trim() || compose.subject.trim().slice(0, 60), subject: compose.subject, body_html: compose.body_html };
    const saved = compose.template_id
      ? await run("template", () => api.adminUpdateMailingTemplate(token, compose.template_id, body), "Template updated")
      : await run("template", () => api.adminCreateMailingTemplate(token, body), "Template saved");
    if (saved) { setCompose((current) => ({ ...current, template_id: saved.id, name: saved.name })); await refreshTemplates(); }
  };

  const deleteTemplate = async (id) => {
    const done = await run("template", () => api.adminDeleteMailingTemplate(token, id), "Template deleted");
    if (done !== null) { setCompose((current) => (current.template_id === id ? { ...current, template_id: null, name: "" } : current)); await refreshTemplates(); }
  };

  const sendMailing = async (testEmail) => {
    if (!compose.subject.trim() || !compose.body_html.trim()) { setError("Subject and body are required."); return; }
    const body = { subject: compose.subject, body_html: compose.body_html, audience, limit: 200 };
    if (compose.template_id) body.template_id = compose.template_id;
    if (compose.sender_email) body.sender_email = compose.sender_email;
    if (compose.reply_to.trim()) body.reply_to = compose.reply_to.trim();
    if (audience.startsWith("contact:")) body.require_consent = Boolean(requireConsent);
    if (minAgeHours !== "") body.min_age_hours = Number(minAgeHours);
    if (maxAgeDays !== "") body.max_age_days = Number(maxAgeDays);
    if (testEmail) body.test_email = testEmail;
    if (scheduleAt && !testEmail) body.scheduled_at = new Date(scheduleAt).toISOString();
    if (scheduleAt && !testEmail && customWindow) {
      body.send_window = {
        start_hour: Number(windowStart),
        end_hour: Number(windowEnd),
        weekdays_only: windowWeekdays,
        timezone: windowTimezone.trim() || "Asia/Phnom_Penh",
      };
    }
    const result = await run("send", () => api.adminSendMailing(token, body));
    if (result) {
      if (testEmail) notify(`Test email ${result.sent ? "sent" : "failed"}`);
      else if (result.scheduled) notify(`Scheduled for ${new Date(result.scheduled_at).toLocaleString()}`);
      else if (result.queued) notify(`Queued ${result.queued} email${result.queued === 1 ? "" : "s"} - sending now`);
      else notify("Nothing to send for this segment");
      if (result.scheduled) setScheduleAt("");
      setLogCampaign(null);
      await loadCampaigns(1);
      await loadAudience();
    }
  };

  const processQueue = async () => {
    const result = await run("queue", () => api.adminRunMailingQueue(token));
    if (result) {
      notify(`Queue: ${result.sent} sent, ${result.retried} retrying, ${result.failed} failed, ${result.remaining} remaining`);
      await refreshSends();
    }
  };

  const removeSuppression = async (id) => {
    const done = await run("suppress", () => api.adminDeleteMailingSuppression(token, id), "Address can be mailed again");
    if (done !== null) await refreshSuppressions();
  };

  const updateStep = (index, patch) => {
    setDrip((current) => ({ ...current, steps: current.steps.map((step, position) => (position === index ? { ...step, ...patch } : step)) }));
  };
  const updateWindow = (patch) => {
    setDrip((current) => ({ ...current, send_window: { ...(current.send_window || {}), ...patch } }));
  };
  const addStep = () => {
    setDrip((current) => ({
      ...current,
      steps: [
        ...(current.steps || []),
        { id: `step-${Date.now().toString(36)}`, day_offset: (current.steps?.length || 0) * 2 + 1, audience: "no_workspace", enabled: false, subject: "", body_html: "<p>Hi {{name}},</p>" },
      ],
    }));
  };
  const removeStep = (index) => {
    setDrip((current) => ({ ...current, steps: current.steps.filter((_, position) => position !== index) }));
  };
  const saveDrip = async () => {
    const saved = await run(
      "drip",
      () =>
        api.adminUpdateMailingDrip(token, {
          max_age_days: Number(drip.max_age_days) || 30,
          verified_only: Boolean(drip.verified_only),
          require_consent: Boolean(drip.require_consent),
          max_per_run: Number(drip.max_per_run) || 200,
          send_window: drip.send_window,
          steps: drip.steps,
        }),
      "Drip saved"
    );
    if (saved) setDrip(saved);
  };
  const runDripNow = async () => {
    const result = await run("drip-run", () => api.adminRunMailingDrip(token));
    if (result) {
      notify(`Drip run: ${result.sent} sent, ${result.failed} failed, ${result.skipped} skipped`);
      await refreshSends();
    }
  };

  const insertMergeToken = (token) => {
    if (htmlMode) {
      setCompose((current) => ({ ...current, body_html: `${current.body_html || ""}${token}` }));
      return;
    }
    editorApi.current?.insertToken(token);
  };

  const insertRecommendedLink = (link) => {
    const anchor = `<a href="${link.href}">${link.label}</a>`;
    if (htmlMode) {
      setCompose((current) => ({ ...current, body_html: `${current.body_html || ""}${anchor}` }));
      return;
    }
    editorApi.current?.insertHtml(anchor);
  };

  const sampleForToken = (raw) => {
    const key = raw.replace(/[{}\s]/g, "").toLowerCase();
    const match = (mergeTokens || []).find((item) => item.token.replace(/[{}\s]/g, "").toLowerCase() === key);
    return match ? match.sample : raw;
  };
  const renderPreview = (html) => (html || "").replace(/\{\{[^}]*\}\}/g, sampleForToken);

  const preflight = useMemo(() => {
    const subject = (compose.subject || "").trim();
    const html = compose.body_html || "";
    const text = htmlToPlainText(html);
    const known = new Set((mergeTokens || []).map((item) => item.token.replace(/[{}\s]/g, "").toLowerCase()));
    const found = `${subject} ${html}`.match(/\{\{[^}]*\}\}/g) || [];
    const unknown = [...new Set(found.filter((raw) => !known.has(raw.replace(/[{}\s]/g, "").toLowerCase())))];
    const linkCount = (html.match(/<a\b[^>]*href=/gi) || []).length;
    const images = html.match(/<img\b[^>]*>/gi) || [];
    const missingAlt = images.filter((tag) => !/alt\s*=\s*["'][^"']+["']/i.test(tag)).length;
    const words = text.split(/\s+/).filter(Boolean).length;

    const checks = [];
    if (!subject) checks.push({ level: "error", text: "Add a subject line." });
    else if (subject.length > 70) checks.push({ level: "warn", text: `Subject is ${subject.length} characters - inboxes usually truncate around 60-70.` });
    if (!text.trim()) checks.push({ level: "error", text: "The email body is empty." });
    if (unknown.length) checks.push({ level: "warn", text: `Unknown placeholder${unknown.length === 1 ? "" : "s"}: ${unknown.join(", ")}. They are sent literally.` });
    if (!linkCount) checks.push({ level: "warn", text: "No link in the email, so there is no clear next step." });
    if (missingAlt) checks.push({ level: "warn", text: `${missingAlt} image${missingAlt === 1 ? "" : "s"} missing alt text.` });
    if (words > 0 && words < 20) checks.push({ level: "warn", text: "Very short - consider adding one concrete next step." });
    if (checks.length === 0) checks.push({ level: "ok", text: "Looks good - ready to send." });

    return { checks, words, linkCount, readSeconds: Math.max(5, Math.round((words / 200) * 60)) };
  }, [compose.subject, compose.body_html, mergeTokens]);

  const segmentOptions = (preview.segments || []).map((segment) => ({ value: segment.code, label: `${segment.label} (${segment.count})` }));
  const contactSegment = (preview.segments || []).find((segment) => segment.code === "contact:all");
  const selectedSegment = (preview.segments || []).find((segment) => segment.code === audience);
  const contactSegmentInfo = audience.startsWith("contact:") ? selectedSegment : null;
  const templateOptions = [{ value: "", label: "New draft" }, ...templates.map((template) => ({ value: template.id, label: template.name }))];
  const audienceCount = (preview.segments || []).find((segment) => segment.code === audience)?.count ?? 0;
  const recipients = preview.recipients || [];
  // The catalog already arrives in display order, so grouping preserves the
  // sequence the backend chose instead of re-sorting by name.
  const catalogGroups = useMemo(() => {
    const groups = [];
    for (const item of catalog) {
      const last = groups[groups.length - 1];
      if (last && last.category === item.category) last.items.push(item);
      else groups.push({ category: item.category, items: [item] });
    }
    return groups;
  }, [catalog]);
  const openCatalogPreview = async (entry) => {
    setCatalogBusy(entry.key);
    setError("");
    try {
      setCatalogPreview(await api.adminMailingEmailPreview(token, entry.key));
    } catch (requestError) {
      setError(requestError.message || "Could not load the email preview");
    } finally {
      setCatalogBusy("");
    }
  };
  const TABS = [["compose", "Compose"], ["templates", `Templates & emails (${templates.length + catalog.length})`], ["drip", "Automated drip"], ["campaigns", "Campaigns"], ["log", "Delivery log"], ["suppressed", `Unsubscribed (${suppressions.length})`]];

  return (
    <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
      <AdminPageHeader
        title="Mailing"
        description="Reach merchants who signed up but have not started selling."
        actions={<>
          <Button variant="outline" size="sm" onClick={() => onNavigate?.("contacts")}><UserRound size={15} /> Contacts</Button>
          <Button variant="outline" size="sm" onClick={() => onNavigate?.("settings")}><Settings2 size={15} /> Settings</Button>
        </>}
      />

      {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}

      <div className="mt-6 flex flex-wrap gap-2">
        {TABS.map(([id, label]) => (
          <button key={id} type="button" onClick={() => setTab(id)} className={`h-9 rounded-lg px-3.5 text-xs font-semibold transition ${tab === id ? "bg-[#6957f5] text-white" : "bg-white text-[#5b5c66] hover:bg-[#f2f2f6]"}`}>{label}</button>
        ))}
      </div>

      {tab === "compose" && (
        <div className="mt-5 grid gap-5 lg:grid-cols-[1.45fr_.95fr]">
          <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
            <div className="flex flex-wrap items-center gap-2">
              <div className="min-w-[200px] flex-1">
                <Dropdown value={compose.template_id || ""} onChange={(value) => { const template = templates.find((item) => item.id === value); setCompose((current) => (value && template ? { ...current, template_id: value, name: template.name, subject: template.subject, body_html: template.body_html } : { ...current, template_id: null })); }} options={templateOptions} placeholder="Start a new draft" />
              </div>
              <input value={compose.name} onChange={(event) => setCompose({ ...compose, name: event.target.value })} placeholder="Template name (optional)" className="h-11 min-w-[180px] flex-1 rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
              <Button variant="outline" size="sm" disabled={busy === "template"} onClick={saveTemplate}><Plus size={14} /> Save</Button>
              {compose.template_id && <Button variant="danger" size="sm" disabled={busy === "template"} onClick={() => deleteTemplate(compose.template_id)}><Trash2 size={14} /></Button>}
            </div>

            <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px] text-[#92939d]">
              <span className={`inline-flex items-center gap-1 ${draftSavedAt ? "text-[#4f8b32]" : ""}`}>
                <CheckCircle2 size={11} />
                {draftSavedAt ? `Draft saved ${draftSavedAt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "Draft saves automatically"}
              </span>
              <span className="text-[#c0c1c9]">·</span>
              <span>Switching pages will not lose it.</span>
              {(compose.subject.trim() || compose.body_html.trim() || compose.template_id) && (
                <button type="button" onClick={discardDraft} className="ml-auto font-semibold text-[#c2564b] hover:underline">Discard draft</button>
              )}
            </div>

            <label className="mt-4 block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Subject</span>
              <input value={compose.subject} onChange={(event) => setCompose({ ...compose, subject: event.target.value })} placeholder="e.g. Your Chmaba store is ready when you are" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
            </label>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Send as</span>
                <Dropdown
                  value={compose.sender_email}
                  onChange={(value) => {
                    const identity = senderIdentities.find((item) => item.address === value);
                    setCompose((current) => ({ ...current, sender_email: value, reply_to: identity?.reply_to || value }));
                  }}
                  options={senderIdentities.map((item) => ({ value: item.address, label: item.name ? `${item.name} <${item.address}>` : item.address }))}
                  placeholder={senderIdentities.length ? "Choose a sender" : "Configure a sender in Settings"}
                />
                <span className="mt-1.5 block text-[10px] text-[#92939d]">Manage addresses under Settings → Email sending.</span>
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Replies go to</span>
                <input value={compose.reply_to} onChange={(event) => setCompose((current) => ({ ...current, reply_to: event.target.value }))} placeholder="support@chmaba.com" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                <span className="mt-1.5 block text-[10px] text-[#92939d]">Replies land in this inbox, not inside Chmaba.</span>
              </label>
            </div>

            <div className="mt-4 rounded-xl border border-[#e6e2ff] bg-[#f7f5ff] p-3">
              <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wide text-[#6555df]"><Sparkles size={13} /> Draft with AI</div>
              <textarea value={instruction} onChange={(event) => setInstruction(event.target.value)} rows={2} placeholder="e.g. Warm reminder to finish setup, mention the free plan and one-click help" className="mt-2 w-full resize-y rounded-lg border border-[#ded9f7] bg-white px-3 py-2 text-xs outline-none focus:border-[#887bf3]" />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <Button size="sm" disabled={busy === "draft"} onClick={draftWithAi}>{busy === "draft" ? "Drafting..." : "Draft email"}</Button>
                <span className="text-[11px] text-[#898a95]">Fills the subject and body below - review before sending.</span>
              </div>
            </div>

            <div className="mt-4">
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-semibold text-[#4f5059]">Body</span>
                <button type="button" onClick={() => setHtmlMode((mode) => !mode)} className="text-[11px] font-semibold text-[#6957f5] hover:underline">{htmlMode ? "Use visual editor" : "Edit HTML"}</button>
              </div>
              <div className="mb-2 rounded-xl border border-[#e6e2ff] bg-[#fbfaff] p-2.5">
                <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wide text-[#6555df]"><Sparkles size={12} /> AI body assistant</div>
                <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
                  <input
                    value={bodyAiInstruction}
                    onChange={(event) => setBodyAiInstruction(event.target.value)}
                    onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); editBodyWithAi(); } }}
                    placeholder="e.g. make this warmer and end with one clear next step"
                    className="h-9 min-w-0 flex-1 rounded-lg border border-[#ded9f7] bg-white px-2.5 text-xs outline-none focus:border-[#887bf3]"
                  />
                  <Button size="sm" disabled={bodyAiBusy || !compose.body_html.trim()} onClick={() => editBodyWithAi()}>{bodyAiBusy ? "Editing..." : "Edit body"}</Button>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {["Make it shorter", "Make it friendlier", "Add a clear next step", "Fix spelling and grammar"].map((hint) => (
                    <button key={hint} type="button" disabled={bodyAiBusy || !compose.body_html.trim()} onMouseDown={(event) => event.preventDefault()} onClick={() => editBodyWithAi(hint)} className="rounded-lg border border-[#e4e0f7] bg-white px-2 py-1 text-[10px] font-semibold text-[#6555df] transition hover:border-[#bdb9ee] disabled:opacity-50">{hint}</button>
                  ))}
                </div>
              </div>
              <div className="mb-2 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-[#898a95]">Insert:</span>
                {(mergeTokens || []).map((item) => (
                  <button key={item.token} type="button" title={`${item.label} - e.g. ${item.sample}`} onMouseDown={(event) => event.preventDefault()} onClick={() => insertMergeToken(item.token)} className="rounded-lg border border-[#e4e4eb] bg-white px-2 py-1 text-[11px] font-semibold text-[#5b5c66] transition hover:border-[#887bf3] hover:text-[#4a3bd8]">{item.label}</button>
                ))}
                <span className="text-[11px] text-[#92939d]">Filled in for each recipient when you send.</span>
              </div>
              {htmlMode ? (
                <textarea value={compose.body_html} onChange={(event) => setCompose({ ...compose, body_html: event.target.value })} rows={12} placeholder="<p>Hi {{name}},</p>" className="w-full resize-y rounded-xl border border-[#dfdfe8] bg-white px-3.5 py-2.5 font-mono text-xs outline-none focus:border-[#887bf3]" />
              ) : (
                <RichTextEditor value={compose.body_html} onChange={(html) => setCompose((current) => ({ ...current, body_html: html }))} apiRef={editorApi} onUploadImage={(file) => run("image", () => api.adminUploadMailingImage(token, file), "Image added")} />
              )}
            </div>

            <div className="mt-3 rounded-xl border border-[#eef0f4] bg-[#fafbfc] p-2.5">
              <div className="flex flex-wrap items-baseline justify-between gap-1">
                <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Recommended links</p>
                <span className="text-[10px] text-[#92939d]">Click to insert at the cursor. Workspace links are personalized per recipient.</span>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {MAILING_RECOMMENDED_LINKS.map((link) => (
                  <button key={link.label} type="button" title={link.note} onMouseDown={(event) => event.preventDefault()} onClick={() => insertRecommendedLink(link)} className="inline-flex items-center gap-1 rounded-lg border border-[#dcd8f4] bg-white px-2 py-1 text-[11px] font-semibold text-[#5b4be3] transition hover:border-[#bdb9ee] hover:bg-[#f7f5ff]">
                    <Plus size={11} />
                    {link.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-4">
              <div className="flex items-center justify-between">
                <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Preview</p>
                <div className="inline-flex rounded-lg border border-[#e4e4eb] bg-[#f5f5f8] p-0.5">
                  {[["html", "Inbox"], ["text", "Plain text"]].map(([id, label]) => (
                    <button key={id} type="button" onClick={() => setPreviewMode(id)} className={`rounded-md px-2.5 py-1 text-[11px] font-semibold transition ${previewMode === id ? "bg-white text-[#202128] shadow-sm" : "text-[#747580]"}`}>{label}</button>
                  ))}
                </div>
              </div>
              <p className="mt-0.5 text-[11px] text-[#898a95]">Sample values shown for tokens; each recipient sees their own. Same styles as the editor; email clients may adjust fonts.</p>
              {previewMode === "html" ? (
                <div className="rich-text app-scrollbar mt-2 min-h-[160px] max-h-[320px] overflow-auto rounded-xl border border-[#e9e9ef] bg-white px-3 py-2 text-xs leading-5 text-[#303139]" dangerouslySetInnerHTML={{ __html: renderPreview(compose.body_html) || "<p style=\"color:#92939d\">Nothing to preview yet.</p>" }} />
              ) : (
                <pre className="mt-2 max-h-[320px] overflow-auto whitespace-pre-wrap rounded-xl border border-[#e9e9ef] bg-white px-3 py-2 font-sans text-xs leading-5 text-[#303139]">{htmlToPlainText(renderPreview(compose.body_html)) || "Nothing to preview yet."}</pre>
              )}
            </div>
          </div>

          <div className="space-y-4">
            <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
              <div className="flex items-center justify-between">
                <p className="text-sm font-extrabold">Audience</p>
                <IconButton label="Refresh audience" onClick={loadAudience}><RefreshCw size={15} /></IconButton>
              </div>
              <label className="mt-3 block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Segment</span>
                <Dropdown value={audience} onChange={setAudience} options={segmentOptions} placeholder="Choose a segment" />
              </label>
              <div className={`mt-3 grid grid-cols-2 gap-3 ${audience.startsWith("contact:") ? "hidden" : ""}`}>
                <label className="block">
                  <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Min age (hours)</span>
                  <input type="number" min="0" value={minAgeHours} onChange={(event) => setMinAgeHours(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                </label>
                <label className="block">
                  <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Max age (days)</span>
                  <input type="number" min="0" value={maxAgeDays} onChange={(event) => setMaxAgeDays(event.target.value)} placeholder="Any" className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                </label>
              </div>
              <p className="mt-3 text-xs text-[#4f5059]"><strong>{audienceCount}</strong> matching {audience.startsWith("contact:") ? "contact" : "account"}{audienceCount === 1 ? "" : "s"}</p>
              {contactSegmentInfo && (
                <>
                  <p className="mt-1 text-[11px] text-[#92939d]">
                    {Math.max(0, contactSegmentInfo.count - (contactSegmentInfo.suppressed || 0))} mailable · {contactSegmentInfo.suppressed || 0} unsubscribed · {contactSegmentInfo.no_consent || 0} no consent · {contactSegmentInfo.registered || 0} customer{(contactSegmentInfo.registered || 0) === 1 ? "" : "s"}
                  </p>
                  {(contactSegmentInfo.no_consent || 0) > 0 && (
                    <p className="mt-2 rounded-lg border border-[#ffe6a8] bg-[#fffaf0] px-2.5 py-1.5 text-[11px] leading-4 text-[#ad7d1c]">
                      {contactSegmentInfo.no_consent} contact{contactSegmentInfo.no_consent === 1 ? "" : "s"} {contactSegmentInfo.no_consent === 1 ? "has" : "have"} no consent on file. Only send if you can show they opted in.
                    </p>
                  )}
                  <label className="mt-2 flex items-center gap-2 text-[11px] font-semibold text-[#4f5059]">
                    <input type="checkbox" checked={requireConsent} onChange={(event) => setRequireConsent(event.target.checked)} />
                    Skip contacts with no consent on file
                  </label>
                </>
              )}
              <p className="mt-1 text-[11px] text-[#92939d]">{contactSegment?.count ?? 0} imported contact{(contactSegment?.count ?? 0) === 1 ? "" : "s"} on the mailing list · <button type="button" onClick={() => onNavigate?.("contacts")} className="font-semibold text-[#6957f5] hover:underline">Manage contacts</button></p>
              <div className="mt-2 max-h-[150px] space-y-1 overflow-auto">
                {recipients.slice(0, 40).map((recipient) => (
                  <div key={recipient.id} className="flex items-center justify-between gap-2 rounded-lg bg-[#fafafd] px-2.5 py-1.5 text-[11px]">
                    <span className="truncate text-[#4f5059]">{recipient.email}</span>
                    {recipient.kind === "contact"
                      ? <Badge tone="blue">{recipient.category_name || "contact"}</Badge>
                      : !recipient.is_email_verified && <Badge tone="yellow">unverified</Badge>}
                  </div>
                ))}
                {recipients.length === 0 && <p className="py-4 text-center text-[11px] text-[#999aa4]">No accounts match this segment.</p>}
              </div>
            </div>

            <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
              <p className="text-sm font-extrabold">Checks</p>
              <p className="mt-1 text-xs text-[#898a95]">A quick sanity pass before you send.</p>
              <ul className="mt-3 space-y-1.5">
                {preflight.checks.map((check) => (
                  <li key={check.text} className="flex items-start gap-2 text-xs">
                    <span className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${check.level === "ok" ? "bg-[#77bb4b]" : check.level === "error" ? "bg-[#dc6b60]" : "bg-[#dca93c]"}`} />
                    <span className="text-[#4f5059]">{check.text}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-[11px] text-[#92939d]">{preflight.words} words · ~{preflight.readSeconds}s read · {preflight.linkCount} link{preflight.linkCount === 1 ? "" : "s"}</p>
            </div>

            <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
              <p className="text-sm font-extrabold">Send</p>
              <p className="mt-1 text-xs text-[#898a95]">Test to yourself first, then send to the segment. Unsubscribed addresses are always skipped.</p>
              {compose.sender_email && <p className="mt-2 rounded-lg bg-[#fafafd] px-2.5 py-1.5 text-[11px] text-[#4f5059]">Sending as <strong>{compose.sender_email}</strong>{compose.reply_to.trim() ? ` · replies to ${compose.reply_to.trim()}` : ""}</p>}
              {!canSend && <p className="mt-3 rounded-xl border border-[#ffe6a8] bg-[#fffaf0] px-3 py-2 text-[11px] text-[#ad7d1c]">Sending is limited to super admins.</p>}
              <label className="mt-3 block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Schedule for (optional)</span>
                <input type="datetime-local" value={scheduleAt} onChange={(event) => setScheduleAt(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                <span className="mt-1 block text-[10px] text-[#92939d]">Leave empty to send now. Scheduled sends wait for the send window — the drip window unless you set one below.</span>
              </label>
              {scheduleAt && (
                <div className="mt-2 rounded-xl border border-[#f0f0f3] bg-[#fafafd] p-3">
                  <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
                    <input type="checkbox" checked={customWindow} onChange={(event) => setCustomWindow(event.target.checked)} />
                    Use a custom send window for this campaign
                  </label>
                  {customWindow && (
                    <div className="mt-2 grid gap-2 sm:grid-cols-2">
                      <label className="block">
                        <span className="mb-1 block text-[10px] font-semibold text-[#4f5059]">Start hour</span>
                        <input type="number" min="0" max="23" value={windowStart} onChange={(event) => setWindowStart(event.target.value)} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2.5 text-xs outline-none focus:border-[#887bf3]" />
                      </label>
                      <label className="block">
                        <span className="mb-1 block text-[10px] font-semibold text-[#4f5059]">End hour</span>
                        <input type="number" min="1" max="24" value={windowEnd} onChange={(event) => setWindowEnd(event.target.value)} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2.5 text-xs outline-none focus:border-[#887bf3]" />
                      </label>
                      <label className="block sm:col-span-2">
                        <span className="mb-1 block text-[10px] font-semibold text-[#4f5059]">Timezone</span>
                        <input value={windowTimezone} onChange={(event) => setWindowTimezone(event.target.value)} className="h-9 w-full rounded-lg border border-[#dfdfe8] bg-white px-2.5 text-xs outline-none focus:border-[#887bf3]" />
                      </label>
                      <label className="flex items-center gap-2 text-[11px] font-semibold text-[#4f5059] sm:col-span-2">
                        <input type="checkbox" checked={windowWeekdays} onChange={(event) => setWindowWeekdays(event.target.checked)} />
                        Weekdays only
                      </label>
                    </div>
                  )}
                </div>
              )}
              <div className="mt-4 flex flex-col gap-2">
                <Button variant="outline" size="sm" disabled={busy === "send" || !canSend} onClick={() => sendMailing(user?.email)}>Send test to myself</Button>
                <Button disabled={busy === "send" || !canSend || audienceCount === 0} onClick={() => sendMailing(null)}>
                  {scheduleAt ? <><Clock3 size={15} /> Schedule for {audienceCount} account{audienceCount === 1 ? "" : "s"}</> : <><Mail size={15} /> Send to {audienceCount} account{audienceCount === 1 ? "" : "s"}</>}
                </Button>
                <Button variant="ghost" size="sm" disabled={busy === "queue" || !canSend} onClick={processQueue}>{busy === "queue" ? "Processing..." : "Process queue now"}</Button>
              </div>
              <p className="mt-3 text-[11px] leading-4 text-[#92939d]">Sends are queued (up to 200 per action) and go out within a minute; failures retry with backoff.</p>
            </div>
          </div>
        </div>
      )}

      {tab === "templates" && (
        <div className="mt-5 space-y-5">
          <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
            <div className="flex items-center justify-between">
              <p className="text-sm font-extrabold">Saved templates</p>
              <Button variant="outline" size="sm" onClick={() => { setCompose({ subject: "", body_html: "", template_id: null, name: "" }); setTab("compose"); }}><Plus size={14} /> New draft</Button>
            </div>
            <div className="mt-4 space-y-2">
              {templates.map((template) => (
                <div key={template.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-4 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-bold text-[#3d3e47]">{template.name}</p>
                    <p className="truncate text-[11px] text-[#898a95]">{template.subject}</p>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="outline" size="xs" onClick={() => { setCompose({ subject: template.subject, body_html: template.body_html, template_id: template.id, name: template.name }); setTab("compose"); }}>Load</Button>
                    <Button variant="danger" size="xs" disabled={busy === "template"} onClick={() => deleteTemplate(template.id)}><Trash2 size={13} /></Button>
                  </div>
                </div>
              ))}
              {templates.length === 0 && <p className="py-10 text-center text-xs text-[#999aa4]">No templates saved yet.</p>}
            </div>
          </div>

          <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-extrabold">All emails Chmaba sends</p>
                <p className="mt-1 max-w-[760px] text-xs text-[#898a95]">The complete inventory, including account, sales, billing and support mail that is built from live records. These are not editable campaigns - open a preview to see how each one looks.</p>
              </div>
              <span className="text-[11px] text-[#898a95]"><strong className="text-[#202128]">{catalog.length}</strong> message{catalog.length === 1 ? "" : "s"}</span>
            </div>
            <div className="mt-4 space-y-4">
              {catalogGroups.map((group) => (
                <div key={group.category}>
                  <div className="mb-2 flex items-center gap-2">
                    <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">{group.category}</p>
                    <span className="rounded-full bg-[#f1f1f5] px-1.5 py-0.5 text-[10px] font-semibold text-[#747580]">{group.items.length}</span>
                  </div>
                  <div className="divide-y divide-[#f2f2f5] rounded-xl border border-[#f0f0f3]">
                    {group.items.map((item) => (
                      <div key={item.key} className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <p className="text-xs font-bold text-[#3d3e47]">{item.name}</p>
                            <Badge tone={item.delivery === "Instant" ? "green" : item.delivery === "Scheduled" ? "blue" : "neutral"}>{item.delivery}</Badge>
                            <span className="text-[10px] font-semibold text-[#a1a2ab]">{item.audience}</span>
                          </div>
                          <p className="mt-0.5 truncate text-[11px] text-[#5b5c66]">{item.subject}</p>
                          <p className="mt-0.5 text-[11px] leading-4 text-[#92939d]">{item.trigger}</p>
                        </div>
                        <Button variant="outline" size="xs" disabled={catalogBusy === item.key} onClick={() => openCatalogPreview(item)}>{catalogBusy === item.key ? "Loading..." : "Preview"}</Button>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
              {catalog.length === 0 && <p className="py-10 text-center text-xs text-[#999aa4]">No emails to list.</p>}
            </div>
          </div>
        </div>
      )}

      {tab === "drip" && drip && (
        <div className="mt-5 space-y-4">
          <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-extrabold">Automated drip</p>
                <p className="mt-1 text-xs text-[#898a95]">Follow-ups sent automatically to stalled signups and imported contacts. Each person receives each step at most once.</p>
              </div>
              <div className="flex items-center gap-2">
                {!canSend && <span className="text-[11px] text-[#ad7d1c]">Super admin only</span>}
                <Button variant="outline" size="sm" disabled={busy === "drip-run" || !canSend} onClick={runDripNow}>{busy === "drip-run" ? "Running..." : "Run now"}</Button>
                <Button size="sm" disabled={busy === "drip" || !canSend} onClick={saveDrip}>Save changes</Button>
              </div>
            </div>
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Target signups from the last (days)</span>
                <input type="number" min="1" max="365" value={drip.max_age_days} onChange={(event) => setDrip({ ...drip, max_age_days: Number(event.target.value) })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Send between (hour)</span>
                <div className="flex items-center gap-2">
                  <input type="number" min="0" max="23" value={drip.send_window?.start_hour ?? 8} onChange={(event) => updateWindow({ start_hour: Number(event.target.value) })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                  <span className="text-xs text-[#898a95]">to</span>
                  <input type="number" min="1" max="24" value={drip.send_window?.end_hour ?? 20} onChange={(event) => updateWindow({ end_hour: Number(event.target.value) })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
                </div>
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Max sent per run</span>
                <input type="number" min="1" max="500" value={drip.max_per_run ?? 200} onChange={(event) => setDrip({ ...drip, max_per_run: Number(event.target.value) })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
              </label>
              <label className="block">
                <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Timezone</span>
                <input value={drip.send_window?.timezone || ""} onChange={(event) => updateWindow({ timezone: event.target.value })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-5">
              <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
                <input type="checkbox" checked={Boolean(drip.send_window?.weekdays_only)} onChange={(event) => updateWindow({ weekdays_only: event.target.checked })} />
                Weekdays only
              </label>
              <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
                <input type="checkbox" checked={Boolean(drip.verified_only)} onChange={(event) => setDrip({ ...drip, verified_only: event.target.checked })} />
                Confirmed emails only
              </label>
              <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
                <input type="checkbox" checked={Boolean(drip.require_consent)} onChange={(event) => setDrip({ ...drip, require_consent: event.target.checked })} />
                Contacts need consent on file
              </label>
            </div>
            <p className="mt-2 text-[11px] text-[#92939d]">Schedule it with cron: <code className="rounded bg-[#f5f5f8] px-1.5 py-0.5">python chmabapos_api/scripts/run_mailing_drip.py</code> - outside the window it does nothing. <strong>Run now</strong> ignores the window.</p>
          </div>

          {(drip.steps || []).map((step, index) => (
            <div key={step.id} className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
              <div className="flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-2 text-xs font-semibold text-[#4f5059]">
                  <input type="checkbox" checked={step.enabled} onChange={(event) => updateStep(index, { enabled: event.target.checked })} />
                  Enabled
                </label>
                <label className="flex items-center gap-2 text-xs text-[#4f5059]">
                  Send after
                  <input type="number" min="0" max="365" value={step.day_offset} onChange={(event) => updateStep(index, { day_offset: Number(event.target.value) })} className="h-9 w-20 rounded-lg border border-[#dfdfe8] bg-white px-2 text-xs outline-none focus:border-[#887bf3]" />
                  days
                </label>
                <div className="min-w-[220px] flex-1">
                  <Dropdown value={step.audience} onChange={(value) => updateStep(index, { audience: value })} options={segmentOptions} placeholder="Segment" />
                </div>
                <Button variant="danger" size="sm" onClick={() => removeStep(index)}><Trash2 size={13} /></Button>
              </div>
              <input value={step.subject} onChange={(event) => updateStep(index, { subject: event.target.value })} placeholder="Subject" className="mt-3 h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-[#898a95]">Insert:</span>
                {(mergeTokens || []).map((item) => (
                  <button key={item.token} type="button" title={item.label} onMouseDown={(event) => event.preventDefault()} onClick={() => dripEditors.current[step.id]?.current?.insertToken(item.token)} className="rounded-lg border border-[#e4e4eb] bg-white px-2 py-1 text-[11px] font-semibold text-[#5b5c66] transition hover:border-[#887bf3] hover:text-[#4a3bd8]">{item.label}</button>
                ))}
              </div>
              <div className="mt-2">
                <RichTextEditor value={step.body_html} onChange={(html) => updateStep(index, { body_html: html })} apiRef={dripEditors.current[step.id] || (dripEditors.current[step.id] = { current: null })} />
              </div>
            </div>
          ))}

          <Button variant="outline" size="sm" onClick={addStep}><Plus size={14} /> Add step</Button>
        </div>
      )}

      {tab === "campaigns" && (
        <div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#eeeef2] px-4 py-3">
            <div>
              <p className="text-sm font-extrabold">Campaigns</p>
              <p className="mt-0.5 text-[11px] text-[#898a95]">Each manual send, grouped with its delivery results.</p>
            </div>
            <div className="flex items-center gap-2">
              {compareSelection.length === 2 && (
                <Button variant="outline" size="sm" onClick={() => setCompareOpen(true)}>Compare 2 campaigns</Button>
              )}
              <span className="text-[11px] text-[#898a95]">{campaignsTotal} campaign{campaignsTotal === 1 ? "" : "s"}</span>
              <IconButton label="Refresh campaigns" onClick={() => loadCampaigns(campaignsPage)}><RefreshCw size={15} /></IconButton>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1040px] text-left text-xs">
              <thead>
                <tr className="border-b border-[#eeeef2] text-[10px] uppercase tracking-[.12em] text-[#92939d]">
                  <th className="px-4 py-3">Campaign</th>
                  <th className="px-4 py-3">Audience</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Sent</th>
                  <th className="px-4 py-3">Recipients</th>
                  <th className="px-4 py-3">Delivered</th>
                  <th className="px-4 py-3">Opened</th>
                  <th className="px-4 py-3">Clicked</th>
                  <th className="px-4 py-3">Failed</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {campaigns.map((campaign) => (
                  <tr key={campaign.id} className="border-b border-[#f0f0f3] last:border-0">
                    <td className="max-w-[300px] px-4 py-3">
                      <div className="flex items-start gap-2">
                        <input
                          type="checkbox"
                          checked={compareSelection.some((item) => item.id === campaign.id)}
                          onChange={() => toggleCompare(campaign)}
                          aria-label={`Compare ${campaign.name}`}
                          title="Select up to two campaigns to compare"
                          className="mt-1 shrink-0"
                        />
                        <div className="min-w-0">
                          <p className="truncate font-bold text-[#3d3e47]">{campaign.name}</p>
                          <p className="truncate text-[10px] text-[#999aa4]">{campaign.subject}</p>
                          {campaign.from_address && <p className="truncate text-[10px] text-[#a1a2ab]">as {campaign.from_address}{campaign.reply_to ? ` · replies ${campaign.reply_to}` : ""}</p>}
                          {campaign.links?.length > 0 && (
                            <p className="mt-0.5 truncate text-[10px]">
                              <a href={campaign.links[0].url} target="_blank" rel="noreferrer" title={campaign.links.map((link) => `${link.url} (${link.clicks})`).join("\n")} className="font-semibold text-[#6957f5] hover:underline">{campaign.links[0].url}</a>
                              <span className="text-[#999aa4]"> · {campaign.links[0].clicks} click{campaign.links[0].clicks === 1 ? "" : "s"}{campaign.links.length > 1 ? ` · +${campaign.links.length - 1} more` : ""}</span>
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.audience_label || campaign.audience}</td>
                    <td className="px-4 py-3"><Badge tone={CAMPAIGN_STATUS_TONE[campaign.status] || "neutral"}>{campaign.status}</Badge></td>
                    <td className="whitespace-nowrap px-4 py-3 text-[#999aa4]">{campaign.status === "scheduled" && campaign.scheduled_at ? `Scheduled ${new Date(campaign.scheduled_at).toLocaleString()}` : new Date(campaign.created_at).toLocaleString()}</td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.recipients}</td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.delivered}</td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.opened}{campaign.open_rate != null ? ` (${Math.round(campaign.open_rate * 100)}%)` : ""}</td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.clicked}{campaign.click_rate != null ? ` (${Math.round(campaign.click_rate * 100)}%)` : ""}</td>
                    <td className="px-4 py-3 text-[#777883]">{campaign.failed + campaign.bounced + campaign.complained}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <IconButton label="Preview campaign" disabled={campaignBusy === campaign.id} onClick={() => openCampaignPreview(campaign)}><Eye size={15} /></IconButton>
                        <Button variant="outline" size="xs" disabled={campaignBusy === campaign.id} onClick={() => cloneCampaign(campaign)}>Clone</Button>
                        {campaign.status === "scheduled" ? (
                          <>
                            <Button variant="outline" size="xs" onClick={() => openCampaignEdit(campaign)}>Edit</Button>
                            <Button variant="outline" size="xs" disabled={campaignBusy === campaign.id} onClick={() => cancelCampaign(campaign)}>Cancel</Button>
                          </>
                        ) : campaign.status === "canceled" ? null : (
                          <Button variant="outline" size="xs" onClick={() => viewCampaignSends(campaign)}>Sends</Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
                {campaigns.length === 0 && <tr><td colSpan={10} className="px-4 py-8 text-center text-[#999aa4]">{campaignsLoading ? "Loading..." : "No campaigns yet. Send one from Compose."}</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#eeeef2] px-4 py-3">
            <p className="text-[11px] text-[#898a95]">
              {campaignsTotal === 0 ? "No campaigns to show." : `Showing ${(campaignsPage - 1) * MAILING_CAMPAIGNS_PAGE_SIZE + 1}–${Math.min(campaignsPage * MAILING_CAMPAIGNS_PAGE_SIZE, campaignsTotal)} of ${campaignsTotal}`}
            </p>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="xs" disabled={campaignsPage <= 1 || campaignsLoading} onClick={() => setCampaignsPage((value) => Math.max(1, value - 1))}>Previous</Button>
              <span className="text-[11px] font-semibold text-[#5b5c66]">Page {campaignsPage} of {campaignsPages}</span>
              <Button variant="outline" size="xs" disabled={campaignsPage >= campaignsPages || campaignsLoading} onClick={() => setCampaignsPage((value) => Math.min(campaignsPages, value + 1))}>Next</Button>
            </div>
          </div>
        </div>
      )}

      {tab === "log" && (
        <div className="mt-5 space-y-4">
          {logCampaign && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e6e2ff] bg-[#f7f5ff] px-3 py-2">
              <p className="text-[11px] text-[#6555df]">Showing sends for <strong>{logCampaign.name}</strong></p>
              <Button variant="ghost" size="xs" onClick={() => { setLogCampaign(null); setSendsPage(1); }}>Show all sends</Button>
            </div>
          )}
          <div className="rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-sm font-extrabold">Read and click tracking</p>
                <p className="mt-1 max-w-[720px] text-xs text-[#898a95]">Resend reports an open or a click back to Chmaba through its webhook. Tracking is off by default for every domain, so an empty column below means the provider has not reported an event yet.</p>
              </div>
              <div className="flex items-center gap-2">
                {tracking && <Badge tone={tracking.issues?.length ? "yellow" : "green"}>{tracking.issues?.length ? "Needs attention" : "Tracking on"}</Badge>}
                <Button variant="outline" size="xs" disabled={trackingBusy} onClick={checkTracking}>{trackingBusy ? "Checking..." : "Check again"}</Button>
              </div>
            </div>
            {trackingError && <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2 text-[11px] text-[#c2564b]">{trackingError}</p>}
            {tracking && (
              <>
                <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#898a95]">
                  <span><strong className="text-[#202128]">{tracking.counts?.opened ?? 0}</strong> opened</span>
                  <span><strong className="text-[#202128]">{tracking.counts?.clicked ?? 0}</strong> clicked</span>
                  <span><strong className="text-[#202128]">{tracking.counts?.delivered ?? 0}</strong> delivered</span>
                  <span>{tracking.counts?.sends ?? 0} send{(tracking.counts?.sends ?? 0) === 1 ? "" : "s"}</span>
                  <span>via {tracking.provider === "resend" ? "Resend" : "SMTP"}</span>
                  {tracking.live_check && <span className="text-[#5b8f3a]">Live Resend check</span>}
                </div>
                {tracking.issues?.length > 0 ? (
                  <ul className="mt-3 space-y-1.5">
                    {tracking.issues.map((issue) => (
                      <li key={issue} className="flex items-start gap-2 text-[11px] text-[#4f5059]">
                        <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[#dca93c]" />
                        <span>{issue}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-3 text-[11px] text-[#4f5059]">The provider is set up to report reads and clicks. Inboxes that block images never register an open, so treat that column as a signal rather than an exact count.</p>
                )}
                {tracking.detail && <p className="mt-2 text-[11px] text-[#c2564b]">{tracking.detail}</p>}
              </>
            )}
          </div>

          <div className="overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#eeeef2] px-4 py-3">
              <p className="text-sm font-extrabold">Delivery log</p>
              <div className="flex items-center gap-2">
                <span className="text-[11px] text-[#898a95]">{sendsTotal} send{sendsTotal === 1 ? "" : "s"}</span>
                <IconButton label="Refresh delivery log" onClick={() => loadSends(sendsPage)}><RefreshCw size={15} /></IconButton>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-left text-xs">
                <thead>
                  <tr className="border-b border-[#eeeef2] text-[10px] uppercase tracking-[.12em] text-[#92939d]">
                    <th className="px-4 py-3">Recipient</th>
                    <th className="px-4 py-3">Subject</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Delivered</th>
                    <th className="px-4 py-3" title="Reported by the provider's open tracking. Opens are often not reported (blocked pixels, privacy prefetch).">Read</th>
                    <th className="px-4 py-3" title="Reported by the provider's click tracking when a recipient follows a link.">Clicked</th>
                    <th className="px-4 py-3">Attempts</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3 text-right">Email</th>
                  </tr>
                </thead>
                <tbody>
                  {sends.map((row) => (
                    <tr key={row.id} className="border-b border-[#f0f0f3] last:border-0">
                      <td className="px-4 py-3 font-bold text-[#4d4e57]">{row.recipient_email}</td>
                      <td className="px-4 py-3">
                        <p>{row.subject}</p>
                        {(row.from_address || row.reply_to) && <p className="mt-0.5 text-[10px] text-[#999aa4]">{row.from_address ? `from ${row.from_address}` : ""}{row.reply_to ? `${row.from_address ? " · " : ""}replies ${row.reply_to}` : ""}</p>}
                      </td>
                      <td className="px-4 py-3" title={row.error || undefined}><Badge tone={MAILING_STATUS_TONE[row.status] || "neutral"}>{row.status}</Badge></td>
                      <td className="px-4 py-3 text-[#898a95]">{row.delivered_at ? new Date(row.delivered_at).toLocaleString() : "—"}</td>
                      <td className="px-4 py-3 text-[#898a95]">{row.opened_at ? new Date(row.opened_at).toLocaleString() : "—"}</td>
                      <td className="px-4 py-3 text-[#898a95]">
                        {row.clicked_at ? (
                          <div>
                            <span>{new Date(row.clicked_at).toLocaleString()}</span>
                            {row.clicked_url && (
                              <a href={row.clicked_url} target="_blank" rel="noreferrer" title={row.clicked_url} className="block max-w-[180px] truncate text-[10px] font-semibold text-[#6957f5] hover:underline">{row.clicked_url}</a>
                            )}
                          </div>
                        ) : "—"}
                      </td>
                      <td className="px-4 py-3 text-[#898a95]">{row.attempts ?? 0}</td>
                      <td className="px-4 py-3 text-[#898a95]">{new Date(row.created_at).toLocaleString()}</td>
                      <td className="px-4 py-3 text-right">
                        <IconButton label="View email" onClick={() => setPreviewSend(row)}><Eye size={15} /></IconButton>
                      </td>
                    </tr>
                  ))}
                  {sends.length === 0 && <tr><td colSpan={9} className="px-4 py-6 text-center text-[#999aa4]">{sendsLoading ? "Loading..." : "Nothing sent yet."}</td></tr>}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#eeeef2] px-4 py-3">
              <p className="text-[11px] text-[#898a95]">
                {sendsTotal === 0 ? "No sends to show." : `Showing ${(sendsPage - 1) * MAILING_SENDS_PAGE_SIZE + 1}–${Math.min(sendsPage * MAILING_SENDS_PAGE_SIZE, sendsTotal)} of ${sendsTotal}`}
              </p>
              <div className="flex items-center gap-2">
                <Button variant="outline" size="xs" disabled={sendsPage <= 1 || sendsLoading} onClick={() => setSendsPage((page) => Math.max(1, page - 1))}>Previous</Button>
                <span className="text-[11px] font-semibold text-[#5b5c66]">Page {sendsPage} of {sendsPages}</span>
                <Button variant="outline" size="xs" disabled={sendsPage >= sendsPages || sendsLoading} onClick={() => setSendsPage((page) => Math.min(sendsPages, page + 1))}>Next</Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "suppressed" && (
        <div className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-4 sm:p-6">
          <p className="text-sm font-extrabold">Unsubscribed addresses</p>
          <p className="mt-1 text-xs text-[#898a95]">These accounts are permanently excluded from mailings until removed.</p>
          <div className="mt-4 space-y-2">
            {suppressions.map((row) => (
              <div key={row.id} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-4 py-2.5 text-xs">
                <span className="truncate text-[#4d4e57]">{row.email}</span>
                <div className="flex items-center gap-3">
                  <span className="text-[11px] text-[#92939d]">{new Date(row.created_at).toLocaleDateString()}</span>
                  <Button variant="ghost" size="xs" disabled={busy === "suppress"} onClick={() => removeSuppression(row.id)}>Allow again</Button>
                </div>
              </div>
            ))}
            {suppressions.length === 0 && <p className="py-10 text-center text-xs text-[#999aa4]">Nobody has unsubscribed.</p>}
          </div>
        </div>
      )}

      <Modal
        open={Boolean(previewSend)}
        title={previewSend?.subject || "Email"}
        description={previewSend ? `${previewSend.recipient_email} · ${new Date(previewSend.created_at).toLocaleString()}` : undefined}
        onClose={() => setPreviewSend(null)}
        width="max-w-[720px]"
      >
        {previewSend && (
          <div className="space-y-3 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={MAILING_STATUS_TONE[previewSend.status] || "neutral"}>{previewSend.status}</Badge>
              {previewSend.source && <span className="text-[11px] font-semibold text-[#898a95]">source: {previewSend.source}</span>}
              {previewSend.provider && <span className="text-[11px] text-[#898a95]">via {previewSend.provider}</span>}
              <span className="text-[11px] text-[#898a95]">{previewSend.attempts ?? 0} attempt{previewSend.attempts === 1 ? "" : "s"}</span>
            </div>
            {previewSend.error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{previewSend.error}</p>}
            <iframe
              title="Email preview"
              srcDoc={previewSend.body_html || "<p style=\"padding:16px;color:#92939d\">Nothing to preview.</p>"}
              sandbox=""
              className="h-[420px] w-full rounded-xl border border-[#e9e9ef] bg-white"
            />
            <div className="grid gap-1.5 text-[11px] text-[#898a95] sm:grid-cols-2">
              <span>Created {new Date(previewSend.created_at).toLocaleString()}</span>
              <span>Delivered {previewSend.delivered_at ? new Date(previewSend.delivered_at).toLocaleString() : "—"}</span>
              <span>Read {previewSend.opened_at ? new Date(previewSend.opened_at).toLocaleString() : "—"}</span>
              <span>Clicked {previewSend.clicked_at ? new Date(previewSend.clicked_at).toLocaleString() : "—"}</span>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(campaignEdit)}
        title="Edit scheduled campaign"
        description="Changes apply only while the campaign is still scheduled."
        onClose={() => setCampaignEdit(null)}
        width="max-w-[680px]"
      >
        {campaignEdit && (
          <div className="space-y-4 p-5">
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Audience</span>
              <Dropdown value={campaignEdit.audience} onChange={(value) => setCampaignEdit({ ...campaignEdit, audience: value })} options={segmentOptions} placeholder="Segment" />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Subject</span>
              <input value={campaignEdit.subject} onChange={(event) => setCampaignEdit({ ...campaignEdit, subject: event.target.value })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Body HTML</span>
              <textarea rows={8} value={campaignEdit.body_html} onChange={(event) => setCampaignEdit({ ...campaignEdit, body_html: event.target.value })} className="w-full resize-y rounded-xl border border-[#dfdfe8] bg-white px-3.5 py-2.5 font-mono text-xs outline-none focus:border-[#887bf3]" />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Scheduled for</span>
              <input type="datetime-local" value={campaignEdit.scheduled_at} onChange={(event) => setCampaignEdit({ ...campaignEdit, scheduled_at: event.target.value })} className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-sm outline-none focus:border-[#887bf3]" />
            </label>
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setCampaignEdit(null)}>Cancel</Button>
              <Button size="sm" disabled={campaignSaving} onClick={saveCampaignEdit}>{campaignSaving ? "Saving..." : "Save changes"}</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={compareOpen && compareSelection.length === 2}
        title="Compare campaigns"
        description="Delivery and engagement side by side."
        onClose={() => setCompareOpen(false)}
        width="max-w-[760px]"
      >
        {compareSelection.length === 2 && (
          <div className="space-y-4">
            <div className="grid grid-cols-[88px_minmax(0,1fr)_minmax(0,1fr)] gap-x-3 text-xs sm:grid-cols-[130px_1fr_1fr] sm:gap-x-4">
              <span />
              {compareSelection.map((campaign) => (
                <div key={campaign.id} className="min-w-0">
                  <p className="truncate font-bold text-[#3d3e47]">{campaign.name}</p>
                  <p className="truncate text-[10px] text-[#999aa4]">{campaign.audience_label || campaign.audience}</p>
                </div>
              ))}
              {[
                ["Recipients", (campaign) => campaign.recipients],
                ["Delivered", (campaign) => campaign.delivered],
                ["Opened", (campaign) => `${campaign.opened}${campaign.open_rate != null ? ` · ${formatCampaignRate(campaign.open_rate)}` : ""}`],
                ["Clicked", (campaign) => `${campaign.clicked}${campaign.click_rate != null ? ` · ${formatCampaignRate(campaign.click_rate)}` : ""}`],
                ["Bounced", (campaign) => campaign.bounced],
                ["Complaints", (campaign) => campaign.complained],
                ["Failed", (campaign) => campaign.failed],
                ["Top link", (campaign) => (campaign.links?.[0] ? `${campaign.links[0].url} (${campaign.links[0].clicks})` : "—")],
                ["Top failure", (campaign) => (campaign.reasons?.[0] ? `${campaign.reasons[0].reason} (${campaign.reasons[0].count})` : "—")],
              ].map(([label, read]) => (
                <div key={label} className="contents">
                  <span className="border-t border-[#f0f0f3] py-2 text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">{label}</span>
                  {compareSelection.map((campaign) => (
                    <span key={campaign.id} className="min-w-0 break-words border-t border-[#f0f0f3] py-2 text-[#4f5059]">{read(campaign)}</span>
                  ))}
                </div>
              ))}
            </div>
            <div className="flex justify-end">
              <Button size="sm" onClick={() => setCompareOpen(false)}>Close</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(campaignPreview)}
        title={campaignPreview?.name || "Campaign"}
        description={campaignPreview ? `${campaignPreview.audience_label || campaignPreview.audience} · ${new Date(campaignPreview.created_at).toLocaleString()}` : undefined}
        onClose={() => setCampaignPreview(null)}
        width="max-w-[760px]"
      >
        {campaignPreview && (
          <div className="space-y-3 p-5">
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#898a95]">
              <span><strong className="text-[#202128]">{campaignPreview.recipients}</strong> recipients</span>
              <span><strong className="text-[#202128]">{campaignPreview.delivered}</strong> delivered</span>
              <span><strong className="text-[#202128]">{campaignPreview.opened}</strong> opened</span>
              <span><strong className="text-[#202128]">{campaignPreview.clicked}</strong> clicked</span>
              <span><strong className="text-[#202128]">{campaignPreview.failed + campaignPreview.bounced + campaignPreview.complained}</strong> failed</span>
            </div>
            {campaignPreview.links?.length > 0 && (
              <div className="rounded-xl border border-[#f0f0f3] bg-[#fafafd] p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Top clicked links</p>
                <div className="mt-2 space-y-1.5">
                  {campaignPreview.links.map((link) => (
                    <a key={link.url} href={link.url} target="_blank" rel="noreferrer" className="flex items-center justify-between gap-3 text-[11px] text-[#6957f5] hover:underline">
                      <span className="truncate">{link.url}</span>
                      <span className="shrink-0 font-semibold text-[#5b5c66]">{link.clicks} click{link.clicks === 1 ? "" : "s"}</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
            {campaignPreview.reasons?.length > 0 && (
              <div className="rounded-xl border border-[#f0f0f3] bg-[#fafafd] p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Bounces and complaints</p>
                <div className="mt-2 space-y-1.5">
                  {campaignPreview.reasons.map((reason, index) => (
                    <div key={`${reason.status}-${index}`} className="flex items-start justify-between gap-3 text-[11px]">
                      <span className="min-w-0 truncate text-[#5b5c66]" title={reason.reason}>
                        <Badge tone={MAILING_STATUS_TONE[reason.status] || "neutral"}>{reason.status}</Badge>
                        <span className="ml-1.5">{reason.reason}</span>
                      </span>
                      <span className="shrink-0 font-semibold text-[#5b5c66]">{reason.count}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            <iframe
              title="Campaign preview"
              srcDoc={campaignPreview.body_html || "<p style=\"padding:16px;color:#92939d\">Nothing to preview.</p>"}
              sandbox=""
              className="h-[420px] w-full rounded-xl border border-[#e9e9ef] bg-white"
            />
            <div className="flex justify-end">
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const campaign = campaignPreview;
                  setCampaignPreview(null);
                  viewCampaignSends(campaign);
                }}
              >
                View sends
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(catalogPreview)}
        title={catalogPreview?.subject || "Email preview"}
        description="Sample data - the live message is built from the store's own records."
        onClose={() => setCatalogPreview(null)}
        width="max-w-[720px]"
      >
        {catalogPreview && (
          <div className="space-y-3 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="violet">System email</Badge>
              <span className="text-[11px] text-[#898a95]">Subject: {catalogPreview.subject}</span>
            </div>
            <iframe
              title="System email preview"
              srcDoc={catalogPreview.html || "<p style=\"padding:16px;color:#92939d\">Nothing to preview.</p>"}
              sandbox=""
              className="h-[520px] w-full rounded-xl border border-[#e9e9ef] bg-white"
            />
            <p className="text-[11px] leading-4 text-[#92939d]">Recipient names, amounts and dates above are examples. Chmaba fills them in at send time.</p>
          </div>
        )}
      </Modal>
    </div>
  );
}

function formatCampaignRate(value) {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
}

function toDateTimeLocal(value) {
  const date = new Date(value);
  const pad = (part) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function downloadCsv(filename, content) {
  const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function AdminSearch({ token, onNavigate }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (query.trim().length < 2) { setResults(null); setLoading(false); return; }
    let active = true;
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const data = await api.adminSearch(token, query.trim());
        if (active) { setResults(data); setError(""); }
      } catch (requestError) {
        if (active) setError(requestError.message || "Search failed");
      } finally {
        if (active) setLoading(false);
      }
    }, 300);
    return () => { active = false; clearTimeout(timer); };
  }, [token, query]);
  const total = results ? results.users.length + results.companies.length + results.stores.length : 0;
  return <div className="mx-auto max-w-[900px] p-5 lg:p-8">
    <div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Search</h2><p className="mt-1 text-sm text-[#898a95]">Find any user, company or store across the platform.</p></div>
    <div className="relative mt-6">
      <Search size={18} className="absolute left-4 top-3.5 text-[#a1a2ab]" />
      <input autoFocus value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by name or email..." className="h-12 w-full rounded-xl border border-[#e3e3ea] bg-white pl-12 pr-4 text-sm outline-none focus:border-[#887bf3]" />
    </div>
    {error && <p className="mt-4 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {query.trim().length < 2 ? <p className="mt-8 text-center text-xs text-[#999aa4]">Type at least two characters.</p> : loading ? <p className="mt-8 text-center text-xs text-[#999aa4]">Searching...</p> : results && <div>
      {total === 0 && <p className="mt-8 text-center text-xs text-[#999aa4]">No matches.</p>}
      {results.users.length > 0 && <section className="mt-6"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Users</p><div className="mt-2 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">{results.users.map((user) => <button key={user.id} type="button" onClick={() => onNavigate?.("users")} className="flex w-full items-center justify-between gap-3 border-b border-[#f0f0f3] px-4 py-3 text-left last:border-0 hover:bg-[#fafafd]"><div className="min-w-0"><p className="truncate text-xs font-bold text-[#3d3e47]">{user.full_name}</p><p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{user.email}</p></div><div className="flex shrink-0 items-center gap-2">{user.platform_role && <Badge tone="violet">{user.platform_role}</Badge>}<Badge tone={user.is_active ? (user.is_email_verified ? "green" : "yellow") : "red"} dot>{user.is_active ? (user.is_email_verified ? "Active" : "Unverified") : "Suspended"}</Badge></div></button>)}</div></section>}
      {results.companies.length > 0 && <section className="mt-6"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Companies</p><div className="mt-2 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">{results.companies.map((company) => <button key={company.id} type="button" onClick={() => onNavigate?.("companies")} className="flex w-full items-center justify-between gap-3 border-b border-[#f0f0f3] px-4 py-3 text-left last:border-0 hover:bg-[#fafafd]"><div className="min-w-0"><p className="truncate text-xs font-bold text-[#3d3e47]">{company.name}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">{company.country}{company.plan_code ? ` · ${company.plan_code}` : ""}</p></div><Badge tone={company.is_active ? "green" : "red"} dot>{company.is_active ? "Active" : "Suspended"}</Badge></button>)}</div></section>}
      {results.stores.length > 0 && <section className="mt-6"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Stores</p><div className="mt-2 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">{results.stores.map((store) => <button key={store.id} type="button" onClick={() => onNavigate?.("stores")} className="flex w-full items-center justify-between gap-3 border-b border-[#f0f0f3] px-4 py-3 text-left last:border-0 hover:bg-[#fafafd]"><div className="min-w-0"><p className="truncate text-xs font-bold text-[#3d3e47]">{store.name}</p><p className="mt-0.5 truncate text-[10px] text-[#999aa4]">{store.company_name}</p></div><Badge tone={store.is_active ? "green" : "red"} dot>{store.is_active ? "Active" : "Paused"}</Badge></button>)}</div></section>}
    </div>}
  </div>;
}

function AdminSalesAnalytics({ token }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [days, setDays] = useState("30");
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.adminSalesAnalytics(token, days || undefined));
    } catch (requestError) {
      setError(requestError.message || "Could not load sales analytics");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, days]);
  const usd = (value) => money(Number(value || 0), "USD");
  const cur = (value) => money(Number(value || 0), data?.summary?.gmv_currency || "USD");
  const tile = (label, value, detail) => (
    <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5">
      <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">{label}</p>
      <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{value}</p>
      {detail && <p className="mt-1 text-[11px] text-[#92939d]">{detail}</p>}
    </div>
  );
  const rank = (rows, valueKey) => (
    <div className="space-y-2">
      {rows.length === 0 ? <p className="py-4 text-center text-xs text-[#999aa4]">No data in this window.</p> : rows.map((row, index) => (
        <div key={`${row.id || row.name || row.product_name}-${index}`} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs">
          <div className="flex min-w-0 items-center gap-2"><span className="w-4 shrink-0 text-[#b0b1ba]">{index + 1}</span><span className="min-w-0 truncate font-semibold text-[#4d4e57]">{row.name || row.product_name}</span></div>
          <span className="shrink-0 text-[#777883]">{row.orders != null ? `${row.orders} orders · ` : ""}<strong className="text-[#202128]">{cur(row[valueKey])}</strong></span>
        </div>
      ))}
    </div>
  );
  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Sales analytics</h2><p className="mt-1 text-sm text-[#898a95]">Platform-wide selling, payment mix and inventory health.</p></div>
      <select value={days} onChange={(event) => setDays(event.target.value)} className="h-10 rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs font-semibold text-[#4f5059]">{[7, 30, 90, 365].map((value) => <option key={value} value={value}>Last {value} days</option>)}</select>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data && <>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tile(`Sales (${data.window_days}d)`, cur(data.summary.gmv_window), `${data.summary.gmv_currency} · ${cur(data.summary.gmv_total)} all time`)}
        {tile(`Orders (${data.window_days}d)`, data.summary.orders_window, `${data.summary.orders_total} all time`)}
        {tile("Average order", cur(data.summary.average_order_value), "In this window")}
        {tile(`Refunds (${data.window_days}d)`, cur(data.summary.refunds_window), `${data.summary.refund_count_window} refund(s)`)}
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {tile("Inventory value", usd(data.inventory.inventory_value), `${data.inventory.active_products} active products`)}
        {tile("Low stock", data.inventory.low_stock_count, "At or below reorder point")}
        {tile("Out of stock", data.inventory.out_of_stock_count, "Zero or negative on hand")}
        {tile("Top company", data.top_companies[0]?.name || "-", data.top_companies[0] ? cur(data.top_companies[0].gmv) : "No sales yet")}
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><h3 className="text-sm font-extrabold">Top companies</h3><p className="mt-1 text-[11px] text-[#999aa4]">By sales in this window</p><div className="mt-4">{rank(data.top_companies, "gmv")}</div></section>
        <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><h3 className="text-sm font-extrabold">Top stores</h3><p className="mt-1 text-[11px] text-[#999aa4]">By sales in this window</p><div className="mt-4">{rank(data.top_stores, "gmv")}</div></section>
        <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><h3 className="text-sm font-extrabold">Top products</h3><p className="mt-1 text-[11px] text-[#999aa4]">By revenue in this window</p><div className="mt-4">{rank(data.top_products, "revenue")}</div></section>
        <section className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><h3 className="text-sm font-extrabold">Payment methods</h3><p className="mt-1 text-[11px] text-[#999aa4]">Paid orders in this window</p><div className="mt-4">{data.payment_methods.length === 0 ? <p className="py-4 text-center text-xs text-[#999aa4]">No payments in this window.</p> : data.payment_methods.map((method) => <div key={method.method} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><span className="font-semibold capitalize text-[#4d4e57]">{method.method}</span><span className="text-[#777883]">{method.orders} orders · <strong className="text-[#202128]">{cur(method.amount)}</strong></span></div>)}</div></section>
      </div>
    </>}
  </div>;
}

function AdminRetention({ token }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [weeks, setWeeks] = useState("8");
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.adminRetention(token, weeks || undefined));
    } catch (requestError) {
      setError(requestError.message || "Could not load retention");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, weeks]);
  const pct = (value) => (value == null ? "-" : `${Math.round(value * 100)}%`);
  const maxStores = data?.weekly?.length ? Math.max(...data.weekly.map((row) => row.active_stores), 1) : 1;
  return <div className="mx-auto max-w-[1200px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Retention</h2><p className="mt-1 text-sm text-[#898a95]">Weekly engagement and how quickly new workspaces activate.</p></div>
      <select value={weeks} onChange={(event) => setWeeks(event.target.value)} className="h-10 rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs font-semibold text-[#4f5059]">{[4, 8, 12, 26].map((value) => <option key={value} value={value}>Last {value} weeks</option>)}</select>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data && <>
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Active companies</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{data.active_companies}</p><p className="mt-1 text-[11px] text-[#92939d]">Ever recorded a paid sale</p></div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Repeat rate</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{pct(data.repeat_rate)}</p><p className="mt-1 text-[11px] text-[#92939d]">Sold more than once</p></div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Orders / active company</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{Number(data.average_orders_per_active_company || 0).toFixed(1)}</p><p className="mt-1 text-[11px] text-[#92939d]">All time</p></div>
      </div>
      <section className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-5">
        <h3 className="text-sm font-extrabold">Weekly engagement</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">Stores with a paid sale, active users and GMV per week</p>
        <div className="mt-4 space-y-3">
          {data.weekly.map((row) => <div key={row.week_start}>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs"><span className="font-semibold text-[#4d4e57]">Week of {new Date(row.week_start).toLocaleDateString()}</span><span className="text-[#777883]">{row.active_stores} stores · {row.active_users} users · {row.orders} orders · <strong className="text-[#202128]">{money(Number(row.gmv || 0), data.gmv_currency)}</strong></span></div>
            <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-[#f1f1f5]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${Math.max(2, Math.round((row.active_stores / maxStores) * 100))}%` }} /></div>
          </div>)}
        </div>
      </section>
      <section className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-5">
        <h3 className="text-sm font-extrabold">Signup cohorts</h3>
        <p className="mt-1 text-[11px] text-[#999aa4]">Workspaces created per week and how many sold within 28 days</p>
        <div className="mt-4 space-y-2">
          {data.cohorts.length === 0 ? <p className="py-4 text-center text-xs text-[#999aa4]">No new workspaces in this window.</p> : data.cohorts.map((cohort) => <div key={cohort.cohort_start} className="flex items-center justify-between gap-3 rounded-xl border border-[#f0f0f3] px-3 py-2 text-xs"><span className="font-semibold text-[#4d4e57]">Week of {new Date(cohort.cohort_start).toLocaleDateString()}</span><span className="text-[#777883]">{cohort.companies} workspaces · <strong className="text-[#202128]">{pct(cohort.activation_rate)}</strong> activated ({cohort.activated})</span></div>)}
        </div>
      </section>
    </>}
  </div>;
}

function AdminAttention({ token, onNavigate }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.adminAttention(token));
    } catch (requestError) {
      setError(requestError.message || "Could not load attention items");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token]);
  const actionable = data ? data.items.filter((item) => item.count > 0) : [];
  return <div className="mx-auto max-w-[1100px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div><h2 className="text-2xl font-extrabold tracking-[-.05em]">Needs attention</h2><p className="mt-1 text-sm text-[#898a95]">Accounts, payments and subscriptions that may need the platform team.</p></div>
      <Button variant="outline" size="sm" onClick={load}><RefreshCw size={15} /> Refresh</Button>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data && <>
      <p className="mt-4 text-xs text-[#898a95]">{actionable.length === 0 ? "Nothing needs attention right now." : `${actionable.length} item(s) need a look.`}</p>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {data.items.map((item) => <div key={item.kind} className={`rounded-2xl border bg-white p-5 ${item.count > 0 && item.severity === "critical" ? "border-[#f3c9c3]" : "border-[#e9e9ef]"}`}>
          <div className="flex items-start justify-between gap-3">
            <div><p className="text-sm font-extrabold">{item.label}</p><p className={`mt-2 text-2xl font-extrabold tracking-[-.04em] ${item.count > 0 && item.severity === "critical" ? "text-[#c2564b]" : "text-[#202128]"}`}>{item.count}</p></div>
            <Badge tone={item.count === 0 ? "green" : item.severity === "critical" ? "red" : "yellow"} dot>{item.count === 0 ? "Clear" : item.severity === "critical" ? "Critical" : "Check"}</Badge>
          </div>
          {item.page && item.count > 0 && <Button variant="outline" size="xs" className="mt-3" onClick={() => onNavigate?.(item.page)}>View</Button>}
        </div>)}
      </div>
    </>}
  </div>;
}

function AdminFunnel({ token }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [days, setDays] = useState("");
  const load = async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api.adminFunnel(token, days || undefined));
    } catch (requestError) {
      setError(requestError.message || "Could not load the funnel");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { load(); }, [token, days]);
  const pct = (value) => (value == null ? "-" : `${Math.round(value * 100)}%`);
  const max = data?.stages?.length ? Math.max(...data.stages.map((stage) => stage.count), 1) : 1;
  const emailWindow = data?.email?.[0]?.window_days ?? 7;
  return <div className="mx-auto max-w-[1100px] p-5 lg:p-8">
    <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
      <div>
        <h2 className="text-2xl font-extrabold tracking-[-.05em]">Activation funnel</h2>
        <p className="mt-1 text-sm text-[#898a95]">Where merchants drop off between signing up and their first sale.</p>
      </div>
      <select value={days} onChange={(event) => setDays(event.target.value)} className="h-10 rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs font-semibold text-[#4f5059]">
        <option value="">All time</option>
        {[7, 30, 90, 365].map((value) => <option key={value} value={value}>Last {value} days</option>)}
      </select>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading...</p> : data && <>
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Stalled signups</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{data.stalled_signups}</p><p className="mt-1 text-[11px] text-[#92939d]">Registered but no workspace yet</p></div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Stalled workspaces</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{data.stalled_workspaces}</p><p className="mt-1 text-[11px] text-[#92939d]">Workspace created but never sold</p></div>
        <div className="rounded-2xl border border-[#e9e9ef] bg-white p-5"><p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Median time to first sale</p><p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{data.time_to_first_sale?.median_hours == null ? "-" : (data.time_to_first_sale.median_hours < 48 ? `${data.time_to_first_sale.median_hours.toFixed(1)}h` : `${Math.round(data.time_to_first_sale.median_hours / 24)}d`)}</p><p className="mt-1 text-[11px] text-[#92939d]">Workspace created to first paid sale ({data.time_to_first_sale?.sample ?? 0} sold)</p></div>
      </div>
      <div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
        {data.stages.map((stage) => <div key={stage.key} className="border-b border-[#f0f0f3] px-4 py-4 last:border-0">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold text-[#3d3e47]">{stage.label}</span>
            <span className="text-[#777883]"><strong className="text-[#202128]">{stage.count}</strong> · {pct(stage.conversion_from_previous)} from previous · {pct(stage.conversion_from_start)} of signups</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#f1f1f5]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${Math.max(2, Math.round((stage.count / max) * 100))}%` }} /></div>
        </div>)}
      </div>
      {data.email && data.email.length > 0 && <div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
        <div className="border-b border-[#f0f0f3] px-4 py-3">
          <p className="text-xs font-extrabold text-[#3d3e47]">Automated email performance</p>
          <p className="mt-0.5 text-[11px] text-[#92939d]">How many recipients moved past that stage within {emailWindow} days of each email.</p>
        </div>
        <div className="app-scrollbar overflow-x-auto">
        <table className="w-full min-w-[620px] border-collapse text-left text-xs">
          <thead><tr className="border-b border-[#f0f0f3] text-[10px] font-bold uppercase tracking-[.08em] text-[#92939d]">
            <th className="px-4 py-2">Email</th><th className="px-4 py-2">Stage</th><th className="px-4 py-2 text-right">Sent</th><th className="px-4 py-2 text-right">Moved on ({emailWindow}d)</th><th className="px-4 py-2 text-right">Rate</th>
          </tr></thead>
          <tbody>{data.email.map((row) => <tr key={row.step_id} className="border-b border-[#f5f5f7] last:border-0">
            <td className="px-4 py-2.5"><p className="font-semibold text-[#3d3e47]">{row.subject}</p><p className="mt-0.5 text-[10px] text-[#a0a1aa]">{row.step_id}</p></td>
            <td className="px-4 py-2.5 text-[#777883]">{row.audience}</td>
            <td className="px-4 py-2.5 text-right font-bold text-[#202128]">{row.delivered}</td>
            <td className="px-4 py-2.5 text-right font-bold text-[#202128]">{row.advanced}</td>
            <td className="px-4 py-2.5 text-right font-semibold text-[#6957f5]">{row.rate == null ? "-" : `${Math.round(row.rate * 100)}%`}</td>
          </tr>)}</tbody>
        </table>
        </div>
      </div>}
    </>}
  </div>;
}

const HEALTH_CATEGORY_LABELS = { infrastructure: "Infrastructure", payments: "Payments", clients: "Client apps", delivery: "Delivery", integrations: "Integrations" };
const HEALTH_STATUS_RANK = { down: 0, degraded: 1, unknown: 2, ok: 3, skipped: 4 };
const HEALTH_SEVERITY_RANK = { critical: 0, warning: 1, info: 2 };
const HEALTH_DOT_COLORS = { green: "#77bb4b", yellow: "#dca93c", red: "#dc6b60", neutral: "#9899a4" };
// Only links that actually fix the named check. A storefront outage is not a
// settings problem, so it deliberately has no shortcut here.
const HEALTH_FIX_LINKS = {
  ai_assistant: { page: "settings", label: "Open AI settings" },
  email_outbound: { page: "settings", label: "Open mail settings" },
  khqr_links: { page: "payments", label: "Open payment links" },
};

function healthTone(status) {
  return status === "ok" ? "green" : status === "degraded" ? "yellow" : status === "down" ? "red" : "neutral";
}

// "38s", "4m", "2h 05m", "3d 4h" - a duration an operator can scan, not a
// number of seconds they have to divide.
function healthDuration(seconds) {
  const total = Math.max(0, Math.round(seconds));
  if (total < 90) return `${total}s`;
  const minutes = Math.round(total / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return minutes % 60 ? `${hours}h ${String(minutes % 60).padStart(2, "0")}m` : `${hours}h`;
  const days = Math.floor(hours / 24);
  return hours % 24 ? `${days}d ${hours % 24}h` : `${days}d`;
}

function healthAgo(value, now) {
  if (!value) return "";
  const seconds = (now - new Date(value).getTime()) / 1000;
  if (!Number.isFinite(seconds)) return "";
  if (seconds < 45) return "just now";
  if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))}m ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)}h ago`;
  return `${Math.round(seconds / 86400)}d ago`;
}

function healthTransitionKind(event) {
  if (event.status === "ok" && (event.previous_status === "down" || event.previous_status === "degraded")) return "recovered";
  if (event.status === "down") return "down";
  if (event.status === "degraded") return "degraded";
  return "other";
}

function healthFix(check) {
  const link = HEALTH_FIX_LINKS[check.name];
  if (!link) return null;
  const visible = check.status === "down" || check.status === "degraded" || (check.name === "ai_assistant" && check.status === "skipped");
  return visible ? link : null;
}

// Stages the diagnostics endpoints can explain. A repeat sale is rung up on
// the same selling routes as the first, so it opens the POS errors and dwell
// the cashier actually met.
const JOURNEY_STAGE_ROUTES = {
  account_created: ["signup", "login"],
  email_verified: ["signup", "login"],
  first_login: ["signup", "login"],
  setup_opened: ["setup.company", "setup.questions", "setup.plan"],
  setup_company: ["setup.company"],
  setup_questions: ["setup.questions"],
  setup_plan: ["setup.plan"],
  workspace_created: ["setup.company", "setup.questions", "setup.plan"],
  first_product: ["products"],
  shift_opened: ["pos", "dashboard", "orders"],
  first_sale: ["pos", "dashboard", "orders"],
  second_sale: ["pos", "dashboard", "orders"],
};

function journeyDwell(ms) {
  if (ms == null) return "-";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60000) return `${(ms / 1000).toFixed(1)} s`;
  return `${(ms / 60000).toFixed(1)} min`;
}

function journeyValue(value) {
  if (value == null) return "-";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value);
}

function JourneyWhyGroup({ title, hint, rows, render }) {
  return <section className="rounded-xl border border-[#eeeeF2] bg-[#fcfcfd] p-4">
    <h3 className="text-xs font-extrabold text-[#3d3e47]">{title}</h3>
    <p className="mt-1 text-[10px] leading-4 text-[#999aa4]">{hint}</p>
    {rows.length === 0
      ? <p className="mt-3 text-[11px] text-[#b0b1ba]">Nothing recorded in this window.</p>
      : <ul className="mt-3 space-y-1.5">{rows.map((row, index) => <li key={`${index}-${row.count}`} className="flex items-center justify-between gap-3 rounded-lg bg-white px-2.5 py-2 text-[11px]">
        <span className="min-w-0 truncate text-[#4d4e57]" title={render(row)}>{render(row)}</span>
        <span className="shrink-0 font-extrabold text-[#202128]">{row.count}</span>
      </li>)}</ul>}
  </section>;
}

function JourneyWhySurvey({ answers, total }) {
  const answered = Number(total) || 0;
  return <section className="rounded-xl border border-[#eeeeF2] bg-[#fcfcfd] p-4">
    <div className="flex items-baseline justify-between gap-3">
      <h3 className="text-xs font-extrabold text-[#3d3e47]">What&apos;s stopping them</h3>
      <span className="shrink-0 text-[10px] font-semibold text-[#999aa4]">{answered} answer{answered === 1 ? "" : "s"}</span>
    </div>
    <p className="mt-1 text-[10px] leading-4 text-[#999aa4]">Optional answers from the setup wizard&apos;s one-question prompt. Explanatory only — never part of a funnel count.</p>
    {answers.length === 0
      ? <p className="mt-3 text-[11px] text-[#b0b1ba]">No survey answers yet.</p>
      : <ul className="mt-3 space-y-1.5">{answers.map((row) => {
        const share = answered > 0 ? Math.round((row.count / answered) * 100) : 0;
        return <li key={row.answer} className="flex items-center gap-3 rounded-lg bg-white px-2.5 py-2 text-[11px]">
          <span className="min-w-0 flex-1 truncate text-[#4d4e57]" title={row.answer || "no answer"}>{row.answer || "no answer"}</span>
          <span className="shrink-0 text-[10px] font-semibold text-[#999aa4]">{share}%</span>
          <span className="w-8 shrink-0 text-right font-extrabold text-[#202128]">{row.count}</span>
        </li>;
      })}</ul>}
  </section>;
}

function JourneySessionTimeline({ timeline, onBack }) {
  return <div>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1.5 text-xs font-bold text-[#777883] transition hover:text-[#303139]"><ArrowLeft size={14} /> Back to the stage</button>
      <span className="font-mono text-[10px] text-[#a1a2ab]">#{timeline.id.slice(0, 8)}</span>
    </div>
    <div className="mt-3 rounded-xl bg-[#fafafd] px-4 py-3 text-[11px] leading-5 text-[#777883]">
      <p><strong className="text-[#202128]">{timeline.events.length}</strong> events · {timeline.source} · {timeline.device_type || "unknown device"} · {timeline.browser || "unknown browser"} · {timeline.locale || "no locale"}{timeline.exit_route ? <> · exit <span className="font-mono text-[10px]">{timeline.exit_route}</span></> : null}</p>
      <p className="text-[10px] text-[#999aa4]">Started {new Date(timeline.started_at).toLocaleString()} · last seen {new Date(timeline.last_seen_at).toLocaleString()}</p>
      {timeline.truncated && <p className="mt-1 text-[10px] font-semibold text-[#ad7d1c]">Showing the first 500 events of a longer session.</p>}
    </div>
    {timeline.events.length === 0
      ? <p className="mt-4 rounded-xl border border-[#eeeeF2] bg-white px-3 py-6 text-center text-xs text-[#999aa4]">This session recorded no events.</p>
      : <div className="app-scrollbar mt-3 max-h-[52vh] space-y-1.5 overflow-y-auto pr-1">{timeline.events.map((event, index) => <div key={`${index}-${event.name}`} className="rounded-xl border border-[#f0f0f3] bg-white px-3 py-2.5">
        <div className="flex flex-wrap items-center gap-2 text-[11px]">
          <span className="font-mono text-[10px] text-[#999aa4]">{new Date(event.occurred_at).toLocaleTimeString()}</span>
          <span className="font-extrabold text-[#3d3e47]">{event.name}</span>
          {event.route_key ? <Badge tone="neutral">{event.route_key}</Badge> : null}
          {event.element_key ? <span className="font-mono text-[10px] text-[#686974]">{event.element_key}</span> : null}
          {event.duration_ms != null ? <span className="text-[10px] text-[#999aa4]">{journeyDwell(event.duration_ms)}</span> : null}
        </div>
        {Object.keys(event.properties || {}).length > 0 ? <p className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-[#85868e]">{Object.entries(event.properties).slice(0, 8).map(([key, value]) => <span key={key}><span className="font-semibold text-[#686974]">{key}</span> {journeyValue(value)}</span>)}</p> : null}
      </div>)}</div>}
  </div>;
}

function JourneyStageDrilldown({ token, stage, days, onClose }) {
  const [why, setWhy] = useState(null);
  const [sessions, setSessions] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [timeline, setTimeline] = useState(null);
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [timelineError, setTimelineError] = useState("");
  const routeKeys = JOURNEY_STAGE_ROUTES[stage.key] || [];
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    setWhy(null);
    setSessions(null);
    setTimeline(null);
    setTimelineError("");
    Promise.all([
      api.adminJourneyWhy(token, stage.key, days),
      api.adminJourneySessions(token, stage.key, days, 50),
    ]).then(([whyRow, sessionRow]) => {
      if (cancelled) return;
      setWhy(whyRow);
      setSessions(sessionRow);
    }).catch((requestError) => {
      if (!cancelled) setError(requestError.message || "Could not load this stage");
    }).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => { cancelled = true; };
  }, [token, stage.key, days]);
  const openTimeline = async (session) => {
    setTimelineLoading(true);
    setTimelineError("");
    try {
      setTimeline(await api.adminJourneySession(token, session.id));
    } catch (requestError) {
      setTimelineError(requestError.message || "Could not load the timeline");
    } finally {
      setTimelineLoading(false);
    }
  };
  return <Modal
    open
    title={`Why "${stage.label}" leaks`}
    description={`Friction recorded on ${routeKeys.join(", ")} in the last ${days} days. Internal and platform staff traffic is excluded.`}
    onClose={onClose}
    width="max-w-[900px]"
  >
    {loading ? <p className="py-10 text-center text-xs text-[#999aa4]">Reading the stage...</p>
      : error ? <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>
      : timeline ? <JourneySessionTimeline timeline={timeline} onBack={() => { setTimeline(null); setTimelineError(""); }} />
      : why && sessions ? <>
        <div className="grid gap-2 sm:grid-cols-4">
          <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Median dwell</p><p className="mt-1 text-sm font-extrabold">{journeyDwell(why.dwell.median_ms)}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">{why.dwell.samples} page left{why.dwell.samples === 1 ? "" : "s"}</p></div>
          <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">p90 dwell</p><p className="mt-1 text-sm font-extrabold">{journeyDwell(why.dwell.p90_ms)}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">slowest decile</p></div>
          <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Events</p><p className="mt-1 text-sm font-extrabold">{why.sample_events}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">in this window</p></div>
          <div className="rounded-xl bg-[#fafafd] p-3"><p className="text-[10px] font-bold uppercase tracking-wide text-[#a1a2ab]">Sessions</p><p className="mt-1 text-sm font-extrabold">{why.sample_sessions}</p><p className="mt-0.5 text-[10px] text-[#999aa4]">on these routes</p></div>
        </div>
        <div className="mt-4">
          <JourneyWhySurvey answers={why.survey || []} total={why.survey_total || 0} />
        </div>
        <div className="mt-3 grid gap-3 lg:grid-cols-2">
          <JourneyWhyGroup title="Form validation failures" hint="Which form, field and rule blocked the step." rows={why.validation_failures} render={(row) => `${row.form || "form"} · ${row.field || "field"} · ${row.rule || "rule"}`} />
          <JourneyWhyGroup title="Failed requests" hint="Browser network errors, grouped by endpoint and status." rows={why.network_failures} render={(row) => `${row.route_key || "route"} · ${row.endpoint_key || "endpoint"} · ${row.status || "no status"}`} />
          <JourneyWhyGroup title="Dead clicks" hint="Controls that looked clickable and did nothing." rows={why.dead_clicks} render={(row) => row.element_key || "unknown element"} />
          <JourneyWhyGroup title="Rage clicks" hint="Repeated frustrated clicks on the same control." rows={why.rage_clicks} render={(row) => row.element_key || "unknown element"} />
        </div>
        <div className="mt-5">
          <div className="flex items-end justify-between gap-3">
            <div>
              <h3 className="text-sm font-extrabold">Sessions that stopped here</h3>
              <p className="mt-1 text-[11px] text-[#999aa4]">Last known route is one of this stage's routes and no later milestone followed.</p>
            </div>
            <Badge tone="neutral">{sessions.sessions.length}</Badge>
          </div>
          {timelineError ? <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{timelineError}</p> : null}
          {timelineLoading ? <p className="mt-3 text-xs text-[#999aa4]">Loading the timeline...</p> : null}
          {sessions.sessions.length === 0
            ? <p className="mt-3 rounded-xl border border-[#eeeeF2] bg-white px-3 py-6 text-center text-xs text-[#999aa4]">No stalled sessions in this window.</p>
            : <div className="mt-3 divide-y divide-[#f0f0f3] overflow-hidden rounded-xl border border-[#f0f0f3]">{sessions.sessions.map((session) => <button key={session.id} type="button" onClick={() => openTimeline(session)} className="flex w-full flex-wrap items-center justify-between gap-2 bg-white px-3 py-2.5 text-left text-[11px] transition hover:bg-[#fafafd]">
              <div className="min-w-0">
                <p className="font-bold text-[#3d3e47]">{new Date(session.started_at).toLocaleString()} <span className="ml-1 font-mono text-[10px] font-normal text-[#a1a2ab]">#{session.id.slice(0, 8)}</span></p>
                <p className="mt-0.5 text-[10px] text-[#999aa4]">{session.device_type || "unknown device"} · {session.browser || "unknown browser"} · {session.locale || "no locale"} · {session.source} · {session.events} event{session.events === 1 ? "" : "s"}</p>
              </div>
              <span className="flex shrink-0 items-center gap-1 text-[10px] text-[#999aa4]">last seen {new Date(session.last_seen_at).toLocaleTimeString()} <ChevronRight size={14} /></span>
            </button>)}</div>}
        </div>
      </> : null}
  </Modal>;
}

const JOURNEY_SEVERITY_TONE = { high: "red", medium: "yellow", low: "neutral" };
const STEP_ACTION_TONE = { merge: "violet", remove: "red", reorder: "yellow", keep: "green" };
const STEP_LABELS = {
  "setup.company": "Company details",
  "setup.questions": "A few quick questions",
  "setup.plan": "Choose your plan",
  products: "Create a product",
};

function StepReviewCard({ review, reviewError, days, running, deciding, note, onNote, onRun, onDecide, experiments, creating, onCreateExperiment }) {
  const proposals = review?.payload?.proposals || [];
  const validator = review?.validator;
  const validatorBadge = validator === "fallback"
    ? <Badge tone="yellow" dot>rules-based (AI unavailable)</Badge>
    : validator === "insufficient"
      ? <Badge tone="neutral" dot>Not enough evidence yet</Badge>
      : validator === "repaired"
        ? <Badge tone="violet" dot>AI-written, repaired after review</Badge>
        : <Badge tone="violet" dot>AI-written, cited</Badge>;
  const evidenceById = new Map((review?.evidence || []).map((item) => [item.id, item]));
  const drafts = new Map((experiments || [])
    .filter((experiment) => experiment.insight_id === review?.id)
    .map((experiment) => [Number(experiment.variant?.proposal_index), experiment]));
  return <section className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-extrabold text-[#3d3e47]">Step review</h2>
          {review ? validatorBadge : null}
          {review?.decision ? <Badge tone={review.decision === "accepted" ? "green" : "red"} dot>{review.decision}</Badge> : null}
          {review?.stale ? <Badge tone="yellow" dot>data changed since this ran</Badge> : null}
        </div>
        <p className="mt-1 max-w-[720px] text-[11px] leading-5 text-[#92939d]">Route transitions and step metrics are computed from telemetry, by session. The model may only rank and explain them, and every proposal cites evidence. An accepted proposal can open a draft experiment; nothing here changes the product.</p>
      </div>
      <Button size="sm" onClick={onRun} disabled={running} className="lg:shrink-0">{running ? "Reviewing..." : "Run step review"}</Button>
    </div>
    {reviewError ? <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{reviewError}</p> : null}
    {!review ? <div className="mt-4 rounded-xl border border-dashed border-[#e4e4eb] bg-[#fafafd] px-4 py-6 text-center">
      <p className="text-xs font-bold text-[#5b5c66]">No step review for this window yet</p>
      <p className="mx-auto mt-1 max-w-[560px] text-[11px] leading-5 text-[#92939d]">A review needs at least 30 sessions of route activity in the last {days} days. Below that it reports the shortfall instead of guessing, and the provider is not called.</p>
    </div> : <>
      <div className="mt-4 rounded-xl bg-[#fafafd] px-4 py-3.5">
        <p className="text-base font-extrabold tracking-[-.02em] text-[#202128]">{review.title}</p>
        <p className="mt-1 text-[11px] leading-5 text-[#777883]">{review.summary}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-[#a0a1aa]">
          <span>{new Date(review.created_at).toLocaleString()}</span>
          <span>{review.window_days}-day window</span>
          <span>{review.provider ? `${review.provider} / ${review.model || "default model"}` : "deterministic rules"}</span>
          <span className="font-mono">{review.prompt_version}</span>
        </div>
      </div>
      {validator === "insufficient" ? <p className="mt-4 rounded-xl border border-[#f0e0b8] bg-[#fffdf5] px-3 py-2.5 text-xs text-[#8a6a1f]">{review.payload?.reason || "Not enough evidence yet. A step review needs at least 30 sessions in the window."}</p> : proposals.length === 0 ? <p className="mt-4 rounded-xl border border-[#e9e9ef] bg-white px-3 py-4 text-center text-xs text-[#92939d]">No tracked step was reached in this window. That is the honest answer, not a missing run.</p> : <div className="mt-4 space-y-2.5">
        {proposals.map((proposal, index) => {
          const draft = drafts.get(index);
          return <article key={`${index}-${proposal.step_key}`} className="rounded-xl border border-[#f0f0f3] px-3.5 py-3">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={STEP_ACTION_TONE[proposal.action] || "neutral"} dot>{proposal.action}</Badge>
              <span className="text-xs font-extrabold text-[#3d3e47]">{STEP_LABELS[proposal.step_key] || proposal.step_key}</span>
              <span className="font-mono text-[10px] text-[#a0a1aa]">{proposal.step_key}</span>
              {(validator === "passed" || validator === "repaired") && proposal.confidence != null ? <span className="text-[10px] text-[#a0a1aa]">confidence {Math.round(proposal.confidence * 100)}%</span> : null}
              {draft ? <Badge tone="green" dot>draft created</Badge> : null}
            </div>
            <p className="mt-1.5 text-[11px] leading-5 text-[#4f5059]">{proposal.rationale}</p>
            <div className="mt-2 flex flex-wrap gap-1.5">{(proposal.evidence || []).map((id) => {
              const item = evidenceById.get(id);
              return <span key={id} title={item ? `${id} = ${item.value} ${item.unit}` : id} className="rounded-md bg-[#f5f5f8] px-2 py-1 font-mono text-[10px] text-[#686974]">{id}</span>;
            })}</div>
            <div className="mt-2 grid gap-1 text-[10px] leading-5 text-[#777883] sm:grid-cols-2">
              <p><span className="font-bold text-[#5b5c66]">Risk:</span> {proposal.risk}</p>
              <p><span className="font-bold text-[#5b5c66]">Estimated effect:</span> {proposal.estimated_effect}</p>
            </div>
            {proposal.experiment ? <div className="mt-2 rounded-lg border border-[#eef0f6] bg-[#fbfbfe] px-2.5 py-2 text-[10px] leading-5 text-[#686974]">
              <p><span className="font-bold text-[#5b5c66]">Experiment:</span> {proposal.experiment.hypothesis}</p>
              <p className="mt-0.5">Primary metric <span className="font-mono">{proposal.experiment.primary_metric}</span>{proposal.experiment.sample ? ` · ${proposal.experiment.sample}` : ""}</p>
              {proposal.experiment.guardrails?.length ? <p className="mt-0.5">Guardrails: {proposal.experiment.guardrails.join(", ")}</p> : null}
            </div> : null}
            {review.decision === "accepted" ? <div className="mt-2 flex justify-end">
              {draft
                ? <span className="text-[10px] text-[#777883]">Draft created {new Date(draft.created_at).toLocaleString()}.</span>
                : <Button size="sm" variant="outline" onClick={() => onCreateExperiment(index)} disabled={creating === index}>{creating === index ? "Creating..." : "Create experiment draft"}</Button>}
            </div> : null}
          </article>;
        })}
      </div>}
      <div className="mt-4 border-t border-[#f0f0f3] pt-3">
        {review.decision ? <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#777883]">
          <Badge tone={review.decision === "accepted" ? "green" : "red"} dot>{review.decision}</Badge>
          <span>Recorded {new Date(review.decided_at).toLocaleString()}.</span>
          {review.decision_note ? <span className="text-[#5b5c66]">"{review.decision_note}"</span> : null}
        </div> : <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input value={note} onChange={(event) => onNote(event.target.value)} maxLength={500} placeholder="Optional note for the record" aria-label="Step review decision note" className="h-9 min-w-0 flex-1 rounded-lg border border-[#e4e4eb] bg-white px-3 text-xs text-[#3d3e47] outline-none focus:border-[#6957f5]" />
          <div className="flex shrink-0 gap-2">
            <Button size="sm" variant="outline" onClick={() => onDecide("rejected")} disabled={deciding}>Reject</Button>
            <Button size="sm" onClick={() => onDecide("accepted")} disabled={deciding}>{deciding ? "Saving..." : "Accept"}</Button>
          </div>
        </div>}
      </div>
    </>}
  </section>;
}

function JourneyDigestCard({ digest, digestError, days, running, deciding, note, onNote, onRun, onDecide, stageLabel }) {
  const findings = digest?.payload?.findings || [];
  const validator = digest?.validator;
  const validatorBadge = validator === "fallback"
    ? <Badge tone="yellow" dot>rules-based (AI unavailable)</Badge>
    : validator === "insufficient"
      ? <Badge tone="neutral" dot>Not enough evidence yet</Badge>
      : validator === "repaired"
        ? <Badge tone="violet" dot>AI-written, repaired after review</Badge>
        : <Badge tone="violet" dot>AI-written, cited</Badge>;
  const evidenceById = new Map((digest?.evidence || []).map((item) => [item.id, item]));
  return <section className="mt-5 rounded-2xl border border-[#e9e9ef] bg-white p-5">
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-extrabold text-[#3d3e47]">AI digest</h2>
          {digest ? validatorBadge : null}
          {digest && digest.severity ? <Badge tone={JOURNEY_SEVERITY_TONE[digest.severity] || "neutral"}>{digest.severity} severity</Badge> : null}
          {digest?.stale ? <Badge tone="yellow" dot>data changed since this ran</Badge> : null}
        </div>
        <p className="mt-1 text-[11px] text-[#92939d]">Numbers are computed by the funnel and the stage drilldown. The model only ranks and explains them, and every finding cites evidence. Nothing is applied automatically.</p>
      </div>
      <Button size="sm" onClick={onRun} disabled={running} className="lg:shrink-0">{running ? "Generating..." : "Run digest"}</Button>
    </div>
    {digestError ? <p className="mt-3 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{digestError}</p> : null}
    {!digest ? <div className="mt-4 rounded-xl border border-dashed border-[#e4e4eb] bg-[#fafafd] px-4 py-6 text-center">
      <p className="text-xs font-bold text-[#5b5c66]">No digest for this window yet</p>
      <p className="mx-auto mt-1 max-w-[560px] text-[11px] leading-5 text-[#92939d]">A digest needs at least 20 telemetry events and one workspace created in the last {days} days. Run one to rank the friction; if the window is quiet it will say so instead of inventing a problem.</p>
    </div> : <>
      <div className="mt-4 rounded-xl bg-[#fafafd] px-4 py-3.5">
        <p className="text-base font-extrabold tracking-[-.02em] text-[#202128]">{digest.title}</p>
        <p className="mt-1 text-[11px] leading-5 text-[#777883]">{digest.summary}</p>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-[#a0a1aa]">
          <span>{new Date(digest.created_at).toLocaleString()}</span>
          <span>{digest.window_days}-day window</span>
          <span>{digest.provider ? `${digest.provider} / ${digest.model || "default model"}` : "deterministic rules"}</span>
          <span className="font-mono">{digest.prompt_version}</span>
        </div>
      </div>
      {validator === "insufficient" ? <p className="mt-4 rounded-xl border border-[#f0e0b8] bg-[#fffdf5] px-3 py-2.5 text-xs text-[#8a6a1f]">{digest.payload?.reason || "Not enough evidence yet. The digest will start ranking once the cohort and telemetry have enough volume."}</p> : findings.length === 0 ? <p className="mt-4 rounded-xl border border-[#e9e9ef] bg-white px-3 py-4 text-center text-xs text-[#92939d]">No material friction found in this window. That is the honest answer, not a missing run.</p> : <div className="mt-4 space-y-2.5">
        {findings.map((finding, index) => <article key={`${index}-${finding.stage}`} className="rounded-xl border border-[#f0f0f3] px-3.5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={JOURNEY_SEVERITY_TONE[finding.severity] || "neutral"}>{finding.severity}</Badge>
            <span className="text-xs font-extrabold text-[#3d3e47]">{stageLabel(finding.stage)}</span>
            <span className="font-mono text-[10px] text-[#a0a1aa]">{finding.stage}</span>
            {(validator === "passed" || validator === "repaired") && finding.confidence != null ? <span className="ml-auto text-[10px] text-[#a0a1aa]">confidence {Math.round(finding.confidence * 100)}%</span> : null}
          </div>
          <p className="mt-1.5 text-[11px] leading-5 text-[#4f5059]">{finding.claim}</p>
          <div className="mt-2 flex flex-wrap gap-1.5">{(finding.evidence || []).map((id) => {
            const item = evidenceById.get(id);
            return <span key={id} title={item ? `${id} = ${item.value} ${item.unit}` : id} className="rounded-md bg-[#f5f5f8] px-2 py-1 font-mono text-[10px] text-[#686974]">{id}</span>;
          })}</div>
        </article>)}
      </div>}
      {digest.payload?.recommended_focus ? <p className="mt-3 text-[11px] text-[#5b5c66]"><span className="font-bold">Recommended focus:</span> {stageLabel(digest.payload.recommended_focus)} <span className="font-mono text-[10px] text-[#a0a1aa]">({digest.payload.recommended_focus})</span></p> : null}
      <div className="mt-4 border-t border-[#f0f0f3] pt-3">
        {digest.decision ? <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#777883]">
          <Badge tone={digest.decision === "accepted" ? "green" : "red"} dot>{digest.decision}</Badge>
          <span>Recorded {new Date(digest.decided_at).toLocaleString()}.</span>
          {digest.decision_note ? <span className="text-[#5b5c66]">"{digest.decision_note}"</span> : null}
        </div> : <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <input value={note} onChange={(event) => onNote(event.target.value)} maxLength={500} placeholder="Optional note for the record" aria-label="Decision note" className="h-9 min-w-0 flex-1 rounded-lg border border-[#e4e4eb] bg-white px-3 text-xs text-[#3d3e47] outline-none focus:border-[#6957f5]" />
          <div className="flex shrink-0 gap-2">
            <Button size="sm" variant="outline" onClick={() => onDecide("rejected")} disabled={deciding}>Reject</Button>
            <Button size="sm" onClick={() => onDecide("accepted")} disabled={deciding}>{deciding ? "Saving..." : "Accept"}</Button>
          </div>
        </div>}
      </div>
    </>}
  </section>;
}

const STALLED_STAGE_COPY = {
  workspace_created: { label: "No product", tone: "red" },
  first_product: { label: "No shift", tone: "yellow" },
  shift_opened: { label: "No sale", tone: "violet" },
};

// Human-sent, stage-specific first touch. No provider and no automation: the
// admin reviews the draft and sends it from their own mail client.
const STALLED_EMAIL_TEMPLATES = {
  workspace_created: {
    subject: "Add your first product to Chmaba",
    body: (merchant) => `Hi ${merchant.owner_name || "there"},\n\nYou created ${merchant.company_name} on Chmaba, but the products in it are still the sample items. Adding your own first product is the step that lets you sell for real, and it takes about a minute.\n\nWould it help if I walked you through it?\n\nThanks,\nThe Chmaba team`,
  },
  first_product: {
    subject: "Ready to ring up your first sale?",
    body: (merchant) => `Hi ${merchant.owner_name || "there"},\n\n${merchant.company_name} has a product set up. The next step is opening a shift and ringing up the first sale, and I can help if anything is unclear.\n\nWould a short walkthrough help?\n\nThanks,\nThe Chmaba team`,
  },
  shift_opened: {
    subject: "Need a hand with your first sale?",
    body: (merchant) => `Hi ${merchant.owner_name || "there"},\n\nYou opened a shift on Chmaba but have not recorded a sale yet. If the register or the payment step is getting in the way, tell me what happened and I will sort it out.\n\nThanks,\nThe Chmaba team`,
  },
};

function stalledMailto(merchant) {
  const template = STALLED_EMAIL_TEMPLATES[merchant.stage_key];
  if (!template) return `mailto:${merchant.owner_email}`;
  return `mailto:${merchant.owner_email}?subject=${encodeURIComponent(template.subject)}&body=${encodeURIComponent(template.body(merchant))}`;
}

function JourneyStalledCard({ stalled, days }) {
  const merchants = stalled?.merchants || [];
  return <section className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
    <div className="flex flex-wrap items-start justify-between gap-3 p-5">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-extrabold text-[#3d3e47]">Stalled merchants</h2>
          <Badge tone="neutral">{merchants.length}</Badge>
        </div>
        <p className="mt-1 max-w-[720px] text-[11px] leading-5 text-[#92939d]">Workspaces created in the last {days} days that never recorded a paid sale, oldest first. Read from business rows, not telemetry, so a merchant with no events still appears. This is a rescue list, not a funnel count.</p>
      </div>
    </div>
    {merchants.length === 0
      ? <p className="border-t border-[#f0f0f3] px-5 py-6 text-center text-xs text-[#92939d]">No stalled merchants in this window.</p>
      : <div className="overflow-x-auto border-t border-[#f0f0f3]">
        <table className="w-full min-w-[640px] text-left text-[11px]">
          <thead className="bg-[#fafafd] text-[10px] uppercase tracking-[.08em] text-[#a0a1aa]">
            <tr>
              <th className="px-5 py-2 font-bold">Workspace</th>
              <th className="px-3 py-2 font-bold">Owner</th>
              <th className="px-3 py-2 font-bold">Stalled at</th>
              <th className="px-3 py-2 font-bold">Days</th>
            </tr>
          </thead>
          <tbody>
            {merchants.map((merchant) => {
              const copy = STALLED_STAGE_COPY[merchant.stage_key] || { label: merchant.stage_key, tone: "neutral" };
              return <tr key={merchant.company_id} className="border-t border-[#f5f5f8]">
                <td className="px-5 py-2.5 font-bold text-[#3d3e47]">{merchant.company_name}</td>
                <td className="px-3 py-2.5">
                  <a href={stalledMailto(merchant)} title="Open a stage-specific draft in your mail app" className="text-[#6957f5] hover:underline">{merchant.owner_email}</a>
                  {merchant.owner_name ? <span className="ml-1 text-[#a0a1aa]">({merchant.owner_name})</span> : null}
                </td>
                <td className="px-3 py-2.5"><Badge tone={copy.tone}>{copy.label}</Badge></td>
                <td className="px-3 py-2.5 text-[#777883]">{merchant.days_stalled}d</td>
              </tr>;
            })}
          </tbody>
        </table>
      </div>}
  </section>;
}

function JourneyBreakdownCard({ data, by, onBy }) {
  const groups = data?.groups || [];
  const stageCount = (group, key) => group.stages.find((stage) => stage.key === key)?.count ?? 0;
  return <section className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
    <div className="flex flex-wrap items-start justify-between gap-3 p-5">
      <div className="min-w-0">
        <h2 className="text-sm font-extrabold text-[#3d3e47]">Breakdown</h2>
        <p className="mt-1 max-w-[720px] text-[11px] leading-5 text-[#92939d]">The same cohort, split by a company attribute. Groups under {data?.min_cohort ?? 50} are shown but not ranked — a tiny group is a place to watch, not a finding.</p>
      </div>
      <select value={by} onChange={(event) => onBy(event.target.value)} aria-label="Break the funnel down by" className="h-9 rounded-lg border border-[#e4e4eb] bg-white px-2.5 text-[11px] font-semibold text-[#4f5059]">
        <option value="none">No breakdown</option>
        <option value="vertical">By business type</option>
        <option value="country">By country</option>
      </select>
    </div>
    {by === "none" ? null : groups.length === 0 ? <p className="border-t border-[#f0f0f3] px-5 py-6 text-center text-xs text-[#92939d]">No groups in this window.</p> : <div className="overflow-x-auto border-t border-[#f0f0f3]">
      <table className="w-full min-w-[560px] text-left text-[11px]">
        <thead className="bg-[#fafafd] text-[10px] uppercase tracking-[.08em] text-[#a0a1aa]">
          <tr>
            <th className="px-5 py-2 font-bold">Group</th>
            <th className="px-3 py-2 font-bold">Sign-ups</th>
            <th className="px-3 py-2 font-bold">Workspace</th>
            <th className="px-3 py-2 font-bold">Product</th>
            <th className="px-3 py-2 font-bold">First sale</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((group) => <tr key={group.key} className="border-t border-[#f5f5f8]">
            <td className="px-5 py-2.5 font-bold text-[#3d3e47]">{group.key}{group.sample_too_small ? <span className="ml-1 text-[10px] font-normal text-[#b08a2e]">too few</span> : null}</td>
            <td className="px-3 py-2.5 text-[#777883]">{group.total}</td>
            <td className="px-3 py-2.5 text-[#777883]">{stageCount(group, "workspace_created")}</td>
            <td className="px-3 py-2.5 text-[#777883]">{stageCount(group, "first_product")}</td>
            <td className="px-3 py-2.5 text-[#777883]">{stageCount(group, "first_sale")}</td>
          </tr>)}
        </tbody>
      </table>
    </div>}
  </section>;
}

function AdminJourneys({ token }) {
  const [data, setData] = useState(null);
  const [health, setHealth] = useState(null);
  const [digest, setDigest] = useState(null);
  const [digestError, setDigestError] = useState("");
  const [digestRunning, setDigestRunning] = useState(false);
  const [digestDeciding, setDigestDeciding] = useState(false);
  const [digestNote, setDigestNote] = useState("");
  const [stepReview, setStepReview] = useState(null);
  const [stepReviewError, setStepReviewError] = useState("");
  const [stepReviewRunning, setStepReviewRunning] = useState(false);
  const [stepReviewDeciding, setStepReviewDeciding] = useState(false);
  const [stepReviewNote, setStepReviewNote] = useState("");
  const [experiments, setExperiments] = useState([]);
  const [stalled, setStalled] = useState(null);
  const [breakdownBy, setBreakdownBy] = useState("none");
  const [breakdown, setBreakdown] = useState(null);
  const [creatingExperiment, setCreatingExperiment] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [days, setDays] = useState("30");
  const [selectedStage, setSelectedStage] = useState(null);
  const load = async () => {
    setLoading(true);
    setError("");
    setDigestError("");
    setStepReviewError("");
    try {
      const [funnel, ingest, latestDigest, latestStepReview, experimentRows, stalledRows] = await Promise.all([
        api.adminJourneyFunnel(token, days || undefined),
        api.adminJourneyHealth(token, 24).catch(() => null),
        api.adminJourneyDigest(token, Number(days) || 30).catch((requestError) => {
          setDigestError(requestError.message || "Could not load the AI digest");
          return null;
        }),
        api.adminJourneyStepReview(token, Number(days) || 30).catch((requestError) => {
          setStepReviewError(requestError.message || "Could not load the step review");
          return null;
        }),
        api.adminJourneyExperiments(token).catch(() => []),
        api.adminJourneyStalled(token, Number(days) || 30).catch(() => null),
      ]);
      setData(funnel);
      setHealth(ingest);
      setDigest(latestDigest);
      setStepReview(latestStepReview);
      setExperiments(experimentRows || []);
      setStalled(stalledRows);
    } catch (requestError) {
      setError(requestError.message || "Could not load the activation journey");
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => { setDigestNote(""); setStepReviewNote(""); load(); }, [token, days]);
  useEffect(() => {
    if (breakdownBy === "none") { setBreakdown(null); return; }
    let cancelled = false;
    api.adminJourneyBreakdown(token, breakdownBy, Number(days) || 30)
      .then((data) => { if (!cancelled) setBreakdown(data); })
      .catch(() => { if (!cancelled) setBreakdown(null); });
    return () => { cancelled = true; };
  }, [token, days, breakdownBy]);
  const exportFunnel = async () => {
    setExporting(true);
    setError("");
    try {
      const blob = await api.adminJourneyFunnelCsv(token, Number(days) || 30);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `activation-funnel-${days}d.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (requestError) {
      setError(requestError.message || "Could not export the funnel");
    } finally {
      setExporting(false);
    }
  };
  const runDigest = async () => {
    setDigestRunning(true);
    setDigestError("");
    try {
      setDigest(await api.adminRunJourneyDigest(token, Number(days) || 30));
      setDigestNote("");
    } catch (requestError) {
      setDigestError(requestError.message || "Could not run the digest");
    } finally {
      setDigestRunning(false);
    }
  };
  const decideDigest = async (decision) => {
    if (!digest) return;
    setDigestDeciding(true);
    setDigestError("");
    try {
      setDigest(await api.adminJourneyDigestDecision(token, digest.id, { decision, note: digestNote.trim() || undefined }));
      setDigestNote("");
    } catch (requestError) {
      setDigestError(requestError.message || "Could not save the decision");
    } finally {
      setDigestDeciding(false);
    }
  };
  const runStepReview = async () => {
    setStepReviewRunning(true);
    setStepReviewError("");
    try {
      setStepReview(await api.adminRunJourneyStepReview(token, Number(days) || 30));
      setStepReviewNote("");
    } catch (requestError) {
      setStepReviewError(requestError.message || "Could not run the step review");
    } finally {
      setStepReviewRunning(false);
    }
  };
  const decideStepReview = async (decision) => {
    if (!stepReview) return;
    setStepReviewDeciding(true);
    setStepReviewError("");
    try {
      setStepReview(await api.adminJourneyStepReviewDecision(token, stepReview.id, { decision, note: stepReviewNote.trim() || undefined }));
      setStepReviewNote("");
    } catch (requestError) {
      setStepReviewError(requestError.message || "Could not save the decision");
    } finally {
      setStepReviewDeciding(false);
    }
  };
  const createExperiment = async (proposalIndex) => {
    if (!stepReview) return;
    setCreatingExperiment(proposalIndex);
    setStepReviewError("");
    try {
      const created = await api.adminCreateJourneyExperiment(token, { insight_id: stepReview.id, proposal_index: proposalIndex });
      setExperiments((rows) => [created, ...(rows || [])]);
    } catch (requestError) {
      setStepReviewError(requestError.message || "Could not create the experiment draft");
    } finally {
      setCreatingExperiment(null);
    }
  };
  const stageLabel = (key) => data?.stages?.find((stage) => stage.key === key)?.label || key;
  const pct = (value) => (value == null ? "-" : `${Math.round(value * 100)}%`);
  const asDuration = (seconds) => {
    if (seconds == null) return "-";
    if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))}m`;
    if (seconds < 86400) return `${(seconds / 3600).toFixed(1)}h`;
    return `${(seconds / 86400).toFixed(1)}d`;
  };
  const max = data?.stages?.length ? Math.max(...data.stages.map((stage) => stage.count), 1) : 1;
  return <div className="mx-auto max-w-[1100px] p-5 lg:p-8">
    <AdminPageHeader
      title="Activation journeys"
      description="One signup cohort, read forward from account creation to a repeat sale. Every stage counts the same sign-ups, so a rate cannot mix denominators. Click a stage to see the errors, failed requests and sessions behind it."
    />
    <div className="mt-5 flex items-center justify-end gap-2">
      <Button size="sm" variant="outline" onClick={exportFunnel} disabled={exporting}>{exporting ? "Exporting..." : "Export CSV"}</Button>
      <select value={days} onChange={(event) => setDays(event.target.value)} className="h-10 rounded-xl border border-[#e4e4eb] bg-white px-3 text-xs font-semibold text-[#4f5059]">{[7, 30, 90, 365].map((value) => <option key={value} value={value}>Last {value} days</option>)}</select>
    </div>
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading the cohort...</p> : data && <>
      <div className="mt-6 rounded-2xl border border-[#e9e9ef] bg-white p-5">
        <p className="text-[10px] font-bold uppercase tracking-[.12em] text-[#92939d]">Cohort</p>
        <p className="mt-2 text-2xl font-extrabold tracking-[-.04em]">{data.total} {data.cohort === "signups" ? (data.total === 1 ? "sign-up" : "sign-ups") : (data.total === 1 ? "workspace" : "workspaces")}</p>
        <p className="mt-1 text-[11px] text-[#92939d]">{data.cohort === "signups" ? "Signed up" : "Created"} in the last {data.window_days} days. Platform staff, internal addresses and invited teammates are excluded.</p>
        <p className="mt-1 text-[11px] text-[#92939d]">Activation is judged over {data.maturity_days} days: {data.mature_total} of {data.total} sign-ups are old enough to judge. Younger ones are shown but are not counted as stalled yet.</p>
      </div>
      {data.sample_too_small && <p className="mt-3 rounded-xl border border-[#f0e0b8] bg-[#fffdf5] px-3 py-2.5 text-[11px] leading-5 text-[#8a6a1f]">
        Only {data.total} {data.cohort === "signups" ? "sign-up" : "workspace"}{data.total === 1 ? "" : "s"} in this window. Below {data.min_cohort}, every rate is a point estimate — the interval on each row shows how wide it really is.
      </p>}
      {health && <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border border-[#e9e9ef] bg-white px-4 py-3 text-[11px] text-[#777883]">
        <Badge tone={health.lag_seconds != null && health.lag_seconds > 3600 ? "yellow" : "green"} dot>{health.lag_seconds != null && health.lag_seconds > 3600 ? "Ingest lagging" : "Ingest current"} · last {health.window_hours}h</Badge>
        <span><strong className="text-[#202128]">{health.events}</strong> events · {health.sessions} sessions · {health.users} users</span>
        <span>{health.partitions} partition{health.partitions === 1 ? "" : "s"}</span>
        <span>{health.lag_seconds == null ? "No events yet" : `newest event ${asDuration(health.lag_seconds)} ago`}</span>
      </div>}
      <StepReviewCard
        review={stepReview}
        reviewError={stepReviewError}
        days={days}
        running={stepReviewRunning}
        deciding={stepReviewDeciding}
        note={stepReviewNote}
        onNote={setStepReviewNote}
        onRun={runStepReview}
        onDecide={decideStepReview}
        experiments={experiments}
        creating={creatingExperiment}
        onCreateExperiment={createExperiment}
      />
      <JourneyDigestCard
        digest={digest}
        digestError={digestError}
        days={days}
        running={digestRunning}
        deciding={digestDeciding}
        note={digestNote}
        onNote={setDigestNote}
        onRun={runDigest}
        onDecide={decideDigest}
        stageLabel={stageLabel}
      />
      <JourneyStalledCard stalled={stalled} days={days} />
      <JourneyBreakdownCard data={breakdown} by={breakdownBy} onBy={setBreakdownBy} />
      <div className="mt-5 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
        {data.stages.map((stage) => {
          const explainable = Boolean(JOURNEY_STAGE_ROUTES[stage.key]);
          const Row = explainable ? "button" : "div";
          return <Row
            key={stage.key}
            {...(explainable ? { type: "button", onClick: () => setSelectedStage(stage), "aria-label": `Explain ${stage.label}` } : {})}
            className={`w-full border-b border-[#f0f0f3] px-4 py-4 text-left last:border-0 ${explainable ? "transition hover:bg-[#fafafd]" : ""}`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-2 font-bold text-[#3d3e47]">
                {stage.label}
                {!stage.authoritative && <Badge tone="neutral">explains, not counted</Badge>}
                {stage.inferred > 0 && <Badge tone="neutral">{stage.inferred} inferred</Badge>}
              </span>
              <span className="text-[#777883]"><strong className="text-[#202128]">{stage.count}</strong> · {pct(stage.from_previous)} from previous · {pct(stage.from_start)} of cohort{stage.ci_low != null && stage.ci_high != null ? <span className="ml-1 text-[#a0a1aa]" title="95% Wilson interval for the share of the cohort that reached this stage">({pct(stage.ci_low)}–{pct(stage.ci_high)})</span> : null}</span>
            </div>
            <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-[#f1f1f5]"><div className="h-full rounded-full bg-[#6957f5]" style={{ width: `${Math.max(2, Math.round((stage.count / max) * 100))}%` }} /></div>
            <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#a0a1aa]">
              <span>{stage.stalled} stalled here · {data.mature_total > 0 ? `${stage.not_reached_mature} of ${data.mature_total} mature not yet reached` : "no mature cohort yet"} · median {asDuration(stage.median_seconds)} · p90 {asDuration(stage.p90_seconds)} after signup</span>
              {explainable
                ? <span className="inline-flex items-center gap-1 font-bold text-[#6957f5]">Why this stage <ChevronRight size={12} /></span>
                : <span className="text-[#c0c1c9]">No diagnostics for this stage yet</span>}
            </div>
          </Row>;
        })}
      </div>
      <p className="mt-4 text-[10px] leading-4 text-[#a0a1aa]">A missing client event never removes a merchant from a later stage: creating a workspace implies verification and sign-in. Rows marked inferred carry that proof forward, so they are proof of progress, not a measurement. Stages only ever shrink.</p>
    </>}
    {selectedStage && <JourneyStageDrilldown token={token} stage={selectedStage} days={days} onClose={() => setSelectedStage(null)} />}
  </div>;
}

function AdminSystemHealth({ token, notify, onNavigate }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [testingPayment, setTestingPayment] = useState(false);
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [transitionFilter, setTransitionFilter] = useState("all");
  const [checkFilter, setCheckFilter] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    try { setData(await api.adminSystemHealth(token)); setError(""); }
    catch (requestError) { setError(requestError.message || "Could not load platform health"); }
    finally { if (!silent) setLoading(false); }
  };
  useEffect(() => { load(); }, [token]);
  // A monitoring page should not need a manual refresh. The clock keeps
  // "42s ago" honest; the silent poll only runs while the tab is visible, so a
  // forgotten admin tab does not poll forever.
  useEffect(() => {
    const clock = setInterval(() => setNow(Date.now()), 15000);
    const refresh = setInterval(() => {
      if (document.visibilityState !== "visible") return;
      api.adminSystemHealth(token)
        .then((next) => { setData(next); setError(""); })
        .catch(() => { /* keep the last board; the manual Refresh reports the error */ });
    }, 30000);
    return () => { clearInterval(clock); clearInterval(refresh); };
  }, [token]);
  const runNow = async () => {
    setRunning(true);
    try { setData(await api.adminRunSystemHealth(token)); setError(""); notify("Health checks completed"); }
    catch (requestError) { setError(requestError.message || "Could not run health checks"); }
    finally { setRunning(false); }
  };
  // The scheduled payment test only runs every two hours and "Run checks now"
  // does not include it, so without this an operator who just fixed a link would
  // watch a red row for up to two hours. It mints the same throwaway QR and never
  // pages the chat.
  const testPayment = async () => {
    setTestingPayment(true);
    try {
      const result = await api.adminRunPaymentTest(token);
      notify(result.status === "ok" ? `Payment test passed - ${result.summary}` : `Payment test ${result.status} - ${result.summary}`);
      await load(true);
    } catch (requestError) { setError(requestError.message || "Could not run the payment test"); }
    finally { setTestingPayment(false); }
  };
  const checks = data?.checks || [];
  const events = data?.events || [];
  const counts = checks.reduce((totals, check) => { totals[check.status] = (totals[check.status] || 0) + 1; return totals; }, {});
  const overallTone = data?.stale ? "neutral" : healthTone(data?.overall_status);
  const overallLabel = !data ? "Waiting for the first sweep" : data.stale ? "Last sweep is stale" : data.overall_status === "ok" ? "All systems operational" : data.overall_status === "degraded" ? "Degraded dependencies" : data.overall_status === "down" ? "Platform outage" : "No sweep has run yet";
  const labelFor = (name) => (checks.find((check) => check.name === name)?.label || name);
  const visibleChecks = statusFilter === "all" ? checks : checks.filter((check) => check.status === statusFilter);
  const categoryGroups = (() => {
    const groups = new Map();
    visibleChecks.forEach((check) => {
      const key = check.category || "other";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(check);
    });
    return [...groups.entries()].map(([key, items]) => ({
      key,
      checks: [...items].sort((a, b) => (HEALTH_STATUS_RANK[a.status] ?? 9) - (HEALTH_STATUS_RANK[b.status] ?? 9) || (HEALTH_SEVERITY_RANK[a.severity] ?? 9) - (HEALTH_SEVERITY_RANK[b.severity] ?? 9) || a.label.localeCompare(b.label)),
      worst: Math.min(...items.map((check) => HEALTH_STATUS_RANK[check.status] ?? 9)),
      broken: items.filter((check) => check.status === "down" || check.status === "degraded").length,
    })).sort((a, b) => a.worst - b.worst || (HEALTH_CATEGORY_LABELS[a.key] || a.key).localeCompare(HEALTH_CATEGORY_LABELS[b.key] || b.key));
  })();
  const maxLatency = Math.max(1, ...checks.map((check) => check.latency_ms || 0));
  const eventStats = useMemo(() => {
    const stats = new Map();
    events.forEach((event) => {
      const entry = stats.get(event.check_name) || { changes: 0, last: null };
      entry.changes += 1;
      if (!entry.last || new Date(event.created_at) > new Date(entry.last.created_at)) entry.last = event;
      stats.set(event.check_name, entry);
    });
    return stats;
  }, [events]);
  // "Telegram alerts changed 7 times" is the statistic an operator actually
  // acts on: it separates a flapping probe from a dependency that broke once.
  const lastDay = events.filter((event) => now - new Date(event.created_at).getTime() <= 86400000);
  const busiest = (() => {
    const tally = new Map();
    lastDay.forEach((event) => tally.set(event.check_name, (tally.get(event.check_name) || 0) + 1));
    return [...tally.entries()].sort((a, b) => b[1] - a[1])[0] || null;
  })();
  const transitionKinds = new Map(events.map((event) => [event.id, healthTransitionKind(event)]));
  const tabCounts = events.reduce((totals, event) => { const kind = transitionKinds.get(event.id); totals[kind] = (totals[kind] || 0) + 1; return totals; }, {});
  const transitionTabs = [
    { key: "all", label: "All", count: events.length },
    { key: "down", label: "Down", count: tabCounts.down || 0 },
    { key: "degraded", label: "Degraded", count: tabCounts.degraded || 0 },
    { key: "recovered", label: "Recovered", count: tabCounts.recovered || 0 },
  ];
  const checkNames = [...new Set(events.map((event) => event.check_name))].sort((a, b) => labelFor(a).localeCompare(labelFor(b)));
  const filteredEvents = events.filter((event) => (transitionFilter === "all" || transitionKinds.get(event.id) === transitionFilter) && (!checkFilter || event.check_name === checkFilter));
  // How long the state introduced by each event held, from the next event for
  // the same check. The newest event is still running, so the page shows its
  // age instead of pretending it is finished.
  const eventDurations = useMemo(() => {
    const ascending = [...events].reverse();
    const durations = new Map();
    ascending.forEach((event, index) => {
      const next = ascending.slice(index + 1).find((candidate) => candidate.check_name === event.check_name);
      durations.set(event.id, next ? (new Date(next.created_at).getTime() - new Date(event.created_at).getTime()) / 1000 : null);
    });
    return durations;
  }, [events]);
  return <div className="mx-auto max-w-[1460px] p-5 lg:p-8">
    <AdminPageHeader title="System health" description="Every dependency Chmaba sells through, probed on a schedule. A sustained failure pages the operations chat. This page refreshes itself every 30 seconds." actions={<><Button variant="outline" size="sm" onClick={() => load(true)} disabled={loading}>Refresh</Button><Button variant="outline" size="sm" onClick={testPayment} disabled={testingPayment}>{testingPayment ? "Minting test QR..." : "Test payment"}</Button><Button size="sm" onClick={runNow} disabled={running}>{running ? "Checking..." : "Run checks now"}</Button></>} />
    {error && <p className="mt-5 rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p>}
    {data?.stale && <p className="mt-3 rounded-xl border border-[#f4e3b8] bg-[#fffaf0] px-3 py-2.5 text-xs text-[#8a6a1f]">The sweep worker has not reported for a while. Check that the API is running with HEALTH_CHECK_WORKER_ENABLED set.</p>}

    <div className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {[
        { key: "down", label: "Down", hint: "Blocking customers right now", tone: "red" },
        { key: "degraded", label: "Degraded", hint: "Working, with a fault", tone: "yellow" },
        { key: "ok", label: "Healthy", hint: "Last sweep passed", tone: "green" },
        { key: "skipped", label: "Not configured", hint: "Off by design, not an outage", tone: "neutral" },
      ].map((tile) => <button key={tile.key} type="button" aria-pressed={statusFilter === tile.key} onClick={() => setStatusFilter(statusFilter === tile.key ? "all" : tile.key)} className={`rounded-2xl border bg-white p-4 text-left transition ${statusFilter === tile.key ? "border-[#6957f5] shadow-[0_0_0_1px_#6957f5]" : "border-[#e9e9ef] hover:border-[#cfcedb]"}`}>
        <Badge tone={tile.tone} dot>{tile.label}</Badge>
        <p className={`mt-2 text-2xl font-extrabold tracking-[-.04em] ${(counts[tile.key] || 0) === 0 ? "text-[#c9c9d2]" : tile.key === "down" ? "text-[#c2564b]" : tile.key === "degraded" ? "text-[#ad7d1c]" : ""}`}>{counts[tile.key] || 0}</p>
        <p className="mt-1 text-[11px] text-[#92939d]">{tile.hint}</p>
      </button>)}
    </div>

    <div className={`mt-3 flex flex-col gap-2 rounded-2xl border px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between ${overallTone === "red" ? "border-[#f3c9c3] bg-[#fff7f5]" : overallTone === "yellow" ? "border-[#f0e0b8] bg-[#fffdf5]" : "border-[#e9e9ef] bg-white"}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <Badge tone={overallTone} dot>{overallLabel}</Badge>
        <span className="text-xs text-[#777883]">{counts.ok || 0} healthy · {counts.degraded || 0} degraded · {counts.down || 0} down · {counts.skipped || 0} not configured{counts.unknown ? ` · ${counts.unknown} unknown` : ""}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#92939d]">
        <span title={data?.last_checked_at ? new Date(data.last_checked_at).toLocaleString() : undefined}>{data?.last_checked_at ? `Last sweep ${healthAgo(data.last_checked_at, now)}` : "No sweep recorded yet"}</span>
        <span>{lastDay.length === 0 ? "No transitions in the last 24h" : `${lastDay.length} transition${lastDay.length === 1 ? "" : "s"} in the last 24h${busiest && busiest[1] > 1 ? ` · ${busiest[1]} on ${labelFor(busiest[0])}` : ""}`}</span>
      </div>
    </div>

    {loading ? <p className="mt-6 text-sm text-[#92939d]">Loading platform health...</p> : categoryGroups.length === 0 ? <p className="mt-6 rounded-2xl border border-[#e9e9ef] bg-white px-4 py-8 text-center text-xs text-[#999aa4]">{checks.length === 0 ? 'No sweep has run yet. Use "Run checks now".' : "No dependency is in this state."}</p> : categoryGroups.map((group) => <section key={group.key} className="mt-6">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <h3 className="text-[11px] font-extrabold uppercase tracking-[.12em] text-[#5b5c66]">{HEALTH_CATEGORY_LABELS[group.key] || group.key}</h3>
        <span className="text-[11px] text-[#a0a1aa]">{group.checks.length} check{group.checks.length === 1 ? "" : "s"}{group.broken ? ` · ${group.broken} need${group.broken === 1 ? "s" : ""} attention` : ""}</span>
      </div>
      <div className="mt-2 grid items-start gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {group.checks.map((check) => {
          const unhealthy = check.status === "down" || check.status === "degraded";
          const fix = healthFix(check);
          const stats = eventStats.get(check.name);
          const downFor = unhealthy && check.changed_at ? Math.max(0, (now - new Date(check.changed_at).getTime()) / 1000) : null;
          const latencyWidth = check.latency_ms == null ? 0 : Math.max(4, Math.round((check.latency_ms / maxLatency) * 100));
          return <article key={check.name} className={`flex flex-col rounded-2xl border bg-white p-4 ${check.status === "down" ? "border-[#f3c9c3]" : check.status === "degraded" ? "border-[#f0e0b8]" : "border-[#e9e9ef]"}`}>
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate text-xs font-extrabold">{check.label}</p>
                <p className="mt-0.5 text-[10px] uppercase tracking-[.1em] text-[#a0a1aa]">{check.severity} check</p>
              </div>
              <Badge tone={healthTone(check.status)} dot>{check.status}</Badge>
            </div>
            <p className="mt-3 text-[11px] font-semibold text-[#4d4e57]">{check.summary}</p>
            {check.detail && <p className="mt-1 line-clamp-2 text-[10px] leading-4 text-[#92939d]" title={check.detail}>{check.detail}</p>}
            {check.latency_ms != null && <div className="mt-3">
              <div className="flex items-center justify-between text-[10px] text-[#a0a1aa]"><span>Round trip</span><span className="font-semibold text-[#6c6d77]">{check.latency_ms} ms</span></div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#f1f1f5]"><div className="h-full rounded-full" style={{ width: `${latencyWidth}%`, backgroundColor: HEALTH_DOT_COLORS[healthTone(check.status)] }} /></div>
            </div>}
            <div className="mt-auto flex flex-wrap items-center gap-x-2 gap-y-1 pt-3 text-[10px] text-[#a0a1aa]">
              {downFor != null && <span className={`font-bold ${check.status === "down" ? "text-[#c2564b]" : "text-[#ad7d1c]"}`}>{check.status === "down" ? "Down" : "Degraded"} for {healthDuration(downFor)}</span>}
              {check.consecutive_failures > 0 && <span>{check.consecutive_failures} failed sweep{check.consecutive_failures === 1 ? "" : "s"}</span>}
              <span title={new Date(check.checked_at).toLocaleString()}>checked {healthAgo(check.checked_at, now)}</span>
              {stats?.changes > 0 && <span title={`${stats.changes} transition(s) in the window below`}>{stats.changes} change{stats.changes === 1 ? "" : "s"}</span>}
              {fix && <button type="button" onClick={() => onNavigate?.(fix.page)} className="font-bold text-[#6957f5] hover:underline">{fix.label} →</button>}
            </div>
          </article>;
        })}
      </div>
    </section>)}

    <section className="mt-6 overflow-hidden rounded-2xl border border-[#e9e9ef] bg-white">
      <div className="border-b border-[#f0f0f3] px-4 py-3">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-xs font-extrabold text-[#3d3e47]">Recent transitions</p>
            <p className="mt-0.5 text-[11px] text-[#92939d]">Recorded only when a dependency changes state. "Lasted" is how long that state held.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap gap-1">
              {transitionTabs.map((tab) => <button key={tab.key} type="button" aria-pressed={transitionFilter === tab.key} onClick={() => setTransitionFilter(tab.key)} className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition ${transitionFilter === tab.key ? "bg-[#6957f5] text-white" : "bg-[#f5f5f8] text-[#5b5c66] hover:bg-[#ececf2]"}`}>
                {tab.label}
                <span className={`rounded-full px-1.5 py-0.5 text-[10px] ${transitionFilter === tab.key ? "bg-white/20" : "bg-white text-[#91929c]"}`}>{tab.count}</span>
              </button>)}
            </div>
            <select aria-label="Filter transitions by dependency" value={checkFilter} onChange={(event) => setCheckFilter(event.target.value)} className="h-8 w-[190px] shrink-0 rounded-lg border border-[#e4e4eb] bg-white px-2 text-[11px] font-semibold text-[#4f5059]">
              <option value="">Every dependency</option>
              {checkNames.map((name) => <option key={name} value={name}>{labelFor(name)}</option>)}
            </select>
          </div>
        </div>
      </div>
      {filteredEvents.length === 0 ? <p className="px-4 py-8 text-center text-xs text-[#999aa4]">{events.length === 0 ? "No transitions recorded yet." : "No transition matches this filter."}</p> : <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] border-collapse text-left text-xs">
          <thead><tr className="border-b border-[#f0f0f3] text-[10px] font-bold uppercase tracking-[.08em] text-[#92939d]"><th className="px-4 py-2">When</th><th className="px-4 py-2">Dependency</th><th className="px-4 py-2">Change</th><th className="px-4 py-2">Lasted</th><th className="px-4 py-2">Detail</th></tr></thead>
          <tbody>{filteredEvents.map((event) => {
            const duration = eventDurations.get(event.id);
            const ongoing = duration == null;
            const shown = ongoing ? Math.max(0, (now - new Date(event.created_at).getTime()) / 1000) : duration;
            return <tr key={event.id} className="border-b border-[#f5f5f7] last:border-0">
              <td className="whitespace-nowrap px-4 py-2.5 text-[#777883]" title={new Date(event.created_at).toLocaleString()}>{healthAgo(event.created_at, now)}</td>
              <td className="px-4 py-2.5 font-semibold text-[#3d3e47]">{labelFor(event.check_name)}</td>
              <td className="whitespace-nowrap px-4 py-2.5"><Badge tone={healthTone(event.status)} dot>{event.previous_status ? `${event.previous_status} → ${event.status}` : event.status}</Badge></td>
              <td className="whitespace-nowrap px-4 py-2.5 text-[#777883]">{ongoing ? `for ${healthDuration(shown)}` : healthDuration(shown)}</td>
              <td className="px-4 py-2.5 text-[#777883]">{event.summary || "-"}</td>
            </tr>;
          })}</tbody>
        </table>
      </div>}
      <div className="border-t border-[#f0f0f3] px-4 py-2 text-[10px] text-[#a0a1aa]">Showing {filteredEvents.length} of {events.length} recorded transition{events.length === 1 ? "" : "s"}.</div>
    </section>
  </div>;
}

function PlatformAdmin({ token, user, onSignOut, notify, initialPage = "overview", onNavigate }) {  const [active, setActive] = useState(initialPage);  const [mobileOpen, setMobileOpen] = useState(false);  const [overview, setOverview] = useState(null);  const [users, setUsers] = useState([]);  const [companies, setCompanies] = useState([]);  const [stores, setStores] = useState([]);  const [subscriptions, setSubscriptions] = useState([]);  const [plans, setPlans] = useState([]);
  const [planFeatureCatalog, setPlanFeatureCatalog] = useState([]);  const [activities, setActivities] = useState([]);  const [attention, setAttention] = useState(null);  const [health, setHealth] = useState(null);  const [loading, setLoading] = useState(true);  const [error, setError] = useState("");  const load = async () => {    setLoading(true);    setError("");    try {      const [overviewRow, usersRows, companyRows, storeRows, subscriptionRows, planRows, activityRows, attentionRow, healthRow, featureRows] = await Promise.all([        api.adminOverview(token),        api.adminUsers(token),        api.adminCompanies(token),        api.adminStores(token),        api.adminSubscriptions(token),        api.adminPlans(token),        api.adminActivity(token, { limit: 100 }),
        api.adminAttention(token),        api.adminSystemHealth(token).catch(() => null),        api.planFeatures().catch(() => []),      ]);      setOverview(overviewRow);      setUsers(usersRows);      setCompanies(companyRows);      setStores(storeRows);      setSubscriptions(subscriptionRows);      setPlans(planRows);      setPlanFeatureCatalog(featureRows || []);      setActivities(activityRows);      setAttention(attentionRow);      setHealth(healthRow);    } catch (requestError) {      setError(requestError.message || "Could not load admin data");    } finally {      setLoading(false);    }  };  useEffect(() => { load(); }, [token]);  const navigate = (page) => { setActive(page); onNavigate?.(page); };const updateUser = async (id, body) => { try { await api.adminUpdateUser(token, id, body); notify("User updated"); await load(); } catch (requestError) { setError(requestError.message); } };const updateCompany = async (id, body) => { try { await api.adminUpdateCompany(token, id, body); notify("Company status updated"); await load(); } catch (requestError) { setError(requestError.message); } };const updateStore = async (id, body) => { try { await api.adminUpdateStore(token, id, body); notify("Store status updated"); await load(); } catch (requestError) { setError(requestError.message); } };const savePlan = async (request) => { try { if (request.create) { await api.adminCreatePlan(token, request); notify("Plan created"); } else { await api.adminUpdatePlan(token, request.code, request); notify("Plan updated"); } await load(); } catch (requestError) { setError(requestError.message || "Could not save plan"); throw requestError; } };const content = { agents: <AgentTeam token={token} notify={notify} onNavigate={navigate} ui={{ AdminPageHeader, Badge, Button, Dropdown, Field, Modal }} />, overview: <AdminOverview overview={overview} companies={companies} activities={activities} attention={attention} health={health} onNavigate={navigate} loading={loading} />, funnel: <AdminFunnel token={token} />, journeys: <AdminJourneys token={token} />, analytics: <AdminSalesAnalytics token={token} />, retention: <AdminRetention token={token} />, attention: <AdminAttention token={token} onNavigate={navigate} />, health: <AdminSystemHealth token={token} notify={notify} onNavigate={navigate} />, search: <AdminSearch token={token} onNavigate={navigate} />, users: <AdminUsers users={users} onUpdate={updateUser} loading={loading} token={token} canManage={user?.platform_role === "super_admin"} />, contacts: <AdminContacts token={token} notify={notify} onNavigate={navigate} />, companies: <AdminCompanies companies={companies} onUpdate={updateCompany} loading={loading} token={token} />, stores: <AdminStores stores={stores} onUpdate={updateStore} loading={loading} />, subscriptions: <AdminSubscriptions subscriptions={subscriptions} plans={plans} token={token} notify={notify} loading={loading} onRefresh={load} canManage={user?.platform_role === "super_admin"} />, "billing-payments": <AdminBillingPayments token={token} />, plans: <AdminPlans plans={plans} featureCatalog={planFeatureCatalog} onSave={savePlan} loading={loading} canManage={user?.platform_role === "super_admin"} />, payments: <AdminPayments token={token} notify={notify} user={user} />, mailing: <AdminMailing token={token} user={user} notify={notify} onNavigate={navigate} />, settings: <AdminSettings token={token} user={user} notify={notify} />, audit: <AdminAudit token={token} />, support: <AdminSupportInsights token={token} notify={notify} />, help: <AdminHelpContent token={token} notify={notify} />, guides: <AdminGuides token={token} notify={notify} /> }[active] || <AdminOverview overview={overview} companies={companies} activities={activities} attention={attention} health={health} onNavigate={navigate} loading={loading} />;  return <div className="min-h-screen bg-[#fafafd] text-[#202128]"><AdminSidebar active={active} onNavigate={navigate} onSignOut={onSignOut} user={user} /><AdminMobileMenu active={active} open={mobileOpen} onClose={() => setMobileOpen(false)} onNavigate={navigate} /><div className="lg:pl-[252px]"><AdminHeader active={active} onMenu={() => setMobileOpen(true)} onSignOut={onSignOut} user={user} /><main>{error && <div className="mx-auto max-w-[1460px] px-5 pt-5 lg:px-8"><p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs text-[#c2564b]">{error}</p></div>}{content}</main></div></div>;}

export { ThemeProvider, ThemeToggle };
export default PlatformAdmin;
