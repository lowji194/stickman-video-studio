import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { FileText, PenLine } from "lucide-react";
import { api, TtsChoice } from "@/api";
import { FileDrop } from "@/components/FileDrop";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/fields";
import { Segmented } from "@/components/ui/controls";
import VideoPlayer from "@/components/VideoPlayer";
import { SpeedSlider, VoicePicker } from "@/components/VoicePicker";
import type { ComposerProps } from "@/kinds";

const DURATIONS = [
  { value: "30", label: "30 giây" },
  { value: "60", label: "1 phút" },
  { value: "120", label: "2 phút" },
  { value: "180", label: "3 phút" },
];

const IDEAS = [
  "Minh, 27 tuổi, sáng nào cũng viết ra 12 việc nhưng tối vẫn chưa xong việc nào. Kết thúc bằng một mẹo nhỏ giúp Minh thay đổi.",
  "Tuấn nhận lương tháng đầu 10 triệu, tiêu sạch trong một tuần vì mua sắm online, rồi học được quy tắc chia tiền 50-30-20.",
  "Lan, sinh viên năm ba, lần đầu đi phỏng vấn xin việc và bị hỏi một câu không ngờ tới.",
];

const reducedMotion = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Khung tạo video vẽ tay ở trang chủ: từ ý tưởng (Claude viết kịch bản) hoặc từ phụ đề SRT. */
export default function Composer({ config, onCreated, onOpenSettings }: ComposerProps) {
  const [prompt, setPrompt] = useState("");
  const [duration, setDuration] = useState("60");
  const [header, setHeader] = useState("");
  const [tts, setTts] = useState<TtsChoice>({ provider: "edge", voice: "vi-VN-NamMinhNeural", speed: 1 });
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<"idea" | "srt">("idea");
  const [srtFile, setSrtFile] = useState<File | null>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (config) setTts(config.tts.default);
  }, [config]);

  const noClaude = config !== null && config.claude.available.length === 0;
  const claudeLabel = !config
    ? ""
    : config.claude.available.includes("api") && config.claude.provider !== "cli"
      ? "Claude API"
      : config.claude.available.includes("cli")
        ? "Claude Code trên máy"
        : "Chưa kết nối Claude";

  const canSubmit = !busy && !noClaude && (source === "idea" ? !!prompt.trim() : !!srtFile);
  const ownAudio = source === "srt" && !!audioFile;

  const submit = async () => {
    setBusy(true);
    try {
      let p;
      if (source === "srt" && srtFile) {
        const srt = await api.upload(srtFile);
        const audio = audioFile ? await api.upload(audioFile) : null;
        p = await api.importProject({ srt: srt.id, audio: audio?.id ?? null, topic: prompt, header, tts });
      } else {
        p = await api.create({ prompt, duration: Number(duration), header, tts });
      }
      onCreated(p.id);
    } catch (e) {
      toast.error("Không tạo được dự án", { description: (e as Error).message });
      setBusy(false);
    }
  };

  return (
    <section className="grid grid-cols-[minmax(0,1fr)_272px] items-start gap-8 max-lg:grid-cols-1">
      <div className="flex flex-col gap-6">
        <header className="flex flex-col gap-2">
          <h1 className="text-xl font-semibold">Kể một câu chuyện, nhận về một video vẽ tay</h1>
          <p className="max-w-[68ch] text-sm text-fg-2">
            Claude viết lời đọc và chia cảnh. Bạn duyệt từng cảnh, sau đó app đọc lời, vẽ từng nét và dựng thành video
            9:16 1080×1920 (chuẩn TikTok) kèm ảnh bìa.
          </p>
        </header>

        <form
          className="rounded-lg border border-line bg-panel"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSubmit) submit();
          }}
        >
          <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-3">
            <Segmented
              ariaLabel="Bắt đầu từ"
              value={source}
              onChange={setSource}
              options={[
                { value: "idea", label: <><PenLine className="size-3.5" />Từ ý tưởng</> },
                { value: "srt", label: <><FileText className="size-3.5" />Từ phụ đề SRT</> },
              ]}
            />
            <span className="text-xs text-fg-3 max-md:hidden">
              {source === "idea" ? "Claude viết lời đọc và chia cảnh" : "Giữ nguyên lời trong phụ đề, Claude vẽ hình"}
            </span>
          </div>

          {source === "srt" && (
            <div className="grid grid-cols-2 gap-4 px-5 pt-5 max-md:grid-cols-1">
              <Field label="Phụ đề (bắt buộc)">
                <FileDrop kind="text" accept=".srt" file={srtFile} onFile={setSrtFile} title="Chọn file .srt" hint="Kéo thả vào đây hoặc bấm để chọn" />
              </Field>
              <Field label="Ghi âm của bạn (tuỳ chọn)">
                <FileDrop
                  kind="audio"
                  accept=".mp3,.wav,.m4a,.aac,.ogg,.flac"
                  file={audioFile}
                  onFile={setAudioFile}
                  title="Chọn file ghi âm"
                  hint="Có ghi âm thì hình vẽ theo đúng giọng bạn"
                />
              </Field>
            </div>
          )}

          <div className="flex flex-col gap-3 p-5">
            <Field
              label={source === "idea" ? "Ý tưởng" : "Chủ đề và ghi chú cho hình vẽ (tuỳ chọn)"}
              htmlFor="idea"
              aside={`${prompt.length} ký tự`}
            >
              <Textarea
                id="idea"
                ref={area}
                rows={source === "idea" ? 6 : 3}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) e.currentTarget.form?.requestSubmit();
                }}
                placeholder={
                  source === "idea"
                    ? "Nhân vật là ai, chuyện gì xảy ra, kết thúc ra sao. Vài câu là đủ."
                    : "Ví dụ: nhân vật chính là Minh, 27 tuổi, nhân viên văn phòng. Ưu tiên hình đồ vật hơn chữ."
                }
                className="border-transparent bg-bg/40 px-4 py-3 text-md"
                autoFocus
              />
            </Field>
            {source === "idea" && (
            <div className="flex flex-wrap gap-2">
              {IDEAS.map((idea, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => {
                    setPrompt(idea);
                    area.current?.focus();
                  }}
                  className="max-w-[340px] truncate rounded border border-line bg-bg/40 px-2.5 py-1 text-xs text-fg-2 transition-colors hover:border-line-strong hover:text-fg"
                  title={idea}
                >
                  {idea}
                </button>
              ))}
            </div>
            )}
          </div>

          <div className="grid grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)] gap-5 border-t border-line p-5 max-md:grid-cols-1">
            <Field label="Thời lượng">
              {source === "idea" ? (
                <Segmented ariaLabel="Thời lượng" value={duration} onChange={setDuration} options={DURATIONS} />
              ) : (
                <p className="flex h-9 items-center text-sm text-fg-2">Theo phụ đề</p>
              )}
            </Field>
            <Field label="Giọng đọc" htmlFor="voice">
              {ownAudio ? (
                <p className="flex h-9 items-center rounded border border-line bg-bg/60 px-3 text-sm text-fg-2">Giọng trong file ghi âm</p>
              ) : (
                <VoicePicker id="voice" config={config} value={tts} onChange={setTts} onOpenSettings={() => onOpenSettings("voice")} />
              )}
            </Field>
            <Field label="Tên series" htmlFor="series" hint="Hiện ở đầu mỗi khung hình">
              <Input id="series" value={header} onChange={(e) => setHeader(e.target.value)} placeholder="Chuyện của Minh • Phần 1" />
            </Field>
            {!ownAudio && (
              <Field label="Tốc độ đọc" className="col-start-2 max-md:col-start-1">
                <SpeedSlider value={tts.speed} onChange={(speed) => setTts({ ...tts, speed })} />
              </Field>
            )}
          </div>

          <div className="flex items-center justify-between gap-4 border-t border-line px-5 py-4">
            <button
              type="button"
              onClick={() => onOpenSettings("claude")}
              className="flex items-center gap-2 rounded text-xs text-fg-2 transition-colors hover:text-fg"
            >
              <span className={`size-1.5 rounded-full ${noClaude ? "bg-danger" : "bg-ok"}`} aria-hidden />
              Viết kịch bản bằng {claudeLabel}
            </button>
            <div className="flex items-center gap-3">
              <span className="text-xs text-fg-3 max-sm:hidden">Ctrl + Enter</span>
              <Button type="submit" variant="primary" size="lg" disabled={!canSubmit} loading={busy}>
                <PenLine />
                {busy ? "Đang tạo dự án…" : source === "idea" ? "Viết kịch bản" : "Tạo phân cảnh"}
              </Button>
            </div>
          </div>
        </form>
      </div>

      <figure className="sticky top-8 flex flex-col gap-3 max-lg:hidden">
        <div className="relative overflow-hidden rounded-lg bg-paper ring-1 ring-line">
          {reducedMotion ? (
            <div className="aspect-[9/16] w-full">
              <VideoPlayer src="/sample.mp4" poster="/sample-poster.jpg" label="Video mẫu dựng bằng app" />
            </div>
          ) : (
            <video
              className="block aspect-[9/16] w-full object-cover"
              src="/sample.mp4"
              poster="/sample-poster.jpg"
              muted
              loop
              playsInline
              autoPlay
              aria-label="Video mẫu dựng bằng app"
            />
          )}
        </div>
        <figcaption className="text-center text-xs text-fg-3">Video mẫu · 4 cảnh · 21 giây</figcaption>
      </figure>
    </section>
  );
}
