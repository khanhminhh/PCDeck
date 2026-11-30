"""Chạy PC Deck và tự khởi động lại nếu nó bị tắt bất ngờ (dùng cho Startup)."""
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
exe = sys.executable  # pythonw.exe
while True:
    t = time.time()
    subprocess.run([exe, os.path.join(HERE, "server.py")], cwd=HERE)
    with open(os.path.join(HERE, "pcdeck.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "server exited, restarting\n")
    time.sleep(2 if time.time() - t > 30 else 10)
