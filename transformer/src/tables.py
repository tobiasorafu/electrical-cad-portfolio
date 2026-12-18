"""Every exported table. Each function returns (title, header, rows)."""
import csv, math
from collections import OrderedDict
from dataclasses import fields
from params import Params, WASH_T, TAG

SRC = {"S1": "Gebr. Waasner EI core lamination catalogue, EI 66 order no. 11.060, copy at hobbielektronika.hu/forum/getfile.php?id=388294",
       "S2": "Tata Steel / Cogent, Typical data for SURA M400-50A, Oct 2009: tatasteeleurope.com/sites/default/files/m400-50a.pdf",
       "S3": "Waelzholz electrical steel strip EN 10106 data sheet (waelzholz.com), M400-50A density 7.70 kg/dm3",
       "S4": "Farnell datasheet 1876784, grade 2 enamelled copper wire: farnell.com/datasheets/1876784.pdf (overall diameter, ohm/m)",
       "S5": "Farnell / Multicomp Pro datasheet 3170015: farnell.com/datasheets/3170015.pdf (copper density 8.89 g/cm3)"}


def master(p, g):
    rows = [[f.name, f"{getattr(p, f.name)}", f.metadata['unit'], f.metadata['desc'], f.metadata['kind'], f.metadata['affects']] for f in fields(Params)]
    D = [("stack", g.stack, "mm", "n_sheets * t_lam / ks", "core, bobbin, clamps, bolts"), ("steel_depth", g.steel_depth, "mm", "n_sheets * t_lam", "net area, core mass"),
         ("A_gross", g.A_gross, "mm2", "d * stack", "reference only"), ("A_net", g.A_net, "mm2", "d * steel_depth", "turns, flux"),
         ("H", g.H, "mm", "b + yoke", "core height"), ("hole_z", g.hole_z, "mm", "H - yoke", "clamps, bolts"),
         ("bx", g.bx, "mm", "d + 2*clr_x + 2*wall", "bobbin, coils"), ("by", g.by, "mm", "stack + 2*clr_y + 2*wall", "bobbin, coils"),
         ("L_fl", g.L_fl, "mm", "c - 2*clr_z - 2*flange", "barrier, wrap"), ("L_use", g.L_use, "mm", "L_fl - 2*margin", "turns per layer"),
         ("slot_x", g.slot_x, "mm", "win - clr_x - wall", "winding fit"), ("build_1", g.w1.build, "mm", "layers*od + (layers-1)*t_il", "primary pack"),
         ("build_2", g.w2.build, "mm", "layers*od + (layers-1)*t_il", "secondary pack"), ("t_bar", g.t_bar, "mm", "n_barrier * t_tape", "barrier"),
         ("t_wrap", g.t_wrap, "mm", "n_wrap * t_tape", "outer wrap"), ("free", g.free, "mm", "slot_x - build_1 - t_bar - build_2 - t_wrap", "acceptance"),
         ("grip", g.grip, "mm", "stack + 2*(t_sheet + t_clamp + iw_t + washer)", "bolts"), ("bolt_L", g.bolt_L, "mm", "next listed length >= grip + nut + 1 pitch", "bolts"),
         ("clamp_w", p.yoke - p.clamp_gap, "mm", "yoke - clamp_gap", "brackets, bars, sheets"), ("y_mount", 2 * (g.stack / 2 + p.t_sheet + p.foot_hole), "mm", "stack + 2*(t_sheet + foot_hole)", "footprint")]
    rows += [[n, f"{v:.4g}" if isinstance(v, float) else str(v), u, e, "calculated", a] for n, v, u, e, a in D]
    return "Master dimension table", ["Symbol", "Value", "Unit", "Description or derivation", "Type", "Affects"], rows


