"""
assemble_chip.py — Top-level chip assembly and multi-chip batch generator.

This module is the final stage of the CryoPatchKids layout pipeline.  It
combines the ground plane, bond pads, CPW feedline, and individual
resonators into complete GDS-II chip files.

Main entry points
-----------------
create_a_resonator_chip()   → assembles one full chip: ground plane →
                              bond pads → CPW meander → resonators →
                              DC-bias routing (optional) → boolean
                              ground subtraction → GDS export.
create_multiple_chips()     → iterates over a library of chip parameter
                              dictionaries, calls ``create_a_resonator_chip``
                              for each, and writes dated GDS files.

Specialised yield / test chips are were created individually by calling on:
------------------------------
create_IDC_galvanic_yiled_chip()    → IDC galvanic-contact yield.
create_PP_galvanic_yiled_chip()     → parallel-plate galvanic-contact yield.
create_interleave_meander_chip()    → (the waterbug) interleaved-meander lithography test.
create_short_boi_chip()             → DC-short / capacitor-leakage test.
create_RTc_chip()                   → Tc / R-square measurement chip.
"""

from phidl import Device
import phidl.geometry as pg
import phidl.geometry as pg
import phidl.path as pp
import phidl.routing as pr
from phidl import quickplot as qp
import numpy as np
import math
import os
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
from itertools import product
from collections import OrderedDict

from transmission import draw_ground, make_edge_bond_pad, cpw_meander_path, resonator_port_coordinates, build_cpw_with_bridges, optimize_frequency_spacing
from coupling_capJPL import coupling_cap_connectors_stub
from capacitor import capacitor_extension_for_f
from assemble_one_resonator import create_a_resonator
from test_structures import PP_galvanic_contact, IDC_galvanic_contact, interleaved_meander, short_boi, make_DC_choke_impedance_lumped, make_Tc_Rsq_test, make_DC_choke_impedance_inductive
import globals






def create_multiple_chips():

    """Batch-generate every chip variant defined in the internal library.

    The function iterates over ``all_chip_params``, a dictionary mapping
    chip IDs (e.g. ``"S01"``, ``"A1"``, ``"C2"``) to parameter overrides
    that are written into ``globals`` before each chip is assembled.

    For each variant the function:

    1. Patches ``globals`` with the variant's parameters.
    2. Calls ``create_a_resonator_chip`` to build the full layout.
    3. Adds a text label (chip ID, material, trace width, frequency range).
    4. Writes the GDS file into a date-stamped subfolder under ``full_chips/``.

    The chip library is split into three families:

    * **S-series** — Parallel plate resonators hanging off a feedline (meander or straight CPW,
      dense or sparse resonator placement).
    * **A / B / C** — DC-bias test chips (1 or 2 resonators, with/without
      external DC input and inter-resonator choke).
    * Commented-out Al variants are kept for reference and future wafers
    """

    #The current libraty of chips is as follows:
    #if you add a parameter here, make sure the spelling is the same as in globals.py
    all_chip_params = {

    #TiN -- SEEQC V2

    "S01":  dict(material = "TiN+Nb", num_res = 312, freq_min = 0.6e9, freq_max =0.8e9 , calibration_res = 2.3e9, nlegs = 13, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5,  DC_bias = False),
    "S07":  dict(material = "TiN+Nb", num_res = 605, freq_min = 0.8e9, freq_max =1.25e9 , calibration_res = 2.3e9, nlegs = 13, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5,  DC_bias = False),


    "S02":  dict(material = "TiN+Nb", num_res = 156, freq_min = 0.6e9, freq_max =0.8e9 , calibration_res = 2.3e9, nlegs = 13, densely_populated = False, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.5,  DC_bias = False),

    "S03":  dict(material = "TiN+Nb", num_res = 40, freq_min = 0.6e9, freq_max =0.8e9 , calibration_res = 2.3e9, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3,  DC_bias = False),

    "S05": dict(material = "Nb+Nb", num_res = 78, freq_min = 1.3e9, freq_max =2.1e9 , calibration_res = 2.3e9, nlegs = 13, densely_populated = False, L_res = 0.44e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = False),

    "S06":  dict(material = "TiN+Nb", num_res = 248, freq_min = 0.7e9, freq_max =1.15e9 , calibration_res = 2.3e9, nlegs = 13, densely_populated = True, L_res = 2.44e-9, inductor_trace_width = 3, inductor_spacing = 3, num_rows = 8, num_cols = 3, offset_factor = 1.3, DC_bias = False),
    
    #-----------------------------------------------------------------------------------------------------------------------------------
    #TiN -- DC TESTS SEEQC V2

    #1 res -- No weird stuff
    "A1": dict(material = "TiN+Nb", num_res = 1, freq_min = 0.6e9, freq_max =0.65e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = False, tied = False),

    #2 res -- No weird stuff
    "A2": dict(material = "TiN+Nb", num_res = 2, freq_min = 0.6e9, freq_max =0.65e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = False, tied = False),


    #2 res -- Tied together
    "B2": dict(material = "TiN+Nb", num_res = 2, freq_min = 0.6e9, freq_max =0.65e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = False, tied = True),

    #1 res -- DC input
    "C1": dict(material = "TiN+Nb", num_res = 1, freq_min = 0.6e9, freq_max =0.65e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = True,  tied = True),
    
    # 2 res -- Tied together and DC input
    "C2": dict(material = "TiN+Nb", num_res = 2, freq_min = 0.6e9, freq_max =0.65e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 5.12e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = True,  tied = True),

    
    
    #-----------------------------------------------------------------------------------------------------------------------------------
    #Al -- DC TESTS
    #1 res -- DC input
    #"C1": dict(material = "Al+Nb", num_res = 1, freq_min = 1.1e9, freq_max =0.9e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 0.68e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = False),
    
    # 2 res -- Tied together and DC input
    #"C2": dict(material = "Al+Nb", num_res = 2, freq_min = 1.1e9, freq_max =1.15e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 0.68e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = True),
    

    #-----------------------------------------------------------------------------------------------------------------------------------

    #Al DC bias chips with humongous structures
    #"A1": dict(material = "Al+Nb", num_res = 1, freq_min = 1.1e9, freq_max =0.9e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 0.68e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = True),
    
    #"A2": dict(material = "Al+Nb", num_res = 2, freq_min = 1.1e9, freq_max =1.15e9 , calibration_res = None, nlegs = 1, densely_populated = True, L_res = 0.68e-9, inductor_trace_width = 2, inductor_spacing = 2, num_rows = 12, num_cols = 5, offset_factor = 1.3, DC_bias = True, bendy = True),
    


    }

    # Get current date in YYYY-MM-DD format
    date_folder = f'full_chips/{datetime.now().strftime("%Y-%m-%d")}'

    # Create the directory if it doesn't exist
    if not os.path.isdir(date_folder):
        os.mkdir(date_folder)

    for chip_id, params in all_chip_params.items():
        for k, v in params.items():
            setattr(globals, k, v)  # sets globals.num_res, globals.freq_min, ...
            
        print(f'started generating variant {chip_id}')
        full = create_a_resonator_chip(out_directory= date_folder, chip_id=chip_id)  # should return the gdspy Cell/Library you call write_gds() on
        s = "dense" if globals.densely_populated else "sparse"
        
        if not globals.DC_bias:
            text = pg.text(text = f'{chip_id}: {globals.material}, {globals.inductor_trace_width}um trace. {globals.num_res} res in range {globals.freq_min/1e9} - {globals.freq_max/1e9}GHz ', size = 600,
            justify = 'left', layer = globals.layers["Nb_ground"])

            text_ref = full << text
            text_ref.movex(2000)
            text_ref.movey(300)

        else:
            text = pg.text(text = f'{chip_id}: {globals.material}, {globals.inductor_trace_width}um trace. freqs (GHz): {", ".join([f"{f/1e9:.3f}" for f in optimize_frequency_spacing()])} ', size = 600,
            justify = 'left', layer = globals.layers["Nb_ground"])

            text_ref = full << text
            text_ref.movex(2700)
            text_ref.movey(300)
            gnd = pg.extract(full, layers=[globals.layers["Nb_ground"]])
            ground_cut = pg.boolean(gnd, text_ref, "A-B", layer=globals.layers["Nb_ground"])
            full.remove(text_ref)
            full.remove_layers(layers=[globals.layers["Nb_ground"]])
            full.add(ground_cut)

        m = "meander" if globals.nlegs > 1 else "straight"

        full.write_gds(
            f"{date_folder}/{chip_id}_{m}_{s}_{globals.inductor_trace_width}um_Lg_{globals.L_res}_H__"
            f"Si_{globals.diel_thickness}um__erel_{globals.diel_eps_r}_"
            f"freq_{globals.freq_min/1e9:.3g}-{globals.freq_max/1e9:.3g}GHz.gds"
        )





