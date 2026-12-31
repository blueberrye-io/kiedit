"""Component library — defines available components and their pin layouts."""

from __future__ import annotations

from kiedit.core.model.component import ComponentDef, Pin


def _dip_pins(pin_count: int, row_span: int) -> list[Pin]:
    """Generate pins for a DIP package.

    DIP packages have two rows of pins separated by row_span grid positions.
    Pins are numbered 1..N counter-clockwise (standard IC convention):
    left column top-to-bottom = pins 1..N/2,
    right column bottom-to-top = pins N/2+1..N.
    """
    half = pin_count // 2
    pins = []
    # Left column (pins 1 to half): top to bottom
    for i in range(half):
        pins.append(Pin(
            name=f"pin{i + 1}",
            row_offset=i,
            col_offset=0,
            pin_number=str(i + 1),
        ))
    # Right column (pins half+1 to N): bottom to top
    for i in range(half):
        pins.append(Pin(
            name=f"pin{half + i + 1}",
            row_offset=half - 1 - i,
            col_offset=row_span,
            pin_number=str(half + i + 1),
        ))
    return pins


# ── Passive Components ──────────────────────────────────────────────

RESISTOR = ComponentDef(
    name="Resistor",
    category="passive",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=4, pin_number="2"),  # 4 * 2.54 = 10.16mm
    ],
    kicad_symbol="Device:R",
    kicad_footprint="Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal",
    description="Axial resistor, 10.16mm pin spacing (4 grid units at 2.54mm)",
)

CAPACITOR_CERAMIC = ComponentDef(
    name="Capacitor_Ceramic",
    category="passive",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),  # 5.08mm
    ],
    kicad_symbol="Device:C",
    kicad_footprint="Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
    description="Ceramic disc capacitor, 5.08mm pin spacing (2 grid units)",
)

CAPACITOR_100NF = ComponentDef(
    name="Capacitor_100nF",
    category="passive",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Device:C",
    kicad_footprint="Capacitor_THT:C_Disc_D3.0mm_W1.6mm_P2.50mm",
    description="100nF ceramic decoupling capacitor",
)