def schedule(p, g):
    a, b = g.w1, g.w2
    r = lambda n, u, f: [n, u, f(a), f(b)]
    rows = [["Winding position", "-", "inner, next to the barrel", "outer, over the barrier"], r("Turns", "-", lambda w: str(w.N)), r("Bare wire diameter", "mm", lambda w: f"{w.d:.2f}"),
            r("Maximum overall wire diameter, grade 2", "mm", lambda w: f"{w.od:.3f}"), r("Winding pitch", "mm", lambda w: f"{w.pitch:.4f}"),
            r("Usable winding length", "mm", lambda w: f"{g.L_use:.2f}"), r("Whole turns per layer", "-", lambda w: str(w.tpl)), r("Layers", "-", lambda w: str(w.layers)),
            r("Turns in the last layer", "-", lambda w: f"{w.last}" + (" (exact multiple, full layer)" if w.exact else " (part layer)")),
            r("Interlayer insulation", "-", lambda w: f"{w.layers-1} x {p.t_il:.2f} mm"), r("Radial build", "mm", lambda w: f"{w.build:.3f}"),
            r("Pack length", "mm", lambda w: f"{w.height:.2f}"), r("Mean turn length", "mm", lambda w: f"{w.mlt:.1f}"), r("Wire length on the bobbin", "m", lambda w: f"{w.len_wound:.2f}"),
            r("Lead allowance, two leads", "m", lambda w: f"{2*p.lead_allow/1000:.2f}"), r("Total wire length", "m", lambda w: f"{w.len_total:.2f}"),
            r("Copper area", "mm2", lambda w: f"{w.area:.4f}"), r("Copper volume", "mm3", lambda w: f"{w.vol_cu:.0f}"), r("Resistance at 20 degC", "ohm", lambda w: f"{w.R20:.3f}"),
            r(f"Resistance at {p.T_cu:.0f} degC", "ohm", lambda w: f"{w.Rhot:.3f}"), r("Copper mass", "g", lambda w: f"{w.m_cu*1000:.1f}"),
            ["RMS current at rated load", "A", f"{g.I1:.3f}", f"{g.I2:.3f}"], ["Current density", "A/mm2", f"{g.J1:.2f}", f"{g.J2:.2f}"], ["Copper loss, hot", "W", f"{g.P1:.2f}", f"{g.P2:.2f}"],
            ["Start and finish", "-", "P1 top, P2 " + ("bottom" if a.layers % 2 else "top"), "S1 top, S2 " + ("bottom" if b.layers % 2 else "top")]]
    return "Winding schedule", ["Item", "Unit", "Primary", "Secondary"], rows


def layers(p, g):
    rows = [[w.name, r.layer, r.turns, f"{r.delta:.3f}", f"{r.mlt:.2f}", f"{r.length:.3f}"] for w in (g.w1, g.w2) for r in w.rows]
    return "Layer table", ["Winding", "Layer", "Turns", "Centre offset from barrel (mm)", "Turn length (mm)", "Wire length (m)"], rows


def fit(p, g):
    rows, x = [], p.d / 2
    for n, v in g.chain:
        rows.append([n, f"{v:.3f}", f"{x:.3f}", f"{x+v:.3f}"]); x += v
    rows.append(["Window width, limb to limb", f"{p.win:.3f}", f"{p.d/2:.3f}", f"{p.d/2+p.win:.3f}"])
    rows += [["Tolerance case: " + n, f"-{v:.3f}", "", ""] for n, v in g.cons]
    rows += [["Free gap, tolerance case", f"{g.free_cons:.3f}", "", ""], ["Copper in one window (mm2)", f"{g.cu_window:.2f}", "", ""],
             ["Fill: copper / full core window area", f"{g.fill_core*100:.1f} %", "", ""], ["Fill: copper / bobbin winding space", f"{g.fill_wind*100:.1f} %", "", ""],
             ["Axial spare, primary / secondary, nominal", f"{g.ax1:.2f} / {g.ax2:.2f}", "", ""], ["Axial spare, primary / secondary, tolerance case", f"{g.ax1c:.2f} / {g.ax2c:.2f}", "", ""]]
    return "Window stack-up (both windows are identical; each holds every turn once)", ["Zone, from the limb outwards", "Thickness (mm)", "From X (mm)", "To X (mm)"], rows


