"""Single named parameter set. Every calculation, part, placement, drawing and table reads from here.

CAD lengths in mm, electrical quantities in SI. Change a default here, or use
    python generate.py --set n_sheets=54 --set d2=0.71
"""
from dataclasses import dataclass, field, fields

# kind: target = selected by the designer, catalogue = from a cited source, assumed = engineering assumption
def P(default, unit, desc, kind, affects):
    return field(default=default, metadata=dict(unit=unit, desc=desc, kind=kind, affects=affects))

@dataclass
class Params:
    # --- rating -------------------------------------------------------------
    V1: float = P(48.0, "V", "Primary RMS voltage, nominal", "target", "turns, currents")
    V2: float = P(12.0, "V", "Secondary RMS voltage at rated load", "target", "turns, currents")
    S2: float = P(20.0, "VA", "Rated secondary apparent power", "target", "currents, losses")
    pf: float = P(0.90, "-", "Load power factor, lagging", "target", "real power, regulation")
    f: float = P(50.0, "Hz", "Nominal frequency", "target", "turns, core loss")
    V1_max_factor: float = P(1.10, "-", "Highest primary voltage / nominal", "target", "peak flux check")
    f_min: float = P(47.5, "Hz", "Lowest frequency", "target", "peak flux check")
    T_amb: float = P(40.0, "degC", "Ambient temperature", "target", "thermal estimate")
    T_cu: float = P(75.0, "degC", "Assumed mean copper temperature at full load", "assumed", "hot resistance")
    # --- magnetic -----------------------------------------------------------
    B_target: float = P(1.20, "T", "Design peak flux density before turn rounding", "target", "primary turns")
    B_limit: float = P(1.40, "T", "Peak flux limit at V1 max and f min together", "target", "validation")
    rho_fe: float = P(7700.0, "kg/m3", "M400-50A density", "catalogue", "core mass")
    ks: float = P(0.95, "-", "Stacking factor = steel thickness / physical pitch", "assumed", "stack depth")
    ks_min: float = P(0.93, "-", "Loosest stacking factor used for the tolerance case", "assumed", "bobbin bore check")
    k_build: float = P(1.30, "-", "Core-loss building factor for punching and joints", "assumed", "core loss")
    g_joint: float = P(0.04, "mm", "Equivalent total air gap of the interleaved joints", "assumed", "excitation current")
    # --- lamination (EI 66) -------------------------------------------------
    a: float = P(66.0, "mm", "Lamination width", "catalogue", "E, I, clamps")
    b: float = P(44.0, "mm", "E height including yoke", "catalogue", "E")
    c: float = P(33.0, "mm", "Window length along the winding axis", "catalogue", "E, bobbin, coils")
    d: float = P(22.0, "mm", "Centre limb width", "catalogue", "E, bobbin, coils")
    win: float = P(11.0, "mm", "Window width", "catalogue", "E, winding fit")
    yoke: float = P(11.0, "mm", "Outer limb, E yoke and I width", "catalogue", "E, I, clamps")
    hole_d: float = P(4.5, "mm", "Lamination hole diameter", "catalogue", "E, I, clamps")
    hole_x: float = P(55.0, "mm", "Lamination hole spacing across the width", "catalogue", "E, I, clamps")
    t_lam: float = P(0.50, "mm", "Lamination thickness", "catalogue", "E, I, stack")
    n_sheets: int = P(44, "-", "Number of E-I layers", "target", "stack, bobbin, coils, clamps, bolts")
    # --- wire and winding ---------------------------------------------------
    d1: float = P(0.40, "mm", "Primary bare wire diameter", "target", "primary pack")
    d2: float = P(0.80, "mm", "Secondary bare wire diameter", "target", "secondary pack")
    k_pitch: float = P(1.03, "-", "Winding pitch / maximum overall wire diameter", "assumed", "turns per layer")
    whole_layers: bool = P(True, "-", "Round primary turns up to complete layers", "target", "primary turns")
    margin: float = P(1.5, "mm", "End margin at each bobbin flange", "target", "winding length, margin rings")
    t_il: float = P(0.05, "mm", "Interlayer insulation thickness", "target", "pack build")
    t_tape: float = P(0.06, "mm", "Barrier and wrap tape thickness, one layer", "target", "barrier, wrap")
    n_barrier: int = P(4, "-", "Tape layers in the interwinding barrier", "target", "barrier")
    n_wrap: int = P(2, "-", "Tape layers in the outer wrap", "target", "outer wrap")
    lead_allow: float = P(60.0, "mm", "Wire allowance per lead, including termination", "assumed", "resistance, mass")
    rho_cu: float = P(8890.0, "kg/m3", "Copper density", "catalogue", "copper mass")
    alpha_cu: float = P(0.00393, "1/K", "Copper temperature coefficient at 20 degC", "assumed", "hot resistance")
    rho_enamel: float = P(1350.0, "kg/m3", "Enamel density", "assumed", "pack density")
    rho_tape: float = P(1390.0, "kg/m3", "Polyester tape density", "assumed", "insulation mass")
    # --- bobbin -------------------------------------------------------------
    clr_x: float = P(0.30, "mm", "Limb to bore clearance per side, width", "target", "bobbin bore")
    clr_y: float = P(0.50, "mm", "Stack to bore clearance per side, depth", "target", "bobbin bore")
    clr_z: float = P(0.25, "mm", "Bobbin end to yoke clearance per end", "target", "bobbin length")
    clr_f: float = P(0.30, "mm", "Flange to outer limb clearance", "target", "bobbin flange")
    wall: float = P(1.0, "mm", "Bobbin barrel wall", "target", "bobbin, winding fit")
    flange: float = P(1.0, "mm", "Bobbin flange thickness", "target", "bobbin, winding length")
    r_barrel: float = P(1.5, "mm", "Barrel outside corner radius", "target", "bobbin, coils")
    rib: float = P(0.20, "mm", "Locating rib height inside the bore", "target", "bobbin")
    shelf: float = P(9.0, "mm", "Terminal shelf projection beyond the flange", "target", "bobbin, terminals")
    t_shelf: float = P(2.0, "mm", "Terminal shelf thickness", "target", "bobbin, terminals")
    x_term: float = P(8.0, "mm", "Terminal and lead slot offset from centre", "target", "bobbin, leads, terminals")
    rho_pa: float = P(1370.0, "kg/m3", "PA66-GF30 density", "assumed", "bobbin mass")
    # --- leads --------------------------------------------------------------
    slv_gap: float = P(0.10, "mm", "Sleeve bore radial clearance over the wire", "target", "sleeves")
    slv_wall1: float = P(0.20, "mm", "Primary sleeve wall", "target", "sleeves, slots")
    slv_wall2: float = P(0.30, "mm", "Secondary sleeve wall", "target", "sleeves, slots")
    z_lead: float = P(1.0, "mm", "Lead centre height above the flange", "target", "leads, terminals")
    # --- clamps and hardware ------------------------------------------------
    t_clamp: float = P(1.5, "mm", "Bracket and clamp bar thickness", "target", "clamps, bolt length")
    r_bend: float = P(1.0, "mm", "Bracket inside bend radius", "target", "bracket")
    clamp_gap: float = P(2.0, "mm", "Clamp edge set back from the window edge", "target", "clamps, lead clearance")
    foot: float = P(22.0, "mm", "Foot reach from the bracket clamping face", "target", "bracket")
    foot_hole: float = P(15.0, "mm", "Mounting slot centre from the bracket clamping face", "target", "bracket, footprint")
    mount_d: float = P(4.5, "mm", "Mounting slot width, M4 clearance", "target", "bracket")
    mount_l: float = P(7.0, "mm", "Mounting slot overall length", "target", "bracket")
    t_sheet: float = P(0.25, "mm", "Core to clamp insulating sheet thickness", "target", "insulators, bolt length")
    bolt_d: float = P(3.0, "mm", "Clamp bolt diameter, M3", "target", "bolts")
    slv_od: float = P(4.2, "mm", "Bolt insulating sleeve outside diameter", "target", "bolt sleeves")
    slv_id: float = P(3.2, "mm", "Bolt insulating sleeve bore", "target", "bolt sleeves")
    iw_od: float = P(8.0, "mm", "Insulating washer outside diameter", "target", "insulating washers")
    iw_t: float = P(0.5, "mm", "Insulating washer thickness", "target", "insulating washers, bolt length")
    rho_steel: float = P(7850.0, "kg/m3", "Structural steel density", "assumed", "hardware mass")
    rho_gfrp: float = P(1850.0, "kg/m3", "Glass-epoxy density", "assumed", "insulator mass")
    rho_brass: float = P(8500.0, "kg/m3", "Brass density", "assumed", "terminal mass")
    rho_solder: float = P(7300.0, "kg/m3", "Tin solder density", "assumed", "solder mass")
    # --- acceptance limits --------------------------------------------------
    min_free_nom: float = P(1.0, "mm", "Least nominal free gap, wrap to outer limb", "target", "acceptance")
    min_free_cons: float = P(0.5, "mm", "Least conservative free gap, wrap to outer limb", "target", "acceptance")
    tol_window: float = P(0.10, "mm", "Window width loss, tolerance case", "assumed", "tolerance case")
    tol_wall: float = P(0.10, "mm", "Barrel wall growth, tolerance case", "assumed", "tolerance case")
    k_bulge: float = P(0.08, "-", "Extra winding build for bulge and crossovers", "assumed", "tolerance case")
    k_tape: float = P(0.10, "-", "Tape thickness growth, tolerance case", "assumed", "tolerance case")
    tol_len: float = P(0.20, "mm", "Loss of usable winding length, tolerance case", "assumed", "tolerance case")

