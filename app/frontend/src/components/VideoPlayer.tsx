import { useEffect, useRef, useState } from "react";
import { Maximize, Pause, Play, RotateCcw, Volume2, VolumeX } from "lucide-react";
import { Slider } from "@/components/ui/controls";
import { Tip } from "@/components/ui/overlays";
import { clock } from "@/api";
import { cn } from "@/lib/utils";

/** Trình phát video của app (thay thanh điều khiển gốc của trình duyệt).
 *  Bấm vào hình hoặc phím cách để phát/dừng; ← → tua 5 giây; M tắt/bật tiếng. */
export default function VideoPlayer({
  src,
  poster,
  className,
  label,
}: {
  src: string;
  poster?: string;
  className?: string;
  label: string;
}) {
  const v = useRef<HTMLVideoElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [t, setT] = useState(0);
  const [dur, setDur] = useState(0);
  const [muted, setMuted] = useState(false);
  const [ended, setEnded] = useState(false);
  const [seeking, setSeeking] = useState(false);

  useEffect(() => {
    setPlaying(false);
    setT(0);
    setEnded(false);
  }, [src]);

  const toggle = () => {
    const el = v.current;
    if (!el) return;
    if (el.paused) void el.play().catch(() => setPlaying(false));
    else el.pause();
  };
  const seek = (x: number) => {
    if (v.current) v.current.currentTime = Math.max(0, Math.min(dur, x));
    setT(x);
  };
  const toggleMute = () => {
    if (v.current) v.current.muted = !v.current.muted;
    setMuted((m) => !m);
  };
  const fullscreen = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void box.current?.requestFullscreen?.();
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.target !== e.currentTarget) return;           // phím trong slider/nút do chúng tự xử lý
    if (e.key === " " || e.key === "k") toggle();
    else if (e.key === "ArrowLeft") seek(t - 5);
    else if (e.key === "ArrowRight") seek(t + 5);
    else if (e.key === "m") toggleMute();
    else if (e.key === "f") fullscreen();
    else return;
    e.preventDefault();
  };

  return (
    <div
      ref={box}
      tabIndex={0}
      onKeyDown={onKey}
      aria-label={label}
      className={cn("group/player relative size-full overflow-hidden bg-black focus:outline-none", className)}
    >
      <video
        ref={v}
        src={src}
        poster={poster}
        playsInline
        className="size-full cursor-pointer object-contain"
        onClick={toggle}
        onPlay={() => {
          setPlaying(true);
          setEnded(false);
        }}
        onPause={() => setPlaying(false)}
        onEnded={() => setEnded(true)}
        onLoadedMetadata={(e) => setDur(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => !seeking && setT(e.currentTarget.currentTime)}
      />

      {!playing && (
        <button
          onClick={toggle}
          aria-label={ended ? "Xem lại" : "Phát"}
          className="absolute left-1/2 top-1/2 grid size-16 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-black/55 text-white backdrop-blur-sm transition-transform hover:scale-105"
        >
          {ended ? <RotateCcw className="size-7" /> : <Play className="ml-1 size-7 fill-current" />}
        </button>
      )}

      <div
        className={cn(
          "absolute inset-x-0 bottom-0 flex flex-col gap-1 bg-gradient-to-t from-black/80 via-black/40 to-transparent px-3 pb-2.5 pt-8 text-white transition-opacity duration-200",
          playing ? "opacity-0 group-hover/player:opacity-100 group-focus-within/player:opacity-100" : "opacity-100",
        )}
      >
        <Slider
          aria-label="Vị trí phát"
          min={0}
          max={dur || 1}
          step={0.05}
          value={[Math.min(t, dur || 1)]}
          onValueChange={([x]) => {
            setSeeking(true);
            seek(x);
          }}
          onValueCommit={() => setSeeking(false)}
        />
        <div className="flex items-center gap-1">
          <IconBtn label={playing ? "Dừng" : "Phát"} onClick={toggle}>
            {playing ? <Pause className="fill-current" /> : <Play className="fill-current" />}
          </IconBtn>
          <IconBtn label={muted ? "Bật tiếng" : "Tắt tiếng"} onClick={toggleMute}>
            {muted ? <VolumeX /> : <Volume2 />}
          </IconBtn>
          <span className="ml-1 text-xs tabular text-white/85">
            {clock(t)} / {clock(dur)}
          </span>
          <span className="flex-1" />
          <IconBtn label="Toàn màn hình" onClick={fullscreen}>
            <Maximize />
          </IconBtn>
        </div>
      </div>
    </div>
  );
}

function IconBtn({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <Tip label={label}>
      <button
        onClick={onClick}
        aria-label={label}
        className="grid size-8 place-items-center rounded text-white/90 transition-colors hover:bg-white/15 hover:text-white [&_svg]:size-4"
      >
        {children}
      </button>
    </Tip>
  );
}
