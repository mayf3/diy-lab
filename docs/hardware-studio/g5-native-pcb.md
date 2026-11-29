# G5 · 原生 PCB 设计与制造工程（2026-11-29）

本轮把 PCB 从“参数化草案”推进到**嘉立创 EDA 原生画布上的真实布局**，并用原生 STEP 与 G4-2 装配模型做了联合几何检查。**仍未冻结、未导出 Gerber、未下单。**

## 1. 交付物

| 交付 | 位置 | 说明 |
| --- | --- | --- |
| 原生布局截图 | `source-data/agent-button-deck/pcba-v1/pcb/native/pcb-layout-top.png` | `dmt_EditorControl.getCurrentRenderedAreaImage()` 直出，非合成 |
| 可重开工程 | `pcb/native/space-buddy-carrier-r1.epcb2` | 52.9KB 原生文档源；保存→关闭→重开读回一致 |
| PCB STEP | `pcb/native/space-buddy-carrier-r1.step` | 1.99MB，含板 + 两枚母排 3D 模型 |
| 联合工程 | `assembly/renders/assembly-g5/joint-model.FCStd` | 真实 STEP 替换载板/母排占位，其余沿用 G4-2 世界坐标 |
| 44 针映射 | `pcb/pinmap-r1.json` / `.md` | 官方 DXF + 倒装镜像推导，29/29 自检 |
| 联合检查 | `pcb/joint/pcb-cad-joint.json` / `.md` | FreeCAD 实算，10/10 |
| DRC | `pcb/native/pcb-readback.json` | `pcb_Drc.check(true,false,true)` → 0 error |
| 工厂咨询 | `manufacturing/package/factory-inquiry.md` | 可直接提交，含附件清单与 1–10 问 |

复现命令：

```bash
cd source-data/agent-button-deck/pcba-v1
python3 pcb/build_pcb_evidence.py                 # 29 项映射/证据检查
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd pcb/check_pcb_cad.py
python3 assembly/g4-assembly-r4.py                # 若改尺寸
PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
  /Applications/FreeCAD.app/Contents/Resources/bin/python assembly/check_assembly.py
python3 manufacturing/build_package.py
cd /Users/yanfenma/Documents/DIY/diy-lab-pcba && python3 workbench/build_assembly_viewer.py && python3 workbench/build_data.py
```

## 2. 两个必须记录的发现

### 2.1 母排针位距 USB 端 7.96mm，不是 1.40mm

G4-2 模型原先假设“首针距 DevKitC USB 端 1.4mm”。本轮下载乐鑫官方尺寸 DXF（`pcb/native/esp32-s3-devkitc-1-v1.1-dimensions.dxf`），解析 44 个焊盘 SOLID 中心：

- 板 62.74 × 25.40；pin1 y=61.30、pin22 y=7.96（自 USB 端计），间距 2.54；
- 即 pin22 距 USB 端 **7.96mm**，原假设偏 6.56mm。

修正后：`assembly-dims.json` 增加 `devkitc.pin_offset_from_usb_edge=7.96`（official-drawing）；r4 模型 `PIN_Y0=DEV_Y0+7.96`；载板焊盘 pad22=−1127.56mil、pad1=+972.44mil。G4 检查重跑仍全绿（405 对/13 步）。

### 2.2 底面封装方向：rot90 是镜像，必须 rot270

原生 STEP 实测坐标 `y_eda = y_assembly`（母排塑体中心 y=−1.975mm）。按 rot90 放置时 pad1 落在 −y（USB 前侧），与倒装 DevKitC 的 pin1（在 +y 远端）相反——即整列针序镜像。改为 **rotation=270、y=−77.56mil** 后，44 针与官方 DXF 逐针对应（最大偏差 0.041mil）。

这条是“必须验证底面封装镜像”的直接产出：不是靠肉眼看丝印，而是用 STEP 实体与官方 DXF 双重对照。

## 3. 已做/未做（事实三分）

| 项 | 状态 | 证据 |
| --- | --- | --- |
| 板框 62×72 / R3 圆角 | 已做（1mil 取整 61.976×71.984） | `pcb-readback.json` / 联合 10/10 |
| 44 焊盘 + 网络 | 已做（GPIO4–7/GND） | `pinmap-r1.json` 29/29 |
| 4×Ø3.6 安装孔 | 已做（±24/±28） | 联合检查 |
| GND 顶面走线 | 已做（5 段 20mil，DRC 0） | `pcb-readback.json` |
| 丝印/方向/防反插 | 已做（USB 前侧、pin1、J1/J3） | 截图 |
| 轴区 14×14 占位 | 已做（仅丝印，无焊盘/走线） | 截图；轴体未定档 |
| PCB↔CAD 联合 | 已做（真实 STEP 替换） | joint 10/10 |
| Gerber/CPL | **未做**（未冻结） | 测试断言仓库无 .gbr/.drl |
| 轴封装/轴区布线 | **未做**（等样轴定档） | — |
| 厂家书面工艺回复 | **UNKNOWN** | factory-inquiry 未发送 |

## 4. 边界

- 44 针映射的“官方”依据是乐鑫 v1.1 用户指南 + 官方尺寸 DXF（2026-11-29 下载）；实物 DevKitC 到货后仍需卡尺复核排距/板厚/USB 中心距。
- 母排 3D 模型来自嘉立创 EDA 封装库（C18078140 footprint），不是 datasheet 原件；塑体 2.5×55.89×8.5、针脚 +1.6 以实物为准。
- DRC 0 error 只代表当前网络/间距规则通过；轴区未布线、无覆铜、无 Gerber，不能据此放行制造。
- 焊接顺序（母排 1.6mm 针脚 + 1.5mm 支撑板）与底面插件焊工艺仍待嘉立创书面确认。
