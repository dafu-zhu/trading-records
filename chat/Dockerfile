# The mentor chat: the server (app/) plus the Claude Code CLI it drives. Built from chat/.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates ripgrep git \
    && rm -rf /var/lib/apt/lists/* && pip install --no-cache-dir starlette uvicorn numpy \
       pymupdf==2.2 rapidfuzz==3.14.7 snowballstemmer==3.2.1 mcp==2.3.0 \
    && useradd -m -u 1000 mentor
USER mentor
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH=/home/mentor/.local/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /srv/chat
COPY --chown=mentor app ./app
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8780", "--no-access-log"]
