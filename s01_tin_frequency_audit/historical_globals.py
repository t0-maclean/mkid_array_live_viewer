"""
globals.py — Central configuration for the CryoPatchKids chip generator.

Architecture overview
---------------------
This module is imported by every other module and acts as the single source
of truth for all design parameters.  The assembly pipeline is:

    globals
      ├─ inductorJPL.py      draws the meandered inductor absorber
      ├─ capacitor.py         draws the parallel-plate resonator capacitor + extensions
      ├─ coupling_capJPL.py   draws the coupling capacitor that couples a resonator to the CPW
      │
      ├─ assemble_one_resonator.py
      │      combines inductor + galvanic patches + capacitor + extension
      │      + coupling cap + stub into one resonator Device
      │
      ├─ transmission.py
      │      draws the CPW feedline (meander path, bridges, bond pads),
      │      computes resonator port coordinates along the CPW,
      │      and optimises frequency assignment to maximise neighbour spacing
      │
      ├─ assemble_chip.py
      │      top-level assembly: ground plane → bond pads → CPW → resonators
      │      → DC-bias routing → boolean ground subtraction → GDS export.
      │      Also contains helpers to build yield-test and calibration chips.
      │
      └─ test_structures.py
             standalone test-structure generators (meander traces,
             galvanic-contact yield, short-boi cap tests, Tc/R□ chips,
             DC choke impedances).

All lengths are in **micrometres** unless noted otherwise.
Capacitances / inductances are in SI (F, H).
"""

import numpy as np
''' All layers of the created wafer '''
layers = {
    "Nb_signal": 103,
    "Al": 104,
    "dielectric": 105, #negative layer
    "Nb_ground": 106, #negative layer, use for fab
    "ground": 6, #positive layer -- use for sonnet
    "dice": 7
}


'''Material Parameters'''
num_res = 3
freq_min = 1.64e9
freq_max =1.66e9
densely_populated = True
material = "Al+Nb"


calib_ext_length = 0
calibration_res = 1.3e9
L_res = 5.12e-9  

'''Inductor Values
Al:
                1.75nH with 1um trace and space in Al (10 col and 20 row) this works
                0.68nH with 2um trace and space in Al (5 col 12 rows)                                                        
                0.4nH with 2um trace in Nb + NbN (5 col 12 rows)         


TiN:

2u trace space with TiN: stoich = 5.76e-9
                         sub_leduc = 20.4nH

3u trace and space: stoich = 2.44nH
                    sub_stoich = 8.69nH

'''

L_Nb_2u = 0.44e-9
L_Nb_1u = 0.68e-9

diel_thickness = 0.3 #um
diel_eps_r=7.5
Qc_target=1e4
EPS0 = 8.8541878128e-12  # F/m


'''Overall chip dimentions'''
chip_length = 25000
chip_width = 10000

'''If want to input a DC bias line'''
DC_bias = True #determined the physical spacing/ placement for resonators for DC biased and reference chips
DC_bias_line_width = 2
DC_bias_choke_width = 2

#DC_bias_struct_len = 8760 -- lumped choke
DC_bias_struct_len = 2000

bendy = False # used to determine if we want an external DC bias line in
tied = True # used to determine if we want resonances on the 'DC bias' chips tied together with a choke


'''CPW and everything ON it'''
#this is everyhting you can modify
cpw_rail_spacing= 540 #spacing between the long rails of the cpw
cpw_width = 10.0 #width of the signal trace  previously -- 10
cpw_gap = 6.0 #width on either side of the signal trace to ground place  previously -- 6
readout_bridge_separation = 480.0 #distance between adjacent bridges (taken from Gethin)
optimal_bridge_thickness = 18.864
bend_radius= (cpw_rail_spacing-20)/2 #how much th
nlegs = 13
leg_length=19500
res_port_width = 4  #width of the connector from transmission line to resonator. this will also set the width of the stub in coupling_cap.py
keepout_x=600 #distace between the straight section of cpw and the meander

#this you should not touch, used by functions
num_res_per_side = 0
ports_per_side = np.zeros(nlegs * 2, dtype=int)
offset_factor = 1.3


'''Bond Pad parameters'''
pad_width =400  #prev -- 200
pad_gap= 250 #prev -- 120
cpw_width= 10
cpw_gap= 6
pad_length= 600   #prev - 380
transition_length= 700


'''Resonator Capacitor'''
CapHeight=2*106  #ORIGINALLY WAS 106
CapGap=4
abs_diam = 55
Cap_len = 20
IndConnectorW = 3
Base_Capacitor = 9835.58 #based on current drawings
max_ext_length = CapHeight
calib_extension_length = 0


'''Coupling Capacitor '''
CCPlateW=23.0
sep = 82
cut_th = 3   
cut_gap = 1.5
diel_len = 162
Z0=50.0 #impedance of transmission line


#length of the connector stub
Conn_L=15.5


'''Inductor'''
inductor_layer_key = "Al"
total_inductor_height = 0
inductor_trace_width = 3
inductor_spacing = 3
num_cols = 3
num_rows = 8
