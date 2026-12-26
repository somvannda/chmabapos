import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Check, PartyPopper } from "lucide-react";
import { Button } from "./ui";
import { stepText, translate } from "../lib/i18n";
import { SETUP_TOUR, currentHint } from "../lib/setupTour";

// The coach that follows a new merchant onto the other screens. Overview lists
// every step (SetupGuide); here it names one tap at a time and rings the control.
// It reads GET /setup/checklist, so a step only counts once it really happened.
//
// It never blocks the app: the ring lets every click through, and a screen
// without a matching control just offers to go to the right one.

/** Which Settings section to open for a step. Shared with SetupGuide's button. */
export function prepareStep(step) {
  const section = SETUP_TOUR[step?.id]?.section;
  if (!section) return;
  try { sessionStorage.setItem("chmaba.settings.openSection", section); } catch { /* ignore storage failures */ }
  window.dispatchEvent(new CustomEvent("chmaba:open-settings-section", { detail: section }));
}

const LOOK_MS = 300;
const REFRESH_MS = 6000;

function SetupJourney({ checklist, dismissed, onDismiss, onOpenStep, onRefresh, activeView, vertical = "general", language = "en" }) {
  const steps = checklist?.steps || [];
  const total = checklist?.total || 0;
  const completed = checklist?.completed || 0;
  const complete = total > 0 && completed >= total;
  const current = steps.find((step) => step.id === checklist?.next_step_id) || steps.find((step) => !step.done);
  // Overview shows the whole list itself, and a conversation needs its full height.
  const hidden = dismissed || !total || complete || activeView === "dashboard" || activeView === "inbox";
  const [hint, setHint] = useState(null);
  const [box, setBox] = useState(null);
  const scrolledTo = useRef("");
  const seen = useRef({ id: null, title: "" });
  const [justDone, setJustDone] = useState("");
  const t = (key, values) => translate(key, language, values);
  const currentText = stepText(current, language, vertical);

  // Say what was just finished when the next step takes over.
  useEffect(() => {
    if (!current?.id) return;
    if (seen.current.id && seen.current.id !== current.id && steps.find((step) => step.id === seen.current.id)?.done) setJustDone(seen.current.title);
    seen.current = { id: current.id, title: currentText.title };
  }, [current?.id, currentText.title]);

  useEffect(() => {
    if (hidden || !current?.id) { setHint(null); setBox(null); return undefined; }
    const look = () => {
      const found = currentHint(current.id, document);
      setHint(found?.hint.key || null);
      if (!found) { setBox(null); return; }
      const id = `${current.id}:${found.hint.key}`;
      const rect = found.element.getBoundingClientRect();
      if (scrolledTo.current !== id) {
        scrolledTo.current = id;
        if (rect.top < 0 || rect.bottom > window.innerHeight) found.element.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      setBox((previous) => (previous && previous.top === rect.top && previous.left === rect.left && previous.width === rect.width && previous.height === rect.height ? previous : { top: rect.top, left: rect.left, width: rect.width, height: rect.height }));
    };
    look();
    const timer = window.setInterval(look, LOOK_MS);
    window.addEventListener("scroll", look, true);
    return () => { window.clearInterval(timer); window.removeEventListener("scroll", look, true); };
  }, [hidden, current?.id, activeView]);

  // Settings and team changes do not refresh the checklist themselves.
  const refresh = useRef(onRefresh);
  refresh.current = onRefresh;
  useEffect(() => {
    if (hidden) return undefined;
    const timer = window.setInterval(() => { if (!document.hidden) refresh.current?.(); }, REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [hidden]);

  if (dismissed || !total) return null;

  // In the corner on a wide screen. A phone has no spare corner, so the card takes
  // the half of the screen that does not hold the control it points at.
  const lower = !box || box.top + box.height / 2 < window.innerHeight / 2;
  const place = `fixed left-3 right-3 z-[55] rounded-2xl border bg-white p-3.5 shadow-panel sm:bottom-6 sm:left-6 sm:right-auto sm:top-auto sm:w-[310px] sm:p-4 dark:bg-[#1a1b20] ${lower ? "bottom-3" : "top-2"}`;

  if (complete) {
    return createPortal(
      <div data-coach-overlay lang={language} role="status" className={`${place} border-[#c4f27c] dark:border-[#3a4a2a]`}>
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#eff9e5] text-[#4f8b32]"><PartyPopper size={15} /></span>
          <p className="text-sm font-extrabold text-[#3e562b] dark:text-[#c4f27c]">{t("coach.doneTitle")}</p>
        </div>
        <p className="mt-2 text-xs leading-5 text-[#5d5e68] dark:text-[#b6b7c0]">{t("coach.doneBody")}</p>
        <Button size="sm" variant="outline" className="mt-3" onClick={onDismiss}>{t("coach.doneDismiss")}</Button>
      </div>,
      document.body,
    );
  }
  if (hidden) return null;

  return createPortal(
    <>
      {/* The merchant chose another screen: on a phone, offer the way back without covering it. */}
      {!hint && current?.href && <button type="button" data-coach-pill onClick={() => onOpenStep(current)} className="fixed bottom-5 left-4 z-40 inline-flex h-11 max-w-[46vw] items-center gap-1.5 rounded-full border border-[#dcd9fb] bg-white px-4 text-xs font-bold text-[#5b4be3] shadow-panel sm:hidden dark:border-[#3b3866] dark:bg-[#1a1b20] dark:text-[#b9afff]"><span className="truncate">{t("coach.next")} · {completed + 1}/{total}</span> <ArrowRight size={13} className="shrink-0" /></button>}
      {box && <div data-coach-overlay aria-hidden="true" className="pointer-events-none fixed z-[54] rounded-xl ring-4 ring-[#6957f5] motion-safe:animate-pulse" style={{ top: box.top - 5, left: box.left - 5, width: box.width + 10, height: box.height + 10 }} />}
      <div data-coach-overlay lang={language} className={`${place} border-[#dcd9fb] dark:border-[#3b3866] ${hint ? "" : "hidden sm:block"}`}>
        {justDone && <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-[#3f7424] dark:text-[#a5d880]"><Check size={14} /> {t("setup.finished")}: {justDone}</p>}
        <div className="flex items-center justify-between gap-3">
          <p className="text-[11px] font-bold text-[#62636e] dark:text-[#a9aab3]">{t("coach.next")} · {completed + 1}/{total}</p>
          <button type="button" onClick={onDismiss} aria-label={t("coach.dismiss")} className="-m-1 p-1 text-base leading-none text-[#777883] hover:text-[#303139] dark:hover:text-[#e4e4e8]">×</button>
        </div>
        <p className="mt-1 text-sm font-extrabold text-[#202128] dark:text-[#e4e4e8]">{currentText.title}</p>
        <p aria-live="polite" className="mt-1.5 text-xs leading-5 text-[#3d3e47] dark:text-[#d0d0d5]">{hint ? t(hint) : t("coach.elsewhere")}</p>
        {!hint && current?.href && <Button size="sm" className="mt-3" onClick={() => onOpenStep(current)}>{t("coach.goThere")} <ArrowRight size={13} /></Button>}
      </div>
    </>,
    document.body,
  );
}

export { SetupJourney };
