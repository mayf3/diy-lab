# 缺件报告（制造包不完整项）

| 缺件 | 原因 | 前置条件 |
| --- | --- | --- |
| 正式 Gerber / 钻孔 | 询价候选已导出（pcb/quote-only/*.zip），但未冻结、未获生产授权 | 厂家 DFM + 冻结 + 授权 |
| 正式 CPL / 坐标 | 询价候选已导出（含 K1–K4 THT 坐标）；插件焊顺序待确认 | 同上 |
| PCB STEP | ✅ 已导出并归档：pcb/native/space-buddy-carrier-r1.step（6.3MB，含 4 个 MX 3D 体；QUOTE ONLY） | — |
| 官方 DFM 报告（jlc-dfm.com） | 需 Gerber/源文件上传 | Gerber 生成后 |
| 报价 / 交期 | 需厂家回复 factory-inquiry.md | 厂家书面回复 |
| 四项首件小样 | 键帽十字孔/嵌件柱/轴脚-支撑板/USB 双孔通道 | 负责人授权试印 |
| 固件烧录与功能实测 | 需 DevKitC 到货 | 实物 |
| 轴区焊盘/布线 | 轴体 SKU 未定档 | 样轴定档 |
