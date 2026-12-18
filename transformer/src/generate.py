#!/usr/bin/env python3
"""One-run generator: calculate, validate, model, check, export, draw.

    python generate.py                                   baseline into ./out
    python generate.py --set n_sheets=54 --out out54      any parameter change
    python generate.py --set n_sheets=54 --allow-fail     build even if an acceptance check fails, and report it
"""
import argparse, json, sys, time, traceback
from pathlib import Path

try:
    import cadquery as cq, matplotlib, openpyxl, vtk  # noqa: F401
except ImportError as e:
    sys.exit(f"Missing dependency: {e.name}. Run: pip install -r requirements.txt")

import params, calc, parts, assemble, checks, tables, drawings
from params import DesignError


def summary(p, g, R=None):
    w1, w2 = g.w1, g.w2
    fails = [n for n, v, l in g.fit if v < l] + (["Peak flux limit"] if g.B_max > p.B_limit else [])
    return [("Sheets", p.n_sheets), ("Physical stack (mm)", f"{g.stack:.2f}"), ("Net limb area (mm2)", f"{g.A_net:.0f}"), ("Primary turns, layers", f"{w1.N}, {w1.layers} layers"),
            ("Secondary turns, layers (last layer)", f"{w2.N}, {w2.layers} layers ({w2.last})"), ("Peak flux, nominal / worst input (T)", f"{g.B_nom:.3f} / {g.B_max:.3f}"), ("Bobbin bore depth (mm)", f"{g.stack+2*p.clr_y:.2f}"),
            ("P2 exits at", "bottom flange" if w1.layers % 2 else "top flange"), ("Free radial gap, nominal (mm)", f"{g.free:.2f}"), ("Free radial gap, tolerance case (mm)", f"{g.free_cons:.2f}"), ("Bore spare, loosest stack (mm)", f"{g.bore_y_min_gap:+.2f}"),
            ("Loaded secondary voltage (V)", f"{g.V2_load:.2f}"), ("Copper + core loss (W)", f"{g.P_tot:.2f}"), ("Clamp bolt", f"M3 x {g.bolt_L}, grip {g.grip:.2f}"), ("Mounting hole depth spacing (mm)", f"{2*(g.stack/2+p.t_sheet+p.foot_hole):.2f}"),
            ("Core + copper mass (g)", f"{(g.m_core+g.m_cu)*1000:.0f}"), ("Failed design checks", "; ".join(fails) or "none"),
            ("Full CAD build and checks", "not built" if R is None else f"{sum(r['status'].startswith('Pass') for r in R)} of {len(R)} pass")]


