"""Solid parts. Axes: X lamination width, Y stack depth, Z winding axis, origin at the core centre."""
import math
import cadquery as cq
from cadquery import Vector, Edge, Wire, Solid, Face
from params import TAG, HEAD_D, HEAD_H, HEX_AF, NUT_AF, NUT_H, WASH_OD, WASH_ID, WASH_T


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)).val()


def cyl(r, h, p=(0, 0, 0), d=(0, 0, 1)):
    return Solid.makeCylinder(r, h, Vector(*p), Vector(*d))


def rrect(w, h, r, z0, z1):
    return cq.Workplane("XY", origin=(0, 0, z0)).rect(w, h).extrude(z1 - z0).edges("|Z").fillet(r).val()


def ring(p, g, o0, o1, z0, z1):
    """Closed rounded rectangular ring between two radial offsets from the barrel surface."""
    outer = rrect(g.bx + 2 * o1, g.by + 2 * o1, p.r_barrel + o1, z0, z1)
    inner = rrect(g.bx + 2 * o0, g.by + 2 * o0, p.r_barrel + o0, z0 - 1, z1 + 1)
    return outer.cut(inner)


# ------------------------------------------------------------------ core
def lam_E(p, g, t=None):
    """E lamination, yoke at the bottom, sheet centred on Y = 0."""
    t = t or p.t_lam
    x, zb, zt = p.a / 2, -g.H / 2, g.H / 2 - p.yoke
    xi, xc = p.a / 2 - p.yoke, p.d / 2
    zy = zb + p.yoke
    pts = [(-x, zb), (x, zb), (x, zt), (xi, zt), (xi, zy), (xc, zy), (xc, zt), (-xc, zt), (-xc, zy), (-xi, zy), (-xi, zt), (-x, zt)]
    s = cq.Workplane("XZ", origin=(0, t / 2, 0)).polyline(pts).close().extrude(t)
    h = cq.Workplane("XZ", origin=(0, t, 0)).pushPoints([(sx * p.hole_x / 2, -g.hole_z / 2) for sx in (-1, 1)]).circle(p.hole_d / 2).extrude(2 * t)
    return s.cut(h).val()


def lam_I(p, g, t=None):
    t = t or p.t_lam
    s = box(-p.a / 2, p.a / 2, -t / 2, t / 2, g.H / 2 - p.yoke, g.H / 2)
    for sx in (-1, 1):
        s = s.cut(cyl(p.hole_d / 2, 4 * t, (sx * p.hole_x / 2, -2 * t, g.hole_z / 2), (0, 1, 0)))
    return s


def core_light(p, g):
    """One solid with the envelope of the real stack. Its density is ks * rho_fe, so mass is not counted twice."""
    return lam_E(p, g, g.stack).fuse(lam_I(p, g, g.stack)).clean()


# ------------------------------------------------------------------ leads
def lead_specs(p, g):
    """Where each lead leaves its layer and how it runs to its tag. side: -1 front (primary), +1 back (secondary)."""
    out = []
    zf = g.Lb / 2
    edge = g.by / 2 + g.fl_over                      # flange edge in Y
    ytag = edge + p.shelf * 0.55
    for w, side, names, sw in ((g.w1, -1, ("P1", "P2"), p.slv_wall1), (g.w2, 1, ("S1", "S2"), p.slv_wall2)):
        rs = w.d / 2 + p.slv_gap + sw                # sleeve outside radius
        last_down = w.layers % 2 == 1                # layer 1 runs downwards from the top flange
        run = w.last * w.pitch
        for k, nm in enumerate(names):
            x = side * p.x_term * (1 if k == 0 else -1)
            y = side * (g.by / 2 + w.rows[0 if k == 0 else -1].delta)
            if k == 0:
                top, z0 = True, w.height / 2
            else:
                top = not last_down
                z0 = (w.height / 2 - run) if last_down else (-w.height / 2 + run)
            yt = side * ytag
            if top:
                zl = zf + p.z_lead
                pts = [(x, y, z0), (x, y, zl), (x, yt + side * TAG['t'] / 2, zl)]
                hole_z = zl
            else:
                yo = side * (edge + rs + 0.6)
                zt = zf - p.t_shelf - TAG['tail_hole']
                zl = -zf - p.z_lead
                pts = [(x, y, z0), (x, y, zl), (x, yo, zl), (x, yo, zt), (x, yt + side * TAG['t'] / 2, zt)]
                hole_z = zt
            out.append(dict(name=nm, w=w, side=side, x=x, y=y, top=top, z0=z0, pts=pts, rs=rs, ytag=yt, hole_z=hole_z, rb=max(1.0, 1.5 * w.d)))
    return out


