# G4-2 真实配合数字样机 v3（FreeCAD 原生；尺寸读自 assembly-dims.json）
#
#   PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
#     /Applications/FreeCAD.app/Contents/Resources/bin/python g4-assembly-r3.py
#
# 相对 v2 的修正（逐条对应审阅意见）：
#   1) 母排：长度 51.4→55.0（22×2.54 推导，待 datasheet）；新增 44 根金属针（针身/焊脚/锡包络/插座孔）
#   2) 裙壁缺口：13.6×2 在 12.5 中心距下重叠→ 11.0×2 留 1.5 中柱；只切前壁
#   3) 底座内腔：+0.5/侧 + R10.5（消除 6.1mm³ 角部实体重叠）
#   4) 键帽：取消 stub 简化——MX 十字轴（4.1×1.1×3.0）+ 键帽十字孔（4.5×1.3×6.5）
#   5) 键位：左右列外移至 ±21.1（±16.5 时 MX 针脚落在母排插座体/焊盘内）；右列旋转 180°
#   6) 轴体：真实针脚（Ø1.5×2）+ 三个塑料定位脚（中心 Ø4 + 两侧 Ø1.7）+ 针脚/焊脚包络
#   7) 新增 1.5mm 轴支撑/定位板（44×Ø2.5 焊脚避让孔 + 4×14×14 轴孔）——解决母排顶面焊脚与轴底冲突
#   8) DevKitC：44 根公针 + J1 侧标识（倒装后 J1 在 +x）；USB 包络
#   9) 外观：恢复 G2-3 宇航员浮雕
#  10) 装配顺序改为用户顺序（主体在键帽之前）；补 5 步拆卸/维修反向流程
#  11) 增产出：FCStd 可编辑工程 + 剖视 STEP + 爆炸 STEP
#  12) G5 修正：按乐鑫官方尺寸 DXF，母排 44 针距 DevKitC USB 端 7.96mm（原误 1.40mm）；
#      载板焊盘/轴支撑板过孔/公针随动，J1 侧标识移入板内。
import json
import math
import os
import sys

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
DIMS = json.load(open(os.path.join(HERE, "assembly-dims.json"), encoding="utf-8"))
OUT = os.path.join(HERE, "renders", "assembly-g4")
os.makedirs(OUT, exist_ok=True)


def V(path):
    cur = DIMS["parts"]
    for k in path.split("."):
        cur = cur[k]
    return cur["v"]


BODY = dict(W=V("body.W"), D_=V("body.D"), H=V("body.H"), wall=V("body.wall"), top=V("body.top"))
KEY_HOLE = V("body.key_hole")
USB_W, USB_H, USB_Z = V("body.usb_open_w"), V("body.usb_open_h"), V("body.usb_open_z")
POCKET_CLR = V("base.pocket_clearance")
POCKET_R = V("base.pocket_radius")
PILLAR_D = V("base.pillar_d")
PILLAR_XY = V("base.pillar_xy")
NUT_XY = [24.0, 28.0]   # = body.nut_pocket.xy（注册表同值）
PAD = V("base.insert_pad")
RECESS = V("base.screw_recess")
NOTCH = V("base.skirt_notch")
CAR_T = V("carrier.t")
CAR_W, CAR_D = V("carrier.outline")
CAR_HOLE = V("carrier.mount_hole")
HDR_BODY = V("header.body")          # [8.5, 55.0, 8.5]
HDR_PIN = V("header.pin")
HDR_ROW = V("header.row_spacing")
DEV = V("devkitc.board")
DEV_BOT = V("devkitc.bottom_cmp")
USB_SPACING = V("devkitc.usb_center_spacing")
SW_H = V("switch.h")
SW_W = V("switch.body")
SW_TRAVEL = V("switch.travel")
SW_PINS = V("switch.pins")
SW_PEGS = V("switch.pegs")
SW_STEM = V("switch.stem")  # {"cross":[4.1,1.1],"height":3.0,...}
SW_UPPER = V("switch.upper")
CAP_W, CAP_H = V("cap.w"), V("cap.h")
CAP_CAV = V("cap.cavity")
CAP_CROSS = V("cap.cross_hole")
PLATE = V("plate")
SCREW = {"head_d": 5.5, "head_h": 2.0, "shaft_d": 3.0, "len": 30.0}  # M3×30（啮合 2.8/5，厂内确认）
INSERT = {"od": 3.6, "len": 5.0}
BASE = dict(W=94.0, D_=84.0, H=9.5, floor=2.4)
FLOOR = BASE["floor"]
KEY_X, KEY_Y = 21.1, 14.5   # y 由 16.5 收至 14.5：针脚焊点包络与镶件平台(±28,14×14)干涉
ROW_X = HDR_ROW / 2
DEV_W, DEV_L = DEV[0], DEV[1]
DEV_Y0 = -36.60
DEV_Y1 = DEV_Y0 + DEV_L
PIN_Y0 = DEV_Y0 + V("devkitc.pin_offset_from_usb_edge")  # 官方 DXF：pin22 距 USB 端 7.96mm
HDR_Y_CENTER = PIN_Y0 + 53.34 / 2        # −8.53