def build_cad(p, g, out, parts_too=True, log=print):
    log("Building solids")
    comps, leads = assemble.build(p, g)
    log("Running CAD checks")
    R = checks.run(p, g, comps, leads, log)
    sd = out / "step"; sd.mkdir(parents=True, exist_ok=True)
    log("Exporting STEP")
    f = sd / "TX-000_assembly.step"
    assemble.to_assembly(comps, "TX-000_EI66_TRANSFORMER").export(str(f))
    if not f.exists() or f.stat().st_size < 10000: raise RuntimeError(f"STEP export failed: {f}")
    log("Reopening STEP")
    R += checks.reopen(f, comps, p, g)
    if parts_too:
        pd = sd / "parts"; pd.mkdir(exist_ok=True)
        for c in {(c.pn, round(c.local.Volume(), 3)): c for c in reversed(comps)}.values():
            nm = c.name.rstrip("1234").rstrip("_") if c.grp == "hardware" else c.name
            cq.exporters.export(cq.Workplane(obj=c.local), str(pd / f"{c.pn}_{nm}.step"))
        for n, s in (("TX-101_E_LAMINATION", parts.lam_E(p, g)), ("TX-102_I_LAMINATION", parts.lam_I(p, g))):
            cq.exporters.export(cq.Workplane(obj=s), str(pd / f"{n}.step"))
        assemble.to_assembly(comps, "TX-000_EXPLODED", exploded=True).export(str(sd / "TX-000_exploded_view.step"))
        for n, k in (("TX-100_core_all_laminations", p.n_sheets), ("TX-100_core_first_4_layers", 4)):
            a = cq.Assembly(name=n)
            for nm, s, lo, co in assemble.lam_stack(p, g, k): a.add(s, name=nm, loc=lo, color=cq.Color(*co))
            a.export(str(sd / f"{n}.step"))
    return comps, leads, R


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="override a parameter, repeatable")
    ap.add_argument("--out", default="out", help="output folder")
    ap.add_argument("--allow-fail", action="store_true", help="build even when a fit or flux check fails")
    ap.add_argument("--no-demo", action="store_true", help="skip the stack-count demonstration")
    a = ap.parse_args()
    t0 = time.time()
    try:
        ov = {}
        for s in a.set:
            if "=" not in s: raise DesignError(f"--set needs NAME=VALUE, got '{s}'")
            k, v = s.split("=", 1); ov[k.strip()] = v.strip()
        out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
        p = params.make(ov); g = calc.design(p, strict=not a.allow_fail)
        print(f"Design: {g.w1.N} / {g.w2.N} turns, B {g.B_nom:.3f} T, V2 {g.V2_load:.2f} V, free gap {g.free:.2f} mm ({g.free_cons:.2f} mm tolerance case)")
        if not a.no_demo:
            cols = []
            print(f"Parameter change: n_sheets {p.n_sheets} -> 54, two full rebuilds")
            for label, kw, folder in (("54 sheets", {"n_sheets": 54}, "variant_54_sheets"), ("54 sheets, clr_y 0.60", {"n_sheets": 54, "clr_y": 0.6}, "variant_54_sheets_corrected")):
                q = params.make({**ov, **kw}); h = calc.design(q, strict=False)
                _, _, Rv = build_cad(q, h, out / folder, parts_too=False)
                tables.write_csv(out / folder / "verification.csv", ("", list(Rv[0]), [list(r.values()) for r in Rv]))
                cols.append((label, summary(q, h, Rv)))
            q3 = params.make({**ov, "n_sheets": 36}); cols.append(("36 sheets (rejected)", summary(q3, calc.design(q3, strict=False))))
            print("Restoring the chosen parameters")
            p = params.make(ov); g = calc.design(p, strict=not a.allow_fail)
        comps, leads, R = build_cad(p, g, out)
        tb = {"master_parameters": tables.master(p, g), "calculation": tables.calc_sheet(p, g), "winding": tables.schedule(p, g), "layers": tables.layers(p, g), "fit": tables.fit(p, g),
              "wire_selection": tables.sweep(calc.wire_sweep(p)), "bom": tables.bom(p, g, comps, [s.Volume() * 1e-9 * p.rho_fe for s in (parts.lam_E(p, g), parts.lam_I(p, g))]),
              "mates": tables.mates(p, g), "tolerances": tables.critical_tol(p, g), "sources": tables.sources(),
              "sensitivity": tables.sensitivity(p, g), "untested": tables.untested(p, g)}
        tb["verification"] = ("Verification table", ["Requirement", "Target", "Result", "Margin", "Method", "Status"], [list(r.values()) for r in R])
        if not a.no_demo:
            base = summary(p, g, R)
            tb["variants"] = ("Parameter change: stack count", ["Quantity", f"Baseline, {p.n_sheets} sheets"] + [c[0] for c in cols], [[b[0], b[1]] + [c[1][i][1] for c in cols] for i, b in enumerate(base)])
        td = out / "tables"; td.mkdir(exist_ok=True)
        for k, t in tb.items(): tables.write_csv(td / f"{k}.csv", t)
        tables.write_xlsx(out / "TX-000_tables.xlsx", tb.items())
        tables.sw_equations(td / "solidworks_equations.txt", p, g)
        (td / "parameters.json").write_text(json.dumps(vars(p), indent=1))
        print("Drawing")
        dd = out / "drawings"; dd.mkdir(exist_ok=True)
        drawings.make(p, g, comps, leads, R, tb, dd)
        drawings.flat_dxf(p, g, dd)
        bad = [r for r in R if not r['status'].startswith("Pass")]
        print(f"\n{len(R)-len(bad)} of {len(R)} checks pass. Total mass {sum(c.mass for c in comps)*1000:.1f} g. Output: {out}. {time.time()-t0:.0f} s")
        for r in bad: print("  FAILED:", r['requirement'], r['result'])
        sys.exit(1 if bad else 0)
    except DesignError as e:
        sys.exit(f"\nDesign rejected, nothing exported.\n{e}")
    except (OSError, RuntimeError) as e:
        traceback.print_exc(); sys.exit(f"\nGeneration stopped: {e}")


if __name__ == "__main__":
    main()
