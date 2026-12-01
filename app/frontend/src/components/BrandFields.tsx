import { useEffect, useState } from "react";
import { api, Brand } from "@/api";
import { Switch } from "@/components/ui/controls";
import { Field } from "@/components/ui/fields";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const NO_BRAND = "none";

/**
 * Chọn thương hiệu cho video quảng cáo + bật logo góc màn hình (dùng chung cho mọi loại video).
 * Ý tưởng nhắc tới tên thương hiệu thì backend tự chọn sẵn (core/brand.py); ở đây để đổi hoặc bỏ.
 * Wrap: khung mục của từng Studio (tiêu đề "Thương hiệu"); không có bộ thương hiệu nào thì không hiện gì.
 */
export function BrandFields({
  brand: value,
  watermark,
  canEdit,
  onChange,
  Wrap,
}: {
  brand?: string;
  watermark?: boolean;
  canEdit: boolean;
  onChange: (b: { brand?: string; watermark?: boolean }) => void;
  Wrap: (p: { children: React.ReactNode }) => JSX.Element;
}) {
  const [list, setList] = useState<Brand[] | null>(null);
  useEffect(() => {
    api.brands().then(setList).catch(() => setList([]));
  }, []);
  if (!list || list.length === 0) return null;
  const brand = list.find((b) => b.id === value);
  return (
    <Wrap>
      <Field label="Video quảng cáo cho" hint="Claude dùng logo, ảnh màn hình app và thông tin sản phẩm này khi viết kịch bản">
        <Select
          value={value || NO_BRAND}
          disabled={!canEdit}
          onValueChange={(v) => onChange({ brand: v === NO_BRAND ? "" : v, watermark: v !== NO_BRAND })}
        >
          <SelectTrigger aria-label="Thương hiệu">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NO_BRAND}>Không có</SelectItem>
            {list.map((b) => (
              <SelectItem key={b.id} value={b.id} description={b.about}>
                {b.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      {brand && (
        <>
          <div className="flex items-center gap-3 rounded-md bg-paper px-3 py-2.5">
            <img src={api.brandLogo(brand.id, "wordmark")} alt={`Logo ${brand.name}`} className="h-8 w-auto" />
            <span className="ml-auto text-2xs text-ink/60">{brand.domain}</span>
          </div>
          <label className="flex cursor-pointer items-center justify-between gap-4 py-1">
            <span className="min-w-0">
              <span className="block text-sm">Logo góc màn hình</span>
              <span className="block text-2xs text-fg-3">Biểu tượng nhỏ góc trên bên phải mọi cảnh</span>
            </span>
            <Switch checked={!!watermark} disabled={!canEdit} onCheckedChange={(v) => onChange({ watermark: v })} />
          </label>
        </>
      )}
    </Wrap>
  );
}
