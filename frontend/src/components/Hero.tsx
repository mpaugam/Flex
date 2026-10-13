import { useEffect, useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { cmToLength, formatDay, formatDelta, formatWeight, kgToUnit, lengthToCm, lengthUnit } from "../format";
import { strings } from "../strings";
import type { Entry, FramingHint, Measurement, Phase } from "../types";
import { MEASUREMENTS, PHASES } from "../types";
import styles from "./Viewer.module.css";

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

export interface FramingRow {
  title: string;
  hints: FramingHint[];
}

export default function Hero({
  entries,
  index,
  framing,
  onChanged,
}: {
  entries: Entry[];
  index: number;
  framing: FramingRow[];
  onChanged: () => void;
}) {
  const { user } = useAuth();
  const unit = user?.weight_unit ?? "kg";
  const length = lengthUnit(unit);
  const entry = entries[index];
  const [editing, setEditing] = useState(false);
  const [deltaBase, setDeltaBase] = useState<DeltaBase>(readDeltaBase);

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
  if (entry.body_fat_pct != null) metrics.push(`${entry.body_fat_pct.toFixed(1)}% ${strings.measure.bodyFat}`);
  for (const name of MEASUREMENTS) {
    const cm = entry[name];
    if (cm != null) metrics.push(`${strings.measure[name]} ${cmToLength(cm, unit).toFixed(1)} ${length}`);
  }

  const deltas: string[] = [];
  const baseWeight = baseValue(entries, index, deltaBase, (e) => e.weight_kg);
  if (entry.weight_kg != null && baseWeight != null) {
    deltas.push(formatDelta(kgToUnit(entry.weight_kg - baseWeight, unit), unit));
  }
  const baseFat = baseValue(entries, index, deltaBase, (e) => e.body_fat_pct);
  if (entry.body_fat_pct != null && baseFat != null) {
    deltas.push(formatDelta(entry.body_fat_pct - baseFat, "%"));
  }
  const baseWaist = baseValue(entries, index, deltaBase, (e) => e.waist_cm);
  if (entry.waist_cm != null && baseWaist != null) {
    deltas.push(`${strings.measure.waist_cm} ${formatDelta(cmToLength(entry.waist_cm - baseWaist, unit), length)}`);
  }

  const phase = phaseAt(entries, index);
  const tips = framing.filter((row) => row.hints.length > 0);

  return (
    <div className={styles.hero}>
      <h1 className={`${styles.date} tabular`}>
        {formatDay(entry.taken_on)}
        {phase && (
          <span className={`${styles.phase} ${styles[`phase_${phase.phase}`]}`} title={`${strings.phase.since} ${formatDay(phase.since)}`}>
            {strings.phase[phase.phase]}
          </span>
        )}
      </h1>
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
      {!editing && tips.length > 0 && (
        <p className={styles.framing}>
          <span className={styles.framingTitle}>{strings.framing.title}</span>
          {tips.map((row) => `${row.title}: ${row.hints.map(framingText).join(", ")}`).join(" · ")}
        </p>
      )}
    </div>
  );
}

/** Weight, body fat, tape measurements and phase of one session. */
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
  const length = lengthUnit(unit);
  const [weight, setWeight] = useState(entry.weight_kg != null ? kgToUnit(entry.weight_kg, unit).toFixed(1) : "");
  const [fat, setFat] = useState(entry.body_fat_pct != null ? String(entry.body_fat_pct) : "");
  const [sizes, setSizes] = useState<Record<Measurement, string>>(() =>
    Object.fromEntries(
      MEASUREMENTS.map((m) => [m, entry[m] != null ? cmToLength(entry[m] as number, unit).toFixed(1) : ""]),
    ) as Record<Measurement, string>,
  );
  const [phase, setPhase] = useState<Phase | "">(entry.phase ?? "");
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    try {
      await api.updateEntry(entry.id, {
        weight: weight ? Number(weight) : null,
        unit,
        body_fat_pct: fat ? Number(fat) : null,
        ...Object.fromEntries(
          MEASUREMENTS.map((m) => [m, sizes[m] ? Number(lengthToCm(Number(sizes[m]), unit).toFixed(1)) : null]),
        ),
        phase: phase || null,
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
      <div className={styles.metricGrid}>
        {field(strings.add.weight, weight, setWeight, unit, true)}
        {field(strings.add.bodyFat, fat, setFat, "%")}
        {MEASUREMENTS.map((m) => (
          <span key={m}>{field(strings.measure[m], sizes[m], (v) => setSizes((s) => ({ ...s, [m]: v })), length)}</span>
        ))}
        <label className={styles.metricField}>
          <span>{strings.phase.starts}</span>
          <select className="input" value={phase} onChange={(e) => setPhase(e.target.value as Phase | "")}>
            <option value="">{strings.phase.none}</option>
            {PHASES.map((p) => (
              <option key={p} value={p}>
                {strings.phase[p]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className={styles.metricActions}>
        <button className="btn btn-primary" type="submit">
          {strings.add.saveShort}
        </button>
        <button className="btn btn-ghost" type="button" onClick={onCancel}>
          {strings.add.cancel}
        </button>
        {error && <span className="error">{error}</span>}
      </div>
    </form>
  );
}
