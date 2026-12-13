# aisframe-01 决策档 · 六比特装甲缺填充禁升航迹册

- 主链路：**六比特装甲缺填充禁升航迹册**
- 锁定口径：**乙路径**（缺口装甲精准剥离进装甲草稿廊，合规帧照常落正式航迹册）
- 锁定日期：2026-12-12
- 代码锁定点：`backend/aisframe/armoring/fill_policy.py` 的 `ARMOR_GAP_POLICY = "乙"`、
  `ARMOR_GAP_POLICY_LOCKED = True`。**定好后不准改口，不得并列实现甲路径。**

## 甲、乙路径取舍

| 口径 | 行为 | 结论 |
| --- | --- | --- |
| 甲（整批连坐） | 同批混入任一缺填充残帧，整批电文全部作废、正式航迹册零增且同批其余撤回 | **否决**：单帧畸形挟持整批可用性，与高压灌帧稳态零崩轴冲突 |
| 乙（草稿廊剥离） | 缺口帧拒译、单独持久化计数入装甲草稿廊；同批合规帧照常解码落册，两册账目分明 | **采纳并锁定** |

取舍依据：仓内既有叙事（`help_text`、`bitregistry/narratives`）本就要求
「值班台应在装甲廊挂起该帧，而不是把错位比特直接送进字段抽取器」，乙路径与之同源。

## 唯一判定源与三张面同源

- 判定函数：`aisframe.armoring.fill_policy.assess_fill(armored, declared_fill_bits)`
- 规则：装甲串每字符 6 比特，字节界要求总比特数为 8 的倍数；尾部隐含补零位数
  `implicit = (8 - bits % 8) % 8`，VDM 行尾声明填充位必须与隐含值精确相等
  （合法区间 0..6）。声明缺失（该补不补）或虚报均判 `fill_gap=True`。
- 三张面全部消费同一结论，任一处不得自行判绿：
  1. **VDM 预览栏**：`/api/decode/preview` 返回 `green` 字段，缺口帧 `green=false`；
  2. **装甲完整面（雷达绘图板）**：`/api/plot/board` 的 `armor_integrity_green`，
     廊内有缺口帧时 `display_green` 同步拉红；
  3. **时隙航迹册**：缺口帧不写 `slot_rows` / `track_points` / `vdm_messages`，
     只在 `/api/armor/drafts` 的草稿廊账实中可见。

## 三个失败现象的闭环

| 失败现象 | 修复点 |
| --- | --- |
| 甲：缺口装甲依旧解包升入正式航迹册 | `armor_pipeline` 接入填充硬闸口，缺口帧 `ok=false, fill_gap=true`，摄入管线只入廊不落册 |
| 乙：预览把缺口画成解包齐套绿、草稿廊计数为零 | 预览返回显式 `green`；新增 `armor_drafts` 表与 `ArmorDraftRepo` 持久化计数 |
| 争用：两路接收机并发投喂同一缺口帧双双升格 | `SqliteStore.write_tx` 串行写锁 + `fingerprint UNIQUE` 约束 + upsert 累计，同指纹只入廊一次 |

## 账实结构

- `armor_drafts`：指纹去重的缺口帧台账（`occurrence_count` 累计帧次）。
- `ingest_jobs.quarantined_count`：每作业挂起数，与 `fail_count`（硬失败）分列。
- 合规帧仍按原链路写 `vdm_messages`、`slot_rows`、`track_points(layer=draft)`。

## 验收（静态阅读不算完成，全部实跑）

- `pytest -q`：27 项通过，含乙路径账实、三面同源、并发去重、30 轮高压稳态、
  单帧拒译中位延迟预算（实测约 0.85ms，预算 25ms）。
- 真实 uvicorn + HTTP 端到端：登录 401 闸、摄入 AIS-ARM-01、草稿廊、三面红灯、
  双接收机并发竞态、高压 150 帧零崩。
- 复现样本：`fixtures/ais_arm_01.txt`（生成器 `scripts/gen_ais_arm_01.py`，
  脚本与数据分目录存放）。
