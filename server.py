"""PC Deck - bảng điều khiển PC chạy trên tablet qua trình duyệt.

Chạy:  py -3.12 server.py      (hoặc pythonw để chạy ẩn)
Tablet: mở http://<IP-PC>:8800 trong Chrome -> "Thêm vào màn hình chính".
"""
import sys
sys.coinit_flags = 0   # COM chế độ MTA cho cả tiến trình: đối tượng COM giải phóng ở luồng nào cũng an toàn
import ctypes, json, os, subprocess, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

import comtypes, psutil
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from comtypes import CLSCTX_ALL
from ctypes import cast, POINTER

from concurrent.futures import ThreadPoolExecutor
import claude_bridge

HERE = os.path.dirname(os.path.abspath(__file__))
# Mọi lệnh COM (âm thanh) chạy trên MỘT luồng cố định. Trước đây mỗi request một luồng
# + CoUninitialize -> đối tượng COM bị giải phóng sau khi COM đã tắt -> crash _ctypes (0xc0000005).
COM = ThreadPoolExecutor(max_workers=1, initializer=lambda: comtypes.CoInitializeEx(0))


def _in_com(fn, a, k):
    import gc
    try:
        return fn(*a, **k)
    finally:
        gc.collect()   # dọn đối tượng COM ngay trên luồng COM, không để luồng khác dọn


def com(fn, *a, **k):
    return COM.submit(_in_com, fn, a, k).result(timeout=5)
CFG_PATH = os.path.join(HERE, "config.json")
user32 = ctypes.windll.user32


PIN_PATH = os.path.join(HERE, "pin.txt")   # PIN Wi-Fi để riêng, không đưa lên git


def load_cfg():
    with open(CFG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    if os.path.exists(PIN_PATH):
        with open(PIN_PATH, encoding="utf-8") as f:
            cfg["pin"] = f.read().strip()
    return cfg


# ---------------- Âm thanh ----------------
def _endpoint(dev):
    # QueryInterface (đúng chuẩn, có AddRef) thay vì ctypes.cast: cast tạo con trỏ thứ hai
    # không AddRef -> bị Release hai lần khi dọn rác -> crash 0xc0000005.
    return dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)


def _speaker():
    d = AudioUtilities.GetSpeakers()
    ev = getattr(d, "EndpointVolume", None)
    if ev is not None:
        return ev
    return _endpoint(getattr(d, "_dev", d))


def _mic():
    d = AudioUtilities.GetMicrophone()
    if d is None:
        return None
    return _endpoint(d)


_names = {}


def pretty_name(proc):
    """Tên hiển thị của app: lấy FileDescription trong file .exe (vd 'Steam', 'Google Chrome')."""
    try:
        exe = proc.exe()
    except Exception:
        return proc.name().removesuffix(".exe")
    if exe not in _names:
        title = os.path.basename(exe).removesuffix(".exe")
        try:
            import win32api
            lang, cp = win32api.GetFileVersionInfo(exe, "\\VarFileInfo\\Translation")[0]
            d = win32api.GetFileVersionInfo(exe, f"\\StringFileInfo\\{lang:04x}{cp:04x}\\FileDescription")
            if d and d.strip():
                title = d.strip()
        except Exception:
            pass
        _names[exe] = title
    return _names[exe]


def audio_state():
    out = {"master": None, "muted": None, "mic_muted": None, "apps": []}
    try:
        sp = _speaker()
        out["master"] = round(sp.GetMasterVolumeLevelScalar() * 100)
        out["muted"] = bool(sp.GetMute())
    except Exception:
        pass
    try:
        m = _mic()
        if m is not None:
            out["mic_muted"] = bool(m.GetMute())
    except Exception:
        pass
    seen = {}
    for s in AudioUtilities.GetAllSessions():
        if not s.Process:
            continue
        name = s.Process.name().removesuffix(".exe")
        try:
            v = s.SimpleAudioVolume
            if name not in seen:
                seen[name] = {"name": name, "title": pretty_name(s.Process), "pid": s.ProcessId,
                              "vol": round(v.GetMasterVolume() * 100), "muted": bool(v.GetMute())}
        except Exception:
            pass
    out["apps"] = sorted(seen.values(), key=lambda a: a["name"].lower())
    return out


def set_master(vol=None, mute=None):
    sp = _speaker()
    if vol is not None:
        sp.SetMasterVolumeLevelScalar(max(0, min(100, float(vol))) / 100, None)
    if mute is not None:
        sp.SetMute(int(bool(mute)), None)


