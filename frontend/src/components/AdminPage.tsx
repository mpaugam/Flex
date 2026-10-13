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
    <main className={styles.page}>
      <h1 className={styles.title}>{strings.admin.title}</h1>

      <section className={`card ${styles.section}`}>
        <h2>{strings.admin.registration}</h2>
        <div className={styles.row}>
          <div className="field-hint">{strings.admin.registrationHint}</div>
          <div className={styles.control}>
            <div className={styles.segmented} role="radiogroup">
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
      </section>

      <section className={`card ${styles.section}`}>
        <h2>{strings.admin.accounts}</h2>
        {users.map((u) => (
          <div key={u.id} className={styles.row}>
            <div>
              <div className={styles.label}>
                {u.username}
                {u.id === user.id && ` (${strings.admin.you})`}
                {u.is_admin && ` · ${strings.admin.admin}`}
              </div>
              <div className="field-hint">
                {strings.admin.since} {formatDay(u.created_at.slice(0, 10))}
              </div>
            </div>
            {u.id !== user.id &&
              (confirming?.id === u.id ? (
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
              ))}
          </div>
        ))}
        {confirming && (
          <p className="error">{strings.admin.confirm.replace("{name}", confirming.username)}</p>
        )}
      </section>

      <section className={`card ${styles.section}`}>
        <h2>{strings.admin.backups}</h2>
        <div className="field-hint">{strings.admin.backupsHint}</div>
        {backups.length === 0 && <p className="field-hint">{strings.admin.noBackups}</p>}
        {backups.map((b) => (
          <div key={b.name} className={styles.row}>
            <span className="tabular">{b.name}</span>
            <span className="field-hint tabular">{(b.size / 1024 / 1024).toFixed(1)} MB</span>
          </div>
        ))}
      </section>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </main>
  );
}
