import { useState } from "react";
import { toast } from "sonner";
import { PenLine, Wand2 } from "lucide-react";
import { scriptApi } from "@/api";
import { Button } from "@/components/ui/button";
import { Segmented } from "@/components/ui/controls";
import { Textarea } from "@/components/ui/fields";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlays";
import { cn } from "@/lib/utils";
import { HeaderLabel } from "@/components/StudioLayout";

type Scope = "one" | "many" | "all";

/**
 * Nút ở thanh trên Studio (mọi loại video), bước duyệt hình:
 *   "Sửa lời"           quay lại bước sửa lời (hình cũ giữ tới khi tạo hình lại)
 *   "Sửa hình bằng AI"  góp ý cho hình của cảnh đang chọn / vài cảnh / cả video — lời giữ nguyên
 * beforeSubmit: lưu các sửa tay chưa lưu trước khi gửi (trả false = dừng).
 */
export function DesignActions<P>({
  projectId,
  count,
  selected,
  unit = "câu",
  disabled,
  canReopen = true,
  beforeSubmit,
  onProject,
}: {
  projectId: string;
  count: number;
  selected: number;
  unit?: string;
  disabled?: boolean;
  canReopen?: boolean;
  beforeSubmit: () => Promise<boolean>;
  onProject: (p: P) => void;
}) {
  const [open, setOpen] = useState(false);
  const [scope, setScope] = useState<Scope>("one");
  const [picked, setPicked] = useState<number[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<P>) => {
    if (!(await beforeSubmit())) return false;
    setBusy(true);
    try {
      onProject(await fn());
      return true;
    } catch (e) {
      toast.error((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  const indices = scope === "one" ? [selected] : scope === "many" ? picked : [];
  const submit = async () => {
    if (await run(() => scriptApi.design<P>(projectId, { note: note.trim(), indices }))) {
      setOpen(false);
      setNote("");
      setPicked([]);
    }
  };
  const Unit = unit.charAt(0).toUpperCase() + unit.slice(1);

  return (
    <>
      {canReopen && (
        <Button variant="ghost" size="sm" disabled={disabled || busy} loading={busy && !open} onClick={() => run(() => scriptApi.reopen<P>(projectId))} title="Sửa lời">
          <PenLine /> <HeaderLabel>Sửa lời</HeaderLabel>
        </Button>
      )}
      <Popover
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (o) setPicked((x) => (x.length ? x : [selected]));
        }}
      >
        <PopoverTrigger asChild>
          <Button variant="ghost" size="sm" disabled={disabled || busy} title="Sửa hình bằng AI">
            <Wand2 /> <HeaderLabel>Sửa hình bằng AI</HeaderLabel>
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[380px]">
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            <div>
              <p className="font-medium">Nhờ Claude sửa hình</p>
              <p className="text-sm text-fg-2">Lời giữ nguyên; muốn đổi lời thì bấm "Sửa lời".</p>
            </div>
            <Segmented
              ariaLabel="Phạm vi sửa"
              value={scope}
              onChange={(v) => setScope(v as Scope)}
              options={[
                { value: "one", label: `${Unit} ${selected + 1}` },
                { value: "many", label: `Chọn nhiều` },
                { value: "all", label: "Cả video" },
              ]}
              className="w-full [&>*]:min-w-0 [&>*]:flex-1"
            />
            {scope === "many" && (
              <div className="flex flex-wrap gap-1" role="group" aria-label={`Chọn ${unit}`}>
                {Array.from({ length: count }).map((_, i) => {
                  const on = picked.includes(i);
                  return (
                    <button
                      key={i}
                      type="button"
                      aria-pressed={on}
                      onClick={() => setPicked((x) => (on ? x.filter((k) => k !== i) : [...x, i]))}
                      className={cn(
                        "h-7 min-w-7 rounded border px-1.5 text-xs tabular transition-colors",
                        on ? "border-brand bg-brand/15 text-fg" : "border-line text-fg-2 hover:border-line-strong",
                      )}
                    >
                      {i + 1}
                    </button>
                  );
                })}
              </div>
            )}
            <Textarea
              rows={4}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={
                scope === "all"
                  ? "Ví dụ: nhiều biểu đồ hơn, ít chữ trên hình, mở đầu bằng một con số lớn."
                  : "Ví dụ: đổi sang thẻ so sánh, thêm icon tiền, bỏ tiếng động."
              }
              autoFocus
            />
            {scope === "all" && <p className="text-xs text-warn">Thiết kế lại hình cả video: các sửa tay trên hình sẽ bị thay.</p>}
            <div className="flex items-center justify-end gap-2">
              <Button type="button" variant="ghost" size="sm" onClick={() => setOpen(false)}>
                Huỷ
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={(scope !== "all" && !note.trim()) || (scope === "many" && !picked.length)}
                loading={busy}
              >
                {scope === "all" ? "Thiết kế lại" : scope === "many" ? `Sửa ${picked.length} ${unit}` : `Sửa ${unit} ${selected + 1}`}
              </Button>
            </div>
          </form>
        </PopoverContent>
      </Popover>
    </>
  );
}