def calc_sheet(p, g):
    a, b = g.w1, g.w2
    R = [
     ["Rated load real power", "P = S pf", f"{p.S2:.0f} x {p.pf}", f"{p.S2*p.pf:.1f} W", "calculated"],
     ["Secondary current", "I2 = S / V2", f"{p.S2:.0f} / {p.V2:.0f}", f"{g.I2:.3f} A", "calculated"],
     ["Physical stack depth", "stack = n t / ks", f"{p.n_sheets} x {p.t_lam} / {p.ks}", f"{g.stack:.3f} mm", "calculated"],
     ["Gross limb area", "Ag = d stack", f"{p.d:.0f} x {g.stack:.3f}", f"{g.A_gross:.1f} mm2", "calculated"],
     ["Net steel area (stacking factor already used once)", "Ae = d n t", f"{p.d:.0f} x {p.n_sheets} x {p.t_lam}", f"{g.A_net:.1f} mm2", "calculated"],
     ["Design volts per turn", "e = sqrt(2) pi f B Ae", f"4.443 x {p.f:.0f} x {p.B_target} x {g.A_net*1e-6:.3e}", f"{g.vpt_target:.4f} V", "calculated"],
     ["Minimum primary turns", "N1 >= V1 / e", f"{p.V1:.0f} / {g.vpt_target:.4f}", f"{g.N1_min:.1f}", "calculated"],
     ["Primary turns, whole layers", f"N1 = ceil(N1min / {a.tpl}) x {a.tpl}" if p.whole_layers else "N1 = ceil(N1min)", f"{a.layers} layers", f"{a.N}", "target"],
     ["Final volts per turn", "e = V1 / N1", f"{p.V1:.0f} / {a.N}", f"{g.vpt:.5f} V", "calculated"],
     ["Final peak flux density", "B = V1 / (sqrt(2) pi f N1 Ae)", f"{p.V1:.0f} / (4.443 x {p.f:.0f} x {a.N} x {g.A_net*1e-6:.3e})", f"{g.B_nom:.3f} T", "calculated"],
     ["Peak flux, high voltage and low frequency", "B x kV x f / fmin", f"{g.B_nom:.3f} x {p.V1_max_factor} x {p.f:.0f} / {p.f_min}", f"{g.B_max:.3f} T", "calculated"],
     ["Return limb and yoke flux density", "B (Ae/2) / (yoke n t)", f"{g.B_nom:.3f} x {g.A_net/2:.0f} / {g.A_limb:.0f}", f"{g.B_limb:.3f} T", "calculated"],
     ["Ideal secondary turns", "N2 = N1 V2 / V1", f"{a.N} x {p.V2:.0f} / {p.V1:.0f}", f"{g.N2_ideal:.1f}", "calculated"],
     ["Secondary turns", "integer with loaded V2 nearest target", f"{g.N2_ideal:.1f} + {g.N2_extra:.1f} for voltage drop", f"{b.N}", "target"],
     ["No-load secondary voltage (ideal ratio)", "V20 = V1 N2 / N1", f"{p.V1:.0f} x {b.N} / {a.N}", f"{g.V2_nl:.2f} V", "calculated"],
     ["Core mass", "m = outline n t rho", f"{g.outline:.1f} mm2 x {g.steel_depth:.1f} mm x 7700", f"{g.m_core*1000:.1f} g", "calculated"],
     ["Core loss", "Pc = p(B) m k_build", f"{g.p_spec:.3f} W/kg x {g.m_core:.4f} x {p.k_build}", f"{g.P_core:.2f} W", "estimated"],
     ["Excitation, steel", "S = q(B) m", f"{g.q_spec:.2f} VA/kg x {g.m_core:.4f}", f"{g.S_steel:.2f} VA", "estimated"],
     ["Excitation, joints", "Ig = B g / (mu0 N1 sqrt 2)", f"{g.B_nom:.3f} x {p.g_joint} mm / (mu0 x {a.N} x 1.414)", f"{g.I_gap*1000:.0f} mA", "estimated"],
     ["No-load current", "I0 = sqrt(Ic^2 + Im^2)", "from the phasor circuit", f"{g.I0*1000:.0f} mA", "estimated"],
     ["Hot resistance factor", "1 + alpha (T - 20)", f"1 + {p.alpha_cu} x {p.T_cu-20:.0f}", f"{1+p.alpha_cu*(p.T_cu-20):.4f}", "calculated"],
     ["Leakage inductance, primary side", "L = mu0 N1^2 MLT/h ((b1+b2)/3 + tb)", f"{a.N}^2, h {a.height:.1f}, b {a.build:.2f} + {b.build:.2f}, tb {g.t_bar:.2f} mm", f"{g.L_leak*1000:.2f} mH ({g.X_leak:.2f} ohm)", "estimated"],
     ["First-order input current", "I1 = (P + Pc) / V1", f"({p.S2*p.pf:.0f} + {g.P_core:.2f}) / {p.V1:.0f}", f"{g.I1_first:.3f} A", "first-order only"],
     ["Input current, phasor circuit", "V1 = E1 + I1 (R1 + jX/2)", "load, core-loss and magnetising currents added as phasors", f"{g.I1:.3f} A", "estimated"],
     ["Loaded secondary voltage", "V2 = E2 - I2 (R2 + jX2)", f"at {g.I2:.3f} A, pf {p.pf} lagging", f"{g.V2_load:.2f} V ({g.err_V2:+.2f} %)", "estimated"],
     ["Voltage regulation", "(V20 - V2) / V2", f"({g.V2_nl:.2f} - {g.V2_load:.2f}) / {g.V2_load:.2f}", f"{g.reg:.1f} %", "estimated"],
     ["Primary copper loss", "I1^2 R1", f"{g.I1:.3f}^2 x {a.Rhot:.3f}", f"{g.P1:.2f} W", "estimated"],
     ["Secondary copper loss", "I2^2 R2", f"{g.I2:.3f}^2 x {b.Rhot:.4f}", f"{g.P2:.2f} W", "estimated"],
     ["Input power and apparent power", "Re and abs of V1 I1*", "phasor circuit", f"{g.P_in:.1f} W, {g.S_in:.1f} VA", "estimated"],
     ["Efficiency, conditional on the loss estimates", "Pout / Pin", f"{g.P_out:.2f} / {g.P_in:.2f}", f"{g.eff:.1f} %", "estimated"],
     ["Surface temperature rise, rough", "dT = Ptot / (h A)", f"{g.P_tot:.2f} W, h 8 to 14 W/m2K, {g.A_surf*1e4:.0f} cm2", f"{g.dT_lo:.0f} to {g.dT_hi:.0f} K", "estimated"]]
    return "Calculation sheet", ["Quantity", "Equation", "Substitution", "Result", "Type"], R


