# Christmas Buddy V1 · 网表级原理图 ERC v2 报告（v0.4）

日期：2026-11-29｜器件 61，网络 56

## 数据手册事实（官方 PDF 本地提取，2026-11-28）

- **esp32_en**：ESP32-S3 WROOM-1 Datasheet §Pin Definitions: EN High=on/Low=off，不得悬空；§DC Characteristics: VIH=0.75×VDD1，绝对上限 VDD1+0.3V；§Strapping: tSU=0ms/tH=3ms
- **max98357_sd**：MAX98357A Datasheet §SD_MODE and shutdown operation: 内部 RPD 92–108kΩ；RLARGE(kΩ)=222.2×VDDIO−100 → (L+R)/2 模式，VDDIO=3.3V → 633.3kΩ；比较点 B0=0.16V/B1=0.77V/B2=1.4V (typ)；GAIN_SLOT=GND→+12dB（官方正文）
- **lvc1t45**：TI SCES515N: DIR=L: B→A / DIR=H: A→B；DIR 参考 VCCA，VIH(DIR)=2V@3–3.6V；VCC isolation：任一 VCC=GND 两端口高阻
- **tps563201**：TI SLVSD90B (Rev. 2024-09): VIN 4.5–17V, UVLO 3.4V typ；VBST–SW 必须 0.1µF 陶瓷；VIN 去耦 >10µF + 可选 0.1µF；VOUT 滤波 20–68µF，L1 推荐 1.5/2.2/4.7µH；VFB=0.768V，VOUT=0.768×(1+R1/R2)；软启动 1ms
- **max98357**：ADI MAX98357A: VDD 2.5–5.5V；VDD 旁路 10µF + 0.1µF（单旁路电容即可工作）；SD_MODE 内部 92–108kΩ 下拉，上电/复位默认 shutdown；GAIN_SLOT=GND → 12dB；TQFN EP 必须接 GND
- **ics43434**：TDK ICS-43434 DS-000069 Rev1.2: VDD 1.65–3.63V；VDD–GND 0.1µF；SD 输出需 100kΩ 下拉泄放；L/R 低=左声道（内部 100k 下拉）；SCK 低进入 standby；底部拾音孔
- **esp32s3**：Espressif ESP32-S3-WROOM-1 + HW Design Guidelines: 3.3V 轨建议 10µF，数字电源脚旁 0.1µF；CHIP_PU 不得悬空，推荐 10kΩ+1µF RC；GPIO0 建议外部上拉，禁止大电容；模组天线端 Keepout Zone 禁铜/禁器件
- **ptc**：TECHFUSE SL1206400: 6V/4A hold/8A trip，50°C=3.0A；SL1206200: 6V/2A hold/4A trip，50°C=1.5A（覆盖 LED 全白 1.32A）；nSMD100: 6V/1A，50°C=0.77A（≥扩展 0.6A）。PTC 必须按壳内 50°C 降额；过流主保护=适配器限流，PTC 是后备
- **usbc**：USB Type-C sink: CC1/CC2 各 5.1kΩ Rd；16P 5A 母座；VBUS 入口 10µF；大 bulk 放在软启动之后，避免热插拔浪涌
- **sw5**：SOFNG SS-12D00-G3: 500mA/24V。不得串在 5V 主轨；本设计只切换 TPS22965 ON 脚（VIH 1.2–5.7V，µA 级）
- **tps22965**：TI TPS22965DSGR（ZHCSA62B）: VIN/VOUT/VON/VBIAS ≤6V（推荐 5.7）；6A 连续/8A 脉冲(<300µs,2%)；RON=16mΩ typ/25mΩ max@5V；SR(µs/V)=0.39×CT(pF)+13.4（VBIAS 5V，10–90%），tR=VIN×SR；CT=1nF → tR≈1.87ms@5V（Table 1=1869µs）；CT 电容耐压 ≥25V；QOD=225Ω typ（关断时 VOUT 对地放电）；ISD 0.2–8µA；ON 不得悬空（VIH 1.2V min/VIL 0.5V max）；EP 接 GND
- **rpi_gpio**：BCM2711 ARM Peripherals Table 94：复位后 GPIO 默认上/下拉——GPIO0–8=High(上拉)，GPIO9–27=Low(下拉)；BCM25 默认下拉。Zero 2 W 用 BCM2710A1，按同族假设处理（待复核标记）

## P0 修复摘要

- P0-1：R_EN 上拉 5V_MAIN→3V3_MCU，新增 C_EN 1µF（RC=10ms>tH 3ms）
- P0-2：AMP_SD 仲裁重构——删除外置下拉（保留官方内部 100k），BCM25 经 R_MODE 620k 隔离，Q1 强制静音与 Pi 高电平争用电流仅 5.3µA；(L+R)/2 单声道模式由阻值编码实现
- P0-3：U6 DIR GND→VCCA（官方功能表 DIR=H: A→B）

## ERC 结果

- 全部通过（0 error, 0 warning）
