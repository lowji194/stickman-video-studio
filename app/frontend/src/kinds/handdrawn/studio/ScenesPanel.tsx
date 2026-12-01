import { useEffect, useRef } from "react";
import { Check, CircleAlert, Mic } from "lucide-react";
import { clock, fileUrl, frameOf, Project, Shot, shotName } from "@/api";
import { ScrollArea } from "@/components/ui/controls";
import { cn } from "@/lib/utils";
import type { View } from "@/kinds/handdrawn/Studio";

export default function ScenesPanel({
  project: p,
  shots,
  durations,
  total,
  selected,
  onSelect,
  dirty,
  view,
}: {
  project: Project;
  shots: Shot[];
  durations: number[];
  total: number;
  selected: number;
  onSelect: (i: number) => void;
  dirty: boolean;
  view: View;
}) {
  const active = useRef<HTMLButtonElement>(null);
  // thân hàm có ngoặc: Chrome mới trả Promise từ scrollIntoView, React sẽ coi nó là hàm dọn dẹp rồi văng lỗi
  useEffect(() => {
    active.current?.scrollIntoView({ block: "nearest" });
  }, [selected]);
  const rshots = p.render?.shots ?? [];
  let t = 0;

  return (
    <aside className="flex min-h-0 flex-col border-r border-line bg-panel">
      <div className="flex h-11 shrink-0 items-center justify-between border-b border-line px-4">
        <span className="text-sm font-semibold">Cảnh</span>
        <span className="text-xs text-fg-3 tabular">
          {shots.length} cảnh · ≈ {clock(total)}
        </span>
      </div>
      <ScrollArea className="min-h-0 flex-1">
        {p.status === "drafting" && shots.length === 0 ? (
          <ul className="flex flex-col gap-2 p-3" aria-hidden>
            {[0, 1, 2, 3, 4].map((i) => (
              <li key={i} className="flex gap-3 rounded-md p-2">
                <div className="h-[86px] w-[48px] animate-pulse rounded-sm bg-raised" />
                <div className="flex flex-1 flex-col gap-2 pt-1">
                  <div className="h-2.5 w-11/12 animate-pulse rounded bg-raised" />
                  <div className="h-2.5 w-2/3 animate-pulse rounded bg-raised" />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <ol className="flex flex-col gap-1 p-2">
            {shots.map((s, i) => {
              const start = t;
              t += durations[i];
              const r = rshots[i];
              const showRender = view === "render" && r;
              const pct = r?.total ? Math.round((r.frame / r.total) * 100) : 0;
              return (
                <li key={i}>
                  <button
                    ref={i === selected ? active : undefined}
                    onClick={() => onSelect(i)}
                    aria-current={i === selected}
                    className={cn(
                      "group flex w-full gap-3 rounded-md p-2 text-left transition-colors hover:bg-hover",
                      i === selected && "bg-hover shadow-[inset_0_0_0_1px_rgb(var(--brand)/0.55)]",
                    )}
                  >
                    <div
                      className={cn(
                        "relative w-[48px] shrink-0 overflow-hidden rounded-sm bg-paper",
                        frameOf(p) === "4x5" ? "h-[60px]" : "h-[86px]",
                      )}
                    >
                      <img
                        src={
                          showRender && r.preview_v !== undefined
                            ? fileUrl(p.id, `preview/${shotName(i)}.jpg`, r.preview_v)
                            : fileUrl(p.id, `thumbs/${shotName(i)}.jpg`, p.thumbs_version ?? 0)
                        }
                        alt=""
                        className={cn("size-full object-cover", dirty && "opacity-60")}
                        loading="lazy"
                      />
                    </div>
                    <div className="flex min-w-0 flex-1 flex-col gap-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-fg-2 tabular">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        {showRender ? (
                          <RenderState status={r.status} pct={pct} />
                        ) : (
                          <span className="text-2xs text-fg-3 tabular">{clock(start)}</span>
                        )}
                      </div>
                      <p className="line-clamp-3 text-xs leading-[18px] text-fg">{s.voice_text}</p>
                      {showRender && r.status === "drawing" && (
                        <div className="mt-auto h-0.5 overflow-hidden rounded-full bg-line">
                          <div className="h-full bg-brand transition-[width] duration-300" style={{ width: `${pct}%` }} />
                        </div>
                      )}
                    </div>
                  </button>
                </li>
              );
            })}
          </ol>
        )}
      </ScrollArea>
    </aside>
  );
}

function RenderState({ status, pct }: { status: string; pct: number }) {
  if (status === "done") return <Check className="size-3.5 text-ok" aria-label="Xong" />;
  if (status === "error") return <CircleAlert className="size-3.5 text-danger" aria-label="Lỗi" />;
  if (status === "voice") return <Mic className="size-3.5 animate-pulse text-brand" aria-label="Đang tạo giọng" />;
  if (status === "drawing") return <span className="text-2xs font-medium text-brand tabular">{pct}%</span>;
  if (status === "retry") return <span className="text-2xs text-warn">Thử lại</span>;
  if (status === "cancelled") return <span className="text-2xs text-fg-3">Đã dừng</span>;
  return <span className="text-2xs text-fg-3">Chờ</span>;
}
