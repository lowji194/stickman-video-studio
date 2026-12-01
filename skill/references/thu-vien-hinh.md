# Thư viện hình (bản Việt)

Dùng với `"theme": "vi"`. Toạ độ theo khung 1080×1920. Mọi phần tử đều nhận các trường
chung: `cue`, `delay`, `color`, `font`, `jitter`, `dur_scale`, `text`, `text_size`, `text_color`.
`fill: [r,g,b]` tô nền sau khi nét viền vẽ xong (hiện dần 0,25 s): box, checklist, bubble, clock, money,
calendar, doc, stick (tô mặt), svg (đổi màu mảng tô lớn nhất), icon (tô nét khép kín lớn nhất).
Độ dày nét tự lấy theo cỡ phần tử (≈4–6 px trên video, cùng tầm nét chữ Itim); ghi `width` để ép tay.

Xem ảnh mẫu: `project/gallery/gallery.png` (dựng lại: `sketch.py gallery.json --out gallery.png`).

## Nguyên tắc chọn nguồn hình

1. **Có trong thư viện thì dùng thư viện** — cùng nét, cùng phong cách. Ưu tiên hình SVG vẽ tay
   (`"type": "svg"`, mục cuối trang) vì đẹp và dễ nhận ra hơn; vật vẽ bằng code vẫn dùng được
   khi cần tham số (chữ trong bong bóng, số liệu biểu đồ, số bậc thang...).
2. **Vật hay gặp mà chưa có** → viết thêm builder vào `scripts/assets_lib.py` (khoảng 30 dòng,
   ghép từ `_poly`, `near_circle`, `ellipse_path`, `round_rect_path`), thêm vào `BUILDERS`,
   thêm vào `gallery.json`.
3. **Vật hiếm, dùng một lần** → `"type": "icon"` với tên icon Tabler (tra ở tabler.io/icons).
   Icon tải về `assets/icons/tabler/` một lần, bản quyền MIT (xem LICENSE cùng thư mục).
4. **Không dùng ảnh AI** — không vẽ từng nét được và lệch phong cách.

## Người que — `stick`

`x` = tâm ngang, `y` = đỉnh đầu, `h` = chiều cao (mặc định 300).

| Trường | Giá trị |
|---|---|
| `mood` | `happy` · `sad` · `neutral` · `surprised` · `angry` |
| `arms` | `down` · `up` · `hips` · `shrug` · `hold` · `wave` · `point` |
| `prop` | `phone` · `paper` (cầm ở tay phải) |
| `tie` | `true` = cà vạt (nhân viên, sale), tô màu nhấn (`tie_color` để đổi) |
| `point_to` | `left` / `right` (mặc định): hướng chỉ tay khi `arms: point` |
| `fill` | màu tô mặt (mặc định không tô) |

Tỉ lệ kiểu video giải thích: đầu = 30% chiều cao, mặt có lông mày theo `mood` (sad, angry, surprised),
tay cong mềm; `point` là tay duỗi thẳng ngang vai có nắm tay + ngón trỏ (khác `hold`: cẳng tay đưa ra
trước để cầm đồ). Đạo cụ `phone` (thân tối, màn xanh) / `paper` (tờ trắng có dòng chữ) vẽ đè lên bàn tay.
Tên (`text`) dưới chân màu mực, cỡ 12% chiều cao (36–64).

## Vật vẽ bằng code

(x, y) là góc trên-trái khung bao. `house` `motorbike` `plane` `stairs` `heart` `pin` giờ được **vẽ bằng
hình SVG tương ứng** (`house`/`school` khi `flag`, `motorbike`, `airplane`, `stairs-up`,
`heart`/`broken-heart` khi `broken`, `location-pin`): hình co vừa khung `w×h` cũ, giữ `text`, `fill`
(đổi màu mảng tô chính); `steps`, `arrow`, `flag_color` không còn tác dụng.

