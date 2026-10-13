import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { formatDay, formatDelta, formatWeight, kgToUnit } from "../format";
import { navigate, useSearch } from "../router";
import { strings } from "../strings";
import type { Entry, Slot, Timeline } from "../types";
import { SLOTS } from "../types";
import AdjustDialog from "./AdjustDialog";
import Scrubber from "./Scrubber";
import EyeIcon from "./EyeIcon";
import Stage from "./Stage";
import TrendsCard from "./TrendsCard";
import styles from "./Viewer.module.css";

const GAP = 12;
const COLLAPSED = 96; // px, the Extra column when its photos are hidden
const POLL_MS = 2500;
const WHEEL_STEP = 60; // accumulated wheel delta per entry

interface Column {
  key: string; // slot, or "bonus:<label>"
  slot: Slot;
  title: string;
}

const columnKey = (slot: Slot, label: string | null | undefined) =>
  slot === "bonus" ? `bonus:${(label ?? "").trim().toLowerCase()}` : slot;

export default function Viewer() {
  const { user, setUser } = useAuth();
  const search = useSearch();
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [timelines, setTimelines] = useState<Record<string, Timeline>>({});
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [showGuides, setShowGuides] = useState(false);
  const [adjusting, setAdjusting] = useState<{ photoId: number; title: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, slots] = await Promise.all([api.entries(), api.timelineSlots()]);
      const loaded = await Promise.all(slots.map((s) => api.timeline(s.slot, s.label)));
      const byKey: Record<string, Timeline> = {};
      loaded.forEach((t) => (byKey[columnKey(t.slot, t.label)] = t));
      setEntries(list);
      setTimelines(byKey);
      setError(null);
    } catch {
      setError(strings.errors.generic);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Start on the entry from the URL, else the newest.
  const wanted = Number(search.get("entry"));
  useEffect(() => {
    if (!entries?.length) return;
    const found = entries.findIndex((e) => e.id === wanted);
    setIndex(found >= 0 ? found : entries.length - 1);
    // Only when the entries change, not on every URL update made while scrubbing.
  }, [entries]);

  // Detection runs after upload: poll until no photo is pending.
  const pending = Object.values(timelines).some((t) =>
    t.items.some((i) => i.align_status === "pending"),
  );
  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(load, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [pending, timelines, load]);

  const entry = entries?.[index];
  const select = useCallback(
    (next: number) => {
      if (!entries?.[next]) return;
      setIndex(next);
      window.history.replaceState(null, "", `/?entry=${entries[next].id}`);
    },
    [entries],
  );

  // Columns: every slot that has photos somewhere, so the layout never moves while
  // scrubbing. Bonus columns only when bonus photos are shown; one per label.
  const columns = useMemo<Column[]>(() => {
    const keys = new Set(Object.keys(timelines));
    const out: Column[] = SLOTS.filter((s) => s !== "bonus" && keys.has(s)).map((slot) => ({
      key: slot,
      slot,
      title: strings.slots[slot],
    }));
    if (user?.show_bonus) {
      // The bonus label of the current entry first, then the others.
      const current = entry?.photos.find((p) => p.slot === "bonus");
      const bonusKeys = [...keys].filter((k) => k.startsWith("bonus:"));
      const currentKey = current ? columnKey("bonus", current.bonus_label) : null;
      const key = currentKey ?? bonusKeys[0];
      if (key && timelines[key]) {
        out.push({
          key,
          slot: "bonus",
          title: timelines[key].label || strings.slots.bonus,
        });
      }
    }
    return out;
  }, [timelines, user?.show_bonus, entry]);

  // Same height for every stage, as large as the space allows.
  const area = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = area.current;
    if (!element) return;
    const observer = new ResizeObserver(([e]) =>
      setBox({ width: e.contentRect.width, height: e.contentRect.height }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [entries]);
  const aspects = columns.map((c) => {
    const frame = timelines[c.key]?.frame;
    return frame ? frame[2] / frame[3] : 0.6;
  });
  const totalAspect = aspects.reduce((a, b) => a + b, 0) || 1;
  const hasBonus = Object.keys(timelines).some((k) => k.startsWith("bonus:"));
  const bonusHidden = hasBonus && !user?.show_bonus;
  const reserved = bonusHidden ? COLLAPSED + GAP : 0;
  const stageHeight = Math.max(
    0,
    Math.min(box.height, (box.width - reserved - GAP * (columns.length - 1)) / totalAspect),
  );

  // "Compare this": the first pick waits here; a second pick on another date opens Compare.
  const [comparePick, setComparePick] = useState<Entry | null>(null);
  function compareThis() {
    if (!entry) return;
    if (!comparePick) {
      setComparePick(entry);
      return;
    }
    if (comparePick.id === entry.id) return;
    const [a, b] = [comparePick, entry].sort((x, y) => x.taken_on.localeCompare(y.taken_on));
    // The first panel with a photo on both dates.
    const both = columns.find((c) =>
      [a.id, b.id].every((id) => timelines[c.key]?.items.some((i) => i.entry_id === id)),
    );
    const slot = (both ?? columns[0])?.slot ?? "front";
    setComparePick(null);
    navigate(`/compare?slot=${slot}&a=${a.id}&b=${b.id}`);
  }

  // Arrow keys anywhere, wheel over the photos.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (adjusting || target.closest("input, textarea, select, [role='slider']")) return;
      if (event.key === "ArrowUp") select(index + 1);
      else if (event.key === "ArrowDown") select(index - 1);
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, select, adjusting]);
  const wheel = useRef(0);
  function onWheel(event: React.WheelEvent) {
    wheel.current += event.deltaY;
    while (Math.abs(wheel.current) >= WHEEL_STEP) {
      const step = wheel.current > 0 ? -1 : 1; // scrolling down goes back in time
      wheel.current -= Math.sign(wheel.current) * WHEEL_STEP;
      select(Math.max(0, Math.min((entries?.length ?? 1) - 1, index + step)));
    }
  }

  async function toggleBonus() {
    if (!user) return;
    setUser(await api.updateMe({ show_bonus: !user.show_bonus }));
  }

  if (error && !entries) return <p className={styles.message}>{error}</p>;
  if (!entries) return <p className={styles.message}>{strings.viewer.loading}</p>;
  if (!entries.length) {
    return (
      <div className={styles.message}>
        <h2>{strings.viewer.empty}</h2>
        <p>{strings.viewer.emptyHint}</p>
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          {strings.nav.add}
        </button>
      </div>
    );
  }

  return (
    <div className={styles.viewer}>
      <section className={styles.main} onWheel={onWheel}>
        <div className={styles.heroRow}>
          <Hero entries={entries} index={index} onChanged={load} />
          <div className={styles.tools}>
            {comparePick && (
              <span className={`chip ${styles.pick}`}>
                {formatDay(comparePick.taken_on)}
                <button
                  className={styles.pickCancel}
                  onClick={() => setComparePick(null)}
                  title={strings.viewer.compareCancel}
                  aria-label={strings.viewer.compareCancel}
                >
                  ×
                </button>
              </span>
            )}
            <button
              className={`btn ${comparePick ? "btn-primary" : "btn-ghost"}`}
              onClick={compareThis}
              disabled={comparePick?.id === entry?.id}
            >
              {!comparePick
                ? strings.viewer.compareThis
                : comparePick.id === entry?.id
                  ? strings.viewer.comparePick
                  : strings.viewer.compareWith}
            </button>
            <button
              className="btn btn-ghost"
              aria-pressed={showGuides}
              onClick={() => setShowGuides((v) => !v)}
            >
              {strings.nav.guides}
            </button>
          </div>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div ref={area} className={styles.stages}>
          {columns.map((column, i) => (
            <Stage
              key={column.key}
              title={column.title}
              timeline={timelines[column.key] ?? null}
              entryId={entry?.id ?? null}
              width={stageHeight * aspects[i]}
              height={stageHeight}
              showGuides={showGuides}
              onHide={column.slot === "bonus" ? toggleBonus : undefined}
              onAdjust={(photoId) => setAdjusting({ photoId, title: column.title })}
              onUpload={async (file) => {
                if (!entry) return;
                try {
                  await api.putPhoto(entry.id, column.slot, file);
                  setError(null);
                } catch (e) {
                  setError(e instanceof ApiError ? e.message : strings.errors.generic);
                }
                await load();
                window.dispatchEvent(new Event("flex:changed"));
              }}
            />
          ))}
          {bonusHidden && (
            <button
              className={styles.collapsed}
              style={{ height: stageHeight }}
              onClick={toggleBonus}
              title={strings.viewer.showExtra}
              aria-label={strings.viewer.showExtra}
            >
              <span className="chip">
                {strings.slots.bonus}
                <EyeIcon open={false} />
              </span>
            </button>
          )}
        </div>
        <TrendsCard
          entries={entries}
          index={index}
          unit={user?.weight_unit ?? "kg"}
          onSelect={select}
        />
      </section>
      <Scrubber days={entries.map((e) => e.taken_on)} index={index} onChange={select} />
      {adjusting && (
        <AdjustDialog
          photoId={adjusting.photoId}
          title={adjusting.title}
          onClose={(changed) => {
            setAdjusting(null);
            if (changed) {
              load();
              window.dispatchEvent(new Event("flex:changed"));
            }
          }}
        />
      )}
    </div>
  );
}

