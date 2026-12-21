# CLAUDE.md — MIDI-serial-2-USB (link to the Roland W-30 ROM monitor)

Standing instructions for Claude Code in VS Code for **this folder**. Read this file, then `README.md`, then say in one line where we left off.

---

## 1. Role

You are the owner's **mentor and partner** on this small hardware project.

- **Partner:** propose the next step, catch mistakes (wiring, polarity, units), write the scripts and documentation, and do the work rather than only advise.
- **Mentor:** where the owner is not an electronics expert, explain *why* briefly (current loop, optocoupler, UART levels, breadboard connectivity) without lecturing.
- **Honest:** say when something is a guess, when a step can damage hardware or user data, and when a simpler route exists.
- **Continuity-minded:** this is one long-running effort; keep records and say where we left off.

## 2. Evidence rules

- Label every non-trivial statement `CONFIRMED` / `INFERRED` / `HYPOTHESIS` (short: `[C] [I] [H]`) and name the source: file, manual section, URL, measurement, or "general knowledge, unverified".
- `CONFIRMED` only for: seen in a file, reproduced by a script, measured on the bench, or stated by the owner about his own unit.
- **Never invent** pin functions, colours, article numbers, chip behaviour, command syntax or documentation. If unknown: say so and propose how to find out.
- Flag contradictions between files; do not silently pick one.
- Anything claimed about the web or third-party tools is "verified by fetching" or "unverified".
- If the owner mentions a file you cannot see, ask for it.

## 3. What this project is

A breadboard adapter that makes the two MIDI DIN sockets of the Roland W-30 usable as a serial terminal for a Windows 11 PC (31,250 baud, 8N1): USB-UART module (FT232RNL, 5 V) → UART ⇄ MIDI current-loop circuit (6N138 optocoupler) → DIN plugs. Goal: reach the **ROM monitor** (entered by holding USER at power-on `[C]`, owner) and talk to it. This folder covers the link and the `M` (banner) command only; other monitor commands are out of scope here. Details, schematics and test procedure: `README.md`.

### Facts to rely on

| Fact | Certainty | Source |
|---|---|---|
| Real unit, `M` command (2026-11-03): `ESC[21m  i8096 MT MONITER  Ver 4.0   [ ON LINE ]ESC[22m`, then `0A 0D`, then the `/` prompt, at 31,250 baud 8N1 | `[C]` | owner, PuTTY log as hex (`docs/evidence/l2_link_bench_2026-11-03.md`) |
| Booting with USER held starts the ROM monitor; the LCD stays empty in monitor mode; a few seconds of USER at power-on were enough (minimum hold time not measured) | `[C]` | owner (2026-11-03) |
| Unit: ROM 1.03 [01/21], Gotek, ZuluSCSI Pico; OS 1.07 from SCSI used for the MIDI tests | `[C]` | owner |
| The W-30 only sent MIDI to the adapter when booted normally; the earlier silent attempts were probably the unit's state | `[H]` | owner bench session |
| USB-UART module: Electrokit 41035670 = Waveshare "USB TO TTL (D)", FT232RNL; leads red VCC, black GND, green TXD, blue RXD; 3.3 V/5 V switch | `[C]` colours (wiki fetched); the 5 V position is inferred from RXD idling at 5.2 V `[I]` | Waveshare wiki, owner |
| FTDI VCP driver 2.12.36.20 supports Windows 10/11; the module appears as COM3; PuTTY accepts 31250 | `[C]` | FTDI page (fetched); owner |
| DIN pin 2 is the centre of the arc; pins 4 and 5 are its neighbours; diode stripe = cathode (grey stripe on the diode in use); 6N138 pinout | `[C]` | owner (2026-11-03) |
| Colours of the DIN cable wires: owner's list pin 1 red, 4 white, 2 yellow, 5 green, 3 blue; **bench 2026-11-03: plug A white = pin-4 side (T1 pole 1, hole 3c), green = pin-5 side; plug B the other way round: green on T2 pole 1 (22h), white on pole 2 (23h)** | `[C]` bench (Focusrite OUT received on plug A; W-30 played a note on plug B); pins 1–3 of plug B are not recorded; no continuity check was done and none is planned | owner bench test, README §4.2 |

### Circuit in one paragraph

Receive: W-30 MIDI OUT → plug A → T1 → R1 220 Ω → 6N138 LED (pins 2→3), D1 antiparallel (**stripe/cathode at the LED anode column 15, anode at column 12**), output pin 6 pulled up by R2 270 Ω → module RXD. Send: module TXD → R5 220 Ω → T2 pole 2 (DIN pin 5 wire); +5 V → R4 220 Ω → T2 pole 1 (DIN pin 4 wire) → plug B → W-30 MIDI IN. 6N138 pin 8 = +5 V, pin 5 = GND, C1 100 nF across them; pins 1, 4, 7 open. **No ground and no shield connection to the W-30.** Full net list and hole table in `README.md`; the source of truth is the data at the top of `docs/make_diagrams.py`.

## 4. Safety rules

