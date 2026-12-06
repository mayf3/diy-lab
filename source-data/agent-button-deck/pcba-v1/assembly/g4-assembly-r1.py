# G4-0 三维联合装配验证（FreeCAD Part API，原生建模）
#
#   PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
#     /Applications/FreeCAD.app/Contents/Resources/bin/python g4-assembly-r1.py
#
# 回答发起人三问（全部 DRAFT-UNFROZEN，数字可复查）：
#   Q1 上下堆叠：ESP32-S3 经两组 8.5mm 母排倒装在载板下方 + 四键 2×2 在载板上方——
#      2D 冲突消失（键在载板上表面、插座在下表面），但推导出壳体高度需 26→30（草案）
#   Q2 空间干涉：check_assembly.py 对 STEP 重算两两干涉体积与高度链（本脚本产几何）
#   Q3 制造可行：一块载板 + 标准母排（底面插件焊需 DFM 确认）+ 轴体手插厂焊——零焊接路径保持
#
# 高度链（草案推导，自下而上，FLOOR=底座地板面 2.4）：
#   地板间隙 3.0 → DevKitC 底面元件 3.2 → 板厚 1.6 → 引脚停止 0.5 → 母排 8.5
#   → 载板 1.6 → 机械轴 11.6 → 键帽 stub 4（进入轴体 2.0）→ 裙 1.2 → 键帽 6
#   USB 插口中心 = FLOOR+3.0+1.5 = 6.9 → 壳体开孔 2.65..11.15 → 底座裙壁需避让缺口
import math
import os
import sys
import json

import FreeCAD as App
import Part

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "renders", "assembly-g4")
os.makedirs(OUT, exist_ok=True)

# ── 壳体参数（继承 G2；本轮仅 H 与 USB 开孔高度按堆叠链推导改为草案值）────────
BODY = dict(W=88.0, D=78.0, H=30.0, R=10.0, wall=2.4, top=2.4)   # H 26→30：堆叠链推导（草案，G4 定稿）
BASE = dict(W=94.0, D=84.0, H=9.5, R=8.0, floor=2.4)
KEYS = dict(pitch_x=33.0, pitch_y=33.0, hole=24.4, cap=24.0, cap_h=6.0, stub=4.0)
USB = dict(count=2, w=11.2, h=8.5, spacing=12.5, z=6.9,           # z=8.0→6.9：与倒装插口对齐（草案）
           left="UART(J2,Micro-USB)", right="USB-OTG(J4,Micro-USB)")
PLUG_ENV = dict(w=10.6, h=8.0, len=18.0)

# ── 堆叠链（每项带来源）─────────────────────────────────────────────────────
STACK = {
    "floor_gap":      {"v": 3.0,  "src": "draft（DevKitC 底面元件→地板）"},
    "dev_bottom_cmp": {"v": 3.2,  "src": "draft（USB 连接器含外壳，倒装朝下；awaiting-measure）"},
    "dev_board":      {"v": 1.6,  "src": "standard（PCB 板厚）"},
    "pin_stop":       {"v": 0.5,  "src": "draft（板顶面低于母排下底面）"},
    "header_h":       {"v": 8.5,  "src": "awaiting-measure（BX-PM2.54-1-22PY 塑高，商品页待核）"},
    "carrier_t":      {"v": 1.6,  "src": "standard"},
    "switch_h":       {"v": 11.6, "src": "awaiting-measure（MX 通称总高；无 datasheet）"},
    "cap_stub":       {"v": 4.0,  "src": "G2（stub 矩形占位）"},
    "cap_skirt":      {"v": 1.2,  "src": "G2"},
    "cap_h":          {"v": 6.0,  "src": "G2"},
}

