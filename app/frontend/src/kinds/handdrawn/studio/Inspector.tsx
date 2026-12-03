import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  ArrowDown,
  ArrowUp,
  Banknote,
  Bike,
  Braces,
  Calendar,
  CheckSquare,
  Clock,
  Copy,
  Download,
  ExternalLink,
  FileText,
  Heading,
  Heart,
  ImagePlus,
  Home,
  ImageIcon,
  MapPin,
  MessageCircle,
  Minus,
  MoveRight,
  Pause,
  PenTool,
  PersonStanding,
  Plane,
  Play,
  RotateCw,
  Shapes,
  Square,
  Trash2,
  TrendingUp,
  Type,
  Wand2,
  X,
} from "lucide-react";
import { api, Config, DEFAULT_FINISH, Element, SettingsPatch, FinishSettings, formatDuration, Project, SfxWhen, Shot, speechSec, TtsChoice, FRAMES, Frame, frameOf, fileSlug, fileUrl } from "@/api";
import { BrandFields } from "@/components/BrandFields";
import { FileDrop } from "@/components/FileDrop";
import { SfxPicker } from "@/kinds/handdrawn/SfxPicker";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/fields";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ScrollArea, Switch, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/controls";
import { Dialog, DialogContent, Tip } from "@/components/ui/overlays";
import { SpeedSlider, VoicePicker } from "@/components/VoicePicker";
import type { View } from "@/kinds/handdrawn/Studio";

const TYPES: Record<string, { label: string; icon: React.ComponentType<{ className?: string }> }> = {
  scene: { label: "Bối cảnh", icon: PersonStanding },
  stick: { label: "Người", icon: PersonStanding },
  text: { label: "Chữ", icon: Type },
  title: { label: "Tiêu đề", icon: Heading },
  box: { label: "Khung chữ", icon: Square },
  arrow: { label: "Mũi tên", icon: MoveRight },
  line: { label: "Đường kẻ", icon: Minus },
  checklist: { label: "Danh sách", icon: CheckSquare },
  clock: { label: "Đồng hồ", icon: Clock },
  house: { label: "Nhà", icon: Home },
  bubble: { label: "Bóng thoại", icon: MessageCircle },
  chart: { label: "Biểu đồ", icon: TrendingUp },
  stairs: { label: "Bậc thang", icon: TrendingUp },
  doc: { label: "Giấy tờ", icon: FileText },
  plane: { label: "Máy bay", icon: Plane },
  motorbike: { label: "Xe máy", icon: Bike },
  heart: { label: "Tim", icon: Heart },
  money: { label: "Tiền", icon: Banknote },
  calendar: { label: "Lịch", icon: Calendar },
  pin: { label: "Ghim", icon: MapPin },
  spiral: { label: "Vòng xoắn", icon: RotateCw },
  svg: { label: "Hình vẽ", icon: PenTool },
  image: { label: "Ảnh", icon: ImageIcon },
  icon: { label: "Biểu tượng", icon: Shapes },
};

export default function Inspector(props: {
  project: Project;
  config: Config | null;
  view: View;
  shot: Shot | undefined;
  index: number;
  count: number;
  canEdit: boolean;
  dirty: boolean;
  busy: boolean;
  tts: TtsChoice;
  onEdit: (patch: Partial<Shot>) => void;
  onMove: (d: -1 | 1) => void;
  onRemove: () => void;
  onDuplicate: () => void;
  onSave: () => void;
  onDiscard: () => void;
  onSettings: (b: SettingsPatch) => void;
  onOpenSettings: () => void;
  onAiEdit: (instruction: string) => Promise<boolean>;
  videoUrl: string;
}) {
  const { view, dirty } = props;
  return (
    <aside className="flex min-h-0 flex-col border-l border-line bg-panel">
      {view === "export" ? (
        <ExportPanel {...props} />
      ) : (
        <Tabs defaultValue="scene" className="flex min-h-0 flex-1 flex-col">
          <TabsList className="h-11 shrink-0 px-3">
            <TabsTrigger value="scene">Cảnh</TabsTrigger>
            <TabsTrigger value="project">Dự án</TabsTrigger>
          </TabsList>
          <TabsContent value="scene" className="min-h-0 flex-1 data-[state=inactive]:hidden">
            <ScrollArea className="h-full">
              <ScenePanel {...props} />
            </ScrollArea>
          </TabsContent>
          <TabsContent value="project" className="min-h-0 flex-1 data-[state=inactive]:hidden">
            <ScrollArea className="h-full">
              <ProjectPanel {...props} />
            </ScrollArea>
          </TabsContent>
        </Tabs>
      )}
      {dirty && (
        <div className="flex shrink-0 items-center justify-between gap-3 border-t border-line bg-raised px-4 py-3 animate-fade-in">
          <span className="text-xs text-fg-2">Có thay đổi chưa lưu</span>
          <div className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={props.onDiscard} disabled={props.busy}>
              Bỏ
            </Button>
            <Button variant="primary" size="sm" onClick={props.onSave} disabled={props.busy}>
              Lưu
            </Button>
          </div>
        </div>
      )}
    </aside>
  );
}

