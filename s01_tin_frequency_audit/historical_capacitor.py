"""
capacitor.py — Parallel-plate resonator capacitor and frequency-tuning extensions.

Each resonator's capacitance comes from two stacked plates separated by the
substrate dielectric.  The *base capacitor* is a fixed geometry that wraps
around the inductor hole; the *extension* is a pair of additional rectangles
whose length is computed to hit the target resonance frequency.

Physical hierarchy
------------------
base_capacitor_device()     → fixed two-plate structure with inductor hole
                              and neck tab, drawn on Nb_signal.
c_par_plate_series()        → helper: series capacitance of two identical
                              parallel plates.
capacitor_extension_for_C() → computes and draws extra plate length for a
                              desired total capacitance.
capacitor_extension_for_f() → wrapper: converts a target frequency to a
                              target capacitance via f = 1/(2π√(LC)), then
                              calls capacitor_extension_for_C().
"""

from phidl import Device
import numpy as np
import globals


def base_capacitor_device(
    abs_diam=globals.abs_diam, #diameter of hole around the inductor
    CapLen=globals.Cap_len, 
    CapRightLen=20,
    CapHeight=globals.CapHeight,
    CapGap=globals.CapGap,
    IndConnectorW=globals.IndConnectorW,
    neck_x=-30.0,   # x-center of tab along bottom inner edge
    cutout_gap = 2, 
    layer=globals.layers["Nb_signal"],
    ground_cut = True
):
    """Draw the base parallel-plate capacitor that surrounds the inductor hole.

    The geometry consists of two mirror-symmetric polygons (top plate and
    bottom plate) with a rectangular hole in the centre where the inductor
    sits.  A narrow "neck" tab protrudes into the hole to make electrical
    contact with the inductor via the galvanic patch.

    An optional ground-plane cutout (``ground_cut=True``) adds a rectangle
    on the ``ground`` layer so the boolean subtraction in ``assemble_chip``
    keeps the inductor area clear of the ground plane.

    Ports
    -----
    S1 (0°)   : left side of neck (bottom plate) — galvanic patch connection.
    S2 (0°)   : left side of neck (top plate, mirrored) — same, other patch.
    S3 (0°)   : right edge centre — connects to capacitor extension.
    S4 (180°) : left edge, offset upward — connects to the coupling-cap stub.

    Returns
    -------
    (Device, float)
        ``(cap_device, area_of_one_plate_um2)`` — area is used downstream
        to compute the base capacitance.
    """
    D = Device("Cap_base")

    hw = IndConnectorW / 2
    CapRightX1 = abs_diam + CapRightLen
    ind_width = globals.inductor_trace_width
    neck_len= abs_diam - globals.total_inductor_height/2 + IndConnectorW/2 + ind_width/2# tab height INTO hole (+y) depends on the size of inductor
    


    # Inner hole x-bounds
    inner_left   = -abs_diam
    inner_right  =  abs_diam
    inner_top    =  abs_diam
    inner_bottom = -abs_diam

    # Tab rectangle (attached on bottom edge only)
    tx0 = neck_x - hw
    tx1 = neck_x + hw
    ty1 = inner_bottom + neck_len

    # ---- bottom plate polygon with bottom-attached tab ----
    pts_bot = [
        (inner_left, inner_bottom),

        # run along bottom inner edge until tab
        (tx0, inner_bottom),

        # go up and across tab, then back down
        (tx0, ty1),
        (tx1, ty1),
        (tx1, inner_bottom),

        # continue along bottom inner edge
        (inner_right, inner_bottom),

        # step outward through gap
        (inner_right, -CapGap/2),
        (CapRightX1, -CapGap/2),
        (CapRightX1, -CapHeight/2),

        # outer bottom back to left
        (inner_left - CapLen, -CapHeight/2),
        (inner_left - CapLen, -CapGap/2),
        (inner_left, -CapGap/2),

    ]

    if ground_cut:
        pts_cutout = [
            (inner_left+cutout_gap, inner_bottom+ cutout_gap), 
            (inner_right-cutout_gap, inner_bottom+cutout_gap),
            (inner_right-cutout_gap, -(inner_bottom+cutout_gap)),
            (inner_left+cutout_gap, -(inner_bottom+ cutout_gap))
        ]

        D.add_polygon(pts_cutout, layer = globals.layers["ground"])

    D.add_polygon(pts_bot, layer=layer)
    area_of_one = D.area()
    #print('area of one plate', area_of_one)

    # ---- top plate: mirror in y ----
    pts_top = [(x, -y) for (x, y) in pts_bot]
    D.add_polygon(pts_top, layer=layer)

    # S1 -- port to connect the neck to galvanic patch
    D.add_port(
        name="S1",
        midpoint=(neck_x-hw, ty1-2),
        width=ind_width,
        orientation=0  # pointing to the side
    )
    #S2 -- port to connect the neck to galvanic patch
    D.add_port(name="S2",
        midpoint=(neck_x-hw, -(ty1-2)),
        width=ind_width,
        orientation=0  # pointing to the side
    )
    #S3 -- port to connect to capacitor extension
    D.add_port(
        name="S3",
        midpoint=(CapRightX1, 0),
        width=CapHeight,
        orientation=0  # pointing right
    )

    #S3 -- port to connect to the stub of coupling capacitor
    D.add_port(
        name="S4",
        midpoint=(inner_left - CapLen, 16+ (CapGap+IndConnectorW)/2 ),
        width=IndConnectorW,
        orientation=180  # pointing left
    )

    #D.write_gds('component_gds/base_cap')
    return D, area_of_one







