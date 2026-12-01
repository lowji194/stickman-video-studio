#!/usr/bin/env node
/*
 * Khâu hoàn thiện video (intro, chuyển cảnh, outro, nhạc nền)
 * ==========================================================
 *   node finish.mjs job.json
 *
 * Cách làm (lai giữa HyperFrames và ffmpeg, để nhanh và nhẹ):
 *   1. Lấy ảnh tĩnh khung ĐẦU và khung CUỐI-TRƯỚC-KHI-MỜ của từng cảnh (ffmpeg).
 *   2. Dựng MỘT composition HTML ngắn gồm: intro, các ô chuyển cảnh (ảnh cảnh trước -> ảnh
 *      cảnh sau, mặc định "wipe": mép giấy mềm quét qua bằng CSS/GSAP), outro. HyperFrames render
 *      composition đó thành chuỗi PNG (chỉ vài giây video, mặc định 30 fps).
 *      Tuỳ chọn "shader:<tên>" dùng @hyperframes/shader-transitions (WebGL) — chỉ chạy khi có
 *      ffprobe thật, vì đường xuất mp4 của HyperFrames bắt buộc ffprobe để kiểm tra kết quả.
 *   3. ffmpeg cắt phần HTML thành từng đoạn và xen vào giữa các cảnh gốc (cảnh có chuyển cảnh
 *      phía sau được cắt bỏ 0,3 s mờ-về-giấy ở cuối, để không bị "mờ hai lần"), ghép, trộn
 *      nhạc nền (nén sidechain theo giọng đọc), chuẩn hoá loudness, mã hoá một lần.
 *   Các cảnh gốc KHÔNG đi qua trình duyệt => không mất chất lượng, không chậm.
 *
 * In ra stdout các dòng máy đọc được:
 *   PROGRESS 0.42        tiến độ tổng (0..1)
 *   STAGE <tên>          giai đoạn: probe | stills | compose | render | assemble
 *   LOG <dòng>           nhật ký (để gỡ lỗi)
 *   OUTPUT <đường dẫn>   xong
 *   ERROR <thông điệp>   lỗi (kèm mã thoát khác 0)
 *
 * job.json:
 * {
 *   "clips": [{"path": "...shot-01.mp4", "duration": 7.25}, ...],
 *   "title": "...", "header": "...",
 *   "options": {"intro": true, "outro": true, "transitions": true,
 *               "music": "/đường/dẫn/nhạc.mp3" | null, "outro_text": "..."},
 *   "output": ".../video.mp4",
 *   "ffmpeg": ".../ffmpeg(.exe)",            // bắt buộc (imageio-ffmpeg)
 *   "work_dir": "...",                        // tuỳ chọn, mặc định thư mục tạm
 *   "fonts_dir": ".../skill/assets/fonts",    // tuỳ chọn
 *   "browser": ".../chrome(.exe)",            // tuỳ chọn: trình duyệt Chromium có sẵn
 *   "ffprobe": ".../ffprobe(.exe)",          // tuỳ chọn: chỉ cần cho kiểu shader
 *   "paper": "#F7F3EB", "fps": 60, "html_fps": 30, "workers": 1,
 *   "transition_style": "wipe" | "fade" | "shader:cross-warp-morph", "transition_seconds": 0.3,
 *   "music_volume": 0.25, "loudness": -14, "keep_work": false,
 *   "sfx": {"pop": ".wav"}                  // tuỳ chọn (sfx.py)
 * }
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const NM = path.join(HERE, "node_modules");

// ---------------------------------------------------------------- tham số cố định
const INTRO_SECONDS = 1.6;     // tổng thời lượng intro (gồm cả chuyển cảnh vào cảnh 1)
const OUTRO_SECONDS = 1.9;     // outro sau khi chuyển cảnh xong
const FADE_OUT = 0.3;          // mỗi cảnh gốc mờ dần về giấy trong 0,3 s cuối (animate.py)
const HOLD_FRAMES = 2;         // khung "đệm" giữa hai lần chuyển cảnh trong composition (bị bỏ đi)
// Nhịp viết chữ / vẽ nét (giây) — timeline.js dựng hình theo đúng các mốc này, sfxEvents đặt tiếng theo
const INTRO_T = { headerDur: 0.3, writeFrom: 0.22, writeTo: 0.98, underlineDur: 0.2 };
const OUTRO_T = { writeDur: 0.6, arrowDur: 0.32 };

// ---------------------------------------------------------------- tiện ích in
const out = (s) => process.stdout.write(s + "\n");
const log = (s) => out("LOG " + String(s).replace(/\r?\n/g, " | "));
let lastP = -1;
function progress(p) {
  p = Math.max(0, Math.min(1, p));
  if (p <= lastP) return;               // chỉ tăng, không lùi
  if (p - lastP >= 0.005 || p === 1) {
    lastP = p;
    out("PROGRESS " + p.toFixed(3));
  }
}
class FriendlyError extends Error {}

// ---------------------------------------------------------------- chạy tiến trình con
const children = new Set();
function run(cmd, args, { env, onLine, cwd } = {}) {
  return new Promise((resolve, reject) => {
    const p = spawn(cmd, args, { env: env || process.env, cwd, windowsHide: true });
    children.add(p);
    let tail = "";
    let buf = "";
    const eat = (chunk) => {
      const s = chunk.toString("utf8");
      tail = (tail + s).slice(-6000);
      if (!onLine) return;
      buf += s;
      const parts = buf.split(/\r\n|\r|\n/);
      buf = parts.pop();
      for (const l of parts) if (l.trim()) onLine(l);
    };
    p.stdout.on("data", eat);
    p.stderr.on("data", eat);
    p.on("error", (e) => { children.delete(p); reject(e); });
    p.on("close", (code) => {
      children.delete(p);
      if (buf.trim() && onLine) onLine(buf);
      if (code === 0) resolve(tail);
      else reject(Object.assign(new Error(`${path.basename(cmd)} thoát với mã ${code}`), { tail }));
    });
  });
}
function killChildren() {
  for (const p of children) {
    try { p.kill("SIGKILL"); } catch { /* bỏ qua */ }
  }
}
for (const sig of ["SIGINT", "SIGTERM"]) {
  process.on(sig, () => { killChildren(); process.exit(130); });
}

