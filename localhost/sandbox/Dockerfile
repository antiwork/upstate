# The sandbox of the agents. mote runs every command the model writes, and a crawled page can carry instructions,
# so the agents run here: this container holds the model key, the search key and the Places key, and nothing else.
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates tzdata && rm -rf /var/lib/apt/lists/*
# mote at the commit this was built against. It has no dependencies.
RUN pip install --no-cache-dir "git+https://github.com/slavingia/mote@76531ba30ba76e30666d466655dac0fb030c5269"
# py_webauthn, for bin/front alone: it checks the passkeys of the app's accounts.
RUN pip install --no-cache-dir webauthn==3.0.1
# No user of its own: sandbox/run starts it as the owner of the repository, so what the agents write is theirs.
WORKDIR /repo
ENV MOTE_HOME=/repo/home HOME=/tmp
# One tick a minute: the events that are due run under the cost cap, then the loop sleeps.
CMD ["sh", "-c", "git config --global --add safe.directory /repo; while true; do bin/tick; sleep 60; done"]
