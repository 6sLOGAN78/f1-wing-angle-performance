# CFD and structural add-on: what ANSYS says about the wing model

ME3106 project "Effect of rear-wing angle on F1 car performance". This is the ANSYS add-on run on 25–26 Nov 2026. It covers ANSYS Fluent 2026 R1 (Student) for the flow and ANSYS Mechanical APDL for the structure.

## Verdict

The project's wing **lift** model holds up against CFD up to about 18°. Its **drag** and **stall** assumptions do not:

| Project assumption (`config/project.json`) | CFD result | Verdict |
|---|---|---|
| 2D lift slope 6.1 /rad | 6.04 /rad (2D, 0–5°) | ✓ within 1% |
| Zero-lift angle −2° | −2.0° (2D) | ✓ |
| Finite-wing 3D slope 2.18 /rad (from AR 1.39, e 0.78) | 2.30 /rad (3D, 0–10°) | ✓ within 6% |
| Wing CD0 0.055 | ≈ 0.012 (CD at 0°) | ✗ about 4.6× too high |
| Wing CD at 5°: 0.076 | 0.027 | ✗ 2.8× too high |
| Stall at 18° | 2D section: 17–18° ✓. 3D wing: 25–30° | ✗ for the 3D wing |
| Downforce ∝ V² (constant CL) | CL changes ≤ 2.6% from 150 to 350 km/h | ✓ |

The model applies a 2D section stall angle (18°) to a 3D wing. On this low-aspect-ratio wing (span 1.0 m, chord 0.72 m), the tip vortices wash the flow down. That lowers the angle each section actually sees, so the 3D wing stalls about 8° later than its section.

## 1. How it was simulated

| Item | 2D section | 3D wing |
|---|---|---|
| Geometry | Inverted NACA 2412, chord 0.72 m | Same section, half wing (span 0.5 m to the symmetry plane = full 1.0 m) |
| Mesh | Structured O-grid via a conformal map, 56k cells, first cell 6×10⁻⁶ c (y+ ≈ 1–2), far field 20 c | O-grid extruded spanwise plus an H-block beyond the tip, 702k cells |
| Physics | Steady incompressible RANS, SST k-ω, 300 km/h, ρ 1.225 kg/m³ | Same |
| Iterations | 2000 (forces averaged over the last 600) | 1000 / 600 (averaged over the last 200; forces flat after ≈ 200) |
| Extras | URANS at 19° and 22°; speed sweep; DRS two-element (gmsh hybrid mesh) | Zero-thickness endplate variant |

## 2. Can the numbers be trusted?

**Mesh independence (2D, inverted NACA 2412)**

| Mesh | Cells | CL down 5° | CL down 15° |
|---|---|---|---|
| Coarse 280×100 | 28k | 0.732 | separated (0.73 ± 0.56) |
| Medium 400×140 (used for the sweep) | 56k | 0.737 | 1.615 |
| Fine 560×200 | 112k | 0.734 | 1.611 |

The medium and fine meshes agree within 0.4% at both angles. The coarse mesh is fine at low angle but stalls early at 15°, even with a 10° → 12.5° → 15° angle ramp. Near stall, resolution matters, and that justifies the medium mesh.

**Validation against wind-tunnel data (NACA 0012, Re 6×10⁶, Ladson NASA TM-4074)**

| α | CL CFD | CL test | Error | CD CFD | CD test |
|---|---|---|---|---|---|
| 0° | 0.000 | −0.007 | — | 0.0080 | 0.0081 |
| 5° | 0.531 | 0.536 | −0.9% | 0.0103 | 0.0085 |
| 10° | 1.042 | 1.057 | −1.5% | 0.0167 | 0.0119 |
| 15° (fine mesh) | 1.462 | 1.49 | −1.9% | 0.0300 | 0.0183 |

