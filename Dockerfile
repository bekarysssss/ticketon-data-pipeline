FROM apache/airflow:2.10.5-python3.12

ENV PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers

# 1) Python libraries: as the 'airflow' user (pip refuses to run as root)
USER airflow
RUN pip install --no-cache-dir playwright==1.49.1 pytest

# 2) System libraries for Chromium: as root (apt). The playwright package installed
#    above lives in the airflow user's site dir, so point root's Python at it.
USER root
RUN PYTHONUSERBASE=/home/airflow/.local python -m playwright install-deps chromium \
    && apt-get clean && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/pw-browsers && chown -R airflow:0 /opt/pw-browsers

# 3) Browser binary: as 'airflow' so the runtime user owns and can read it
USER airflow
RUN python -m playwright install chromium \
    && chmod -R a+rX /opt/pw-browsers
RUN mkdir -p /opt/airflow/meta /opt/airflow/project
