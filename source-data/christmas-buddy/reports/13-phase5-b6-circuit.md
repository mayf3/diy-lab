# Phase 5 B6：完整电路设计与真实 PCB 工程（审查报告）

日期：2026-11-29｜基线：`fe8b86f`｜分支：`feat/workbench-v2-integration`

本报告只回答一个问题：**当前网表是否已经按每颗芯片的官方参考电路，具备可制造的必要外围件？**
结论先说：B6 之前不是；B6 之后，数据手册级必要外围件已落实到真实位号，逻辑网表→BOM→选型→焊盘映射→物理网表→正式候选全部同源再生。  
但**没有实物测量**，所以本报告不写“电路已验证”“温升合格”“浪涌合格”。制造授权 HOLD 不变：不采购、不下单、不通电、不代签、不合并 main。

事实标签沿用三分法：`官方资料` / `设计计算` / `实测观察`。本轮的“实测观察”仅指 EDA 工具的真实导出、ERC 与文件一致性，不是硬件实测。

---

## 1. 唯一权威设计源与模型漂移

B5 结束时 `netlist.json` 有 39 个器件、152 个引脚，但 `C_BULK` 只存在于生成的 JSON，`netlist.py` 里没有；分压值也是手工改 JSON。这正是用户指出的模型漂移。

B6 的处理：

- `source-data/christmas-buddy/eda/netlist.py` 现在是**唯一权威**：器件、位号、网络、封装、参数、DNP 标记都在这里。
- `netlist.json` 只由 `python3 netlist.py` 生成；本轮连续运行两次，SHA-256 完全一致：
  `06d8711091c0adb85353629d82637116ea1c645d116c77021b1e5a198845afa9`
- 规模：**62 器件 / 56 网络 / 200 逻辑引脚**（器件数增加是数据手册要求，不是凑数）。
- BOM、逐位号选型表、焊盘映射、物理网表都由同一份模型/映射再生；没有手工改生成物绕过权威源。
- `scripts/build_physical_netlist.py` 新增：同一焊盘不同网络 → `pad_conflict` 拒绝；同网重复行归并为唯一物理焊盘记录。
- Pi 40Pin 的重复电源映射改为 `P5V1→pad2`、`P5V2→pad4`，不再让两个逻辑脚同时映射到 2/4 两个焊盘。U1 现在 40 行/40 个唯一焊盘。

---

## 2. 逐芯片参考电路对照表

### 2.1 TPS563201（U4，5V→3.3V，3A）

官方资料：TI `TPS563201/TPS563208` SLVSD90B，Revised September 2024。  
本地提取：`/tmp/ds/tps.txt`（2026-11-29 下载）；关键节：§7.2.2.2–§7.2.2.5、Table 7-2。

| 参考电路要求 | 官方依据 | 本设计位号 / 网络 / 参数 | 状态 |
|---|---|---|---|
| VBST–SW 自举电容 0.1µF 陶瓷，必须 | §7.2.2.5 | `C_BST` 0.1µF/16V X7R 0402，`BUCK_BOOT`–`BUCK_SW` | 已实现 |
| VIN 去耦 >10µF，另可加 0.1µF 高频 | §7.2.2.4 | `C_IN` 10µF/16V X7R 0805 + `C_INHF` 0.1µF/16V 0402，`5V_MAIN`–`GND` | 已实现 |
| VOUT 滤波 20–68µF（低 ESR） | Table 7-2 | `C_OUT1`/`C_OUT2` 22µF/10V X7R 1206，`3V3_MCU`–`GND` | 已实现；有效电容需按偏压降额复核 |
| 反馈分压 VOUT=0.768×(1+R1/R2)，1% | §7.2.2.2 | `R_FBH` 33kΩ 1% + `R_FBL` 10kΩ 1% → 3.302V（+0.07%） | 已实现 |
| 电感 4.7µH（3.3V 行 Table 7-2 上限） | Table 7-2 | `L1` CR6045-4R7N，4.7µH，3A 额定，Isat 4.5A，DCR 24mΩ | 已实现；按 3A 负载峰值 3.21A < 4.5A |
| EN 上电启动 | §7.2.2 | `R_EN2` 100kΩ 5V_MAIN→BUCK_EN | 已实现 |
| 软启动 1ms（内部） | §6.3.3 | 无需外部件；`C_EN` 是 ESP32 EN，不是 buck | 说明 |
| 最小 VIN 4.5V | §7.2.2 / 推荐工作条件 | 适配器 4.75V 最低 − F1 33.6mV@2.1A − U8 126mV − 连接器/走线 ~50mV = 4.54V | 设计计算通过（2.1A 预算）；3A 时 4.47V 低于 4.5V，见 §4 |
| 热与布局 | §7.2.3 / Layout | 3A、580kHz；输入/输出电容紧贴、GND 宽铜、SW 短 | 布局 HOLD，未实测温升 |

