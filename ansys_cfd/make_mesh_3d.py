"""3D half-wing mesh (span 1.0 m -> half span 0.5 m, chord 0.72 m, plain flat tip).

Extrudes the 2D O-grid of make_mesh.py along the span and fills the aerofoil-shaped
hole outboard of the tip with an H-block, so the mesh is fully conformal.

Usage: python make_mesh_3d.py ANGLE_DEG OUT.msh
"""
import os
import sys
import numpy as np
import make_mesh as m2

ENDPLATE = os.environ.get("MESH_ENDPLATE", "0") == "1"

NA, NR, KH = 180, 64, 4
HALF = 0.5
m2.FIRST = 1.5e-5     # chords, y+ ~ 2-3 with SST automatic wall treatment


def geom(first, length, n):
    lo, hi = 1.00001, 2.0
    for _ in range(100):
        g = 0.5 * (lo + hi)
        if first * (g**n - 1) / (g - 1) > length:
            hi = g
        else:
            lo = g
    return first * (g**np.arange(n + 1) - 1) / (g - 1) * (length / (first * (g**n - 1) / (g - 1)))


def main():
    angle, out = float(sys.argv[1]), sys.argv[2]
    P, growth = m2.grid(NA, NR)
    P = np.conj(P - 0.25) * np.exp(1j * np.radians(angle)) * m2.CHORD
    nj, ni = P.shape
    z_in = HALF - geom(0.002, HALF, 30)[::-1]
    z_out = HALF + geom(0.002, 7.2, 30)
    z = np.concatenate([z_in, z_out[1:]])
    kt = len(z_in) - 1                                    # tip plane index
    nk = len(z)
    # --- section nodes: O-grid then H-block interior
    o2 = np.arange(P.size).reshape(P.shape)
    half = ni // 2
    hid = np.zeros((half + 1, KH + 1), int)
    hx = []
    for i in range(half + 1):
        u, l = i, (ni - i) % ni
        for k in range(KH + 1):
            if i in (0, half) or k == 0:
                hid[i, k] = o2[0, u]
            elif k == KH:
                hid[i, k] = o2[0, l]
            else:
                hid[i, k] = P.size + len(hx)
                hx.append(P[0, u] + (P[0, l] - P[0, u]) * k / KH)
    S = np.concatenate([P.ravel(), np.array(hx)])
    ns = S.size
    quad_o = np.stack([o2[:-1], np.roll(o2, -1, 1)[:-1], np.roll(o2, -1, 1)[1:], o2[1:]], -1).reshape(-1, 4)
    qh = np.stack([hid[1:-2, :-1], hid[2:-1, :-1], hid[2:-1, 1:], hid[1:-2, 1:]], -1).reshape(-1, 4)
    tri = np.array([[hid[0, 0], hid[1, k], hid[1, k + 1]] for k in range(KH)] +
                   [[hid[half, 0], hid[half - 1, k + 1], hid[half - 1, k]] for k in range(KH)])

    def ccw(c):
        p = S[c]
        ar = 0.5 * np.imag(np.sum(np.conj(p) * np.roll(p, -1, 1), 1))
        c = np.where((ar < 0)[:, None], c[:, ::-1], c)
        return c, np.abs(ar).min(), (ar > 0).mean()

    quad_o, a1, f1 = ccw(quad_o); qh, a2, f2 = ccw(qh); tri, a3, f3 = ccw(tri)
    assert f1 in (0, 1) and f2 in (0, 1), (f1, f2)
    # --- nodes: H interior nodes only exist for k >= kt; keep all, compress later
    hexes, wedges = [], []
    for k in range(nk - 1):
        hexes.append(np.hstack([quad_o + k * ns, quad_o + (k + 1) * ns]))
        if k >= kt:
            hexes.append(np.hstack([qh + k * ns, qh + (k + 1) * ns]))
            wedges.append(np.hstack([tri + k * ns, tri + (k + 1) * ns]))
    H = np.concatenate(hexes); W = np.concatenate(wedges)
    nc = len(H) + len(W)
    xy = np.tile(S, nk); Z = np.repeat(z, ns)
    used = np.zeros(xy.size, bool); used[H.ravel()] = True; used[W.ravel()] = True
    new = np.cumsum(used) - 1
    H, W = new[H], new[W]
    xy, Z = xy[used], Z[used]
    F, C = [], []
    for f in ([3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]):
        F.append(H[:, f]); C.append(np.arange(len(H)))
    wc = np.arange(len(W)) + len(H)
    for f in ([2, 1, 0], [3, 4, 5]):
        F.append(np.hstack([W[:, f], np.full((len(W), 1), -1)])); C.append(wc)
    for f in ([0, 1, 4, 3], [1, 2, 5, 4], [2, 0, 3, 5]):
        F.append(W[:, f]); C.append(wc)
    F = np.concatenate(F); C = np.concatenate(C)
    key = np.sort(F, 1)
    order = np.lexsort(key.T[::-1])
    ks = key[order]
    same = np.all(ks[1:] == ks[:-1], 1)
    first = np.concatenate([[True], ~same])
    i0 = np.nonzero(first)[0]
    paired = np.zeros(len(i0), bool)
    nxt = i0 + 1
    ok = nxt < len(ks)
    paired[ok] = ~first[nxt[ok]]
    c0 = C[order[i0]]
    c1 = np.where(paired, C[order[np.minimum(nxt, len(order) - 1)]], -1)
    FF = F[order[i0]]
    tri_f = FF[:, 3] < 0
    b = np.nonzero(~paired)[0]
    cnt = np.where(tri_f[b], 3, 4)
    nodes = np.where(FF[b] < 0, 0, FF[b]); w = (FF[b] >= 0)
    zc = (Z[nodes] * w).sum(1) / cnt
    zr = np.where(w, Z[nodes], zc[:, None])
    flat = np.ptp(zr, axis=1) < 1e-12
    cxy = (xy[nodes] * w).sum(1) / cnt
    far = np.abs(cxy) > 5 * m2.CHORD
    zone = np.full(len(b), 4)                                  # wing (incl. tip)
    zone[flat & (zc < 1e-9)] = 7                               # symmetry
    zone[flat & (zc > z[-1] - 1e-9)] = 8                       # far side
    zone[~flat & far & (cxy.real <= 0)] = 5
    zone[~flat & far & (cxy.real > 0)] = 6
    names = {4: (3, "wall", "wing"), 5: (10, "velocity-inlet", "inlet"), 6: (5, "pressure-outlet", "outlet"),
             7: (7, "symmetry", "symmetry"), 8: (7, "symmetry", "farside")}
    inner = np.nonzero(paired)[0]
    sets = []
    if ENDPLATE:
        # zero-thickness endplate in the tip plane, box in wing-body coordinates (chords):
        # x from 0.05 c ahead of the LE to 0.10 c behind the TE, y +-0.45 c about the chord line
        fi = FF[inner]; ci = np.where(fi[:, 3] < 0, 3, 4); wi = fi >= 0; ni = np.where(wi, fi, 0)
        zi = (Z[ni] * wi).sum(1) / ci
        zri = np.where(wi, Z[ni], zi[:, None])
        on_tip = (np.ptp(zri, axis=1) < 1e-12) & (np.abs(zi - HALF) < 1e-9)
        body = ((xy[ni] * wi).sum(1) / ci) / m2.CHORD * np.exp(-1j * np.radians(angle))
        box = (body.real > -0.30) & (body.real < 0.85) & (np.abs(body.imag) < 0.45)
        ep = on_tip & box
        sets.append((9, 3, "wall", "endplate", inner[ep]))
        inner = inner[~ep]
    sets.insert(0, (3, 2, "interior", "interior-1", inner))
    for q, v in names.items():
        sets.append((q, v[0], v[1], v[2], b[zone == q]))
    FN, c0p, c1p = FF + 1, c0 + 1, c1 + 1
    with open(out, "w", newline="\n") as f:
        f.write("(2 3)\n(10 (0 1 %x 0 3))\n(12 (0 1 %x 0))\n(13 (0 1 %x 0))\n" % (xy.size, nc, len(FF)))
        f.write("(10 (1 1 %x 1 3)(\n" % xy.size)
        f.write("\n".join("%.10e %.10e %.10e" % t for t in zip(xy.real, xy.imag, Z)))
        f.write("\n))\n(12 (2 1 %x 1 0)(\n" % nc)
        f.write("\n".join(["4"] * len(H) + ["6"] * len(W)))
        f.write("\n))\n")
        st = 1
        for zid, bc, _, _, idx in sets:
            f.write("(13 (%x %x %x %x 0)(\n" % (zid, st, st + len(idx) - 1, bc))
            rows = np.column_stack([FN[idx][:, ::-1], c0p[idx], c1p[idx]]).tolist()   # reversed: normal c1 -> c0
            f.write("\n".join(("3 %x %x %x %x %x" % tuple(r[1:])) if r[0] == 0 else ("4 %x %x %x %x %x %x" % tuple(r)) for r in rows))
            f.write("\n))\n")
            st += len(idx)
        f.write("(45 (2 fluid fluid)())\n")
        for zid, _, typ, name, _ in sets:
            f.write("(45 (%d %s %s)())\n" % (zid, typ, name))
    print("cells %d  nodes %d  faces %d" % (nc, xy.size, len(FF)))
    print("min 2D areas O %.2e H %.2e tri %.2e  radial growth %.3f" % (a1, a2, a3, growth))
    print({s[3]: len(s[4]) for s in sets})


if __name__ == "__main__":
    main()
