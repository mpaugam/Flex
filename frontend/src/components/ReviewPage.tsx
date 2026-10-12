import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { formatDay } from "../format";
import { strings } from "../strings";
import type { ReviewItem, Timeline } from "../types";
import AdjustDialog from "./AdjustDialog";
import styles from "./ReviewPage.module.css";

const slotTitle = (slot: ReviewItem["slot"], label: string | null) =>
  slot === "bonus" && label ? label : strings.slots[slot];

export default function ReviewPage() {
  const [items, setItems] = useState<ReviewItem[] | null>(null);
  const [suggestions, setSuggestions] = useState<Timeline[]>([]);
  const [adjusting, setAdjusting] = useState<{ photoId: number; title: string } | null>(null);

  const load = useCallback(async () => {
    const [review, slots] = await Promise.all([api.review(), api.timelineSlots()]);
    const timelines = await Promise.all(slots.map((s) => api.timeline(s.slot, s.label)));
    setItems(review);
    setSuggestions(
      timelines.filter(
        (t) => t.suggested_reference_id != null && t.suggested_reference_id !== t.reference_id,
      ),
    );
    window.dispatchEvent(new Event("flex:changed"));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (!items) return <p className={styles.message}>{strings.viewer.loading}</p>;

  return (
    <main className={styles.page}>
      <h1 className={styles.title}>{strings.review.title}</h1>

      {suggestions.map((timeline) => {
        const suggested = timeline.items.find((i) => i.photo_id === timeline.suggested_reference_id)!;
        const current = timeline.items.find((i) => i.photo_id === timeline.reference_id);
        return (
          <section key={`${timeline.slot}-${timeline.label}`} className={`card ${styles.suggestion}`}>
            <img src={suggested.urls.thumb} alt="" className={styles.thumb} />
            <div className={styles.suggestionText}>
              <h2>
                {strings.review.suggestion} · {slotTitle(timeline.slot, timeline.label)}
              </h2>
              <p>
                {formatDay(suggested.taken_on)}
                {current && ` (now ${formatDay(current.taken_on)})`}
              </p>
              <p className={styles.hint}>{strings.review.suggestionHint}</p>
            </div>
            <button
              className="btn btn-primary"
              onClick={async () => {
                await api.setReference(suggested.photo_id);
                await load();
              }}
            >
              {strings.review.useSuggestion}
            </button>
          </section>
        );
      })}

      {items.length === 0 ? (
        <p className={styles.empty}>{strings.review.empty}</p>
      ) : (
        <ul className={styles.list}>
          {items.map((item) => {
            const title = slotTitle(item.slot, item.label);
            const reason = item.align_reason
              ? (strings.review.reasons[item.align_reason] ?? item.align_reason)
              : null;
            const texts: string[] = reason ? [reason] : [];
            if (item.flags.includes("camera") && reason !== strings.hints.camera) {
              texts.push(strings.hints.camera);
            }
            if (item.flags.includes("jump")) texts.push(strings.hints.jump);
            const warn = item.align_status === "review" || item.align_status === "poor";
            return (
              <li key={item.photo_id}>
                <button
                  className={`card ${styles.item}`}
                  onClick={() => setAdjusting({ photoId: item.photo_id, title })}
                >
                  <img src={item.thumb} alt="" className={styles.thumb} loading="lazy" />
                  <span className={styles.itemText}>
                    <strong className="tabular">{formatDay(item.taken_on)}</strong>
                    <span className={styles.slot}>{title}</span>
                    <span className={`chip chip-dot ${warn ? "chip-warn" : ""}`}>
                      {strings.status[item.align_status]}
                    </span>
                    {texts.map((text) => (
                      <span key={text} className={styles.reason}>
                        {text}
                      </span>
                    ))}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {adjusting && (
        <AdjustDialog
          photoId={adjusting.photoId}
          title={adjusting.title}
          onClose={(changed) => {
            setAdjusting(null);
            if (changed) load();
          }}
        />
      )}
    </main>
  );
}
