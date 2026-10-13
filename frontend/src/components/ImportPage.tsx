import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, ApiError } from "../api";
import { formatDay } from "../format";
import { navigate } from "../router";
import { strings } from "../strings";
import type { ImportBatch, ImportItem, ImportResult, ImportSummary, Slot } from "../types";
import { SLOTS } from "../types";
import { ArchiveIcon } from "./Icons";
import styles from "./ImportPage.module.css";

const POLL_MS = 2000;
const KEYS: Record<string, Slot | null> = { "1": "front", "2": "back", "3": "side", "4": "bonus", "0": null };

interface Choice {
  slot: Slot | null; // null: skipped
  taken_on: string | null;
}

type Phase = "start" | "uploading" | "sorting" | "summary" | "done";

// Choices are kept in this browser so sorting can resume after a reload.
const storageKey = (batch: string) => `flex-import-${batch}`;
function loadChoices(batch: string): { choices: Record<number, Choice>; label: string } {
  try {
    return JSON.parse(localStorage.getItem(storageKey(batch)) ?? "") ?? { choices: {}, label: "" };
  } catch {
    return { choices: {}, label: "" };
  }
}
function saveChoices(batch: string, choices: Record<number, Choice>, label: string) {
  try {
    localStorage.setItem(storageKey(batch), JSON.stringify({ choices, label }));
  } catch {
    // Private mode or storage full: sorting still works, it just will not resume.
  }
}

