FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt runtime-linux.lock ./
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install pip==26.3.1 && if [ "$(uname -m)" = x86_64 ]; then python -m pip install -r requirements.txt -c runtime-linux.lock; else python -m pip install -r requirements.txt; fi && python -m pip check
COPY app ./app
COPY migrations ./migrations
COPY alembic.ini ./alembic.ini
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh
ENV AUTO_CREATE_SCHEMA=false
ENV RETURNLOAD_ROOT=/app
CMD ["/app/entrypoint.sh"]
