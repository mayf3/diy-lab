# 网表绑定阻塞：headless 下无法给官方封装器件赋网络（2026-11-30）

## 结论（一句话）
官方库器件可以放置、持久化、导出 3D，但在**没有原理图↔PCB 正式关联**的隔离工程中，
headless 扩展 API 没有可用的通道把网络写到器件焊盘上；`importChanges` 在手工工程里
返回 `false`（无变更可导入）。R1 的“真实元件 + 真实网络”必须走原理图侧绑定或 GUI 一次成型，
当前轮次无法在无人值守条件下完成。

## 已做的实验与原始结果（全部有回执/日志）

| # | 方向 | 操作 | 结果 |
|---|---|---|---|
| 1 | 文件级 | API 放置器件后直接改 epcb2 中焊盘 `netName` | 编辑器重开后焊盘 net 仍为空 |
| 2 | 文件级 | 上一步 + 补 `NET` 注册记录（`["NET","NAME"]`） | 仍为空；G5 的独立焊盘方案可带网，但组件焊盘会按库封装重建 |
| 3 | 文件级 | 组件记录 `footprintPrimitives:false` + 焊盘 netName | 仍为空 |
| 4 | API | `pcb_Net.setNetlist('JLCEDA', 同构 JSON)` | 返回 ok，pinInfoMap 仍为空 |
| 5 | API | `pcb_Net.setNetlist('EASYEDA', legacy 文本)` | 同上 |
| 6 | API | `pcb_Net.setNetlist('PADS', 完整 PADS ASCII + *SIGNAL*)` | 返回 true，仍为空 |
| 7 | API | `pcb_Document.importChanges()`（工程内已有 PCB、无板关联） | 返回 false |
| 8 | 原理图绑定 | 在手工工程中 `createBoard(schUuid, pcbUuid)` 成功建板，组件属性写 `Devices`/`Footprints`/`DeviceName`/`FootprintName` + `ATTR(Footprint)`，再 `importChanges()` | 返回 false，PCB 组件数 0；`force=true` 亦同 |
| 9 | 创建文档 | `dmt_Pcb.createPcb({name})`（错误签名） | 返回 undefined，不创建 |
| 10 | 创建文档 | `dmt_Pcb.createPcb()`（官方签名，无参） | 成功创建 PCB2（说明手工工程可被编辑器写入） |

## 关键事实
- 组件焊盘的几何在加载时由官方库封装重新解析（`footprintPrimitives:true` 的样张即如此），
  文件里缓存的 PAD 记录与 `netName` 不是网络真源；网络必须来自工程级的原理图导入或编辑器内部网络表。
- `pcb_Net.getNetlist('JLCEDA')` 返回 `components[].pinInfoMap`（含 net 字段，当前为空）；
  `Protel2`/`PADS`/`DISA` 文本格式都能导出，但 `setNetlist` 写回不改变焊盘网络。
- `importChanges` 在 `pcb_Document` 文档打开的 PCB 上调用返回 false；
  官方 d.ts 示例要求先 `createBoard(schUuid, pcbUuid)`，我们已经建板成功，
  说明问题在**手工原理图的器件未被工程库解析**（自定义 symbol/device 不是库器件），
  而不是板关联本身。

## 可行替代方案（下一轮按成本排序）
1. **GUI 一次成型（最可靠）**：用嘉立创 EDA GUI 新建工程 → 放置官方库器件到原理图 → 画线/网络标签 →
   “设计 → 导入变更”生成 PCB，保存快照。之后所有 PCB 操作回到 API。需要一次人工/受控 GUI 操作，
   本次会话无桌面授权，未执行。
2. **原理图改用官方库器件**：用 `lib_Device` 的 symbol/footprint uuid 在**新原理图**中放置器件并连线
   （需要实现“放置库器件 + 连线 + 网络标签”生成器，工作量中等，纯 API 可完成）。
3. 升级巧思：先做一个 2 器件的最小 GUI 样张，学习“官方器件 + 导入变更”后的工程文件结构，
   再把该结构固化为 Adapter 的生成器（与 B5 学板框格式同一方法）。

## 边界
本阻塞不涉及采购、通电或制造；仅为编辑器的网络导入链路。R1 的板框/安装孔/封装/3D 均已可用。
