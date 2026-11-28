---
when: every 6h
run: LOCALHOST_EVENT=feedback skills/localhost/feedback.py sync
---
Below is what the person did with the picks since you last looked: a response to a card (booked, not for me, more like this) or a one-line verdict after a stay. A verdict weighs most. Read skills/localhost/SKILL.md from `## Learn` first.

Update `## What the responses have taught me` in BODY.md so that the next picks are better: what they like and what they do not, in a few short lines, each one true of more than this one house. Rewrite lines that this changes and do not only add. If a verdict is clearly high praise, run `skills/localhost/feedback.py golden <slug>`. Then answer [SILENT].
