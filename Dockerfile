# Same patch version as .python-version and the CI jobs.
FROM python:3.13.7-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY experiments ./experiments
ENV PYTHONPATH=/app/src
