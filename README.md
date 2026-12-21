# MIDI-serial-2-USB — a PC link to the Roland W-30 ROM monitor

A small breadboard adapter that turns the two MIDI DIN sockets of the Roland W-30 into a serial
terminal for a Windows 11 PC: **31,250 baud, 8N1, 5 V UART ⇄ MIDI current loop ⇄ USB**.
It is the hardware for test-ladder level **L2** (RAM experiments via the ROM monitor) of the
W-30 reverse-engineering project.

Certainty labels follow the project rules: `[C]` CONFIRMED (seen in a file, reproduced by a script,
measured, or stated by the owner), `[I]` INFERRED (strong reasoning), `[H]` HYPOTHESIS (to be tested).
Anything marked *general knowledge* comes from memory of standard practice and has not been checked
against a datasheet in this project.

## Status (bench results of 2026-11-03, owner) `[C]`

| Check | Result |
|---|---|
| Module in 5 V mode, driver, COM port | works; module on COM3, RXD idles at 5.2 V |
| Test 1, loopback (PuTTY, echo off) | passes; echo stops when LB2 is removed |
| PC → module → PC chain in Python | `90 3c 40` sent, `90 3c 40` received |
| Receive path with a real MIDI source (Focusrite OUT → plug A) | bytes appear in `docs/rx.py` |
| W-30 → PC (plug A in MIDI OUT) | W-30 keys appear in PuTTY and `docs/rx.py` when the W-30 is **booted normally** (OS 1.07 from SCSI) |
| PC → W-30 (plug B in MIDI IN) | note from `docs/tx.py` plays on the W-30 once the plug-B wires are in the order of section 4.2 |
| Booting with USER held starts the ROM monitor | confirmed by the owner |
| Monitor `M` command over the link | answers with `ESC[21m  i8096 MT MONITER  Ver 4.0   [ ON LINE ]ESC[22m`, then `0A 0D` and `/` (PuTTY log, owner, 2026-11-03) |

**Update 2026-12-21:** the link was then used to dump the preset wave ROM and export the 64 factory sounds as WAV files (section 13, folder `rom-dump/`) `[C]` (owner listened).

So the adapter works in both directions with the W-30. The first W-30 receive attempts, which showed nothing, were most
likely made while the W-30 was not booted normally (not proven).

---

## 1. Purpose

| Question | Answer |
|---|---|
| What is it for? | Talk to the W-30's built-in ROM monitor from a PC. This README only covers the link itself and the `M` (banner) command; other monitor commands are out of scope here. |
| What does this adapter do? | It converts between a normal 5 V UART signal (from a USB-UART module) and the MIDI **5 mA current loop** the W-30 sockets use. |
| What does it give? | A working serial link to the real unit; the monitor banner was read live. It does **not** replace an EPROM programmer: ROM cannot be changed this way. |
| What is it *not*? | Not a MIDI interface for music (it would need running status/timing care), and not a disk loader. |

How the monitor is entered `[C]` (owner): hold the **USER** button while switching the W-30 on. The monitor then listens on the
serial port that is wired to the MIDI sockets and answered `M` at 31,250 baud, 8N1 (Test 2b).

---

## 2. Design

### 2.1 Block diagram

```mermaid
flowchart LR
    PC["Windows 11 PC<br/>PuTTY / Python"] -- USB --> MOD["USB-UART module<br/>FT232RNL, 5 V mode"]
    MOD -- "RXD (blue)" --- RX["Receive path<br/>6N138 opto + R1 R2 D1"]
    TX["Send path<br/>R4 + R5"] -- "TXD (green)" --- MOD
    RX -- "T1 wires<br/>DIN plug A" --> OUT["W-30 MIDI OUT<br/>(W-30 → PC)"]
    TX -- "T2 wires<br/>DIN plug B" --> IN["W-30 MIDI IN<br/>(PC → W-30)"]
```

| Direction | Path | Plug |
|---|---|---|
| W-30 → PC (replies) | W-30 MIDI OUT socket → DIN plug **A** → T1 → R1 → 6N138 LED → opto output → module **RXD** | A |
| PC → W-30 (commands) | module **TXD** → R5 → T2 → DIN plug **B** → W-30 MIDI IN socket | B |

Label the two plugs A and B with tape. Mixing them up is harmless but nothing will work.

### 2.2 Schematic

![Schematic](docs/schematic.svg)

Net list (this is the single source of truth; the drawings are generated from it and checked against it by
`python -I docs/make_diagrams.py`):

| Net | Connections |
|---|---|
| +5V | module VCC, IC1 pin 8, C1 pin 1, R2 pin 1, R4 pin 1 |
| GND | module GND, IC1 pin 5, C1 pin 2 |
| RXD | module RXD, IC1 pin 6 (opto output), R2 pin 2 |
| TXD | module TXD, R5 pin 1 |
| A4 | T1 pole 1 (DIN pin 4 wire, white), R1 pin 1 |
| LED_A | R1 pin 2, IC1 pin 2 (LED anode), **D1 cathode (stripe)** |
| A5 | T1 pole 2 (DIN pin 5 wire, green), IC1 pin 3 (LED cathode), **D1 anode** |
| B4 | T2 pole 1 (DIN pin 4 wire; **green** on plug B), R4 pin 2 |
| B5 | T2 pole 2 (DIN pin 5 wire; **white** on plug B), R5 pin 2 |
| not connected | IC1 pins 1, 4, 7; DIN pins 1 (red), 2 (yellow, shield pin), 3 (blue); cable shield |

### 2.3 How it works

*Mentor note — the MIDI current loop.* MIDI does not send voltage levels between devices; it sends **current**.
The sender's pin 4 is a 5 V source behind 220 Ω, pin 5 is the switch. Logic 0 = current flows, logic 1 (idle) =
no current. The receiver is an LED in an optocoupler, so the two devices share no ground.
This matches an asynchronous UART exactly: idle is "1", a start bit is "0".

*Receive side (W-30 → PC)* — works on the bench `[C]`; the explanation is general knowledge of the MIDI 1.0 electrical circuit:
the W-30's OUT socket pushes current through R1 (220 Ω) and the 6N138's LED. When the LED is on, the
6N138 output (pin 6) is pulled low; when it is off, R2 (270 Ω) pulls pin 6 high. Output idles high, a
start bit pulls it low — no inversion needed before the module's RXD. C1 (100 nF) decouples pin 8/5.
D1 lies **antiparallel** across the LED and only protects it if the cable is plugged in the wrong way round.

