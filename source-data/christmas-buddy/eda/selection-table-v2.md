# Christmas Buddy 逐位号选型表 v2（生成文件，勿手改）

生成于 2026-11-29；位号 39；状态统计：{"blocked_stock": 4, "custom_jumper": 3, "ready": 19, "blocked_value": 3, "blocked_c": 3, "ready_stock_unverified": 7}

| 位号 | 型号 | 类别 | C 号 | 库存 | 封装 | 焊盘映射 | 状态 | 阻塞 |
|---|---|---|---|---|---|---|---|---|
| U1 | 2×20P 2.54 排母（Pi 载板接口） | onboard_tht | C19679440 | — | — | verified | blocked_stock | #47 SMT 库存=0：2×20P 排母：检索项库存 0 → HOLD |
| U2 | MAX98357AETE | onboard_smt | C20745475 | — | TQFN-16_L3.0-W3.0-P0.50-BL-E | verified | blocked_stock | #47 SMT 库存=0：MAX98357AETE：检索到同型号但库存 0/无 C 链接 → HOLD（需替代来源或改版 |
| U7 | GAIN 脚接地带 | custom_jumper | — | — | — | HOLD | custom_jumper | 自绘桥接/接地带：由 PCB 焊盘与走线实现，不采购 |
| U5 | INMP441 | onboard_smt | C5438445 | — | MIC-SMD_INMP441 | verified | blocked_stock | #47 SMT 库存=0：INMP441：库存 0 → HOLD（考虑 ICS-43434 替代评估） |
| U3 | ESP32-S3-WROOM-1-N8R2 | onboard_smt | C2913204 | 8282 | WIRELM-SMD_ESP32-S3-WROOM-1 | verified | ready | — |
| U6 | SN74LVC1T45DBVR | onboard_smt | C7843 | 248643 | SOT-23-6_L2.9-W1.6-P0.95-LS2 | verified | ready | — |
| U4 | TPS563201DDCR | onboard_smt | C116592 | 116970 | SOT-23-6_L2.9-W1.6-P0.95-LS2 | verified | ready | — |
| L1 | 4.7µH/3A 一体成型（7.3×7.3mm） | onboard_smt | C9900003590 | — | — | HOLD | blocked_value | 电感值/饱和电流待 datasheet 公式核定 |
| F1 | PTC 3A hold | onboard_smt | — | — | — | HOLD | blocked_c | 无已验证 C 号（不得编造） |
| F2 | PTC 1.6A hold | onboard_smt | — | — | — | HOLD | blocked_c | 无已验证 C 号（不得编造） |
| F3 | PTC 0.75A hold | onboard_smt | — | — | — | HOLD | blocked_c | 无已验证 C 号（不得编造） |
| D1 | SMAJ5.0A | onboard_smt | C10758 | 10844 | SMA_L4.4-W2.6-LS5.0-RD | verified | ready | — |
| SW5 | SS-12D00-G3 | onboard_tht | C22355741 | 21345 | SW-TH_SS12D00G2 | verified | ready | — |
| R_MODE | 620kΩ ±1% 0402 | onboard_smt | C137952 | 206650 | R0402 | verified | ready | — |
| R_G | 100kΩ 0402 | onboard_smt | C25741 | 10787559 | R0402 | verified | ready | — |
| Q1 | 2N7002 | onboard_smt | C8545 | 5598173 | SOT-23-3_L2.9-W1.3-P1.90-LS2 | verified | ready | — |
| R_EN | 10kΩ 0402 | onboard_smt | C25744 | 30734561 | R0402 | verified | ready | — |
| C_EN | 1µF 0402 | onboard_smt | C14445 | 7758854 | R0402 | verified | ready | — |
| R_EN2 | 100kΩ 0402 | onboard_smt | C25741 | 10787559 | R0402 | verified | ready | — |
| R_CC1 | 5.1kΩ 0402 | onboard_smt | C25905 | 5130239 | R0402 | verified | ready | — |
| R_CC2 | 5.1kΩ 0402 | onboard_smt | C25905 | 5130239 | R0402 | verified | ready | — |
| J1 | USB-C 16P 卧贴 | onboard_smd_conn | C165948 | — | USB-C_SMD-TYPE-C-31-M-12_1 | verified | blocked_stock | #47 SMT 库存=0：USB-C 16P 母座：检索项库存 0 → HOLD（选型轮锁定） |
| R_FBH | TPS563201 反馈分压上臂（值待计算） | onboard_smt | C325521 | — | R0402 | verified | blocked_value | 反馈分压值待计算，封装可先占位 |
| R_FBL | TPS563201 反馈分压下臂（值待计算） | onboard_smt | C325521 | — | R0402 | verified | blocked_value | 反馈分压值待计算，封装可先占位 |
| S1 | 焊桥 方案A | custom_jumper | — | — | — | HOLD | custom_jumper | 自绘桥接/接地带：由 PCB 焊盘与走线实现，不采购 |
| S2 | 焊桥 方案B | custom_jumper | — | — | — | HOLD | custom_jumper | 自绘桥接/接地带：由 PCB 焊盘与走线实现，不采购 |
| SW1 | TS-1187A-B-E-B | onboard_smt | C2885180 | — | SW-SMD_TS-1187A-B-E-B | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| SW2 | TS-1187A-B-E-B | onboard_smt | C2885180 | — | SW-SMD_TS-1187A-B-E-B | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| SW3 | TS-1187A-B-E-B | onboard_smt | C2885180 | — | SW-SMD_TS-1187A-B-E-B | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| SW4 | TS-1187A-B-E-B | onboard_smt | C2885180 | — | SW-SMD_TS-1187A-B-E-B | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| SW6 | TS-1187A-B-E-B | onboard_smt | C2885180 | — | SW-SMD_TS-1187A-B-E-B | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| J4 | PH2.0-2P 卧贴 | onboard_smd_conn | C3029431 | 20718 | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready | — |
| J5 | PH2.0-4P 卧贴 | onboard_smd_conn | C722763 | 58000 | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready | — |
| J6 | PH2.0-4P 卧贴 | onboard_smd_conn | C722763 | 58000 | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready | — |
| J7 | PH2.0-4P 卧贴 | onboard_smd_conn | C722763 | 58000 | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready | — |
| J8 | PH2.0-4P 卧贴（V1 不装配） | onboard_smd_conn_dnp | C722763 | 58000 | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready | — |
| J9 | SH1.0-4P 卧贴 | onboard_smd_conn | C22448318 | — | CONN-SMD_4P-P1.00_WAFER-SH1. | verified | ready_stock_unverified | C 号来自云库；真实库存/价格未核 |
| J10 | WAFER-PH2.0-6PWT-W1-P（6P 卧贴） | onboard_smd_conn | C22448402 | — | CONN-TH_2P-P2.00_BOSSIE_BX-P | verified | ready_stock_unverified | 位号级覆盖 C 号；真实库存/价格未核 |
| C_BULK | 470µF/6.3V 固态或铝电解 | onboard_smt | C970704 | 2546 | CAP-TH_BD6.3-P2.50-D1.0-FD | verified | ready | — |

## BOM 项无对应位号/分类

