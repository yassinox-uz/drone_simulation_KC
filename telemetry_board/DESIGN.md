# Drone telemetry board: design notes

Files: `kicad/telemetry.kicad_pro|sch|pcb`, `bom.csv`, `generate_board.py` (builds everything), `check_design.py` (my own checks).

> **Status (KiCad 10.0.8, run with `kicad-cli`).** ERC: 0 errors. DRC with zones refilled and schematic parity: 0 errors, 0 unconnected items, 0 clearance violations. The only warnings left are (a) the standard KiCad libraries are not registered in the library tables, which is cosmetic because the symbols are embedded; and (b) the 4 mounting holes exist only on the PCB. Reports: `erc.json`, `drc.json`.

## 1. Architecture

```
 micro-USB ─► ESP32-DevKitC V4 ──3V3──┬──────────────┬─────────────┬───► I2C_OUT (J6)
 (5 V, power   (on-board regulator)   │              │             │
  + programming)      │GPIO21=SDA─────┼──┬───────────┼──┬──────────┘
                      │GPIO22=SCL─────┼──┼──┬────────┼──┼──┐
                      │GPIO19◄──INT───┼──┼──┼─ MPU6050 (J4, 0x68)
                      │GPIO4──330R──LED    │  │ BMP280 (J5, 0x76)
                      └──GND──────────┴──┴──┴────────┴──┴──┘   4.7k pull-ups R2/R3 to 3V3
```

- **Power.** USB 5 V goes into the DevKit and its regulator makes 3.3 V. This board takes 3V3 from header pin J2.1 and feeds the sensors from it. The DevKit's 5V pin (J2.19) is deliberately **not connected**. Espressif says to use one and only one power source, so a second 5 V feed would fight USB.
- **Bus.** I2C is a two-wire open-drain bus. Devices only pull the line low and resistors pull it high. That is why SDA and SCL each need a pull-up to 3V3, and why all devices must share the 3.3 V logic level.
- **Why GPIO21/22.** They are the ESP32's default I2C pins (Espressif's pin table lists them as plain GPIO; the Arduino default mapping is the common convention). Neither is a boot-strapping pin, so nothing at power-up can interfere with them.
- **Why 3V3 and not 5V for the sensors.** Powering them at 3.3 V guarantees SDA/SCL swing only to 3.3 V, which the ESP32 requires. Some breakouts have regulators and some do not, so staying at 3.3 V is the safe, uniform choice.

## 2. Connections (all from verified tables)

ESP32-DevKitC V4 header tables, read from Espressif's user guide. Position 1 is at the antenna end and position 19 at the USB end.

| Net | ESP32 pin | Goes to |
|---|---|---|
| +3V3 | J2.1 (3V3) | J4.1, J5.1, J5.5 (CSB), J6.1, R2.1, R3.1, C1+, C2 |
| GND | J2.14, J3.1, J3.7 | J4.2, J4.7 (AD0), J5.2, J5.6 (SDO), J6.2, D1 cathode, C1−, C2 |
| SDA | J3.6 = GPIO21 | J4.4, J5.4, J6.4, R3.2 |
| SCL | J3.3 = GPIO22 | J4.3, J5.3, J6.3, R2.2 |
| MPU_INT | J3.8 = GPIO19 | J4.8 (INT) |
| LED_CTRL | J3.13 = GPIO4 | R1 → D1 anode |