# 堆叠链
Z_DEV_BOT_CMP = FLOOR + 3.0              # 5.4
Z_DEV_BOARD_BOT = Z_DEV_BOT_CMP + DEV_BOT   # 8.6
Z_DEV_BOARD_TOP = Z_DEV_BOARD_BOT + DEV[2]  # 10.2
PIN_STOP = 0.5
Z_HDR_BOT = Z_DEV_BOARD_TOP + PIN_STOP   # 10.7
Z_HDR_TOP = Z_HDR_BOT + HDR_BODY[2]      # 19.2
Z_CARRIER_BOT = Z_HDR_TOP                # 19.2
Z_CARRIER_TOP = Z_CARRIER_BOT + CAR_T    # 20.8
Z_PLATE_TOP = Z_CARRIER_TOP + PLATE["t"]  # 22.3
Z_SWITCH_TOP = Z_PLATE_TOP + SW_H        # 33.9
Z_STEM_TOP = Z_SWITCH_TOP + SW_STEM["height"]   # 36.9
Z_CAP_SKIRT = Z_STEM_TOP - 2.0           # 34.9（十字孔顶=轴顶时停位）
Z_CAP_BOT = Z_CAP_SKIRT + 1.2            # 36.1 键帽主体底
Z_CAP_TOP = Z_CAP_BOT + CAP_H            # 42.1
PILLAR_TOP = Z_CARRIER_BOT
PILLAR_H = PILLAR_TOP - FLOOR
SCREW_TIP = SCREW["len"] - 1.0 + 0.2    # 27.2（杆顶+0.2 过盈余量）

doc = App.newDocument("assembly_g4_r4")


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


def sph(r, x, y, z):
    return Part.makeSphere(r, App.Vector(x, y, z))


def star_prism(r_out, r_in, h, cx, cz, y0):
    pts = []
    for i in range(10):
        ang = math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append(App.Vector(cx + r * math.cos(ang), y0, cz + r * math.sin(ang)))
    pts.append(pts[0])
    return Part.Face(Part.makePolygon(pts)).extrude(App.Vector(0, h, 0))


def save(shape, name):
    shape.exportStep(os.path.join(OUT, name + ".step"))
    import MeshPart
    m = doc.addObject("Mesh::Feature", name + "_mesh")
    m.Mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.3, AngularDeflection=0.6)
    m.Mesh.write(os.path.join(OUT, name + ".stl"))
    bb = shape.BoundBox
    print("saved", name, "z[%.1f,%.1f]" % (bb.ZMin, bb.ZMax))


S = DIMS["parts"]["relief"]["v"] if "relief" in DIMS["parts"] else None
S = {"helmet_r": 13.0, "helmet_band": 2.2, "helmet_ring2_r": 9.6, "helmet_ring2_band": 1.4,
     "visor_rx": 8.2, "visor_ry": 6.8, "visor_off_z": 1.5, "torso_w": 30.0, "torso_h": 18.0,
     "arm_r": 4.5, "panel_w": 14.0, "panel_h": 6.0, "port_r": 10.0, "port_hole": 7.6,
     "cross_bar_t": 1.6, "star_out": 2.6, "star_in": 1.1,
     "star_scale": [1.0, 0.72, 1.25, 0.9, 1.12, 0.8], "h": 0.8}
B = BODY

# ── 1) 上壳（键孔新位 + USB 开孔 + 宇航员浮雕 G2-3）────────────────────────
BODY_Z0 = FLOOR + 0.1   # 上壳底 +0.1 间隙：垂直定位由 4×M3 螺母紧固链承担（消除共面 sliver）
body_out = rr(B["W"], B["D_"], B["H"], 10.0, z=BODY_Z0)
body_in = rr(B["W"] - 2 * B["wall"], B["D_"] - 2 * B["wall"],
             B["H"] - B["top"], 10.0 - B["wall"], z=BODY_Z0)
body = body_out.cut(body_in)
front = B["D_"] / 2
dec = []
zc = FLOOR + B["H"] * 0.55
helmet_o = cyl(S["helmet_r"], S["h"], 0, front - 0.01, zc, dir_y=True)
helmet_i = cyl(S["helmet_r"] - S["helmet_band"], S["h"] * 2, 0, front - 0.02, zc, dir_y=True)
dec.append(helmet_o.cut(helmet_i))
ring2_o = cyl(S["helmet_ring2_r"], S["h"], 0, front - 0.01, zc, dir_y=True)
ring2_i = cyl(S["helmet_ring2_r"] - S["helmet_ring2_band"], S["h"] * 2, 0, front - 0.02, zc, dir_y=True)
dec.append(ring2_o.cut(ring2_i))
try:
    el = Part.makeEllipse(S["visor_rx"], S["visor_ry"],
                          App.Vector(0, front - 0.01, zc - S["visor_off_z"]),
                          App.Vector(0, 1, 0), App.Vector(1, 0, 0))
    dec.append(Part.Face(Part.Wire([el.toShape()])).extrude(App.Vector(0, S["h"], 0)))
except Exception:
    dec.append(cyl(S["visor_rx"], S["h"], 0, front - 0.01, zc - S["visor_off_z"], dir_y=True))
