import { useLayoutEffect, useMemo, useRef, useState } from "react";

import { formatDay, kgToUnit, measureToDisplay, measureUnit, parseDay } from "../format";
import { strings } from "../strings";
import type { Conditions, Entry, Measurement, Phase, WeightUnit } from "../types";
import { CONDITIONS, MEASUREMENTS } from "../types";
import styles from "./TrendsCard.module.css";

type Metric = "weight" | "fat" | Measurement;
const METRICS: Metric[] = ["weight", "fat", ...MEASUREMENTS];

const label = (m: Metric) => (m === "weight" || m === "fat" ? strings.trends[m] : strings.measure[m]);

function valueOf(e: Entry, metric: Metric, unit: WeightUnit): number | null {
  if (metric === "weight") return e.weight_kg != null ? kgToUnit(e.weight_kg, unit) : null;
  if (metric === "fat") return e.body_fat_pct;
  const value = e[metric];
  return value != null ? measureToDisplay(metric, value, unit) : null;
}

/** More measures than this: a menu instead of a row of buttons. */
const MAX_BUTTONS = 6;

const PAD = { top: 12, right: 10, bottom: 20, left: 34 };

interface Props {
  entries: Entry[]; // oldest first, same order as the scrubber
  index: number;
  unit: WeightUnit;
  onSelect: (index: number) => void;
  /** Focus mode: a slim strip under the photos, no title. */
  compact?: boolean;
}

/** Right half of the details card under the photos: one series at a time, phase bands behind it, the
 * current entry highlighted, crosshair and tooltip on hover, click to jump. */
export default function TrendsCard({ entries, index, unit, onSelect, compact = false }: Props) {
  const [metric, setMetric] = useState<Metric>("weight");
  const [conditions, setConditions] = useState<Conditions | "">("");
  // Only the measures that were recorded at least once.
  const available = METRICS.filter((m) => entries.some((e) => valueOf(e, m, unit) != null));
  const shownMetric = available.includes(metric) ? metric : (available[0] ?? "weight");
  // Conditions recorded at least once: a filter, since a waist after dinner and a fasted one
  // do not compare.
  const recorded = CONDITIONS.filter((c) => entries.some((e) => e.conditions === c));
  const filter = conditions && recorded.includes(conditions) ? conditions : "";

  return (
    <section className={`${styles.card} ${compact ? styles.compact : ""}`}>
      <header className={styles.header}>
        {!compact && <h2 className={styles.title}>{strings.trends.title}</h2>}
        {recorded.length > 0 && (
          <select
            className={`input ${styles.menu}`}
            aria-label={strings.measure.conditions}
            value={filter}
            onChange={(e) => setConditions(e.target.value as Conditions | "")}
          >
            <option value="">{strings.measure.conditionsAll}</option>
            {recorded.map((c) => (
              <option key={c} value={c}>
                {strings.measure[c]}
              </option>
            ))}
          </select>
        )}
        {available.length > MAX_BUTTONS ? (
          <select
            className={`input ${styles.menu}`}
            aria-label={strings.trends.title}
            value={shownMetric}
            onChange={(e) => setMetric(e.target.value as Metric)}
          >
            {available.map((m) => (
              <option key={m} value={m}>
                {label(m)}
              </option>
            ))}
          </select>
        ) : (
          available.length > 1 && (
            <div className="segmented segmented-sm">
              {available.map((m) => (
                <button key={m} aria-pressed={shownMetric === m} onClick={() => setMetric(m)}>
                  {label(m)}
                </button>
              ))}
            </div>
          )
        )}
      </header>
      <Chart
        entries={entries}
        index={index}
        unit={unit}
        metric={shownMetric}
        conditions={filter || null}
        onSelect={onSelect}
      />
    </section>
  );
}

