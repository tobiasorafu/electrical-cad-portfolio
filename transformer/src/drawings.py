"""Drawing set. Line views are hidden-line projections of the model, sections are real plane cuts, shaded views are rendered from its mesh."""
import math, textwrap
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch, Circle, Rectangle
import cadquery as cq
from cadquery import Vector, Location
import assemble as A, parts as K, tables as T
from params import TAG, WASH_T

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5, "pdf.fonttype": 42})
W, H = 420.0, 297.0
INK, DIM = "#1b2733", "#1f5fa8"


# ---------------------------------------------------------------- geometry to 2D
def hlr(shape, n, xd, hidden=False):
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    from OCP.BRepLib import BRepLib
    al = HLRBRep_Algo(); al.Add(shape.wrapped)
    al.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(*n), gp_Dir(*xd))))
    al.Update(); al.Hide()
    hs = HLRBRep_HLRToShape(al)
    def lines(comps):
        out = []
        for c in comps:
            if c is None or c.IsNull(): continue
            BRepLib.BuildCurves3d_s(c)
            for e in cq.Shape.cast(c).Edges():
                k = 2 if e.geomType() == "LINE" else 37
                out.append(np.array([(v.x, v.y) for v in e.positions(np.linspace(0, 1, k))]))
        return out
    vis = lines([hs.VCompound(), hs.OutLineVCompound()])
    return (vis, lines([hs.HCompound(), hs.OutLineHCompound()])) if hidden else (vis, [])


def ordered(wire):
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.TopAbs import TopAbs_REVERSED
    pts, ex = [], BRepTools_WireExplorer(wire.wrapped)
    while ex.More():
        e = cq.Edge(ex.Current())
        k = 2 if e.geomType() == "LINE" else 25
        q = [v.toTuple() for v in e.positions(np.linspace(0, 1, k))]
        if ex.Current().Orientation() == TopAbs_REVERSED: q = q[::-1]
        if pts and np.linalg.norm(np.subtract(pts[-1], q[0])) > np.linalg.norm(np.subtract(pts[-1], q[-1])): q = q[::-1]
        pts += q[:-1]; ex.Next()
    return pts


def cut(shape, base, n, ij):
    """Plane section as a list of matplotlib paths in the two chosen axes."""
    r = shape.intersect(cq.Face.makePlane(400, 400, Vector(*base), Vector(*n)))
    out = []
    for f in (r.Faces() if r else []):
        v, c = [], []
        for w in [f.outerWire()] + f.innerWires():
            p = [(q[ij[0]], q[ij[1]]) for q in ordered(w)]
            if len(p) < 3: continue
            v += p + [p[0]]; c += [MPath.MOVETO] + [MPath.LINETO] * (len(p) - 1) + [MPath.CLOSEPOLY]
        if v: out.append(MPath(v, c))
    return out


def render(comps, out, size=(1800, 1400), exploded=False, view=(1.0, -1.35, 0.8), up=(0, 0, 1), parallel=True, zoom=1.0, edges=True, want=None):
    """Shaded offscreen render. Returns image and, if asked, the 2D image position of named parts."""
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
    ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1)
    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.SetMultiSamples(8); win.SetSize(*size); win.AddRenderer(ren)
    cen = {}
    for c in comps:
        s = c.shape.moved(Location(Vector(*c.ex))) if exploded else c.shape
        b = s.BoundingBox(); cen[c.name] = b.center
        if exploded:                                 # balloon anchors on a visible surface, not on a hollow centre
            if c.grp in ("winding", "insulation"): cen[c.name] = Vector(b.xmax, 0, b.center.z)
            elif c.grp == "lead": cen[c.name] = sorted(s.Vertices(), key=lambda v: v.Z)[-1].Center()
            elif c.name.startswith("BOLT_") and "SLEEVE" not in c.name: cen[c.name] = Vector(b.center.x, b.ymin, b.center.z)
            elif "WASHER" in c.name: cen[c.name] = Vector(b.center.x, b.ymin, b.zmax - 0.8)
        pd = s.toVtkPolyData(0.03, 0.12, True)
        nf = vtk.vtkPolyDataNormals(); nf.SetInputData(pd); nf.SplittingOn(); nf.SetFeatureAngle(30)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(nf.GetOutputPort()); m.ScalarVisibilityOff()
        a = vtk.vtkActor(); a.SetMapper(m); q = a.GetProperty(); q.SetColor(*c.col)
        metal = any(k in c.mat for k in ("steel", "Steel", "Brass", "copper", "M400", "solder"))
        q.SetAmbient(0.28); q.SetDiffuse(0.75); q.SetSpecular(0.35 if metal else 0.08); q.SetSpecularPower(30)
        ren.AddActor(a)
        if edges:
            fe = vtk.vtkFeatureEdges(); fe.SetInputData(pd); fe.BoundaryEdgesOff(); fe.ManifoldEdgesOff(); fe.NonManifoldEdgesOff(); fe.FeatureEdgesOn(); fe.SetFeatureAngle(35); fe.ColoringOff()
            em = vtk.vtkPolyDataMapper(); em.SetInputConnection(fe.GetOutputPort()); em.ScalarVisibilityOff()
            em.SetResolveCoincidentTopologyToPolygonOffset()
            ea = vtk.vtkActor(); ea.SetMapper(em); ea.GetProperty().SetColor(0.08, 0.1, 0.13); ea.GetProperty().SetLineWidth(1.3); ren.AddActor(ea)
    cam = ren.GetActiveCamera(); cam.SetFocalPoint(0, 0, 0); cam.SetPosition(*view); cam.SetViewUp(*up)
    if parallel: cam.ParallelProjectionOn()
    ren.ResetCamera(); cam.Zoom(zoom)
    win.Render()
    f = vtk.vtkWindowToImageFilter(); f.SetInput(win); f.ReadFrontBufferOff(); f.Update()
    im = f.GetOutput(); d = im.GetDimensions()
    arr = vtk_to_numpy(im.GetPointData().GetScalars()).reshape(d[1], d[0], -1)[::-1].copy()
    pos = {}
    for n in want or []:
        co = vtk.vtkCoordinate(); co.SetCoordinateSystemToWorld(); co.SetValue(*cen[n].toTuple())
        x, y = co.GetComputedDoubleDisplayValue(ren); pos[n] = (x, size[1] - y)
    win.Finalize()
    if out: plt.imsave(out, arr[:, :, :3])
    return arr[:, :, :3], pos


