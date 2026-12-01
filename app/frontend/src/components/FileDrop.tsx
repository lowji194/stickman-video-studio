import { useRef, useState } from "react";
import { FileAudio, FileText, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Ô chọn file có kéo-thả; hiện tên file đã chọn và nút bỏ chọn */
export function FileDrop({
  accept,
  file,
  onFile,
  title,
  hint,
  kind,
}: {
  accept: string;
  file: File | null;
  onFile: (f: File | null) => void;
  title: string;
  hint: string;
  kind: "text" | "audio";
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const Icon = kind === "audio" ? FileAudio : FileText;

  if (file) {
    return (
      <div className="flex h-[72px] items-center gap-3 rounded-md border border-line bg-bg/60 px-4">
        <span className="grid size-9 shrink-0 place-items-center rounded-sm bg-brand/15 text-brand">
          <Icon className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{file.name}</p>
          <p className="text-xs text-fg-3 tabular">{(file.size / 1024 / 1024).toFixed(file.size > 1e6 ? 1 : 2)} MB</p>
        </div>
        <button
          type="button"
          onClick={() => onFile(null)}
          className="grid size-8 place-items-center rounded text-fg-3 transition-colors hover:bg-hover hover:text-fg"
          aria-label={`Bỏ ${file.name}`}
        >
          <X className="size-4" />
        </button>
      </div>
    );
  }

  return (
    <button
      type="button"
      onClick={() => input.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const f = e.dataTransfer.files[0];
        if (f) onFile(f);
      }}
      className={cn(
        "flex h-[72px] w-full items-center gap-3 rounded-md border border-dashed border-line-strong px-4 text-left transition-colors hover:border-brand/60 hover:bg-hover/40",
        over && "border-brand bg-brand/[0.06]",
      )}
    >
      <span className="grid size-9 shrink-0 place-items-center rounded-sm bg-raised text-fg-2">
        <Upload className="size-4" />
      </span>
      <span className="min-w-0">
        <span className="block text-sm font-medium">{title}</span>
        <span className="block truncate text-xs text-fg-3">{hint}</span>
      </span>
      <input
        ref={input}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
    </button>
  );
}
