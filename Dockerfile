# Dashboard and log-tailing worker. Both read the demo bundle; neither needs raw training logs.
# Build the bundle first: make demo-bundle
FROM python:3.14-slim
WORKDIR /srv
COPY requirements-demo.txt .
RUN pip install --no-cache-dir -r requirements-demo.txt
COPY .streamlit .streamlit
COPY app app
COPY src src
COPY config config
COPY demo/bundle demo/bundle
ENV PYTHONPATH=/srv/src LOGPULSE_BUNDLE=/srv/demo/bundle PYTHONUNBUFFERED=1
RUN useradd --create-home logpulse && mkdir -p demo/bundle/data/feedback && chown -R logpulse demo/bundle/data/feedback
USER logpulse
EXPOSE 8501
CMD ["streamlit", "run", "app/app.py", "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true"]
