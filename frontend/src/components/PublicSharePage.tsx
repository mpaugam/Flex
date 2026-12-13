import { useEffect, useState } from "react";

import { api } from "../api";
import { formatDay } from "../format";
import { strings } from "../strings";
import type { PublicShare } from "../types";
import BicepsIcon from "./BicepsIcon";
import styles from "./PublicSharePage.module.css";

/** What someone opening a share link sees: the shared media only, no account. */
export default function PublicSharePage({ token }: { token: string }) {
  const [share, setShare] = useState<PublicShare | null>(null);
  const [gone, setGone] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    api
      .publicShare(token)
      .then(setShare)
      .catch(() => setGone(true));
  }, [token]);

  // A timelapse may still be rendering on first view: wait until the media answers 200.
  useEffect(() => {
    if (!share) return;
    // An image is rendered when it is asked for: no need to fetch it twice.
    if (share.kind !== "timelapse") {
      setReady(true);
      return;
    }
    let cancelled = false;
    let timer = 0;
    const check = async () => {
      const response = await fetch(share.media, { method: "GET" }).catch(() => null);
      if (cancelled) return;
      if (response?.status === 200) setReady(true);
      else if (response?.status === 202) timer = window.setTimeout(check, 3000);
      else setGone(true);
    };
    check();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [share]);

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <span className={styles.mark} aria-hidden="true">
          <BicepsIcon className={styles.logo} />
        </span>
        <h1>{strings.share.publicTitle}</h1>
        {share && (
          <p className="tabular">
            {share.dates.length > 1
              ? `${formatDay(share.dates[0])} – ${formatDay(share.dates[share.dates.length - 1])}`
              : share.dates.map(formatDay).join("")}
          </p>
        )}
      </header>
      {gone ? (
        <p className={styles.message}>{strings.share.publicGone}</p>
      ) : !share || !ready ? (
        <p className={styles.message}>
          {share?.kind === "timelapse" ? strings.share.preparing : strings.viewer.loading}
        </p>
      ) : share.media_type === "video/mp4" ? (
        <video className={`card ${styles.media}`} src={share.media} controls autoPlay loop muted playsInline />
      ) : (
        <img
          className={`card ${styles.media}`}
          src={share.media}
          alt={strings.share.publicTitle}
          onError={() => setGone(true)}
        />
      )}
      <footer className={styles.footer}>
        <BicepsIcon className={styles.footerLogo} />
        {strings.share.sharedWith}
      </footer>
    </main>
  );
}
