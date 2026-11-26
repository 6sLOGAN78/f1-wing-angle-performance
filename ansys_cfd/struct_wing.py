"""Study 7: wing bending under the real CFD pressure.
Run with ANSYS's Python (it has h5py).
Usage: python struct_wing.py CASE_DIR OUT_DIR [THICKNESS_MM=3]

Reads the 'wing' wall of a 3D Fluent case (final.cas.h5 / final.dat.h5), converts the wall
pressure on each face into nodal forces, and writes an MAPDL deck (wing.inp):
  SHELL181 on the CFD surface faces, quasi-isotropic CFRP, clamped at the car centreline (z = 0),
  linear static solve, results written to res.txt.
The half wing runs from z = 0 (centreline, symmetry plane) to z = 0.5 m (tip)."""
import os
import sys

import h5py
import numpy as np

case, out = sys.argv[1], sys.argv[2]
t_mm = float(sys.argv[3]) if len(sys.argv) > 3 else 3.0
os.makedirs(out, exist_ok=True)

with h5py.File(case + "/final.cas.h5", "r") as f:
    m = f["meshes/1"]
    X = m["nodes/coords/1"][:]
    zt = m["faces/zoneTopology"]
    names = zt["name"][0].decode().split(";")
    zi = names.index("wing")
    f0, f1 = int(zt["minId"][zi]) - 1, int(zt["maxId"][zi])
    nn = m["faces/nodes/1/nnodes"][:]
    off = np.concatenate([[0], np.cumsum(nn.astype(np.int64))])
    allnodes = m["faces/nodes/1/nodes"][:]
    wn = nn[f0:f1].astype(np.int64)
    assert set(np.unique(wn)) <= {3, 4}, "unexpected face type on the wing"
    fn = np.zeros((f1 - f0, 4), np.int64)
    for j in range(4):
        jj = np.minimum(j, wn - 1)                # triangles repeat their last node
        fn[:, j] = allnodes[off[f0:f1] + jj].astype(np.int64) - 1
    ntri = int((wn == 3).sum())
    c0 = m["faces/c0/1"][:].astype(np.int64) - 1
    c1 = m["faces/c1/1"][:].astype(np.int64) - 1
    # centroids of the fluid cells next to the wing, from the faces around them
    wc = c0[f0:f1]
    need = np.zeros(c0.max() + 1, bool); need[wc] = True
    fc_all = None
    s = np.zeros((need.size, 3)); k = np.zeros(need.size)
    sel0 = np.nonzero(need[c0])[0]
    sel1 = np.nonzero(need[c1])[0]
    def fcent(ids):
        out_ = np.zeros((ids.size, 3))
        n_ = nn[ids].astype(np.int64)
        for j in range(4):
            w_ = (j < n_)
            out_[w_] += X[allnodes[off[ids[w_]] + j].astype(np.int64) - 1]
        return out_ / n_[:, None]
    np.add.at(s, c0[sel0], fcent(sel0)); np.add.at(k, c0[sel0], 1)
    np.add.at(s, c1[sel1], fcent(sel1)); np.add.at(k, c1[sel1], 1)
    cc = s[wc] / k[wc][:, None]

with h5py.File(case + "/final.dat.h5", "r") as f:
    p = f["results/1/phase-1/faces/SV_P/1"][f0:f1]

P = X[fn]                                    # (nf, 4, 3); triangles have P[:,3] == P[:,2]
tri = (wn == 3)
fcen = P.mean(1)
fcen[tri] = P[tri, :3].mean(1)
avec = 0.5 * np.cross(P[:, 2] - P[:, 0], P[:, 3] - P[:, 1])   # area vector of the quad
into = fcen - cc                             # fluid cell -> wall, i.e. pointing into the wing
sgn = np.sign(np.einsum("ij,ij->i", avec, into))
avec *= sgn[:, None]                          # now points into the wing
F = p[:, None] * avec                         # pressure force on the wing (gauge pressure)
tot = F.sum(0)

used, inv = np.unique(fn, return_inverse=True)
inv = inv.reshape(-1, 4)
XN = X[used]
FN = np.zeros((used.size, 3))
share = np.where(tri, 1 / 3, 1 / 4)[:, None]
for j in range(4):
    if j == 3:
        np.add.at(FN, inv[~tri, 3], (F * share)[~tri])
    else:
        np.add.at(FN, inv[:, j], F * share)

root = np.nonzero(XN[:, 2] < 1e-6)[0]
assert root.size > 0, "no root nodes at z = 0"
tipz = XN[:, 2].max()

L = []
L += ["/BATCH", "/NERR,200,99999999", "/PREP7", "ET,1,SHELL181", "KEYOPT,1,3,2",
      "SECTYPE,1,SHELL", "SECDATA,%g,1" % (t_mm / 1000.0),
      "MP,EX,1,70e9", "MP,PRXY,1,0.30", "MP,DENS,1,1600"]
L += ["N,%d,%.9e,%.9e,%.9e" % (i + 1, x, y, z) for i, (x, y, z) in enumerate(XN)]
L += ["E,%d,%d,%d,%d" % tuple(r + 1) for r in inv]
L += ["NSEL,S,LOC,Z,-1e-6,1e-6", "D,ALL,ALL,0", "NSEL,ALL"]
for i, (fx, fy, fz) in enumerate(FN):
    if (abs(fx) + abs(fy) + abs(fz)) > 0:
        L += ["F,%d,FX,%.6e" % (i + 1, fx), "F,%d,FY,%.6e" % (i + 1, fy), "F,%d,FZ,%.6e" % (i + 1, fz)]
L += ["FINISH", "/SOLU", "ANTYPE,STATIC", "SOLVE", "FINISH",
      "/POST1", "SET,LAST",
      "NSORT,U,Y", "*GET,uymin,SORT,,MIN", "*GET,uymax,SORT,,MAX",
      "NSORT,U,SUM", "*GET,usum,SORT,,MAX",
      "NSEL,S,LOC,Z,%.6f,%.6f" % (tipz - 1e-4, tipz + 1e-4),
      "NSORT,U,Y", "*GET,tipmin,SORT,,MIN", "*GET,tipmax,SORT,,MAX", "NSEL,ALL",
      "SHELL,TOP", "NSORT,S,EQV", "*GET,stop,SORT,,MAX",
      "SHELL,BOT", "NSORT,S,EQV", "*GET,sbot,SORT,,MAX",
      "FSUM", "*GET,ry,FSUM,0,ITEM,FY",
      "*CFOPEN,res,txt",
      "*VWRITE,uymin,uymax,usum,tipmin,tipmax,stop,sbot",
      "(7E16.7)",
      "*CFCLOS", "FINISH", "/EXIT,NOSAVE"]
with open(os.path.join(out, "wing.inp"), "w", newline="\n") as fo:
    fo.write("\n".join(L) + "\n")
print("nodes %d elements %d (triangles %d) root nodes %d tip z %.3f thickness %.1f mm" % (used.size, inv.shape[0], ntri, root.size, tipz, t_mm))
print("PRESSURE_FORCE %.4f %.4f %.4f" % tuple(tot))
