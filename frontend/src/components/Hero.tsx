import { useState } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { cmToLength, formatWeight, formatDay, formatDelta, kgToUnit, lengthToCm, lengthUnit } from "../format";
import { strings } from "../strings";
import type { Entry, FramingHint, Measurement, Phase } from "../types";
import { MEASUREMENTS, PHASES } from "../types";
import { PencilIcon } from "./Icons";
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
type Tone = "positive" | "negative" | "neutral";

const METRICS: Metric[] = ["weight", "fat", ...MEASUREMENTS];

function metricValue(e: Entry, metric: Metric): number | null {
  if (metric === "weight") return e.weight_kg;
  if (metric === "fat") return e.body_fat_pct;
  return e[metric];
}

/** Green or red only where the good direction is unambiguous: body fat and waist down,
 * weight following the running phase (up in a bulk, down in a cut). */
function toneOf(metric: Metric, delta: number, phase: Phase | null): Tone {
  if (Math.abs(delta) < 0.05) return "neutral";
  let goodDown: boolean | null = null;
  if (metric === "fat" || metric === "waist_cm") goodDown = true;
  else if (metric === "weight" && phase === "cut") goodDown = true;
  else if (metric === "weight" && phase === "bulk") goodDown = false;
  if (goodDown == null) return "neutral";
  return delta < 0 === goodDown ? "positive" : "negative";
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
  return (
    <div className={styles.title}>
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
  const length = lengthUnit(unit);
  const entry = entries[index];
  const [deltaBase, setDeltaBase] = useState<DeltaBase>(readDeltaBase);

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
      <div className={`${styles.summary} ${styles.summaryEditing}`}>
        <MetricsForm
          entry={entry}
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
  // Weight and body fat are the main measures: big tiles. Tape measurements are secondary,
  // in a quieter line under them.
  const main = shown.filter((m) => m === "weight" || m === "fat");
  const secondary = shown.filter((m) => m !== "weight" && m !== "fat");
  const phase = phaseAt(entries, index)?.phase ?? null;
  const convert = (m: Metric, v: number) =>
    m === "weight" ? kgToUnit(v, unit) : m === "fat" ? v : cmToLength(v, unit);
  const unitOf = (m: Metric) => (m === "weight" ? unit : m === "fat" ? "%" : length);
  const labelOf = (m: Metric) =>
    m === "weight" ? strings.add.weight : m === "fat" ? strings.add.bodyFat : strings.measure[m];

  return (
    <div className={styles.summary}>
      <div className={styles.summaryHead}>
        {shown.length > 0 ? (
          <div className={styles.sinceGroup}>
            <span className="eyebrow">{strings.viewer.since}</span>
            <div className="segmented segmented-sm" role="group" aria-label={strings.viewer.sinceToggle}>
              {(["first", "previous"] as const).map((b) => (
                <button key={b} aria-pressed={deltaBase === b} onClick={() => chooseBase(b)}>
                  {b === "first" ? strings.viewer.sinceFirst : strings.viewer.sincePrevious}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <span />
        )}
        <button className="btn btn-sm btn-ghost" onClick={() => onEditing(true)}>
          <PencilIcon size={13} />
          {shown.length ? strings.viewer.editWeight : strings.viewer.addWeight}
        </button>
      </div>
      {shown.length === 0 ? (
        <p className={styles.noMetrics}>{strings.viewer.noMetrics}</p>
      ) : (
        <>
          <div
            className={styles.tiles}
            style={{ gridTemplateColumns: `repeat(${Math.max(main.length, 1)}, minmax(0, 1fr))` }}
          >
            {main.map((m) => {
              const raw = metricValue(entry, m);
              const base = baseValue(entries, index, deltaBase, (e) => metricValue(e, m));
              const delta = raw != null && base != null ? convert(m, raw - base) : null;
              const tone = delta != null ? toneOf(m, delta, phase) : "neutral";
              return (
                <div key={m} className={styles.tile}>
                  <span className={styles.tileLabel}>{labelOf(m)}</span>
                  <span className={`${styles.tileValue} tabular`}>
                    {raw != null ? convert(m, raw).toFixed(1) : "—"}
                    {raw != null && <span className={styles.tileUnit}>{unitOf(m)}</span>}
                  </span>
                  {delta != null ? (
                    <span className={`${styles.delta} tabular`} data-tone={tone}>
                      {formatDelta(delta, unitOf(m))}
                    </span>
                  ) : (
                    <span className={styles.deltaEmpty} aria-hidden="true">
                      —
                    </span>
                  )}
                </div>
              );
            })}
          </div>
          {secondary.length > 0 && (
            <div className={styles.measures}>
              {secondary.map((m) => {
                const raw = metricValue(entry, m);
                const base = baseValue(entries, index, deltaBase, (e) => metricValue(e, m));
                const delta = raw != null && base != null ? convert(m, raw - base) : null;
                const tone = delta != null ? toneOf(m, delta, phase) : "neutral";
                return (
                  <span key={m} className={styles.measure}>
                    <span className={styles.measureLabel}>{labelOf(m)}</span>
                    <span className="tabular">
                      {raw != null ? `${convert(m, raw).toFixed(1)} ${unitOf(m)}` : "—"}
                    </span>
                    {delta != null && (
                      <span className={`${styles.measureDelta} tabular`} data-tone={tone}>
                        {formatDelta(delta, unitOf(m))}
                      </span>
                    )}
                  </span>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** Weight, body fat, tape measurements and phase of one session. */
function MetricsForm({
  entry,
  activePhase,
  unit,
  onCancel,
  onSaved,
}: {
  entry: Entry;
  /** The phase running at this entry, set here or inherited from an earlier one. */
  activePhase: Phase | null;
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
          MEASUREMENTS.map((m) => [m, sizes[m] ? Number(lengthToCm(Number(sizes[m]), unit).toFixed(1)) : null]),
        ),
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
      </div>
      <div className={`${styles.metricGrid} ${styles.metricGridSecondary}`}>
        <span className={styles.measuresTitle}>{strings.measure.title}</span>
        {MEASUREMENTS.map((m) => (
          <span key={m}>{field(strings.measure[m], sizes[m], (v) => setSizes((s) => ({ ...s, [m]: v })), length)}</span>
        ))}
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
