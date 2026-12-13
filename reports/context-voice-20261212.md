# Coco: bộ nhớ, giọng hoạt hình và âm thanh nghỉ — 2026-12-12

Đã triển khai và nạp vào UI đang chạy tại http://localhost:7860. STT vẫn dùng Turbo int8 + beam 5 + LM đã chọn; các thay đổi tập trung vào ngữ cảnh và phát âm thanh.

## Bộ nhớ local

`ai/conversation_memory.py` dùng SQLite tại `data/memory/coco.sqlite3`, WAL, đồng bộ truy cập bằng lock. File database và WAL/SHM nằm trong thư mục gitignore. `MEMORY_PATH` cho phép đổi nơi lưu; `:memory:` dùng phiên không ghi disk.

| Dữ liệu | Nội dung và giới hạn |
| --- | --- |
| facts | Tên và sở thích người dùng nói rõ, ví dụ “Tôi tên là An”, “Tôi thích màu xanh”; câu mới thay giá trị trước cùng key |
| turns | Tối đa 200 lượt gần nhất: timestamp, request, final response, intent, commands và outcome |
| prompt | Tối đa 4 lượt gần đây, ngân sách khoảng 1.200 ký tự; mỗi request/response tối đa 300 ký tự trong phần prompt |
| trạng thái thiết bị | Vẫn đọc firmware hiện tại, không lấy trạng thái cũ từ hội thoại |

Context node đọc bộ nhớ trước routing. Sau response/TTS, memory node ghi kết quả cuối: chỉ commands đủ ACK success mới có outcome `executed`; lỗi hoặc không thực thi được ghi khác. Không tự chạy lại commands đã lưu. LLM fallback vẫn commands rỗng và audit/validation giữ nguyên.

Simulator và CLI mở cùng database bền vững. `build_graph` khi không truyền memory dùng RAM để tests/benchmark không ghi vào bộ nhớ robot. Unit tests Simulator được chuyển sang `:memory:`; test persistence dùng thư mục tạm.

Tên/sở thích thông dụng có câu hỏi local, không cần LLM: `Tôi tên gì?`, `Tôi thích gì?`, `Tôi vừa nói gì?`, `Bạn vừa làm gì?`. Các câu hội thoại khác được Qwen nhận history dưới dạng native user/assistant messages. Facts và lượt nói về profile không liên quan được lọc khỏi prompt của câu hỏi chủ đề mới để tránh model nhỏ gán màu yêu thích của người dùng cho con vật.

UI có bộ nhớ hiện tại, số lượt, số thông tin và **Xóa bộ nhớ**; API `/api/memory` và POST `/api/memory/clear`. Đây là một bộ nhớ dùng chung cho robot local, không phân chia người dùng/tab. Xóa bộ nhớ không reset thiết bị mô phỏng. Lịch sử tối đa 200 lượt, profile giữ đến khi thay/xóa; không có vector database, retrieval model hay tóm tắt bằng một lượt LLM bổ sung.

## TTS tiếng Việt kiểu hoạt hình

Giữ model Việt đã pin `vi_VN-vais1000-medium` và Piper resident để đọc offline. Mặc định mới `TTS_STYLE=cartoon` chạy thêm FFmpeg:

```text
rubberband=pitch=1.28:tempo=1.04:formant=shifted:pitchq=quality
```

