import { useEffect, useState, type FormEvent, type ReactNode } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { strings } from "../strings";
import { getTheme, setTheme, type Theme } from "../theme";
import { formatDay } from "../format";
import type {
  AccessToken,
  AuthConfig,
  ReminderInterval,
  ShareLink,
  TokenScope,
  User,
  WeightUnit,
} from "../types";
import { CalendarButtons, DeleteAccount, EmailInput, RestoreBackup } from "./AccountSettings";
import styles from "./SettingsPage.module.css";

export default function SettingsPage() {
  const { user, setUser, signOut } = useAuth();
  const [theme, setThemeState] = useState<Theme>(getTheme());
  const [error, setError] = useState<string | null>(null);
  const [config, setConfig] = useState<AuthConfig | null>(null);
  useEffect(() => {
    api
      .config()
      .then(setConfig)
      .catch(() => {});
  }, []);
  if (!user) return null;
  const mailOn = config?.password_reset_email ?? false;

  async function update(patch: Parameters<typeof api.updateMe>[0]) {
    setError(null);
    try {
      setUser(await api.updateMe(patch));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    }
  }

  return (
    <main className={styles.page}>
      <h1 className={styles.title}>{strings.settings.title}</h1>
      <div className={styles.layout}>
        <aside className={`card ${styles.profile}`}>
          <span className={styles.bigAvatar} aria-hidden="true">
            {user.username.slice(0, 1).toUpperCase()}
          </span>
          <div className={styles.profileName}>{user.username}</div>
          {user.is_admin && <span className={styles.role}>{strings.account.admin}</span>}
          <div className={styles.profileActions}>
            <button className="btn" onClick={signOut}>
              {strings.nav.signOut}
            </button>
            <button
              className="btn btn-text"
              onClick={async () => {
                await api.logoutAll();
                await signOut().catch(() => undefined);
              }}
            >
              {strings.settings.signOutAll}
            </button>
          </div>
        </aside>
        <div className={styles.groups}>
          <Section title={strings.settings.display}>
            <Row label={strings.settings.units}>
              <Choice<WeightUnit>
                value={user.weight_unit}
                options={[
                  ["kg", "kg"],
                  ["lb", "lb"],
                ]}
                onChange={(weight_unit) => update({ weight_unit })}
              />
            </Row>
            <Row label={strings.settings.theme}>
              <Choice<Theme>
                value={theme}
                options={[
                  ["system", strings.settings.themeSystem],
                  ["light", strings.settings.themeLight],
                  ["dark", strings.settings.themeDark],
                ]}
                onChange={(next) => {
                  setTheme(next);
                  setThemeState(next);
                }}
              />
            </Row>
          </Section>

          <Section title={strings.settings.profile}>
            <Row label={strings.settings.height} hint={strings.settings.heightHint}>
              <HeightInput user={user} onSave={(height_cm) => update({ height_cm })} />
            </Row>
            <Row label={strings.settings.reminder} hint={strings.settings.reminderHint}>
              <select
                className="input"
                value={user.reminder_interval}
                onChange={(e) => update({ reminder_interval: e.target.value as ReminderInterval })}
              >
                {(["weekly", "biweekly", "monthly", "off"] as ReminderInterval[]).map((r) => (
                  <option key={r} value={r}>
                    {strings.settings.reminders[r]}
                  </option>
                ))}
              </select>
            </Row>
            {user.reminder_interval !== "off" && (
              <Row label={strings.settings.calendar} hint={strings.settings.calendarHint} wide>
                <CalendarButtons user={user} />
              </Row>
            )}
          </Section>

          <Section title={strings.settings.email}>
            <Row
              label={strings.settings.email}
              hint={mailOn ? strings.settings.emailHint : strings.settings.emailNoServer}
              wide
            >
              <EmailInput user={user} mailOn={mailOn} onSave={update} />
            </Row>
            {mailOn && (
              <Row
                label={strings.settings.emailReminders}
                hint={
                  user.email
                    ? strings.settings.emailRemindersHint
                    : strings.settings.emailRemindersNeedEmail
                }
              >
                <Choice<"on" | "off">
                  value={user.email_reminders ? "on" : "off"}
                  options={[
                    ["on", strings.settings.on],
                    ["off", strings.settings.reminders.off],
                  ]}
                  disabled={!user.email}
                  onChange={(v) => update({ email_reminders: v === "on" })}
                />
              </Row>
            )}
          </Section>

          {user.has_password && (
            <Section title={strings.settings.password}>
              <PasswordForm onDone={setUser} />
            </Section>
          )}

          <Section title={strings.settings.data}>
            <Row label={strings.settings.export} hint={strings.settings.exportHint}>
              <a className="btn" href={api.backupUrl} download>
                {strings.settings.download}
              </a>
            </Row>
            <p className="field-hint">{strings.settings.backupTips}</p>
            <Row label={strings.settings.restore} hint={strings.settings.restoreHint} wide>
              <RestoreBackup />
            </Row>
          </Section>

          <ShareLinks enabled={config?.share_links_enabled ?? false} />

          <AccessTokens />

          <Section title={strings.settings.deleteAccount}>
            <Row label={strings.settings.deleteAccount} hint={strings.settings.deleteAccountHint}>
              <DeleteAccount user={user} />
            </Row>
          </Section>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
        </div>
      </div>
    </main>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.group}>
      <h2 className={styles.groupTitle}>{title}</h2>
      <div className={`card ${styles.section}`}>{children}</div>
    </section>
  );
}

