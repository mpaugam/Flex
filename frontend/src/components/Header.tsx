import { useEffect, useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { formatDay } from "../format";
import { navigate, usePath } from "../router";
import { strings } from "../strings";
import type { ReminderStatus } from "../types";
import BicepsIcon from "./BicepsIcon";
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
        <span className={styles.mark}>
          <BicepsIcon className={styles.logo} />
        </span>
        {strings.appName}
      </a>
      <nav className={styles.actions}>
        <div className={styles.nav}>
          {NAV.map(([to, key]) => (
            <a
              key={to}
              href={to}
              className={styles.navLink}
              aria-current={path === to ? "page" : undefined}
              onClick={go(to)}
            >
              {strings.nav[key]}
            </a>
          ))}
        </div>
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          <PlusIcon />
          <span className={styles.addLabel}>{strings.nav.add}</span>
        </button>
        <span className={styles.divider} aria-hidden="true" />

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
              <h2 className={`eyebrow ${styles.panelTitle}`}>{strings.notifications.title}</h2>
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
                  <span className={styles.noteBody}>
                    <span>
                      <strong className="tabular">{toReview}</strong>{" "}
                      {toReview === 1 ? strings.notifications.reviewOne : strings.notifications.review}
                    </span>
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
              <div className={styles.who}>
                <span className={styles.whoAvatar} aria-hidden="true">
                  {user?.username.slice(0, 1).toUpperCase()}
                </span>
                <span>
                  <span className={styles.whoName}>{user?.username}</span>
                  {user?.is_admin && <span className={styles.whoRole}> · {strings.account.admin}</span>}
                </span>
              </div>
              <hr className="menu-sep" />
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
              <hr className="menu-sep" />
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
      <span className={styles.noteBody}>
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
    <button className="menu-item" onClick={onClick}>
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
