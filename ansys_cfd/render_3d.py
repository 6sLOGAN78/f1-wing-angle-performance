"""Render the 3D wing video from extract_3d.py output.

Usage: render_3d.py FIELDS_DIR OUT.mp4 [--frame CASE OUT.png]
FIELDS_DIR holds d3_<angle>.npz (d3.npz is 5 deg) and d3_ep_<angle>.npz.
Left: the full wing (mirrored half-wing CFD) coloured by surface pressure, seen from below.
Right top: the wake 0.5 chord behind the wing: total-pressure loss and cross-flow arrows (tip vortex).
Right bottom: the 3D CFD downforce and drag curves, current case marked."""
import csv
import os
import subprocess
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.tri import Triangulation
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from scipy.interpolate import LinearNDInterpolator

V = 300 / 3.6
Q = 0.5 * 1.225 * V**2
HERE = os.path.dirname(os.path.abspath(__file__))
ANGLES = [0, 5, 10, 15, 17, 18, 20, 25, 30]
plt.rcParams.update({"text.color": "white", "axes.labelcolor": "white", "xtick.color": "white", "ytick.color": "white"})
CMAP = plt.get_cmap("RdBu_r")
NORM = matplotlib.colors.TwoSlopeNorm(vmin=-2.5, vcenter=0.0, vmax=1.0)


def fname(case):
    return {"5": "d3", "ep_5": "d3_ep_5", "ep_15": "d3_ep_15"}.get(case, "d3_" + case)


def load(fd, case):
    f = dict(np.load(os.path.join(fd, fname(case) + ".npz")))
    keep = np.abs(f["cz"]) < 1.3
    cy, cz = f["cy"][keep], f["cz"][keep]
    u, v, w, p = (f[k][keep] for k in "uvwp")
    loss = 1 - (p + 0.5 * 1.225 * (u**2 + v**2 + w**2)) / Q
    # mirror to the full span
    Z = np.concatenate([cz, -cz]); Y = np.concatenate([cy, cy])
    L = np.concatenate([loss, loss]); Vv = np.concatenate([v, v]); W = np.concatenate([w, -w])
    zg, yg = np.linspace(-0.95, 0.95, 34), np.linspace(-0.42, 0.30, 14)
    GZ, GY = np.meshgrid(zg, yg)
    pts = np.c_[Z, Y]
    gv = LinearNDInterpolator(pts, Vv)(GZ, GY); gw = LinearNDInterpolator(pts, W)(GZ, GY)
    polys = []; cols = []
    for zone in ("wing", "endplate"):
        if zone + "_xyz" in f:
            P = f[zone + "_xyz"]; cp = f[zone + "_p"] / Q
            for s in (1, -1):
                M = P.copy(); M[:, :, 2] *= s
                polys.append(M)
                cols.append(CMAP(NORM(cp)) if zone == "wing" else np.tile([0.80, 0.82, 0.86, 0.22], (len(cp), 1)))
    return dict(tri=Triangulation(Z, Y), loss=L, GZ=GZ, GY=GY, gv=gv, gw=gw,
                polys=np.concatenate(polys), cols=np.concatenate(cols), ep="endplate_xyz" in f)


def curves():
    rows = list(csv.DictReader(open(os.path.join(HERE, "results_3d.csv"))))
    plain = sorted((float(r["angle_deg"]), float(r["cl_down"]), float(r["cd"])) for r in rows
                   if r["case"].startswith("w3d_") and not r["case"].startswith("w3d_ep_"))
    ep = sorted((float(r["angle_deg"]), float(r["cl_down"]), float(r["cd"])) for r in rows if r["case"].startswith("w3d_ep_"))
    return np.array(plain), np.array(ep)


