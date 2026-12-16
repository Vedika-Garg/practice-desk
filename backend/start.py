"""Run API and queue supervisor in the same container."""

import os, subprocess, sys, time, signal

if os.getenv("SEED_DEMO") == "1":
    from app.seed import seed

    seed(allow_existing=True)


def stop(*_):
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)
children = []
try:
    for args in [
        [
            "uvicorn",
            "app.main:app",
            "--host",
            os.getenv("HOST", "0.0.0.0"),
            "--port",
            os.getenv("PORT", "3000"),
            "--no-access-log",
        ],
        ["app.worker"],
    ]:
        children.append(subprocess.Popen([sys.executable, "-m", *args]))
    while all(p.poll() is None for p in children):
        time.sleep(1)
    raise SystemExit(1)
finally:
    for proc in children:
        if proc.poll() is None:
            proc.terminate()