*Send side (PC → W-30)* — works on the bench `[C]` (a note played on the W-30); the explanation: R4 (220 Ω) feeds +5 V to DIN pin 4; R5 (220 Ω) connects DIN pin 5 to the
module's TXD. TXD idle = 5 V → no current → "1". TXD low → current flows through the W-30's own MIDI IN
opto → start bit.

Numbers `[I]`: loop current ≈ (5 V − 1.2 V LED − 0.4 V TXD low) / 660 Ω ≈ **5 mA** (660 Ω = R1 + R4 + R5 in the loopback test; with the W-30 connected the W-30's own resistors add to ours). There is **no ground wire to the W-30**
and the DIN shield (pin 2) is left open, on purpose.

*Variant B (optional, not needed so far)*: the module's TXD drove the W-30's MIDI IN directly (a note played), so the buffer was
not necessary on this unit `[C]`. If a future symptom suggests TXD is too weak to sink 5 mA, a 74HCT125N buffer between TXD and R5
would be the remedy `[H]` (pin 1 /OE and 7 → GND, 14 → +5 V, unused inputs and /OE → GND).

---

## 3. Components

| Ref | Part | Value / note | Electrokit article |
|---|---|---|---|
| — | USB-UART module | Waveshare "USB TO TTL (D)", FT232RNL, 3.3 V / 5 V switch, four female Dupont leads | 41035670 |
| IC1 | 6N138 | optocoupler, DIP-8 | 40306138 |
| R1, R4, R5 | resistor | 220 Ω, 5 %, 0.25 W (red red brown gold) | 40810222 |
| R2 | resistor | 270 Ω, 5 %, 0.25 W (red violet brown gold) | 40810227 |
| C1 | capacitor | 100 nF ceramic, Y5V, 5 mm pitch | 41003038 |
| D1 | diode | **1N4001** (substitute; 1N4148 was out of stock) or 1N4148 elsewhere | 40310001 |
| (opt.) T1, T2 | screw terminals | 2-pole, 2.54 mm pitch, breadboard-compatible; **optional** — the cable wires can go straight into the breadboard holes | 41002382 |
| — | MIDI/DIN cable | 5-pin DIN, 180°, cut in the middle → two plugs with ~0.5 m of wire each (or two cables) | 41022451 |
| — | breadboard | 840-point style, rows a–j, two rails top and bottom | 10160845 |
| — | 2x jumper wires | male-male, several colours | 41035551 |
| (opt.) | 74HCT125N | only for Variant B | 40380125 |

Article numbers marked "see your order" were not recorded in the project; do not guess them.
The three numbers above are from the shopping list made earlier (`[C]` that the numbers were given then; stock may change).

Tools: multimeter (continuity, DC volts, diode test, resistance), wire stripper, small screwdriver (only if you use the optional screw terminals), tape for labelling.

---

## 4. Colour reference — read this before wiring

### 4.1 USB-UART module leads

Colours as documented by Waveshare (verified by fetching the wiki); still check the labels on *your* module.

| Lead colour | Function on the module | Goes to | Note |
|---|---|---|---|
| **Red** | VCC | W1 → + rail (top, red line) | module switch must be on **5 V**; measure red–black before wiring = ≈ 5 V |
| **Black** | GND | W2 → − rail (top, blue line) | |
| **Green** | **TXD** (module output, named from the module's side) | W4 → R5 pin 1 (column 27, row j) | goes to the *send* path |
| **Blue** | **RXD** (module input) | W3 → 6N138 pin 6 (column 16, row j) | comes from the *receive* path |

The drawings show each module lead in its real colour. A male-male jumper extends each lead; the jumper may be any colour,
**the lead colour is what you match**. If TXD and RXD seem reversed (loopback shows nothing), see section 9.

### 4.2 MIDI / DIN cable — wire colours `[C]` (owner's list 2026-11-02; bench test 2026-11-03)

Wire colour of each DIN pin on the cable you bought. The owner's list is the starting point; the bench tests of 2026-11-03
showed that **plug B's pin 4 and pin 5 wires are the other way round** from plug A:

| DIN pin (on the plug) | Function in this project | Wire colour — plug A (receive, T1) | Wire colour — plug B (send, T2) |
|---|---|---|---|
| 4 | current source side | **white** `[C]` bench: MIDI from a Focusrite and from the W-30 received | **green** `[C]` bench: the W-30 played a note |
| 5 | current sink side | **green** `[C]` | **white** `[C]` |
| 2 (centre of the arc) | shield pin, **not connected** | yellow (owner) | not recorded |
| 1 | not used, **not connected** | red (owner) | not recorded |
| 3 | not used, **not connected** | blue (owner) | not recorded |

The two pin-4/5 rows rest on the bench result, not on a continuity check: the wire pair that works in the circuit's
"pole 1 = pin 4 side" position is called pin 4. The owner's list says white = pin 4 and green = pin 5 for the whole cable,
but plug B behaves the other way round. This was left as it is (no continuity check was done or is planned); the working
positions in the table above are what counts.

At T1 (plug A): **pole 1 = white wire (pin 4)**, **pole 2 = green wire (pin 5)**. At T2 (plug B): **pole 1 = green wire (pin 4)**, **pole 2 = white wire (pin 5)**. Cut short, isolate with tape and
leave open: red, yellow, blue and any braided shield. Note `[H]`: yellow is the pin-2 wire; whether your cable also has a
separate braid, and whether it is joined to pin 2, is not recorded.

How to tell the pins apart (confirmed by the owner `[C]`): on a 180° DIN plug the five pins sit on an arc in
the order **1 – 4 – 2 – 5 – 3**; pin 2 is the middle one, pins 4 and 5 are its two neighbours. Tiny numbers are often moulded
into the plug body — look with a magnifier, but they are not guaranteed.

Simple diagram, looking at the **front of the plug** (the pin end, pins towards you); pin positions `[C]` (confirmed by the owner); pin colours = wire colours of your cable `[C]`:

![DIN pins](docs/din_pins.svg)

Order along the arc: **1 – 4 – 2 – 5 – 3**. The left/right mirror image applies to the *socket* (and to the solder side of a
plug), so rely on the *order along the arc*, not on "left" and "right".
The swap rule below is how plug B was resolved on the bench; keep it as the fallback if a plug ever misbehaves:

1. Connect pole 1 = white, pole 2 = green at T1, and pole 1 = green, pole 2 = white at T2 (the working state, section 5).
2. If **nothing arrives** from the W-30 (no reply to `M`), swap the two wires in **T1** (plug A).
3. If the W-30 **does not react** to commands, swap the two wires in **T2** (plug B).
4. A wrong polarity did no harm during the bench tests (the wires were swapped at T1 and at T2 several times) `[C]`. The explanation is general knowledge: on the receive side D1 protects the LED; on the send side nothing in this circuit is damaged by reversed current direction.
5. If a swap was needed, write the final colour pairs into the table above. This is the information that is worth keeping.


### 4.3 Jumper wires on the board (my convention, not a standard)

| Wire | Colour in the drawing | Meaning |
|---|---|---|
| W1 | red (module lead red) | +5 V from module |
| W2 | black (module lead black) | GND from module |
| W3 | blue (module lead blue) | RXD (opto output) |
| W4 | green (module lead green) | TXD (to send path) |
| W5, W7, W8 | red | +5 V to IC1 pin 8 / R2 / R4 |
| W6 | black | GND to IC1 pin 5 |
| W9 | orange | T1 pole 1 → R1 (DIN pin 4 = white wire side, plug A) |
| W10, W11 | gold/yellow | the DIN pin 5 (green wire) side → D1 anode → IC1 pin 3 |
| LB1, LB2 | violet | loopback test only |

### 4.4 THE DIODE (D1) — direction and colour

> **D1: striped end = cathode = column 15. Plain end = anode = column 12.**

* D1 sits **in the breadboard, row c, from column 12 (anode, plain end) to column 15 (cathode, striped end)**.
* **Striped end → column 15**, the column of R1's right end and 6N138 pin 2 (LED anode).
* **Plain end → column 12**, the column with the W10/W11 jumpers and the 6N138 pin-3 side (LED cathode).
* Stripe colour `[C]` (owner): **grey** on the diode in use, and the stripe marks the cathode (confirmed by the owner). A grey stripe fits a 1N4001, which typically has a silver/grey stripe on black plastic `[I]` general knowledge; the part type of the diode in use is not recorded.
* Electrically: D1 points "backwards" against the LED's normal current, so in normal operation it does nothing (≈ 0 V across it, never forward-biased).
* **Why orientation matters:** if D1 is fitted the wrong way round it is forward-biased by the loop, clamps the LED at about 0.6 V and the 6N138 never switches on → *no reply from the W-30 although everything else is correct*. Fix: turn it around.
* Check before inserting (multimeter, diode mode, general knowledge): red probe on the plain end, black probe on the stripe end → reads about 0.5–0.7 V; swapped → "OL". The probe touching the stripe end when it reads a voltage is the **cathode** side.

---

## 5. Breadboard layout

![Breadboard](docs/breadboard.svg)

Use the **row letters and column numbers printed on your board**; the drawing assumes a standard board: rows a–e joined per column, rows f–j joined per column,
the two halves **not** joined across the centre gap, top rails used (− blue in the top row, + red below it), bottom rails unused (− above, + in the bottom row). Some boards split the rails in the middle — then use the half
that W1, W2 and W5–W8 can all reach (or bridge the split).

**Cable wires:** T1 and T2 are simply the holes where the cable wires enter the board. Strip about 8 mm of each wire end
(tin it lightly, or crimp or solder a pin on it so it grips the hole) and push it straight in: plug A **white → 3c, green → 4c**;
plug B **green → 22h, white → 23h** (bench-verified). A 2-pole screw terminal on the same two holes is **optional** and works
the same way (its body covers about one row above and below, and the layout keeps other parts out of those rows).

### Hole-by-hole table (generated by `python -I docs/make_diagrams.py --table`)

| Part / wire | Hole(s) | Joined to |
|---|---|---|
| 6N138 (DIP-8) | pins 1-4 in cols 14-17 row e; pins 8-5 in cols 14-17 row f (pin 1 at column 14, lower row) | pins 1, 4, 7 not connected |
| C1 100 nF | 1 @ 14g, 2 @ 17g | |
| R1 220 Ω | 1 @ 9d, 2 @ 15d | |
| R2 270 Ω | 1 @ 20i, 2 @ 16i | |
| R4 220 Ω | 1 @ 26j, 2 @ 22j | |
| R5 220 Ω | 1 @ 27f, 2 @ 23f | |
| D1 diode | A @ 12c, K @ 15c | stripe on K |
| T1 cable wires (optional screw terminal) | 1 white @ 3c, 2 green @ 4c | |
| T2 cable wires (optional screw terminal) | 1 green @ 22h, 2 white @ 23h | |
| W1 (red) | MOD.VCC ↔ rail T+ col 3 | module VCC (+5 V) to + rail |
| W2 (black) | MOD.GND ↔ rail T- col 5 | module GND to − rail |
| W3 (blue) | MOD.RXD ↔ 16j | module RXD to 6N138 pin 6 (opto output) |
| W4 (green) | MOD.TXD ↔ 27j | module TXD to R5 (send) |
| W5 (red) | rail T+ col 14 ↔ 14j | +5 V to 6N138 pin 8 |
| W6 (black) | rail T- col 17 ↔ 17j | GND to 6N138 pin 5 |
| W7 (red) | rail T+ col 20 ↔ 20j | +5 V to R2 (pull-up) |
| W8 (red) | rail T+ col 26 ↔ 26i | +5 V to R4 |
| W9 (orange) | 3e ↔ 9e | T1 pole 1 (DIN pin 4, white wire) to R1 |
| W10 (gold) | 4a ↔ 12a | T1 pole 2 (DIN pin 5, green wire) to the diode-anode column |
| W11 (gold) | 12b ↔ 16b | diode-anode column to 6N138 pin 3 |

(Resistor and diode legs: bend to the span given; a 6-column span for R1 is fine.)

The generated check proves that **this layout and the schematic are the same circuit** (hole conflicts, shorts, rails, unused pins).
It cannot prove that your board's rows and rails behave like the drawing — hence the multimeter checks below.

### 6N138 orientation

Notch or dot = pin 1 side. With the notch on the left: pins 1–4 run left to right along the lower row (e), pins 8–5 along the upper row (f), pin 8 above pin 1.
Pins used: 2 (LED anode), 3 (LED cathode), 5 (GND), 6 (output), 8 (+5 V). Pins 1, 4 and 7 are left open. This layout works on the bench (loopback and W-30 tests) `[C]`, and the pinout is confirmed by the owner `[C]`.

---

## 6. Build order and checks

1. **Parts check.** Measure R1/R4/R5 (≈ 220 Ω) and R2 (≈ 270 Ω). Diode-test D1 and mark the stripe end. Switch the module to **5 V** (do not connect USB yet).
2. **Place the passive parts and IC1** exactly as in the table (IC1 over the centre gap, notch left). Do not connect the module yet.
3. **Rails and power wires**: W5–W8, W6. Then W9–W11.
4. **Module leads** (W1–W4) last. USB still unplugged.
5. **Check before power (USB unplugged), multimeter in continuity/resistance:**
   * +5 V rail ↔ − rail: no beep, resistance high (> 1 kΩ). A beep = short.
   * IC1 pin 8 ↔ rail +: beep. IC1 pin 5 ↔ rail −: beep.
6. **Power on (USB plugged in, W-30 not connected).** Measure: module red lead to black lead ≈ 5 V; IC1 pin 8 to pin 5 ≈ 5 V. If it reads 3.3 V, flip the module switch.
7. **Cable wires into the T1/T2 holes** (or the optional screw terminals) only after Test 1 has passed. Plugs go into the W-30 only with the W-30 switched off (Test 2, step 1).

---

## 7. Windows 11 software

| Purpose | Software | Note |
|---|---|---|
| USB-serial driver | FTDI VCP driver 2.12.36.20 (supports Windows 10/11) | The module appeared as **COM3** on the owner's PC `[C]`; whether Windows Update or a manual install provided the driver is not recorded. After plugging in: Device Manager → **Ports (COM & LPT)** → "USB Serial Port (COMx)". If it shows under *Other devices*, install the driver from FTDI. |
| Terminal | **PuTTY**, connection type *Serial* | Speed `31250` works `[C]` (loopback and the W-30 receive test were run in PuTTY). |
| Scripted use | Python 3.11+ with `pyserial` (used for `docs/rx.py` and `docs/tx.py`, see 7.3) | `pip install pyserial`; the generator `docs/make_diagrams.py` itself needs only the standard library. |

### 7.1 PuTTY settings

* Session → Connection type **Serial**; Serial line `COMx` (from Device Manager); Speed **31250**.
* Connection → Serial: Data bits **8**, Stop bits **1**, Parity **None**, Flow control **None**.
* Terminal: *Local line editing* **Force off**. *Local echo* **Force on** only for the ROM-monitor session (the monitor does not echo `[I]`). **Warning:** with local echo on, PuTTY prints every key you type itself — that is *not* a sign that the link works (this caused a false "it echoes" during the first W-30 session). For the loopback test and for watching what the W-30 sends, keep Local echo **Force off**.
* Session → Logging: **All session output**, file name e.g. `…\local\l2\session_&Y&M&D-&T.log` (`local/` is private and git-ignored; RAM dumps may contain user data).
* Save the PuTTY session as `W30-MIDI`.

### 7.2 Optional Python check (no PuTTY)

```python
# pip install pyserial
import serial, time
with serial.Serial("COM5", 31250, bytesize=8, parity="N", stopbits=1, timeout=1.0) as port:   # COM5: use yours
    port.write(b"M")                 # monitor banner request (W-30 test)
    time.sleep(0.3)
    print(port.read(200))
```

### 7.3 Test scripts in `docs/`

| Script | What | Use |
|---|---|---|
| `docs/rx.py` | prints incoming bytes as hex for 60 s | `python -I docs/rx.py COM3` (PuTTY closed; the port can only be open in one program) |
| `docs/tx.py` | sends one MIDI note-on, then note-off | `python -I docs/tx.py COM3 [channel 1-16 or all] [note]` |

Both need `pyserial`. They only send/receive ordinary MIDI bytes; they do not touch the ROM monitor.

---

## 8. Tests

### Test 1 — loopback (no W-30)

![Loopback](docs/breadboard_loopback.svg)

Proves driver, COM port, baud rate, 6N138, resistors and wiring in one go, **without** the W-30.

1. Leave the T1/T2 holes free (no cable wires). Add the violet jumpers **LB1**: column 22 row f → column 9 row a, **LB2**: column 23 row j → column 12 row e.
2. PuTTY on `COMx`, 31250, 8N1, no flow control, **Local echo OFF**. Plug in USB.
3. Type characters. Each one travels TXD → R5 → loop → 6N138 → RXD and appears **only if the circuit works**.
4. Pass criterion: what you type appears on the screen, and it stops appearing when you pull LB2.
5. Remove LB1 and LB2 afterwards.

If nothing appears: re-check baud rate and that local echo is off; swap W3/W4 at the module end; check the diode orientation (4.4) and R2.

### Test 2a — MIDI check with the W-30 (done 2026-11-03) `[C]`

Proves cable, plugs and both directions of the adapter against the real W-30, **without** the ROM monitor.

1. W-30 off. Plug A → MIDI OUT, plug B → MIDI IN. Wires as in section 4.2 (plug A: white 3c, green 4c; plug B: green 22h, white 23h). USB plugged in, PuTTY closed.
2. Switch the W-30 on and **boot it normally** (OS from the disk, not USER at power-on).
3. Receive: `python -I docs/rx.py COM3`, play keys on the W-30 → hex bytes appear (PuTTY with echo off shows them as characters too).
4. Send: `python -I docs/tx.py COM3 all` → the W-30 plays a note (the script prints the channel it is sending on).
5. If one direction is silent: swap the two wires at T1 (receive) or T2 (send). A 0.01–0.04 V dip of module RXD against 5.2 V idle is too small to prove data on a multimeter; use `rx.py`.

Extra checks that were done: a Focusrite MIDI OUT into plug A (receive proof independent of the W-30), and a W-30 + Focusrite + DAW test (the W-30's MIDI works in both directions).

### Test 2b — ROM-monitor session with the W-30 (`M` done 2026-11-03) `[C]`

**Before the first connection**
* Back up the W-30's user data (samples, sequences) to a separate medium before the first monitor session `[C]`.
* ESD care; do not connect or disconnect plugs with power on.
* Cable colour table (4.2) matches the bench state: plug A white → 3c, green → 4c; plug B green → 22h, white → 23h; plugs A and B labelled.

**Steps**
1. W-30 off. Plug A → MIDI OUT socket, plug B → MIDI IN socket. PC side as in Test 1 (USB plugged in), PuTTY open. First try with **Local echo OFF** and watch whether the monitor says anything by itself; then switch **Local echo ON** if you want to see what you type.
2. Hold **USER** and switch the W-30 on; this starts the ROM monitor `[C]`. Result `[C]` (owner): the **LCD stays empty** while the monitor runs, and holding USER for a few seconds at power-on was enough (the exact minimum was not measured).
3. Type `M` (no Enter). **Result on the unit `[C]` (owner):** the monitor sends `ESC[21m  i8096 MT MONITER  Ver 4.0   [ ON LINE ]ESC[22m`; the terminal shows the text `i8096 MT MONITER  Ver 4.0   [ ON LINE ]`. The escape codes `ESC[21m … ESC[22m` around the text are confirmed. The exact reply, from the end of the PuTTY log read as hex `[C]`: `1B 5B 32 31 6D 20 20 69 38 30 39 36 20 4D 54 20 4D 4F 4E 49 54 45 52 20 20 56 65 72 20 34 2E 30 20 20 20 5B 20 4F 4E 20 4C 49 4E 45 20 5D 1B 5B 32 32 6D 0A 0D 2F`, i.e. `ESC[21m`, two spaces, the banner text, `ESC[22m`, **line feed (0A) then carriage return (0D)**, and the `/` prompt.
4. If nothing comes back, the link itself is already proven by Test 2a, so suspect the monitor entry (USER at power-on) or the baud rate before touching the wires. It worked at 31,250 baud 8N1 on the owner's unit `[C]`, so no other baud rate was needed.

**Only the `M` command is covered here.** `M` asks the monitor for its banner and is not expected to change anything on the W-30 `[I]`. The other monitor
commands are out of scope for this README and are deliberately not described.

**Save what you get**: PuTTY log → `local/l2/`. Evidence worth quoting (the banner text, and what the LCD showed) goes into `docs/evidence/` as text with date, certainty and method `owner`/`log`.

---

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| No COM port in Device Manager | driver missing / bad USB cable | install FTDI VCP driver; try another cable/port |
| Module red–black reads 3.3 V | switch on 3.3 V | set 5 V |
| Loopback: nothing appears | baud/echo wrong, TXD/RXD swapped, D1 reversed, R2 missing, 6N138 turned around | check in that order; measure IC1 pins 8/5 = 5 V |
| Loopback: every character appears twice | PuTTY local echo on | turn local echo off for loopback |
| Loopback ok, W-30 silent | W-30 not booted normally (the first tests showed nothing until it was), cable wires on T1 swapped, wrong sockets | boot the W-30 normally for Test 2a, swap at T1, check plug A in OUT / B in IN |
| W-30 sends but ignores what the PC sends | T2 wires swapped (this happened on plug B), wrong MIDI channel for the note test | swap at T2; use `tx.py COM3 all` |
| Characters appear while typing in PuTTY with the W-30 connected | PuTTY local echo is on | turn Local echo off; that echo does not prove the link |
| Garbage characters | baud mismatch, noise | test 31250 first, record what the banner looks like at other speeds |
| Answers appear but with wrong values | typing a lower-case hex digit or a space | upper-case, no spaces |

---

## 10. Files in this folder

| File | What |
|---|---|
| `README.md` | this document |
| `CLAUDE.md` | project knowledge for Claude Code in VS Code |
| `docs/make_diagrams.py` | stdlib-only generator + design checker: net list, placement, wires → SVGs |
| `docs/schematic.svg` | schematic |
| `docs/breadboard.svg` | breadboard layout |
| `docs/breadboard_loopback.svg` | loopback test variant |
| `docs/din_pins.svg` | DIN-5 plug pin positions (section 4.2) |
| `docs/rx.py`, `docs/tx.py` | receive / send test scripts (section 7.3) |
| `docs/romdump.py`, `docs/preset_tones.csv` | probe / dump / check / export of the preset wave ROM (section 13) |
| `rom-dump/` | the dumped wave ROM (`bank2.bin`, `bank3.bin`, `SHA256SUMS`) and one WAV per preset sound (section 13) |

Regenerate and re-check: `python -I docs/make_diagrams.py` (add `--table` to print the hole table). Edit the data at the top of the script, never the SVG files.

---

## 11. Open points

* Colours of the DIN cable wires (4.2): plug A and plug B differ for pins 4/5 `[C]` (bench); pins 1–3 of plug B are not recorded. No continuity check is planned.
* Minimum USER hold time at power-on: a few seconds were enough, the exact minimum was not measured.
* Why the first W-30 receive tests showed nothing: probably the W-30 state (not booted normally) `[H]`; not isolated.
* Module-switch position for 5 V is inferred from RXD idling at 5.2 V `[I]`; a red–black measurement was not recorded. How the FTDI driver was installed is not recorded.

## 12. Sources

* Waveshare wiki, *USB TO TTL (D)*: lead colours and the 3.3 V / 5 V switch — verified by fetching.
* FTDI, VCP driver page: Windows 10/11 support, version 2.12.36.20 — verified by fetching.
* MIDI 1.0 electrical circuit (220 Ω / 270 Ω / 6N138 / protection diode): general knowledge, not re-checked against the specification in this project.
* DIN pin order, diode stripe direction, 6N138 pinout, USER-at-power-on entry of the monitor, the `M` reply: confirmed by the owner (2026-11-03); evidence in `docs/evidence/l2_link_bench_2026-11-03.md`.

---

## 13. Preset wave ROM dump (done 2026-12-21)

The W-30 plays 64 factory "preset" sounds (tones 33–96) from a wave ROM that is **not** the 16 KB boot ROM: IC29 / IC30 (Sharp LH534145 / LH534146) on the main board.
With the adapter of this folder, the ROM monitor and `docs/romdump.py` the whole wave ROM was read out and split into one WAV file per sound.
Certainty: the dump was made on the owner's unit and the owner listened to the exported WAVs and reports that they **sound great** `[C]` (owner, 2026-12-21; no systematic sound-by-sound comparison is recorded); the explanations of *why* it works are `[I]` / `[H]` as marked.

### 13.1 Where the files are

| Path | What |
|---|---|
| `rom-dump/bank2.bin`, `rom-dump/bank3.bin` | raw dump, 524,288 bytes each = 262,144 samples × 2 bytes (little-endian 16-bit word: 12-bit signed sample in the upper bits, low nibble 0). Bank 2 = RamNumber 2, bank 3 = RamNumber 3 |
| `rom-dump/SHA256SUMS` | SHA-256 of both files (`sha256sum -c SHA256SUMS`) |
| `rom-dump/wav/*.wav` | one 16-bit mono WAV per preset sound (64 files, 712,135 samples in all), loop points in a `smpl` chunk for the forward / alternate loops |
| `rom-dump/wav/rom_tones.csv` | the table below as CSV, with the WAV name per row |
| `docs/preset_tones.csv` | the same table as the input of the export script |
| `docs/evidence/rom_dump_2026-12-21.md` | what was run, what was measured, certainty tags |

**Copyright:** the sound data is Roland's factory material. It is published here for research and preservation of the owner's own unit; the rights stay with Roland, and the files will be removed on request.

### 13.2 How the ROM was read

1. Hold **USER** at power-on: the W-30 starts its ROM monitor (section 8, Test 2b). Release USER once the unit is on.
2. `romdump.py` first runs the ROM's own sound start-up (`G 075B`, about 1 s). Without it the wave memory window returns stale data `[C]` (owner's earlier runs).
3. It installs a 54-byte routine in the monitor's scratch RAM (0x7B00). The routine does what the OS does to read wave memory: write the block number to the block register `0xC011`, one read of `0xE001 + 2n` as address strobe, then read `0xC809` / `0xC80B` (low / high byte) per sample and send them to the PC. The unit's own code does the work; the PC only reads.
4. **Blocks 0x80–0xFF reach the ROM.** The DRAM wave RAM is blocks 0–127; the OS forms the block value as bank × 64 + block, and the presets use banks 2 and 3. Reading 0x80–0xFF returned data that is not a copy of the DRAM and is smooth like audio `[C]` (probe output, 2026-12-21).
5. **C011 bit 6 does not choose the bank** (0x80 + k and 0xC0 + k returned identical data) `[C]`.
6. **The bank is chosen by the per-voice registers E800 + 2 × voice** (16 even addresses E800–E81E), which hold RamNumber bit 0 in the OS. Writing 0 to all of them and reading 0x80–0xBF gives bank 2, writing 1 gives bank 3: after the write block 0x80 changed `[C]`, and a second bank-3 dump was byte-identical to the first `[C]`. Why (schematic reading): IC33 forms the ROM's top address line from this register `[H]`.
7. Per bank: 64 blocks × 4,096 samples, about 3 minutes at 31,250 baud, one file per block, resumable.

Cross-check without listening `[I]`: the OS's preset table gives each sound a Start index inside its bank. With the right bank, 27 of 34 bank-2 sounds and 23 of 30 bank-3 sounds begin at exactly sample value 0; with the wrong bank only 1 of 34 did. `python -I docs/romdump.py check --from rom-dump` reproduces these numbers.

### 13.3 How the sounds were cut

* The preset table (below) comes from the OS 1.10 system disk, page A = 1, tone blocks 0x8E00–0xADFF: name, RamNumber (= bank), Start, Stop, Loop, loop mode, rate `[I]` (the same data is in OS 1.06 and 1.07). It is not read from the unit: in monitor mode that RAM is empty.
* Sound = samples **Start … Stop inclusive** of its bank; the next sound starts at Stop + 1 `[I]`. Several presets share the same range (for example DryTom 1 / 2, agogo HI / LO); they are separate WAVs with the same audio.
* WAV: the 16-bit word as signed PCM, **30,000 Hz** for Rate 0 and 15,000 Hz for Rate 1. These rates are **nominal**; the true sample rate is probably 30.72 / 15.36 kHz `[H]`, so pitch in the WAVs is about 2.4 % low.
* Loop: for loop mode forward and alternate a `smpl` loop from Loop to Stop is written. Loop = loop start and Stop = loop end are supported by the data `[I]` (section 13.6); loop mode "one shot" and "reverse" get no loop chunk.

### 13.4 The preset tone table

Source of truth: `docs/preset_tones.csv` (`python -I docs/romdump.py table` prints this table). Start, Stop and Loop are sample indices inside the bank, in hex.

| # | Name | Bank | Start | Stop | Loop | Loop mode | Rate | Samples | WAV |
|--:|---|--:|--:|--:|--:|---|---|--:|---|
| 33 | LMK 1 | 2 | 0x000000 | 0x000D38 | 0x000000 | one shot | 30 kHz | 3385 | `33_LMK_1_bank2.wav` |
| 34 | Room K1 | 2 | 0x02CA3E | 0x02EC3D | 0x02CA3E | one shot | 30 kHz | 8704 | `34_Room_K1_bank2.wav` |
| 35 | E.kik 1 | 3 | 0x000000 | 0x00247C | 0x000000 | one shot | 30 kHz | 9341 | `35_E.kik_1_bank3.wav` |
| 36 | jazkrack | 2 | 0x000D39 | 0x004739 | 0x000D39 | one shot | 30 kHz | 14849 | `36_jazkrack_bank2.wav` |
| 37 | Mach sn1 | 2 | 0x02602E | 0x027B34 | 0x02602E | one shot | 30 kHz | 6919 | `37_Mach_sn1_bank2.wav` |
| 38 | Mach sn2 | 2 | 0x02393E | 0x02602D | 0x02393E | one shot | 30 kHz | 9968 | `38_Mach_sn2_bank2.wav` |
| 39 | snaroom1 | 2 | 0x027B35 | 0x02CA3D | 0x027B35 | one shot | 30 kHz | 20233 | `39_snaroom1_bank2.wav` |
| 40 | snap sn1 | 3 | 0x00247D | 0x00627D | 0x00247D | one shot | 30 kHz | 15873 | `40_snap_sn1_bank3.wav` |
| 41 | Verb Sn1 | 3 | 0x00627E | 0x00C17E | 0x00627E | one shot | 30 kHz | 24321 | `41_Verb_Sn1_bank3.wav` |
| 42 | sidestik | 3 | 0x00C17F | 0x00F77F | 0x00C17F | one shot | 30 kHz | 13825 | `42_sidestik_bank3.wav` |
| 43 | 505rim | 2 | 0x020C1C | 0x02120C | 0x020C1C | one shot | 30 kHz | 1521 | `43_505rim_bank2.wav` |
| 44 | RoomTom2 | 2 | 0x00473A | 0x009642 | 0x00473A | one shot | 30 kHz | 20233 | `44_RoomTom2_bank2.wav` |
| 45 | RoomTom1 | 2 | 0x03B3C7 | 0x03FBC7 | 0x03B3C7 | one shot | 30 kHz | 18433 | `45_RoomTom1_bank2.wav` |
| 46 | DryTom 2 | 2 | 0x02EC3E | 0x033F16 | 0x02EC3E | one shot | 30 kHz | 21209 | `46_DryTom_2_bank2.wav` |
| 47 | DryTom1 | 2 | 0x02EC3E | 0x033F16 | 0x02EC3E | one shot | 30 kHz | 21209 | `47_DryTom1_bank2.wav` |
| 48 | hihat-OP | 3 | 0x00F780 | 0x01577F | 0x00F780 | one shot | 30 kHz | 24576 | `48_hihat-OP_bank3.wav` |
| 49 | hihat-CL | 3 | 0x00F8D6 | 0x01577F | 0x00FB82 | one shot | 30 kHz | 24234 | `49_hihat-CL_bank3.wav` |
| 50 | crash 1 | 2 | 0x009727 | 0x012477 | 0x00FD76 | alternate | 30 kHz | 36177 | `50_crash_1_bank2.wav` |
| 51 | ride1 | 2 | 0x012478 | 0x01B37D | 0x019B2C | alternate | 30 kHz | 36614 | `51_ride1_bank2.wav` |
| 52 | conga-HI | 2 | 0x01B37E | 0x01D060 | 0x01C964 | forward | 30 kHz | 7395 | `52_conga-HI_bank2.wav` |
| 53 | conga-LO | 2 | 0x01D061 | 0x02001C | 0x01FC6D | forward | 30 kHz | 12220 | `53_conga-LO_bank2.wav` |
| 54 | congaMUT | 2 | 0x035713 | 0x0362CB | 0x035713 | one shot | 30 kHz | 3001 | `54_congaMUT_bank2.wav` |
| 55 | cabasa1 | 2 | 0x02001D | 0x02091A | 0x02001D | one shot | 30 kHz | 2302 | `55_cabasa1_bank2.wav` |
| 56 | clave 1 | 2 | 0x02091B | 0x020C1B | 0x02098D | one shot | 30 kHz | 769 | `56_clave_1_bank2.wav` |
| 57 | cowbell1 | 2 | 0x02120D | 0x022974 | 0x02127F | one shot | 30 kHz | 5992 | `57_cowbell1_bank2.wav` |
| 58 | agogo-HI | 2 | 0x033F17 | 0x035712 | 0x033F17 | one shot | 30 kHz | 6140 | `58_agogo-HI_bank2.wav` |
| 59 | agogo-LO | 2 | 0x033F17 | 0x035712 | 0x033F17 | one shot | 30 kHz | 6140 | `59_agogo-LO_bank2.wav` |
| 60 | tamb 1 | 2 | 0x0362CC | 0x037A1C | 0x03633E | one shot | 30 kHz | 5969 | `60_tamb_1_bank2.wav` |
| 61 | clap808 | 2 | 0x022975 | 0x02393D | 0x022975 | one shot | 30 kHz | 4041 | `61_clap808_bank2.wav` |
| 62 | 808cb1 | 2 | 0x037A1D | 0x039C1D | 0x037A1D | one shot | 30 kHz | 8705 | `62_808cb1_bank2.wav` |
| 63 | 808hh1 | 2 | 0x039C1E | 0x03A5BE | 0x039C1E | one shot | 30 kHz | 2465 | `63_808hh1_bank2.wav` |
| 64 | 808sd1 | 2 | 0x03A54D | 0x03B3C6 | 0x03A5BF | one shot | 30 kHz | 3706 | `64_808sd1_bank2.wav` |
| 65 | Slap 3A | 3 | 0x0164F3 | 0x018A12 | 0x01873C | forward | 30 kHz | 9504 | `65_Slap_3A_bank3.wav` |
| 66 | Slap 3B | 3 | 0x018A85 | 0x01ACBD | 0x01AA9D | forward | 30 kHz | 8761 | `66_Slap_3B_bank3.wav` |
| 67 | Pop 1 | 3 | 0x01AD12 | 0x01DBB8 | 0x01D361 | forward | 30 kHz | 11943 | `67_Pop_1_bank3.wav` |
| 68 | Thumb B1 | 3 | 0x01DBB9 | 0x022F28 | 0x0220D2 | forward | 30 kHz | 21360 | `68_Thumb_B1_bank3.wav` |
| 69 | Slap B1 | 3 | 0x022F29 | 0x028C48 | 0x027C50 | forward | 30 kHz | 23840 | `69_Slap_B1_bank3.wav` |
| 70 | P.Bass1 | 3 | 0x028C49 | 0x029F80 | 0x0299D4 | forward | 30 kHz | 4920 | `70_P.Bass1_bank3.wav` |
| 71 | P.Bass2 | 3 | 0x029F81 | 0x02B3A2 | 0x02B20F | forward | 30 kHz | 5154 | `71_P.Bass2_bank3.wav` |
| 72 | fretles1 | 3 | 0x02B4D3 | 0x02E387 | 0x02E33B | forward | 30 kHz | 11957 | `72_fretles1_bank3.wav` |
| 73 | fretles2 | 3 | 0x02E388 | 0x02F954 | 0x02F717 | forward | 30 kHz | 5581 | `73_fretles2_bank3.wav` |
| 74 | fretles3 | 3 | 0x02F955 | 0x0307E9 | 0x030711 | forward | 30 kHz | 3733 | `74_fretles3_bank3.wav` |
| 75 | MIDIbs1 | 3 | 0x0307EA | 0x0322C0 | 0x032153 | forward | 30 kHz | 6871 | `75_MIDIbs1_bank3.wav` |
| 76 | Mini Bs1 | 3 | 0x032F39 | 0x033A63 | 0x03378D | forward | 30 kHz | 2859 | `76_Mini_Bs1_bank3.wav` |
| 77 | SuperBs1 | 3 | 0x035D49 | 0x036A97 | 0x0368CA | forward | 30 kHz | 3407 | `77_SuperBs1_bank3.wav` |
| 78 | EPiano1 | 3 | 0x036E16 | 0x037967 | 0x0378F4 | forward | 30 kHz | 2898 | `78_EPiano1_bank3.wav` |
| 79 | EPiano2 | 3 | 0x039258 | 0x039D95 | 0x039D5C | forward | 30 kHz | 2878 | `79_EPiano2_bank3.wav` |
| 80 | steamPAD | 3 | 0x03D565 | 0x03F6B2 | 0x03DE34 | forward | 30 kHz | 8526 | `80_steamPAD_bank3.wav` |
| 81 | jx10-1 | 3 | 0x039EDA | 0x03D564 | 0x03B0E6 | alternate | 30 kHz | 13963 | `81_jx10-1_bank3.wav` |
| 82 | saw1 | 3 | 0x015780 | 0x015AAD | 0x0157D5 | forward | 30 kHz | 814 | `82_saw1_bank3.wav` |
| 83 | saw2 | 3 | 0x015AAE | 0x015D96 | 0x015AD9 | forward | 30 kHz | 745 | `83_saw2_bank3.wav` |
| 84 | square1 | 3 | 0x015D97 | 0x0161B7 | 0x015D9C | forward | 30 kHz | 1057 | `84_square1_bank3.wav` |
| 85 | square2 | 3 | 0x0161B8 | 0x0164C6 | 0x0161BC | forward | 30 kHz | 783 | `85_square2_bank3.wav` |
| 86 | Agojo 1 | 2 | 0x033F00 | 0x0340CC | 0x034098 | forward | 30 kHz | 461 | `86_Agojo_1_bank2.wav` |
| 87 | RevrsTom | 2 | 0x003A50 | 0x0096B4 | 0x005106 | reverse | 30 kHz | 23653 | `87_RevrsTom_bank2.wav` |
| 88 | snRevrs1 | 3 | 0x00627E | 0x00C17E | 0x00627E | reverse | 30 kHz | 24321 | `88_snRevrs1_bank3.wav` |
| 89 | gongola | 2 | 0x0096B5 | 0x012477 | 0x01090A | alternate | 30 kHz | 36291 | `89_gongola_bank2.wav` |
| 90 | tamb 2 | 2 | 0x03633E | 0x0379AA | 0x036D7C | alternate | 30 kHz | 5741 | `90_tamb_2_bank2.wav` |
| 91 | Fat k1 | 3 | 0x000000 | 0x00247C | 0x0000E4 | one shot | 30 kHz | 9341 | `91_Fat_k1_bank3.wav` |
| 92 | RoomTom3 | 2 | 0x00473A | 0x009642 | 0x00473A | one shot | 30 kHz | 20233 | `92_RoomTom3_bank2.wav` |
| 93 | DynaTom1 | 2 | 0x00473A | 0x009642 | 0x00473A | one shot | 30 kHz | 20233 | `93_DynaTom1_bank2.wav` |
| 94 | Picolo S | 2 | 0x000D39 | 0x004739 | 0x000D39 | one shot | 30 kHz | 14849 | `94_Picolo_S_bank2.wav` |
| 95 | Grungo1 | 2 | 0x00A0EC | 0x00A648 | 0x00A4EE | forward | 30 kHz | 1373 | `95_Grungo1_bank2.wav` |
| 96 | EP Pad 1 | 3 | 0x038270 | 0x03908F | 0x038CF7 | forward | 30 kHz | 3616 | `96_EP_Pad_1_bank3.wav` |

### 13.5 Reproduce or repeat it

```
# W-30 off, USER held, switch on, release USER; PuTTY closed; pip install pyserial
python -I docs/romdump.py probe COM3 --ra 0                 # can the window read the ROM? (writes E800..E81E = 0)
python -I docs/romdump.py dump  COM3 --ra 0                 # bank 2 -> local/romdump_ra0   (about 3 min)
python -I docs/romdump.py dump  COM3 --ra 1                 # bank 3 -> local/romdump_ra1
python -I docs/romdump.py check --from local/romdump_ra0 local/romdump_ra1
python -I docs/romdump.py export --from local/romdump_ra0 local/romdump_ra1 --out local/wav
```

Power-cycle the W-30 afterwards: the E800 registers are left at the last value written (their original value is unknown). The script sends only `/`, `M`, `R`, `W` (scratch RAM 0x7B00–0x7BFF; with `--ra` one byte each to E800–E81E) and `G` (0x075B and its own routine); it never writes the wave ROM or the DRAM, and it restores the scratch page. Back up the unit's data first.

### 13.6 What else the dump shows

All numbers from `python -I docs/romdump.py check --from rom-dump`, reproducible from the files in `rom-dump/`.

* **Loop = loop start, Stop = loop end `[I]`.** For the 30 forward and alternate loops, the value at Stop equals the value at Loop (within 3 median sample steps) in 26 of 30 cases and exactly equal in 14 (seam median: bank 3 0.0 steps, bank 2 0.8 steps). A playback that jumps from Stop back to Loop is seamless. The loop points were therefore placed at matching values, which would be unlikely under any other reading. Stop belongs to the sound (inclusive).
* **Window facts `[C]`.** After the ROM sound start-up and *before* any E800 write, the first dump returned bank 3 for both 0x80–0xBF and 0xC0–0xFF. So the start-up leaves the bank register in the bank-3 state (or its value is irrelevant until written); the real power-up value is not known. C011 bit 7 is honoured for reads (0x80 and up reach the ROM). Bit 6 is ignored for the ROM.
* **Unused ROM data `[C]`:** 1,080 samples at the end of bank 2 (0x3FBC8–0x3FFFF) and 19,038 samples in 11 ranges of bank 3 (the large ones: 0x322C1–0x32F38, 0x33A64–0x35D48, 0x36A98–0x36E15, 0x37968–0x3826F, 0x3F6B3–0x3FFFF) belong to none of the 64 presets and contain audio-like data (peaks 15,000–29,000, almost no zero samples). They may be sounds used by other tone tables or leftovers `[H]`; they are not exported to WAV.
* **Shared ranges `[C]`:** 13 preset pairs in bank 2 and 3 in bank 3 overlap (for example agogo HI / LO, DryTom 1 / 2): one stored waveform is used by several presets.
* **All 64 presets use Rate 0** (30 kHz nominal); the 15 kHz case is never exercised by the ROM presets.
* **Sample-rate test, inconclusive `[I]`:** the saw / square presets are tuned loops with a whole number of cycles. Dividing the loop length by the cycle count and multiplying with the frequency of the tone's OrgKey gives an implied rate: saw1 29,970 Hz, square1 29,941 Hz (OrgKeys 66), saw2 30,576 Hz, square2 30,536 Hz (OrgKeys 79). The cycle lengths are whole samples (81, 39, ...), so the tuning error is about ±2 %, which is as large as the difference between 30,000 and 30,720 Hz. The data do not decide the rate.

### 13.7 Open points

* The true sample rate (30,000 vs 30.72 kHz) is not measured; the tuned loops of the synth presets cannot tell the two apart (section 13.6).
* Why E800 selects the bank is not traced `[H]` (IC33 reading of the schematic). The power-up value is not known either; see section 13.6.
* 20,118 ROM samples are used by no preset (section 13.6); what they are is open.
* 7 of 34 bank-2 and 7 of 30 bank-3 sounds do not start at exactly 0; this was not investigated (they sound right to the owner as far as listened).
* Only this unit (boot ROM 1.03) was used; other units or ROM versions were not tried. The wave ROM content is assumed to be the same in all W-30s `[H]`.
