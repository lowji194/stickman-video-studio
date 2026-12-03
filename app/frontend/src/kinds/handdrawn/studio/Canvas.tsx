import { ChevronLeft, ChevronRight } from "lucide-react";
import { fileUrl, frameOf, Project, shotName } from "@/api";
import { StageFrame } from "@/components/StudioLayout";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/controls";
import { Tip } from "@/components/ui/overlays";
import VideoPlayer from "@/components/VideoPlayer";
import type { View } from "@/kinds/handdrawn/Studio";

/** Vùng trung tâm: tờ giấy 9:16 phát sáng trên mặt bàn tối — phần hình ảnh chính của studio */
export default function Canvas({
  project: p,
  view,
  selected,
  count,
  dirty,
  onSelect,
  videoUrl,
}: {
  project: Project;
  view: View;
  selected: number;
  count: number;
  dirty: boolean;
  onSelect: (i: number) => void;
  videoUrl: string;
}) {
  const r = p.render?.shots?.[selected];
  let content: React.ReactNode;
  let caption: React.ReactNode = null;

  if (p.status === "drafting") {
    content = (
      <div className="flex size-full flex-col items-center justify-center gap-5 bg-paper p-8 text-center text-ink">
        <img src="/brand/rendering.svg" alt="" className="w-40" />
        <div className="flex flex-col gap-1.5">
          <p className="font-semibold">{p.stage ?? "Đang viết kịch bản…"}</p>
          <p className="text-sm text-ink/60">Thường mất khoảng một phút.</p>
        </div>
        <div className="h-1 w-40 overflow-hidden rounded-full bg-ink/10">
          <div className="h-full w-1/3 animate-shimmer rounded-full bg-brand-deep" />
        </div>
      </div>
    );
  } else if (!p.storyboard) {
    content = (
      <div className="flex size-full flex-col items-center justify-center gap-3 bg-paper p-8 text-center text-ink">
        <p className="font-semibold">Chưa viết được kịch bản</p>
        <p className="text-sm text-ink/70">{p.error}</p>
      </div>
    );
  } else if (view === "export") {
    content = (
      <VideoPlayer
        key={videoUrl}
        src={videoUrl}
        poster={fileUrl(p.id, "thumbs/shot-01.jpg", p.thumbs_version ?? 0)}
        label="Video đã dựng"
      />
    );
  } else {
    const live = view === "render" && r?.preview_v !== undefined;
    content = (
      <img
        src={
          live
            ? fileUrl(p.id, `preview/${shotName(selected)}.jpg`, r!.preview_v)
            : fileUrl(p.id, `thumbs/${shotName(selected)}.jpg`, p.thumbs_version ?? 0)
        }
        alt={`Cảnh ${selected + 1}`}
        className="size-full object-cover"
      />
    );
    if (view === "render" && r) {
      caption =
        r.status === "drawing" ? (
          <Badge tone="brand">Đang vẽ · {r.total ? Math.round((r.frame / r.total) * 100) : 0}%</Badge>
        ) : r.status === "done" ? (
          <Badge tone="ok">{r.reused ? "Không đổi, dùng lại cảnh đã dựng" : "Cảnh đã dựng xong"}</Badge>
        ) : r.status === "retry" ? (
          <Badge tone="warn">Gặp lỗi, đang tự dựng lại cảnh này</Badge>
        ) : r.status === "voice" ? (
          <Badge tone="brand">Đang tạo giọng đọc</Badge>
        ) : r.status === "error" ? (
          <Badge tone="danger">Lỗi: {r.message}</Badge>
        ) : (
          <Badge>Đang chờ tới lượt</Badge>
        );
    } else if (dirty) {
      caption = <Badge tone="warn">Ảnh phác cập nhật sau khi lưu</Badge>;
    } else {
      caption = <span className="text-xs text-fg-3">Khung cuối của cảnh</span>;
    }
  }

  const showNav = p.storyboard && view !== "export" && count > 1;

  return (
    <section className="canvas-grid relative flex min-h-0 min-w-0 flex-col items-center justify-center gap-3 p-4 sm:gap-4 sm:p-6" aria-label="Khung hình">
      <StageFrame ratio={frameOf(p) === "16x9" ? 16 / 9 : frameOf(p) === "4x5" ? 4 / 5 : 9 / 16} className="bg-paper">
        {content}
      </StageFrame>
      <div className="flex h-8 shrink-0 items-center gap-3">
        {showNav && (
          <Tip label="Cảnh trước">
            <Button variant="ghost" size="icon-sm" aria-label="Cảnh trước" disabled={selected === 0} onClick={() => onSelect(selected - 1)}>
              <ChevronLeft />
            </Button>
          </Tip>
        )}
        {p.storyboard && view !== "export" && (
          <span className="text-sm font-medium tabular">
            Cảnh {selected + 1}
            <span className="text-fg-3"> / {count}</span>
          </span>
        )}
        {caption}
        {showNav && (
          <Tip label="Cảnh sau">
            <Button variant="ghost" size="icon-sm" aria-label="Cảnh sau" disabled={selected >= count - 1} onClick={() => onSelect(selected + 1)}>
              <ChevronRight />
            </Button>
          </Tip>
        )}
      </div>
    </section>
  );
}
