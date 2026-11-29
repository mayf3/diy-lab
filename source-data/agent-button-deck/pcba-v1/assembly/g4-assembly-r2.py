# G4-1 完整数字样机 v2（FreeCAD 原生；尺寸读自 assembly-dims.json）
#
#   PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
#     /Applications/FreeCAD.app/Contents/Resources/bin/python g4-assembly-r2.py
#
# 相对 G4-0 的增补：
#   - 完整零件：上壳/底座(含 Ø10 支承柱+16×16 镶件平台+螺丝沉孔+裙壁缺口)/载板/双 22P 母排/
#     DevKitC/轴×4/键帽×4(内部空腔, 按压行程不撞轴)/M3×16 螺丝×4/M3×4×5 镶件×4/USB 插头+线缆包络
#   - 公差修正（来自检查器/规范）：底座内腔每侧 +0.5 间隙（原 0 不可装配）；轴座固定改 M3 镶件
#     （嘉立创镶件服务仅支持 M3/M4/M5，M2.5 不可代装）；键帽裙边收窄至 24.0（可入键孔）
#   - 装配步骤与运动路径元数据（steps.json）供验证器逐步检查与查看页动画使用
#   - 上装（DevKitC 在载板上方）方案量化对比所需数据由 check_assembly.py 计算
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


def D(path):
    """按点路径从注册表取 {v,tol,...}。"""
    cur = DIMS["parts"]
    for k in path.split("."):
        cur = cur[k]
    return cur


def V(path):
    return D(path)["v"]


# ── 参数（全部来自注册表）────────────────────────────────────────────────────
BODY = dict(W=V("body.W"), D_=V("body.D"), H=V("body.H"), wall=V("body.wall"), top=V("body.top"))
KEY_HOLE = V("body.key_hole")
USB_W, USB_H, USB_Z = V("body.usb_open_w"), V("body.usb_open_h"), V("body.usb_open_z")
POCKET_CLR = V("base.pocket_clearance")
PILLAR_D = V("base.pillar_d")
PILLAR_XY = V("base.pillar_xy")  # (±24, ±28)
PAD = V("base.insert_pad")
RECESS = V("base.screw_recess")  # [6.0, 2.2]
NOTCH_W = V("base.skirt_usb_notch_w")
CAR_T = V("carrier.t")
CAR_W, CAR_D = V("carrier.outline")
CAR_HOLE = V("carrier.mount_hole")
HDR_H = V("header.h")
HDR_ROW = V("header.row_spacing")
DEV = V("devkitc.board")
DEV_BOT = V("devkitc.bottom_cmp")
USB_SPACING = V("devkitc.usb_center_spacing")
SW_H = V("switch.h")
SW_W = V("switch.body")
SW_TRAVEL = V("switch.travel")
CAP_W, CAP_H = V("cap.w"), V("cap.h")
CAP_CAV = V("cap.cavity")
STUB = V("cap.stub")
ENGAGE = V("cap.engage")
SCREW = {"head_d": 5.5, "head_h": 2.0, "shaft_d": 3.0, "len": 20.0}  # M3×20（G4-1 修正）
INSERT = {"od": 3.6, "len": 5.0, "z0": 12.2}   # 孔内贴装表示（压配量见注册表）
BASE = dict(W=94.0, D_=84.0, H=9.5, floor=2.4)
FLOOR = BASE["floor"]
KEY_XY = 16.5
ROW_X = HDR_ROW / 2
DEV_W, DEV_L = DEV[0], DEV[1]
PAD_SPAN = 21 * 2.54
DEV_Y0 = -36.60
DEV_Y1 = DEV_Y0 + DEV_L
HDR_Y_CENTER = DEV_Y0 + 1.4 + PAD_SPAN / 2

# 高度链（与 G4-0 一致，读取注册表厚度）
Z_DEV_BOT_CMP = FLOOR + 3.0
Z_DEV_BOARD_BOT = Z_DEV_BOT_CMP + DEV_BOT
Z_DEV_BOARD_TOP = Z_DEV_BOARD_BOT + DEV[2]
PIN_STOP = 0.5
Z_HDR_BOT = Z_DEV_BOARD_TOP + PIN_STOP
Z_HDR_TOP = Z_HDR_BOT + HDR_H
Z_CARRIER_BOT = Z_HDR_TOP
Z_CARRIER_TOP = Z_CARRIER_BOT + CAR_T
Z_SWITCH_TOP = Z_CARRIER_TOP + SW_H
Z_STUB_BOT = Z_SWITCH_TOP - ENGAGE
Z_STUB_TOP = Z_STUB_BOT + STUB[2]
Z_CAP_BOT = Z_STUB_TOP + 1.2          # 裙 1.2 在 stub 上方
Z_CAP_TOP = Z_CAP_BOT + CAP_H
Z_OFF = Z_CAP_BOT
PILLAR_TOP = Z_CARRIER_BOT
PILLAR_H = PILLAR_TOP - FLOOR
Z_INSERT = PILLAR_TOP - INSERT["len"]  # 12.2
SCREW_TOP = SCREW["head_h"] + (SCREW["len"] - SCREW["head_h"])  # 20.0 螺杆顶