- **Lift:** within 2% at every angle.
- **Drag:** 20–65% high above 0°; NASA's SST reference solutions are also above the experiment (CFL3D 0.0124 at 10°, 0.0222 at 15°). The likely causes are a fully turbulent boundary layer and a 20-chord far field (NASA's reference grids reach about 500 chords). So CFD drag here is **conservative**. Even so, the project's drag is 2–5× higher still.
- **Mesh at 15°:** on the medium mesh the 0012 case separated at 15°. The fine mesh fixed it. Reference values came from a secondary source (SimFlow's validation page) because the NASA TMR site's certificate failed.

**3D wall resolution:** the maximum y+ on the 3D wing is 270–380. That's far above the 2D runs, so Fluent's SST wall treatment runs in wall-function mode near the leading edge. Lift agrees with the finite-wing formula within 6%, which suggests the forces are sound. The 3D drag is less certain than the 2D drag.

## 3. Results

### 3.1 2D section polar (inverted NACA 2412, 300 km/h)
| α | 0 | 2.5 | 5 | 7.5 | 10 | 12.5 | 15 | 16 | 17 | 18 | 19 | 20 | 22 | 25 | 30 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CL down | 0.21 | 0.48 | 0.74 | 0.99 | 1.23 | 1.45 | 1.62 | 1.67 | **1.70** | 1.30* | 1.00* | 1.26* | 0.94* | 0.83* | 0.76 |
| CD | 0.009 | 0.010 | 0.012 | 0.015 | 0.021 | 0.025 | 0.035 | 0.038 | 0.044 | 0.10* | 0.18* | 0.12* | 0.21* | 0.30* | 0.45 |

\* Separated, unsteady flow; the steady solver's value swings, so treat it as an average. **The section stalls at 17–18°**, which confirms the project's 18° for a 2D section.

**Unsteady stall (URANS, 1300 time steps):** at 19°, CL swings 1.45–1.61 (mean 1.56). At 22°, CL swings 1.20–1.59 (mean 1.40). After stall the wing is not just weaker: its load fluctuates by ±0.2 in CL, which a driver feels as buffeting.

### 3.2 3D wing polar
| α | 0 | 5 | 10 | 15 | 17 | 18 | 20 | 25 | 30 |
|---|---|---|---|---|---|---|---|---|---|
| CL down (CFD) | 0.083 | 0.269 | 0.484 | 0.703 | 0.795 | 0.848 | 0.941 | **1.161** | 0.80* |
| CL down (project formula) | 0.076 | 0.267 | 0.458 | 0.648 | 0.724 | 0.763 | 0.573 | 0.281 | 0.137 |
| CD (CFD) | 0.012 | 0.027 | 0.062 | 0.120 | 0.151 | 0.168 | 0.205 | 0.313 | 0.43* |
| CD (project formula) | 0.057 | 0.076 | 0.117 | 0.178 | 0.209 | 0.226 | 0.195 | 0.426 | 0.581 |
| L/D (CFD) | 7.0 | 9.9 | 7.8 | 5.9 | 5.3 | 5.1 | 4.6 | 3.7 | 1.9 |

The 3D wing makes only about 37% of the 2D section's downforce at 5° (0.269 vs 0.737). That is the cost of tip leakage on an aspect-ratio-1.4 wing.

### 3.3 Speed sweep (2D, 5° and 15°)
From 150 to 350 km/h, CL changes by +2.0% at 5° (0.725 → 0.739) and +3.7% at 15° (1.567 → 1.625). CD falls by 10% because of Reynolds-number effects. So downforce ∝ V² holds to within a few per cent, as the project assumes.

### 3.4 Endplates (study 6, 3D)
| α | CL no endplate | CL with endplate | Gain | L/D no → with |
|---|---|---|---|---|
| 5° | 0.269 | 0.413 | +54% | 9.9 → 10.1 |
| 15° | 0.703 | 1.007 | +43% | 5.9 → 7.3 |

Endplates block the tip leakage. The wake plane shows the tip vortex pushed down and outboard, below and outside the wing. Downforce rises by 40–55% with equal or better efficiency.

### 3.5 Slot gap and DRS (study 8, 2D two-element)
Main plane at 5°, main chord 0.47 m, flap chord 0.29 m.

| Case | CL down | CD | Flow |
|---|---|---|---|
| Flap 30°, gap 10 mm | 1.87 ± 0.83 | 0.257 | Flap separated (unsteady) |
| Flap 30°, gap 15 mm | 1.98 ± 0.80 | 0.256 | Flap separated (unsteady) |
| Flap 30°, gap 25 mm | **2.41** | 0.075 | Attached, steady |
| DRS open: flap 10°, gap 85 mm | 1.42 | 0.027 | Attached, steady |

- **Slot gap:** too narrow a slot starves the flap of fresh air and it separates. At 25 mm the slot jet keeps the flap attached, giving the most downforce at a third of the drag.
- **DRS open:** cuts drag by 64% at the cost of 41% of the downforce, which is why it's only allowed on straights.

### 3.6 Wing bending (study 7, ANSYS Mechanical APDL)
- **Model:** the CFD wall pressure is mapped onto the wing surface (5,760 SHELL181 elements). The skin is 3 mm quasi-isotropic CFRP (E 70 GPa, ν 0.3), clamped at the car centreline.
- **Check:** the mapped forces add up to the Fluent downforce within 0.2%.

| α | Downforce (half wing) | Tip deflection | Max von Mises | Safety factor vs 600 MPa |
|---|---|---|---|---|
| 5° | 413 N | 0.06 mm | 2.8 MPa | ≈ 210 |
| 15° | 1079 N | 0.17 mm | 6.0 MPa | ≈ 100 |
| 18° | 1301 N | 0.21 mm | 7.2 MPa | ≈ 84 |

- Deflection is proportional to load. The project's wing is deep (12% of a 0.72 m chord is 86 mm) and short, so it is very stiff.
- Real F1 elements are much thinner and are deliberately tested for flex.
- The skin thickness and material are assumptions, not design data.

### 3.7 Lap times with the CFD wing (study 2)
The project's own lap solver (`f1/src/f1wing/lap.py`) was run on its three tracks, 0–30°, with the wing polar swapped for the 3D CFD polar (PCHIP-interpolated). The yaw and ride-height factors were unchanged. All 186 laps converged. The formula runs reproduce the repo's published optima exactly, so the comparison is like-for-like.

| Track | Formula: best angle → lap | CFD: best angle → lap | Change |
|---|---|---|---|
| Balanced | 5.0° → 58.812 s | **7.0° → 58.356 s** | −0.46 s |
| High downforce | 18.0° → 64.528 s | **24.0° → 63.566 s** | −0.96 s |
| Low downforce | 18.0° → 68.150 s | **23.0° → 67.477 s** | −0.67 s |

- **Why the optimum moves:** with the formula, two tracks' optima sit exactly on the assumed 18° stall, so the stall assumption fixes the answer. With the CFD wing, stall comes later and drag is far lower, so the best angle rises to 23–24°.
- **The project's main conclusion survives:** there is no universal wing angle, and the best setting depends on the circuit.

## 4. Corrections for the project

1. **Slide 10 and `presentation/FINAL_PRESENTATION_GUIDE.md`** say the balanced-track optimum is "near 2.819°". The current results (`results/data/circuit_optima.csv`, `README.md`) give 4.997°, and the independent rerun here gives 5.00°. 2.819° is a leftover from an earlier run.
2. **Slide 1** says "not CFD". With this add-on, the wing polar has a CFD check.
3. **Suggested parameter updates:**
   - `wing_cd0` 0.055 → ≈ 0.012, or keep 0.055 but state that it stands for interference and installation drag on the car, not the isolated wing.
   - `stall_angle_deg` 18° is right for the 2D section. For the 3D wing, CFD puts stall at 25–28°.

## 5. Limitations

- Isolated wing in free air, with no car, no ground, no wheels and no rear-wing/beam-wing interaction. Real installed drag is higher than isolated drag, which partly explains the project's CD0.
- Steady RANS beyond stall gives averaged values. URANS was run only on the 2D section at 19° and 22°.
- SST k-ω with a fully turbulent boundary layer; no transition model. 2D drag runs 20–65% high against experiment.
- 3D: y+ up to ≈ 380, a half wing with a symmetry plane, and a single mesh (no 3D mesh study, because the Student licence and the laptop limit the cell count).
- Endplates are zero-thickness plates with stepped edges, built from mesh cells.
- Structure: linear static, isotropic CFRP, 3 mm assumed skin, open tip, no internal ribs or spar.
