import { useMemo, useRef } from "react";

import { strings } from "../strings";
import type { Timeline, TimelineItem } from "../types";
import Guides from "./Guides";
import styles from "./Stage.module.css";

// Images kept mounted around the current one, so scrubbing never waits for a download or
// a decode. Once mounted, an image stays mounted.
const PRELOAD_NEIGHBOURS = 4;

interface Props {
  title: string;
  timeline: Timeline | null;
  entryId: number | null;
  width: number;
  height: number;
  showGuides?: boolean;
  onAdjust?: (photoId: number) => void;
}

/**
 * One slot of the current entry, rendered in the reference frame of its timeline:
 * viewBox "0 0 refAspect 1", each photo an <image> of size aspect x 1 placed with the
 * alignment matrix from the API. The browser resamples once, from the display variant.
 */
export default function Stage({
  title,
  timeline,
  entryId,
  width,
  height,
  showGuides,
  onAdjust,
}: Props) {
  const items = timeline?.items ?? [];
  const index = items.findIndex((item) => item.entry_id === entryId);
  const current: TimelineItem | undefined = items[index];
  const mounted = useRef(new Set<number>());

  const visible = useMemo(() => {
    if (index >= 0) {
      const lo = Math.max(0, index - PRELOAD_NEIGHBOURS);
      const hi = Math.min(items.length - 1, index + PRELOAD_NEIGHBOURS);
      for (let i = lo; i <= hi; i++) mounted.current.add(items[i].photo_id);
    }
    return items.filter((item) => mounted.current.has(item.photo_id));
  }, [items, index]);

  const refAspect = timeline?.ref_aspect ?? width / height;
  return (
    <figure className={styles.stage} style={{ width, height }}>
      {timeline && (
        <svg
          className={styles.svg}
          viewBox={`0 0 ${refAspect} 1`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={current ? `${title}, ${current.taken_on}` : title}
        >
          {visible.map((item) => (
            <image
              key={item.photo_id}
              href={item.urls.display}
              x={0}
              y={0}
              width={item.aspect}
              height={1}
              preserveAspectRatio="none"
              transform={`matrix(${item.matrix.join(" ")})`}
              visibility={item === current ? "visible" : "hidden"}
            />
          ))}
          {showGuides && <Guides guides={timeline.guides} width={refAspect} />}
        </svg>
      )}
      {!current && <span className={styles.empty}>{strings.viewer.noPhoto}</span>}

      <figcaption className={styles.caption}>
        <span className="chip">{title}</span>
        {current?.is_reference && <span className="chip">{strings.hints.reference}</span>}
      </figcaption>
      {current && <StatusChip item={current} />}
      {current && onAdjust && (
        <button className={`chip ${styles.adjust}`} onClick={() => onAdjust(current.photo_id)}>
          {strings.adjust.open}
        </button>
      )}
    </figure>
  );
}

function StatusChip({ item }: { item: TimelineItem }) {
  const hints = item.flags.includes("camera")
    ? strings.hints.camera
    : item.align_reason === "camera distance or angle looks different"
      ? strings.hints.camera
      : null;
  if (item.align_status === "good" && !hints) return null;
  const warn = item.align_status === "review" || item.align_status === "poor";
  const text = item.align_status === "good" ? hints : strings.status[item.align_status];
  const detail = [item.align_reason, hints].filter(Boolean).join(" · ");
  return (
    <span
      className={`chip chip-dot ${warn ? "chip-warn" : ""} ${styles.status}`}
      title={detail || undefined}
    >
      {text}
    </span>
  );
}
