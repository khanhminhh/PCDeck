# PC Deck: bảng điều khiển PC trên tablet

Biến tablet **Lenovo Tab P11 Plus (TB-J616X, Android 12)** thành bảng điều khiển cho PC Windows. Giao diện đen trắng tối giản, chạy toàn màn hình trên tablet. PC chỉ chạy một chương trình nhỏ để nhận lệnh, khoảng 40 MB RAM, CPU gần như 0%.

## Tính năng

| Khu vực | Nội dung |
|---|---|
| Đồng hồ | Giờ lớn, ngày tiếng Việt. Chạy trên tablet nên vẫn hiện khi PC tắt |
| Thông số PC | CPU, GPU, RAM, tốc độ mạng lên/xuống |
| Tin nhắn mới | Đọc tin **Zalo, Messenger, Discord trên PC**, chạm vào tin để mở app trên PC |
| Âm thanh | Âm lượng tổng, tắt tiếng, micro, phát/dừng, bài trước/sau, âm lượng riêng từng app |
| Nút (kiểu Stream Deck) | Tối đa 24 nút có **icon thật** của app, **sửa/thêm/xoá ngay trên tablet**. Hiện có 12 nút: Chrome, Zalo, Steam, League, Bambu Studio, Claude, File Explorer, Task Manager, Chụp màn hình, Desktop, Tắt màn hình, Windows PowerShell |
| Trợ lý AI | Nói để mở app, tra cứu nhanh, soạn trả lời Zalo (Gemini) |
| Claude Code | Trả lời câu hỏi / xin quyền của Claude Code ngay trên tablet, xem usage 5 giờ và tuần |
| LED | Chừa chỗ, sẽ nối với app LED sau |

## Kết nối: ưu tiên USB, dự phòng Wi‑Fi

```
Tablet (app PC Deck) ──USB: 127.0.0.1:8800 (adb reverse)──> PC :8800
                     └─Wi‑Fi: 172.16.65.16:8800 (cần PIN)──┘
```

- **Có cáp USB:** tablet gọi `127.0.0.1:8800`, đi qua cáp nhờ `adb reverse`. PC tự theo dõi thiết bị cắm vào (`adb track-devices`) và tự mở đường hầm. Kết nối qua USB không cần PIN.
- **Không có USB:** app tự chuyển sang Wi‑Fi trong cùng lần gọi. Kết nối Wi‑Fi cần PIN, đặt trong file `pin.txt` (một dòng, không đưa lên git). Không có `pin.txt` thì Wi‑Fi **không cần PIN**, nên hãy tạo file này.
- Khi đang ở Wi‑Fi, cứ 5 giây app thử lại USB và tự quay về USB khi có cáp.
- Góc trên bên phải hiện **USB** hoặc **Wi‑Fi**. Dòng "Mất kết nối PC" chỉ hiện sau 3 lần lỗi liên tiếp (khoảng 5 giây).

## Cấu trúc thư mục `C:\Users\herei\PCDeck`

| File | Vai trò |
|---|---|
| `server.py` | Server HTTP trên PC: âm thanh (pycaw), phím tắt, mở app, thông số, tin nhắn, icon, USB |
| `msgsrc.py` | Đọc tin nhắn trên PC (xem mục bên dưới) |
| `icons.py` | Lấy icon thật của app từ Start menu / file .exe, lưu `icons/<n>.png` |
| `index.html` | Giao diện (dùng chung cho app Android và trình duyệt) |
| `config.json` | Cổng, PIN, danh sách nút, model AI (`ai_model`, `ai_fallback`) |
| `gemini_key.txt` | Gemini API key (bí mật, không chia sẻ, không đưa lên git) |
| `pin.txt` | PIN cho kết nối Wi‑Fi (không đưa lên git) |
| `zalosend.py` | Gửi tin trả lời trên Zalo PC sau khi đã xác nhận |
| `claude_bridge.py` | Hàng đợi câu hỏi Claude Code ↔ tablet |
| `claude_hook.py` | Hook của Claude Code: đẩy câu hỏi / xin quyền lên tablet |
| `claude_status.py`, `claude_status.json` | Status line của Claude Code, lưu số liệu usage cho tablet |
| `run.pyw` | "Người gác": chạy `server.py`, tự khởi động lại nếu chương trình tắt |
| `android/` | Mã nguồn app Android + `build.ps1` (build không cần Gradle) |
| `PCDeck.apk` | File cài app trên tablet |
| `pcdeck.log`, `crash.log` | Nhật ký hoạt động / lỗi |
| `tablet_removed_system_apps.txt` | Danh sách app hệ thống đã gỡ trên tablet (để khôi phục) |

