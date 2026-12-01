# 版本记录

## Christmas Buddy Phase 5 B7-E：独立复核——线缆压降、失效安全边界与首板门禁（2026-12-02）

B7 的 PCB/机械成果成立，但电源模型与失效安全合同有 4 处会误导采购/固件/测试；本轮只改模型、合同、文档与测试计划，不改电路/PCB。

- **电源 v2.1 加入线缆**：v2 的压降链只有 F1+TPS22965+板内 40mΩ，**漏了 USB-C 线缆**。0.5m 20AWG 约 45mΩ 后：全白 2276mA → VIN **4.463V**、3A 满限 → **4.372V**，均低于 TPS563201 推荐 4.5V；全白+扩展+TX 3112mA 超 3A。常规可工作点收到 **60% 灯 + 1W + 扩展关**（1438mA/4.569V），WiFi TX 并发 1674mA/4.539V 需串行化。新增线缆/温度敏感性表与最大持续电流表（45mΩ/1.5× 约 1706mA）。
- **Pi 输入下限是 HOLD，不是 PASS**：Pi 官方 brief 只写 5V/2.5A，未给容差；按 USB 5V−5%=4.75V 校核时，适配器最低线本身=4.75V，任何压降都不满足。首板必须实测 Pi 欠压阈值，必要时改 5.1V 适配器；换更低 Vin buck 只救 3V3，不救 Pi/功放 5V 轨。
- **K4 不是硬件静音**：网表 `BTN_K4` 只到 Pi BCM7/ESP32 IO16，没有直接到 Q1/SD 的路径；任一处理器存活时可由固件静音，两者挂起时 K4 不保证静音。
- **3V3 整轨掉电不是默认静音**：`R_G` 上拉参考就是 3V3_MCU；该轨掉电时上拉消失，Q1 截止，SD 回到 Pi BCM25。只有“ESP32 复位/模块失电且 3V3 仍在”才是硬件静音；ESP32-S3 datasheet v2.2 Table 2-1 确认 GPIO17 复位态仅 `IE`，支持原复位结论。
- **Pi 进程死≠数据静音**：停钟才是拓扑保证；I2S 时钟/DMA 仍在时可能循环旧缓冲/输出直流，必须实测 T10。新增 T8（K4+ESP32 reset）、T9（3V3 失效）、T10（I2S 仍在）测试计划，全部未执行。
- **B8 选择**：K4 硬件化（PNP+2R 或双极开关）、3V3 监督器（TPS3823 类）、独立看门狗；本轮不擅自加器件，冻结前由用户定。
- **派生视图**：`architecture` A 的可靠性分 5→3（加权 3.75 vs 3.43，仍推荐 A，但理由改为固件级静音/心跳+RMT 时序隔离）；`interfaces`/`proof`/`workflow` 同步更正。`workbench.json` 因工件变化变为 **stale**，未擅自 freeze。
- **验证**：电源模型 16/16 模型检查 PASS（5 LIMIT/1 HOLD）；网表 61/56、ERC 0/0、负向测试 ALL PASS；工作台 **139 测试 OK**；`check.py` 通过；站点 **62 页**；`budget.json`/`netlist.json` 两次生成同哈希。
- **证据**：`reports/21-phase5-b7e-independent-review.md`、`power/budget.json|md`、`eda/netlist.json`；报告 15/16/17/18/00/13 已同步更正。
- 仍 HOLD：不采购/下单/通电/代签/合并 main；C_EN GUI、234 NC、U5 slot region、声学密封、首板实测均未闭合。

## Christmas Buddy Phase 5 B7-D4：ICS-43434 背面安装 + 板下声孔/声管（2026-12-02）

B7-D3 的 `pcb×mic 10.88mm³` 是真实的安装方向错误，不是公差：ICS-43434 是底部拾音孔，U5 却在 PCB 正面。本轮按 DS-000069 与真实封装读回把它改到背面，并补齐板下声孔与声管。

- **数据手册硬事实**：DS-000069 Rev 1.2：3.50×2.65×0.98mm、Bottom port Ø0.375mm、密封环 Ø1.025/Ø1.625、PCB 声孔**最小 Ø0.5mm**；端口在长轴距底边 1.040mm，偏离封装中心 0.710mm（Figure 15）。
- **真实封装读回**：U5 GND 环心 `(2117.365,2362.2)mil`，相对 U5 原点 **+0.781mm（+X）**；翻到 `layer=2` 时 EDA 镜像 **Y 轴**，X 偏置与端口绝对坐标 `(53.781,60.0)` 不变。
- **PCB 修正**：U5/C_MIC/R_MIC_SD 全部背面；新增板下 **Ø0.5mm NPTH**（pad 0.8mm，非金属化）在 `(53.781,60.0)`；61 件布局重放 **0.0mil** 偏差；文件级读回 **PASS**（287 逻辑焊盘/298 PAD_NET/0 差异；3 孔 = 2×Ø2.2 + 1×Ø0.5）。
- **DRC**：**234 No Connection**（未布线）；新增 **2 条 U5 封装 package-port slot-region 伪冲突**（`5d84feeb889a6b2ae27` vs 0.5mm 板孔）。数据手册要求板孔大于端口，重叠是设计意图；slot region 不是板铜。已写入 `pcb-drc.json.known_false_positives`，制造前需封装库/GUI 例外；**不宣称 DRC PASS**。
- **机械**：U5 背面包络 y=−1.78…−0.8；声管 ID2.0/OD3.0/法兰 Ø6×1，与各方案 `cavity` 求交裁切；`build_mech` **26/26 PASS**，`pcb×mic` 与 `mic_tube×壳` 均 **0mm³**，件-件 120 对全部 <0.01mm³。声管包络 24.77mm（A）/25.96mm（B，含法兰），声学中心线约 23.28/24.55mm。
- **未证**：声学密封/漏气率、scheme_b +1.3mm 软垫圈补偿、端口偏置 0.781 vs 0.710 的 0.071mm 差、ICS-43434 EOL、234 NC、C_EN GUI、首板实测。
- **证据**：`mech/pcb-layout-prep.json`（3.1）、`mech/outputs/pcb-placement.json`、`pcb-applied.json`、`pcb-readback.json`、`pcb-drc.json`、`mech/outputs/pcb-assembly/assembly.json`、`reports/20-phase5-b7d4-mic.md`。
- 仍 HOLD：不采购/下单/通电/代签/合并 main。

## Christmas Buddy Phase 5 B7-D3：真实 CAD 干涉复核 + 前端布局修正（2026-12-02）

B7-D 的机械件-件检查脚本复制了一套与真实 CAD 不同的坐标，把 462mm³ 少报成 232mm³；本轮先修证据再修布局。

