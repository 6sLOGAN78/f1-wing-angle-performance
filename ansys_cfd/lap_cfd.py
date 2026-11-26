"""Study 2: lap times with the wing coefficients from ANSYS Fluent instead of the formula.

Runs the project's own lap solver (f1/src/f1wing) on its three tracks, for fixed wing angles
0..30 deg, twice: once with the project's analytic wing model and once with the 3D CFD polar
(results_3d.csv, plain wing, PCHIP-interpolated). Yaw and ride-height multipliers are kept.
Writes cfd/results_lap.csv (every lap) and cfd/results_lap_optima.csv (best angle per track).
Usage: python lap_cfd.py"""
from __future__ import annotations

import csv
import math
import sys
import time
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import minimize_scalar

HERE = Path(__file__).resolve().parent
REPO = HERE.parent if (HERE.parent / "src" / "f1wing").exists() else HERE.parent / "f1"
sys.path.insert(0, str(REPO / "src"))

import f1wing.aero as aero  # noqa: E402
from f1wing.config import load_project_config, load_track  # noqa: E402
from f1wing.lap import FixedAngleSchedule, solve_lap  # noqa: E402

# ---- CFD polar (3D half-wing runs; coefficients are for the whole wing)
rows = [r for r in csv.DictReader(open(HERE / "results_3d.csv"))
        if r["case"].startswith("w3d_") and not r["case"].startswith("w3d_ep_") and r["status"] == "done"]
rows.sort(key=lambda r: float(r["angle_deg"]))
A = np.array([float(r["angle_deg"]) for r in rows])
CL = PchipInterpolator(A, [float(r["cl_down"]) for r in rows])
CD = PchipInterpolator(A, [float(r["cd"]) for r in rows])

formula = aero.wing_coefficients


def cfd_wing(angle_deg, speed_mps, yaw_deg, ride_height_m, cfg):
    base = formula(angle_deg, speed_mps, yaw_deg, ride_height_m, cfg)   # validation + multipliers
    mult = base.yaw_multiplier * base.ride_height_multiplier
    cl = max(0.0, float(CL(angle_deg)) * mult)
    cd = float(CD(angle_deg))
    return aero.WingCoefficients(
        angle_deg=base.angle_deg, effective_angle_deg=base.effective_angle_deg,
        aspect_ratio=base.aspect_ratio, lift_curve_slope_3d_per_rad=base.lift_curve_slope_3d_per_rad,
        cl=cl, cd_profile=cd, cd_induced=0.0, cd_stall=0.0, cd=cd,
        efficiency=cl / cd if cd > 0 else math.inf,
        yaw_multiplier=base.yaw_multiplier, ride_height_multiplier=base.ride_height_multiplier)


MODELS = {"project_formula": formula, "ansys_cfd": cfd_wing}

cfg = load_project_config(REPO / "config" / "project.json")
tracks = {p.stem: load_track(p, cfg.solver.track_spacing_m) for p in sorted((REPO / "tracks").glob("*.json"))}
angles = list(range(0, 31))

out = open(HERE / "results_lap.csv", "w", newline="")
w = csv.writer(out)
w.writerow(["track", "model", "angle_deg", "lap_time_s", "max_speed_kph", "min_speed_kph", "wing_cl", "wing_cd", "converged"])
best = []
t0 = time.time()
for model, fn in MODELS.items():
    aero.wing_coefficients = fn
    for name, track in tracks.items():
        times = []
        for a in angles:
            r = solve_lap(track, cfg, FixedAngleSchedule(float(a)))
            c = fn(float(a), 80.0, 0.0, cfg.aero.nominal_ride_height_m, cfg.aero)
            w.writerow([name, model, a, "%.4f" % r.lap_time_s, "%.1f" % (r.maximum_speed_mps * 3.6),
                        "%.1f" % (r.minimum_speed_mps * 3.6), "%.4f" % c.cl, "%.4f" % c.cd, r.converged])
            times.append(r.lap_time_s)
        out.flush()
        it = PchipInterpolator(angles, times)
        o = minimize_scalar(lambda x: float(it(x)), bounds=(0, 30), method="bounded", options={"xatol": 0.02})
        ra = solve_lap(track, cfg, FixedAngleSchedule(float(o.x)))
        best.append([name, model, "%.2f" % o.x, "%.4f" % ra.lap_time_s, angles[int(np.argmin(times))], "%.4f" % min(times)])
        print(model, name, "best %.2f deg %.3f s" % (o.x, ra.lap_time_s), "(%.0f s so far)" % (time.time() - t0), flush=True)
aero.wing_coefficients = formula
out.close()
with open(HERE / "results_lap_optima.csv", "w", newline="") as f:
    cw = csv.writer(f)
    cw.writerow(["track", "model", "optimum_angle_deg", "lap_time_s", "best_integer_angle_deg", "best_integer_lap_time_s"])
    cw.writerows(best)
print("LAP_DONE")
