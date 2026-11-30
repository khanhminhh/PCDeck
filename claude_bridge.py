"""Cầu nối Claude Code <-> tablet: câu hỏi (AskUserQuestion), xin quyền (PermissionRequest), usage.

- claude_hook.py (hook của Claude Code) gửi câu hỏi tới server, server giữ lại tới khi tablet trả lời.
- claude_status.py (status line của Claude Code) ghi dữ liệu usage vào claude_status.json.
"""
import json, os, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
STATUS = os.path.join(HERE, "claude_status.json")


class Bridge:
    def __init__(self):
        self.lock = threading.Condition()
        self.seq = 0
        self.pending = {}       # id -> câu hỏi
        self.answers = {}       # id -> câu trả lời
        self.ver = 0
        self.tablet_seen = 0.0

    def seen(self):
        self.tablet_seen = time.time()

    def tablet_online(self):
        return time.time() - self.tablet_seen < 8

    def ask(self, item, wait=110):
        """Gọi từ hook: chờ tablet trả lời. Trả về câu trả lời, hoặc None (bỏ qua / hết giờ)."""
        if not self.tablet_online():
            return None
        with self.lock:
            self.seq += 1
            qid = str(self.seq)
            item = dict(item, id=qid, time=int(time.time() * 1000))
            self.pending[qid] = item
            self.ver += 1
            end = time.time() + wait
            while qid not in self.answers and time.time() < end:
                self.lock.wait(timeout=1)
            self.pending.pop(qid, None)
            self.ver += 1
            return self.answers.pop(qid, None)

    def answer(self, qid, ans):
        with self.lock:
            if qid in self.pending:
                self.answers[qid] = ans
                self.lock.notify_all()
                return True
            return False

    def snapshot(self):
        with self.lock:
            return list(self.pending.values())


def usage():
    """Dữ liệu status line gần nhất của Claude Code (rate limit 5 giờ / tuần nếu có)."""
    try:
        d = json.load(open(STATUS, encoding="utf-8"))
    except Exception:
        return None
    rl = d.get("rate_limits") or {}

    def lim(k):
        v = rl.get(k) or {}
        p = v.get("used_percentage", v.get("utilization"))
        return None if p is None else {"pct": round(float(p)), "resets_at": v.get("resets_at")}
    cw = d.get("context_window") or {}
    return {"updated": int(os.path.getmtime(STATUS) * 1000),
            "five_hour": lim("five_hour"), "seven_day": lim("seven_day"),
            "model": (d.get("model") or {}).get("display_name"),
            "context_pct": cw.get("used_percentage"),
            "cost": (d.get("cost") or {}).get("total_cost_usd")}