export default function ImportPage() {
  const [phase, setPhase] = useState<Phase>("start");
  const [progress, setProgress] = useState(0);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [choices, setChoices] = useState<Record<number, Choice>>({});
  const [label, setLabel] = useState("");
  const [cursor, setCursor] = useState(0);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const open = useCallback((data: ImportBatch) => {
    const saved = loadChoices(data.batch);
    setBatch(data);
    setChoices(saved.choices);
    setLabel(saved.label);
    const sortable = data.items.filter((i) => i.status !== "failed");
    const firstOpen = sortable.findIndex((i) => !(i.id in saved.choices));
    setCursor(firstOpen >= 0 ? firstOpen : 0);
    setPhase(firstOpen >= 0 || !sortable.length ? "sorting" : "summary");
  }, []);

  // Poll while the server is still preparing photos.
  useEffect(() => {
    if (!batch || batch.done) return;
    const timer = window.setTimeout(async () => {
      try {
        setBatch(await api.importBatch(batch.batch));
      } catch {
        // Try again on the next tick.
      }
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [batch]);

  useEffect(() => {
    if (batch) saveChoices(batch.batch, choices, label);
  }, [batch, choices, label]);

  async function upload(file: File) {
    setError(null);
    setPhase("uploading");
    setProgress(0);
    try {
      open(await api.uploadArchive(file, setProgress));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
      setPhase("start");
    }
  }

  async function commit() {
    if (!batch) return;
    setBusy(true);
    setError(null);
    try {
      const assignments = batch.items
        .filter((i) => i.id in choices)
        .map((i) => ({
          id: i.id,
          slot: choices[i.id].slot,
          taken_on: choices[i.id].taken_on,
        }));
      const outcome = await api.commitImport(batch.batch, assignments);
      setResult(outcome);
      if (outcome.conflicts.length) {
        // The conflicting photos are still in the import: sort them again.
        const remaining = await api.importBatch(batch.batch);
        const kept: Record<number, Choice> = {};
        setBatch(remaining);
        setChoices(kept);
        setCursor(0);
      } else {
        localStorage.removeItem(storageKey(batch.batch));
      }
      setPhase("done");
      window.dispatchEvent(new Event("flex:changed"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className={styles.page}>
      {phase === "start" && <Start onFile={upload} onOpen={open} error={error} />}
      {phase === "uploading" && (
        <section className={`card ${styles.card}`}>
          <h1 className={styles.title}>{strings.import.uploading}</h1>
          <progress className={styles.progress} value={progress} max={1} />
        </section>
      )}
      {phase === "sorting" && batch && (
        <Sorter
          batch={batch}
          choices={choices}
          cursor={cursor}
          onCursor={setCursor}
          onChoose={(id, choice) => setChoices((c) => ({ ...c, [id]: choice }))}
          onFinished={() => setPhase("summary")}
        />
      )}
      {phase === "summary" && batch && (
        <Summary
          batch={batch}
          choices={choices}
          busy={busy}
          error={error}
          onBack={() => setPhase("sorting")}
          onCommit={commit}
        />
      )}
      {phase === "done" && result && (
        <section className={`card ${styles.card}`}>
          <h1 className={styles.title}>{strings.import.done}</h1>
          <p className="tabular">
            {[
              `${result.photos} ${strings.import.photos}`,
              result.created_entries > 0 && `${result.created_entries} ${strings.import.created}`,
              result.updated_entries > 0 && `${result.updated_entries} ${strings.import.updated}`,
              result.skipped > 0 && `${result.skipped} ${strings.import.skipped}`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {result.conflicts.length > 0 && (
            <>
              <p className={styles.warn}>{strings.import.conflicts}</p>
              <ul className={styles.conflicts}>
                {result.conflicts.map((c) => (
                  <li key={c.id}>
                    {c.name}: {c.reason}
                  </li>
                ))}
              </ul>
            </>
          )}
          <div className={styles.actions}>
            {result.conflicts.length > 0 && (
              <button className="btn" onClick={() => batch && open(batch)}>
                {strings.import.back}
              </button>
            )}
            <button className="btn btn-primary" onClick={() => navigate("/")}>
              {strings.import.view}
            </button>
          </div>
        </section>
      )}
    </main>
  );
}

function Start({
  onFile,
  onOpen,
  error,
}: {
  onFile: (file: File) => void;
  onOpen: (batch: ImportBatch) => void;
  error: string | null;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [unfinished, setUnfinished] = useState<ImportSummary[]>([]);
  const [over, setOver] = useState(false);

  const refresh = useCallback(() => {
    api.imports().then(setUnfinished).catch(() => {});
  }, []);
  useEffect(refresh, [refresh]);

  return (
    <section className={styles.start}>
      <header>
        <h1 className={styles.title}>{strings.import.title}</h1>
        <p className={styles.intro}>{strings.import.intro}</p>
      </header>
      <button
        className={`${styles.drop} ${over ? styles.over : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          const file = e.dataTransfer.files[0];
          if (file) onFile(file);
        }}
      >
        <span className={styles.dropIcon}>
          <ArchiveIcon size={22} />
        </span>
        <strong>{strings.import.drop}</strong>
        <span className={styles.dropHint}>{strings.import.summaryHint}</span>
      </button>
      <ol className={styles.steps}>
        {strings.import.steps.map((step, i) => (
          <li key={step} className="card">
            <span className={styles.stepNumber}>{i + 1}</span>
            {step}
          </li>
        ))}
      </ol>
      <input
        ref={input}
        type="file"
        accept=".zip,application/zip"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
          e.target.value = "";
        }}
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {unfinished.length > 0 && (
        <div className={`card ${styles.resume}`}>
          <h2 className="eyebrow">{strings.import.resume}</h2>
          {unfinished.map((u) => (
            <div key={u.batch} className={styles.resumeRow}>
              <span className="tabular">
                {formatDay(u.created_at.slice(0, 10))} · {u.total} {strings.import.resumeItem}
              </span>
              <span className={styles.resumeActions}>
                <button
                  className="btn btn-ghost"
                  onClick={async () => {
                    // On failure the refreshed list shows the import is still there.
                    await api.discardImport(u.batch).catch(() => {});
                    refresh();
                  }}
                >
                  {strings.import.discard}
                </button>
                <button className="btn" onClick={async () => onOpen(await api.importBatch(u.batch))}>
                  {strings.import.continue}
                </button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function Sorter({
  batch,
  choices,
  cursor,
  onCursor,
  onChoose,
  onFinished,
}: {
  batch: ImportBatch;
  choices: Record<number, Choice>;
  cursor: number;
  onCursor: (index: number) => void;
  onChoose: (id: number, choice: Choice) => void;
  onFinished: () => void;
}) {
  const sortable = useMemo(() => batch.items.filter((i) => i.status !== "failed"), [batch]);
  const item: ImportItem | undefined = sortable[cursor];
  const ready = item?.status === "ready";
  const strip = useRef<HTMLDivElement>(null);

  // Date: the photo's own, else what was set for it, else the previous photo's (a series
  // shot the same day usually lacks the date on every photo).
  const previousDate = useMemo(() => {
    for (let i = cursor - 1; i >= 0; i--) {
      const prev = sortable[i];
      const date = choices[prev.id]?.taken_on ?? prev.taken_on;
      if (date) return date;
    }
    return null;
  }, [cursor, sortable, choices]);
  const [date, setDate] = useState<string>("");
  const dateTyped = useRef(false);
  useEffect(() => {
    dateTyped.current = false;
  }, [item?.id]);
  // Also when the photo finishes processing: its EXIF date arrives then. Never overwrite a
  // date the user typed.
  useEffect(() => {
    if (!item || dateTyped.current) return;
    setDate(choices[item.id]?.taken_on ?? item.taken_on ?? previousDate ?? "");
  }, [item?.id, item?.taken_on, item, choices, previousDate]);

  const choose = useCallback(
    (slot: Slot | null) => {
      if (!item || !ready || (slot && !date)) return;
      onChoose(item.id, { slot, taken_on: date && date !== item.taken_on ? date : null });
      if (cursor + 1 < sortable.length) onCursor(cursor + 1);
      else onFinished();
    },
    [item, ready, date, cursor, sortable.length, onChoose, onCursor, onFinished],
  );

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.target as HTMLElement).closest("input")) return;
      if (event.key in KEYS) {
        event.preventDefault();
        choose(KEYS[event.key]);
      } else if (event.key === "Backspace" || event.key === "ArrowLeft") {
        event.preventDefault();
        onCursor(Math.max(0, cursor - 1));
      } else if (event.key === "ArrowRight" && item && item.id in choices) {
        onCursor(Math.min(sortable.length - 1, cursor + 1));
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [choose, cursor, item, choices, sortable.length, onCursor]);

  useEffect(() => {
    strip.current
      ?.querySelector<HTMLElement>(`[data-index="${cursor}"]`)
      ?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [cursor]);

  const prepared = batch.items.filter((i) => i.status !== "pending").length;
  const failed = batch.items.filter((i) => i.status === "failed");
  if (!item) {
    return (
      <section className={`card ${styles.card}`}>
        <p>{strings.import.failed}: {failed.map((f) => f.name).join(", ")}</p>
      </section>
    );
  }
  const current = choices[item.id]?.slot;

  return (
    <section className={styles.sorter}>
      <div className={styles.photoArea}>
        {ready && item.urls ? (
          <img key={item.id} src={item.urls.display} alt={item.name} className={styles.photo} />
        ) : (
          <p className={styles.muted}>
            {strings.import.processing} · {prepared} / {batch.items.length}
          </p>
        )}
      </div>

      <aside className={styles.side}>
        <div>
          <p className={`${styles.counter} tabular`}>
            {cursor + 1} {strings.import.photoOf} {sortable.length}
          </p>
          <p className={styles.name}>{item.name}</p>
        </div>

        <label className="field">
          <span className="field-label">
            {item.taken_on ? strings.import.dateFromPhoto : strings.import.noDate}
          </span>
          <input
            className="input tabular"
            type="date"
            value={date}
            onChange={(e) => {
              dateTyped.current = true;
              setDate(e.target.value);
            }}
          />
        </label>

        <div className={styles.slots}>
          {SLOTS.map((slot, i) => (
            <button
              key={slot}
              className={`btn ${styles.slotButton} ${current === slot ? styles.chosen : ""}`}
              disabled={!ready || !date}
              onClick={() => choose(slot)}
            >
              <span className={styles.key}>{i + 1}</span>
              {strings.slots[slot]}
            </button>
          ))}
        </div>

        <div className={styles.secondary}>
          <button className="btn btn-ghost" disabled={cursor === 0} onClick={() => onCursor(cursor - 1)}>
            {strings.import.previous}
          </button>
          <button
            className={`btn btn-ghost ${current === null ? styles.chosen : ""}`}
            disabled={!ready}
            onClick={() => choose(null)}
          >
            {strings.import.skip} <span className={styles.key}>0</span>
          </button>
        </div>
        <p className="field-hint">{strings.import.keys}</p>
        {failed.length > 0 && (
          <p className="field-hint">
            {strings.import.failed}: {failed.map((f) => f.name).join(", ")}
          </p>
        )}
      </aside>

      <div ref={strip} className={styles.strip}>
        {sortable.map((it, i) => {
          const choice = choices[it.id];
          return (
            <button
              key={it.id}
              data-index={i}
              className={`${styles.thumb} ${i === cursor ? styles.thumbCurrent : ""}`}
              onClick={() => onCursor(i)}
              title={it.name}
            >
              {it.urls ? <img src={it.urls.thumb} alt="" loading="lazy" /> : <span />}
              {choice && (
                <span className={styles.thumbTag}>
                  {choice.slot ? strings.slots[choice.slot] : strings.import.skip}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
}

function Summary({
  batch,
  choices,
  busy,
  error,
  onBack,
  onCommit,
}: {
  batch: ImportBatch;
  choices: Record<number, Choice>;
  busy: boolean;
  error: string | null;
  onBack: () => void;
  onCommit: () => void;
}) {
  const groups = new Map<string, Slot[]>();
  let skipped = 0;
  for (const item of batch.items) {
    const choice = choices[item.id];
    if (!choice) continue;
    if (!choice.slot) {
      skipped++;
      continue;
    }
    const day = choice.taken_on ?? item.taken_on ?? "";
    groups.set(day, [...(groups.get(day) ?? []), choice.slot]);
  }
  const days = [...groups.keys()].sort();
  const photos = days.reduce((n, d) => n + groups.get(d)!.length, 0);

  return (
    <section className={`card ${styles.card}`}>
      <h1 className={styles.title}>{strings.import.summary}</h1>
      <p className={styles.muted}>
        {photos} {strings.import.photos}
        {skipped > 0 && ` · ${skipped} ${strings.import.skipped}`} · {strings.import.summaryHint}
      </p>
      <ul className={styles.groups}>
        {days.map((day) => {
          const slots = groups.get(day)!;
          const duplicate = new Set(slots).size !== slots.length;
          return (
            <li key={day}>
              <strong className="tabular">{formatDay(day)}</strong>
              <span>{slots.map((s) => strings.slots[s]).join(", ")}</span>
              {duplicate && <span className={styles.warn}>{strings.import.duplicate}</span>}
            </li>
          );
        })}
      </ul>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className={styles.actions}>
        <button className="btn" onClick={onBack}>
          {strings.import.back}
        </button>
        <button className="btn btn-primary" disabled={busy || (!photos && !skipped)} onClick={onCommit}>
          {busy ? strings.import.committing : `${strings.import.commit} ${photos} ${strings.import.photos}`}
        </button>
      </div>
    </section>
  );
}
