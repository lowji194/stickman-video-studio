import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Check, Download, Loader2, Music2, Pause, Play, Search, Trash2, Upload, Volume2 } from "lucide-react";
import { api, SfxItem, SfxWhen } from "@/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/fields";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlays";
import { ScrollArea, Segmented, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/controls";
import { cn } from "@/lib/utils";

export const SFX_GROUPS: { id: string; label: string }[] = [
  { id: "nhan", label: "Nhấn mạnh" },
  { id: "cam", label: "Cảm xúc" },
  { id: "vn", label: "Meme Việt" },
  { id: "tien", label: "Tiền bạc" },
  { id: "hai", label: "Hài hước" },
  { id: "chuyen", label: "Chuyển cảnh" },
  { id: "doi", label: "Đời sống" },
  { id: "ve", label: "Giấy và bút" },
];

/* ---------- dữ liệu: thư viện chung (tải một lần) + tiếng riêng của dự án ---------- */
let libraryCache: Promise<SfxItem[]> | null = null;
export function useSfxLibrary() {
  const [items, setItems] = useState<SfxItem[]>([]);
  useEffect(() => {
    libraryCache ??= api.sfxLibrary().then((r) => r.items);
    libraryCache.then(setItems).catch(() => (libraryCache = null));
  }, []);
  return items;
}

const projectListeners = new Map<string, Set<(v: SfxItem[]) => void>>();
export function useProjectSfx(projectId: string) {
  const [items, setItems] = useState<SfxItem[]>([]);
  useEffect(() => {
    const set = projectListeners.get(projectId) ?? new Set();
    projectListeners.set(projectId, set);
    set.add(setItems);
    api.projectSfx(projectId).then((r) => setItems(r.items)).catch(() => undefined);
    return () => void set.delete(setItems);
  }, [projectId]);
  const reload = async () => {
    const r = await api.projectSfx(projectId);
    projectListeners.get(projectId)?.forEach((f) => f(r.items));
  };
  return { items, reload };
}

/* ---------- nghe thử: mỗi lúc một tiếng ---------- */
let current: { audio: HTMLAudioElement; key: string; stop: () => void } | null = null;
function usePreview() {
  const [playing, setPlaying] = useState<string | null>(null);
  useEffect(() => () => current?.stop(), []);
  const toggle = (key: string, url: string) => {
    if (current?.key === key) {
      current.stop();
      return;
    }
    current?.stop();
    const audio = new Audio(url);
    const stop = () => {
      audio.pause();
      if (current?.audio === audio) current = null;
      setPlaying((k) => (k === key ? null : k));
    };
    audio.onended = stop;
    audio.onerror = () => {
      stop();
      toast.error("Không phát được tiếng này");
    };
    current = { audio, key, stop };
    setPlaying(key);
    audio.play().catch(stop);
  };
  return { playing, toggle };
}

function PlayButton({ active, onClick, label }: { active: boolean; onClick: () => void; label: string }) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      aria-label={active ? `Dừng ${label}` : `Nghe thử ${label}`}
      className={cn(
        "grid size-7 shrink-0 place-items-center rounded-full transition-colors",
        active ? "bg-brand text-bg" : "bg-bg/60 text-fg-2 hover:bg-brand/20 hover:text-brand",
      )}
    >
      {active ? <Pause className="size-3" /> : <Play className="ml-px size-3" />}
    </button>
  );
}

