# One image for three jobs: the web page, the crawl, the monthly picks.
# Build from the parent folder so mote is a named context:
#   docker build --build-context mote=../mote -t upstate .
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 MOTE_HOME=/app/home PYTHONPATH=/app

# mote is the harness the agents run on. It has no dependencies, so it installs from a folder.
COPY --from=mote / /opt/mote
RUN pip install /opt/mote && rm -rf /opt/mote

WORKDIR /app
COPY pyproject.toml README.md ./
COPY upstate ./upstate
COPY home ./home
COPY bin ./bin
COPY eval ./eval
COPY prices.json* ./
RUN pip install . && chmod +x bin/*.sh

EXPOSE 8080
CMD ["python", "-m", "upstate.web", "8080"]
