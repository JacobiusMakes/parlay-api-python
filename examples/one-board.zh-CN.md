# 十次请求全成功，为什么 Python 拼出了一张从未出现过的表？

假设今晚有十场 NBA 比赛。模型给每场比赛打一次分，脚本跑完，行数对，比赛编号没重复，日志里也没报错。可把当时保存的整表逐一对照，竟没有一张和模型收到的输入完全一致。

先看其中两场。下面是虚构的赛前主队让分，数字越负，主队让的分越多。

| 记录 | 第 1 场 | 第 10 场 |
| --- | ---: | ---: |
| 接口第一次返回的整张表 A | -3.5 | -4.5 |
| 更新后的整张表 B | -4.5 | -3.5 |
| 脚本交给模型的输入 | -3.5 | -3.5 |

这两个数单独看都找得到。放在一起，哪张原表里也没有。问题出在一个很像正常业务逻辑的函数上。它叫“取一场比赛”，内部却每次都把整个联赛再取一遍。

下面用 Python 标准库复现一次。把三段 Python 代码按顺序放进同一个文件，用 Python 3.9 或更高版本运行。全程离线，临时数据库会自动清理。

## 1. 先让一个会误导我们的测试通过

把原始响应简化到一个来源、一个市场、每场比赛一条主队记录。用元组保存一批记录，避免下一次更新悄悄改掉上一批对象。这里的 A 和 B 是实验标签，真实接口未必有版本号。

```python
from typing import NamedTuple
from unittest.mock import Mock, call


class Row(NamedTuple):
    game_id: str
    home_spread: float


ids = tuple(f"g{i:02}" for i in range(1, 11))
a = tuple(Row(key, -3.5 if i == 0 else -4.5)
          for i, key in enumerate(ids))
b = tuple(Row(key, -3.5 if i == 9 else -4.5)
          for i, key in enumerate(ids))


def per_game(fetch, wanted):
    def lookup(key):
        return next(row for row in fetch() if row.game_id == key)
    return tuple(lookup(key) for key in wanted)


fixed = Mock(return_value=a)
initial = per_game(fixed, ids)
assert initial == a
print("fixed", fixed.call_count)

changing = Mock(side_effect=[a] * 5 + [b] * 5)
mixed = per_game(changing, ids)
assert tuple(row.game_id for row in mixed) == ids
assert mixed not in (a, b)
print("mixed", mixed[0].home_spread, mixed[-1].home_spread)
```

