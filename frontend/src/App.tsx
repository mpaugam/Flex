import { useEffect, useState } from "react";

import { api } from "./api";
import { strings } from "./strings";

type ServerState = "checking" | "online" | "offline";

export default function App() {
  const [server, setServer] = useState<ServerState>("checking");

  useEffect(() => {
    api<{ status: string }>("/health")
      .then(() => setServer("online"))
      .catch(() => setServer("offline"));
  }, []);

  return (
    <main className="splash">
      <section className="card">
        <h1>{strings.appName}</h1>
        <p>{strings.tagline}</p>
        <span className="status" data-state={server}>
          {strings.status[server]}
        </span>
      </section>
    </main>
  );
}
