// Client for events-service (the Java/Spring Boot pipeline API), kept separate
// from api.ts (the Phase 0 upload-api client) since they're different backends
// that happen to both live under /api — see vite.config.ts for the proxy split.

export interface EventSummary {
  id: string;
  cameraId: string;
  type: string;
  confidence: number;
  bbox: string; // JSON-encoded "[x, y, w, h]" in pixels, see docs/stream_contract.md
  snapshotKey: string;
  capturedAt: string;
  detectedAt: string;
}

export interface EventDetail extends EventSummary {
  snapshotUrl: string | null;
  snapshotUrlExpiresAt: string | null;
}

export interface EventListResponse {
  items: EventSummary[];
  nextCursor: string | null;
}

export interface Camera {
  id: string;
  name: string | null;
  location: string | null;
  status: string;
  lastSeenAt: string | null;
}

export interface StatsResponse {
  from: string | null;
  to: string | null;
  byType: Record<string, number>;
  byCamera: Record<string, number>;
}

async function request<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    const body = await res.json().catch(() => ({ message: res.statusText }));
    throw new Error(body.message || `Request failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export interface EventFilters {
  cameraId?: string;
  type?: string;
  from?: string;
  to?: string;
  cursor?: string;
  limit?: number;
}

export function listEvents(filters: EventFilters = {}): Promise<EventListResponse> {
  const params = new URLSearchParams();
  if (filters.cameraId) params.set('cameraId', filters.cameraId);
  if (filters.type) params.set('type', filters.type);
  if (filters.from) params.set('from', filters.from);
  if (filters.to) params.set('to', filters.to);
  if (filters.cursor) params.set('cursor', filters.cursor);
  if (filters.limit) params.set('limit', String(filters.limit));
  const qs = params.toString();
  return request<EventListResponse>(`/api/events${qs ? `?${qs}` : ''}`);
}

export function getEvent(id: string): Promise<EventDetail> {
  return request<EventDetail>(`/api/events/${id}`);
}

export function listCameras(): Promise<Camera[]> {
  return request<Camera[]>('/api/cameras');
}

export function getStats(from?: string, to?: string): Promise<StatsResponse> {
  const params = new URLSearchParams();
  if (from) params.set('from', from);
  if (to) params.set('to', to);
  const qs = params.toString();
  return request<StatsResponse>(`/api/stats${qs ? `?${qs}` : ''}`);
}

/** A camera counts as online only if it has reported within this many seconds. */
export const CAMERA_ONLINE_WINDOW_S = 30;

export function isCameraOnline(camera: Camera, now: Date = new Date()): boolean {
  if (!camera.lastSeenAt) return false;
  const ageS = (now.getTime() - new Date(camera.lastSeenAt).getTime()) / 1000;
  return ageS >= 0 && ageS <= CAMERA_ONLINE_WINDOW_S;
}

export function parseBbox(bbox: string): [number, number, number, number] | null {
  try {
    const parsed = JSON.parse(bbox);
    if (Array.isArray(parsed) && parsed.length === 4) {
      return parsed as [number, number, number, number];
    }
    return null;
  } catch {
    return null;
  }
}
