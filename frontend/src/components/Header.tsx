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
        <button
          className="btn btn-ghost"
          aria-current={path === "/import" ? "page" : undefined}
          onClick={() => navigate("/import")}
        >
          {strings.nav.import}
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
