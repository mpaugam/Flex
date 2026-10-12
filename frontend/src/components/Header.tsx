import { useEffect, useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { navigate, usePath } from "../router";
import { strings } from "../strings";
import styles from "./Header.module.css";

export default function Header() {
  const { user } = useAuth();
  const path = usePath();
  const [toReview, setToReview] = useState(0);

  // Count of photos that need a look; refreshed on navigation and after changes.
  useEffect(() => {
    const refresh = () =>
      api
        .review()
        .then((items) => setToReview(items.length))
        .catch(() => {});
    refresh();
    window.addEventListener("flex:changed", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("flex:changed", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [path]);

  return (
    <header className={styles.header}>
      <a
        className={styles.brand}
        href="/"
        onClick={(e) => {
          e.preventDefault();
          navigate("/");
        }}
      >
        <BicepsIcon />
        {strings.appName}
      </a>
      <nav className={styles.actions}>
        <button
          className="btn btn-ghost"
          aria-current={path === "/" ? "page" : undefined}
          onClick={() => navigate("/")}
        >
          {strings.nav.home}
        </button>
        <button
          className="btn btn-ghost"
          aria-current={path === "/compare" ? "page" : undefined}
          onClick={() => navigate("/compare")}
        >
          {strings.nav.compare}
        </button>
        <button
          className="btn btn-ghost"
          aria-current={path === "/review" ? "page" : undefined}
          onClick={() => navigate("/review")}
        >
          {strings.nav.review}
          {toReview > 0 && <span className={styles.badge}>{toReview}</span>}
        </button>
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          <PlusIcon />
          <span className={styles.addLabel}>{strings.nav.add}</span>
        </button>
        <button
          className="btn btn-ghost"
          aria-current={path === "/settings" ? "page" : undefined}
          onClick={() => navigate("/settings")}
          title={user?.username}
        >
          {strings.nav.settings}
        </button>
      </nav>
    </header>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

/** Lucide "biceps-flexed" (ISC licence, see public/LICENSE-lucide.txt). */
function BicepsIcon() {
  return (
    <svg
      className={styles.logo}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12.409 13.017A5 5 0 0 1 22 15c0 3.866-4 7-9 7-4.077 0-8.153-.82-10.371-2.462-.426-.316-.631-.832-.62-1.362C2.118 12.723 2.627 2 10 2a3 3 0 0 1 3 3 2 2 0 0 1-2 2c-1.105 0-1.64-.444-2-1" />
      <path d="M15 14a5 5 0 0 0-7.584 2" />
      <path d="M9.964 6.825C8.019 7.977 9.5 13 8 15" />
    </svg>
  );
}
