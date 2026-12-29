"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { API } from "@/lib/call";
import { type Link, watchLink } from "@/lib/connection";

// any answer will do, a 502 too: it came over the WiFi
const ping = async (signal: AbortSignal): Promise<void> => {
  await fetch(`${API}/ping`, { signal, cache: "no-store" });
};

/** The tablet's link while the page is in view; a sleeping tablet's timers prove nothing, so waking starts over. */
function useLink(): Link {
  const [link, setLink] = useState<Link>("good");
  useEffect(() => {
    let stop: (() => void) | undefined;
    const watch = (): void => {
      stop?.();
      stop = undefined;
      if (document.hidden) return;
      setLink("good");
      stop = watchLink(ping, setLink);
    };
    watch();
    document.addEventListener("visibilitychange", watch);
    return () => {
      document.removeEventListener("visibilitychange", watch);
      stop?.();
    };
  }, []);
  return link;
}

/** One line over the page's foot: the tablet's WiFi to the PC first, else the barrier's relay (`barrier`: it is down), which moving the tablet does not help. */
export function ConnectionNotice({ barrier = false }: { barrier?: boolean }) {
  const t = useTranslations("shell");
  const link = useLink();
  const text = { slow: t("linkSlow"), lost: t("linkLost"), good: barrier ? t("relayDown") : null };
  return (
    <p className={`link-notice ${link === "slow" ? "" : "bad"}`} role="status">
      {text[link]}
    </p>
  );
}
