import { useEffect, useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { formatDay } from "../format";
import { navigate, usePath } from "../router";
import { strings } from "../strings";
import type { ReminderStatus } from "../types";
import Popover from "./Popover";
import styles from "./Header.module.css";

const NAV = [
  ["/", "home"],
  ["/compare", "compare"],
  ["/review", "review"],
] as const;

export default function Header() {
  const { user, signOut } = useAuth();
  const path = usePath();
  const [toReview, setToReview] = useState(0);
  const [reminder, setReminder] = useState<ReminderStatus | null>(null);

  // Notifications are derived from the data: refreshed on navigation and after changes.
  useEffect(() => {
    const refresh = () => {
      api
        .review()
        .then((items) => setToReview(items.length))
        .catch(() => {});
      api
        .reminder()
        .then(setReminder)
        .catch(() => {});
    };
    refresh();
    window.addEventListener("flex:changed", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      window.removeEventListener("flex:changed", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [path]);

  const pending = (reminder?.due ? 1 : 0) + (toReview > 0 ? 1 : 0);
  const go = (to: string) => (event: React.MouseEvent) => {
    event.preventDefault();
    navigate(to);
  };

  return (
    <header className={styles.header}>
      <a className={styles.brand} href="/" onClick={go("/")}>
        <BicepsIcon />
        {strings.appName}
      </a>
      <nav className={styles.actions}>
        {NAV.map(([to, key]) => (
          <a
            key={to}
            href={to}
            className="btn btn-ghost"
            aria-current={path === to ? "page" : undefined}
            onClick={go(to)}
          >
            {strings.nav[key]}
          </a>
        ))}
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          <PlusIcon />
          <span className={styles.addLabel}>{strings.nav.add}</span>
        </button>

        <Popover
          label={strings.notifications.open}
          className={`btn btn-ghost btn-icon ${styles.bell}`}
          button={
            <>
              <BellIcon />
              {pending > 0 && <span className={styles.dot} aria-hidden="true" />}
            </>
          }
        >
          {(close) => (
            <div className={styles.notifications}>
              <h2>{strings.notifications.title}</h2>
              {reminder && <ReminderNote reminder={reminder} close={close} />}
              {toReview > 0 && (
                <button
                  className={styles.note}
                  onClick={() => {
                    close();
                    navigate("/review");
                  }}
                >
                  <span className={styles.noteDot} />
                  <span>
                    <strong className="tabular">{toReview}</strong>{" "}
                    {toReview === 1 ? strings.notifications.reviewOne : strings.notifications.review}
                  </span>
                </button>
              )}
              {!reminder?.due && toReview === 0 && (
                <p className={styles.muted}>{strings.notifications.nothing}</p>
              )}
            </div>
          )}
        </Popover>

        <Popover
          label={strings.account.menu}
          className={styles.avatar}
          button={<span aria-hidden="true">{user?.username.slice(0, 1).toUpperCase()}</span>}
        >
          {(close) => (
            <div className={styles.menu}>
              <p className={styles.who}>{user?.username}</p>
              <MenuItem
                label={strings.nav.settings}
                onClick={() => {
                  close();
                  navigate("/settings");
                }}
              />
              {user?.is_admin && (
                <MenuItem
                  label={strings.account.admin}
                  onClick={() => {
                    close();
                    navigate("/admin");
                  }}
                />
              )}
              <MenuItem
                label={strings.nav.signOut}
                onClick={() => {
                  close();
                  signOut();
                }}
              />
            </div>
          )}
        </Popover>
      </nav>
    </header>
  );
}

function ReminderNote({ reminder, close }: { reminder: ReminderStatus; close: () => void }) {
  if (reminder.interval === "off") {
    return <p className={styles.muted}>{strings.notifications.remindersOff}</p>;
  }
  if (!reminder.due) {
    return reminder.next_due_on ? (
      <p className={styles.muted}>
        {strings.notifications.nextSession}: {formatDay(reminder.next_due_on)}
      </p>
    ) : null;
  }
  return (
    <button
      className={styles.note}
      onClick={() => {
        close();
        navigate("/add");
      }}
    >
      <span className={styles.noteDot} />
      <span>
        <strong>
          {reminder.last_entry_on ? strings.notifications.due : strings.notifications.dueFirst}
        </strong>
        {reminder.last_entry_on && (
          <span className={styles.sub}>
            {strings.notifications.lastSession}: {formatDay(reminder.last_entry_on)}
          </span>
        )}
        {reminder.usual_hour != null && (
          <span className={styles.sub}>{strings.notifications.usualHour(reminder.usual_hour)}</span>
        )}
      </span>
    </button>
  );
}

function MenuItem({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button className={styles.menuItem} onClick={onClick}>
      {label}
    </button>
  );
}

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

function BellIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
      <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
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
