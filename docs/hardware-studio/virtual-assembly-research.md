# 虚拟装配与制造验证 · 参考研究记录（2026-11-29）

事实三分：✅已取得原文 / ⚠️页面不可达（仅概念参考，不作证据）/ 🔶已实现轻量版。

## 1. 参考工程实践

| 来源 | 取得内容 | 状态 | 本项目落地 |
| --- | --- | --- | --- |
| MIT × Autodesk **Assemble Them All**（SIGGRAPH Asia 2022，assembly.csail.mit.edu / GitHub README） | assembly-by-disassembly 原则 + 物理仿真规划装配序列；大规模基准；支持自定义网格（assembled 状态即可）；conda/docker 环境较重 | ✅ | 🔶 算法思想（先拆后装/按方向搜索）体现在 steps.json 的顺序验证；不作为依赖安装（避免阻塞） |
| **Fusion Contact Sets** | 帮助页本轮不可达（超时） | ⚠️ | 概念：允许接触集 + 其余件干涉检测 → 🔶 我们的「设计接合/配合接触/禁止干涉」三分类即此思想 |
| **DFA（Boothroyd 系）** | 通识 | ✅(通识) | 🔶 零件数/紧固件/步数/方向数/工具数已机器统计（checks.json measured.dfa） |
| **Worst-case tolerance stack-up + Monte Carlo** | 通识 | ✅(通识) | 🔶 最坏情况表 + 10 万次 MC（分布未实测 → 标注「假设模拟」） |

## 2. 嘉立创工艺资料（关键硬事实）

| 资料 | 内容 | 状态 |
| --- | --- | --- |
| [镶件服务](https://jlc3dp.com/help/article/threaded-insert-service) | **仅 M3/M4/M5 八型；M2.5/M2 不支持**；M3×4×5：孔 Ø3.6×5 深、**孔壁 ≥3.0mm**、**平区 ≥14×14mm**；随单上传 2D 位置图；500+ 镶件 +24h；起 $0.3/件 | ✅（2026-11-29） |
| [JLC DFM](https://www.jlc-dfm.com/) | 浏览器工具，5 模块 30+ 项（含元件碰撞）；需上传 **Gerber/PADS/Altium/Protel 源文件**；BOM 匹配与报价；2D/3D 仿真；可导出报告 | ✅ |
| 3D 打印设计规范（jlc.com/portal/q7i27832） | 页面 JS 渲染不可达 | ⚠️ 公差值暂为假设（±0.2/±0.3），登记于 assembly-dims.json 的 print.tol_xy/tol_z（confidence=assumed, measure=pending-factory） |

**直接后果**：原 M2.5 螺柱方案整体改 M3（柱径 Ø6→Ø10、平台 14×14、螺丝 M3×20、沉孔 Ø6.0）——G4-1 已全部落模并验证。

## 3. 轴体路线核实的未完成项

- Kailh 热插拔座 **CPG151101S11** 的正式 SKU/焊盘图：LCSC/Kailh 官网页面本轮不可达（JS/404）；splitkb 页面抓取失败 → 标【待客服书面确认】。
- 嘉立创对**板底插件焊**（母排在下表面）、**客供料小件**（热插拔座）与**试装/功能测试**的承接：待 factory-inquiry.md 答复。