- **证据修正**：`scripts/mech_pcb_assembly.py` 改为直接复用 `build_mech.build_common_core()`，不再维护第二份喇叭/按键/星星坐标。真实 CAD 复数：喇叭×按键板 **116.14mm³**、喇叭×星星灯 **220.69mm³**、喇叭×下排按键帽 **2×62.54mm³**，合计 **461.91mm³**（旧报告只报 232.27mm³）。
- **前端布局修正**：喇叭 z 38→**39**；按键卫星板 16→**14mm 高**、z 52→**17.5**、y 参数化 29.5；星星灯 z 26→**61.5**、y 参数化 30.5；格栅行改由 `openings.py` 按喇叭 z±6 派生（33/45）。方案 A/B 真实实体 `mech/assembly_check` **26/26 PASS**，喇叭/按键/星星灯件-件干涉 **0**。
- **新暴露阻塞（未修）**：真实 CAD `pcb×mic = 10.88mm³`。TDK 产品页 2026-12-02 确认 **ICS-43434 为底部拾音孔（Port Location=Bottom）**，当前机械模型与 PCB 布局都把 U5 放正面，底部端口无法朝向前壳声孔；正确方向需 U5 背面 + 板下 NPTH 声孔 + 约 33mm 声管/密封，或改 top-port/柔性板。本轮不改 PCB 布局，登记在 `assembly.json.blockers` 与 `unknowns`，留 B8 声学/PCB 轮。
- **采购事实**：TDK 产品页把 ICS-43434 标为 **EOL**；LCSC 现货只够原型，长期复刻需替代料/最后订购。
- **同步**：`mech/pcb-layout-prep.json` 的 J4/按键/mic 注记、`reports/15/16/17` 的旧 232mm³ 结论、`mech/outputs/pcb-floorplan.*` 已更新；新增 `reports/19-phase5-b7d3-mech.md`。
- **验证**：`verify_all.py` 22 步 PASS；工作台 **139 测试 OK**；M5 `release_hash=41af5f41…`（26 BOUND / 10 NOT_YET，UNAPPROVED）；站点 62 页。`run_check all` 仍只有已知 `eda_netlist_consistency` FAIL（注册旧工程 150 引脚 vs 模型 202），本轮未改 EDA 工程，如实保留。
- 仍 HOLD：不采购/下单/通电/代签/合并 main；布线 234 NC、C_EN ATTRMATCHCODE、首板实测、麦克风声学通道均未闭合。

## Christmas Buddy Phase 5 B7-D2：B7-D 采纳阻塞修复（2026-12-02）

B7-D 方向正确，但 18 号交接报告指出的 3 个采纳阻塞必须先修；本轮逐项复算并修复后，B7-D 证据才可提交。

- **安装孔孔径修正（真实工程）**：B7-D 写入的 NPTH 孔径实为 **8.661mil=0.22mm**（2.2mm 换算 ×0.1 十进制错误）；已用官方 `pcb_PrimitivePad.modify` 改为 **86.614mil=2.2mm**，焊盘 177.2mil=4.5mm、位置 (23,63)/(48,63) 不变，保存后文件级读回 2.2mm。
- **补可重放写回脚本**：新增 `scripts/pcb_layout_apply.py`（import / outline / holes / place 分步 + 读回回执），实测 `--holes --place` 重放 61/61、坐标偏差 **0.0mil**；单位强制 mil，避免再次把 2.2mm 写成 0.22mm。
- **焊盘计数对账**：物理网表 **287 逻辑焊盘**（235 有网+52 NC）vs PCB **298 条 PAD_NET**；多出 11 条全部是同一 (ref,pad) 的同网重复图元——U3 散热焊盘 41 的 9 个 GND 图元 + U5 焊盘 3 的 4 个 GND 图元；按位号/脚号对账 **0 缺失/0 多余/0 网络差异**。`scripts/pcb_readback.py` 已改为焊盘级对账并输出 `multi_primitive_pads`。
- **DRC 重跑**：`pcb_Drc.check(true,false,true)` 返回的是分组树（1 个 Connection Error 组）；D2 递归展平后 **234 No Connection**（SMD 203 + TH 31）、间距 0。**不宣称 DRC PASS**。
- **快照刷新**：`project-snapshot.zip` **250203 bytes**，sha256 `8132461b…`（取代 B7-D 的 `eb1f3a8e…`/241119）。
- **ATTRMATCHCODE 明确为 1 项 GUI 门禁**：C_EN 的库 UUID 漂移（工程 Device/Symbol/Footprint vs 云库当前）；已实测 `update({properties:{Name}})` 不清警告、`update` 拒绝改 Device、`replace` 返回 INTERNAL_ERROR“数据未找到”。U8/C_LOAD_SS 已不存在（B7 换 TPS22965/CT），只剩 **C_EN**；制造前必须在 GUI『从库更新器件』清零。
- **电源预算模型修正（17/17 PASS）**：浪涌压降原为 178218mV（错误地把 470µF 电荷全压到 11µF 输入电容），改为 **85mV 板内压降**并明确电荷由适配器 3A 提供；新增“开机+浪涌”保守叠加 **2185mA / 4.573V**、适配器 3A 满限 **4.507V（7mV）**、TPS22965 全白损耗 **129.5mW**、C_OUT DC-bias 保守 **22µF≥20µF**、USB-C 母座/线材 ≥3A 检查；`full_white_ext` 2876mA 标签从“不支持”改为“条件支持（17mV 裕量）”，真正禁区仍是 3562mA。
- **机械联动**：Pi 30×65 方向使 scheme_b 体部顶 z=78 < Pi 顶 z=79，`build_mech` 抓到 **126mm³** 内腔外体积；scheme_b 体部/颈环顶 78→80，两方案均 0 FAIL，`mech_assembly` 回执重跑 **PASS**。`mech/params.py`、`mech_params.json`、`architecture/*` 的 INMP441 残留同步为 **ICS-43434**。
- **可复现性修正**：`eda/netlist.py` 与 `visual/visual_specs.py` 改用固定 `VIEW_DATE=2026-11-29`（不是运行当天），跨天重生成 `netlist.json`/`visual-specs.json` 哈希保持稳定（`22e810bd…`/`80da51b5…`），dual-path 回执的 `model_sha256` 不再因日期变化误报失效；`check_product_evidence` 0 error。
- **证据刷新**：`proof/verification.json` 重跑（52 theorems，0 violations）；`m5_manifest build/check` = **26 BOUND / 10 NOT_YET**，release_hash `458bf55e…`、UNAPPROVED；工作台 139 测试 OK；`verify_all.py`（Python 3.14）全链 PASS。站点侧顺手修正 christmas-buddy 工作流页两张盲评图的相对路径（`../../`→`../../../`），`verify_site.py` 2265 条本地引用全通过。
- 仍 HOLD：不采购/下单/通电/代签/合并 main。

## Christmas Buddy Phase 5 B7-D：真实 PCB 更新 + 板框/首板布局 + 契约 v3（2026-11-30 续轮）

- **推翻 B7 的“importChanges 无 GUI 返回 false”**：官方 `pcb_Document.importChanges(undefined, true)`（force=true，要求同 Board 关联）返回 true；PCB 已导入 **61 器件/57 网络**，读回 61/61、关键网 8/8、0 缺失。
- **真实板框与安装孔**：58.00×66.00mm（层 11 Board Outline，0.1mm），2×NPTH **目标** Ø2.2mm/pad Ø4.5mm（局部 23,63 / 48,63）。**注：写入孔径实为 8.661mil=0.22mm，已由 B7-D2 修正为 86.614mil=2.2mm。**
- **61 件首板布局**：`scripts/pcb_layout_plan.py` 参数化装箱 + 手工边缘连接器；写回 `pcb_PrimitiveComponent.modify`；逐器件坐标偏差 **0.0 mil**；同面 AABB **0 碰撞**、硬 keepout **0**、软警告 2（U3/U5 与 M2.5 柱 3mm 偏好间距，实测 4.14/3.64mm）。
- **真实 DRC**：间距 **0**；**234 No Connection（未布线）**。`state=failed` 仅表示未布线，不宣称 DRC PASS。
- **布局契约 v3**（`mech/pcb-layout-prep.json`）：删除已不存在的 C_VBUS；补全 15 个未分区位号（F2/F3/J8/U6/Q1/S1–S3/R_G/R_MODE/R_CC1/R_CC2/C_U6A/C_U6B/C_LED4）；Pi 方向 65(X)×30(Z) → **30(X)×65(Z)**；ESP32 x0–18 与排母区 x15–25 重叠 → 排母移 x20–30（净空 4.45mm）；新增“61 位号全覆盖”强制校验。
- **机械件-件碰撞补检**：B7 只做“包络 vs 壳体”；新增两两布尔求交，发现 **Ø28 喇叭 @ z_g=38 与按键卫星板 26×16 @ z_g=52 干涉 232.27 mm³**——列为机械轮阻塞项；Pi/排母、ESP32、C_BULK、L1、USB-C 均 0。
- **证据**：`pcb-applied.json`、`pcb-readback.json`、`pcb-drc.json`、`mech/outputs/pcb-placement.json`、候选快照 sha256 `8132461b…`（250203 bytes，B7-D2 刷新）；报告 17。
- **最小 GUI 单缩到 1 步**：只剩 C_EN『从库更新器件』清 ATTRMATCHCODE；更新 PCB 已由 Agent 完成。
- 制造 HOLD 不变：不采购/下单/通电/代签/合并 main；布线、首板实测、固件义务、机械干涉仍未闭合。