doc = App.newDocument("assembly_g4_r2")


def rr(w, d, h, r, z=0.0, x=0.0, y=0.0):
    b = Part.makeBox(w, d, h, App.Vector(x - w / 2, y - d / 2, z))
    if r > 0:
        vertical = [e for e in b.Edges if abs(abs(e.tangentAt(e.FirstParameter).z) - 1) < 0.5]
        try:
            b = b.makeFillet(r, vertical)
        except Exception:
            pass
    return b


def cyl(r, h, x, y, z):
    return Part.makeCylinder(r, h, App.Vector(x, y, z))


def save(shape, name):
    shape.exportStep(os.path.join(OUT, name + ".step"))
    import MeshPart
    m = doc.addObject("Mesh::Feature", name + "_mesh")
    m.Mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.3, AngularDeflection=0.6)
    m.Mesh.write(os.path.join(OUT, name + ".stl"))
    bb = shape.BoundBox
    print("saved", name, "bbox z[%.1f,%.1f]" % (bb.ZMin, bb.ZMax))


# ── 1) 主体（键孔 + USB 开孔）────────────────────────────────────────────────
body_out = rr(BODY["W"], BODY["D_"], BODY["H"], 10.0, z=FLOOR)
body_in = rr(BODY["W"] - 2 * BODY["wall"], BODY["D_"] - 2 * BODY["wall"],
             BODY["H"] - BODY["top"], 10.0 - BODY["wall"], z=FLOOR)
body = body_out.cut(body_in)
for ix in (-1, 1):
    for iy in (-1, 1):
        body = body.cut(rr(KEY_HOLE, KEY_HOLE, BODY["top"] * 2, 2.0,
                           z=FLOOR + BODY["H"] - BODY["top"] - 0.1,
                           x=ix * KEY_XY, y=iy * KEY_XY))
for side in (-1, 1):
    body = body.cut(rr(USB_W, BODY["wall"] + 4, USB_H, 0.0,
                       z=USB_Z - USB_H / 2, x=side * USB_SPACING / 2, y=-BODY["D_"] / 2))

# ── 2) 底座：托盘(内腔+双倍间隙) + 支承柱Ø10 + 镶件平台 + 沉孔 + 裙壁缺口 ─────
base_out = rr(BASE["W"], BASE["D_"], BASE["H"], 8.0)
pocket_w = BODY["W"] + 2 * POCKET_CLR
pocket_d = BODY["D_"] + 2 * POCKET_CLR
pocket = rr(pocket_w, pocket_d, BASE["H"] - FLOOR, 8.0, z=FLOOR + 0.01)
base = base_out.cut(pocket)
base = base.cut(rr(NOTCH_W, BASE["D_"], BASE["H"] - FLOOR + 0.02, 0.0,
                   z=FLOOR - 0.01, x=-USB_SPACING / 2))
base = base.cut(rr(NOTCH_W, BASE["D_"], BASE["H"] - FLOOR + 0.02, 0.0,
                   z=FLOOR - 0.01, x=USB_SPACING / 2))
for sx in (-1, 1):
    for sy in (-1, 1):
        px, py = sx * PILLAR_XY[0], sy * PILLAR_XY[1]
        pillar = cyl(PILLAR_D / 2, PILLAR_H, px, py, FLOOR)
        # 16×16×2 镶件平台（顶面与柱顶齐平）
        pillar = pillar.fuse(rr(PAD[0], PAD[1], PAD[2], 1.0,
                                z=PILLAR_TOP - PAD[2], x=px, y=py))
        pillar = pillar.cut(cyl(1.8, PILLAR_H - INSERT["len"] + 0.01, px, py, FLOOR))  # Ø3.6 通孔至镶件底
        pillar = pillar.cut(cyl(INSERT["od"] / 2, INSERT["len"] + 0.01, px, py, Z_INSERT))
        base = base.fuse(pillar)
        # 螺丝沉孔（底面 Ø5.6×2.2）+ 穿板孔 Ø3.4
        base = base.cut(cyl(RECESS[0] / 2, RECESS[1] + 0.01, px, py, -0.01))
        base = base.cut(cyl(1.7, BASE["H"] + 0.02, px, py, RECESS[1]))
