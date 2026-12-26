import { useCallback, useEffect, useRef, useState } from "react";
import { Hand, PartyPopper, Play, RotateCcw, Volume2, VolumeX } from "lucide-react";
import { Button } from "./ui";
import { dueTap, guideVideo } from "../lib/guideVideos";
import { getStoredLanguage, translate } from "../lib/i18n";

const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

/**
 * A guide's one-minute video, in two ways:
 *
 * - Watch: an ordinary video. The words sit under the picture, because on top of
 *   it they would hide the very button being taught. Fullscreen has no room
 *   underneath, so there the browser's own captions take over.
 * - Try it yourself: the same film stops at every action and waits until the
 *   viewer taps that control, opens that menu or types that amount. Where and
 *   when comes from the file the filming tool writes beside the video.
 */
export function GuideVideo({ slug, language, className = "" }) {
  const video = guideVideo(slug);
  const ref = useRef(null);
  const [mode, setMode] = useState("choose"); // choose | watch | try | done
  const [taps, setTaps] = useState([]);
  const [done, setDone] = useState(0);
  const [due, setDue] = useState(null);
  const [typed, setTyped] = useState("");
  const [missed, setMissed] = useState(0);
  const [muted, setMuted] = useState(false);
  const [failed, setFailed] = useState(false);
  const [line, setLine] = useState("");
  const chosen = language || getStoredLanguage();
  const t = (key, values) => translate(key, chosen, values);

  useEffect(() => { setMode("choose"); setTaps([]); setDone(0); setDue(null); setFailed(false); setLine(""); }, [slug]);

  useEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const tracks = [...element.textTracks];
    const active = tracks.find((track) => track.language === chosen) || tracks[0];
    const show = () => {
      const full = document.fullscreenElement === element;
      for (const track of tracks) track.mode = track === active ? (full ? "showing" : "hidden") : "disabled";
    };
    const read = () => { const text = [...(active?.activeCues || [])].map((cue) => cue.text).join(" "); if (text) setLine(text); };
    show();
    read();
    active?.addEventListener("cuechange", read);
    document.addEventListener("fullscreenchange", show);
    return () => {
      active?.removeEventListener("cuechange", read);
      document.removeEventListener("fullscreenchange", show);
    };
  }, [chosen, slug]);

  // Stop on the exact picture before the click. `timeupdate` fires four times a
  // second, which would run past it, so the clock is read on every frame.
  useEffect(() => {
    if (mode !== "try" || due) return undefined;
    let frame = 0;
    const look = () => {
      const element = ref.current;
      const tap = element && dueTap(taps, element.currentTime, done);
      if (tap) {
        element.pause();
        element.currentTime = tap.at;
        setTyped("");
        setMissed(0);
        setDue(tap);
        return;
      }
      frame = window.requestAnimationFrame(look);
    };
    frame = window.requestAnimationFrame(look);
    return () => window.cancelAnimationFrame(frame);
  }, [mode, taps, done, due]);

  const play = useCallback((from) => {
    const element = ref.current;
    if (!element) return;
    if (from !== undefined) element.currentTime = from;
    element.play().catch(() => {});
  }, []);

  if (!video) return null;

  const watch = () => { setMode("watch"); setDue(null); play(mode === "done" ? 0 : undefined); };
  const tryIt = async () => {
    // Start inside the tap itself: phones only allow sound that a tap began.
    play(0);
    setFailed(false);
    try {
      const response = taps.length ? null : await fetch(video.taps);
      if (response && !response.ok) throw new Error(String(response.status));
      if (response) setTaps((await response.json()).taps);
      setDone(0);
      setDue(null);
      setMode("try");
    } catch {
      ref.current?.pause();
      setFailed(true);
      setMode("choose");
    }
  };
  const advance = () => { setDue(null); setDone((count) => count + 1); play(); };
  const trying = mode === "try";

  return (
    <div className={`overflow-hidden rounded-2xl bg-[#17181c] text-white ${className}`} data-guide-video={mode}>
      <div className="relative">
        <video ref={ref} key={slug} controls={mode === "watch"} muted={muted} playsInline preload="metadata" poster={video.poster} onPlay={() => setMode((value) => (value === "choose" ? "watch" : value))} onEnded={() => { if (trying) setMode("done"); }} className="guide-video block aspect-video w-full">
          <source src={video.src} type="video/mp4" />
          <track kind="captions" srcLang="en" label="English" src={video.captions.en} />
          <track kind="captions" srcLang="km" label="ខ្មែរ" src={video.captions.km} />
        </video>

        {mode === "choose" && (
          <div lang={chosen} className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-[#17181c] p-4 sm:flex-row">
            <button type="button" onClick={tryIt} className="flex w-full max-w-[300px] items-center gap-3 rounded-2xl bg-[#c4f27c] p-3 text-left text-[#17181c] transition hover:brightness-105 sm:flex-col sm:items-start sm:p-5">
              <Hand size={24} className="shrink-0" />
              <span><span className="block text-base font-extrabold">{t("video.try")}</span><span className="mt-0.5 block text-xs leading-5">{t("video.tryNote")}</span></span>
            </button>
            <button type="button" onClick={watch} className="flex w-full max-w-[300px] items-center gap-3 rounded-2xl border border-white/30 p-3 text-left transition hover:bg-white/10 sm:flex-col sm:items-start sm:p-5">
              <Play size={24} className="shrink-0" />
              <span><span className="block text-base font-extrabold">{t("video.watch")}</span><span className="mt-0.5 block text-xs leading-5 text-[#d5d6dd]">{t("video.watchNote", { time: clock(video.seconds) })}</span></span>
            </button>
          </div>
        )}

        {trying && due && (
          // The whole picture listens, so a tap in the wrong place can say so.
          <div className="absolute inset-0 cursor-pointer" onClick={() => setMissed((count) => count + 1)}>
            <div key={`${done}-${missed}`} className={missed ? "guide-tap-miss absolute inset-0" : "absolute inset-0"}>
              {due.type ? (
                <input
                  autoFocus
                  inputMode="numeric"
                  aria-label={t("video.type", { value: due.type })}
                  placeholder={due.type}
                  value={typed}
                  onClick={(event) => event.stopPropagation()}
                  onChange={(event) => { const value = event.target.value.trim(); setTyped(value); if (value === due.type) advance(); }}
                  className="guide-tap absolute min-h-[28px] rounded-lg border-0 bg-white px-2 text-right text-base font-extrabold text-[#17181c] outline-none placeholder:text-[#b9bac4]"
                  style={{ left: `${due.x}%`, top: `${due.y}%`, width: `${due.w}%`, height: `${due.h}%` }}
                />
              ) : (
                <button
                  type="button"
                  autoFocus
                  aria-label={due[chosen] || due.en}
                  onClick={(event) => { event.stopPropagation(); advance(); }}
                  // Small controls get a finger-sized target around the same centre.
                  className="guide-tap absolute min-h-[30px] min-w-[30px] -translate-x-1/2 -translate-y-1/2 rounded-lg outline-none"
                  style={{ left: `${due.x + due.w / 2}%`, top: `${due.y + due.h / 2}%`, width: `${due.w}%`, height: `${due.h}%` }}
                />
              )}
            </div>
          </div>
        )}

        {mode === "done" && (
          <div lang={chosen} role="status" className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-[#17181c] p-4 text-center">
            <PartyPopper size={30} className="text-[#c4f27c]" />
            <p className="text-xl font-extrabold sm:text-2xl">{t("video.done")}</p>
            <p className="max-w-[420px] text-sm leading-6 text-[#d5d6dd]">{t("video.doneBody", { total: taps.length })}</p>
            <div className="mt-2 flex gap-2"><Button size="sm" onClick={tryIt}><RotateCcw size={13} /> {t("video.again")}</Button><Button size="sm" variant="outline" onClick={watch}><Play size={13} /> {t("video.watch")}</Button></div>
          </div>
        )}
      </div>

      <div lang={chosen} className="flex min-h-[4rem] flex-wrap items-center justify-center gap-x-4 gap-y-2 px-4 py-2.5">
        <p data-testid="guide-video-caption" aria-live="polite" className={`min-w-0 flex-1 basis-[220px] text-center text-sm font-semibold leading-6 sm:text-base ${missed ? "text-[#c4f27c]" : ""}`}>
          {failed ? t("video.failed") : missed ? t("video.miss") : line}
        </p>
        {trying && (
          <div className="flex shrink-0 items-center gap-2 text-xs font-bold">
            <span className="text-[#d5d6dd]">{t("video.step", { n: Math.min(done + 1, taps.length), total: taps.length })}</span>
            {due && <button type="button" onClick={advance} className="rounded-lg border border-white/30 px-2.5 py-1.5 hover:bg-white/10">{t("video.show")}</button>}
            <button type="button" onClick={() => setMuted((value) => !value)} aria-label={muted ? "Sound on" : "Sound off"} className="rounded-lg border border-white/30 p-1.5 hover:bg-white/10">{muted ? <VolumeX size={15} /> : <Volume2 size={15} />}</button>
            <button type="button" onClick={watch} className="rounded-lg px-2 py-1.5 text-[#d5d6dd] hover:bg-white/10">{t("video.stop")}</button>
          </div>
        )}
      </div>
    </div>
  );
}