## Chạy và tự khởi động

- Tự chạy khi Windows khởi động: lối tắt `PC Deck.lnk` trong thư mục Startup, chạy `pythonw.exe run.pyw` bằng **Python 3.12**.
- Chạy tay: `py -3.12 C:\Users\herei\PCDeck\run.pyw`
- Thư viện: `pycaw psutil pywin32 uiautomation pillow` (cài cho Python 3.12).
- Tường lửa: quy tắc **"PC Deck 8800"** mở cổng 8800 cho mạng nội bộ.

## Cài trên máy mới

Có thể đưa nguyên mục này cho Claude Code ở máy mới, kèm câu: "Cài PC Deck theo mục *Cài trên máy mới* trong README của https://github.com/khanhminhh/PCDeck".

1. **Tải code:** `git clone https://github.com/khanhminhh/PCDeck.git C:\Users\<tên user>\PCDeck`
2. **Python 3.12** (`winget install Python.Python.3.12`), rồi cài thư viện: `py -3.12 -m pip install pycaw psutil pywin32 uiautomation pillow`
3. **adb** để kết nối qua USB: cài Android SDK platform-tools vào `C:\Android\sdk\platform-tools`, hoặc `winget install Google.PlatformTools` (server tự tìm `adb` trong PATH).
4. **Tạo các file bí mật** (không có trên GitHub, phải tự tạo hoặc chép từ máy cũ):
   - `pin.txt`: PIN Wi‑Fi, một dòng (vd `1234`);
   - `gemini_key.txt`: Gemini API key, lấy tại https://aistudio.google.com/apikey
5. **Tường lửa** (PowerShell quyền Admin): `New-NetFirewallRule -DisplayName "PC Deck 8800" -Direction Inbound -Protocol TCP -LocalPort 8800 -Profile Private -Action Allow`
6. **Tự chạy khi khởi động:** tạo lối tắt `PC Deck.lnk` trong `shell:startup`, trỏ tới `pythonw.exe` của Python 3.12 với tham số `run.pyw`, thư mục chạy là thư mục PCDeck.
7. **Nút trên Deck:** các nút "App trên PC" chỉ chạy nếu máy mới có app đó. Sửa lại trên tablet (bánh răng → Sửa / thêm nút) để chọn app của máy mới.
8. **Claude Code trên tablet** (tuỳ chọn): thêm vào `~/.claude/settings.json` của máy mới, đổi đường dẫn cho đúng:
   ```json
   "statusLine": {"type": "command", "command": "py -3.12 C:/Users/<tên user>/PCDeck/claude_status.py", "refreshInterval": 30},
   "hooks": {
     "PreToolUse": [{"matcher": "AskUserQuestion", "hooks": [{"type": "command", "command": "py -3.12 C:/Users/<tên user>/PCDeck/claude_hook.py", "timeout": 130}]}],
     "PermissionRequest": [{"hooks": [{"type": "command", "command": "py -3.12 C:/Users/<tên user>/PCDeck/claude_hook.py", "timeout": 130}]}]
   }
   ```
9. **Tablet:** không cần cài lại. Cắm USB là chạy (cần bật Gỡ lỗi USB trên tablet và bấm "Cho phép" khi máy mới hỏi). Dùng Wi‑Fi thì vào bánh răng, nhập IP máy mới và PIN trong `pin.txt`. Nếu tablet mới thì cài `PCDeck.apk` có sẵn trong repo.
10. Chỉ cần JDK 17 và Android SDK (build-tools 34, platform android-34) khi muốn **build lại** app.

## Đọc tin nhắn trên PC (`msgsrc.py`)

1. **Zalo PC** không dùng thông báo của Windows mà có popup riêng (cửa sổ `Chrome_WidgetWin_1` khoảng 352×82). Cứ 1 giây chương trình kiểm tra popup có hiện không; nếu có thì đọc chữ bằng **UI Automation**.
2. **Messenger / Facebook / Discord:** đọc bảng `Notification` trong `%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db`, chỉ khi file thay đổi. Messenger cần mở messenger.com hoặc facebook.com trên Chrome/Edge và cho phép thông báo.
3. Tin được giữ trong bộ nhớ, tối đa 80 tin. Tablet tải lại danh sách khi số phiên bản `msg_ver` thay đổi.

## Sửa nút bằng `config.json`

Cách nhanh nhất là sửa trên tablet (xem mục "Sửa / thêm / xoá nút trên tablet"). Muốn sửa tay thì sửa `config.json` rồi tải lại trang trên tablet. Icon được tạo lại tự động. Loại `cmd` chỉ tạo được bằng cách sửa file này.

