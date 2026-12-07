# Dashboard only: serves the demo bundle, needs no raw logs and no network at run time.
# Build the bundle first: make demo-bundle
FROM python:3.14-slim
WORKDIR /srv
COPY requirements-demo.txt .
RUN pip install --no-cache-dir -r requirements-demo.txt
COPY .streamlit .streamlit
COPY app app
COPY src src
COPY demo/bundle demo/bundle
ENV PYTHONPATH=/srv/src LOGPULSE_BUNDLE=/srv/demo/bundle
EXPOSE 8501
CMD ["streamlit", "run", "app/app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
