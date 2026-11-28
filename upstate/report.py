"""`python -m upstate.report`: what the index and the runs actually cost and produced, from the database.

Every dollar here comes from mote's `.usage` files by way of `agent_runs`, and every property from the
rows the store command accepted. Nothing in this file estimates.
"""
import json

from . import db


def report():
    with db.connect() as conn:
        queue = conn.execute("""
        select count(*) as total,
               count(*) filter (where status = 'done') as done,
               count(*) filter (where status = 'rejected') as rejected,
               count(*) filter (where status = 'new') as queued,
               count(*) filter (where status = 'done' and direct_booking) as direct,
               count(*) filter (where status = 'done' and price_min is not null) as with_price,
               count(*) filter (where status = 'done' and coalesce(array_length(amenities, 1), 0) > 0) as with_amenities
        from properties""").fetchone()
        runs = conn.execute("""
        select kind, count(*) as runs, sum(items) as items, sum(stored) as stored, sum(rejected) as rejected,
               sum(tokens_in + tokens_read + tokens_write + tokens_out) as tokens,
               round(sum(usd), 4) as usd, round(avg(usd), 4) as usd_per_run,
               round(extract(epoch from avg(ended_at - started_at))::numeric, 1) as seconds_per_run
        from agent_runs where status = 'ok' group by kind order by kind""").fetchall()
        towns = conn.execute("""
        select town, count(*) as n from properties where status = 'done' group by town order by n desc, town limit 8
        """).fetchall()
        picks = conn.execute("""
        select u.name, p.month, p.model, p.usd, p.created_at, count(i.id) as n
        from picks p join users u on u.id = p.user_id left join pick_items i on i.pick_id = p.id
        group by 1,2,3,4,5 order by p.created_at desc limit 5""").fetchall()
    out = {"properties": dict(queue), "runs": [dict(r) for r in runs],
           "top_towns": [dict(t) for t in towns], "picks": [dict(p) for p in picks]}
    out["cost_per_stored_property"] = round(
        sum(r["usd"] or 0 for r in out["runs"]) / max(1, sum(r["stored"] or 0 for r in out["runs"])), 4)
    return out


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, default=str))