设计计算（3.3V/5V/4.7µH/580kHz）：

- 纹波 ΔI = 3.3×(5−3.3)/(5×4.7µH×580kHz) = **0.412A**。
- 3A 时峰值 = 3 + 0.412/2 = **3.206A** < Isat 4.5A；RMS ≈ 3.003A，接近电感 3A 额定。
- 但本板 3.3V 实际负载是 ESP32（TX 355mA）+ 麦克风 + 逻辑 + 翻译器，远低于 3A；3A 是 IC 上限，不是板级预算。
- 输出电容有效值：22µF/10V X7R 1206 在 3.3V 偏压下会降额，两枚并联后仍应在 20µF 以上；最终以实测/厂商 DC-bias 曲线为准（HOLD）。

### 2.2 MAX98357A（U2，I2S Class-D）

官方资料：ADI `MAX98357A/MAX98357B`；本地提取 `/tmp/ds/max.txt`。关键节：VDD 旁路、SD_MODE and Shutdown Operation、GAIN Selection、TQFN EP。

| 参考电路要求 | 官方依据 | 本设计位号 / 网络 / 参数 | 状态 |
|---|---|---|---|
| VDD 旁路 10µF + 0.1µF | 参考电路与 Layout | `C_AMP1` 10µF/16V 0805 + `C_AMP2` 0.1µF/16V 0402，`5V_MAIN`–`GND` | 已实现 |
| TQFN 裸露焊盘接 GND | 封装/布局 | `U2.EP` → `GND`；物理焊盘 17 | 已实现 |
| SD_MODE 内部 100k 下拉；上电/复位默认 shutdown | SD_MODE 章节 | `R_MODE` 620kΩ 至 3.3V，`Q1` 可强制拉低；Pi 高时 V_SD=0.458V ∈ (0.16,0.77) → (L+R)/2 | 已实现；失效安全为数据手册级 |
| GAIN_SLOT=GND → 12dB | Table 8 | `U7` 0Ω 0402 到 GND | 已实现 |
| 输出无需外部 LC（filterless） | 特性 | 未加输出滤波器；EMI 预留布局 | 说明；EMI 未实测 |
| 电源/地回流 | Layout | 功放电源与喇叭回流分开、EP 过孔 | 布局 HOLD |

失效安全说明（官方资料 + 设计计算，不是实测）：

> **B7/B7-E 更正**：以下第 1、3 条是 B6 旧结论，已被 B7 推翻或改写。Pi 悬空/死机时
> V_SD≈0.458V 仍是使能态（不是 shutdown）；停钟才保证 standby。`R_G` 已改为 3V3_MCU 上拉
> （默认静音），但只在 3V3_MCU 正常时成立；3V3 整轨掉电时 Q1 截止，SD 回到 Pi。
> 现行合同见 `reports/15-phase5-b7-power-failsafe.md` 与 `reports/21-phase5-b7e-independent-review.md`。

- 上电、MCU 复位、Pi 死机：SD_MODE 内部 92–108kΩ 下拉 → 0V → shutdown，默认静音。
- Pi 高电平经 620kΩ 只灌 5.3µA 到 Q1 漏极；无电气应力。
- ESP32 死机：`R_G` 100k 下拉 → Q1 截止 → 回到 Pi 控制。

### 2.3 麦克风：INMP441 审查 → ICS-43434 选型

官方资料：TDK InvenSense `INMP441` DS-INMP441-00 Rev 1.1；`ICS-43434` DS-000069 Rev 1.2。  
现实约束：INMP441（C5438445）查询日库存 **0**；ICS-43434（C5656610）库存 **9312**。

| 项目 | INMP441 | ICS-43434 | 结论 |
|---|---|---|---|
| 供电 | 1.8–3.3V | 1.65–3.63V | 3.3V 均可用 |
| 去耦 | VDD–GND 0.1µF | VDD–GND 0.1µF | `C_MIC` 0.1µF 已实现 |
| 使能 | CHIPEN 高=使能 | 无 CHIPEN；SCK 低=standby | 替换后删除 CHIPEN 策略，不能照搬 |
| 声道 | L/R 低=左 | L/R 低=左（内部 100k 下拉） | `LRSL`→`LR` 接 GND |
| 数据输出 | 三态 | 三态；datasheet 要求 100k 下拉 | 新增 `R_MIC_SD` 100kΩ |
| 封装/声学 | 底端口 | 底端口，LGA-6 3.5×2.7 | 封装不同，**不可直接互换**；PCB 按 ICS-43434 落图 |
| 库存 | 0 → HOLD | 9312 → 可用 | V1 选 ICS-43434；INMP441 仅保留为审查记录 |

