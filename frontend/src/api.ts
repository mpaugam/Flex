import type {
  AccessToken,
  Adjust,
  AdminUser,
  AuthConfig,
  Entry,
  ImportAssignment,
  ImportBatch,
  ImportResult,
  ImportSummary,
  Look,
  Phase,
  Photo,
  PhotoAlignment,
  PublicShare,
  ReminderStatus,
  RestoreJob,
  ReviewItem,
  ShareLink,
  Slot,
  TimelapseJob,
  Timeline,
  TimelineSlot,
  TokenScope,
  User,
  WeightUnit,
} from "./types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...init,
    headers: { Accept: "application/json", ...init.headers },
  });
  if (!response.ok) {
    let detail: unknown = response.statusText;
    try {
      detail = (await response.json()).detail ?? detail;
    } catch {
      // Body was not JSON, keep the status text.
    }
    // FastAPI validation errors are a list of {loc, msg}: keep the first message.
    if (Array.isArray(detail)) detail = detail[0]?.msg ?? response.statusText;
    throw new ApiError(response.status, String(detail));
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

const lookParams = (look: Look) => ({
  blur_face: String(look.blur_face),
  blur_background: String(look.blur_background),
  even_colours: String(look.even_colours),
});

export const api = {
  // Auth
  config: () => request<AuthConfig>("/auth/config"),
  me: () => request<User>("/auth/me"),
  login: (username: string, password: string) =>
    request<{ user: User }>("/auth/login", json("POST", { username, password })),
  register: (username: string, password: string) =>
    request<{ user: User }>("/auth/register", json("POST", { username, password })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  logoutAll: () => request<void>("/auth/logout-all", { method: "POST" }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ user: User }>("/auth/password", json("POST", { current_password, new_password })),
  updateMe: (
    patch: Partial<
      Pick<
        User,
        "weight_unit" | "show_bonus" | "height_cm" | "reminder_interval" | "email" | "email_reminders"
      >
    >,
  ) => request<User>("/auth/me", json("PATCH", patch)),
  deleteMe: (confirm: { password?: string; username?: string }) =>
    request<void>("/auth/me/delete", json("POST", confirm)),
  forgotPassword: (login: string) => request<void>("/auth/forgot", json("POST", { login })),
  resetPassword: (token: string, new_password: string) =>
    request<{ user: User }>("/auth/reset", json("POST", { token, new_password })),

  // Entries
  entries: () => request<Entry[]>("/entries"),
  createEntry: (form: FormData) => request<Entry>("/entries", { method: "POST", body: form }),
  putPhoto: (entryId: number, slot: Slot, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Photo>(`/entries/${entryId}/photos/${slot}`, { method: "PUT", body: form });
  },
  updateEntry: (
    id: number,
    patch: {
      weight?: number | null;
      unit?: WeightUnit;
      body_fat_pct?: number | null;
      waist_cm?: number | null;
      chest_cm?: number | null;
      arm_cm?: number | null;
      thigh_cm?: number | null;
      phase?: Phase | null;
    },
  ) => request<Entry>(`/entries/${id}`, json("PATCH", patch)),
  deleteEntry: (id: number) => request<void>(`/entries/${id}`, { method: "DELETE" }),
  deletePhoto: (id: number) => request<void>(`/photos/${id}`, { method: "DELETE" }),
  exifDate: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ taken_at: string | null; taken_on: string | null }>("/exif", {
      method: "POST",
      body: form,
    });
  },

  // Timeline
  timelineSlots: () => request<TimelineSlot[]>("/timeline/slots"),
  timeline: (slot: Slot, label?: string | null) => {
    const params = new URLSearchParams({ slot });
    if (label) params.set("label", label);
    return request<Timeline>(`/timeline?${params}`);
  },
  review: () => request<ReviewItem[]>("/alignment/review"),

  // Alignment of one photo
  photoAlignment: (id: number) => request<PhotoAlignment>(`/photos/${id}/alignment`),
  adjust: (id: number, adjust: Adjust) => request<void>(`/photos/${id}/adjust`, json("PATCH", adjust)),
  resetAdjust: (id: number) => request<void>(`/photos/${id}/adjust`, { method: "DELETE" }),
  setReference: (id: number) => request<void>(`/photos/${id}/reference`, { method: "POST" }),
  unsetReference: (id: number) => request<void>(`/photos/${id}/reference`, { method: "DELETE" }),
  correctLandmarks: (id: number, points: Record<string, [number, number]>) =>
    request<void>(`/photos/${id}/landmarks`, json("PUT", { points })),
  realign: (id: number) => request<void>(`/photos/${id}/realign`, { method: "POST" }),

  // Reminder, admin
  reminder: () => request<ReminderStatus>("/reminders/status"),
  adminSettings: () => request<{ registration_open: boolean }>("/admin/settings"),
  setRegistration: (registration_open: boolean) =>
    request<{ registration_open: boolean }>("/admin/settings", json("PUT", { registration_open })),
  adminUsers: () => request<AdminUser[]>("/admin/users"),
  deleteUser: (id: number) => request<void>(`/admin/users/${id}`, { method: "DELETE" }),
  resetLink: (id: number) =>
    request<{ path: string; expires_at: string }>(`/admin/users/${id}/reset-link`, {
      method: "POST",
    }),
  calendarUrl: "/api/reminders/calendar.ics",

  // Backup and restore
  backupUrl: "/api/export",
  restoreJob: (id: string) => request<RestoreJob>(`/imports/restore/${id}`),
  uploadRestore: (file: File, onProgress: (fraction: number) => void) =>
    upload<RestoreJob>("/api/imports/restore", file, onProgress),

  // Exports
  compareImageUrl: (a: number, b: number, look: Look) =>
    `/api/export/compare.png?${new URLSearchParams({ a: String(a), b: String(b), ...lookParams(look) })}`,
  socialImageUrl: (a: number, b: number, format: "story" | "post", look: Look) =>
    `/api/export/social.png?${new URLSearchParams({ a: String(a), b: String(b), format, ...lookParams(look) })}`,
  recapImageUrl: (year: number, slot: Slot, look: Look) =>
    `/api/export/recap.png?${new URLSearchParams({ year: String(year), slot, ...lookParams(look) })}`,
  adminBackups: () => request<{ name: string; size: number }[]>("/admin/backups"),
  sheetImageUrl: (photoIds: number[], look: Look, columns?: number) =>
    `/api/export/sheet.png?${new URLSearchParams({
      ids: photoIds.join(","),
      ...lookParams(look),
      ...(columns ? { columns: String(columns) } : {}),
    })}`,
  startTimelapse: (body: {
    slot: Slot;
    start?: string | null;
    end?: string | null;
    format: "gif" | "mp4";
    seconds: number;
  } & Look) => request<TimelapseJob>("/export/timelapse", json("POST", body)),
  timelapse: (id: string) => request<TimelapseJob>(`/export/timelapse/${id}`),

  // Share links
  accessTokens: () => request<AccessToken[]>("/auth/tokens"),
  createAccessToken: (body: { name: string; scopes: TokenScope[]; expires_in_days: number | null }) =>
    request<AccessToken & { token: string }>("/auth/tokens", json("POST", body)),
  revokeAccessToken: (id: number) => request<void>(`/auth/tokens/${id}`, { method: "DELETE" }),
  shares: () => request<ShareLink[]>("/shares"),
  createShare: (body: Record<string, unknown>) => request<ShareLink>("/shares", json("POST", body)),
  revokeShare: (id: number) => request<void>(`/shares/${id}`, { method: "DELETE" }),
  publicShare: (token: string) => request<PublicShare>(`/public/shares/${encodeURIComponent(token)}`),

  // Archive import
  imports: () => request<ImportSummary[]>("/imports"),
  importBatch: (batch: string) => request<ImportBatch>(`/imports/${batch}`),
  commitImport: (batch: string, assignments: ImportAssignment[]) =>
    request<ImportResult>(`/imports/${batch}/commit`, json("POST", { assignments })),
  discardImport: (batch: string) => request<void>(`/imports/${batch}`, { method: "DELETE" }),
  uploadArchive: (file: File, onProgress: (fraction: number) => void) =>
    upload<ImportBatch>("/api/imports", file, onProgress),
};

/** XMLHttpRequest rather than fetch, for the upload progress of a large archive. */
function upload<T>(url: string, file: File, onProgress: (fraction: number) => void) {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(xhr.response);
      else reject(new ApiError(xhr.status, xhr.response?.detail ?? xhr.statusText));
    };
    xhr.onerror = () => reject(new ApiError(0, "Network error"));
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

export type { WeightUnit };
