# PCB 布局规划坐标表（B7 契约版）

来源 `mech/pcb-layout-prep.json` v2；图为 `pcb-floorplan.svg`。局部坐标 (0,0)=左下，mm。

| 区块 | 位号 | 局部矩形 [x1,x2,z1,z2] | 面 | 说明 |
|---|---|---|---|---|
| pi_header | U1 | [20.0, 30.0, 6.0, 57.0] | through | 2×20 排母 THT 51×5.1×8.5；旋转 90° 使长边沿 Z；体 x_local 22.45–27.55；P |
| esp32 | U3,C_ESP1,C_ESP2,R_EN,C_EN,R_BOOT | [0.0, 18.0, 31.5, 61.5] | front | 模组 18×25.5 天线朝上（z_local 58–66 Keepout）；U3 占 z 36–61.5，去耦件放 z |
| usb_c_power | J1,F1,D1,R_CC1,R_CC2,R_ON_PD,SW5,U8,C_CT | [0.0, 16.0, 0.0, 11.0] | back+front | USB-C 背面（−Y，对后壳开口 x_g=−17→x_local 12）；F1/D1/R_CC1/R_CC2 紧贴 V |
| buck_3v3 | C_BULK,C_IN,C_INHF,U4,L1,C_OUT1,C_OUT2,C_BST,R_FBH,R_FBL,R_EN2 | [9.0, 22.0, 12.0, 31.8] | front | 功率环最小化；L1 6×6×4.5、C_BULK Ø6.3×7.7 高件；与排母体（x≥22.45）留 ≥0.95mm |
| amp_speaker | U2,C_AMP1,C_AMP2,J4,R_MODE,U7 | [38.0, 50.0, 24.0, 34.0] | front | J4 出线到前壳 Ø28 喇叭（z_g=39，B7-D3 为星星灯让 0.5mm）；右缘 x50–58 让给 LED 链 |
| mic | U5,C_MIC,R_MIC_SD | [50.0, 56.0, 57.0, 63.0] | front | HOLD（B7-D3）：TDK 产品页确认 ICS-43434 为底部拾音孔（Bottom）；当前 side=front |
| led_chain | J5,J6,J7,J8 | [50.0, 58.0, 8.0, 32.0] | front+back | 右缘 4P 卧贴出线到前壳模组；J5/J6/J7 正面 z≈10.5/19/27.5（引脚排沿 Z，出线朝 +X）；J8 |
| debug_j9 | J9 | [0.0, 7.0, 11.0, 17.0] | back | SH1.0 对后壳/底座检修口（开口下轮定） |
| satellite_j10 | J10 | [50.0, 58.2, 38.0, 52.0] | front | 6P 出线到前壳按键卫星板（B7-D3 改为 26×14 @z_g=17.5，避开 Ø28 喇叭；J10 仍在右缘 z_ |
| boot_sw6 | SW6 | [30.0, 40.0, 60.0, 64.5] | front | BOOT 侧键在顶边操作区；避让螺丝孔 keepout（≥3mm） |
| reserved_sw1_4 | SW1,SW2,SW3,SW4 | [28.5, 43.5, 10.0, 22.0] | front | 装配轮决定：卫星板方案则 DNP（J10 出线），主板方案则占此区；不冻结 |
| mute_gate | Q1,R_G,S3 | [30.0, 40.0, 36.0, 44.0] | front | 默认静音门：R_G 上拉→Q1 导通→SD=0；S3 仅方案 B 贴装（DNP）；靠近 U2 的 SD_MODE |
| led_buffer_power | U6,S1,S2,C_U6A,C_U6B,F2,F3,C_LED1,C_LED2,C_LED3,C_LED4 | [44.0, 50.0, 8.0, 24.0] | front | U6 电平缓冲 + S1/S2 数据源选择；F2（2A hold）主 LED 保护、F3（1A hold）扩展保护；C_ |

## 安装契约

- 顶边：(23, 63)、(48, 63) M2.5 沉头（孔 Ø2.2，沉头 Ø4.5×90°），背塑料柱 Ø5×6
- 底边：插入底座槽（2.0mm vs 1.6+0.4 公差——临界，打印轮冻结）；z_local 0–2 禁器件
- 四角螺丝假设（B6 版 prep）已作废；mech_params.pcb.mount_holes 已同步
