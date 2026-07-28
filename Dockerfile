FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN useradd --create-home --uid 1000 user

USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:${PATH}
WORKDIR /home/user/app

COPY --chown=user:user requirements.txt requirements-agentic.txt requirements-agentic-gemini.txt ./
RUN python -m pip install --user --no-cache-dir -r requirements-agentic-gemini.txt

COPY --chown=user:user . .

EXPOSE 7860

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=7860", "--server.headless=true", "--server.fileWatcherType=none"]
