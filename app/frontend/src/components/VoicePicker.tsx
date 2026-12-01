import { useMemo } from "react";
import { Config, TtsChoice } from "@/api";
import { Input } from "@/components/ui/fields";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/controls";

const SEP = "::";

/** Chọn nhà cung cấp + giọng đọc. Nhà cung cấp chưa cấu hình hiện mờ, kèm lối tắt mở cài đặt. */
export function VoicePicker({
  config,
  value,
  onChange,
  onOpenSettings,
  id,
}: {
  config: Config | null;
  value: TtsChoice;
  onChange: (v: TtsChoice) => void;
  onOpenSettings?: () => void;
  id?: string;
}) {
  const providers = config?.tts.providers ?? [];
  const current = providers.find((p) => p.id === value.provider);
  const freeText = current && current.voices.length === 0;

  return (
    <div className="flex flex-col gap-2">
      <Select
        value={freeText ? `${value.provider}${SEP}` : `${value.provider}${SEP}${value.voice}`}
        onValueChange={(v) => {
          if (v === "__settings") return onOpenSettings?.();
          const [provider, voice] = v.split(SEP);
          const p = providers.find((x) => x.id === provider);
          onChange({ ...value, provider, voice: voice || p?.values.voice_id || "" });
        }}
      >
        <SelectTrigger id={id}>
          <SelectValue placeholder="Chọn giọng đọc" />
        </SelectTrigger>
        <SelectContent>
          {providers.map((p, i) => (
            <SelectGroup key={p.id}>
              {i > 0 && <SelectSeparator />}
              <SelectLabel>
                {p.name}
                {p.free ? " · miễn phí" : ""}
                {!p.configured ? " · chưa cấu hình" : ""}
              </SelectLabel>
              {p.voices.length > 0 ? (
                p.voices.map((v) => (
                  <SelectItem key={v.id} value={`${p.id}${SEP}${v.id}`} disabled={!p.configured}>
                    {v.label} · {p.name.split(" (")[0]}
                  </SelectItem>
                ))
              ) : (
                <SelectItem value={`${p.id}${SEP}`} disabled={!p.configured} description={p.voice_field_hint}>
                  Giọng theo mã · {p.name.split(" (")[0]}
                </SelectItem>
              )}
            </SelectGroup>
          ))}
          {onOpenSettings && (
            <>
              <SelectSeparator />
              <SelectItem value="__settings">Kết nối thêm nhà cung cấp giọng…</SelectItem>
            </>
          )}
        </SelectContent>
      </Select>
      {freeText && (
        <Input
          value={value.voice}
          onChange={(e) => onChange({ ...value, voice: e.target.value.trim() })}
          placeholder={current?.voice_field_hint || "Mã giọng (voice ID)"}
          aria-label="Mã giọng"
        />
      )}
    </div>
  );
}

export function SpeedSlider({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const label = useMemo(() => `${value.toFixed(2).replace(/0$/, "")}×`, [value]);
  return (
    <div className="flex items-center gap-3">
      <Slider
        min={0.8}
        max={1.25}
        step={0.05}
        value={[value]}
        onValueChange={([v]) => onChange(Math.round(v * 100) / 100)}
        aria-label="Tốc độ đọc"
      />
      <span className="w-10 text-right text-xs text-fg-2 tabular">{label}</span>
    </div>
  );
}
