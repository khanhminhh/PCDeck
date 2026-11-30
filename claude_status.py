"""Status line của Claude Code: lưu dữ liệu (usage, context) cho PC Deck và in một dòng trạng thái ngắn."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
raw = sys.stdin.buffer.read().decode("utf-8", "ignore")
try:
    d = json.loads(raw)
except Exception:
    d = {}
try:
    tmp = os.path.join(HERE, "claude_status.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(HERE, "claude_status.json"))
except Exception:
    pass

parts = [(d.get("model") or {}).get("display_name") or "Claude"]
cw = (d.get("context_window") or {}).get("used_percentage")
if cw is not None:
    parts.append(f"context {round(cw)}%")
rl = d.get("rate_limits") or {}
for k, lab in (("five_hour", "5h"), ("seven_day", "tuần")):
    v = rl.get(k) or {}
    p = v.get("used_percentage", v.get("utilization"))
    if p is not None:
        parts.append(f"{lab} {round(float(p))}%")
sys.stdout.buffer.write(" · ".join(parts).encode("utf-8"))
