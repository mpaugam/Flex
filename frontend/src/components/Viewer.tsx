import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { formatDay } from "../format";
import { navigate, useSearch } from "../router";
import { strings } from "../strings";
import type { Entry, Slot, Timeline, TimelineItem } from "../types";
import { SLOTS } from "../types";
import AdjustDialog from "./AdjustDialog";
import Hero, { framingText, HeroTitle } from "./Hero";
import { AlertIcon, CheckIcon, ColumnsIcon, ContrastIcon, GhostIcon, GuidesIcon } from "./Icons";
import Scrubber from "./Scrubber";
import EyeIcon from "./EyeIcon";
import Stage from "./Stage";
import TrendsCard from "./TrendsCard";
import styles from "./Viewer.module.css";

const GAP = 16;
const NOTE_H = 40; // px, the framing note under each photo
const COLLAPSED = 96; // px, the Extra column when its photos are hidden
const POLL_MS = 2500;
const WHEEL_STEP = 60; // accumulated wheel delta per entry

interface Column {
  key: string; // slot, or "bonus:<label>"
  slot: Slot;
  title: string;
}

const columnKey = (slot: Slot, label: string | null | undefined) =>
  slot === "bonus" ? `bonus:${(label ?? "").trim().toLowerCase()}` : slot;