def _write_port_map(*, chip_id, cpw_ref, frequencies, out_dir):
    """Write a tab-separated port-map file for one chip.

    The file records the chip ID, resonator count, frequency range, and
    one row per resonator with columns:
    ``index  port  freq_ghz  L_H  x_um  y_um  orientation``.

    Parameters
    ----------
    chip_id : str or None – identifier (e.g. ``"S01"``).  If ``None`` the
        function returns immediately without writing.
    cpw_ref : DeviceReference – placed CPW; its ports are read for (x, y).
    frequencies : array-like – ordered resonator frequencies (Hz).
    out_dir : str or Path – directory for the output file.
    """
    if chip_id is None:
        return

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    out_path = out_dir / f"{chip_id}_port_map.txt"

    lines = []
    lines.append(f"chip_id: {chip_id}")
    lines.append(f"num_res: {len(frequencies)}")
    lines.append(f"freq_min_hz: {globals.freq_min}")
    lines.append(f"freq_max_hz: {globals.freq_max}")
    lines.append("index\tport\tfreq_ghz\tL_H\tx_um\ty_um\torientation")

    for i, f in enumerate(frequencies):
        port_name = f"S{i}"
        if port_name in cpw_ref.ports:
            p = cpw_ref.ports[port_name]
            x, y = p.midpoint
            orient = p.orientation
        else:
            x = y = orient = "NA"

        L_res = globals.L_res
        if f == globals.calibration_res:
            if globals.inductor_trace_width == 1:
                L_res = globals.L_Nb_1u
            else:
                L_res = globals.L_Nb_2u


        lines.append(
            f"{i}\t{port_name}\t{f/1e9:.6f}\t{L_res:.6g}\t{x:.2g}\t{y}\t{orient}"
        )

    out_path.write_text("\n".join(lines) + "\n")


