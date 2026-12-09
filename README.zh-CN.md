# Apotheosis 铁甲战士 A20 十万局测试数据

[English README](README.md) · [下载 v1.0 原始数据](https://github.com/Chyn1231/apotheosis-ironclad-a20-100k/releases/tag/v1.0)

这套数据记录了《杀戮尖塔》铁甲战士在进阶 20 难度下的 100,000 局模拟对局，每局使用一个不同的随机种子。测试使用 Apotheosis v1.2.0 官方模型 `pi3c10`，每一步采用贪心策略，未启用搜索。通过碎心验真的有 **93,668 局，碎心率为 93.668%**。感谢 Kevin Li 和 Apotheosis 项目的贡献。[上游版本](https://github.com/StS-Apotheosis/Apotheosis/releases/tag/v1.2.0)

如果想先看结果，可以直接阅读[十万局评测](reports/100000/summary.md)和[铁甲 75 张牌的抓率与统计口径](reports/100000/red-card-rates.md)。

## 下载与解压

13 个 ZIP 数据包合计约 2.23 GB，每个包对应一张表，可以按需下载。例如，复算碎心率只需约 96 MB 的 `runs.zip`，复算抓率需要 `runs.zip`、`decisions.zip` 和 `decision_options.zip`。

1. 克隆或下载本仓库，将需要的 ZIP 保存到仓库根目录。[数据下载页](https://github.com/Chyn1231/apotheosis-ironclad-a20-100k/releases/tag/v1.0)
2. 可以用 `python -m zipfile -t runs.zip` 检查压缩包是否可读，也可以将下载文件的 SHA-256 与[校验清单](SHA256SUMS)逐一比对。
3. 进入仓库根目录，对每个包执行解压命令，例如 `python -m zipfile -e runs.zip .`。所有包都解压到**同一目录**，得到 `parts/<批次>/<表名>.parquet`。七位批次号表示截至该批次已完成的累计局数。下面的示例都在仓库根目录运行。

## 各表记录什么

| 数据包 | 每条记录的含义 |
| --- | --- |
| `runs.zip` | 一局的终局状态，包括钥匙、首领、结局、碎心验真标志，以及从开局到结束的完整动作编码序列。 |
| `floors.zip` | 进入一层时首次观测到的状态。 |
| `decisions.zip` | 一次战斗外决策，包括实际动作、选项名称、合法动作列表、房间及资源状态。 |
| `decision_options.zip` | 战斗外决策时可见的候选项和奖励预览，包括是否合法、是否选中，以及卡牌属于哪组奖励。 |
| `combat_steps.zip` | 一次战斗动作，包括回合、动作编码、适用时的卡牌 ID、合法动作数量、行动前状态，以及该步产生的伤害、格挡和治疗。 |
| `combats.zip` | 一场战斗的结果、生命值变化和累计事件。 |
| `combat_enemies.zip` | 一场战斗中每个敌人的观测记录。 |
| `combat_potions.zip` | 一场战斗中记录到的药水变化。 |
| `deck_changes.zip` | 比较可观测的牌组状态后得到的卡牌变化。 |
| `deck_snapshots.zip` | 牌组快照，按卡牌 ID、升级次数和附加数值 `misc` 记录张数。 |
| `inventory_changes.zip` | 遗物和药水库存的变化。 |
| `value_history.zip` | 可选路线决策点的 W 模型估值，以及战斗回合开始时的 V 模型估值。 |
| `deaths.zip` | 以死亡结束的对局及其最后一场遭遇。 |

每张表的行数、分片数、压缩包大小和字段类型见[数据清单](manifest.json)。用 DuckDB 跨分片查询时，可以指定 `union_by_name=true` 按列名合并。模型策略、环境配置、引擎版本及上游提交见[运行配置](config.json)，完整种子列表见[seeds.txt](seeds.txt)。

## 复算碎心率

下载并解压 `runs.zip`，在 DuckDB 中执行以下查询。`verified_heart` 是碎心验真标志，要求角色存活、集齐三把钥匙、击败第三幕两个不同首领，并通过第四幕双卫与心脏的校验。

```sql
SELECT count(*) AS runs, count(DISTINCT seed) AS unique_seeds,
       count(*) FILTER (WHERE verified_heart) AS verified_hearts,
       round(100.0 * avg(verified_heart::INT), 3) AS heart_pct
FROM read_parquet('parts/*/runs.parquet', union_by_name=true);
```

预期结果依次为总局数、不同种子数、验真碎心局数和碎心率，即 `100000 | 100000 | 93668 | 93.668`。

## 逐步查看一局决策

十万局共 **112,026,542 步**，其中战斗外决策 23,261,988 步，战斗动作 88,764,554 步。逐局比对已确认，每个种子的步号从 0 开始连续，每一步都能在两张逐步表中找到唯一记录，动作编码与 `runs.actions` 对应位置的字节一致。

| 想查什么 | 怎样关联 |
| --- | --- |
| 某一步实际执行的动作 | 用 `seed` 找到该局，读取 `runs.actions[step]`。种子请保存为 64 位整数或十进制字符串，避免浮点转换丢失精度。 |
| 某次战斗外决策有哪些选项、最终选了什么 | 同时按 `seed` 和 `step` 关联 `decisions` 与 `decision_options`。战斗步骤的 `legal_count` 则记录当步合法动作的数量。 |
| 某场战斗的敌人与药水变化 | 按 `seed` 和 `combat_index` 关联战斗、敌人和药水表。正整数观测实体 ID 对应词表中下标为 `id - 1` 的名称。[实体词表](vocab.json) |

下面的 Python 示例会打印一个种子的前 30 步，并核对每一步的动作编码。先解压 `runs.zip`、`decisions.zip`、`combat_steps.zip`，再用 `python -m pip install duckdb` 安装 DuckDB。删除查询中的 `LIMIT 30` 即可查看该局的完整轨迹。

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

## 复算卡牌抓率

解压 `runs.zip`、`decisions.zip` 和 `decision_options.zip` 后运行以下命令。

```sh
python -m pip install duckdb
python scripts/card_pick_rates.py . red-cards.json my-rates.json
```

输出文件 `my-rates.json` 包含每张红牌在各统计口径下的「抓取次数 / 遇见次数」。例如，可以查看每局首遇发生在第一、二、三幕时各自的抓率，也可以单独计算首遇已抓、第二次遇见时再次抓取的概率。脚本跨步骤重建可见奖励，把未打开就离开的奖励也计入，并合并重复查看同一份奖励产生的记录。[已发布的原始计数](reports/100000/red-card-rates.json) · [口径说明与抓率表](reports/100000/red-card-rates.md)
