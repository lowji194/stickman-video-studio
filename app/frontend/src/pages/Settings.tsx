import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Check, Pause, Play } from "lucide-react";
import { api, Config, TtsChoice, TtsProvider } from "@/api";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/fields";
import { Badge, Tabs, TabsList, TabsTrigger } from "@/components/ui/controls";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SpeedSlider, VoicePicker } from "@/components/VoicePicker";
import { cn } from "@/lib/utils";

type SectionProps = { config: Config; onSaved: (c: Config) => void };

/**
 * Các mục cài đặt, mỗi mục một tab (đường dẫn #/settings/<id>).
 * Thêm mục mới: thêm một phần tử vào đây.
 */
const SECTIONS: { id: string; label: string; description: string; Body: (p: SectionProps) => JSX.Element }[] = [
  { id: "voice", label: "Giọng đọc", description: "Nhà cung cấp giọng đọc, khoá API và giọng mặc định cho video mới.", Body: VoiceSettings },
  {
    id: "pronounce",
    label: "Cách đọc từ",
    description: "Claude tự phân tích cách đọc từng dự án; ở đây chỉ để sửa khi cần. Phụ đề vẫn giữ chữ gốc.",
    Body: PronounceSettings,
  },
  { id: "claude", label: "Viết kịch bản (Claude)", description: "Cách app gọi Claude để viết lời đọc và chia cảnh.", Body: ClaudeSettings },
];

