"""Co-locate lightweight queue supervision with the HTTP server on small hosts."""

import os
from threading import Thread

import uvicorn

from app.main import app
from app.worker import run

if __name__ == "__main__":
    if os.getenv("SEED_DEMO") == "1":
        from app.seed import seed

        seed(allow_existing=True)
    Thread(target=run, name="queue-supervisor", daemon=True).start()
    uvicorn.run(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "3000")),
        access_log=False,
    )
