import { useAuth } from "../auth";
import { navigate } from "../router";
import { strings } from "../strings";
import styles from "./Header.module.css";

export default function Header() {
  const { user, signOut } = useAuth();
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
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          <PlusIcon />
          <span className={styles.addLabel}>{strings.nav.add}</span>
        </button>
        <button className="btn btn-ghost" onClick={signOut} title={user?.username}>
          {strings.nav.signOut}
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
