"""Render the 2D angle-sweep video from extracted Fluent fields.

Usage: render_2d.py FIELDS_DIR RESULTS_CSV OUT.mp4 [--frame ANGLE OUT.png]
FIELDS_DIR holds a_<angle>.npz files. Frames between simulated angles are blended and
labelled as such on screen.
"""
import csv
import glob
import os
import subprocess
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree, Delaunay
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_mesh as m2

V = 300 / 3.6
Q = 0.5 * 1.225 * V**2
NA, NR = 400, 140
BASE, _ = m2.grid(NA, NR)


def nodes(angle):
    return np.conj(BASE - 0.25) * np.exp(1j * np.radians(angle)) * m2.CHORD


def centres(P):
    R = np.roll(P, -1, 1)
    return 0.25 * (P[:-1] + R[:-1] + P[1:] + R[1:])


def load(path, angle):
    d = np.load(path)
    c = centres(nodes(angle))
    want = np.column_stack([c.real.ravel(), c.imag.ravel()])
    dist, idx = cKDTree(d["xy"]).query(want)
    assert dist.max() < 1e-6 and len(np.unique(idx)) == len(idx), "cell match failed %g" % dist.max()
    g = lambda a: a[idx].reshape(NR, NA)
    return dict(u=g(d["u"]) / V, v=g(d["v"]) / V, cp=g(d["p"]) / Q)


def blend(keys, data, a):
    i = int(np.clip(np.searchsorted(keys, a, side="right") - 1, 0, len(keys) - 1))
    if abs(keys[i] - a) < 1e-9 or i == len(keys) - 1:
        return data[i], keys[i], keys[i]
    t = (a - keys[i]) / (keys[i + 1] - keys[i])
    return {k: (1 - t) * data[i][k] + t * data[i + 1][k] for k in data[i]}, keys[i], keys[i + 1]


