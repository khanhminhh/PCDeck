"""Hook Claude Code: chuyển câu hỏi / xin quyền sang tablet PC Deck.

Gắn vào ~/.claude/settings.json:
  PreToolUse (matcher AskUserQuestion) và PermissionRequest -> py -3.12 <đường dẫn>/claude_hook.py
Tablet không kết nối, bạn bấm "Trả lời trên PC", hoặc hết giờ -> không in gì, Claude Code hỏi như bình thường.
"""
import json, sys, urllib.request


def main():
    try:
        d = json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}")
    except Exception:
        return
    ev = d.get("hook_event_name", "")
    tool = d.get("tool_name", "")
    ti = d.get("tool_input") or {}
    proj = d.get("cwd", "")
    if ev == "PreToolUse" and tool == "AskUserQuestion":
        item = {"kind": "question", "project": proj, "questions": ti.get("questions", [])}
    elif ev == "PermissionRequest":
        if tool == "AskUserQuestion":
            return
        item = {"kind": "permission", "project": proj, "tool": tool,
                "detail": ti.get("command") or ti.get("file_path") or ti.get("url") or json.dumps(ti, ensure_ascii=False)[:500],
                "description": ti.get("description", "")}
    else:
        return
    try:
        req = urllib.request.Request("http://127.0.0.1:8800/api/claude/ask", data=json.dumps(item).encode(),
                                     headers={"Content-Type": "application/json"})
        ans = json.load(urllib.request.urlopen(req, timeout=120)).get("answer")
    except Exception:
        return
    if not ans or ans.get("skip"):
        return
    if item["kind"] == "question":
        out = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                      "permissionDecisionReason": "Trả lời từ tablet PC Deck",
                                      "updatedInput": dict(ti, answers=ans.get("answers", {}))}}
    else:
        allow = ans.get("decision") == "allow"
        dec = {"behavior": "allow"} if allow else {"behavior": "deny", "message": "Từ chối trên tablet PC Deck"}
        out = {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": dec}}
    sys.stdout.write(json.dumps(out))   # ASCII thuần, tránh lỗi mã hoá cp1252 trên Windows


if __name__ == "__main__":
    main()