def create_a_resonator_chip(*, out_directory, chip_id=None):
    """Assemble one complete resonator chip and return the top-level Device.

    Assembly sequence
    -----------------
    1. Draw ground plane (positive + negative layers) and bond pads.
    2. Estimate the largest capacitor extension to set resonator spacing.
    3. Compute CPW meander waypoints and resonator port coordinates.
    4. Build CPW with bridges, then create and attach every resonator.
    5. (DC-bias chips only) add DC bond pads, inductive choke between
       resonators, and U-route traces on the Al layer.  Build the
       ``DC_gnd_cut`` polygon with protrusions that keep the Nb ground
       plane away from DC routing paths.
    6. Boolean-subtract all device ground patterns from the full ground
       plane, then invert to produce the Nb_ground (negative) layer for
       fabrication.
    7. Write a port-map text file via ``_write_port_map``.

    Parameters
    ----------
    out_directory : str – folder path for the port-map file.
    chip_id : str or None – identifier written into the port-map header.

    Returns
    -------
    Device – the fully assembled chip (not yet written to GDS; the caller
    in ``create_multiple_chips`` adds a text label and writes the file).
    """

    full = Device()
    
    ground_dev = draw_ground(design_layer = globals.layers["ground"])
    negative_ground_dev = draw_ground(design_layer = globals.layers["Nb_ground"])
    bond_pad_dev = make_edge_bond_pad()
    bond_pad_DC = make_edge_bond_pad(DC_bias = globals.DC_bias)
    stub_dev = coupling_cap_connectors_stub() # this must be attached to every port on the cpw
    

    ground_ref = full << ground_dev
    negative_ground_ref = full << negative_ground_dev

    bond_pad1 = full << bond_pad_dev
    bond_pad3 = full<< bond_pad_dev


    
    '''connect all bond pads to the chip. they will set the coordinated of where your cpw will go'''
    bond_pad1.connect('S1', destination= ground_ref.ports["S1"])
    bond_pad3.connect('S1', destination= ground_ref.ports["S3"])



    
    #full.write_gds('component_gds/plate with pads')
    
    '''Estimate the largest spacing we'll npoins to draw your meander cpw from '''
    d_est, c_base, globals.max_ext_length, actual_l = capacitor_extension_for_f(globals.freq_min, globals.Base_Capacitor, Lres=globals.L_res)
    # calibration resonator will require more space
    if globals.calibration_res is not None:
        calib_L = globals.L_Nb_1u if globals.inductor_trace_width == 1 else globals.L_Nb_2u
        _, _, globals.calib_ext_length, _ = capacitor_extension_for_f(
            globals.calibration_res, globals.Base_Capacitor, Lres=calib_L)
    else:
        globals.calib_ext_length = globals.max_ext_length


    globals.calib_slot_multiplier = 3 if chip_id == "S04" else 1
    cpw_points = cpw_meander_path(bond_pad1.ports['S2'], bond_pad3.ports['S2'], n_legs=globals.nlegs)        # min x distance from the down-rail when sweeping left)
            
    '''ports for all the resonators on the chip'''
    if globals.DC_bias == True and globals.bendy == True:
        bond_pad2 = full<< bond_pad_DC
        bond_pad4 = full<< bond_pad_DC
        #dc_choke = make_DC_choke_impedance_lumped(globals.bendy)

    # If S09 (2+ resonators with DC bias), create choke to know its size
    # before placing resonator ports
    choke_dev = None
    if globals.DC_bias:
        choke_dev = make_DC_choke_impedance_inductive(leg_length=730, num_legs= 25)
        # After -90° rotation the choke's horizontal extent = its original ysize (leg_length)
        globals.DC_bias_struct_len = choke_dev.ysize + 4000  # choke + routing margin

    dynamic_placement = True
    if globals.DC_bias == True:
            dynamic_placement = False

    ports = resonator_port_coordinates(cpw_points = cpw_points, 
                                       dynamic_placement=dynamic_placement,
                                       densely_populated=globals.densely_populated,
                                       verbose = True)
    
    
    cpw_dev = build_cpw_with_bridges(
                                        path_points=cpw_points,
                                        port_points= ports,
                                        cpw_centre_layer=globals.layers["Nb_signal"],
                                        ground_layer=globals.layers["ground"],
                                        with_bridges = True,
                                        name="ReadoutCPW"
                                    )

    cpw_ref = full << cpw_dev
    #full.write_gds('component_gds/just cpw') # this shows layer 1 and 6
    
    '''Create the stubs and all the nesessarity resonators, connect to cpw'''
    stubs = []
    resonators = []

    frequencies = optimize_frequency_spacing()
    _write_port_map(chip_id=chip_id, cpw_ref=cpw_ref, frequencies=frequencies, out_dir = out_directory)
    
    
    for i in range(globals.num_res):
        one_res_dev = create_a_resonator(f=frequencies[i])
        stub_ref = full << stub_dev
        res_ref  = full << one_res_dev
    
        stub_ref.connect(port='S2', destination=cpw_ref.ports[f"S{i}"])
        res_ref.connect(port='S1', destination=stub_ref.ports['S1'])

        #print('placed frequency ', frequencies[i], 'at port ', i)
    
        stubs.append(stub_ref)
        resonators.append(res_ref)

    globals.total_inductor_height = 0 

    # add bond pads which are designed to taper in to match the DC bias line
    if globals.DC_bias == True:

        '''
        Way 1: insert a DC choke structure to pads and between resonators:
        '''

        '''
        dc_choke_1 = full << dc_choke
        dc_choke_2 = full << dc_choke
        if globals.num_res > 1:
            dc_choke_3 = full << dc_choke
            dc_choke_3.move([10000, 5000])
            full.add_ref(pr.route_smooth(dc_choke_3.ports["S3"],resonators[0].ports["S3"] , width=globals.DC_bias_line_width, radius = 50, path_type='U', length1=100,  layer = globals.layers["Al"]))
            full.add_ref(pr.route_smooth(dc_choke_3.ports["S4"], resonators[-1].ports["S4"], width=globals.DC_bias_line_width, radius = 50, path_type='U', length1=700, layer = globals.layers["Al"]))




        bond_pad2.connect('S1', destination= ground_ref.ports["S2"])
        bond_pad4.connect('S1', destination= ground_ref.ports["S4"])
        dc_choke_1.connect("S3", destination=bond_pad2.ports["S2"])
        dc_choke_2.connect("S4", destination = bond_pad4.ports["S2"])


        #how long will our legs be
        p1 = np.array(dc_choke_1.ports["S4"].midpoint, dtype=float)
        p2 = np.array(resonators[0].ports["S4"].midpoint, dtype=float)
        length1_2 = (p2[0] - p1[0]-200)/2

        p3 = np.array(resonators[0].ports["S3"].midpoint, dtype=float)
        p4 = np.array(dc_choke_2.ports["S3"].midpoint, dtype=float)
        length3_4 = (p4[0]-p3[0])/2


        full.add_ref(pr.route_smooth(dc_choke_1.ports["S4"],resonators[0].ports["S4"] , width=globals.DC_bias_line_width, radius = 100, path_type='U', length1=length1_2,  layer = globals.layers["Al"]))
        full.add_ref(pr.route_smooth(resonators[-1].ports["S3"] ,dc_choke_2.ports["S3"], width=globals.DC_bias_line_width, radius = 100, path_type='U', length1=length3_4, layer = globals.layers["Al"]))
        '''

        '''
        Way 2 (updated): S08 single-resonator or S09 two-resonator with choke
        '''
        
        if globals.bendy == True:
            bond_pad2.connect('S1', destination= ground_ref.ports["S2"])
            bond_pad4.connect('S1', destination= ground_ref.ports["S4"])
        DC_gnd_cut = Device("DC_ground_cut")

        # Compute equal length1 for symmetric U-routes (if route to the DC input)
        rb_pos = np.array(resonators[0].ports["RB"].midpoint, dtype=float)
        lt_pos = np.array(resonators[-1].ports["LT"].midpoint, dtype=float)
        pad1_pos = np.array(bond_pad1.ports["S2"].midpoint, dtype=float)
        pad3_pos = np.array(bond_pad3.ports["S2"].midpoint, dtype=float)
        dist_left  = abs(lt_pos[0] - pad1_pos[0])
        dist_right = abs(pad3_pos[0] - rb_pos[0])


        prot_margin_left = dist_left/20
        prot_margin_right = dist_right/20



        if globals.bendy == True:
            #create connections to the outside DC
            full.add_ref(pr.route_smooth(
                resonators[0].ports["LT"], bond_pad2.ports["S2"],
                width=globals.DC_bias_line_width, radius=200,
                path_type='U', length1=prot_margin_left,
                layer=globals.layers["Al"]))
            full.add_ref(pr.route_smooth(
                resonators[-1].ports["RB"],  bond_pad4.ports["S2"],
                width=globals.DC_bias_line_width, radius=200,
                path_type='U', length1=prot_margin_right,
                layer=globals.layers["Al"]))


        if globals.num_res >1 and choke_dev is not None:
            # ---- S09: two resonators with choke between them ----
            choke_ref = full << choke_dev
            choke_ref.rotate(-90)  # S1 now points right (0°), S2 now points left (180°)

            # Position choke between the two resonators (centered between RB and LT)
            rb_pos = np.array(resonators[0].ports["RB"].midpoint, dtype=float)
            lt_pos = np.array(resonators[1].ports["LT"].midpoint, dtype=float)
            choke_cx = (choke_ref.xmin + choke_ref.xmax) / 2
            choke_cy = (choke_ref.ymin + choke_ref.ymax) / 2 
            target_x = (rb_pos[0] + lt_pos[0]) / 2
            target_y = (rb_pos[1] + lt_pos[1]) / 2
            choke_ref.move((target_x - choke_cx, target_y - choke_cy - globals.CapHeight*2))


            if globals.tied:

                # Route: res[0].RB (right,0°) → choke.S2 (left,180°) — face each other
                full.add_ref(pr.route_smooth(
                    choke_ref.ports["S2"], resonators[0].ports["RB"], 
                    width=globals.DC_bias_line_width, radius=20,
                    length1 = 600,
                    path_type='U',
                    layer=globals.layers["Al"]))

                # Route: choke.S1 (right,0°) → res[1].LT (left,180°)
                # Goes right from choke → curls up → runs between coupling cap plates → into LT
                full.add_ref(pr.route_smooth(
                    choke_ref.ports["S1"], resonators[1].ports["LT"], 
                    width=globals.DC_bias_line_width, radius=20,
                    length1 = 600,
                    path_type='U',
                    layer=globals.layers["Al"]))



        # ---- Build DC ground cut with protrusions ----
        # Base rectangle: spans full chip width, from y=0 up to below capacitors
        rb_first = np.array(resonators[0].ports["RB"].midpoint, dtype=float)
        base_height = rb_first[1] - globals.CapHeight * 2
        prot_width = 300   # width of each routing-leg protrusion (µm)
        prot_margin = 10  # extra margin above port positions (µm)


        # Base rectangle 
        DC_gnd_cut.add_polygon(
            [(0, 0), (globals.chip_length, 0),
             (globals.chip_length, base_height), (0, base_height)],
            layer=globals.layers["Nb_ground"])

        # Left protrusion — covers vertical routing leg near first resonator's LT
        # Route from left SMA goes horizontal → vertical UP near LT x → horizontal to LT
        lt_first = np.array(resonators[0].ports["LT"].midpoint, dtype=float)
        lt_first[0]-= prot_margin_left
        left_prot_top = lt_first[1] - globals.CapHeight/2 + prot_margin
        DC_gnd_cut.add_polygon(
            [(lt_first[0] - prot_width / 2, base_height),
             (lt_first[0] + prot_width / 2, base_height),
             (lt_first[0] + prot_width / 2, left_prot_top),
             (lt_first[0] - prot_width / 2, left_prot_top)],
            layer=globals.layers["Nb_ground"])

        # Right protrusion — covers vertical routing leg near last resonator's RB
        # Route from RB goes horizontal right → vertical DOWN → horizontal to right SMA
        rb_last = np.array(resonators[-1].ports["RB"].midpoint, dtype=float) 
        rb_last[0]+= prot_margin_right
        right_prot_top = rb_last[1] - prot_margin
        DC_gnd_cut.add_polygon(
            [(rb_last[0] - prot_width / 2, base_height),
             (rb_last[0] + prot_width / 2, base_height),
             (rb_last[0] + prot_width / 2, right_prot_top),
             (rb_last[0] - prot_width / 2, right_prot_top)],
            layer=globals.layers["Nb_ground"])

        # Center protrusion — covers choke meander between resonators (multi-res only)
        if globals.num_res > 1:
            choke_margin_top = 100
            choke_margin_side = 700
            center_prot_top = max(choke_ref.ymax + choke_margin_top, base_height + 1)
            DC_gnd_cut.add_polygon(
                [(choke_ref.xmin - choke_margin_side, base_height),
                 (choke_ref.xmax + choke_margin_side, base_height),
                 (choke_ref.xmax + choke_margin_side, center_prot_top),
                 (choke_ref.xmin - choke_margin_side, center_prot_top)],
                layer=globals.layers["Nb_ground"])
            
            if globals.tied == False:
                full.remove(choke_ref)


    
    
    '''Cutout the dielectric holes for all atached devices and transmission line'''
    holes = Device("holes")
    for res_ref in resonators:
        holes.add(res_ref)
    holes.add(cpw_ref)
    holes.add(cpw_ref)
    holes.add(bond_pad1)
    holes.add(bond_pad3)

    if globals.DC_bias and globals.bendy:
        holes.add(bond_pad2)
        holes.add(bond_pad4)
    
    holes_flat = pg.flatten(holes)
    
    hole_mask = pg.extract(holes_flat,layers=[globals.layers["ground"]])
    
    
    ground_only = pg.extract(ground_dev, layers=[globals.layers["ground"]])
    ground_cut = pg.boolean(ground_only, hole_mask, "A-B", layer=globals.layers["ground"])
    if globals.DC_bias:
        ground_cut.add(DC_gnd_cut)

    '''Delete ground in the individual devices'''
    tmp= Device()
    for res_ref in resonators:
        tmp.add(res_ref)
   
    tmp.add(cpw_ref)
    tmp.add(bond_pad1)
    if globals.DC_bias and globals.bendy:
        tmp.add(bond_pad2)
        tmp.add(bond_pad4)

        '''
        Way 1: insert a DC choke structure to pads and between resonators:
        '''
        '''
        tmp.add(dc_choke_1)
        tmp.add(dc_choke_2)
        if globals.num_res > 1:
            tmp.add(dc_choke_3)
        '''

    tmp.add(bond_pad3)
    
    tmp_flat = pg.flatten(tmp)    # placed geometry copied out
    tmp_flat.remove_layers(layers=[globals.layers["ground"]])
    
    for res_ref in resonators:
        full.remove(res_ref)

    full.remove(cpw_ref)
    full.remove(bond_pad1)
    if globals.DC_bias and globals.bendy:
        full.remove(bond_pad2)
        full.remove(bond_pad4)
        '''
        full.remove(dc_choke_1)
        full.remove(dc_choke_2)
        if globals.num_res > 1:
            full.remove(dc_choke_3)
        '''
    full.remove(bond_pad3)
    full.remove(ground_ref)
    
    full.add(tmp_flat)  
    full.add(ground_cut)

    '''Create a negative of ground (for production)'''
    ground_negative = pg.boolean(negative_ground_ref, ground_cut, "A-B", layer=globals.layers["Nb_ground"])
    full.remove(negative_ground_ref)
    full.add(ground_negative)


    return full




