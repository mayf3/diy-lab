# 试打印入口（C1/C2/C3）· Plato/P1S/常见 FDM 通用

> 状态：**待人工打印与实测**。本页所有"预计"均为计算/假设，未实测；不得据此宣称公差已验证（OB-2）。

## 文件与方向

| 测件 | STL | 打印方向 | 支撑 | 备注 |
|---|---|---|---|---|
| C1 槽宽/底板 | C1-pcb-slot.stl | 底面贴床（z=0 平面朝下） | 无 | 槽口朝上，免支撑 |
| C2 孔规（贯穿+量规） | C2-hole-gauge.stl | 平放（3mm 厚，最大面贴床） | 无 | 孔径 2.0/2.2/2.4/2.6 |
| C3 USB 开口/四边保留 | C3-usb-opening.stl | 壁体竖直（16mm 高方向为 Z） | 无（<45° 悬空） | 孔 13.4×7.4 |

## 推荐切片设置（PLA，0.4mm 喷嘴）

- 层高 0.20mm（首层 0.25）；2 墙 / 3 顶 / 3 底；15% 网格填充
- 温度：喷嘴 210°C、热床 60°C；外壁 30mm/s，其余 120mm/s
- 尺寸补偿：先按 0 打印，用卡尺实测后按需调 XY 补偿（记录到 measurement-record.csv）
- 材料估算（由 STL 实体体积×60% 折算）：C1 ≈10.1g / C2 ≈1.0g / C3 ≈0.8g，合计 **≈12g**

## 测量位置（对应 measurement-record.csv）

1. C1：四个槽宽（1.8/2.0/2.2/2.4 标称）与底板厚度（4mm）——每槽测 3 点取均值
2. C2：四个孔径（2.0/2.2/2.4/2.6）与孔圆度；量规销通过性
3. C3：开口宽 13.4 / 高 7.4，四边保留带宽度与壁厚 2.8

## 判定

- 若 |实测−标称| ≤ 0.2mm（OB-2 假设）→ 可用于正式件公差预算；否则在 `measurement-record.csv` 如实记录并调整印刷/设计补偿。
- **禁止**未测量就填写数据；工作台只接受人工填入的实测值。

## 真实切片结果（2026-11-29，BambuStudio CLI，P1S 0.4）

官方 profile：machine=`BBL/Bambu Lab P1S 0.4 nozzle`；process=`0.20mm Standard @BBL P1P` 副本（仅改 compatible_printers→P1S，参数本体未改）；filament=`Bambu PLA Basic @BBL P1S 0.4`。

| 测件 | 预计时间 | 材料体积 | 预计重量(×1.24g/cm³) | 产物 |
|---|---|---|---|---|
| C1-pcb-slot | 12m 35s | 5906.6 mm³ | 7.32 g | sliced/C1-pcb-slot.gcode |
| C2-hole-gauge | 3m 22s | 972.2 mm³ | 1.21 g | sliced/C2-hole-gauge.gcode |
| C3-usb-opening | 7m 26s | 889.7 mm³ | 1.10 g | sliced/C3-usb-opening.gcode |
| **合计** | — | — | **≈ 9.63 g** | sliced/slicing-receipt.json |

> 说明：weight 注释在官方 gcode 中因材料密度字段为空显示 0.00；重量按体积×密度折算，长度/体积为官方切片统计。真实打印仍待人工执行，OB-2 未解除。
