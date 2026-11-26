# Fluent python journal: 2D unsteady (URANS, SST k-omega) stalled wing, 300 km/h.
# 400 steady iterations to start, then dt = 2e-4 s, 2nd-order time, 15 iterations per step.
# Forces every time step -> hist.out. Flow snapshots every 2 steps over the last 300 steps.
import traceback

V = 300.0 / 3.6
DT, STEPS, SNAP_FROM, SNAP_EVERY = 2e-4, 1300, 1000, 2
try:
    s = solver.settings
    s.file.read_case(file_name="w.msh")
    s.setup.models.viscous.model = "k-omega"
    s.setup.models.viscous.k_omega_model = "sst"
    inl = s.setup.boundary_conditions.velocity_inlet["inlet"].momentum
    inl.velocity_specification_method = "Components"
    try:
        inl.velocity_components = [V, 0]
    except Exception:
        inl.velocity_components[0].value = V
        inl.velocity_components[1].value = 0
    tb = s.setup.boundary_conditions.velocity_inlet["inlet"].turbulence
    tb.turbulent_intensity = 0.01
    tb.turbulent_viscosity_ratio = 5
    rd = s.solution.report_definitions
    rd.force["fy"] = {"zones": ["wing"], "force_vector": [0, 1]}
    rd.force["fx"] = {"zones": ["wing"], "force_vector": [1, 0]}
    s.solution.initialization.hybrid_initialize()
    s.solution.run_calculation.iterate(iter_count=400)
    s.setup.general.solver.time = "unsteady-2nd-order"
    rf = s.solution.monitor.report_files
    rf["hist"] = {"report_defs": ["fy", "fx", "flow-time"], "file_name": "hist.out", "print": False, "frequency_of": "time-step"}
    tc = s.solution.run_calculation.transient_controls
    tc.time_step_size = DT
    tc.max_iter_per_time_step = 15
    print("TRANSIENT_STATE", tc.get_state())
    s.solution.run_calculation.dual_time_iterate(time_step_count=SNAP_FROM, max_iter_per_step=15)
    n = SNAP_FROM
    while n < STEPS:
        s.solution.run_calculation.dual_time_iterate(time_step_count=SNAP_EVERY, max_iter_per_step=15)
        n += SNAP_EVERY
        s.file.write(file_type="data", file_name="snap_%04d.dat.h5" % n)
    s.file.write_case_data(file_name="final.cas.h5")
    print("CASE_DONE")
except Exception:
    traceback.print_exc()
    print("CASE_FAILED")
