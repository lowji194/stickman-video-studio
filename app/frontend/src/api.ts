// Kiểu dữ liệu và lời gọi API tới máy chủ Python cục bộ

export type Element = { type: string; cue?: string; [k: string]: unknown };
export type Shot = { voice_text: string; keywords: string[]; elements: Element[] };
export type Storyboard = { title: string; shots: Shot[]; warnings?: string[] };

export type RenderShot = {
  status: "queued" | "voice" | "drawing" | "retry" | "done" | "error" | "cancelled";
  frame: number;
  total: number;
  reused?: boolean; // cảnh không đổi: dùng lại clip đã dựng, không vẽ lại
  preview_v?: number;
  message?: string;
};

export type RenderState = {
  state: "queued" | "running" | "voice" | "bundling" | "finishing" | "joining" | "done" | "error" | "cancelled";
  finish_progress?: number;
  warning?: string | null;
  shots?: RenderShot[];
  progress?: number;
  eta?: number | null;
  elapsed?: number;
  video?: string;
};

export type TtsChoice = { provider: string; voice: string; speed: number };

export type SettingsPatch = {
  fps?: number;
  scale?: number;
  tts?: TtsChoice;
  header?: string;
  finish?: FinishSettings;
  brand?: string; // id bộ thương hiệu, "" = không có
  watermark?: boolean;
  frame?: Frame;
};

/** Khung xuất video (skill/scripts/safe_area.py). Kịch bản luôn đặt hình theo khung gốc 1080×1920. */
export type Frame = "4x5" | "9x16" | "9x16_full" | "16x9";
export const FRAMES: { id: Frame; label: string; size: string; hint: string }[] = [
  { id: "16x9", label: "16:9, YouTube", size: "1920 × 1080", hint: "Khung ngang cho video dài" },
  { id: "9x16", label: "9:16, chuẩn TikTok", size: "1080 × 1920", hint: "Toàn màn hình, tránh thanh trên, cột nút và phần mô tả" },
  { id: "4x5", label: "4:5", size: "1080 × 1350", hint: "Cho bảng tin Facebook, Instagram" },
  { id: "9x16_full", label: "9:16, toàn khung", size: "1080 × 1920", hint: "Dùng hết khung, giao diện nền tảng có thể che mép" },
];
export const frameOf = (p: { settings: { frame?: Frame } }): Frame => p.settings.frame ?? "9x16";