for bx in (-BASE["W"] / 4, BASE["W"] / 4):
    base = base.cut(cyl(5.0, 1.0, bx, 0, -0.01))

# ── 3) 载板 ──────────────────────────────────────────────────────────────────
carrier = rr(CAR_W, CAR_D, CAR_T, 1.0, z=Z_CARRIER_BOT)
for sx in (-1, 1):
    for sy in (-1, 1):
        carrier = carrier.cut(cyl(CAR_HOLE / 2, CAR_T + 0.02,
                                  sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_CARRIER_BOT - 0.01))

# ── 4) 母排 ×2 ───────────────────────────────────────────────────────────────
headers = [rr(8.5, 51.4, HDR_H, 0.0, z=Z_HDR_BOT, x=sx * ROW_X, y=HDR_Y_CENTER)
           for sx in (-1, 1)]

# ── 5) DevKitC ───────────────────────────────────────────────────────────────
DEV_Y_CENTER = DEV_Y0 + DEV_L / 2
dev = rr(DEV_W, DEV_L, DEV[2], 0.8, z=Z_DEV_BOARD_BOT, y=DEV_Y_CENTER)
dev = dev.fuse(rr(18.0, 25.5, 2.4, 0.5, z=Z_DEV_BOT_CMP, y=DEV_Y1 - 14.0))
for side in (-1, 1):
    dev = dev.fuse(rr(11.0, 7.5, DEV_BOT, 0.0, z=Z_DEV_BOT_CMP,
                      x=side * USB_SPACING / 2, y=DEV_Y0 + 3.75))

# ── 6) 轴 ×4 ─────────────────────────────────────────────────────────────────
SW_UPPER = V("switch.upper")  # [10.2,10.2,8.1]
switches = []
for ix in (-1, 1):
    for iy in (-1, 1):
        lower = rr(SW_W, SW_W, 3.5, 0.6, z=Z_CARRIER_TOP, x=ix * KEY_XY, y=iy * KEY_XY)
        upper = rr(SW_UPPER[0], SW_UPPER[1], SW_UPPER[2], 0.8,
                   z=Z_CARRIER_TOP + 3.5, x=ix * KEY_XY, y=iy * KEY_XY)
        switches.append(lower.fuse(upper))

# ── 7) 键帽 ×4（内部空腔 + 裙=24.0；按压行程不撞轴）─────────────────────────
caps = {}
for name, ix, iy in (("a", -1, -1), ("b", 1, -1), ("c", -1, 1), ("d", 1, 1)):
    cap = rr(CAP_W, CAP_W, CAP_H, 3.0)
    cap = cap.cut(rr(CAP_CAV[0], CAP_CAV[1], CAP_CAV[2], 1.0,
                     z=-CAP_CAV[2], x=0, y=0))          # 内部空腔（自底向上）
    skirt = rr(CAP_W, CAP_W, 1.2, 3.4, z=-1.2)
    stub = rr(STUB[0], STUB[1], STUB[2], 1.0, z=-1.2 - STUB[2])
    part = cap.fuse([skirt, stub])
    part.translate(App.Vector(ix * KEY_XY, iy * KEY_XY, Z_OFF))
    caps[name] = part

# ── 8) 螺丝 ×4 + 镶件 ×4（表示为装入态）─────────────────────────────────────
screws = []
for sx in (-1, 1):
    for sy in (-1, 1):
        px, py = sx * PILLAR_XY[0], sy * PILLAR_XY[1]
        head = cyl(SCREW["head_d"] / 2, SCREW["head_h"], px, py, 0.0)
        shaft = cyl(SCREW["shaft_d"] / 2, SCREW["len"] - SCREW["head_h"], px, py, SCREW["head_h"])
        screws.append(head.fuse(shaft))
inserts = []
for sx in (-1, 1):
    for sy in (-1, 1):
        ins = cyl(INSERT["od"] / 2, INSERT["len"], sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_INSERT)
        ins = ins.cut(cyl(1.55, INSERT["len"] + 0.02, sx * PILLAR_XY[0], sy * PILLAR_XY[1], Z_INSERT - 0.01))
        inserts.append(ins)

