# Phase 5 B4：统一产品工程、正式元件落地与首次库替换（2026-11-29）

## 集成

- 以 PR #45 `4591333` 为唯一集成基座（内核/回执 2.0/测试隔离/租约全部保留）。
- PR #47 的内核基线是 72ddd85（早于 4591333），**未整分支合并**；只移植产品增量：
  eda_adapter/快照与恢复、双路径验证、selection/sourcing 证据、pad-map、
  voice v0.3 + 测试 + 音频、BambuStudio 真实切片、phase5 决策记录、tool-versions。
- PR #46 是更早的 V1 工作台基线（会删除 V2 页面），只取其产品产物，不取其工作台。
- 8136（feat/phase5-integration-v2 工作树）保持为历史隔离验证入口，不发展第二套正式工作台。

## 逐位号选型（唯一表）

`eda/selection-table-v2.json/.md`（生成器 `scripts/build_selection_table.py`，输入 netlist +
designator-map + #45 云库 + #47 SMT 库存）：

- 38 位号全覆盖；BOM 缺口 0；同一 C 号不再跨不同物料值（B20 已按 5.1k/100k/10k/620k/1µF 拆分）。
- 状态：ready 18、ready_stock_unverified 7、blocked_stock 3（U2 MAX98357A、U5 INMP441、J1 USB-C）、
  blocked_c 3（F1/F2/F3 PTC）、blocked_value 3（L1 电感、R_FBH/R_FBL 分压）、
  blocked_mapping 1（U1 BCM 名不是焊盘）、custom_jumper 3（U7/S1/S2）。
- 语义分离：云库存在 ≠ 有库存；C990…（贴片库）与 C116592 等商城编号分别记录，
  唯一选择写入 `c_number`，其余进 `alternates` 并注明来源。

## 物理焊盘映射

`eda/pad-map-v2.json`（生成器 `scripts/build_pad_map.py`）：用云库
`lib_Symbol.getGeometry` + `lib_Footprint.getGeometry` 逐引脚编号对齐焊盘编号。

- 30/38 位号 verified（ESP32 模块 41 pins/49 pads、USB-C 16/16、TPS 6/6 等）；
- HOLD 8：U1（模块/BCM 名）、U7/S1/S2（自绘桥接）、L1/F1/F2/F3（无 C 号）。

## 正式库替换（独立候选工程）

`scripts/formal_replace.py`：从快照恢复 `CB-Formal-Candidate`（仓库外），租约保护，
逐位号 `sch_SourcePrimitiveComponent.replace` 为云库器件，关闭重开后再导出比较：

- **replaced 30 / skipped 8；pin-net 差异 0**（VIN/EN/GND/SW/FB/BOOT 等网络全部保留，
  说明替换按引脚名保持连通）；
- 跳过项与 table 的 blocked 状态一致，未冒充已替换；
- 候选快照 `eda/formal-candidate/project-snapshot.zip` + 真实导出 `formal-netlist.enet`。

## 可复现与切片

- `dual_path_verify.py`：快照恢复→导出 150/150；从 netlist 重建→导出 150/150，回执绑定
  模型与快照 SHA256（本次 HEAD 重新生成）。
- BambuStudio 02.08.02.61 真实切片：C1/C2/C3 gcode + result + receipt（真实工具与哈希）。

## 仍阻塞（具体）

1. **U1 接口建模**：需用户在决策页选择“拆 2×20 排母 + 40P 官方映射”或“保留模块符号”；
   未决前 U1 不进入 PCB。
2. **电源器件**：L1 电感值/饱和电流待 datasheet 公式核定；F1–F3 PTC 值/型号未定 → 无 C 号。
3. **供应**：U2/U5 库存 0、J1 USB-C 库存 0 → 需替代料或改版（不得用相似型号自动替换）。
4. **ERC / PCB 板框**：本版本 API 不可执行，需一次人工 GUI 操作（工作台首页已给步骤）。
5. **B21 470µF** 在 BOM 有、原理图无位号 → 需要补 C_BULK 符号并重导出（已在 selection 表标注）。
