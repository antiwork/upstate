.PHONY: db test lint seed crawl picks web image eval

db:
	docker compose up -d db

test:
	.venv/bin/python -m unittest discover tests

seed:
	.venv/bin/python -m upstate.cli init
	.venv/bin/python -m upstate.cli seed --region catskills

crawl:
	.venv/bin/python -m upstate.crawl --turns 4 --batch 6

picks:
	.venv/bin/python -m upstate.picks --user 1

web:
	.venv/bin/python -m upstate.web 8080

eval:
	.venv/bin/python eval/run.py

image:
	docker build --build-context mote=../mote -t upstate:dev .