def set_mic(mute):
    m = _mic()
    if m is not None:
        m.SetMute(int(bool(mute)), None)


def set_app(name, vol=None, mute=None):
    for s in AudioUtilities.GetAllSessions():
        if s.Process and s.Process.name().removesuffix(".exe") == name:
            v = s.SimpleAudioVolume
            if vol is not None:
                v.SetMasterVolume(max(0, min(100, float(vol))) / 100, None)
            if mute is not None:
                v.SetMute(int(bool(mute)), None)


# ---------------- Phím / hệ thống ----------------
VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 0x09, "esc": 0x1B,
      "enter": 0x0D, "space": 0x20, "printscreen": 0x2C, "del": 0x2E,
      "play": 0xB3, "next": 0xB0, "prev": 0xB1, "stop": 0xB2,
      "volup": 0xAF, "voldown": 0xAE, "volmute": 0xAD}
for i in range(1, 25):
    VK[f"f{i}"] = 0x6F + i


def press(combo):
    keys = []
    for k in combo.lower().split("+"):
        k = k.strip()
        keys.append(VK[k] if k in VK else ord(k.upper()))
    ext = {0x5B, 0xB0, 0xB1, 0xB2, 0xB3, 0xAD, 0xAE, 0xAF, 0x2E}
    for k in keys:
        user32.keybd_event(k, 0, 1 if k in ext else 0, 0)
    for k in reversed(keys):
        user32.keybd_event(k, 0, (1 if k in ext else 0) | 2, 0)


def run_action(a):
    t = a.get("type")
    if t == "app":       # AppID từ Start menu
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{a['target']}"])
    elif t == "open":    # file, thư mục hoặc URL
        os.startfile(a["target"])
    elif t == "keys":
        press(a["target"])
    elif t == "cmd":
        subprocess.Popen(a["target"], shell=True, creationflags=0x08000000)
    elif t == "system":
        x = a["target"]
        if x == "lock":
            user32.LockWorkStation()
        elif x == "monitor_off":
            user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
        elif x == "sleep":
            subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
        elif x == "mic":
            m = _mic()
            if m is not None:
                m.SetMute(int(not m.GetMute()), None)
    else:
        raise ValueError(f"unknown action {t}")


# ---------------- Thông số máy ----------------
class Stats:
    def __init__(self):
        self.data = {}
        self._net = psutil.net_io_counters()
        self._t = time.time()
        self.gpu = None
        self.last_req = 0.0
        threading.Thread(target=self._gpu_loop, daemon=True).start()

    def _gpu_loop(self):
        try:
            import win32pdh
            q = win32pdh.OpenQuery()
            path = r"\GPU Engine(*engtype_3D)\Utilization Percentage"
            ctrs = []
            last = 0
            while True:
                if time.time() - self.last_req > 10:   # không ai xem -> ngủ, không tốn CPU
                    self.gpu = None
                    time.sleep(2)
                    continue
                if time.time() - last > 30:   # tiến trình mới -> mở lại danh sách counter
                    for c in ctrs:
                        win32pdh.RemoveCounter(c)
                    ctrs = [win32pdh.AddCounter(q, p) for p in win32pdh.ExpandCounterPath(path)]
                    win32pdh.CollectQueryData(q)
                    last = time.time()
                    time.sleep(1)
                win32pdh.CollectQueryData(q)
                tot = 0.0
                for c in ctrs:
                    try:
                        tot += win32pdh.GetFormattedCounterValue(c, win32pdh.PDH_FMT_DOUBLE)[1]
                    except Exception:
                        pass
                self.gpu = round(min(100.0, tot))
                time.sleep(2)
        except Exception:
            self.gpu = None

    def snapshot(self):
        now = time.time()
        self.last_req = now
        n = psutil.net_io_counters()
        dt = max(0.001, now - self._t)
        down = (n.bytes_recv - self._net.bytes_recv) / dt
        up = (n.bytes_sent - self._net.bytes_sent) / dt
        self._net, self._t = n, now
        vm = psutil.virtual_memory()
        return {"cpu": round(psutil.cpu_percent()), "ram": round(vm.percent),
                "ram_used": round(vm.used / 2**30, 1), "ram_total": round(vm.total / 2**30, 1),
                "gpu": self.gpu, "down": down, "up": up}


STATS = Stats()