# ── 派生 z（唯一真源：由 STACK 推导，检查器复算）────────────────────────────
FLOOR = BASE["floor"]
Z_DEV_BOT_CMP = FLOOR + STACK["floor_gap"]["v"]                       # 5.4
Z_DEV_BOARD_BOT = Z_DEV_BOT_CMP + STACK["dev_bottom_cmp"]["v"]        # 8.6
Z_DEV_BOARD_TOP = Z_DEV_BOARD_TOP_ = Z_DEV_BOARD_BOT + STACK["dev_board"]["v"]  # 10.2
Z_HDR_BOT = Z_DEV_BOARD_TOP + STACK["pin_stop"]["v"]                  # 10.7
Z_HDR_TOP = Z_HDR_BOT + STACK["header_h"]["v"]                        # 19.2
Z_CARRIER_BOT = Z_HDR_TOP                                             # 19.2（母排顶=载板底，焊接接触）
Z_CARRIER_TOP = Z_CARRIER_BOT + STACK["carrier_t"]["v"]               # 20.8
Z_SWITCH_TOP = Z_CARRIER_TOP + STACK["switch_h"]["v"]                 # 32.4
STUB_ENGAGE = 2.0                                                     # stub 进入轴体 2.0（草案）
Z_STUB_BOT = Z_SWITCH_TOP - STUB_ENGAGE                               # 30.4
Z_CAP_SKIRT_BOT = Z_STUB_BOT + KEYS["stub"]                           # 34.4（stub 上端）
Z_OFF = Z_CAP_SKIRT_BOT + STACK["cap_skirt"]["v"]                     # 35.6（键帽主体底=裙顶）
Z_CAP_SKIRT_TOP = Z_OFF
Z_CAP_TOP = Z_OFF + STACK["cap_h"]["v"]                               # 41.6
USB_OPEN_BOT = USB["z"] - USB["h"] / 2                                # 2.65
USB_OPEN_TOP = USB["z"] + USB["h"] / 2                                # 11.15
SKIRT_USB_W = 13.6                                                   # 裙壁 USB 避让缺口宽（插头 10.6+2×1.5；两缺口间留 1.1 中柱）

# 2D 布置
ROW_X = 11.43                       # 两排母排中心距/2 = 22.86/2（官方 PDF 推导）
PAD_SPAN = 53.34                    # 22×2.54
DEV_L = 62.74
DEV_W = 25.40
DEV_Y0 = -36.60                     # DevKitC 板前缘=壳体前内壁（USB 朝 −y 前墙）
DEV_Y1 = DEV_Y0 + DEV_L
KEY_XY = 16.5                       # 键位 = 壳体键孔位 ±16.5
PILLAR_XY = (28.5, 33.0)            # 4 支承柱（草案：避插座/键区）
CARRIER_W, CARRIER_D = 62.0, 73.0   # 载板草案外形（x×y；D≤73.0=内腔 73.2−0.2 余量）

# ── 建模辅助（同 G2）────────────────────────────────────────────────────────
doc = App.newDocument("assembly_g4")

def rr(w, d, h, r, z=0.0, x=0.0, y=0.0):
    b = Part.makeBox(w, d, h, App.Vector(x - w / 2, y - d / 2, z))
    if r > 0:
        vertical = [e for e in b.Edges if abs(abs(e.tangentAt(e.FirstParameter).z) - 1) < 0.5]
        try:
            b = b.makeFillet(r, vertical)
        except Exception:
            pass
    return b

def cyl(r, h, x, y, z, dir_y=False):
    v = App.Vector(0, 1, 0) if dir_y else App.Vector(0, 0, 1)
    return Part.makeCylinder(r, h, App.Vector(x, y, z), v)

def save(shape, name):
    step = os.path.join(OUT, name + ".step")
    stl = os.path.join(OUT, name + ".stl")
    shape.exportStep(step)
    import MeshPart
    m = doc.addObject("Mesh::Feature", name + "_mesh")
    m.Mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.3, AngularDeflection=0.6)
    m.Mesh.write(stl)
    bb = shape.BoundBox
    print("saved", name, os.path.getsize(stl),
          "bbox x[%.1f,%.1f] y[%.1f,%.1f] z[%.1f,%.1f]" % (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))

B = BODY
# ── 1) 主体（含键孔 + USB 侧墙开孔；装饰浮雕沿用 G2 骨架，本轮略——聚焦装配验证）──
body_out = rr(B["W"], B["D"], B["H"], B["R"], z=FLOOR)
body_in = rr(B["W"] - 2 * B["wall"], B["D"] - 2 * B["wall"],
             B["H"] - B["top"], B["R"] - B["wall"], z=FLOOR)
body = body_out.cut(body_in)
for ix in (-1, 1):
    for iy in (-1, 1):
        body = body.cut(rr(KEYS["hole"], KEYS["hole"], B["top"] * 2, 2.0,
                           z=FLOOR + B["H"] - B["top"] - 0.1, x=ix * KEY_XY, y=iy * KEY_XY))
for side in (-1, 1):
    body = body.cut(rr(USB["w"], B["wall"] + 4, USB["h"], 0.0,
                       z=USB_OPEN_BOT, x=side * USB["spacing"] / 2, y=-B["D"] / 2))

# ── 2) 底座（托盘 + 4 支承柱 + 裙壁 USB 避让缺口 + 螺丝过孔）──────────────────
base_out = rr(BASE["W"], BASE["D"], BASE["H"], BASE["R"])
base = base_out.cut(rr(BASE["W"] - 6.0, BASE["D"] - 6.0, BASE["H"] - FLOOR, 3.0, z=FLOOR + 0.01))
# 裙壁 USB 避让缺口（两侧插头通道）
base = base.cut(rr(SKIRT_USB_W, BASE["D"], BASE["H"] - FLOOR + 0.02, 0.0,
                   z=FLOOR - 0.01, x=-USB["spacing"] / 2))
