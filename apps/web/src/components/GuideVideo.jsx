import { useEffect, useRef, useState } from "react";
import { guideVideo } from "../lib/guideVideos";
import { getStoredLanguage } from "../lib/i18n";

// The one-minute video of a guide. Many shops watch with the sound off, so the
// words are always on, in the reader's language. They sit under the picture: on
// top of it they would hide the very button being taught. Fullscreen has no room
// underneath, so there the browser's own captions take over.
export function GuideVideo({ slug, language, autoPlay = false, className = "" }) {
  const video = guideVideo(slug);
  const ref = useRef(null);
  const [line, setLine] = useState("");
  const chosen = language || getStoredLanguage();

  useEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const tracks = [...element.textTracks];
    const active = tracks.find((track) => track.language === chosen) || tracks[0];
    const show = () => {
      const full = document.fullscreenElement === element;
      for (const track of tracks) track.mode = track === active ? (full ? "showing" : "hidden") : "disabled";
    };
    const read = () => setLine([...(active?.activeCues || [])].map((cue) => cue.text).join(" "));
    show();
    read();
    active?.addEventListener("cuechange", read);
    document.addEventListener("fullscreenchange", show);
    return () => {
      active?.removeEventListener("cuechange", read);
      document.removeEventListener("fullscreenchange", show);
    };
  }, [chosen, slug]);

  if (!video) return null;
  return (
    <div className={`overflow-hidden rounded-2xl bg-[#17181c] ${className}`}>
      <video ref={ref} key={slug} controls playsInline autoPlay={autoPlay} preload="metadata" poster={video.poster} className="guide-video block aspect-video w-full">
        <source src={video.src} type="video/mp4" />
        <track kind="captions" srcLang="en" label="English" src={video.captions.en} />
        <track kind="captions" srcLang="km" label="ខ្មែរ" src={video.captions.km} />
      </video>
      <p lang={chosen} data-testid="guide-video-caption" className="flex min-h-[3.75rem] items-center justify-center px-4 py-2 text-center text-sm font-semibold leading-6 text-white sm:text-base">{line}</p>
    </div>
  );
}