Nâng cao độ và formant cho âm sắc hoạt hình, chỉ tăng nhẹ tốc độ. Cache theo text/model/**style**, warm các câu lặp đúng style. `TTS_STYLE=natural` dùng giọng gốc. Đây là hiệu ứng giọng hoạt hình trên model Việt; không phải clone nhân vật cụ thể hay model huấn luyện bằng giọng trẻ em.

Đã kiểm tra danh mục giọng Việt Piper chính thức: `25hours_single`, `vais1000`, `vivos`; không có bằng chứng metadata đây là giọng trẻ em nên không gắn nhãn như vậy. Tham khảo [Piper Vietnamese voices](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN) và [FFmpeg rubberband](https://ffmpeg.org/ffmpeg-filters.html#rubberband). Web search trong phiên bị provider trả HTTP400; đã đọc trực tiếp danh mục Hugging Face và tài liệu FFmpeg qua HTTPS, đồng thời xác nhận filter cài tại máy có pitch/tempo/formant.

Mẫu tại `output/voice-preview/{natural,cartoon}.wav`, câu chào tiếng Việt khoảng 3,7–3,8 s. F0 median ước lượng từ autocorrelation tăng **242 → 311 Hz**, phù hợp pitch ×1,28. Đây là kiểm tra kỹ thuật, không phải đánh giá cảm nhận bằng người nghe. Ba lượt tổng hợp câu chưa cache sau khi voice resident: cartoon khoảng **202–217 ms**; natural sau warm khoảng **115–120 ms**, lượt load đầu415ms. TTS sinh ngẫu nhiên nên duration natural/cartoon giữa các lần không tuyệt đối giống nhau. WAV output có header frame count đúng, đã phát hết thành công trong Chromium.

## Âm thanh nghỉ

`simulation/idle_sound.js` dùng Web Audio sinh tiếng hum/rè thấp kèm ít noise, envelope mềm để tránh click, low-pass850Hz. Một burst khoảng **0,22–0,47 s**, cách ngẫu nhiên **5–12 s**, âm lượng nhỏ; không cần model hoặc file tải ngoài. Checkbox và volume riêng trong UI.

```text
nghỉ → tiếng robot ngắt quãng
VAD bắt đầu nói → tắt tiếng robot trước cả STT
nhận wake-word → giữ tắt khi chờ lệnh
STT / workflow / TTS playback / camera → giữ tắt
workflow xong và phát giọng xong → cho phép lên lịch tiếng robot trở lại
```

Wake-only không tự bật tiếng lại sau timeout chờ lệnh; chỉ một lượt xử lý hoàn tất mới rearm. Âm nền vẫn tắt khi microphone dừng giữa lúc chờ sau wake. Tab ẩn im lặng, pagehide dừng audio resources. Camera timeout giữ im lặng trong khi chờ/tải/phát câu thông báo rồi trở lại nghỉ. Lỗi request được hiển thị; người dùng có thể tắt âm nền bằng checkbox.

Trình duyệt yêu cầu tương tác lần đầu cho AudioContext: chạm/nhấn phím nếu đang bị chặn. Dừng tiếng từ VAD sớm hơn wake-word giúp tránh âm nền lọt vào phần lệnh; echoCancellation còn bật. Chưa đo loa/microphone vật lý, phản hồi âm học hoặc STT false wake do âm nền trên máy Windows. Mức gain được giữ thấp, có thanh giảm/tắt khi cần.

## Kiểm chứng

- **121 tests passed in 1,79 s**, `git diff --check` và compileall đạt.
- Tên/sở thích tồn tại sau đóng/mở database và restart app; chỉnh tên thay giá trị, câu hỏi “Tôi thích gì?” không trở thành fact mới; retention/budget/clear đạt.
- History được gửi đúng role, câu nối tiếp có chủ đề trước; command cũ không được phát lại và ACK thất bại không ghi là executed.
- **57/57** ca text/command/vision baseline+extra giữ expected khi chạy tuần tự với lịch sử tích lũy. Không rerun toàn bộ15×3 audio benchmark vì STT không thay đổi; không dùng số latency full benchmark cũ làm cam kết mới.
- Chromium desktop/mobile: nhớ An/màu xanh sau reload, nối tiếp chủ đề cá heo; wake-only mute, mute suốt TTS và idle rearm sau playback, checkbox/volume, xóa memory và apprestart pass; không pageerror, mobile không overflow.
- Live UI: fake microphone WAV → VAD/encode → actual Turbo STT → command3cm/ACK → cartoon WAV playback; camera bus.jpg → actual YOLO → response/đóng camera đạt. Một smoke request audio → WAV sẵn sàng khoảng **3,61 s**, STT3,54s; đây không phải p50/p95 mới.
- Service `coco-simulation-e2e.service` đã restart, `/api/status` xác nhận TTS cartoon, STT beam5/LM0,4/8threads, memory có dữ liệu. Cấu hình default4 threads/profile vẫn như trước.

Artifacts ở `evaluation/results/context-voice-20261212`: `browser.json`, `microphone.json`, `command-regression.json`, `tts.json`, `live-status.json`, source hash manifest, scripts kiểm thử và hình chụp. Các bài test profile cá nhân dùng database tạm, không thêm tên/sở thích test vào bộ nhớ live. Một số lượt smoke command/camera được lưu live vì chúng thực sự đi qua workflow đang chạy.

## Giới hạn đã quan sát

Giữ chủ đề không đồng nghĩa kiến thức đúng. Trong một lượt Qwen1.7B đã nói sai “cá heo có lông”; followup vẫn hiểu “chúng” là cá heo. Đã lọc sở thích không liên quan và nhắc prompt không lấy lịch sử làm kiến thức xác minh, nhưng model vẫn có thể tạo thông tin sai. Báo cáo chỉ xác nhận bộ nhớ/luồng âm thanh, không tuyên bố factual accuracy đã được giải quyết. Chưa nâng model hoặc thêm nguồn tri thức vì nằm ngoài thay đổi này.

Facts hiện chỉ tự trích tên/sở thích bằng câu nói rõ; thông tin tùy ý vẫn nằm trong lịch sử tối đa200 lượt, chỉ một phần gần được đưa vào prompt. Chưa có multiuser, xác thực danh tính hoặc truy hồi mọi chuyện cũ ngoài cửa sổ. Firmware mô phỏng reset khi restart; DB chỉ lưu outcome lịch sử, không tự phục hồi/tái phát lệnh.
