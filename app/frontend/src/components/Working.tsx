import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Loader2, Square } from "lucide-react";
import type { Project, RenderState } from "@/api";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Trạng thái "đang chờ" dùng chung cho mọi loại video. Mỗi lần chờ người dùng thấy rõ: VIỆC GÌ đang chạy, đang ở BƯỚC
 * nào (p.stage do máy chủ báo), ĐÃ CHỜ bao lâu (p.busy_since), thường mất bao lâu / còn bao lâu, và phần nào đang bị
 * khoá. Không để một vạch mảnh hay một dòng chữ nhỏ trên thanh trên là tín hiệu duy nhất.
 */

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("size-4 shrink-0 animate-spin", className)} aria-hidden />;
}

/** Số giây từ `since` (epoch giây, máy chủ ghi) — không có thì tính từ lúc thành phần hiện ra. Cập nhật mỗi giây. */
export function useElapsed(active: boolean, since?: number | null) {
  const start = useRef<number>(since ? since * 1000 : Date.now());
  useEffect(() => {
    if (since) start.current = since * 1000;
    else if (active) start.current = Date.now();
  }, [active, since]);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [active]);
  return active ? Math.max(0, Math.round((now - start.current) / 1000)) : 0;
}

/** Phần dự án mà các thành phần "đang chờ" cần (mọi loại video đều có). */
export type JobProject = Pick<Project, "status" | "stage" | "error" | "job" | "job_indices" | "busy_since" | "script"> & {
  storyboard: unknown;
};

export const clock = (sec: number) => {
  const s = Math.max(0, Math.round(sec));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
};

/** Mô tả việc Claude đang làm theo p.job. unit: "cảnh" (vẽ tay) hoặc "câu" (loại video mỗi câu một cảnh). */
export function jobInfo(p: Pick<JobProject, "job" | "job_indices" | "storyboard" | "script">, unit = "câu") {
  const n = p.job_indices?.length ?? 0;
  switch (p.job) {
    case "write":
      return p.script
        ? { title: "Claude đang viết lại lời", expect: "thường dưới 1 phút", note: "Chỉ đổi chữ, chưa đụng tới hình." }
        : { title: "Claude đang viết lời", expect: "thường khoảng 1 phút", note: "Bước này chỉ viết lời. Sửa lời xong mới tạo hình." };
    case "design":
      return {
        title: p.storyboard ? "Claude đang thiết kế lại hình" : "Claude đang thiết kế hình",
        expect: "thường 1–3 phút",
        note: p.storyboard ? "Hình cũ vẫn giữ nguyên tới khi xong." : "Xong là có ảnh phác từng " + unit + " để duyệt.",
      };
    case "edit":
      return {
        title: n === 1 ? `Claude đang sửa hình ${unit} ${(p.job_indices?.[0] ?? 0) + 1}` : `Claude đang sửa hình ${n} ${unit}`,
        expect: n <= 1 ? "thường 30–60 giây" : `khoảng ${Math.ceil((n * 45) / 60)} phút`,
        note: `Các ${unit} khác giữ nguyên.`,
      };
    default:
      return { title: "Claude đang làm", expect: "thường 1–3 phút", note: "" };
  }
}

/** Thanh tiến độ: có số thì đầy theo số, không có thì vệt chạy qua lại. */
function Bar({ value }: { value?: number | null }) {
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-line" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={value ?? undefined}>
      {value === null || value === undefined ? (
        <div className="h-full w-1/3 animate-shimmer rounded-full bg-brand" />
      ) : (
        <div className="h-full rounded-full bg-brand transition-[width] duration-500" style={{ width: `${Math.max(2, Math.min(100, value))}%` }} />
      )}
    </div>
  );
}

/** Thẻ "đang làm": tên việc, bước hiện tại, thanh tiến độ, đã chờ / còn bao lâu, ghi chú, nút dừng (nếu có). */
export function JobCard({
  title,
  stage,
  since,
  expect,
  progress,
  eta,
  steps,
  note,
  onCancel,
  className,
}: {
  title: string;
  stage?: string | null;
  since?: number | null;
  expect?: string;
  progress?: number | null;
  eta?: number | null;
  steps?: { label: string; state: "done" | "now" | "todo"; detail?: string }[];
  note?: string;
  onCancel?: () => void;
  className?: string;
}) {
  const elapsed = useElapsed(true, since);
  return (
    <div role="status" aria-live="polite" className={cn("flex w-full max-w-[380px] flex-col gap-3 rounded-lg border border-line-strong bg-panel p-5 shadow-pop", className)}>
      <div className="flex items-start gap-3">
        <Spinner className="mt-0.5 size-5 text-brand" />
        <div className="flex min-w-0 flex-col gap-0.5">
          <p className="font-semibold">{title}</p>
          {stage && stage.replace(/[.…]+$/, "").trim() !== title ? <p className="text-sm text-fg-2">{stage}</p> : null}
        </div>
      </div>
      {steps ? (
        <ol className="flex flex-col gap-1.5 text-sm">
          {steps.map((s) => (
            <li key={s.label} className={cn("flex items-center gap-2", s.state === "todo" ? "text-fg-3" : s.state === "now" ? "text-fg" : "text-fg-2")}>
              <span
                className={cn(
                  "grid size-4 shrink-0 place-items-center rounded-full border",
                  s.state === "done" ? "border-ok bg-ok/20" : s.state === "now" ? "border-brand" : "border-line-strong",
                )}
                aria-hidden
              >
                {s.state === "done" ? <span className="size-1.5 rounded-full bg-ok" /> : s.state === "now" ? <span className="size-1.5 animate-pulse rounded-full bg-brand" /> : null}
              </span>
              <span className="flex-1">{s.label}</span>
              {s.detail ? <span className="text-xs tabular text-fg-3">{s.detail}</span> : null}
            </li>
          ))}
        </ol>
      ) : null}
      <Bar value={progress} />
      <div className="flex items-center justify-between gap-3 text-xs text-fg-3 tabular">
        <span>Đã chờ {clock(elapsed)}</span>
        <span>{eta ? `còn khoảng ${clock(eta)}` : expect}</span>
      </div>
      {note ? <p className="text-xs text-fg-3">{note}</p> : null}
      {onCancel ? (
        <Button variant="danger" size="sm" className="self-start" onClick={onCancel}>
          <Square className="fill-current" /> Dừng
        </Button>
      ) : null}
    </div>
  );
}

