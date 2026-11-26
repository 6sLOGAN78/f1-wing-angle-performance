"""2D O-grid around an inverted NACA 2412 rear-wing section, written as a Fluent .msh.

Chord 0.72 m = wing_area / wing_span from config/project.json (0.72 m2 / 1.0 m).
The repo does not define a section shape; NACA 2412 is an ASSUMPTION chosen because
its zero-lift angle (about -2 deg) matches the config. The wing is inverted, so
downforce is -y and positive incidence increases downforce.

Usage: python make_mesh.py ANGLE_DEG OUT.msh [N_AROUND] [N_RADIAL]
"""
import os
import sys
import numpy as np

CHORD = float(os.environ.get("MESH_CHORD", "0.72"))
NACA = os.environ.get("MESH_NACA", "2412")          # 4-digit code
UPRIGHT = os.environ.get("MESH_UPRIGHT", "0") == "1"  # 1 = normal lifting aerofoil (validation case)
M_, P_, T_ = int(NACA[0]) / 100, int(NACA[1]) / 10, int(NACA[2:]) / 100
FAR = 20.0        # far-field radius, chords
FIRST = 6.0e-6    # first cell height, chords (y+ ~ 1 at Re 4.1e6)


def naca(x, m=None, p=None, t=None):
    m = M_ if m is None else m; p = (P_ or 0.4) if p is None else p; t = T_ if t is None else t
    yt = 5 * t * (0.2969 * np.sqrt(x) - 0.1260 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
    yc = np.where(x < p, m / p**2 * (2 * p * x - x**2), m / (1 - p)**2 * (1 - 2 * p + 2 * p * x - x**2))
    dy = np.where(x < p, 2 * m / p**2 * (p - x), 2 * m / (1 - p)**2 * (p - x))
    th = np.arctan(dy)
    up = (x - yt * np.sin(th)) + 1j * (yc + yt * np.cos(th))
    lo = (x + yt * np.sin(th)) + 1j * (yc - yt * np.cos(th))
    return up, lo


def grid(n_around, n_radial):
    b = np.linspace(0, np.pi, 4001)
    x = 0.5 * (1 - np.cos(b))
    up, lo = naca(x)
    surf = np.concatenate([up[::-1], lo[1:]])   # TE -> upper -> LE -> lower -> TE
    surf[0] = surf[-1] = 1.0 + 0j
    tau = np.angle((surf[40] - 1) / (surf[-41] - 1))
    tau = abs(tau)
    n = 2 - tau / np.pi
    r_le = 1.1019 * T_**2
    z_te, z_s = 1.0 + 0j, 0.5 * r_le + 0j
    z_s += 1j * 0.05 * 0.5 * r_le
    k = (z_te - z_s) / n
    zt, zs = k / 2, -k / 2                      # circle-plane singular points

    def inv(z):
        w = (z - z_te) / (z - z_s)
        q = np.abs(w)**(1 / n) * np.exp(1j * np.angle(w) / n)
        return (zt - q * zs) / (1 - q)

    def fwd(c):
        w = (c - zt) / (c - zs)
        q = np.abs(w)**n * np.exp(1j * np.angle(w) * n)
        return (z_te - q * z_s) / (1 - q)

    c = inv(surf)
    c[0] = c[-1] = zt
    ctr = 0.5 * (c.real.max() + c.real.min()) + 0.5j * (c.imag.max() + c.imag.min())
    th = np.unwrap(np.angle(c - ctr))
    assert np.all(np.diff(th) > 0), "mapped contour is not star-shaped"
    ti = np.linspace(th[0], th[0] + 2 * np.pi, n_around + 1)[:-1]
    r0 = np.interp(ti, th, np.abs(c - ctr))
    # Per-angle first spacing in the circle plane so the PHYSICAL first cell is FIRST
    # everywhere, including the trailing edge where the map is singular.
    ray = np.exp(1j * ti)
    p0 = fwd(ctr + r0 * ray)
    p0[0] = z_te
    a_, b_ = np.full(n_around, 1e-9), np.full(n_around, 0.05)
    for _ in range(80):
        mid = np.sqrt(a_ * b_)
        far = np.abs(fwd(ctr + (r0 + mid) * ray) - p0) > FIRST
        b_ = np.where(far, mid, b_); a_ = np.where(far, a_, mid)
    s1 = np.sqrt(a_ * b_)
    s1 = np.exp(sum(np.roll(np.log(s1), k_) for k_ in (-1, 0, 1)) / 3)
    L = FAR - r0
    gl, gh = np.full(n_around, 1.0001), np.full(n_around, 1.6)
    for _ in range(100):
        g = 0.5 * (gl + gh)
        big = s1 * (g**n_radial - 1) / (g - 1) > L
        gh = np.where(big, g, gh); gl = np.where(big, gl, g)
    P = np.empty((n_radial + 1, n_around), complex)
    for j in range(n_radial + 1):
        P[j] = fwd(ctr + (r0 + s1 * (g**j - 1) / (g - 1)) * ray)
    g = g.max()
    P[0] = np.where(np.arange(n_around) == 0, z_te, P[0])
    return P, g


def main():
    angle = float(sys.argv[1])
    out = sys.argv[2]
    na = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    nr = int(sys.argv[4]) if len(sys.argv) > 4 else 140
    P, g = grid(na, nr)
    if UPRIGHT:
        P = (P - 0.25) * np.exp(-1j * np.radians(angle)) * CHORD         # nose-up, lift +y
    else:
        P = np.conj(P - 0.25) * np.exp(1j * np.radians(angle)) * CHORD   # invert, rotate nose-down
    nj, ni = P.shape
    nid = lambda j, i: j * ni + (i % ni) + 1
    cid = lambda j, i: j * ni + (i % ni) + 1
    area = 0
    a = P[:-1]; b = np.roll(P, -1, 1)[:-1]; c = np.roll(P, -1, 1)[1:]; d = P[1:]
    area = 0.5 * ((np.conj(c - a) * (d - b)).imag)
    assert np.all(area > 0) or np.all(area < 0), "inverted cells: %d" % min((area > 0).sum(), (area < 0).sum())
    sgn = 1 if area.mean() > 0 else -1
    interior, wall, inlet, outlet = [], [], [], []
    for j in range(nj - 1):                     # radial edges: cells i-1 | i
        for i in range(ni):
            interior.append((nid(j, i), nid(j + 1, i), cid(j, i), cid(j, i - 1)))
    for j in range(1, nj - 1):                  # ring edges: cells j-1 | j
        for i in range(ni):
            interior.append((nid(j, i), nid(j, i + 1), cid(j - 1, i), cid(j, i)))
    for i in range(ni):
        wall.append((nid(0, i + 1), nid(0, i), cid(0, i), 0))
        mid = 0.5 * (P[-1, i] + P[-1, (i + 1) % ni])
        (outlet if mid.real > 0 else inlet).append((nid(nj - 1, i), nid(nj - 1, i + 1), cid(nj - 2, i), 0))
    if sgn > 0:   # Fluent expects c0 on the right of n0->n1
        flip = lambda L: [(q[1], q[0], q[2], q[3]) for q in L]
        interior, wall, inlet, outlet = map(flip, (interior, wall, inlet, outlet))
    ncell = (nj - 1) * ni
    zones = [(3, 2, "interior", "interior-1", interior), (4, 3, "wall", "wing", wall),
             (5, 10, "velocity-inlet", "inlet", inlet), (6, 5, "pressure-outlet", "outlet", outlet)]
    nface = sum(len(z[4]) for z in zones)
    with open(out, "w", newline="\n") as f:
        f.write("(2 2)\n(10 (0 1 %x 0 2))\n(12 (0 1 %x 0))\n(13 (0 1 %x 0))\n" % (P.size, ncell, nface))
        f.write("(10 (1 1 %x 1 2)(\n" % P.size)
        for p in P.ravel():
            f.write("%.12e %.12e\n" % (p.real, p.imag))
        f.write("))\n(12 (2 1 %x 1 3))\n" % ncell)
        start = 1
        for zid, bc, _, _, faces in zones:
            f.write("(13 (%x %x %x %x 2)(\n" % (zid, start, start + len(faces) - 1, bc))
            for q in faces:
                f.write("%x %x %x %x\n" % q)
            f.write("))\n")
            start += len(faces)
        f.write("(45 (2 fluid fluid)())\n")
        for zid, _, typ, name, _ in zones:
            f.write("(45 (%d %s %s)())\n" % (zid, typ, name))
    e = np.abs(np.diff(P, axis=0)[0]); print("first cell m: min %.2e max %.2e  min area %.2e" % (e.min(), e.max(), np.abs(area).min()))
    print("cells %d  growth %.4f  inlet %d outlet %d wall %d  orientation %d" % (ncell, g, len(inlet), len(outlet), len(wall), sgn))


if __name__ == "__main__":
    main()