| type | Trường riêng | Dùng cho |
|---|---|---|
| `house` | `w` `h` `flag` `flag_color` | nhà, trường học (có cờ) |
| `bubble` | `w` `h` `style: speech/thought` `tail: left/right` `fill` | lời thoại (viền một nét liền cả đuôi), suy nghĩ; chữ tự vừa khung |
| `chart` | `w` `h` `values` `axes` (mặc định có) `arrow` `area` (tô nhạt dưới đường) | lương tăng, tiến bộ; chấm ở mỗi điểm |
| `stairs` | `w` `h` `steps` `arrow` | trưởng thành, thăng tiến |
| `doc` | `w` `h` `lines` (mặc định theo chiều cao) `fill` | tờ giấy trắng có góc gấp; biên bản, hợp đồng, đơn từ (chữ = tiêu đề đỏ tự vừa khung) |
| `plane` | `w` `h` | đi nước ngoài |
| `motorbike` | `w` `h` | xe máy |
| `heart` | `w` `broken` | tình yêu, thất tình |
| `money` | `w` `h` `fill` | lương, tiền (viền mực, nền xanh lá; chữ đặt giữa tờ tiền) |
| `calendar` | `w` `h` `fill` `header_fill` | thời gian, kì học (dải đầu hồng; chữ lớn giữa tờ lịch, không có chữ thì lưới ô ngày) |
| `pin` | `w` | địa danh (chữ dưới ghim) |
| `spiral` | `r` `turns` (x, y = tâm) | rối trí, vòng lặp, choáng |
| `checklist` | `w` `h` `rows` `items` `checked` | danh sách việc |
| `clock` | `r` `hour_angle` `minute_angle` `hand_color` `fill` (x, y = tâm) | thời gian trôi (12 vạch, chấm tâm) |

Kế thừa từ skill gốc: `title` `text` `box` `arrow` `line` `group` `dot` `scatter` `cylinder` `bars`
(xem `primitives.md`).

## Icon — `icon`

```json
{"type": "icon", "name": "camera", "x": 100, "y": 600, "size": 180, "text": "camera", "cue": "camera"}
```

`size` là cạnh khung vuông (px). Nét vẽ theo thứ tự trong file SVG.

## Hình SVG vẽ tay — `svg`

Thư viện nét vẽ tay viết sẵn bằng SVG ở `assets/svg/<name>.svg`, chạy offline. Mỗi file chỉ gồm
`path` `circle` `ellipse` `line` `rect` `polyline` `polygon`; thứ tự phần tử trong file = thứ tự bút vẽ.
Ảnh mẫu: `project/gallery/gallery-svg.png` (dựng lại: `sketch.py gallery-svg.json --out gallery-svg.png`).

```json
{"type": "svg", "name": "motorbike", "x": 120, "y": 600, "w": 300, "text": "xe máy", "cue": "xe máy"}
```

| Trường | Ý nghĩa |
|---|---|
| `name` | tên file (không đuôi), xem danh sách dưới |
| `x` `y` | góc trên-trái khung bao |
| `w` | chiều rộng (px), mặc định 240; co giãn đều theo viewBox của file |
| `h` | chỉ ghi `h` (không ghi `w`) để co theo chiều cao |
| `color` | màu nét mực (nét nhấn cam/đỏ/xanh trong file giữ nguyên) |
| `fill_svg` | `false` = bỏ tô nền pastel ghi trong file |
| `text` | nhãn dưới hình, hiện sau khi vẽ xong |

Danh sách (160 hình):