/** Tên file tải về: không dấu, không khoảng trắng. */
export const fileSlug = (s: string, fallback = "video") =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .replace(/[^A-Za-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .toLowerCase()
    .slice(0, 60) || fallback;

export type Brand = { id: string; name: string; domain: string; about: string; logos: Record<string, string> };

export type FinishSettings = {
  intro: boolean;
  transitions: boolean;
  outro: boolean;
  music: string | null;
  outro_text: string;
  sfx: boolean;
};

/** Tiếng hiệu ứng: thư viện chung (group, hint) hoặc tiếng riêng của dự án (id "my_…", source). */
export type SfxItem = {
  id: string;
  label: string;
  url: string;
  duration?: number;
  group?: string;
  hint?: string;
  loop?: boolean;
  source?: string;
};
export type SfxWhen = "start" | "end" | "after";

export const DEFAULT_FINISH: FinishSettings = {
  intro: false,
  transitions: true,
  outro: false,
  music: null,
  outro_text: "Theo dõi để xem phần tiếp theo",
  sfx: true,
};

export type Script = { title: string; lines: string[]; plan?: string; edits?: string[] };

export type Project = {
  id: string;
  kind?: string; // loại video (src/kinds); dự án cũ không có = vẽ tay
  title: string;
  prompt: string;
  status: "drafting" | "script" | "storyboard" | "rendering" | "done" | "error";
  stage?: string | null;
  /** Việc Claude đang làm khi status = drafting: viết lời / thiết kế hình cả video / sửa hình các câu job_indices */
  job?: "write" | "design" | "edit" | null;
  job_indices?: number[];
  /** Lúc bắt đầu việc đang chạy (giây, epoch) — giao diện hiện "đã chờ bao lâu" */
  busy_since?: number | null;
  error?: string | null;
  /** Lời kể (bước 1, chỉ chữ). Có từ khi Claude viết xong lời; người dùng sửa trước khi tạo hình. */
  script?: Script | null;
  storyboard: Storyboard | null;
  render: RenderState | null;
  settings: {
    duration: number;
    header: string;
    fps: number;
    scale: number;
    tts: TtsChoice;
    voice?: string;
    finish?: Partial<FinishSettings>;
    brand?: string;
    watermark?: boolean;
    frame?: Frame;
  };
  thumbs_version?: number;
  video_version?: number;
  source?: { type: "srt"; audio: boolean };
  usage?: UsageRun[];
  created: number;
  updated: number;
};

export type ProjectSummary = Pick<Project, "id" | "title" | "prompt" | "status" | "created" | "updated"> & {
  kind: string;
  shots: number;
  thumb: string | null;
  thumbs_version?: number;
};

export type TtsField = {
  key: string;
  label: string;
  type: "password" | "text" | "select";
  required?: boolean;
  default?: string;
  options?: { value: string; label: string }[];
  help?: string;
};

export type TtsVoice = { id: string; label: string; gender?: string };

export type TtsProvider = {
  id: string;
  name: string;
  description: string;
  free: boolean;
  timestamps: "native" | "estimated";
  fields: TtsField[];
  voices: TtsVoice[];
  voice_field_hint?: string;
  configured: boolean;
  values: Record<string, string>; // trường mật khẩu trả về rỗng, xem secrets
  secrets: Record<string, string | null>; // gợi ý "…abcd" cho key đã lưu
};

export type ModelPrice = { in: number; cw: number; cw1h: number; cr: number; out: number };
export type ClaudeModel = { id: string; label: string; hint: string; price: ModelPrice; price_long?: ModelPrice };

/** Một lần gọi Claude và cả một việc (viết kịch bản, sửa cảnh…), xem core/claude.py add_usage */
export type UsageCall = {
  purpose: string;
  provider: "api" | "cli";
  model: string;
  input: number;
  output: number;
  cache_read: number;
  cache_write: number;
  searches: number;
  cost: number;
};
export type UsageRun = Omit<UsageCall, "purpose" | "provider" | "model"> & {
  action: string;
  at: string;
  models: string[];
  providers: string[];
  calls: UsageCall[];
};

export type Config = {
  claude: {
    provider: string;
    model: string;
    models: ClaudeModel[];
    available: ("api" | "cli")[];
    api_key_set: boolean;
    api_key_hint: string | null;
  };
  /** lexicon: từ điển cách đọc riêng, dạng "từ = cách đọc" mỗi dòng */
  tts: { default: TtsChoice; providers: TtsProvider[]; lexicon: string };
};

/** Gửi file thẳng trong body (tên ở header) — máy chủ không cần thư viện multipart */
export async function sendFile<T>(url: string, file: File): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "X-Filename": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" },
    body: file,
  });
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* giữ thông báo mặc định */
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = `Lỗi ${res.status}`;
    try {
      const j = await res.json();
      if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* giữ thông báo mặc định */
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  config: () => call<Config>("GET", "/api/config"),
  saveClaude: (c: { provider?: string; api_key?: string; model?: string }) => call<Config>("PUT", "/api/config/claude", c),
  saveTtsProvider: (id: string, values: Record<string, string>) =>
    call<Config>("PUT", `/api/config/tts/${id}`, { values }),
  saveTtsDefault: (choice: TtsChoice) => call<Config>("PUT", "/api/config/tts-default", choice),
  testTts: (b: { provider: string; voice: string; speed: number; values?: Record<string, string>; text?: string }) =>
    call<{ url: string; duration: number }>("POST", "/api/tts/test", b),
  saveLexicon: (text: string) => call<Config>("PUT", "/api/config/tts-lexicon", { text }),
  pronounce: (text: string) => call<{ spoken: string }>("POST", "/api/tts/pronounce", { text }),
  upload: (file: File) => sendFile<{ id: string; name: string }>("/api/uploads", file),
  uploadAsset: (id: string, file: File) => sendFile<{ path: string; name: string }>(`/api/projects/${id}/assets`, file),
  importProject: (b: { srt: string; audio?: string | null; topic: string; header: string; tts: TtsChoice }) =>
    call<Project>("POST", "/api/projects/import", b),
  projects: () => call<ProjectSummary[]>("GET", "/api/projects"),
  create: (b: { prompt: string; duration: number; header: string; tts: TtsChoice }) =>
    call<Project>("POST", "/api/projects", b),
  project: (id: string) => call<Project>("GET", `/api/projects/${id}`),
  remove: (id: string) => call<{ ok: boolean }>("DELETE", `/api/projects/${id}`),
  saveStoryboard: (id: string, sb: { title: string; shots: Shot[] }) =>
    call<Project>("PUT", `/api/projects/${id}/storyboard`, sb),
  finishStatus: () => call<{ available: boolean; reason: string | null }>("GET", "/api/finish/status"),
  uploadMusic: (id: string, file: File) => sendFile<{ path: string; name: string }>(`/api/projects/${id}/music`, file),
  sfxLibrary: () => call<{ items: SfxItem[] }>("GET", "/api/sfx"),
  searchSfx: (q: string) =>
    call<{ items: { name: string; slug: string; url: string }[] }>("GET", `/api/sfx/search?q=${encodeURIComponent(q)}`),
  projectSfx: (id: string) => call<{ items: SfxItem[] }>("GET", `/api/projects/${id}/sfx`),
  addProjectSfx: (id: string, b: { url: string; label: string }) => call<SfxItem>("POST", `/api/projects/${id}/sfx`, b),
  uploadProjectSfx: (id: string, file: File) => sendFile<SfxItem>(`/api/projects/${id}/sfx/upload`, file),
  deleteProjectSfx: (id: string, sid: string) => call<{ ok: boolean }>("DELETE", `/api/projects/${id}/sfx/${sid}`),
  brands: () => call<Brand[]>("GET", "/api/brands"),
  brandLogo: (id: string, variant: string) => `/api/brands/${id}/logo/${variant}`,
  saveSettings: (id: string, b: SettingsPatch) =>
    call<Project>("PUT", `/api/projects/${id}/settings`, b),
  editShotAi: (id: string, i: number, instruction: string) =>
    call<Project>("POST", `/api/projects/${id}/shots/${i}/ai`, { instruction }),
  voice: (id: string, i: number) => call<{ url: string }>("POST", `/api/projects/${id}/shots/${i}/voice`),
  render: (id: string) => call<Project>("POST", `/api/projects/${id}/render`),
  cancel: (id: string) => call<{ ok: boolean }>("POST", `/api/projects/${id}/cancel`),
};

