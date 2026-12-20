// Mirrors of the backend schemas (backend/app/schemas.py).

export type Slot = "front" | "back" | "side" | "bonus";
export const SLOTS: Slot[] = ["front", "back", "side", "bonus"];

export type WeightUnit = "kg" | "lb";
export type ReminderInterval = "weekly" | "biweekly" | "monthly" | "off";
export type AlignStatus = "pending" | "good" | "review" | "poor" | "manual";
export type AlignFlag = "camera" | "jump";

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
  weight_unit: WeightUnit;
  reminder_interval: ReminderInterval;
  show_bonus: boolean;
  height_cm: number | null;
  email: string | null;
  email_reminders: boolean;
  has_password: boolean;
  created_at: string;
}

export interface AuthConfig {
  registration_open: boolean;
  oidc_enabled: boolean;
  share_links_enabled: boolean;
  /** Reset links and reminders can be sent by email (SMTP configured on the server). */
  password_reset_email: boolean;
}

/** How exports and share links render the photos (the viewer's choices by default). */
export interface Look {
  blur_face: boolean;
  blur_background: boolean;
  even_colours: boolean;
}

export interface PhotoUrls {
  thumb: string;
  display: string;
  full: string;
  /** Person mask for the background blur, once the server has computed it. */
  mask?: string | null;
}

export interface Photo {
  id: number;
  slot: Slot;
  bonus_label: string | null;
  width: number;
  height: number;
  aspect: number;
  exif_taken_at: string | null;
  align_status: AlignStatus;
  is_reference: boolean;
  urls: PhotoUrls;
}

/** Tape measurements, stored in centimetres. arm_cm and thigh_cm predate left and right:
 * "side not specified". */
export const TAPE = [
  "waist_cm",
  "chest_cm",
  "neck_cm",
  "shoulders_cm",
  "hips_cm",
  "abdomen_cm",
  "arm_left_cm",
  "arm_right_cm",
  "arm_cm",
  "forearm_left_cm",
  "forearm_right_cm",
  "thigh_left_cm",
  "thigh_right_cm",
  "thigh_cm",
  "calf_left_cm",
  "calf_right_cm",
] as const;
/** Skinfolds, in millimetres in every unit system, never turned into a body fat %. */
export const SKINFOLDS = ["skinfold_abdominal_mm", "skinfold_suprailiac_mm", "skinfold_thigh_mm"] as const;
export const MEASUREMENTS = [...TAPE, ...SKINFOLDS] as const;
export type Measurement = (typeof MEASUREMENTS)[number];
export const isSkinfold = (m: Measurement) => m.endsWith("_mm");
export const CONDITIONS = ["morning_fasted", "post_workout", "other"] as const;
export type Conditions = (typeof CONDITIONS)[number];
export const PHASES = ["bulk", "cut", "maintain", "recovery"] as const;
export type Phase = (typeof PHASES)[number];

export type Entry = EntryFields & Record<Measurement, number | null>;

interface EntryFields {
  id: number;
  taken_on: string; // YYYY-MM-DD
  weight_kg: number | null;
  body_fat_pct: number | null;
  note: string | null;
  /** When the measurements were taken. */
  conditions: Conditions | null;
  /** A phase that starts with this entry and runs until the next one that sets one. */
  phase: Phase | null;
  photos: Photo[];
}

export interface FramingHint {
  code: string;
  value: number | null;
}

export interface Adjust {
  dx: number;
  dy: number;
  scale: number;
  rot: number;
}

export interface TimelineItem {
  entry_id: number;
  photo_id: number;
  taken_on: string;
  weight_kg: number | null;
  body_fat_pct: number | null;
  aspect: number;
  matrix: [number, number, number, number, number, number];
  align_status: AlignStatus;
  align_residual: number | null;
  align_reason: string | null;
  flags: AlignFlag[];
  mirrored: boolean;
  is_reference: boolean;
  adjust: Adjust | null;
  /** How this photo was shot compared with the reference (empty for the reference). */
  framing: FramingHint[];
  /** RGB gains matching this photo's background to the reference's (null: none). */
  colour_gain: number[] | null;
  urls: PhotoUrls;
}