# Grade 2 enamelled copper, Farnell datasheet 1876784: bare dia -> (max overall dia mm, nominal ohm/m at 20 degC)
WIRE = {0.20: (0.239, 0.5441), 0.224: (0.266, 0.4338), 0.25: (0.297, 0.3482), 0.315: (0.367, 0.2193),
        0.40: (0.459, 0.1360), 0.50: (0.566, 0.08706), 0.56: (0.630, 0.06940), 0.71: (0.789, 0.04318),
        0.80: (0.884, 0.03401), 1.00: (1.094, 0.02176), 1.25: (1.349, 0.01393)}

# SURA M400-50A typical data at 50 Hz, Tata Steel / Cogent: B peak T -> (W/kg, VA/kg, A/m peak)
STEEL = {0.5: (0.46, 0.69, 63.4), 0.6: (0.62, 0.91, 69.9), 0.7: (0.81, 1.16, 77.3), 0.8: (1.01, 1.46, 86.0),
         0.9: (1.24, 1.81, 97.2), 1.0: (1.49, 2.23, 113.2), 1.1: (1.76, 2.79, 137.8), 1.2: (2.09, 3.60, 180.2),
         1.3: (2.46, 5.07, 269.5), 1.4: (2.96, 8.80, 516.8), 1.5: (3.57, 21.6, 1307.0), 1.6: (4.38, 57.2, 3180.0)}

