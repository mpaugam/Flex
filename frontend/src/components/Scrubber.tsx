import { useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

import { formatDay, formatMonth, parseDay } from "../format";
import { strings } from "../strings";
import type { Phase } from "../types";
import styles from "./Scrubber.module.css";

const PAD = 28; // px kept free at both ends of the rail
const MIN_LABEL_GAP = 18; // px between two labels

interface Props {
  days: string[]; // entry dates, oldest first
  /** Phase started by each entry (null: the previous one goes on). */
  phases?: (Phase | null)[];
  index: number;
  onChange: (index: number) => void;
}

/**
 * Vertical timeline like Google Photos: newest at the top, ticks placed proportionally to
 * time, month and year labels, a thumb that snaps to the nearest entry. Drag, click, arrow
 * keys, Home and End. No animation while scrubbing so the photos change instantly.
 */
export default function Scrubber({ days, phases = [], index, onChange }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(0);
  const dragging = useRef(false);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([e]) => setHeight(e.contentRect.height));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const positions = useMemo(() => {
    const times = days.map((d) => parseDay(d).getTime());
    const min = Math.min(...times);
    const max = Math.max(...times);
    const span = Math.max(1, height - 2 * PAD);
    return times.map((t) => (max === min ? height / 2 : PAD + ((max - t) / (max - min)) * span));
  }, [days, height]);

  const labels = useMemo(() => {
    // Newest first, as displayed. A year label when the year changes, else a month label,
    // skipped when it would overlap the previous one.
    const out: { y: number; text: string; year: boolean }[] = [];
    let lastY = -Infinity;
    let lastYear: number | null = null;
    for (let i = days.length - 1; i >= 0; i--) {
      const date = parseDay(days[i]);
      const year = date.getFullYear();
      const isYear = year !== lastYear;
      const y = positions[i];
      if (isYear || y - lastY >= MIN_LABEL_GAP) {
        if (y - lastY < MIN_LABEL_GAP && out.length && !out[out.length - 1].year) out.pop();
        out.push({ y, text: isYear ? String(year) : formatMonth(date), year: isYear });
        lastY = y;
      }
      lastYear = year;
    }
    return out;
  }, [days, positions]);

  // Phase bands: from the entry that starts a phase to the entry before the next start
  // (or the newest entry), drawn beside the rail.
  const bands = useMemo(() => {
    const out: { phase: Phase; top: number; bottom: number }[] = [];
    const starts = phases.map((p, i) => (p ? i : -1)).filter((i) => i >= 0);
    starts.forEach((start, k) => {
      const end = k + 1 < starts.length ? starts[k + 1] : days.length - 1;
      const phase = phases[start] as Phase;
      const a = positions[start];
      const b = positions[end];
      if (a === undefined || b === undefined) return;
      out.push({ phase, top: Math.min(a, b) - 3, bottom: Math.max(a, b) + 3 });
    });
    return out;
  }, [phases, positions, days.length]);

  function nearest(clientY: number): number {
    const top = ref.current?.getBoundingClientRect().top ?? 0;
    const y = clientY - top;
    let best = 0;
    positions.forEach((p, i) => {
      if (Math.abs(p - y) < Math.abs(positions[best] - y)) best = i;
    });
    return best;
  }

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    dragging.current = true;
    event.currentTarget.setPointerCapture(event.pointerId);
    onChange(nearest(event.clientY));
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (dragging.current) {
      const next = nearest(event.clientY);
      if (next !== index) onChange(next);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const last = days.length - 1;
    const keys: Record<string, number> = {
      ArrowUp: Math.min(last, index + 1),
      ArrowRight: Math.min(last, index + 1),
      ArrowDown: Math.max(0, index - 1),
      ArrowLeft: Math.max(0, index - 1),
      Home: last,
      End: 0,
    };
    if (event.key in keys) {
      event.preventDefault();
      onChange(keys[event.key]);
    }
  }

  return (
    <div
      ref={ref}
      className={styles.scrubber}
      role="slider"
      tabIndex={0}
      aria-label={strings.viewer.timeline}
      aria-orientation="vertical"
      aria-valuemin={0}
      aria-valuemax={days.length - 1}
      aria-valuenow={index}
      aria-valuetext={days[index] ? formatDay(days[index]) : undefined}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={() => (dragging.current = false)}
      onPointerCancel={() => (dragging.current = false)}
      onKeyDown={onKeyDown}
    >
      <div className={styles.rail} />
      {bands.map((band) => (
        <div
          key={`${band.phase}-${band.top}`}
          className={`${styles.band} ${styles[`band_${band.phase}`]}`}
          style={{ top: band.top, height: band.bottom - band.top }}
          title={strings.phase[band.phase]}
        />
      ))}
      {positions.map((y, i) => (
        <div
          key={days[i] + i}
          className={`${styles.tick} ${i === index ? styles.tickActive : ""}`}
          style={{ top: y }}
        />
      ))}
      {labels.map((label) => (
        <span
          key={`${label.text}-${label.y}`}
          className={`${styles.label} ${label.year ? styles.year : ""}`}
          style={{ top: label.y }}
        >
          {label.text}
        </span>
      ))}
      {height > 0 && positions[index] !== undefined && (
        <div className={styles.thumb} style={{ top: positions[index] }} />
      )}
    </div>
  );
}
