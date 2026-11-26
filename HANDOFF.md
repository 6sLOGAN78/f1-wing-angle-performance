# HANDOFF: ANSYS CFD and structural add-on

This document covers what was added to the project on 25–26 Nov 2026, where every file is, and how to use or re-run it. Everything new lives in [`ansys_cfd/`](ansys_cfd/). The original Python/MATLAB project is unchanged.

**Read first:** [`ansys_cfd/analysis.md`](ansys_cfd/analysis.md), the full write-up of all results, validation, corrections and limitations.

---

## 1. Headline results

- **The project's wing lift model is confirmed by CFD.**
  - 2D lift slope: 6.04 /rad (CFD) vs 6.1 (config).
  - Zero-lift angle: −2.0° in both.
  - 3D slope: 2.30 vs 2.18 /rad.
- **The project's wing drag is about 3–5× too high for an isolated wing.**
  - CD0: 0.055 in the config vs ≈ 0.012 from CFD.
- **Stall:** 18° is right for the 2D section. The 3D wing stalls at 25–30° because tip vortices lower the angle each section actually sees.
- **Lap times with the CFD wing (study 2):** best angles move up and laps get faster.

  | Track | Formula | CFD wing |
  |---|---|---|
  | Balanced | 5° → 58.812 s | 7° → 58.356 s |
  | High downforce | 18° → 64.528 s | 24° → 63.566 s |
  | Low downforce | 18° → 68.150 s | 23° → 67.477 s |

- **Validation:** NACA 0012 lift is within 2% of wind-tunnel data (Ladson, NASA TM-4074) at 0, 5, 10 and 15°.
- **Endplates:** +43–54% downforce.
- **DRS:** opening it cuts drag by 64% and downforce by 41%.
- **Slot gap:** 10–15 mm lets the flap separate; 25 mm keeps it attached.
- **Wing bending (MAPDL):** 0.21 mm tip deflection at 18°, safety factor ≈ 84 (3 mm CFRP skin assumed).

**Corrections to the existing deck** (`results/final_presentation/F1_Wing_Angle_Final_Presentation.pptx`):
- **Slide 10** says the balanced optimum is "near 2.819°". The current data (`results/data/circuit_optima.csv`, README) gives **4.997°**, and the rerun here gives 5.00°. Fix the slide, `presentation/FINAL_PRESENTATION_GUIDE.md` and `presentation/final_slide_content.json`.
- **Slide 1** says "not CFD". There is now a CFD check.

---

## 2. Every artifact

### Videos and images: [`ansys_cfd/media/`](ansys_cfd/media/)
| File | What it shows | How to use |
|---|---|---|
| `wing_2d_angle_sweep.mp4` | 2D section, 0→30°, 18 s, 1080p. Speed field with streamlines, pressure field, and the CL/CD curve with the current angle marked. Frames between simulated angles are blended and labelled; stalled angles show "stalled, unsteady" with error bars. | Play in the presentation (Insert → Video in PowerPoint), or open in any player. |
| `wing_3d_flow.mp4` | 3D wing, 23 s, 1080p. All 9 angles (0–30°), then 5° and 15° with endplates. Left: underside of the full wing coloured by surface pressure (blue = suction). Top right: wake plane 0.5 chord behind the wing, showing the tip vortices. Bottom right: 3D CL/CD curves. | Same. Best slide: "what the tip vortex does / why endplates work". |
| `preview_5deg.png` | One frame of the 2D video at 5°. | Still image for slides or posters. |
| `preview_3d_15deg.png` | One frame of the 3D video at 15° with endplates. | Same. |

