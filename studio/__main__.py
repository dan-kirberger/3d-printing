"""Run the studio locally: `uv run python -m studio` (then open http://localhost:8790)."""

import os

import uvicorn

from studio.app import create_app

if __name__ == "__main__":
    uvicorn.run(
        create_app(),
        host=os.environ.get("STUDIO_HOST", "127.0.0.1"),
        port=int(os.environ.get("STUDIO_PORT", "8790")),
    )
