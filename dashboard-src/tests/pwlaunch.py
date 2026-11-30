"""Playwright 브라우저 실행: 내장 크로미움(~/.cache/ms-playwright, 박스 교체 시 지워짐) → 없으면 시스템 Chrome."""
import os
EXES = [os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"]
async def launch(p):
    try: return await p.chromium.launch()
    except Exception:
        for exe in EXES:
            if exe and os.path.exists(exe): return await p.chromium.launch(executable_path=exe)
        raise
