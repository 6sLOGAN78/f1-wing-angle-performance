"""2D two-element rear wing (main plane + DRS flap), hybrid mesh via gmsh, written as Fluent .msh.

Total chord ~0.72 m like the single-element study. ASSUMED representative geometry:
main plane = NACA 2412, chord 0.47 m; flap = NACA 2412, chord 0.29 m.
The flap leading edge sits below/behind the main-plane trailing edge (upright frame):
overlap 0.02 m, slot gap GAP measured from main TE to the flap surface.
The whole wing is then inverted and set at the main-plane angle ALPHA (nose-down = more downforce).

Usage: python make_mesh_drs.py ALPHA_DEG FLAP_DEFLECTION_DEG GAP_MM OUT.msh
"""
import sys
import numpy as np
import gmsh
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import make_mesh as m2

CM, CF, OVERLAP = 0.47, 0.29, 0.02
FIRST, LAYERS, GROW = 4e-6, 28, 1.22
FAR = 15.0


def section(n=180):
    b = np.linspace(0, np.pi, n)
    x = 0.5 * (1 - np.cos(b))
    up, lo = m2.naca(x, 0.02, 0.4, 0.12)
    s = np.concatenate([up[::-1], lo[1:-1]])     # TE -> upper -> LE -> lower (open loop, TE once)
    s[0] = 1.0 + 0j
    return s


def build(alpha, delta, gap_mm):
    base = section()
    main = base * CM
    flap0 = base * CF * np.exp(-1j * np.radians(delta))             # deflect flap nose-up frame (TE down)
    # place flap: its LE below main TE by gap, with overlap; adjust vertical offset so the
    # minimum distance from main TE to flap surface equals the gap
    te = CM + 0j
    target = gap_mm / 1000.0
    lo_, hi_ = 0.0, 0.2
    for _ in range(60):
        off = 0.5 * (lo_ + hi_)
        fl = flap0 + (CM - OVERLAP) - 1j * off
        dmin = np.abs(fl - te).min()
        if dmin < target:
            lo_ = off
        else:
            hi_ = off
    flap = flap0 + (CM - OVERLAP) - 1j * off
    rot = lambda z: np.conj(z - 0.25 * (CM + CF)) * np.exp(1j * np.radians(alpha))
    return rot(main), rot(flap), np.abs(flap - te).min()


def main():
    alpha, delta, gap = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    out = sys.argv[4]
    mainp, flapp, dmin = build(alpha, delta, gap)
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("drs")
    occ = gmsh.model.geo
    loops, curves_all = [], []
    for pts in (mainp, flapp):
        ids = [occ.addPoint(p.real, p.imag, 0) for p in pts]
        n = len(ids)
        le = int(np.argmin(np.array([p.real for p in pts])))   # split at LE so splines stay smooth
        c1 = occ.addSpline(ids[: le + 1])
        c2 = occ.addSpline(ids[le:] + [ids[0]])
        loops.append(occ.addCurveLoop([c1, c2]))
        curves_all.append((c1, c2, ids[0]))
    R = FAR * (CM + CF)
    cp = occ.addPoint(0, 0, 0)
    pf = [occ.addPoint(R * np.cos(t), R * np.sin(t), 0) for t in (np.pi / 2, np.pi, 3 * np.pi / 2, 0)]
    arcs = [occ.addCircleArc(pf[i], cp, pf[(i + 1) % 4]) for i in range(4)]
    outer = occ.addCurveLoop(arcs)
    surf = occ.addPlaneSurface([outer] + loops)
    occ.synchronize()
    wall_curves = [c for c1, c2, _ in curves_all for c in (c1, c2)]
    for c1, c2, _ in curves_all:
        for c in (c1, c2):
            gmsh.model.mesh.setTransfiniteCurve(c, 260, "Bump", 0.12)
    bl = gmsh.model.mesh.field.add("BoundaryLayer")
    gmsh.model.mesh.field.setNumbers(bl, "CurvesList", wall_curves)
    gmsh.model.mesh.field.setNumbers(bl, "FanPointsList", [t for _, _, t in curves_all])
    gmsh.model.mesh.field.setNumber(bl, "Size", FIRST)
    gmsh.model.mesh.field.setNumber(bl, "Ratio", GROW)
    gmsh.model.mesh.field.setNumber(bl, "NbLayers", LAYERS)
    gmsh.model.mesh.field.setNumber(bl, "Quads", 1)
    gmsh.model.mesh.field.setAsBoundaryLayer(bl)
    dist = gmsh.model.mesh.field.add("Distance")
    gmsh.model.mesh.field.setNumbers(dist, "CurvesList", wall_curves)
    th = gmsh.model.mesh.field.add("Threshold")
    gmsh.model.mesh.field.setNumber(th, "InField", dist)
    gmsh.model.mesh.field.setNumber(th, "SizeMin", 0.004)
    gmsh.model.mesh.field.setNumber(th, "SizeMax", 1.2)
    gmsh.model.mesh.field.setNumber(th, "DistMin", 0.01)
    gmsh.model.mesh.field.setNumber(th, "DistMax", 6.0)
    wake = gmsh.model.mesh.field.add("Box")
    for k, v in (("VIn", 0.008), ("VOut", 2.0), ("XMin", -0.1), ("XMax", 2.5), ("YMin", -0.6), ("YMax", 0.35), ("Thickness", 0.4)):
        gmsh.model.mesh.field.setNumber(wake, k, v)
    mn = gmsh.model.mesh.field.add("Min")
    gmsh.model.mesh.field.setNumbers(mn, "FieldsList", [th, wake])
    gmsh.model.mesh.field.setAsBackgroundMesh(mn)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
    gmsh.option.setNumber("Mesh.Algorithm", 6)
    gmsh.model.mesh.generate(2)
    gmsh.model.mesh.removeDuplicateNodes()
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    pos = {t: i for i, t in enumerate(tags)}
    X = xyz.reshape(-1, 3)[:, :2]
    cells = []
    for et, ntag in zip(*gmsh.model.mesh.getElements(2)[0:3:2]):
        k = 3 if et == 2 else 4
        cells += [[pos[t] for t in row] for row in ntag.reshape(-1, k)]
    gmsh.finalize()
    write(out, X, cells, mainp, flapp, R)
    print("min main-TE-to-flap distance %.1f mm" % (dmin * 1000))


