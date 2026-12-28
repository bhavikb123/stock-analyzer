# Used by Google Cloud Run. The Streamlit site doesn't need this file.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# The test tools aren't needed on the live site.
COPY requirements.txt .
RUN grep -vE '^(pytest|hypothesis)' requirements.txt > live.txt && pip install -r live.txt

COPY . .
RUN python -m compileall -q . && useradd --create-home app
USER app

# Cloud Run says which port to use in $PORT.
CMD ["sh", "-c", "exec streamlit run app.py --server.port=${PORT:-8080} --server.address=0.0.0.0 --server.headless=true"]
