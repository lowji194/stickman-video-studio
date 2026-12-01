import { clock, Project } from "@/api";
import { cn } from "@/lib/utils";

/** Dòng thời gian: mỗi cảnh một khối, độ rộng theo thời lượng lời đọc */
export default function Timeline({
  project: p,
  durations,
  total,
  selected,
  onSelect,
}: {
  project: Project;
  durations: number[];
  total: number;
  selected: number;
  onSelect: (i: number) => void;
}) {
  if (!durations.length) return <div className="h-[76px] shrink-0 border-t border-line bg-panel" />;
  const rshots = p.render?.shots ?? [];
  const ticks = [];
  const step = total > 120 ? 30 : total > 50 ? 10 : 5;
  for (let s = 0; s <= total - step * 0.6; s += step) ticks.push(s);

  return (
    <footer className="flex h-[76px] shrink-0 flex-col gap-1.5 border-t border-line bg-panel px-4 pb-3 pt-2" aria-label="Dòng thời gian">
      <div className="relative h-4 text-2xs text-fg-3 tabular">
        {ticks.map((s) => (
          <span key={s} className="absolute -translate-x-1/2 first:translate-x-0" style={{ left: `${(s / total) * 100}%` }}>
            {clock(s)}
          </span>
        ))}
        <span className="absolute right-0">{clock(total)}</span>
      </div>
      <div className="flex min-h-0 flex-1 gap-[3px]">
        {durations.map((d, i) => {
          const r = rshots[i];
          const pct = r ? (r.status === "done" ? 100 : r.total ? (r.frame / r.total) * 100 : 0) : 0;
          return (
            <button
              key={i}
              onClick={() => onSelect(i)}
              aria-label={`Cảnh ${i + 1}, ${Math.round(d)} giây`}
              aria-current={i === selected}
              style={{ flexGrow: d, flexBasis: 0 }}
              className={cn(
                "relative min-w-[18px] overflow-hidden rounded-sm bg-raised text-left transition-colors hover:bg-hover",
                i === selected && "bg-hover shadow-[inset_0_0_0_1.5px_rgb(var(--brand))]",
              )}
            >
              {pct > 0 && (
                <span
                  className={cn("absolute inset-y-0 left-0 transition-[width] duration-300", r?.status === "done" ? "bg-ok/20" : "bg-brand/20")}
                  style={{ width: `${pct}%` }}
                />
              )}
              <span className="relative px-2 text-2xs font-semibold text-fg-2 tabular">{i + 1}</span>
            </button>
          );
        })}
      </div>
    </footer>
  );
}