### Results tables: CSV files in [`ansys_cfd/`](ansys_cfd/)
| File | Study | Columns (main ones) |
|---|---|---|
| `results_2d.csv` | 2D mesh check (`m_*`) and angle sweep (`a_*`, 0–30°) | `cl_down`, `cl_spread` (max−min over the averaging window; > 0.05 means unsteady/separated), `cd`, `yplus_max` |
| `results_3d.csv` | 3D wing polar (`w3d_<angle>`), endplates (`w3d_ep_<angle>`) | `cl_down`, `cd`, `yplus_max` |
| `results_validation.csv` | NACA 0012 validation, Re 6×10⁶ (15° row from the fine mesh) | `cl`, `cd` |
| `validation_15deg_mesh.csv` | Medium vs fine mesh at 15° (medium separates, fine is attached) | — |
| `naca0012_reference.csv` | Wind-tunnel and NASA CFL3D/FUN3D reference values used for validation (secondary source, noted in file) | — |
| `results_speed.csv` | Speed sweep 150–350 km/h at 5° and 15° | `cl_down`, `cd` |
| `results_transient.csv` | Unsteady (URANS) stall at 19° and 22° | mean/min/max of CL and CD |
| `results_drs.csv` | Two-element wing: slot gaps 10/15/25 mm, DRS open | `cl_down`, `cd` |
| `results_struct.csv` | MAPDL wing bending at 5/15/18° | downforce, tip deflection, max von Mises, safety factor |
| `results_lap.csv` | Every lap (3 tracks × 31 angles × 2 wing models = 186 laps) | `lap_time_s`, speeds, wing CL/CD used |
| `results_lap_optima.csv` | Best angle per track for each wing model | — |
| `queue_log.txt` | Time-stamped log of the automated runs | — |

All coefficients use the wing planform area (0.72 m², or 0.36 m² for the 3D half wing) at 300 km/h, ρ = 1.225 kg/m³. `cl_down` is positive for downforce.

### Scripts
| File | Runs with | Does |
|---|---|---|
| `make_mesh.py` | Python + numpy | 2D structured O-grid around a NACA 4-digit section, written as a Fluent `.msh`. `python make_mesh.py ANGLE OUT.msh [N_AROUND] [N_RADIAL]`. Env vars: `MESH_NACA` (default 2412), `MESH_CHORD` (0.72), `MESH_UPRIGHT=1` for a normal (not inverted) aerofoil. |
| `make_mesh_3d.py` | Python + numpy | 3D half-wing mesh (702k cells). `MESH_ENDPLATE=1` adds an endplate. |
| `make_mesh_drs.py` | Python + gmsh | Two-element (main + flap) hybrid mesh. `python make_mesh_drs.py ALPHA FLAP_DEG GAP_MM OUT.msh`. |
| `run_case.py`, `run_case_3d.py` | Fluent (journal) | Steady SST k-ω setup, force reports, y+; writes `final.cas.h5/.dat.h5`. |
| `run_transient.py` | Fluent (journal) | Steady start, then 2nd-order unsteady (URANS). |
| `run_sweep.ps1` | PowerShell | Full 2D sweep → `results_2d.csv`. |
| `run_3d.ps1` | PowerShell | 3D cases: `-Angles "5,15" -NoWait5 [-Endplate -Tag ep_]` → `results_3d.csv`. |
| `run_queue.ps1`, `run_queue2.ps1` | PowerShell | The automated queues (validation, speed, URANS, 3D polar; then DRS, endplates). |
| `retry_15.ps1` | PowerShell | 15° cases with an angle ramp (10 → 12.5 → 15°); `-Fine` runs NACA 0012 at 15° on the fine mesh. |
| `extract_fields.py`, `extract_3d.py` | ANSYS's bundled Python (has h5py) | Read Fluent `.h5` results into `.npz` for the renderers. |
| `render_2d.py`, `render_3d.py` | Python + matplotlib + ffmpeg | Make the videos; `--frame` makes a single PNG. |
| `struct_wing.py` + `run_struct.ps1` | ANSYS Python + MAPDL | Maps CFD wall pressure onto a SHELL181 model, solves in MAPDL → `results_struct.csv`. |
| `lap_cfd.py` | Python (numpy, scipy, pandas) | Runs this repo's lap solver with the formula wing and with the CFD wing → `results_lap*.csv`. |
| `keep_awake.ps1` | PowerShell | Stops Windows sleeping during long runs. |

---

## 3. How to use it

### Just use the results
No ANSYS is needed. Open the CSVs in Excel/pandas, play the MP4s, and read `analysis.md`.