```json
{"label": "Tên", "icon": "globe", "type": "app",  "target": "<AppID Start menu>"}
{"label": "Tên", "type": "keys",   "target": "ctrl+shift+m"}
{"label": "Tên", "type": "open",   "target": "https://... hoặc đường dẫn"}
{"label": "Tên", "type": "cmd",    "target": "lệnh"}
{"label": "Tên", "type": "system", "target": "lock | monitor_off | sleep | mic"}
```

- Lấy AppID bằng PowerShell: `Get-StartApps`.
- Có thể thêm `"icon_app": "<AppID>"` hoặc `"icon_file": "đường/dẫn.png"` để chọn icon riêng.

## App Android (`android/`)

- Viết bằng Java + WebView. Giao diện `index.html` được đóng gói sẵn trong app (assets).
- Build: `powershell -File android\build.ps1` (dùng aapt2 → javac → d8 → zipalign → apksigner). Kết quả là `PCDeck.apk`.
- Khoá ký `android/pcdeck.keystore` và mật khẩu `android/keystore_pass.txt` chỉ để trên máy. Lần đầu build trên máy mới thì script tự tạo cả hai. Khi đó APK mới có chữ ký khác, nên phải gỡ bản cũ trên tablet trước khi cài.
- Cài qua USB: `C:\Android\sdk\platform-tools\adb.exe install -r PCDeck.apk`
- Công cụ đã cài trên PC: JDK 17 (Microsoft OpenJDK) và Android SDK tại `C:\Android\sdk` (build-tools 34, platform android-34, platform-tools).
- App mở toàn màn hình, xoay ngang, giữ màn hình sáng, chặn nút Back.

## Lỗi đã gặp và cách sửa

| Hiện tượng | Nguyên nhân | Cách sửa |
|---|---|---|
| Thỉnh thoảng "Mất kết nối PC" | Server crash `0xc0000005` trong `_ctypes`: gọi COM ở nhiều luồng + `CoUninitialize`, và `ctypes.cast` làm đối tượng COM bị Release hai lần (micro) | Dồn mọi lệnh âm thanh về 1 luồng COM, dùng chế độ MTA (`sys.coinit_flags = 0`), đổi sang `QueryInterface`, chạy `gc.collect()` trên luồng COM. Thêm `run.pyw` tự khởi động lại và `faulthandler` ghi `crash.log` |
| App trên tablet màn hình đen (hay gặp ngay sau khi cài bản mới) | WebView của Android bị treo | Khởi động lại tablet |
| Tablet đòi factory reset (26/11) | Rất có thể do đã gỡ app hệ thống (Gọi điện, Danh bạ, Tin nhắn) trên máy có SIM | Đã reset; **không gỡ app hệ thống nữa** |
| Nhãn "ZALO" làm vỡ bố cục | Trùng tên class `.app` với khung chính | Đổi tên thành `.src` |

## Tối ưu tablet đã làm

- Sau lần factory reset (26/11), chỉ gỡ lại các app không phải app hệ thống.
- **Gỡ hẳn (trước reset):** TFT, Chemistry Lab, Moonlight, Microsoft Teams, Netflix, WPS Office, Squid, GlideX, Discord.
- ~~Gỡ app hệ thống~~ (đã bỏ sau sự cố 26/11). Trước đây: **Gỡ app hệ thống cho người dùng** (khôi phục được bằng `adb shell cmd package install-existing <gói>`): xem danh sách trong `tablet_removed_system_apps.txt`.
- **Giữ lại:** YouTube, Cloudflare 1.1.1.1, Cốc Cốc.
- Màn hình luôn sáng khi sạc; hiệu ứng chuyển cảnh 0.5x.
- Kết quả: RAM trống tăng từ 1,36 GB lên 1,72 GB.

## Trợ lý AI bằng giọng nói

- Ô **Trợ lý AI** ở dưới các nút. Chạm mic rồi nói. Im lặng 3 giây thì tự dừng (chưa nói gì thì huỷ, đã nói thì chốt câu).
- **Nhận giọng nói:** dịch vụ Google trên tablet (tiếng Việt, cần Internet).
- **AI:** tablet gọi thẳng Gemini API, PC chỉ cấp key và thực hiện lệnh.
  - Model chính `ai_model` = `gemini-3.5-flash-lite` (nhanh nhất khi thử, khoảng 4 giây).
  - Nếu model chính quá tải (503/429) hoặc quá 25 giây thì thử lần lượt `ai_fallback`.