function SoundRow({
  item,
  selected,
  playing,
  onPlay,
  onPick,
  trailing,
}: {
  item: { label: string; hint?: string; duration?: number };
  selected?: boolean;
  playing: boolean;
  onPlay: () => void;
  onPick?: () => void;
  trailing?: React.ReactNode;
}) {
  return (
    <li
      className={cn(
        "group flex items-center gap-2.5 rounded-md px-2 py-1.5 transition-colors",
        onPick && "cursor-pointer hover:bg-hover",
        selected && "bg-brand/10",
      )}
      onClick={onPick}
    >
      <PlayButton active={playing} onClick={onPlay} label={item.label} />
      <div className="min-w-0 flex-1">
        <p className={cn("truncate text-sm", selected && "text-brand")}>{item.label}</p>
        {item.hint && <p className="truncate text-2xs text-fg-3">{item.hint}</p>}
      </div>
      {item.duration !== undefined && <span className="shrink-0 text-2xs tabular text-fg-3">{item.duration.toFixed(1)}s</span>}
      {selected && <Check className="size-3.5 shrink-0 text-brand" />}
      {trailing}
    </li>
  );
}

const WHEN: { value: SfxWhen; label: string }[] = [
  { value: "start", label: "Lúc bắt đầu vẽ" },
  { value: "end", label: "Vẽ xong" },
  { value: "after", label: "Sau lời đọc" },
];

/* ---------- bộ chọn tiếng cho một phần tử ---------- */
export function SfxPicker({
  projectId,
  value,
  at,
  disabled,
  className,
  onChange,
}: {
  projectId: string;
  value?: string;
  at?: SfxWhen;
  disabled?: boolean;
  className?: string;
  onChange: (v: { sfx?: string; sfx_at?: SfxWhen }) => void;
}) {
  const [open, setOpen] = useState(false);
  const library = useSfxLibrary();
  const mine = useProjectSfx(projectId);
  const all = useMemo(() => [...mine.items, ...library], [mine.items, library]);
  const chosen = value ? all.find((s) => s.id === value) : undefined;
  const defaultWhen: SfxWhen = chosen?.group === "vn" ? "after" : "start";

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild disabled={disabled}>
        <button
          type="button"
          onClick={(e) => e.stopPropagation()}
          aria-label={chosen ? `Tiếng: ${chosen.label}` : "Thêm tiếng"}
          className={cn(
            "inline-flex h-6 max-w-[132px] shrink-0 items-center gap-1 rounded-sm px-1.5 text-2xs font-medium transition-[opacity,colors] disabled:pointer-events-none",
            value
              ? "bg-brand/15 text-brand hover:bg-brand/25"
              : "text-fg-3 opacity-0 hover:bg-raised hover:text-fg focus-visible:opacity-100 group-hover:opacity-100 data-[state=open]:opacity-100",
            className,
          )}
        >
          <Volume2 className="size-3 shrink-0" />
          <span className="truncate">{chosen ? chosen.label : value ? value : "Tiếng"}</span>
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[400px] p-0" onOpenAutoFocus={(e) => e.preventDefault()}>
        <SfxBrowser
          projectId={projectId}
          value={value}
          library={library}
          mine={mine}
          onPick={(id) => onChange({ sfx: id, sfx_at: at })}
        />
        {value && (
          <div className="flex flex-col gap-2.5 border-t border-line px-4 py-3">
            <span className="text-2xs text-fg-3">Phát tiếng</span>
            <div className="flex items-center justify-between gap-2">
              <Segmented
                ariaLabel="Thời điểm phát tiếng"
                value={at ?? defaultWhen}
                onChange={(v) => onChange({ sfx: value, sfx_at: v === defaultWhen ? undefined : v })}
                options={WHEN.map((w) => ({ value: w.value, label: <span className="text-xs">{w.label}</span> }))}
                className="h-8 [&>*]:h-7 [&>*]:min-w-0 [&>*]:px-2"
              />
              <Button variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => onChange({})}>
                Bỏ tiếng
              </Button>
            </div>
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}

/* ---------- thư viện / của dự án / tìm online ---------- */
function SfxBrowser({
  projectId,
  value,
  library,
  mine,
  onPick,
}: {
  projectId: string;
  value?: string;
  library: SfxItem[];
  mine: { items: SfxItem[]; reload: () => Promise<void> };
  onPick: (id: string) => void;
}) {
  const [tab, setTab] = useState("lib");
  const [filter, setFilter] = useState("");
  const { playing, toggle } = usePreview();
  const q = filter.trim().toLowerCase();
  const match = (s: SfxItem) => !q || `${s.label} ${s.hint ?? ""} ${s.id}`.toLowerCase().includes(q);
  const pickable = library.filter((s) => !s.loop);

  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList className="px-3">
        <TabsTrigger value="lib">Thư viện</TabsTrigger>
        <TabsTrigger value="mine">
          Của dự án{mine.items.length > 0 && <span className="tabular text-fg-3">{mine.items.length}</span>}
        </TabsTrigger>
        <TabsTrigger value="web">Tìm online</TabsTrigger>
      </TabsList>

      <TabsContent value="lib" className="focus:outline-none">
        <div className="px-4 pt-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" />
            <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Lọc: tiền, buồn, boom…" className="h-8 pl-8" />
          </div>
        </div>
        <ScrollArea className="h-[320px]">
          <div className="flex flex-col gap-3 px-2 py-3">
            {SFX_GROUPS.map((g) => {
              const items = pickable.filter((s) => s.group === g.id && match(s));
              if (!items.length) return null;
              return (
                <section key={g.id}>
                  <h4 className="px-2 pb-1 text-2xs font-medium text-fg-3">{g.label}</h4>
                  <ul className="flex flex-col">
                    {items.map((s) => (
                      <SoundRow
                        key={s.id}
                        item={s}
                        selected={s.id === value}
                        playing={playing === s.id}
                        onPlay={() => toggle(s.id, s.url)}
                        onPick={() => onPick(s.id)}
                      />
                    ))}
                  </ul>
                </section>
              );
            })}
            {library.length > 0 && !pickable.some(match) && (
              <p className="px-2 py-6 text-center text-sm text-fg-3">Không có tiếng nào khớp. Thử tab Tìm online.</p>
            )}
          </div>
        </ScrollArea>
      </TabsContent>

      <TabsContent value="mine" className="focus:outline-none">
        <MineTab projectId={projectId} value={value} mine={mine} playing={playing} toggle={toggle} onPick={onPick} />
      </TabsContent>

      <TabsContent value="web" className="focus:outline-none">
        <WebTab projectId={projectId} mine={mine} playing={playing} toggle={toggle} onPick={onPick} />
      </TabsContent>
    </Tabs>
  );
}