def draw(fig, data, case, azim, plain, ep):
    fig.clf(); fig.patch.set_facecolor("#0d1117")
    angle = float(case.replace("ep_", ""))
    ax1 = fig.add_axes([0.0, 0.04, 0.60, 0.84], projection="3d")
    ax1.set_facecolor("#0d1117")
    pc = Poly3DCollection(data["polys"][:, :, [0, 2, 1]], facecolors=data["cols"], edgecolors="none")
    ax1.add_collection3d(pc)
    ax1.set_xlim(-0.25, 0.6); ax1.set_ylim(-0.55, 0.55); ax1.set_zlim(-0.25, 0.25)
    ax1.set_box_aspect((0.85, 1.1, 0.5), zoom=0.95)
    ax1.view_init(elev=-28, azim=azim)
    ax1.set_axis_off()
    sm = plt.cm.ScalarMappable(norm=NORM, cmap=CMAP)
    cb = fig.colorbar(sm, ax=ax1, orientation="horizontal", fraction=0.03, pad=0.0, shrink=0.55)
    cb.set_label("Surface pressure coefficient (blue = suction, the side that pulls the car down)", color="white")
    fig.text(0.02, 0.86, "Underside of the wing (suction side), full span" + ("; endplates shown see-through" if data["ep"] else ""), color="#9aa4b2", fontsize=13)

    ax2 = fig.add_axes([0.64, 0.50, 0.34, 0.36]); ax2.set_facecolor("#0d1117")
    t = ax2.tricontourf(data["tri"], data["loss"], levels=np.linspace(0, 0.6, 25), cmap="magma", extend="max")
    ax2.quiver(data["GZ"], data["GY"], data["gw"], data["gv"], color="white", scale=500, width=0.0022, alpha=0.8)
    ax2.set_xlim(-0.95, 0.95); ax2.set_ylim(-0.42, 0.30); ax2.set_aspect("equal")
    ax2.set_xlabel("Span position (m)"); ax2.set_ylabel("Height (m)")
    ax2.set_title("Wake 0.5 chord behind the wing: energy lost + cross-flow\n(the swirl at each tip is the tip vortex)", color="white", fontsize=12)
    cb2 = fig.colorbar(t, ax=ax2, fraction=0.03, pad=0.02, ticks=[0, 0.2, 0.4, 0.6]); cb2.ax.tick_params(colors="white")
    cb2.set_label("Total-pressure loss / q", color="white")

    ax3 = fig.add_axes([0.67, 0.08, 0.30, 0.30]); ax3.set_facecolor("#161b22")
    ax3.plot(plain[:, 0], plain[:, 1], "-o", color="#58a6ff", label="Downforce coeff.", ms=4)
    ax3.plot(plain[:, 0], plain[:, 2], "-o", color="#f0883e", label="Drag coeff.", ms=4)
    if len(ep):
        ax3.plot(ep[:, 0], ep[:, 1], "s", color="#58a6ff", mfc="none", ms=9, mew=2, label="Downforce, with endplates")
    row = ep if case.startswith("ep_") else plain
    k = np.argmin(np.abs(row[:, 0] - angle))
    ax3.axvline(angle, color="white", lw=1, alpha=0.5)
    ax3.plot([angle], [row[k, 1]], "o", color="white", ms=10, mfc="none", mew=2)
    ax3.set_xlabel("Wing angle (deg)"); ax3.set_xlim(-1, 31); ax3.set_ylim(0, 1.25)
    ax3.grid(alpha=0.2); ax3.legend(loc="upper left", fontsize=9, facecolor="#161b22", edgecolor="#30363d", labelcolor="white")
    ax3.set_title("3D wing, ANSYS Fluent (SST k-omega, 300 km/h)", color="white", fontsize=12)
    for s in ax3.spines.values():
        s.set_color("#30363d")

    title = "F1 wing in 3D  -  angle %g deg%s" % (angle, "  -  WITH ENDPLATES" if data["ep"] else "")
    fig.text(0.02, 0.95, title, fontsize=26, weight="bold", color="white")
    sub = "Downforce coeff. %.3f   Drag coeff. %.3f   Downforce/drag %.1f" % (row[k, 1], row[k, 2], row[k, 1] / row[k, 2])
    if case == "30":
        sub += "   (stalled: flow separated, values swing)"
    fig.text(0.02, 0.91, sub, fontsize=15, color="#c9d1d9")


def main():
    fd, out = sys.argv[1], sys.argv[2]
    plain, ep = curves()
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100)
    if "--frame" in sys.argv:
        i = sys.argv.index("--frame"); case = sys.argv[i + 1]
        draw(fig, load(fd, case), case, -60, plain, ep); fig.savefig(sys.argv[i + 2], facecolor=fig.get_facecolor()); return
    seq = [(str(a), 48) for a in ANGLES] + [("ep_5", 60), ("ep_15", 60)]
    fps = 24
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", "1920x1080", "-r", str(fps),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", out], stdin=subprocess.PIPE)
    total = sum(n for _, n in seq); j = 0
    for case, n in seq:
        data = load(fd, case)
        for _ in range(n):
            azim = -75 + 50 * np.sin(2 * np.pi * j / total)
            draw(fig, data, case, azim, plain, ep)
            fig.canvas.draw()
            ff.stdin.write(np.asarray(fig.canvas.buffer_rgba()).tobytes())
            j += 1
        print(case, "frames", j, "/", total, flush=True)
    ff.stdin.close()
    print("ffmpeg exit", ff.wait(), "frames", total, "seconds", total / fps)


if __name__ == "__main__":
    main()
