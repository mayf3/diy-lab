# 网表绑定：已解决（2026-12-01）——官方导入链路

## 结论
**已打通**。headless 下给官方封装器件绑定网络的正解是走官方原理图导入链路，关键三步：
1. 用 `sch_PrimitiveComponent.create({libraryUuid,uuid}, x, y)` 放置**官方库器件**（不是自定义符号）；
2. 每个引脚放同名网络标识 `createNetFlag('Ground'|'Power', net, x, y)`（实测无需锚线也能成网）；
   先 `sch_Document.save()` 再改位号（`sch_PrimitiveAttribute.modify(attrId,{value:ref})`），避免 UniqueId 为空；
3. `sch save` → **关闭原理图页** → `dmt_Pcb.createPcb()` → `dmt_Board.createBoard(schUuid,pcbUuid)` →
   打开 PCB → `pcb_Document.importChanges(schUuid, true)`。
   缺任一环（页未关 / 未显式传 schUuid / force=false）都会得到 `true` 但 0 器件或 false。

实测结果（`eda/pcb-r1/receipt.json`）：33 个官方无源器件 / 66 焊盘 / 17 网络导入，
逐引脚网络与 v0.4 模型 **0 错配**；保存重开后保持；板框 58×66+4×NPTH 持久化。

## 失败实验留档（不再使用，保留以免重走）
| # | 方向 | 结果 |
|---|---|---|
| 1-3 | 文件级焊盘 `netName` / `NET` 记录 / `footprintPrimitives:false` | 组件焊盘按库封装重建，网络不生效 |
| 4-6 | `pcb_Net.setNetlist('JLCEDA'|'EASYEDA'|'PADS')` | 接受但不改焊盘网络 |
| 7-8 | 未关页 / 未显式 schUuid 的 `importChanges` | `true` 但 0 器件，或 `false` |
| 9 | `createPcb({name})` 错误签名 | undefined |
| 10 | 自定义符号 + `Devices/Footprints` 属性 | 不被工程库解析，导入 0 |

## 复用
`eda_footprint_adapter.py` + `build_pcb_r1.py` 固化了该流程；Space Buddy R1 可直接复用
（替换器件清单/板框/功能区）。边界：本次只导入标准无源族；IC/模块族需官方封装与布局规则，
布线未开始（56 条 no-connection 属部分装配预期，见回执）。
