// Settings rows for the account: email and email reminders, calendar event, backup and
// restore, and deleting the account.
import { useEffect, useRef, useState, type FormEvent } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { googleCalendarUrl } from "../calendar";
import { strings } from "../strings";
import type { ReminderStatus, RestoreJob, User } from "../types";
import Modal from "./Modal";
import styles from "./SettingsPage.module.css";

type Update = (patch: Parameters<typeof api.updateMe>[0]) => Promise<void>;

export function EmailInput({ user, mailOn, onSave }: { user: User; mailOn: boolean; onSave: Update }) {
  const [value, setValue] = useState(user.email ?? "");
  const [saved, setSaved] = useState(false);
  useEffect(() => setValue(user.email ?? ""), [user.email]);
  return (
    <span className={styles.inline}>
      <input
        className="input"
        type="email"
        autoComplete="email"
        placeholder={mailOn ? "you@example.org" : "—"}
        value={value}
        onChange={(e) => {
          setValue(e.target.value);
          setSaved(false);
        }}
        onBlur={async () => {
          if (value.trim() === (user.email ?? "")) return;
          await onSave({ email: value.trim() });
          setSaved(true);
        }}
      />
      {saved && <span className="field-hint">{strings.settings.emailSaved}</span>}
    </span>
  );
}

export function CalendarButtons({ user }: { user: User }) {
  const [status, setStatus] = useState<ReminderStatus | null>(null);
  useEffect(() => {
    api
      .reminder()
      .then(setStatus)
      .catch(() => {});
  }, [user.reminder_interval]);
  const google = status && googleCalendarUrl(status, window.location.origin);
  return (
    <div className={styles.actions}>
      {google && (
        <a className="btn" href={google} target="_blank" rel="noreferrer noopener">
          {strings.settings.googleCalendar}
        </a>
      )}
      <a className="btn btn-ghost" href={api.calendarUrl} download>
        {strings.settings.icsFile}
      </a>
    </div>
  );
}

export function RestoreBackup() {
  const input = useRef<HTMLInputElement>(null);
  const [upload, setUpload] = useState<number | null>(null);
  const [job, setJob] = useState<RestoreJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (job?.state !== "running") return;
    const timer = window.setTimeout(
      () =>
        api
          .restoreJob(job.id)
          .then(setJob)
          .catch(() => setError(strings.errors.generic)),
      800,
    );
    return () => window.clearTimeout(timer);
  }, [job]);

  async function start(file: File) {
    setError(null);
    setJob(null);
    setUpload(0);
    try {
      setJob(await api.uploadRestore(file, setUpload));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    } finally {
      setUpload(null);
    }
  }

  const running = upload != null || job?.state === "running";
  return (
    <div className={styles.restore}>
      <input
        ref={input}
        type="file"
        accept=".zip,application/zip"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) start(file);
        }}
      />
      <button className="btn" disabled={running} onClick={() => input.current?.click()}>
        {strings.settings.restoreChoose}
      </button>
      {upload != null && (
        <Progress label={strings.settings.restoreUploading} fraction={upload} />
      )}
      {job?.state === "running" && (
        <Progress
          label={`${strings.settings.restoreRunning} ${job.done} / ${job.total}`}
          fraction={job.total ? job.done / job.total : 0}
        />
      )}
      {job?.state === "done" && (
        <p className="field-hint" role="status">
          {strings.settings.restoreDone(job.created_entries, job.updated_entries, job.photos)}
        </p>
      )}
      {job && job.skipped.length > 0 && job.state !== "running" && (
        <details className={styles.skipped}>
          <summary>
            {strings.settings.restoreSkipped} ({job.skipped.length})
          </summary>
          <ul>
            {job.skipped.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </details>
      )}
      {(error || job?.state === "failed") && (
        <p className="error" role="alert">
          {error ?? job?.error}
        </p>
      )}
    </div>
  );
}

function Progress({ label, fraction }: { label: string; fraction: number }) {
  return (
    <div className={styles.progress}>
      <span className="field-hint tabular">
        {label} · {Math.round(fraction * 100)}%
      </span>
      <progress max={1} value={fraction} />
    </div>
  );
}

export function DeleteAccount({ user }: { user: User }) {
  const { setUser } = useAuth();
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.deleteMe(user.has_password ? { password: value } : { username: value });
      setUser(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
      setBusy(false);
    }
  }

  return (
    <>
      <button className={`btn ${styles.danger}`} onClick={() => setOpen(true)}>
        {strings.settings.deleteAccount}
      </button>
      {open && (
        <Modal title={strings.settings.deleteConfirmTitle} onClose={() => setOpen(false)}>
          <form className={styles.confirm} onSubmit={submit}>
            <p className="field-hint">{strings.settings.deleteAccountHint}</p>
            <label className="field">
              <span className="field-label">
                {user.has_password
                  ? strings.settings.deleteConfirmPassword
                  : strings.settings.deleteConfirmUsername}
              </span>
              <input
                className="input"
                type={user.has_password ? "password" : "text"}
                autoComplete={user.has_password ? "current-password" : "off"}
                required
                autoFocus
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className={styles.actions}>
              <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
                {strings.admin.cancel}
              </button>
              <button type="submit" className={`btn ${styles.danger}`} disabled={busy || !value}>
                {strings.settings.deleteButton}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
