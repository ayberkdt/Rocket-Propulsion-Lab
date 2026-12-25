# Chamber modes from an independent program

The library finds the modes of a chamber from a potential flow in layers that are joined at planes of combustion, with a nozzle and with
absorbers. Its earlier checks covered parts of this model. The program in this folder solves the whole problem in another way:
the complete linearised Euler equations, with vorticity and entropy, in one matrix from the injector face to the throat. It uses NumPy and SciPy and
no code of the library.

## Result

- **The first run found two errors of the library.** In layered gas whose `rho c^2` changes along the flame, and at absorber slots in a flow, growth rates were
  wrong by up to a third of the damping, also for small Mach numbers. Frequencies were hardly touched. Both errors are corrected in version 0.11.0.
- **After the correction both programs agree** in <!-- evidence:euler-within -->130 of 132<!-- /evidence --> modes within the limits that were set before: 0.1 % of the frequency and 2 % of the
  growth rate for a vanishing Mach number. The two others are explained [below](#where-the-programs-still-differ).
- **No mode is missing.** Both programs count the same number of modes in <!-- evidence:euler-counts -->50 of 50 chambers, 104 modes<!-- /evidence -->.

<!-- evidence:euler-agreement -->
| Chambers | Number / modes | Quantity | M of 0.12 to 0.25 | half of it | a quarter | continued to M = 0 |
|---|---|---|---|---|---|---|
| uniform gas | 13 / 39 | frequency | < 0.001 / 0.007 | < 0.001 / < 0.001 | < 0.001 / < 0.001 | < 0.001 / < 0.001 |
|  |  | growth rate | < 0.001 / 0.2 | < 0.001 / 0.1 | < 0.001 / 0.033 | < 0.001 / 0.021 |
| layered gas | 13 / 39 | frequency | 0.0094 / 0.3 | 0.0026 / 0.11 | < 0.001 / 0.078 | < 0.001 / 0.11 |
|  |  | growth rate | 0.2 / 1 | 0.044 / 1 | 0.019 / 0.56 | 0.014 / 0.76 |
| uniform gas, absorbers | 8 / 23 | frequency | 0.004 / 0.011 | 0.0022 / 0.0062 | 0.002 / 0.0051 | 0.002 / 0.0047 |
|  |  | growth rate | 0.11 / 1.6 | 0.06 / 1.7 | 0.056 / 1.3 | 0.049 / 1.2 |
| layered gas, absorbers | 11 / 31 | frequency | 0.016 / 0.18 | 0.0065 / 0.095 | 0.0028 / 0.046 | 0.0027 / 0.06 |
|  |  | growth rate | 0.59 / 14 | 0.25 / 4.5 | 0.084 / 3.1 | 0.055 / 5.1 |
<!-- /evidence -->

Each cell gives the median and the largest difference in per cent. That of a growth rate is related to the damping of the same mode without an answer of the
flame, or to the growth rate itself where that is larger.

Both programs share their physical assumptions, so this says nothing about a real chamber.

## Equations

Gas is generated along the chamber and flows with one velocity `U(z)` at one pressure `P`. One kilogram of the total flow has, when the share `b` of it has burned, the
mass `m`, volume `V` and compliance `C = -dV/dp` as gas:

```
m = b + (1 - b) sum Y_i        V = b v_b + (1 - b) sum Y_i v_i        C = b v_b^2/c_b^2 + (1 - b) sum Y_i v_i^2/c_i^2
U = G V,    rho = m/V,    compressibility k = C/V,    mass source S = G m',    volume source U' = G V'
```

with the flow `G` of all propellant per area. A prime is a derivative along the axis. Let burning follow the pressure with the relative response `R`, and let both gases stay isentropic. The
burned gas that appears and the unburned gas that vanishes then have the volumes of the pressure that acts, and the volume source changes by `(U' R/P - G C') p`. With
`G C = U k` the balances of volume, axial momentum, transverse momentum and mass are

```
k s p + (U k p)' + u' + div w = U' R p/P
rho (s u + U u' + u U') + S u + d U U' + p' = -U S R p/P
rho (s f + U f') + S f = -p,                               w = grad f
s d + (rho u + d U)' + rho div w = S R p/P
```

for pressure `p`, axial velocity `u`, transverse velocity `w` and density `d`. New gas brings no velocity. Absorbers in a slot of the wall let gas out with one velocity over the
slot, `Y(s)` times the mean pressure there. Gas that enters at the face has a constant mass flow, no transverse velocity and is isentropic.

In the nozzle the section, the mean pressure and the transverse wave number change along the axis, and the balance of volume becomes that of entropy. At the throat two of the four
equations have the same left side, so their right sides are equal. This is the condition that lets nothing travel upstream.

**Vorticity and entropy at the nozzle.** Both drift with the flow and make sound in the nozzle. The library lets them leave. In the comparison this program does the same: the
nozzle answers the irrotational and isentropic part of the oscillation. A switch turns the echo on.

## Method

- Radial direction: Galerkin's method with 14 polynomials in chambers with absorbers, and one Bessel function per mode in the others. The flow into the wall is a natural boundary condition.
- Axial direction: Gauss collocation with three stages, of sixth order. The drifting waves have at least five elements in a wave length, which can be a thousand times shorter than the chamber
  where the gas is dense. The elements are fine next to the edges of a slot.
- A mode is a value of `s` at which the matrix `T(s)` of all stations is singular. Newton's method for `T(s) v = 0` finds it from the value of the library. The turns of the determinant around
  a window count all modes in it, after the poles of the absorbers and those of single elements next to the throat have been removed.

The program checks itself (`tests/test_euler_modes.py`): closed cylinders against zeros of Bessel functions, a chamber with a known admittance against its closed form, and the order of the
error. Stored with each mode is the change from a coarser solution, at most <!-- evidence:euler-own-error -->4e-5<!-- /evidence --> of `abs(s)`.

## The errors that were found

The same campaign with the library as it was:

<!-- evidence:euler-before -->
| Chambers | Number / modes | Quantity | M of 0.12 to 0.25 | half of it | a quarter | continued to M = 0 |
|---|---|---|---|---|---|---|
| uniform gas | 13 / 39 | frequency | < 0.001 / 0.007 | < 0.001 / < 0.001 | < 0.001 / < 0.001 | < 0.001 / < 0.001 |
|  |  | growth rate | < 0.001 / 0.2 | < 0.001 / 0.1 | < 0.001 / 0.033 | < 0.001 / 0.021 |
| layered gas | 13 / 39 | frequency | 0.012 / 0.3 | 0.0028 / 0.11 | < 0.001 / 0.078 | < 0.001 / 0.11 |
|  |  | growth rate | 3.3 / 17 | 3.3 / 17 | 3.3 / 17 | 3.3 / 17 |
| uniform gas, absorbers | 8 / 23 | frequency | 0.0031 / 0.031 | 0.002 / 0.01 | 0.0017 / 0.0059 | 0.002 / 0.0048 |
|  |  | growth rate | 0.97 / 23 | 0.91 / 31 | 0.61 / 18 | 0.51 / 13 |
| layered gas, absorbers | 11 / 31 | frequency | 0.028 / 0.18 | 0.0078 / 0.12 | 0.0032 / 0.045 | 0.0029 / 0.054 |
|  |  | growth rate | 4.1 / 25 | 5 / 23 | 3.6 / 22 | 3.8 / 22 |
<!-- /evidence -->

**Gases that differ in `rho c^2`.** The library wrote the first equation with a source `U k' p` more than above. It had taken the volume gained by burning as compressed like the mixture around it. The volume
that vanishes is that of the unburned gas, though, and has its own compressibility. The term is zero in uniform gas and where all gases have the same `rho c^2`, and the earlier
reference solutions had just this. In the combustor BKD with hydrogen, whose unburned gas is less compressible than the flame gas, the computed decay of the first tangential mode rose from
1830 to 1990 1/s.

**A slot in a flow.** The absorbers feel the mean of `-rho (s phi + U dphi/dz)` over the slot. The library took the second part at the centre of the slot. It left it out of the near field, the sum over
the higher radial orders, where it is not small: gas that enters at the injector face with no transverse velocity sheds the vorticity of the near field, and the flow carries it away. For
each order this adds a resistance in proportion to `rho U/2` and to the square of the mean of `exp(-q z)` over the slot. The earlier reference solution, finite volumes in `(r, z)`, had no flow.
With the correction the energy budget of a chamber with absorbers closes to rounding; before, up to 1 % of its largest entry was left over.

## Where the programs still differ

- **Dense unburned gas.** In chamber 15 the unburned gas is 7.6 times as dense as the burned gas. Its growth rates differ by up to 14 % at a Mach number of 0.16, 4 % at half and 3 % at a quarter of it. The difference
  changes its sign with the Mach number and falls roughly in proportion to it. The density there falls to one half within 0.05 chamber radii. The library assumes that this distance is long against the way
  `U/omega` that the gas drifts during an oscillation, and the ratio is only about ten. The frequency of 3L in chamber 1 swings in the same way, by 0.2 % and less. The weekly comparison with new chambers
  (`scripts/new_cases.py`) prints such differences where the unburned gas is more than 6.5 times as dense, and does not fail.
- **Flames next to a slot.** The near field is that of a uniform flow. Combustion planes close to the edge of a slot change it, which leaves up to 2 % of the growth rate.
- **Terms with the squared Mach number**, which the library does not have completely.

## What the echo would do

With the echo turned on, vorticity and entropy waves run from the flame to the nozzle without mixing. That is an upper bound: turbulence breaks up such waves.

<!-- evidence:euler-echo -->
| Combustion | Modes | Number | not followed | Change of the growth rate over the damping, %, median / largest |
|---|---|---|---|---|
| all propellant burns at the face | longitudinal | 6 | 0 | < 0.001 / < 0.001 |
| all propellant burns at the face | tangential | 18 | 0 | 29 / 1e+02 |
| combustion spread along the chamber | longitudinal | 16 | 2 | 3.6 / 19 |
| combustion spread along the chamber | tangential | 36 | 0 | 1.1 / 11 |
<!-- /evidence -->

Where all propellant burns at the face, the whole shear wave arrives in one phase, and its sound is as strong as the damping of a tangential mode. With combustion spread over some length the parts cancel. A mode that
is lost has another one of the drifting waves next to it.

## Limits

- One person wrote both programs. A misunderstanding of the physics would be in both.
- The mean pressure is uniform along the chamber.
- The chambers are drawn at random from ranges that are wider than designs; see `draw` in `compare.py`.

## Repeat

```
python -m verification.euler_modes.compare --write
python -m scripts.evidence
```

The run takes about ten minutes on two cores. `first_run.json` holds the comparison with the library before the corrections.
