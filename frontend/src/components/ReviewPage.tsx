import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { formatDay } from "../format";
import { strings } from "../strings";
import type { ReviewItem, Timeline } from "../types";
import AdjustDialog from "./AdjustDialog";
import { CheckIcon, StarIcon } from "./Icons";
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

  const count =
    items.length === 1 ? strings.notifications.reviewOne : strings.notifications.review;

  return (
    <main className={styles.page}>
      <header className={styles.pageHeader}>
        <h1 className={styles.title}>{strings.review.title}</h1>
        <p className={styles.subtitle}>
          {items.length === 0 ? strings.review.empty : `${items.length} ${count}`}
        </p>
      </header>

      {suggestions.length > 0 && (
        <section className={styles.group}>
          <div className={styles.groupHead}>
            <h2 className={styles.groupTitle}>{strings.review.suggestions}</h2>
            <p className={styles.groupHint}>{strings.review.suggestionHint}</p>
          </div>
          <div className={styles.grid}>
            {suggestions.map((timeline) => {
              const suggested = timeline.items.find(
                (i) => i.photo_id === timeline.suggested_reference_id,
              )!;
              const current = timeline.items.find((i) => i.photo_id === timeline.reference_id);
              return (
                <article
                  key={`${timeline.slot}-${timeline.label}`}
                  className={`card ${styles.tile}`}
                >
                  <div className={styles.photo}>
                    <img src={suggested.urls.thumb} alt="" />
                    <span className={`chip ${styles.photoChip}`}>
                      {slotTitle(timeline.slot, timeline.label)}
                    </span>
                  </div>
                  <div className={styles.body}>
                    <strong className="tabular">{formatDay(suggested.taken_on)}</strong>
                    {current && (
                      <span className={`${styles.meta} tabular`}>
                        {strings.review.currentReference} {formatDay(current.taken_on)}
                      </span>
                    )}
                    <button
                      className={`btn btn-sm btn-tonal ${styles.use}`}
                      onClick={async () => {
                        await api.setReference(suggested.photo_id);
                        await load();
                      }}
                    >
                      <StarIcon size={13} />
                      {strings.review.useSuggestion}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {items.length === 0 ? (
        <div className={`card ${styles.empty}`}>
          <span className={styles.emptyIcon}>
            <CheckIcon size={22} />
          </span>
          <p>{strings.review.empty}</p>
        </div>
      ) : (
        <section className={styles.group}>
          <div className={styles.groupHead}>
            <h2 className={styles.groupTitle}>{strings.review.toCheck}</h2>
            <p className={styles.groupHint}>{strings.review.toCheckHint}</p>
          </div>
          <ul className={styles.grid}>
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
                    className={`card ${styles.tile} ${styles.item}`}
                    onClick={() => setAdjusting({ photoId: item.photo_id, title })}
                  >
                    <span className={styles.photo}>
                      <img src={item.thumb} alt="" loading="lazy" />
                      <span className={`chip ${styles.photoChip}`}>{title}</span>
                      <span className={`chip chip-dot ${warn ? "chip-warn" : ""} ${styles.status}`}>
                        {strings.status[item.align_status]}
                      </span>
                    </span>
                    <span className={styles.body}>
                      <strong className="tabular">{formatDay(item.taken_on)}</strong>
                      {texts.map((text) => (
                        <span key={text} className={styles.meta}>
                          {text}
                        </span>
                      ))}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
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