type DeltaBase = "first" | "previous";
const DELTA_KEY = "flex.deltaBase";

function readDeltaBase(): DeltaBase {
  try {
    return localStorage.getItem(DELTA_KEY) === "previous" ? "previous" : "first";
  } catch {
    return "first";
  }
}

/** The value to compare with: the first entry that has one, or the closest earlier one. */
function baseValue(
  entries: Entry[],
  index: number,
  base: DeltaBase,
  pick: (e: Entry) => number | null | undefined,
): number | null {
  const earlier = entries.slice(0, index);
  const found = base === "first" ? earlier.find((e) => pick(e) != null) : earlier.reverse().find((e) => pick(e) != null);
  return found ? (pick(found) ?? null) : null;
}

function Hero({
  entries,
  index,
  onChanged,
}: {
  entries: Entry[];
  index: number;
  onChanged: () => void;
}) {
  const { user } = useAuth();
  const unit = user?.weight_unit ?? "kg";
  const entry = entries[index];
  const [editing, setEditing] = useState(false);
  const [deltaBase, setDeltaBase] = useState<DeltaBase>(readDeltaBase);
  const baseWeight = baseValue(entries, index, deltaBase, (e) => e.weight_kg);
  const baseFat = baseValue(entries, index, deltaBase, (e) => e.body_fat_pct);

  function chooseBase(base: DeltaBase) {
    setDeltaBase(base);
    try {
      localStorage.setItem(DELTA_KEY, base);
    } catch {
      // Private mode: the choice lasts for this page only.
    }
  }

  useEffect(() => setEditing(false), [entry.id]);

  const metrics: string[] = [];
  if (entry.weight_kg != null) metrics.push(formatWeight(entry.weight_kg, unit));
  if (entry.body_fat_pct != null) metrics.push(`${entry.body_fat_pct.toFixed(1)}% body fat`);
  const deltas: string[] = [];
  if (entry.weight_kg != null && baseWeight != null) {
    deltas.push(formatDelta(kgToUnit(entry.weight_kg - baseWeight, unit), unit));
  }
  if (entry.body_fat_pct != null && baseFat != null) {
    deltas.push(formatDelta(entry.body_fat_pct - baseFat, "%"));
  }

  return (
    <div className={styles.hero}>
      <h1 className={`${styles.date} tabular`}>{formatDay(entry.taken_on)}</h1>
      {editing ? (
        <MetricsForm
          entry={entry}
          unit={unit}
          onCancel={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            onChanged();
          }}
        />
      ) : (
        <p className={`${styles.metrics} tabular`}>
          {metrics.join(" · ")}
          <button
            className={`${styles.inlineLink} ${metrics.length ? styles.spaced : ""}`}
            onClick={() => setEditing(true)}
          >
            {metrics.length ? strings.viewer.editWeight : strings.viewer.addWeight}
          </button>
        </p>
      )}
      {!editing && deltas.length > 0 && (
        <p className={`${styles.deltas} tabular`}>
          {deltas.join(" · ")} {strings.viewer.since}
          <span className={styles.deltaBase} role="group" aria-label={strings.viewer.sinceToggle}>
            {(["first", "previous"] as const).map((base) => (
              <button
                key={base}
                aria-pressed={deltaBase === base}
                className={deltaBase === base ? styles.deltaBaseActive : ""}
                onClick={() => chooseBase(base)}
              >
                {base === "first" ? strings.viewer.sinceFirst : strings.viewer.sincePrevious}
              </button>
            ))}
          </span>
        </p>
      )}
    </div>
  );
}