/**
 * Lớp phủ khi Claude đang làm trên hình đã có (thiết kế lại cả video, sửa hình vài câu): phần dưới mờ đi và không bấm
 * được (inert), thẻ "đang làm" ở giữa. Đặt trong một khối `relative`.
 */
export function BusyOverlay({ project: p, unit }: { project: JobProject; unit?: string }) {
  const info = jobInfo(p, unit);
  return (
    <div className="absolute inset-0 z-20 grid place-items-center bg-bg/75 p-4 backdrop-blur-[2px] animate-fade-in">
      <JobCard title={info.title} stage={p.stage} since={p.busy_since} expect={info.expect} note={info.note} />
    </div>
  );
}

/** Thẻ tiến độ dựng video (đọc lời → chuẩn bị → dựng hình → ghép), dùng cho loại video mỗi câu một cảnh. */
export function RenderCard({
  render,
  since,
  unit,
  onCancel,
}: {
  render: RenderState | null;
  since?: number | null;
  unit: string;
  onCancel: () => void;
}) {
  const st = (render?.state ?? "running") as string;
  const shots = render?.shots ?? [];
  const done = shots.filter((s) => s.status === "done").length;
  const order = ["voice", "bundling", "running", "joining"];
  const at = Math.max(0, order.indexOf(st === "queued" ? "running" : st));
  const step = (i: number): "done" | "now" | "todo" => (i < at ? "done" : i === at ? "now" : "todo");
  const pct = Math.round((render?.progress ?? 0) * 100);
  return (
    <JobCard
      title="Đang dựng video"
      since={since}
      progress={st === "running" ? pct : null}
      eta={st === "running" ? render?.eta : null}
      expect="vài phút, tuỳ độ dài"
      steps={[
        { label: "Đọc lời từng " + unit, state: step(0) },
        { label: "Chuẩn bị bộ dựng", state: step(1) },
        { label: "Dựng hình", state: step(2), detail: shots.length ? `${done}/${shots.length} phần` : undefined },
        { label: "Ghép video + âm thanh", state: step(3) },
      ]}
      note="Phần nào không đổi so với lần dựng trước sẽ được dùng lại."
      onCancel={onCancel}
    />
  );
}

/** Nhỏ gọn trên thanh trên: vòng quay + việc đang làm (chỉ còn vòng quay trên màn hẹp). */
export function WorkingChip({ label }: { label: string }) {
  return (
    <span className="flex min-w-0 items-center gap-2 text-xs text-fg-2" role="status">
      <Spinner className="text-brand" />
      <span className="truncate max-xl:sr-only">{label}</span>
    </span>
  );
}

/** Báo khi một việc nền kết thúc: xong (nói rõ việc gì) hoặc lỗi (nói lỗi gì). */
export function useJobToasts(p: JobProject | null, unit = "câu", onDone?: (from: Project["status"], to: Project["status"]) => void) {
  const prev = useRef<{ status: Project["status"]; job?: Project["job"]; indices?: number[]; script: boolean } | null>(null);
  useEffect(() => {
    if (!p) return;
    const was = prev.current;
    prev.current = { status: p.status, job: p.job, indices: p.job_indices, script: !!p.script };
    if (!was || was.status === p.status) return;
    if (was.status === "drafting") {
      if (p.error) toast.error(p.error);
      else if (was.job === "edit") {
        const idx = (was.indices ?? []).map((i) => i + 1);
        toast.success(idx.length === 1 ? `Đã sửa hình ${unit} ${idx[0]}` : `Đã sửa hình ${idx.length} ${unit}`);
      } else if (p.status === "script") toast.success(was.script ? "Đã viết lại lời" : "Lời đã viết xong, mời sửa trước khi tạo hình");
      else if (p.status === "storyboard") toast.success("Hình đã sẵn sàng để duyệt");
    }
    if (was.status === "rendering") {
      if (p.status === "done") toast.success("Video đã dựng xong");
      else if (p.status === "error") toast.error(p.error || "Dựng video lỗi");
    }
    onDone?.(was.status, p.status);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [p?.status, p?.error]);
}
