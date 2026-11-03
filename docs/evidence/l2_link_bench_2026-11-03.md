# L2 link — bench evidence, 2026-11-03

Method: owner bench session with the breadboard adapter (README.md), USB-UART module on COM3, PuTTY and the scripts
`docs/rx.py` / `docs/tx.py`; the `M` reply is read from the end of the PuTTY log as hex.
Certainty: `[C]` = observed by the owner or reproduced by a script on the owner's unit. No RAM or ROM dump is included.

## Link checks

| Check | Result | Cert. |
|---|---|---|
| Loopback (LB1 + LB2, PuTTY, local echo off) | typed characters come back; they stop when LB2 is removed | `[C]` |
| Module RXD at idle, multimeter | 5.2 V (module red–black not recorded) | `[C]` |
| Python round trip over the loopback | sent `90 3c 40`, received `90 3c 40` | `[C]` |
| Focusrite MIDI OUT → plug A | bytes appear in `rx.py` | `[C]` |
| W-30 + Focusrite + DAW | keys are recorded, playback sounds on the W-30 (the W-30's MIDI works) | `[C]` |
| W-30 MIDI OUT → plug A | W-30 keys appear in PuTTY and `rx.py` when the W-30 is booted normally (OS 1.07, SCSI) | `[C]` |
| Same, first attempts | nothing seen; probably the W-30 was not booted normally | `[H]` |
| `rx.py` RXD multimeter dip while playing | 5.16–5.19 V against 5.2 V idle: too small to prove data | `[C]` for the numbers |
| `tx.py` note → W-30 MIDI IN (plug B) | note plays after the plug-B wires were swapped | `[C]` |

## DIN cable wiring

| | Plug A (receive, T1) | Plug B (send, T2) |
|---|---|---|
| Pole 1 (pin 4 side) | white (hole 3c) | green (hole 22h) |
| Pole 2 (pin 5 side) | green (hole 4c) | white (hole 23h) |
| Other wires | owner's list: pin 1 red, pin 2 yellow, pin 3 blue | not recorded |

`[C]` for the working positions (bench). The owner's list says white = pin 4 and green = pin 5 for the cable; plug B behaves the
other way round. Not settled: no continuity check yet.

## ROM monitor, `M` command

Entry: holding **USER** while powering on starts the ROM monitor `[C]` (owner). A few seconds of holding were enough; the
minimum was not measured. The **LCD stays empty** `[C]`. Serial settings that worked: 31,250 baud, 8N1 `[C]`.

Reply to `M`, last bytes of the PuTTY log as hex `[C]`:

```
1B 5B 32 31 6D 20 20 69 38 30 39 36 20 4D 54 20 4D 4F 4E 49 54 45 52 20 20 56 65 72 20 34 2E 30
20 20 20 5B 20 4F 4E 20 4C 49 4E 45 20 5D 1B 5B 32 32 6D 0A 0D 2F
```

Decoded: `ESC[21m`, two spaces, `i8096 MT MONITER  Ver 4.0   [ ON LINE ]`, `ESC[22m`, line feed `0A`, carriage return `0D`, `/` prompt.

| Item | Emulator prediction (`tests/test_w30emu.py`) `[I]` | Unit `[C]` |
|---|---|---|
| escape codes around the banner | `ESC[21m` … `ESC[22m` | same |
| newline after the banner | `0A 0D` | same |
| prompt | `/` | same |

The earlier bytes in the same log end in `/` as well, which fits `/` being a prompt after each reply `[I]`. Commands other than `M`
are documented in a separate project and are not described here.

## Other facts confirmed by the owner

* DIN pin order on the plug, 6N138 pinout, diode stripe = cathode; the stripe on the diode in use is grey.
* Plug polarity swaps at T1 and T2 during testing did no harm.