def sweep(rows):
    return "Wire selection: every pair on the same core", ["d1", "d2", "N1", "N2", "Layers", "B (T)", "J1 / J2 (A/mm2)", "Total loss (W)", "Regulation (%)", "Gap nominal (mm)", "Gap tolerance (mm)", "Fits"], \
        [[r.d1, r.d2, r.N1, r.N2, f"{r.l1} + {r.l2}", f"{r.B:.2f}", f"{r.J1:.1f} / {r.J2:.1f}", f"{r.Ptot:.2f}", f"{r.reg:.1f}", f"{r.free:.2f}", f"{r.cons:.2f}", "yes" if r.ok else "NO"] for r in rows]


def sensitivity(p, g):
    """Same wound transformer (turns fixed), one assumption changed at a time."""
    from copy import copy
    import calc
    rows = []
    for name, kw in (("As designed", {}), ("Copper at 20 degC (cold start)", dict(T_cu=20.0)), ("Copper at 110 degC (poor cooling)", dict(T_cu=110.0)), ("Joint gap 0.02 mm (tight stacking)", dict(g_joint=0.02)),
                     ("Joint gap 0.12 mm (poor stacking)", dict(g_joint=0.12)), ("Core-loss building factor 1.0", dict(k_build=1.0)), ("Core-loss building factor 2.0", dict(k_build=2.0)), ("Load power factor 1.0", dict(pf=1.0))):
        q = copy(p)
        for k, v in kw.items(): setattr(q, k, v)
        h = calc.design(q, N2_force=g.w2.N, strict=False)
        rows.append([name, f"{h.V2_load:.2f}", f"{h.P_tot:.2f}", f"{h.I0*1000:.0f}", f"{h.eff:.1f}"])
    return "Sensitivity at rated secondary current, turns fixed", ["Assumption changed", "Loaded V2 (V)", "Total loss (W)", "No-load current (mA)", "Efficiency (%)"], rows


