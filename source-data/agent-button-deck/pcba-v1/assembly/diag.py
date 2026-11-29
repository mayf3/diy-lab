import Part, os
OUT = "/Users/yanfenma/Documents/DIY/diy-lab-pcba/source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g4"
def load(n):
    s = Part.Shape(); s.read(os.path.join(OUT, n + ".step")); return s
b = load("body"); base = load("base"); sw = load("switch-k2"); cap = load("cap-b")
v = b.common(base)
print("body-base vol", round(v.Volume,2))
bb = v.BoundBox
print("bbox x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f" % (bb.XMin,bb.XMax,bb.YMin,bb.YMax,bb.ZMin,bb.ZMax))
v2 = sw.common(cap)
bb2 = v2.BoundBox
print("sw-cap vol", round(v2.Volume,2), "z %.1f..%.1f x %.1f..%.1f y %.1f..%.1f" % (bb2.ZMin,bb2.ZMax,bb2.XMin,bb2.XMax,bb2.YMin,bb2.YMax))
