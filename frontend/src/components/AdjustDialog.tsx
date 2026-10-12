import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import { api, ApiError } from "../api";
import { formatDay } from "../format";
import {
  apply,
  compose,
  invert,
  isIdentity,
  manual,
  NO_ADJUST,
  svgTransform,
  type Matrix,
} from "../geometry";
import { strings } from "../strings";
import type { Adjust, PhotoAlignment } from "../types";
import Guides from "./Guides";
import styles from "./AdjustDialog.module.css";

// Joints that can be dragged to fix a misdetection: rigid anchors only.
const JOINTS = [
  "head",
  "left_shoulder",
  "right_shoulder",
  "left_hip",
  "right_hip",
  "left_knee",
  "right_knee",
  "left_ankle",
  "right_ankle",
  "left_heel",
  "right_heel",
];
const MIN_SCORE = 0.3;
const FLICKER_MS = 450;

interface Props {
  photoId: number;
  title: string;
  onClose: (changed: boolean) => void;
}

export default function AdjustDialog({ photoId, title, onClose }: Props) {
  const [detail, setDetail] = useState<PhotoAlignment | null>(null);
  const [adjust, setAdjust] = useState<Adjust>(NO_ADJUST);
  const [opacity, setOpacity] = useState(0.5);
  const [showGuides, setShowGuides] = useState(true);
  const [flicker, setFlicker] = useState(false);
  const [flickerRef, setFlickerRef] = useState(false);
  const [editJoints, setEditJoints] = useState(false);
  const [dragJoint, setDragJoint] = useState<{ name: string; at: [number, number] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = useRef(false);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ start: [number, number]; adjust: Adjust } | null>(null);

  const load = useCallback(async () => {
    const data = await api.photoAlignment(photoId);
    setDetail(data);
    return data;
  }, [photoId]);

  useEffect(() => {
    load()
      .then((data) => setAdjust(data.adjust ?? NO_ADJUST))
      .catch(() => setError(strings.errors.generic));
  }, [load]);

  // Poll while detection runs again.
  useEffect(() => {
    if (detail?.align_status !== "pending") return;
    const timer = window.setTimeout(load, 1500);
    return () => window.clearTimeout(timer);
  }, [detail, load]);

  useEffect(() => {
    if (!flicker) {
      setFlickerRef(false);
      return;
    }
    const timer = window.setInterval(() => setFlickerRef((v) => !v), FLICKER_MS);
    return () => window.clearInterval(timer);
  }, [flicker]);

  const refAspect = detail?.reference?.aspect ?? detail?.aspect ?? 0.6;
  const isReference = !!detail?.is_reference;
  const matrix: Matrix = detail
    ? compose(isReference ? manual(NO_ADJUST, refAspect) : manual(adjust, refAspect), detail.auto_matrix)
    : [1, 0, 0, 1, 0, 0];

  /** Pointer position in the stage's viewBox units. */
  function toStage(clientX: number, clientY: number): [number, number] {
    const ctm = svg.current?.getScreenCTM();
    if (!ctm) return [0, 0];
    const p = new DOMPoint(clientX, clientY).matrixTransform(ctm.inverse());
    return [p.x, p.y];
  }

  const pxPerUnit = () => svg.current?.getBoundingClientRect().height ?? 1000;

  // Keyboard: arrows move by 1 px (5 with Shift), F flickers, Escape closes.
  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.target as HTMLElement).closest("input")) return;
      if (event.key === "Escape") onClose(changed.current);
      if (event.key === "f" || event.key === "F") setFlicker((v) => !v);
      const moves: Record<string, [number, number]> = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
      };
      const move = moves[event.key];
      if (!move || isReference) return;
      event.preventDefault();
      const step = (event.shiftKey ? 5 : 1) / pxPerUnit();
      setAdjust((a) => ({ ...a, dx: a.dx + move[0] * step, dy: a.dy + move[1] * step }));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isReference, onClose]);

  function onStageDown(event: ReactPointerEvent<SVGSVGElement>) {
    if (editJoints || isReference) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = { start: toStage(event.clientX, event.clientY), adjust };
  }

  function onStageMove(event: ReactPointerEvent<SVGSVGElement>) {
    if (dragJoint) {
      setDragJoint({ ...dragJoint, at: toStage(event.clientX, event.clientY) });
      return;
    }
    if (!drag.current) return;
    const [x, y] = toStage(event.clientX, event.clientY);
    const { start, adjust: base } = drag.current;
    setAdjust({ ...base, dx: base.dx + x - start[0], dy: base.dy + y - start[1] });
  }

  async function onStageUp() {
    drag.current = null;
    if (!dragJoint || !detail) return;
    // Stage point -> this photo's canonical frame -> normalized coordinates.
    const [x, y] = apply(invert(matrix), dragJoint.at);
    setDragJoint(null);
    setBusy(true);
    try {
      await api.correctLandmarks(detail.photo_id, { [dragJoint.name]: [x / detail.aspect, y] });
      changed.current = true;
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  async function run(action: () => Promise<unknown>, close = false) {
    setBusy(true);
    setError(null);
    try {
      await action();
      changed.current = true;
      if (close) onClose(true);
      else await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : strings.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!detail || isReference) return onClose(changed.current);
    await run(
      () =>
        isIdentity(adjust) ? api.resetAdjust(detail.photo_id) : api.adjust(detail.photo_id, adjust),
      true,
    );
  }

  const joints =
    detail?.landmarks && editJoints
      ? JOINTS.filter((n) => (detail.landmarks?.[n]?.[2] ?? 0) >= MIN_SCORE).map((name) => {
          const [x, y] = detail.landmarks![name];
          const at =
            dragJoint?.name === name ? dragJoint.at : apply(matrix, [x * detail.aspect, y]);
          return { name, at, edited: detail.edited.includes(name) };
        })
      : [];

  const jointsCenter = joints.length
    ? joints.reduce((sum, j) => sum + j.at[0], 0) / joints.length
    : 0;

  const showPhoto = !flicker || !flickerRef;
  const showRef = detail?.reference && !isReference && (flicker ? flickerRef : opacity > 0);

  return (
    <div className={styles.backdrop} role="dialog" aria-modal="true" aria-label={strings.adjust.title}>
      <div className={styles.dialog}>
        <div className={styles.stageWrap}>
          {detail && (
            <svg
              ref={svg}
              className={`${styles.stage} ${editJoints ? styles.jointMode : ""}`}
              style={{ aspectRatio: refAspect }}
              viewBox={`0 0 ${refAspect} 1`}
              onPointerDown={onStageDown}
              onPointerMove={onStageMove}
              onPointerUp={onStageUp}
              onPointerCancel={() => {
                drag.current = null;
                setDragJoint(null);
              }}
            >
              <rect width={refAspect} height={1} className={styles.backdropRect} />
              {showPhoto && (
                <image
                  href={detail.urls.display}
                  width={detail.aspect}
                  height={1}
                  preserveAspectRatio="none"
                  transform={svgTransform(matrix)}
                />
              )}
              {showRef && detail.reference && (
                <image
                  href={detail.reference.urls.display}
                  width={detail.reference.aspect}
                  height={1}
                  preserveAspectRatio="none"
                  opacity={flicker ? 1 : opacity}
                />
              )}
              {showGuides && <Guides guides={detail.guides} width={refAspect} />}
              {joints.map((joint) => {
                // Labels point away from the body so they do not cover each other.
                const outward = joint.at[0] < jointsCenter ? -1 : 1;
                const label = strings.adjust.joints[joint.name] ?? joint.name;
                return (
                  <g key={joint.name}>
                    <circle
                      cx={joint.at[0]}
                      cy={joint.at[1]}
                      r={0.009}
                      className={`${styles.joint} ${joint.edited ? styles.jointEdited : ""}`}
                      onPointerDown={(event) => {
                        event.stopPropagation();
                        event.currentTarget.ownerSVGElement?.setPointerCapture(event.pointerId);
                        setDragJoint({ name: joint.name, at: joint.at });
                      }}
                    >
                      <title>{label}</title>
                    </circle>
                    <text
                      x={joint.at[0] + outward * 0.016}
                      y={joint.at[1]}
                      textAnchor={outward < 0 ? "end" : "start"}
                      dominantBaseline="middle"
                      fontSize={0.017}
                      strokeWidth={0.0035}
                      className={styles.jointLabel}
                    >
                      {label}
                    </text>
                  </g>
                );
              })}
            </svg>
          )}
        </div>

        <aside className={styles.panel}>
          <header>
            <h2 className={styles.title}>
              {title} · {detail ? formatDay(detail.taken_on) : ""}
            </h2>
            {detail && <Status detail={detail} />}
          </header>

          {detail && isReference && <p className={styles.note}>{strings.adjust.isReference}</p>}
          {detail && !detail.landmarks && detail.align_status !== "pending" && (
            <p className={styles.note}>{strings.adjust.noLandmarks}</p>
          )}

          {!isReference && (
            <>
              <label className="field">
                <span className="field-label">
                  {strings.adjust.ghost} · {Math.round(opacity * 100)}%
                </span>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={opacity}
                  onChange={(e) => setOpacity(Number(e.target.value))}
                />
              </label>
              <div className={styles.row}>
                <label className="field">
                  <span className="field-label">{strings.adjust.scale}</span>
                  <span className="input-group">
                    <input
                      className="input tabular"
                      type="number"
                      step={0.1}
                      min={50}
                      max={200}
                      value={Number((adjust.scale * 100).toFixed(2))}
                      onChange={(e) =>
                        setAdjust({ ...adjust, scale: Number(e.target.value) / 100 || 1 })
                      }
                    />
                    <span className="input-suffix">%</span>
                  </span>
                </label>
                <label className="field">
                  <span className="field-label">{strings.adjust.rotation}</span>
                  <span className="input-group">
                    <input
                      className="input tabular"
                      type="number"
                      step={0.1}
                      min={-45}
                      max={45}
                      value={Number(adjust.rot.toFixed(2))}
                      onChange={(e) => setAdjust({ ...adjust, rot: Number(e.target.value) || 0 })}
                    />
                    <span className="input-suffix">°</span>
                  </span>
                </label>
              </div>
              <p className="field-hint">{strings.adjust.keyboard}</p>
            </>
          )}

          <div className={styles.toggles}>
            <button className="btn" aria-pressed={showGuides} onClick={() => setShowGuides((v) => !v)}>
              {strings.adjust.guides}
            </button>
            {!isReference && (
              <button className="btn" aria-pressed={flicker} onClick={() => setFlicker((v) => !v)}>
                {strings.adjust.flicker}
              </button>
            )}
            {detail?.landmarks && (
              <button className="btn" aria-pressed={editJoints} onClick={() => setEditJoints((v) => !v)}>
                {strings.adjust.editJoints}
              </button>
            )}
          </div>
          {editJoints && <p className="field-hint">{strings.adjust.editJointsHint}</p>}

          <div className={styles.actions}>
            {!isReference && (
              <>
                <button
                  className="btn"
                  disabled={!detail?.previous_adjust || busy}
                  onClick={() => detail?.previous_adjust && setAdjust(detail.previous_adjust)}
                >
                  {strings.adjust.copyPrevious}
                </button>
                <button className="btn" disabled={busy} onClick={() => setAdjust(NO_ADJUST)}>
                  {strings.adjust.resetAuto}
                </button>
              </>
            )}
            <button
              className="btn"
              disabled={busy || !detail}
              onClick={() => detail && run(() => api.realign(detail.photo_id))}
            >
              {strings.adjust.rerun}
            </button>
            {!isReference && (
              <button
                className="btn"
                disabled={busy || !detail}
                onClick={() => detail && run(() => api.setReference(detail.photo_id), true)}
              >
                {strings.adjust.makeReference}
              </button>
            )}
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <footer className={styles.footer}>
            <button className="btn btn-ghost" onClick={() => onClose(changed.current)}>
              {strings.adjust.cancel}
            </button>
            <button className="btn btn-primary" disabled={busy || !detail} onClick={save}>
              {strings.adjust.save}
            </button>
          </footer>
        </aside>
      </div>
    </div>
  );
}

function Status({ detail }: { detail: PhotoAlignment }) {
  const reason = detail.align_reason ? strings.review.reasons[detail.align_reason] : null;
  const residual =
    detail.align_residual != null && !detail.is_reference
      ? `${strings.adjust.residual} ${(detail.align_residual * 100).toFixed(2)}%`
      : null;
  return (
    <div className={styles.status}>
      <span
        className={`chip chip-dot ${
          detail.align_status === "review" || detail.align_status === "poor" ? "chip-warn" : ""
        }`}
      >
        {detail.is_reference ? strings.hints.reference : strings.status[detail.align_status]}
      </span>
      {[residual, reason].filter(Boolean).map((text) => (
        <span key={text} className={styles.meta}>
          {text}
        </span>
      ))}
      {detail.reference && !detail.is_reference && (
        <span className={styles.meta}>
          {strings.adjust.against} {formatDay(detail.reference.taken_on)}
        </span>
      )}
    </div>
  );
}