// ---------------------------------------------------------------- ffmpeg
let FFMPEG = "ffmpeg";

async function probe(file) {
  // Đếm khung chính xác bằng cách sao chép luồng hình (rất nhanh, không giải mã).
  const tail = await run(FFMPEG, ["-hide_banner", "-nostdin", "-i", file, "-map", "0:v:0", "-c", "copy",
    "-f", "null", "-"]);
  const dur = /Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/.exec(tail);
  const fps = /,\s*(\d+(?:\.\d+)?)\s*fps/.exec(tail);
  const size = /,\s*(\d{2,5})x(\d{2,5})[\s,\[]/.exec(tail);
  const frames = [...tail.matchAll(/frame=\s*(\d+)/g)].pop();
  const hasAudio = /Stream #\d+:\d+.*Audio:/.test(tail);
  return {
    duration: dur ? (+dur[1]) * 3600 + (+dur[2]) * 60 + (+dur[3]) : null,
    fps: fps ? +fps[1] : null,
    width: size ? +size[1] : null,
    height: size ? +size[2] : null,
    frames: frames ? +frames[1] : null,
    hasAudio,
  };
}

async function still(file, frameIndex, fps, dst) {
  const args = ["-hide_banner", "-nostdin", "-y", "-loglevel", "error"];
  if (frameIndex > 0) args.push("-ss", (frameIndex / fps).toFixed(4));
  args.push("-i", file, "-frames:v", "1", dst);
  await run(FFMPEG, args);
}

// ---------------------------------------------------------------- dựng HTML
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Ngắt dòng tham lam theo số ký tự (Patrick Hand ~0,44 em mỗi ký tự). */
function wrap(text, maxChars) {
  const words = String(text || "").trim().split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = "";
  for (const w of words) {
    if (!cur) cur = w;
    else if ((cur + " " + w).length <= maxChars) cur += " " + w;
    else { lines.push(cur); cur = w; }
  }
  if (cur) lines.push(cur);
  return lines;
}

/** Ngắt dòng cân đối: giữ số dòng tối thiểu nhưng chia đều độ dài (tránh dòng cuối cụt một chữ). */
function wrapBalanced(text, maxChars) {
  const n = wrap(text, maxChars).length;
  const len = String(text || "").trim().length;
  for (let m = Math.max(1, Math.ceil(len / Math.max(1, n))); m < maxChars; m++) {
    const lines = wrap(text, m);
    if (lines.length <= n) return lines;
  }
  return wrap(text, maxChars);
}

function fitTitle(title, width) {
  for (const size of [100, 88, 76, 66]) {
    const lines = wrapBalanced(title, Math.floor((width - 160) / (size * 0.46)));
    if (lines.length <= 3) return { size, lines };
  }
  const size = 60;
  return { size, lines: wrapBalanced(title, Math.floor((width - 160) / (size * 0.46))) };
}

const PENCIL = `<span class="pencil"><svg viewBox="0 0 64 64"><g transform="translate(4 60) rotate(-52)">
<path d="M10 -5 L52 -5 L52 5 L10 5 Z" fill="#f2b632" stroke="#7a5a1c" stroke-width="1.2"/>
<path d="M10 -1.6 L52 -1.6" stroke="#d99a1e" stroke-width="1.4"/>
<path d="M0 0 L10 -5 L10 5 Z" fill="#ecd2a8" stroke="#7a5a1c" stroke-width="1.2" stroke-linejoin="round"/>
<path d="M0 0 L3.6 -1.8 L3.6 1.8 Z" fill="#3a3a3c"/>
<path d="M52 -5 L56 -5 L56 5 L52 5 Z" fill="#bdbdbd" stroke="#6f6f6f" stroke-width="1"/>
<path d="M56 -5 L61 -5 Q64 -5 64 -2 L64 2 Q64 5 61 5 L56 5 Z" fill="#ec9fa0" stroke="#9c5b5b" stroke-width="1"/>
</g></svg></span>`;

function linesHtml(lines) {
  return lines.map((l) => `<span class="line"><span class="ink">${esc(l)}</span>${PENCIL}</span>`).join("<br/>\n");
}
const headerHtml = (h) => (h ? `<div class="header"><span>${esc(h)}</span></div>` : "");

function introHtml(id, title, header) {
  const { size, lines } = fitTitle(title, 1080);
  return {
    size,
    html: `<div id="${id}" class="scene">
  ${headerHtml(header)}
  <div class="card title">
    <div>${linesHtml(lines)}</div>
    <svg class="underline draw" viewBox="0 0 560 40"><path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"
      stroke="#d6582c" stroke-width="7" d="M14 24 C 110 13, 200 30, 300 21 S 470 14, 548 22"/></svg>
  </div>
</div>`,
  };
}

function outroHtml(id, text, header) {
  const lines = wrapBalanced(text, 24);
  return `<div id="${id}" class="scene">
  ${headerHtml(header)}
  <div class="card cta">
    <div>${linesHtml(lines)}</div>
    <svg class="arrow draw" viewBox="0 0 220 230">
      <path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" stroke="#28282a" stroke-width="6"
        d="M34 8 C 14 70, 30 150, 150 200"/>
      <path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" stroke="#28282a" stroke-width="6"
        d="M124 175 L151 200 L116 210"/>
    </svg>
  </div>
</div>`;
}

const stillHtml = (id, first, last) => `<div id="${id}" class="scene">
  <img class="still first" src="${first}" alt=""/>${last ? `\n  <img class="still last" src="${last}" alt=""/>` : ""}
</div>`;

// ---------------------------------------------------------------- lập kế hoạch
/**
 * Trả về: composition (cảnh, chuyển cảnh, thời lượng) + chuỗi ghép cuối cùng gồm các mục
 *   {kind: "html", a, b}           khung [a, b) của mp4 HyperFrames
 *   {kind: "clip", k, end}         khung [0, end) của cảnh gốc k
 */
function plan(clips, opt, fps, D) {
  // fps ở đây là fps của composition HTML; cảnh gốc dùng fps riêng của nó (thường 60)
  const fadeFrames = (k) => Math.round(FADE_OUT * (clips[k].fps || 60));
  const N = clips.length;
  const seq = [];
  const scenesHtml = [];
  const cfg = { stills: [], scenes: [], transitions: [], windows: [] };
  const need = clips.map(() => ({ first: false, last: false }));
  const I = Math.round(INTRO_SECONDS * fps);
  const O = Math.round(OUTRO_SECONDS * fps);
  const ff = (f) => +(f / fps).toFixed(6);       // khung -> giây

  if (opt.transitions) {
    cfg.mode = "chain";
    let t = 0;
    if (opt.intro) {
      cfg.scenes.push("sc-intro");
      cfg.intro = { id: "sc-intro", start: 0, end: ff(I) };
      cfg.transitions.push({ time: ff(I - D), duration: ff(D) });
      seq.push({ kind: "html", a: 0, b: I });
      t = I;
    }
    for (let k = 0; k < N; k++) {
      const into = k > 0 || opt.intro;                  // có chuyển cảnh đi vào cảnh này
      const outOf = k < N - 1 || opt.outro;             // có chuyển cảnh đi ra khỏi cảnh này
      const id = "sc-" + (k + 1);
      cfg.scenes.push(id);
      need[k].first = into;
      need[k].last = outOf;
      const trimEnd = outOf ? clips[k].frames - fadeFrames(k) : clips[k].frames;
      seq.push({ kind: "clip", k, end: trimEnd });
      if (outOf) {
        const swap = t + HOLD_FRAMES / 2;
        cfg.stills.push({ id, swapAt: into ? ff(swap) : 0 });
        const T = t + HOLD_FRAMES;
        cfg.transitions.push({ time: ff(T), duration: ff(D) });
        const last = k === N - 1;
        seq.push({ kind: "html", a: T, b: T + D + (last ? O : 0) });
        t = T + D;
      }
      scenesHtml.push({ k, id });
    }
    if (opt.outro) {
      cfg.scenes.push("sc-outro");
      cfg.outro = { id: "sc-outro", start: ff(t - D), contentAt: ff(t - Math.round(0.12 * fps)) };
      t += O;
    }
    cfg.durationFrames = t;
  } else {
    cfg.mode = "plain";
    let t = 0;
    if (opt.intro) {
      cfg.intro = { id: "sc-intro", start: 0, end: ff(I), fadeOutAt: ff(I - Math.round(FADE_OUT * fps)) };
      cfg.windows.push({ id: "sc-intro", start: 0, end: ff(I) });
      seq.push({ kind: "html", a: 0, b: I });
      t = I;
    }
    for (let k = 0; k < N; k++) seq.push({ kind: "clip", k, end: clips[k].frames });
    if (opt.outro) {
      cfg.outro = { id: "sc-outro", start: ff(t), contentAt: ff(t + Math.round(0.15 * fps)) };
      cfg.windows.push({ id: "sc-outro", start: ff(t), end: ff(t + O) });
      seq.push({ kind: "html", a: t, b: t + O });
      t += O;
    }
    cfg.durationFrames = t;
  }
  return { seq, cfg, need, scenesHtml };
}

/**
 * Hiệu ứng âm thanh của phần HTML: [{name, at, dur, vol}], "at" tính bằng giây trên video ĐẦU RA.
 * Mốc trên composition được đổi sang video ghép (phần HTML bị cắt thành đoạn xen giữa các cảnh gốc).
 * dur = null: phát hết mẫu.
 */
function sfxEvents(cfg, seq, clips, hfps, fps) {
  const toOut = (sec) => {
    const f = sec * hfps;
    let acc = 0;
    for (const s of seq) {
      if (s.kind === "html") {
        if (f >= s.a - 1e-6 && f < s.b) return acc + (f - s.a) / hfps;
        acc += (s.b - s.a) / hfps;
      } else {
        acc += s.end / (clips[s.k].fps || fps);
      }
    }
    return null;
  };
  const ev = [];
  const add = (name, t, dur, vol) => {
    const at = toOut(t);
    if (at !== null) ev.push({ name, at, dur, vol });
  };
  // chỉ điểm xuyết: pop khi tiêu đề viết xong và khi mũi tên lời kết vẽ xong; chuyển cảnh không có tiếng
  // (lần nào cũng vút nghe lặp và mệt)
  if (cfg.intro) add("pop", cfg.intro.start + INTRO_T.writeTo, null, 1);
  if (cfg.outro) add("pop", cfg.outro.contentAt + OUTRO_T.writeDur + 0.05 + OUTRO_T.arrowDur + 0.12, null, 1);
  return ev;
}

// ---------------------------------------------------------------- HyperFrames
function which(name) {
  const exts = process.platform === "win32" ? [".exe", ""] : [""];
  for (const dir of (process.env.PATH || "").split(path.delimiter)) {
    if (!dir) continue;
    for (const e of exts) {
      const p = path.join(dir, name + e);
      try { if (fs.statSync(p).isFile()) return p; } catch { /* không có */ }
    }
  }
  return null;
}

/** Tìm ffprobe thật; không có thì dùng chính ffmpeg (đủ để qua bước kiểm tra "-version"). */
function findFfprobe(job) {
  if (job.ffprobe && fs.existsSync(job.ffprobe)) return { path: job.ffprobe, source: "job" };
  const exe = process.platform === "win32" ? "ffprobe.exe" : "ffprobe";
  const sibling = path.join(path.dirname(FFMPEG), exe);
  if (fs.existsSync(sibling)) return { path: sibling, source: "cạnh ffmpeg" };
  const onPath = which("ffprobe");
  if (onPath) return { path: onPath, source: "PATH" };
  return { path: FFMPEG, source: "thay thế bằng ffmpeg — composition không có media cần dò", fallback: true };
}

/** Chrome / Edge / Chromium cài sẵn (theo thứ tự ưu tiên), hoặc null. */
function findBrowser() {
  const env = process.env;
  const c = [];
  if (env.HYPERFRAMES_BROWSER_PATH) c.push(env.HYPERFRAMES_BROWSER_PATH);
  if (process.platform === "win32") {
    const roots = [env.ProgramW6432, env.PROGRAMFILES, env["PROGRAMFILES(X86)"], env.LOCALAPPDATA,
      "C:\\Program Files", "C:\\Program Files (x86)"].filter(Boolean);
    for (const r of roots) c.push(path.join(r, "Google", "Chrome", "Application", "chrome.exe"));
    for (const r of roots) c.push(path.join(r, "Microsoft", "Edge", "Application", "msedge.exe"));
    for (const r of roots) c.push(path.join(r, "Chromium", "Application", "chrome.exe"));
  } else if (process.platform === "darwin") {
    for (const app of ["Google Chrome.app/Contents/MacOS/Google Chrome",
      "Chromium.app/Contents/MacOS/Chromium",
      "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]) {
      c.push("/Applications/" + app, path.join(os.homedir(), "Applications", app));
    }
  } else {
    c.push("/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
      "/usr/bin/chromium-browser", "/snap/bin/chromium", "/usr/bin/microsoft-edge",
      "/usr/bin/microsoft-edge-stable");
    for (const n of ["google-chrome", "chromium", "chromium-browser"]) {
      const w = which(n);
      if (w) c.push(w);
    }
  }
  return c.find((p) => { try { return fs.statSync(p).isFile(); } catch { return false; } }) || null;
}

function hyperframesBin() {
  const p = path.join(NM, "hyperframes", "bin", "hyperframes.mjs");
  if (!fs.existsSync(p)) {
    throw new FriendlyError("Chưa cài thư viện HyperFrames (thiếu node_modules). Hãy chạy npm install trong app/finisher.");
  }
  return p;
}

/** Tìm mẫu tên tệp của chuỗi PNG HyperFrames xuất ra (vd. frame_000001.png). */
function frameSequence(dir) {
  let files;
  try { files = fs.readdirSync(dir).filter((f) => /\.png$/i.test(f)).sort(); } catch { return null; }
  if (!files.length) return null;
  const m = /^(.*?)(\d+)\.png$/i.exec(files[0]);
  if (!m) return null;
  const pad = m[2].length;
  return { pattern: path.join(dir, m[1] + "%0" + pad + "d.png"), start: +m[2], count: files.length };
}

async function renderComposition(workDir, outPath, asMp4, fps, job, onP) {
  const env = { ...process.env };
  env.HYPERFRAMES_FFMPEG_PATH = FFMPEG;
  env.PATH = path.dirname(FFMPEG) + path.delimiter + (env.PATH || "");
  env.HYPERFRAMES_NO_TELEMETRY = "1";
  env.HYPERFRAMES_NO_UPDATE_CHECK = "1";
  env.HYPERFRAMES_SKIP_SKILLS = "1";
  env.DO_NOT_TRACK = "1";
  env.NO_COLOR = "1";
  env.FORCE_COLOR = "0";
  // ffprobe: HyperFrames bắt buộc có trong bước kiểm tra môi trường, dù composition của ta
  // chỉ có ảnh PNG (không có video/âm thanh nào cần dò). imageio-ffmpeg không kèm ffprobe.
  const probeBin = findFfprobe(job);
  env.HYPERFRAMES_FFPROBE_PATH = probeBin.path;
  log(`ffprobe: ${probeBin.path} (${probeBin.source})`);
  // Trình duyệt: ưu tiên Chrome/Edge/Chromium có sẵn trên máy để KHÔNG phải tải
  // chrome-headless-shell (~270 MB). Không thấy thì để HyperFrames tự tải một lần.
  const browser = job.browser && fs.existsSync(job.browser) ? job.browser : findBrowser();
  if (browser) {
    env.HYPERFRAMES_BROWSER_PATH = browser;
    log("trình duyệt: " + browser);
  } else {
    log("không thấy Chrome/Edge/Chromium có sẵn — HyperFrames sẽ tự tải chrome-headless-shell");
  }
  // Cache khung trích xuất đặt trong thư mục làm việc (không rải rác ổ hệ thống).
  env.HYPERFRAMES_EXTRACT_CACHE_DIR = path.join(workDir, ".hf-cache");
  const args = [hyperframesBin(), "render", workDir, "-o", outPath,
    ...(asMp4 ? ["--format", "mp4", "--crf", "10"] : ["--format", "png-sequence"]),
    "--fps", String(fps), "--workers", String(job.workers || 1)];
  if (job.no_browser_gpu) args.push("--no-browser-gpu");
  log("hyperframes " + args.slice(1).join(" "));
  await run(process.execPath, args, {
    env,
    cwd: workDir,
    onLine: (l) => {
      // Tiến độ lấy từ dòng "Capturing frame 120/336" (chụp khung chiếm gần hết thời gian).
      const f = /Capturing frame\s+(\d+)\s*\/\s*(\d+)/i.exec(l);
      if (f) {
        if (+f[2] > 0) onP(Math.min(1, +f[1] / +f[2]));
        return;                       // không ghi hàng trăm dòng tiến độ vào nhật ký
      }
      if (/Render complete|Writing PNG sequence|Encoding video/i.test(l)) onP(1);
      log("[hf] " + l.replace(/\x1b\[[0-9;?]*[A-Za-z]/g, "").trim().slice(0, 300));
    },
  });
}

// ---------------------------------------------------------------- ghép cuối bằng ffmpeg
async function assemble({ seq, clips, htmlSeq, fps, hfps, music, musicVolume, loudness, sfx, output, onP }) {
  const args = ["-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats"];
  const inputs = [];
  let htmlIdx = -1;
  if (htmlSeq) {
    htmlIdx = inputs.length;
    inputs.push(htmlSeq.mp4 ? ["-i", htmlSeq.mp4]
      : ["-framerate", String(hfps), "-start_number", String(htmlSeq.start), "-i", htmlSeq.pattern]);
  }
  const clipIdx = clips.map((c) => { inputs.push(["-i", c.path]); return inputs.length - 1; });
  let musicIdx = -1;
  if (music) { musicIdx = inputs.length; inputs.push(["-stream_loop", "-1", "-i", music]); }
  const sfxIdx = sfx.map((e) => { inputs.push(["-i", e.file]); return inputs.length - 1; });
  for (const i of inputs) args.push(...i);

  const f = [];
  const htmlSegs = seq.filter((s) => s.kind === "html");
  if (htmlSegs.length) {
    f.push(`[${htmlIdx}:v]split=${htmlSegs.length}${htmlSegs.map((_, j) => `[hs${j}]`).join("")}`);
  }
  let j = 0;
  let total = 0;
  const pads = [];
  seq.forEach((s, n) => {
    // đoạn HTML tính theo fps của composition, cảnh gốc theo fps của nó; tất cả đưa về fps đầu ra
    const frames = s.kind === "html" ? s.b - s.a : s.end;
    const secsNum = frames / (s.kind === "html" ? hfps : (clips[s.k].fps || fps));
    const secs = secsNum.toFixed(6);
    total += secsNum;
    const norm = `setpts=PTS-STARTPTS,fps=${fps},format=yuv420p,setsar=1`;
    if (s.kind === "html") {
      f.push(`[hs${j++}]trim=start_frame=${s.a}:end_frame=${s.b},${norm}[v${n}]`);
      f.push(`anullsrc=r=48000:cl=stereo,atrim=duration=${secs},asetpts=PTS-STARTPTS[a${n}]`);
    } else {
      const ci = clipIdx[s.k];
      f.push(`[${ci}:v]trim=end_frame=${s.end},${norm}[v${n}]`);
      if (clips[s.k].hasAudio) {
        f.push(`[${ci}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,apad,` +
          `atrim=end=${secs},asetpts=PTS-STARTPTS[a${n}]`);
      } else {
        f.push(`anullsrc=r=48000:cl=stereo,atrim=duration=${secs},asetpts=PTS-STARTPTS[a${n}]`);
      }
    }
    pads.push(`[v${n}][a${n}]`);
  });
  f.push(`${pads.join("")}concat=n=${seq.length}:v=1:a=1[vout][acat]`);
  const lufs = `loudnorm=I=${loudness}:TP=-1.5:LRA=11,aresample=48000`;
  const mix = ["[acat]"];
  if (musicIdx >= 0) {
    const fadeOutAt = Math.max(0, total - 1.5).toFixed(3);
    f.push(`[${musicIdx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,` +
      `atrim=duration=${total.toFixed(6)},asetpts=PTS-STARTPTS,volume=${musicVolume},` +
      `afade=t=in:st=0:d=1.0,afade=t=out:st=${fadeOutAt}:d=1.5[mus]`);
    f.push(`[acat]asplit=2[voice][sc]`);
    // Nhạc tự hạ xuống khi có giọng đọc (ducking), nhả ra từ từ khi giọng nghỉ.
    f.push(`[mus][sc]sidechaincompress=threshold=0.02:ratio=12:attack=15:release=450:knee=4[duck]`);
    mix[0] = "[voice]";
    mix.push("[duck]");
  }
  if (sfx.length) {
    // trộn SAU bộ nén sidechain: chỉ giọng đọc làm nhạc hạ xuống, tiếng hiệu ứng thì không
    sfx.forEach((e, i) => {
      const cut = e.dur ? `atrim=duration=${e.dur.toFixed(3)},` +
        `afade=t=out:st=${Math.max(0, e.dur - 0.05).toFixed(3)}:d=0.05,` : "";
      f.push(`[${sfxIdx[i]}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,${cut}` +
        `volume=${e.vol},adelay=${Math.round(e.at * 1000)}:all=1[fx${i}]`);
    });
    f.push(`${sfx.map((_, i) => `[fx${i}]`).join("")}` +
      (sfx.length > 1 ? `amix=inputs=${sfx.length}:duration=longest:normalize=0[sfx]` : "anull[sfx]"));
    mix.push("[sfx]");
  }
  f.push(mix.length > 1
    ? `${mix.join("")}amix=inputs=${mix.length}:duration=first:normalize=0,${lufs}[aout]`
    : `[acat]${lufs}[aout]`);
  const graphPath = output + ".filter.txt";
  fs.writeFileSync(graphPath, f.join(";\n"), "utf8");
  args.push("-filter_complex_script", graphPath, "-map", "[vout]", "-map", "[aout]",
    "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", String(fps),
    "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
    "-t", total.toFixed(6), "-movflags", "+faststart", output);
  try {
    await run(FFMPEG, args, {
      onLine: (l) => {
        const m = /^out_time_(?:us|ms)=(\d+)/.exec(l);
        if (m) onP(Math.min(1, +m[1] / 1e6 / total));
      },
    });
  } finally {
    try { fs.unlinkSync(graphPath); } catch { /* bỏ qua */ }
  }
  return total;
}

// ---------------------------------------------------------------- chính
async function main() {
  const jobPath = process.argv[2];
  if (!jobPath) throw new FriendlyError("Thiếu tệp job.json (cách dùng: node finish.mjs job.json)");
  const job = JSON.parse(fs.readFileSync(jobPath, "utf8"));
  FFMPEG = job.ffmpeg || "ffmpeg";
  const opt = {
    intro: !!job.options?.intro,
    outro: !!job.options?.outro,
    transitions: !!job.options?.transitions,
    music: job.options?.music || null,
    outroText: (job.options?.outro_text || "").trim() || "Theo dõi để xem phần tiếp theo",
  };
  if (!Array.isArray(job.clips) || !job.clips.length) throw new FriendlyError("Không có cảnh nào để ghép.");
  if (!job.output) throw new FriendlyError("Thiếu đường dẫn video đầu ra.");
  if (opt.music && !fs.existsSync(opt.music)) throw new FriendlyError("Không tìm thấy tệp nhạc nền: " + opt.music);
  const output = path.resolve(job.output);
  fs.mkdirSync(path.dirname(output), { recursive: true });
  const workDir = path.resolve(job.work_dir || fs.mkdtempSync(path.join(os.tmpdir(), "finish-")));
  fs.mkdirSync(workDir, { recursive: true });

  const t0 = Date.now();
  // Trọng số tiến độ từng giai đoạn
  const W = { probe: 0.04, stills: 0.04, render: 0.42, assemble: 0.5 };
  let base = 0;

  out("STAGE probe");
  const clips = [];
  for (let i = 0; i < job.clips.length; i++) {
    const c = job.clips[i];
    const p = path.resolve(typeof c === "string" ? c : c.path);
    if (!fs.existsSync(p)) throw new FriendlyError(`Không tìm thấy cảnh ${i + 1}: ${p}`);
    const info = await probe(p);
    if (!info.frames) throw new FriendlyError(`Không đọc được cảnh ${i + 1} (${path.basename(p)}).`);
    clips.push({ path: p, ...info });
    progress(base + W.probe * (i + 1) / job.clips.length);
  }
  base += W.probe;
  const fps = job.fps || Math.round(clips[0].fps || 60);
  // fps của phần HTML (intro/chuyển cảnh/outro). 30 => render nhanh gấp đôi, ffmpeg nhân khung lên fps
  // đầu ra; nét bút chì / lau trang ở 30 fps vẫn mượt với phong cách vẽ tay. Đặt 60 cho mượt tối đa.
  const hfps = Math.max(1, Math.min(fps, Math.round(job.html_fps || 30)));
  const width = job.width || clips[0].width || 1080;
  const height = job.height || clips[0].height || 1920;
  const D = Math.max(2, Math.round((job.transition_seconds || 0.3) * hfps));
  // Chuyển cảnh chỉ có nghĩa khi có ít nhất một ranh giới
  if (opt.transitions && clips.length < 2 && !opt.intro && !opt.outro) opt.transitions = false;
  // Kiểu chuyển cảnh: "wipe" (mặc định, CSS/GSAP), "fade", hoặc "shader:<tên>" (WebGL, cần ffprobe thật)
  let style = String(job.transition_style || "wipe");
  let shaderName = "cross-warp-morph";
  if (style.startsWith("shader")) {
    shaderName = style.split(":")[1] || shaderName;
    style = "shader";
    if (findFfprobe(job).fallback) {
      log("kiểu shader cần ffprobe thật nhưng không có — dùng kiểu wipe");
      style = "wipe";
    }
  } else if (style !== "fade") {
    style = "wipe";
  }
  const { seq, cfg, need, scenesHtml } = plan(clips, opt, hfps, D);
  const lib = job.sfx || {};
  const sfx = sfxEvents(cfg, seq, clips, hfps, fps)
    .filter((e) => lib[e.name] && fs.existsSync(lib[e.name]))
    .map((e) => ({ ...e, file: lib[e.name] }));
  log(`${clips.length} cảnh, ${fps} fps, ${width}x${height}; intro=${opt.intro} outro=${opt.outro} ` +
    `chuyển cảnh=${opt.transitions} nhạc=${!!opt.music} hiệu ứng âm thanh=${sfx.length}`);

  let htmlSeq = null;
  if (cfg.durationFrames > 0 && seq.some((s) => s.kind === "html")) {
    // ---- ảnh tĩnh
    out("STAGE stills");
    const stillsDir = path.join(workDir, "stills");
    fs.mkdirSync(stillsDir, { recursive: true });
    const todo = [];
    need.forEach((n, k) => {
      if (n.first) todo.push([k, 0, `${k + 1}-first.png`]);
      if (n.last) todo.push([k, clips[k].frames - Math.round(FADE_OUT * (clips[k].fps || fps)), `${k + 1}-last.png`]);
    });
    for (let i = 0; i < todo.length; i++) {
      const [k, fi, name] = todo[i];
      await still(clips[k].path, Math.max(0, fi), clips[k].fps || fps, path.join(stillsDir, name));
      progress(base + W.stills * (i + 1) / todo.length);
    }
    base += W.stills;

    // ---- composition
    out("STAGE compose");
    const assets = path.join(workDir, "assets");
    fs.mkdirSync(assets, { recursive: true });
    fs.copyFileSync(path.join(NM, "gsap", "dist", "gsap.min.js"), path.join(assets, "gsap.min.js"));
    fs.copyFileSync(path.join(NM, "@hyperframes", "shader-transitions", "dist", "index.global.js"),
      path.join(assets, "shader-transitions.js"));
    const fontsDir = job.fonts_dir || path.resolve(HERE, "..", "..", "skill", "assets", "fonts");
    for (const ff of ["BeVietnamPro-Regular.ttf", "BeVietnamPro-SemiBold.ttf", "PatrickHand-Regular.ttf"]) {
      const src = path.join(fontsDir, ff);
      if (fs.existsSync(src)) fs.copyFileSync(src, path.join(assets, ff));
      else log("thiếu font " + src);
    }
    const parts = [];
    let titleSize = 96;
    if (cfg.intro) {
      const r = introHtml("sc-intro", job.title || "", job.header || "");
      titleSize = r.size;
      parts.push(r.html);
    }
    if (cfg.mode === "chain") {
      for (const { k, id } of scenesHtml) {
        parts.push(stillHtml(id, need[k].first ? `stills/${k + 1}-first.png` : `stills/${k + 1}-last.png`,
          need[k].first && need[k].last ? `stills/${k + 1}-last.png` : null));
      }
    }
    if (cfg.outro) parts.push(outroHtml("sc-outro", opt.outroText, job.header || ""));
    if (cfg.mode === "chain" && style === "wipe") parts.push(`<div id="wipe-edge"></div>`);
    const duration = cfg.durationFrames / hfps;
    const conf = {
      mode: cfg.mode,
      style,
      width,
      duration,
      paper: job.paper || "#F7F3EB",
      accent: job.accent || "#D6582C",
      intro: cfg.intro ? { ...cfg.intro, ...INTRO_T } : null,
      outro: cfg.outro ? { ...cfg.outro, ...OUTRO_T } : null,
      stills: cfg.stills,
      scenes: cfg.scenes,
      transitions: cfg.transitions.map((t) => ({ ...t, ...(style === "shader" ? { shader: shaderName } : {}),
        ease: "sine.inOut" })),
      windows: cfg.windows,
    };
    let html = fs.readFileSync(path.join(HERE, "template", "index.html"), "utf8");
    const rep = {
      W: width, H: height, FPS: hfps, DURATION: duration.toFixed(6), PAPER: conf.paper,
      TITLE_SIZE: titleSize, SCENES: parts.join("\n"),
      // cùng bố cục với cảnh (vùng an toàn TikTok / Reels): xem skill/scripts/safe_area.py
      HEADER_Y: job.layout?.header_y ?? 78, CARD_L: job.layout?.card_l ?? 80, CARD_R: job.layout?.card_r ?? 80,
      // chỉ nạp thư viện shader khi dùng (HyperFrames thấy shader sẽ tự giảm số worker)
      EXTRA_HEAD: style === "shader" && cfg.mode === "chain"
        ? '    <script src="assets/shader-transitions.js"></script>' : "",
      EXTRA_TAIL: style === "shader" && cfg.mode === "chain"
        ? "    <script>\n" + fs.readFileSync(path.join(HERE, "template", "shader-init.js"), "utf8") + "\n    </script>"
        : "",
      CONFIG: JSON.stringify(conf).replace(/</g, "\\u003c"),
      // nhúng thẳng (không dùng src=) để HyperFrames lint thấy window.__timelines
      TIMELINE_JS: fs.readFileSync(path.join(HERE, "template", "timeline.js"), "utf8"),
    };
    html = html.replace(/\{\{(\w+)\}\}/g, (m, k) => (k in rep ? String(rep[k]) : m));
    fs.writeFileSync(path.join(workDir, "index.html"), html, "utf8");

    // ---- render
    out("STAGE render");
    // wipe/fade: xuất chuỗi PNG (không nén lại lần hai, không cần ffprobe).
    // shader: bắt buộc xuất mp4 (chỉ đường mp4 mới trộn shader) => cần ffprobe thật.
    const asMp4 = style === "shader" && cfg.mode === "chain";
    const framesDir = path.join(workDir, asMp4 ? "finish-html.mp4" : "frames");
    fs.rmSync(framesDir, { recursive: true, force: true });
    const tr = Date.now();
    try {
      await renderComposition(workDir, framesDir, asMp4, hfps, job, (p) => progress(base + W.render * p));
    } catch (e) {
      log((e.tail || "").slice(-3000));
      throw new FriendlyError("HyperFrames không render được phần intro/chuyển cảnh/outro. " +
        hintFromTail(e.tail || String(e)));
    }
    log(`HyperFrames render ${duration.toFixed(2)} s composition trong ${((Date.now() - tr) / 1000).toFixed(1)} s`);
    htmlSeq = asMp4 ? (fs.existsSync(framesDir) ? { mp4: framesDir } : null) : frameSequence(framesDir);
    if (!htmlSeq) throw new FriendlyError("HyperFrames chạy xong nhưng không thấy khung hình kết quả.");
  } else {
    base += W.stills;
  }
  base = W.probe + W.stills + W.render;

  // ---- ghép
  out("STAGE assemble");
  const ta = Date.now();
  const tmpOut = output.replace(/\.mp4$/i, "") + ".part.mp4";
  let total;
  try {
    total = await assemble({
      seq, clips, htmlSeq, fps, hfps, music: opt.music, musicVolume: job.music_volume ?? 0.25,
      loudness: job.loudness ?? -14, sfx, output: tmpOut,
      onP: (p) => progress(base + W.assemble * p),
    });
  } catch (e) {
    log((e.tail || "").slice(-3000));
    throw new FriendlyError("ffmpeg ghép video thất bại: " + (e.tail || String(e)).trim().split(/\r?\n/).slice(-3).join(" "));
  }
  fs.renameSync(tmpOut, output);
  log(`ghép ${total.toFixed(2)} s trong ${((Date.now() - ta) / 1000).toFixed(1)} s; tổng ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  if (!job.keep_work && !job.work_dir) fs.rmSync(workDir, { recursive: true, force: true });
  else if (!job.keep_work) {
    for (const n of ["stills", "assets", ".hf-cache", "renders", "frames", "index.html"]) {
      try { fs.rmSync(path.join(workDir, n), { recursive: true, force: true }); } catch { /* bỏ qua */ }
    }
  }
  progress(1);
  out("OUTPUT " + output);
}

function hintFromTail(tail) {
  const t = String(tail);
  if (/Failed to launch the browser|Could not find (Chrome|browser|expected browser)|Browser not found|chrome-headless-shell.*(download|install) failed/i.test(t)) {
    return "Không tìm thấy trình duyệt Chrome/Chromium để render. Hãy cài Google Chrome (hoặc Chromium) rồi thử lại.";
  }
  if (/ffmpeg/i.test(t) && /not found|ENOENT/i.test(t)) return "Không tìm thấy ffmpeg.";
  if (/ENOSPC|no space/i.test(t)) return "Ổ đĩa đã đầy.";
  const lines = t.replace(/\x1b\[[0-9;]*m/g, "").trim().split(/\r?\n/).filter((l) => l.trim());
  return "Chi tiết: " + lines.slice(-3).join(" ").slice(0, 400);
}

main().catch((e) => {
  killChildren();
  const msg = e instanceof FriendlyError ? e.message : "Lỗi không mong đợi khi hoàn thiện video: " + (e && e.message || e);
  if (!(e instanceof FriendlyError) && e && e.stack) log(e.stack);
  out("ERROR " + msg.replace(/\r?\n/g, " "));
  process.exit(1);
});