| Nhóm | Tên |
|---|---|
| Nhà cửa, nơi chốn | `house` `school` `apartment-building` `office-desk` `map-region` `location-pin` `manhole` `fence` `bank-building` `hospital-building` `pagoda` |
| Trong nhà | `bed` `kitchen-stove` `rice-cooker` `fridge` `sofa` `television` `table-chair` `door` `window` `desk-lamp` `washing-machine` `electric-fan` `air-conditioner` `potted-plant` `wall-clock` `family-photo-frame` |
| Đồ vật | `laptop` `smartphone` `cctv-camera` `power-drill` `ladder` `coffee-cup` `light-bulb` `briefcase` `alarm-clock` `calendar` `key` `padlock` `magnifying-glass` `gear` `hourglass` |
| Ăn uống | `pho-bowl` `banh-mi` `rice-bowl` `phin-coffee` `milk-tea` `beer-glass` `water-bottle` `fruit-basket` `birthday-cake` `instant-noodles` `street-food-cart` |
| Công việc, văn phòng | `computer-monitor` `printer` `folder` `clipboard` `calculator` `id-card` `email-envelope` `chat-phone` `meeting-table` `whiteboard-easel` `rocket` `target-arrow` `puzzle-piece` `shield-check` |
| Học hành | `chalkboard` `report-card` `document` `books-stack` `books-open` `graduation-cap` `diploma-scroll` `school-bag` `globe` `trophy` |
| Tiền, mua sắm | `money-banknote` `money-stack` `wallet` `piggy-bank` `credit-card` `atm-machine` `shopping-cart` `shopping-bag` `receipt` `coins-stack` `price-tag` `gold-bar` `gift-box` `red-envelope` |
| Biểu đồ, tăng giảm | `line-chart-up` `line-chart-down` `bar-chart-down` `pie-chart` `stairs-up` |
| Đi lại, du lịch | `motorbike` `car` `taxi` `bus` `train` `bicycle` `airplane` `traffic-light` `gas-pump` `signpost` `suitcase` `passport` `folded-map` |
| Sức khoẻ | `pill-capsule` `syringe` `thermometer` `heart-pulse` `dumbbell` `running-shoe` `tooth` `sleep-zzz` `battery-low` `battery-full` |
| Thiên nhiên, thời tiết | `sun` `moon-stars` `rain-cloud` `lightning-bolt` `tree` `flower` `mountain` `sea-waves` `rice-field` |
| Việt Nam, lễ Tết | `conical-hat` `lantern` `banh-chung` |
| Cảm xúc, ý nghĩ | `speech-bubble` `thought-bubble` `question-cloud` `heart` `broken-heart` `warning-sign` `zzz-cloud` `angry-cloud` `sweat-drop` `fire` `idea-sparks` |
| Ký hiệu | `exclamation-mark` `check-circle` `x-circle` `curved-arrow` `sparkles` `star` `crown` `thumbs-up-like` `music-notes` |
| Công nghệ | `wifi` `cloud-upload` `robot` `game-controller` `headphones` `camera-photo` `social-heart-phone` `battery-charging` `notification-bell` |

Gợi ý: `chalkboard` để trống mặt bảng (nền xanh nhạt) — đặt chữ màu mực đè lên bằng phần tử `text` riêng;
`speech-bubble` / `thought-bubble` để trống — chữ đặt bằng phần tử `text` riêng (hoặc dùng `bubble`
vẽ bằng code nếu cần chữ nằm sẵn trong bóng).

### Thêm hình SVG mới

Viết tay file `assets/svg/<tên-gạch-nối>.svg` theo quy ước:

- Thẻ gốc: `viewBox="0 0 W H"` (vừa khít vật), `fill="none" stroke="#282828" stroke-width="≈W/70"
  stroke-linecap="round" stroke-linejoin="round"`, không ghi width/height.
- Cấm: `transform`, `<text>`, gradient, filter, mask, clipPath, `<use>`, `<style>`, opacity, nét đứt.
- Mỗi phần tử là một nét bút liền; vẽ viền lớn trước, chi tiết sau; 4–15 phần tử là vừa.
- Màu nhấn (tuỳ chọn, ít thôi): cam `#D6582C`, đỏ `#C83A30`, xanh lá `#349654`, xanh dương `#3A6FD0`,
  **chỉ cho nét chi tiết không tô** (tia sáng, dấu tick, hơi nóng...). Hình có `data-fill` luôn viền mực
  (engine cũng ép viền mực cho nét có nền tô). Màu khác sẽ bị đổi thành màu mực.
- Tô nền pastel: thêm `data-fill="#F8D8BE"` vào một nét **khép kín** (một subpath `M … Z`, hoặc
  rect/circle/ellipse/polygon). Nền được tô khi nét đó vẽ xong, nằm dưới mọi nét.
  Màu: đào `#F8D8BE`, vàng `#FAEEB4`, xanh lá `#D4EECE`, tím `#E4D6F6`, hồng `#F5C4C4`,
  xanh dương `#D6E4F8`, trắng `#FFFFFF`. Không dùng màu tô đậm.
- Nền tô vẽ theo thứ tự trong file cùng với viền (thứ tự hoạ sĩ): hình vẽ sau có nền sẽ che nét của hình
  vẽ trước — vẽ vật phía sau trước, vật phía trước sau.
- Không tự thêm rung tay — pipeline tự thêm.