/** Weight and body fat of one session, for entries added without them (a ZIP import). */
function MetricsForm({
  entry,
  unit,
  onCancel,
  onSaved,
}: {
  entry: Entry;
  unit: "kg" | "lb";
  onCancel: () => void;
  onSaved: () => void;
}) {
  const [weight, setWeight] = useState(
    entry.weight_kg != null ? kgToUnit(entry.weight_kg, unit).toFixed(1) : "",
  );
  const [fat, setFat] = useState(entry.body_fat_pct != null ? String(entry.body_fat_pct) : "");
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    try {
      await api.updateEntry(entry.id, {
        weight: weight ? Number(weight) : null,
        unit,
        body_fat_pct: fat ? Number(fat) : null,
      });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : strings.errors.generic);
    }
  }

  return (
    <form className={styles.metricsForm} onSubmit={save}>
      <span className="input-group">
        <input
          className="input tabular"
          type="number"
          inputMode="decimal"
          step="0.1"
          min="1"
          autoFocus
          placeholder={strings.add.weight}
          aria-label={strings.add.weight}
          value={weight}
          onChange={(e) => setWeight(e.target.value)}
        />
        <span className="input-suffix">{unit}</span>
      </span>
      <span className="input-group">
        <input
          className="input tabular"
          type="number"
          inputMode="decimal"
          step="0.1"
          min="1"
          max="75"
          placeholder={strings.add.bodyFat}
          aria-label={strings.add.bodyFat}
          value={fat}
          onChange={(e) => setFat(e.target.value)}
        />
        <span className="input-suffix">%</span>
      </span>
      <button className="btn btn-primary" type="submit">
        {strings.add.saveShort}
      </button>
      <button className="btn btn-ghost" type="button" onClick={onCancel}>
        {strings.add.cancel}
      </button>
      {error && <span className="error">{error}</span>}
    </form>
  );
}