export interface Timeline {
  slot: Slot;
  label: string | null;
  ref_aspect: number;
  reference_id: number | null;
  reference_is_chosen: boolean;
  suggested_reference_id: number | null;
  guides: Guides;
  /** Display frame [x, y, width, height] in the reference frame, same aspect for all slots. */
  frame: [number, number, number, number];
  items: TimelineItem[];
}

export interface TimelineSlot {
  slot: Slot;
  label: string | null;
  count: number;
}

export interface ReviewItem {
  photo_id: number;
  entry_id: number;
  taken_on: string;
  slot: Slot;
  label: string | null;
  align_status: AlignStatus;
  align_residual: number | null;
  align_reason: string | null;
  flags: AlignFlag[];
  thumb: string;
}

/** Heights (canonical y in the reference frame) of the horizontal guide lines. */
export type Guides = Partial<Record<"head" | "shoulders" | "hips" | "knees" | "feet", number>>;

export interface PhotoAlignment {
  photo_id: number;
  entry_id: number;
  taken_on: string;
  slot: Slot;
  label: string | null;
  aspect: number;
  urls: PhotoUrls;
  landmarks: Record<string, [number, number, number]> | null;
  edited: string[];
  auto_matrix: [number, number, number, number, number, number];
  adjust: Adjust | null;
  previous_adjust: Adjust | null;
  align_status: AlignStatus;
  align_residual: number | null;
  align_reason: string | null;
  flags: AlignFlag[];
  is_reference: boolean;
  reference: { photo_id: number; taken_on: string; aspect: number; urls: PhotoUrls } | null;
  guides: Guides;
}

export interface ImportItem {
  id: number;
  name: string;
  status: "pending" | "ready" | "failed";
  error: string | null;
  aspect: number | null;
  taken_on: string | null;
  urls: PhotoUrls | null;
}

export interface ImportBatch {
  batch: string;
  done: boolean;
  items: ImportItem[];
}

export interface ImportSummary {
  batch: string;
  created_at: string;
  total: number;
  ready: number;
}

export interface ImportAssignment {
  id: number;
  slot: Slot | null;
  taken_on?: string | null;
  bonus_label?: string | null;
}

export interface ImportResult {
  created_entries: number;
  updated_entries: number;
  photos: number;
  skipped: number;
  conflicts: { id: number; name: string; reason: string }[];
}

export interface ReminderStatus {
  interval: ReminderInterval;
  due: boolean;
  last_entry_on: string | null;
  next_due_on: string | null;
  /** Hour the sessions are usually shot at (same light), when there is a habit. */
  usual_hour: number | null;
}

export interface AdminUser {
  id: number;
  username: string;
  is_admin: boolean;
  created_at: string;
}

export interface RestoreJob {
  id: string;
  state: "running" | "done" | "failed";
  total: number;
  done: number;
  created_entries: number;
  updated_entries: number;
  photos: number;
  skipped: string[];
  error: string | null;
}

export interface TimelapseJob {
  id: string;
  status: "pending" | "running" | "done" | "failed";
  progress: number;
  error: string | null;
  url: string | null;
}

export type TokenScope = "read" | "measurements:write";

export interface AccessToken {
  id: number;
  name: string;
  prefix: string;
  scopes: TokenScope[];
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
}

export interface ShareLink {
  id: number;
  kind: "compare" | "timelapse";
  url: string;
  created_at: string;
  expires_at: string;
  blur_face: boolean;
  summary: string;
}

export interface PublicShare {
  kind: "compare" | "timelapse";
  expires_at: string;
  media: string;
  media_type: string;
  dates: string[];
}
