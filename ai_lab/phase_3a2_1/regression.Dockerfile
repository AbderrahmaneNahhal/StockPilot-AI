FROM stockpilot-phase3a21-business:local
USER root
RUN python -m pip install --no-cache-dir 'pytest==9.2.0' 'httpx==0.29.0'
USER appuser
