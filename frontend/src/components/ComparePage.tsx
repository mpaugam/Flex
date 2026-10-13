import { useEffect, useMemo, useRef, useState, type PointerEvent } from "react";

import { api } from "../api";
import { useAuth } from "../auth";
import { formatDay, formatDelta, kgToUnit } from "../format";
import { useSearch } from "../router";
import { strings } from "../strings";
import type { Slot, Timeline, TimelineItem, TimelineSlot } from "../types";
import ExportMenu from "./ExportMenu";
import Guides from "./Guides";
import { ChevronDownIcon, GuidesIcon } from "./Icons";
import styles from "./ComparePage.module.css";

type Mode = "wipe" | "blend" | "difference";

const keyOf = (s: { slot: Slot; label: string | null }) => `${s.slot}:${s.label ?? ""}`;

/** Before/after of one slot: two aligned photos in the reference frame, compared with a
 * wipe line or an opacity blend. */
export default function ComparePage() {
  const { user } = useAuth();
  const unit = user?.weight_unit ?? "kg";
  const search = useSearch();
  const [slots, setSlots] = useState<TimelineSlot[]>([]);
  const [current, setCurrent] = useState<string | null>(null);
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [a, setA] = useState<number | null>(null);
  const [b, setB] = useState<number | null>(null);
  const [mode, setMode] = useState<Mode>("wipe");
  const [split, setSplit] = useState(0.5);
  const [opacity, setOpacity] = useState(0.5);
  const [showGuides, setShowGuides] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .timelineSlots()
      .then((list) => {
        setSlots(list);
        const wanted = search.get("slot");
        const first =
          list.find((s) => s.slot === wanted && s.count > 1) ?? list.find((s) => s.count > 1);
        if (first) setCurrent(keyOf(first));
      })
      .catch(() => setError(strings.errors.generic));
    // Read the URL once, on arrival.
  }, []);

  useEffect(() => {
    const chosen = slots.find((s) => keyOf(s) === current);
    if (!chosen) return;
    // A slow answer for a slot the user already left must not replace the current one.
    let stale = false;
    api
      .timeline(chosen.slot, chosen.label)
      .then((t) => {
        if (stale) return;
        setTimeline(t);
        setError(null);
        const entryA = Number(search.get("a"));
        const entryB = Number(search.get("b"));
        const aItem = t.items.find((i) => i.entry_id === entryA) ?? t.items[0];
        const bItem = t.items.find((i) => i.entry_id === entryB) ?? t.items[t.items.length - 1];
        setA(aItem?.photo_id ?? null);
        setB(bItem?.photo_id ?? null);
      })
      .catch(() => {
        if (!stale) setError(strings.errors.generic);
      });
    return () => {
      stale = true;
    };
  }, [current, slots]);

  const itemA = timeline?.items.find((i) => i.photo_id === a);
  const itemB = timeline?.items.find((i) => i.photo_id === b);
  const frame = timeline?.frame ?? [0, 0, 0.6, 1];

  return (
    <main className={styles.page}>
      <div className={styles.toolbar}>
        <div className="segmented" role="tablist">
          {slots
            .filter((s) => s.count > 1)
            .map((s) => (
              <button
                key={keyOf(s)}
                role="tab"
                aria-selected={keyOf(s) === current}
                onClick={() => setCurrent(keyOf(s))}
              >
                {s.slot === "bonus" && s.label ? s.label : strings.slots[s.slot]}
              </button>
            ))}
        </div>
        <div className="segmented">
          {(["wipe", "blend", "difference"] as Mode[]).map((m) => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>
              {strings.compare[m]}
            </button>
          ))}
        </div>
        <button
          className={styles.toggle}
          aria-pressed={showGuides}
          onClick={() => setShowGuides((v) => !v)}
        >
          <GuidesIcon size={15} />
          {strings.nav.guides}
        </button>
        {timeline && itemA && itemB && (
          <div className={styles.exportSlot}>
            <ExportMenu slot={timeline.slot} a={itemA} b={itemB} items={timeline.items} />
          </div>
        )}
      </div>

      {!timeline ? (
        <p className={styles.message}>
          {error ??
            (slots.length && !slots.some((s) => s.count > 1)
              ? strings.compare.needTwo
              : strings.viewer.loading)}
        </p>
      ) : (
        <div className={styles.body}>
          <div className={styles.column}>
            <Side
              label={strings.compare.before}
              items={timeline.items}
              value={a}
              onChange={setA}
              align="left"
              unit={unit}
              item={itemA}
            />
          </div>
          <Stage
            frame={frame}
            a={itemA}
            b={itemB}
            mode={mode}
            split={split}
            opacity={opacity}
            onSplit={setSplit}
            guides={showGuides ? timeline.guides : null}
          />
          <div className={styles.column}>
            <Side
              label={strings.compare.after}
              items={timeline.items}
              value={b}
              onChange={setB}
              align="right"
              unit={unit}
              item={itemB}
            />
            {itemA && itemB && <Delta a={itemA} b={itemB} unit={unit} />}
          </div>
        </div>
      )}

      {timeline && itemA && itemB && (
        <div className={styles.footer}>
          {mode === "blend" ? (
            <label className={styles.slider}>
              <span>{strings.compare.blend}</span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={opacity}
                onChange={(e) => setOpacity(Number(e.target.value))}
              />
            </label>
          ) : (
            <span className={styles.hint}>
              {mode === "difference" ? strings.compare.differenceHint : strings.compare.wipeHint}
            </span>
          )}
        </div>
      )}
    </main>
  );
}