BOLT_LENGTHS = [16, 20, 25, 30, 35, 40, 45, 50, 60, 70]          # ISO 4762 M3 range used here, mm
HEAD_D, HEAD_H, HEX_AF = 5.5, 3.0, 2.5                            # ISO 4762 M3
NUT_AF, NUT_H, PITCH = 5.5, 4.0, 0.5                              # M3 prevailing-torque nut, pitch
THREAD_B = 18.0                                                   # ISO 4762 M3 thread length
WASH_OD, WASH_ID, WASH_T = 7.0, 3.2, 0.5                          # ISO 7089 M3
TAG = dict(t=0.8, blade_w=4.8, blade_l=6.5, sh_w=6.4, sh_h=3.0, tail_w=4.0, tail_l=5.0, tail_hole=2.5)


class DesignError(ValueError):
    """Raised when the inputs cannot give valid geometry. The message names the parameters to change."""


def make(overrides=None):
    p = Params()
    meta = {f.name: f for f in fields(Params)}
    for k, v in (overrides or {}).items():
        if k not in meta:
            raise DesignError(f"Unknown parameter '{k}'. Valid names: {', '.join(meta)}")
        typ = type(meta[k].default)
        try:
            if typ is bool:
                if str(v).lower() not in ("true", "false", "1", "0"):
                    raise ValueError
                val = str(v).lower() in ("true", "1")
            elif typ is int:
                if float(v) != int(float(v)):
                    raise ValueError
                val = int(float(v))
            else:
                val = float(v)
        except ValueError:
            raise DesignError(f"Parameter '{k}' needs a {typ.__name__}, got '{v}'")
        setattr(p, k, val)
    validate(p)
    return p