def create_IDC_galvanic_yiled_chip():
    """Build a full-chip IDC galvanic-contact yield-test grid.

    Places ``IDC_galvanic_contact`` test structures in a regular grid on
    the chip.  Each row tests a different Al↔Nb overlap value (0, 1, 3,
    5 µm).  Columns repeat the same overlap to give statistical yield
    information.

    Returns
    -------
    Device
    """
    D = Device()
    #signal size of wafer is 25000 x 10000
    #leave a 1000u (1mm) space on each side, populate the chip with ports in a 5x6 grid

    test_struct_length = 2406
    test_struct_width = 1000
    margin = 1000
    overlaps_to_test = [0, 1, 3, 5]


    place_len = globals.chip_length - margin
    place_width = globals.chip_width - margin

    num_cols = int(math.floor(place_len/(test_struct_length + margin)))
    num_rows = int(math.floor(place_width/(test_struct_width + margin)))
    test_structs = []

    #draw ground layer
    ground_cutout = draw_ground(design_layer=globals.layers["Nb_ground"])
    dielectric_cutout = draw_ground(design_layer=globals.layers["dielectric"])
    D.add_ref(dielectric_cutout)
    

    #going left -> right, top -> bottom, create connectors in a grid and snap test structs to it
    xstart = margin
    ystart = place_width
    for r in range(num_rows):
        for c in range(num_cols):
            idx = r * num_cols + c
            ground_cutout.add_port(name=f"T{idx}", midpoint=(xstart, ystart-test_struct_width/2), width = test_struct_width, orientation = 0)
            xstart += (test_struct_length +margin)

        ystart -= (test_struct_width+margin)
        xstart = margin
    ground_cutout_ref = D<<ground_cutout

    for r in range(num_rows):
        for c in range(num_cols):
            idx = r * num_cols + c
            test_struct = IDC_galvanic_contact(overlap=overlaps_to_test[r])
            test_struct_ref = D << test_struct
            test_struct_ref.connect("S2", destination = ground_cutout_ref.ports[f"T{idx}"])

    text = pg.text(text = 'IDC galvanic yield|0um - 1um - 3um - 5um overlap| 2u t-sp', size = 600,
            justify = 'left', layer = globals.layers["Nb_signal"])
    text_ref = D << text
    text_ref.movex(100)
    text_ref.movey(300)

    D.write_gds(f"test_structures/_FULL_CHIP_IDC_galvanic_yield")
    return D