function Section({ title, aside, children }: { title: string; aside?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3 border-b border-line px-4 py-4 last:border-b-0">
      <div className="flex min-h-6 items-center justify-between gap-2">
        <h3 className="text-xs font-semibold text-fg-2">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function ScenePanel({ project: p, shot, index, count, canEdit, dirty, tts, onEdit, onMove, onRemove, onDuplicate, onAiEdit }: Parameters<typeof Inspector>[0]) {
  const [jsonOpen, setJsonOpen] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const own = p.settings.tts?.provider === "own";
  if (!shot) {
    return <p className="p-4 text-sm text-fg-3">{p.status === "drafting" ? "Các cảnh sẽ hiện ở đây khi kịch bản xong." : "Chưa có cảnh nào."}</p>;
  }
  return (
    <div className="flex flex-col">
      <div className="flex items-center justify-between gap-2 px-4 pb-1 pt-4">
        <h2 className="text-md font-semibold tabular">Cảnh {index + 1}</h2>
        <div className="flex items-center">
          <Tip label="Đưa lên">
            <Button variant="ghost" size="icon-sm" aria-label="Đưa cảnh lên" disabled={!canEdit || own || index === 0} onClick={() => onMove(-1)}>
              <ArrowUp />
            </Button>
          </Tip>
          <Tip label="Đưa xuống">
            <Button variant="ghost" size="icon-sm" aria-label="Đưa cảnh xuống" disabled={!canEdit || own || index >= count - 1} onClick={() => onMove(1)}>
              <ArrowDown />
            </Button>
          </Tip>
          <Tip label="Nhân đôi cảnh">
            <Button variant="ghost" size="icon-sm" aria-label="Nhân đôi cảnh" disabled={!canEdit || own} onClick={onDuplicate}>
              <Copy />
            </Button>
          </Tip>
          <Tip label="Xoá cảnh">
            <Button variant="ghost" size="icon-sm" aria-label="Xoá cảnh" disabled={!canEdit || own || count <= 1} onClick={onRemove} className="hover:text-danger">
              <Trash2 />
            </Button>
          </Tip>
        </div>
      </div>

      <AiEdit index={index} disabled={!canEdit} onSubmit={onAiEdit} />

      <Section title="Lời đọc" aside={<span className="text-2xs text-fg-3 tabular">≈ {formatDuration(speechSec(shot.voice_text, tts.speed))}</span>}>
        <Textarea
          rows={5}
          value={shot.voice_text}
          disabled={!canEdit}
          readOnly={own}
          onChange={(e) => onEdit({ voice_text: e.target.value })}
          aria-label="Lời đọc của cảnh"
          className={own ? "text-fg-2" : undefined}
        />
        {own && <p className="text-xs text-fg-3">Lời đọc theo file ghi âm của bạn nên không sửa ở đây. Thứ tự cảnh cũng được giữ cố định.</p>}
        <VoicePreview projectId={p.id} index={index} disabled={dirty} />
      </Section>

      <Section title="Từ khoá tô màu trong phụ đề">
        <TagInput value={shot.keywords} disabled={!canEdit} onChange={(keywords) => onEdit({ keywords })} />
      </Section>

      <Section
        title={`Hình vẽ · ${shot.elements.length}`}
        aside={
          <div className="-mr-2 flex items-center">
            <Button
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs"
              disabled={!canEdit || uploading}
              onClick={() => fileInput.current?.click()}
            >
              <ImagePlus className="!size-3.5" /> {uploading ? "Đang tải…" : "Thêm ảnh"}
            </Button>
            <Button variant="ghost" size="sm" className="h-7 px-2 text-xs" onClick={() => setJsonOpen(true)} disabled={!canEdit}>
              <Braces className="!size-3.5" /> Nâng cao
            </Button>
          </div>
        }
      >
        <input
          ref={fileInput}
          type="file"
          accept=".png,.jpg,.jpeg,.webp"
          className="hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            setUploading(true);
            try {
              const r = await api.uploadAsset(p.id, f);
              onEdit({ elements: [...shot.elements, { type: "image", path: r.path, x: 140, y: 380, w: 800, h: 800, ink: "grid", cue: "" }] });
              toast.success("Đã thêm ảnh vào cảnh", { description: "Ảnh được vẽ nét rồi tô màu. Bấm Lưu để cập nhật ảnh phác." });
            } catch (err) {
              toast.error("Không thêm được ảnh", { description: (err as Error).message });
            } finally {
              setUploading(false);
            }
          }}
        />
        <div className="flex flex-wrap gap-2">
          <Button variant="ghost" size="sm" disabled={!canEdit} onClick={() => onEdit({elements:[...shot.elements,{type:"stick",style:"story",x:540,y:360,h:650,mood:"neutral",pose:"stand",cue:""}]})}>+ Người que</Button>
          <Button variant="ghost" size="sm" disabled={!canEdit} onClick={() => onEdit({elements:[{type:"scene",name:"office",x:100,y:180,w:840,h:240,cue:""},...shot.elements]})}>+ Bối cảnh</Button>
        </div>
        <ol className="flex flex-col gap-1">
          {shot.elements.map((el, k) => (
            <ElementRow
              key={k}
              el={el}
              order={k + 1}
              projectId={p.id}
              disabled={!canEdit}
              onRemove={() => onEdit({ elements: shot.elements.filter((_, j) => j !== k) })}
              onCharacter={(patch) => onEdit({ elements: shot.elements.map((e,j) => j===k ? {...e,...patch} : e) })}
              onSfx={(v) =>
                onEdit({
                  elements: shot.elements.map((e, j) => {
                    if (j !== k) return e;
                    const { sfx: _s, sfx_at: _a, ...rest } = e;
                    return { ...rest, ...(v.sfx ? { sfx: v.sfx } : {}), ...(v.sfx && v.sfx_at ? { sfx_at: v.sfx_at } : {}) };
                  }),
                })
              }
            />
          ))}
        </ol>
        <p className="text-2xs text-fg-3">Hình vẽ lần lượt theo thứ tự trên. Hình có lời gợi ý bắt đầu vẽ khi giọng đọc tới đúng chữ đó.</p>
      </Section>

      <JsonDialog open={jsonOpen} onOpenChange={setJsonOpen} elements={shot.elements} onApply={(elements) => onEdit({ elements })} />
    </div>
  );
}

