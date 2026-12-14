FROM python@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS control
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/srv:/srv/control
WORKDIR /srv
COPY services/ai/requirements.lock /srv/control/requirements.lock
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --only-binary=:all: -r /srv/control/requirements.lock && /opt/venv/bin/pip check
ENV PATH="/opt/venv/bin:$PATH"
COPY packages /srv/packages
COPY services/ai/ai_service /srv/control/ai_service
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "ai_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log", "--timeout-graceful-shutdown", "5"]

FROM stockpilot-phase2c1-backend:latest AS business-recipe
USER root
COPY --from=control /opt/venv/lib/python3.11/site-packages/cryptography /usr/local/lib/python3.11/site-packages/cryptography
COPY --from=control /opt/venv/lib/python3.11/site-packages/cryptography-51.0.1.dist-info /usr/local/lib/python3.11/site-packages/cryptography-51.0.1.dist-info
RUN python -m pip check
COPY packages /srv/packages
ENV PYTHONPATH=/srv:/app
USER appuser
