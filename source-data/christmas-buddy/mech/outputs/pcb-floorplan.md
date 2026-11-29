# PCB 布局规划坐标表（B7 契约版）

来源 `mech/pcb-layout-prep.json` v2；图为 `pcb-floorplan.svg`。局部坐标 (0,0)=左下，mm。

| 区块 | 位号 | 局部矩形 [x1,x2,z1,z2] | 面 | 说明 |
|---|---|---|---|---|
| pi_header | U1 | [15.0, 25.0, 6.0, 57.0] | through | 2×20 排母 THT 51×5.1×8.5；Pi 反扣背面（z_local 4–34，弦长净空已在 mech PASS |
| esp32 | U3,C_ESP1,C_ESP2,R_EN,C_EN,R_BOOT | [0.0, 18.0, 36.0, 61.5] | front | 模组 25.5×18 天线朝上（z_local 61.5–66 Keepout）；C_ESP1/C_ESP2/R_EN/ |
| usb_c_power | J1,F1,D1,C_VBUS,R_ON_PD,SW5,U8,C_CT | [0.0, 12.0, 0.0, 10.0] | back+front | USB-C 背面（−Y，对后壳开口 x_g=−17,z_g=13.5）；F1/D1/C_VBUS 紧贴 VBUS；TPS |
| buck_3v3 | C_BULK,C_IN,C_INHF,U4,L1,C_OUT1,C_OUT2,C_BST,R_FBH,R_FBL,R_EN2 | [8.0, 22.0, 10.0, 30.0] | front | 功率环最小化；L1 6×6×4.5、C_BULK Ø6.3×7.7 高件避开 Pi 背面区（z_local≤34 背面无 |
| amp_speaker | U2,C_AMP1,C_AMP2,J4 | [40.0, 58.0, 24.0, 34.0] | front | J4 出线到前壳 Ø28 喇叭（z_g=38）；EP 过孔阵列；远离 mic |
| mic | U5,C_MIC,R_MIC_SD | [50.0, 56.0, 57.0, 63.0] | front | ICS-43434 底端口对声孔（声孔 x_g=24,z_g=70 → 局部 53,60）；密封垫压缩 |
| led_chain | J5,J6,J7,C_LED1,C_LED2,C_LED3 | [50.0, 58.0, 8.0, 24.0] | front | 右缘 4P 卧贴出线到前壳模组（星/眼）；J8 DNP 同位留焊盘（z_local 24–30） |
| debug_j9 | J9 | [0.0, 7.0, 9.0, 15.0] | back | SH1.0 对后壳/底座检修口（开口下轮定） |
| satellite_j10 | J10 | [50.0, 58.2, 38.0, 52.0] | front | 6P 出线到前壳按键卫星板（26×16 @z_g=52）；SW1–4 主板件与本座二选一装配 |
| boot_sw6 | SW6 | [20.0, 26.0, 60.0, 64.0] | front | BOOT 侧键在顶边操作区；避让螺丝孔 keepout（≥3mm） |
| reserved_sw1_4 | SW1,SW2,SW3,SW4 | [30.0, 44.0, 10.0, 22.0] | front | 装配轮决定：卫星板方案则 DNP（J10 出线），主板方案则占此区；不冻结 |
| star_j7_note | J7 | [50.0, 58.0, 18.0, 24.0] | front | 星星灯 4P 出线（前壳 z_g=26） |

## 安装契约

- 顶边：(23, 63)、(48, 63) M2.5 沉头（孔 Ø2.2，沉头 Ø4.5×90°），背塑料柱 Ø5×6
- 底边：插入底座槽（2.0mm vs 1.6+0.4 公差——临界，打印轮冻结）；z_local 0–2 禁器件
- 四角螺丝假设（B6 版 prep）已作废；mech_params.pcb.mount_holes 已同步