export default function SettingsPage({
  tab,
  onTab,
  config,
  onSaved,
}: {
  tab: string;
  onTab: (tab: string) => void;
  config: Config | null;
  onSaved: (c: Config) => void;
}) {
  const current = SECTIONS.find((s) => s.id === tab) ?? SECTIONS[0];
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-[1240px] flex-col gap-5 px-6 pb-12 pt-4 max-md:px-4">
        <Tabs value={current.id} onValueChange={onTab}>
          <TabsList className="px-0">
            {SECTIONS.map((s) => (
              <TabsTrigger key={s.id} value={s.id}>
                {s.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <p className="-mt-1 text-sm text-fg-2">{current.description} Khoá API chỉ lưu trên máy này.</p>
        {config ? (
          <current.Body config={config} onSaved={onSaved} />
        ) : (
          <div className="h-64 animate-pulse rounded-lg border border-line bg-panel" />
        )}
      </div>
    </div>
  );
}

/* ---------------- Giọng đọc ---------------- */
function VoiceSettings({ config, onSaved }: SectionProps) {
  const providers = config.tts.providers;
  const [sel, setSel] = useState(providers[0]?.id);
  const p = providers.find((x) => x.id === sel);

  return (
    <div className="grid overflow-hidden rounded-lg border border-line bg-panel grid-cols-[272px_minmax(0,1fr)] max-lg:grid-cols-1">
      <div className="border-r border-line max-lg:border-b max-lg:border-r-0">
        <div className="flex h-12 items-center border-b border-line px-4">
          <h2 className="text-sm font-semibold">Nhà cung cấp</h2>
        </div>
        <div className="flex flex-col gap-0.5 p-2">
          {providers.map((x) => (
            <button
              key={x.id}
              onClick={() => setSel(x.id)}
              aria-current={x.id === sel}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-left transition-colors hover:bg-raised/70",
                x.id === sel && "bg-raised",
              )}
            >
              <span className={cn("size-2 shrink-0 rounded-full", x.configured ? "bg-ok" : "bg-line-strong")} aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{x.name}</span>
                <span className="block truncate text-2xs text-fg-3">
                  {x.configured ? "Đã kết nối" : "Chưa kết nối"}
                  {x.free ? " · miễn phí" : ""}
                </span>
              </span>
            </button>
          ))}
        </div>
        <DefaultVoice config={config} onSaved={onSaved} />
      </div>
      <div className="min-w-0">{p && <ProviderForm key={p.id} p={p} onSaved={onSaved} />}</div>
    </div>
  );
}

function DefaultVoice({ config, onSaved }: { config: Config; onSaved: (c: Config) => void }) {
  const [choice, setChoice] = useState<TtsChoice>(config.tts.default);
  const changed = JSON.stringify(choice) !== JSON.stringify(config.tts.default);
  return (
    <div className="flex flex-col gap-3 border-t border-line p-4">
      <p className="text-sm font-semibold">Giọng mặc định cho video mới</p>
      <VoicePicker config={config} value={choice} onChange={setChoice} />
      <SpeedSlider value={choice.speed} onChange={(speed) => setChoice({ ...choice, speed })} />
      <Button
        size="sm"
        variant={changed ? "primary" : "secondary"}
        disabled={!changed}
        onClick={async () => {
          try {
            onSaved(await api.saveTtsDefault(choice));
            toast.success("Đã đặt giọng mặc định");
          } catch (e) {
            toast.error((e as Error).message);
          }
        }}
      >
        Đặt làm mặc định
      </Button>
    </div>
  );
}

function ProviderForm({ p, onSaved }: { p: TtsProvider; onSaved: (c: Config) => void }) {
  const [values, setValues] = useState<Record<string, string>>(() => {
    const v: Record<string, string> = {};
    for (const f of p.fields) v[f.key] = p.values[f.key] ?? f.default ?? "";
    return v;
  });
  const [voice, setVoice] = useState(p.voices[0]?.id ?? p.values.voice_id ?? "");
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [playing, setPlaying] = useState(false);
  const audio = useRef<HTMLAudioElement | null>(null);
  useEffect(() => () => audio.current?.pause(), []);

  const missing = p.fields.filter((f) => f.required && !values[f.key] && !(f.type === "password" && p.secrets[f.key]));

  const save = async () => {
    setSaving(true);
    try {
      onSaved(await api.saveTtsProvider(p.id, values));
      toast.success(`Đã lưu kết nối ${p.name}`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const test = async () => {
    if (playing) {
      audio.current?.pause();
      return setPlaying(false);
    }
    setTesting(true);
    try {
      const r = await api.testTts({ provider: p.id, voice, speed: 1, values });
      const a = new Audio(r.url);
      a.onended = () => setPlaying(false);
      audio.current = a;
      await a.play();
      setPlaying(true);
      toast.success(`${p.name} hoạt động`, { description: `Đọc thử ${r.duration.toFixed(1)} giây.` });
    } catch (e) {
      toast.error(`${p.name} chưa dùng được`, { description: (e as Error).message });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 p-5">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-md font-semibold">{p.name}</h3>
          {p.free && <Badge tone="ok">Miễn phí</Badge>}
          <Badge tone={p.timestamps === "native" ? "brand" : "neutral"}>
            {p.timestamps === "native" ? "Khớp chữ chính xác" : "Khớp chữ ước lượng"}
          </Badge>
          {p.configured && (
            <Badge tone="ok">
              <Check className="size-3" /> Đã kết nối
            </Badge>
          )}
        </div>
        <p className="max-w-[60ch] text-sm text-fg-2">{p.description}</p>
        {p.timestamps === "estimated" && (
          <p className="max-w-[60ch] text-xs text-fg-3">
            Nhà cung cấp này không trả mốc thời gian từng chữ; app tự ước lượng từ khoảng lặng trong giọng đọc, hình có thể lệch lời vài phần mười giây.
          </p>
        )}
      </div>

      {p.fields.length > 0 && (
        <div className="grid grid-cols-2 gap-4 max-md:grid-cols-1">
          {p.fields.map((f) => (
            <Field
              key={f.key}
              label={
                <>
                  {f.label}
                  {f.required && <span className="text-danger"> *</span>}
                </>
              }
              htmlFor={`f-${f.key}`}
              hint={f.help}
              className={f.type === "password" ? "col-span-2 max-md:col-span-1" : undefined}
            >
              {f.type === "select" ? (
                <Select value={values[f.key]} onValueChange={(v) => setValues({ ...values, [f.key]: v })}>
                  <SelectTrigger id={`f-${f.key}`}>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {f.options?.map((o) => (
                      <SelectItem key={o.value} value={o.value}>
                        {o.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  id={`f-${f.key}`}
                  type={f.type === "password" ? "password" : "text"}
                  autoComplete="off"
                  value={values[f.key]}
                  onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
                  placeholder={f.type === "password" && p.secrets[f.key] ? `Đã lưu (${p.secrets[f.key]}) — để trống nếu giữ nguyên` : f.default}
                />
              )}
            </Field>
          ))}
        </div>
      )}

      <div className="flex flex-col gap-3 rounded-lg border border-line bg-bg/40 p-4">
        <p className="text-sm font-semibold">Kiểm tra kết nối</p>
        <div className="flex items-end gap-3 max-md:flex-col max-md:items-stretch">
          <Field label="Giọng đọc thử" className="flex-1">
            {p.voices.length > 0 ? (
              <Select value={voice} onValueChange={setVoice}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {p.voices.map((v) => (
                    <SelectItem key={v.id} value={v.id} description={v.gender}>
                      {v.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <Input value={voice} onChange={(e) => setVoice(e.target.value.trim())} placeholder={p.voice_field_hint || "Mã giọng"} />
            )}
          </Field>
          <Button onClick={test} disabled={testing || missing.length > 0 || !voice}>
            {playing ? <Pause /> : <Play />}
            {testing ? "Đang đọc thử…" : playing ? "Dừng" : "Đọc thử “Xin chào”"}
          </Button>
        </div>
      </div>

      {p.fields.length > 0 && (
        <div className="flex items-center justify-end gap-3 border-t border-line pt-4">
          {missing.length > 0 && <span className="text-xs text-fg-3">Còn thiếu: {missing.map((f) => f.label).join(", ")}</span>}
          <Button variant="primary" onClick={save} disabled={saving || missing.length > 0}>
            {saving ? "Đang lưu…" : "Lưu kết nối"}
          </Button>
        </div>
      )}
    </div>
  );
}

/* ---------------- Cách đọc từ ---------------- */
function PronounceSettings({ config, onSaved }: SectionProps) {
  const [text, setText] = useState(config.tts.lexicon);
  const [sample, setSample] = useState("Minh lướt TikTok 8 tiếng, chạy quảng cáo 1.000 đô cho AI.");
  const [spoken, setSpoken] = useState("");
  const [busy, setBusy] = useState<"" | "save" | "listen">("");
  const audio = useRef<HTMLAudioElement | null>(null);
  useEffect(() => () => audio.current?.pause(), []);
  const changed = text !== config.tts.lexicon;

  // lưu trước (nếu có sửa) để xem trước / nghe thử dùng đúng từ điển đang gõ
  const saveIfChanged = async () => {
    if (changed) onSaved(await api.saveLexicon(text));
  };

  const preview = async () => {
    try {
      await saveIfChanged();
      setSpoken((await api.pronounce(sample)).spoken);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const listen = async () => {
    const d = config.tts.default;
    setBusy("listen");
    try {
      await saveIfChanged();
      setSpoken((await api.pronounce(sample)).spoken);
      const r = await api.testTts({ provider: d.provider, voice: d.voice, speed: d.speed, text: sample });
      audio.current?.pause();
      audio.current = new Audio(r.url);
      await audio.current.play();
    } catch (e) {
      toast.error("Không đọc thử được", { description: (e as Error).message });
    } finally {
      setBusy("");
    }
  };

  return (
    <section className="max-w-[760px] rounded-lg border border-line bg-panel">
      <div className="flex h-12 items-center border-b border-line px-5">
        <h2 className="text-sm font-semibold">Từ điển cách đọc</h2>
      </div>
      <div className="flex flex-col gap-6 p-5">
        <p className="text-sm text-fg-2">
          Không cần điền gì ở đây. Khi bạn chốt lời và tạo hình (và trước khi đọc giọng, nếu lời có từ mới), Claude
          tự đọc cả kịch bản, tìm từ tiếng Anh, tên riêng, chữ viết tắt (Marketing, Netflix, KOL…) rồi viết cách đọc
          tiếng Việt cho từng từ theo ngữ cảnh; chữ số (1.000, 8h30, 50%) app tự đọc thành chữ. Chỉ khi nghe thấy một
          từ vẫn đọc chưa đúng ý thì mới ghi nó vào đây: từ điển này được ưu tiên hơn cách Claude chọn.
        </p>
        <Field
          label="Từ bạn muốn sửa (không bắt buộc)"
          htmlFor="lex"
          hint="Mỗi dòng một từ: từ = cách đọc. Viết thường thì khớp mọi kiểu hoa/thường; có chữ hoa (AI) thì chỉ khớp đúng như vậy. Muốn giữ nguyên một từ thì ghi nó = chính nó."
        >
          <Textarea
            id="lex"
            rows={8}
            spellCheck={false}
            className="font-mono text-sm"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={"marketing = ma két tinh\nNetflix = nét phờ líc\nNASA = na sa"}
          />
        </Field>
        <div className="flex flex-col gap-2">
          <p className="text-sm font-semibold">Thử một câu</p>
          <Input value={sample} onChange={(e) => setSample(e.target.value)} />
          {spoken && (
            <p className="rounded-md border border-line bg-raised px-3 py-2 text-sm">
              <span className="text-fg-2">Gửi sang giọng đọc: </span>
              {spoken}
            </p>
          )}
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={preview}>
              Xem cách đọc
            </Button>
            <Button size="sm" variant="secondary" disabled={busy === "listen"} onClick={listen}>
              <Play className="size-3.5" />
              {busy === "listen" ? "Đang đọc…" : "Nghe bằng giọng mặc định"}
            </Button>
          </div>
        </div>
        <div className="flex justify-end">
          <Button
            variant="primary"
            disabled={!changed || busy === "save"}
            onClick={async () => {
              setBusy("save");
              try {
                onSaved(await api.saveLexicon(text));
                toast.success("Đã lưu từ điển cách đọc", {
                  description: "Câu nào có từ vừa sửa sẽ được đọc lại ở lần dựng tới.",
                });
              } catch (e) {
                toast.error((e as Error).message);
              } finally {
                setBusy("");
              }
            }}
          >
            Lưu
          </Button>
        </div>
      </div>
    </section>
  );
}

/* ---------------- Claude ---------------- */
function ClaudeSettings({ config, onSaved }: SectionProps) {
  const c = config.claude;
  const [provider, setProvider] = useState(c.provider);
  const [model, setModel] = useState(c.model);
  const [key, setKey] = useState("");
  const hasCli = c.available.includes("cli");
  const options = [
    { value: "auto", title: "Tự chọn", body: "Dùng API key nếu đã nhập, nếu không thì dùng Claude Code trên máy." },
    {
      value: "cli",
      title: "Claude Code trên máy này",
      body: hasCli ? "Dùng tài khoản Claude Code đang đăng nhập. Không cần API key." : "Chưa tìm thấy Claude Code trên máy.",
      disabled: !hasCli,
    },
    { value: "api", title: "Anthropic API key", body: "Tính phí theo lượt dùng trên tài khoản Anthropic của bạn." },
  ];
  return (
    <section className="max-w-[760px] rounded-lg border border-line bg-panel">
      <div className="flex h-12 items-center border-b border-line px-5">
        <h2 className="text-sm font-semibold">Cách gọi Claude</h2>
      </div>
      <div className="flex flex-col gap-6 p-5">
        <div role="radiogroup" aria-label="Cách gọi Claude" className="flex flex-col gap-2">
          {options.map((o) => (
            <button
              key={o.value}
              role="radio"
              aria-checked={provider === o.value}
              disabled={o.disabled}
              onClick={() => setProvider(o.value)}
              className={cn(
                "flex items-start gap-3 rounded-lg border border-line px-4 py-3 text-left transition-colors hover:border-line-strong disabled:opacity-40",
                provider === o.value && "border-brand/60 bg-brand/[0.07]",
              )}
            >
              <span
                className={cn(
                  "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border-2",
                  provider === o.value ? "border-brand" : "border-line-strong",
                )}
              >
                {provider === o.value && <span className="size-1.5 rounded-full bg-brand" />}
              </span>
              <span>
                <span className="block text-sm font-medium">{o.title}</span>
                <span className="block text-xs text-fg-2">{o.body}</span>
              </span>
            </button>
          ))}
        </div>
        <div className="flex flex-col gap-2">
          <p className="text-sm font-semibold">Model</p>
          <p className="-mt-1 text-xs text-fg-2">
            Giá niêm yết của Anthropic, USD cho mỗi 1 triệu token (vào / ra). Mỗi dự án hiện số token và tiền đã dùng
            trong mục Chi phí; dùng Claude Code bằng gói đăng ký thì đây là số quy đổi, không bị trừ tiền thật.
          </p>
          <div role="radiogroup" aria-label="Model" className="grid grid-cols-2 gap-2 max-md:grid-cols-1">
            {c.models.map((m) => (
              <button
                key={m.id}
                role="radio"
                aria-checked={model === m.id}
                onClick={() => setModel(m.id)}
                className={cn(
                  "flex items-start gap-3 rounded-lg border border-line px-4 py-3 text-left transition-colors hover:border-line-strong",
                  model === m.id && "border-brand/60 bg-brand/[0.07]",
                )}
              >
                <span
                  className={cn(
                    "mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border-2",
                    model === m.id ? "border-brand" : "border-line-strong",
                  )}
                >
                  {model === m.id && <span className="size-1.5 rounded-full bg-brand" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-medium">{m.label}</span>
                    <span className="font-mono text-2xs text-fg-2">
                      ${m.price.in} / ${m.price.out}
                    </span>
                  </span>
                  <span className="block text-xs text-fg-2">{m.hint}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
        <Field label="Anthropic API key" htmlFor="ak" hint="Lưu trong app/data/config.json trên máy này.">
          <Input
            id="ak"
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder={c.api_key_set ? `Đã lưu (${c.api_key_hint}) — để trống nếu giữ nguyên` : "sk-ant-…"}
          />
        </Field>
        <div className="flex justify-end">
          <Button
            variant="primary"
            onClick={async () => {
              try {
                onSaved(await api.saveClaude({ provider, model, ...(key ? { api_key: key } : {}) }));
                setKey("");
                toast.success("Đã lưu cài đặt Claude");
              } catch (e) {
                toast.error((e as Error).message);
              }
            }}
          >
            Lưu
          </Button>
        </div>
      </div>
    </section>
  );
}
