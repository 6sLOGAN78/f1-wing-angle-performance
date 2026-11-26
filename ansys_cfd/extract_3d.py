"""Run with ANSYS's Python (it has h5py). 3D Fluent case+data -> npz for the 3D video.
Usage: python extract_3d.py CASE_DIR OUT.npz [X_PLANE=0.9]

Saves: wing (and endplate, if any) surface faces with their wall pressure, and the cells cut by
the cross-flow plane x = X_PLANE (centroid y, z and u, v, w, p), to show the tip vortex."""
import sys

import h5py
import numpy as np

d, out = sys.argv[1], sys.argv[2]
x0 = float(sys.argv[3]) if len(sys.argv) > 3 else 0.9

with h5py.File(d + "/final.cas.h5", "r") as f:
    m = f["meshes/1"]
    X = m["nodes/coords/1"][:]
    zt = m["faces/zoneTopology"]
    names = zt["name"][0].decode().split(";")
    nn = m["faces/nodes/1/nnodes"][:].astype(np.int64)
    off = np.concatenate([[0], np.cumsum(nn)])
    alln = m["faces/nodes/1/nodes"][:].astype(np.int64) - 1
    c0 = m["faces/c0/1"][:].astype(np.int64) - 1
    c1 = m["faces/c1/1"][:].astype(np.int64) - 1
    ranges = {n: (int(zt["minId"][i]) - 1, int(zt["maxId"][i])) for i, n in enumerate(names)}

nf = nn.size
F4 = np.empty((nf, 4), np.int64)
for j in range(4):
    F4[:, j] = alln[off[:-1] + np.minimum(j, nn - 1)]
fx = X[F4, 0]
fmin, fmax = fx.min(1), fx.max(1)
nc = c0.max() + 1
cmin = np.full(nc, np.inf); cmax = np.full(nc, -np.inf)
np.minimum.at(cmin, c0, fmin); np.maximum.at(cmax, c0, fmax)
np.minimum.at(cmin, c1, fmin[:c1.size]); np.maximum.at(cmax, c1, fmax[:c1.size])
cut = np.nonzero((cmin <= x0) & (cmax >= x0))[0]
# centroids of the cut cells
need = np.zeros(nc, bool); need[cut] = True
s = np.zeros((nc, 3)); k = np.zeros(nc)
fc = X[F4].mean(1)
for cc, sel in ((c0, np.nonzero(need[c0])[0]), (c1, np.nonzero(need[c1])[0])):
    np.add.at(s, cc[sel], fc[sel]); np.add.at(k, cc[sel], 1)
cent = s[cut] / k[cut][:, None]

with h5py.File(d + "/final.dat.h5", "r") as f:
    c = f["results/1/phase-1/cells"]
    u, v, w, p = (c["SV_%s/1" % q][:][cut] for q in "UVWP")
    pf = f["results/1/phase-1/faces/SV_P/1"][:]

save = dict(x0=x0, cy=cent[:, 1], cz=cent[:, 2], u=u, v=v, w=w, p=p)
for zone in ("wing", "endplate"):
    if zone in ranges:
        a, b = ranges[zone]
        save[zone + "_xyz"] = X[F4[a:b]]
        save[zone + "_p"] = pf[a:b]
np.savez_compressed(out, **save)
print("ok", d, "cut cells", cut.size, "zones", [z for z in ("wing", "endplate") if z in ranges])
