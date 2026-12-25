# Immagine di dc-monitor (issue #13): base ridotta, sole dipendenze di esecuzione, utente senza privilegi,
# controllo di salute. Il bersaglio "test" aggiunge le dipendenze e i file dei test.
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# Solo il codice e i dati di riferimento che servono a eseguire: niente test, niente segreti (.dockerignore).
COPY api/ api/
COPY pipeline/ pipeline/
COPY web/ web/
COPY db/ db/
COPY data_reference/ data_reference/
COPY pyproject.toml LICENSE LICENZA_DATI.md ./

# Utente senza privilegi: l'API è di sola lettura, la pipeline scrive solo in data/.
RUN useradd --create-home --uid 1000 app && mkdir -p /app/data && chown app:app /app/data
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

# Dietro il proxy: le intestazioni X-Forwarded-* sono accettate solo dagli indirizzi in FORWARDED_ALLOW_IPS.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]

FROM runtime AS test
USER root
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY tests/ tests/
COPY scripts/ scripts/
COPY docs/ docs/
COPY pages/ pages/
COPY .env.example .dockerignore compose.yaml Dockerfile zensical.toml ./
COPY README.md README.en.md CLAUDE.md MANIFESTO.md MANIFESTO.en.md LICENZA_DATI.en.md ./
RUN chown -R app:app /app
USER app
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
