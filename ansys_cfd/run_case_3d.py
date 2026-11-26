# Fluent python journal (3D half wing, double precision). Runs in a folder containing w.msh.
# Steady incompressible RANS, SST k-omega, 300 km/h, default air (1.225 kg/m3).
import traceback

V = 300.0 / 3.6
try:
    s = solver.settings
    s.file.read_case(file_name="w.msh")
    s.mesh.check()
    s.setup.models.viscous.model = "k-omega"
    s.setup.models.viscous.k_omega_model = "sst"
    inl = s.setup.boundary_conditions.velocity_inlet["inlet"].momentum
    inl.velocity_specification_method = "Components"
    print("INLET_STATE", inl.get_state())
    try:
        inl.velocity_components = [V, 0, 0]
    except Exception:
        inl.velocity_components[0].value = V
        inl.velocity_components[1].value = 0
        inl.velocity_components[2].value = 0
    print("INLET_STATE2", inl.get_state())
    tb = s.setup.boundary_conditions.velocity_inlet["inlet"].turbulence
    tb.turbulent_intensity = 0.01
    tb.turbulent_viscosity_ratio = 5
    ref = s.setup.reference_values
    ref.velocity = V
    ref.area = 0.36
    ref.length = 0.72
    ref.density = 1.225
    try:
        walls = list(s.setup.boundary_conditions.wall.get_object_names())
    except Exception:
        walls = ["wing"] + (["endplate", "endplate-shadow"] if "endplate" in str(s.setup.boundary_conditions.get_state()) else [])
    print("WALLS", walls)
    rd = s.solution.report_definitions
    rd.force["fy"] = {"zones": walls, "force_vector": [0, 1, 0]}
    rd.force["fx"] = {"zones": walls, "force_vector": [1, 0, 0]}
    print("REPORTS", rd.force.get_state())
    rf = s.solution.monitor.report_files
    rf["hist"] = {"report_defs": ["fy", "fx"], "file_name": "hist.out", "print": True}
    for eq in s.solution.monitor.residual.equations.keys():
        s.solution.monitor.residual.equations[eq].absolute_criteria = 1e-6
    s.solution.initialization.hybrid_initialize()
    s.solution.run_calculation.iterate(iter_count=1500)
    try:
        rd.surface["yp"] = {"report_type": "surface-facetmax", "field": "y-plus", "surface_names": ["wing"]}
        v = rd.compute(report_defs=["yp"])
        print("YPLUS_MAX", v[0]["yp"][0])
    except Exception as e:
        print("YPLUS_ERR", e)
    s.file.write_case_data(file_name="final.cas.h5")
    print("CASE_DONE")
except Exception:
    traceback.print_exc()
    print("CASE_FAILED")
solver.exit() if hasattr(solver, "exit") else None
