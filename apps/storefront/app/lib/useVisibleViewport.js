import { useEffect, useState } from "react";

import { MOBILE_QUERY, visibleViewportBox } from "./viewport";

// Phones are treated as a full-screen sheet, and their visible area is smaller
// than the layout viewport: a floating browser toolbar sits over the bottom, and
// the keyboard covers more. Measuring the visual viewport is the only way to
// keep fixed sheets and launchers on screen in every one of those states.
export function useVisibleViewport() {
  const [state, setState] = useState({ mobile: false, box: null });

  useEffect(() => {
    const query = window.matchMedia?.(MOBILE_QUERY);
    const viewport = window.visualViewport;
    const update = () => {
      const nextMobile = query ? query.matches : window.innerWidth < 640;
      const nextBox = visibleViewportBox(viewport, window.innerHeight);
      // Scroll and keyboard events arrive in bursts; keep the previous state
      // unless something a shopper can see actually moved.
      setState((previous) => (
        previous.mobile === nextMobile &&
        previous.box?.top === nextBox?.top &&
        previous.box?.height === nextBox?.height
          ? previous
          : { mobile: nextMobile, box: nextBox }
      ));
    };
    update();
    query?.addEventListener?.("change", update);
    viewport?.addEventListener?.("resize", update);
    viewport?.addEventListener?.("scroll", update);
    window.addEventListener("resize", update);
    return () => {
      query?.removeEventListener?.("change", update);
      viewport?.removeEventListener?.("resize", update);
      viewport?.removeEventListener?.("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, []);

  return state;
}