# ---------------------------------------------------------------- sheet helpers
class Sheet:
    def __init__(s, no, title, of, p):
        s.f = plt.figure(figsize=(W / 25.4, H / 25.4))
        s.a = s.f.add_axes([0, 0, 1, 1]); s.a.set_xlim(0, W); s.a.set_ylim(0, H); s.a.axis("off")
        s.a.add_patch(Rectangle((8, 8), W - 16, H - 16, fill=False, lw=0.9, ec=INK))
        s.a.add_patch(Rectangle((W - 178, 8), 170, 17, fill=False, lw=0.9, ec=INK))
        s.a.text(W - 174, 18.5, f"TX-000  EI 66 step-down transformer, {p.S2:.0f} VA, {p.V1:.0f} V / {p.V2:.0f} V, {p.f:.0f} Hz", fontsize=8, va="center", weight="bold")
        s.a.text(W - 174, 12.2, title, fontsize=8, va="center"); s.a.text(W - 12, 12.2, f"Sheet {no} of {of}", fontsize=8, va="center", ha="right")
        s.a.text(12, 11, "Dimensions in mm. Views generated from the CAD model. Preliminary study: not tested, not certified. Extra-low-voltage AC only.", fontsize=6.8, va="bottom", color="#444")

    def view(s, cx, cy, w, h, scale, ox=0.0, oy=0.0, title=None, ty=None):
        """Axes whose data unit is a model millimetre drawn at the given scale, centred on model point (ox, oy)."""
        a = s.f.add_axes([(cx - w / 2) / W, (cy - h / 2) / H, w / W, h / H]); a.set_xlim(ox - w / 2 / scale, ox + w / 2 / scale); a.set_ylim(oy - h / 2 / scale, oy + h / 2 / scale); a.axis("off")
        a.sc = scale; a.patch.set_alpha(0)
        if title: s.a.text(cx, ty if ty is not None else cy + h / 2 + 2, title + f"   scale {sc(scale)}", ha="center", fontsize=8.5, weight="bold")
        return a

    def img(s, arr, cx, cy, w, h, crop=True):
        if crop: arr, off = trim(arr)
        else: off = (0, 0)
        ih, iw = arr.shape[:2]; k = min(w / iw, h / ih); ww, hh = iw * k, ih * k
        a = s.f.add_axes([(cx - ww / 2) / W, (cy - hh / 2) / H, ww / W, hh / H]); a.imshow(arr, interpolation="lanczos"); a.axis("off")
        return lambda x, y: (cx - ww / 2 + (x - off[0]) * k, cy + hh / 2 - (y - off[1]) * k)

    def table(s, x, y, widths, head, rows, fs=6.6, lh=3.1, title=None, pad=1.2):
        if title: s.a.text(x, y + 2, title, fontsize=8.5, weight="bold"); 
        y0 = y
        def line(cells, yy, bold=False, fill=None):
            wr = [textwrap.wrap(str(c), max(3, int(w / (fs * 0.2)))) or [""] for c, w in zip(cells, widths)]
            hh = max(map(len, wr)) * lh + pad
            if fill: s.a.add_patch(Rectangle((x, yy - hh), sum(widths), hh, fc=fill, ec="none"))
            xx = x
            for t, w in zip(wr, widths):
                for i, q in enumerate(t): s.a.text(xx + 1, yy - pad / 2 - (i + 0.5) * lh, q, fontsize=fs, va="center", weight="bold" if bold else "normal", color="#b3261e" if q.startswith("FAILED") else INK)
                xx += w
            s.a.plot([x, x + sum(widths)], [yy - hh] * 2, lw=0.3, color="#9aa5b1")
            return yy - hh
        y = line(head, y, True, "#e3e9ef")
        for r in rows: y = line(r, y)
        return y

    def para(s, x, y, text, width, fs=7.2, lh=3.7, bullet=False):
        for t in text:
            for i, q in enumerate(textwrap.wrap(t, int(width / (fs * 0.19)))):
                s.a.text(x + (3 if bullet else 0), y, q, fontsize=fs, va="top")
                if bullet and i == 0: s.a.text(x, y, "•", fontsize=fs, va="top")
                y -= lh
            y -= 0.8
        return y


def sc(v): return f"{v:g}:1" if v >= 1 else f"1:{1/v:g}"
def trim(a):
    m = (a < 250).any(axis=2); ys, xs = np.where(m.any(1))[0], np.where(m.any(0))[0]
    y0, y1, x0, x1 = max(ys[0] - 6, 0), ys[-1] + 7, max(xs[0] - 6, 0), xs[-1] + 7
    return a[y0:y1, x0:x1], (x0, y0)
def draw(a, ln, lw=0.55, hid=None):
    a.add_collection(LineCollection(ln, colors=INK, linewidths=lw, capstyle="round"))
    if hid: a.add_collection(LineCollection(hid, colors="#7d8894", linewidths=0.3, linestyles=(0, (4, 3))))


def dim(a, p0, p1, off, text, axis="h", fs=7, ext=True, shift=0.0, bg=False):
    """Linear dimension. axis h: horizontal measure with the line at Y = off; v: vertical measure with the line at X = off."""
    u = 1 / a.sc
    horiz = axis == "h"
    bb = dict(boxstyle="square,pad=0.15", fc="white", ec="none") if bg else None
    q0, q1 = ((p0[0], off), (p1[0], off)) if horiz else ((off, p0[1]), (off, p1[1]))
    if ext:
        for p, q in ((p0, q0), (p1, q1)):
            d = np.sign((q[1] - p[1]) if horiz else (q[0] - p[0])) or 1
            e = ((p[0], p[1] + d * 0.8 * u), (q[0], q[1] + d * 1.2 * u)) if horiz else ((p[0] + d * 0.8 * u, p[1]), (q[0] + d * 1.2 * u, q[1]))
            a.plot([e[0][0], e[1][0]], [e[0][1], e[1][1]], color=DIM, lw=0.35, clip_on=False)
    L = abs((p1[0] - p0[0]) if horiz else (p1[1] - p0[1])) / u
    small = L < 8
    lo, hi = sorted((q0, q1))
    arrow = dict(arrowstyle="-|>,head_length=0.28,head_width=0.09", color=DIM, lw=0.45, shrinkA=0, shrinkB=0)
    if not small:
        a.annotate("", lo, hi, arrowprops=arrow, annotation_clip=False); a.annotate("", hi, lo, arrowprops=arrow, annotation_clip=False)
    else:
        for q, sg in ((lo, -1), (hi, 1)):
            t = (q[0] + sg * 5 * u, q[1]) if horiz else (q[0], q[1] + sg * 5 * u)
            a.annotate("", q, t, arrowprops=arrow, annotation_clip=False)
    mx, my = (q0[0] + q1[0]) / 2, (q0[1] + q1[1]) / 2
    if horiz:
        if small and L < len(text) * 1.35: mx = hi[0] + (5.5 + len(text) * 0.72) * u
        a.text(mx + shift, my + 0.7 * u, text, ha="center", va="bottom", fontsize=fs, color=DIM, clip_on=False, bbox=bb)
    else:
        if small and L < len(text) * 1.35: my = hi[1] + (5.5 + len(text) * 0.72) * u
        a.text(mx - 0.7 * u, my + shift, text, ha="right", va="center", rotation=90, fontsize=fs, color=DIM, clip_on=False, bbox=bb)