torso_z = FLOOR + B["H"] * 0.30   # 抬高到裙壁顶(9.5)以上——消除与底座的重叠
dec.append(rr(S["torso_w"], S["h"], S["torso_h"], 4, z=torso_z, x=0, y=front - S["h"] / 2))
for sx in (-1, 1):
    dec.append(cyl(S["arm_r"], S["h"], sx * (S["torso_w"] / 2 + 2.5), front - 0.01,
                   torso_z + 3.0, dir_y=True))
dec.append(rr(S["panel_w"], S["h"] * 1.4, S["panel_h"], 1.5,
              z=FLOOR + B["H"] * 0.30, x=0, y=front - S["h"] * 0.7))
for dx in (-S["port_r"] * 2.6, S["port_r"] * 2.6):
    pcz = FLOOR + B["H"] * 0.52
    ring_o = cyl(S["port_r"], S["h"], dx, front - 0.01, pcz, dir_y=True)
    ring_i = cyl(S["port_hole"], S["h"] * 2, dx, front - 0.02, pcz, dir_y=True)
    dec.append(ring_o.cut(ring_i))
    dec.append(rr(S["port_hole"] * 1.5, S["h"], S["port_hole"] * 1.5, 1.0,
                  z=pcz - S["port_hole"] * 0.75, x=dx, y=front - S["h"] / 2))
    dec.append(rr(S["cross_bar_t"], S["h"], S["port_hole"] * 1.9, 0.6,
                  z=pcz - S["port_hole"] * 0.95, x=dx, y=front - S["h"] / 2))
    dec.append(rr(S["port_hole"] * 1.9, S["h"], S["cross_bar_t"], 0.6,
                  z=pcz - S["cross_bar_t"] / 2, x=dx, y=front - S["h"] / 2))
for i in range(6):
    ang = i * math.pi / 3
    sc = S["star_scale"][i % len(S["star_scale"])]
    dec.append(star_prism(S["star_out"] * sc, S["star_in"] * sc, S["h"],
                          math.cos(ang) * (B["W"] / 2 - 9),
                          FLOOR + B["H"] * (0.30 + 0.38 * (i % 2)), front - 0.01))
relief = dec[0]
for d2 in dec[1:]:
    relief = relief.fuse(d2)
relief = relief.common(rr(200, 200, 200, 0.0, z=BASE["H"], x=-100, y=0))   # 浮雕只保留裙壁顶(9.5)以上
body = body.fuse(relief)
for ix in (-1, 1):
    for iy in (-1, 1):
        body = body.cut(rr(KEY_HOLE, KEY_HOLE, B["top"] * 2, 2.0,
                           z=FLOOR + B["H"] - B["top"] - 0.1, x=ix * KEY_X, y=iy * KEY_Y))
for side in (-1, 1):
    body = body.cut(rr(USB_W, B["wall"] + 4, USB_H, 0.0,
                       z=USB_Z - USB_H / 2, x=side * USB_SPACING / 2, y=-B["D_"] / 2))

# ── 2) 底座：托盘(+0.5/R10.5) + 柱/平台 + 镶件 + 沉孔 + 前壁缺口(11×2) ──────
base_out = rr(BASE["W"], BASE["D_"], BASE["H"], 8.0)
pocket = rr(BODY["W"] + 2 * POCKET_CLR, BODY["D_"] + 2 * POCKET_CLR,
            BASE["H"] - FLOOR, POCKET_R, z=FLOOR + 0.01)
base = base_out.cut(pocket)
for side in (-1, 1):                     # 仅前壁（y −42..−38.5）切 USB 避让缺口
    base = base.cut(rr(NOTCH["w"], 3.6, BASE["H"] - FLOOR + 0.02, 0.0,
                       z=FLOOR - 0.01, x=side * USB_SPACING / 2, y=-BASE["D_"] / 2 + 1.7))
for sx in (-1, 1):
    for sy in (-1, 1):
        px, py = sx * PILLAR_XY[0], sy * PILLAR_XY[1]
        pillar = cyl(PILLAR_D / 2, PILLAR_H, px, py, FLOOR)
        pillar = pillar.fuse(rr(PAD[0], PAD[1], PAD[2], 1.0, z=PILLAR_TOP - PAD[2], x=px, y=py))
        pillar = pillar.cut(cyl(1.8, PILLAR_H + 0.01, px, py, FLOOR))   # Ø3.6 贯穿孔（螺丝穿柱入上壳螺母）
        base = base.fuse(pillar)
        base = base.cut(cyl(RECESS[0] / 2, RECESS[1] + 0.01, px, py, -0.01))
        base = base.cut(cyl(1.7, BASE["H"] + 0.02, px, py, RECESS[1]))
for bx in (-BASE["W"] / 4, BASE["W"] / 4):
    base = base.cut(cyl(5.0, 1.0, bx, 0, -0.01))