from msgsrc import Messages, open_app
MSGS = Messages(log=lambda *a: log(*a))


# ---------------- Icon thật của app ----------------
_icons = {"mtime": None, "map": {}}


def icon_map():
    """Tạo lại icon khi config.json thay đổi (lần đầu có thể mất vài giây)."""
    mt = os.path.getmtime(CFG_PATH)
    if _icons["mtime"] != mt:
        try:
            from icons import build_icons
            _icons["map"] = build_icons(load_cfg().get("buttons", []))
        except Exception as e:
            log("icons", repr(e))
        _icons["mtime"] = mt
    return _icons["map"]


# ---------------- Kết nối USB (adb reverse) ----------------
ADB = r"C:\Android\sdk\platform-tools\adb.exe"
if not os.path.exists(ADB):   # máy khác: dùng adb trong PATH (vd cài bằng winget Google.PlatformTools)
    import shutil
    ADB = shutil.which("adb") or "adb"


def usb_keeper(port):
    """Theo dõi tablet cắm USB (adb track-devices, không tốn CPU khi chờ).
    Mỗi khi có thiết bị: adb reverse -> trên tablet, 127.0.0.1:port đi thẳng qua cáp tới PC."""
    if not os.path.exists(ADB):
        return
    NOWIN = 0x08000000
    while True:
        try:
            p = subprocess.Popen([ADB, "track-devices"], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, creationflags=NOWIN)
            buf = b""
            while True:
                ch = p.stdout.read(4)            # mỗi lần đổi: 4 ký tự hex độ dài + danh sách
                if not ch:
                    break
                n = int(ch, 16)
                data = p.stdout.read(n) if n else b""
                for line in data.decode(errors="ignore").splitlines():
                    parts = line.split("\t")
                    if len(parts) == 2 and parts[1] == "device":
                        r = subprocess.run([ADB, "-s", parts[0], "reverse", f"tcp:{port}", f"tcp:{port}"],
                                           capture_output=True, creationflags=NOWIN, timeout=10)
                        log("usb reverse", parts[0], r.returncode)
        except Exception as e:
            log("usb keeper", repr(e))
        time.sleep(5)


# ---------------- Trợ lý AI: mở app theo tên ----------------
_start_apps = {"list": None}


def start_apps():
    if _start_apps["list"] is None:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                                 capture_output=True, timeout=30, creationflags=0x08000000).stdout.decode("utf-8", "ignore")
            _start_apps["list"] = [(a["Name"], a["AppID"]) for a in json.loads(out)]
        except Exception as e:
            log("startapps", repr(e))
            return []
    return _start_apps["list"]


def ai_open(name, cfg):
    """Mở app/nút theo tên nói: ưu tiên nút trên Deck, sau đó app trong Start menu."""
    from zalosend import norm
    q = norm(name)
    if not q:
        raise ValueError("thiếu tên app")
    btns = cfg.get("buttons", [])
    for b in btns:
        if norm(b.get("label", "")) == q:
            run_action(b) if not (b.get("type") == "system" and b.get("target") == "mic") else com(run_action, b)
            return b["label"]
    apps = start_apps()
    for test in (lambda n: n == q, lambda n: n.startswith(q), lambda n: q in n,
                 lambda n: all(w in n for w in q.split())):
        for b in btns:
            if test(norm(b.get("label", ""))):
                run_action(b)
                return b["label"]
        hits = [(n, i) for n, i in apps if test(norm(n))]
        if hits:
            n, i = min(hits, key=lambda x: len(x[0]))
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + i])
            return n
    raise LookupError(f"không tìm thấy app '{name}' trên PC")


