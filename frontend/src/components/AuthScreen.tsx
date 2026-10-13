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
      <section className={`card ${styles.card}`}>
        <span className={styles.mark} aria-hidden="true">
          <BicepsIcon className={styles.logo} />
        </span>
        <h1 className={styles.title}>{strings.appName}</h1>
        <p className={styles.tagline}>{strings.tagline}</p>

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
      </section>
    </main>
  );
}
