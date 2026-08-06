FROM python:3.12-slim

RUN pip install --no-cache-dir pandas matplotlib psycopg2-binary \
    && useradd --create-home --uid 10001 runner

COPY copilot_runtime.py /opt/copilot/copilot_runtime.py
ENV PYTHONPATH=/opt/copilot MPLCONFIGDIR=/tmp/matplotlib
USER runner
WORKDIR /work
CMD ["python", "-c", "import time; time.sleep(10**9)"]