def untested(p, g):
    u = "untested"
    rows = [["Winding and hot-spot temperature", f"{p.T_cu:.0f} degC mean copper assumed at {p.T_amb:.0f} degC ambient", "Resistance-rise run at rated load to steady state, with a thermocouple on the wrap", u, "insulation class margin"],
            ["Secondary voltage at rated load", f"{g.V2_load:.2f} V predicted", f"Load to {g.I2:.2f} A at pf {p.pf} from a controlled low-voltage supply, cold and hot", u, "regulation, turns"],
            ["No-load current and core loss", f"{g.I0*1000:.0f} mA, {g.P_core:.2f} W predicted", f"Open-circuit test at {p.V1:.0f} V and {p.V1*p.V1_max_factor:.1f} V", u, "joint gap, building factor"],
            ["Leakage reactance", f"{g.X_leak:.2f} ohm referred to the primary, estimated", "Short-circuit test at reduced voltage", u, "regulation"],
            ["Insulation between windings and to core", f"{g.t_bar:.2f} mm barrier modelled, no rating claimed", "Insulation resistance and withstand tests chosen by the responsible engineer", u, "barrier, sleeves, margins"],
            ["Polarity marks", "P1 and S1 alike if wound in the same sense", "Low-voltage additive / subtractive check", u, "dots"],
            ["Real coil width", f"{g.bx+2*g.build:.2f} mm nominal, {p.d+2*p.win-2*p.min_free_cons:.1f} mm maximum", "Wind one sample and gauge it before fitting steel", u, "8 % bulge assumption"],
            ["Bobbin strength, tag retention, clamp torque", "no structural analysis run", "Pull test on tags, torque test on one clamp joint", u, "shelf, ribs, 0.5 N m"],
            ["Import into SolidWorks", "STEP reopened with OpenCascade only", "Open TX-000_assembly.step, run interference detection, apply mates.csv", u, "native files"]]
    return "Proposed tests and checks, none of them executed", ["Item", "Current basis", "Proposed test", "Status", "What it would settle"], rows


def bom(p, g, comps, lam_mass):
    agg = OrderedDict()
    for c in comps:
        if c.name == "CORE_STACK": continue
        e = agg.setdefault(c.pn, [c.desc, 0, c.mat, c.make, 0.0]); e[1] += 1; e[4] += c.mass
    rows = [["TX-101", "E lamination, EI 66, 0.50 mm", p.n_sheets, "M400-50A electrical steel", "buy", f"{lam_mass[0]*p.n_sheets*1000:.1f}"],
            ["TX-102", "I lamination, EI 66, 0.50 mm", p.n_sheets, "M400-50A electrical steel", "buy", f"{lam_mass[1]*p.n_sheets*1000:.1f}"]]
    rows += [[k, v[0], v[1], v[2], v[3], f"{v[4]*1000:.2f}"] for k, v in sorted(agg.items())]
    rows.append(["TX-601", "Mounting screw, M4, with 9 mm washer", 4, "Steel, zinc plated", "buy", "not modelled"])
    return "Bill of materials", ["Part no.", "Description", "Qty", "Material", "Make / buy", "Total mass (g)"], rows


