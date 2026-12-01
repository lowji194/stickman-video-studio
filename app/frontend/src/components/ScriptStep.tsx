import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ArrowRight, Plus, RotateCcw, Sparkles, X } from "lucide-react";
import { formatDuration, Project, scriptApi, speechSec } from "@/api";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/fields";
import { JobCard, jobInfo } from "@/components/Working";
import { cn } from "@/lib/utils";

/** Câu dài hơn mức này đọc lên dễ hụt hơi, phụ đề cũng phải chia nhiều cụm. */
const LONG_WORDS = 22;

type ScriptProject = Pick<Project, "id" | "status" | "stage" | "error" | "script" | "title" | "job" | "job_indices" | "busy_since"> & {
  storyboard: unknown;
  settings: { tts: { speed: number } };
};

/**
 * Bước 1 của mọi loại video: chỉ có LỜI. Claude viết (rẻ, nhanh), người dùng sửa từng câu như sửa văn bản thường
 * (Enter tách câu, Backspace đầu dòng gộp câu, dán nhiều dòng tự tách), hoặc nhờ Claude viết lại theo góp ý; ổn rồi
 * mới bấm "Tạo hình" để Claude thiết kế hình cho đúng lời đã chốt.
 */
export function ScriptStep<P extends ScriptProject>({
  project: p,
  onProject,
  unit = "câu",
}: {
  project: P;
  onProject: (p: P) => void;
  /** "cảnh" (vẽ tay) hay "câu" (loại video mỗi câu một cảnh) */
  unit?: string;
}) {
  const [title, setTitle] = useState("");
  const [lines, setLines] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);   // nút nào đang chờ máy chủ trả lời
  const [feedback, setFeedback] = useState("");
  const [note, setNote] = useState("");
  const rows = useRef<(HTMLTextAreaElement | null)[]>([]);
  const focusAt = useRef<{ i: number; pos: number } | null>(null);

  useEffect(() => {
    if (p.script && !dirty) {
      setTitle(p.script.title);
      setLines(p.script.lines.length ? p.script.lines : [""]);
    }
  }, [p.script, dirty]);

  useEffect(() => {
    const f = focusAt.current;
    if (!f) return;
    focusAt.current = null;
    const el = rows.current[f.i];
    if (el) {
      el.focus();
      el.setSelectionRange(f.pos, f.pos);
    }
  });

  const working = p.status === "drafting";
  const locked = working || !!busy;
  const info = jobInfo(p, unit);
  const set = (next: string[], focus?: { i: number; pos: number }) => {
    setLines(next.length ? next : [""]);
    setDirty(true);
    if (focus) focusAt.current = focus;
  };

  const run = async (fn: () => Promise<P>, ok?: string, key = "run") => {
    setBusy(key);
    try {
      const np = await fn();
      onProject(np);
      if (ok) toast.success(ok);
      return np;
    } catch (e) {
      toast.error((e as Error).message);
      return null;
    } finally {
      setBusy(null);
    }
  };
  const clean = () => lines.map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  const save = async (ok?: string) => {
    const np = await run(() => scriptApi.save<P>(p.id, { title, lines: clean() }), ok, "save");
    if (np) setDirty(false);
    return !!np;
  };
  const design = async () => {
    if (!clean().length) return toast.error("Kịch bản cần ít nhất một câu");
    if (dirty && !(await save())) return;
    await run(() => scriptApi.design<P>(p.id, { note: note.trim(), indices: [] }), undefined, "design");
  };
  const rewrite = async () => {
    if (dirty && !(await save())) return;
    const np = await run(() => scriptApi.rewrite<P>(p.id, feedback.trim()), undefined, "rewrite");
    if (np) setFeedback("");
  };

  // ---------------------------------------------------------------- chưa có lời
  if (!p.script) {
    return (
      <div className="grid flex-1 place-items-center p-8">
        <div className="flex max-w-md flex-col items-center gap-3 text-center">
          {working ? (
            <JobCard title={info.title} stage={p.stage} since={p.busy_since} expect={info.expect} note={info.note} />
          ) : (
            <>
              <p className="font-medium">Chưa viết được lời</p>
              {p.error && <p className="text-sm text-fg-2">{p.error}</p>}
              <Button variant="primary" size="sm" onClick={() => run(() => scriptApi.rewrite<P>(p.id, ""), undefined, "rewrite")} loading={busy === "rewrite"}>
                <RotateCcw /> Viết lại
              </Button>
            </>
          )}
        </div>
      </div>
    );
  }

  // ---------------------------------------------------------------- sửa lời
  const total = lines.reduce((a, l) => a + speechSec(l, p.settings.tts.speed || 1), 0);
  const long = lines.filter((l) => l.trim().split(/\s+/).length > LONG_WORDS).length;
  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      {/* Claude đang viết lại lời / đang tạo hình: phủ cả bước, lời bên dưới khoá lại tới khi xong */}
      {working && (
        <div className="absolute inset-0 z-20 grid place-items-center bg-bg/75 p-4 backdrop-blur-[2px] animate-fade-in">
          <JobCard title={info.title} stage={p.stage} since={p.busy_since} expect={info.expect} note={info.note} />
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-[760px] flex-col gap-5 px-6 py-8">
          <header className="flex flex-col gap-1">
            <h2 className="text-lg font-semibold">Lời kể</h2>
            <p className="text-sm text-fg-2">
              Sửa lời trước khi tạo hình — mỗi dòng là một {unit}. Enter để tách {unit}, Backspace ở đầu dòng để gộp với {unit} trên.
            </p>
          </header>

          {!working && p.error && (
            <div className="rounded border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{p.error}</div>
          )}

          <Input
            value={title}
            onChange={(e) => {
              setTitle(e.target.value);
              setDirty(true);
            }}
            disabled={locked}
            aria-label="Tên video"
            className="h-10 text-md font-semibold"
          />

          {p.script.plan ? (
            <details className="rounded border border-line bg-panel px-3 py-2 text-sm text-fg-2">
              <summary className="cursor-pointer select-none text-fg">Dàn ý Claude dùng</summary>
              <p className="mt-2 whitespace-pre-line">{p.script.plan}</p>
            </details>
          ) : null}

          <ol className="flex flex-col rounded-lg border border-line bg-panel">
            {lines.map((line, i) => {
              const words = line.trim() ? line.trim().split(/\s+/).length : 0;
              return (
                <li key={i} className="group flex items-start gap-3 border-b border-line px-3 py-2 last:border-b-0 focus-within:bg-hover/50">
                  <span className="w-6 shrink-0 pt-1.5 text-right text-xs text-fg-3 tabular">{i + 1}</span>
                  <textarea
                    ref={(el) => {
                      rows.current[i] = el;
                    }}
                    value={line}
                    rows={1}
                    disabled={locked}
                    aria-label={`${unit} ${i + 1}`}
                    style={{ fieldSizing: "content" } as React.CSSProperties}
                    className="min-h-8 flex-1 resize-none bg-transparent py-1 text-md leading-relaxed outline-none disabled:opacity-60"
                    onChange={(e) => set(lines.map((l, k) => (k === i ? e.target.value.replace(/\n/g, " ") : l)))}
                    onPaste={(e) => {
                      const text = e.clipboardData.getData("text");
                      if (!text.includes("\n")) return;
                      e.preventDefault();
                      const el = e.currentTarget;
                      const before = line.slice(0, el.selectionStart);
                      const after = line.slice(el.selectionEnd);
                      const parts = text.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
                      if (!parts.length) return;
                      parts[0] = before + parts[0];
                      const lastLen = parts[parts.length - 1].length;
                      parts[parts.length - 1] += after;
                      set([...lines.slice(0, i), ...parts, ...lines.slice(i + 1)], { i: i + parts.length - 1, pos: lastLen });
                    }}
                    onKeyDown={(e) => {
                      const el = e.currentTarget;
                      if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                        e.preventDefault();
                        const a = line.slice(0, el.selectionStart).trimEnd();
                        const b = line.slice(el.selectionEnd).trimStart();
                        set([...lines.slice(0, i), a, b, ...lines.slice(i + 1)], { i: i + 1, pos: 0 });
                      } else if (e.key === "Backspace" && el.selectionStart === 0 && el.selectionEnd === 0 && i > 0) {
                        e.preventDefault();
                        const prev = lines[i - 1];
                        const joined = prev.trimEnd() + (prev.trim() && line.trim() ? " " : "") + line.trimStart();
                        set([...lines.slice(0, i - 1), joined, ...lines.slice(i + 1)], { i: i - 1, pos: prev.trimEnd().length + (prev.trim() && line.trim() ? 1 : 0) });
                      } else if (e.key === "ArrowUp" && el.selectionStart === 0 && i > 0) {
                        e.preventDefault();
                        focusAt.current = { i: i - 1, pos: lines[i - 1].length };
                        setLines([...lines]);
                      } else if (e.key === "ArrowDown" && el.selectionStart === line.length && i < lines.length - 1) {
                        e.preventDefault();
                        focusAt.current = { i: i + 1, pos: 0 };
                        setLines([...lines]);
                      }
                    }}
                  />
                  <span className={cn("shrink-0 pt-1.5 text-2xs tabular", words > LONG_WORDS ? "text-warn" : "text-fg-3")} title={`${words} tiếng`}>
                    {speechSec(line, p.settings.tts.speed || 1).toFixed(1)}s
                  </span>
                  <button
                    type="button"
                    disabled={locked || lines.length <= 1}
                    onClick={() => set(lines.filter((_, k) => k !== i))}
                    aria-label={`Xoá ${unit} ${i + 1}`}
                    className="mt-1 rounded p-0.5 text-fg-3 opacity-0 transition-opacity hover:text-danger focus-visible:opacity-100 group-hover:opacity-100 disabled:hidden"
                  >
                    <X className="size-4" />
                  </button>
                </li>
              );
            })}
          </ol>
          <div className="-mt-2 flex items-center justify-between gap-3 text-xs text-fg-3">
            <Button variant="ghost" size="sm" disabled={locked} onClick={() => set([...lines, ""], { i: lines.length, pos: 0 })}>
              <Plus /> Thêm {unit}
            </Button>
            <span className="tabular">
              {lines.filter((l) => l.trim()).length} {unit} · khoảng {formatDuration(total)}
              {long ? <span className="text-warn"> · {long} {unit} dài quá {LONG_WORDS} tiếng</span> : null}
            </span>
          </div>

          <section className="flex flex-col gap-2 rounded-lg border border-line bg-panel p-4">
            <p className="text-sm font-medium">Nhờ Claude viết lại lời</p>
            <p className="text-xs text-fg-3">Chỉ viết lại chữ, chưa đụng tới hình nên rẻ và nhanh. Câu đã sửa tay được giữ nếu góp ý không nói khác.</p>
            <Textarea
              rows={2}
              value={feedback}
              disabled={locked}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="Ví dụ: mở đầu gây tò mò hơn, bớt số liệu, thêm một ví dụ đời thường, kết bằng câu hỏi."
            />
            <div className="flex justify-end">
              <Button variant="secondary" size="sm" onClick={rewrite} disabled={locked || !feedback.trim()} loading={busy === "rewrite"}>
                <Sparkles /> Viết lại lời
              </Button>
            </div>
          </section>
        </div>
      </div>

      <footer className="shrink-0 border-t border-line bg-bg px-6 py-3">
        <div className="mx-auto flex max-w-[760px] items-center gap-3">
          <Input
            value={note}
            disabled={locked}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Gợi ý cho phần hình (tuỳ chọn): nhiều số liệu, ít chữ trên hình…"
            aria-label="Gợi ý cho phần hình"
            className="flex-1"
          />
          {p.storyboard ? (
            <Button variant="ghost" size="sm" disabled={locked} loading={busy === "keep"} onClick={() => run(() => scriptApi.keep<P>(p.id), "Đã quay lại hình cũ", "keep")}>
              Giữ hình cũ
            </Button>
          ) : null}
          {dirty && (
            <Button variant="secondary" size="sm" disabled={locked} loading={busy === "save"} onClick={() => save("Đã lưu lời")}>
              Lưu
            </Button>
          )}
          <Button variant="primary" size="sm" disabled={locked} loading={busy === "design"} onClick={design}>
            {p.storyboard ? "Tạo lại hình" : "Tạo hình"} <ArrowRight />
          </Button>
        </div>
      </footer>
    </div>
  );
}