Address pins are tied explicitly instead of left floating: AD0 to GND gives MPU6050 address 0x68. SDO to GND gives BMP280 address 0x76. CSB to 3V3 selects I2C mode on the BMP280. XDA/XCL (the MPU's auxiliary bus) are left unconnected and flagged no-connect.

**LED.** (3.3 − ~2.0 V) / 330 Ω ≈ 4 mA. That is visible and gentle on the pin. The 2.0 V forward voltage is a typical red-LED value, not a measured one.

**Pull-ups.** 4.7 kΩ is a standard value for 100–400 kHz at 3.3 V. Many breakouts already carry their own pull-ups. In parallel they lower the total resistance, so the bus current rises (3.3 V / 1.7 kΩ ≈ 1.9 mA is still within the I2C limit of 3 mA). If you measure strong pull-ups already on your modules, remove R2 and R3.

**Decoupling.** C2 (100 nF) handles fast current spikes and C1 (10 µF) handles slower dips. Both sit on the 3V3 rail beside the sensor sockets.

## 3. What was verified, and what was not

| Item | Status |
|---|---|
| DevKitC V4 J2/J3 pin names, numbers, GPIOs, flash pins near USB | Verified from Espressif's user guide |
| Row spacing 25.40 mm, 2.54 mm pitch | Verified from Espressif's dimensions PDF (labels 25.40, 2.54, 27.94 = 25.40 + 2.54, 48.26 = 19 × 2.54) |
| Which header (J2/J3) sits left or right of the USB port | **Not stated in any text I could read.** I assumed J2 left, J3 right when the USB port faces you. Check the silkscreen on your DevKit. If it is mirrored, swap `esp_x` offsets in `generate_board.py` |
| MPU6050 module header order (VCC GND SCL SDA XDA XCL AD0 INT) | Common GY-521 order from vendor/hobby pages, **not a datasheet.** Vendors differ, so compare with your module's silkscreen |
| BMP280 module header order (VCC GND SCL SDA CSB SDO) | Same caveat |
| Whether your modules include pull-ups and a regulator | Not verified, depends on vendor |
| Your DevKit is the 38-pin V4 | Assumed. 30-pin clones have different pin orders and fewer pins |

Footprint pad positions, sizes and drills were compared against the installed KiCad 10 library files (PinSocket, R_Axial P7.62, LED_D3.0mm, C_Disc, CP_Radial, MountingHole): they match. LED pad 1 is the cathode in KiCad's convention, as used here.

## 4. Placement and routing

Board 78 × 56 mm, 2 layers, 4 corner M3 holes.

- **ESP32 sockets** (J2/J3) run vertically 25.4 mm apart at the left. The module plugs in from above, with its antenna end at the top and USB at the bottom so the cable is reachable.
- **Antenna keep-out.** A rule area above the sockets forbids copper there, since metal under a Wi-Fi antenna detunes it. I do not know the exact module overhang, so this zone is a guess. Check it against your module.
- **Sensors sit to the right of the DevKit** rather than between its rows. The module is about 8 mm above the board on sockets and the sensors would collide with it underneath.
- **Same-height pins.** VCC, GND, SCL and SDA are at the same Y on all three sensor-side headers. That makes SCL and SDA straight horizontal buses, which are short, easy to read and need no vias for the main signals.
- **Rails.** 3V3 is a 0.30 mm trace on the top layer. It squeezes between J3 pins 1 and 2 (0.84 mm gap) to cross to the right side. Clearance there is 0.27 mm, which meets the 0.20 mm rule.
- **Ground.** A full copper pour on the bottom layer. Every GND pin connects straight through it, so ground never needs routing. It also gives I2C a close return path.
- **CSB tie.** The CSB jump to 3V3 would cross SCL and SDA, so it drops to the bottom layer through two vias and goes under them.
- **Pull-ups** are stood on end between the 3V3 rail and the bus lines.

Silkscreen labels: 3V3/GND/SCL/SDA on J6, SCL/SDA/INT/LED beside the DevKit pins, module names with their I2C address.

## 5. Things to improve later

- Real I2C layout practice uses short SDA/SCL runs, which is fine here. For a *flying* drone, mount the IMU rigidly near the centre and away from motors and the flight-battery wires.
- A reverse-polarity or fuse stage is not needed because USB is the only source. If you ever power it from a battery, add both.
- Add a BMP280 vent hole clearance and foam cover if the board will be used in airflow. This is a real effect on pressure readings.

## 6. Checking it yourself

1. Open `kicad/telemetry.kicad_pro` in KiCad.
2. Schematic: Inspect → Electrical Rules Checker. Library warnings are expected until you register the libraries; nothing else should appear.
3. PCB: press **B** to fill zones, then Inspect → Design Rules Checker with "Test for parity between PCB and schematic" ticked. Expect only the "extra footprint" warning for H1-H4.
4. Regenerating: edit `generate_board.py`, run `python generate_board.py` then `python check_design.py`.

`check_design.py` is my own first-principles check (connectivity, 0.20 mm clearance, annular rings, edge distance, antenna zone, silkscreen on pads). It agrees with KiCad's DRC here but is not a substitute for it.