const AI_SUGGESTIONS = ["Thêm một hình minh hoạ", "Rút gọn lời đọc", "Bố cục thoáng hơn", "Nhân vật biểu cảm rõ hơn"];

function AiEdit({ index, disabled, onSubmit }: { index: number; disabled: boolean; onSubmit: (s: string) => Promise<boolean> }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setText(""), [index]);
  const go = async (instruction: string) => {
    if (!instruction.trim() || busy) return;
    setBusy(true);
    const ok = await onSubmit(instruction);
    setBusy(false);
    if (ok) setText("");
  };
  return (
    <section className="mx-4 mt-3 flex flex-col gap-2.5 rounded-md border border-brand/25 bg-brand/[0.06] p-3">
      <div className="flex items-center gap-2 text-xs font-semibold text-brand">
        <Wand2 className="size-3.5" /> Sửa cảnh này bằng AI
      </div>
      <div className="relative">
        <Textarea
          rows={2}
          value={text}
          disabled={disabled || busy}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              go(text);
            }
          }}
          placeholder="Ví dụ: cho Minh cầm điện thoại, thêm chữ “5 phút” màu cam"
          className="border-transparent bg-bg/70 pr-11"
          aria-label="Yêu cầu sửa cảnh"
        />
        <Button
          variant="primary"
          size="icon-sm"
          className="absolute bottom-1.5 right-1.5 h-7 w-7"
          aria-label="Gửi yêu cầu sửa cảnh"
          disabled={disabled || busy || !text.trim()}
          onClick={() => go(text)}
        >
          <ArrowUp />
        </Button>
      </div>
      {busy ? (
        <div className="flex items-center gap-2 text-xs text-fg-2">
          <span className="h-1 w-16 overflow-hidden rounded-full bg-line">
            <span className="block h-full w-1/3 animate-shimmer rounded-full bg-brand" />
          </span>
          Claude đang sửa cảnh {index + 1}, khoảng nửa phút…
        </div>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {AI_SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              disabled={disabled}
              onClick={() => go(s)}
              className="rounded-full border border-line px-2.5 py-0.5 text-2xs text-fg-2 transition-colors hover:border-brand/50 hover:text-fg disabled:opacity-40"
            >
              {s}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

const SCENE_CHOICES = ["office", "bedroom", "living-room", "kitchen", "bank", "shop", "supermarket", "street", "cafe", "restaurant", "school", "hospital", "gym", "bus-stop", "airport", "station", "market", "park", "beach", "home-office", "interview", "meeting", "factory", "warehouse", "delivery", "hotel", "phone-shop", "loan-office", "online-shopping", "night-home", "classroom", "repair-shop"];
const STICK_CHOICES: Record<string,string[]> = {"mood": ["happy", "sad", "neutral", "surprised", "angry", "worried", "thinking", "confused", "suspicious", "scared", "tired", "bored", "excited", "proud", "embarrassed", "crying", "laughing", "relieved", "determined", "disappointed"], "pose": ["stand", "walk", "run", "sit", "kneel", "crouch", "lean", "think", "phone", "read", "type", "point_left", "point_right", "wave", "celebrate", "panic", "shrug", "hands_hips", "arms_crossed", "hand_chest", "stop", "handshake", "give", "receive", "carry", "push", "pull", "listen", "apologize", "exhausted", "pockets", "hide"], "hair": ["none", "short", "side_part", "curly", "bob", "long", "bun", "bald"], "motion": ["idle", "blink", "nod", "shake", "breathe", "walk", "run", "wave", "point", "think", "type", "talk", "laugh", "cry", "shock", "bounce", "sit_down", "stand_up", "reach", "give", "receive", "shrug", "look_phone"], "prop": ["phone", "paper", "cash", "card", "book", "bag"], "camera": ["zoom_in", "zoom_out", "pan_left", "pan_right", "closeup"]};
const STICK_LABELS: Record<string,string> = {mood:"Biểu cảm",pose:"Tư thế",hair:"Kiểu tóc",motion:"Chuyển động",prop:"Đạo cụ",camera:"Camera"};

function ElementRow({
  el,
  order,
  projectId,
  disabled,
  onRemove,
  onSfx,
  onCharacter,
}: {
  el: Element;
  order: number;
  projectId: string;
  disabled: boolean;
  onRemove: () => void;
  onSfx: (v: { sfx?: string; sfx_at?: SfxWhen }) => void;
  onCharacter: (patch: Partial<Element>) => void;
}) {
  const t = TYPES[el.type] ?? { label: el.type, icon: Shapes };
  const Icon = t.icon;
  const detail = (el.text as string) || (el.name as string) || (el.type === "image" ? "ảnh tải lên" : "");
  return (
    <li className="rounded-md border border-transparent hover:border-line"><div className="group flex items-center gap-3 rounded-md px-2 py-1.5 transition-colors hover:bg-hover">
      <span className="grid size-7 shrink-0 place-items-center rounded-sm bg-raised text-fg-2">
        <Icon className="size-3.5" />
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm">
          <span className="text-fg-3 tabular">{order}. </span>
          {t.label}
          {detail && <span className="text-fg-2"> · {detail}</span>}
        </p>
        <p className="truncate text-2xs text-fg-3">{el.cue ? <>khi đọc “{el.cue}”</> : "ngay sau hình trước"}</p>
      </div>
      <SfxPicker
        projectId={projectId}
        value={el.sfx as string | undefined}
        at={el.sfx_at as SfxWhen | undefined}
        disabled={disabled}
        onChange={onSfx}
      />
      <button
        type="button"
        disabled={disabled}
        onClick={onRemove}
        className="grid size-7 shrink-0 place-items-center rounded text-fg-3 opacity-0 transition-[opacity,color] hover:text-danger focus-visible:opacity-100 group-hover:opacity-100 disabled:hidden"
        aria-label={`Bỏ hình ${order}`}
      >
        <X className="size-3.5" />
      </button>
    </div>
      {el.type==="scene" && <label className="grid gap-1 px-2 pb-2 text-xs"><span>Bối cảnh</span><select className="rounded border border-line bg-bg px-2 py-1.5 text-fg" disabled={disabled} value={String(el.name??"office")} onChange={(e)=>onCharacter({name:e.target.value})}>{SCENE_CHOICES.map(n=><option key={n} value={n}>{n.replace(/-/g," ")}</option>)}</select></label>}
      {el.type==="stick" && <details className="px-2 pb-2 text-xs text-fg-2">
        <summary className="cursor-pointer">Biểu cảm · Tư thế · Chuyển động</summary>
        <div className="mt-2 grid gap-2">
          {Object.entries(STICK_CHOICES).map(([key,options]) => <label className="grid gap-1" key={key}>
            <span>{STICK_LABELS[key]}</span>
            <select aria-label={STICK_LABELS[key]} disabled={disabled} className="rounded border border-line bg-bg px-2 py-1.5 text-fg"
              value={String(el[key] ?? "")} onChange={(e) => onCharacter({style:"story",[key]:e.target.value || undefined})}>
              <option value="">Mặc định</option>
              {options.map((v) => <option key={v} value={v}>{v.replace(/_/g," ")}</option>)}
            </select>
          </label>)}
          <label className="grid gap-1"><span>Kích thước (px)</span><input type="number" min="100" max="1050" className="rounded border border-line bg-bg px-2 py-1.5" disabled={disabled} value={Number(el.h??600)} onChange={(e)=>{const h=Number(e.target.value);if(h>=100&&h<=1050)onCharacter({h});}}/></label>
          <label className="grid gap-1"><span>ID nhân vật</span><input className="rounded border border-line bg-bg px-2 py-1.5" disabled={disabled} value={String(el.character_id??"")} onChange={(e)=>onCharacter({character_id:e.target.value})}/></label>
        </div>
      </details>}
      </li>
  );
}

function VoicePreview({ projectId, index, disabled }: { projectId: string; index: number; disabled: boolean }) {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const audio = useRef<HTMLAudioElement | null>(null);
  useEffect(() => {
    audio.current?.pause();
    setState("idle");
  }, [index]);
  useEffect(() => () => audio.current?.pause(), []);

  const toggle = async () => {
    if (state === "playing") {
      audio.current?.pause();
      return setState("idle");
    }
    setState("loading");
    try {
      const { url } = await api.voice(projectId, index);
      audio.current?.pause();
      const a = new Audio(url);
      a.onended = () => setState("idle");
      audio.current = a;
      await a.play();
      setState("playing");
    } catch (e) {
      toast.error("Không tạo được giọng đọc", { description: (e as Error).message });
      setState("idle");
    }
  };
  return (
    <Tip label={disabled ? "Lưu thay đổi trước khi nghe thử" : "Đọc thử lời của cảnh này"}>
      <span className="self-start">
        <Button variant="secondary" size="sm" onClick={toggle} disabled={disabled || state === "loading"}>
          {state === "playing" ? <Pause /> : <Play />}
          {state === "loading" ? "Đang tạo giọng…" : state === "playing" ? "Dừng" : "Nghe thử"}
        </Button>
      </span>
    </Tip>
  );
}

function TagInput({ value, onChange, disabled }: { value: string[]; onChange: (v: string[]) => void; disabled?: boolean }) {
  const [text, setText] = useState("");
  const add = () => {
    const t = text.trim();
    if (t && !value.includes(t)) onChange([...value, t]);
    setText("");
  };
  return (
    <div className="flex min-h-9 flex-wrap items-center gap-1.5 rounded border border-line bg-bg/60 p-1.5 focus-within:border-brand focus-within:shadow-glow">
      {value.map((k) => (
        <span key={k} className="inline-flex h-6 items-center gap-1 rounded-sm bg-brand/15 pl-2 pr-1 text-xs font-medium text-brand">
          {k}
          <button
            type="button"
            disabled={disabled}
            onClick={() => onChange(value.filter((x) => x !== k))}
            className="grid size-4 place-items-center rounded-sm hover:bg-brand/20"
            aria-label={`Bỏ từ khoá ${k}`}
          >
            <X className="size-3" />
          </button>
        </span>
      ))}
      <input
        value={text}
        disabled={disabled}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === ",") {
            e.preventDefault();
            add();
          } else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
        }}
        onBlur={add}
        placeholder={value.length ? "" : "Gõ từ khoá rồi Enter"}
        className="h-6 min-w-[100px] flex-1 bg-transparent px-1 text-sm outline-none placeholder:text-fg-3"
        aria-label="Thêm từ khoá"
      />
    </div>
  );
}