def note(a, p, q, text, ha="left", fs=7):
    a.annotate(text, p, q, fontsize=fs, color=DIM, ha=ha, va="center", annotation_clip=False, arrowprops=dict(arrowstyle="-|>,head_length=0.28,head_width=0.09", color=DIM, lw=0.45, shrinkA=1, shrinkB=0))


HATCH = {"CORE_STACK": "////", "BOBBIN": "\\\\\\\\"}
def section(a, comps, base, n, ij, lw=0.4, hatch=True):
    for c in comps:
        for pa in cut(c.shape, base, n, ij):
            fc = tuple(0.45 + 0.55 * v for v in c.col) if c.name in HATCH else c.col
            a.add_patch(PathPatch(pa, fc=fc, ec=INK, lw=lw, hatch=HATCH.get(c.name) if hatch else None))


def turns(a, p, g, w, side=1, base=0.0):
    """Individual turns drawn from the winding schedule, inside the CAD pack."""
    for r in w.rows:
        x = side * (base + r.delta)
        top = r.layer % 2 == 1
        for k in range(r.turns):
            z = w.height / 2 - (k + 0.5) * w.pitch
            z = z if top else -z
            a.add_patch(Circle((x, z), w.od / 2, fc="#f7e6c8", ec=INK, lw=0.15)); a.add_patch(Circle((x, z), w.d / 2, fc="#b5561f" if w is g.w1 else "#d9853b", ec="none"))


# ---------------------------------------------------------------- the set
FRONT, SIDE, TOP = ((0, -1, 0), (1, 0, 0)), ((1, 0, 0), (0, 1, 0)), ((0, 0, 1), (1, 0, 0))
OF = 11

