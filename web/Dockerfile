# Вебзастосунок MathSolve (Flask + Jinja2 + REST API). Python 3.11 згідно з ТЗ (п. 4.5.3).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/web

COPY web/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && useradd --uid 10001 --no-create-home appuser \
    && mkdir -p /var/log/mathsolve && chown appuser:appuser /var/log/mathsolve

COPY web/ /srv/web/
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status==200 else 1)"
# Один процес з потоками: лічильники входів і слоти TaskManager спільні для всіх потоків.
# Потоків більше, ніж слотів TaskManager, щоб запити не чекали непомітно в черзі gunicorn,
# а отримували 503 з Retry-After при перевантаженні.
CMD ["gunicorn", "--workers", "1", "--threads", "48", "--bind", "0.0.0.0:8000", "--timeout", "30", "wsgi:app"]