这是本轮唯一一次器件替换。替换依据是官方 datasheet 的引脚/电压/去耦/声道/三态要求，不是“ pin 数差不多”。原 INMP441 的 6 个逻辑脚与 ICS-43434 的 6 个物理脚并不完全同名，已通过 `pin-aliases.json` 的 `LRSL→LR` 和物理网表逐焊盘核对。

### 2.4 ESP32-S3-WROOM-1（U3）

官方资料：Espressif `ESP32-S3-WROOM-1/1U` datasheet；`ESP32-S3 Hardware Design Guidelines`（Schematic Checklist、Power Supply、EN/GPIO0、RF）。  
本地提取：`/tmp/ds/esp.txt` 与 `esp_hw.html`（2026-11-29）。

| 参考电路要求 | 官方依据 | 本设计位号 / 网络 / 参数 | 状态 |
|---|---|---|---|
| 3.3V 轨 10µF，数字电源脚旁 0.1µF | Power Supply / Schematic Checklist | `C_ESP1` 10µF 0805 + `C_ESP2` 0.1µF 0402，`3V3_MCU`–`GND` | 已实现 |
| EN 不得悬空；推荐 10k + 1µF RC | EN 章节 | `R_EN` 10k + `C_EN` 1µF → τ=10ms > tH 3ms | 已实现 |
| GPIO0 建议外部上拉，禁止大电容 | Strapping / GPIO0 | `R_BOOT` 10k 到 3V3_MCU；`SW6` 按下到 GND | 已实现 |
| 未用 GPIO 处理 | GPIO 章节 | 物理网表显式 `nc`；不悬空驱动外部 | 已实现（NC 策略） |
| 天线 Keepout Zone 禁铜/禁器件 | 模组图 3.1/7.1、RF 章节 | 布局规则：天线端 Keepout，外壳≥15mm 无金属 | 布局 HOLD，未落图 |
| 模组 GND/EP | 封装 | 41 脚 GND + 9 个热焊盘全部 GND | 已实现 |

注意：`EN` 的 RC 是 10ms，官方 strapping 保持时间 tH=3ms；这是设计计算，不是实测上电波形。

### 2.5 5V 主轨、保护与 USB-C

官方资料：TECHFUSE SL1206400/nSMD150/nSMD100 datasheet；AOS AO3401A；SOFNG SS-12D00-G3；USB Type-C 规范（sink Rd=5.1k）。  
查询日：2026-11-29；库存为快照，不是实时库存。

| 项目 | 原设计 | B6 结论 | 依据 |
|---|---|---|---|
| F1 主输入 PTC | 3A hold，未选型 | `F1` SL1206400，6V/4A hold/8A trip，R1max 16mΩ；50°C hold=3.0A | datasheet 降额表 |
| F2 LED 轨 PTC | 1.6A hold，未选型 | `F2` nSMD150，6V/1.5A/3A；50°C hold=1.17A | datasheet 降额表 |
| F3 扩展轨 PTC | 0.75A hold，未选型 | `F3` nSMD100，6V/1A/1.8A；50°C hold=0.77A | datasheet 降额表 |
| SW5 主轨开关 | SS-12D00 串 5V 主轨 | **P0 违规**：SS-12D00 额定 500mA/24V，不能承载 2A 级主轨。改为只切 `U8` 栅极（<0.1mA） | SOFNG datasheet/LCSC 属性 |
| 主轨负载开关 | 无 | `U8` AO3401A（-30V/-4A，RDS<60mΩ@-4.5V）；`R_LOAD_PU` 100k 默认关断；`R_LOAD_SW` 10k；`C_LOAD_SS` 1µF 软启动；`R_BLEED` 10k | AOS datasheet；设计计算 |
| SW5 第三脚 | `pair_with pin1` | **修正为 NC**：SPDT 第三掷悬空；若与 pin1 并联，两档都会导通 | 开关拓扑 |
| C_BULK | 470µF/6.3V | 改为 470µF/10V（C46550459，ESR 20mΩ，ripple 3.1A）；放在软启动之后 | 电压裕量/纹波 |
| USB-C CC | 5.1k Rd ×2 | 保持；`R_CC1/R_CC2` C25905 | Type-C sink |
| VBUS 入口 | 无电容 | 新增 `C_VBUS` 10µF/16V 0805；热插拔只看到 10µF 级 | USB-C/去耦 |
| 470µF 浪涌 | 未评估 | 能量 ½CV²=5.9mJ；软启动 τ≈(100k‖10k)×1µF≈9.1ms；平均充电 ~0.24A | 设计计算；**实测 HOLD** |
| 5V 负载预算 | 未给出 | Pi 0.8A + LED 0.8A + AMP 0.35A + ESP32/麦/逻辑 0.15A = **2.10A**；F1 50°C 3.0A，适配器 3A | 设计预算；非实测 |
| 3A 低压差 | 未评估 | 4.75V − 48mV(F1) − 180mV(U8) − 50mV ≈ 4.47V < TPS 4.5V；2.1A 时 4.54V | 设计计算；**3A 全载低压 HOLD** |
| USB-C 3A 能力 | 未核 | 需 5V/3A 认证适配器 + e-marked 3A 线；否则按适配器实际能力 | 采购 HOLD |