def create_PP_galvanic_yiled_chip(ind_tr_width = 1):
    """Build a full-chip parallel-plate galvanic-contact yield-test grid.

    Same layout strategy as ``create_IDC_galvanic_yiled_chip`` but uses
    ``PP_galvanic_contact`` test structures instead.  Each row sweeps
    overlap (0, 1, 3, 5 µm); columns provide replicates.

    Parameters
    ----------
    ind_tr_width : int – inductor trace width (µm) passed to each test
        structure (default 1 µm).

    Returns
    -------
    Device
    """
    D = Device()

    test_struct_length = 2400
    test_struct_width = 1100
    margin = 1000
    ind_tr_width = ind_tr_width
    overlaps_to_test = [0, 1, 3, 5]


    place_len = globals.chip_length - margin
    place_width = globals.chip_width - margin

    num_cols = int(math.floor(place_len/(test_struct_length + margin)))
    num_rows = int(math.floor(place_width/(test_struct_width + margin)))
    test_structs = []

    #draw gorund layer
    ground_cutout = draw_ground(design_layer=globals.layers["Nb_ground"])
    dielectric_cutout = draw_ground(design_layer=globals.layers["dielectric"])
    D.add_ref(dielectric_cutout)
    

    #going left -> right, top -> bottom, create connectors in a grid and snap test structs to it
    xstart = margin
    ystart = place_width
    for r in range(num_rows):
        for c in range(num_cols):
            idx = r * num_cols + c
            ground_cutout.add_port(name=f"T{idx}", midpoint=(xstart, ystart-test_struct_width/2), width = test_struct_width, orientation = 0)
            xstart += (test_struct_length +margin)

        ystart -= (test_struct_width+margin)
        xstart = margin
    ground_cutout_ref = D<<ground_cutout

    for r in range(num_rows):
        for c in range(num_cols):
            idx = r * num_cols + c
            test_struct = PP_galvanic_contact(overlap=overlaps_to_test[r], inductor_trace_width=ind_tr_width)
            test_struct_ref = D << test_struct
            test_struct_ref.connect("S2", destination = ground_cutout_ref.ports[f"T{idx}"])

    text = pg.text(text = f'Par Plate galvanic yield |0um - 1um - 3um - 5um | {ind_tr_width}u t-sp', size = 600,
            justify = 'left', layer = globals.layers["Nb_signal"])
    text_ref = D << text
    text_ref.movex(test_struct_length*0.1)
    text_ref.movey(300)

    D.write_gds(f"test_structures/FULL_CHIP_PP_galvanic_yield_{ind_tr_width}u")
    
    return D

