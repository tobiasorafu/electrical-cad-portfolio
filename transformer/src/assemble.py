"""Place every part once, with part numbers, material, density and exploded offsets."""
import math
from types import SimpleNamespace as NS
import cadquery as cq
from cadquery import Location, Vector
import parts as K
from params import WASH_OD, WASH_ID, WASH_T, NUT_H, TAG

COL = dict(steel=(0.50, 0.53, 0.57), steel2=(0.62, 0.64, 0.67), bobbin=(0.33, 0.39, 0.45), cu1=(0.72, 0.33, 0.14), cu2=(0.85, 0.50, 0.22),
           tape=(0.93, 0.80, 0.35), wrap=(0.96, 0.87, 0.50), margin=(0.90, 0.88, 0.78), zinc=(0.78, 0.80, 0.83), gfrp=(0.45, 0.62, 0.42),
           brass=(0.83, 0.69, 0.32), sleeve1=(0.70, 0.12, 0.12), sleeve2=(0.12, 0.25, 0.55), solder=(0.82, 0.83, 0.85), bolt=(0.35, 0.36, 0.38))

Y_AXIS_FWD = Location(Vector(0, 0, 0), Vector(1, 0, 0), -90)      # local +Z -> global +Y


def build(p, g, labels=True):
    comps = []
    def add(name, pn, desc, shape, loc=None, mat="", rho=0.0, col="steel", ex=(0, 0, 0), make="make", grp="", mass=None):
        loc = loc or Location()
        if len(shape.Solids()) == 1: shape = shape.Solids()[0]
        comps.append(NS(name=name, pn=pn, desc=desc, local=shape, loc=loc, shape=shape.moved(loc), mat=mat, rho=rho, col=COL[col],
                        ex=ex, make=make, grp=grp, mass=mass if mass is not None else shape.Volume() * 1e-9 * rho))
    L = K.lead_specs(p, g)
    w1, w2 = g.w1, g.w2
    add("CORE_STACK", "TX-100", f"E-I core stack, {p.n_sheets} layers, lightweight", K.core_light(p, g), mat="M400-50A, 0.50 mm, interleaved 1 x 1",
        rho=p.rho_fe * p.ks, col="steel", make="buy", grp="core")
    add("BOBBIN", "TX-200", "Bobbin with terminal shelves", K.bobbin(p, g, L, labels), mat="PA66-GF30, flame-retardant grade", rho=p.rho_pa, col="bobbin",
        ex=(0, 0, 70), grp="bobbin")
    packs = {}
    for w, nm, pn, col, ex in ((w1, "PRIMARY", "TX-301", "cu1", 140), (w2, "SECONDARY", "TX-302", "cu2", 252)):
        s = K.coil(p, g, w)
        rho_eq = w.m_pack / (s.Volume() * 1e-9)
        packs[nm] = rho_eq
        add(f"WINDING_{nm}", pn, f"{nm.title()} winding, {w.N} turns of {w.d:.2f} mm", s, mat="Grade 2 enamelled copper, solid pack at equivalent density",
            rho=rho_eq, col=col, ex=(0, 0, ex), grp="winding")
        for top in (True, False):
            add(f"MARGIN_{nm[:3]}_{'TOP' if top else 'BOT'}", "TX-30" + ("3" if w is w1 else "4"), f"{nm.title()} end margin tape, {p.margin} mm, notched at leads",
                K.margin_ring(p, g, w, top, L), mat="Polyester margin tape", rho=p.rho_tape, col="margin", ex=(0, 0, ex + ((20 if (w is w2 and not w2.exact) else 9) if top else -9)), grp="insulation")
        f = K.filler(p, g, w, L)
        if f is not None:
            add(f"LEVELLING_{nm[:3]}", "TX-30" + ("7" if w is w1 else "8"), f"{nm.title()} levelling tape beside the part layer", f, mat="Polyester tape",
                rho=p.rho_tape, col="wrap", ex=(0, 0, ex + 9), grp="insulation")
    add("BARRIER", "TX-305", f"Interwinding barrier, {p.n_barrier} x {p.t_tape} mm", K.barrier(p, g), mat="Polyester tape", rho=p.rho_tape, col="tape", ex=(0, 0, 196), grp="insulation")
    add("OUTER_WRAP", "TX-306", f"Outer wrap, {p.n_wrap} x {p.t_tape} mm", K.wrap(p, g), mat="Polyester tape", rho=p.rho_tape, col="wrap", ex=(0, 0, 318), grp="insulation")
    zt = g.Lb / 2
    for l in L:
        w, pri = l['w'], l['side'] < 0
        exl = (0, l['side'] * 34, 70 + (18 if l['top'] else -4))
        s, l['len'] = K.lead_wire(l)
        add(f"LEAD_{l['name']}", "TX-31" + "1324"[("P1", "P2", "S1", "S2").index(l["name"])], f"Winding end {l['name']}, {w.d:.2f} mm wire, shaped", s, mat="Enamelled copper, tail of the winding",
            rho=p.rho_cu, col="cu1" if pri else "cu2", ex=exl, grp="lead")
        s, l['slen'] = K.lead_sleeve(p, g, l)
        add(f"SLEEVE_{l['name']}", "TX-32" + "1324"[("P1", "P2", "S1", "S2").index(l["name"])], f"Lead sleeve {l['name']}, {2*l['rs']:.1f} mm OD, {l['slen']:.0f} mm long", s, mat="PTFE sleeving", rho=2150.0,
            col="sleeve1" if pri else "sleeve2", ex=(exl[0] - l["side"] * 5, exl[1] + l["side"] * 4, exl[2] + 7), make="buy", grp="lead")
        hd = w.d + 0.6
        T = Location(Vector(l['x'], l['ytag'], zt))
        ext = (0, l['side'] * 52, 70)
        add(f"TERMINAL_{l['name']}", "TX-40" + ("1" if pri else "2"), f"Solder tag, 4.8 x 0.8 blade, {hd:.1f} mm eye", K.tag(p, g, hd), T, mat="Brass CuZn37, tinned",
            rho=p.rho_brass, col="brass", ex=ext, make="buy", grp="terminal")
        add(f"SOLDER_{l['name']}", "TX-41" + ("1" if pri else "2"), "Solder joint", K.solder(w.d, hd), Location(Vector(l['x'], l['ytag'], l['hole_z'])),
            mat="SnCu0.7 solder", rho=p.rho_solder, col="solder", ex=(0, l["side"] * 64, 70), make="consumable", grp="terminal")
    # ---- clamps: the back part is placed directly, the front part is the same part turned about Z; upper parts are turned about Y ----
    yf = g.stack / 2
    zb = -g.H / 2
    def face(side, upper, off):
        rot = Location(Vector(0, 0, 0), Vector(0, 0, 1), 0 if side > 0 else 180)
        flip = Location(Vector(0, 0, 0), Vector(0, 1, 0), 180) if upper else Location()
        return Location(Vector(0, side * (yf + off), (-zb if upper else zb))) * rot * flip
    sh, br, ba = K.bar(p, g, p.t_sheet), K.bracket(p, g), K.bar(p, g)
    for side, sn in ((-1, "FRONT"), (1, "BACK")):
        for up, un in ((False, "LOWER"), (True, "UPPER")):
            add(f"SHEET_{un}_{sn}", "TX-501", "Core to clamp insulating sheet", sh, face(side, up, 0), mat="Polyester film / pressboard laminate", rho=p.rho_tape,
                col="tape", ex=(0, side * 32, 0), grp="clamp")
        add(f"BRACKET_{sn}", "TX-502", "Lower bracket with mounting foot", br, face(side, False, p.t_sheet), mat="DC01 steel, 1.5 mm, zinc plated", rho=p.rho_steel,
            col="zinc", ex=(0, side * 52, 0), grp="clamp")
        add(f"CLAMP_BAR_{sn}", "TX-503", "Upper clamp bar", ba, face(side, True, p.t_sheet), mat="DC01 steel, 1.5 mm, zinc plated", rho=p.rho_steel,
            col="zinc", ex=(0, side * 52, 0), grp="clamp")
    bs, g.sleeve_L = K.bolt_sleeve(p, g)
    bo, nu = K.bolt(p, g), K.nut(p)
    iw, sw = K.washer(p.iw_od, p.slv_id, p.iw_t), K.washer(WASH_OD, WASH_ID, WASH_T)
    y0 = yf + p.t_sheet + p.t_clamp
    i = 0
    for sz in (-1, 1):
        for sx in (-1, 1):
            i += 1
            at = lambda y: Location(Vector(sx * p.hole_x / 2, y, sz * g.hole_z / 2)) * Y_AXIS_FWD
            add(f"BOLT_SLEEVE_{i}", "TX-504", f"Bolt insulating sleeve, 4.2 x 3.2 x {g.sleeve_L:.1f}", bs, at(-g.sleeve_L / 2), mat="Glass-epoxy tube", rho=p.rho_gfrp, col="gfrp", ex=(0, -84, 0), make="buy", grp="hardware")
            add(f"INS_WASHER_F{i}", "TX-505", "Insulating washer 8 x 3.2 x 0.5", iw, at(-y0 - p.iw_t), mat="Glass-epoxy sheet", rho=p.rho_gfrp, col="gfrp", ex=(0, -104, 0), make="buy", grp="hardware")
            add(f"INS_WASHER_B{i}", "TX-505", "Insulating washer 8 x 3.2 x 0.5", iw, at(y0), mat="Glass-epoxy sheet", rho=p.rho_gfrp, col="gfrp", ex=(0, 68, 0), make="buy", grp="hardware")
            add(f"WASHER_F{i}", "TX-506", "Washer ISO 7089 M3", sw, at(-y0 - p.iw_t - WASH_T), mat="Steel, zinc plated", rho=p.rho_steel, col="zinc", ex=(0, -112, 0), make="buy", grp="hardware")
            add(f"WASHER_B{i}", "TX-506", "Washer ISO 7089 M3", sw, at(y0 + p.iw_t), mat="Steel, zinc plated", rho=p.rho_steel, col="zinc", ex=(0, 76, 0), make="buy", grp="hardware")
            add(f"BOLT_{i}", "TX-507", f"Socket head cap screw ISO 4762 M3 x {g.bolt_L}, class 8.8", bo, at(-y0 - p.iw_t - WASH_T), mat="Steel 8.8, zinc plated", rho=p.rho_steel, col="bolt", ex=(0, -122, 0), make="buy", grp="hardware")
            add(f"NUT_{i}", "TX-508", "Prevailing-torque hex nut M3", nu, at(y0 + p.iw_t + WASH_T), mat="Steel 8, nylon insert", rho=p.rho_steel, col="zinc", ex=(0, 88, 0), make="buy", grp="hardware")
    return comps, L


def to_assembly(comps, name, exploded=False):
    a = cq.Assembly(name=name)
    for c in comps:
        loc = Location(Vector(*c.ex)) * c.loc if exploded else c.loc
        a.add(c.local, name=c.name, loc=loc, color=cq.Color(*c.col))
    return a


def lam_stack(p, g, n=None):
    """Real laminations: odd layers E up, even layers turned 180 degrees about Y. Returns (name, shape, location)."""
    E, I = K.lam_E(p, g), K.lam_I(p, g)
    out = []
    for k in range(n or p.n_sheets):
        y = -g.stack / 2 + (k + 0.5) * g.pitch_lam
        loc = Location(Vector(0, y, 0))
        if k % 2:
            loc = loc * Location(Vector(0, 0, 0), Vector(0, 1, 0), 180)
        out += [(f"E_{k+1:02d}", E, loc, (0.52, 0.55, 0.60) if k % 2 == 0 else (0.66, 0.69, 0.73)), (f"I_{k+1:02d}", I, loc, (0.30, 0.45, 0.62) if k % 2 == 0 else (0.45, 0.60, 0.76))]
    return out