def mates(p, g):
    s2, o = g.stack / 2, p.t_sheet
    z = g.Lb / 2
    rows = [
     ["CORE_STACK", "assembly", "Fixed at origin", "core mid-planes", "Front, Top, Right planes", "0"],
     ["BOBBIN", "CORE_STACK", "Symmetric (width)", "bore side faces X", f"centre limb faces X = +/-{p.d/2:.1f}", f"{p.clr_x} per side"],
     ["BOBBIN", "CORE_STACK", "Symmetric (width)", "bore faces Y", f"stack faces Y = +/-{s2:.3f}", f"{p.clr_y} per side"],
     ["BOBBIN", "CORE_STACK", "Symmetric (width)", f"flange outer faces Z = +/-{z:.2f}", f"window ends Z = +/-{p.c/2:.1f}", f"{p.clr_z} per end"],
     ["WINDING_PRIMARY", "BOBBIN", "3 x coincident mid-planes", "pack mid-planes", "barrel mid-planes", "0; inner face on the barrel"],
     ["BARRIER, MARGIN_PRI_*", "BOBBIN", "3 x coincident mid-planes", "ring mid-planes", "barrel mid-planes", f"margins on flange inner faces Z = +/-{g.L_fl/2:.2f}"],
     ["WINDING_SECONDARY", "BARRIER", "3 x coincident mid-planes", "pack mid-planes", "barrier mid-planes", "0; inner face on the barrier"],
     ["OUTER_WRAP, MARGIN_SEC_*, LEVELLING_*", "BOBBIN", "3 x coincident mid-planes", "ring mid-planes", "barrel mid-planes", "0"],
     ["LEAD_*, SLEEVE_*", "winding pack", "Lock", "lead start face", "pack end face at the layer centre", "0"],
     ["TERMINAL_*", "BOBBIN", "Coincident + 2 x symmetric", "tag shoulder underside", f"shelf top Z = {z:.2f}", f"X = +/-{p.x_term}, Y = +/-{g.by/2+g.fl_over+p.shelf*0.55:.2f}"],
     ["SOLDER_*", "TERMINAL_*", "Concentric + coincident", "joint outside diameter", "tag eye", "0"],
     ["SHEET_*", "CORE_STACK", "Coincident + 2 x concentric", "inner face, 2 holes", f"stack face Y = +/-{s2:.3f}, core holes", "0"],
     ["BRACKET_*, CLAMP_BAR_*", "SHEET_*", "Coincident + 2 x concentric", "clamping face, 2 holes", f"outer face Y = +/-{s2+o:.3f}, holes", "0"],
     ["BOLT_SLEEVE_n", "CORE_STACK", "Concentric + symmetric", "axis, end faces", f"hole axes X = +/-{p.hole_x/2}, Z = +/-{g.hole_z/2:.1f}", "centred on Y = 0"],
     ["INS_WASHER_F/B n", "BRACKET / CLAMP_BAR", "Coincident + concentric", "inner face, bore", f"outer face Y = +/-{s2+o+p.t_clamp:.3f}", "0"],
     ["WASHER_F/B n", "INS_WASHER", "Coincident + concentric", "inner face, bore", "outer face", "0"],
     ["BOLT_n", "WASHER_F n", "Coincident + concentric, lock rotation", "under-head face, axis", "outer face", "0"],
     ["NUT_n", "WASHER_B n", "Coincident + concentric, lock rotation", "bearing face, axis", "outer face", "0"]]
    return "SolidWorks mate table", ["Part", "Mates to", "Mate type", "Face or axis on part", "Face or axis on target", "Offset (mm)"], rows