function Chart({
  entries,
  index,
  unit,
  metric,
  conditions,
  onSelect,
}: Props & { metric: Metric; conditions: Conditions | null }) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 600, height: 96 });
  const [hover, setHover] = useState<number | null>(null);
  const { width, height } = size;

  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([e]) =>
      setSize({ width: e.contentRect.width, height: Math.max(64, e.contentRect.height) }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const suffix = metric === "weight" ? ` ${unit}` : metric === "fat" ? "%" : ` ${measureUnit(metric, unit)}`;

  const geometry = useMemo(() => {
    const times = entries.map((e) => parseDay(e.taken_on).getTime());
    const t0 = Math.min(...times);
    const t1 = Math.max(...times);
    // Filtered on conditions: the other entries keep their place on the time axis, no point.
    const values = entries.map((e) =>
      conditions && e.conditions !== conditions ? null : valueOf(e, metric, unit),
    );
    const present = values.filter((v): v is number => v != null);
    if (present.length < 1) return null;
    const lo = Math.min(...present);
    const hi = Math.max(...present);
    const ticks = niceTicks(lo, hi, 3);
    const y0 = ticks[0];
    const y1 = ticks[ticks.length - 1];
    const innerW = Math.max(1, width - PAD.left - PAD.right);
    const innerH = height - PAD.top - PAD.bottom;
    const x = (t: number) => PAD.left + (t1 === t0 ? innerW / 2 : ((t - t0) / (t1 - t0)) * innerW);
    const y = (v: number) => PAD.top + (y1 === y0 ? innerH / 2 : (1 - (v - y0) / (y1 - y0)) * innerH);
    const points = entries
      .map((_, i) => ({ i, v: values[i], x: x(times[i]) }))
      .filter((p): p is { i: number; v: number; x: number } => p.v != null)
      .map((p) => ({ ...p, y: y(p.v) }));
    // Phase bands: from the entry that starts a phase to the next start (or the end).
    const starts = entries.map((e, i) => (e.phase ? i : -1)).filter((i) => i >= 0);
    const bands = starts.map((start, k) => ({
      phase: entries[start].phase as Phase,
      x0: x(times[start]),
      x1: k + 1 < starts.length ? x(times[starts[k + 1]]) : PAD.left + innerW,
    }));
    // One label per year, at its first of January, when there is room before the end.
    const years: { year: number; x: number }[] = [];
    for (let year = new Date(t0).getFullYear() + 1; year <= new Date(t1).getFullYear(); year++) {
      const at = x(new Date(year, 0, 1).getTime());
      if (PAD.left + innerW - at > 24) years.push({ year, x: at });
    }
    return { points, ticks, y, bands, years, xOf: (i: number) => x(times[i]) };
  }, [entries, width, height, metric, unit, conditions]);

  if (!geometry || geometry.points.length < 2) {
    return (
      <div ref={box} className={styles.chart}>
        <p className={styles.empty}>{strings.trends.empty}</p>
      </div>
    );
  }
  const { points, ticks, y, bands, years, xOf } = geometry;
  const bottom = height - PAD.bottom;
  const path = points.map((p, k) => `${k ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join("");
  const last = points[points.length - 1];
  const area = `${path}L${last.x.toFixed(1)},${bottom}L${points[0].x.toFixed(1)},${bottom}Z`;
  const shown = hover != null ? points.find((p) => p.i === hover) : undefined;
  const current = points.find((p) => p.i === index);
  const cursorX = xOf(index);
  const gradient = `trend-fill-${metric}`;

  function nearest(clientX: number, rect: DOMRect) {
    const px = clientX - rect.left;
    let best = points[0];
    for (const p of points) if (Math.abs(p.x - px) < Math.abs(best.x - px)) best = p;
    return best.i;
  }

  return (
    <div ref={box} className={styles.chart}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`${label(metric)}: ${points.length} ${strings.trends.points}`}
        onPointerMove={(e) => setHover(nearest(e.clientX, e.currentTarget.getBoundingClientRect()))}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => onSelect(nearest(e.clientX, e.currentTarget.getBoundingClientRect()))}
      >
        <defs>
          <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" className={styles.fillTop} />
            <stop offset="1" className={styles.fillBottom} />
          </linearGradient>
        </defs>
        {bands.map((band) => (
          <g key={`${band.phase}-${band.x0}`} className={styles[`band_${band.phase}`]}>
            <title>{strings.phase[band.phase]}</title>
            <rect
              x={band.x0}
              y={PAD.top}
              width={Math.max(0, band.x1 - band.x0)}
              height={bottom - PAD.top}
              className={styles.band}
            />
            <rect
              x={band.x0 + 1}
              y={PAD.top - 6}
              width={Math.max(0, band.x1 - band.x0 - 2)}
              height={3}
              rx={1.5}
              className={styles.bandStrip}
            />
          </g>
        ))}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} className={styles.grid} />
            <text x={PAD.left - 8} y={y(t)} className={styles.tick} textAnchor="end" dominantBaseline="middle">
              {formatTick(t)}
            </text>
          </g>
        ))}
        {years.map((yr) => (
          <g key={yr.year}>
            <line x1={yr.x} x2={yr.x} y1={bottom} y2={bottom + 4} className={styles.grid} />
            <text x={yr.x} y={height - 3} className={styles.tick} textAnchor="middle">
              {yr.year}
            </text>
          </g>
        ))}
        <path d={area} fill={`url(#${gradient})`} />
        {/* Where the scrubber is. */}
        <line x1={cursorX} x2={cursorX} y1={PAD.top} y2={bottom} className={styles.cursor} />
        <path d={path} className={styles.line} />
        {points.map((p) => (
          <circle key={p.i} cx={p.x} cy={p.y} r={2.75} className={styles.dot} />
        ))}
        {shown && (
          <line x1={shown.x} x2={shown.x} y1={PAD.top} y2={bottom} className={styles.crosshair} />
        )}
        {current && (
          <g>
            <circle cx={current.x} cy={current.y} r={9} className={styles.halo} />
            <circle cx={current.x} cy={current.y} r={5} className={styles.dotCurrent} />
          </g>
        )}
      </svg>
      {shown && (
        <div
          className={styles.tooltip}
          style={{ left: Math.min(Math.max(shown.x, 64), width - 64), top: shown.y }}
          data-below={shown.y < height / 2 || undefined}
        >
          <strong className="tabular">
            {shown.v.toFixed(1)}
            {suffix}
          </strong>
          <span>{formatDay(entries[shown.i].taken_on)}</span>
        </div>
      )}
      <table className="visually-hidden">
        <caption>{label(metric)}</caption>
        <tbody>
          {points.map((p) => (
            <tr key={p.i}>
              <th scope="row">{formatDay(entries[p.i].taken_on)}</th>
              <td>
                {p.v.toFixed(1)}
                {suffix}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Round tick values spanning [lo, hi]. */
function niceTicks(lo: number, hi: number, count: number): number[] {
  if (lo === hi) {
    lo -= 1;
    hi += 1;
  }
  const raw = (hi - lo) / (count - 1);
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * magnitude).find((s) => s >= raw) ?? raw;
  const start = Math.floor(lo / step) * step;
  const end = Math.ceil(hi / step) * step;
  const ticks = [];
  for (let v = start; v <= end + step / 2; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

const formatTick = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(1));
