import { useState, useEffect, useRef, useContext, useMemo, useCallback, createContext } from "react";
import { createPortal } from "react-dom";
import { Check, ChevronDown, Eye, EyeOff, SunMedium, Moon, X } from "lucide-react";
import { Listbox } from "@headlessui/react";
import { api } from "../api";
import { formatDateWith, formatTimeWith, getDateFormatConfig, subscribeDateFormat, toDate } from "../lib/dateFormat";
import { THEME_STORAGE_KEY, normalizeTheme, readAccessToken, readStoredTheme, writeStoredTheme } from "../lib/themeStorage";

// Kept for backwards compatibility with existing importers.
const STORAGE_KEY = THEME_STORAGE_KEY;

const SELECT_TRIGGER = "h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-base text-[#292a31] dark:border-[#363740] dark:bg-[#1f2025] dark:text-[#e4e4e8] sm:text-sm";

function Dropdown({ value, onChange, options = [], placeholder = "Select", disabled = false, triggerClass = SELECT_TRIGGER, chevron = true, panel = "", align = "left" }) {
  const current = options.find((option) => String(option.value) === String(value));
  return (
    <div className="relative">
      <Listbox value={value} onChange={onChange} disabled={disabled}>
        <Listbox.Button className={`group flex min-w-0 items-center justify-between gap-2 outline-none transition ${disabled ? "cursor-not-allowed opacity-50" : ""} ${triggerClass}`}>
          <span className={`${current ? "" : "opacity-60"} truncate`}>{current ? current.label : placeholder}</span>
          {chevron && <ChevronDown size={13} className="shrink-0 text-[#92939d] transition-transform duration-150 group-data-[open]:rotate-180" />}
        </Listbox.Button>
        <Listbox.Options transition anchor={{ to: align === "right" ? "bottom end" : "bottom start", gap: 6 }} className={`z-[60] max-h-64 w-max min-w-[180px] max-w-[min(92vw,340px)] overflow-auto rounded-xl border border-[#e6e6ed] bg-white p-1 shadow-[0_18px_44px_rgba(20,21,28,.16)] transition duration-100 ease-out data-[closed]:opacity-0 dark:border-[#363740] dark:bg-[#232429] ${panel}`}>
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
      </Listbox>
    </div>
  );
}

const ThemeContext = createContext({ theme: "light", toggleTheme: () => {}, applyUserTheme: () => {} });

const useTheme = () => useContext(ThemeContext);

// Re-renders the calling component when the company's date/time format changes,
// and exposes bound formatters so a view never has to know the raw config.
function useDateFormat() {
  const [config, setConfig] = useState(getDateFormatConfig);
  useEffect(() => subscribeDateFormat(() => setConfig(getDateFormatConfig())), []);
  return useMemo(() => ({
    dateFormat: config.dateFormat,
    timeFormat: config.timeFormat,
    formatDate: (value) => formatDateWith(value, config.dateFormat),
    formatTime: (value) => formatTimeWith(value, config.timeFormat),
    formatDateTime: (value) => {
      const date = toDate(value);
      if (!date) return "";
      if (!config.dateFormat && !config.timeFormat) return date.toLocaleString();
      return `${formatDateWith(date, config.dateFormat)} ${formatTimeWith(date, config.timeFormat)}`;
    },
  }), [config]);
}

function ThemeProvider({ children }) {  const [theme, setTheme] = useState(() => readStoredTheme(() => window.localStorage) || "light");  const applyUserTheme = useCallback((value) => {    const next = normalizeTheme(value);    if (!next) return;    setTheme(next);    writeStoredTheme(next, () => window.localStorage);  }, []);  const persistUserTheme = useCallback((next) => {    /* The token may be in localStorage ("remember me") or sessionStorage, so read both or the server preference silently goes stale and wins on refresh. */    const token = readAccessToken(() => window.localStorage, () => window.sessionStorage);    if (token) api.updatePreferences(token, { theme: next }).catch(() => { /* best effort */ });  }, []);  const toggleTheme = useCallback(() => {    const next = theme === "dark" ? "light" : "dark";    setTheme(next);    writeStoredTheme(next, () => window.localStorage);    persistUserTheme(next);  }, [theme, persistUserTheme]);  useEffect(() => {    const root = document.documentElement;    if (theme === "dark") {      root.classList.add("dark");    } else {      root.classList.remove("dark");    }  }, [theme]);  const value = useMemo(() => ({ theme, toggleTheme, applyUserTheme }), [theme, toggleTheme, applyUserTheme]);  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;}

