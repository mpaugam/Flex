import type {
  Adjust,
  AuthConfig,
  Entry,
  PhotoAlignment,
  ReviewItem,
  Slot,
  Timeline,
  TimelineSlot,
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
  if (response.status === 204 || response.status === 202) return undefined as T;
  return response.json();
}

function json(method: string, body: unknown): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

export const api = {
  // Auth
  config: () => request<AuthConfig>("/auth/config"),
  me: () => request<User>("/auth/me"),
  login: (username: string, password: string) =>
    request<{ user: User }>("/auth/login", json("POST", { username, password })),
  register: (username: string, password: string) =>
    request<{ user: User }>("/auth/register", json("POST", { username, password })),
  logout: () => request<void>("/auth/logout", { method: "POST" }),
  updateMe: (patch: Partial<Pick<User, "weight_unit" | "show_bonus" | "height_cm">>) =>
    request<User>("/auth/me", json("PATCH", patch)),

  // Entries
  entries: () => request<Entry[]>("/entries"),
  createEntry: (form: FormData) => request<Entry>("/entries", { method: "POST", body: form }),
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
};

export type { WeightUnit };
