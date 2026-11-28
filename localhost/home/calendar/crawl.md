---
when: 0 3 * * 1
run: LOCALHOST_EVENT=crawl skills/localhost/crawl.py
timeout: 1800
---
