import Part, os
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "renders", "assembly-g4")
def load(n):
    s = Part.Shape(); s.read(os.path.join(OUT, n + ".step")); return s
import sys
pair = sys.argv[1], sys.argv[2]
a, b = load(pair[0]), load(pair[1])
v = a.common(b)
print("pair", pair, "vol", round(v.Volume, 3))
bb = v.BoundBox
print("bbox x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f" % (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax))
