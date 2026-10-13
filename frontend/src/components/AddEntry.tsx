import { useEffect, useRef, useState, type FormEvent } from "react";

import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { toDayString } from "../format";
import { navigate } from "../router";
import { strings } from "../strings";
import type { Slot } from "../types";
import { SLOTS } from "../types";
import { ArchiveIcon, UploadIcon } from "./Icons";
import styles from "./AddEntry.module.css";

type Files = Partial<Record<Slot, File>>;

export default function AddEntry() {
  const { user } = useAuth();
  const unit = user?.weight_unit ?? "kg";
  const [files, setFiles] = useState<Files>({});
  const [date, setDate] = useState(toDayString(new Date()));
  const [dateFromPhoto, setDateFromPhoto] = useState(false);
  const dateEdited = useRef(false);
  const [weight, setWeight] = useState("");
  const [bodyFat, setBodyFat] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function setFile(slot: Slot, file: File | null) {
    const next = { ...files };
    if (file) next[slot] = file;
    else delete next[slot];
    setFiles(next);
    // Prefill the date from the first photo's EXIF, unless the user typed one.
    const first = SLOTS.map((s) => next[s]).find(Boolean);
    if (file && first === file && !dateEdited.current) {
      try {
        const { taken_on } = await api.exifDate(file);
        if (taken_on && !dateEdited.current) {
          setDate(taken_on);
          setDateFromPhoto(true);
        }
      } catch {
        // Not readable as an image here: the server will say so on save.
      }
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!Object.keys(files).length && !weight) {
      setError(strings.add.needSomething);
      return;
    }
    const form = new FormData();
    form.append("taken_on", date);
    if (weight) {
      form.append("weight", weight);
      form.append("unit", unit);
    }
    if (bodyFat) form.append("body_fat", bodyFat);
    if (note.trim()) form.append("note", note.trim());
    for (const slot of SLOTS) {
      const file = files[slot];
      if (file) form.append(slot, file);
    }
    setSaving(true);
    setError(null);
    try {
      const entry = await api.createEntry(form);
      navigate(`/?entry=${entry.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
      setSaving(false);
    }
  }

  return (
    <main className={styles.page}>
      <header className={styles.pageHeader}>
        <div>
          <h1 className={styles.title}>{strings.add.title}</h1>
          <p className={styles.subtitle}>{strings.add.subtitle}</p>
        </div>
        <button
          type="button"
          className="btn"
          title={`${strings.add.importHint} ${strings.add.importLink}`}
          onClick={() => navigate("/import")}
        >
          <ArchiveIcon size={15} />
          {strings.add.importShort}
        </button>
      </header>
      <form className={styles.layout} onSubmit={submit}>
        <section className={`card ${styles.card}`}>
          <h2 className="eyebrow">{strings.add.photos}</h2>
          <div className={styles.zones}>
            {SLOTS.map((slot) => (
              <DropZone
                key={slot}
                label={strings.slots[slot]}
                file={files[slot] ?? null}
                onFile={(file) => setFile(slot, file)}
              />
            ))}
          </div>
        </section>

        <section className={`card ${styles.card} ${styles.details}`}>
          <h2 className="eyebrow">{strings.add.details}</h2>
          <div className={styles.fields}>
            <label className="field">
              <span className="field-label">{strings.add.date}</span>
              <input
                className="input tabular"
                type="date"
                required
                value={date}
                onChange={(e) => {
                  dateEdited.current = true;
                  setDateFromPhoto(false);
                  setDate(e.target.value);
                }}
              />
              {dateFromPhoto && <span className="field-hint">{strings.add.dateFromPhoto}</span>}
            </label>
            <label className="field">
              <span className="field-label">{strings.add.weight}</span>
              <span className="input-group">
                <input
                  className="input tabular"
                  type="number"
                  inputMode="decimal"
                  step="0.1"
                  min="1"
                  placeholder="—"
                  value={weight}
                  onChange={(e) => setWeight(e.target.value)}
                />
                <span className="input-suffix">{unit}</span>
              </span>
            </label>
            <label className="field">
              <span className="field-label">{strings.add.bodyFat}</span>
              <span className="input-group">
                <input
                  className="input tabular"
                  type="number"
                  inputMode="decimal"
                  step="0.1"
                  min="1"
                  max="75"
                  value={bodyFat}
                  onChange={(e) => setBodyFat(e.target.value)}
                />
                <span className="input-suffix">%</span>
              </span>
            </label>
            <label className={`field ${styles.wide}`}>
              <span className="field-label">{strings.add.note}</span>
              <textarea
                className="input"
                maxLength={2000}
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          <div className={styles.actions}>
            <button type="button" className="btn btn-ghost" onClick={() => navigate("/")}>
              {strings.add.cancel}
            </button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? strings.add.saving : strings.add.save}
            </button>
          </div>
        </section>
      </form>
    </main>
  );
}

function DropZone({
  label,
  file,
  onFile,
}: {
  label: string;
  file: File | null;
  onFile: (file: File | null) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [broken, setBroken] = useState(false);
  const [over, setOver] = useState(false);

  useEffect(() => {
    setBroken(false);
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  return (
    <div
      className={`${styles.zone} ${over ? styles.over : ""} ${file ? styles.filled : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const dropped = e.dataTransfer.files[0];
        if (dropped) onFile(dropped);
      }}
    >
      <button type="button" className={styles.zoneButton} onClick={() => input.current?.click()}>
        {preview && !broken ? (
          <img src={preview} alt="" className={styles.preview} onError={() => setBroken(true)} />
        ) : (
          <span className={styles.zoneHint}>
            {!file && (
              <span className={styles.zoneIcon}>
                <UploadIcon size={18} />
              </span>
            )}
            {file ? `${strings.add.previewUnavailable} · ${file.name}` : strings.add.dropHint}
          </span>
        )}
        <span className={`chip ${styles.zoneLabel}`}>{label}</span>
      </button>
      {file && (
        <button
          type="button"
          className={`chip ${styles.remove}`}
          onClick={() => onFile(null)}
          aria-label={`${strings.add.remove} ${label}`}
        >
          {strings.add.remove}
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept="image/*,.heic,.heif"
        hidden
        onChange={(e) => {
          const chosen = e.target.files?.[0];
          if (chosen) onFile(chosen);
          e.target.value = "";
        }}
      />
    </div>
  );
}
