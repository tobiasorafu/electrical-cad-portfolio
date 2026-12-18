[Electrical CAD portfolio](../) / Transformer

# Single-phase step-down transformer

**Design targets** · 48 V AC input · 12 V AC output · 20 VA · 50 Hz

[Drawings and calculations (PDF)](TX-000_drawings.pdf) · [3D assembly (STEP)](TX-000_assembly.step) · [Model and verification scripts](src/)

<p>
  <img src="assembly.png" alt="Assembled EI 66 transformer on mounting feet" width="48%">
  <img src="exploded.png" alt="Separated winding packs, insulation, bobbin, core and clamps" width="42%">
</p>

## Winding the EI 66 core

The 11 mm core window has to accommodate the bobbin wall, both windings and the insulation. The primary has 406 turns in seven layers. An ideal 4:1 voltage ratio would give 101.5 secondary turns. The model uses **119 turns** to compensate for the voltage drop under load.

At 1.67 A, a lagging power factor of 0.9 and an assumed copper temperature of 75 °C, the equivalent circuit predicts **11.98 V** at the secondary. The ideal no-load voltage is 14.07 V. The next step is to measure the voltage and temperature rise across a range of loads.

## Changing the core stack

The 44-layer design leaves 2.14 mm between the winding wrap and the outer limb, falling to 0.86 mm with tolerances included. Adding ten layers gives more radial space because the larger core needs fewer turns. It also makes the core stack deeper.

| E-I layers | Bore clearance per side | Spare depth at minimum stacking factor |
|---|---:|---:|
| 44, baseline | 0.50 mm | +0.10 mm |
| 54, first revision | 0.50 mm | −0.01 mm |
| 54, revised bore | 0.60 mm | +0.19 mm |

The first 54-layer version missed the fit limit by 0.01 mm. Increasing the clearance by 0.10 mm on each side added 0.20 mm to the bore depth and resolved the interference. The supplied STEP assembly uses the 44-layer design.

## Verification

All 48 baseline checks passed. They include a search for interference across 1,953 component pairs and a comparison of all 63 component positions after reopening the STEP assembly. The main model represents the core as one solid and each winding as a solid pack.

The transformer has not been built or energised. The insulation dimensions have no certified voltage rating. The design is for a 48 V AC input only.