## Christmas Buddy Phase 5 B7：电源收口 + 默认静音 + 机械协同（2026-11-29 第七轮）

- **电路修订（61 器件/202 引脚，netlist.py v0.5，两次生成同哈希）**：
  - U8：AO3401A → **TPS22965DSGR**（C122837，16mΩ/6A，CT 受控斜率，QOD 225Ω）——解决
    "3A 输入 4.47V<4.5V"（现 4.51V）与"栅极 RC 被当浪涌依据"；浪涌改用官方 tR=1869µs × C_bulk(min) = **1049mA（计算）**。
  - R_LOAD_SW/R_BLEED 删除（QOD 官方放电）；R_LOAD_PU→R_ON_PD；C_LOAD_SS→C_CT 1nF/50V（C106205）。
  - F2：nSMD150（50°C 1.17A）→ **SL1206200**（C70167，50°C 1.5A ≥ LED 全白 1.32A）——用户指定冲突硬件解决。
  - **默认静音（方案 A）**：R_G 改 3V3 上拉 → Q1 默认导通 → shutdown；**新增 S3**（仅方案 B 贴装，ERC 强制校验与 U3 DNP 一致，防 IO17 对地直通）。
  - **修正 B6 错误结论**：Pi 悬空/死机 ≠ shutdown（实际 V_SD≈0.458V 使能态）；静音由"I2S 停钟 → standby"拓扑保证；
    BCM2711 Table 94：GPIO25 复位默认下拉，50k 时 V_SD≈0.168V 边缘使能——不可依赖。
- **电源预算 v2**（power-budget/2.0）：逐场景压降链（适配器 4.75V 低线 → F1 → 开关 → 连接/走线 → buck）；
  常规最坏 1438mA（×1.5≤3A）、全白并发 2276mA；唯一超限组合"全白+扩展+功放满功率+Pi 峰值=3562mA"登记为不支持（固件帽义务）；
  未证义务 7 项（CC 广告 3A 实测、浪涌示波器、毫欧、DC-bias 曲线等）。
- **失效安全合同**（报告 15 §3）：10 个状态逐条标注 拓扑/硬件/固件 层级 + 7 项实物测试计划（全部未执行，如实登记）。
- **正式候选重建**：61 器件/235 焊盘/52 NC/0 pin-net 差异；finalize 全量读回 + 逐器件身份 61/61；
  ERC 0 error/15 warning；**ATTRMATCHCODE 根因查明**=云库元数据漂移（C49210445 Datasheet PDF→HTML），
  纯 API 重放无法清零 → 登记为制造前 GUI『更新为库器件』门禁（1 分钟）。
- **机械协同**：安装契约统一——底边插槽 + 顶边 2×M2.5 沉头柱（局部 (23,63)/(48,63)），B6 四角螺丝假设作废；
  mech_params 增加 mount_holes；参数化布局规划图 `pcb-floorplan.svg`（12 区块坐标表）。
- **3D 装配预览（真实几何）**：PCB+Pi+排母+ESP32+470µF+L1+USB-C+喇叭+按键板 vs scheme_a 真实 STEP
  布尔求交——11 项干涉全 0，iso/剖视 SVG 入 `mech/outputs/pcb-assembly/`。
- **PCB 工具链**：`pcb_readback.py`（.epcb2 解析读回，GUI 更新后即比对）、`formal_finalize.py`（真实导出+身份+ERC 摘要）、
  `formal_resync_attrs.py`（有界属性重同步，结论如实：需 GUI）。
- **最小 GUI 操作单**：4 步约 5 分钟（报告 16）——ERC+刷新 C_EN、更新 PCB、保存；自动布局失败则按 12 区块摆放。
- 门禁：component_selection 修复（B12 链接、B24→HOLD）；m5 重建（release_hash e188eae5…，UNAPPROVED）；
  139 测试 OK；站点 62 页。`eda_netlist_consistency` 维持诚实 FAIL（旧注册工程 150 vs 模型 202，待 GUI 更新后换正式候选）。
- 未采购/下单/通电/代签/合并 main；制造授权 HOLD。

## Christmas Buddy Phase 5 B6：完整电路设计与正式候选（2026-11-29 第六轮）

- **唯一权威源**：`eda/netlist.py` 成为唯一设计输入；C_BULK、分压值不再只存在于生成 JSON。连续两次生成哈希一致：62 器件 / 56 网络 / 200 引脚，ERC 脚本 0 error。
- **逐芯片 datasheet 复核**：TPS563201 补 C_BST 0.1µF、C_IN 10µF+0.1µF、C_OUT 22µF×2；MAX98357A 补 10µF+0.1µF、EP 接 GND；ESP32-S3 补 10µF+0.1µF、GPIO0 10k 上拉；U6/LED 链接口补去耦。
- **5V 主轨 P0 修正**：SS-12D00 实测额定仅 500mA，不能串 5V 主轨；改为只驱动 AO3401A P-MOS 栅极，新增 100k/10k/1µF 软启动与 10k 泄放；470µF 改 10V；PTC 改为 F1 4A、F2 1.5A、F3 1A，并按 50°C 降额（3.0A/1.17A/0.77A）。
- **麦克风替换**：INMP441 库存 0；按 datasheet 电气复核改用 ICS-43434（C5656610，1.65–3.63V，SD 需 100k 下拉，L/R 低=左），C_MIC 0.1µF；封装不同，不可直接互换。
- **J10/焊盘/映射**：J10 正式网络 5=GND、6=KEY_NC；旧 2P 描述不再显示；33 个空 footprint 清零（`lib_Footprint.get` 读真实封装名）；Pi 重复电源映射改为 P5V1→2/P5V2→4；新增同焊盘冲突拒绝与去重；安装脚/EP/NC 全部显式策略，物理网表 blocked 0/errors 0。
- **选型/BOM**：B20 组合阻容拆成真实 BOM 行；62 位号 60 ready + 2 DNP + 0 blocked；C 号/库存快照/封装/数据手册链接入 `stock-snapshot-20261129.json`。
- **正式 add 候选**：`CB-Formal-B6-20261129-073149`，62 器件、231 焊盘连线、52 NC、0 add 失败、0 pin-net 差异、0 意外网络；真实导出 `formal-netlist.enet` 与快照入仓。
- **真实 ERC**：0 error / 15 warning（12 组单引脚保留网络、2 组显式 NC 浮空、1 组属性匹配提示）；不宣称 ERC PASS，待 GUI 复核。
- **集中 GUI 操作单**：`reports/14-phase5-b6-gui.md`；首块 PCB 布局约束 `mech/pcb-layout-prep.json`。
- 仍 HOLD：制造授权、ERC 人工复核、PCB 更新/58×66 板框、热/浪涌/3A 低压实测、USB-C 3A 适配器/线、天线 Keepout/声学结构。未采购/下单/通电/代签/合并 main。

