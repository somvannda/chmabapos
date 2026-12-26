import { useState } from "react";
import { ArrowRight, BookOpen, Check, Clock3, Play, Send } from "lucide-react";
import { Button, Modal } from "./ui";
import { GuideVideo } from "./GuideVideo";
import { stepText, translate } from "../lib/i18n";
import { guideForStep, guideVideo } from "../lib/guideVideos";
import { SETUP_TOUR, outlineFor } from "../lib/setupTour";
import { TELEGRAM_CHANNEL_URL } from "../lib/telegram";

/**
 * The first thing a new owner sees on Overview: every setup step, with the next
 * one opened and its taps written out. The coach takes over on the other screens.
 */
export function SetupGuide({ checklist, dismissed, onDismiss, onResume, onOpenStep, vertical = "general", language, onLanguage }) {
  const [openId, setOpenId] = useState(null);
  const [videoSlug, setVideoSlug] = useState(null);
  const steps = checklist?.steps || [];
  const total = checklist?.total || 0;
  const completed = checklist?.completed || 0;
  const t = (key, values) => translate(key, language, values);
  if (!total || completed >= total) return null;

  if (dismissed) {
    return (
      <div data-setup-reminder className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e6e5f3] bg-white px-4 py-3 dark:border-[#33343a] dark:bg-[#1f2025]">
        <p className="text-xs font-semibold text-[#4d4e57] dark:text-[#d0d0d5]">{t("setup.resumeBody")} <span className="text-[#777883] dark:text-[#a9aab3]">{t("setup.done", { done: completed, total })}</span></p>
        <Button size="sm" variant="outline" onClick={onResume}>{t("setup.resume")} <ArrowRight size={13} /></Button>
      </div>
    );
  }

  const next = steps.find((step) => step.id === checklist?.next_step_id) || steps.find((step) => !step.done);
  const open = steps.find((step) => step.id === openId && !step.done) || next;

  return (
    <section aria-label={t("setup.title")} className="mb-7 overflow-hidden rounded-2xl border border-[#dcd9fb] bg-white dark:border-[#3b3866] dark:bg-[#1f2025]" lang={language}>
      <div className="flex flex-wrap items-start justify-between gap-4 bg-[#f6f5ff] px-5 py-5 sm:px-6 dark:bg-[#26243d]">
        <div className="min-w-0 flex-1 basis-[260px]">
          <h2 className="text-xl font-extrabold tracking-[-.03em] text-[#202128] dark:text-[#e4e4e8]">{t("setup.title")}</h2>
          <p className="mt-1 text-sm leading-6 text-[#62636e] dark:text-[#b6b7c0]">{t("setup.subtitle")}</p>
        </div>
        <div className="flex items-center gap-1 rounded-xl bg-white p-1 dark:bg-[#1a1b20]" role="group" aria-label="Language">
          {[["en", "English"], ["km", "ខ្មែរ"]].map(([code, label]) => (
            <button key={code} type="button" lang={code} aria-pressed={language === code} onClick={() => onLanguage(code)} className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${language === code ? "bg-[#6957f5] text-white" : "text-[#62636e] hover:text-[#202128] dark:text-[#b6b7c0]"}`}>{label}</button>
          ))}
        </div>
        <div className="basis-full">
          <p className="text-xs font-bold text-[#4f43c4] dark:text-[#b9afff]">{t("setup.done", { done: completed, total })}</p>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-[#e2dffb] dark:bg-[#3b3866]" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={completed}>
            <div className="h-full rounded-full bg-[#6957f5] transition-[width]" style={{ width: `${Math.round((completed / total) * 100)}%` }} />
          </div>
        </div>
      </div>
      <ol className="divide-y divide-[#eeeef3] dark:divide-[#2c2d33]">
        {steps.map((step, index) => {
          const text = stepText(step, language, vertical);
          const isOpen = open?.id === step.id;
          const tour = SETUP_TOUR[step.id];
          const guide = guideForStep(step.id, vertical);
          return (
            <li key={step.id} className="px-5 py-4 sm:px-6">
              <button type="button" disabled={step.done} aria-expanded={step.done ? undefined : isOpen} onClick={() => setOpenId(step.id)} className="flex w-full items-center gap-3 text-left">
                <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-extrabold ${step.done ? "bg-[#e4f5d6] text-[#3f7424]" : isOpen ? "bg-[#6957f5] text-white" : "bg-[#efeff4] text-[#62636e] dark:bg-[#2c2d33] dark:text-[#b6b7c0]"}`}>{step.done ? <Check size={14} aria-label={t("setup.finished")} /> : index + 1}</span>
                <span className={`min-w-0 flex-1 text-sm font-bold ${step.done ? "text-[#777883] dark:text-[#8d8e98]" : "text-[#202128] dark:text-[#e4e4e8]"}`}>{text.title}</span>
                {!step.done && tour && <span className="hidden shrink-0 items-center gap-1 text-[11px] text-[#777883] sm:inline-flex dark:text-[#a9aab3]"><Clock3 size={12} /> {t("setup.minutes", { n: tour.minutes })}</span>}
              </button>
              {isOpen && !step.done && (
                <div className="mt-3 sm:pl-10">
                  <p className="text-xs leading-5 text-[#62636e] dark:text-[#b6b7c0]">{text.description}</p>
                  <ul className="mt-3 space-y-1.5">
                    {outlineFor(step.id).map((hint) => <li key={hint.key} className="flex gap-2.5 text-xs leading-5 text-[#3d3e47] dark:text-[#d0d0d5]"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[#6957f5]" />{t(hint.key)}</li>)}
                  </ul>
                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    <Button size="sm" onClick={() => onOpenStep(step)}>{t("setup.start")} <ArrowRight size={13} /></Button>
                    {guide && guideVideo(guide.slug) && <Button size="sm" variant="outline" onClick={() => setVideoSlug(guide.slug)}><Play size={13} /> {t("setup.watch")}</Button>}
                    {guide && <a href={guide.path} target="_blank" rel="noopener noreferrer" className="inline-flex h-9 items-center gap-1.5 px-2 text-xs font-bold text-[#5b4be3] hover:underline dark:text-[#b9afff]"><BookOpen size={13} /> {t("setup.guide")}</a>}
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#eeeef3] px-5 py-3 sm:px-6 dark:border-[#2c2d33]">
        <a href={TELEGRAM_CHANNEL_URL} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#5b4be3] hover:underline dark:text-[#b9afff]"><Send size={13} /> {t("setup.telegram")}</a>
        <button type="button" onClick={onDismiss} className="text-xs font-semibold text-[#777883] hover:text-[#303139] dark:text-[#a9aab3] dark:hover:text-[#e4e4e8]">{t("setup.hide")}</button>
      </div>
      <Modal open={Boolean(videoSlug)} onClose={() => setVideoSlug(null)} title={t("setup.watch")} width="max-w-[920px]"><GuideVideo slug={videoSlug} language={language} /></Modal>
    </section>
  );
}