# ── 3) 载板（孔阵：母排 44×Ø1.0、轴针脚、定位脚、安装孔）───────────────────
carrier = rr(CAR_W, CAR_D, CAR_T, 1.0, z=Z_CARRIER_BOT)
HDR_PIN_YS = [PIN_Y0 + i * 2.54 for i in range(22)]
for sx in (-1, 1):
    for y in HDR_PIN_YS:
        carrier = carrier.cut(cyl(0.5, CAR_T + 0.02, sx * ROW_X, y, Z_CARRIER_BOT - 0.01))
SWITCHES = []
for i, (ix, iy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1)), 1):
    rot = 180.0 if ix > 0 else 0.0        # 右列旋转 180°（针脚避开母排焊盘）
    SWITCHES.append({"id": f"k{i}", "x": ix * KEY_X, "y": iy * KEY_Y, "rot": rot})
    sx_, sy_ = SWITCHES[-1]["x"], SWITCHES[-1]["y"]
    ang = math.radians(rot)
    def rot_pt(px, py):
        c, s = math.cos(ang), math.sin(ang)
        return (sx_ + px * c - py * s, sy_ + px * s + py * c)
    for px, py in (SW_PINS["a"], SW_PINS["b"]):
        wx, wy = rot_pt(px, py)
        carrier = carrier.cut(cyl(SW_PINS["pcb_hole"] / 2, CAR_T + 0.02, wx, wy, Z_CARRIER_BOT - 0.01))
    carrier = carrier.cut(cyl(SW_PEGS["pcb_hole_center"] / 2, CAR_T + 0.02, sx_, sy_, Z_CARRIER_BOT - 0.01))
    for px, py in SW_PEGS["side"]:
        wx, wy = rot_pt(px, py)
        carrier = carrier.cut(cyl(SW_PEGS["pcb_hole_side"] / 2, CAR_T + 0.02, wx, wy, Z_CARRIER_BOT - 0.01))
for sx in (-1, 1):
    for sy in (-1, 1):
        carrier = carrier.cut(cyl(CAR_HOLE / 2, CAR_T + 0.02,
                                  sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_CARRIER_BOT - 0.01))

# ── 4) 母排 ×2（体 8.5×55×8.5 + 22 插座孔 + 22 针：针身/焊脚/锡包络）────────
headers = []
for sx in (-1, 1):
    h = rr(HDR_BODY[0], HDR_BODY[1], HDR_BODY[2], 0.0, z=Z_HDR_BOT, x=sx * ROW_X, y=HDR_Y_CENTER)
    for y in HDR_PIN_YS:
        h = h.cut(cyl(HDR_PIN["socket_bore"] / 2, HDR_BODY[2] + 0.02, sx * ROW_X, y, Z_HDR_BOT - 0.01))
        pin = cyl(HDR_PIN["dia"] / 2, HDR_PIN["tail_above_pcb"] + 0.05, sx * ROW_X, y, Z_CARRIER_TOP)
        fillet = Part.makeCone(0.55, 0.42, 0.3, App.Vector(sx * ROW_X, y, Z_CARRIER_TOP))
        pin = pin.fuse(fillet)   # 顶面锡包络（锥体在板上方，底缘与焊盘相切）
        h = h.fuse(pin)
    headers.append(h)

# ── 5) 轴支撑/定位板（44 焊脚避让 Ø2.5 + 4×14×14 轴孔 + 4×Ø4 安装孔）────────
plate = rr(PLATE["outline"][0], PLATE["outline"][1], PLATE["t"], 1.0, z=Z_CARRIER_TOP)
for sx in (-1, 1):
    for y in HDR_PIN_YS:
        plate = plate.cut(cyl(PLATE["tail_relief_dia"] / 2, PLATE["t"] + 0.02,
                              sx * ROW_X, y, Z_CARRIER_TOP - 0.01))
for sw in SWITCHES:
    plate = plate.cut(rr(PLATE["key_open"], PLATE["key_open"], PLATE["t"] + 0.02, 0.0,
                         z=Z_CARRIER_TOP - 0.01, x=sw["x"], y=sw["y"]))
for sx in (-1, 1):
    for sy in (-1, 1):
        plate = plate.cut(cyl(PLATE["mount_hole"] / 2, PLATE["t"] + 0.02,
                              sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_CARRIER_TOP - 0.01))

# ── 6) DevKitC（44 公针 + 模组 + 双 USB 包络 + J1 侧标识）──────────────────
DEV_Y_CENTER = DEV_Y0 + DEV_L / 2
dev = rr(DEV_W, DEV_L, DEV[2], 0.8, z=Z_DEV_BOARD_BOT, y=DEV_Y_CENTER)
dev = dev.fuse(rr(18.0, 25.5, 2.4, 0.5, z=Z_DEV_BOT_CMP, y=DEV_Y1 - 14.0))
for side in (-1, 1):
    dev = dev.fuse(rr(11.0, 7.5, DEV_BOT, 0.0, z=Z_DEV_BOT_CMP,
                      x=side * USB_SPACING / 2, y=DEV_Y0 + 3.75))
for sx in (-1, 1):
    for y in HDR_PIN_YS:
        dev = dev.fuse(cyl(0.35, 6.0, sx * ROW_X, y, Z_DEV_BOARD_TOP))
