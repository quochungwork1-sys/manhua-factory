# Manhua Factory

Ứng dụng Windows sản xuất video truyện tranh. Máy mới: tải bộ cài Setup của [bản v2026.12.12.1](https://github.com/quochungwork1-sys/manhua-factory/releases/tag/v2026.12.12.1), mở tool rồi cập nhật. Bản mới nhất ở [Releases](https://github.com/quochungwork1-sys/manhua-factory/releases/latest). TTS cài riêng.

Máy đã cài: ⚙ → Kiểm tra cập nhật. Cập nhật tool tự cập nhật quy trình; nút CẬP NHẬT QUY TRÌNH chỉ cập nhật skill, prompt và guide, sao lưu toàn bộ nội dung hiện có trong 000_SKILLSETS/BACKUPS.

Thư mục 000_SKILLSETS công khai bốn hướng dẫn SKILL.md, STYLE.md, CAMERA.md, PACKAGE-CONTRACT.md, Project-Guide.txt và PROMPTS. OPERATIONS.md, RUNTIME.md và TOOL_PATCH_SPEC.md là tài liệu bảo trì cục bộ, không phân phối công khai.

Từ bản 2026.12.12.1, EXE, shortcut và bước mở lại sau cập nhật dùng cùng Python đi kèm tại thư mục cài; không giải nén Python vào Temp. Máy không mở được bản cũ có thể tải gói Recovery trong Releases, giải nén và chạy KHOI-PHUC.cmd; dữ liệu và cấu hình TTS được giữ nguyên.

## Chỉnh trước khi xuất

Tích ô "Chỉnh trước khi xuất" cạnh nút CHẠY MẺ. Mỗi video dựng xong sẽ dừng ở màn chỉnh: sửa chữ và đọc lại câu, dời, tách, xóa cảnh, cắt ảnh, máy quay, motion, chuyển cảnh, vị trí chữ và logo. Bấm "Đạt, xuất và làm video tiếp" thì tool xuất video đó, dọn file tạm của nó rồi mới làm video sau. Không tích thì tool chạy như trước.

Phần chỉnh được ghi vào `<tên gói>_edit_tac-vu.zip` nằm cạnh video. Gói gốc giữ nguyên. Đưa gói edit vào input để dựng lại đúng bản đã chỉnh, hoặc tích ô để chỉnh tiếp. Muốn dựng lại cần có đủ ZIP chap như gói gốc.

## Mã nguồn

- `Project Edit Video/projects/000_system/tool`: giao diện, hàng đợi, màn chỉnh, cập nhật.
- `manhua-video-edit/scripts`: giọng đọc, căn chữ, dựng và xuất video.
- `nguon-man-chinh`: nguồn trang chỉnh; `dong-goi.py` ghép thành `edit_page.py`.
- `phat-hanh/dong-goi.py`: đóng gói Update.

Chạy test bằng Python đi kèm bản cài: `python -m unittest test_edit_geometry test_edit_flow` trong thư mục tool. Cần ffmpeg trong PATH.