PTC 降额是重点：25°C 的 4A hold 在 50°C 只剩 3.0A；不能用 25°C 数字当壳内工作电流。F1 选 4A 而不是 3A，是为了在 50°C、2.1A 预算下留 30% 裕量；短路保护由 8A trip 与适配器限流共同承担。

### 2.6 其他必要外围（本轮一并落实）

| 位号 | 参数 | 网络 | 依据 |
|---|---|---|---|
| `C_U6A` / `C_U6B` | 0.1µF ×2 | 3V3_MCU–GND / 5V_LED–GND | SN74LVC1T45 双电源去耦 |
| `C_LED1`–`C_LED4` | 0.1µF ×4 | 5V_LED–GND / 5V_LED_EXT–GND | SK6812 链路口本地去耦 |
| `R_MIC_SD` | 100kΩ | I2S_PCM_DIN–GND | ICS-43434 SD 三态泄放 |
| `R_BOOT` | 10kΩ | 3V3_MCU–BOOT_BTN | ESP32 GPIO0 上拉 |
| `R_BLEED` | 10kΩ | 5V_MAIN–GND | 断电泄放 C_BULK |
| `U7` / `S1` / `S2` | 0Ω 0402 | GAIN / LED 源选择 | 原自绘焊桥改为真实件；S2 DNP |

---

## 3. J10、空封装、Pi 重复焊盘与安装/NC 策略

| 问题 | B6 处理 | 证据 |
|---|---|---|
| J10 试验里 5=KEY_NC、6=GND，与模型相反 | 模型保持 5=GND、6=KEY_NC；正式候选按物理网表逐焊盘接线 | 正式导出 J10 `5:GND, 6:KEY_NC` |
| selection-table J10 仍显示旧 2P 封装 | 位号级 `footprint_override`/`symbol_override`；生成器不再用旧云库 chosen 覆盖 | J10 行显示 `CONN-SMD_6P-P2.00_WAFER-PH2.0-6PWT-W1-P` |
| 物理网表 33 个空 footprint | 生成器增加 `lib_Footprint.get` 读真实封装名 | 62/62 位号 footprint 非空 |
| Pi 重复电源焊盘 | P5V1→2、P5V2→4；同焊盘不同网报 `pad_conflict`，同网重复归并 | U1 40 行/40 唯一焊盘 |
| 安装脚/EP/NC 无策略 | J4/J5–J8/J9/J10 安装脚显式 `nc`；U2 EP=`GND`；U2 N.C.=nc；U3 未用 GPIO=nc；SW5 第三脚=nc | 物理网表 blocked 0、errors 0 |
| J10 安装脚 | datasheet 仅尺寸图，无电气连接要求 → 机械 NC，不擅自接 GND | `pin_strategies` 注记 |

---

## 4. 再生结果（同一权威源）

| 产物 | 结果 | 证据 |
|---|---|---|
| 逻辑网表 | 62 器件 / 56 网络 / 200 引脚；ERC 脚本 0 error / 0 warn | `netlist.json`、`erc_report.md`；两次生成同哈希 |
| BOM | 38 行；BOM 覆盖缺口 0；组合阻容已拆成 B20-R0402-*/B20-C0402-* 行 | `bom.csv`、`bom-coverage.json` |
| 逐位号选型 | 62 位号；60 ready / 2 DNP / 0 blocked；C 号/库存/封装/数据手册链接 | `selection-table-v2.json/.md` |
| 焊盘映射 | 62/62 verified；0 缺失焊盘 | `pad-map-v2.json/.md` |
| 物理网表 | 62/62 可映射；blocked 0；errors 0；0 空 footprint | `physical-netlist.json` |
| 双路径 | 路径2 从 netlist 重建 200/200；路径1 旧快照 148/200 → `MODEL_AHEAD` | `dual-path-receipt.json` |
| 正式 add 候选 | 62 器件放置；231 个焊盘连线；52 个显式 NC；0 add 失败；0 pin-net 差异；0 意外网络 | `formal-candidate-b6/receipt.json`、`formal-netlist.enet` |
| 逐器件身份 | 62/62 Device/Footprint/DeviceName/FootprintName 非空；0 缺失 | `formal-candidate-b6/device-identity.json` |
| 真实 ERC | 0 error；15 warning：12 组单引脚保留网络、2 组显式 NC 浮空、1 组属性匹配提示 | `formal-candidate-b6/drc.json`、`drc-summary.json` |

