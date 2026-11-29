# 本目录旧证据已作废（INVALID）

`receipt.json` 的 30 次 `sch_SourcePrimitiveComponent.replace` 曾被记录为成功，但 2026-11-29 的
最小实验证明它是**空操作**：

- 替换 U4 前后：component uuid 仍为 `9b51c6f3…`、symbol uuid 仍为 `5c1a7b06…`、footprint.uuid 为空；
- 重新打开并导出后：U4 `Footprint=""`、`FootprintName=""`、`Name` 仍是旧自绘名
  （证据 `eda/trials/u4-trial-20261129-142752.json`）。

有效路径是 `sch_SourcePrimitiveComponent.add(libraryUuid,name)`：
`eda/trials/u4-j10-trial-*.json` 显示 U4X 导出 `FootprintName=SOT-23-6_…`、
J10X 导出 `CONN-SMD_6P-P2.00_WAFER-PH2.0-6PWT-W1-P`，关闭重开后仍在。

`formal-netlist.enet` 与旧 snapshot 仅作失败历史保留，不得作为“正式封装已落地”的证据。