function Side({
  label,
  items,
  value,
  onChange,
  align,
  unit,
  item,
}: {
  label: string;
  items: TimelineItem[];
  value: number | null;
  onChange: (id: number) => void;
  align: "left" | "right";
  unit: "kg" | "lb";
  item?: TimelineItem;
}) {
  return (
    <div className={`${styles.side} ${align === "right" ? styles.right : ""}`}>
      {/* The session picker as a tile (the Android app's SessionPicker): the native select
          covers the whole tile, the date is drawn on it. */}
      <label className={styles.picker}>
        <span className={styles.sideLabel}>{label}</span>
        <span className={`${styles.pickerValue} tabular`} aria-hidden="true">
          {item ? formatDay(item.taken_on) : "—"}
        </span>
        <ChevronDownIcon size={18} className={styles.chevron} />
        <select
          className={`tabular ${styles.pickerSelect}`}
          value={value ?? ""}
          aria-label={label}
          onChange={(e) => onChange(Number(e.target.value))}
        >
          {items.map((i) => (
            <option key={i.photo_id} value={i.photo_id}>
              {formatDay(i.taken_on)}
            </option>
          ))}
        </select>
      </label>
      {item?.weight_kg != null && (
        <div className={styles.metric}>
          <span className={styles.metricLabel}>{strings.add.weight}</span>
          <span className={`${styles.metricValue} tabular`}>
            {kgToUnit(item.weight_kg, unit).toFixed(1)}
            <span className={styles.metricUnit}>{unit}</span>
          </span>
        </div>
      )}
      {item?.body_fat_pct != null && (
        <div className={styles.metric}>
          <span className={styles.metricLabel}>{strings.add.bodyFat}</span>
          <span className={`${styles.metricValue} tabular`}>
            {item.body_fat_pct.toFixed(1)}
            <span className={styles.metricUnit}>%</span>
          </span>
        </div>
      )}
    </div>
  );
}

function Delta({ a, b, unit }: { a: TimelineItem; b: TimelineItem; unit: "kg" | "lb" }) {
  const days = Math.round((Date.parse(b.taken_on) - Date.parse(a.taken_on)) / 86400000);
  const fat =
    a.body_fat_pct != null && b.body_fat_pct != null ? b.body_fat_pct - a.body_fat_pct : null;
  return (
    <div className={styles.change}>
      <span className={styles.metricLabel}>{strings.compare.change}</span>
      <span className={`${styles.days} tabular`}>
        {Math.abs(days)} <span>{strings.compare.days}</span>
      </span>
      <div className={styles.pills}>
        {a.weight_kg != null && b.weight_kg != null && (
          <span className={`${styles.pill} tabular`}>
            {formatDelta(kgToUnit(b.weight_kg - a.weight_kg, unit), unit)}
          </span>
        )}
        {fat != null && (
          <span className={`${styles.pill} tabular`}>
            {formatDelta(fat, "%")} {strings.measure.bodyFat}
          </span>
        )}
      </div>
    </div>
  );
}