def write(out, X, cells, mainp, flapp, R):
    faces = {}
    ctype = []
    for ci, c in enumerate(cells):
        p = X[c]
        a = 0.5 * np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1])
        if a < 0:
            c = c[::-1]
        assert abs(a) > 0, "degenerate cell"
        ctype.append(1 if len(c) == 3 else 3)
        for i in range(len(c)):
            n0, n1 = c[i], c[(i + 1) % len(c)]
            key = (min(n0, n1), max(n0, n1))
            if key in faces:
                faces[key][3] = ci
            else:
                faces[key] = [n0, n1, ci, -1]      # CCW edge order, as Fluent reads it (reversed gave all-negative volumes)
    inter, wall_m, wall_f, inlet, outlet = [], [], [], [], []
    dm = lambda q: np.abs(mainp - q).min()
    df = lambda q: np.abs(flapp - q).min()
    for f in faces.values():
        if f[3] >= 0:
            inter.append(f); continue
        mid = 0.5 * (X[f[0]] + X[f[1]])
        q = mid[0] + 1j * mid[1]
        if abs(q) > 0.5 * R:
            (outlet if mid[0] > 0 else inlet).append(f)
        elif dm(q) < df(q):
            wall_m.append(f)
        else:
            wall_f.append(f)
    zones = [(3, 2, "interior", "interior-1", inter), (4, 3, "wall", "main", wall_m), (9, 3, "wall", "flap", wall_f),
             (5, 10, "velocity-inlet", "inlet", inlet), (6, 5, "pressure-outlet", "outlet", outlet)]
    nf = sum(len(z[4]) for z in zones)
    with open(out, "w", newline="\n") as fo:
        fo.write("(2 2)\n(10 (0 1 %x 0 2))\n(12 (0 1 %x 0))\n(13 (0 1 %x 0))\n" % (len(X), len(cells), nf))
        fo.write("(10 (1 1 %x 1 2)(\n" % len(X))
        fo.write("\n".join("%.12e %.12e" % (x, y) for x, y in X))
        fo.write("\n))\n(12 (2 1 %x 1 0)(\n" % len(cells))
        fo.write("\n".join(str(t) for t in ctype))
        fo.write("\n))\n")
        st = 1
        for zid, bc, _, _, fl in zones:
            fo.write("(13 (%x %x %x %x 2)(\n" % (zid, st, st + len(fl) - 1, bc))
            fo.write("\n".join("%x %x %x %x" % (a + 1, b + 1, c + 1, d + 1) for a, b, c, d in fl))
            fo.write("\n))\n")
            st += len(fl)
        fo.write("(45 (2 fluid fluid)())\n")
        for zid, _, typ, name, _ in zones:
            fo.write("(45 (%d %s %s)())\n" % (zid, typ, name))
    print("cells %d (quads %d)  walls main %d flap %d  inlet %d outlet %d" % (len(cells), ctype.count(3), len(wall_m), len(wall_f), len(inlet), len(outlet)))


if __name__ == "__main__":
    main()
