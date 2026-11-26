"""Run with ANSYS's Python (it has h5py). Fluent case+data -> npz of cell centroid, p, u, v.
Usage: python extract_fields.py FOLDER_WITH_final.cas.h5 OUT.npz"""
import sys
import h5py
import numpy as np

d, out = sys.argv[1], sys.argv[2]
with h5py.File(d + "/final.cas.h5", "r") as f:
    m = f["meshes/1"]
    xy = m["nodes/coords/1"][:]
    nn = m["faces/nodes/1/nnodes"][:]
    assert (nn == 2).all()
    fn = m["faces/nodes/1/nodes"][:].reshape(-1, 2).astype(int) - 1
    c0 = m["faces/c0/1"][:].astype(int) - 1
    c1 = m["faces/c1/1"][:].astype(int) - 1
n = c0.max() + 1
s = np.zeros((n, 2)); k = np.zeros(n)
half = xy[fn].sum(1)
np.add.at(s, c0, half); np.add.at(k, c0, 2)
np.add.at(s, c1, half[:len(c1)]); np.add.at(k, c1, 2)
assert (k == 8).all()
with h5py.File(d + "/final.dat.h5", "r") as f:
    c = f["results/1/phase-1/cells"]
    p, u, v = (c["SV_%s/1" % q][:] for q in "PUV")
np.savez(out, xy=s / k[:, None], p=p, u=u, v=v)
print("ok", n, "speed max", np.hypot(u, v).max(), "p range", p.min(), p.max())