def draw(fig, angle, f, lo, hi, curve):
    fig.clf()
    fig.patch.set_facecolor("#0f1216")
    P = nodes(angle); c = centres(P)
    surf = np.append(P[0], P[0, 0])
    wrap = lambda a: np.concatenate([a, a[:, :1]], 1)
    X, Y = wrap(c.real), wrap(c.imag)
    J = 124
    ax1 = fig.add_axes([0.035, 0.09, 0.60, 0.78]); ax2 = fig.add_axes([0.68, 0.52, 0.30, 0.35]); ax3 = fig.add_axes([0.70, 0.10, 0.275, 0.31])
    sp = np.hypot(f["u"], f["v"])
    im = ax1.pcolormesh(X[:J], Y[:J], wrap(sp)[:J], shading="gouraud", cmap="turbo", vmin=0, vmax=2.2, rasterized=True)
    xg, yg = np.linspace(-0.55, 1.25, 150), np.linspace(-0.62, 0.62, 104)
    GX, GY = np.meshgrid(xg, yg)
    pts = np.column_stack([c.real[:J:2, ::2].ravel(), c.imag[:J:2, ::2].ravel()])
    tri = Delaunay(pts)
    gu = LinearNDInterpolator(tri, f["u"][:J:2, ::2].ravel())(GX, GY)
    gv = LinearNDInterpolator(tri, f["v"][:J:2, ::2].ravel())(GX, GY)
    inside = matplotlib.path.Path(np.column_stack([surf.real, surf.imag])).contains_points(np.column_stack([GX.ravel(), GY.ravel()])).reshape(GX.shape)
    gu, gv = np.ma.array(gu, mask=inside | np.isnan(gu)), np.ma.array(gv, mask=inside | np.isnan(gv))
    ax1.streamplot(xg, yg, gu, gv, color=(1, 1, 1, 0.45), linewidth=0.7, density=1.5, arrowsize=0.6)
    for ax in (ax1, ax2):
        ax.fill(surf.real, surf.imag, color="#20252b", ec="white", lw=1.0, zorder=5)
        ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax1.set_xlim(-0.5, 1.2); ax1.set_ylim(-0.6, 0.6)
    ax2.set_xlim(-0.35, 0.75); ax2.set_ylim(-0.36, 0.36)
    cb = fig.colorbar(im, ax=ax1, orientation="horizontal", fraction=0.035, pad=0.02)
    cb.set_label("Air speed / 300 km/h", color="white"); cb.ax.tick_params(colors="white")
    im2 = ax2.pcolormesh(X[:J], Y[:J], wrap(f["cp"])[:J], shading="gouraud", cmap="RdBu_r", vmin=-3, vmax=3, rasterized=True)
    ax2.set_title("Pressure coefficient (blue = suction)", color="white", fontsize=12)
    cb2 = fig.colorbar(im2, ax=ax2, fraction=0.03, pad=0.02); cb2.ax.tick_params(colors="white")
    if curve is not None and len(curve[0]):
        a, cl, cd = curve[:3]
        ax3.errorbar(a, cl, yerr=curve[3] / 2, fmt="o-", color="#4cc9f0", ms=4, capsize=3, label="Downforce coeff. (2D CFD, bar = swing)")
        ax3.plot(a, 10 * cd, "s-", color="#f9844a", ms=4, label="Drag coeff. x 10 (2D CFD)")
        ax3.plot([angle] * 2, [np.interp(angle, a, cl), 10 * np.interp(angle, a, cd)], "o", color="white", ms=9, mfc="none", mew=2)
        ax3.axvline(angle, color="white", lw=0.8, alpha=0.5)
        ax3.legend(loc="best", fontsize=9, facecolor="#1b2026", labelcolor="white", edgecolor="#444")
    ax3.set_xlim(-0.5, 30.5); ax3.set_xlabel("Wing angle (deg)", color="white"); ax3.set_facecolor("#151a20")
    ax3.tick_params(colors="white"); ax3.grid(alpha=0.2)
    fig.text(0.035, 0.93, "Rear-wing section, %.1f°" % angle, color="white", fontsize=24, weight="bold")
    tag = "simulated angle" if lo == hi else "blended between simulated %g° and %g°" % (lo, hi)
    if curve is not None and np.interp(angle, curve[0], curve[3]) > 0.05:
        tag += "  |  stalled, unsteady: one snapshot, forces averaged"
    fig.text(0.30, 0.94, tag, color="#ff6b6b" if "unsteady" in tag else ("#9be564" if lo == hi else "#ffd166"), fontsize=15)
    fig.text(0.035, 0.025, "ANSYS Fluent 2026 R1 Student | 2D steady RANS, SST k-ω | inverted NACA 2412 (assumed shape), chord 0.72 m, 300 km/h | "
             "not a time history; steady results after stall are less reliable", color="#aab2bd", fontsize=11)


def main():
    fd, rc, out = sys.argv[1:4]
    keys = sorted(float(os.path.basename(p)[2:-4]) for p in glob.glob(os.path.join(fd, "a_*.npz")))
    data = [load(os.path.join(fd, "a_%g.npz" % k), k) for k in keys]
    rows = [r for r in csv.DictReader(open(rc)) if r["case"].startswith("a_") and r["status"] == "done"]
    rows.sort(key=lambda r: float(r["angle_deg"]))
    curve = [np.array([float(r[k]) for r in rows]) for k in ("angle_deg", "cl_down", "cd", "cl_spread")]
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100)
    if "--frame" in sys.argv:
        i = sys.argv.index("--frame"); a = float(sys.argv[i + 1])
        draw(fig, a, *blend(keys, data, a), curve); fig.savefig(sys.argv[i + 2], facecolor=fig.get_facecolor()); return
    fps, seq = 24, []
    for i, k in enumerate(keys):
        seq += [k] * (fps if i in (0, len(keys) - 1) else fps // 2)          # hold on real results
        if i + 1 < len(keys):
            n = max(4, int(round((keys[i + 1] - k) * 8)))
            seq += list(k + (keys[i + 1] - k) * np.arange(1, n) / n)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1920x1080", "-r", str(fps),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out], stdin=subprocess.PIPE)
    last, buf = None, None
    for a in seq:
        if a != last:
            draw(fig, a, *blend(keys, data, a), curve); fig.canvas.draw()
            buf, last = bytes(fig.canvas.buffer_rgba()), a
        ff.stdin.write(buf)
    ff.stdin.close()
    print("ffmpeg exit", ff.wait(), "frames", len(seq), "seconds", len(seq) / fps)


if __name__ == "__main__":
    main()