function MineTab({
  projectId,
  value,
  mine,
  playing,
  toggle,
  onPick,
}: {
  projectId: string;
  value?: string;
  mine: { items: SfxItem[]; reload: () => Promise<void> };
  playing: string | null;
  toggle: (k: string, url: string) => void;
  onPick: (id: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div>
      <ScrollArea className="h-[320px]">
        <div className="px-2 py-3">
          {mine.items.length === 0 ? (
            <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
              <Music2 className="size-5 text-fg-3" />
              <p className="text-sm text-fg-2">Chưa có tiếng riêng cho video này</p>
              <p className="text-xs text-fg-3">Tải từ tab Tìm online, hoặc tải lên file trên máy.</p>
            </div>
          ) : (
            <ul className="flex flex-col">
              {mine.items.map((s) => (
                <SoundRow
                  key={s.id}
                  item={{ ...s, hint: s.source === "upload" ? "Tải lên từ máy" : "Từ myinstants" }}
                  selected={s.id === value}
                  playing={playing === s.id}
                  onPlay={() => toggle(s.id, s.url)}
                  onPick={() => onPick(s.id)}
                  trailing={
                    <button
                      type="button"
                      aria-label={`Xoá ${s.label}`}
                      onClick={async (e) => {
                        e.stopPropagation();
                        try {
                          await api.deleteProjectSfx(projectId, s.id);
                          await mine.reload();
                        } catch (err) {
                          toast.error("Không xoá được", { description: (err as Error).message });
                        }
                      }}
                      className="grid size-7 shrink-0 place-items-center rounded text-fg-3 opacity-0 transition-[opacity,color] hover:text-danger focus-visible:opacity-100 group-hover:opacity-100"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  }
                />
              ))}
            </ul>
          )}
        </div>
      </ScrollArea>
      <div className="border-t border-line px-4 py-3">
        <input
          ref={input}
          type="file"
          accept=".mp3,.wav,.m4a,.aac,.ogg,.flac"
          className="hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            setBusy(true);
            try {
              const r = await api.uploadProjectSfx(projectId, f);
              await mine.reload();
              onPick(r.id);
              toast.success("Đã thêm tiếng", { description: r.label });
            } catch (err) {
              toast.error("Không thêm được tiếng", { description: (err as Error).message });
            } finally {
              setBusy(false);
            }
          }}
        />
        <Button variant="secondary" size="sm" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? <Loader2 className="animate-spin" /> : <Upload />}
          {busy ? "Đang xử lý…" : "Tải lên file trên máy"}
        </Button>
      </div>
    </div>
  );
}

