"""Count reward offerings in the Apotheosis shards, including declined unopened bundles."""
import argparse
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path

import duckdb

CLOSE = {"REWARD_CARD", "SKIP", "SINGING_BOWL"}
FAMILIES = ["overall", "first", "second", "first_act1", "first_act2", "first_act3",
            "first_act4", "second_first_picked", "second_first_declined"]
SQL = """
with d as (
 select seed,step,act,floor,kind,choice_type,choice,action
 from read_parquet(?) where kind in ('CARD_REWARD','COMBAT_REWARD')
), raw_options as (
 select seed,step,card_group,slot,name,candidate_type,legal,action,content_id
 from read_parquet(?) where candidate_type in ('REWARD','REWARD_CARD')
), o as (
 select opt.seed,opt.step,opt.card_group,list(distinct opt.name order by opt.name) cards
 from raw_options opt
 where opt.candidate_type='REWARD_CARD' and
 (opt.legal or (opt.action is null and exists (
    select 1 from raw_options btn where btn.seed=opt.seed and btn.step=opt.step and btn.slot=opt.card_group
      and btn.candidate_type='REWARD' and btn.content_id=1 and btn.legal)))
 group by opt.seed,opt.step,opt.card_group
)
select d.*, list(o.card_group order by o.card_group) groups_,
       list(o.cards order by o.card_group) cards_
from d left join o using (seed,step)
group by all order by seed,step
"""


def reconstruct(rows, diagnostics):
    visible, opened, active = [], [], []
    previous_floor = pending = None

    def new(act, cards):
        offer = [act, tuple(cards), None]
        visible.append(offer)
        return offer

    for _, step, act, floor, kind, outcome, choice, action, groups, card_sets in rows:
        if previous_floor != (act, floor):
            active, pending = [], None
        previous_floor = act, floor
        groups = [(g, tuple(cards)) for g, cards in zip(groups, card_sets) if g is not None]
        if kind == "COMBAT_REWARD":
            matches = defaultdict(list)
            for offer in active:
                matches[offer[1]].append(offer)
            active, pending = [], None
            for slot, cards in groups:
                prior = matches[cards]
                offer = prior.pop(0) if prior else new(act, cards)
                active.append(offer)
                if outcome == "REWARD" and choice == "Card reward" and action == 207 + slot:
                    pending = offer
            if outcome in {"CONFIRM", "CANCEL", "LEAVE", "PROCEED"}:
                active, pending = [], None
        elif outcome in CLOSE and groups:
            cards = tuple(sorted({card for _, group in groups for card in group}))
            picked = choice if outcome == "REWARD_CARD" else None
            assert picked is None or picked in cards, (step, choice, cards)
            opened.append((act, cards, picked))
            if pending is not None and pending[1] == cards:
                offer = pending
                active = [other for other in active if other is not offer]
                diagnostics["linked"] += 1
            else:
                if pending is not None:
                    diagnostics["changed_after_opening"] += 1
                offer = new(act, cards)
            offer[2] = picked
            pending = None
    return visible, opened


def tally(offers, output):
    seen = Counter()
    first = {}
    for act, cards, picked in offers:
        for card in cards:
            if card not in output:
                continue
            seen[card] += 1
            chosen = int(picked == card)
            fields = ["overall"]
            if seen[card] == 1:
                first[card] = chosen
                fields += ["first", f"first_act{act}"]
            if seen[card] == 2:
                fields += ["second", "second_first_picked" if first[card] else "second_first_declined"]
            for field in fields:
                entry = output[card][field]
                entry[0] += chosen
                entry[1] += 1


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("catalog", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
    views = {name: {c: {f: [0, 0] for f in FAMILIES} for c in catalog}
             for name in ["visible", "opened"]}
    dirs = sorted(p.parent for p in (args.root / "parts").glob("*/runs.parquet") if p.parent.name.isdigit())
    diag = Counter()
    db = duckdb.connect()
    db.execute("set threads=4")
    db.execute("set memory_limit='3GB'")
    seen_seeds = set()
    for start in range(0, len(dirs), 12):
        chunk = dirs[start:start+12]
        files = lambda t: [str(d / (t + ".parquet")) for d in chunk]
        runset = {s for s, in db.execute("select seed from read_parquet(?)", [files("runs")]).fetchall()}
        assert not (seen_seeds & runset)
        seen_seeds.update(runset)
        cursor = db.execute(SQL, [files("decisions"), files("decision_options")])
        batches = iter(lambda: cursor.fetchmany(8192), [])
        for seed, rows in itertools.groupby(itertools.chain.from_iterable(batches), key=lambda r:r[0]):
            assert seed in runset
            visible, opened = reconstruct(rows, diag)
            tally(visible, views["visible"])
            tally(opened, views["opened"])
            diag["runs_with_reward_rows"] += 1
            diag["visible_groups"] += len(visible)
            diag["opened_groups"] += len(opened)
            diag["selected_all_colors"] += sum(p is not None for _, _, p in opened)
    reference = json.loads((args.root/"reports/100000/details.json").read_text(encoding="utf-8"))
    assert len(seen_seeds) == reference["completed_runs"] == 100000
    for c in catalog:
        ref = reference["offers"]["card_rewards"].get(c, {})
        taken, eligible = views["opened"][c]["overall"]
        assert (taken, eligible) == (ref.get("selected",0), ref.get("eligible",0)), c
        assert views["visible"][c]["overall"][0] == taken
        for view in views.values():
            data = view[c]
            for j in (0,1):
                assert data["first"][j] == sum(data[f"first_act{a}"][j] for a in range(1,5))
                assert data["second"][j] == data["second_first_picked"][j]+data["second_first_declined"][j]
    args.output.write_text(json.dumps(dict(runs=len(seen_seeds), units=["picked","offered"],
                               diagnostics=diag, views=views),indent=2))


if __name__ == "__main__":
    main()
