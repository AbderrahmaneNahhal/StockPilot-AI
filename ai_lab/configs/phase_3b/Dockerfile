FROM stockpilot-phase3a22-control:local
USER root
COPY requirements.lock /tmp/agent-requirements.lock
RUN python -m pip install --no-cache-dir --require-hashes --no-deps -r /tmp/agent-requirements.lock && python -m pip check
USER 10001:10001