def route(pts, rb, trim0=0.0, trim1=0.0):
    """Polyline with tangent arcs. Returns a wire, its start point, start direction and length.
    Corner radii are set from the untrimmed path so a wire and its shorter sleeve share one centreline."""
    P = [Vector(*q) for q in pts]
    rad = [min(rb, 0.45 * (P[i] - P[i - 1]).Length, 0.45 * (P[i + 1] - P[i]).Length) for i in range(1, len(P) - 1)]
    P[0] = P[0] + (P[1] - P[0]).normalized() * trim0
    P[-1] = P[-1] + (P[-2] - P[-1]).normalized() * trim1
    edges, cur = [], P[0]
    for i in range(1, len(P) - 1):
        u, v = (P[i] - P[i - 1]).normalized(), (P[i + 1] - P[i]).normalized()
        r = rad[i - 1]
        s, e = P[i] - u * r, P[i] + v * r            # right-angle corners: tangent length equals radius
        c = s + v * r
        m = c + ((s - c).normalized() + (e - c).normalized()).normalized() * r
        edges += [Edge.makeLine(cur, s), Edge.makeThreePointArc(s, m, e)]
        cur = e
    edges.append(Edge.makeLine(cur, P[-1]))
    w = Wire.assembleEdges(edges)
    return w, P[0], (P[1] - P[0]).normalized(), sum(x.Length() for x in edges)


def sweep(pts, rb, r, trim0=0.0, trim1=0.0):
    w, s, d, L = route(pts, rb, trim0, trim1)
    prof = Wire.makeCircle(r, s, d)
    return Solid.sweep(prof, [], w, makeSolid=True, isFrenet=False), L


def lead_wire(l):
    return sweep(l['pts'], l['rb'], l['w'].d / 2)


def lead_sleeve(p, g, l):
    """From the flange inner face to just short of the tag."""
    t0 = g.L_fl / 2 - abs(l['z0']) if (l['z0'] > 0) == l['top'] else g.L_fl / 2 + abs(l['z0'])
    t1 = TAG['t'] + 0.5
    ri = l['w'].d / 2 + p.slv_gap
    o, L = sweep(l['pts'], l['rb'], l['rs'], t0, t1)
    i, _ = sweep(l['pts'], l['rb'], ri, t0, t1)
    return o.cut(i), L


