# Phase 5 · T11/T12 第一轮：真实嘉立创 EDA 工程落地

日期：2026-11-29 · 线路：电子/EDA（并行线中的第一条打通）

## 一、结论先行

**Christmas Buddy V1 现在是一个真实、可打开、可编辑的嘉立创 EDA 专业版本地工程**：

```
~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3
```

用户双击/通过编辑器「打开工程」即可看到：Board1 → Schematic1 → P1 图页，上面有
**38 个器件（真实位号 U1/U2/J1… + 真实引脚名）和 150 条带网络名的导线**。
这不是 JSON 网表、不是模拟截图——是编辑器自己的源文件格式（`.eprj3` 文件夹化工程）。

## 二、创建路线（可复现）

Batch 2 记录过 `dmt_Project.createProject` 需要云端 teamUuid。本轮的路线绕开了云端：

1. **手工引导**：按官方 `doc format` 参考 + 本机既有工程（只读对照）生成最小
   `ChristmasBuddy-V1.eprj3` 索引 JSON（profile: boards/schematics/sheets/pcbs + default_sheet）。
2. **补全骨架**：`sch/Schematic1/Schematic1.ecfg`、`P1.esch2`、`pcb/PCB1.epcb2` 三个
   文档头（DOCHEAD+META，官方线格式 `<head>||<body>|`）。
3. **打开验证**：`LCEDA-Pro open --path <工程>.eprj3 --headless true` 后
   `dmt_Project.getCurrentProjectInfo()` 返回完整工程树（uuid 见 workspace-register.json）。
4. **内容写入**（关键发现，全部实测）：
   - **文档流顺序是硬约束**：所有 SYMBOL/DEVICE 文档必须排在图页 DOCHEAD 之前，
     否则被静默忽略（第一轮失败原因，实测定位）。
   - **实例属性用 parentId 绑定组件 id**（Designator/Device/Name）；漏 parentId 时
     Designator 回退为符号默认值（TEST 阶段实测）。
   - 组件/符号/器件文档可磁盘直写；**导线用官方 Source API**：
     `sch_SourcePrimitiveWire.add({projectId, schematicName, pageName, line, net})`。
   - 图页文本：`sch_SourcePrimitiveText.add` 同三段上下文寻址。
5. **双向同步实测**：API 写入后 `.esch2` 从 321B 增长到 494KB，记录逐条落盘；
   关闭会话→重开→`sch_PrimitiveComponent.getAll` 返回 38 组件，位号/名称一致。

## 三、原理图 v0.1 内容

| 项 | 数值 | 校验回执 |
|---|---|---|
| 器件 | 38（U1 Pi Zero 2W / U2 MAX98357A / U3 ESP32-S3 / U4 TPS563201 / U5 INMP441 / U6 SN74LVC1T45 / J1-J10 / 按键×6 / 保护件 / 无源件） | `getAll` 逐项位号+名称 |
| 引脚 | 150，全部带网络名 | 导线 API `ok:true` ×150，零错误 |
| 网络 | 54（与 netlist.py 模型同源） | 网名取自 `eda/netlist.json` |
| 符号 | 自绘矩形符号（SYMBOL+DEVICE 内嵌），引脚名/编号/网络准确 | 可编辑；正式库符号选型待 T12 下轮 |

布局预览（同源数据生成，**非编辑器截图**）：`public/media/christmas-buddy/eda-sch-layout-preview.png`
（缩略）与特写 `eda-sch-crop-mcu.png` / `eda-sch-crop-conn.png`；全尺寸原件在
`renders_local/christmas-buddy/eda/sch-layout-preview.png`（9320×10448，可达 100% 查看引脚/网名）。

`sch_ManufactureData.getPngFile`（beta）在本机返回不可用的 File 壳（headless 与 GUI 均如此，
arrayBuffer 抛错）——已登记为已知缺陷，不冒充"编辑器截图"。

## 四、诚实边界（与 T12 完整目标的差距）

- 符号为**自绘**（非嘉立创库符号）：引脚/网络正确，但封装（Footprint）为空、无 3D 模型；
  C 编号/立创库存核对与库符号替换是 T12 下一轮的主工作。
- 上电默认静音/Pi 失效/ESP32 控制的"真实电路重验"需要在库符号+封装落位后进行
  （E24 等库器件属性会影响网表导出；自绘符号阶段先保证拓扑与网名正确）。
- PCB 文档已建但为**空板**：T13 布局布线未开始；没有真实 Gerber（M5 保持 NOT_YET）。

## 五、工作台入口

- 工程登记：`source-data/christmas-buddy/eda/workspace-register.json`（路径/uuid/回执/已知限制）
- 打开命令：见登记文件 `open_command`；GUI 双击工程文件亦可
- 与 M5 的关系：本工程属于 T11-T14 阶段产物，**不**进入 release 工件表（尚无 Gerber/BOM/CPL 导出）；
  首次真实导出后按 T14/§9 流程绑定哈希并解除 OB-1

## 六、下一步（T12 第二轮）

1. 按 `eda/netlist.json` 逐器件锁定 **C 编号 + 封装 + 库存**（立创商城/官方数据手册核对，登记 sources.csv）
2. 用库符号替换自绘符号（或保留自绘但补封装），导出**真实 EDA 网表**与模型网表做一致性报告
3. 上电默认静音（SD_MODE 620kΩ / Q1 强制拉低）、Pi 失效（内部下拉→关断）、
   ESP32 控制（IO17 仲裁）在真实符号网表上重新验证