def critical_tol(p, g):
    rows = [["Bobbin bore width", f"{p.d+2*p.clr_x:.2f}", "+0.10 / -0.05", f"centre limb {p.d:.1f} +/-0.05"], ["Bobbin bore depth", f"{g.stack+2*p.clr_y:.2f}", "+0.15 / 0", f"stack {g.stack:.2f}, {g.stack_max:.2f} at the loosest stacking"],
            ["Bobbin overall length", f"{g.Lb:.2f}", "0 / -0.15", f"window {p.c:.1f} +/-0.10"], ["Flange overall width", f"{g.bx+2*g.fl_over:.2f}", "0 / -0.15", f"between outer limbs {p.d+2*p.win:.1f} +/-0.10"],
            ["Barrel wall", f"{p.wall:.2f}", "+/-0.10", "winding fit"], ["Distance between flanges", f"{g.L_fl:.2f}", "+0.10 / -0.10", "winding length"],
            ["Clamp hole spacing", f"{p.hole_x:.1f}", "+/-0.15", "lamination holes"], ["Mounting slot centres, depth", f"{2*(g.stack/2+p.t_sheet+p.foot_hole):.2f}", f"slot allows +/-{(p.mount_l-p.mount_d)/2:.2f} each side", "customer panel"],
            ["Finished coil over wrap, width", f"{g.bx+2*g.build:.2f}", f"max {p.d+2*p.win-2*p.min_free_cons:.1f}", "gauge before fitting sheets"]]
    return "Critical interface tolerances (proposed)", ["Feature", "Nominal (mm)", "Tolerance (mm)", "Fits"], rows


def sources():
    return "Sources used", ["Ref", "Source"], [[k, v] for k, v in SRC.items()]


def write_csv(path, t):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(t[1]); w.writerows(t[2])


def write_xlsx(path, tabs):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook(); wb.remove(wb.active)
    for name, (title, head, rows) in tabs:
        ws = wb.create_sheet(name)
        ws["A1"] = title; ws["A1"].font = Font(bold=True, size=13)
        for j, h in enumerate(head, 1):
            c = ws.cell(3, j, h); c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="2F3E4E"); c.alignment = Alignment(wrap_text=True, vertical="center")
        for i, r in enumerate(rows, 4):
            for j, v in enumerate(r, 1):
                if isinstance(v, str):
                    try: v = float(v) if v.strip() and v.strip()[0] in "-0123456789." else v
                    except ValueError: pass
                c = ws.cell(i, j, v); c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
                if isinstance(v, str) and (v.startswith("FAILED") or v == "NO"): c.fill = PatternFill("solid", fgColor="F4C7C3")
        for j, h in enumerate(head, 1):
            ws.column_dimensions[get_column_letter(j)].width = min(62, max([len(str(h))] + [len(str(r[j - 1])) for r in rows]) + 3)
        ws.freeze_panes = "A4"
    wb.save(path)


def sw_equations(path, p, g):
    """SolidWorks equation file: link it with Tools > Equations > Import. Driving values first, then derived formulas."""
    skip = {"whole_layers"}
    L = []
    for f in fields(Params):
        if f.name in skip: continue
        u = f.metadata['unit']
        L.append(f'"{f.name}"= {getattr(p, f.name)}' + ("mm" if u == "mm" else ""))
    L += ['"stack"= "n_sheets" * "t_lam" / "ks"', '"H_core"= "b" + "yoke"', '"hole_z"= "H_core" - "yoke"', '"bx"= "d" + 2 * "clr_x" + 2 * "wall"', '"by"= "stack" + 2 * "clr_y" + 2 * "wall"',
          '"L_fl"= "c" - 2 * "clr_z" - 2 * "flange"', '"L_use"= "L_fl" - 2 * "margin"', '"slot_x"= "win" - "clr_x" - "wall"', '"fl_over"= "slot_x" - "clr_f"', f'"od1"= {g.w1.od}mm', f'"od2"= {g.w2.od}mm',
          f'"layers1"= {g.w1.layers}', f'"layers2"= {g.w2.layers}', '"build1"= "layers1" * "od1" + ( "layers1" - 1 ) * "t_il"', '"build2"= "layers2" * "od2" + ( "layers2" - 1 ) * "t_il"',
          '"t_bar"= "n_barrier" * "t_tape"', '"t_wrap"= "n_wrap" * "t_tape"', '"free_gap"= "slot_x" - "build1" - "t_bar" - "build2" - "t_wrap"', '"clamp_w"= "yoke" - "clamp_gap"']
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")