# ── 9) USB 插头 + 线缆包络（检查工具体）─────────────────────────────────────
PLUG_LEN = 18.0
plug = None
for side in (-1, 1):
    p = rr(10.6, PLUG_LEN, 8.0, 0.0, z=USB_Z - 4.0,
           x=side * USB_SPACING / 2, y=DEV_Y0 - 0.05 - PLUG_LEN / 2)
    plug = p if plug is None else plug.fuse(p)
cable = None
for side in (-1, 1):
    c = rr(10.5, 35.0, 11.0, 2.0, z=-9.0,
           x=side * USB_SPACING / 2, y=-42.0 - 17.5)
    cable = c if cable is None else cable.fuse(c)

# ── 导出 ─────────────────────────────────────────────────────────────────────
parts = {"body": body, "base": base, "carrier": carrier,
         "header-j1": headers[0], "header-j3": headers[1], "devkitc": dev}
for i, (kxy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1)), 1):
    parts[f"switch-k{i}"] = switches[i - 1]
for nm, idx in (("a", 0), ("b", 1), ("c", 2), ("d", 3)):
    parts[f"cap-{nm}"] = caps[nm]
for i in range(4):
    parts[f"screw-{i+1}"] = screws[i]
for i in range(4):
    parts[f"insert-{i+1}"] = inserts[i]
for nm, sh in parts.items():
    if not sh.isValid():
        print("INVALID SHAPE:", nm)
        sys.exit(2)
print("validity OK")
for nm, sh in parts.items():
    save(sh, nm)
save(plug, "plug-env-tool")
save(cable, "cable-env-tool")

# ── 装配步骤（运动路径元数据；验证器据此逐步检查）────────────────────────────
STEPS = [
    {"id": "S1", "name": "底座就位", "parts": ["base"], "move": None,
     "shift": {}, "present": ["base"], "pre": [], "note": "工装面；无运动"},
    {"id": "S2", "name": "DevKitC 插入载板母排（自由空间对插，子组装抬升 +40）",
     "parts": ["carrier", "header-j1", "header-j3", "devkitc",
                "switch-k1", "switch-k2", "switch-k3", "switch-k4"],
     "move": {"of": ["devkitc"], "vector": [0, 0, 25.0]},
     "shift": {"carrier": 40.0, "header-j1": 40.0, "header-j3": 40.0,
                "switch-k1": 40.0, "switch-k2": 40.0, "switch-k3": 40.0, "switch-k4": 40.0,
                "devkitc": 15.0},
     "present": ["base", "carrier", "header-j1", "header-j3", "devkitc",
                  "switch-k1", "switch-k2", "switch-k3", "switch-k4"],
     "pre": ["S1"],
     "note": "DevKitC 自下（+15→+40）插入抬升 40mm 的载板子组件"},
    {"id": "S3", "name": "载板子组件整体落入底座（坐上支承柱）",
     "parts": ["carrier", "header-j1", "header-j3", "devkitc",
                "switch-k1", "switch-k2", "switch-k3", "switch-k4"],
     "move": {"of": ["carrier", "header-j1", "header-j3", "devkitc",
                      "switch-k1", "switch-k2", "switch-k3", "switch-k4"],
               "vector": [0, 0, -20.0]},
     "shift": {"carrier": 20.0, "header-j1": 20.0, "header-j3": 20.0,
                "switch-k1": 20.0, "switch-k2": 20.0, "switch-k3": 20.0, "switch-k4": 20.0,
                "devkitc": 20.0},
     "present": ["base", "carrier", "header-j1", "header-j3", "devkitc",
                  "switch-k1", "switch-k2", "switch-k3", "switch-k4"],
     "pre": ["S2"], "note": "子组件自 +20 下行 20mm；检查与底座/柱/墙碰撞"},
    {"id": "S4", "name": "M3×20 螺丝 ×4（自底向上）",
     "parts": ["screw-1", "screw-2", "screw-3", "screw-4"],
     "move": {"of": ["screw-1", "screw-2", "screw-3", "screw-4"],
               "vector": [0, 0, 20.0]},
     "shift": {"screw-1": -20.0, "screw-2": -20.0, "screw-3": -20.0, "screw-4": -20.0},
     "present": ["base", "carrier", "header-j1", "header-j3", "devkitc",
                  "switch-k1", "switch-k2", "switch-k3", "switch-k4",
                  "screw-1", "screw-2", "screw-3", "screw-4",
                  "insert-1", "insert-2", "insert-3", "insert-4"],
     "pre": ["S3"], "note": "螺丝自 −20 上行至最终；批头通道 Ø8×25 另验"},
    {"id": "S5", "name": "键帽 ×4 压装",
     "parts": ["cap-a", "cap-b", "cap-c", "cap-d"],
     "move": {"of": ["cap-a", "cap-b", "cap-c", "cap-d"], "vector": [0, 0, -8.0]},
     "shift": {"cap-a": 8.0, "cap-b": 8.0, "cap-c": 8.0, "cap-d": 8.0},
     "present": ["base", "carrier", "header-j1", "header-j3", "devkitc",
                  "switch-k1", "switch-k2", "switch-k3", "switch-k4",
                  "screw-1", "screw-2", "screw-3", "screw-4",
                  "insert-1", "insert-2", "insert-3", "insert-4",
                  "cap-a", "cap-b", "cap-c", "cap-d"],
     "pre": ["S3"], "note": "键帽自 +8 下压入轴；壳体尚未装上"},
    {"id": "S6", "name": "上壳罩合并下扣",
     "parts": ["body"],
     "move": {"of": ["body"], "vector": [0, 0, -15.0]},
     "shift": {"body": 15.0},
     "present": ["base", "carrier", "header-j1", "header-j3", "devkitc",
                  "switch-k1", "switch-k2", "switch-k3", "switch-k4",
                  "screw-1", "screw-2", "screw-3", "screw-4",
                  "insert-1", "insert-2", "insert-3", "insert-4",
                  "cap-a", "cap-b", "cap-c", "cap-d", "body"],
     "pre": ["S5", "S4"], "note": "键孔越过键帽（24.4 vs 24.0）；检查沿途"},
    {"id": "S7", "name": "USB 插头接入（连接验证，不属于产品装配）",
     "parts": [], "move": {"of": ["__plug__"], "vector": [0, 18.0, 0]},
     "shift": {}, "present": ["base", "body"],
     "pre": ["S6"], "note": "插头 +y 18mm；检查壳体开孔/裙壁缺口/线缆包络"},
]