def web_search(q):
    """Tra cứu dự phòng khi key Gemini miễn phí không có quota Google Search:
    DuckDuckGo (bản lite) lấy 8 kết quả + đọc chữ 3 trang đầu."""
    import html as H_, re, urllib.parse, urllib.request
    from concurrent.futures import ThreadPoolExecutor as TP
    ua = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36",
          "Accept-Language": "vi-VN,vi;q=0.9,en;q=0.5"}
    cl = lambda s: " ".join(H_.unescape(re.sub(r"<[^>]+>", " ", s)).split())
    t = urllib.request.urlopen(urllib.request.Request(
        "https://lite.duckduckgo.com/lite/", data=urllib.parse.urlencode({"q": q, "kl": "vn-vi"}).encode(),
        headers=ua), timeout=10).read().decode("utf-8", "ignore")
    links = re.findall(r"""<a[^>]+href="([^"]+)"[^>]+class='result-link'>(.*?)</a>""", t, re.S)
    snips = re.findall(r"class='result-snippet'>(.*?)</td>", t, re.S)
    res = [{"title": cl(ti), "url": H_.unescape(u), "snippet": cl(sn)[:300]}
           for (u, ti), sn in list(zip(links, snips))[:8] if u.startswith("http")]

    def page(u):
        try:
            s = urllib.request.urlopen(urllib.request.Request(u, headers=ua), timeout=7).read(800000)
            s = s.decode("utf-8", "ignore")
            s = re.sub(r"(?is)<head.*?</head>", " ", s)
            s = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|template)\b.*?</\1>", " ", s)
            return cl(s)[:2500]
        except Exception:
            return ""
    top = res[:3]
    with TP(3) as ex:
        for r, txt in zip(top, ex.map(page, [r["url"] for r in top])):
            if txt:
                r["page_text"] = txt
    return res


# ---------------- Sửa nút từ tablet ----------------
BTN_TYPES = {"app", "open", "keys", "system"}
SYS_TARGETS = {"lock", "monitor_off", "sleep", "mic"}


def save_buttons(new):
    """Ghi danh sách nút mới vào config.json. Không cho tạo nút 'cmd' (chạy lệnh) từ xa,
    chỉ giữ lại nút cmd đã có sẵn trong file."""
    with open(CFG_PATH, encoding="utf-8") as f:   # đọc thẳng file, để PIN trong pin.txt không bị ghi vào config.json
        cfg = json.load(f)
    old_cmd = [b for b in cfg.get("buttons", []) if b.get("type") == "cmd"]
    out = []
    for b in new:
        t = b.get("type")
        if t == "cmd":
            if b not in old_cmd:
                raise ValueError("không được tạo nút chạy lệnh từ tablet")
            out.append(b)
            continue
        if t not in BTN_TYPES or not str(b.get("label", "")).strip() or not str(b.get("target", "")).strip():
            raise ValueError(f"nút không hợp lệ: {b}")
        if t == "system" and b["target"] not in SYS_TARGETS:
            raise ValueError("chức năng hệ thống không hợp lệ")
        nb = {"label": str(b["label"]).strip()[:24], "icon": str(b.get("icon", "dot"))[:16], "type": t,
              "target": str(b["target"]).strip()[:400]}
        for k in ("icon_app", "icon_file"):
            if b.get(k):
                nb[k] = str(b[k])[:400]
        out.append(nb)
    if len(out) > 24:
        raise ValueError("tối đa 24 nút")
    cfg["buttons"] = out
    tmp = CFG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CFG_PATH)


