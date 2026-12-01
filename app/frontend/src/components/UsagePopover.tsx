import { Coins } from "lucide-react";
import type { UsageCall, UsageRun } from "@/api";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/overlays";

const MODEL_NAMES: Record<string, string> = {
  "claude-opus-5-5": "Opus 5.5",
  "claude-fable-5-1": "Fable 5.1",
  "claude-sonnet-5-5": "Sonnet 5.5",
  "claude-haiku-5-5": "Haiku 5.5",
};

export const usd = (v: number) => (v >= 0.1 ? `$${v.toFixed(2)}` : v >= 0.001 ? `$${v.toFixed(3)}` : `$${v.toFixed(4)}`);
const tok = (n: number) => (n >= 1000 ? `${(n / 1000).toFixed(n >= 100000 ? 0 : 1)}K` : `${n}`);
const model = (id: string) => MODEL_NAMES[id] ?? id;
/** token đầu vào gồm cả phần đọc/ghi cache */
const inputOf = (c: Pick<UsageCall, "input" | "cache_read" | "cache_write">) => c.input + c.cache_read + c.cache_write;

/** Nút "chi phí Claude" trên thanh trên của studio: tổng tiền của dự án, mở ra xem từng việc và từng lần gọi. */
export function UsagePopover({ usage }: { usage?: UsageRun[] }) {
  if (!usage?.length) return null;
  const total = usage.reduce((s, r) => s + r.cost, 0);
  const tin = usage.reduce((s, r) => s + inputOf(r), 0);
  const tout = usage.reduce((s, r) => s + r.output, 0);
  const cli = usage.some((r) => r.providers.includes("cli"));
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Chi phí Claude ${usd(total)}`}>
          <Coins /> <span className="font-mono tabular max-lg:hidden">{usd(total)}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[440px] p-0">
        <div className="flex items-baseline justify-between border-b border-line px-4 py-3">
          <p className="text-sm font-semibold">Chi phí Claude của dự án</p>
          <p className="font-mono text-md font-semibold tabular">{usd(total)}</p>
        </div>
        <p className="border-b border-line px-4 py-2 text-xs text-fg-2">
          {tok(tin)} token vào · {tok(tout)} token ra, qua {usage.length} lần làm việc. Giá niêm yết của Anthropic
          {cli ? "; dùng Claude Code bằng gói đăng ký thì đây là số quy đổi, không bị trừ thêm." : "."}
        </p>
        <div className="max-h-[360px] overflow-y-auto">
          {[...usage].reverse().map((r, i) => (
            <div key={r.at + i} className="border-b border-line px-4 py-3 last:border-b-0">
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-sm font-medium">{r.action}</p>
                <p className="font-mono text-sm tabular">{usd(r.cost)}</p>
              </div>
              <p className="text-2xs text-fg-3">
                {new Date(r.at).toLocaleString("vi-VN", { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" })}
                {" · "}
                {r.models.map(model).join(", ")} · {tok(inputOf(r))} vào / {tok(r.output)} ra
              </p>
              <table className="mt-2 w-full text-2xs text-fg-2">
                <tbody>
                  {r.calls.map((c, k) => (
                    <tr key={k}>
                      <td className="py-0.5 pr-2">{c.purpose || "Gọi Claude"}</td>
                      <td className="py-0.5 pr-2 text-right font-mono tabular">
                        {tok(inputOf(c))} / {tok(c.output)}
                        {c.searches ? ` · ${c.searches} tìm kiếm` : ""}
                      </td>
                      <td className="w-16 py-0.5 text-right font-mono tabular">{usd(c.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}
