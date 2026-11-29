# 元件与封装选型表（由 selection-matrix 派生）

| 位号 | 最终型号 | 类别 | C 编号 | 状态 | 封装 | 装配 | 焊盘映射 |
|---|---|---|---|---|---|---|---|
| U1 | Raspberry Pi Zero 2 W (512MB) | 模块（无单一贴片 C | — | HOLD | 65×30mm module · 2 | module+2×20 排母(T | HOLD |
| U2 | MAX98357AETE+T | 板载芯片 | C910544 | VERIFIED | TQFN-16 3×3 | SMT | HOLD |
| U3 | ESP32-S3-WROOM-1-N8R2 | 模块（无单一贴片 C | C2913204 | VERIFIED | 18×25.5×3.1 module | SMT (module) | HOLD |
| U4 | TPS563201DDCR | 板载芯片 | C116592 | VERIFIED | SOT-23-6 (DDC) | SMT | verified |
| U5 | INMP441（HOLD；替代候选 ICS-43434 C56566 | 板载芯片 | — | HOLD | LGA-9（底端口） | SMT | HOLD |
| U6 | SN74LVC1T45DBVR | 板载芯片 | C7843 | VERIFIED | SOT-23-6 (DBV) | SMT | verified |
| U7 | 0Ω 0402 (GAIN strap) | 无源/连接器/结构件 | C17168 | VERIFIED | 0402 | SMT | verified |
| L1 | 4.7µH/2A 一体成型（候选 C17460656 库存 15，值 | 无源/连接器/结构件 | — | HOLD | 0630 | SMT | HOLD |
| F1 | PTC 3A hold | 无源/连接器/结构件 | — | HOLD | 1206/1812 | SMT | HOLD |
| F2 | PTC 1.6A hold | 无源/连接器/结构件 | — | HOLD | 1206/1812 | SMT | HOLD |
| F3 | PTC 0.75A hold | 无源/连接器/结构件 | — | HOLD | 1206/1812 | SMT | HOLD |
| D1 | SMAJ5.0A | 无源/连接器/结构件 | C10758 | VERIFIED | SMA (DO-214AC) | SMT | verified |
| SW5 | SS-12D00-G3 | 无源/连接器/结构件 | C22355741 | VERIFIED | SS-12D00（3 脚插件） | THT | HOLD |
| R_MODE | 620kΩ 0402 1% | 无源/连接器/结构件 | C137952 | VERIFIED | 0402 | SMT | verified |
| R_G | 100kΩ 0402 1% | 无源/连接器/结构件 | C25741 | VERIFIED | 0402 | SMT | verified |
| Q1 | 2N7002 | 无源/连接器/结构件 | C8545 | VERIFIED | SOT-23 | SMT | verified |
| R_EN | 10kΩ 0402 1% | 无源/连接器/结构件 | C25744 | VERIFIED | 0402 | SMT | verified |
| C_EN | 1µF 0402 X5R 16V | 无源/连接器/结构件 | C14445 | VERIFIED | 0402 | SMT | verified |
| R_EN2 | 100kΩ 0402 1% | 无源/连接器/结构件 | C25741 | VERIFIED | 0402 | SMT | verified |
| R_CC1 | 5.1kΩ 0402 1% | 无源/连接器/结构件 | C25905 | VERIFIED | 0402 | SMT | verified |
| R_CC2 | 5.1kΩ 0402 1% | 无源/连接器/结构件 | C25905 | VERIFIED | 0402 | SMT | verified |
| J1 | TYPE-C-31-M-12（16P 母座） | 无源/连接器/结构件 | C165948 | VERIFIED | USB-C 16P SMT 母座 | SMT | HOLD |
| R_FBH | 0402 电阻（分压上臂，值 CALC≈33kΩ 待按 TPS 公式 | 无源/连接器/结构件 | — | HOLD | 0402 | SMT | verified |
| R_FBL | 0402 电阻（分压下臂，值 CALC=10kΩ） | 无源/连接器/结构件 | — | HOLD | 0402 | SMT | verified |
| S1 | PCB 焊桥（方案A：ESP32 驱动 LED） | PCB 结构（无采购 | — | NOT_APPLICABLE | 焊桥 | PCB | HOLD |
| S2 | PCB 焊桥（方案B：Pi 驱动 LED） | PCB 结构（无采购 | — | NOT_APPLICABLE | 焊桥 | PCB | HOLD |
| SW1 | TS-1187A-S16（JLC 内部库存 53843，无 LCSC | 无源/连接器/结构件 | — | HOLD | 6×6 SMT | SMT | HOLD |
| SW2 | TS-1187A-S16（JLC 内部库存 53843，无 LCSC | 无源/连接器/结构件 | — | HOLD | 6×6 SMT | SMT | HOLD |
| SW3 | TS-1187A-S16（JLC 内部库存 53843，无 LCSC | 无源/连接器/结构件 | — | HOLD | 6×6 SMT | SMT | HOLD |
| SW4 | TS-1187A-S16（JLC 内部库存 53843，无 LCSC | 无源/连接器/结构件 | — | HOLD | 6×6 SMT | SMT | HOLD |
| SW6 | TS-1187A-S16（JLC 内部库存 53843，无 LCSC | 无源/连接器/结构件 | — | HOLD | 6×6 SMT | SMT | HOLD |
| J4 | WAFER-PH2.0-2PLB | 无源/连接器/结构件 | C3029431 | VERIFIED | PH2.0-2P 卧式 | SMT | verified |
| J5 | PH2.0-4P | 无源/连接器/结构件 | C722763 | VERIFIED | PH2.0-4P | SMT | verified |
| J6 | PH2.0-4P | 无源/连接器/结构件 | C722763 | VERIFIED | PH2.0-4P | SMT | verified |
| J7 | PH2.0-4P | 无源/连接器/结构件 | C722763 | VERIFIED | PH2.0-4P | SMT | verified |
| J8 | PH2.0-4P | 无源/连接器/结构件 | C722763 | VERIFIED | PH2.0-4P | SMT | verified |
| J9 | SH1.0-4P（SMT 库存 0 → HOLD） | 无源/连接器/结构件 | — | HOLD | SH1.0-4P | SMT | HOLD |
| J10 | PH2.0-6P（未核） | 无源/连接器/结构件 | — | HOLD | PH2.0-6P | SMT | HOLD |
