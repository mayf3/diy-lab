# Space Buddy R1 · PCB↔CAD 联合检查（G5）

引擎：FreeCAD 1.1.4.20260928 (Git shallow).Unknown.2026/09/28 13:46:34.(HEAD detached at 4fd3bf320).4fd3bf320d9566a27e60069fc8387448aaa3a094；自检：**PASS**（11/11）。

| 检查 | 结果 | 实测 |
| --- | --- | --- |
| step_board_62x72 | PASS | 板框 61.951 × 71.959 mm（名义 62×72；1mil 网格取整） |
| step_board_thickness_1.6 | PASS | z 0.000..1.600 = 1.600 mm |
| step_board_centered | PASS | 中心 (0.000, 0.000) |
| 44_holes_match_assembly_pins | PASS | 真实孔 44 个；缺失/偏移 0；PIN_Y0=-28.64 |
| real_vs_placeholder_hole_drift | PASS | 占位孔 44 个；真实孔不在占位孔内的 0 |
| 4_mount_holes_Ø3.6_at_24x28 | PASS | [(-24.0, -27.99), (-24.0, 27.99), (24.0, -27.99), (24.0, 27.99)] |
| headers_bottom_side_geometry | PASS | 两个 1×22 母排：塑体 2.5×55.89×8.5（板下），针脚顶 +3.2（板面上 1.6） |
| 4_mx_switch_bodies_at_key_positions | PASS | [(-21.12, -14.52), (21.12, -14.49), (-21.12, 14.49), (21.12, 14.52)] |
| header_placement_in_assembly | PASS | 塑体底 10.7 / 针顶 22.4 / 中心 y=−1.975 |
| solder_tail_plate_relief | PASS | 针脚 +1.6 > 支撑板 1.5；Ø2.5 过孔 44/44，缺失 0 |
| joint_fcstd_with_real_pcb | PASS | assembly/renders/assembly-g5/joint-model.FCStd（872146 B） |

## 关键结论

- 真实板框 **61.951×71.959×1.600 mm**，与占位 62×72×1.6 一致（1mil 取整）；
- 44 个 Ø1.05 插件孔与装配公针（PIN_Y0=-28.64mm，2.54mm 间距）逐一对应，与占位孔阵零漂移；
- 4 个 Ø3.6 安装孔位于 ±24/±28mm，与立柱/螺丝同轴；
- 母排 3D 模型在板底，塑体 8.5 高、针脚高出版面 1.6mm；支撑板 1.5mm 厚、44×Ø2.5 过孔全部对齐（针脚不顶板）；
- 联合工程 `assembly/renders/assembly-g5/joint-model.FCStd` 已用真实 PCB STEP 替换载板/母排占位，其余零件沿用 G4-2 世界坐标。

## 边界

仅几何配合：机械轴未定档（无轴焊盘/走线），未生成 Gerber/CPL，未冻结、未下单；母排 3D 模型来自嘉立创 EDA 封装库（非 datasheet 原件）。