ELECTROLYTIC_CAP = ComponentDef(
    name="Capacitor_Electrolytic",
    category="passive",
    pins=[
        Pin(name="+", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="-", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Device:CP",
    kicad_footprint="Capacitor_THT:CP_Radial_D5.0mm_P2.50mm",
    description="Electrolytic capacitor, polarized, 5.08mm spacing",
)

# ── LEDs ────────────────────────────────────────────────────────────

LED = ComponentDef(
    name="LED",
    category="optoelectronic",
    pins=[
        Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),  # Anode
        Pin(name="K", row_offset=0, col_offset=1, pin_number="2"),  # Kathode
    ],
    kicad_symbol="Device:LED",
    kicad_footprint="LED_THT:LED_D3.0mm",
    description="3mm LED, 2.54mm pin spacing",
)

# ── ICs ─────────────────────────────────────────────────────────────

ATMEGA328P_PU = ComponentDef(
    name="ATMega328P-PU",
    category="mcu",
    pins=_dip_pins(28, row_span=3),  # DIP-28, 3 grid units wide (7.62mm)
    kicad_symbol="MCU_Microchip_ATmega:ATmega328P-PU",
    kicad_footprint="Package_DIP:DIP-28_W7.62mm",
    description="ATMega328P in DIP-28 package",
)

# Named pins for ATMega328P convenience
_ATMEGA328P_PIN_NAMES = {
    "1": "RESET", "2": "PD0/RXD", "3": "PD1/TXD", "4": "PD2",
    "5": "PD3", "6": "PD4", "7": "VCC", "8": "GND",
    "9": "PB6/XTAL1", "10": "PB7/XTAL2", "11": "PD5", "12": "PD6",
    "13": "PD7", "14": "PB0", "15": "PB1", "16": "PB2/SS",
    "17": "PB3/MOSI", "18": "PB4/MISO", "19": "PB5/SCK", "20": "AVCC",
    "21": "AREF", "22": "GND2", "23": "PC0/A0", "24": "PC1/A1",
    "25": "PC2/A2", "26": "PC3/A3", "27": "PC4/SDA", "28": "PC5/SCL",
}
for pin in ATMEGA328P_PU.pins:
    if pin.pin_number in _ATMEGA328P_PIN_NAMES:
        pin.name = _ATMEGA328P_PIN_NAMES[pin.pin_number]

# ── Connectors ──────────────────────────────────────────────────────

def make_pin_header_1xN(n: int) -> ComponentDef:
    """Create a 1xN single-row pin header."""
    pins = [
        Pin(name=f"pin{i + 1}", row_offset=i, col_offset=0, pin_number=str(i + 1))
        for i in range(n)
    ]
    return ComponentDef(
        name=f"PinHeader_1x{n}",
        category="connector",
        pins=pins,
        kicad_symbol=f"Connector_Generic:Conn_01x{n:02d}",
        kicad_footprint=f"Connector_PinHeader_2.54mm:PinHeader_1x{n:02d}_P2.54mm_Vertical",
        description=f"1x{n} pin header, 2.54mm pitch",
    )


def make_pin_header_2xN(n: int) -> ComponentDef:
    """Create a 2xN dual-row pin header."""
    pins = []
    for i in range(n):
        pins.append(Pin(
            name=f"pin{2 * i + 1}", row_offset=i, col_offset=0,
            pin_number=str(2 * i + 1),
        ))
        pins.append(Pin(
            name=f"pin{2 * i + 2}", row_offset=i, col_offset=1,
            pin_number=str(2 * i + 2),
        ))
    return ComponentDef(
        name=f"PinHeader_2x{n}",
        category="connector",
        pins=pins,
        kicad_symbol=f"Connector_Generic:Conn_02x{n:02d}_Odd_Even",
        kicad_footprint=f"Connector_PinHeader_2.54mm:PinHeader_2x{n:02d}_P2.54mm_Vertical",
        description=f"2x{n} pin header, 2.54mm pitch",
    )


PIN_HEADER_1X3 = make_pin_header_1xN(3)
PIN_HEADER_1X6 = make_pin_header_1xN(6)
PIN_HEADER_1X8 = make_pin_header_1xN(8)
PIN_HEADER_2X3 = make_pin_header_2xN(3)  # ISP header


# ── Switches ───────────────────────────────────────────────────────

PUSHBUTTON = ComponentDef(
    name="Pushbutton",
    category="switch",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Switch:SW_Push",
    kicad_footprint="Button_Switch_THT:SW_PUSH_6mm_H4.3mm",
    description="Tactile pushbutton, 5.08mm pin spacing",
)

# ── Potentiometers ─────────────────────────────────────────────────

POTENTIOMETER = ComponentDef(
    name="Potentiometer",
    category="passive",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="W", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="3", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Device:R_Potentiometer",
    kicad_footprint="Potentiometer_THT:Potentiometer_Vishay_T73YP_Vertical",
    description="Trimmer potentiometer, 2.54mm pin spacing",
)

# ── Diodes ─────────────────────────────────────────────────────────

DIODE = ComponentDef(
    name="Diode",
    category="semiconductor",
    pins=[
        Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="K", row_offset=0, col_offset=3, pin_number="2"),
    ],
    kicad_symbol="Device:D",
    kicad_footprint="Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    description="Signal/rectifier diode (e.g. 1N4148, 1N4007), 7.62mm spacing",
)

ZENER_DIODE = ComponentDef(
    name="Zener_Diode",
    category="semiconductor",
    pins=[
        Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="K", row_offset=0, col_offset=3, pin_number="2"),
    ],
    kicad_symbol="Device:D_Zener",
    kicad_footprint="Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    description="Zener diode, 7.62mm spacing",
)

# ── Transistors (TO-92) ────────────────────────────────────────────