def c_par_plate_series(area_um2 = float, diel_thick_um=float, diel_eps_r=float):
    """Return the series capacitance of two identical parallel plates.

    Each plate has ``area_um2`` (µm²) separated by ``diel_thick_um`` (µm)
    of dielectric with relative permittivity ``diel_eps_r``.  Because the
    two plates are in series the result is ``C_one / 2``.

    Parameters
    ----------
    area_um2 : float – area of ONE plate in µm².
    diel_thick_um : float – dielectric thickness in µm.
    diel_eps_r : float – relative permittivity.

    Returns
    -------
    float – series capacitance in Farads.
    """
    area_m2 = area_um2 * 1e-12
    t_m = diel_thick_um * 1e-6
    eps = diel_eps_r * globals.EPS0
    C_one = eps * area_m2 / t_m
    return C_one / 2.0  # series combo


def capacitor_extension_for_C(
    C_des,                    # desired total capacitance (F)
    base_area_um2,            # area of ONE base electrode (um^2)
    diel_thick_um = globals.diel_thickness,
    diel_eps_r = globals.diel_eps_r,
    CapHeight=globals.CapHeight,
    CapGap=globals.CapGap,
    layer=globals.layers["Nb_signal"]
):
    """Compute and draw the capacitor extension plates for a desired capacitance.

    If ``C_des`` exceeds the base capacitance, two additional rectangles
    (top and bottom, mirrored in y) are drawn extending to the right of
    the base capacitor.  Their length is derived from the parallel-plate
    formula  ``C = ε·A / d``  rearranged for length.

    Parameters
    ----------
    C_des : float – target total capacitance (F).
    base_area_um2 : float – area of one base plate (µm²), from
        ``base_capacitor_device``.

    Returns
    -------
    (Device, float, float, float)
        ``(extension_device, C_base_F, total_cap_x_extent_um, extension_length_um)``
    """

    D = Device("cap_extension")

    # base capacitance from base plates
    Cbase = c_par_plate_series(base_area_um2, diel_thick_um, diel_eps_r)



    # if desired is smaller than base, no extension
    Cextra_total = max(C_des - Cbase, 0.0)

    if Cextra_total == 0:
        fmax = 1/(2*np.pi*np.sqrt((Cbase * globals.L_res)))
        print('maximum frequency we can design for is ', fmax/1e9, 'GHz. REVISE YOUR DESIGN')
    #print('Cextra_total is', Cextra_total)


    # Calculate the extension needed by rearranging C = eps*A / d --> L = (d*C)/(eps*W)
    CapPlateH_m = ((CapHeight - CapGap) / 2.0 ) * 1e-6 # um
    CapPlateH_um = CapPlateH_m * 1e6 # um
    eps = diel_eps_r * globals.EPS0                 # F/m
    t_m = diel_thick_um  * 1e-6


    CXLen_um = ((2.0 * Cextra_total* t_m)/(eps* CapPlateH_m )) *1e6


    # Draw bottom rectangle with lower edge at y=0 for convenience
    # Height = CapPlateH, width = CXLen_um
    pts_bot = [
        (0,               -CapGap/2 - CapPlateH_um),
        (CXLen_um,        -CapGap/2 - CapPlateH_um),
        (CXLen_um,        -CapGap/2),
        (0,               -CapGap/2),
    ]

    # Top plate is a mirror of bottom plate about y=0
    pts_top = [(x, -y) for (x, y) in pts_bot]

    D.add_polygon(pts_bot, layer=layer)
    D.add_polygon(pts_top, layer=layer)

    D.add_port(
        name="S3",
        midpoint=(0, 0),
        width=CapPlateH_um*2,
        orientation=180  # pointing left
    )

    CX_total = (CXLen_um+globals.CapHeight)  #previously had a +90
    #print('Cx total ', CX_total)
    #if CX_total > globals.max_ext_length:
    #  globals.max_ext_length = CX_total

    print('capacitnce', C_des)
    return D, Cbase, CX_total, CXLen_um


def capacitor_extension_for_f(
    f_des,                    # desired resonance frequency (Hz)
    base_area_um2,            # area of ONE base electrode (um^2)
    Lres=globals.L_res,      # inductance measured in sonnet sim
    diel_thick_um = globals.diel_thickness,
    diel_eps_r = globals.diel_eps_r,
    **kwargs
):
    """Convenience wrapper: compute the extension for a target frequency.

    Converts ``f_des`` to a required capacitance via ``C = 1/(2πf)² L``
    and delegates to ``capacitor_extension_for_C``.  This is the function
    called by ``assemble_one_resonator.create_a_resonator()``.

    Returns
    -------
    (Device, float, float, float)
        Same as ``capacitor_extension_for_C``.
    """
    C_des = 1.0 / ((2*np.pi*f_des)**2 * Lres)
    print('getting params for ',f_des)
    D, Cbase, CX_total, actual_l = capacitor_extension_for_C(
        C_des=C_des,
        base_area_um2=base_area_um2,
        diel_thick_um = diel_thick_um,
        diel_eps_r = diel_eps_r,
        **kwargs
    )
    return D, Cbase, CX_total, actual_l

