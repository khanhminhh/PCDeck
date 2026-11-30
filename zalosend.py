"""Gửi tin nhắn Zalo trên PC bằng UI Automation (dùng cho trợ lý AI trên tablet).

An toàn: chỉ dán và gửi sau khi đã xác nhận tiêu đề cuộc trò chuyện đang mở khớp đúng tên người nhận.
Nếu không khớp thì dừng, không gõ gì vào ô chat.
"""
import time, unicodedata, subprocess, threading
import win32api, win32clipboard, win32con, win32gui

LOCK = threading.Lock()


def norm(s):
    s = unicodedata.normalize("NFD", str(s).replace("\xa0", " ")).replace("đ", "d").replace("Đ", "D")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    for p in ("nhom:", "cong dong:"):
        if s.startswith(p):
            s = s[len(p):]
    return " ".join(s.split())


def _zalo_hwnd():
    found = []

    def cb(h, _):
        if win32gui.GetWindowText(h) == "Zalo" and win32gui.GetClassName(h) == "Chrome_WidgetWin_1":
            l, t, r, b = win32gui.GetWindowRect(h)
            if r - l > 600 and b - t > 400:
                found.append(h)
    win32gui.EnumWindows(cb, None)
    return found[0] if found else None


def _clip_get():
    try:
        win32clipboard.OpenClipboard()
        try:
            return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        except Exception:
            return None
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        return None


def _clip_set(text):
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
                return
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            time.sleep(0.1)


def _keys(*vks):
    for k in vks:
        win32api.keybd_event(k, 0, 0, 0)
    for k in reversed(vks):
        win32api.keybd_event(k, 0, 2, 0)


def _paste():
    _keys(0x11, ord("V"))


def _activate(h):
    if win32gui.IsIconic(h):
        win32gui.ShowWindow(h, win32con.SW_RESTORE)
    win32api.keybd_event(0x12, 0, 0, 0)          # nhấn Alt để Windows cho phép đổi cửa sổ trước
    try:
        win32gui.SetForegroundWindow(h)
    finally:
        win32api.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.4)
    return win32gui.GetForegroundWindow() == h


def _header(win, left):
    """Tên cuộc trò chuyện đang mở: chữ đầu tiên ở thanh tiêu đề khung chat."""
    wr = win.BoundingRectangle
    best = None
    for c, _ in _walk(win, 22):
        if c.ControlTypeName != "TextControl" or not c.Name:
            continue
        r = c.BoundingRectangle
        if wr.top + 30 <= r.top <= wr.top + 80 and left <= r.left <= left + 400 and r.height() > 15:
            if best is None or r.top < best[1]:
                best = (c.Name, r.top)
    return best[0] if best else ""


def _walk(root, maxdepth):
    stack = [(root, 0)]
    while stack:
        c, d = stack.pop()
        yield c, d
        if d < maxdepth and c.AutomationId not in ("messageView", "conversationList"):
            for ch in reversed(c.GetChildren()):
                stack.append((ch, d + 1))


def _find(win, aid):
    for c, _ in _walk(win, 24):
        if c.AutomationId == aid:
            return c
    return None


def send(to, text, dry=False, log=print):
    """Mở cuộc trò chuyện `to` trong Zalo PC và gửi `text`. dry=True: chỉ mở và kiểm tra, không gửi."""
    import uiautomation as auto
    if not to or not text:
        raise ValueError("thiếu người nhận hoặc nội dung")
    with LOCK, auto.UIAutomationInitializerInThread():
        h = _zalo_hwnd()
        if not h:
            subprocess.Popen(["explorer.exe", r"shell:AppsFolder\com.vng.zalo"])
            for _ in range(20):
                time.sleep(0.5)
                h = _zalo_hwnd()
                if h:
                    break
            if not h:
                raise RuntimeError("không mở được Zalo PC")
        if not _activate(h):
            subprocess.Popen(["explorer.exe", r"shell:AppsFolder\com.vng.zalo"])
            time.sleep(1.0)
            if win32gui.GetForegroundWindow() != h:
                raise RuntimeError("không đưa được cửa sổ Zalo lên trước")
        win = auto.ControlFromHandle(h)
        old_clip, old_pos = _clip_get(), win32api.GetCursorPos()
        try:
            box = _find(win, "contact-search-input")
            if box is None:
                raise RuntimeError("không thấy ô tìm kiếm Zalo")
            box.Click(simulateMove=False)
            time.sleep(0.2)
            _keys(0x11, ord("A"))
            q = to.strip()
            for p in ("Nhóm:", "Cộng đồng:"):
                if q.startswith(p):
                    q = q[len(p):].strip()
            _clip_set(q)
            _paste()
            time.sleep(1.5)                          # chờ kết quả tìm kiếm
            _keys(0x0D)                               # Enter: mở kết quả đầu tiên
            time.sleep(1.2)
            inp = _find(win, "chatInput")
            if inp is None:
                raise RuntimeError("không mở được khung chat")
            head = _header(win, inp.BoundingRectangle.left)
            if norm(head) != norm(to):
                _keys(0x1B)
                raise RuntimeError(f"cuộc trò chuyện mở ra là '{head}', không khớp '{to}' nên KHÔNG gửi")
            rich = _find(win, "richInput") or inp
            rich.Click(simulateMove=False)
            time.sleep(0.2)
            _clip_set(text)
            _paste()
            time.sleep(0.3)
            if dry:
                _keys(0x11, ord("A"))
                _keys(0x2E)                           # xoá nháp, không gửi
            else:
                _keys(0x0D)
            log("zalo send", head, "dry" if dry else "sent", len(text))
            return head
        finally:
            time.sleep(0.2)
            if old_clip is not None:
                _clip_set(old_clip)
            win32api.SetCursorPos(old_pos)


if __name__ == "__main__":
    import sys
    print(send(sys.argv[1], sys.argv[2], dry="--dry" in sys.argv))
