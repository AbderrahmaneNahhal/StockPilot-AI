ARG WORKER_IMAGE=stockpilot-documents-demo-document-worker
FROM ${WORKER_IMAGE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 \
    && apt-get clean && rm -rf /var/lib/apt/lists/*
COPY requirements-ppocr.txt requirements-ppocr-resolved.txt /tmp/
RUN python -m pip install --no-cache-dir -c /tmp/requirements-ppocr-resolved.txt -r /tmp/requirements-ppocr.txt \
    && python -m pip check
ENV PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True FLAGS_use_mkldnn=0
USER appuser