## Christmas Buddy Phase 5 B5：真实封装落地前置（2026-11-29 第五轮）

- **证伪 replace**：`sch_SourcePrimitiveComponent.replace` 空操作（U4 身份/封装不变，导出 Footprint 空）；旧 30 次替换回执标 INVALID，保留失败历史。
- **验证 add 路径**：库器件 `add(libraryUuid,name)` 真实持久化（U4=SOT-23-6、J10=6P CONN-SMD），关闭重开导出仍存在；带 net 短导线可赋网络。
- **J10 修正**：C9900095162/2P → C22448402/WAFER-PH2.0-6PWT-W1-P（8 脚=6 信号+2 安装，安装脚策略 pending datasheet）。
- **三层物理网表**：逻辑→映射合同（多焊盘/别名/成对/NC/EP）→物理；36/39 可映射、errors=0、阻塞 9 项明确；比较器能抓缺失/额外/缺失供电地/未定义策略/错焊盘。
- **U1 官方 40Pin**：pi40-map（BCM→物理针号）+ 2×20 排母 C19679440（40/40 verified）；Pi 模块归外购 B03。
- **模型修正**：新增 C_BULK（B21 470µF）；L1=4.7µH/3A C9900003590；R_FBH=33k/R_FBL=10k（3.30V）；模型 39 器件/152 引脚。
- **双路径**：模型重建 152/152 PASS；旧基线 150/152 → MODEL_AHEAD 明确记录，不回退模型。
- 工作台：product_evidence 改为读真实 trial/物理网表（不再信旧 PASS）；新增物理网表展示行。

## Christmas Buddy Phase 5 B4：统一产品工程 + 正式元件/焊盘 + PCB 前置（2026-11-29 第四轮）

- **唯一集成基座**：PR #45 `4591333`（内核/回执 2.0/测试隔离/租约全部保留）。PR #47 的基线是更早的 72ddd85，**未整分支合并**，只移植产品增量；PR #46 只取产物不取其 V1 工作台。8136 保留为历史隔离入口。
- **逐位号选型表 v2**（`eda/selection-table-v2.json`，生成器 `scripts/build_selection_table.py`）：38 位号全覆盖、BOM 缺口 0；B17 拆 2P/4P/6P，B20 按 5.1k/100k/10k/620k/1µF 拆行；同一 C 号不再跨不同值；云库存在 vs 真实库存分离（C990…/C116592 等互记 alternates）。状态：ready 18、ready_stock_unverified 7、blocked_stock 3（MAX98357A/INMP441/USB-C）、blocked_c 3（PTC）、blocked_value 3（电感/分压）、blocked_mapping 1（U1）、custom_jumper 3。
- **物理焊盘映射 v2**（`eda/pad-map-v2.json`，生成器 `scripts/build_pad_map.py`）：云库 symbol/footprint geometry 逐引脚编号对齐焊盘；30/38 verified（ESP32 41 pins/49 pads、USB-C 16/16），8 HOLD 均带原因。
- **正式库替换**（`scripts/formal_replace.py`）：在仓库外独立候选 `CB-Formal-Candidate`（快照恢复、租约保护）替换 30 个位号为真实库器件，关闭重开后再导出：**pin-net 差异 0**；候选快照与真实 .enet 入仓。
- **双路径可复现**：快照恢复→导出 150/150；从 netlist 重建→导出 150/150，回执绑定模型/快照 SHA256。
- **真实切片**：BambuStudio 02.08.02.61 命令行切片 C1/C2/C3，gcode/result/receipt 入仓（材料估计、测量指引沿用）。
- **语音 v0.3**：voice_loop/voice_tests/新 demo 音频入仓，25 项测试 OK；GPT 仍未接入，模拟回复不得称为真实对话。
- **决策候选失效**：设计候选门禁的回执绑定 release_hash；候选变化后旧回执自动失效（新增测试）。
- **单一产品证据检查器**（`scripts/check_product_evidence.py`）替代碎片检查：选型/焊盘/替换/双路径/切片/语音一致性 0 error。

仍阻塞：U1 接口建模选择（拆排母/保留模块）、L1 与 PTC 定值、U2/U5/J1 供应、ERC 与 PCB 板框需一次人工 GUI 操作、B21 470µF 缺位号。

## 工作台收口 + EDA 真实连接突破（2026-11-29 第三轮）

- **A1 独立复核**：`reports/10-pr45-review-audit.md` 逐条对码验证四项 Finding（不看 outdated 状态）；四项均 RESOLVED，制造批准 UI disabled + 服务端 403 保持。
- **A2 测试隔离**：负向/恢复测试改为 `dist/` 临时 CAD 副本（check_project.py 支持 `DIY_CAD_DIR`）；新增“生产工件哈希不变”验收；不再有任何测试直接写真实 dims/checks/receipt。
- **A3 EDA 资源租约**：`kernel/eda_lease.py`（realpath 身份、flock、token/scope/pid/心跳、死进程安全 reclaim 留痕）+ `workbench/eda_lease.py` CLI + `scripts/eda_connect.py` 写入入口强制 verify；7 条测试（含 8 并发单写者）。复用检索结论：primitives/agent-core 无现成资源租约，故为领域最小实现。
- **A4 授权语义**：允许下单（结构批准+验证+制造包）与允许通电分离；通电需 5 项前置（到货/版本一致/装配检查/通电前电气检查/限流方案）+ 本人授权，新增 4 个证据门禁；限流方案文档 `power/current-limit-plan.md`（计划，未执行）。
- **B EDA 突破**：发现真实导出通道 `sch_ManufactureData.getNetlistFile()` + `.text()`。独立探测工程 CB-Connectivity-Probe（真实库器件 0402 10K ×2 + 页面级导线 + GND/3V3 网络符号）关闭重开后导出仍为 `R1.1=GND / R1.2=R2.1=$1N1 / R2.2=3V3_MCU`；机制规则：网络符号必须锚定导线端点（直接锚引脚无效）。正式工程 38 器件 **150/150 引脚有网，与模型 0 差异**（上一轮“0 net”结论作废：用错了 `sch_Netlist`）。
- **C 选型**：真实云库核实从 14 行增至 **16 行**（新增 USB-C `C165948` TYPE-C-31-M-12、0402 电阻 `C325521`）；12 行诚实 HOLD（整机/五金/声学/耗材/参数待定）。
- **D PCB**：停止 API 探测；改为 GUI 步骤 + `eda_pcb_outline` 人工回执门禁（58×66 四角参数已给）。
- **F 体验**：首页新增“需要你执行”分步卡（ERC、打印测件、板框）与工程写入责任人（租约状态）。

## 工作台 V2 收口 + Christmas Buddy 选型/连接推进（2026-11-29 第二轮，PR #45 Review 修复）

四项 Codex Review Findings 全部修复：

- **#4729587868（批准资格错误）**：删除 `derive.py` 的第二套制造资格规则；新增 `kernel/adapters/m5.py` 以 importlib 加载 `m5_manifest.py` 本体，调用其真实的 scan/artifact_inventory/coverage/release_hash/approval_consistency/manifest_hash 函数，输出七态阶梯（存在→验证→冻结→批准→下单→通电→实测）。验证器不可用即整体 HOLD。
- **#4729587872（Lean 回执自我失效）**：回执模型重构（A4）——检查显式声明 inputs/outputs/external/toolchain；`verification.json` 是 lean 检查的**输出**，不参与新鲜度；`ReleaseCurrent.lean` 是**输入**，候选重建即失效；Manifest 通过 `m5_dynamic` 成为 M5 回执的真实输入，不再全局排除。
- **#4729587874（freeze 生成非法批准记录）**：`freeze.py` 重写——`ApprovalRecord.release` 必须是四元组 dict、`releaseHash` 由 M5 自己的 `release_hash()` 对冻结后候选计算（不允许产品名/null）；`--approve` 要求四元组完整、已在 frozen_registry、且存在绑定当前候选的人工制造授权回执；隔离全链测试 `test_freeze_flow.py`（冻结→确切候选→旧授权不升级→回执→build/check→Lean→Gate 关闭→生产文件零改动）。
- **#4729587875（Lean 新鲜度纪元错误）**：删除 `toordinal()` vs `st_mtime` 的错误比较；Lean 现势性由 `lean_proof` 回执（内容身份绑定）判定，不再使用 mtime。

