"""Electrical, magnetic and winding-fit calculations. No geometry kernel needed."""
import math, cmath
from types import SimpleNamespace as NS
from params import WIRE, STEEL, BOLT_LENGTHS, WASH_T, NUT_H, PITCH, DesignError

MU0 = 4e-7 * math.pi
SQ2PI = math.sqrt(2) * math.pi        # 4.4429, the exact form of the familiar 4.44


def steel(B, i):
    """Interpolate the M400-50A table. i: 0 W/kg, 1 VA/kg, 2 A/m. Linear between listed points."""
    k = sorted(STEEL)
    if not k[0] <= B <= k[-1]:
        raise DesignError(f"B = {B:.3f} T is outside the steel table ({k[0]} to {k[-1]} T): change n_sheets or B_target")
    for lo, hi in zip(k, k[1:]):
        if B <= hi:
            return STEEL[lo][i] + (STEEL[hi][i] - STEEL[lo][i]) * (B - lo) / (hi - lo)


def winding(p, g, N, d, start_offset, name):
    """Layer-by-layer winding. start_offset = radial distance from the barrel surface to this winding."""
    od, r20 = WIRE[d]
    pitch = od * p.k_pitch
    tpl = math.floor(g.L_use / pitch + 1e-9)
    layers = math.ceil(N / tpl)
    last = N - (layers - 1) * tpl            # equals tpl in the exact-multiple case, never zero
    build = layers * od + (layers - 1) * p.t_il
    rows, length = [], 0.0
    for j in range(layers):
        n = tpl if j < layers - 1 else last
        delta = start_offset + j * (od + p.t_il) + od / 2
        mlt = 2 * (g.bx + g.by) - 8 * p.r_barrel + 2 * math.pi * (p.r_barrel + delta)
        rows.append(NS(layer=j + 1, turns=n, delta=delta, mlt=mlt, length=n * mlt / 1000))
        length += n * mlt / 1000
    total = length + 2 * p.lead_allow / 1000
    area = math.pi * d * d / 4
    hot = 1 + p.alpha_cu * (p.T_cu - 20)
    m_cu = area * 1e-6 * length * p.rho_cu
    m_en = math.pi / 4 * (od**2 - d**2) * 1e-6 * length * p.rho_enamel
    m_il = sum((2 * (g.bx + g.by) - 8 * p.r_barrel + 2 * math.pi * (p.r_barrel + r.delta + od / 2)) for r in rows[:-1]) \
        * p.t_il * g.L_use * 1e-9 * p.rho_tape
    return NS(name=name, N=N, d=d, od=od, pitch=pitch, tpl=tpl, layers=layers, last=last, build=build, off=start_offset,
              height=tpl * pitch, rows=rows, mlt=length * 1000 / N, len_wound=length, len_total=total, area=area,
              vol_cu=area * total * 1000, R20=r20 * total, Rhot=r20 * total * hot, r_m=r20, m_wound=m_cu, m_enamel=m_en,
              m_interlayer=m_il, m_pack=m_cu + m_en + m_il, m_cu=area * 1e-6 * total * p.rho_cu, exact=(last == tpl))


def solve(p, w1, w2, I2, Pc, Qm, X, V1):
    """Phasor T-circuit, shunt branch at E1. Returns the V2 that makes |V1| match. Load: fixed current at fixed pf."""
    a = w1.N / w2.N
    i2 = I2 * complex(p.pf, -math.sqrt(1 - p.pf**2))
    def v1(V2):
        E2 = V2 + i2 * (w2.Rhot + 1j * X / 2 / a**2)
        E1 = E2 * a
        u = E1 / abs(E1)
        s = (abs(E1) / p.V1)**2                      # shunt branch treated as linear around nominal voltage
        i0 = u * (Pc * s - 1j * Qm * s) / abs(E1)
        i1 = i2 / a + i0
        return E1 + i1 * (w1.Rhot + 1j * X / 2), i1, i0, E1
    lo, hi = 0.2 * V1 / a, 1.2 * V1 / a
    for _ in range(80):
        m = (lo + hi) / 2
        if abs(v1(m)[0]) < V1: lo = m
        else: hi = m
    v, i1, i0, E1 = v1(lo)
    return NS(V2=lo, I1=abs(i1), I0=abs(i0), Pin=(v * i1.conjugate()).real, Sin=abs(v) * abs(i1), E1=abs(E1), phi=cmath.phase(v / i1))


