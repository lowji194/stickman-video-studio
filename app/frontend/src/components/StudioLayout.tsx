import { useEffect, useState } from "react";
import { ChevronLeft, LayoutList, MonitorPlay, SlidersHorizontal } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/**
 * Khung chung của màn hình làm việc của mọi loại video — một chỗ quyết định bố cục theo bề ngang:
 *
 *   ≥ 1536  danh sách 300 | khung hình | bảng chỉnh 380
 *   ≥ 1280  danh sách 272 | khung hình | bảng chỉnh 344
 *   ≥ 1024  danh sách 240 | khung hình | bảng chỉnh 320   (MacBook 13" sau khi trừ thanh trình duyệt)
 *   < 1024  MỘT cột, thanh chuyển "Danh sách · Khung hình · Chỉnh sửa" ngay dưới thanh trên
 *
 * Thanh trên: tên video co lại trước (cắt "…"), nhãn chữ của các nút phụ ẩn dần thành nút chỉ có biểu tượng
 * (vẫn có tên cho trình đọc màn hình + gợi ý khi rê chuột) — không phần nào đè lên phần nào.
 */

export type Pane = "list" | "stage" | "edit";

const NARROW = "(max-width: 1023px)";

/** Cửa sổ hẹp hơn 1024 px (một cột). */
export function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW).matches);
  useEffect(() => {
    const mq = window.matchMedia(NARROW);
    const on = () => setNarrow(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return narrow;
}

/** Trạng thái cột đang xem ở màn hình hẹp; chọn một câu/cảnh trong danh sách thì tự chuyển sang khung hình. */
export function usePane(): [Pane, (p: Pane) => void, () => void] {
  const [pane, setPane] = useState<Pane>("stage");
  const narrow = useNarrow();
  return [pane, setPane, () => narrow && setPane("stage")];
}

export function StudioHeader({
  onHome,
  title,
  badge,
  center,
  actions,
  progress,
}: {
  onHome: () => void;
  title: React.ReactNode;
  badge?: React.ReactNode;
  center?: React.ReactNode;
  actions?: React.ReactNode;
  progress?: React.ReactNode;
}) {
  return (
    <header className="studio-header relative flex h-[52px] shrink-0 items-center gap-2 border-b border-line bg-bg px-2 sm:gap-3 sm:px-3">
      <Button variant="ghost" size="sm" onClick={onHome} className="shrink-0 pl-2 max-sm:px-2" aria-label="Về danh sách dự án" title="Dự án">
        <ChevronLeft />
        <span className="max-lg:sr-only">Dự án</span>
      </Button>
      <div className="h-5 w-px shrink-0 bg-line max-lg:hidden" />
      <div className="flex min-w-[96px] flex-1 items-center gap-2">
        {title}
        {badge ? <span className="shrink-0 max-sm:hidden">{badge}</span> : null}
      </div>
      {center ? <div className="shrink-0">{center}</div> : null}
      {actions ? <div className="flex shrink-0 items-center gap-1 sm:gap-2">{actions}</div> : null}
      {progress}
    </header>
  );
}

/** Ô sửa tên video trong thanh trên: rộng theo chữ (field-sizing; trình duyệt chưa hỗ trợ thì rộng 22 ký tự), co lại
 * (cắt "…") khi chật — nhãn trạng thái đứng ngay sau tên, không trôi ra giữa. */
export const titleInputCls =
  "h-8 w-[22ch] min-w-0 supports-[field-sizing:content]:w-auto max-w-[min(440px,100%)] truncate [field-sizing:content] rounded bg-transparent px-2 text-md font-semibold outline-none transition-colors hover:bg-hover focus-visible:bg-hover disabled:hover:bg-transparent";

/** Nhãn chữ của nút phụ trên thanh trên: ẩn (chỉ còn biểu tượng) khi cửa sổ hẹp hơn 1280 px. */
export function HeaderLabel({ children, keep }: { children: React.ReactNode; keep?: boolean }) {
  return <span className={keep ? "max-sm:sr-only" : "hdr-label"}>{children}</span>;
}

/**
 * Khung hình xem trước đúng tỉ lệ (9:16 / 4:5), lớn nhất có thể mà vẫn nằm gọn trong vùng chứa CẢ chiều cao lẫn chiều
 * ngang (đo bằng container query) — không tràn ra ngoài ở màn hẹp, không méo, cao tối đa 820 px.
 */
export function StageFrame({ ratio, className, children }: { ratio: number; className?: string; children: React.ReactNode }) {
  return (
    <div className="relative min-h-0 w-full flex-1 [container-type:size]">
      <div className="absolute inset-0 grid place-items-center">
        <div
          className={cn("relative overflow-hidden rounded-lg shadow-sheet", className)}
          style={{ width: `min(100cqw, calc(min(100cqh, 820px) * ${ratio}))`, aspectRatio: String(ratio) }}
        >
          {children}
        </div>
      </div>
    </div>
  );
}

const PANES:{ value: Pane; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { value: "list", label: "Danh sách", icon: LayoutList },
  { value: "stage", label: "Khung hình", icon: MonitorPlay },
  { value: "edit", label: "Chỉnh sửa", icon: SlidersHorizontal },
];

/** Thân studio: ba cột trên màn rộng, một cột + thanh chuyển trên màn hẹp. children: [danh sách, khung hình, bảng chỉnh]. */
export function StudioBody({
  pane,
  onPane,
  listLabel = "Danh sách",
  children,
}: {
  pane: Pane;
  onPane: (p: Pane) => void;
  listLabel?: string;
  children: React.ReactNode;
}) {
  return (
    <>
      <div role="tablist" aria-label="Khu vực" className="flex shrink-0 gap-1 border-b border-line bg-bg p-1.5 lg:hidden">
        {PANES.map(({ value, label, icon: Icon }) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={pane === value}
            onClick={() => onPane(value)}
            className={cn(
              "flex h-9 flex-1 items-center justify-center gap-1.5 rounded text-sm font-medium text-fg-2 transition-colors hover:text-fg",
              pane === value && "bg-raised text-fg shadow-[0_0_0_1px_rgb(var(--line-strong))]",
            )}
          >
            <Icon className="size-4" />
            {value === "list" ? listLabel : label}
          </button>
        ))}
      </div>
      <div
        data-pane={pane}
        className="studio-body grid min-h-0 flex-1 lg:grid-cols-[240px_minmax(0,1fr)_320px] xl:grid-cols-[272px_minmax(0,1fr)_344px] 2xl:grid-cols-[300px_minmax(0,1fr)_380px]"
      >
        {children}
      </div>
    </>
  );
}
