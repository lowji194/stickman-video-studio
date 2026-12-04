# Stickman Video Studio

**Fork nâng cấp Stickman Storytelling V2:** [Tính năng, kiểm thử và hướng dẫn](STICKMAN-V2.md) · [Video mẫu mới](examples/storytelling-demo.mp4) · [Ảnh phác](examples/storytelling-demo.png).

> Turn a short idea into a vertical hand-drawn stick-figure explainer video (Vietnamese narration).
> Claude writes the script and designs each shot, you review it in a web studio, and the app draws every
> stroke with a pencil in sync with the voice-over, adds karaoke captions and renders an MP4.

App tạo video vẽ tay người que từ một đoạn ý tưởng. Claude viết lời đọc và phân cảnh, bạn duyệt và sửa trên giao diện, app đọc lời bằng giọng tiếng Việt, vẽ từng nét kèm bút chì, thêm phụ đề karaoke rồi dựng thành MP4.

Chạy trên máy của bạn: Windows, macOS và Ubuntu.

<p align="center"><img src="app/frontend/public/sample-poster.jpg" width="260" alt="Khung hình mẫu"></p>

## Cài và mở app

Cần **Python 3.10 trở lên** ([python.org](https://www.python.org/downloads/)). Lần mở đầu tiên app tự cài thư viện, mất khoảng 1–2 phút.

| Hệ điều hành | Cách mở |
|---|---|
| Windows | Bấm đúp `app/mo-app-windows.bat` |
| macOS | Lần đầu chạy `chmod +x app/mo-app-macos.command` trong Terminal, sau đó bấm đúp file này |
| Ubuntu | `bash app/mo-app-ubuntu.sh` (nếu báo thiếu venv: `sudo apt install python3-venv`) |

App mở trình duyệt tại `http://127.0.0.1:8765`. Giữ cửa sổ dòng lệnh mở trong lúc dùng; đóng cửa sổ là tắt app.

### Kết nối Claude để viết kịch bản

Chọn một trong hai cách, trong **Cài đặt → Viết kịch bản**:

- **Claude Code trên máy**: nếu máy đã cài và đăng nhập [Claude Code](https://claude.com/claude-code), app dùng luôn, không cần API key.
- **Anthropic API key**: dán key vào Cài đặt. Key chỉ lưu trên máy, trong `app/data/config.json` (không bao giờ được commit).

### Giọng đọc

Trong **Cài đặt → Giọng đọc**, kết nối một hoặc nhiều nhà cung cấp, bấm "Đọc thử" để kiểm tra, rồi chọn giọng cho từng dự án:

| Nhà cung cấp | Cần | Khớp hình với chữ |
|---|---|---|
| Microsoft Edge | Không cần gì (miễn phí, cần mạng, không phải API chính thức nên đôi khi chập chờn) | Chính xác |
| ElevenLabs | API key + Voice ID | Chính xác |
| Google Cloud Text-to-Speech | API key — Chirp 3 HD và Neural2/Wavenet/Standard | Chirp 3 HD: ước lượng; còn lại: chính xác |
| Azure AI Speech | Key + vùng | Ước lượng |
| OpenAI TTS | API key | Ước lượng |
| FPT.AI | API key | Ước lượng |

"Ước lượng": nhà cung cấp không trả mốc thời gian từng chữ, app tự tính từ khoảng lặng trong giọng đọc (sai lệch trung bình khoảng 0,06 giây khi đo với Edge).

**Cách đọc từ**: giọng tiếng Việt gặp từ tiếng Anh, tên riêng, chữ viết tắt hay đọc lẫn Anh – Việt. Khi lời đã chốt, Claude tự đọc cả kịch bản, tìm các từ đó và viết cách đọc tiếng Việt theo ngữ cảnh ("Marketing" → "ma két tinh", "KOL" → "ca ô eo"); chữ số (1.000, 8h30, 50%) app tự đọc thành chữ. Lời gửi sang giọng đọc là bản phiên âm, phụ đề vẫn giữ chữ gốc. Một từ vẫn đọc chưa đúng ý thì sửa ở **Cài đặt → Cách đọc từ** (mỗi dòng `từ = cách đọc`). Không gọi được Claude thì app dùng từ điển có sẵn trong `app/backend/tts/pronounce.py`.

## Cách dùng

1. **Video mới**: viết vài câu về nhân vật và chuyện xảy ra, chọn thời lượng, giọng đọc, tốc độ, tên series.
   Trước khi viết, Claude tìm trên mạng các trend đang hot liên quan tới chủ đề. Kịch bản theo cấu trúc giữ chân người xem: **hook** trong 3 giây đầu rồi **lời hứa**, **thân bài** kể liền mạch (mỗi trang 4–7 giây), **payoff** trả lời trọn lời hứa và gợi lại hình ảnh của hook để video **loop**. Phụ đề được chia cụm theo nghĩa. App tự kiểm tra hook, độ dài cảnh, câu kết bỏ lửng và các cụm "giọng AI"; sai thì Claude sửa lại.
2. **Kịch bản** (studio): cột trái là các cảnh, giữa là khung hình, phải là bảng thuộc tính, dưới là dòng thời gian.
   - Sửa lời đọc, từ khoá tô màu, nghe thử giọng, đổi thứ tự, nhân đôi, xoá cảnh.
   - **Sửa cảnh bằng AI**: gõ yêu cầu (vd. "cho Minh cầm điện thoại") để Claude viết lại riêng cảnh đó.
   - **Viết lại** cả kịch bản theo góp ý, hoặc chỉnh hình chi tiết bằng JSON.
3. **Dựng**: các cảnh được vẽ song song, mỗi cảnh có khung hình xem trực tiếp và tiến độ.
4. **Xuất**: xem và tải MP4 (60 khung/giây) kèm ảnh bìa.

**Từ phụ đề SRT**: chọn "Từ phụ đề SRT" ở màn hình chính, tải file `.srt` (và file ghi âm của bạn nếu có). App chia cảnh theo phụ đề, giữ nguyên lời, Claude chỉ thiết kế hình; có ghi âm thì hình vẽ khớp đúng giọng bạn.

**Ảnh của bạn**: trong mục Hình vẽ của một cảnh, bấm "Thêm ảnh" để ảnh được vẽ nét rồi tô màu như tranh vẽ tay.

**Hiệu ứng âm thanh** (tab Dự án, bật sẵn): chỉ vài khoảnh khắc đáng nhấn có tiếng (câu hook, cú twist, đoạn kết…), đa số cảnh im. Ở danh sách hình của mỗi cảnh, bấm biểu tượng loa để nghe thử, đổi, bỏ tiếng, hoặc chọn lúc phát (bắt đầu vẽ / vẽ xong / sau lời đọc).

- Bộ tiếng có sẵn được khai báo trong `skill/assets/sfx/catalog.json`. **File âm thanh không nằm trong repo**: lần đầu mở app, app tự tải từ nguồn ghi trong catalog (myinstants.com), cắt lặng và chỉnh cùng độ to rồi lưu vào `skill/assets/sfx/` (cần mạng, khoảng 1 phút). Muốn tải trước: `python skill/scripts/sfx.py --fetch`.
- Thiếu tiếng hợp, Claude ghi từ khoá tìm, app tự tìm trên myinstants.com và tải tiếng khớp nhất về dự án. Có tab **Tìm online** và **Của dự án** trong bộ chọn tiếng để đổi tay.
- Bản quyền từng tiếng thuộc người đăng gốc; bạn tự kiểm tra trước khi dùng cho mục đích thương mại.

**Khung video** (tab Dự án → Khung hình): mặc định 1080×1350 (4:5), hiện trọn trên Facebook, Instagram, Reels và TikTok; chọn được 9:16 chừa chỗ cho giao diện nền tảng, hoặc 9:16 toàn khung.

**Ảnh bìa** 1080×1920: tên video viết tay và hình của cảnh mở đầu, gắn sẵn vào file MP4 và tải riêng ở bảng Xuất.

**Hoàn thiện video** (tab Dự án): mở đầu viết tay tên series và tiêu đề, chuyển cảnh kiểu lật giấy, lời kết kèm mũi tên, nhạc nền tự giảm khi có lời đọc. Dùng [HyperFrames](https://github.com/heygen-com/hyperframes), cần **Node.js 22+** và Chrome/Edge/Chromium có sẵn trên máy; lần đầu app tự cài khoảng 150 MB thư viện vào `app/finisher/node_modules`. Không có Node, video vẫn dựng bình thường, chỉ thiếu các hiệu ứng này.

### Video quảng cáo có logo (tuỳ chọn)

Repo không kèm thương hiệu nào. Muốn làm video giới thiệu sản phẩm của bạn, tạo thư mục `skill/assets/brand/<id>/` (xem [`skill/assets/brand/README.md`](skill/assets/brand/README.md)). Khi ý tưởng nhắc tới tên thương hiệu, app tự chọn bộ thương hiệu đó: Claude viết theo khung quảng cáo (vấn đề → sản phẩm → cách dùng → kết quả → lời kêu gọi), chỉ nói điều có trong ý tưởng và `brand.json`, vẽ logo thật (vẽ nét rồi tô màu) và có thể đóng dấu logo nhỏ ở góc mọi cảnh (tab Dự án → Thương hiệu).

Dự án lưu ở `app/data/projects/` (không commit).

## Cấu trúc

```
app/
  backend/          Máy chủ FastAPI
    core/           Dùng chung: lưu dự án, cấu hình, gọi Claude, tiến độ (SSE), tệp tải lên, prompts/
    tts/            Giọng đọc: Edge, Azure, ElevenLabs, Google, OpenAI, FPT.AI
    kinds/          Các loại video; mỗi loại một gói khai báo KIND (xem kinds/__init__.py)
      handdrawn/    Video vẽ tay: API, kịch bản (Claude), cầu nối engine, nhập SRT, hoàn thiện, prompts/
  frontend/         Giao diện React + Radix + Tailwind (đã build sẵn trong frontend/dist)
  finisher/         Khâu hoàn thiện bằng HyperFrames (Node)
  mo-app-*.{bat,command,sh}
skill/              Engine vẽ (Python + Pillow)
  scripts/          voice (giọng + mốc thời gian từng chữ), timeline, sketch (hình vẽ), animate, sfx, sfx_fetch, safe_area, join
  assets/svg/       Thư viện hình vẽ tay SVG
  assets/fonts/     Font tiếng Việt (OFL)
  assets/brand/     Bộ thương hiệu của bạn cho video quảng cáo (trống sẵn)
  references/       Tài liệu định dạng cảnh và thư viện hình (thu-vien-hinh.md)
```

**Thêm một loại video:** tạo `app/backend/kinds/<id>/` có `KIND` (id, nhãn, router, ảnh thẻ) rồi thêm vào `KINDS`; phía giao diện tạo `src/kinds/<id>/` có `Composer` và `Studio` rồi thêm vào `src/kinds/index.ts`.

## Phát triển giao diện

```bash
cd app/frontend
npm install
npm run dev      # giao diện ở http://localhost:5173, API chuyển tiếp sang máy chủ 8765
npm run build    # build vào frontend/dist (app dùng bản này)
```

## Giấy phép

Mã nguồn phát hành theo [MIT](LICENSE). Thư viện, font và mã bên thứ ba giữ giấy phép riêng, xem [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Cartoon Storytelling V3

[Template guide](CARTOON-V3.md) · [Demo MP4](examples/cartoon/shark-thuy-demo.mp4) · [Preview](examples/cartoon/preview.png). Open `/cartoon` in the local Studio.