输出是 `fixed 10` 和 `mixed -3.5 -3.5`。第一条测试把同一份响应喂了十遍，恰好把缺陷藏起来了。第二条用 [Mock 的 side_effect](https://docs.python.org/3/library/unittest.mock.html#unittest.mock.Mock.side_effect) 依次返回列表中的值，从第六次请求开始换成 B。即便逐行核对“这个数有没有出现过”，仍然会通过。

这里有个很实用的调试办法。把调用次数也当成可观察的输出。只要这一轮的输入约定是一份响应，哪怕今天的数据一整天没变，第二次调用也值得追问。

## 2. 每轮只取一次，再按编号匹配

假设上游按自己的顺序返回比赛，下游却要按模型里的顺序打分。用字典建一次索引，再按下游的编号取值。直接写字典推导式有个坑，同一个编号出现两次，最后一行会悄悄覆盖第一行。

```python
def select(rows, wanted):
    wanted = tuple(wanted)
    if len(set(wanted)) != len(wanted):
        raise ValueError("repeated request")
    index = {}
    for row in rows:
        if row.game_id in index:
            raise ValueError("duplicate game")
        index[row.game_id] = row
    missing = set(wanted) - index.keys()
    if missing:
        raise ValueError(f"missing {sorted(missing)}")
    return tuple(index[key] for key in wanted)


def one_round(fetch, wanted):
    rows = tuple(fetch())
    return select(rows, wanted)


feed = Mock(side_effect=[a[::-1], b])
first = one_round(feed, ids)
feed.assert_called_once_with()
second = one_round(feed, ids)
assert feed.call_args_list == [call(), call()]
assert (first, second) == (a, b)
print("rounds", first[0], second[0])

for bad in (a[:-1], a + (a[0],)):
    try:
        select(bad, ids)
    except ValueError as exc:
        print(exc)
    else:
        raise AssertionError("accepted a bad batch")
```

第一轮故意把行序倒过来，第二轮换成新响应。两轮之间允许变，第一轮保存的值仍然是 -3.5。最后两次实验应分别看到 `missing ['g10']` 和 `duplicate game`。如果业务允许缺一场，可以把缺失编号和可用行一起交给下游。拿昨天的数据补齐今天的表，会重新引入最初那个问题。

设每次响应有 n 行，模型关心 k 场。原来的循环每次都得重新接收、解析 n 行，光解析就要处理 k × n 行。改完只解析 n 行，建索引和取值的平均时间合计为 O(n + k)，代价是多保存一个索引。给 `lookup(key)` 加缓存帮不上第一轮的忙，十个编号第一次出现时全都没命中。

拿计算任务的排期算一遍。每五分钟取一次，每晚跑四小时，连续二十晚。假设每晚十场，整批读取要发 12 × 4 × 20 = 960 次请求。把同一个请求放回逐场循环里，就要发 9,600 次。采样间隔没变，省下来的 8,640 次原本都在反复下载同一范围的数据。这里统计的是请求次数，未计算重试。不同接口的计费单位可能不同。

## 3. 进程重启以后，怎样看见当时的输入？

另一个常见错误藏在数据库里。如果表的主键只有比赛编号，每次刷新就覆盖原值，昨天跑模型时用的那张表已经没了。下面用 SQLite 每轮保存一条记录。把筛选条件和计划采样时间组成唯一键，再把**实际收到的那批数据**和接收时间一起保存。

```python
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def save(db, scope, slot, received, rows):
    payload = json.dumps(rows, allow_nan=False, separators=(",", ":"))
    with db:
        db.execute("""
            INSERT INTO batches VALUES (?, ?, ?, ?)
            ON CONFLICT(scope, slot) DO NOTHING
        """, (scope, slot, received, payload))
        old = db.execute("""
            SELECT received, payload FROM batches
            WHERE scope = ? AND slot = ?
        """, (scope, slot)).fetchone()
        if old != (received, payload):
            raise ValueError("slot already has a different observation")


scope = "nba/us/pregame/spreads/demo/home"
s1, s2 = "2026-01-10T18:00:00Z", "2026-01-10T18:05:00Z"
r1, r2 = "2026-01-10T18:00:02Z", "2026-01-10T18:05:03Z"

with TemporaryDirectory() as tmp:
    file = Path(tmp) / "slates.db"
    with closing(sqlite3.connect(file)) as db:
        db.execute("""
            CREATE TABLE batches (
                scope TEXT NOT NULL, slot TEXT NOT NULL,
                received TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY (scope, slot)
            )
        """)
        save(db, scope, s1, r1, first)
        save(db, scope, s1, r1, first)
        save(db, scope, s2, r2, second)
        try:
            save(db, scope, s1, r2, second)
        except ValueError as exc:
            print(exc)
        else:
            raise AssertionError("silently changed the old observation")

    with closing(sqlite3.connect(file)) as db:
        count, = db.execute("SELECT count(*) FROM batches").fetchone()
        received, saved = db.execute("""
            SELECT received, payload FROM batches
            WHERE scope = ? AND slot = ?
        """, (scope, s1)).fetchone()
        replay = tuple(Row(*values) for values in json.loads(saved))
        assert count == 2 and received == r1 and replay == a
        print("replayed", count, replay[0])
```

这里使用了 [SQLite 3.24 起支持的冲突处理语法](https://sqlite.org/lang_upsert.html)。这里存的是已经选好、按模型顺序排列的行。实验里十场全选，所以可以还原第一轮的十条输入。要换一套筛选规则重跑，就得在授权允许的范围内另存筛选前的响应，以及当时用的规则版本。

注意，单写 `DO NOTHING` 会把两种情况都当成成功。紧接着的 `SELECT` 和比较才是区别所在。

进程在提交之后、确认之前退出，重新写入同一批内容和原接收时间，没有问题。如果重启后重新发了网络请求，哪怕十行数字都没变，接收时间也变了。上面的写入会报冲突。想保留两次观测，可以另外引入观测编号，明确记录模型最终用了哪一次。别让最后落库的请求自动赢。

试着把连续两次写入中的第二次改成 `save(db, scope, s1, r2, first)`。这次会在进入后面的 `try` 之前报错。你由此可以分清，系统究竟是在重放一条记录，还是重新采集了一批数据。

## 接到真实数据之前

- **核对行的粒度。** 示例里一场只有一行。真实数据里，同一场的不同公司、市场、时段、方向、让分值可能各占一行。先确定要追踪的对象，再决定哪些字段放进键里。要追踪让分从 -3.5 移到 -4.5 的过程，别把会变的让分值当成跨批次唯一的匹配依据。
- **区分三只钟。** 计划在 18:00 取样，18:00:02 才收到结果，来源可能在更早的时候更新。回测 18:00:01 的决策时，不能让模型看到 18:00:02 才到达的数据。同一次响应里的不同来源也可能有不同的更新时间。
- **确认接口能一次返回什么。** 如果是分页接口，要检查游标能否固定同一版本。把每页各取一次仍可能跨版本。发生超时或解析失败时，记录这一轮失败，别把它当成成功返回零场比赛。

本文由 ParlayAPI 团队借助 AI 编写，示例中的比赛和数据均为虚构。想对照实际请求结构，可以查看[一轮取一次 NBA 赛前让分的 Python 示例](https://parlay-api.com/playground?sport=basketball_nba&markets=spreads&interval=5&hours=4&days=20&live=0&utm_source=python_sdk&utm_medium=article&utm_campaign=python_snapshot_zh&utm_content=spreads_example#project)。查看代码无需注册，执行该请求需要自己的密钥并消耗额度。上面的离线实验不依赖这项服务。