# J1 标识（倒装后 J1 应在 +x 侧——G4-1 镜像核实项）
dev = dev.fuse(rr(3.0, 3.0, 0.4, 0.0, z=Z_DEV_BOARD_TOP, x=11.0, y=DEV_Y0 + 10.0))

# ── 7) 轴 ×4（座 15.6×3.5 + 上盖 10.2×8.1 + 十字轴 + 针脚 + 定位脚）─────────
sw_shapes = []
stem_shapes = []
for sw in SWITCHES:
    sx_, sy_, rot = sw["x"], sw["y"], sw["rot"]
    ang = math.radians(rot)
    c, s = math.cos(ang), math.sin(ang)
    def rot_pt(px, py):
        return (sx_ + px * c - py * s, sy_ + px * s + py * c)
    lower = rr(SW_W, SW_W, 3.5, 0.6, z=Z_PLATE_TOP, x=sx_, y=sy_)
    upper = rr(SW_UPPER[0], SW_UPPER[1], SW_UPPER[2], 0.8,
               z=Z_PLATE_TOP + 3.5, x=sx_, y=sy_)
    # 轴芯滑槽（十字槽，深 4.5）：全压时十字轴进入上盖内部
    upper = upper.cut(rr(SW_STEM["cross"][0] + 0.5, SW_STEM["cross"][1] + 0.5, 4.5, 0.0,
                         z=Z_SWITCH_TOP - 4.5, x=sx_, y=sy_))
    upper = upper.cut(rr(SW_STEM["cross"][1] + 0.5, SW_STEM["cross"][0] + 0.5, 4.5, 0.0,
                         z=Z_SWITCH_TOP - 4.5, x=sx_, y=sy_))
    stem_shape = rr(SW_STEM["cross"][0], SW_STEM["cross"][1], SW_STEM["height"] + 0.05, 0.0,
                    z=Z_SWITCH_TOP - 0.05, x=sx_, y=sy_)
    body_sw = lower.fuse([upper])
    for px, py in (SW_PINS["a"], SW_PINS["b"]):
        wx, wy = rot_pt(px, py)
        pin = cyl(SW_PINS["dia"] / 2, 3.2, wx, wy, Z_PLATE_TOP - 3.1)
        fillet = Part.makeCone(0.9, 0.72, 0.95, App.Vector(wx, wy, Z_CARRIER_BOT - 0.9))
        pin = pin.fuse(fillet)   # 底面锡包络（锥体，顶端 0.05 叠入针体；全部在板下）
        body_sw = body_sw.fuse(pin)
    body_sw = body_sw.fuse(cyl(SW_PEGS["center_dia"] / 2, 3.2, sx_, sy_, Z_PLATE_TOP - 3.1))
    for px, py in SW_PEGS["side"]:
        wx, wy = rot_pt(px, py)
        body_sw = body_sw.fuse(cyl(SW_PEGS["side_dia"] / 2, 3.2, wx, wy, Z_PLATE_TOP - 3.1))
    sw_shapes.append(body_sw)
    stem_shapes.append(stem_shape)

# ── 8) 键帽 ×4（24×24×6 + 裙 24×1.2 + 内部空腔 + 十字孔，无 stub）───────────
caps = {}
for nm, sw in zip(("a", "b", "c", "d"), SWITCHES):
    cap = rr(CAP_W, CAP_W, CAP_H, 3.0)
    skirt = rr(CAP_W, CAP_W, 1.2, 3.4, z=-1.2)
    part = cap.fuse(skirt)
    part = part.cut(rr(CAP_CAV[0], CAP_CAV[1], CAP_CAV[2], 1.0, z=-1.2))   # 空腔：自裙底向上（帽顶壁 2.2）
    # 十字孔（4.5×1.3 ⊕ 1.3×4.5，深 6.5，自裙底向上）
    ch = rr(CAP_CROSS["w"], CAP_CROSS["h"], CAP_CROSS["depth"], 0.0, z=-1.2)
    cv_ = rr(CAP_CROSS["h"], CAP_CROSS["w"], CAP_CROSS["depth"], 0.0, z=-1.2)
    part = part.cut(ch.fuse(cv_))
    part.translate(App.Vector(sw["x"], sw["y"], Z_CAP_SKIRT))
    caps[nm] = part

# ── 9) 螺丝/镶件 ────────────────────────────────────────────────────────────
screws, inserts = [], []
for sx in (-1, 1):
    for sy in (-1, 1):
        px, py = sx * NUT_XY[0], sy * NUT_XY[1]
        screws.append(cyl(SCREW["head_d"] / 2, SCREW["head_h"], px, py, 0.0)
                      .fuse(cyl(SCREW["shaft_d"] / 2, SCREW["len"] - SCREW["head_h"],
                                px, py, SCREW["head_h"])))
        # M3×4×5 镶件（工厂压装于上壳顶板孔；本处为装配态表示）
        ins = cyl(INSERT["od"] / 2, INSERT["len"], px, py, 25.0)
        ins = ins.cut(cyl(1.55, INSERT["len"] + 0.02, px, py, 25.0 - 0.01))
        inserts.append(ins)