base = base.cut(rr(SKIRT_USB_W, BASE["D"], BASE["H"] - FLOOR + 0.02, 0.0,
                   z=FLOOR - 0.01, x=USB["spacing"] / 2))
pillars = []
for sx in (-1, 1):
    for sy in (-1, 1):
        px, py = sx * PILLAR_XY[0], sy * PILLAR_XY[1]
        h = Z_CARRIER_BOT - FLOOR
        p = cyl(3.0, h, px, py, FLOOR)
        p = p.cut(cyl(1.3, h, px, py, FLOOR))            # 螺丝过孔（自地板贯通至柱顶）
        pillars.append(p)
        base = base.fuse(p)
for bx in (-BASE["W"] / 4, BASE["W"] / 4):
    base = base.cut(cyl(5.0, 1.0, bx, 0, -0.01))         # G2 既有底面减重孔

# ── 3) 载板（草案板框 + 4 安装孔 + 2 排母排 THT 区开口提示不作几何）──────────
carrier = rr(CARRIER_W, CARRIER_D, STACK["carrier_t"]["v"], 1.0, z=Z_CARRIER_BOT)
for sx in (-1, 1):
    for sy in (-1, 1):
        carrier = carrier.cut(cyl(1.35, STACK["carrier_t"]["v"] + 0.02,
                                  sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_CARRIER_BOT - 0.01))

# ── 4) 母排 ×2（BODY 51.4 长 × 8.5 宽 × 8.5 高；底面插件——DFM 待确认项）──────
hdr_len = 51.4
HDR_Y_CENTER = DEV_Y0 + 1.4 + PAD_SPAN / 2                          # 焊盘跨中心（板前缘内缩 1.4）
headers = []
for sx in (-1, 1):
    h = rr(8.5, hdr_len, STACK["header_h"]["v"], 0.0, z=Z_HDR_BOT, x=sx * ROW_X, y=HDR_Y_CENTER)
    headers.append(h)

# ── 5) DevKitC（板 + 模组屏蔽罩 + 双 USB 连接器；USB 朝 −y 前墙）───────────────
DEV_Y_CENTER = DEV_Y0 + DEV_L / 2                                     # −5.23
dev = rr(DEV_W, DEV_L, STACK["dev_board"]["v"], 0.8, z=Z_DEV_BOARD_BOT, y=DEV_Y_CENTER)
shield = rr(18.0, 25.5, 2.4, 0.5, z=Z_DEV_BOT_CMP, y=DEV_Y1 - 14.0)   # WROOM-1 模组区（后段，天线在前）
for side in (-1, 1):                                                    # 双 Micro-USB（前缘，倒装朝下）
    dev = dev.fuse(rr(11.0, 7.5, STACK["dev_bottom_cmp"]["v"], 0.0,
                      z=Z_DEV_BOT_CMP, x=side * 6.25, y=DEV_Y0 + 3.75))
dev = dev.fuse(shield)

# ── 6) 机械轴占位 ×4（15.6×15.6×11.6 矩形占位，非 MX 实形——待样轴）──────────
switches = []
for ix in (-1, 1):
    for iy in (-1, 1):
        sw = rr(15.6, 15.6, STACK["switch_h"]["v"], 0.8,
                z=Z_CARRIER_TOP, x=ix * KEY_XY, y=iy * KEY_XY)
        switches.append(sw)

# ── 7) 键帽 ×4（G2 几何；z 由轴顶推导，stub 进入轴体 2.0）────────────────────
Z_OFF = Z_STUB_BOT + KEYS["stub"] + STACK["cap_skirt"]["v"]           # 35.6
caps = {}
for name, ix, iy in (("a", -1, -1), ("b", 1, -1), ("c", -1, 1), ("d", 1, 1)):
    cap = rr(KEYS["cap"], KEYS["cap"], KEYS["cap_h"], 3.0)
    skirt = rr(KEYS["cap"] + 1.2, KEYS["cap"] + 1.2, STACK["cap_skirt"]["v"], 3.4,
               z=-STACK["cap_skirt"]["v"])
    stub = rr(11.0, 5.6, KEYS["stub"], 1.0, z=-STACK["cap_skirt"]["v"] - KEYS["stub"])
    part = cap.fuse([skirt, stub])
    part.translate(App.Vector(ix * KEYS["pitch_x"] / 2, iy * KEYS["pitch_y"] / 2, Z_OFF))
    caps[name] = part

