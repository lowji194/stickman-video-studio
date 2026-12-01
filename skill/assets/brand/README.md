# Bộ thương hiệu (tuỳ chọn)

Mỗi thương hiệu là một thư mục `skill/assets/brand/<id>/` gồm các PNG nền trong suốt và `brand.json`.
Khi ý tưởng video nhắc tới `name` hoặc một trong `aliases`, app tự chọn bộ thương hiệu này và viết theo khung quảng cáo.

```
skill/assets/brand/my-brand/
  brand.json
  wordmark.png      biểu tượng + chữ, khổ ngang
  mark.png          chỉ biểu tượng
  app-icon.png      icon app (tuỳ chọn)
  screens/home.png  ảnh chụp màn hình app trong khung điện thoại (tuỳ chọn)
```

`brand.json` mẫu:

```json
{
  "id": "my-brand",
  "name": "My Brand",
  "aliases": ["mybrand"],
  "domain": "example.com",
  "about": "Một câu mô tả sản phẩm làm gì, cho ai.",
  "facts": [
    "Những điều Claude ĐƯỢC PHÉP nói về sản phẩm, mỗi dòng một ý.",
    "Claude không bịa số liệu, ưu đãi hay tính năng ngoài danh sách này."
  ],
  "colors": {"primary": [255, 102, 0]},
  "watermark": "wordmark",
  "logos": {
    "wordmark": {"file": "wordmark.png", "aspect": 3.4, "description": "biểu tượng + chữ, dùng khi giới thiệu và ở cảnh cuối"},
    "mark": {"file": "mark.png", "aspect": 1.0, "description": "biểu tượng nhỏ cạnh hình khác"},
    "app-icon": {"file": "app-icon.png", "aspect": 1.0, "description": "icon app trên màn hình điện thoại"}
  },
  "screens": {
    "home": {"file": "screens/home.png", "aspect": 0.49, "description": "trang chủ của app"}
  }
}
```

`aspect` = rộng / cao của ảnh. Phần tử trong kịch bản: `{"type": "logo", "brand": "my-brand", "variant": "wordmark", ...}`
và `{"type": "screen", "brand": "my-brand", "name": "home", ...}` (xem `skill/scripts/brands.py`).
