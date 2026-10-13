import { useEffect, useRef, useState } from "react";

import { api, ApiError } from "../api";
import { formatDay } from "../format";
import { strings } from "../strings";
import type { Look, ShareLink, Slot, TimelapseJob, TimelineItem } from "../types";
import Modal from "./Modal";
import Popover from "./Popover";
import styles from "./ExportMenu.module.css";

interface Props {
  slot: Slot;
  a: TimelineItem;
  b: TimelineItem;
}

const SHEET_MAX = 120;

/** Export menu of the compare page: before/after image, timelapse, share link. */
export default function ExportMenu({ slot, a, b, items }: Props & { items: TimelineItem[] }) {
  const [look, setLook] = useState<Look>(viewerLook);
  const [sharesEnabled, setSharesEnabled] = useState(false);
  const [dialog, setDialog] = useState<"sheet" | "recap" | "timelapse" | "share" | null>(null);

  useEffect(() => {
    api
      .config()
      .then((c) => setSharesEnabled(c.share_links_enabled))
      .catch(() => {});
  }, []);

  return (
    <>
      <Popover label={strings.exportMenu.title} className="btn" button={strings.exportMenu.title}>
        {(close) => (
          <div className={styles.menu}>
            <LookChecks look={look} onChange={setLook} />
            <a
              className={styles.item}
              href={api.compareImageUrl(a.photo_id, b.photo_id, look)}
              download
              onClick={close}
            >
              {strings.exportMenu.image}
            </a>
            <a
              className={styles.item}
              href={api.socialImageUrl(a.photo_id, b.photo_id, "story", look)}
              download
              onClick={close}
            >
              {strings.exportMenu.story}
            </a>
            <a
              className={styles.item}
              href={api.socialImageUrl(a.photo_id, b.photo_id, "post", look)}
              download
              onClick={close}
            >
              {strings.exportMenu.post}
            </a>
            <button
              className={styles.item}
              onClick={() => {
                close();
                setDialog("sheet");
              }}
            >
              {strings.exportMenu.sheet}
            </button>
            <button
              className={styles.item}
              onClick={() => {
                close();
                setDialog("recap");
              }}
            >
              {strings.exportMenu.recap}
            </button>
            <button
              className={styles.item}
              onClick={() => {
                close();
                setDialog("timelapse");
              }}
            >
              {strings.exportMenu.timelapse}
            </button>
            {sharesEnabled && (
              <button
                className={styles.item}
                onClick={() => {
                  close();
                  setDialog("share");
                }}
              >
                {strings.exportMenu.share}
              </button>
            )}
          </div>
        )}
      </Popover>
      {dialog === "sheet" && (
        <SheetDialog items={items} initial={[a.photo_id, b.photo_id]} look={look} onClose={() => setDialog(null)} />
      )}
      {dialog === "recap" && <RecapDialog slot={slot} items={items} look={look} onClose={() => setDialog(null)} />}
      {dialog === "timelapse" && (
        <TimelapseDialog slot={slot} a={a} b={b} look={look} onClose={() => setDialog(null)} />
      )}
      {dialog === "share" && (
        <ShareDialog
          body={{ kind: "compare", a: a.photo_id, b: b.photo_id }}
          description={strings.share.what}
          initialLook={{ ...look, blur_face: true }}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

/** Pick any dates of the timeline, download them side by side as one image. */
function SheetDialog({
  items,
  initial,
  look,
  onClose,
}: {
  items: TimelineItem[];
  initial: number[];
  look: Look;
  onClose: () => void;
}) {
  const [chosen, setChosen] = useState<Set<number>>(() => new Set(initial));
  const [sharing, setSharing] = useState(false);
  // Auto: one row up to 6 photos, then balanced rows. A number makes a long sheet.
  const [columns, setColumns] = useState(0);
  const ids = items.filter((i) => chosen.has(i.photo_id)).map((i) => i.photo_id);
  const valid = ids.length >= 2 && ids.length <= SHEET_MAX;

  function toggle(id: number) {
    setChosen((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  if (sharing) {
    return (
      <ShareDialog
        body={{ kind: "compare", photo_ids: ids, columns: columns || null }}
        description={strings.share.whatSheet}
        initialLook={look}
        onClose={onClose}
      />
    );
  }

  return (
    <Modal title={strings.sheet.title} onClose={onClose} wide>
      <p className="field-hint">{strings.sheet.hint}</p>
      <div className={styles.sheetTools}>
        <span className="tabular">
          {ids.length} {strings.sheet.selected}
          {ids.length > SHEET_MAX && ` · ${strings.sheet.max}`}
        </span>
        <span>
          <button className="btn btn-text btn-sm" onClick={() => setChosen(new Set(items.slice(0, SHEET_MAX).map((i) => i.photo_id)))}>
            {strings.sheet.all}
          </button>
          <button className="btn btn-text btn-sm" onClick={() => setChosen(new Set())}>
            {strings.sheet.none}
          </button>
        </span>
      </div>
      <div className={styles.sheetGrid}>
        {items.map((item) => (
          <button
            key={item.photo_id}
            className={styles.sheetItem}
            aria-pressed={chosen.has(item.photo_id)}
            onClick={() => toggle(item.photo_id)}
          >
            <img src={item.urls.thumb} alt="" loading="lazy" />
            <span className="tabular">{formatDay(item.taken_on)}</span>
          </button>
        ))}
      </div>
      <label className="field">
        <span className="field-label">{strings.sheet.layout}</span>
        <select className="input" value={columns} onChange={(e) => setColumns(Number(e.target.value))}>
          <option value={0}>{strings.sheet.auto}</option>
          {[2, 3, 4, 5, 6, 8].map((n) => (
            <option key={n} value={n}>
              {strings.sheet.columns(n)}
            </option>
          ))}
        </select>
      </label>
      {look.blur_face && <p className="field-hint">{strings.exportMenu.blurHint}</p>}
      <div className={styles.actions}>
        <button className="btn btn-text" onClick={onClose}>
          {strings.timelapse.close}
        </button>
        {valid ? (
          <a className="btn btn-primary" href={api.sheetImageUrl(ids, look, columns || undefined)} download>
            {strings.sheet.download}
          </a>
        ) : (
          <button className="btn btn-primary" disabled>
            {strings.sheet.download}
          </button>
        )}
      </div>
      {valid && <ShareLinkButton onClick={() => setSharing(true)} />}
    </Modal>
  );
}

/** One image per year: first and last photo of the year, changes, weight curve. */
function RecapDialog({
  slot,
  items,
  look,
  onClose,
}: {
  slot: Slot;
  items: TimelineItem[];
  look: Look;
  onClose: () => void;
}) {
  const counts = new Map<number, number>();
  for (const item of items) {
    const year = Number(item.taken_on.slice(0, 4));
    counts.set(year, (counts.get(year) ?? 0) + 1);
  }
  const years = [...counts].filter(([, n]) => n >= 2).map(([y]) => y).sort((a, b) => b - a);
  const [year, setYear] = useState(years[0] ?? new Date().getFullYear());

  return (
    <Modal title={strings.recap.title} onClose={onClose}>
      <p className="field-hint">{strings.recap.hint}</p>
      {years.length ? (
        <label className="field">
          <span className="field-label">{strings.recap.year}</span>
          <select className="input" value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {years.map((y) => (
              <option key={y} value={y}>
                {y} · {counts.get(y)} {strings.recap.photos}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <p className="error">{strings.recap.none}</p>
      )}
      {look.blur_face && <p className="field-hint">{strings.exportMenu.blurHint}</p>}
      <div className={styles.actions}>
        <button className="btn btn-text" onClick={onClose}>
          {strings.timelapse.close}
        </button>
        {years.length > 0 && (
          <a className="btn btn-primary" href={api.recapImageUrl(year, slot, look)} download>
            {strings.sheet.download}
          </a>
        )}
      </div>
    </Modal>
  );
}

function TimelapseDialog({
  slot,
  a,
  b,
  look,
  onClose,
}: Props & { look: Look; onClose: () => void }) {
  const [range, setRange] = useState<"all" | "between">("all");
  const [format, setFormat] = useState<"mp4" | "gif">("mp4");
  const [seconds, setSeconds] = useState(0.5);
  const [job, setJob] = useState<TimelapseJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sharing, setSharing] = useState(false);
  const timer = useRef<number>(0);

  const [first, last] = a.taken_on <= b.taken_on ? [a, b] : [b, a];
  const params = {
    slot,
    start: range === "between" ? first.taken_on : null,
    end: range === "between" ? last.taken_on : null,
    format,
    seconds,
    ...look,
  };

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function create() {
    setError(null);
    try {
      let current = await api.startTimelapse(params);
      setJob(current);
      while (current.status === "pending" || current.status === "running") {
        await new Promise((r) => (timer.current = window.setTimeout(r, 800)));
        current = await api.timelapse(current.id);
        setJob(current);
      }
      if (current.status === "failed") setError(strings.timelapse.failed);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
      setJob(null);
    }
  }

  if (sharing) {
    return (
      <ShareDialog
        body={{ kind: "timelapse", ...params }}
        description={strings.share.whatTimelapse}
        initialLook={look}
        onClose={onClose}
      />
    );
  }

  return (
    <Modal title={strings.timelapse.title} onClose={onClose}>
      <label className="field">
        <span className="field-label">{strings.timelapse.range}</span>
        <select className="input" value={range} onChange={(e) => setRange(e.target.value as "all" | "between")}>
          <option value="all">{strings.timelapse.all}</option>
          <option value="between">
            {strings.timelapse.between} ({formatDay(first.taken_on)} – {formatDay(last.taken_on)})
          </option>
        </select>
      </label>
      <div className={styles.row}>
        <label className="field">
          <span className="field-label">{strings.timelapse.format}</span>
          <select className="input" value={format} onChange={(e) => setFormat(e.target.value as "mp4" | "gif")}>
            <option value="mp4">MP4</option>
            <option value="gif">GIF</option>
          </select>
        </label>
        <label className="field">
          <span className="field-label">{strings.timelapse.perPhoto}</span>
          <select className="input" value={seconds} onChange={(e) => setSeconds(Number(e.target.value))}>
            {[0.2, 0.3, 0.5, 0.8, 1, 1.5, 2, 3].map((s) => (
              <option key={s} value={s}>
                {s} {strings.timelapse.seconds}
              </option>
            ))}
          </select>
        </label>
      </div>
      {look.blur_face && <p className="field-hint">{strings.exportMenu.blurHint}</p>}

      {job && job.status !== "done" && !error && (
        <div className={styles.progress}>
          <span>{strings.timelapse.rendering}</span>
          <progress value={job.progress} max={1} />
        </div>
      )}
      {error && <p className="error">{error}</p>}

      <div className={styles.actions}>
        <button className="btn btn-text" onClick={onClose}>
          {strings.timelapse.close}
        </button>
        {job?.status === "done" && job.url ? (
          <a className="btn btn-primary" href={job.url} download>
            {strings.timelapse.download}
          </a>
        ) : (
          <button className="btn btn-primary" disabled={!!job && !error} onClick={create}>
            {strings.timelapse.create}
          </button>
        )}
      </div>
      {job?.status === "done" && <ShareLinkButton onClick={() => setSharing(true)} />}
    </Modal>
  );
}

function ShareLinkButton({ onClick }: { onClick: () => void }) {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    api
      .config()
      .then((c) => setEnabled(c.share_links_enabled))
      .catch(() => {});
  }, []);
  if (!enabled) return null;
  return (
    <button className={`btn btn-tonal ${styles.shareThis}`} onClick={onClick}>
      {strings.exportMenu.share}
    </button>
  );
}

export function ShareDialog({
  body,
  description,
  initialLook,
  onClose,
}: {
  body: Record<string, unknown>;
  description: string;
  initialLook: Look;
  onClose: () => void;
}) {
  const [days, setDays] = useState(7);
  const [look, setLook] = useState<Look>(initialLook);
  const [link, setLink] = useState<ShareLink | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const absolute = link ? `${window.location.origin}${link.url}` : "";

  async function create() {
    setError(null);
    try {
      setLink(await api.createShare({ ...body, expires_days: days, ...look }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    }
  }

  return (
    <Modal title={strings.share.title} onClose={onClose}>
      <p className="field-hint">{description}</p>
      {!link ? (
        <>
          <label className="field">
            <span className="field-label">{strings.share.expires}</span>
            <select className="input" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[1, 7, 30].map((d) => (
                <option key={d} value={d}>
                  {d} {d === 1 ? strings.share.day : strings.share.days}
                </option>
              ))}
            </select>
          </label>
          <LookChecks look={look} onChange={setLook} />
        </>
      ) : (
        <input className="input" readOnly value={absolute} onFocus={(e) => e.target.select()} />
      )}
      {error && <p className="error">{error}</p>}
      <div className={styles.actions}>
        <button className="btn btn-text" onClick={onClose}>
          {strings.timelapse.close}
        </button>
        {link ? (
          <button
            className="btn btn-primary"
            onClick={async () => {
              await navigator.clipboard?.writeText(absolute).catch(() => {});
              setCopied(true);
            }}
          >
            {copied ? strings.share.copied : strings.share.copy}
          </button>
        ) : (
          <button className="btn btn-primary" onClick={create}>
            {strings.share.create}
          </button>
        )}
      </div>
    </Modal>
  );
}

/** The viewer's toggles, remembered in the browser: exports look like what is on screen. */
function viewerLook(): Look {
  const read = (key: string) => {
    try {
      return localStorage.getItem(key) === "1";
    } catch {
      return false;
    }
  };
  return { blur_face: false, blur_background: read("flex.blurBackground"), even_colours: read("flex.evenColours") };
}

function LookChecks({ look, onChange }: { look: Look; onChange: (look: Look) => void }) {
  const box = (key: keyof Look, label: string) => (
    <label className={styles.check}>
      {label}
      <input
        type="checkbox"
        role="switch"
        className="switch"
        checked={look[key]}
        onChange={(e) => onChange({ ...look, [key]: e.target.checked })}
      />
    </label>
  );
  return (
    <>
      {box("blur_face", strings.exportMenu.blur)}
      {look.blur_face && <p className={styles.hint}>{strings.exportMenu.blurHint}</p>}
      {box("blur_background", strings.viewer.blurBackground)}
      {box("even_colours", strings.viewer.evenColours)}
    </>
  );
}