def create_interleave_meander_chip(pad_size = 700):
    """Build a lithography-test chip populated with interleaved meander traces.

    The chip contains a matrix of ``interleaved_meander`` devices spanning
    several trace-width / spacing combinations (1×1, 1×2, 2×2, 2×4, 3×3 µm)
    at three meander lengths (short / medium / long), each with and without
    a dielectric cover.  This tests the minimum feature-size capabilities
    of the fabrication process.

    Parameters
    ----------
    pad_size : float – size of the contact pad at each port (µm).

    Returns
    -------
    Device
    """
    D = Device()
    ind_tr_width = 1
    chip_width = globals.chip_width
    chip_length = globals.chip_length


    '''
    this chip is kind of hand assembled:
    column one: trace x space - 1x1
                    double short meander (~2 res)
                    double medium meander (~5 res)
                    double long meander (full chip)
    column two: trace x space   2x2
                    double long meander
                trace x space   2x4
                    double long meander
    column three: trace x space 3x3
                    double long meander

    '''
    all_chip_params = {

    "1x1_s": dict(width=1, spacing=1, num_legs=2,   leg_length=700,  single=True, dielectric_cover = False),
    "1x1_s_diel": dict(width=1, spacing=1, num_legs=2,   leg_length=700,  single=True, dielectric_cover = True),

    "1x1_m":   dict(width=1, spacing=1, num_legs=10,  leg_length=1000,  single=False, dielectric_cover = False),
    "1x1_m_diel":   dict(width=1, spacing=1, num_legs=10,  leg_length=1000,  single=False, dielectric_cover = True),
    
    "1x1_l":  dict(width=1, spacing=1, num_legs=100, leg_length=1000, single=False, dielectric_cover = False),
    "1x1_l_diel":   dict(width=1, spacing=1, num_legs=100,  leg_length=1000,  single=False, dielectric_cover = True),

    "1x2_s": dict(width=1, spacing=2, num_legs=2,  leg_length=1000,  single=True, dielectric_cover = False),
    "1x2_s_diel": dict(width=1, spacing=2, num_legs=2,  leg_length=1000,  single=True, dielectric_cover = True),

    "1x2_m":   dict(width=1, spacing=2, num_legs=10,  leg_length=1000,  single=False, dielectric_cover = False),
    "1x2_m_diel":   dict(width=1, spacing=2, num_legs=10,  leg_length=1000,  single=False, dielectric_cover = True),

    "1x2_l":  dict(width=1, spacing=2, num_legs=100, leg_length=1000, single=False, dielectric_cover = False),
    "1x2_l_diel":  dict(width=1, spacing=2, num_legs=100, leg_length=1000, single=False, dielectric_cover = True),

    "2x2_l":  dict(width=2, spacing=2, num_legs=100, leg_length=1000, single=False, dielectric_cover = False),
    "2x2_l_diel":  dict(width=2, spacing=2, num_legs=100, leg_length=1000, single=False, dielectric_cover = True),

    "2x4_l":  dict(width=2, spacing=4, num_legs=100, leg_length=1000, single=False, dielectric_cover = False),
    "2x4_l_diel":  dict(width=2, spacing=4, num_legs=100, leg_length=1000, single=False, dielectric_cover = True),

    "3x3_l":  dict(width=3, spacing=3, num_legs=100, leg_length=1000, single=False, dielectric_cover = False),
    "3x3_l_diel":  dict(width=3, spacing=3, num_legs=100, leg_length=1000, single=False, dielectric_cover = True),
    }

    #draw ground layer
    ground_cutout = draw_ground(design_layer=globals.layers["Nb_ground"])

    #draw a dielecric sheet, will subtract from it later
    dielectric_cutout = draw_ground(design_layer=globals.layers["dielectric"])


    av_size = 3500
    av_size_y = 3000
    margin = 1000
    starty = chip_width - margin


    ports = [
    ("1x1_s",        0, 0),
    ("1x1_s_diel",   1, 0),

    ("1x1_m",        0, 1),
    ("1x1_m_diel",   1, 1),

    ("1x1_l",        0, 2),
    ("1x1_l_diel",   1, 2),

    ("1x2_s",        2, 0),
    ("1x2_s_diel",   3, 0),

    ("1x2_m",        2, 1),
    ("1x2_m_diel",   3, 1), 

    ("1x2_l",        2, 2),
    ("1x2_l_diel",   3, 2),

    ("2x2_l",      4, 0.3),
    ("2x2_l_diel", 5, 0.3),

    ("2x4_l",     4, 1.7),
    ("2x4_l_diel", 5, 1.7),

    ("3x3_l",     6, 0.3),
    ("3x3_l_diel", 6, 1.7),
    ]

    for name, ix, iy in ports:
        ground_cutout.add_port(
            name=name,
            midpoint=(margin + ix * av_size, starty - iy * av_size_y),
            width=pad_size,
            orientation=0,
        )


    ground_ref = D << ground_cutout
    dielectric_covers = Device()

    # ---- put all the devices in temp to get the mask for the dielectric cutout
    temp = Device()
    for i, (name, params) in enumerate(all_chip_params.items()):
        dev = interleaved_meander(**params)
        dev.name = f"{i:02d}_{name}"
        dev_ref = temp << dev
        dev_ref.connect('S2', destination=ground_ref.ports[f"{name}"])
        dielectric_covers.add(dev_ref) #add the device to the 'dielectric covers' to extract its dielectric layer

    dielectric_covers_mask = pg.extract(dielectric_covers, layers=[globals.layers["dielectric"]])
    dielectric_final = pg.boolean(dielectric_cutout, dielectric_covers_mask, "A-B", layer = globals.layers["dielectric"])


    # ---- remove the ground layer, put all the devices the actual chip, together with the correct dielectric layer
    for i, (name, params) in enumerate(all_chip_params.items()):
        dev = interleaved_meander(**params)
        dev.name = f"{i:02d}_{name}"
        dev.remove_layers(layers=[globals.layers["dielectric"]])
        dev_ref = D << dev
        dev_ref.connect('S2', destination=ground_ref.ports[f"{name}"])
        dielectric_covers.add(dev_ref) #add the device to the 'dielectric covers' to extract its dielectric layer

        p = ground_ref.ports[f"{name}"].midpoint
        
        text = pg.text(text = f'{name}', size = 200,
                justify = 'left', layer = globals.layers["Al"])
        text_ref = D << text

        text_ref.movex(p[0])
        text_ref.movey(p[1] - av_size_y*0.8)
        if i >=12:
            text_ref.movey(-400)


    D.add_ref(dielectric_final)
    text1 = pg.text(text = 'Waterbug', size = 400,
                justify = 'left', layer = globals.layers["Al"])
    text_ref = D << text1
    text_ref.movex(21000)
    text_ref.movey(9000)


    text2 = pg.text(text = 'TM', size = 200,
                justify = 'left', layer = globals.layers["Al"])

    text2_ref = D << text2
    text2_ref.movex(23400)
    text2_ref.movey(9400)
    

    D.write_gds(f"test_structures/FULL_CHIP_interleave_{ind_tr_width}u")
    return D