def validate(p):
    e = []
    for f in fields(Params):
        v = getattr(p, f.name)
        if not isinstance(v, bool) and not v > 0:
            e.append(f"{f.name} must be positive, got {v}")
    if not e:
        if p.d1 not in WIRE: e.append(f"d1={p.d1} is not in the wire table {sorted(WIRE)}")
        if p.d2 not in WIRE: e.append(f"d2={p.d2} is not in the wire table {sorted(WIRE)}")
        if p.V2 >= p.V1: e.append("V2 must be below V1 for a step-down transformer")
        if p.V1 * p.V1_max_factor > 60: e.append("V1 max exceeds 60 V; this study is restricted to low-voltage AC")
        if not 0 < p.pf <= 1: e.append("pf must lie in (0, 1]")
        if not 0.5 < p.ks_min <= p.ks <= 1: e.append("need 0.5 < ks_min <= ks <= 1")
        if abs(p.a - (p.d + 2 * p.win + 2 * p.yoke)) > 1e-6: e.append("lamination width: a must equal d + 2*win + 2*yoke")
        if abs(p.b - (p.c + p.yoke)) > 1e-6: e.append("E height: b must equal c + yoke")
        if 2 * p.yoke < p.d: e.append("return limbs narrower than half the centre limb: increase yoke")
        if abs(p.hole_x - (p.a - p.yoke)) > 1e-6: e.append("hole_x must equal a - yoke so holes line up when layers are reversed")
        if not 10 <= p.n_sheets <= 110: e.append("n_sheets must lie between 10 and 110")
        if p.slv_od >= p.hole_d: e.append("bolt sleeve slv_od must be smaller than hole_d")
        if not p.bolt_d < p.slv_id < p.slv_od: e.append("need bolt_d < slv_id < slv_od")
        if p.rib >= p.clr_y: e.append("rib must be smaller than clr_y")
        if p.c - 2 * p.clr_z - 2 * p.flange - 2 * p.margin <= 5: e.append("no useful winding length left: reduce margin, flange or clr_z")
        if p.foot_hole + p.mount_l / 2 > p.foot - 2: e.append("mounting slot runs off the foot: increase foot")
        if p.x_term + TAG['sh_w'] / 2 > p.d / 2 + p.clr_x + p.wall - p.r_barrel + 2: e.append("x_term puts leads on the barrel corner radius")
        if p.yoke - p.clamp_gap < p.yoke / 2 + WASH_OD / 2 - 1e-9: e.append("clamp bar too narrow for its washer: reduce clamp_gap")
    if e:
        raise DesignError("Input validation failed:\n  - " + "\n  - ".join(e))