其他 A 轨：回执校验 project/check 身份与 scope 声明（不得复用）；运行前后输入摘要不一致 → `INPUT_CHANGED` 不算 PASS；realpath 修复 /tmp 符号链接误判；conformance 增加**证据现势性**校验与 `scope_limitation` 声明（引用存在 ≠ 全代码被数学模型证明）；HTTP 制造批准入口禁用（`manufacturing_approval_disabled`），`workbench/ROLLBACK.md` 提供旧版回滚。

B 轨（Christmas Buddy）：

- **PR #44 并入**（merge，保留 source_commit 可达）：AI 语音回执/打印入口/EDA 工程登记进入工作台（DECLARED/RUNTIME 证据分层展示）。
- **元件选型（T-ELEC-1 完成）**：`scripts/component_select.py` 用嘉立创客户端云库 `lib_Device.search` 核实 **14 行**（MAX98357A C20745475、ESP32-S3-WROOM-1-N8R2 C2913204、TPS563201 C9900089303、INMP441 C5438445、SN74LVC1T45 C7843、2N7002 C727149、SMAJ5.0A C143135、SS-12D00 C50377146、TS-1187A C2885180、SH1.0-4P C22448318、PH2.0 C9900095162、470µF C3148160、SK6812 星形 C9900014122、40P 排母候选→HOLD），**13 行诚实 HOLD**（整机/五金/声学/耗材/待定参数；不编造编号）；库存与价格未核，禁止据此下单。
- **连接机制验证（B3）**：解析 P1.esch2 的 81 个嵌套文档，证明「150 导线」全在符号内部、页面级 0 连接——0 网表根因落定；`addNetFlag` 真实写入 GND@J1.GND、3V3_MCU@J9.1（落盘 ticket 5345/5348，器件数 38→40）；但 4.1.105 的 SourceNetlist/SourceDrc/SourceNet 全部 UNSUPPORTED，机读网表导出仍需 GUI「更新网表」（不得用 setNetlist 冒充导出）。
- **并行写入事故（B1 红线）**：检测到另一会话在同一工程交错写入（ticket 5295–5302/5342）；本会话立即停写并建立 `writer_lock` 协议（写前登记持锁者）。
- **PCB 板框（B4 阻断）**：反推出 `pcb_PrimitiveLine.create(layer,net,x1,y1,x2,y2,width,lock)` 参数序，但参数合法时编辑器内部抛 `undefined.primitiveId`；命令组内外、全变体探测均零污染（getAll 复核 + rollback）。58×66 参数已备好，等 API 修复或人工 GUI 画线。

验证：130+2 项单测（新增 A4 失效传播 7 例 + 隔离批准全链）；m5 check PASS（release_hash=c0882287…，UNAPPROVED）；对抗矩阵 61/61；真实浏览器四页回归（制造批准按钮禁用 + API 403）。

## 硬件工作台 V2 + Christmas Buddy 真实采用（2026-11-29）

- **单一权威来源**：新增 `workbench/kernel`（sources / receipts / derive / dag / verify / gates / envprobe / ops / conformance）。`web/workbench.json` 降级为可重建派生视图，`test_consistency` 逐字段重建比对，手工编辑即失败；`catalog.json` 只剩身份/文案/文档白名单，状态字段回归测试禁止。
- **删除手写数字**：任务书不再写“Lean 23 定理”，改为由 `proof/verification.json` 回执给出（当前 52）；`workbench-register.json` 从 19 条命令副本缩为指向 `kernel/checks.py` 的登记，不再保存“39 案”等手写计数。
- **任务 DAG**：`gen_eng_tasks.py` 从串行 14 阶段升级为 21 任务 / 8 通道 DAG；电子、机械、软件、视觉、模型在需求冻结后并行，门禁任务强制人工；状态只由回执/工件推导（当前前沿 5 项可并行）。
- **门禁与回执**：决策收件箱 + 结构化回执（仓库外），绑定候选 `release_hash`；普通选择永不构成制造授权，制造授权需双确认且候选不完整时保持开启；首次通电必须已过制造门禁。
- **验证中心**：`proof/traceability.json` 15 条七层追溯（Spec→Model→Proof→Impl→Artifact→Runtime→Human），`conformance.py --negative` 六类注入必须被抓住；模拟证据不得记成实物。
- **环境合同**：`workbench/env-contract.json` + 实时探针；实测 `python3` 已漂移到 3.15（无 cadquery），全链固定 3.14；Lean 4.19.0 / Lake 5.0.0 / 嘉立创 EDA 4.1.105 / FreeCAD 1.1.4 / Blender 5.2.0。
- **真实 EDA（只读）**：`scripts/eda_probe.py` 打开本地 `ChristmasBuddy-V1.eprj3`，实测 **38 器件 / 150 导线 / 导出网表 0 网**；`eda_schematic` 检查如实 FAIL（器件未连接），证据含工程文件哈希与网表摘要。板框写入尝试因 API 参数语义未知失败，工程未被修改（`getAll()` 复核）。
- **软件原型**：`firmware/state_machine.py` 与 Lean `step` 逐分支镜像；`smoke.py` 解析 Lean 规则并穷举 84 个转移比对（23 项全 PASS），覆盖晚安优先、静音、音频互斥、离线端到端与“云端未配置必须失败”。
- **CAD 确定性修复**：OCCT 导出的 STEP `FILE_NAME` 时间戳导致每次重建产生“新工件”；`build_mech.py` 归一化时间戳，连续两次构建目录哈希完全一致（`9d7d072e…`），Manifest 不再无意义漂移。
- **工件漂移实证**：`mech_params.json` 与生成器 `params.py` 不一致（USB 插头包络 10×4.6 vs 13.4×7.4、喇叭栅格 polar 布局），重跑模型后 CAD 输出真实变化——M5 check 捕获并重建候选（release_hash `086d4775…`，UNAPPROVED）。
- **Space Buddy 第二采用**：工作台复用同一内核展示四元组、CAD 证据状态与制造缺件；`check_project.py` 仍为该项目唯一校验器，证明共性可复用、差异留在领域适配器。
- 8135 服务（LaunchAgent）已指向集成工作树；旧 plist 备份为 `.bak-v1-20261129`。桌面/手机布局与四个页面已用真实浏览器验收。

## 亲子教学随身记录器合并前收尾 v4.1（2026-11-19）

- GO 3S 最近对焦 0.5m 来源升级为官方硬件规格表（onlinemanual.insta360.com/go3s/en-us/specs/hardware 直列 Minimum Focusing Distance 0.5m，查看 2026-11-19），替代此前第三方转述证据链。
- 微距镜口径限定：官方 GO 3S Micro Lens 为约 7cm 微距用途附件，不作为 30–50cm 书本拍摄的通用方案。
- A05 试录验收按发起人确认重构为四项：宝宝表情/绘本内容/手部操作/双方声音；双方面部完整暂不作必须条件——先验证单一机位是否满足教学回顾需求。
- 回复 PR #26 两条旧审查意见（FOV 全配置限定、不可探测分段门禁——均已被 v2/v2.1 提交修复）并标记 resolved。

