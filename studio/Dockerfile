# Studio web app for the Unraid server. Build from the repo root:
#   docker build -f studio/Dockerfile -t studio .
# The image holds the app and the Python/CAD environment. Models are built from a git clone the app
# keeps in /data/repo and pulls every few minutes, so new commits don't need a new image (except
# when uv.lock changes).
FROM python:3.12-slim-bookworm

# git for the managed clone; the rest are the OpenCASCADE (OCP) runtime libraries, as in CI.
RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates libgl1 libglu1-mesa libxrender1 libxext6 libglib2.0-0 libfontconfig1 \
 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups --group studio

COPY . /app

ENV PATH=/opt/venv/bin:$PATH \
    HOME=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib \
    PYTHONUNBUFFERED=1 \
    STUDIO_DATA=/data \
    STUDIO_LIBRARY=/library \
    STUDIO_GIT_URL=https://github.com/dan-kirberger/3d-printing.git \
    STUDIO_PYTHON=/opt/venv/bin/python \
    STUDIO_HOST=0.0.0.0 \
    STUDIO_PORT=8000

# Build identity (CI passes these; shown in the app). Last, so they don't invalidate layers above.
ARG STUDIO_VERSION=dev
ARG STUDIO_COMMIT=
ENV STUDIO_VERSION=${STUDIO_VERSION} \
    STUDIO_COMMIT=${STUDIO_COMMIT}

VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "studio"]
