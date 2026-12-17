# syntax=docker/dockerfile:1.7
#
# Two images from one file:
#   docker build --target pipeline -t scaleseal-pipeline .   # the `scaleseal` CLI
#   docker build --target web      -t scaleseal-web .        # the web app on :8000
#
# Build metadata (shown in the web footer, /healthz and /api/v1/meta):
#   --build-arg VERSION=1.0.0 --build-arg BUILD_NUMBER=42 --build-arg GIT_SHA=$(git rev-parse HEAD)
#
# Behind a TLS-intercepting proxy, pass its CA certificate as a build secret:
#   --secret id=ca,src=/path/to/proxy-ca.pem

# Override to build from a registry mirror, e.g.
#   --build-arg PYTHON_IMAGE=mirror.gcr.io/library/python:3.12-slim
ARG PYTHON_IMAGE=python:3.12-slim

FROM ${PYTHON_IMAGE} AS build
WORKDIR /src
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir "build==1.2.2.post1"
COPY pipeline/ pipeline/
COPY web/ web/
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    python -m build --wheel --outdir /dist pipeline && python -m build --wheel --outdir /dist web

FROM ${PYTHON_IMAGE} AS base
ARG VERSION=""
ARG BUILD_NUMBER=""
ARG GIT_SHA=""
ARG BUILD_DATE=""
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SCALESEAL_VERSION=${VERSION} \
    SCALESEAL_BUILD_NUMBER=${BUILD_NUMBER} \
    SCALESEAL_GIT_SHA=${GIT_SHA} \
    SCALESEAL_BUILD_DATE=${BUILD_DATE}
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin scaleseal
LABEL org.opencontainers.image.source="https://github.com/lobojoel2003/Scaleseal" \
      org.opencontainers.image.url="https://github.com/lobojoel2003/Scaleseal" \
      org.opencontainers.image.documentation="https://github.com/lobojoel2003/Scaleseal#readme" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_DATE}"

FROM base AS pipeline
COPY --from=build /dist/scaleseal_pipeline-*.whl /tmp/wheels/
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install /tmp/wheels/*.whl && rm -rf /tmp/wheels
LABEL org.opencontainers.image.title="scaleseal-pipeline" \
      org.opencontainers.image.description="Scaleseal ingestion pipeline: adapters, canonical format, PostGIS loader" \
      org.opencontainers.image.licenses="Apache-2.0"
USER scaleseal
WORKDIR /home/scaleseal
ENTRYPOINT ["scaleseal"]
CMD ["--help"]

FROM base AS web
COPY --from=build /dist/*.whl /tmp/wheels/
RUN --mount=type=secret,id=ca,required=false \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install /tmp/wheels/*.whl && rm -rf /tmp/wheels
LABEL org.opencontainers.image.title="scaleseal-web" \
      org.opencontainers.image.description="Scaleseal web app: map, store timelines, complaints, records requests, CSV and API" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
USER scaleseal
WORKDIR /home/scaleseal
ENV HOST=0.0.0.0 \
    PORT=8000 \
    WEB_CONCURRENCY=2 \
    FORWARDED_ALLOW_IPS="*"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status == 200 else 1)"]
CMD ["scaleseal-web"]