## 亲子教学随身记录器成本优化 v4（2026-11-18）

- 微雪 IMX219-170（¥119–135）被官方 Wiki 兼容性否决：原文「IMX219 系列摄像头由于树莓派主板加密问题，不能用在树莓派主板上，只能在计算模块上配合载板使用」——低价缺兼容不算可下单价格；170° 未采用，取景模拟维持 175° 档。
- Luckfox Pico Mini A（RV1103，约 ¥55–94）五维替代评估不成立：驱动（IMX219 非官方支持传感器，需移植驱动+DTS，社区 issue 显示检测到但采集失败）/1080p30（64MB 板官方 RKMPI 警告内存受限）/音频（需 Buildroot 定制）/存储（TF ✓）/开发工作量（无 rpicam/ALSA 生态）——"芯片支持编码"≠可替代；保留为「后续：低功耗主控与 PCB」阶段候选（RV1106 256MB 档更合适）。
- 渠道价核实（搜索口径 2026-11-18）：Zero 2 W 国内单板 ¥250–305（超 ¥240 目标，现货销量低认准原装）；Arducam IMX219 175° B0392 约 ¥315。预算实测口径：阶段 1 IMX219 口径 ¥600–690（超 ¥350–450 目标）、OV5647 鱼眼降档口径 ¥315–435（达标）；完整 V1 ¥640–785 / ¥355–530（目标 ¥500–650）。超支与降档决策交发起人。
- 音频收口：普通 USB 声卡（ALSA snd-usb-audio）+ 有线领夹麦 + micro-USB OTG 适配器（数据口占用后供电走 PWR 口）——不采购 ReSpeaker HAT。供电收口：台架用现有 5V 电源、佩戴复用普通充电宝放口袋（建议 3A 余量）——不采购 PiSugar 3 Air、不自制电池管理板。存储收口：64GB A1/V10 可靠品牌、不强制高耐久、沿用 8Mbps 口径。不采购 RTC/IMX477/200°/220° 镜头、不新增工具，外壳复用 P1S+PETG。
- BOM 重构为三阶段（阶段 1 台架验证 / 阶段 2 音频与完整录像 / 阶段 3 电源与佩戴外壳），全部 HOLD 不自动下单；新增任务 A11（成本优化与替代主控评估，observed）；历史可行性验证证据全部保留。

## 亲子教学随身记录器 V1 自制硬件方案（2026-11-18）

- 发起人确认：自制电子路线（丙升级为正式 V1），不购买 GO 3S/GO Ultra 作核心设备（甲路线关闭、核实信息保留为历史），V1 模块拼装（自行接线/写软件/3D 打印外壳），优先画质/体积/续航平衡，不直接设计复杂 PCB，与口喷神器保持独立。
- 主控 Raspberry Pi Zero 2 W（官方定价 $15）：VideoCore IV 线保留硬件 H.264 编码器（官方文档+官方论坛核实；Pi 5 已移除），rpicam-vid/Picamera2 走硬件编码；软件 libav 仅回退（720p30 档）。1080p30 实际帧率/稳定性列为 A08 目标设备实测。
- 鱼眼模组候选 Arducam IMX219（175°≈$28–40、200°≈$50、220°≈$59.99，价格区间经搜索核实）；官方 Camera Module 3 Wide（120°非鱼眼）列为画质备选。供电预算 1.5–3W（社区实测参考），5000mAh≈3.5h/10000mAh≈7h 续航估算（假设：可用容量 70%、升压效率 85%）；存储按 8Mbps 实测口径 64GB≥1 小时；收音推荐 USB 声卡+领夹麦（免焊），I2S MEMS 为小型化备选；CSI 22pin→15pin 专用排线为采购门禁确认项。
- 新增任务：A07 架构与选型核实（observed）、A08 设备编码实测（blocked）、A09 外壳参数化设计（planned）、A10 拼装+首次通电+场景试录（blocked）；implementation 路由更新为已决策；BOM 换为 V1 模组清单（7 项全 HOLD，GO 3S 行移除）。
- 取景模拟增加 175° 选型档（576 组，13 项自检全 PASS）：175° 对角填充有效视场 152.5°/85.8°；S2 孩子面部 62px 恰过阈值；S1 并排结论与 180° 一致（需转身）。待发起人确认 4 个决策点（鱼眼档位/续航档/收音方案/RTC）后解锁采购。

## 亲子教学随身记录器定向修复 v2.1（2026-11-18）

- 码率单位修复：`segment_continuity_test.py` 的 `VIDEO_KBPS="4000"/AUDIO_KBPS="128"` 被 FFmpeg 按 bit/s 解析（=4kbps/128bit/s），改为显式 `4M`/`128k` 并重跑分段/容量测试；历史 1.4 Mbps 结果作废，删除「内容简单导致降码率」解释。
- 取景模拟可重复性：`evaluate()` 不再改写全局 SCENARIOS（历史版本就地改写 parent_face 导致执行顺序依赖）；手臂胶囊遮挡改精确线段距离（Ericson 5.1.9）并与密集采样对账一致、补半径 0.044/0.045/0.046m 边界专项测试；新增顺序无关/身高敏感/场景不可变回归；自检扩为 13 项布尔验证全 PASS；384 组结果与代表性图重生成（个别边界用例遮挡判定随精确算法修正，处于胶囊半径边界、须试录确认）。
- 录制验收门禁：无法探测/无法解码/缺失的分段一律判失败（不得因缺 duration 被静默过滤）；不足 1 秒的正常尾段单独豁免记录（waived_short_segments）；新增截断损坏负向测试（损坏分段被判失败 ✓）。三态收尾与 30 分钟运行按新门禁重跑，结论不变（已完成分段均无损）。
- 结论口径修正：GO 3S 最近对焦 ≈0.5m（官方规格，产品页未直接列出、经第三方复核与用户提供的规格确认）入来源与结论，明确本轮 180° 等距鱼眼模拟不适用于 GO 3S 选型（其 FOV/裁切/投影未核实），保持 HOLD 不建议购买；「并排读书需转身 45°」限定基线实验配置（就座 1.10m/下倾 20°/180° 对角填充/本轮几何），150°+站立+转身「可见但有垂放手臂遮挡风险（120px）」如实保留；「31ms 漂移」改为「音视频轨道时长差 ≤0.031s」并注明未做带时间标记的实际同步验证；自检数量统一为 13 项布尔验证。

## 亲子教学随身记录器可行性验证 v2（2026-11-18）

- 取景模拟 v2：显式模型口径（离轴角 atan2、等距投影、半球/像圆域分别判定）+ 16:9 画幅裁切（fit_height/fit_diagonal 两口径分别算有效视场——标称 180° 在对角填充下有效垂直仅 ≈88°）+ 自遮挡双姿态（抬起/垂放手臂，occluded 与 arm_risk 分级）+ 姿态网格 384 组 + S1 转身 45° 变体 + 6 例自检全 PASS。新结论：并排场景需转身 ≈45° 才能拍到孩子面部；单一挂脖机位拍不到家长面部（θ≈115°+，后半球）→「双方面部」需求待用户取舍。
- 录制链路补齐：45s 实时输入三态收尾（自然 3/3 完整、SIGINT 保住写入中分段 10.5s、SIGKILL 丢失该段，只操作本脚本 PID）；40s 不限速分段衔接（4×10s 每段 300 帧对账、A/V 漂移 ≤0.031s、concat 1200 帧零错误、时间戳归零不误判丢失）；30 分钟容量估算（主依据既有真实运行 8.14 Mbps ≈ 1.83 GB，±50% 起步）。全部标注「替代实测：桌面软件链路，合成输入」。
- 路线比较补充：收音距离估算（孩子比家长低 10.5–14.5 dB，反距离律）、近讲削波（按 MEMS 过载点推算不易发生，设备规格待核实）、衣物摩擦声风险、GO 3S FOV 度数与最小对焦距离未标注（试录核实项）；推荐改为条件式（先乙后甲，含 GO 3S 虚焦→换近焦设备/丙的变更条件）。
- BOM 收敛为推荐路线（乙试录支架 + 甲设备候选 + 整机占位，全 HOLD）；路线丙移入方案说明分别核算。
- A02–A04 任务描述与证据更新，A05 试录清单扩为取景/晃动朝向/收音三组核对项；四类证据口径（资料核实/模拟预测/替代实测/目标实测）写入项目页，目标实测列为待验证。