function Row({
  label,
  hint,
  wide = false,
  children,
}: {
  label: string;
  hint?: string;
  /** For controls wider than a select: buttons side by side, an email field. */
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={styles.row}>
      <div>
        <div className={styles.label}>{label}</div>
        {hint && <div className="field-hint">{hint}</div>}
      </div>
      <div className={`${styles.control} ${wide ? styles.wideControl : ""}`}>{children}</div>
    </div>
  );
}

function Choice<T extends string>({
  value,
  options,
  onChange,
  disabled = false,
}: {
  value: T;
  options: [T, string][];
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <div className="segmented" role="radiogroup">
      {options.map(([v, label]) => (
        <button
          key={v}
          role="radio"
          aria-checked={v === value}
          disabled={disabled}
          onClick={() => onChange(v)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function HeightInput({ user, onSave }: { user: User; onSave: (cm: number | null) => void }) {
  const [value, setValue] = useState(user.height_cm != null ? String(user.height_cm) : "");
  return (
    <span className="input-group">
      <input
        className="input tabular"
        type="number"
        inputMode="decimal"
        min={51}
        max={271}
        step={0.5}
        value={value}
        placeholder="—"
        onChange={(e) => setValue(e.target.value)}
        onBlur={() => onSave(value ? Number(value) : null)}
      />
      <span className="input-suffix">cm</span>
    </span>
  );
}

function PasswordForm({ onDone }: { onDone: (user: User) => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      const { user } = await api.changePassword(current, next);
      onDone(user);
      setCurrent("");
      setNext("");
      setMessage({ ok: true, text: strings.settings.passwordChanged });
    } catch (e) {
      setMessage({ ok: false, text: e instanceof ApiError ? e.message : strings.errors.generic });
    }
  }

  return (
    <form className={styles.password} onSubmit={submit}>
      <label className="field">
        <span className="field-label">{strings.settings.currentPassword}</span>
        <input
          className="input"
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
      </label>
      <label className="field">
        <span className="field-label">{strings.settings.newPassword}</span>
        <input
          className="input"
          type="password"
          autoComplete="new-password"
          minLength={8}
          required
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
      </label>
      <button className="btn" type="submit">
        {strings.settings.changePassword}
      </button>
      {message && <p className={message.ok ? "field-hint" : "error"}>{message.text}</p>}
    </form>
  );
}

function ShareLinks({ enabled }: { enabled: boolean }) {
  const [links, setLinks] = useState<ShareLink[]>([]);

  const load = () =>
    api
      .shares()
      .then(setLinks)
      .catch(() => {});
  useEffect(() => {
    if (enabled) load();
  }, [enabled]);

  if (!enabled) return null;
  return (
    <Section title={strings.share.list}>
      {links.length === 0 && <p className="field-hint">{strings.share.none}</p>}
      {links.map((link) => (
        <Row
          key={link.id}
          label={link.summary}
          hint={`${strings.share.expiresOn} ${formatDay(link.expires_at.slice(0, 10))}`}
        >
          <div className={styles.actions}>
            <button
              className="btn btn-ghost"
              onClick={() => navigator.clipboard?.writeText(`${window.location.origin}${link.url}`)}
            >
              {strings.share.copy}
            </button>
            <button className="btn" onClick={() => api.revokeShare(link.id).then(load)}>
              {strings.share.revoke}
            </button>
          </div>
        </Row>
      ))}
    </Section>
  );
}

const TOKEN_EXPIRY: [string, number | null][] = [
  ["never", null],
  ["30", 30],
  ["90", 90],
  ["365", 365],
];

/** Personal access tokens: create (the token is shown once), list and revoke. */
function AccessTokens() {
  const [tokens, setTokens] = useState<AccessToken[]>([]);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<TokenScope[]>(["read"]);
  const [expiry, setExpiry] = useState("never");
  const [created, setCreated] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    api
      .accessTokens()
      .then(setTokens)
      .catch(() => {});
  useEffect(() => {
    load();
  }, []);

  const toggle = (scope: TokenScope, on: boolean) =>
    setScopes((current) => (on ? [...current, scope] : current.filter((s) => s !== scope)));

  async function create(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const days = TOKEN_EXPIRY.find(([key]) => key === expiry)?.[1] ?? null;
      const result = await api.createAccessToken({ name: name.trim(), scopes, expires_in_days: days });
      setCreated(result.token);
      setCopied(false);
      setName("");
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    }
  }

  const scopeText = (token: AccessToken) =>
    token.scopes.map((s) => (s === "read" ? strings.tokens.scopeRead : strings.tokens.scopeWrite)).join(", ");
  const day = (iso: string | null) => (iso ? formatDay(iso.slice(0, 10)) : null);

  return (
    <Section title={strings.tokens.title}>
      <p className="field-hint">{strings.tokens.intro}</p>
      {created && (
        <div className={styles.newToken} role="status">
          <p>{strings.tokens.created}</p>
          <code className={styles.tokenValue}>{created}</code>
          <div className={styles.actions}>
            <button
              className="btn"
              onClick={() => navigator.clipboard?.writeText(created).then(() => setCopied(true))}
            >
              {copied ? strings.tokens.copied : strings.tokens.copy}
            </button>
            <button className="btn btn-ghost" onClick={() => setCreated(null)}>
              {strings.tokens.done}
            </button>
          </div>
        </div>
      )}
      {tokens.length === 0 && <p className="field-hint">{strings.tokens.none}</p>}
      {tokens.map((token) => (
        <Row
          key={token.id}
          label={token.name}
          hint={[
            `${token.prefix}…`,
            scopeText(token),
            strings.tokens.lastUsed(day(token.last_used_at)),
            token.expires_at ? strings.tokens.expiresOn(day(token.expires_at)!) : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        >
          <button className="btn" onClick={() => api.revokeAccessToken(token.id).then(load)}>
            {strings.tokens.revoke}
          </button>
        </Row>
      ))}
      <form className={styles.tokenForm} onSubmit={create}>
        <label className="field">
          <span className="field-label">{strings.tokens.name}</span>
          <input
            className="input"
            value={name}
            maxLength={64}
            placeholder={strings.tokens.namePlaceholder}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <fieldset className={styles.tokenScopes}>
          <legend className="field-label">{strings.tokens.scopes}</legend>
          <label className={styles.inline}>
            <input
              type="checkbox"
              checked={scopes.includes("read")}
              onChange={(e) => toggle("read", e.target.checked)}
            />
            {strings.tokens.read}
          </label>
          <label className={styles.inline}>
            <input
              type="checkbox"
              checked={scopes.includes("measurements:write")}
              onChange={(e) => toggle("measurements:write", e.target.checked)}
            />
            {strings.tokens.write}
          </label>
        </fieldset>
        <div className="field">
          <span className="field-label">{strings.tokens.expires}</span>
          <Choice
            value={expiry}
            options={TOKEN_EXPIRY.map(([key, days]) => [key, days ? strings.tokens.days(days) : strings.tokens.never])}
            onChange={setExpiry}
          />
        </div>
        <button className="btn btn-primary" type="submit" disabled={!name.trim() || scopes.length === 0}>
          {strings.tokens.create}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </Section>
  );
}
