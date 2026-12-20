import { useMemo, useRef, useState } from "react";

import { strings } from "../strings";
import type { Timeline, TimelineItem } from "../types";
import Guides from "./Guides";
import EyeIcon from "./EyeIcon";
import styles from "./Stage.module.css";
import { ColourFilters, colourFilterId } from "./ColourFilter";

// Images kept mounted around the current one, so scrubbing never waits for a download or
// a decode. Once mounted, an image stays mounted.
const PRELOAD_NEIGHBOURS = 4;

const GHOST_OPACITY = 0.35;
const BLUR = 0.014; // background blur radius, fraction of the photo height

interface Props {
  title: string;
  timeline: Timeline | null;
  entryId: number | null;
  width: number;
  height: number;
  showGuides?: boolean;
  /** Overlay the previous photo of this timeline, faintly, to see what moved. */
  ghost?: boolean;
  /** Even out white balance and exposure against the reference. */
  evenColours?: boolean;
  /** Blur everything but the person (needs the photo's mask from the server). */
  blurBackground?: boolean;
  onAdjust?: (photoId: number) => void;
  /** Add the missing photo of this slot to the current entry, or replace it. */
  onUpload?: (file: File) => Promise<void>;
  /** Shows an eye in the label that hides this timeline (the Extra one). */
  onHide?: () => void;
  /** Delete the photo shown (the caller confirms first). */
  onDelete?: (photoId: number) => void;
}

/**
 * One slot of the current entry, rendered in the reference frame of its timeline:
 * the viewBox is the timeline's display frame (same aspect for every slot), each photo an
 * <image> of size aspect x 1 placed with the
 * alignment matrix from the API. The browser resamples once, from the display variant.
 */
export default function Stage({
  title,
  timeline,
  entryId,
  width,
  height,
  showGuides,
  ghost,
  evenColours = false,
  blurBackground = false,
  onAdjust,
  onUpload,
  onHide,
  onDelete,
}: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const pickFile = () => fileInput.current?.click();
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

  const [fx, fy, fw, fh] = timeline?.frame ?? [0, 0, width / height, 1];
  return (
    <figure className={styles.stage} style={{ width, height }}>
      {timeline && (
        <svg
          className={styles.svg}
          viewBox={`${fx} ${fy} ${fw} ${fh}`}
          preserveAspectRatio="xMidYMid meet"
          role="img"
          aria-label={current ? `${title}, ${current.taken_on}` : title}
        >
          <ColourFilters items={visible} enabled={evenColours} />
          {blurBackground && (
            <defs>
              {/* In photo units (height 1); duplicate edges so the borders do not darken. */}
              <filter id="bg-blur" x="-5%" y="-5%" width="110%" height="110%">
                <feGaussianBlur stdDeviation={BLUR} edgeMode="duplicate" />
              </filter>
            </defs>
          )}
          {visible.map((item) =>
            blurBackground && item === current && item.urls.mask ? (
              // The sharp photo through the person mask, over a blurred copy of itself.
              <g
                key={item.photo_id}
                transform={`matrix(${item.matrix.join(" ")})`}
                filter={
                  colourFilterId(item, evenColours) &&
                  `url(#${colourFilterId(item, evenColours)})`
                }
              >
                <mask
                  id={`person-${item.photo_id}`}
                  maskUnits="userSpaceOnUse"
                  x={0}
                  y={0}
                  width={item.aspect}
                  height={1}
                >
                  <image
                    href={item.urls.mask}
                    width={item.aspect}
                    height={1}
                    preserveAspectRatio="none"
                  />
                </mask>
                <image
                  href={item.urls.display}
                  width={item.aspect}
                  height={1}
                  preserveAspectRatio="none"
                  filter="url(#bg-blur)"
                />
                <image
                  href={item.urls.display}
                  width={item.aspect}
                  height={1}
                  preserveAspectRatio="none"
                  mask={`url(#person-${item.photo_id})`}
                />
              </g>
            ) : (
              <image
                key={item.photo_id}
                filter={
                  colourFilterId(item, evenColours) &&
                  `url(#${colourFilterId(item, evenColours)})`
                }
                href={item.urls.display}
                x={0}
                y={0}
                width={item.aspect}
                height={1}
                preserveAspectRatio="none"
                transform={`matrix(${item.matrix.join(" ")})`}
                visibility={item === current ? "visible" : "hidden"}
              />
            ),
          )}
          {ghost && current && index > 0 && (
            <image
              key={`ghost-${items[index - 1].photo_id}`}
              href={items[index - 1].urls.display}
              x={0}
              y={0}
              width={items[index - 1].aspect}
              height={1}
              preserveAspectRatio="none"
              transform={`matrix(${items[index - 1].matrix.join(" ")})`}
              opacity={GHOST_OPACITY}
              pointerEvents="none"
            />
          )}
          {showGuides && <Guides guides={timeline.guides} x={fx} width={fw} />}
        </svg>
      )}
      {!current && (
        <div className={styles.empty}>
          <span>
            {uploading ? strings.viewer.uploading : strings.viewer.noPhoto}
          </span>
          {onUpload && entryId != null && !uploading && (
            <button className="btn" onClick={pickFile}>
              {strings.viewer.addPhoto}
            </button>
          )}
        </div>
      )}
      {onUpload && (
        <input
          ref={fileInput}
          type="file"
          accept="image/*,.heic,.heif"
          hidden
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            setUploading(true);
            try {
              await onUpload(file);
            } finally {
              setUploading(false);
            }
          }}
        />
      )}

      <figcaption className={styles.caption}>
        <span className="chip">
          {title}
          {onHide && (
            <button
              className={styles.eye}
              onClick={onHide}
              title={strings.viewer.hideExtra}
              aria-label={strings.viewer.hideExtra}
            >
              <EyeIcon open />
            </button>
          )}
        </span>
        {current?.is_reference && (
          <span className="chip">{strings.hints.reference}</span>
        )}
      </figcaption>
      {current && <StatusChip item={current} />}
      {current && (onAdjust || onUpload || onDelete) && (
        <div className={styles.tools}>
          {onUpload && (
            <button className="chip" onClick={pickFile} disabled={uploading}>
              {uploading
                ? strings.viewer.uploading
                : strings.viewer.replacePhoto}
            </button>
          )}
          {onAdjust && (
            <button className="chip" onClick={() => onAdjust(current.photo_id)}>
              {strings.adjust.open}
            </button>
          )}
          {onDelete && (
            <button className="chip" onClick={() => onDelete(current.photo_id)} disabled={uploading}>
              {strings.viewer.deletePhoto}
            </button>
          )}
        </div>
      )}
    </figure>
  );
}

function StatusChip({ item }: { item: TimelineItem }) {
  if (item.align_status === "good") return null;
  const hints =
    item.flags.includes("camera") ||
    item.align_reason === "camera distance or angle looks different"
      ? strings.hints.camera
      : null;
  const warn = item.align_status === "review" || item.align_status === "poor";
  const text = strings.status[item.align_status];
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