# ── 10) 插头/线缆包络 ──────────────────────────────────────────────────────
PLUG_LEN = 18.0
plug = None
for side in (-1, 1):
    p = rr(10.6, PLUG_LEN, 8.0, 0.0, z=USB_Z - 4.0,
           x=side * USB_SPACING / 2, y=DEV_Y0 - 0.05 - PLUG_LEN / 2)
    plug = p if plug is None else plug.fuse(p)
cable = None
for side in (-1, 1):
    cbl = rr(10.5, 35.0, 11.0, 2.0, z=-9.0, x=side * USB_SPACING / 2, y=-42.0 - 17.5)
    cable = cbl if cable is None else cable.fuse(cbl)

# ── 导出 ────────────────────────────────────────────────────────────────────
parts = {"body": body, "base": base, "carrier": carrier,
         "header-j1": headers[0], "header-j3": headers[1], "devkitc": dev,
         "plate": plate}
for i, sh in enumerate(sw_shapes, 1):
    parts[f"switch-k{i}"] = sh
for nm, sh in zip(("a", "b", "c", "d"), stem_shapes):
    parts[f"stem-{nm}"] = sh
for nm in ("a", "b", "c", "d"):
    parts[f"cap-{nm}"] = caps[nm]
for i, sh in enumerate(screws, 1):
    parts[f"screw-{i}"] = sh
for i, sh in enumerate(inserts, 1):
    parts[f"insert-{i}"] = sh
bad_shapes = []
fixed_parts = {}
for nm, sh in parts.items():
    if not sh.isValid():
        try:
            sh2 = sh.fix(1e-6, 1e-6, 1e-6)
            if sh2.isValid():
                fixed_parts[nm] = sh2
            else:
                bad_shapes.append(nm)
        except Exception:
            bad_shapes.append(nm)
    else:
        fixed_parts[nm] = sh
parts = fixed_parts
if bad_shapes:
    print("INVALID SHAPES:", bad_shapes)
    sys.exit(2)
print("validity OK")
for nm, sh in parts.items():
    save(sh, nm)
save(plug, "plug-env-tool")
save(cable, "cable-env-tool")

# 剖视 + 爆炸 + FCStd（可编辑原生工程）
section_cut = rr(200, 200, 200, 0.0, z=0.0, x=-100, y=0)   # 保留 y<0 ? 半空间
half = rr(200, 200, 200, 0.0, z=-100, x=-100, y=-100 + 0)  # 占位
sec = body.cut(rr(200, 200, 200, 0.0, z=-100, x=-100, y=0))   # 去掉 y>0 的半个主体
comp = sec
for nm in ("carrier", "plate", "header-j1", "header-j3", "devkitc",
           "switch-k1", "switch-k3", "cap-a", "cap-c", "base"):
    sh2 = parts[nm].copy()
    sh2 = sh2.cut(rr(200, 200, 200, 0.0, z=-100, x=-100, y=0))
    comp = comp.fuse(sh2)
save(comp, "section")

EXPLODE = {"cap-a": 22, "cap-b": 22, "cap-c": 22, "cap-d": 22,
           "switch-k1": 14, "switch-k2": 14, "switch-k3": 14, "switch-k4": 14,
           "plate": 8, "carrier": 4, "header-j1": -6, "header-j3": -6,
           "devkitc": -18, "insert-1": -10, "insert-2": -10, "insert-3": -10, "insert-4": -10,
           "screw-1": -28, "screw-2": -28, "screw-3": -28, "screw-4": -28, "body": 30}
ex = None
for nm, sh in parts.items():
    c2 = sh.copy()
    c2.translate(App.Vector(0, 0, EXPLODE.get(nm, 0)))
    ex = c2 if ex is None else ex.fuse(c2)
save(ex, "exploded")

# FCStd：每个零件作为可编辑 Part::Feature 对象 + 保存
for nm, sh in parts.items():
    obj = doc.addObject("Part::Feature", nm)
    obj.Shape = sh
doc.recompute()
doc.saveAs(os.path.join(OUT, "assembly-g4-r4.FCStd"))
print("FCStd saved")

# ── 步骤（用户顺序；含拆卸反向）────────────────────────────────────────────
ALL_TOP = ["carrier", "header-j1", "header-j3", "devkitc",
           "switch-k1", "switch-k2", "switch-k3", "switch-k4"]
