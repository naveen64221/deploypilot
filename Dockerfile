FROM python:3.12-slim
WORKDIR /app
RUN useradd --create-home --uid 1000 app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY deploypilot/ deploypilot/
COPY evals/ evals/
USER app
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "deploypilot.api:app", "--host", "0.0.0.0", "--port", "8000"]
