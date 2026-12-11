# Обчислювальний сервіс MathSolve. Python 3.11 згідно з ТЗ (п. 4.5.3).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /srv/mathsolve

COPY compute/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && useradd --uid 10001 --no-create-home appuser

COPY compute/ /srv/mathsolve/compute/
USER appuser
EXPOSE 5001
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5001/health', timeout=2).status==200 else 1)"
# Одна група процесів gunicorn; паралельність обмежується TaskManager у вебзастосунку
CMD ["gunicorn", "--workers", "2", "--threads", "4", "--bind", "0.0.0.0:5001", "--timeout", "30", "compute.app:app"]
