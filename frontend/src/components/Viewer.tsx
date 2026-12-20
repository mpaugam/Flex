import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { formatDay } from "../format";
import { navigate, useSearch } from "../router";
import { strings } from "../strings";
import type { Entry, Slot, Timeline, TimelineItem } from "../types";
import { SLOTS } from "../types";
import AdjustDialog from "./AdjustDialog";
import Hero, { DeletePhotoDialog, framingText, HeroTitle } from "./Hero";
import {
  AlertIcon,
  BlurIcon,
  FocusIcon,
  CheckIcon,
  ColumnsIcon,
  ContrastIcon,
  GhostIcon,
  GuidesIcon,
  PauseIcon,
  PlayIcon,
} from "./Icons";
import Scrubber from "./Scrubber";
import EyeIcon from "./EyeIcon";
import Stage from "./Stage";
import TrendsCard from "./TrendsCard";
import styles from "./Viewer.module.css";

const GAP = 16;
const BOTTOM_MARGIN = 20; // px under the details card
const NOTE_H = 32; // px, the framing note under each photo
const COLLAPSED = 96; // px, the Extra column when its photos are hidden
// px of the details card (metrics and trends) left visible under the photos on the first
// screen, so people see there is more below.
const POLL_MS = 2500;
const SPEEDS = [1500, 800, 400]; // ms per session when playing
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
  const [selected, setIndex] = useState(0);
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
  const [blurBackground, setBlurBackground] = useState(() => {
    try {
      return localStorage.getItem("flex.blurBackground") === "1";
    } catch {
      return false;
    }
  });
  function toggleBlur() {
    setBlurBackground((v) => {
      try {
        localStorage.setItem("flex.blurBackground", v ? "0" : "1");
      } catch {
        // Private mode: the choice lasts for this page only.
      }
      return !v;
    });
  }
  const [adjusting, setAdjusting] = useState<{
    photoId: number;
    title: string;
  } | null>(null);
  const [deletingPhoto, setDeletingPhoto] = useState<{
    photoId: number;
    title: string;
    day: string;
  } | null>(null);
  const [editing, setEditing] = useState(false);
  // Clamped while rendering: after a deletion the list is shorter for one render before the
  // effect below moves the selection, and entries[index] must never be undefined.
  const index = entries?.length ? Math.min(selected, entries.length - 1) : selected;

  const load = useCallback(async () => {
    try {
      const [list, slots] = await Promise.all([
        api.entries(),
        api.timelineSlots(),
      ]);
      const loaded = await Promise.all(
        slots.map((s) => api.timeline(s.slot, s.label)),
      );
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
  // Background blur: masks of older photos are computed after the first visit; reload until
  // the shown photos have theirs.
  const awaitingMasks =
    blurBackground &&
    entries != null &&
    Object.values(timelines).some((t) =>
      t.items.some((i) => i.entry_id === entries[index]?.id && !i.urls.mask),
    );
  useEffect(() => {
    if (!awaitingMasks) return;
    const timer = window.setTimeout(load, POLL_MS * 2);
    return () => window.clearTimeout(timer);
  }, [awaitingMasks, timelines, load]);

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
    const out: Column[] = SLOTS.filter((s) => s !== "bonus" && keys.has(s)).map(
      (slot) => ({
        key: slot,
        slot,
        title: strings.slots[slot],
      }),
    );
    if (user?.show_bonus) {
      // The bonus label of the current entry first, then the others.
      const current = entry?.photos.find((p) => p.slot === "bonus");
      const bonusKeys = [...keys].filter((k) => k.startsWith("bonus:"));
      const currentKey = current
        ? columnKey("bonus", current.bonus_label)
        : null;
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

  // Same height for every stage, as large as the space allows: the width of the column, and
  // the first screen minus the details card below, so date, photos and trend fit together.
  const area = useRef<HTMLDivElement>(null);
  // Focus mode: the browser's full screen on the viewer, photos only, with the date, weight
  // and body fat kept in the title row. Escape leaves it (the browser handles that).
  const root = useRef<HTMLDivElement>(null);
  const [focus, setFocus] = useState(false);
  useEffect(() => {
    const sync = () =>
      setFocus(
        document.fullscreenElement === root.current && root.current != null,
      );
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);
  function toggleFocus() {
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {});
    } else {
      root.current?.requestFullscreen().catch(() => setFocus((v) => !v));
    }
  }
  const details = useRef<HTMLElement>(null);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const detailsHeight = useRef(0);
  useLayoutEffect(() => {
    const element = area.current;
    if (!element) return;
    const measure = () => {
      // Everything under the photos (notes, the details card, margins) is measured, whatever
      // the photo size, so date, photos and trend fit on one screen. The edit form is taller:
      // the size of the card at rest is kept, and the page scrolls to the form.
      const card = details.current;
      const rect = element.getBoundingClientRect();
      if (focus) {
        // Focus mode: the photo area is the flexible middle of a full-height column (title
        // row on top, trend strip at the bottom), so its own height is the space to fill.
        setBox({ width: element.clientWidth, height: element.clientHeight });
        return;
      }
      if (!card) {
        detailsHeight.current = BOTTOM_MARGIN;
      } else if (!card.dataset.editing) {
        // From the bottom of the photos to the bottom of the card, plus a bottom margin.
        detailsHeight.current =
          card.getBoundingClientRect().bottom - rect.bottom + BOTTOM_MARGIN;
      }
      setBox({
        width: element.clientWidth,
        height:
          window.innerHeight -
          (rect.top + window.scrollY) -
          detailsHeight.current -
          4,
      });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (details.current) observer.observe(details.current);
    window.addEventListener("resize", measure);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", measure);
    };
  }, [entries, focus]);
  const aspects = columns.map((c) => {
    const frame = timelines[c.key]?.frame;
    return frame ? frame[2] / frame[3] : 0.6;
  });
  const totalAspect = aspects.reduce((a, b) => a + b, 0) || 1;
  const hasBonus = Object.keys(timelines).some((k) => k.startsWith("bonus:"));
  const bonusHidden = hasBonus && !user?.show_bonus;
  const reserved = bonusHidden ? COLLAPSED + GAP : 0;
  // A short window still gets usable photos (the page scrolls); the width always wins.
  const stageHeight = Math.max(
    0,
    Math.min(
      Math.max(240, box.height - NOTE_H),
      (box.width - reserved - GAP * (columns.length - 1)) / totalAspect,
    ),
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
    const [a, b] = [comparePick, entry].sort((x, y) =>
      x.taken_on.localeCompare(y.taken_on),
    );
    // The first panel with a photo on both dates.
    const both = columns.find((c) =>
      [a.id, b.id].every((id) =>
        timelines[c.key]?.items.some((i) => i.entry_id === id),
      ),
    );
    const slot = (both ?? columns[0])?.slot ?? "front";
    setComparePick(null);
    navigate(`/compare?slot=${slot}&a=${a.id}&b=${b.id}`);
  }

  // Play: through every session, oldest first, then stop on the newest. Starting on the
  // newest starts over from the oldest.
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const count = entries?.length ?? 0;
  function togglePlay() {
    if (playing) return setPlaying(false);
    if (count < 2) return;
    if (index >= count - 1) select(0);
    setPlaying(true);
  }
  useEffect(() => {
    if (!playing) return;
    if (index >= count - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => select(index + 1), SPEEDS[speed]);
    return () => window.clearTimeout(timer);
  }, [playing, index, count, speed, select]);
  // Load the next photos ahead, so playing does not wait on the network.
  useEffect(() => {
    if (!playing || !entries) return;
    const next = new Set(entries.slice(index + 1, index + 4).map((e) => e.id));
    for (const t of Object.values(timelines)) {
      for (const item of t.items) {
        if (next.has(item.entry_id)) new Image().src = item.urls.display;
      }
    }
  }, [playing, index, entries, timelines]);

  // Arrow keys anywhere, wheel over the photos, Space to play.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement;
      if (
        adjusting ||
        target.closest("input, textarea, select, [role='slider']")
      )
        return;
      if (event.key === "ArrowUp") select(index + 1);
      else if (event.key === "ArrowDown") select(index - 1);
      // Space on a focused button presses that button instead.
      else if (event.key === " " && !target.closest("button, a")) togglePlay();
      else return;
      event.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  // The wheel over the photos scrubs instead of scrolling the page (native listener: React's
  // wheel events are passive and cannot stop the scroll).
  const wheel = useRef(0);
  useEffect(() => {
    const element = area.current;
    if (!element) return;
    function onWheel(event: WheelEvent) {
      event.preventDefault();
      wheel.current += event.deltaY;
      while (Math.abs(wheel.current) >= WHEEL_STEP) {
        const step = wheel.current > 0 ? -1 : 1; // scrolling down goes back in time
        wheel.current -= Math.sign(wheel.current) * WHEEL_STEP;
        select(Math.max(0, Math.min(count - 1, index + step)));
      }
    }
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [index, count, select]);

  // Edit opens in the details card: keep the whole form in view.
  useEffect(() => {
    if (editing)
      details.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [editing]);

  async function toggleBonus() {
    if (!user) return;
    setUser(await api.updateMe({ show_bonus: !user.show_bonus }));
  }

  if (error && !entries) return <p className={styles.message}>{error}</p>;
  if (!entries)
    return <p className={styles.message}>{strings.viewer.loading}</p>;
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

  const toggles = [
    {
      key: "ghost",
      on: ghost,
      flip: () => setGhost((v) => !v),
      Icon: GhostIcon,
      label: strings.viewer.ghost,
      hint: strings.viewer.ghostHint,
    },
    {
      key: "even",
      on: evenColours,
      flip: toggleEvenColours,
      Icon: ContrastIcon,
      label: strings.viewer.evenColours,
      hint: strings.viewer.evenColoursHint,
    },
    {
      key: "blur",
      on: blurBackground,
      flip: toggleBlur,
      Icon: BlurIcon,
      label: strings.viewer.blurBackground,
      hint: strings.viewer.blurBackgroundHint,
    },
    {
      key: "guides",
      on: showGuides,
      flip: () => setShowGuides((v) => !v),
      Icon: GuidesIcon,
      label: strings.nav.guides,
      hint: strings.viewer.guidesHint,
    },
    {
      key: "focus",
      on: focus,
      flip: toggleFocus,
      Icon: FocusIcon,
      label: strings.viewer.focus,
      hint: strings.viewer.focusHint,
    },
  ];

  return (
    <div ref={root} className={styles.viewer} data-focus={focus || undefined}>
      <div className={styles.main}>
        <div className={styles.titleRow}>
          <HeroTitle entries={entries} index={index} withMetrics={focus} />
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
              className={`btn btn-sm ${comparePick ? "btn-primary" : "btn-ghost"} ${styles.compare}`}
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
            <span className={styles.divider} aria-hidden="true" />
            <div className={styles.playGroup}>
              <button
                className={styles.toggle}
                aria-pressed={playing}
                aria-label={playing ? strings.viewer.pause : strings.viewer.play}
                data-tip={`${playing ? strings.viewer.pause : strings.viewer.play}: ${strings.viewer.playHint}`}
                onClick={togglePlay}
                disabled={count < 2}
              >
                {playing ? <PauseIcon size={16} /> : <PlayIcon size={16} />}
              </button>
              {playing && (
                <button
                  className={`${styles.toggle} ${styles.speed} tabular`}
                  aria-label={strings.viewer.speed}
                  data-tip={strings.viewer.speed}
                  onClick={() => setSpeed((s) => (s + 1) % SPEEDS.length)}
                >
                  {SPEEDS[speed] / 1000}s
                </button>
              )}
            </div>
            <span className={styles.divider} aria-hidden="true" />
            <div className={styles.toggles}>
              {toggles.map(({ key, on, flip, Icon, label, hint }) => (
                <button
                  key={key}
                  className={styles.toggle}
                  aria-pressed={on}
                  aria-label={label}
                  data-tip={`${label}: ${hint}`}
                  onClick={flip}
                >
                  <Icon size={16} />
                </button>
              ))}
            </div>
          </div>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div ref={area} className={styles.stages}>
          {columns.map((column, i) => {
            const item = timelines[column.key]?.items.find(
              (it) => it.entry_id === entry?.id,
            );
            return (
              <div
                key={column.key}
                className={styles.column}
                style={{ width: stageHeight * aspects[i] }}
              >
                <Stage
                  title={column.title}
                  timeline={timelines[column.key] ?? null}
                  entryId={entry?.id ?? null}
                  width={stageHeight * aspects[i]}
                  height={stageHeight}
                  showGuides={showGuides}
                  ghost={ghost}
                  evenColours={evenColours}
                  blurBackground={blurBackground}
                  onHide={column.slot === "bonus" ? toggleBonus : undefined}
                  onAdjust={(photoId) =>
                    setAdjusting({ photoId, title: column.title })
                  }
                  onDelete={(photoId) =>
                    entry &&
                    setDeletingPhoto({ photoId, title: column.title, day: entry.taken_on })
                  }
                  onUpload={async (file) => {
                    if (!entry) return;
                    try {
                      await api.putPhoto(entry.id, column.slot, file);
                      setError(null);
                    } catch (e) {
                      setError(
                        e instanceof ApiError
                          ? e.message
                          : strings.errors.generic,
                      );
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
        {/* Focus mode: the trend across the whole width under the photos. */}
        {focus && (
          <section ref={details} className={styles.focusTrend}>
            <TrendsCard
              entries={entries}
              index={index}
              unit={user?.weight_unit ?? "kg"}
              onSelect={select}
              compact
            />
          </section>
        )}
        {/* Below the photos: the session's numbers and the trend, in one card. */}
        {!focus && (
          <section
            ref={details}
            className={styles.details}
            data-editing={editing || undefined}
          >
            <Hero
              entries={entries}
              index={index}
              editing={editing}
              onEditing={setEditing}
              onChanged={load}
            />
            {!editing && (
              <TrendsCard
                entries={entries}
                index={index}
                unit={user?.weight_unit ?? "kg"}
                onSelect={select}
              />
            )}
          </section>
        )}
      </div>
      <div className={styles.rail}>
        <Scrubber
          days={entries.map((e) => e.taken_on)}
          phases={entries.map((e) => e.phase)}
          index={index}
          onChange={select}
        />
      </div>
      {deletingPhoto && (
        <DeletePhotoDialog
          photoId={deletingPhoto.photoId}
          title={deletingPhoto.title}
          day={deletingPhoto.day}
          onClose={(deleted) => {
            setDeletingPhoto(null);
            if (deleted) {
              load();
              window.dispatchEvent(new Event("flex:changed"));
            }
          }}
        />
      )}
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
    <p
      className={styles.note}
      data-tone="warn"
      title={`${strings.framing.title}: ${text}`}
    >
      <AlertIcon size={13} />
      <span>{sentence}</span>
    </p>
  );
}