# ------------------------------------------------------------------ bobbin
def bobbin(p, g, leads, labels=True):
    zf, zi = g.Lb / 2, g.L_fl / 2
    ex, ey = g.bx / 2 + g.fl_over, g.by / 2 + g.fl_over
    b = rrect(g.bx, g.by, p.r_barrel, -zf, zf)
    for z0, z1 in ((-zf, -zi), (zi, zf)):
        b = b.fuse(rrect(2 * ex, 2 * ey, 1.5, z0, z1))
    cover = g.build + 0.6                            # shelf thickening starts just outside the outer wrap
    for s in (-1, 1):
        y0, y1 = sorted((s * (g.by / 2 + cover), s * (ey + p.shelf)))
        b = b.fuse(box(-ex + 2, ex - 2, y0, y1, zf - p.t_shelf, zf))
        for xr in (0, ex - 4.5, -ex + 4.5):          # stiffening ribs on top of the flange, clear of leads and lamination sweep
            y0, y1 = sorted((s * (g.stack / 2 + 2.5), s * (ey + p.shelf - 1)))
            b = b.fuse(box(xr - 0.6, xr + 0.6, y0, y1, zf, zf + 1.5))
    bore_x, bore_y = p.d / 2 + p.clr_x, g.stack / 2 + p.clr_y
    b = b.cut(box(-bore_x, bore_x, -bore_y, bore_y, -zf - 1, zf + 1))
    for s in (-1, 1):                                # locating ribs inside the bore
        for xr in (-p.d / 4, p.d / 4):
            y0, y1 = sorted((s * (bore_y - p.rib), s * (bore_y + 0.2)))
            b = b.fuse(box(xr - 0.75, xr + 0.75, y0, y1, -zf, zf))
    for l in leads:                                  # open radial lead slots
        hw = l['rs'] + 0.15
        y_in = abs(l['y']) - l['rs'] - 0.05
        z0, z1 = (zi - 0.001, zf + 0.001) if l['top'] else (-zf - 0.001, -zi + 0.001)
        y_out = g.by / 2 + cover - 0.2 if l['top'] else ey + 1
        y0, y1 = sorted((l['side'] * y_in, l['side'] * y_out))
        b = b.cut(box(l['x'] - hw, l['x'] + hw, y0, y1, z0, z1))
        b = b.cut(box(l['x'] - TAG['tail_w'] / 2 - 0.1, l['x'] + TAG['tail_w'] / 2 + 0.1,
                      l['ytag'] - TAG['t'] / 2 - 0.1, l['ytag'] + TAG['t'] / 2 + 0.1, zf - p.t_shelf - 1, zf + 1))
    b = b.cut(cq.Workplane("XY", origin=(0, 0, zf - p.t_shelf - 1)).polyline(
        [(-ex + 1.9, -ey - p.shelf - .1), (-ex + 5, -ey - p.shelf - .1), (-ex + 1.9, -ey - p.shelf + 3)]).close().extrude(5).val())  # P1 corner key
    if labels:
        for l in leads:
            rot = 0 if l['side'] < 0 else 180
            t = (cq.Workplane("XY", origin=(0, 0, 0)).text(l['name'], 2.6, 0.45, combine=False, halign="center", valign="center")
                 .rotate((0, 0, 0), (0, 0, 1), rot).translate((l['x'], l['ytag'] + l['side'] * 2.3, zf - 0.15)).val())
            b = b.fuse(t)
            if l['name'].endswith("1"):              # start of winding mark, same rotation sense on both windings
                b = b.fuse(cyl(0.6, 0.45, (l['x'] + l['side'] * -3.9, l['ytag'] + l['side'] * 2.3, zf - 0.15)))
    return b.clean()


# ------------------------------------------------------------------ windings and insulation
def coil(p, g, w):
    """Pack envelope taken from the winding schedule, with a stepped outer layer when the last layer is partial."""
    z = w.height / 2
    if w.exact:
        return ring(p, g, w.off, w.off + w.build, -z, z)
    full = (w.layers - 1) * (w.od + p.t_il)
    run = w.last * w.pitch
    z0, z1 = (z - run, z) if w.layers % 2 == 1 else (-z, -z + run)
    step = ring(p, g, w.off + full, w.off + w.build, z0, z1)
    return step if w.layers == 1 else ring(p, g, w.off, w.off + full, -z, z).fuse(step).clean()


def filler(p, g, w, leads):
    """Levelling tape beside a partial last layer. None when the layer is complete."""
    if w.exact:
        return None
    z, full, run = w.height / 2, (w.layers - 1) * (w.od + p.t_il), w.last * w.pitch
    z0, z1 = (-z, z - run) if w.layers % 2 == 1 else (-z + run, z)
    s = ring(p, g, w.off + full, w.off + w.build, z0, z1)
    return notch(s, leads, w)


def notch(s, leads, w):
    for l in leads:
        if l['w'] is w:
            q = l['pts'][0]
            dz = 40 if l['top'] else -40
            s = s.cut(cyl(w.d / 2 + 0.1, 40, (q[0], q[1], q[2]), (0, 0, math.copysign(1, dz))))
    return s


def margin_ring(p, g, w, top, leads):
    zi = g.L_fl / 2
    z0, z1 = (zi - p.margin, zi) if top else (-zi, -zi + p.margin)
    return notch(ring(p, g, w.off, w.off + w.build, z0, z1), leads, w)


def barrier(p, g):
    return ring(p, g, g.w1.build, g.w1.build + g.t_bar, -g.L_fl / 2, g.L_fl / 2)


def wrap(p, g):
    return ring(p, g, g.build - g.t_wrap, g.build, -g.L_fl / 2, g.L_fl / 2)


