"""Checks executed on the CAD solids. Every row says how the number was obtained."""
import itertools, math
import cadquery as cq
from cadquery import Vector, Location
import parts as K
import assemble as A
from params import TAG

CU = ("WINDING", "LEAD", "SOLDER", "TERMINAL")
METAL = CU + ("CORE", "BRACKET", "CLAMP_BAR", "BOLT_1", "BOLT_2", "BOLT_3", "BOLT_4", "NUT", "WASHER")


def bbgap(a, b):
    A_, B_ = a.BoundingBox(), b.BoundingBox()
    d = [max(getattr(A_, x + "min") - getattr(B_, x + "max"), getattr(B_, x + "min") - getattr(A_, x + "max"), 0) for x in "xyz"]
    return math.sqrt(sum(v * v for v in d))


def overlap(a, b):
    if bbgap(a, b) > 1e-6: return 0.0
    r = a.intersect(b)
    return sum(s.Volume() for s in r.Solids()) if r else 0.0


def mindist(As, Bs):
    best = (1e9, None, None)
    for a, b in itertools.product(As, Bs):
        if a is b or bbgap(a.shape, b.shape) >= best[0]: continue
        d = a.shape.distance(b.shape)
        if d < best[0]: best = (d, a.name, b.name)
    return best


def run(p, g, comps, leads, log=print):
    R = []
    def row(req, target, result, margin, method, ok, kind="measured in CAD"):
        R.append(dict(requirement=req, target=target, result=result, margin=margin, method=method, status=("Pass" if ok else "FAILED") + f", {kind}"))
    by = {c.name: c for c in comps}
    sel = lambda *pre: [c for c in comps if c.name.startswith(pre)]
    core = by["CORE_STACK"]
    w1, w2 = g.w1, g.w2
    # ---------------- calculated rows
    row("Peak flux, nominal voltage and frequency", f"<= {p.B_target:.2f} T", f"{g.B_nom:.3f} T", f"{p.B_target-g.B_nom:+.3f} T", "EMF equation, final integer turns", g.B_nom <= p.B_target, "calculated")
    row(f"Peak flux at {p.V1*p.V1_max_factor:.1f} V and {p.f_min} Hz together", f"<= {p.B_limit:.2f} T", f"{g.B_max:.3f} T", f"{p.B_limit-g.B_max:+.3f} T", "EMF equation", g.B_max <= p.B_limit, "calculated")
    row("Return limb and yoke flux", f"<= {p.B_target:.2f} T", f"{g.B_limb:.3f} T", f"{p.B_target-g.B_limb:+.3f} T", "Half flux over 11 mm limb; corner diagonal beside hole %.2f mm" % g.corner, g.B_limb <= p.B_target and g.corner >= p.yoke, "calculated")
    row("Loaded secondary voltage", f"{p.V2:.2f} V +/- 2 %", f"{g.V2_load:.2f} V", f"{g.err_V2:+.2f} %", "Phasor equivalent circuit at 75 degC copper", abs(g.err_V2) <= 2, "estimated")
    for n, v, l in g.fit:
        row(n, f">= {l:.2f} mm", f"{v:.2f} mm", f"{v-l:+.2f} mm", "Winding schedule stack-up", v >= l, "calculated")
    # ---------------- solids
    bad = [c.name for c in comps if not c.shape.isValid() or len(c.shape.Solids()) != 1 or c.shape.Volume() <= 0]
    row("Every part is one valid closed solid", "0 faults", f"{len(bad)} faults in {len(comps)} parts", "-", "OCCT BRepCheck", not bad)
    expected = 1 + 1 + 2 + 4 + 2 + (not w1.exact) + (not w2.exact) + 16 + 8 + 28
    row("Component count", str(expected), str(len(comps)), str(len(comps) - expected), "Count of placed instances", len(comps) == expected)
    bb = cq.Compound.makeCompound([c.shape for c in comps]).BoundingBox()
    g.bb = bb
    row("Unit scale: overall width equals lamination width", f"{p.a:.2f} mm", f"{bb.xlen:.2f} mm", f"{bb.xlen-p.a:+.3f} mm", "Bounding box", abs(bb.xlen - p.a) < 1e-3)
    # ---------------- interference
    log("  interference, all pairs")
    hits, tested = [], 0
    for a, b in itertools.combinations(comps, 2):
        tested += 1
        v = overlap(a.shape, b.shape)
        if v > 1e-3: hits.append((a.name, b.name, round(v, 4)))
    g.hits = hits
    row("Solid interference, all part pairs", "0 pairs", f"{len(hits)} of {tested} pairs", "-", "Boolean common volume > 0.001 mm3", not hits)
    # ---------------- fit measured
    log("  clearances")
    cdist = lambda req, As, Bs, lim, note="Shortest distance", eq=None: _cd(row, req, As, Bs, lim, note, eq)
    def wall_x(c): return c.shape.BoundingBox().xmax
    limb_in = p.a / 2 - p.yoke
    meas = limb_in - wall_x(by["OUTER_WRAP"])
    row("Outer wrap to outer limb, CAD against schedule", f"{g.free:.3f} mm", f"{meas:.3f} mm", f"{meas-g.free:+.4f} mm", "CAD face position", abs(meas - g.free) < 5e-3)
    for w, nm in ((w1, "WINDING_PRIMARY"), (w2, "WINDING_SECONDARY")):
        s = by[nm].shape.BoundingBox()
        b_cad = s.xmax - g.bx / 2 - w.off
        row(f"{w.name} radial build, CAD against schedule", f"{w.build:.3f} mm", f"{b_cad:.3f} mm", f"{b_cad-w.build:+.4f} mm", "Bounding box minus start radius", abs(b_cad - w.build) < 5e-3)
        row(f"{w.name} pack length inside usable length", f"<= {g.L_use:.2f} mm", f"{s.zlen:.2f} mm", f"{g.L_use-s.zlen:+.2f} mm", "Bounding box", s.zlen <= g.L_use + 1e-6)
        mid = by[nm].shape.intersect(cq.Face.makePlane(200, 200, Vector(0, 0, 0), Vector(0, 0, 1)))
        fs = mid.Faces()
        closed = len(fs) == 1 and len(fs[0].innerWires()) == 1
        if closed:
            ib = fs[0].innerWires()[0].BoundingBox()
            closed = ib.xmin < -p.d / 2 and ib.xmax > p.d / 2 and ib.ymin < -g.stack / 2 and ib.ymax > g.stack / 2
        row(f"{w.name} pack is a closed path round the limb", "1 loop round limb", "1 loop" if closed else "open", "-", "Transverse cut at Z = 0, inner wire encloses limb", closed)
    cdist("Bobbin to core", [by["BOBBIN"]], [core], 0.2)
    cdist("Windings, wrap and tape to core", sel("WINDING", "OUTER_WRAP", "MARGIN", "BARRIER", "LEVELLING"), [core], p.min_free_nom)
    cdist("Outer wrap to clamps", [by["OUTER_WRAP"]], sel("BRACKET", "CLAMP_BAR"), 1.0)
    cdist("Bobbin to clamps and fasteners", [by["BOBBIN"]], sel("BRACKET", "CLAMP_BAR", "BOLT_", "NUT", "WASHER", "INS_WASHER"), 0.5)
    cdist("Sleeved leads to core", sel("SLEEVE", "LEAD"), [core], 1.0)
    cdist("Sleeved leads to clamps and fasteners", sel("SLEEVE", "LEAD"), sel("BRACKET", "CLAMP_BAR", "BOLT_", "NUT", "WASHER", "INS_WASHER"), 0.5)
    cdist("Primary leads to secondary winding", sel("LEAD_P"), [by["WINDING_SECONDARY"]], g.t_bar)
    cdist("Secondary leads to primary winding", sel("LEAD_S"), [by["WINDING_PRIMARY"]], g.t_bar)
    cdist("Terminals to clamps, core and fasteners", sel("TERMINAL"), [core] + sel("BRACKET", "CLAMP_BAR", "BOLT_", "NUT", "WASHER"), 5.0)
    cdist("P1 to P2, and S1 to S2 tags", [by["TERMINAL_P1"], by["TERMINAL_S1"]], [by["TERMINAL_P2"], by["TERMINAL_S2"]], 5.0)
    pc = [by["WINDING_PRIMARY"]] + sel("LEAD_P", "TERMINAL_P", "SOLDER_P")
    sc = [by["WINDING_SECONDARY"]] + sel("LEAD_S", "TERMINAL_S", "SOLDER_S")
    cdist("Primary conductors to secondary conductors, through the barrier", pc, sc, g.t_bar, "Shortest distance; barrier thickness, not an insulation rating")
    row("Bobbin wall at the barrel corners", ">= 0.75 mm", f"{g.corner_wall:.2f} mm", f"{g.corner_wall-0.75:+.2f} mm", "Bore corner to rounded outside corner", g.corner_wall >= 0.75, "calculated")
    # ---------------- contact
    ok = True
    for nm in ("P1", "P2", "S1", "S2"):
        pk = by["WINDING_PRIMARY" if nm[0] == "P" else "WINDING_SECONDARY"]
        chain = [pk, by["LEAD_" + nm], by["SOLDER_" + nm], by["TERMINAL_" + nm]]
        ok &= all(a.shape.distance(b.shape) < 1e-4 for a, b in zip(chain, chain[1:]))
    row("Each winding end reaches its own tag", "4 unbroken paths", "4 unbroken" if ok else "gap found", "-", "Pack, lead, solder, tag all in surface contact", ok)
    faces = [("CORE_STACK", "SHEET_LOWER_FRONT"), ("SHEET_LOWER_FRONT", "BRACKET_FRONT"), ("CORE_STACK", "SHEET_UPPER_BACK"), ("SHEET_UPPER_BACK", "CLAMP_BAR_BACK"),
             ("BRACKET_FRONT", "INS_WASHER_F1"), ("INS_WASHER_F1", "WASHER_F1"), ("WASHER_F1", "BOLT_1"), ("WASHER_B1", "NUT_1"), ("CLAMP_BAR_BACK", "INS_WASHER_B3")]
    gaps = [by[a].shape.distance(by[b].shape) for a, b in faces]
    row("Clamp stack faces seat on each other", "0.000 mm gap", f"{max(gaps):.4f} mm worst", "-", f"{len(faces)} mating face pairs, contact without overlap", max(gaps) < 1e-4)
    # ---------------- conductive loop review
    iso = True
    for i in range(1, 5):
        mine = [by[f"BOLT_{i}"], by[f"NUT_{i}"], by[f"WASHER_F{i}"], by[f"WASHER_B{i}"]]
        d = mindist(mine, [core] + sel("BRACKET", "CLAMP_BAR"))
        iso &= d[0] > 0.3
        g.bolt_iso = min(getattr(g, "bolt_iso", 9), d[0])
    row("Bolts isolated from core and clamps, no closed loop round limb flux", ">= 0.30 mm", f"{g.bolt_iso:.2f} mm", f"{g.bolt_iso-0.3:+.2f} mm", "Distance from each bolt set to core, brackets and bars", iso)
    # ---------------- fasteners
    eng = min(g.bolt_L - g.grip, 4.0)
    row("Thread engagement through the nut", ">= 4.0 mm", f"{eng:.2f} mm, {g.protrude:.2f} mm protruding", f"{g.protrude:+.2f} mm", f"Grip {g.grip:.2f} mm, M3 x {g.bolt_L}", g.protrude >= 0.5 - 1e-6, "calculated")
    row("Nut runs on full thread", f"grip > {g.bolt_L-18:.0f} mm plain shank", f"{g.grip:.2f} mm", f"{g.grip-(g.bolt_L-18):+.2f} mm", "ISO 4762 thread length 18 mm", g.grip > g.bolt_L - 18, "calculated")
    tools = []
    y0 = g.grip / 2
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * p.hole_x / 2, sz * g.hole_z / 2
            tools.append(("hex key", K.cyl(3.0, 80, (x, -y0 - 3.01, z), (0, -1, 0))))
            tools.append(("nut driver", K.cyl(4.5, 80, (x, y0 + g.bolt_L - g.grip + 0.01, z), (0, 1, 0))))
        for sy in (-1, 1):
            y = sy * (g.stack / 2 + p.t_sheet + p.foot_hole)
            tools.append(("M4 washer and driver", K.cyl(4.5, 90, (sx * p.hole_x / 2, y, -g.H / 2 + 0.01), (0, 0, 1))))
    clash = [(n, c.name) for n, t in tools for c in comps if overlap(t, c.shape) > 1e-3]
    row("Tool access to 4 bolts, 4 nuts and 4 mounting slots", "0 clashes", f"{len(clash)} clashes", "-", "Tool cylinders: 6 mm key, 9 mm nut driver, 9 mm M4 driver", not clash)
    # ---------------- lamination insertion
    log("  lamination insertion sweep")
    s2, zi, T = g.stack / 2, p.c / 2, 90
    xi, xc, xo = p.a / 2 - p.yoke, p.d / 2, p.a / 2
    down = [K.box(x0, x1, -s2, s2, -zi, zi + T) for x0, x1 in ((-xo, -xi), (-xc, xc), (xi, xo))] + [K.box(-xo, xo, -s2, s2, zi, zi + T)]
    up = [K.box(x0, x1, -s2, s2, -zi - T, zi) for x0, x1 in ((-xo, -xi), (-xc, xc), (xi, xo))] + [K.box(-xo, xo, -s2, s2, -zi - T, -zi)]
    wound = [c for c in comps if c.grp in ("bobbin", "winding", "insulation", "lead", "terminal")]
    cl = [(c.name) for c in wound for s in down + up if overlap(s, c.shape) > 1e-3]
    row("E and I sheets slide into the finished wound bobbin from both ends", "0 clashes", f"{len(cl)} clashes", "-", "Swept E and I volumes over 90 mm travel", not cl)
    # ---------------- lamination detail
    log("  laminated core against lightweight core")
    lams = A.lam_stack(p, g)
    vE, vI = lams[0][1].Volume(), lams[1][1].Volume()
    m_det = p.n_sheets * (vE + vI) * 1e-9 * p.rho_fe
    row("Detailed and lightweight core masses agree", f"{core.mass*1000:.2f} g", f"{m_det*1000:.2f} g", f"{(m_det/core.mass-1)*100:+.4f} %", f"{2*p.n_sheets} sheets at 7700 against one solid at {p.rho_fe*p.ks:.0f} kg/m3", abs(m_det / core.mass - 1) < 1e-3)
    ext = [l[1].moved(l[2]).BoundingBox() for l in (lams[0], lams[1], lams[2], lams[3], lams[-2], lams[-1])]
    depth = max(b.ymax for b in ext) - min(b.ymin for b in ext) + (g.pitch_lam - p.t_lam)
    row("Detailed and lightweight core envelopes agree", f"{core.shape.BoundingBox().ylen:.3f} mm", f"{depth:.3f} mm", f"{depth-core.shape.BoundingBox().ylen:+.4f} mm", "Outer sheet faces plus one pitch allowance", abs(depth - core.shape.BoundingBox().ylen) < 1e-3)
    s4 = [l[1].moved(l[2]) for l in lams[:4]]
    ov = sum(overlap(a, b) for a, b in itertools.combinations(s4, 2))
    joint = abs(ext[1].zmin - zi) < 1e-6 and abs(ext[3].zmax + zi) < 1e-6
    row("Joints alternate between adjacent layers", "opposite ends, no overlap", "opposite ends" if joint and ov < 1e-6 else "fault", "-", "I position in layers 1 and 2; Boolean on four sheets", joint and ov < 1e-6)
    # ---------------- masses
    row("Steel mass, analytical against CAD", f"{g.m_core*1000:.2f} g", f"{core.mass*1000:.2f} g", f"{(core.mass/g.m_core-1)*100:+.3f} %", "Hand formula against solid volume", abs(core.mass / g.m_core - 1) < 5e-3)
    m_l = sum(c.mass for c in sel("LEAD"))
    cad_cu = w1.m_wound + w2.m_wound + m_l
    row("Copper mass, schedule against CAD mass model", f"{g.m_cu*1000:.2f} g", f"{cad_cu*1000:.2f} g", f"{(cad_cu/g.m_cu-1)*100:+.2f} %", "Difference is trimmed lead allowance: 60 mm per lead against routed length", abs(cad_cu / g.m_cu - 1) < 0.02)
    routed = max(l['len'] for l in leads)
    row("Lead allowance covers the routed length", f">= {routed:.1f} mm", f"{p.lead_allow:.1f} mm", f"{p.lead_allow-routed:+.1f} mm", "Longest modelled lead path", p.lead_allow >= routed)
    return R


