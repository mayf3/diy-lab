# 样品采购执行单（G5 · 2026-11-29 复核）

**可直接执行**：逐项核对「下单核对要点」后即可付款。价格/运费以结算页实时数据为准；本单只登记已见页面/搜索摘要的实际标价，不代填运费。下单由负责人本人完成。

## 1. ESP32-S3-DevKitC-1-N8R8（预焊排针）× 1

| 项 | 内容 |
| --- | --- |
| 渠道 | 乐鑫官方推荐 [AliExpress 3256803793464226](https://www.aliexpress.com/item/3256803793464226.html)；淘宝备选关键词「ESP32-S3-DevKitC-1 N8R8 预焊排针」 |
| 下单选项 | **必须选「带排针/预焊」版本**（两排 1×22P 直插公排） |
| 参考价 | ≈$13–17（页面实时价） |
| 规格核对 | ① 商品照片两侧各一排针；② N8R8（8MB Flash + 8MB PSRAM）；③ Micro-USB ×2；④ v1.1 或更新（到货核对丝印） |
| 状态 | 规格依据乐鑫官方 v1.1 文档 + 尺寸 DXF（本轮已归档 `pcb/native/`）；商品页价格未在登录态结算 |

## 2. 机械轴样品（A/B 对比）× 各 6 颗（4 用 + 2 备）

### A. Gazzew Boba U4（静音段落，5-pin）

| 项 | 内容 |
| --- | --- |
| 首选 | Stupid Bullets Tech：[Gazzew Boba U4 Silent Tactile Black Housing with Slot](https://stupidbulletstech.com/products/gazzew-boba-u4-silent-tactile-black-housing-with-slot) |
| 包装/价格 | **10 颗/包，$6.50/包**（Brave 搜索结果摘要，2026-11-29；页面本体被 429 限流未展开） |
| 5 脚依据 | 搜索摘要明示 **PCB mount (5 pin base)**、packs of 10 |
| 备选 | LumeKeebs 10 颗 $10.85；AliExpress [3256807175419376](https://aliexpress.us/item/3256807175419376.html)（1/5/10/… 件可选，标价 $1.10/件）、[3256804465002709](https://aliexpress.us/item/3256804465002709.html)（$8.70，包装未明） |
| 备注 | AliExpress 链接为美国站；国内下单请换淘宝同款并让卖家发**底座 5 脚照片** |

### B. LICHICX Orange Silent Light Tactile（静音段落）

| 项 | 内容 |
| --- | --- |
| 首选 | Divinikey：[Lichicx Orange Silent Light Tactile Switches (18 Pack)](https://divinikey.com/products/lichicx-orange-silent-light-tactile-switches) |
| 包装/价格 | **18 颗/包**；常规价 **$6.84**，搜索摘要显示 **$5.47**（2026-11-29，页面 429 未展开，结算页为准） |
| 5 脚依据 | **未取得页面明示**——该系列为 MX 5-pin 底座的公开描述，但本轮未抓到正文。**下单前必须让店铺书面/照片确认 5 脚（3 塑料定位脚）**，否则改买 Boba U4 |
| 备选 | UniKeys（10 颗装）、KeyLab DB（$4.00）、SoupKeys（A$7.00）；均需确认 5 脚 |

## 3. 母排 × 2

| 项 | 内容 |
| --- | --- |
| 商品 | Bossie **BX-PM2.54-1-22PY**，LCSC **C18078140** |
| 链接 | [lcsc.com/product-detail/C18078140.html](https://www.lcsc.com/product-detail/C18078140.html) |
| 已核实（2026-11-29 抓取） | 商品存在；Through Hole、P=2.54mm；MOQ **1pc**；datasheet/RoHS 可下载 |
| 数量 | ×2（载板两列） |
| 备注 | 原生 STEP 导出的封装 3D 模型：塑体 2.5×55.89×8.5、针脚高出版面 1.6；若到货实测不符，以实物为准并回填 |

## 4. 热插拔轴座（可选——路线 B 对比试样）

| 项 | 内容 |
| --- | --- |
| 商品 | Kailh 热插拔座（CPG151101S11 对应 LCSC 编号**尚未核实**） |
| 数量 | 4 座（试样） |
| 状态 | **待嘉立创客服确认可贴装编号与封装后再买**（factory-inquiry 第 2 条），不作为首批必买项 |

## 5. 紧固件（随嘉立创 3D 打印镶件服务）

| 项 | 内容 |
| --- | --- |
| M3×4×5 镶件 ×4 | 随上壳打印订单走嘉立创镶件安装服务（官方仅 M3/M4/M5） |
| M3×30 盘头螺丝 ×4 | 立创商城/淘宝 GB/T 818 标准件（≈¥0.2/颗 + 运费） |

## 6. 四项 release_blockers 最小试样（可与轴/板同单）

| 试样 | 目的 | 规格 |
| --- | --- | --- |
| C1 键帽十字孔 | 校准 4.5×1.3 十字孔与 4.1×1.1 轴的侧隙（最坏 −0.1mm） | 4 个键帽试样：孔宽 4.5/4.7，长度 1.3/1.5，同一批打印 |
| C2 M3 镶件柱 | 验证壁厚 ≥3.0 与 14×14 平区 | 3 个柱试样：Ø9.6/Ø9.8/Ø10.2，孔 Ø3.6×5，压 M3×4×5 |
| C3 轴脚/支撑板 | 验证针脚 3.5 穿 1.5 板 + 1.6 PCB 后焊长 | 1 块 1.5 板（Ø2.5 孔）+ 1 块 1.6 FR4 样片（Ø1.05 孔），插 1 颗轴 |
| C4 USB 双孔通道 | 验证开孔 11×6.9 与插头对中裕量 0.25 | 前壁局部试样 2 件：开孔 11×6.9 与 12×7.9（+1mm 方案） |

试样优先用现有 Bambu P1S 打 C1/C2/C4 的塑料件；C3 的 1.6 FR4 样片与载板同批打样（需先冻结轴封装）。

## 运费与合单

- 美国店铺（Stupid Bullets/LumeKeebs/Divinikey）国际运费以结算页为准；本轮未登录结算，**不编造运费**。
- AliExpress：DevKitC + 轴可合单；LCSC 母排单独下单。
- 合计预估：轴 2×10 颗 ≈$13–17 + DevKitC ≈$13–17 + 母排 ≈¥10–20 + 紧固件 ≈¥10 → **≈¥220–320**（不含国际运费与 3D 打印）。

## 到货后第一步

按 [reliability-matrix.md](manufacturing/package/reliability-matrix.md) 实物项逐条验收：DevKitC 丝印 v1.1/N8R8/双 Micro-USB → 排距/塑高/针长卡尺 → 轴 5 脚与针长 → 母排插拔手感；数据回填 `assembly/assembly-dims.json` 的 measure 字段并重跑 G4/G5 检查。