- **Tra cứu web:** key miễn phí không có quota Google Search (luôn báo 429). Vì vậy PC tra DuckDuckGo (`/api/ai/search`), đọc 3 trang đầu, rồi Gemini tóm tắt. Trang dựng bằng JavaScript (vd giá vàng SJC) thường không đọc được số. Bật billing cho key thì sẽ dùng Google Search của Gemini, chính xác hơn.
- **Xác nhận bằng giọng nói:** chỉ các câu có chữ "gửi" ("gửi", "gửi đi", "ok gửi"…). Sau khi soạn nháp, mic tự nghe tiếp. Vì vậy tiếng nói trong phòng có chữ "gửi" cũng sẽ gửi.
- **Sau khi cài APK mới**, WebView hay bị treo (màn hình đen). Cách xử lý: `adb shell am force-stop vn.pcdeck`, cài, rồi `adb reboot`.
- **Key:** dán Gemini API key vào `gemini_key.txt` (một dòng). Tablet lấy key qua `/api/ai` (USB, hoặc Wi‑Fi có PIN).
- **AI làm được:**
  - mở app hoặc bấm nút trên PC (`/api/ai/open`: khớp tên nút Deck trước, rồi tới app trong Start menu);
  - soạn trả lời tin nhắn;
  - tra cứu web (DuckDuckGo qua PC, xem ở trên);
  - phát/dừng nhạc, đặt âm lượng.
- **Trả lời tin nhắn:** AI chỉ soạn **bản nháp**. Bấm **Gửi** hoặc nói "gửi đi" thì PC mới gửi (`zalosend.py`, chỉ hỗ trợ Zalo):
  - tìm cuộc trò chuyện bằng ô tìm kiếm Zalo;
  - **kiểm tra tên ở tiêu đề chat có khớp không**; không khớp thì dừng, không gõ gì;
  - dán nội dung rồi Enter;
  - khôi phục clipboard và vị trí chuột.
- **Lưu ý riêng tư:** mỗi câu hỏi gửi kèm 15 tin nhắn mới nhất cho Gemini để AI hiểu ngữ cảnh.

## Trả lời câu hỏi của Claude Code và xem usage

- **Câu hỏi / xin quyền:** `~/.claude/settings.json` có 2 hook gọi `claude_hook.py`: PreToolUse (AskUserQuestion) và PermissionRequest.
  - Nếu tablet đang kết nối (đã gọi `/api/state` trong 8 giây gần nhất), câu hỏi hiện thành bảng trên tablet. Có các lựa chọn, ô "gõ câu trả lời khác", và nút **Trả lời trên PC**.
  - Trong lúc chờ (tối đa 110 giây), terminal **không** hiện câu hỏi.
  - Bấm "Trả lời trên PC", hết giờ, hoặc tablet mất kết nối thì Claude Code hỏi trên terminal như bình thường.
  - Server: `claude_bridge.py` (`/api/claude/ask`, `/api/claude/answer`).
- **Usage:** status line `claude_status.py` lưu dữ liệu Claude Code gửi vào `claude_status.json`, gồm giới hạn 5 giờ, tuần và context. Ô đồng hồ trên tablet hiện các số này kèm giờ reset. Số chỉ cập nhật khi có phiên Claude Code đang mở (status line chạy lại mỗi 30 giây).

## Sửa / thêm / xoá nút trên tablet

- Bấm bánh răng, chọn **Sửa / thêm nút trên Deck**. Chạm một nút để sửa, hoặc chọn **+ Thêm nút**, xong bấm **Xong**.
- **Xoá nút:** ở chế độ sửa, chạm dấu **×** ở góc nút. Nút đổi thành "Xoá?", chạm lần nữa trong 3 giây thì mới xoá. Hoặc mở bảng sửa nút rồi bấm **Xoá nút**.
- Có 4 loại nút:
  - **App trên PC:** danh sách app trong Start menu của chính máy đó (`/api/apps`), nên dùng được cho nhiều PC khác nhau.
  - **Chức năng:** khoá máy, tắt màn hình, ngủ, mic, Explorer, Task Manager, chụp màn hình, Desktop, Cài đặt, đa nhiệm, clipboard, nhạc.
  - **Phím tắt:** gõ tự do, ví dụ `ctrl+shift+m`.
  - **Link / thư mục.**
- Lưu qua `/api/buttons`: ghi vào `config.json` và tự tạo icon. Không cho tạo nút loại `cmd` (chạy lệnh) từ tablet, vì lý do an toàn. Tối đa 24 nút.

## Việc còn lại

- [ ] Nối khu vực LED với app điều khiển LED.
- [ ] (Tuỳ chọn) Tắt WebView debugging trong `MainActivity.java` khi không cần gỡ lỗi nữa.
- [ ] Nên đặt IP cố định cho PC trong router để Wi‑Fi dự phòng không bị đổi địa chỉ.