export default function Viewer() {
  const { user, setUser } = useAuth();
  const search = useSearch();
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [timelines, setTimelines] = useState<Record<string, Timeline>>({});
  const [index, setIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [showGuides, setShowGuides] = useState(false);
  const [ghost, setGhost] = useState(false);
  const [evenColours, setEvenColours] = useState(() => {
    try {
      return localStorage.getItem("flex.evenColours") === "1";
    } catch {
      return false;
    }
  });
  function toggleEvenColours() {
    setEvenColours((v) => {
      try {
        localStorage.setItem("flex.evenColours", v ? "0" : "1");
      } catch {
        // Private mode: the choice lasts for this page only.
      }
      return !v;
    });
  }
  const [adjusting, setAdjusting] = useState<{ photoId: number; title: string } | null>(null);
  const [editing, setEditing] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, slots] = await Promise.all([api.entries(), api.timelineSlots()]);
      const loaded = await Promise.all(slots.map((s) => api.timeline(s.slot, s.label)));
      const byKey: Record<string, Timeline> = {};
      loaded.forEach((t) => (byKey[columnKey(t.slot, t.label)] = t));
      setEntries(list);
      setTimelines(byKey);
      setError(null);
    } catch {
      setError(strings.errors.generic);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Start on the entry from the URL, else the newest.
  const wanted = Number(search.get("entry"));
  useEffect(() => {
    if (!entries?.length) return;
    const found = entries.findIndex((e) => e.id === wanted);
    setIndex(found >= 0 ? found : entries.length - 1);
    // Only when the entries change, not on every URL update made while scrubbing.
  }, [entries]);

  // Detection runs after upload: poll until no photo is pending.
  const pending = Object.values(timelines).some((t) =>
    t.items.some((i) => i.align_status === "pending"),
  );
  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(load, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [pending, timelines, load]);

  const entry = entries?.[index];
  useEffect(() => setEditing(false), [entry?.id]);
  const select = useCallback(
    (next: number) => {
      if (!entries?.[next]) return;
      setIndex(next);
      window.history.replaceState(null, "", `/?entry=${entries[next].id}`);
    },
    [entries],
  );

  // Columns: every slot that has photos somewhere, so the layout never moves while
  // scrubbing. Bonus columns only when bonus photos are shown; one per label.
  const columns = useMemo<Column[]>(() => {
    const keys = new Set(Object.keys(timelines));
    const out: Column[] = SLOTS.filter((s) => s !== "bonus" && keys.has(s)).map((slot) => ({
      key: slot,
      slot,
      title: strings.slots[slot],
    }));
    if (user?.show_bonus) {
      // The bonus label of the current entry first, then the others.
      const current = entry?.photos.find((p) => p.slot === "bonus");
      const bonusKeys = [...keys].filter((k) => k.startsWith("bonus:"));
      const currentKey = current ? columnKey("bonus", current.bonus_label) : null;
      const key = currentKey ?? bonusKeys[0];
      if (key && timelines[key]) {
        out.push({
          key,
          slot: "bonus",
          title: timelines[key].label || strings.slots.bonus,
        });
      }
    }
    return out;
  }, [timelines, user?.show_bonus, entry]);

  // Same height for every stage, as large as the space allows.
  const area = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = area.current;
    if (!element) return;
    const observer = new ResizeObserver(([e]) =>
      setBox({ width: e.contentRect.width, height: e.contentRect.height }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, [entries]);
  const aspects = columns.map((c) => {
    const frame = timelines[c.key]?.frame;
    return frame ? frame[2] / frame[3] : 0.6;
  });
  const totalAspect = aspects.reduce((a, b) => a + b, 0) || 1;
  const hasBonus = Object.keys(timelines).some((k) => k.startsWith("bonus:"));
  const bonusHidden = hasBonus && !user?.show_bonus;
  const reserved = bonusHidden ? COLLAPSED + GAP : 0;
  const stageHeight = Math.max(
    0,
    Math.min(box.height - NOTE_H, (box.width - reserved - GAP * (columns.length - 1)) / totalAspect),
  );

  // "Compare this": the first pick waits here; a second pick on another date opens Compare.
  const [comparePick, setComparePick] = useState<Entry | null>(null);
  function compareThis() {
    if (!entry) return;
    if (!comparePick) {
      setComparePick(entry);
      return;
    }
    if (comparePick.id === entry.id) return;
    const [a, b] = [comparePick, entry].sort((x, y) => x.taken_on.localeCompare(y.taken_on));
    // The first panel with a photo on both dates.
    const both = columns.find((c) =>
      [a.id, b.id].every((id) => timelines[c.key]?.items.some((i) => i.entry_id === id)),
    );
    const slot = (both ?? columns[0])?.slot ?? "front";
    setComparePick(null);
    navigate(`/compare?slot=${slot}&a=${a.id}&b=${b.id}`);
  }

  // Arrow keys anywhere, wheel over the photos.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (adjusting || target.closest("input, textarea, select, [role='slider']")) return;
      if (event.key === "ArrowUp") select(index + 1);
      else if (event.key === "ArrowDown") select(index - 1);
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, select, adjusting]);
  const wheel = useRef(0);
  function onWheel(event: React.WheelEvent) {
    wheel.current += event.deltaY;
    while (Math.abs(wheel.current) >= WHEEL_STEP) {
      const step = wheel.current > 0 ? -1 : 1; // scrolling down goes back in time
      wheel.current -= Math.sign(wheel.current) * WHEEL_STEP;
      select(Math.max(0, Math.min((entries?.length ?? 1) - 1, index + step)));
    }
  }

  async function toggleBonus() {
    if (!user) return;
    setUser(await api.updateMe({ show_bonus: !user.show_bonus }));
  }

  if (error && !entries) return <p className={styles.message}>{error}</p>;
  if (!entries) return <p className={styles.message}>{strings.viewer.loading}</p>;
  if (!entries.length) {
    return (
      <div className={styles.message}>
        <h2>{strings.viewer.empty}</h2>
        <p>{strings.viewer.emptyHint}</p>
        <button className="btn btn-primary" onClick={() => navigate("/add")}>
          {strings.nav.add}
        </button>
      </div>
    );
  }

  return (
    <div className={styles.viewer}>
      <section className={styles.main} onWheel={onWheel}>
        <div className={styles.titleRow}>
          <HeroTitle entries={entries} index={index} />
          <div className={styles.tools}>
            {comparePick && (
              <span className={`chip ${styles.pick}`}>
                {formatDay(comparePick.taken_on)}
                <button
                  className={styles.pickCancel}
                  onClick={() => setComparePick(null)}
                  title={strings.viewer.compareCancel}
                  aria-label={strings.viewer.compareCancel}
                >
                  ×
                </button>
              </span>
            )}
            <button
              className={`btn ${comparePick ? "btn-primary" : ""}`}
              onClick={compareThis}
              disabled={comparePick?.id === entry?.id}
            >
              <ColumnsIcon size={15} />
              {!comparePick
                ? strings.viewer.compareThis
                : comparePick.id === entry?.id
                  ? strings.viewer.comparePick
                  : strings.viewer.compareWith}
            </button>
            <div className={styles.toggles}>
              <button
                className={styles.toggle}
                aria-pressed={ghost}
                title={strings.viewer.ghostHint}
                onClick={() => setGhost((v) => !v)}
              >
                <GhostIcon size={15} />
                {strings.viewer.ghost}
              </button>
              <button
                className={styles.toggle}
                aria-pressed={evenColours}
                title={strings.viewer.evenColoursHint}
                onClick={toggleEvenColours}
              >
                <ContrastIcon size={15} />
                {strings.viewer.evenColours}
              </button>
              <button className={styles.toggle} aria-pressed={showGuides} onClick={() => setShowGuides((v) => !v)}>
                <GuidesIcon size={15} />
                {strings.nav.guides}
              </button>
            </div>
          </div>
        </div>
        <div className={styles.summaryRow} data-editing={editing || undefined}>
          <Hero entries={entries} index={index} editing={editing} onEditing={setEditing} onChanged={load} />
          <TrendsCard entries={entries} index={index} unit={user?.weight_unit ?? "kg"} onSelect={select} />
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div ref={area} className={styles.stages}>
          {columns.map((column, i) => {
            const item = timelines[column.key]?.items.find((it) => it.entry_id === entry?.id);
            return (
              <div key={column.key} className={styles.column} style={{ width: stageHeight * aspects[i] }}>
                <Stage
                  title={column.title}
                  timeline={timelines[column.key] ?? null}
                  entryId={entry?.id ?? null}
                  width={stageHeight * aspects[i]}
                  height={stageHeight}
                  showGuides={showGuides}
                  ghost={ghost}
                  evenColours={evenColours}
                  onHide={column.slot === "bonus" ? toggleBonus : undefined}
                  onAdjust={(photoId) => setAdjusting({ photoId, title: column.title })}
                  onUpload={async (file) => {
                    if (!entry) return;
                    try {
                      await api.putPhoto(entry.id, column.slot, file);
                      setError(null);
                    } catch (e) {
                      setError(e instanceof ApiError ? e.message : strings.errors.generic);
                    }
                    await load();
                    window.dispatchEvent(new Event("flex:changed"));
                  }}
                />
                <FramingNote item={item} />
              </div>
            );
          })}
          {bonusHidden && (
            <button
              className={styles.collapsed}
              style={{ height: stageHeight }}
              onClick={toggleBonus}
              title={strings.viewer.showExtra}
              aria-label={strings.viewer.showExtra}
            >
              <span className="chip">
                {strings.slots.bonus}
                <EyeIcon open={false} />
              </span>
            </button>
          )}
        </div>
      </section>
      <Scrubber
        days={entries.map((e) => e.taken_on)}
        phases={entries.map((e) => e.phase)}
        index={index}
        onChange={select}
      />
      {adjusting && (
        <AdjustDialog
          photoId={adjusting.photoId}
          title={adjusting.title}
          onClose={(changed) => {
            setAdjusting(null);
            if (changed) {
              load();
              window.dispatchEvent(new Event("flex:changed"));
            }
          }}
        />
      )}
    </div>
  );
}



/** Under each photo: how its framing differs from the timeline's reference, if it does. */
function FramingNote({ item }: { item: TimelineItem | undefined }) {
  if (!item) return <p className={styles.note} />;
  if (item.is_reference) {
    return <p className={styles.note}>{strings.framing.reference}</p>;
  }
  if (!item.framing.length) {
    return (
      <p className={styles.note} data-tone="ok">
        <CheckIcon size={13} />
        {strings.framing.ok}
      </p>
    );
  }
  const text = item.framing.map(framingText).join(", ");
  const sentence = text.charAt(0).toUpperCase() + text.slice(1);
  return (
    <p className={styles.note} data-tone="warn" title={`${strings.framing.title}: ${text}`}>
      <AlertIcon size={13} />
      <span>{sentence}</span>
    </p>
  );
}