function JsonDialog({
  open,
  onOpenChange,
  elements,
  onApply,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  elements: Element[];
  onApply: (els: Element[]) => void;
}) {
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (open) {
      setText(JSON.stringify(elements, null, 2));
      setErr(null);
    }
  }, [open, elements]);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="Chỉnh hình vẽ của cảnh" description="Vị trí, kích thước, loại hình và chữ gợi ý (cue). Khung hình 1080×1920, vùng vẽ y 150–1380.">
        <div className="flex min-h-0 flex-1 flex-col gap-3 p-6">
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            spellCheck={false}
            className="min-h-[360px] flex-1 font-mono text-xs leading-5"
            aria-label="JSON hình vẽ"
          />
          {err && <p className="text-xs text-danger">JSON chưa hợp lệ: {err}</p>}
        </div>
        <div className="flex justify-end gap-2 border-t border-line px-6 py-4">
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Huỷ
          </Button>
          <Button
            variant="primary"
            onClick={() => {
              try {
                const v = JSON.parse(text);
                if (!Array.isArray(v)) throw new Error("cần một mảng các hình");
                onApply(v);
                onOpenChange(false);
              } catch (e) {
                setErr((e as Error).message);
              }
            }}
          >
            Áp dụng
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function ProjectPanel({ project: p, config, tts, canEdit, onSettings, onOpenSettings }: Parameters<typeof Inspector>[0]) {
  const [choice, setChoice] = useState<TtsChoice>(tts);
  const [header, setHeader] = useState(p.settings.header);
  useEffect(() => setChoice(tts), [tts.provider, tts.voice, tts.speed]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => setHeader(p.settings.header), [p.settings.header]);
  const changed = choice.provider !== tts.provider || choice.voice !== tts.voice || choice.speed !== tts.speed || header !== p.settings.header;
  const warnings = p.storyboard?.warnings ?? [];

  return (
    <div className="flex flex-col">
      <Section title="Giọng đọc">
        {tts.provider === "own" ? (
          <p className="rounded-md bg-raised px-3 py-2.5 text-sm text-fg-2">Dùng giọng trong file ghi âm bạn đã tải lên.</p>
        ) : (
          <>
            <VoicePicker config={config} value={choice} onChange={setChoice} onOpenSettings={onOpenSettings} />
            <Field label="Tốc độ đọc">
              <SpeedSlider value={choice.speed} onChange={(speed) => setChoice({ ...choice, speed })} />
            </Field>
          </>
        )}
      </Section>
      <Section title="Khung hình">
        <Field label="Tốc độ khung hình">
          <Select value={String(p.settings.fps)} disabled={!canEdit} onValueChange={(v) => onSettings({fps:Number(v)})}>
            <SelectTrigger aria-label="FPS"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="30">30 FPS</SelectItem><SelectItem value="60">60 FPS</SelectItem></SelectContent>
          </Select>
        </Field>
        <Field label="Chất lượng khử răng cưa">
          <Select value={String(p.settings.scale)} disabled={!canEdit} onValueChange={(v) => onSettings({scale:Number(v)})}>
            <SelectTrigger aria-label="Render scale"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="1">1x · nhanh</SelectItem><SelectItem value="1.5">1.5x · cân bằng</SelectItem><SelectItem value="2">2x · mịn</SelectItem></SelectContent>
          </Select>
        </Field>
        <Field label="Tên series" htmlFor="hdr" hint="Hiện ở đầu mỗi khung hình">
          <Input id="hdr" value={header} disabled={!canEdit} onChange={(e) => setHeader(e.target.value)} placeholder="Chuyện của Minh • Phần 1" />
        </Field>
        <Field label="Khung video" hint="Ảnh bìa luôn là 1080 × 1920. Áp dụng ở lần dựng tiếp theo.">
          <Select value={frameOf(p)} disabled={!canEdit} onValueChange={(v) => onSettings({ frame: v as Frame })}>
            <SelectTrigger aria-label="Khung video">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {FRAMES.map((f) => (
                <SelectItem key={f.id} value={f.id} description={f.hint}>
                  {f.label} · {f.size}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
      </Section>
      {changed && (
        <div className="flex items-center justify-between gap-3 border-b border-line bg-raised px-4 py-3">
          <span className="text-xs text-fg-2">Áp dụng khi dựng lại video</span>
          <div className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={() => { setChoice(tts); setHeader(p.settings.header); }}>
              Bỏ
            </Button>
            <Button variant="primary" size="sm" disabled={!canEdit} onClick={() => onSettings({ tts: choice, header })}>
              Lưu
            </Button>
          </div>
        </div>
      )}
      <BrandSection project={p} canEdit={canEdit} onSettings={onSettings} />
      <FinishSection project={p} canEdit={canEdit} onSettings={onSettings} />
      {warnings.length > 0 && (
        <Section title={`Ghi chú bố cục · ${warnings.length}`}>
          <ul className="flex flex-col gap-2 text-xs text-warn">
            {warnings.map((w, i) => (
              <li key={i} className="rounded-sm bg-warn/10 px-2.5 py-2 leading-relaxed">
                {w}
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title="Ý tưởng ban đầu">
        <p className="whitespace-pre-wrap text-sm leading-relaxed text-fg-2">{p.prompt}</p>
      </Section>
    </div>
  );
}

function BrandSection({
  project: p,
  canEdit,
  onSettings,
}: {
  project: Project;
  canEdit: boolean;
  onSettings: (b: SettingsPatch) => void;
}) {
  return (
    <BrandFields
      brand={p.settings.brand}
      watermark={p.settings.watermark}
      canEdit={canEdit}
      onChange={onSettings}
      Wrap={({ children }) => <Section title="Thương hiệu">{children}</Section>}
    />
  );
}

function FinishSection({
  project: p,
  canEdit,
  onSettings,
}: {
  project: Project;
  canEdit: boolean;
  onSettings: (b: { finish: FinishSettings }) => void;
}) {
  const f: FinishSettings = { ...DEFAULT_FINISH, ...(p.settings.finish ?? {}) };
  const [status, setStatus] = useState<{ available: boolean; reason: string | null } | null>(null);
  const [outro, setOutro] = useState(f.outro_text);
  const [uploading, setUploading] = useState(false);
  useEffect(() => {
    api.finishStatus().then(setStatus).catch(() => setStatus({ available: false, reason: "Không kiểm tra được" }));
  }, []);
  useEffect(() => setOutro(f.outro_text), [f.outro_text]);
  const set = (patch: Partial<FinishSettings>) => onSettings({ finish: { ...f, ...patch } });
  const off = !canEdit || (status !== null && !status.available);

  const rows: { key: "intro" | "transitions" | "outro"; label: string; hint: string }[] = [
    { key: "intro", label: "Mở đầu", hint: "Viết tay tên series và tiêu đề; làm hook chậm 1,6 giây" },
    { key: "transitions", label: "Chuyển cảnh", hint: "Mép giấy lướt qua xoá cảnh cũ" },
    { key: "outro", label: "Kết thúc", hint: "Lời mời theo dõi kèm mũi tên; video không còn loop" },
  ];
  return (
    <Section title="Hoàn thiện video">
      <label className="flex cursor-pointer items-center justify-between gap-4 py-2">
        <span className="min-w-0">
          <span className="block text-sm">Hiệu ứng âm thanh</span>
          <span className="block text-2xs text-fg-3">Tiếng ở vài khoảnh khắc đáng nhấn; chỉnh ở biểu tượng loa trong danh sách hình</span>
        </span>
        {/* tiếng trong từng cảnh không cần khâu hoàn thiện nên không khoá theo trạng thái máy */}
        <Switch checked={f.sfx} disabled={!canEdit} onCheckedChange={(v) => set({ sfx: v })} />
      </label>
      {status && !status.available && (
        <p className="rounded-md bg-warn/10 px-3 py-2.5 text-xs leading-relaxed text-warn">
          Chưa dùng được trên máy này: {status.reason} Video vẫn dựng bình thường, chỉ không có các hiệu ứng dưới đây.
        </p>
      )}
      <div className="flex flex-col">
        {rows.map((r) => (
          <label key={r.key} className="flex cursor-pointer items-center justify-between gap-4 py-2">
            <span className="min-w-0">
              <span className="block text-sm">{r.label}</span>
              <span className="block text-2xs text-fg-3">{r.hint}</span>
            </span>
            <Switch checked={f[r.key]} disabled={off} onCheckedChange={(v) => set({ [r.key]: v })} />
          </label>
        ))}
      </div>
      {f.outro && (
        <Field label="Lời kết" htmlFor="outro-text">
          <Input
            id="outro-text"
            value={outro}
            disabled={off}
            onChange={(e) => setOutro(e.target.value)}
            onBlur={() => outro.trim() && outro !== f.outro_text && set({ outro_text: outro.trim() })}
          />
        </Field>
      )}
      <Field label="Nhạc nền" hint="Tự giảm âm lượng khi có lời đọc. Dùng nhạc bạn có quyền sử dụng.">
        {f.music ? (
          <div className="flex h-9 items-center justify-between gap-2 rounded border border-line bg-bg/60 pl-3 pr-1">
            <span className="truncate text-sm text-fg-2">Đã chọn nhạc nền</span>
            <Button variant="ghost" size="sm" className="h-7" disabled={off} onClick={() => set({ music: null })}>
              Bỏ nhạc
            </Button>
          </div>
        ) : (
          <FileDrop
            kind="audio"
            accept=".mp3,.wav,.m4a,.aac,.ogg,.flac"
            file={null}
            title={uploading ? "Đang tải nhạc lên…" : "Chọn file nhạc"}
            hint="MP3, WAV, M4A…"
            onFile={async (file) => {
              if (!file || off) return;
              setUploading(true);
              try {
                const r = await api.uploadMusic(p.id, file);
                set({ music: r.path });
              } catch (e) {
                toast.error("Không tải được nhạc", { description: (e as Error).message });
              } finally {
                setUploading(false);
              }
            }}
          />
        )}
      </Field>
      <p className="text-2xs text-fg-3">Áp dụng ở lần dựng tiếp theo.</p>
    </Section>
  );
}

function ExportPanel({ project: p, tts, config, videoUrl }: Parameters<typeof Inspector>[0]) {
  const provider = config?.tts.providers.find((x) => x.id === tts.provider);
  const voice = provider?.voices.find((v) => v.id === tts.voice)?.label ?? tts.voice;
  const rows: [string, React.ReactNode][] = [
    ["Số cảnh", p.storyboard?.shots.length ?? 0],
    ["Khung hình", (() => {
      const f = FRAMES.find((x) => x.id === frameOf(p))!;
      return `${f.size} · ${f.label.split(",")[0]}`;
    })()],
    ["Tốc độ khung", `${p.settings.fps} khung/giây`],
    ["Giọng đọc", provider ? `${provider.name} · ${voice}` : voice],
    ["Thời gian dựng", p.render?.elapsed ? formatDuration(p.render.elapsed) : "—"],
  ];
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex h-11 shrink-0 items-center border-b border-line px-4">
        <span className="text-sm font-semibold">Xuất video</span>
      </div>
      <div className="flex flex-col gap-5 p-4">
        <div className="flex items-center gap-4 rounded-md bg-raised p-4">
          <img src="/brand/done.svg" alt="" className="size-14" />
          <div>
            <p className="font-medium">Video đã sẵn sàng</p>
            <p className="text-xs text-fg-2">MP4, H.264 + AAC, đăng được TikTok, Reels, Shorts.</p>
          </div>
        </div>
        {p.render?.warning && <p className="rounded-md bg-warn/10 px-3 py-2.5 text-xs leading-relaxed text-warn">{p.render.warning}</p>}
        <dl className="flex flex-col">
          {rows.map(([k, v]) => (
            <div key={k} className="flex items-center justify-between gap-4 border-b border-line py-2.5 text-sm last:border-b-0">
              <dt className="shrink-0 whitespace-nowrap text-fg-2">{k}</dt>
              <dd className="text-right tabular">{v}</dd>
            </div>
          ))}
        </dl>
        <div className="flex flex-col gap-2">
          <Button variant="primary" size="lg" asChild>
            <a href={videoUrl} download={`${fileSlug(p.title || "")}.mp4`}>
              <Download /> Tải video MP4
            </a>
          </Button>
          <div className="flex items-center gap-3 rounded-md bg-raised p-2 pr-3">
            <img
              src={fileUrl(p.id, "thumbs/cover.jpg", p.thumbs_version ?? 0)}
              alt="Ảnh bìa"
              className="h-24 w-[54px] shrink-0 rounded-sm bg-paper object-cover"
            />
            <div className="flex min-w-0 flex-1 flex-col gap-1.5">
              <p className="text-sm">Ảnh bìa 1080 × 1920</p>
              <p className="text-2xs text-fg-3">Đã gắn sẵn trong file MP4. Chọn làm ảnh bìa khi đăng TikTok, Reels.</p>
              <Button variant="secondary" size="sm" className="self-start" asChild>
                <a href={fileUrl(p.id, "thumbs/cover.jpg", p.thumbs_version ?? 0)} download={`${fileSlug(p.title || "")}-anh-bia.jpg`}>
                  <Download /> Tải ảnh bìa
                </a>
              </Button>
            </div>
          </div>
          <Button variant="ghost" asChild>
            <a href={videoUrl} target="_blank" rel="noreferrer">
              <ExternalLink /> Mở trong thẻ mới
            </a>
          </Button>
        </div>
        <p className="text-xs leading-relaxed text-fg-3">
          Muốn đổi lời hoặc hình ở một cảnh: sửa ở mục Kịch bản rồi bấm Dựng lại. Cảnh có lời đọc không đổi sẽ dùng lại giọng đã tạo.
        </p>
      </div>
    </div>
  );
}