type WebHit = { name: string; slug: string; url: string };

function WebTab({
  projectId,
  mine,
  playing,
  toggle,
  onPick,
}: {
  projectId: string;
  mine: { items: SfxItem[]; reload: () => Promise<void> };
  playing: string | null;
  toggle: (k: string, url: string) => void;
  onPick: (id: string) => void;
}) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<WebHit[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState<string | null>(null);
  const have = new Map(mine.items.filter((s) => s.source).map((s) => [s.source, s.id]));

  const search = async () => {
    if (!q.trim()) return;
    setLoading(true);
    try {
      setHits((await api.searchSfx(q.trim())).items);
    } catch (err) {
      toast.error("Không tìm được", { description: (err as Error).message });
    } finally {
      setLoading(false);
    }
  };
  const save = async (h: WebHit) => {
    const existing = have.get(h.url);
    if (existing) return onPick(existing);
    setSaving(h.url);
    try {
      const r = await api.addProjectSfx(projectId, { url: h.url, label: h.name });
      await mine.reload();
      onPick(r.id);
      toast.success("Đã tải về dự án", { description: h.name });
    } catch (err) {
      toast.error("Không tải được tiếng", { description: (err as Error).message });
    } finally {
      setSaving(null);
    }
  };

  return (
    <div>
      <form
        className="flex gap-2 px-4 pt-3"
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-fg-3" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tìm trên myinstants: ối dồi ôi, applause…" className="h-8 pl-8" />
        </div>
        <Button type="submit" variant="secondary" size="sm" className="h-8" disabled={loading || !q.trim()}>
          {loading ? <Loader2 className="animate-spin" /> : "Tìm"}
        </Button>
      </form>
      <ScrollArea className="h-[320px]">
        <div className="px-2 py-3">
          {hits === null ? (
            <p className="px-6 py-10 text-center text-xs leading-relaxed text-fg-3">
              Nghe thử trước, ưng thì bấm tải về. Tiếng tải về chỉ dùng cho video này và được chỉnh cùng độ to với thư viện.
            </p>
          ) : hits.length === 0 ? (
            <p className="px-6 py-10 text-center text-sm text-fg-3">Không thấy kết quả. Thử từ khoá khác, tiếng Anh thường nhiều hơn.</p>
          ) : (
            <ul className="flex flex-col">
              {hits.map((h) => (
                <SoundRow
                  key={h.url}
                  item={{ label: h.name }}
                  playing={playing === h.url}
                  onPlay={() => toggle(h.url, h.url)}
                  trailing={
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-7 shrink-0 px-2 text-xs"
                      disabled={saving !== null}
                      onClick={() => save(h)}
                    >
                      {saving === h.url ? <Loader2 className="!size-3.5 animate-spin" /> : have.has(h.url) ? <Check className="!size-3.5" /> : <Download className="!size-3.5" />}
                      {have.has(h.url) ? "Dùng" : "Tải về"}
                    </Button>
                  }
                />
              ))}
            </ul>
          )}
        </div>
      </ScrollArea>
    </div>
  );
}