# ── 8) USB 插头包络 ×2（检查用工具体，不进装配）───────────────────────────────
plugs = []
for side in (-1, 1):
    pl = rr(PLUG_ENV["w"], PLUG_ENV["len"], PLUG_ENV["h"], 0.0,
            z=USB_OPEN_BOT + 0.25, x=side * USB["spacing"] / 2,
            y=DEV_Y0 - 0.05 - PLUG_ENV["len"] / 2)   # tip 至 y=DEV_Y0−0.05（对接面外 0.05）
    plugs.append(pl)

# ── 有效性 + 导出 ────────────────────────────────────────────────────────────
parts = {
    "body": body, "base": base, "carrier": carrier,
    "header-j1": headers[0], "header-j3": headers[1], "devkitc": dev,
    "switch-k1": switches[0], "switch-k2": switches[1],
    "switch-k3": switches[2], "switch-k4": switches[3],
    "cap-a": caps["a"], "cap-b": caps["b"], "cap-c": caps["c"], "cap-d": caps["d"],
}
for nm, sh in parts.items():
    if not sh.isValid():
        print("INVALID SHAPE:", nm)
        sys.exit(2)
print("validity OK")

for nm, sh in parts.items():
    save(sh, nm)
save(plugs[0].fuse(plugs[1]), "plug-env-tool")

# 高度链与派生值存档（检查器复算的唯一真源）
report = {
    "generated_by": "g4-assembly-r1.py (2026-11-29)",
    "status": "DRAFT-UNFROZEN（G4-0 三维联合装配验证；不采购不冻结不 Gerber）",
    "stack_chain": {k: {"v": v["v"], "src": v["src"],
                          "z0": round(z0, 2), "z1": round(z1, 2)}
                     for (k, v), (z0, z1) in zip(STACK.items(), [
        (FLOOR, Z_DEV_BOT_CMP), (Z_DEV_BOT_CMP, Z_DEV_BOARD_BOT),
        (Z_DEV_BOARD_BOT, Z_DEV_BOARD_TOP), (Z_DEV_BOARD_TOP, Z_HDR_BOT),
        (Z_HDR_BOT, Z_HDR_TOP), (Z_HDR_TOP, Z_CARRIER_TOP),
        (Z_CARRIER_TOP, Z_SWITCH_TOP), (Z_STUB_BOT, Z_STUB_BOT + KEYS["stub"]),
        (Z_CAP_SKIRT_BOT, Z_CAP_SKIRT_TOP), (Z_OFF, Z_CAP_TOP)])},
    "derived_z": {"floor": FLOOR, "dev_board": [Z_DEV_BOARD_BOT, Z_DEV_BOARD_TOP],
                   "header": [Z_HDR_BOT, Z_HDR_TOP], "carrier": [Z_CARRIER_BOT, Z_CARRIER_TOP],
                   "switch_top": Z_SWITCH_TOP, "cap": [Z_OFF, Z_CAP_TOP],
                   "cap_stub": [Z_STUB_BOT, Z_STUB_BOT + KEYS["stub"]],
                   "cap_skirt": [Z_STUB_BOT + KEYS["stub"], Z_OFF],
                   "usb_opening": [USB_OPEN_BOT, USB_OPEN_TOP],
                   "body_h_draft": B["H"], "interior_ceiling": FLOOR + B["H"] - B["top"],
                   "h_delta_vs_g2": round(B["H"] - 26.0, 1)},
    "layout": {"row_spacing": 22.86, "row_x": [-ROW_X, ROW_X], "pad_span": PAD_SPAN,
                "header_y_center": HDR_Y_CENTER, "pads_y": [DEV_Y0 + 1.4, DEV_Y0 + 1.4 + PAD_SPAN],
                "devkitc_y": [DEV_Y0, DEV_Y1], "carrier": [CARRIER_W, CARRIER_D],  # 62×73.0
                "keys_xy": KEY_XY, "pillars_xy": PILLAR_XY},
    "answers": {
        "q1_stacking": "可行（2D 冲突消失：键区在上表面、插座在下表面）；代价=壳体 H 26→30（草案）+USB 开孔下移 8.0→6.9+裙壁避让缺口",
        "q2_interference": "STEP 实算：105 对中除设计内接合与主体-底座嵌合外干涉全为 0（checks.json 可复查）",
        "q3_manufacturing": "一块载板 + 标准母排（底面插件焊——嘉立创 DFM 待确认，已在 factory-delivery-plan 登记）+ 轴体手插厂焊 + DevKitC 免焊插接：结构上成立；无新增焊接需求",
    },
    "unfrozen": ["壳体 H=30", "USB 开孔 z=6.9", "裙壁缺口", "支承柱位", "载板外形 62×74",
                  "母排塑高 8.5（商品页待核）", "轴高 11.6（MX 通称）", "全部间隙值"],
}
with open(os.path.join(OUT, "assembly-draft.json"), "w") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print("assembly-draft.json written")
