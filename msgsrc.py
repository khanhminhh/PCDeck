"""Đọc tin nhắn mới trên PC (Zalo, Messenger, Discord) để đẩy sang tablet.

Hai nguồn, đều rất nhẹ:
  1. Thông báo Windows (Discord desktop, Messenger/Facebook qua Chrome/Edge):
     chỉ stat() file wpndatabase mỗi 2s, có thay đổi mới đọc bảng Notification.
  2. Zalo PC dùng popup riêng (cửa sổ Chrome_WidgetWin_1 nhỏ ~352x82):
     mỗi 1s kiểm tra popup có hiện không; hiện thì đọc chữ bằng UI Automation.
"""
import ctypes, ctypes.wintypes as w, os, re, sqlite3, threading, time
import xml.etree.ElementTree as ET

import psutil

user32 = ctypes.windll.user32
WPN = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db")


class Messages:
    def __init__(self, log=None):
        self.items = []          # mới nhất ở đầu
        self.ver = 0
        self.lock = threading.Lock()
        self.seq = 0
        self.log = log or (lambda *a: None)
        self._last_zalo = ""
        threading.Thread(target=self._toast_loop, daemon=True).start()
        threading.Thread(target=self._zalo_loop, daemon=True).start()

    # ---------- dữ liệu ----------
    def add(self, app, title, text, ts=None, key=None):
        title, text = (title or "").strip(), (text or "").strip()
        if not title and not text:
            return
        with self.lock:
            for it in self.items[:20]:
                if it["app"] == app and it["title"] == title and it["text"] == text:
                    return
            self.seq += 1
            self.items.insert(0, {"id": str(self.seq), "app": app, "title": title, "text": text,
                                  "time": int((ts or time.time()) * 1000), "key": key})
            del self.items[80:]
            self.ver += 1
        self.log("msg", app, title, text[:60])

    def dismiss(self, mid):
        with self.lock:
            self.items = [i for i in self.items if i["id"] != mid]
            self.ver += 1

    def clear(self):
        with self.lock:
            self.items = []
            self.ver += 1

    def get(self, mid):
        with self.lock:
            return next((i for i in self.items if i["id"] == mid), None)

    def snapshot(self):
        with self.lock:
            return {"ver": self.ver, "items": [{k: v for k, v in i.items() if k != "key"} for i in self.items]}

    # ---------- 1. thông báo Windows ----------
    @staticmethod
    def _classify(handler, xml):
        h = handler.lower()
        low = xml.lower()
        if "discord" in h:
            return "Discord"
        if "zalo" in h:
            return "Zalo"
        if "messenger" in h:
            return "Messenger"
        if h in ("chrome",) or "msedge" in h or "microsoftedge" in h or "chrome" in h:
            if "messenger.com" in low:
                return "Messenger"
            if "facebook.com" in low:
                return "Facebook"
            if "discord.com" in low:
                return "Discord"
            if "zalo.me" in low:
                return "Zalo"
        return None

    @staticmethod
    def _texts(xml):
        try:
            root = ET.fromstring(xml)
        except ET.ParseError:
            return []
        return [(t.text or "").strip() for t in root.iter("text")
                if (t.text or "").strip() and t.get("placement") != "attribution"]

    def _toast_loop(self):
        last_sig, last_order = None, None
        while True:
            try:
                sig = tuple(os.stat(p).st_mtime_ns if os.path.exists(p) else 0
                            for p in (WPN, WPN + "-wal"))
                if sig != last_sig:
                    last_sig = sig
                    c = sqlite3.connect(f"file:{WPN}?mode=ro", uri=True, timeout=1)
                    try:
                        if last_order is None:   # lần đầu: lấy cả tin còn trong Action Center (24h)
                            cut = (time.time() - 86400 + 11644473600) * 10_000_000
                            q = "n.ArrivalTime > ?"
                            arg = cut
                        else:
                            q = "n.\"Order\" > ?"
                            arg = last_order
                        rows = c.execute(f"""select n."Order", h.PrimaryId, n.Payload, n.ArrivalTime
                                             from Notification n join NotificationHandler h on h.RecordId=n.HandlerId
                                             where n.Type='toast' and {q} order by n."Order" """, (arg,)).fetchall()
                        mx = c.execute('select max("Order") from Notification').fetchone()[0] or 0
                    finally:
                        c.close()
                    for order, handler, payload, arrival in rows:
                        xml = payload.decode("utf-8", "ignore") if isinstance(payload, bytes) else str(payload)
                        app = self._classify(handler or "", xml)
                        if not app:
                            continue
                        t = self._texts(xml)
                        if not t:
                            continue
                        ts = arrival / 10_000_000 - 11644473600 if arrival else None
                        self.add(app, t[0], "\n".join(t[1:]), ts)
                    last_order = max(last_order or 0, mx)
            except Exception as e:
                self.log("toast err", e)
            time.sleep(2)

    # ---------- 2. popup của Zalo PC ----------
    def _zalo_popups(self):
        pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "zalo.exe"}
        found = []
        if not pids:
            return found

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cb(h, _):
            pid = w.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value in pids and user32.IsWindowVisible(h):
                r = w.RECT()
                user32.GetWindowRect(h, ctypes.byref(r))
                ww, hh = r.right - r.left, r.bottom - r.top
                cls = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(h, cls, 64)
                # popup tin nhắn: cửa sổ nhỏ, không phải cửa sổ chính
                if cls.value == "Chrome_WidgetWin_1" and 200 <= ww <= 500 and 50 <= hh <= 260:
                    found.append(h)
            return True

        user32.EnumWindows(cb, 0)
        return found

    def _read_popup(self, hwnd):
        import uiautomation as auto
        ctl = auto.ControlFromHandle(hwnd)
        texts = []
        for c, _ in auto.WalkControl(ctl, maxDepth=25):
            n = (c.Name or "").strip()
            if n and c.ControlTypeName in ("TextControl", "HyperlinkControl", "ImageControl", "GroupControl", "ButtonControl"):
                if n not in texts and n.lower() not in ("zalo", "close", "đóng", "x", "trả lời", "reply"):
                    texts.append(n)
        return texts

    def _zalo_loop(self):
        import comtypes
        comtypes.CoInitializeEx(0)   # MTA, khởi tạo một lần, không gỡ (tránh crash khi dọn rác)
        while True:
            try:
                pops = self._zalo_popups()
                if pops:
                    import uiautomation  # noqa: F401  (chỉ nạp khi cần)
                    if True:
                        for h in pops:
                            t = [x for x in self._read_popup(h) if len(x) > 1]   # bỏ ký tự rời của icon
                            sig = "|".join(t)
                            if t and sig != self._last_zalo:
                                self._last_zalo = sig
                                self.log("zalo popup", t)
                                self.add("Zalo", t[0], "\n".join(t[1:]))
                else:
                    self._last_zalo = ""
            except Exception as e:
                self.log("zalo err", e)
            time.sleep(1)


def open_app(item):
    """Bấm tin trên tablet -> mở app tương ứng trên PC."""
    import subprocess
    app = item["app"]
    if app == "Zalo":
        subprocess.Popen(["explorer.exe", r"shell:AppsFolder\com.vng.zalo"])
    elif app == "Messenger":
        os.startfile("https://www.messenger.com/")
    elif app == "Facebook":
        os.startfile("https://www.facebook.com/")
    elif app == "Discord":
        os.startfile("discord://")


if __name__ == "__main__":   # chạy thử: in ra tin mới
    m = Messages(log=print)
    while True:
        time.sleep(5)