## 亲子教学随身记录器可行性验证（2026-11-18）

- 取景模拟：等距鱼眼投影模型（OpenCV fisheye 同族），3 个候选场景 × 36 组配置（佩戴高度×下倾×FOV），全标注「模拟预测」；结论：FOV 150° 丢并排场景孩子，1080p/180° 下儿童面部 25–31 px 待取舍。脚本与结果落盘 `source-data/parent-child-recorder/`。
- 录制链路软件验证（电脑环境，合成信号 + VideoToolbox 硬件编码）：30 分钟正常停止 30/30 分段可完整回放（8.14 Mbps ≈ 1.83 GB/30 分钟，CPU 6.6%）；kill -9 崩溃对比：已完成分段两容器均无损，MPEG-TS 额外保住崩溃中分段约 30 秒。崩溃≠断电，设备行为待目标设备实测。
- 实现路线比较（官方来源，查看 2026-11-18）：甲 成品微型相机+官方挂脖配件（GO 3S：39.1g、单机 38 分钟）、乙 手机+挂脖支架（试录用）、丙 鱼眼模组+RV1106+外壳（下阶段）。推荐先乙后甲，丙不阻塞。
- 项目状态 `planning → preparing`（projects.json 与 workflow.json 同步）；BOM 增至 4 条候选占位全 HOLD；A05 分钟级试录（成年人代录）与 A06 设备实测待用户/设备就绪。未采购、未焊接、未烧录、未实机制作。
- 站点修复：`.doc-content img{max-width:100%}` 一条 CSS 规则，修复全站图文页在手机宽度下的横向溢出（g0-review 等既有页同样受益）。

## 亲子教学随身记录器需求登记（2026-11-18）

- 新增独立项目 `parent-child-recorder`：小型可佩戴鱼眼相机，考虑挂脖，尽可能完整记录亲子教学互动。
- 登记到项目目录与 README，项目状态及工作流公开状态均为 `planning`；与“口喷神器”分别设计、制作，实施顺序待定。
- 补齐设计准备页、单一工作流源及生成的人类/Agent 视图；后续设计任务均为 `planned`。
- BOM 仅保留一条整机需求占位并标 `HOLD`，具体型号、预算及实拍效果待验证；没有新增制作视频计划。

## Learn 海景共同视觉接入（2026-11-13）

- 视觉规范 v0.4：以 Learn 海景、青雾遮罩和纸面风格为共同基准，固定消费 mayf3-visual-system 0.1.0，附清单、锁文件与 skill；不再在本站维护第二份跨站主题。
- 页面继续由原有静态生成器生成，保留相对路径与离线浏览；项目内容、DIY 验收状态、搜索和进度逻辑未改。
- 本条记录本地源码接入，未执行 GitHub Pages 或阿里云发布。

## site-analytics 架构记录（2026-11-12）

- 采纳三站统计架构：一份公共模块（`site-analytics`，Learn Agent 维护）+ 各站薄接入；公共模块职责白名单（生产门禁/退出统计/事件白名单/统一隐私处理/安全上报），不重做访客标识、路由采集、传输队列、看板；同源产出 ESM+浏览器脚本按固定版本发布并附协议/提交/哈希/测试/兼容版本。
- 盘点结果：Maker Lab 仓库与 diy-lab.mayf3.com 线上均为零统计，无可复用实现；接入属第二波（Map+Learn 先验证），接入规格与隐私红线（进度勾选/搜索词永不上传）已写入 `content/guide/site-analytics.md`；AGENTS.md 新增第 11 条禁止私自添加统计脚本。

## 收尾两项（2026-11-12）
## 复审整改 P1/P2（2026-11-12）

- P1-1 采购事实对齐：帐篷实际状态为「SKU 已冻结（天猫 165cm 实木杆款 ¥210）、未下单、到货验收未开始，实际支出 ¥0」；三处公开页面（projects.json / 项目首页 / 采购合并清单）统一该口径；HelloKitty ¥299.52 全部标注已作废；到货验收清单加状态横幅（全部条目未执行）；区分实际支出/预计剩余/预算上限。
- P1-2 DOAVR 权威源：新增 `source-data/christmas-magic-tent/workflow.json`（9 关任务，observed 关卡均带 evidence_ref + observed_on；含 planning→building→preparing 的完整状态史，含 2026-11-12 错误登记与撤销记录）；hachimodock/robot-lab 工作流补 `public_status`；`check.py` 新增门禁：workflow 存在时 public_status 必须与 projects.json 一致，building/verified 需要 status_history 带 evidence_ref。
- P1-3 首页 CTA 改为「查看圣诞帐篷制作进展」；回归测试锁定该文案，具备可跟做教程前不得使用「跟做」类承诺。
- P2-2 设计文档区分规范版本（v0.3）与各站实现版本；P2-3 页脚区分「始建 2026-11-06」与「最近更新（构建日）」；P2-4 新增 `tests/test_project_state.py` 跨页面事实一致性回归（结构化字段断言，34 tests 全绿）。
- 负向自测：projects.json 强设 building 时 check.py 报 public_status 不一致（已验证拦截并还原）。

## 评审改进四项（2026-11-12）
## 评审改进四项（2026-11-12）

- 首页主视觉由 CSS 卡通设备插画改为真实作品图：圣诞帐篷 G0 参数化模型渲染 + Wokwi 点灯电路运行截图，双卡错落排布并带「数字模拟 / 模拟运行」证据标签，呼应站点证据分级理念。
- 首页主行动入口从 HachimoDock（准备中、未验证）改指进行中的圣诞魔法帐篷；帐篷项目状态按已提交证据（G0/G1/G2 模拟通过 + 帐篷购入到货）由 planning 更新为 building。
- 页脚新增 Mayf3 三站家族导航（Learning Lab · 学习 / Podcast Map · 探索 / Maker Lab · 创造）；设计文档同步 v0.3 实施状态与现状表，消除「实现未开始」的过期表述。
- 线上 diy-lab.mayf3.com 经 deploy-aliyun.sh 发布并截图验证（本仓为手动镜像，push 后需跑脚本）。

## 设计体系 v0.3（2026-11-12）
## 设计体系 v0.3（2026-11-12）

- 补齐三站家族背景：引入与 learn/map 同源的海景插画 `assets/seaside.jpg`（约 197KB），按两站同款技法实现——半透明雾罩渐变叠加照片、`background-attachment: fixed`（移动端回退 scroll）、照片自页底透出，正文区雾罩 ≥60% 保证可读性。
- 设计文档空气感规则升级 v0.3 并记录变更原因（v0.2 仅渐变缺照片纹理，与 learn/map 并排仍不像一族）。
- 桌面/移动/长表格正文页截图验收通过；BOM 表格区可读性专项检查通过。

## 设计体系 v0.2（2026-11-12）
## 设计体系 v0.2（2026-11-12）