function Stage({
  frame,
  a,
  b,
  mode,
  split,
  opacity,
  onSplit,
  guides,
}: {
  frame: [number, number, number, number];
  a?: TimelineItem;
  b?: TimelineItem;
  mode: Mode;
  split: number;
  opacity: number;
  onSplit: (value: number) => void;
  guides: Timeline["guides"] | null;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const dragging = useRef(false);
  const clipId = useMemo(() => `wipe-${Math.random().toString(36).slice(2)}`, []);

  const [fx, fy, fw, fh] = frame;

  function move(event: PointerEvent<SVGSVGElement>) {
    // Pointer position in the SVG's own units, so the line follows the pointer exactly.
    const ctm = svg.current?.getScreenCTM();
    if (!ctm) return;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(ctm.inverse());
    onSplit(Math.min(1, Math.max(0, (p.x - fx) / fw)));
  }

  const image = (item: TimelineItem, extra: Record<string, unknown> = {}) => (
    <image
      href={item.urls.display}
      width={item.aspect}
      height={1}
      preserveAspectRatio="none"
      transform={`matrix(${item.matrix.join(" ")})`}
      {...extra}
    />
  );

  const x = fx + split * fw;
  return (
    <svg
      ref={svg}
      className={`${styles.stage} ${mode === "wipe" ? styles.wipe : ""}`}
      style={{ aspectRatio: fw / fh, isolation: "isolate" }}
      viewBox={`${fx} ${fy} ${fw} ${fh}`}
      tabIndex={0}
      role="img"
      aria-label={a && b ? `${formatDay(a.taken_on)} / ${formatDay(b.taken_on)}` : undefined}
      onPointerDown={(e) => {
        if (mode !== "wipe") return;
        dragging.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
        move(e);
      }}
      onPointerMove={(e) => dragging.current && move(e)}
      onPointerUp={() => (dragging.current = false)}
      onKeyDown={(e) => {
        if (mode !== "wipe") return;
        const step = e.shiftKey ? 0.1 : 0.02;
        if (e.key === "ArrowLeft") onSplit(Math.max(0, split - step));
        if (e.key === "ArrowRight") onSplit(Math.min(1, split + step));
      }}
    >
      <defs>
        <clipPath id={clipId}>
          <rect x={x} y={fy} width={fx + fw - x} height={fh} />
        </clipPath>
      </defs>
      <rect x={fx} y={fy} width={fw} height={fh} className={styles.backdrop} />
      {a && image(a)}
      {/* The clip goes on a group: on the <image> itself it would be moved by the
          image's alignment transform and no longer match the line. */}
      {b && mode === "wipe" && <g clipPath={`url(#${clipId})`}>{image(b)}</g>}
      {b && mode === "blend" && image(b, { opacity })}
      {/* Difference: identical pixels turn black, whatever changed lights up. Only
          meaningful because both photos are aligned in the same frame. */}
      {b && mode === "difference" && image(b, { style: { mixBlendMode: "difference" } })}
      {guides && <Guides guides={guides} x={fx} width={fw} />}
      {mode === "wipe" && (
        <g pointerEvents="none">
          <line
            x1={x}
            x2={x}
            y1={fy}
            y2={fy + fh}
            stroke="#fff"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
          />
          <circle
            cx={x}
            cy={fy + fh / 2}
            r={fh * 0.018}
            fill="#fff"
            stroke="rgb(0 0 0 / 0.25)"
            strokeWidth={1}
            vectorEffect="non-scaling-stroke"
          />
        </g>
      )}
    </svg>
  );
}
