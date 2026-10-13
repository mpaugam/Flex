import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { formatDay } from "../format";
import { strings } from "../strings";
import type { AdminUser } from "../types";
import styles from "./SettingsPage.module.css";

export default function AdminPage() {
  const { user } = useAuth();
  const [open, setOpen] = useState<boolean | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [backups, setBackups] = useState<{ name: string; size: number }[]>([]);
  const [confirming, setConfirming] = useState<AdminUser | null>(null);
  const [link, setLink] = useState<{ id: number; url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [settings, list, snapshots] = await Promise.all([
      api.adminSettings(),
      api.adminUsers(),
      api.adminBackups(),
    ]);
    setOpen(settings.registration_open);
    setUsers(list);
    setBackups(snapshots);
  }, []);

  useEffect(() => {
    load().catch(() => setError(strings.errors.generic));
  }, [load]);

  if (!user?.is_admin) return null;
  // Snapshots are named flex-YYYY-MM-DD.db, newest first.
  const lastSnapshot = backups[0]?.name.match(/\d{4}-\d{2}-\d{2}/)?.[0] ?? null;

  async function run(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    }
  }

  return (
    <main className={`${styles.page} ${styles.narrow}`}>
      <h1 className={styles.title}>{strings.admin.title}</h1>

      <div className={styles.stats}>
        <div className={`card ${styles.stat}`}>
          <span className="eyebrow">{strings.admin.accounts}</span>
          <strong className="tabular">{users.length}</strong>
        </div>
        <div className={`card ${styles.stat}`}>
          <span className="eyebrow">{strings.admin.registration}</span>
          <strong>{open == null ? "—" : open ? strings.admin.open : strings.admin.closed}</strong>
        </div>
        <div className={`card ${styles.stat}`}>
          <span className="eyebrow">{strings.admin.lastSnapshot}</span>
          <strong className="tabular">
            {lastSnapshot ? formatDay(lastSnapshot) : "—"}
          </strong>
        </div>
      </div>

      <section className={styles.group}>
        <h2 className={styles.groupTitle}>{strings.admin.registration}</h2>
        <div className={`card ${styles.section}`}>
          <div className={styles.row}>
            <div className="field-hint">{strings.admin.registrationHint}</div>
            <div className={styles.control}>
              <div className="segmented" role="radiogroup">
                {[true, false].map((value) => (
                  <button
                    key={String(value)}
                    role="radio"
                    aria-checked={open === value}
                    onClick={() => run(() => api.setRegistration(value))}
                  >
                    {value ? strings.admin.open : strings.admin.closed}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className={styles.group}>
        <h2 className={styles.groupTitle}>{strings.admin.accounts}</h2>
        <div className={`card ${styles.section}`}>
          {users.map((u) => (
            <div key={u.id} className={styles.row}>
              <div className={styles.person}>
                <span className={styles.smallAvatar} aria-hidden="true">
                  {u.username.slice(0, 1).toUpperCase()}
                </span>
                <div>
                  <div className={styles.label}>
                    {u.username}
                    {u.id === user.id && <span className={styles.muted}> ({strings.admin.you})</span>}
                    {u.is_admin && <span className={styles.role}>{strings.admin.admin}</span>}
                  </div>
                  <div className="field-hint">
                    {strings.admin.since} {formatDay(u.created_at.slice(0, 10))}
                  </div>
                </div>
              </div>
              {u.id !== user.id && (
                <div className={styles.actions}>
                  <button
                    className="btn btn-ghost"
                    title={strings.admin.resetLinkHint}
                    onClick={() =>
                      run(async () => {
                        const out = await api.resetLink(u.id);
                        const url = `${window.location.origin}${out.path}`;
                        setLink({ id: u.id, url });
                        await navigator.clipboard?.writeText(url).catch(() => undefined);
                      })
                    }
                  >
                    {link?.id === u.id ? strings.admin.resetLinkCopied : strings.admin.resetLink}
                  </button>
              {confirming?.id === u.id ? (
                  <div className={styles.actions}>
                    <button className="btn btn-ghost" onClick={() => setConfirming(null)}>
                      {strings.admin.cancel}
                    </button>
                    <button
                      className={`btn ${styles.danger}`}
                      onClick={() =>
                        run(async () => {
                          await api.deleteUser(u.id);
                          setConfirming(null);
                        })
                      }
                    >
                      {strings.admin.confirmButton}
                    </button>
                  </div>
                ) : (
                  <button className="btn btn-ghost" onClick={() => setConfirming(u)}>
                    {strings.admin.remove}
                  </button>
                )}
                </div>
              )}
            </div>
          ))}
          {link && (
            <div className={styles.linkBox}>
              <p className="field-hint">{strings.admin.resetLinkHint}</p>
              <input className="input" readOnly value={link.url} onFocus={(e) => e.target.select()} />
            </div>
          )}
          {confirming && (
            <p className="error">{strings.admin.confirm.replace("{name}", confirming.username)}</p>
          )}
        </div>
      </section>

      <section className={styles.group}>
        <h2 className={styles.groupTitle}>{strings.admin.backups}</h2>
        <div className={`card ${styles.section}`}>
          <p className={`field-hint ${styles.intro}`}>{strings.admin.backupsHint}</p>
          {backups.length === 0 && <p className="field-hint">{strings.admin.noBackups}</p>}
          {backups.map((b) => (
            <div key={b.name} className={styles.row}>
              <span className={`tabular ${styles.mono}`}>{b.name}</span>
              <span className="field-hint tabular">{(b.size / 1024 / 1024).toFixed(1)} MB</span>
            </div>
          ))}
        </div>
      </section>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </main>
  );
}
