import { useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import {
  daysBetween,
  formatDay,
  formatDelta,
  formatWeekday,
  formatWeight,
  kgToUnit,
  measureFromDisplay,
  measureToDisplay,
  measureUnit,
} from "../format";
import { strings } from "../strings";
import type { Conditions, Entry, FramingHint, Measurement, Phase } from "../types";
import { CONDITIONS, MEASUREMENTS, PHASES, SKINFOLDS, TAPE } from "../types";
import { ArrowDownIcon, ArrowUpIcon, PencilIcon, PlusIcon, TrashIcon } from "./Icons";
import Modal from "./Modal";
import styles from "./Hero.module.css";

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

/** The phase running at this entry: the latest one started at or before it. */
export function phaseAt(entries: Entry[], index: number): { phase: Phase; since: string } | null {
  for (let i = index; i >= 0; i--) {
    const phase = entries[i].phase;
    if (phase) return { phase, since: entries[i].taken_on };
  }
  return null;
}

export function framingText(hint: FramingHint): string {
  const template = strings.framing[hint.code as keyof typeof strings.framing] ?? hint.code;
  return template.replace("{v}", hint.value != null ? String(hint.value) : "");
}

type Metric = "weight" | "fat" | Measurement;

const METRICS: Metric[] = ["weight", "fat", ...MEASUREMENTS];

function metricValue(e: Entry, metric: Metric): number | null {
  if (metric === "weight") return e.weight_kg;
  if (metric === "fat") return e.body_fat_pct;
  return e[metric];
}

/** The date of the current session, its phase and where it sits in the timeline. */
export function HeroTitle({
  entries,
  index,
  withMetrics = false,
}: {
  entries: Entry[];
  index: number;
  /** Focus mode hides the details card: weight and body fat move up here. */
  withMetrics?: boolean;
}) {
  const { user } = useAuth();
  const entry = entries[index];
  const phase = phaseAt(entries, index);
  const metrics = [
    entry.weight_kg != null ? formatWeight(entry.weight_kg, user?.weight_unit ?? "kg") : null,
    entry.body_fat_pct != null ? `${entry.body_fat_pct.toFixed(1)}% ${strings.measure.bodyFat}` : null,
  ].filter(Boolean);
  const day = daysBetween(entries[0].taken_on, entry.taken_on);
  return (
    <div className={styles.title}>
      <p className={`overline tabular ${styles.overline}`}>
        {formatWeekday(entry.taken_on)} · {day > 0 ? strings.viewer.dayCount(day) : strings.viewer.firstSession}
      </p>
      <div className={styles.titleLine}>
        <h1 className={`${styles.date} tabular`}>{formatDay(entry.taken_on)}</h1>
        <div className={styles.titleMeta}>
        {phase && (
          <span
            className={`${styles.phase} ${styles[`phase_${phase.phase}`]}`}
            title={`${strings.phase.since} ${formatDay(phase.since)}`}
          >
            {strings.phase[phase.phase]}
          </span>
        )}
        {withMetrics && metrics.length > 0 && (
          <span className={`${styles.titleMetrics} tabular`}>{metrics.join(" · ")}</span>
        )}
        <span className={`${styles.session} tabular`}>{strings.viewer.session(index + 1, entries.length)}</span>
        </div>
      </div>
    </div>
  );
}

/** Summary card: one tile per measure (big number, small label, change as a pill). */
export default function Hero({
  entries,
  index,
  editing,
  onEditing,
  onChanged,
}: {
  entries: Entry[];
  index: number;
  editing: boolean;
  onEditing: (editing: boolean) => void;
  onChanged: () => void;
}) {
  const { user } = useAuth();
  const unit = user?.weight_unit ?? "kg";
  const entry = entries[index];
  const [deltaBase, setDeltaBase] = useState<DeltaBase>(readDeltaBase);
  const [confirmDelete, setConfirmDelete] = useState(false);

  function chooseBase(base: DeltaBase) {
    setDeltaBase(base);
    try {
      localStorage.setItem(DELTA_KEY, base);
    } catch {
      // Private mode: the choice lasts for this page only.
    }
  }

  if (editing) {
    return (
      <div className={styles.summary}>
        <MetricsForm
          entry={entry}
          entries={entries}
          activePhase={phaseAt(entries, index)?.phase ?? null}
          unit={unit}
          onCancel={() => onEditing(false)}
          onSaved={() => {
            onEditing(false);
            onChanged();
          }}
        />
      </div>
    );
  }

  // Every measure recorded at least once gets a tile, so the row never moves while scrubbing.
  const shown = METRICS.filter((m) => entries.some((e) => metricValue(e, m) != null));
  // Weight, body fat and waist are the main measures: big tiles, as in the Android app. The
  // other tape measurements are secondary, in a quieter line under them.
  const main: Metric[] = shown.filter((m) => m === "weight" || m === "fat" || m === "waist_cm");
  const secondary = shown.filter((m) => !main.includes(m));
  const convert = (m: Metric, v: number) =>
    m === "weight" ? kgToUnit(v, unit) : m === "fat" ? v : measureToDisplay(m, v, unit);
  const unitOf = (m: Metric) => (m === "weight" ? unit : m === "fat" ? "%" : measureUnit(m, unit));
  const labelOf = (m: Metric) =>
    m === "weight" ? strings.add.weight : m === "fat" ? strings.add.bodyFat : strings.measure[m];
  const deltaOf = (m: Metric) => {
    const raw = metricValue(entry, m);
    const base = baseValue(entries, index, deltaBase, (e) => metricValue(e, m));
    return raw != null && base != null ? convert(m, raw - base) : null;
  };

  const deleteButton = (
    <button
      className={styles.deleteTile}
      onClick={() => setConfirmDelete(true)}
      aria-label={strings.viewer.deleteSession}
      title={strings.viewer.deleteSession}
    >
      <TrashIcon size={18} />
    </button>
  );
  const deleteDialog = confirmDelete && (
    <DeleteSessionDialog entry={entry} onClose={() => setConfirmDelete(false)} onDeleted={onChanged} />
  );

  if (shown.length === 0) {
    return (
      <div className={styles.summary}>
        {deleteDialog}
        <div className={styles.tiles}>
          <button className={styles.addTile} onClick={() => onEditing(true)}>
            <span className={styles.addIcon}>
              <PlusIcon size={18} />
            </span>
            <span className={styles.addText}>
              <strong>{strings.viewer.addWeight}</strong>
              <span>{strings.viewer.noMetrics}</span>
            </span>
          </button>
          <div className={styles.tileActions}>{deleteButton}</div>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.summary}>
      {deleteDialog}
      <div className={styles.summaryHead}>
        <span className={styles.headTitle}>{strings.viewer.since}</span>
        {entry.conditions && <span className="chip">{strings.measure[entry.conditions]}</span>}
        <div className="segmented segmented-sm" role="group" aria-label={strings.viewer.sinceToggle}>
          {(["first", "previous"] as const).map((b) => (
            <button key={b} aria-pressed={deltaBase === b} onClick={() => chooseBase(b)}>
              {b === "first" ? strings.viewer.sinceFirst : strings.viewer.sincePrevious}
            </button>
          ))}
        </div>
      </div>
      <div className={styles.tiles}>
        {main.map((m) => {
          const raw = metricValue(entry, m);
          const delta = deltaOf(m);
          return (
            <div key={m} className={styles.tile}>
              <span className={styles.tileLabel}>{labelOf(m)}</span>
              <span className={`${styles.tileValue} tabular`}>
                {raw != null ? convert(m, raw).toFixed(1) : "—"}
                {raw != null && (
                  <span className={styles.tileUnit} data-percent={m === "fat" || undefined}>
                    {unitOf(m)}
                  </span>
                )}
              </span>
              <DeltaPill delta={raw != null ? delta : undefined} unit={m === "fat" ? "pt" : unitOf(m)} />
            </div>
          );
        })}
        {/* One pill split in two: edit on top, delete under it. */}
        <div className={styles.tileActions}>
          <button
            className={styles.editTile}
            onClick={() => onEditing(true)}
            aria-label={strings.viewer.editMetrics}
            title={strings.viewer.editMetrics}
          >
            <PencilIcon size={18} />
          </button>
          {deleteButton}
        </div>
      </div>
      {secondary.length > 0 && (
        <div className={styles.measures}>
          {secondary.map((m) => {
            const raw = metricValue(entry, m);
            const delta = deltaOf(m);
            return (
              <span key={m} className={styles.measure}>
                <span className={styles.measureLabel}>{labelOf(m)}</span>
                <span className={`${styles.measureValue} tabular`}>
                  {raw != null ? `${convert(m, raw).toFixed(1)} ${unitOf(m)}` : "—"}
                </span>
                {raw != null && delta != null && (
                  <span className={`${styles.measureDelta} tabular`}>{formatDelta(delta, unitOf(m))}</span>
                )}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** The change as a neutral pill: an arrow and the size of the change (the Android app's
 * DeltaPill). "First" when there is nothing earlier to compare with. Undefined: no value. */
function DeltaPill({ delta, unit }: { delta: number | null | undefined; unit: string }) {
  if (delta === undefined) {
    return (
      <span className={styles.deltaEmpty} aria-hidden="true">
        —
      </span>
    );
  }
  if (delta === null) {
    return (
      <span className={styles.delta} data-kind="first">
        {strings.viewer.deltaFirst}
      </span>
    );
  }
  const rounded = Number(delta.toFixed(1));
  if (rounded === 0) {
    return (
      <span className={styles.delta} data-kind="same">
        {strings.viewer.deltaSame}
      </span>
    );
  }
  const up = rounded > 0;
  return (
    <span className={`${styles.delta} tabular`} title={formatDelta(delta, unit)}>
      {up ? <ArrowUpIcon size={13} /> : <ArrowDownIcon size={13} />}
      <span className="visually-hidden">{up ? strings.viewer.deltaUp : strings.viewer.deltaDown}</span>
      {Math.abs(rounded).toFixed(1)}
      <span className={styles.deltaUnit}>{unit}</span>
    </span>
  );
}

/** Weight, body fat, tape measurements and phase of one session. */
function MetricsForm({
  entry,
  entries,
  activePhase,
  unit,
  onCancel,
  onSaved,
}: {
  entry: Entry;
  /** Every entry: the form shows the measurements recorded at least once. */
  entries: Entry[];
  /** The phase running at this entry, set here or inherited from an earlier one. */
  activePhase: Phase | null;
  unit: "kg" | "lb";
  onCancel: () => void;
  onSaved: () => void;
}) {
  const [weight, setWeight] = useState(entry.weight_kg != null ? kgToUnit(entry.weight_kg, unit).toFixed(1) : "");
  const [fat, setFat] = useState(entry.body_fat_pct != null ? String(entry.body_fat_pct) : "");
  const [sizes, setSizes] = useState<Record<Measurement, string>>(() =>
    Object.fromEntries(
      MEASUREMENTS.map((m) => [
        m,
        entry[m] != null ? measureToDisplay(m, entry[m] as number, unit).toFixed(1) : "",
      ]),
    ) as Record<Measurement, string>,
  );
  // Only the measurements ever recorded, plus those added here: not a wall of boxes.
  const [shown, setShown] = useState<Set<Measurement>>(
    () => new Set(MEASUREMENTS.filter((m) => entries.some((e) => e[m] != null))),
  );
  const [conditions, setConditions] = useState<Conditions | "">(entry.conditions ?? "");
  const [phase, setPhase] = useState<Phase | "">(activePhase ?? "");
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    try {
      await api.updateEntry(entry.id, {
        weight: weight ? Number(weight) : null,
        unit,
        body_fat_pct: fat ? Number(fat) : null,
        ...Object.fromEntries(
          MEASUREMENTS.map((m) => [
            m,
            sizes[m] ? Number(measureFromDisplay(m, Number(sizes[m]), unit).toFixed(1)) : null,
          ]),
        ),
        conditions: conditions || null,
        // The phase running here: keeping the inherited one changes nothing, another one
        // starts at this entry, none clears what this entry started.
        phase: !phase ? null : phase === activePhase && !entry.phase ? null : phase,
      });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : strings.errors.generic);
    }
  }

  const field = (label: string, value: string, set: (v: string) => void, suffix: string, focus = false) => (
    <label className={styles.metricField}>
      <span>{label}</span>
      <span className="input-group">
        <input
          className="input tabular"
          type="number"
          inputMode="decimal"
          step="0.1"
          min="0"
          autoFocus={focus}
          value={value}
          onChange={(e) => set(e.target.value)}
        />
        <span className="input-suffix">{suffix}</span>
      </span>
    </label>
  );

  return (
    <form className={styles.metricsForm} onSubmit={save}>
      <fieldset className={styles.formGroup}>
        <legend className="section-title">{strings.viewer.measuresBody}</legend>
        <div className={styles.metricGrid}>
          {field(strings.add.weight, weight, setWeight, unit, true)}
          {field(strings.add.bodyFat, fat, setFat, "%")}
          <label className={styles.metricField}>
            <span>{strings.phase.active}</span>
            <select className="input" value={phase} onChange={(e) => setPhase(e.target.value as Phase | "")}>
              <option value="">{strings.phase.none}</option>
              {PHASES.map((p) => (
                <option key={p} value={p}>
                  {strings.phase[p]}
                </option>
              ))}
            </select>
          </label>
          <label className={styles.metricField}>
            <span>{strings.measure.conditions}</span>
            <select
              className="input"
              value={conditions}
              onChange={(e) => setConditions(e.target.value as Conditions | "")}
            >
              <option value="">{strings.measure.conditionsNone}</option>
              {CONDITIONS.map((c) => (
                <option key={c} value={c}>
                  {strings.measure[c]}
                </option>
              ))}
            </select>
          </label>
        </div>
      </fieldset>
      {[
        [strings.viewer.measuresTape, TAPE],
        [strings.measure.skinfolds, SKINFOLDS],
      ].map(([title, group]) => {
        const visible = (group as readonly Measurement[]).filter((m) => shown.has(m));
        if (visible.length === 0) return null;
        return (
          <fieldset key={title as string} className={styles.formGroup}>
            <legend className="section-title">{title as string}</legend>
            <div className={styles.metricGrid}>
              {visible.map((m) => (
                <span key={m}>
                  {field(
                    strings.measure[m],
                    sizes[m],
                    (v) => setSizes((s) => ({ ...s, [m]: v })),
                    measureUnit(m, unit),
                  )}
                </span>
              ))}
            </div>
          </fieldset>
        );
      })}
      {shown.size < MEASUREMENTS.length && (
        <label className={styles.addMeasure}>
          <PlusIcon size={16} />
          <select
            className="input"
            value=""
            aria-label={strings.measure.add}
            onChange={(e) => {
              const m = e.target.value as Measurement;
              if (m) setShown((s) => new Set([...s, m]));
            }}
          >
            <option value="">{strings.measure.add}</option>
            {MEASUREMENTS.filter((m) => !shown.has(m)).map((m) => (
              <option key={m} value={m}>
                {strings.measure[m]}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className={styles.metricActions}>
        {error && <span className="error">{error}</span>}
        <button className="btn btn-text" type="button" onClick={onCancel}>
          {strings.add.cancel}
        </button>
        <button className="btn btn-primary" type="submit">
          {strings.add.saveShort}
        </button>
      </div>
    </form>
  );
}

/** Confirms, then deletes one photo; the rest of its session stays. */
export function DeletePhotoDialog({
  photoId,
  title,
  day,
  onClose,
}: {
  photoId: number;
  title: string;
  day: string;
  onClose: (deleted: boolean) => void;
}) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setDeleting(true);
    try {
      await api.deletePhoto(photoId);
      onClose(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : strings.errors.generic);
      setDeleting(false);
    }
  }

  return (
    <Modal title={strings.viewer.deletePhotoTitle(title)} onClose={() => !deleting && onClose(false)}>
      <div className={styles.confirm}>
        <p>{strings.viewer.deletePhotoHint(title, formatDay(day))}</p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className={styles.confirmActions}>
          <button className="btn btn-text" type="button" onClick={() => onClose(false)} disabled={deleting}>
            {strings.add.cancel}
          </button>
          <button className={`btn ${styles.dangerButton}`} type="button" onClick={remove} disabled={deleting} autoFocus>
            {strings.viewer.deleteSessionButton}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/** Confirms, then deletes the session with its photos and measurements. */
function DeleteSessionDialog({
  entry,
  onClose,
  onDeleted,
}: {
  entry: Entry;
  onClose: () => void;
  onDeleted: () => void;
}) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setDeleting(true);
    try {
      await api.deleteEntry(entry.id);
      onClose();
      // The viewer reloads and, the entry gone from the list, falls back to the newest one.
      onDeleted();
    } catch (e) {
      setError(e instanceof Error ? e.message : strings.errors.generic);
      setDeleting(false);
    }
  }

  return (
    <Modal title={strings.viewer.deleteSessionTitle} onClose={() => !deleting && onClose()}>
      <div className={styles.confirm}>
        <p>
          {entry.photos.length > 0
            ? strings.viewer.deleteSessionHint(formatDay(entry.taken_on), entry.photos.length)
            : strings.viewer.deleteSessionHintNoPhoto(formatDay(entry.taken_on))}
        </p>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className={styles.confirmActions}>
          <button className="btn btn-text" type="button" onClick={onClose} disabled={deleting}>
            {strings.add.cancel}
          </button>
          <button className={`btn ${styles.dangerButton}`} type="button" onClick={remove} disabled={deleting} autoFocus>
            {strings.viewer.deleteSessionButton}
          </button>
        </div>
      </div>
    </Modal>
  );
}