### Re-run the lap-time comparison (about 15 min, no ANSYS)
```powershell
pip install numpy scipy pandas
python ansys_cfd/lap_cfd.py
```
It reads `ansys_cfd/results_3d.csv` and this repo's `config/` and `tracks/`, then rewrites `results_lap.csv` and `results_lap_optima.csv`.

### Re-run the CFD (needs ANSYS Student 2026 R1 on Windows)
Prerequisites:
- ANSYS installed at `C:\Program Files\ANSYS Inc\ANSYS Student\v261\`. Edit `$fluent` in the `.ps1` files if yours is elsewhere.
- A Python environment with numpy, scipy, matplotlib, gmsh and pandas, passed to the scripts as `-Py`.
- ffmpeg on PATH (videos only).

Run from the repo root; `-Work` is any scratch folder for the large case files (≈ 200 MB per 3D case):
```powershell
powershell -ExecutionPolicy Bypass -File ansys_cfd\run_sweep.ps1 -Work D:\cfdwork -Py C:\path\to\python.exe
```
```powershell
powershell -ExecutionPolicy Bypass -File ansys_cfd\run_3d.ps1 -Work D:\cfdwork -Py C:\path\to\python.exe -Angles "5,15" -NoWait5
```
**Warning:** the runners rewrite their CSV (header included). Copy the results somewhere first if you want to keep them.

Typical run times on the laptop used (4 cores):
- 2D case: ≈ 5 min.
- 3D case: ≈ 35–40 min (600 iterations).
- URANS case: ≈ 12 min.
- MAPDL: ≈ 25 s.

### Re-make the videos
```powershell
$py = 'C:\Program Files\ANSYS Inc\ANSYS Student\v261\commonfiles\CPython\3_10\winx64\Release'
$env:PYTHONPATH = "$py\Ansys\PyFluentCore"
& "$py\python\python.exe" ansys_cfd\extract_3d.py D:\cfdwork\d3_15 D:\fields3d\d3_15.npz
```
Run that for each 3D case folder (`d3` is 5°, `d3_<angle>`, `d3_ep_<angle>`). Then:
```powershell
python ansys_cfd\render_3d.py D:\fields3d ansys_cfd\media\wing_3d_flow.mp4
```
The 2D video works the same way with `extract_fields.py` (output `a_<angle>.npz`) and `render_2d.py FIELDS_DIR ansys_cfd\results_2d.csv OUT.mp4`.

---

## 4. Laptop and ANSYS problems found (save yourself the time)

- **Windows throttles hidden Fluent about 8× (EcoQoS).** The runners switch it off on Fluent's processes each loop (`SetProcessInformation`, ProcessPowerThrottling). Without it, a 2D case takes 40 min instead of 5.
- **Only one Fluent session at a time** with the Student licence. A second one dies with "Abnormal Exit".
- **Fluent `-i script.py` reads the file line by line.** Use a one-line journal: `exec(open("run_case.py").read())`.
- **Dual-boot clock:** Linux set the hardware clock to UTC, so Windows ran 5.5 h behind. That broke pip's SSL and cut a run short. The runners now time cases with stopwatches, not the clock.
- **Windows Update restarted the PC mid-run once.** Pause updates before long queues.
- **Mesh writer face orientation:** an inside-out mesh shows up in Fluent as "non-positive volume" for every cell. The DRS writer had this bug (fixed).
- **Starting at high angle:** Fluent's hybrid initialisation can start fully separated near stall. Ramp the angle up (`retry_15.ps1`) and use the fine mesh.

---

## 5. Limitations (details in analysis.md §5)
- Isolated wing: no car, ground, wheels or interaction.
- Steady RANS beyond stall gives averaged values.
- 3D y+ up to ≈ 380; one 3D mesh only.
- Fully turbulent: 2D drag runs 20–65% above experiment.
- Endplates are zero-thickness plates.
- The structure model is linear, isotropic, with an assumed 3 mm skin.

## 6. Not done yet
- **Slides:** the CFD section of the presentation (due 28 Nov) has not been built. Suggested content: method, mesh and validation, 2D/3D polars against the formula, endplates, DRS, bending, lap times, the corrections above, and the two videos.