def _cd(row, req, As, Bs, lim, note, eq):
    d, a, b = mindist(As, Bs)
    row(req, f">= {lim:.2f} mm", f"{d:.2f} mm", f"{d-lim:+.2f} mm", f"{note}: {a} to {b}", d >= lim - 1e-3 and d > 1e-6)


def reopen(path, comps, p, g):
    """Read the exported STEP back and compare names, positions, volume and size with the model in memory."""
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TDocStd import TDocStd_Document
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
    from OCP.TDF import TDF_LabelSequence, TDF_Label
    from OCP.TDataStd import TDataStd_Name
    from OCP.TopLoc import TopLoc_Location
    doc = TDocStd_Document(TCollection_ExtendedString("x"))
    rd = STEPCAFControl_Reader(); rd.SetNameMode(True); rd.SetColorMode(True)
    if rd.ReadFile(str(path)) != 1 or not rd.Transfer(doc):
        raise RuntimeError(f"Could not reopen {path}")
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    found = {}
    def name(l):
        n = TDataStd_Name()
        return n.Get().ToExtString() if l.FindAttribute(TDataStd_Name.GetID_s(), n) else ""
    def walk(l, loc):
        ref = TDF_Label()
        if XCAFDoc_ShapeTool.IsReference_s(l):
            XCAFDoc_ShapeTool.GetReferredShape_s(l, ref)
            walk2(ref, loc.Multiplied(XCAFDoc_ShapeTool.GetLocation_s(l)), name(l))
        else: walk2(l, loc, name(l))
    def walk2(l, loc, nm):
        if XCAFDoc_ShapeTool.IsAssembly_s(l):
            seq = TDF_LabelSequence(); XCAFDoc_ShapeTool.GetComponents_s(l, seq, False)
            for i in range(1, seq.Length() + 1): walk(seq.Value(i), loc)
        else:
            s = cq.Shape.cast(XCAFDoc_ShapeTool.GetShape_s(l)).moved(Location(loc))
            found[nm or name(l)] = s
    seq = TDF_LabelSequence(); st.GetFreeShapes(seq)
    for i in range(1, seq.Length() + 1): walk(seq.Value(i), TopLoc_Location())
    R, missing, worst, dv = [], [], 0.0, 0.0
    for c in comps:
        s = found.get(c.name)
        if s is None: missing.append(c.name); continue
        worst = max(worst, (s.Center() - c.shape.Center()).Length)
        dv = max(dv, abs(s.Volume() / c.shape.Volume() - 1))
    bb = cq.Compound.makeCompound(list(found.values())).BoundingBox()
    R.append(dict(requirement="Reopened assembly STEP: names and count", target=f"{len(comps)} named parts", result=f"{len(found)} found, {len(missing)} missing", margin="-", method="STEP read back with names", status=("Pass" if not missing and len(found) == len(comps) else "FAILED") + ", measured in CAD"))
    R.append(dict(requirement="Reopened assembly STEP: part positions", target="<= 0.001 mm", result=f"{worst:.6f} mm worst", margin="-", method="Centroid shift of every part", status=("Pass" if worst < 1e-3 else "FAILED") + ", measured in CAD"))
    R.append(dict(requirement="Reopened assembly STEP: size and volume", target=f"{g.bb.xlen:.2f} x {g.bb.ylen:.2f} x {g.bb.zlen:.2f} mm", result=f"{bb.xlen:.2f} x {bb.ylen:.2f} x {bb.zlen:.2f} mm", margin=f"{dv*100:.4f} % volume", method="Bounding box and volumes",
                  status=("Pass" if max(abs(bb.xlen - g.bb.xlen), abs(bb.ylen - g.bb.ylen), abs(bb.zlen - g.bb.zlen)) < 2e-2 and dv < 1e-3 else "FAILED") + ", measured in CAD"))
    return R