/**
 * Luồng kịch bản hai bước, dùng chung cho mọi loại video (backend core/script.py): lời (chữ) -> người dùng sửa ->
 * hình -> sửa từng / nhiều / cả hình bằng prompt -> dựng video.
 */
export const scriptApi = {
  save: <P,>(id: string, b: { title: string; lines: string[] }) => call<P>("PUT", `/api/projects/${id}/script`, b),
  rewrite: <P,>(id: string, feedback: string) => call<P>("POST", `/api/projects/${id}/script/rewrite`, { feedback }),
  reopen: <P,>(id: string) => call<P>("POST", `/api/projects/${id}/script/reopen`),
  keep: <P,>(id: string) => call<P>("POST", `/api/projects/${id}/script/keep`),
  /** indices rỗng = thiết kế (lại) hình cả video; có indices = chỉ sửa hình các câu/cảnh đó theo note */
  design: <P,>(id: string, b: { note: string; indices: number[] }) => call<P>("POST", `/api/projects/${id}/design`, b),
};

export const fileUrl = (id: string, path: string, v?: number | string) =>
  `/api/projects/${id}/file/${path}${v !== undefined ? `?v=${v}` : ""}`;

export const shotName = (i: number) => `shot-${String(i + 1).padStart(2, "0")}`;

export function formatDuration(sec: number | null | undefined): string {
  if (sec == null || !isFinite(sec)) return "";
  if (sec < 60) return `${Math.max(1, Math.round(sec))} giây`;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return s ? `${m} phút ${s} giây` : `${m} phút`;
}

/** 0:42 — dạng đồng hồ cho dòng thời gian */
export function clock(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function timeAgo(ts: number): string {
  const d = Date.now() / 1000 - ts;
  if (d < 60) return "vừa xong";
  if (d < 3600) return `${Math.floor(d / 60)} phút trước`;
  if (d < 86400) return `${Math.floor(d / 3600)} giờ trước`;
  return new Date(ts * 1000).toLocaleDateString("vi-VN");
}

/** Ước lượng thời lượng lời đọc: tiếng Việt khoảng 4 âm tiết mỗi giây */
export const speechSec = (t: string, speed = 1) => t.trim().split(/\s+/).filter(Boolean).length / (4 * speed);

export const STATUS: Record<Project["status"], { label: string; tone: "neutral" | "brand" | "ok" | "danger" | "warn" }> = {
  drafting: { label: "Claude đang làm", tone: "brand" },
  script: { label: "Chờ sửa lời", tone: "warn" },
  storyboard: { label: "Chờ duyệt", tone: "neutral" },
  rendering: { label: "Đang dựng", tone: "brand" },
  done: { label: "Hoàn tất", tone: "ok" },
  error: { label: "Có lỗi", tone: "danger" },
};