正式候选关键网络核对（真实导出，不是模型自说）：

- J10：`1 BTN_K1 / 2 BTN_K2 / 3 BTN_K3 / 4 BTN_K4 / 5 GND / 6 KEY_NC / 7,8 空`。
- U2：`7,8 VDD=5V_MAIN / 17 EP=GND / 4 AMP_SD / 16 BCLK / 14 LRC / 1 DIN`。
- U5：`5 VDD=3V3_MCU / 3 GND / 2 LR=GND / 6 SD=I2S_PCM_DIN / 4 SCK / 1 WS`。
- U1：40Pad 全部唯一；`2,4=5V_MAIN`、`1,17=3V3_PI`、`6,9,14,20,25,30,34,39=GND`。

ERC 的含义必须说清楚：0 error 不等于“电路通过”。15 个 warning 都是可解释的显式选择：

1. **SHOWDANDLING ×12**：`I2C_SDA/SCL`、`JTAG_TP1–6`、`KEY_NC`、`LED_CHAIN_END`、`P_LED_BUF_EN`、`SPARE_GPIO` 等单引脚保留网络；没有第二端可接。
2. **CHECKFLOATPIN ×2 组（52 脚）**：U1 保留针/未用 BCM、U2 N.C.、U3 未用 GPIO、J1 SBU、连接器安装脚、SW5 第三掷；均为显式 NC。
3. **ATTRMATCHCODE ×1**：列出 `C_EN`、`U8`、`C_LOAD_SS`，需在 GUI 检查器件属性/供应商字段，不影响网表。

因此 `eda_erc` 门禁仍应由人在 GUI 复核后关闭；本轮不写“ERC PASS”。

---

## 5. 仍未关闭的 HOLD（必须保留）

1. **制造授权 HOLD**：不采购、不下单、不通电、不代签、不合并 main。
2. **ERC 人工复核**：15 warning 的处置需在 GUI 里逐条确认；ATTRMATCHCODE 需看属性页。
3. **PCB 更新与板框**：`pcb_Document.importChanges` 在无 GUI 下返回 false；必须在 GUI 从正式候选更新 PCB，确认 62 器件/焊盘，再画 58×66mm 板框。
4. **热与浪涌实测**：F1 50°C 降额、U8 2.1A 压降/温升、470µF 软启动浪涌，全部是设计计算，未实测。
5. **3A 低压**：2.1A 预算下 4.54V 勉强高于 TPS 4.5V；3A 全载 4.47V 低于推荐值。需要限制负载或改低 RDS 开关/更低阻 PTC，实测后定。
6. **USB-C 3A 能力**：认证 5V/3A 适配器 + e-marked 3A 线未采购；不能用普通 500mA 线。
7. **天线 Keepout / 声学孔 / 麦克风密封**：布局与结构未落图；ICS-43434 底端口与 INMP441 封装不同，前壳孔位需重定。
8. **J10/J4/J5–J8/J9 安装脚**：按 datasheet 仅尺寸图判为机械 NC；若结构需要固定强度，可在 PCB 上加大焊盘/过孔，但不改电气网。
9. **S2 DNP / J8 DNP**：BOM 与选型已标 DNP，装配轮决定；不得默认贴装。

---

## 6. 下一关（B7 入口）

1. 人在 GUI 打开 `CB-Formal-B6-20261129-073149`（以 `formal-candidate-b6/receipt.json` 的 `candidate` 为准），跑一次 ERC，按 §4 的 15 条 warning 逐条确认。
2. 从该候选“更新 PCB”，确认 62 器件与焊盘实际生成；不要再用旧 B5 候选。
3. 画 58×66mm 板框，先摆电源/功放/天线/麦克风/连接器，完成第一版布局；布局约束见 §2 各表的“布局 HOLD”。
4. 只有完成 ERC 人工回执、PCB 实际器件/焊盘回读、板框回执后，才允许讨论打样；打样仍受制造授权 HOLD 约束。