def design(p, N2_force=None, strict=True):
    g = NS()
    # ---- core ----
    g.pitch_lam = p.t_lam / p.ks
    g.stack = p.n_sheets * g.pitch_lam               # physical depth: stacking factor used here, once
    g.steel_depth = p.n_sheets * p.t_lam             # effective steel depth: no further factor
    g.A_gross = p.d * g.stack
    g.A_net = p.d * g.steel_depth
    g.A_limb = p.yoke * g.steel_depth
    g.H = p.b + p.yoke                               # overall core height along the winding axis
    g.hole_z = g.H - p.yoke                          # hole spacing along the winding axis
    outline = p.a * g.H - 2 * p.win * p.c - 4 * math.pi * p.hole_d**2 / 4
    g.outline = outline
    g.m_core = outline * g.steel_depth * 1e-9 * p.rho_fe
    # ---- bobbin / winding space ----
    g.bx = p.d + 2 * p.clr_x + 2 * p.wall            # barrel outside, width
    g.by = g.stack + 2 * p.clr_y + 2 * p.wall        # barrel outside, depth
    g.corner_wall = p.wall * math.sqrt(2) - p.r_barrel * (math.sqrt(2) - 1)
    g.Lb = p.c - 2 * p.clr_z                         # bobbin length
    g.L_fl = g.Lb - 2 * p.flange                     # between flanges
    g.L_use = g.L_fl - 2 * p.margin                  # after end margins
    g.slot_x = p.win - p.clr_x - p.wall              # radial space from barrel to outer limb
    g.fl_over = g.slot_x - p.clr_f                   # flange overhang beyond the barrel
    g.t_bar = p.n_barrier * p.t_tape
    g.t_wrap = p.n_wrap * p.t_tape
    # ---- primary turns ----
    vpt = SQ2PI * p.f * p.B_target * g.A_net * 1e-6
    g.N1_min = p.V1 / vpt
    tpl1 = math.floor(g.L_use / (WIRE[p.d1][0] * p.k_pitch) + 1e-9)
    N1 = math.ceil(g.N1_min / tpl1) * tpl1 if p.whole_layers else math.ceil(g.N1_min)
    g.vpt_target, g.vpt = vpt, p.V1 / N1
    B = lambda V, f: V / (SQ2PI * f * N1 * g.A_net * 1e-6)
    g.B_nom = B(p.V1, p.f)
    g.B_max = B(p.V1 * p.V1_max_factor, p.f_min)
    g.B_limb = g.B_nom * (g.A_net / 2) / g.A_limb
    g.corner = math.hypot(p.yoke, p.yoke) - p.hole_d  # steel left on the corner diagonal beside the hole
    if strict and g.B_max > p.B_limit:
        raise DesignError(f"Peak flux {g.B_max:.3f} T at {p.V1*p.V1_max_factor:.1f} V and {p.f_min} Hz exceeds B_limit {p.B_limit} T: "
                          "lower B_target or increase n_sheets")
    w1 = winding(p, g, N1, p.d1, 0.0, "Primary")
    # ---- core loss and excitation ----
    g.p_spec, g.q_spec = steel(g.B_nom, 0), steel(g.B_nom, 1)
    g.P_core_epstein = g.p_spec * g.m_core * (p.f / 50)
    g.P_core = g.P_core_epstein * p.k_build
    g.S_steel = g.q_spec * g.m_core
    g.Q_steel = math.sqrt(max(g.S_steel**2 - g.P_core_epstein**2, 0))
    g.I_gap = g.B_nom / MU0 * p.g_joint * 1e-3 / N1 / math.sqrt(2)
    g.Q_gap = g.I_gap * p.V1
    g.Qm = g.Q_steel + g.Q_gap
    g.I2 = p.S2 / p.V2
    # ---- secondary turns: integer whose loaded voltage is nearest the target ----
    def trial(N2):
        w2 = winding(p, g, N2, p.d2, w1.build + g.t_bar, "Secondary")
        L = MU0 * N1**2 * (w1.mlt + w2.mlt) / 2 / w1.height * ((w1.build + w2.build) / 3 + g.t_bar) * 1e-3
        X = 2 * math.pi * p.f * L                    # total leakage reactance referred to the primary
        return w2, L, X, solve(p, w1, w2, g.I2, g.P_core, g.Qm, X, p.V1)
    g.N2_ideal = N1 * p.V2 / p.V1
    if N2_force:
        N2 = N2_force
    else:
        N2 = min(range(math.floor(g.N2_ideal), math.ceil(g.N2_ideal * 1.6)), key=lambda n: abs(trial(n)[3].V2 - p.V2))
    w2, g.L_leak, g.X_leak, s = trial(N2)
    g.N2_extra = N2 - g.N2_ideal
    g.V2_nl = p.V1 * N2 / N1
    g.V2_load = s.V2
    g.err_V2 = (s.V2 / p.V2 - 1) * 100
    g.reg = (g.V2_nl - s.V2) / s.V2 * 100
    g.I1, g.I0, g.P_in, g.S_in = s.I1, s.I0, s.Pin, s.Sin
    g.I1_first = (p.S2 * p.pf + g.P_core) / p.V1     # plain first estimate before copper loss and reactive current
    g.P_out = s.V2 * g.I2 * p.pf
    g.P1, g.P2 = s.I1**2 * w1.Rhot, g.I2**2 * w2.Rhot
    g.P_cu = g.P1 + g.P2
    g.P_tot = g.P_cu + g.P_core
    g.eff = g.P_out / g.P_in * 100
    g.J1, g.J2 = s.I1 / w1.area, g.I2 / w2.area
    g.m_cu = w1.m_cu + w2.m_cu
    # ---- radial stack, one window side ----
    g.build = w1.build + g.t_bar + w2.build + g.t_wrap
    g.free = g.slot_x - g.build
    g.chain = [("Limb to bore clearance", p.clr_x), ("Bobbin wall", p.wall), ("Primary winding", w1.build),
               ("Interwinding barrier", g.t_bar), ("Secondary winding", w2.build), ("Outer wrap", g.t_wrap),
               ("Free gap to outer limb", g.free)]
    # worst-case sum: narrow window, bobbin pushed against the limb on the far side, thick wall, bulge, thick and overlapped tape
    g.cons = [("Window width loss", p.tol_window), ("Bobbin shifted by its full bore clearance", p.clr_x),
              ("Barrel wall growth", p.tol_wall), ("Winding bulge and crossovers", p.k_bulge * (w1.build + w2.build)),
              ("Tape thickness growth", p.k_tape * (g.t_bar + g.t_wrap + (w1.layers + w2.layers - 2) * p.t_il)),
              ("One tape overlap in barrier and in wrap", 2 * p.t_tape)]
    g.free_cons = g.free - sum(v for _, v in g.cons)
    g.ax1, g.ax2 = g.L_use - w1.height, g.L_use - w2.height
    g.ax1c = g.L_use - p.tol_len - w1.tpl * w1.od     # tolerance case: turns close up to their maximum overall diameter
    g.ax2c = g.L_use - p.tol_len - w2.tpl * w2.od
    g.stack_max = p.n_sheets * p.t_lam / p.ks_min
    g.bore_y_min_gap = g.stack + 2 * (p.clr_y - p.rib) - g.stack_max
    # ---- fill factors: each of the two windows holds every turn of both windings once ----
    cu = w1.N * w1.area + w2.N * w2.area
    g.cu_window = cu
    g.fill_core = cu / (p.win * p.c)
    g.fill_wind = cu / (g.slot_x * g.L_fl)
    # ---- rough thermal estimate ----
    out_x, out_y = g.bx + 2 * g.build, g.by + 2 * g.build
    g.A_surf = (2 * (p.a * g.H - 2 * p.win * p.c - p.d * p.c) + 2 * (p.a + g.H) * g.stack
                + 2 * out_x * g.L_fl + 2 * (out_y - g.stack) * g.L_fl + 2 * out_x * (out_y - g.stack)) * 1e-6
    g.h_lo, g.h_hi = 8.0, 14.0
    g.dT_hi, g.dT_lo = g.P_tot / g.h_lo / g.A_surf, g.P_tot / g.h_hi / g.A_surf
    # ---- fasteners ----
    g.grip = g.stack + 2 * (p.t_sheet + p.t_clamp + p.iw_t + WASH_T)
    need = g.grip + NUT_H + PITCH
    L = [l for l in BOLT_LENGTHS if l >= need]
    if not L: raise DesignError(f"No M3 bolt in the list reaches {need:.1f} mm: reduce n_sheets")
    g.bolt_L, g.bolt_need = L[0], need
    g.protrude = g.bolt_L - g.grip - NUT_H
    g.w1, g.w2 = w1, w2
    g.fit = [("Radial gap, nominal", g.free, p.min_free_nom), ("Radial gap, tolerance case", g.free_cons, p.min_free_cons),
             ("Primary axial spare, tolerance case", g.ax1c, 0.0), ("Secondary axial spare, tolerance case", g.ax2c, 0.0),
             ("Stack in bobbin bore, loosest stack", g.bore_y_min_gap, 0.0)]
    bad = [(n, v, l) for n, v, l in g.fit if v < l]
    if strict and bad:
        raise DesignError("Winding does not fit:\n  - " + "\n  - ".join(f"{n}: {v:.2f} mm, needs {l:.2f} mm" for n, v, l in bad)
                          + "\n  Use thinner wire (d1, d2), or a deeper stack (n_sheets) to cut the turns.")
    return g


def wire_sweep(p):
    """Try every sensible wire pair on this core and report fit and loss. Used to justify d1 and d2."""
    from copy import copy
    out = []
    for d1 in (0.315, 0.40, 0.50):
        for d2 in (0.56, 0.71, 0.80, 1.00):
            q = copy(p); q.d1, q.d2 = d1, d2
            try:
                g = design(q, strict=False)
            except DesignError:
                continue
            ok = all(v >= l for _, v, l in g.fit) and g.B_max <= p.B_limit
            out.append(NS(d1=d1, d2=d2, N1=g.w1.N, N2=g.w2.N, l1=g.w1.layers, l2=g.w2.layers, B=g.B_nom, Bmax=g.B_max, J1=g.J1, J2=g.J2,
                          Pcu=g.P_cu, Ptot=g.P_tot, V2=g.V2_load, reg=g.reg, free=g.free, cons=g.free_cons, ok=ok))
    return out