function ThemeToggle() {  const { theme, toggleTheme } = useTheme();  return <button type="button" aria-label="Toggle dark mode" title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"} onClick={toggleTheme} className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#70717a] transition hover:bg-[#f0f0f5] hover:text-[#272831] dark:text-[#9a9aa4] dark:hover:bg-[#2a2b32] dark:hover:text-[#e4e4e8]">{theme === "dark" ? <SunMedium size={17} /> : <Moon size={17} />}</button>;}

const money = (value, currency = "USD") => {  const amount = Number(value) || 0;  if (currency === "KHR") return `${Math.round(amount * 4000).toLocaleString()}៛`;  return `$${amount.toFixed(2)}`;};

function formatCurrencyAmount(value, code = "USD") {  const amount = Number(value) || 0;  const format = (options) => amount.toLocaleString("en-US", options);  if (code === "KHR") return `${Math.round(amount).toLocaleString("en-US")}៛`;  if (code === "THB") return `฿${format({ minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;  return `$${format({ minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;}

function amountForCurrency(value, currencyCode, rates, baseCurrency = "USD") {  if (currencyCode === baseCurrency) return Number(value) || 0;  const direct = rates.find((item) => item.base_currency_code === baseCurrency && item.quote_currency_code === currencyCode && item.is_active);  if (direct) return (Number(value) || 0) * Number(direct.rate);  const inverse = rates.find((item) => item.base_currency_code === currencyCode && item.quote_currency_code === baseCurrency && item.is_active);  if (inverse) return (Number(value) || 0) / Number(inverse.rate);  return null;}

function amountToBaseCurrency(value, currencyCode, rates, baseCurrency = "USD") {  if (currencyCode === baseCurrency) return Number(value) || 0;  const direct = rates.find((item) => item.base_currency_code === baseCurrency && item.quote_currency_code === currencyCode && item.is_active);  if (direct) return (Number(value) || 0) / Number(direct.rate);  const inverse = rates.find((item) => item.base_currency_code === currencyCode && item.quote_currency_code === baseCurrency && item.is_active);  if (inverse) return (Number(value) || 0) * Number(inverse.rate);  return null;}

function adminStatusTone(active) {  return active ? "green" : "red";}

function Button({ children, variant = "primary", size = "md", className = "", ...props }) {  const variants = {    primary: "bg-[#6957f5] text-white shadow-[0_7px_16px_rgba(105,87,245,.2)] hover:bg-[#5845e7]",    dark: "bg-[#17181c] text-white hover:bg-[#2d2e34]",    soft: "bg-[#f0efff] text-[#5b4be3] hover:bg-[#e7e4ff]",    outline: "border border-[#dedee7] bg-white text-[#282930] hover:border-[#bdbbc9] hover:bg-[#fafafd]",    "outline-dark": "border border-[#4a4b51] bg-transparent text-white hover:border-[#5c5d66] hover:bg-[#303137]",    ghost: "text-[#696a74] hover:bg-[#f2f2f6] hover:text-[#24252b]",    danger: "bg-[#fff0ee] text-[#d0574b] hover:bg-[#ffe5e2]",    lime: "bg-[#c4f27c] text-[#1b2715] hover:bg-[#b8ea6d]",  };const sizes = {    xs: "h-8 rounded-lg px-2.5 text-xs max-sm:min-h-11",    sm: "h-9 rounded-lg px-3 text-xs max-sm:min-h-11",    md: "h-10 rounded-xl px-4 text-sm max-sm:min-h-11",    lg: "h-12 rounded-xl px-5 text-sm",    icon: "h-9 w-9 rounded-lg p-0 max-sm:h-11 max-sm:w-11",  };  return (    <button className={`inline-flex items-center justify-center gap-2 font-semibold transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${sizes[size]} ${className}`} {...props}>      {children}    </button>  );}

function IconButton({ label, children, className = "", ...props }) {  return (    <button aria-label={label} title={label} className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[#70717a] transition hover:bg-[#f0eff5] hover:text-[#272831] disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-[#70717a] max-sm:h-11 max-sm:w-11 ${className}`} {...props}>      {children}    </button>  );}

function Tooltip({ label, children, className = "" }) {
  const anchorRef = useRef(null);
  const [coords, setCoords] = useState(null);
  const show = () => {
    const node = anchorRef.current;
    if (!node) return;
    const rect = node.getBoundingClientRect();
    setCoords({ top: rect.top - 8, left: rect.left + rect.width / 2 });
  };
  const hide = () => setCoords(null);
  useEffect(() => {
    if (!coords) return undefined;
    const dismiss = () => setCoords(null);
    window.addEventListener("scroll", dismiss, true);
    window.addEventListener("resize", dismiss);
    return () => { window.removeEventListener("scroll", dismiss, true); window.removeEventListener("resize", dismiss); };
  }, [coords]);
  return (
    <span ref={anchorRef} className={`relative inline-flex shrink-0 ${className}`} onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide}>
      {children}
      {coords && createPortal(
        <span role="tooltip" style={{ top: coords.top, left: coords.left }} className="pointer-events-none fixed z-[70] -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-lg bg-[#17181c] px-2.5 py-1.5 text-[11px] font-semibold text-white shadow-[0_10px_24px_rgba(20,21,28,.24)]">
          {label}
        </span>,
        document.body,
      )}
    </span>
  );
}

function Badge({ children, tone = "neutral", dot = false }) {  const tones = {    neutral: "bg-[#f1f1f5] text-[#686974]",    green: "bg-[#edf9e4] text-[#4f8b32]",    yellow: "bg-[#fff6df] text-[#ad7d1c]",    red: "bg-[#fff0ee] text-[#c2564b]",    violet: "bg-[#f0efff] text-[#6555df]",    blue: "bg-[#eaf4ff] text-[#3579b8]",  };const dots = { green: "bg-[#77bb4b]", yellow: "bg-[#dca93c]", red: "bg-[#dc6b60]", violet: "bg-[#7969ec]", blue: "bg-[#63a2d8]", neutral: "bg-[#9899a4]" };  return <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1 text-[11px] font-semibold ${tones[tone]}`}>{dot && <span className={`h-1.5 w-1.5 rounded-full ${dots[tone]}`} />}{children}</span>;}

function Field({ label, hint, type = "text", ...props }) {  const isPassword = type === "password";  const [showPassword, setShowPassword] = useState(false);  const input = <input type={isPassword && showPassword ? "text" : type} className={`h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 text-base text-[#22232a] outline-none transition placeholder:text-[#aaabb4] focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10 sm:text-sm${isPassword ? " pr-10" : ""}`} {...props} />;  return (    <label className="block">      <span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">{label}</span>      {isPassword ? <div className="relative">{input}<button type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((visible) => !visible)} className="absolute right-2.5 top-2.5 flex h-6 w-6 items-center justify-center rounded-md text-[#b0b1ba] transition hover:bg-[#f2f2f6] hover:text-[#6957f5]">{showPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div> : input}      {hint && <span className="mt-1.5 block text-[11px] text-[#92939d]">{hint}</span>}    </label>  );}

function Modal({ open, title, description, onClose, children, width = "max-w-lg", dismissOnBackdrop = true, testId }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-[#17181c]/45 p-0 backdrop-blur-[3px] sm:items-center sm:p-4" onMouseDown={(event) => { if (dismissOnBackdrop && event.target === event.currentTarget) onClose(); }}>
      <div data-testid={testId} className={`max-h-[92dvh] w-full overflow-y-auto rounded-t-2xl bg-white shadow-[0_24px_80px_rgba(20,21,28,.22)] sm:max-h-[92vh] sm:rounded-2xl ${width}`}>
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
}

function Logo({ light = false }) {  const chip = light ? "bg-[#c4f27c]" : "bg-[#17181c] dark:bg-[#c4f27c]";  const ring = light ? "border-[#17181c]" : "border-white dark:border-[#17181c]";  const word = light ? "text-white" : "text-[#17181c] dark:text-white";  return (    <div className="flex items-center gap-2.5">      <div className={`relative flex h-8 w-8 items-center justify-center overflow-hidden rounded-[10px] ${chip}`}>        <span className={`absolute h-3 w-3 rounded-full border-[2.5px] ${ring}`} />        <span className={`absolute -right-0.5 top-1.5 h-3 w-3 rounded-full border-[2.5px] ${ring}`} />      </div>      <span className={`text-[19px] font-extrabold tracking-[-.04em] ${word}`}>chmaba</span>    </div>  );}

function ProductMark({ product, size = "md" }) {  const sizes = { sm: "h-8 w-8 rounded-lg text-[9px]", md: "h-10 w-10 rounded-xl text-[10px]", lg: "h-14 w-14 rounded-2xl text-xs" };  if (product.image) return <img src={product.image} alt={product.name} className={`shrink-0 object-cover ${sizes[size]} overflow-hidden`} />;  return <div className={`flex shrink-0 items-center justify-center font-extrabold tracking-[-.04em] text-[#343039] ${sizes[size]}`} style={{ backgroundColor: product.color }}>{product.letter}</div>;}

export {
  STORAGE_KEY,
  SELECT_TRIGGER,
  Dropdown,
  ThemeContext,
  useTheme,
  useDateFormat,
  ThemeProvider,
  ThemeToggle,
  money,
  formatCurrencyAmount,
  amountForCurrency,
  amountToBaseCurrency,
  adminStatusTone,
  Button,
  IconButton,
  Tooltip,
  Badge,
  Field,
  Modal,
  Logo,
  ProductMark,
};