TRANSISTOR_NPN = ComponentDef(
    name="Transistor_NPN",
    category="semiconductor",
    pins=[
        Pin(name="E", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="B", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="C", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Device:Q_NPN_EBC",
    kicad_footprint="Package_TO_SOT_THT:TO-92_Inline",
    description="NPN transistor TO-92, EBC pinout (e.g. PN2222A, 2N3904)",
)

TRANSISTOR_PNP = ComponentDef(
    name="Transistor_PNP",
    category="semiconductor",
    pins=[
        Pin(name="E", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="B", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="C", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Device:Q_PNP_EBC",
    kicad_footprint="Package_TO_SOT_THT:TO-92_Inline",
    description="PNP transistor TO-92, EBC pinout (e.g. 2N3906)",
)

MOSFET_N = ComponentDef(
    name="MOSFET_N",
    category="semiconductor",
    pins=[
        Pin(name="D", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="G", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="S", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Device:Q_NMOS_DGS",
    kicad_footprint="Package_TO_SOT_THT:TO-92_Inline",
    description="N-channel MOSFET TO-92 (e.g. BS170, 2N7000)",
)

JFET_N = ComponentDef(
    name="JFET_N",
    category="semiconductor",
    pins=[
        Pin(name="G", row_offset=0, col_offset=0, pin_number="3"),
        Pin(name="S", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="D", row_offset=0, col_offset=2, pin_number="1"),
    ],
    kicad_symbol="Device:Q_NJFET_DSG",
    kicad_footprint="Package_TO_SOT_THT:TO-92_Inline",
    description="N-channel JFET TO-92, DSG pinout (e.g. J111, J112, J113)",
)

# ── Voltage Regulators (TO-220) ────────────────────────────────────

REGULATOR_7805 = ComponentDef(
    name="Regulator_7805",
    category="regulator",
    pins=[
        Pin(name="IN", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="GND", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="OUT", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Regulator_Linear:L7805",
    kicad_footprint="Package_TO_SOT_THT:TO-220-3_Vertical",
    description="7805 5V voltage regulator, TO-220",
)

REGULATOR_7812 = ComponentDef(
    name="Regulator_7812",
    category="regulator",
    pins=[
        Pin(name="IN", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="GND", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="OUT", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Regulator_Linear:L7812",
    kicad_footprint="Package_TO_SOT_THT:TO-220-3_Vertical",
    description="7812 12V voltage regulator, TO-220",
)

REGULATOR_LM317 = ComponentDef(
    name="Regulator_LM317",
    category="regulator",
    pins=[
        Pin(name="ADJ", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="OUT", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="IN", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Regulator_Linear:LM317_TO-220",
    kicad_footprint="Package_TO_SOT_THT:TO-220-3_Vertical",
    description="LM317 adjustable voltage regulator, TO-220",
)

# ── ICs (DIP-8) ────────────────────────────────────────────────────

NE555 = ComponentDef(
    name="NE555",
    category="ic",
    pins=_dip_pins(8, row_span=3),
    kicad_symbol="Timer:NE555",
    kicad_footprint="Package_DIP:DIP-8_W7.62mm",
    description="555 timer IC, DIP-8",
)

_NE555_PIN_NAMES = {
    "1": "GND", "2": "TRIG", "3": "OUT", "4": "RESET",
    "5": "CTRL", "6": "THRES", "7": "DISCH", "8": "VCC",
}
for pin in NE555.pins:
    if pin.pin_number in _NE555_PIN_NAMES:
        pin.name = _NE555_PIN_NAMES[pin.pin_number]

LM358 = ComponentDef(
    name="LM358",
    category="ic",
    pins=_dip_pins(8, row_span=3),
    kicad_symbol="Amplifier_Operational:LM358",
    kicad_footprint="Package_DIP:DIP-8_W7.62mm",
    description="LM358 dual op-amp, DIP-8",
)

_LM358_PIN_NAMES = {
    "1": "OUT_A", "2": "IN_A-", "3": "IN_A+", "4": "VEE",
    "5": "IN_B+", "6": "IN_B-", "7": "OUT_B", "8": "VCC",
}
for pin in LM358.pins:
    if pin.pin_number in _LM358_PIN_NAMES:
        pin.name = _LM358_PIN_NAMES[pin.pin_number]

# ── ICs (DIP-14) ───────────────────────────────────────────────────

LM324 = ComponentDef(
    name="LM324",
    category="ic",
    pins=_dip_pins(14, row_span=3),
    kicad_symbol="Amplifier_Operational:LM324",
    kicad_footprint="Package_DIP:DIP-14_W7.62mm",
    description="LM324 quad op-amp, DIP-14",
)

_LM324_PIN_NAMES = {
    "1": "OUT1", "2": "IN1-", "3": "IN1+", "4": "VCC",
    "5": "IN2+", "6": "IN2-", "7": "OUT2", "8": "OUT3",
    "9": "IN3-", "10": "IN3+", "11": "GND", "12": "IN4+",
    "13": "IN4-", "14": "OUT4",
}
for pin in LM324.pins:
    if pin.pin_number in _LM324_PIN_NAMES:
        pin.name = _LM324_PIN_NAMES[pin.pin_number]

LM386 = ComponentDef(
    name="LM386",
    category="ic",
    pins=_dip_pins(8, row_span=3),
    kicad_symbol="Amplifier_Audio:LM386",
    kicad_footprint="Package_DIP:DIP-8_W7.62mm",
    description="LM386 audio amplifier, DIP-8",
)

_LM386_PIN_NAMES = {
    "1": "GAIN1", "2": "IN-", "3": "IN+", "4": "GND",
    "5": "OUT", "6": "VS", "7": "BYPASS", "8": "GAIN2",
}
for pin in LM386.pins:
    if pin.pin_number in _LM386_PIN_NAMES:
        pin.name = _LM386_PIN_NAMES[pin.pin_number]

ATTINY85 = ComponentDef(
    name="ATtiny85",
    category="mcu",
    pins=_dip_pins(8, row_span=3),
    kicad_symbol="MCU_Microchip_ATtiny:ATtiny85-20PU",
    kicad_footprint="Package_DIP:DIP-8_W7.62mm",
    description="ATtiny85 microcontroller, DIP-8",
)

_ATTINY85_PIN_NAMES = {
    "1": "PB5/RESET", "2": "PB3", "3": "PB4", "4": "GND",
    "5": "PB0/MOSI", "6": "PB1/MISO", "7": "PB2/SCK", "8": "VCC",
}
for pin in ATTINY85.pins:
    if pin.pin_number in _ATTINY85_PIN_NAMES:
        pin.name = _ATTINY85_PIN_NAMES[pin.pin_number]

# ── ICs (DIP-16) ───────────────────────────────────────────────────

CD4017 = ComponentDef(
    name="CD4017",
    category="ic",
    pins=_dip_pins(16, row_span=3),
    kicad_symbol="4xxx:CD4017",
    kicad_footprint="Package_DIP:DIP-16_W7.62mm",
    description="CD4017 decade counter, DIP-16",
)

_CD4017_PIN_NAMES = {
    "1": "Q5", "2": "Q1", "3": "Q0", "4": "Q2",
    "5": "Q6", "6": "Q7", "7": "Q3", "8": "VSS",
    "9": "Q8", "10": "Q4", "11": "Q9", "12": "CO",
    "13": "CLK_INH", "14": "CLK", "15": "RESET", "16": "VDD",
}
for pin in CD4017.pins:
    if pin.pin_number in _CD4017_PIN_NAMES:
        pin.name = _CD4017_PIN_NAMES[pin.pin_number]

HC74595 = ComponentDef(
    name="74HC595",
    category="ic",
    pins=_dip_pins(16, row_span=3),
    kicad_symbol="74xx:74HC595",
    kicad_footprint="Package_DIP:DIP-16_W7.62mm",
    description="74HC595 8-bit shift register, DIP-16",
)

_74HC595_PIN_NAMES = {
    "1": "QB", "2": "QC", "3": "QD", "4": "QE",
    "5": "QF", "6": "QG", "7": "QH", "8": "GND",
    "9": "QH'", "10": "SRCLR", "11": "SRCLK", "12": "RCLK",
    "13": "OE", "14": "SER", "15": "QA", "16": "VCC",
}
for pin in HC74595.pins:
    if pin.pin_number in _74HC595_PIN_NAMES:
        pin.name = _74HC595_PIN_NAMES[pin.pin_number]

L293D = ComponentDef(
    name="L293D",
    category="ic",
    pins=_dip_pins(16, row_span=3),
    kicad_symbol="Driver_Motor:L293D",
    kicad_footprint="Package_DIP:DIP-16_W7.62mm",
    description="L293D dual H-bridge motor driver, DIP-16",
)

_L293D_PIN_NAMES = {
    "1": "EN12", "2": "IN1", "3": "OUT1", "4": "GND",
    "5": "GND", "6": "OUT2", "7": "IN2", "8": "VCC2",
    "9": "EN34", "10": "IN3", "11": "OUT3", "12": "GND",
    "13": "GND", "14": "OUT4", "15": "IN4", "16": "VCC1",
}
for pin in L293D.pins:
    if pin.pin_number in _L293D_PIN_NAMES:
        pin.name = _L293D_PIN_NAMES[pin.pin_number]

# ── ICs (DIP-14) — 74HCT Logic ─────────────────────────────────────


def _make_74_quad_gate(name, symbol, description, pin_names):
    """Helper for quad 2-input gate ICs (74xx00, 08, 32, 86)."""
    ic = ComponentDef(
        name=name, category="ic",
        pins=_dip_pins(14, row_span=3),
        kicad_symbol=symbol,
        kicad_footprint="Package_DIP:DIP-14_W7.62mm",
        description=description,
    )
    for pin in ic.pins:
        if pin.pin_number in pin_names:
            pin.name = pin_names[pin.pin_number]
    return ic


_QUAD_GATE_PINS = {
    "1": "1A", "2": "1B", "3": "1Y", "4": "2A", "5": "2B", "6": "2Y",
    "7": "GND", "8": "3Y", "9": "3A", "10": "3B", "11": "4Y",
    "12": "4A", "13": "4B", "14": "VCC",
}

HCT00 = _make_74_quad_gate(
    "74HCT00", "74xx:74HCT00", "74HCT00 quad NAND gate, DIP-14", _QUAD_GATE_PINS)
HCT08 = _make_74_quad_gate(
    "74HCT08", "74xx:74HCT08", "74HCT08 quad AND gate, DIP-14", _QUAD_GATE_PINS)
HCT32 = _make_74_quad_gate(
    "74HCT32", "74xx:74HCT32", "74HCT32 quad OR gate, DIP-14", _QUAD_GATE_PINS)
HCT86 = _make_74_quad_gate(
    "74HCT86", "74xx:74HCT86", "74HCT86 quad XOR gate, DIP-14", _QUAD_GATE_PINS)

HCT04 = ComponentDef(
    name="74HCT04", category="ic",
    pins=_dip_pins(14, row_span=3),
    kicad_symbol="74xx:74HCT04",
    kicad_footprint="Package_DIP:DIP-14_W7.62mm",
    description="74HCT04 hex inverter, DIP-14",
)

_HCT04_PIN_NAMES = {
    "1": "1A", "2": "1Y", "3": "2A", "4": "2Y", "5": "3A", "6": "3Y",
    "7": "GND", "8": "4Y", "9": "4A", "10": "5Y", "11": "5A",
    "12": "6Y", "13": "6A", "14": "VCC",
}
for pin in HCT04.pins:
    if pin.pin_number in _HCT04_PIN_NAMES:
        pin.name = _HCT04_PIN_NAMES[pin.pin_number]

HCT74 = ComponentDef(
    name="74HCT74", category="ic",
    pins=_dip_pins(14, row_span=3),
    kicad_symbol="74xx:74HCT74",
    kicad_footprint="Package_DIP:DIP-14_W7.62mm",
    description="74HCT74 dual D flip-flop, DIP-14",
)

_HCT74_PIN_NAMES = {
    "1": "1CLR", "2": "1D", "3": "1CLK", "4": "1PRE",
    "5": "1Q", "6": "1Q_N", "7": "GND",
    "8": "2Q_N", "9": "2Q", "10": "2PRE", "11": "2CLK",
    "12": "2D", "13": "2CLR", "14": "VCC",
}
for pin in HCT74.pins:
    if pin.pin_number in _HCT74_PIN_NAMES:
        pin.name = _HCT74_PIN_NAMES[pin.pin_number]

HCT138 = ComponentDef(
    name="74HCT138", category="ic",
    pins=_dip_pins(16, row_span=3),
    kicad_symbol="74xx:74HCT138",
    kicad_footprint="Package_DIP:DIP-16_W7.62mm",
    description="74HCT138 3-to-8 decoder, DIP-16",
)

_HCT138_PIN_NAMES = {
    "1": "A0", "2": "A1", "3": "A2", "4": "E1", "5": "E2", "6": "E3",
    "7": "Y7", "8": "GND", "9": "Y6", "10": "Y5", "11": "Y4",
    "12": "Y3", "13": "Y2", "14": "Y1", "15": "Y0", "16": "VCC",
}
for pin in HCT138.pins:
    if pin.pin_number in _HCT138_PIN_NAMES:
        pin.name = _HCT138_PIN_NAMES[pin.pin_number]

HCT164 = ComponentDef(
    name="74HCT164", category="ic",
    pins=_dip_pins(14, row_span=3),
    kicad_symbol="74xx:74HCT164",
    kicad_footprint="Package_DIP:DIP-14_W7.62mm",
    description="74HCT164 8-bit shift register (serial-in parallel-out), DIP-14",
)

_HCT164_PIN_NAMES = {
    "1": "DSA", "2": "DSB", "3": "Q0", "4": "Q1", "5": "Q2", "6": "Q3",
    "7": "GND", "8": "CLK", "9": "CLR", "10": "Q4", "11": "Q5",
    "12": "Q6", "13": "Q7", "14": "VCC",
}
for pin in HCT164.pins:
    if pin.pin_number in _HCT164_PIN_NAMES:
        pin.name = _HCT164_PIN_NAMES[pin.pin_number]


def _make_logic(name, description, pin_names):
    """74xx logic IC in a DIP package, pins named in order from pin 1."""
    ic = ComponentDef(
        name=name, category="ic",
        pins=_dip_pins(len(pin_names), row_span=3),
        kicad_symbol=f"74xx:{name}",
        kicad_footprint=f"Package_DIP:DIP-{len(pin_names)}_W7.62mm",
        description=f"{name} {description}, DIP-{len(pin_names)}",
    )
    for pin, pin_name in zip(ic.pins, pin_names, strict=True):
        pin.name = pin_name
    return ic


HCT02 = _make_logic(
    "74HCT02", "quad NOR gate",
    "1Y 1A 1B 2Y 2A 2B GND 3A 3B 3Y 4A 4B 4Y VCC".split())
HCT112 = _make_logic(
    "74HCT112", "dual JK flip-flop, negative edge",
    "1CLK 1K 1J 1PRE 1Q 1Q_N 2Q_N GND 2Q 2PRE 2J 2K 2CLK 2CLR 1CLR VCC".split())

HCT151 = _make_logic(
    "74HCT151", "8-to-1 multiplexer",
    "D3 D2 D1 D0 Y W G GND C B A D7 D6 D5 D4 VCC".split())
HCT157 = _make_logic(
    "74HCT157", "quad 2-to-1 multiplexer",
    "S 1I0 1I1 1Y 2I0 2I1 2Y GND 3Y 3I1 3I0 4Y 4I1 4I0 E VCC".split())
HCT161 = _make_logic(
    "74HCT161", "4-bit synchronous binary counter",
    "CLR CLK P0 P1 P2 P3 ENP GND LOAD ENT Q3 Q2 Q1 Q0 RCO VCC".split())
HCT165 = _make_logic(
    "74HCT165", "8-bit shift register (parallel-in serial-out)",
    "SH_LD CLK E F G H QH_N GND QH SER A B C D CLK_INH VCC".split())
HCT245 = _make_logic(
    "74HCT245", "octal bus transceiver",
    "DIR A1 A2 A3 A4 A5 A6 A7 A8 GND B8 B7 B6 B5 B4 B3 B2 B1 OE VCC".split())
ATTINY13A = ComponentDef(
    name="ATtiny13A", category="mcu",
    pins=[Pin(name=n, row_offset=p.row_offset, col_offset=p.col_offset, pin_number=p.pin_number)
          for p, n in zip(_dip_pins(8, row_span=3),
                          "RESET PB3 PB4 GND PB0 PB1 PB2 VCC".split(), strict=True)],
    kicad_symbol="MCU_Microchip_ATtiny:ATtiny13A-P",
    kicad_footprint="Package_DIP:DIP-8_W7.62mm",
    description="ATtiny13A microcontroller, 1 KB flash, DIP-8",
)
DRV5013 = ComponentDef(
    name="DRV5013", category="sensor",
    pins=[
        Pin(name="VCC", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="GND", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="OUT", row_offset=0, col_offset=2, pin_number="3"),
    ],
    kicad_symbol="Sensor_Magnetic:DRV5013xxxxLPG",
    kicad_footprint="Package_TO_SOT_THT:TO-92_Inline",
    description="DRV5013 digital-latch Hall sensor, TO-92, open drain",
)

# ── Oscillators ────────────────────────────────────────────────────

CRYSTAL = ComponentDef(
    name="Crystal",
    category="passive",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Device:Crystal",
    kicad_footprint="Crystal:Crystal_HC49-4H_Vertical",
    description="Crystal oscillator HC49 (e.g. 16MHz), 5.08mm spacing",
)

# ── Electromechanical ──────────────────────────────────────────────

BUZZER = ComponentDef(
    name="Buzzer",
    category="electromechanical",
    pins=[
        Pin(name="+", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="-", row_offset=0, col_offset=3, pin_number="2"),
    ],
    kicad_symbol="Device:Buzzer",
    kicad_footprint="Buzzer_Beeper:Buzzer_12x9.5RM7.6",
    description="Piezo buzzer, 7.62mm pin spacing",
)

SPEAKER = ComponentDef(
    name="Speaker",
    category="electromechanical",
    pins=[
        Pin(name="+", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="-", row_offset=0, col_offset=4, pin_number="2"),
    ],
    kicad_symbol="Device:Speaker",
    kicad_footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    description="Speaker (wired via pin header), 10.16mm spacing",
)

# ── Sensors ────────────────────────────────────────────────────────

LDR = ComponentDef(
    name="LDR",
    category="sensor",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Device:R_Photo",
    kicad_footprint="Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P5.08mm_Horizontal",
    description="Light-dependent resistor (photoresistor), 5.08mm spacing",
)

NTC_THERMISTOR = ComponentDef(
    name="NTC_Thermistor",
    category="sensor",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Device:Thermistor_NTC",
    kicad_footprint="Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P5.08mm_Horizontal",
    description="NTC thermistor, 5.08mm spacing",
)

# ── More LEDs ──────────────────────────────────────────────────────

LED_5MM = ComponentDef(
    name="LED_5mm",
    category="optoelectronic",
    pins=[
        Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="K", row_offset=0, col_offset=1, pin_number="2"),
    ],
    kicad_symbol="Device:LED",
    kicad_footprint="LED_THT:LED_D5.0mm",
    description="5mm LED, 2.54mm pin spacing",
)

LED_RGB = ComponentDef(
    name="LED_RGB",
    category="optoelectronic",
    pins=[
        Pin(name="R", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="K", row_offset=0, col_offset=1, pin_number="2"),
        Pin(name="G", row_offset=0, col_offset=2, pin_number="3"),
        Pin(name="B", row_offset=0, col_offset=3, pin_number="4"),
    ],
    kicad_symbol="Device:LED_RGBA",
    kicad_footprint="LED_THT:LED_D5.0mm-4_RGB",
    description="5mm RGB LED, common cathode, 4 pins",
)

IR_LED = ComponentDef(
    name="IR_LED",
    category="optoelectronic",
    pins=[
        Pin(name="A", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="K", row_offset=0, col_offset=1, pin_number="2"),
    ],
    kicad_symbol="Device:LED_ALT",
    kicad_footprint="LED_THT:LED_D5.0mm",
    description="Infrared LED, 2.54mm pin spacing",
)

# ── Screw Terminals ────────────────────────────────────────────────

SCREW_TERMINAL_2 = ComponentDef(
    name="ScrewTerminal_2",
    category="connector",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Connector:Screw_Terminal_01x02",
    kicad_footprint="TerminalBlock:TerminalBlock_bornier-2_P5.08mm",
    description="2-pin screw terminal, 5.08mm pitch",
)

SCREW_TERMINAL_3 = ComponentDef(
    name="ScrewTerminal_3",
    category="connector",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="2", row_offset=0, col_offset=2, pin_number="2"),
        Pin(name="3", row_offset=0, col_offset=4, pin_number="3"),
    ],
    kicad_symbol="Connector:Screw_Terminal_01x03",
    kicad_footprint="TerminalBlock:TerminalBlock_bornier-3_P5.08mm",
    description="3-pin screw terminal, 5.08mm pitch",
)


# ── Library Registry ────────────────────────────────────────────────

HCT14 = ComponentDef(
    name="74HCT14", category="ic",
    pins=_dip_pins(14, row_span=3),
    kicad_symbol="74xx:74HCT14",
    kicad_footprint="Package_DIP:DIP-14_W7.62mm",
    description="74HCT14 hex Schmitt-trigger inverter, DIP-14",
)

HCT390 = ComponentDef(
    name="74HCT390", category="ic",
    pins=_dip_pins(16, row_span=3),
    kicad_symbol="74xx:74HC390",
    kicad_footprint="Package_DIP:DIP-16_W7.62mm",
    description="74HCT390 dual decade counter (÷2 and ÷5), DIP-16",
)

# Tactile switch with all four legs, seated across the breadboard channel.
# Legs facing each other over the channel (1/1b, 2/2b) are joined inside the
# switch; pressing connects side 1 with side 2.
PUSHBUTTON_4 = ComponentDef(
    name="Pushbutton_4", category="electromechanical",
    pins=[
        Pin(name="1", row_offset=0, col_offset=0, pin_number="1"),
        Pin(name="1b", row_offset=1, col_offset=0, pin_number="1b"),
        Pin(name="2b", row_offset=0, col_offset=2, pin_number="2b"),
        Pin(name="2", row_offset=1, col_offset=2, pin_number="2"),
    ],
    kicad_symbol="Switch:SW_Push",
    kicad_footprint="Button_Switch_THT:SW_PUSH_6mm",
    description="Tactile switch 6x6 mm, four legs across the channel",
)


COMPONENT_LIBRARY: dict[str, ComponentDef] = {
    # Passive
    "Resistor": RESISTOR,
    "Capacitor_Ceramic": CAPACITOR_CERAMIC,
    "Capacitor_100nF": CAPACITOR_100NF,
    "Capacitor_Electrolytic": ELECTROLYTIC_CAP,
    "Potentiometer": POTENTIOMETER,
    "Crystal": CRYSTAL,
    # Switches
    "Pushbutton": PUSHBUTTON,
    # Semiconductors
    "Diode": DIODE,
    "Zener_Diode": ZENER_DIODE,
    "Transistor_NPN": TRANSISTOR_NPN,
    "Transistor_PNP": TRANSISTOR_PNP,
    "MOSFET_N": MOSFET_N,
    "JFET_N": JFET_N,
    # Voltage regulators
    "Regulator_7805": REGULATOR_7805,
    "Regulator_7812": REGULATOR_7812,
    "Regulator_LM317": REGULATOR_LM317,
    # Optoelectronics
    "LED": LED,
    "LED_5mm": LED_5MM,
    "LED_RGB": LED_RGB,
    "IR_LED": IR_LED,
    # Sensors
    "DRV5013": DRV5013,
    "LDR": LDR,
    "NTC_Thermistor": NTC_THERMISTOR,
    # ICs — Timer / Amplifier
    "NE555": NE555,
    "LM358": LM358,
    "LM324": LM324,
    "LM386": LM386,
    # ICs — Logic (CMOS)
    "CD4017": CD4017,
    "74HC595": HC74595,
    # ICs — Logic (74HCT)
    "74HCT00": HCT00,
    "74HCT02": HCT02,
    "74HCT04": HCT04,
    "74HCT08": HCT08,
    "74HCT14": HCT14,
    "74HCT32": HCT32,
    "74HCT74": HCT74,
    "74HCT86": HCT86,
    "74HCT112": HCT112,
    "74HCT138": HCT138,
    "74HCT151": HCT151,
    "74HCT157": HCT157,
    "74HCT161": HCT161,
    "74HCT164": HCT164,
    "74HCT165": HCT165,
    "74HCT245": HCT245,
    "74HCT390": HCT390,
    # ICs — Motor driver
    "L293D": L293D,
    # ICs — Microcontroller
    "ATMega328P-PU": ATMEGA328P_PU,
    "ATtiny13A": ATTINY13A,
    "ATtiny85": ATTINY85,
    # Electromechanical
    "Pushbutton_4": PUSHBUTTON_4,
    "Buzzer": BUZZER,
    "Speaker": SPEAKER,
    # Connectors — Pin headers
    "PinHeader_1x3": PIN_HEADER_1X3,
    "PinHeader_1x6": PIN_HEADER_1X6,
    "PinHeader_1x8": PIN_HEADER_1X8,
    "PinHeader_2x3": PIN_HEADER_2X3,
    # Connectors — Screw terminals
    "ScrewTerminal_2": SCREW_TERMINAL_2,
    "ScrewTerminal_3": SCREW_TERMINAL_3,
}


def get_component(name: str) -> ComponentDef:
    """Look up a component definition by name."""
    if name not in COMPONENT_LIBRARY:
        available = ", ".join(COMPONENT_LIBRARY.keys())
        raise KeyError(f"Unknown component '{name}'. Available: {available}")
    return COMPONENT_LIBRARY[name]


def list_components() -> list[str]:
    """List all available component names."""
    return list(COMPONENT_LIBRARY.keys())