from dataclasses import dataclass
from collections import OrderedDict

@dataclass(frozen=True)
class ShortBoi:
    """Immutable descriptor for one short-boi capacitor-leakage test variant.

    Attributes
    ----------
    cap_size : int – edge length of the square test capacitor plate (µm).
    num_caps : int – number of capacitors connected in the C-shaped line.
    """
    cap_size: int
    num_caps: int

    @property
    def name(self) -> str:
        """Return a human-readable variant label, e.g. ``'cap500_n37'``."""
        return f"cap{self.cap_size}_n{self.num_caps}"

    def inst_name(self, i: int) -> str:
        """Return a unique placement name for the *i*-th instance of this variant."""
        return f"{self.name}__{i}"


def create_short_boi_chip(
    *,
    fixed={
        (500, 37): (1, 4),
        (500, 10): (1, 3),
        (500, 20): (3.3, 3),
        (500, 1):  [(1, 2), (1.6, 2), (2.2, 2)],   # <- multiple placements
        (20, 30):  (3.3, 2),
        (20, 10):  (3.3, 1),
        (20, 20):  (4.8, 1),
        (20, 1):   [(1, 1), (1.6, 1), (2.2, 1)],
    },
    pad_size=600,
    pitch_x=3800,
    pitch_y=2200,
    margin=1000,
    label_size=200,
    outfile="test_structures/FULL_CHIP_short_boi",
):
    """Build a full-chip capacitor-leakage ("short boi") test.

    Each ``short_boi`` device mimics a parallel-plate capacitor across a
    transmission-line stub.  Multiple cap sizes (20 µm, 500 µm) and
    multiplicities (1–37 caps) are placed on a grid to detect inter-plate
    shorts introduced by the fabrication process.

    Parameters
    ----------
    fixed : dict – maps ``(cap_size, num_caps)`` tuples to ``(col, row)``
        or a list of ``(col, row)`` grid positions.
    pad_size, pitch_x, pitch_y, margin, label_size – layout grid parameters.
    outfile : str – GDS output path.

    Returns
    -------
    Device
    """
    D = Device("short_boi_chip")
    chip_width = globals.chip_width
    layers = globals.layers

    ground_cutout = draw_ground(design_layer=layers["Nb_ground"])

    # normalize fixed keys -> ShortBoi, values -> list[(col,row)]
    fixed = fixed or {}
    fixed2: dict[ShortBoi, list[tuple[float, float]]] = OrderedDict()
    for k, slots in fixed.items():
        v = k if isinstance(k, ShortBoi) else ShortBoi(*k)

        if isinstance(slots, tuple) and len(slots) == 2:
            slots_list = [slots]
        else:
            slots_list = list(slots)

        fixed2.setdefault(v, []).extend(slots_list)

    fixed = fixed2
    variants = list(fixed.keys())

    # --- ports: one per instance placement
    starty = chip_width - margin
    for v in variants:
        for i, (col, row) in enumerate(fixed[v], start=1):
            x = margin + (col - 1) * pitch_x
            y = starty - (row - 1) * pitch_y
            ground_cutout.add_port(
                name=v.inst_name(i),
                midpoint=(x, y),
                width=pad_size,
                orientation=0,
            )

    # --- pass 1: ground mask (subtract device ground from global ground)
    temp = Device("temp_dielectric")
    ground_ref = temp << ground_cutout
    covers = Device("ground_covers")

    for v in variants:
        for i, _slot in enumerate(fixed[v], start=1):
            dev = short_boi(cap_size=v.cap_size, num_caps=v.num_caps)
            r = temp << dev
            r.connect("S3", destination=ground_ref.ports[v.inst_name(i)])
            covers.add(r)

            #label under each instance
            pitch_y = pad_size*2 + v.cap_size + 100
            p = ground_ref.ports[v.inst_name(i)].midpoint
            label = f"{v.name}#{i}"  # or just v.name if you prefer
            t = pg.text(text=label, size=label_size, justify="left", layer=layers["Nb_ground"])
            tr = temp << t
            tr.movex(p[0]- pad_size) 
            tr.movey(p[1] - pitch_y)
            covers.add(tr)

    t = pg.text(text="short boi", size=label_size, justify="left", layer=layers["Nb_ground"])
    tr = temp << t
    tr.movex(globals.chip_length - 1700)
    tr.movey(globals.chip_width - 700)
    covers.add(tr)

    ground_mask = pg.extract(covers, layers=[layers["Nb_ground"]])
    ground_final = pg.boolean(
        ground_cutout,
        ground_mask,
        "A-B",
        layer=layers["Nb_ground"],
    )

    # --- pass 2: devices (no ground inside)
    for v in variants:
        for i, _slot in enumerate(fixed[v], start=1):
            dev = short_boi(cap_size=v.cap_size, num_caps=v.num_caps)
            dev.remove_layers(layers=[layers["Nb_ground"]])
            r = D << dev
            r.connect("S3", destination=ground_ref.ports[v.inst_name(i)])

    D.add_ref(ground_final)
    D.write_gds(outfile)
    return D

def create_RTc_chip():
    """Build a Tc / R-square four-point measurement chip.

    Places a single ``make_Tc_Rsq_test`` DUT (device-under-test) on
    the chip, connected to port S3 of the ground plane.  A full-chip
    dielectric cutout layer is also included.  The resulting GDS is
    written to ``test_structures/RTc_chip.gds``.
    """
    D = Device()
    gnd_cut_dev = draw_ground(design_layer = globals.layers["Nb_ground"])
    diel_cut_dev = draw_ground(design_layer = globals.layers["dielectric"])
    RTc_dev = make_Tc_Rsq_test()

    gnd = D << gnd_cut_dev
    RTc = D << RTc_dev
    D << diel_cut_dev

    RTc.connect("S3", destination=gnd.ports["S3"])

    D.write_gds("test_structures/RTc_chip")
    



#create_RTc_chip()
#create_IDC_galvanic_yiled_chip()
#create_PP_galvanic_yiled_chip()
#create_a_resonator_chip()
#create_interleave_meander_chip()
#create_short_boi_chip()
create_multiple_chips()