STEPS = [
    {"id": "S1", "name": "底座就位", "parts": ["base"], "move": None, "shift": {},
     "present": ["base"], "pre": [], "op": "工厂+用户台面"},
    {"id": "S2", "name": "DevKitC 插入载板母排（自由空间对插，子组装抬升 +40）",
     "parts": ALL_TOP, "move": {"of": ["devkitc"], "vector": [0, 0, 25.0]},
     "shift": {"carrier": 40.0, "header-j1": 40.0, "header-j3": 40.0,
                "switch-k1": 40.0, "switch-k2": 40.0, "switch-k3": 40.0, "switch-k4": 40.0,
                "devkitc": 15.0, "plate": 40.0},
     "present": ["base"] + ALL_TOP + ["plate"],
     "pre": ["S1"], "op": "用户（断电插接）"},
    {"id": "S3", "name": "电子组件放入底座（坐上支承柱）",
     "parts": ALL_TOP, "move": {"of": ALL_TOP + ["plate"], "vector": [0, 0, -20.0]},
     "shift": {**{n: 20.0 for n in ALL_TOP + ["plate"]}},
     "present": ["base"] + ALL_TOP + ["plate"],
     "pre": ["S2"], "op": "用户"},
    {"id": "S4", "name": "M3×30 螺丝 ×4（自底向上入上壳镶件）",
     "parts": ["screw-1", "screw-2", "screw-3", "screw-4"],
     "move": {"of": ["screw-1", "screw-2", "screw-3", "screw-4"], "vector": [0, 0, 20.0]},
     "shift": {f"screw-{i}": -20.0 for i in range(1, 5)},
     "present": ["base"] + ALL_TOP + ["plate"] + [f"screw-{i}" for i in range(1, 5)]
                + [f"insert-{i}" for i in range(1, 5)],
     "pre": ["S3"], "op": "用户（PH1）"},
    {"id": "S5", "name": "上壳罩合并下扣",
     "parts": ["body"], "move": {"of": ["body"], "vector": [0, 0, -15.0]},
     "shift": {"body": 15.0},
     "present": ["base"] + ALL_TOP + ["plate"] + [f"screw-{i}" for i in range(1, 5)]
                + [f"insert-{i}" for i in range(1, 5)] + ["body"],
     "pre": ["S4"], "op": "用户"},
    {"id": "S6", "name": "键帽+十字轴 ×4 压装（轴芯随帽下行入滑槽）",
     "parts": ["cap-a", "cap-b", "cap-c", "cap-d",
                "stem-a", "stem-b", "stem-c", "stem-d"],
     "move": {"of": ["cap-a", "cap-b", "cap-c", "cap-d",
                      "stem-a", "stem-b", "stem-c", "stem-d"], "vector": [0, 0, -10.0]},
     "shift": {**{f"cap-{nm}": 10.0 for nm in ("a", "b", "c", "d")},
                **{f"stem-{nm}": 10.0 for nm in ("a", "b", "c", "d")}},
     "present": ["base"] + ALL_TOP + ["plate"] + [f"screw-{i}" for i in range(1, 5)]
                + [f"insert-{i}" for i in range(1, 5)] + ["body"]
                + [f"cap-{nm}" for nm in ("a", "b", "c", "d")]
                + [f"stem-{nm}" for nm in ("a", "b", "c", "d")],
     "pre": ["S5"], "op": "用户"},
    {"id": "S7", "name": "USB 插头接入（连接验证）",
     "parts": [], "move": {"of": ["__plug__"], "vector": [0, 18.0, 0]}, "shift": {},
     "present": ["base", "body"], "pre": ["S6"], "op": "用户"},
    # 拆卸/维修反向流程
    {"id": "S8", "name": "拆卸0：断电并拔除 USB", "parts": [],
     "move": {"of": ["__plug__"], "vector": [0, 18.0, 0]}, "shift": {},
     "present": ["base", "body"], "pre": ["S7"], "op": "用户（安全第一）"},
    {"id": "S9", "name": "拆卸1：拔键帽 ×4", "parts": ["cap-a", "cap-b", "cap-c", "cap-d"],
     "move": {"of": ["cap-a", "cap-b", "cap-c", "cap-d"], "vector": [0, 0, 12.0]},
     "shift": {}, "present": ["base", "body"] + ALL_TOP + [f"cap-{nm}" for nm in ("a", "b", "c", "d")],
     "pre": ["S8"], "op": "用户（维修）"},
    {"id": "S10", "name": "拆卸2：取上壳", "parts": ["body"],
     "move": {"of": ["body"], "vector": [0, 0, 15.0]}, "shift": {},
     "present": ["base", "body"] + ALL_TOP, "pre": ["S8"], "op": "用户（维修）"},
    {"id": "S11", "name": "拆卸3：拆螺丝 ×4", "parts": ["screw-1", "screw-2", "screw-3", "screw-4"],
     "move": {"of": ["screw-1", "screw-2", "screw-3", "screw-4"], "vector": [0, 0, -20.0]},
     "shift": {}, "present": ["base"] + ALL_TOP + [f"screw-{i}" for i in range(1, 5)]
                  + [f"insert-{i}" for i in range(1, 5)],
     "pre": ["S9"], "op": "用户（维修）"},
    {"id": "S12", "name": "拆卸4：电子组件抬出", "parts": ALL_TOP,
     "move": {"of": ALL_TOP + ["plate"], "vector": [0, 0, 20.0]},
     "shift": {}, "present": ["base"] + ALL_TOP + ["plate"], "pre": ["S10"], "op": "用户（维修）"},
    {"id": "S13", "name": "拆卸5：DevKitC 脱出母排", "parts": ALL_TOP,
     "move": {"of": ["devkitc"], "vector": [0, 0, -25.0]},
     "shift": {"carrier": 40.0, "header-j1": 40.0, "header-j3": 40.0,
                "switch-k1": 40.0, "switch-k2": 40.0, "switch-k3": 40.0, "switch-k4": 40.0,
                "plate": 40.0, "devkitc": 40.0},
     "present": ["base"] + ALL_TOP + ["plate"], "pre": ["S11"], "op": "用户（维修）"},
]