- 对照 learn/map 两站线上 CSS 实测值校准令牌并升级设计文档 v0.2（文档先行）：主色由墨绿 #326F67 改为海蓝青 #1E7898（map --green），正文墨色改深海墨蓝 #162E3B（map --ink），底色改暖纸白 #F9F7F1（map --bg），陶土橙微调 #AD6349（map --accent），宋体字族与 map 完全一致。
- 新增"空气感"规则：页面背景顶部青雾→暖纸白渐变（map --soft / learn --mist），顶栏与侧栏改为透明融入背景，hero 底晕改海雾色；消除"SaaS 后台"白盒框架感。
- 全站残留旧绿色清零；桌面/移动截图逐屏验收通过；发布走 deploy-aliyun.sh（origin/main 干净 worktree 构建 + 原子换名）。

## 设计体系 v0.1 落地（2026-11-12）
## 设计体系 v0.1 落地（2026-11-12）

- 采纳 Mayf3 Design System 基线（见 `content/guide/design-system.md`），完成 Maker Lab 第一步视觉改造：全部标题换思源宋体/宋体风格，色板统一为纸白 #F7F8F3 / 暖白 #FCFBF6 / 深墨绿 #253935 / 海松绿 #326F67 / 陶土橙 #AD6A4B。
- 卡片圆角 12–16px 收敛为 4px，移除卡片阴影与悬停浮起（改为边框色变化），阅读栏收敛至 720px，正文 16px/1.8；新增全局键盘焦点样式。
- 设备插画保留但降噪（青雾底、松绿屏、陶土按钮）；代码块/表格/状态徽标/搜索弹层同步换色。所有选择器与业务功能不变。
- 桌面/移动/正文页截图逐屏对比验收通过；三站统一推进顺序见设计文档 §四。

## 视频工坊 v1（2026-11-07）

- 检索比较 Remotion、Motion Canvas、Blender Exploded Assembly Studio、OBS、Screenity、demo-machine、Auto-Editor、faster-whisper 的角色与许可。
- 发布一条圣诞互动帐篷 G0 的 53.54 秒数字模拟教学样片（真实已有 Blender G0 渲染图、8 镜头、字幕与证据清单），视频与字幕放 GitHub Release，非实物制作录像。
- 视频生产使用结构化 storyboard.json + 可选 Pillow/FFmpeg 生成器；加强网站 html5 播放、封面与关联图文链接，增加视频数据校验/回归测试。
- 不修改现有项目采购/验收结论；不新增静态站点的部署依赖。



## v0.3.0（Agent-first 双版本与 DIY 原语提案）— 2026-11-07

- 对公共新手教程取消“已有 Bambu P1S / Apple silicon Mac”的默认前提，增加自有打印、借用、代打印以及电脑平台与焊接资源分流。
- 将 GitHub、立创 EDA、BOM、CAD、官方发布资料的获取与核实明确委托有相应权限的 Agent；真实焊接、付款、通电、测量和实物验收仍需人或服务商完成。
- 提出 DOAVR 五原语（D/O/A/V/R），以 `source-data/hachimodock/workflow.json` 为单一流程事实源，自动生成 `human-track.md` 与 `agent-track.md` 两种阅读视图。
- 新项目脚本自动创建原语模板与双视图；内容检查拒绝视图漂移和无证据的 observed 状态，增加回归测试（含新项目从零构建）。
- 保留 HachimoDock 原有 13 关深入教程、BOM 与历史证据边界；不把未采购/未实物测试的项目标为完成。

关联 [Issue #4](https://github.com/mayf3/diy-lab/issues/4)。


## v0.2.1 — 2026-11-06

- 本机常驻预览服务：`build.py` 在检测到镜像目录 `~/Library/Application Support/MakerLabSite/` 时自动同步 `dist/`；LaunchAgent（`com.mayf3.makerlab.site`）在 `http://127.0.0.1:8123/` 提供只绑定 127.0.0.1 的站点服务。镜像目录置于 TCC 非保护区，规避 launchd 进程无 `~/Documents` 访问权限的问题；README 增加说明。

## v0.2.0 — 2026-11-06

- 圣诞互动帐篷 G0 数字模拟完成：Blender 参数化脚本（`--variant A/B` 一键重建）+ 18 项几何检查 0 FAIL；门洞×屋顶净空 A 10.0cm / B 20.9cm；站立净空条带（30/43.6cm）与 3.0×3.5m 小区域动线压力测试（门扇与帐篷角仅 5cm）列为采购前复核项。
- 新增 G0 评审教程页（目标/验收/排错 + 可勾选关卡）、17 张渲染图（每张 ≤3MiB 门禁内）、两个 .blend 工程、尺寸 CSV 与检查 JSON（`source-data/christmas-magic-tent/g0/`、`public/media/christmas-magic-tent/g0/`）。
- 项目页勾选前两关并标注"数字模拟证据，非实物验证"；结论边界：几何检查通过 ≠ 实物安全验证，仍不采购，下一步回填真实商品尺寸与真实房间数据重跑。

## v0.1.2 — 2026-11-06

- 新增 `source-data/hachimodock/blockers.csv`：把四个必留疑点（silicon 版次、屏幕 FFC、PCB 网表、机械轴封装）结构化为 `open → asked → closed` 登记行；`check.py` 强制 `closed` 必须附证据来源与核验日期，未全关不得标记项目为 `verified`。
- 新增 `source-data/hachimodock/sources.csv`：权威来源登记（精确网址、版本标识、查看日期）；`check.py` 在超过 90 天未复核时输出非失败警告。
- `build.py` 把两个新登记表随 BOM 一起复制到 `/downloads/`；采购执行单与第 2 关挂链说明。

## v0.1.0 — 2026-11-06

- 建立 Maker Lab 中文静态教程站：适配桌面/手机、离线预览、搜索、可勾选进度和项目目录。
- 加入 HachimoDock 从资料核实到出片复盘的 13 关教程、BOM CSV、付款前门禁、真实状态标注。
- 为两项已完成的万圣节 DIY 建立待整理档案；为圣诞互动帐篷建立规划档案。
- 加入视频工坊，支持 B 站成片链接及点击后加载播放器，不假设未拍素材已存在。
- 加入 `new_project.py`、断链/BOM/质量验证脚本、GitHub Actions Pages 部署。
- 当前所有 HachimoDock 结构件/电路板/屏幕兼容和实机验收尚未由用户执行；不可当作实体测试通过。

## v0.1.1 — 2026-11-06

- 创建 `mayf3/diy-lab` 仓库并完成 GitHub Pages 首次部署、访问检查；设置 HachimoDock 采购门禁和结构模拟 GitHub Issues。
- 万圣节两项已完成项目补入确定的历史设计参数；继续区分数字模型计划、实际完成和待补的照片/花费。
- 圣诞互动帐篷补入具体尺寸、四层目标与不采购先模拟任务。
- 补充 HachimoDock 采购执行单，优先核对 ESP32-P4 silicon 版次、DSI 排线、机械轴与 PCB。

## Remotion DIY 视频底座（2026-11-07）

- 安装 Remotion 4.0.541 的隔离作者端工程，复用原有圣诞帐篷 G0 分镜并增加 HachimoDock 采购前示意分镜。
- 提供动态 React SVG 零件关系、转场/字幕卡、Studio 预览与完整 MP4 渲染流程；所有镜头绑定 Action + Evidence。
- 新增 props/图片复制脚本与有来源的 SRT/manifest 导出，测试 source data 防越界与数字/示意/实物的证据区别。
- Remotion 按自己的授权条款使用，不随网页向读者加载；视频成片链接与实物验收状态分开管理。
