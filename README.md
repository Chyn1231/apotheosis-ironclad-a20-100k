# Apotheosis · 100,000 Ironclad A20 runs

Raw Slay the Spire simulation data for 100,000 distinct random seeds. The official Apotheosis v1.2.0 `pi3c10` policy played Ironclad on Ascension 20 with greedy actions and no search. **93,668 runs had a verified Heart kill (93.668%).** Credit to Kevin Li and the Apotheosis project. [Upstream release](https://github.com/StS-Apotheosis/Apotheosis/releases/tag/v1.2.0)

**中文入口**　完整逐局、逐步数据放在 [v1.0 数据下载](https://github.com/Chyn1231/apotheosis-ironclad-a20-100k/releases/tag/v1.0)。只看某一局的完整动作序列，下载 `runs.zip` 即可。研究战斗出牌可另下 `combat_steps.zip`；研究选牌、商店或路线则下载 `decisions.zip` 和 `decision_options.zip`。已有的[十万局评测](reports/100000/summary.md)和[铁甲卡牌抓率](reports/100000/red-card-rates.md)也可直接阅读。

## Download

Each release ZIP contains the original Parquet shards for one table. Extract the ZIPs **into the same directory** to reconstruct `parts/<batch>/<table>.parquet`. The seven-digit directory name is the cumulative number of completed runs at the end of that batch. All 13 ZIPs together contain the complete recorded dataset. The source repository contains the seed list, vocabulary, configuration, checksums, analysis script and published results.

1. Download or clone this repository. Download the table ZIPs you need from the [release page](https://github.com/Chyn1231/apotheosis-ironclad-a20-100k/releases/tag/v1.0) into the repository directory.
2. To check one downloaded ZIP using Python, run `python -m zipfile -t runs.zip`. For a byte-for-byte verification, compare its SHA-256 with [SHA256SUMS](SHA256SUMS).
3. From the repository directory, extract each selected archive with e.g. `python -m zipfile -e runs.zip .`. The examples below assume this layout.

## Tables

| Archive | Unit of observation |
| --- | --- |
| `runs.zip` | One row per seed. End state, keys, bosses, outcome, verified Heart kill and the full action-index sequence. |
| `floors.zip` | First observed state on entering a floor. |
| `decisions.zip` | One recorded out-of-combat decision. Includes chosen action, choice label, legal actions, room and resources. |
| `decision_options.zip` | Visible options and reward previews for those decisions, with legality, selected flag and card group. |
| `combat_steps.zip` | One combat action. Includes action code, turn, card ID when applicable, legal-action count, pre-action state fields and ensuing damage, block and healing. |
| `combats.zip` | One encounter, including outcomes, health and cumulative events. |
| `combat_enemies.zip` | Observations per enemy in an encounter. |
| `combat_potions.zip` | Recorded potion changes during an encounter. |
| `deck_changes.zip` | Card changes inferred between observable deck states. |
| `deck_snapshots.zip` | Counts of cards by ID, upgrades and misc value at recorded snapshots. |
| `inventory_changes.zip` | Relic and potion inventory changes. |
| `value_history.zip` | W estimates at eligible map choices and V estimates at combat turn starts. |
| `deaths.zip` | Terminal deaths and their encounters. |

[manifest.json](manifest.json) lists row counts, archive sizes, shard counts and field types observed in each table. When querying multiple shards, DuckDB's `union_by_name=true` is useful for columns with missing values. [config.json](config.json) records the model policy, environment settings, engine and upstream commit.

## Recompute the Heart-kill rate

Download and unpack `runs.zip`. Run this SQL in DuckDB from the repository directory. The verified flag requires a surviving player, all three keys, both Act III bosses and the Act IV encounters.

```sql
SELECT count(*) AS runs, count(DISTINCT seed) AS unique_seeds,
       count(*) FILTER (WHERE verified_heart) AS verified_hearts,
       round(100.0 * avg(verified_heart::INT), 3) AS heart_pct
FROM read_parquet('parts/*/runs.parquet', union_by_name=true);
```

Expected result: `100000 | 100000 | 93668 | 93.668`.

## Inspect one run step by step

The 100,000 action sequences contain 112,026,542 steps. The 23,261,988 out-of-combat decision rows and 88,764,554 combat-step rows were checked against every action byte. Every seed has one matching record per step, starting at zero.

`seed` joins observations to the run. Keep it as a 64-bit integer or a decimal string when passing it through tools that store numbers as floating point. `step` is zero-based. The byte at index `step` in `runs.actions` is the executed action code. Join out-of-combat decisions to alternatives on **both** `seed` and `step`. For encounter-level enemy and potion data use `seed` and `combat_index`.

The following Python example needs DuckDB (`python -m pip install duckdb`) and the `runs`, `decisions` and `combat_steps` archives. It prints the first 30 actions for one seed. Remove `LIMIT 30` to inspect the full trajectory. Combat rows contain selected state fields and the count of legal actions. The full list of legal action codes is recorded on out-of-combat decision rows. [vocab.json](vocab.json) maps a positive observation entity ID to the entry at index `id - 1` in its vocabulary.

```python
import duckdb

db = duckdb.connect()
seed, actions = db.execute("""
    SELECT seed, actions FROM read_parquet('parts/*/runs.parquet')
    ORDER BY seed LIMIT 1
""").fetchone()
rows = db.execute("""
    SELECT step, act, floor, kind, action, choice
    FROM read_parquet('parts/*/decisions.parquet', union_by_name=true) WHERE seed = ?
    UNION ALL
    SELECT step, act, floor, kind, action, NULL AS choice
    FROM read_parquet('parts/*/combat_steps.parquet', union_by_name=true) WHERE seed = ?
    ORDER BY step LIMIT 30
""", [seed, seed]).fetchall()
for step, act, floor, kind, action, choice in rows:
    assert action == actions[step]
    print(step, act, floor, kind, action, choice)
```

## Recompute card pick rates

Download and unpack `runs.zip`, `decisions.zip` and `decision_options.zip`. Run:

```sh
python -m pip install duckdb
python scripts/card_pick_rates.py . red-cards.json my-rates.json
```

The output gives picked and offered counts for each red card, including first offers by act and second offers conditional on the first choice. It reconstructs visible rewards across steps, including unopened rewards. A simple count of option rows would count repeated views. [Published counts](reports/100000/red-card-rates.json) · [Definitions and tables in Chinese](reports/100000/red-card-rates.md)