report = {
    "generated_by": "g4-assembly-r4.py (2026-11-29 收敛轮)",
    "status": "DRAFT-UNFROZEN（G4-2 真实配合样机；不采购不冻结不 Gerber）",
    "dims_source": "assembly-dims.json",
    "stack_chain": {
        "floor": FLOOR, "dev_bottom_cmp": [Z_DEV_BOT_CMP, Z_DEV_BOARD_BOT],
        "dev_board": [Z_DEV_BOARD_BOT, Z_DEV_BOARD_TOP],
        "header": [Z_HDR_BOT, Z_HDR_TOP], "carrier": [Z_CARRIER_BOT, Z_CARRIER_TOP],
        "plate": [Z_CARRIER_TOP, Z_PLATE_TOP], "switch_top": Z_SWITCH_TOP,
        "stem": [Z_SWITCH_TOP, Z_STEM_TOP], "cap": [Z_CAP_SKIRT, Z_CAP_TOP],
        "cap_float_above_case_top": round(Z_CAP_SKIRT - (FLOOR + BODY["H"]), 2),
        "usb_opening": [USB_Z - USB_H / 2, USB_Z + USB_H / 2],
        "screw_tip": SCREW_TIP, "insert": None,   # 镶件已移至上壳顶板
        "engagement_note": "M3×30 螺杆入上壳镶件 M3×4×5 啮合 2.8mm（厂内确认）",
    },
    "layout": {"key_xy": [KEY_X, KEY_Y], "key_rotation": {s["id"]: s["rot"] for s in SWITCHES},
                "row_spacing": HDR_ROW, "row_x": [-ROW_X, ROW_X],
                "pins_y": [PIN_Y0, PIN_Y0 + 53.34], "header_body": HDR_BODY,
                "carrier": [CAR_W, CAR_D], "plate": PLATE["outline"],
                "pillar_xy": PILLAR_XY},
    "holes": {
        "header": [[round(sx * ROW_X, 2), round(y, 2), 1.0] for sx in (-1, 1) for y in HDR_PIN_YS],
        "mount": [[round(sx * PILLAR_XY[0], 2), round(sy * PILLAR_XY[1], 2), CAR_HOLE]
                  for sx in (-1, 1) for sy in (-1, 1)],
        "switch_pins": [list(map(lambda q: round(q, 2), (sw["x"] + (p[0] if sw["rot"] == 0 else -p[0]),
                                                           sw["y"] + (p[1] if sw["rot"] == 0 else -p[1])))) + [SW_PINS["pcb_hole"]]
                         for sw in SWITCHES for p in (SW_PINS["a"], SW_PINS["b"])],
        "switch_center_peg": [[round(sw["x"], 2), round(sw["y"], 2), SW_PEGS["pcb_hole_center"]] for sw in SWITCHES],
        "switch_side_pegs": [[round(sw["x"] + (p[0] if sw["rot"] == 0 else -p[0]), 2),
                               round(sw["y"] + (p[1] if sw["rot"] == 0 else -p[1]), 2), SW_PEGS["pcb_hole_side"]]
                              for sw in SWITCHES for p in SW_PEGS["side"]],
    },
    "fixes_vs_v2": [
        "母排 51.4→55.0（修复缺陷①）；44 针/焊脚/锡包络/插座孔建模",
        "裙壁缺口 13.6×2(重叠)→11.0×2 留 1.5 中柱，且只切前壁（缺陷②③修复）",
        "底座内腔 +0.5/R10.5 → 与主体零重叠（缺陷④修复）",
        "键位 ±16.5→±21.1（MX 针脚在 ±16.5 落入母排插座体/焊盘 → 移位修复）；右列旋转 180°",
        "键帽 stub 简化 → MX 十字轴+十字孔真实配合（缺陷⑤修复）；行程 4.0 全程 0.4 余量",
        "新增 1.5mm 轴支撑/定位板（母排顶面焊脚与轴底冲突的解决件）",
        "DevKitC 44 公针 + J1 侧标识（倒装后 J1 在 +x，待丝印/电测双重确认）",
        "恢复 G2-3 宇航员浮雕；FCStd/剖视/爆炸产出",
    ],
    "unfrozen": ["壳体 H=30", "USB 开孔 z=6.9", "键位 ±21.1/±16.5", "支撑板 1.5",
                  "母排 55.0/针脚几何", "轴针脚/定位脚", "十字轴/孔", "全部公差"],
}
with open(os.path.join(OUT, "assembly-draft.json"), "w", encoding="utf-8") as f:
    json.dump({"generated_by": report["generated_by"], "status": report["status"],
                "stack_chain": report["stack_chain"], "layout": report["layout"],
                "holes": report["holes"], "steps": STEPS,
                "fixes_vs_v2": report["fixes_vs_v2"], "unfrozen": report["unfrozen"]},
               f, ensure_ascii=False, indent=1)
print("assembly-draft.json written (r3)")