report = {
    "generated_by": "g4-assembly-r2.py (2026-11-29)",
    "status": "DRAFT-UNFROZEN（G4-1 完整数字样机；不采购不冻结不 Gerber）",
    "dims_source": "assembly-dims.json（逐项 source/tol/confidence/measure）",
    "stack_chain": {
        "floor": FLOOR, "dev_bottom_cmp": [Z_DEV_BOT_CMP, Z_DEV_BOARD_BOT],
        "dev_board": [Z_DEV_BOARD_BOT, Z_DEV_BOARD_TOP], "header": [Z_HDR_BOT, Z_HDR_TOP],
        "carrier": [Z_CARRIER_BOT, Z_CARRIER_TOP], "switch_top": Z_SWITCH_TOP,
        "stub": [Z_STUB_BOT, Z_STUB_TOP], "cap": [Z_CAP_BOT, Z_CAP_TOP],
        "usb_opening": [USB_Z - USB_H / 2, USB_Z + USB_H / 2],
        "screw_tip": SCREW_TOP, "insert": [Z_INSERT, Z_INSERT + INSERT["len"]],
        "engagement": round(SCREW_TOP - Z_INSERT, 2),
    },
    "steps": STEPS,
    "fixes_vs_g40": [
        "底座内腔每侧 +0.5 装配间隙（原 0 间隙在打印公差下不可装配）",
        "支承柱 Ø6→Ø10 + 16×16×2 镶件平台（嘉立创镶件服务：M3 孔壁 ≥3.0、平台 ≥14×14；M2.5 不在支持列表）",
        "紧固件 M2.5→M3×20 螺丝 + M3×4×5 镶件（官方 8 型之一）；全插入啮合 5.0mm ≥ 3.5；载板过孔 Ø2.7→Ø3.4（M3 自由配合）",
        "键帽裙边 25.2→24.0（可进入 24.4 键孔）；内部空腔 16.8×16.8×8（按压 4mm 不撞轴体）",
        "螺丝自底向上穿底板入镶件；底座底面加 Ø5.6×2.2 沉孔",
    ],
    "unfrozen": ["壳体 H=30", "USB 开孔 z=6.9", "裙壁缺口", "支承柱位/尺寸", "载板外形",
                  "母排塑高 8.5", "轴高 11.6", "全部公差（假设值待厂家确认）", "线缆/工具包络"],
}
with open(os.path.join(OUT, "assembly-draft.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=1)
print("assembly-draft.json written (r2)")
