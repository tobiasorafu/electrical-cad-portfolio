[Electrical CAD portfolio](../) / Motor

# Permanent-magnet DC motor

**Design targets** · 24 V DC · 80 W shaft output · 2,980 rpm

[Assembly and detail drawings (PDF)](PMDC_Motor_Drawings.pdf) · [3D assembly (STEP)](PMDC_Motor_Assembly.step)

![Motor assembly exploded along the shaft axis, from the drive end cap to the rear brush gear](exploded.png)

## Rotor alignment

The end caps carry the bearings and centre the shaft in the yoke. The 50.0 mm armature runs inside a 51.2 mm magnet bore. The difference in diameter is 1.2 mm, leaving **0.60 mm on each side**. A direct measurement in the STEP assembly gave 0.60 mm between the core and each magnet.

<img src="rotor.png" alt="Stepped shaft, wound 13-slot armature and segmented commutator" width="510">

The drive end uses a 6000 bearing on a 10 mm shaft seat. At the other end, a 608 bearing fits an 8 mm seat. Its outer ring can move axially in the rear cap so the wave washer can apply preload.

## Drawing guide

| Sheet | Detail |
|---|---|
| 1 | Assembly sections through the magnets, brushes and tie bolts, plus the drive-end mounting pattern |
| 2 | Stepped shaft, bearing fits, 13-slot lamination and enlarged slot profile |

The next calculation is the minimum running clearance. Shaft runout, bearing-seat alignment and magnet position can each reduce the nominal gap. The motor has not been built or tested.

The STEP file contains the assembled solids in millimetres. It has no native feature history.
