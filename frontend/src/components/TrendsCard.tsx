import { useLayoutEffect, useMemo, useRef, useState } from "react";

import { cmToLength, formatDay, kgToUnit, lengthUnit, parseDay } from "../format";
import { strings } from "../strings";
import type { Entry, Measurement, Phase, WeightUnit } from "../types";
import { MEASUREMENTS } from "../types";
import styles from "./TrendsCard.module.css";

type Metric = "weight" | "fat" | Measurement;
const METRICS: Metric[] = ["weight", "fat", ...MEASUREMENTS];

const label = (m: Metric) => (m === "weight" || m === "fat" ? strings.trends[m] : strings.measure[m]);

function valueOf(e: Entry, metric: Metric, unit: WeightUnit): number | null {
  if (metric === "weight") return e.weight_kg != null ? kgToUnit(e.weight_kg, unit) : null;
  if (metric === "fat") return e.body_fat_pct;
  const cm = e[metric];
  return cm != null ? cmToLength(cm, unit) : null;
}

const HEIGHT = 150;
const PAD = { top: 12, right: 16, bottom: 22, left: 44 };

interface Props {
  entries: Entry[]; // oldest first, same order as the scrubber
  index: number;
  unit: WeightUnit;
  onSelect: (index: number) => void;
}

/** Secondary card under the photos: one series (weight or body fat), one point per entry,
 * a marker that follows the scrubber, crosshair and tooltip on hover, click to jump. */
export default function TrendsCard({ entries, index, unit, onSelect }: Props) {
  const [open, setOpen] = useState(false);
  const [metric, setMetric] = useState<Metric>("weight");
  // Only the measures that were recorded at least once.
  const available = METRICS.filter((m) => entries.some((e) => valueOf(e, m, unit) != null));
  const shownMetric = available.includes(metric) ? metric : (available[0] ?? "weight");

  return (
    <section className={`card ${styles.card}`}>
      <header className={styles.header}>
        <button className={styles.toggle} aria-expanded={open} onClick={() => setOpen((v) => !v)}>
          <span className={styles.chevron} data-open={open} aria-hidden="true">›</span>
          {strings.trends.title}
        </button>
        {open && available.length > 1 && (
          <div className="segmented segmented-sm">
            {available.map((m) => (
              <button key={m} aria-pressed={shownMetric === m} onClick={() => setMetric(m)}>
                {label(m)}
              </button>
            ))}
          </div>
        )}
      </header>
      {open && (
        <Chart entries={entries} index={index} unit={unit} metric={shownMetric} onSelect={onSelect} />
      )}
    </section>
  );
}

function Chart({ entries, index, unit, metric, onSelect }: Props & { metric: Metric }) {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const [hover, setHover] = useState<number | null>(null);

  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    const observer = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const suffix = metric === "weight" ? ` ${unit}` : metric === "fat" ? "%" : ` ${lengthUnit(unit)}`;

  const geometry = useMemo(() => {
    const times = entries.map((e) => parseDay(e.taken_on).getTime());
    const t0 = Math.min(...times);
    const t1 = Math.max(...times);
    const values = entries.map((e) => valueOf(e, metric, unit));
    const present = values.filter((v): v is number => v != null);
    if (present.length < 1) return null;
    const lo = Math.min(...present);
    const hi = Math.max(...present);
    const ticks = niceTicks(lo, hi, 4);
    const y0 = ticks[0];
    const y1 = ticks[ticks.length - 1];
    const innerW = Math.max(1, width - PAD.left - PAD.right);
    const innerH = HEIGHT - PAD.top - PAD.bottom;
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
    return { points, ticks, y, bands, xOf: (i: number) => x(times[i]) };
  }, [entries, width, metric, unit]);

  if (!geometry || geometry.points.length < 2) {
    return (
      <div ref={box}>
        <p className={styles.empty}>{strings.trends.empty}</p>
      </div>
    );
  }
  const { points, ticks, y, bands, xOf } = geometry;
  const path = points.map((p, k) => `${k ? "L" : "M"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join("");
  const active = hover ?? index;
  const shown = points.find((p) => p.i === active);
  const cursorX = xOf(index);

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
        height={HEIGHT}
        role="img"
        aria-label={`${label(metric)}: ${points.length} ${strings.trends.points}`}
        onPointerMove={(e) => setHover(nearest(e.clientX, e.currentTarget.getBoundingClientRect()))}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => onSelect(nearest(e.clientX, e.currentTarget.getBoundingClientRect()))}
      >
        {bands.map((band) => (
          <rect
            key={`${band.phase}-${band.x0}`}
            x={band.x0}
            y={PAD.top}
            width={Math.max(0, band.x1 - band.x0)}
            height={HEIGHT - PAD.top - PAD.bottom}
            className={`${styles.band} ${styles[`band_${band.phase}`]}`}
          >
            <title>{strings.phase[band.phase]}</title>
          </rect>
        ))}
        {ticks.map((t) => (
          <g key={t}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} className={styles.grid} />
            <text x={PAD.left - 8} y={y(t)} className={styles.tick} textAnchor="end" dominantBaseline="middle">
              {formatTick(t)}
            </text>
          </g>
        ))}
        {/* Where the scrubber is. */}
        <line x1={cursorX} x2={cursorX} y1={PAD.top} y2={HEIGHT - PAD.bottom} className={styles.cursor} />
        <path d={path} className={styles.line} />
        {points.map((p) => (
          <circle
            key={p.i}
            cx={p.x}
            cy={p.y}
            r={p.i === index ? 5.5 : 4}
            className={`${styles.dot} ${p.i === index ? styles.dotCurrent : ""}`}
          />
        ))}
        {hover != null && shown && (
          <line x1={shown.x} x2={shown.x} y1={PAD.top} y2={HEIGHT - PAD.bottom} className={styles.crosshair} />
        )}
      </svg>
      {shown && (
        <div
          className={styles.tooltip}
          style={{ left: Math.min(Math.max(shown.x, 70), width - 70), top: Math.max(shown.y - 52, 0) }}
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
