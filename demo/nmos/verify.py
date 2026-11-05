"""Prueft alle fuenf Platinen: Routing sauber, Netzliste = Absicht."""
import importlib.util, sys
from pathlib import Path
from kiedit.core.netlist import build_netlist

SOLL = {
 "01_not": {"VCC":{("J1","1"),("R2","1"),("SW1","1")},
            "GND":{("J1","2"),("R1","2"),("Q1","S"),("D1","2")},
            "IN":{("SW1","2"),("R1","1"),("Q1","G")},
            "OUT":{("R2","2"),("Q1","D"),("R3","1")},
            "LED":{("R3","2"),("D1","1")}},
 "02_nand":{"VCC":{("J1","1"),("SW1","1"),("SW2","1"),("R3","1")},
            "GND":{("J1","2"),("R1","2"),("R2","2"),("Q1","S"),("D1","2")},
            "IN_A":{("SW1","2"),("R1","1"),("Q1","G")},
            "IN_B":{("SW2","2"),("R2","1"),("Q2","G")},
            "MID":{("Q1","D"),("Q2","S")},
            "OUT":{("Q2","D"),("R3","2"),("R4","1")},
            "LED":{("R4","2"),("D1","1")}},
 "03_nor": {"VCC":{("J1","1"),("SW1","1"),("SW2","1"),("R3","1")},
            "GND":{("J1","2"),("R1","2"),("R2","2"),("Q1","S"),("Q2","S"),("D1","2")},
            "IN_A":{("SW1","2"),("R1","1"),("Q1","G")},
            "IN_B":{("SW2","2"),("R2","1"),("Q2","G")},
            "OUT":{("Q1","D"),("Q2","D"),("R3","2"),("R4","1")},
            "LED":{("R4","2"),("D1","1")}},
 "04_and": {"VCC":{("J1","1"),("SW1","1"),("SW2","1"),("R3","1"),("R5","1")},
            "GND":{("J1","2"),("R1","2"),("R2","2"),("Q1","S"),("Q3","S"),("D1","2")},
            "IN_A":{("SW1","2"),("R1","1"),("Q1","G")},
            "IN_B":{("SW2","2"),("R2","1"),("Q2","G")},
            "MID":{("Q1","D"),("Q2","S")},
            "NAND":{("Q2","D"),("R3","2"),("Q3","G")},
            "OUT":{("Q3","D"),("R5","2"),("R4","1")},
            "LED":{("R4","2"),("D1","1")}},
 "05_or":  {"VCC":{("J1","1"),("SW1","1"),("SW2","1"),("R3","1"),("R5","1")},
            "GND":{("J1","2"),("R1","2"),("R2","2"),("Q1","S"),("Q2","S"),("Q3","S"),("D1","2")},
            "IN_A":{("SW1","2"),("R1","1"),("Q1","G")},
            "IN_B":{("SW2","2"),("R2","1"),("Q2","G")},
            "NOR":{("Q1","D"),("Q2","D"),("R3","2"),("Q3","G")},
            "OUT":{("Q3","D"),("R5","2"),("R4","1")},
            "LED":{("R4","2"),("D1","1")}},
}

fehler = 0
for name, soll in SOLL.items():
    path = Path(__file__).parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    pb = mod.pb
    probleme = [str(p) for p in pb.check()]
    ist = {n.name: {(p[0], p[1]) for p in n.pins} for n in build_netlist(pb.project).nets}
    abweichung = []
    for netz, pins in soll.items():
        if netz not in ist:            abweichung.append(f"Netz {netz} fehlt")
        elif ist[netz] != pins:        abweichung.append(f"{netz}: {ist[netz] ^ pins}")
    extra = set(ist) - set(soll)
    if extra: abweichung.append(f"unerwartete Netze {extra}")
    ok = not probleme and not abweichung
    fehler += 0 if ok else 1
    print(f"{'OK  ' if ok else 'FEHL'} {name:9s} {len(ist)} Netze")
    for z in probleme + abweichung: print("       ", z)
sys.exit(1 if fehler else 0)
