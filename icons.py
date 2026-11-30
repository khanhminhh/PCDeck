"""Lấy icon thật của app trên PC (từ Start menu / file .exe) và lưu thành PNG 256px."""
import ctypes, ctypes.wintypes as w, os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(HERE, "icons")

shell32, gdi32, ole32 = ctypes.windll.shell32, ctypes.windll.gdi32, ctypes.windll.ole32


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


def _guid(s):
    g = GUID()
    ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
    return g


IID_IShellItemImageFactory = _guid("{bcc18b79-ba16-442f-80c4-8a59c30c463b}")


class SIZE(ctypes.Structure):
    _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]


class BITMAP(ctypes.Structure):
    _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                ("bmWidthBytes", ctypes.c_long), ("bmPlanes", ctypes.c_ushort), ("bmBitsPixel", ctypes.c_ushort),
                ("bmBits", ctypes.c_void_p)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", ctypes.c_ushort), ("biBitCount", ctypes.c_ushort), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


def _hbitmap_to_image(hbm):
    bm = BITMAP()
    gdi32.GetObjectW(w.HANDLE(hbm), ctypes.sizeof(bm), ctypes.byref(bm))
    wd, ht = bm.bmWidth, bm.bmHeight
    bi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), wd, -ht, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(wd * ht * 4)
    hdc = ctypes.windll.user32.GetDC(None)
    gdi32.GetDIBits(w.HDC(hdc), w.HANDLE(hbm), 0, ht, buf, ctypes.byref(bi), 0)
    ctypes.windll.user32.ReleaseDC(None, w.HDC(hdc))
    img = Image.frombuffer("RGBA", (wd, ht), buf.raw, "raw", "BGRA", 0, 1)
    if img.getextrema()[3] == (0, 0):     # không có kênh alpha -> coi như đặc
        img.putalpha(255)
    else:                                  # ảnh từ shell là alpha nhân sẵn -> bỏ nhân
        px = img.load()
        for y in range(ht):
            for x in range(wd):
                r, g, b, a = px[x, y]
                if 0 < a < 255:
                    px[x, y] = (min(255, r * 255 // a), min(255, g * 255 // a), min(255, b * 255 // a), a)
    return img


def shell_icon(parsing_name, size=256):
    """parsing_name: 'shell:AppsFolder\\<AppID>' hoặc đường dẫn file .exe"""
    ole32.CoInitializeEx(None, 0)
    fac = ctypes.c_void_p()
    hr = shell32.SHCreateItemFromParsingName(ctypes.c_wchar_p(parsing_name), None,
                                             ctypes.byref(IID_IShellItemImageFactory), ctypes.byref(fac))
    if hr != 0 or not fac:
        return None
    vtbl = ctypes.cast(ctypes.cast(fac, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
    GetImage = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, SIZE, ctypes.c_int,
                                  ctypes.POINTER(ctypes.c_void_p))(vtbl[3])
    Release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    hbm = ctypes.c_void_p()
    try:
        # SIIGBF_ICONONLY(0x4) | SIIGBF_BIGGERSIZEOK(0x1)
        if GetImage(fac, SIZE(size, size), 0x5, ctypes.byref(hbm)) != 0 or not hbm:
            return None
        img = _hbitmap_to_image(hbm.value)
        bbox = img.getbbox()
        return img.crop(bbox) if bbox else img
    finally:
        if hbm:
            gdi32.DeleteObject(w.HANDLE(hbm.value))
        Release(fac)


def build_icons(buttons):
    """Tạo icons/<i>.png cho các nút có app thật. Trả về {index: tên file}."""
    os.makedirs(ICON_DIR, exist_ok=True)
    out = {}
    for i, b in enumerate(buttons):
        src = b.get("icon_file") or b.get("icon_app") or (b["target"] if b.get("type") == "app" else None)
        if not src:
            continue
        name = f"{i}.png"
        path = os.path.join(ICON_DIR, name)
        key = os.path.join(ICON_DIR, f"{i}.src")
        try:
            if os.path.exists(path) and open(key, encoding="utf-8").read() == src:
                out[i] = name
                continue
        except OSError:
            pass
        try:
            if b.get("icon_file"):                       # ảnh có sẵn (png/ico)
                img = Image.open(src).convert("RGBA")
            else:
                pn = src if (":" in src[:3] and os.path.exists(src)) else "shell:AppsFolder\\" + src
                img = shell_icon(pn)
        except Exception:
            img = None
        if img is None:
            continue
        img.thumbnail((192, 192), Image.LANCZOS)
        img.save(path)
        with open(key, "w", encoding="utf-8") as f:
            f.write(src)
        out[i] = name
    return out


if __name__ == "__main__":
    import json
    cfg = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
    print(build_icons(cfg["buttons"]))