# ---------------- HTTP ----------------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(b)

    def _cors(self):
        # App Android chạy giao diện ngay trên tablet (file://) nên cần CORS
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "X-Pin, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _authed(self, cfg):
        # Qua cáp USB (adb reverse) request đến từ 127.0.0.1 -> không cần PIN
        if self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        return not cfg.get("pin") or self.headers.get("X-Pin") == str(cfg["pin"])

    def do_GET(self):
        p = urlparse(self.path).path
        if p in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html")
        if p == "/manifest.json":
            return self._send(200, {"name": "PC Deck", "short_name": "PC Deck", "display": "fullscreen",
                                    "orientation": "landscape", "background_color": "#000000",
                                    "theme_color": "#000000", "start_url": "/"})
        if p.startswith("/icons/"):
            name = os.path.basename(p)
            fp = os.path.join(HERE, "icons", name)
            if name.endswith(".png") and os.path.isfile(fp):
                with open(fp, "rb") as f:
                    b = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "max-age=86400")
                self._cors()
                self.end_headers()
                return self.wfile.write(b)
            return self._send(404, {"error": "not found"})
        if p == "/api/ping":
            return self._send(200, {"ok": True, "usb": self.client_address[0] == "127.0.0.1"})
        cfg = load_cfg()
        if not self._authed(cfg):
            return self._send(401, {"error": "pin"})
        try:
            if p == "/api/state":
                CB.seen()
                return self._send(200, {"audio": com(audio_state), "stats": STATS.snapshot(), "msg_ver": MSGS.ver,
                                        "claude_q": CB.snapshot(), "usage": claude_bridge.usage()})
            if p == "/api/apps":
                return self._send(200, [{"name": n, "id": i} for n, i in sorted(start_apps(), key=lambda x: x[0].lower())])
            if p == "/api/messages":
                return self._send(200, MSGS.snapshot())
            if p == "/api/ai":
                kp = os.path.join(HERE, "gemini_key.txt")
                key = open(kp, encoding="utf-8").read().strip() if os.path.exists(kp) else ""
                return self._send(200, {"key": key, "model": cfg.get("ai_model", "gemini-3.5-flash-lite"), "fallback": cfg.get("ai_fallback", []),
                                        "buttons": [b.get("label", "") for b in cfg.get("buttons", [])],
                                        "apps": sorted({n for n, _ in start_apps()})})
            if p == "/api/config":
                im = icon_map()
                v = int(_icons["mtime"] or 0)
                btns = []
                for i, b in enumerate(cfg.get("buttons", [])):
                    b = {k: b[k] for k in ("label", "icon", "type", "target", "icon_app", "icon_file") if k in b}
                    if i in im:
                        b["img"] = f"/icons/{im[i]}?v={v}"
                    btns.append(b)
                return self._send(200, {"buttons": btns, "title": cfg.get("title", "")})
        except Exception as e:
            log("GET", p, repr(e))
            return self._send(500, {"error": str(e)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        cfg = load_cfg()
        if not self._authed(cfg):
            return self._send(401, {"error": "pin"})
        n = int(self.headers.get("Content-Length") or 0)
        d = json.loads(self.rfile.read(n) or b"{}")
        p = urlparse(self.path).path
        try:
            if p == "/api/master":
                com(set_master, d.get("vol"), d.get("mute"))
            elif p == "/api/mic":
                com(set_mic, d.get("mute"))
            elif p == "/api/app":
                com(set_app, d["name"], d.get("vol"), d.get("mute"))
            elif p == "/api/media":
                press(d["key"])
            elif p == "/api/messages/dismiss":
                MSGS.dismiss(str(d["id"]))
            elif p == "/api/messages/clear":
                MSGS.clear()
            elif p == "/api/messages/open":
                it = MSGS.get(str(d["id"]))
                if it:
                    open_app(it)
                    MSGS.dismiss(it["id"])
            elif p == "/api/ai/open":
                try:
                    return self._send(200, {"ok": True, "opened": ai_open(d.get("name", ""), cfg)})
                except LookupError as e:
                    return self._send(200, {"ok": False, "error": str(e)})
            elif p == "/api/claude/ask":
                return self._send(200, {"answer": CB.ask(d)})
            elif p == "/api/claude/answer":
                return self._send(200, {"ok": CB.answer(str(d.get("id")), d.get("answer") or {"skip": True})})
            elif p == "/api/buttons":
                try:
                    save_buttons(d.get("buttons") or [])
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            elif p == "/api/ai/search":
                try:
                    return self._send(200, {"ok": True, "results": web_search(d.get("query", ""))})
                except Exception as e:
                    return self._send(200, {"ok": False, "error": str(e)})
            elif p == "/api/ai/send":
                if d.get("app", "Zalo") != "Zalo":
                    return self._send(200, {"ok": False, "error": "hiện chỉ gửi được tin Zalo"})
                import zalosend
                try:
                    head = zalosend.send(d["to"], d["text"], log=log)
                    return self._send(200, {"ok": True, "to": head})
                except Exception as e:
                    log("ai send", repr(e))
                    return self._send(200, {"ok": False, "error": str(e)})
            elif p == "/api/button":
                a = cfg["buttons"][int(d["index"])]
                if a.get("type") == "system" and a.get("target") == "mic":
                    com(run_action, a)
                else:
                    run_action(a)
            else:
                return self._send(404, {"error": "not found"})
            self._send(200, {"ok": True})
        except Exception as e:
            log("POST", p, repr(e))
            self._send(500, {"error": str(e)})


CB = claude_bridge.Bridge()
LOG = os.path.join(HERE, "pcdeck.log")


def log(*a):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(map(str, a)) + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    import faulthandler
    _fh = open(os.path.join(HERE, "crash.log"), "a")
    faulthandler.enable(_fh)          # nếu còn crash cứng thì ghi lại vị trí
    cfg = load_cfg()
    port = int(cfg.get("port", 8800))
    log("start", port)
    threading.Thread(target=usb_keeper, args=(port,), daemon=True).start()
    threading.Thread(target=icon_map, daemon=True).start()
    threading.Thread(target=start_apps, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    srv.daemon_threads = True
    srv.serve_forever()
