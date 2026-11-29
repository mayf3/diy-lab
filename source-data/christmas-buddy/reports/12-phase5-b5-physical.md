# Phase 5 B5：真实物理封装落地与首板布局前置（2026-11-29）

## 结论先行

1. **`sch_SourcePrimitiveComponent.replace` 是空操作**：返回 ok 但不改 Device/Symbol/Footprint。
   U4 替换后重开仍是旧 component `9b51c6f3…`、old symbol `5c1a7b06…`、`footprint.uuid=""`；
   导出 `Footprint=""`、`FootprintName=""`（`eda/trials/u4-trial-*.json`）。旧 30 次替换回执已标 INVALID。
2. **有效路径是 `add(libraryUuid,name)`**：U4X 导出 `SOT-23-6_L2.9-W1.6-P0.95-LS2.8-BR`、
   J10X 导出 `CONN-SMD_6P-P2.00_WAFER-PH2.0-6PWT-W1-P`，关闭重开后仍在（`eda/trials/u4-j10-trial-*.json`）。
3. **J10 确为错料**：原 C9900095162/PH2.0-2P（2 pins）。已改 **C22448402 / WAFER-PH2.0-6PWT-W1-P**：
   8 引脚 8 焊盘（6 信号 + 2 安装脚），安装脚策略 `pending_datasheet`（未擅自接 GND）。
4. **物理网表三层建立**：逻辑网表 → 映射合同（别名/多焊盘/成对/NC/EP 策略）→ 物理网表。
   36/39 位号可映射；`errors=0`；阻塞 9：F1/F2/F3 无 C、J4/J9/J10 共 6 个安装脚待 datasheet。
5. **U1 官方 40Pin**：`eda/pi40-map.json` 完整 BCM→物理针号；U1 改为 2×20 排母 C19679440
   （40 pins/40 pads verified）；Pi 模块列为外购件 B03。BCM 名不再当焊盘号。
6. **模型修正**：新增 `C_BULK`（B21 470µF，接 5V/GND）；L1=4.7µH/3A（C9900003590，7.3mm）；
   R_FBH=33k / R_FBL=10k（Vref 0.768V → 3.30V）。模型 39 器件/152 引脚。
7. **双路径**：从模型重建 152/152 PASS；旧基线快照仍 150/152 → 如实记录 `MODEL_AHEAD`，
   不强行回退模型（基线工程需同步 C_BULK/值变更后重新导出）。
8. **转 PCB**：`pcb_Document.importChanges(uuid, force=true)` 返回 false、pads=0；
   需一次 GUI “从原理图更新 PCB”，待板框/封装最终化后集中操作。

## 仍阻塞（进入 PCB 前）

- F1/F2/F3 PTC：按持续/峰值电流与温升选型，当前无 C；
- J4/J9/J10 安装脚连接策略：需官方 datasheet 确认（NC 或 GND）；
- 正式候选重建：用 add 路径重建 39 位号（含 U1 排母、C_BULK、L1/分压），再导出 152/152；
- ERC 与 PCB：一次人工 GUI（更新 PCB + ERC），板框先隔离工程验证。