# ------------------------------------------------------------------ terminals
def tag(p, g, hole_d):
    """Double-ended solder tag, plate normal to Y, origin on the shelf top."""
    T = TAG
    s = box(-T['sh_w'] / 2, T['sh_w'] / 2, -T['t'] / 2, T['t'] / 2, 0, T['sh_h'])
    blade = cq.Workplane("XZ", origin=(0, T['t'] / 2, 0)).polyline(
        [(-T['blade_w'] / 2, T['sh_h']), (T['blade_w'] / 2, T['sh_h']), (T['blade_w'] / 2, T['sh_h'] + T['blade_l'] - 1),
         (T['blade_w'] / 2 - 1, T['sh_h'] + T['blade_l']), (-T['blade_w'] / 2 + 1, T['sh_h'] + T['blade_l']),
         (-T['blade_w'] / 2, T['sh_h'] + T['blade_l'] - 1)]).close().extrude(T['t']).val()
    s = s.fuse(blade).fuse(box(-T['tail_w'] / 2, T['tail_w'] / 2, -T['t'] / 2, T['t'] / 2, -p.t_shelf - T['tail_l'], 0))
    for z in (p.z_lead, -p.t_shelf - T['tail_hole']):
        s = s.cut(cyl(hole_d / 2, 4, (0, -2, z), (0, 1, 0)))
    return s.clean()


def solder(d_wire, hole_d):
    return cyl(hole_d / 2, TAG['t'], (0, -TAG['t'] / 2, 0), (0, 1, 0)).cut(cyl(d_wire / 2, 4, (0, -2, 0), (0, 1, 0)))


# ------------------------------------------------------------------ clamps and hardware (fasteners: local +Z is the bolt axis)
def clamp_w(p):
    return p.yoke - p.clamp_gap


def bracket(p, g):
    """Lower bracket for the back (+Y) face. Local origin: clamping face Y = 0, X centre, core bottom Z = 0."""
    t, W, h = p.t_clamp, p.a, clamp_w(p)
    v = box(-W / 2, W / 2, 0, t, -t, h)
    f = box(-W / 2, W / 2, 0, p.foot, -t, 0)
    s = v.fuse(f).clean()
    wp = cq.Workplane(obj=s)
    wp = wp.edges(cq.selectors.NearestToPointSelector((0, t, 0))).fillet(p.r_bend)
    wp = wp.edges(cq.selectors.NearestToPointSelector((0, 0, -t))).fillet(p.r_bend + t)
    s = wp.val()
    for sx in (-1, 1):
        s = s.cut(cyl(p.hole_d / 2, 3 * t, (sx * p.hole_x / 2, -t, p.yoke / 2), (0, 1, 0)))
        sl = cq.Workplane("XY", origin=(sx * p.hole_x / 2, p.foot_hole, -2 * t)).slot2D(p.mount_l, p.mount_d, 90).extrude(3 * t).val()
        s = s.cut(sl)
    return s


def bar(p, g, t=None):
    """Upper clamp bar, and with t = t_sheet the matching insulating sheet. Local origin as the bracket, for the lower position."""
    t = t or p.t_clamp
    s = box(-p.a / 2, p.a / 2, 0, t, 0, clamp_w(p))
    for sx in (-1, 1):
        s = s.cut(cyl(p.hole_d / 2, 3 * t, (sx * p.hole_x / 2, -t, p.yoke / 2), (0, 1, 0)))
    return s


def washer(od, idd, t):
    return cyl(od / 2, t).cut(cyl(idd / 2, 3 * t, (0, 0, -t)))


def bolt(p, g):
    """Socket head cap screw, plain cylinder at the major diameter. Seat at Z = 0, shank along +Z."""
    s = cyl(HEAD_D / 2, HEAD_H, (0, 0, -HEAD_H)).fuse(cyl(p.bolt_d / 2, g.bolt_L)).clean()
    hexa = cq.Workplane("XY", origin=(0, 0, -HEAD_H - 0.001)).polygon(6, HEX_AF / math.cos(math.pi / 6)).extrude(1.3).val()
    return s.cut(hexa)


def nut(p):
    s = cq.Workplane("XY").polygon(6, NUT_AF / math.cos(math.pi / 6)).extrude(NUT_H).val()
    return s.cut(cyl(p.bolt_d / 2, 3 * NUT_H, (0, 0, -NUT_H)))


def bolt_sleeve(p, g):
    L = g.stack + 2 * (p.t_sheet + p.t_clamp) - 0.3  # 0.3 short so the clamp load goes through the steel stack
    return cyl(p.slv_od / 2, L).cut(cyl(p.slv_id / 2, 3 * L, (0, 0, -L))), L