def make(p, g, comps, leads, R, tabs, outdir, log=print):
    by = {c.name: c for c in comps}
    whole = cq.Compound.makeCompound([c.shape for c in comps])
    total = sum(c.mass for c in comps)
    bb = whole.BoundingBox()
    pdf = PdfPages(outdir / "TX-000_drawings.pdf")
    n = [0]
    def new(title): n[0] += 1; log(f"  sheet {n[0]}: {title}"); return Sheet(n[0], title, OF, p)
    def save(s): pdf.savefig(s.f); s.f.savefig(outdir / f"sheet_{n[0]:02d}.png", dpi=130); plt.close(s.f)

    # 1 ---------------------------------------------------------------- specification
    s = new("Specification")
    arr, _ = render(comps, outdir / "assembly_isometric.png", (2000, 1600))
    s.img(arr, 113, 165, 190, 215)
    s.a.text(113, 280, "Assembled isometric view", ha="center", fontsize=9.5, weight="bold")
    sp = [["Type", "Dry, open-frame, single-phase step-down, two separate windings"], ["Primary / secondary", f"{p.V1:.0f} V / {p.V2:.0f} V RMS at rated load, {p.f:.0f} Hz"], ["Rating and duty", f"{p.S2:.0f} VA, pf {p.pf} lagging ({p.S2*p.pf:.0f} W), continuous"],
          ["Input range checked", f"up to {p.V1*p.V1_max_factor:.1f} V together with {p.f_min} Hz"], ["Ambient", f"{p.T_amb:.0f} degC"], ["Core", f"EI 66, {p.n_sheets} layers of 0.50 mm M400-50A, stack {g.stack:.2f} mm, net area {g.A_net:.0f} mm2"],
          ["Primary", f"{g.w1.N} turns, {p.d1:.2f} mm grade 2, {g.w1.layers} layers"], ["Secondary", f"{g.w2.N} turns, {p.d2:.2f} mm grade 2, {g.w2.layers} layers"], ["Peak flux density", f"{g.B_nom:.2f} T nominal, {g.B_max:.2f} T worst input"],
          ["Currents, predicted", f"primary {g.I1:.2f} A, secondary {g.I2:.2f} A, no-load {g.I0*1000:.0f} mA"], ["Secondary voltage, predicted", f"{g.V2_nl:.2f} V no load, {g.V2_load:.2f} V at rated load"], ["Losses, predicted", f"copper {g.P_cu:.2f} W, core {g.P_core:.2f} W"],
          ["Efficiency, conditional", f"{g.eff:.0f} % on the stated loss assumptions"], ["Overall size", f"{bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm (W x D x H)"], ["Mounting", f"4 x M4 on {p.hole_x:.0f} x {2*(g.stack/2+p.t_sheet+p.foot_hole):.1f} mm"],
          ["Mass from the CAD model", f"{total*1000:.0f} g (steel {g.m_core*1000:.0f}, copper {g.m_cu*1000:.0f}); mounting screws excluded"]]
    y = s.table(222, 276, [48, 138], ["Item", "Value"], sp, fs=8, lh=4.2, title="Specification", pad=1.8)
    y -= 7; s.a.text(222, y, "Principal assumptions", fontsize=8.5, weight="bold"); y -= 3
    y = s.para(222, y, [f"Copper at {p.T_cu:.0f} degC mean. The rough surface rise of {g.dT_lo:.0f} to {g.dT_hi:.0f} K over {p.T_amb:.0f} degC is consistent with that but is not a thermal proof.",
        f"Stacking factor {p.ks}, joint gap {p.g_joint} mm and core-loss building factor {p.k_build} are engineering assumptions. The steel loss curve is typical Epstein data, not guaranteed values.",
        "The EI 66 outline is a catalogue part. The bobbin is designed here, not a catalogue bobbin.",
        f"{p.S2:.0f} VA at {g.B_nom:.2f} T gives about {p.S2/(g.A_net/100):.1f} VA per cm2 of limb. That is modest for EI 66 and leaves room for insulation. Input at or below 52.8 V keeps the study in low-voltage AC."], 186, fs=8, lh=4.3, bullet=True)
    save(s)

    # 2 ---------------------------------------------------------------- general arrangement
    s = new("General arrangement")
    k = 1.5
    vf, _ = hlr(whole, *FRONT); vs, _ = hlr(whole, *SIDE); vt, _ = hlr(whole, *TOP)
    ym = g.stack / 2 + p.t_sheet + p.foot_hole
    a = s.view(105, 208, 150, 118, k, 0, -1, "Front view (primary side)", 274); draw(a, vf)
    dim(a, (-p.a / 2, -27.5), (p.a / 2, -27.5), -36, f"{p.a:.1f}"); dim(a, (-33, bb.zmin), (-33, bb.zmax), -42, f"{bb.zlen:.1f}", "v")
    dim(a, (p.hole_x / 2, -g.hole_z / 2), (p.hole_x / 2, g.hole_z / 2), 42, f"{g.hole_z:.1f}", "v"); dim(a, (-p.hole_x / 2, g.hole_z / 2), (p.hole_x / 2, g.hole_z / 2), 33, f"{p.hole_x:.1f}")
    a = s.view(290, 208, 170, 118, k, 0, -1, "Right side view", 274); draw(a, vs)
    dim(a, (bb.ymin, bb.zmin), (bb.ymax, bb.zmin), -40, f"{bb.ylen:.1f}"); dim(a, (-g.stack / 2, 27.5), (g.stack / 2, 27.5), 33, f"stack {g.stack:.2f}")
    dim(a, (bb.ymax, bb.zmin), (bb.ymax, TAG['sh_h'] + TAG['blade_l'] + g.Lb / 2), 44, f"{TAG['sh_h']+TAG['blade_l']+g.Lb/2-bb.zmin:.1f}", "v")
    a.text(-34, 30, "P", fontsize=9, weight="bold", ha="center"); a.text(34, 30, "S", fontsize=9, weight="bold", ha="center")
    a = s.view(105, 84, 150, 120, k, 0, 0, "Top view", 144.5); draw(a, vt)
    dim(a, (-p.hole_x / 2, -ym), (p.hole_x / 2, -ym), -40, f"{p.hole_x:.1f}"); dim(a, (p.hole_x / 2, -ym), (p.hole_x / 2, ym), 42, f"{2*ym:.2f}", "v")
    for l in leads: a.text(l['x'], l['side'] * (bb.ymax + 3), l['name'], fontsize=9, weight="bold", ha="center", va="center", color="#8a1c1c" if l['side'] < 0 else "#1b3f8a")
    a = s.view(262, 88, 110, 100, 1.2, 0, 0, "Mounting footprint (panel, from above)", 144.5)
    a.add_patch(Rectangle((-33, bb.ymin), 66, bb.ylen, fill=False, ec="#7d8894", lw=0.5, ls="--"))
    for sx in (-1, 1):
        for sy in (-1, 1):
            a.add_patch(Circle((sx * p.hole_x / 2, sy * ym), p.mount_d / 2, fill=False, ec=INK, lw=0.7)); a.plot([sx * p.hole_x / 2 - 4, sx * p.hole_x / 2 + 4], [sy * ym] * 2, color="#7d8894", lw=0.3); a.plot([sx * p.hole_x / 2] * 2, [sy * ym - 4, sy * ym + 4], color="#7d8894", lw=0.3)
    dim(a, (-p.hole_x / 2, -ym), (p.hole_x / 2, -ym), -40, f"{p.hole_x:.1f}"); dim(a, (p.hole_x / 2, -ym), (p.hole_x / 2, ym), 41, f"{2*ym:.2f}", "v"); note(a, (-p.hole_x / 2, ym - 2.3), (-16, 8), f"4 x Ø{p.mount_d}", "left")
    s.table(330, 140, [34, 42], ["Terminal", "Connection"], [["P1 (dot)", f"Primary start, inner layer, {p.V1:.0f} V AC"], ["P2", "Primary finish"], ["S1 (dot)", f"Secondary start, {p.V2:.0f} V AC"], ["S2", "Secondary finish"]], title="Terminal identification")
    s.para(330, 106, ["Dots mark like polarity. They hold only if both windings start at the top flange and are wound in the same rotation sense, as the winding schedule requires. Confirm by test.", "Core and clamps are isolated from the bolts and have no bonding terminal. The equipment designer decides whether to bond them."], 76, fs=6.8, lh=3.4)
    save(s)

    # 3 ---------------------------------------------------------------- exploded
    s = new("Exploded view and bill of materials")
    ball = ["CORE_STACK", "BOBBIN", "WINDING_PRIMARY", "WINDING_SECONDARY", "MARGIN_PRI_TOP", "MARGIN_SEC_TOP", "BARRIER", "OUTER_WRAP", "LEVELLING_PRI", "LEVELLING_SEC", "LEAD_P1", "LEAD_P2", "LEAD_S1", "LEAD_S2",
            "SLEEVE_P1", "SLEEVE_P2", "SLEEVE_S1", "SLEEVE_S2",
            "TERMINAL_P1", "TERMINAL_S1", "SOLDER_P1", "SOLDER_S1", "SHEET_UPPER_FRONT", "BRACKET_FRONT", "CLAMP_BAR_FRONT", "BOLT_SLEEVE_2", "INS_WASHER_F2", "WASHER_F2", "BOLT_2", "NUT_4"]
    ball = [b for b in ball if b in by]
    size = (2400, 2600)
    arr, pos = render(comps, outdir / "assembly_exploded.png", size, exploded=True, view=(1.3, -1.0, 0.55), want=ball)
    to = s.img(arr, 112, 151, 176, 250)
    pts = sorted([(to(*pos[b]), by[b].pn) for b in ball], key=lambda q: -q[0][1])
    left, right = [q for q in pts if q[0][0] < 100], [q for q in pts if q[0][0] >= 100]
    for side, xs in ((left, 18), (right, 206)):
        ys = [q[0][1] for q in side]
        for _ in range(400):
            for i in range(len(ys) - 1):
                if ys[i] - ys[i + 1] < 10.5: m = (10.5 - (ys[i] - ys[i + 1])) / 2; ys[i] += m; ys[i + 1] -= m
            ys = [min(max(v, 33), 276) for v in ys]
        for (q, pn), yy in zip(side, ys):
            s.f.axes[0].set_zorder(5); s.a.patch.set_alpha(0)
            s.a.plot([q[0], xs], [q[1], yy], color=INK, lw=0.35); s.a.plot(*q, "o", ms=1.8, color=INK)
            s.a.add_patch(Circle((xs, yy), 5, fc="white", ec=INK, lw=0.7, zorder=6)); s.a.text(xs, yy, "100*" if pn == "TX-100" else pn[3:], ha="center", va="center", fontsize=6.6, weight="bold", zorder=7)
    b = tabs["bom"]
    s.table(220, 278, [13, 70, 9, 62, 17, 18], ["Item", "Description", "Qty", "Material", "Source", "Mass (g)"], [[r[0][3:]] + r[1:] for r in b[2]], fs=6.9, lh=3.3, title="Bill of materials. Balloon number = part number TX-nnn", pad=1.7)
    s.a.text(220, 30, "* 100 is the core stack: parts 101 and 102 interleaved one by one (sheet 5).", fontsize=6.8)
    save(s)

    # 4 ---------------------------------------------------------------- winding section
    s = new("Winding cross-section")
    k = 6.2
    x0, x1 = 9.2, 23.8
    a = s.view(90, 152, (x1 - x0) * k, 37.6 * k, k, (x0 + x1) / 2, 0, None)
    vis = [c for c in comps if c.grp in ("core", "bobbin", "insulation")]
    section(a, vis, (0, 0, 0), (0, 1, 0), (0, 2), 0.35)
    for nm in ("WINDING_PRIMARY", "WINDING_SECONDARY"):
        for pa in cut(by[nm].shape, (0, 0, 0), (0, 1, 0), (0, 2)): a.add_patch(PathPatch(pa, fc="#fdf3df", ec=INK, lw=0.5))
    turns(a, p, g, g.w1, 1, g.bx / 2); turns(a, p, g, g.w2, 1, g.bx / 2)
    s.a.text(105, 283.5, f"Right window, cut at Y = 0   scale {k}:1", ha="center", fontsize=8.5, weight="bold")
    s.a.text(105, 279.5, "Circles are the scheduled turns. Outlines are the CAD solids.", ha="center", fontsize=7.2)
    x = p.d / 2
    for i, (nme, v) in enumerate(g.chain):
        m = x + v / 2
        a.add_patch(Circle((m, (i % 2) * 2.2), 0.42, fc="white", ec=DIM, lw=0.6, zorder=9)); a.text(m, (i % 2) * 2.2, str(i + 1), fontsize=6.8, ha="center", va="center", color=DIM, zorder=10)
        x += v
    xf = p.d / 2 + p.win
    dim(a, (p.d / 2, p.c / 2), (xf, p.c / 2), 17.6, f"window {p.win:.1f}", fs=7.5, ext=False, bg=True)
    dim(a, (xf - 0.6, -p.c / 2), (xf - 0.6, p.c / 2), 30.6, f"window {p.c:.1f}", "v", 7.5); dim(a, (xf - 2, -g.L_fl / 2), (xf - 2, g.L_fl / 2), 28.3, f"between flanges {g.L_fl:.1f}", "v", 7.5); dim(a, (xf - 2, -g.L_use / 2), (xf - 2, g.L_use / 2), 26, f"usable {g.L_use:.1f}", "v", 7.5)
    xs = p.d / 2 + sum(v for _, v in g.chain[:-1])
    dim(a, (xs, -9), (xf, -9), -9, f"{g.free:.2f}", fs=7.5, ext=False); a.text((xs + xf) / 2, -10, f"({g.free_cons:.2f}\nworst)", ha="center", va="top", fontsize=6.6, color=DIM)
    f = tabs["fit"]
    rows = [[str(i + 1), r[0], r[1], r[2], r[3]] for i, r in enumerate(f[2][:7])] + [["", r[0], r[1], r[2], r[3]] for r in f[2][7:]]
    y = s.table(222, 276, [8, 88, 30, 28, 28], ["No.", "Zone, from the limb outwards", "Thickness", "From X", "To X"], rows, fs=7.2, lh=3.5, title="Radial stack-up and fit", pad=1.5)
    k = 1.25
    a = s.view(270, 70, 92, 92, k, 0, 0, "Transverse cut, Z = 0", 117); section(a, [c for c in comps if c.grp != "hardware" and c.grp != "clamp"], (0, 0, 0), (0, 0, 1), (0, 1), 0.3)
    ox, oy = g.bx / 2 + g.build, g.by / 2 + g.build
    dim(a, (-ox, -oy), (ox, -oy), -27, f"{2*ox:.2f}", fs=6.6); dim(a, (-ox, -oy), (-ox, oy), -36.5, f"{2*oy:.2f}", "v", 6.6)
    if not leads[1]["top"]: note(a, (leads[1]["pts"][2][0] + 0.7, leads[1]["pts"][2][1]), (22, -22.5), "P2 lead", fs=6.6)
    a = s.view(363, 70, 92, 92, k, 0, 0, "Full cut, Y = 0", 117); section(a, comps, (0, 0, 0), (0, 1, 0), (0, 2), 0.25)
    save(s)

    # 5 ---------------------------------------------------------------- laminations
    s = new("Laminations and interleaving")
    E, I = K.lam_E(p, g), K.lam_I(p, g)
    k = 1.7
    a = s.view(88, 200, 150, 128, k, 0, -5, "TX-101 E lamination", 274); draw(a, hlr(E, *FRONT)[0], 0.8)
    zb, zt = -g.H / 2, g.H / 2 - p.yoke
    dim(a, (-33, zb), (33, zb), -38, f"{p.a:.1f} ±0.10"); dim(a, (-33, zb), (-33, zt), -39, f"{p.b:.1f} ±0.10", "v"); dim(a, (-p.d / 2, zt), (p.d / 2, zt), 21, f"{p.d:.1f} ±0.05")
    dim(a, (p.d / 2, zt), (p.d / 2 + p.win, zt), 21, f"{p.win:.1f}"); dim(a, (22, zt), (33, zt), 27, f"{p.yoke:.1f}"); dim(a, (16, zb + p.yoke), (16, zt), 17.5, f"{p.c:.1f} ±0.10", "v", ext=False)
    dim(a, (-p.hole_x / 2, zb + 5.5), (p.hole_x / 2, zb + 5.5), -32.5, f"{p.hole_x:.1f} ±0.10"); dim(a, (p.hole_x / 2, zb), (p.hole_x / 2, zb + 5.5), 38, f"{p.yoke/2:.1f}", "v"); note(a, (-p.hole_x / 2 + 1.9, zb + 6.6), (-9, zb + 16), f"2 x Ø{p.hole_d}")
    a = s.view(88, 95, 150, 52, k, 0, g.hole_z / 2, "TX-102 I lamination", 121); draw(a, hlr(I, *FRONT)[0], 0.8)
    dim(a, (-33, zt), (33, zt), 10, f"{p.a:.1f} ±0.10"); dim(a, (-33, zt), (-33, zt + p.yoke), -38, f"{p.yoke:.1f}", "v"); dim(a, (-p.hole_x / 2, 22), (p.hole_x / 2, 22), 31, f"{p.hole_x:.1f} ±0.10"); note(a, (p.hole_x / 2 + 1, 24), (38, 31), f"2 x Ø{p.hole_d}", "left")
    s.para(20, 62, [f"Material M400-50A, {p.t_lam:.2f} mm, insulating coating both sides, burr side all facing one way. Make-up: {p.n_sheets} E and {p.n_sheets} I, interleaved 1 x 1.",
                    f"Physical stack {p.n_sheets} x {p.t_lam:.2f} / {p.ks} = {g.stack:.2f} mm. Steel depth {p.n_sheets} x {p.t_lam:.2f} = {g.steel_depth:.1f} mm. Net limb area {g.A_net:.0f} mm2 against {g.A_gross:.0f} mm2 gross.",
                    "Outline from the Waasner catalogue. Tolerances shown are proposals to be agreed with the supplier."], 140)
    from types import SimpleNamespace as NS
    lam = A.lam_stack(p, g, 4)
    cc = [NS(name=nm, shape=sh.moved(Location(Vector(0, i // 2 * 16, 0)) * lo), ex=(0, 0, 0), col=co, mat="steel") for i, (nm, sh, lo, co) in enumerate(lam)]
    arr, _ = render(cc, outdir / "lamination_detail.png", (2000, 1400), view=(1.2, -1.3, 0.6)); s.img(arr, 295, 208, 210, 122)
    s.a.text(295, 277, "Layers 1 to 4, spread apart along the stack. Blue = I pieces: top, bottom, top, bottom", ha="center", fontsize=8.5, weight="bold")
    for j, (cx, t) in enumerate(((228, "Layer 1 (odd): E up, joint at the top"), (308, "Layer 2 (even): turned 180°, joint at the bottom"))):
        a = s.view(cx, 100, 74, 62, 1.0, 0, 0); 
        for i in (2 * j, 2 * j + 1): draw(a, hlr(lam[i][1].moved(lam[i][2]), *FRONT)[0], 0.8)
        z = (16.5 if j == 0 else -16.5); a.plot([-33, 33], [z, z], color="#c0392b", lw=1.4); s.a.text(cx, 134, t, ha="center", fontsize=7.4, weight="bold")
    a = s.view(374, 100, 54, 62, 14, 1.05, 16.5)
    from matplotlib.patches import Rectangle as Rc
    for i in range(4):
        y0 = i * g.pitch_lam; up = i % 2 == 0
        a.add_patch(Rc((y0, 14.6), p.t_lam, 3.8, fc="#c9d0d8" if up else "#aab4bf", ec=INK, lw=0.6))
        a.add_patch(Rc((y0, 16.5 if up else 14.6), p.t_lam, 1.9 if up else 3.8, fc="#7ea0c4" if up else "#aab4bf", ec=INK, lw=0.6))
        if up: a.plot([y0, y0 + p.t_lam], [16.5] * 2, color="#c0392b", lw=1.6)
        a.text(y0 + .25, 18.55, str(i + 1), ha="center", fontsize=7)
    dim(a, (0, 14.6), (g.pitch_lam, 14.6), 14.35, f"pitch {g.pitch_lam:.3f}", fs=6.8, ext=False)
    s.a.text(374, 134, "Section at top joint   14:1", ha="center", fontsize=7.4, weight="bold")
    s.para(200, 60, ["Red lines are the E to I butt joints. Each joint is bridged by solid steel in the layers on both sides, which is why the sheets are alternated. Local flux in the bridging sheets is higher than the average and is not calculated here."], 190)
    save(s)

    # 6 ---------------------------------------------------------------- bobbin
    s = new("TX-200 bobbin")
    B = by["BOBBIN"].shape; k = 1.7
    ex, ey = g.bx / 2 + g.fl_over, g.by / 2 + g.fl_over + p.shelf
    a = s.view(95, 207, 150, 110, k, 0, 0, "Front view", 273); v, hd = hlr(B, *FRONT, hidden=True); draw(a, v, 0.6, hd)
    dim(a, (-ex, -16.25), (ex, -16.25), -24, f"{2*ex:.2f} 0/-0.15"); dim(a, (-ex, -16.25), (-ex, 16.25), -30, f"{g.Lb:.2f} 0/-0.15", "v"); dim(a, (ex, -15.25), (ex, 15.25), 30, f"{g.L_fl:.2f} ±0.10", "v")
    dim(a, (-g.bx / 2, -16.25), (g.bx / 2, -16.25), -29.5, f"barrel {g.bx:.2f} ±0.10")
    a = s.view(270, 207, 170, 110, k, 0, 0, "Section at X = 0", 273); section(a, [by["BOBBIN"]], (0, 0, 0), (1, 0, 0), (1, 2), 0.5)
    dim(a, (-g.stack / 2 - p.clr_y, -16.25), (g.stack / 2 + p.clr_y, -16.25), -22, f"bore {g.stack+2*p.clr_y:.2f} +0.15/0"); dim(a, (-g.by / 2, -16.25), (g.by / 2, -16.25), -28, f"barrel {g.by:.2f} ±0.10")
    dim(a, (-ey, 16.25), (ey, 16.25), 24, f"{2*ey:.2f}"); dim(a, (ey, 14.25), (ey, 16.25), 35, f"{p.t_shelf:.1f}", "v"); dim(a, (-g.by / 2, 0), (-g.by / 2 + p.wall, 0), 0, f"wall {p.wall:.1f}", ext=False)
    a = s.view(95, 88, 150, 112, k, 0, 0, "Top view", 147); v, _ = hlr(B, *TOP); draw(a, v, 0.6)
    bx2 = p.d / 2 + p.clr_x
    dim(a, (-bx2, -5), (bx2, -5), -1, f"bore {2*bx2:.2f} +0.10/-0.05", ext=False); dim(a, (-p.x_term, -ey), (p.x_term, -ey), -35, f"{2*p.x_term:.1f}"); dim(a, (ex, -ey), (ex, ey), 31, f"{2*ey:.2f}", "v")
    note(a, (-ex + 3, -ey + 1.2), (-38, -20), "key corner\nat P1", "center", 6.6)
    rs = p.d1 / 2 + p.slv_gap + p.slv_wall1
    a = s.view(250, 96, 112, 74, 2.5, 0, -g.by / 2 - 8, "Detail: front shelf, top view", 137); draw(a, hlr(B, *TOP)[0], 0.7)
    tw, tt = TAG['tail_w'] / 2 + 0.1, TAG['t'] / 2 + 0.1; yt = leads[0]['ytag']; y1 = leads[0]['y']
    dim(a, (p.x_term - tw, yt), (p.x_term + tw, yt), yt + 3.5, f"{2*tw:.1f}", fs=6.8); dim(a, (p.x_term + tw, yt - tt), (p.x_term + tw, yt + tt), p.x_term + 7, f"{2*tt:.1f}", "v", 6.8)
    dim(a, (-p.x_term - rs - .15, y1 - 5), (-p.x_term + rs + .15, y1 - 5), y1 - 5, f"{2*(rs+.15):.1f}", fs=6.8, ext=False)
    arr, _ = render([by["BOBBIN"]], None, (1300, 1100), view=(1.1, -1.5, 1.0)); s.img(arr, 357, 100, 92, 84); s.a.text(357, 146, "Shaded view", ha="center", fontsize=8.5, weight="bold")
    s.table(195, 41, [50, 60], ["Feature", "Value"], [["Outside corner radius, bore corner", f"R{p.r_barrel}, sharp; wall at corner {g.corner_wall:.2f}"], ["Locating ribs", f"4 in bore, {p.rib} high, crush to fit"]], fs=6.4, lh=2.9)
    s.table(308, 48, [40, 60], ["Feature", "Value"], [["Lead slots", f"primary {2*(rs+.15):.1f} wide, secondary {2*(p.d2/2+p.slv_gap+p.slv_wall2+.15):.1f} wide"], ["Material", "PA66-GF30, flame-retardant, machined or moulded"]], fs=6.4, lh=2.9)
    save(s)

    # 7 ---------------------------------------------------------------- clamps
    s = new("Clamps, fasteners and terminals")
    br, ba = by["BRACKET_BACK"].local, K.bar(p, g); k = 1.5; w = K.clamp_w(p)
    a = s.view(75, 232, 130, 60, k, 0, 2, "TX-502 bracket, face view", 273); draw(a, hlr(br, (0, 1, 0), (-1, 0, 0))[0], 0.7)
    dim(a, (-33, -1.5), (33, -1.5), -8, f"{p.a:.1f}"); dim(a, (-p.hole_x / 2, 5.5), (p.hole_x / 2, 5.5), 14, f"{p.hole_x:.1f} ±0.15"); dim(a, (-33, -1.5), (-33, w), -37, f"{w+1.5:.1f}", "v"); dim(a, (33, 0), (33, p.yoke / 2), 38, f"{p.yoke/2:.1f}", "v")
    a = s.view(75, 165, 130, 62, k, 0, 11, "Bracket from above", 202); draw(a, hlr(br, *TOP)[0], 0.7)
    dim(a, (33, 0), (33, p.foot), 41, f"{p.foot:.1f}", "v"); dim(a, (-33, 0), (-33, p.foot_hole), -37, f"{p.foot_hole:.1f}", "v"); dim(a, (-p.hole_x / 2, p.foot_hole), (p.hole_x / 2, p.foot_hole), 26, f"{p.hole_x:.1f} ±0.15"); note(a, (p.hole_x / 2 - 2.2, p.foot_hole - 1), (8, 8), f"2 x slot {p.mount_d} x {p.mount_l}", "right")
    a = s.view(170, 232, 52, 60, k, 11, 2, "End view", 273); draw(a, hlr(br, *SIDE)[0], 0.7); dim(a, (0, w), (p.t_clamp, w), 13, f"t {p.t_clamp}"); note(a, (1.8, 0.3), (9, 6), f"inside R{p.r_bend}")
    a = s.view(75, 108, 130, 40, k, 0, 4.5, "TX-503 clamp bar (1.5) and TX-501 sheet (0.25)", 131); draw(a, hlr(ba, (0, 1, 0), (-1, 0, 0))[0], 0.7)
    dim(a, (-33, 0), (33, 0), -6, f"{p.a:.1f}"); dim(a, (-33, 0), (-33, w), -37, f"{w:.1f}", "v"); note(a, (-p.hole_x / 2 + 2, 6.4), (-12, 4.5), f"2 x Ø{p.hole_d} on {p.hole_x:.1f}")
    k = 5; y0 = g.grip / 2; zc = -g.hole_z / 2
    a = s.view(306, 228, 204, 66, k, (g.bolt_L - g.grip - 3) / 2, zc, None)
    section(a, [c for c in comps if c.grp in ("core", "clamp", "hardware")], (p.hole_x / 2, 0, 0), (1, 0, 0), (1, 2), 0.5)
    s.a.text(306, 278, f"Fastener section at X = {p.hole_x/2:.1f}, lower bolt   scale {k}:1", ha="center", fontsize=8.5, weight="bold")
    dim(a, (-y0, zc), (y0, zc), zc + 7.6, f"grip {g.grip:.2f}", ext=False, fs=7.5)
    for px, pz, tx, t in ((-y0 + .75, zc - 3.7, -y0 - 4, "insulating washer"), (-g.stack / 2 - .12, zc - 5.2, -g.stack / 2 + 2, "insulating sheet"), (4, zc - 1.85, 4, "insulating sleeve"), (y0 + 2, zc - 2.4, y0 + 2, "locking nut")):
        note(a, (px, pz), (tx, zc - 8.4), t, "center")
    s.table(206, 170, [40, 66, 80], ["Item", "Value", "Reason"], [["Bolt", f"M3 x {g.bolt_L}, class 8.8, 4 off", f"grip {g.grip:.2f} + nut 4.0 + 1 pitch = {g.bolt_need:.2f} minimum"], ["Protrusion", f"{g.protrude:.2f} mm past the nut", "at least one pitch"], ["Insulating sleeve", f"Ø4.2 / Ø3.2 x {g.sleeve_L:.2f}", "0.3 shorter than the clamp stack, so it never carries the load"], ["Insulating washer", "Ø8 x 0.5, both ends", "keeps the bolt off the brackets, so the bolts and clamps cannot form a shorted turn round limb flux"],
            ["Flat steel washer", "Ø7 x 0.5, both ends", "spreads load on the glass-epoxy washer"], ["Suggested torque", "0.5 N m, to be validated", "about 0.8 kN per bolt at K = 0.2, 165 MPa in the bolt"]], title="Clamp bolt stack")
    tg = by["TERMINAL_P1"].local
    a = s.view(232, 72, 60, 84, 4, 0, 1.2, None); draw(a, hlr(tg, *FRONT)[0], 0.7); s.a.text(236, 118, "TX-401 solder tag   scale 4:1", ha="center", fontsize=8.5, weight="bold")
    dim(a, (-2.4, 9.5), (2.4, 9.5), 10.2, "4.8"); dim(a, (3.2, 3), (3.2, 9.5), 5.2, "6.5", "v"); dim(a, (-3.2, 0), (3.2, 0), -8.6, "6.4"); note(a, (.4, 1.3), (4, 1.3), "eye above shelf"); note(a, (.4, -4.5), (4, -4.5), "eye below shelf")
    cl = [c for c in comps if c.name.startswith(("TERMINAL_P", "LEAD_P", "SLEEVE_P", "SOLDER_P", "BOBBIN", "OUTER_WRAP", "BARRIER", "WINDING", "MARGIN"))]
    arr, _ = render(cl, outdir / "lead_routing.png", (1600, 1300), view=(0.75, -1.4, -0.35)); s.img(arr, 345, 72, 100, 84); s.a.text(345, 118, "Primary lead routes, seen from below the front", ha="center", fontsize=8.5, weight="bold")
    s.para(20, 82, ["Brackets and bars: DC01 steel, 1.5 mm, zinc plated. Both brackets are one part number; both bars are one part number. The foot is below the core, so the laminations stand 1.5 mm clear of the panel.",
                    "Solder tags sit in shelf slots on their shoulders. Twist or stake the tail to retain them. Support the tag when fitting a push-on connector."], 160)
    save(s)

    # 8 ---------------------------------------------------------------- winding schedule and assembly order
    s = new("Winding schedule and assembly order")
    t = tabs["winding"]; s.table(16, 276, [66, 15, 52, 56], t[1], t[2], fs=7.6, lh=3.9, title=t[0], pad=2.4)
    t = tabs["layers"]; s.table(218, 276, [24, 14, 16, 52, 40, 40], t[1], t[2], fs=6.6, lh=3.0, title=t[0])
    t = tabs["tolerances"]; s.table(218, 212, [50, 32, 50, 54], t[1], t[2], fs=6.6, lh=3.0, title=t[0])
    s.a.text(218, 158, "Physical assembly order", fontsize=8.5, weight="bold")
    fin = lambda w: "bottom" if w.layers % 2 else "top"
    s.para(218, 154, [f"1. Support the bobbin on a close-fitting mandrel so the barrel walls cannot bow in. Fit the {p.margin} mm margin tape at both flanges.",
        f"2. Pass P1 through the inner front slot in the top flange with its sleeve. Wind {g.w1.N} turns in {g.w1.layers} layers of {g.w1.tpl}, one turn of 0.05 mm film between layers. Bring P2 out through the {fin(g.w1)} front slot.",
        f"3. Apply {p.n_barrier} layers of barrier tape over the full distance between flanges, with overlaps on the front or back face, outside the core windows.",
        f"4. Pass S1 through the back slot in the top flange. Wind {g.w2.N} turns in {g.w2.layers} layers ({g.w2.last} in the last), same rotation sense as the primary. Level the part layer with tape. Bring S2 out at the {fin(g.w2)}.",
        f"5. Apply {p.n_wrap} layers of outer wrap. Gauge the coil width: no more than {p.d+2*p.win-2*p.min_free_cons:.1f} mm. Check winding resistance before fitting steel.",
        "6. Seat the four tags, dress the sleeved leads to them, then solder.",
        f"7. Insert E sheets one at a time from alternate ends and add the matching I at the open end, until all {p.n_sheets} layers are in. Tap square on a flat plate. Do not force the last sheets.",
        "8. Fit the insulating sheets, brackets, bars, bolt sleeves, insulating washers, steel washers, bolts and nuts. Tighten in a cross pattern.",
        "9. Check that each bolt is isolated from the core and clamps, and measure winding resistance and insulation resistance, before any electrical testing by a competent person."], 186, fs=7, lh=3.5)
    save(s)

    # 9 ---------------------------------------------------------------- calculation
    s = new("Calculation sheet")
    t = tabs["calculation"]; s.table(14, 278, [88, 82, 112, 60, 36], t[1], t[2], fs=7.5, lh=3.6, title=t[0], pad=2.4)
    t = tabs["sources"]; s.table(14, 60, [14, 200], t[1], t[2], fs=6.4, lh=2.9, title="Sources used")
    save(s)

    # 10 ---------------------------------------------------------------- selection and variants
    s = new("Wire selection and parameter change")
    t = tabs["wire_selection"]; y = s.table(16, 276, [14, 14, 16, 16, 20, 18, 34, 28, 30, 32, 34, 16], t[1], t[2], fs=6.8, lh=3.1, title=t[0])
    import calc
    sw = calc.wire_sweep(p); good = [r for r in sw if r.ok]; me = [r for r in sw if (r.d1, r.d2) == (p.d1, p.d2)]
    txt = ["Columns d1 and d2 are bare diameters in mm. A pair fits only if it also passes the tolerance case."]
    if good and me:
        best = min(good, key=lambda r: r.Ptot)
        txt.append(f"Selected pair: {p.d1:.2f} / {p.d2:.2f} mm. " + ("It has the lowest loss of every pair that fits." if best is me[0] else f"Lowest-loss pair that fits: {best.d1} / {best.d2} mm."))
        near = [r for r in sw if not r.ok and r.free > 0 and r.Ptot < me[0].Ptot]
        if near: txt.append("Lower loss, positive nominal gap, but rejected by the tolerance case: " + ", ".join(f"{r.d1} / {r.d2}" for r in near) + " mm. A nominal drawing alone would have passed them.")
    s.para(300, 276, txt, 104, fs=7.4, lh=3.8)
    if "variants" in tabs:
        t = tabs["variants"]; s.table(16, y - 14, [78] + [60] * (len(t[1]) - 1), t[1], t[2], fs=6.9, lh=3.2, title=t[0])
    t = tabs["sensitivity"]; s.table(16, 100, [118, 36, 36, 36, 36], t[1], t[2], fs=6.9, lh=3.2, title=t[0])
    save(s)

    # 11 ---------------------------------------------------------------- verification
    s = new("Verification results")
    h = ["Requirement", "Target", "Result", "Margin", "Status"]
    rows = [[r['requirement'], r['target'], r['result'], r['margin'], r['status']] for r in R]
    m = (len(rows) + 1) // 2
    s.table(14, 278, [70, 34, 36, 22, 33], h, rows[:m], fs=5.9, lh=2.75, title="Verification table (methods are in verification.csv and the workbook)", pad=1.1)
    s.table(213, 278, [70, 34, 36, 22, 33], h, rows[m:], fs=5.9, lh=2.75, pad=1.1)
    t = tabs["untested"]; s.table(14, 140, [62, 80, 160, 30, 60], t[1], t[2], fs=7, lh=3.3, title=t[0], pad=1.8)
    save(s)
    pdf.close()
    if n[0] != OF: raise RuntimeError("sheet count changed: update OF")


def flat_dxf(p, g, outdir):
    """Flat profiles of the E and I sheets for checking or quoting."""
    for nm, s in (("TX-101_E_lamination", K.lam_E(p, g)), ("TX-102_I_lamination", K.lam_I(p, g))):
        f = [x for x in s.Faces() if abs(abs(x.normalAt().y) - 1) < 1e-6 and x.Area() > 100][0]
        w = cq.Workplane(obj=f.rotate(Vector(0, 0, 0), Vector(1, 0, 0), -90)).wires()
        z = w.vals()[0].Center().z
        cq.exporters.export(cq.Workplane("XY", origin=(0, 0, z)).add([v for v in w.vals()]), str(outdir / f"{nm}.dxf"))
