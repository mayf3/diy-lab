# T11 尝试报告：嘉立创 EDA 真实工程建立（Batch 2，时间盒 2026-11-28）

状态：**PARTIAL**（环境与 API 通路全部实测可用；工程对象创建未完成，原因与下一步路径明确）。

## 本轮实测达成

| 项 | 结果 | 证据 |
|---|---|---|
| headless 会话 | ✅ `open --headless true` → alive | session list 记录 |
| `dmt_Project` API 存在性 | ✅ `createProject`（**beta**）等 8+ 方法 | `doc api DMT_Project` |
| createProject 签名 | ✅ `async createProject(projectFriendlyName, projectName, teamUuid, folderUuid, description, collaborationMode=1, fileFormat="eprj3")` | invoke 返回函数源码 |
| 编程建图 API | ✅ `SCH_SourcePrimitiveComponent.add` / `SCH_SourcePrimitiveWire.add` / `SCH_PrimitiveWire.create` | `doc api --search 放置/导线` |
| 真实工程存在性反证 | ✅ **Space Buddy R1 会话有存活本地工程** `~/Documents/LCEDA-Pro/projects/SpaceBuddy-R1/SpaceBuddy-R1.eprj3`（PR #29 会话所有，本会话未触碰） | session list `path` 字段 |

## 未达成与原因

- `createProject({name, dir})` 调用返回 `null`，本地目录未创建。签名要求 **teamUuid/folderUuid**
  （云端团队工作流）：无账号态上下文时无法安全填写。这是**账号/授权依赖**，不是工具能力缺口。
- 由此，原理图绘制（放置元件/连线）、ERC、导出均未执行——没有工程对象就没有可绘制画布。

## 下一步路径（Batch 3，二选一，需用户选择或授权）

1. **云端工程路线**：用户提供 teamUuid（或授权使用其默认团队），createProject → 云端工程 →
   编辑器内绘制与 ERC → 导出工程源文件入库。优点：官方推荐流；缺点：工程主体在云端。
2. **本地 .eprj3 路线**（PR #29 已验证模式）：以 SpaceBuddy-R1/MakerLab-EDA-Check 的本地工程结构为模板
   建立 `~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/`，`open --path` 后利用 .eprj3 **磁盘双向同步**
   特性工作，工程目录不入库、只入库导出证据（与本仓 evidence 纪律一致）。

两条路线都保留「C 编号核实后才能放置元件」的门禁（本轮 BOM 全部 CHECK/HOLD，未选型）。

## 证据登记

- 本文件 + `eda/environment-status.json`（CLI/invoke 实测）
- 会话 id：1eb7e16f-7ca8-46f9-9449-1393eead7ddc（已干净关闭）；SpaceBuddy 会话为其他会话资产，未动

---

## 2026-11-29 工作台 V2 轮：真实工程探针（只读）

本轮不做工程写入，先用机器探针把“工程里到底有什么”变成可复核证据。

| 项 | 实测 | 证据 |
|---|---|---|
| 本地工程 | `/Users/yanfenma/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3` 存在，4 个文件 | `eda/eda-project.json → project.files`（逐文件 SHA256） |
| 原理图图页 | 1 页（P1） | `schematic.pages` |
| 器件 | **38 个**（U1 Pi Zero 2 W、U2 MAX98357A、U3 ESP32-S3-WROOM-1、U4 TPS563201、U5 INMP441、U6 SN74LVC1T45、J1 USB-C、SW1–SW4、J4–J10 等） | `schematic.designators` |
| 导线图元 | 150 | `schematic.wires` |
| **导出网表 net 数** | **0** | `schematic.nets` / `eda/eda-netlist-export.json` |
| 器件封装 | 38 个器件均无 footprint（自绘符号 v0.1） | `schematic.components_without_footprint` |
| `sch_Drc.check()` | 返回 `false` | `drc.sch_return`；**未**解释为通过 |

结论：这是**已放置 38 个符号、但尚未连接的原理图草案**（不是可制造原理图）。器件以网格排布，
每个器件是独立符号块；导出网表 0 net 与 `wires=150` 并不矛盾（导线在符号内部/未形成网络命名）。
因此 T-ELEC-2 的“网表已连接”验收**未达成**，工作台 `eda_schematic` 检查如实 FAIL。

### 本轮尝试但未完成的写入

尝试在 Board Outline Layer（id=11）用 `pcb_PrimitiveLine.create(layer, x1, y1, x2, y2, width)` 画
58×66mm 板框，返回 `EXECUTION_ERROR: Cannot read properties of undefined (reading 'primitiveId')`。
随后 `getAll()` 复核 lines=0 / polys=0，**工程未被修改**；会话已 `--destroy` 关闭。
结论：该 API 的位置参数语义未在公开文档中给出，需先用 `doc api`/SDK 类型或官方示例确认后再写入；
在此之前不猜参数。

### 下一步（真实路径）

1. 先解决“连接”而不是继续堆符号：按 `eda/netlist.json` 的网名，用网络标签/导线把电源链
   （J1→F1→SW5→D1→U4→3V3）、按键（SW1–SW4→ESP32 GPIO）、I2S（U3↔U2/U5）逐段连起来；
   每连一段重新导出网表，net 数必须单调增加。
2. 连接前先确认 `sch_PrimitiveAttribute` 的 NetLabel 选项签名，避免再次失败写入。
3. 网表 net>0 后，再确认 `sch_Drc.check()` 的返回语义（false 是“无错误”还是“未通过”），
   必要时读取 DRC 面板/错误列表 API；不得以 `false` 宣称通过。
4. 板框写入需先取得 `pcb_PrimitiveLine.create` 的官方参数约定。