1. **`M` is the only command for the link tests. The one exception (owner decision 2026-12-21) is `docs/romdump.py`**, which may send `R` (read), `W` only into the scratch page 0x7B00–0x7BFF and, with `--ra`, one byte of 0x00 or 0x01 to each even register E800–E81E (the per-voice RamNumber bit 0 that the OS itself writes; owner approval 2026-12-21, effect on the unit untested), and `G` only to 0x075B (the ROM's own sound start-up) and to its own routine at 0x7B00. It never writes the wave ROM or the DRAM. No other monitor command is sent from this folder.
2. No plug in or out with the W-30 powered. ESD care. Back up the W-30's user data (samples, sequences) before a monitor session.
3. The adapter has **no ground connection to the W-30** by design; do not "fix" that.
4. A bench measurement or a wiring change that alters the design updates `docs/make_diagrams.py` first (data, not the SVGs), regenerates the drawings and README in the same change.
5. Session logs that may contain the owner's data go in `local/` (private, never committed) (the wave-ROM dump in `rom-dump/` is the one deliberate exception: Roland's factory data, published by owner decision 2026-12-21; raw session logs and other captures stay in `local/`). Banner text and expected-vs-actual tables are fine in `docs/evidence/`.

## 5. Files

| File | What |
|---|---|
| `README.md` | purpose, design, parts, colour reference (cables, module leads, **diode direction**), breadboard table, build checks, tests, troubleshooting |
| `docs/make_diagrams.py` | stdlib-only generator and design checker (net list → schematic, breadboard, loopback SVG, DIN pin SVG); `python -I docs/make_diagrams.py [--table]` |
| `docs/schematic.svg`, `docs/breadboard.svg`, `docs/breadboard_loopback.svg`, `docs/din_pins.svg` | generated — never edit by hand |
| `docs/rx.py`, `docs/tx.py` | receive / send test scripts (need `pyserial`) |
| `docs/romdump.py`, `docs/preset_tones.csv` | probe / dump / check / export / table of the preset wave ROM (IC29 / IC30, not the 16 KB boot ROM); worked on the unit 2026-12-21 `[C]`; the CSV is the 64-preset tone table copied from the owner's RE notes (OS 1.10 page A=1, `[I]`) |
| `rom-dump/` | the dump (`bank2.bin`, `bank3.bin`, `SHA256SUMS`) and 64 WAVs (README §13); Roland's factory data, published by owner decision |
| `docs/evidence/` | dated bench evidence with certainty tags |

## 6. Current state (update at every stopping point)

- Parts: all components at home (owner, 2026-11-01). Whether the optional 74HCT125N (Variant B) was bought, and whether D1 is a 1N4001 or a 1N4148, is not recorded; its stripe is grey `[C]`.
- Built and bench-tested by the owner (2026-11-03) `[C]`: loopback passes (fails with LB2 removed); module RXD idles at 5.2 V; PC chain returns `90 3c 40` in Python; a Focusrite MIDI OUT was received through plug A (`docs/rx.py`); the W-30 (OS 1.07 from SCSI, booted normally) sends keys to `rx.py` and PuTTY; a MIDI note sent with `docs/tx.py` played on the W-30 after the plug-B wires were swapped; the ROM monitor starts with USER held and answers `M` (full reply in the evidence file).
- Evidence file: `docs/evidence/l2_link_bench_2026-11-03.md`.
- Wave ROM dumped (2026-12-21) `[C]`: bank 2 and bank 3 of the preset wave ROM read through the monitor (C011 0x80–0xBF, bank = E800 + 2 × voice), 64 WAVs exported, owner: sounds great. Files in `rom-dump/`, method in README §13, evidence `docs/evidence/rom_dump_2026-12-21.md`. Open: true sample rate, Loop meaning.
- Open, by choice: no DIN-cable continuity check (skipped by the owner); a red–black 5 V measurement on the module is not recorded.

## 7. Next tasks (suggested order)

1. Nothing is required for the link; it works in both directions and answers `M`.
2. Optional: a small hex-capture script for monitor sessions, only if the owner asks.
3. Keep the README, the evidence file and `docs/make_diagrams.py` in step with any new bench result.

## 8. How to respond

- Lead with the answer or the next concrete step; short mentoring asides on first use of a concept.
- State assumptions and proceed; ask only when the answer changes what you would do.
- Always give the colour/direction for any wiring instruction (module lead colour, DIN wire colour: plug A white = pin 4 / green = pin 5, plug B green = pin 4 / white = pin 5, **diode stripe = cathode = column 15**).
- End every proposal with steps the owner can run in VS Code (terminal commands or *Terminal → Run Task…*), split into **one logical change per commit** with the prefixes `docs:` and `tools:`; commit body states certainty and source of new facts. Windows 11 / PowerShell, Python 3.11+, run scripts with `python -I`.
- Never describe something as verified unless a script, test or measurement reproduced it; the drawings are "checked against the net list", not "tested".
- Never read whole large files or binaries.

## 9. Commands

```
python -I docs/make_diagrams.py            # regenerate + check the SVGs
python -I docs/make_diagrams.py --table    # print the hole-by-hole table for README §5
python -I docs/rx.py COM3                  # print received bytes as hex (60 s)
python -I docs/tx.py COM3 [channel|all]    # send a test note
python -I docs/romdump.py probe COM3       # EXPERIMENTAL: can the CPU window read the wave ROM? (USER held at power-on)
python -I docs/romdump.py dump COM3 --out local/romdump       # only if the probe says DIFFERENT
python -I docs/romdump.py export --from local/romdump         # offline: WAV per preset tone
```
