# 实物验证记录｜双头玩具剑 4 岁免胶卡扣版

> 记录规则：只写「实测观察」与用户实物反馈；尚未验证的事项在文末如实列出。
> 环境与版本：Bambu Lab P1S（0.4 喷嘴、纹理 PEI 板、AMS 四槽）+ Bambu Studio 2.8.02.61，日期 2026-12-19/20。

## 1. 公差测试件（fit_test_kit，4 件，2026-12-19）

| 次数 | 配置 | 结果 |
|---|---|---|
| 第 1 次 | 裙边=自动（实际未生成）、层高 0.2、6 墙/100% | **失败**：小平面件打印中脱板（用户实物观察） |
| 第 2 次 | 裙边=内侧+外侧 5 mm，其余同上 | **通过**：整盘 20.77 g / 1h01m / 120 层；用户实物试装——燕尾对合顺畅、卡销压入到位基本不晃，无需间隙补偿 |

- 完整记录：[`print-files/fit_test_kit/PRINT_LOG.md`](/projects/double-headed-toy-sword/01-workflow/)（本地路径 `source-data/double-headed-toy-sword/print-files/fit_test_kit/PRINT_LOG.md`）

## 2. 生产三盘打印（2026-12-20，逐盘 G-code 按对象统计核验）

| 盘 | 内容 | 切片核验 | 打印机报告 |
|---|---|---|---|
| plate1_red → 粉红 | 4 剑刃半片 | 22.67 m / 39 层 / 4 对象 / 无裙边 / 无支撑 | 100%（39/39 层，2h50m23s，67.61 g） |
| plate2_yellow → 橙黄 | 2 护手 + 4 卡销 + 2 龙骨键 + 7 凸环 | 19.79 m / 160 层 / 15 件 / 6 墙与 4 墙实心、全件内外裙边 5 mm / 无支撑 | 100%（160/160 层，2h53m，59.01 g） |
| plate3_blue → 蓝 | 1 握柄内芯 + 10 饰环 | 14.41 m / 620 层 / 内芯实心 6 墙 / 内芯约 8 mm 外裙边、饰环内外裙边 5 mm / 无支撑 | 100%（620/620 层，2h08m，42.98 g） |

- 核验方法：每盘在 Bambu Studio「切片单盘」后导出 G-code，按 `; FEATURE` 与对象标签统计
  挤出量、墙数、裙边覆盖与支撑移动数（三盘支撑移动数均为 0）。
- 完整记录：`print-files/fit_test_kit/PRINT_LOG.md`、`print-files/plates/README.md`

## 3. 内芯横躺重打（2026-12-20）

- 竖打印失败：124 mm 高、17×17 mm 底面（高宽比近 10:1），底部吸不住、被侧风扇吹倒翘边（用户实物反馈）。
- 改横躺单件盘 `plates/plate3_core_horizontal.3mf`：销孔轴线竖直朝上、热床中间偏右，
  6 墙 / 100% zig-zag / 5 mm outer_only 裙边 / 树状支撑（自动）+ 仅构建板上。
- 切片：10.82 m（模型 10.62 + 支撑 0.20）/ 32.27 g / 1h19m / 85 层 = 17.0 mm。
- G-code 复核：左右榫头下方各有树状支撑（支撑最高 2.0 mm）；销孔内无支撑、孔口无裙边。
- **结果：一次打印成功并取件**（用户实物反馈）。

## 4. 免胶水组装（2026-12-20）

- 全部 30 件按组装顺序图完成组装：17 环套内芯 → 双护手压入 → 2 根长卡销（手柄）→
  2 把剑刃插入 → 2 根短卡销（剑刃）；卡销到位、整剑无晃动（用户实物反馈）。
- 成品实拍：`finished-sword-showcase.jpg`（本目录配图，真实照片）；组装四步图解：`assembly-guide-steps.jpg`。

## 5. 尚未验证 / 持续观察（如实列出）

- [ ] 家长定量拉扯测试（目前仅有"卡销到位、无晃动"的实物手感反馈）
- [ ] 4 岁儿童实际玩耍后的长期耐用度（PLA 层纹跌落裂纹风险）
- [ ] 整装总长 416.4 mm 的成品复测

## 证据文件索引

- 打印与试装全记录：`source-data/double-headed-toy-sword/print-files/fit_test_kit/PRINT_LOG.md`
- 三盘参数与逐盘核验：`source-data/double-headed-toy-sword/print-files/plates/README.md`
- 参数化建模与数字校验脚本：`source-data/double-headed-toy-sword/scripts/build_sword_4yo_snaplock.py`
- 成品实拍：`public/media/double-headed-toy-sword/finished-sword-showcase.jpg`
- 工程剖面校验图：`public/media/double-headed-toy-sword/verification-cutaway.png`
