# MakerWorld 发布清单｜双头玩具剑 4 岁免胶卡扣版

目标平台：**MakerWorld**（makerworld.com，拓竹官方模型社区）。用你的拓竹账号发布
（切片 3MF 元数据里的 DesignerUserId `3842488629` 应即账号 ID，发布时登录确认）。
界面细节以官网当前版本为准；本文只列「传什么、按什么顺序、哪些还不能写」。

## 诚实状态（发布文案必须遵守）

- ✅ 已实测（2026-12-19/20，Bambu Lab P1S + 纹理 PEI）：
  - 4 件式公差测试件打印并试装通过（燕尾顺畅、卡销到位不晃）。
  - 三个生产盘全部打印完成（67.61 g + 59.01 g + 42.98 g）。
  - 实测数据：三盘切片 22.67 + 19.79 + 14.41 m、2h50m + 2h53m + 2h8m。
  - 已知坑：小平面件必须内外裙边 5 mm；竖打内芯 8 mm 裙边曾翘边，重打盘已加宽到 15 mm。
- ⏳ 未完成（**完成前不要公开发布、不要写「已验证」**）：
  - 内芯重打（15 mm 裙边版）。
  - 整剑干装 + 插销组装。
  - 拉扯/晃动验收与儿童使用检查。
  - 成品照片。

## 上传物清单（全部原创，无第三方版权件）

| 内容 | 本仓路径 | 说明 |
|---|---|---|
| 10 个分件 STL（14 物理件） | `print-files/parts/*.stl` | 按命名即数量（`_x4` 等）；MakerWorld 用 Parts/Kit 功能标数量 |
| 打印配置 3MF ×4 | `print-files/plates/plate1_red.3mf`、`plate2_yellow.3mf`、`plate3_blue.3mf`、`plate3_core_only.3mf` | Bambu Studio 2.8 原生工程，P1S 0.4 纹理 PEI；内芯单件盘为翘边重打专用 |
| 公差测试件配置 | `print-files/fit_test_kit/fit_test_kit_plate_v1.3mf` | 建议作为「先打这个」推荐 Profile |
| 公差测试件 STL ×4 | `print-files/fit_test_kit/*.stl` | |
| 组装指南素材 | `content/projects/double-headed-toy-sword/01-workflow.md`、`print-files/README_4yo_snaplock_guide.txt` | 整理进 MakerWorld 的分步图文 Assembly Guide |
| 文案草稿 | `makerworld-release/model-description.md` | 中英双语，发布前按验收结果更新状态行 |
| 工程剖面图 | `public/media/double-headed-toy-sword/verification-cutaway.png` | 可作封面备选；封面最好用成品实拍 |

不上传：参数化生成脚本（留在 GitHub 本仓；如想开源脚本，发布时在描述里给仓库链接）。
严禁上传：任何第三方版权模型/图片。

## MakerWorld 发布步骤（草稿优先）

1. 登录 makerworld.com → Create / 上传模型。
2. 填标题、简介（用 `model-description.md`，中文为主可附英文）。
3. 上传 10 个 STL 为模型文件，用 Parts 功能标注每种数量（合计 30 件）。
4. 上传打印配置：4 个生产 3MF + 1 个测试件 3MF 作为 Print Profile（标注 P1S / 0.4 / 纹理 PEI / Generic PLA）。
5. 组装指南：按 01-workflow.md 建分步图文（干装 → 插销 → 安全检查），强调「先打测试件」。
6. 选许可：**建议 CC BY-NC**（署名-非商业）；如果要允许别人卖打印品就选 CC BY。**待你确认**。
7. 传照片（见下）。
8. **保存为草稿**，等「验收完成」再发布。

## 照片清单（拍完勾选）

- [ ] 整剑成品侧视（光线好、纯色背景）
- [ ] 双头星徽 + 卡销沉孔特写（证明无胶水、销头沉入）
- [ ] 三盘打印件全家福（分色：粉红刃 / 橙黄护手凸环 / 蓝内芯环）
- [ ] 组装过程 1–2 张（龙骨键滑入、卡销顶入）
- [ ] 4 岁用户握持照（注意不露可识别面部，隐私红线）
- [ ] （可选）测试件三件套 + 咔哒锁死特写

## 发布前最后核对

- [ ] 内芯重打成功且不翘。
- [ ] 整剑干装顺利、4 根卡销全部锁死、拉扯不松脱。
- [ ] 描述里的状态行已从「组装中」改为「已实测组装」。
- [ ] 描述与指南里的克重/耗时数字与 PRINT_LOG 一致。
- [ ] 许可证已按你的决定选择。
- [ ] 不提交 API Key、订单、MAC 地址、孩子可识别信息（隐私红线）。

发布后：把 MakerWorld 链接登记到 `content/projects/double-headed-toy-sword/index.md` 的
制作记录表，并回写 `data/videos.json`（如有拍摄计划）。
