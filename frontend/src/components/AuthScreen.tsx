import { useEffect, useState, type FormEvent } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { useSearch } from "../router";
import { strings } from "../strings";
import type { AuthConfig } from "../types";
import BicepsIcon from "./BicepsIcon";
import styles from "./AuthScreen.module.css";

export default function AuthScreen() {
  const { setUser } = useAuth();
  const search = useSearch();
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(
    search.get("error") ? strings.auth.ssoFailed : null,
  );
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .config()
      .then(setConfig)
      .catch(() => setError(strings.errors.offline));
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const call = mode === "login" ? api.login : api.register;
      const { user } = await call(username.trim(), password);
      setUser(user);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  const registering = mode === "register";
  return (
    <main className={styles.screen}>
      <aside className={styles.brandPanel}>
        <div className={styles.brand}>
          <span className={styles.mark} aria-hidden="true">
            <BicepsIcon className={styles.logo} />
          </span>
          {strings.appName}
        </div>
        <div className={styles.pitch}>
          <p className={styles.headline}>{strings.tagline}</p>
          <ul className={styles.points}>
            {strings.auth.points.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>
        <Decoration />
      </aside>
      <section className={styles.formPanel}>
        <div className={styles.card}>
          <h1 className={styles.title}>
            {registering ? strings.auth.createAccount : strings.auth.welcome}
          </h1>
          <p className={styles.tagline}>
            {registering ? strings.auth.registerHint : strings.auth.welcomeHint}
          </p>

          <form className={styles.form} onSubmit={submit}>
            <label className="field">
              <span className="field-label">{strings.auth.username}</span>
              <input
                className="input"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
              {registering && <span className="field-hint">{strings.auth.usernameHint}</span>}
            </label>
            <label className="field">
              <span className="field-label">{strings.auth.password}</span>
              <input
                className="input"
                type="password"
                autoComplete={registering ? "new-password" : "current-password"}
                required
                minLength={registering ? 8 : undefined}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              {registering && <span className="field-hint">{strings.auth.passwordHint}</span>}
            </label>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <button className="btn btn-primary" type="submit" disabled={busy}>
              {registering ? strings.auth.createAccount : strings.auth.signIn}
            </button>
          </form>

          {config?.oidc_enabled && (
            <a className={`btn ${styles.sso}`} href="/api/auth/oidc/login">
              {strings.auth.sso}
            </a>
          )}

          {config && (
            <p className={styles.switch}>
              {registering ? (
                <>
                  {strings.auth.haveAccount}{" "}
                  <button type="button" onClick={() => setMode("login")}>
                    {strings.auth.signIn}
                  </button>
                </>
              ) : config.registration_open ? (
                <>
                  {strings.auth.noAccount}{" "}
                  <button type="button" onClick={() => setMode("register")}>
                    {strings.auth.createAccount}
                  </button>
                </>
              ) : (
                strings.auth.registrationClosed
              )}
            </p>
          )}
        </div>
      </section>
    </main>
  );
}

/** A calm trend line with phase bands: decoration only, no data. */
function Decoration() {
  return (
    <svg className={styles.decoration} viewBox="0 0 480 200" aria-hidden="true">
      <defs>
        <linearGradient id="auth-deco-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#8199ff" stopOpacity="0.35" />
          <stop offset="1" stopColor="#8199ff" stopOpacity="0" />
        </linearGradient>
      </defs>
      <rect x="0" y="14" width="168" height="4" rx="2" className={styles.decoStripA} />
      <rect x="172" y="14" width="186" height="4" rx="2" className={styles.decoStripB} />
      <rect x="362" y="14" width="118" height="4" rx="2" className={styles.decoStripA} />
      <path
        d="M0 70 C40 66 70 64 110 72 S170 96 210 104 S280 112 320 126 S400 150 480 148 L480 200 L0 200 Z"
        fill="url(#auth-deco-fill)"
      />
      <path
        d="M0 70 C40 66 70 64 110 72 S170 96 210 104 S280 112 320 126 S400 150 480 148"
        className={styles.decoLine}
      />
      {[
        [110, 72],
        [210, 104],
        [320, 126],
      ].map(([x, y]) => (
        <circle key={x} cx={x} cy={y} r="4" className={styles.decoDot} />
      ))}
      <circle cx="420" cy="146" r="12" className={styles.decoHalo} />
      <circle cx="420" cy="146" r="6" className={styles.decoDot} />
    </svg>
  );
}
