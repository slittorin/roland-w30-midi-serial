#!/usr/bin/env python3
"""romdump.py - probe, dump and split the W-30 preset WAVE ROM (RamNumber 2 / 3) through the ROM monitor. WORKED ON THE OWNER'S UNIT 2026-12-21 (README section 13).

(The W-30's own 16 KB boot ROM v1.03 is not the wave ROM; the wave ROM is IC29 / IC30, LH534145 / LH534146.)

Why it might work (INFERRED / HYPOTHESIS; sources: the owner's reverse-engineering notes, not copied into this folder):
  * The OS builds the block-register (0xC011) value as bank x 64 + block; the 64 preset tones all use bank 2 or 3, i.e. 0x80..0xFF [I].
  * IC29 / IC30 share the 12-bit data bus of the sample DRAM and are selected by IC28's CAS2 / CAS3 [C wiring, H role].
  * Blocks 0..127 (DRAM) were read on the unit; 0x80..0xFF never were.
  * AGAINST: the OS cache-clear loop counts C011 over 0x7E..0x81, which looks like bit 7 being ignored (aliasing to blocks 0 / 1) [H].
  The `probe` command decides this on the unit. `dump` refuses unless the probe says DIFFERENT.

FINDING of the first run (2026-12-21, owner's dump): blocks 0x80..0xFF DO return ROM-like data, but 0x80+k and 0xC0+k are identical, so C011 bit 6
does not choose the bank; the data fits the BANK 3 tone boundaries (23 of 30 bank-3 tones start at exactly 0; bank-2 boundaries show no break) [I].
HYPOTHESIS (next step): the bank (RamNumber bit 0) is the per-voice register E800 + 2 x voice that the OS writes (IC33 forms the ROM's top address
line RA). `--ra 0|1` writes that value to all 16 registers E800..E81E before reading; the dump then holds bank 2 (ra 0, blocks 0x80..0xBF) or bank 3
(ra 1, blocks 0xC0..0xFF). `check` repeats the boundary test offline. The registers are NOT restored afterwards (original value unknown): power-cycle.

Monitor commands sent (ROM 1.03, CLAUDE.md section 4 rule 1): '/', 'M', 'R AAAA NNNN' (read), 'W AAAA NNNN bytes' (inside the scratch page
0x7B00-0x7BFF; with --ra also one byte 00 or 01 to each even address E800..E81E), 'G AAAA 0000' (ONLY 0x075B = the ROM's own sound start-up, and our
routine at 0x7B00). Nothing else. The wave ROM and
the DRAM are only read. The scratch page is saved first and restored at the end. Back up the unit's data first (RAM has no battery anyway).

Usage (Windows 11, repo root; pip install pyserial; PuTTY closed; switch the W-30 on with USER held and release USER when it is on):
    python -I docs/romdump.py probe  COM3 [--ra 0|1] [--compare local/romdump]
    python -I docs/romdump.py dump   COM3 --ra 0                       # -> local/romdump_ra0 (64 blocks, bank 2, about 3 minutes); same --out = resume
    python -I docs/romdump.py check  --from local/romdump_ra0          # offline: boundary test of the tones of the dumped bank(s)
    python -I docs/romdump.py export --from local/romdump local/romdump_ra0   # offline: WAV per tone, later folders override earlier ones
Output goes to local/ (private, never committed; the wave data is Roland factory material).
"""
from __future__ import annotations

import argparse
import csv
import json
import struct
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BAUD = 31250
BANNER = bytes.fromhex(                                   # reply to 'M', ends with the '/' prompt (docs/evidence/l2_link_bench_2026-11-03.md)
    "1B 5B 32 31 6D 20 20 69 38 30 39 36 20 4D 54 20 4D 4F 4E 49 54 45 52 20 20 56 65 72 20 34 2E 30"
    " 20 20 20 5B 20 4F 4E 20 4C 49 4E 45 20 5D 1B 5B 32 32 6D 0A 0D 2F")
ROM_TEXT = bytes.fromhex("1B5B32316D20206938303936204D5420")  # ROM bytes at 0x2250, to be sure it is ROM 1.03
SCRATCH, SCRATCH_LEN = 0x7B00, 0x100                     # the only RAM written
ROUTINE, PARAMS = 0x7B00, 0x7BC0                         # routine; its 6 parameter bytes: block, 0, byte offset lo / hi, count lo / hi
PROMPT_ENTRY = 0x220E                                    # ROM: print '/' and return to the command loop
TX_HELPER = 0x2306                                       # ROM: send r:1A on the serial port and wait for TI
RA_REGISTERS = tuple(range(0xE800, 0xE820, 2))           # E800 + 2 x voice, 16 voices: RamNumber bit 0 as written by the OS [C writes, I meaning]
ROM_SOUND_INIT = 0x075B                                  # ROM API slot 0: sound-chip start-up; the monitor path never calls it (without it the window is dead)
BLOCK_SAMPLES = 4096
FIRST_ROM_BLOCK, ROM_BLOCKS = 0x80, 128                  # bank 2 = 0x80..0xBF, bank 3 = 0xC0..0xFF [I]
CHUNK = 1024
PROBE_BLOCKS = (0, 1, 2, 3, 63, 64, 65, 127)             # each read as itself and as block + 0x80
PROBE_POINTS, PROBE_RUN = (0, 1000, 3000), 32
NOMINAL_RATE = {0: 30000, 1: 15000}                      # tone byte 0x0B; true rates 30.72 / 15.36 kHz are a HYPOTHESIS
LOOP_MODES = {0: "forward", 1: "alternate", 2: "one shot", 3: "reverse"}

# the routine as used (and verified) in the owner's 2026-11-09 wave-RAM read-back, 54 bytes, MCS-96:
#   ldb PARAMS,30 ; stb c011,30 ; ld PARAMS+2,32 ; ldb e001[32],zero (address strobe) ; ld PARAMS+4,34
#   loop: ldb c809,36 ; ldb c80b,37 ; ldb 36,1a ; lcall 2306 ; ldb 37,1a ; lcall 2306 ; dec 34 ; jne loop ; ljmp 220e
ROUTINE_HEX = "b301c07b30c70111c030a301c27b32b33301e000a301c47b34b30109c836b3010bc837b0361aefdda7b0371aefd7a70534d7e6e7d8a6"


class MonitorError(RuntimeError):
    pass


def wave_routine() -> bytes:
    code = bytearray()
    here = lambda: ROUTINE + len(code)                                                # noqa: E731

    def call(target: int) -> None:
        d = (target - (here() + 3)) & 0xFFFF
        code.extend((0xEF, d & 0xFF, d >> 8))

    p = PARAMS
    code.extend((0xB3, 0x01, p & 0xFF, p >> 8, 0x30))
    code.extend((0xC7, 0x01, 0x11, 0xC0, 0x30))
    code.extend((0xA3, 0x01, (p + 2) & 0xFF, (p + 2) >> 8, 0x32))
    code.extend((0xB3, 0x33, 0x01, 0xE0, 0x00))
    code.extend((0xA3, 0x01, (p + 4) & 0xFF, (p + 4) >> 8, 0x34))
    loop = here()
    code.extend((0xB3, 0x01, 0x09, 0xC8, 0x36))
    code.extend((0xB3, 0x01, 0x0B, 0xC8, 0x37))
    code.extend((0xB0, 0x36, 0x1A)); call(TX_HELPER)
    code.extend((0xB0, 0x37, 0x1A)); call(TX_HELPER)
    code.extend((0x05, 0x34))
    code.extend((0xD7, (loop - (here() + 2)) & 0xFF))
    d = (PROMPT_ENTRY - (here() + 3)) & 0xFFFF
    code.extend((0xE7, d & 0xFF, d >> 8))
    return bytes(code)


assert wave_routine().hex() == ROUTINE_HEX, "routine bytes differ from the verified ones"


class Monitor:
    def __init__(self, ser, log=None) -> None:
        self.ser, self.log, self.echo = ser, log, None
        self.routine_ready = False                      # True only while OUR routine is in the scratch page: G never runs anything else

    def _note(self, text: str) -> None:
        if self.log:
            self.log.write(f"{time.strftime('%H:%M:%S')} {text[:200]}\n")
            self.log.flush()

    def drain(self) -> None:
        self.ser.read(4096)
        self.ser.reset_input_buffer()

    def exchange(self, cmd: bytes, reply_len: int, timeout: float | None = None) -> bytes:
        self.drain()
        self._note("TX " + cmd[:60].hex(" "))
        self.ser.write(cmd)
        expect = reply_len + (len(cmd) if self.echo else 0)
        limit = time.monotonic() + (timeout if timeout is not None else (len(cmd) + expect) * 10 / BAUD * 1.3 + 1.5)
        buf = bytearray()
        while len(buf) < expect and time.monotonic() < limit:
            buf += self.ser.read(expect - len(buf))
        if len(buf) != expect:
            raise MonitorError(f"short reply to {cmd[:12]!r}: {len(buf)} of {expect} bytes. Power-cycle the W-30 with USER held.")
        if self.echo:
            if bytes(buf[:len(cmd)]) != cmd:
                raise MonitorError(f"echo does not match the command {cmd[:12]!r}")
            del buf[:len(cmd)]
        return bytes(buf)

    def calibrate(self) -> bool:
        self.drain()
        self.ser.write(b"/")
        end, buf = time.monotonic() + 0.5, bytearray()
        while len(buf) < 2 and time.monotonic() < end:
            buf += self.ser.read(2 - len(buf))
        if bytes(buf) in (b"/", b"//"):
            self.echo = len(buf) == 2
            return True
        return False

    def wait_for_monitor(self, seconds: float) -> None:
        end, told = time.monotonic() + seconds, False
        while not self.calibrate():
            if time.monotonic() > end:
                raise MonitorError("no answer from the monitor. Hold USER while switching the W-30 on; close PuTTY.")
            if not told:
                print("waiting for the monitor (switch the W-30 off and on with USER held; release it when the unit is on) ...", flush=True)
                told = True

    def sync(self) -> None:
        if self.exchange(b"/", 1) != b"/":
            raise MonitorError("monitor lost sync")

    def read_mem(self, addr: int, count: int) -> bytes:
        if not (0x0018 <= addr and addr + count <= 0xC000 and 0 < count <= 0xFFFF):
            raise MonitorError(f"refusing to read 0x{addr:04X}+{count} (allowed: 0x0018-0xBFFF)")
        data = self.exchange(b"R%04X%04X" % (addr, count), 2 * count + 1)
        if data[-1:] != b"/":
            raise MonitorError("read reply does not end in the '/' prompt")
        return bytes.fromhex(data[:-1].decode("ascii"))

    def write_scratch(self, data: bytes) -> None:
        self.exchange(b"W%04X%04X" % (SCRATCH, len(data)) + data.hex().upper().encode("ascii"), 0)
        self.sync()

    def identify(self) -> None:
        if self.exchange(b"M", len(BANNER)) != BANNER:
            raise MonitorError("the reply to M is not the known ROM 1.03 banner")
        if self.read_mem(0x2250, 16) != ROM_TEXT:
            raise MonitorError("ROM bytes at 0x2250 differ from ROM 1.03")

    def rom_init(self, settle: float = 2.5) -> None:
        """G 075B: the ROM's own sound start-up (about 1 s); it returns to the monitor loop silently."""
        self.exchange(b"G%04X0000" % ROM_SOUND_INIT, 0)
        time.sleep(settle)
        self.sync()

    def set_ra(self, value: int) -> None:
        """--ra: write 0 or 1 to E800..E81E (one byte each, like the OS voice driver). Not read back (the monitor does not read I/O) and not restored."""
        if value not in (0, 1):
            raise MonitorError("RA value must be 0 or 1")
        for addr in RA_REGISTERS:
            self.exchange(b"W%04X%04X%02X" % (addr, 1, value), 0)
            self.sync()

    def install_routine(self) -> bytes:
        original = self.read_mem(SCRATCH, SCRATCH_LEN)
        code = wave_routine()
        self.write_scratch(code)
        if self.read_mem(ROUTINE, len(code)) != code:
            raise MonitorError("the routine read back differently from what was written")
        self.routine_ready = True
        return original

    def restore_scratch(self, original: bytes) -> None:
        self.routine_ready = False
        self.write_scratch(original)

    def read_samples(self, block: int, first: int, count: int) -> list[int]:
        """count 16-bit words of wave block `block` (0..255) from sample `first`; the routine sends low byte then high byte per sample."""
        if not self.routine_ready:
            raise MonitorError("routine is not installed: refusing to start code at the scratch page")
        if not (0 <= block <= 0xFF and 0 <= first and 1 <= count and first + count <= BLOCK_SAMPLES):
            raise MonitorError("read outside one block")
        params = bytes((block, 0, (2 * first) & 0xFF, (2 * first) >> 8, count & 0xFF, count >> 8))
        burst = b"W%04X%04X" % (PARAMS, 6) + params.hex().upper().encode("ascii") + b"G%04X0000" % ROUTINE
        data = self.exchange(burst, 2 * count + 1)
        if data[-1:] != b"/":
            raise MonitorError("wave read did not return to the monitor prompt")
        return [data[i] | data[i + 1] << 8 for i in range(0, len(data) - 1, 2)]


def roughness(samples: list[int]) -> float:
    """Mean step between neighbours / mean absolute deviation: about 1 for noise, well below 1 for a waveform."""
    if len(samples) < 3:
        return 0.0
    s = [w - 0x10000 if w & 0x8000 else w for w in samples]
    mean = sum(s) / len(s)
    dev = sum(abs(x - mean) for x in s) / len(s)
    step = sum(abs(a - b) for a, b in zip(s, s[1:])) / (len(s) - 1)
    return step / dev if dev else 0.0


def probe(mon: Monitor, say=print, base: int = FIRST_ROM_BLOCK) -> dict:
    rows = []
    for b in (x for x in PROBE_BLOCKS if x + base <= 0xFF):                           # bank 3 base 0xC0: only blocks 0..63
        ram = [mon.read_samples(b, p, PROBE_RUN) for p in PROBE_POINTS]
        rom = [mon.read_samples(b + base, p, PROBE_RUN) for p in PROBE_POINTS]
        flat = [w for run in rom for w in run]
        verdict = "STALE" if len(set(flat)) <= 1 else "ALIAS" if rom == ram else "DIFFERENT"
        rows.append({"block": b, "rom_block": b + base, "verdict": verdict,
                     "roughness_rom": round(sum(map(roughness, rom)) / len(rom), 2), "roughness_ram": round(sum(map(roughness, ram)) / len(ram), 2),
                     "rom_first_words": [f"{w:04X}" for w in rom[0][:8]], "ram_first_words": [f"{w:04X}" for w in ram[0][:8]]})
        r = rows[-1]
        say(f"  block 0x{r['rom_block']:02X} vs 0x{b:02X}: {verdict:9s} roughness rom {r['roughness_rom']} ram {r['roughness_ram']}  rom {' '.join(r['rom_first_words'])}")
    kinds = {r["verdict"] for r in rows}
    overall = kinds.pop() if len(kinds) == 1 else "MIXED"
    note = {"DIFFERENT": "blocks 0x80..0xFF are not a copy of blocks 0..127: CANDIDATE ROM data. Dump, export, then LISTEN to a WAV and compare it with the "
                         "same preset played on the unit.",
            "ALIAS": "bit 7 of C011 is ignored: 0x80..0xFF are the DRAM again; this route does not reach the wave ROM.",
            "STALE": "no memory cycle took place (every word equal): the sound start-up did not run, or the window is closed.",
            "MIXED": "inconsistent: read the rows above."}[overall]
    say(f"verdict: {overall} - {note}")
    return {"verdict": overall, "note": note, "rows": rows}


def dump(mon: Monitor, out: Path, say=print, first: int = FIRST_ROM_BLOCK, count: int = ROM_BLOCKS) -> None:
    (out / "blocks").mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    for n, block in enumerate(range(first, first + count)):
        path = out / "blocks" / f"block_{block:03d}.bin"
        if path.exists() and path.stat().st_size == 2 * BLOCK_SAMPLES:
            continue                                                                  # resume
        words: list[int] = []
        for p in range(0, BLOCK_SAMPLES, CHUNK):
            words += mon.read_samples(block, p, CHUNK)
        path.write_bytes(b"".join(w.to_bytes(2, "little") for w in words))
        say(f"  block 0x{block:02X} ({n + 1}/{count}) saved, {time.monotonic() - t0:.0f} s")
    assemble(out)


def same_as_dump(mon: Monitor, folder: Path, block: int, say=print) -> bool | None:
    """--compare: is block `block` now the same as in an earlier dump? (tells whether the E800 write changed what the window returns)"""
    f = folder / "blocks" / f"block_{block:03d}.bin"
    if not f.exists():
        say(f"  (no {f} to compare with)")
        return None
    old = f.read_bytes()
    result = all(mon.read_samples(block, p, 64) == [old[2 * (p + i)] | old[2 * (p + i) + 1] << 8 for i in range(64)] for p in (0, 1500, 3500))
    say(f"  block 0x{block:02X} compared with {folder.name}: " + ("SAME as before - the register write changed nothing" if result else "CHANGED"))
    return result


def check(banks: dict[int, bytes], say=print) -> dict:
    """Boundary test: a tone should start near 0 and sit next to a break (not a smooth continuation) at the boundary to the next tone of its bank."""
    tones, result = read_tone_table(), {}
    for bank, data in sorted(banks.items()):
        w = lambda i: int.from_bytes(data[2 * i:2 * i + 2], "little", signed=True)   # noqa: E731
        mine = sorted((t for t in tones if t["bank"] == bank), key=lambda t: t["start"])
        zero = sum(1 for t in mine if w(t["start"]) == 0)
        jumps = []
        for a, b in zip(mine, mine[1:]):
            if b["start"] == a["stop"] + 1:
                seg = [w(i) for i in range(max(a["start"], a["stop"] - 2000), a["stop"])]
                step = sum(abs(x - y) for x, y in zip(seg, seg[1:])) / max(1, len(seg) - 1) or 1
                jumps.append(abs(w(b["start"]) - w(a["stop"])) / step)
        jumps.sort()
        med = round(jumps[len(jumps) // 2], 1) if jumps else None
        result[bank] = {"tones": len(mine), "start_exactly_zero": zero, "median_boundary_jump": med}
        say(f"bank {bank}: {len(mine)} tones, start exactly 0: {zero}, median jump at tone boundaries: {med}x the local step "
            f"(right data: most tones start at exactly 0; wrong data: almost none do. The jump alone proves nothing: it is 0 when a tone ends at 0 too)")
    return result


def loops_and_coverage(banks: dict[int, bytes], say=print) -> dict:
    """Loop seam: for forward / alternate loops |sample[Stop] - sample[Loop]| in units of the median step inside the loop (small = Loop is the loop start and
    Stop the loop end, seamless). Coverage: bank ranges that no preset uses."""
    import statistics
    tones, result = read_tone_table(), {}
    for bank, data in sorted(banks.items()):
        w = lambda i: int.from_bytes(data[2 * i:2 * i + 2], "little", signed=True)   # noqa: E731
        seams = []
        for t in tones:
            if t["bank"] == bank and t["loop_mode"] in (0, 1):
                seg = [w(i) for i in range(t["loop"], t["stop"] + 1)]
                step = statistics.median(abs(x - y) for x, y in zip(seg, seg[1:])) or 1
                seams.append(abs(w(t["stop"]) - w(t["loop"])) / step)
        spans, cur, unused = sorted((t["start"], t["stop"]) for t in tones if t["bank"] == bank), -1, []
        for a, b in spans:
            if a > cur + 1:
                unused.append((cur + 1, a - 1))
            cur = max(cur, b)
        unused.append((cur + 1, len(data) // 2 - 1))
        n = sum(b - a + 1 for a, b in unused)
        seams.sort()
        result[bank] = {"loops": len(seams), "seam_median": round(seams[len(seams) // 2], 1) if seams else None,
                        "seam_within_3_steps": sum(1 for x in seams if x <= 3), "unused_samples": n, "unused_ranges": len(unused)}
        say(f"bank {bank}: {len(seams)} forward/alternate loops, seam median {result[bank]['seam_median']}x step, {result[bank]['seam_within_3_steps']} within 3 steps; "
            f"{n} samples in {len(unused)} range(s) used by no preset: " + ", ".join(f"0x{a:05X}-0x{b:05X}" for a, b in unused if b - a >= 500))
    return result


def assemble(folder: Path) -> dict[int, bytes]:
    """bank 2 = blocks 128..191, bank 3 = 192..255 -> bank2.bin / bank3.bin (2 bytes per sample, low byte first)."""
    banks = {}
    for bank in (2, 3):
        files = [folder / "blocks" / f"block_{b:03d}.bin" for b in range(64 * bank, 64 * bank + 64)]
        if all(f.exists() for f in files):
            banks[bank] = b"".join(f.read_bytes() for f in files)
            (folder / f"bank{bank}.bin").write_bytes(banks[bank])
    return banks


def read_tone_table(path: Path = HERE / "preset_tones.csv") -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: (v if k == "name" else int(v)) for k, v in row.items()} for row in csv.DictReader(f)]


def wav_bytes(samples: list[int], rate: int, loop: tuple[int, int, int] | None) -> bytes:
    """16-bit mono PCM; loop = (kind, first, last) inside this WAV as a `smpl` chunk (kind 0 forward, 1 alternate)."""
    pcm = b"".join(struct.pack("<h", s) for s in samples)
    fmt = struct.pack("<HHIIHH", 1, 1, rate, rate * 2, 2, 16)
    body = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm
    if loop:
        kind, first, last = loop
        smpl = struct.pack("<IIIIIIIII", 0, 0, round(1e9 / rate), 60, 0, 0, 0, 1, 0) + struct.pack("<IIIIII", 0, kind, first, last, 0, 0)
        body += b"smpl" + struct.pack("<I", len(smpl)) + smpl
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body


def safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "._+-" else "_" for c in name.strip()).strip("_") or "tone"


def load_banks(folders: list[Path]) -> dict[int, bytes]:
    banks: dict[int, bytes] = {}
    for folder in folders:                                                            # later folders override earlier ones
        found = {b: (folder / f"bank{b}.bin").read_bytes() for b in (2, 3) if (folder / f"bank{b}.bin").exists()} or assemble(folder)
        banks.update(found)
    if not banks:
        raise SystemExit("no bank2.bin / bank3.bin or complete blocks/ in " + ", ".join(map(str, folders)))
    return banks


def export(folders: list[Path], out: Path, say=print) -> int:
    banks = load_banks(folders)
    out.mkdir(parents=True, exist_ok=True)
    rows, written = [], 0
    for t in read_tone_table():
        data, row = banks.get(t["bank"]), dict(t, wav="", note="", loop_mode=LOOP_MODES.get(t["loop_mode"], "?"))
        if data is None:
            row["note"] = f"bank {t['bank']} not dumped"
        elif t["stop"] < t["start"] or 2 * (t["stop"] + 1) > len(data):
            row["note"] = "Start / Stop outside the dumped bank"
        else:
            samples = [int.from_bytes(data[2 * i:2 * i + 2], "little", signed=True) for i in range(t["start"], t["stop"] + 1)]
            loop = (t["loop_mode"], t["loop"] - t["start"], t["stop"] - t["start"]) if t["loop_mode"] in (0, 1) and t["start"] <= t["loop"] <= t["stop"] else None
            row["wav"] = f"{t['number']:02d}_{safe(t['name'])}_bank{t['bank']}.wav"
            (out / row["wav"]).write_bytes(wav_bytes(samples, NOMINAL_RATE.get(t["rate"], 30000), loop))
            written += 1
        rows.append(row)
    with open(out / "rom_tones.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["number", "name", "bank", "start", "stop", "loop", "loop_mode", "rate", "wav", "note"])
        w.writeheader()
        w.writerows(rows)
    say(f"{written} of {len(rows)} tones written to {out}")
    return written


def markdown_table() -> str:
    """The preset-tone table of README section 13 (python -I docs/romdump.py table)."""
    lines = ["| # | Name | Bank | Start | Stop | Loop | Loop mode | Rate | Samples | WAV |", "|--:|---|--:|--:|--:|--:|---|---|--:|---|"]
    for t in read_tone_table():
        wav = f"{t['number']:02d}_{safe(t['name'])}_bank{t['bank']}.wav"
        lines.append(f"| {t['number']} | {t['name']} | {t['bank']} | 0x{t['start']:06X} | 0x{t['stop']:06X} | 0x{t['loop']:06X} | {LOOP_MODES[t['loop_mode']]} "
                     f"| {NOMINAL_RATE[t['rate']] // 1000} kHz | {t['stop'] - t['start'] + 1} | `{wav}` |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=("probe", "dump", "check", "export", "table"))
    ap.add_argument("port", nargs="?", help="COM port, e.g. COM3 (probe, dump)")
    ap.add_argument("--out", help="output folder (default local/romdump)")
    ap.add_argument("--from", dest="src", nargs="+", help="check / export: folder(s) with bank2.bin / bank3.bin or blocks/")
    ap.add_argument("--ra", type=int, choices=(0, 1), help="write this RamNumber bit 0 to E800..E81E before reading (probe, dump); 0 = bank 2, 1 = bank 3")
    ap.add_argument("--compare", help="probe / dump with --ra: folder of an earlier dump; report whether block 0x80 / 0xC0 changed")
    ap.add_argument("--wait", type=float, default=180.0, help="seconds to wait for the monitor (default 180)")
    ap.add_argument("--force", action="store_true", help="dump even if the probe verdict is not DIFFERENT")
    opt = ap.parse_args(argv)
    if opt.command == "table":
        print(markdown_table())
        return 0
    if opt.command in ("check", "export"):
        if not opt.src:
            ap.error(f"{opt.command} needs --from FOLDER [FOLDER ...]")
        folders = [Path(x) for x in opt.src]
        if opt.command == "check":
            banks = load_banks(folders)
            check(banks)
            loops_and_coverage(banks)
        else:
            export(folders, Path(opt.out) if opt.out else folders[-1] / "wav")
        return 0
    if not opt.port:
        ap.error("probe and dump need the COM port")
    import serial                                                                     # pip install pyserial
    out = Path(opt.out) if opt.out else ROOT / "local" / ("romdump" if opt.ra is None else f"romdump_ra{opt.ra}")
    out.mkdir(parents=True, exist_ok=True)
    base = FIRST_ROM_BLOCK + (64 if opt.ra == 1 else 0)                               # the OS reads bank b at block 64 x b + k
    count = ROM_BLOCKS if opt.ra is None else 64
    tag = out / "ra.txt"
    if opt.command == "dump" and tag.exists() and tag.read_text().strip() != str(opt.ra):
        print(f"{out} holds a dump made with --ra {tag.read_text().strip()}; use another --out", file=sys.stderr)
        return 2
    try:
        ser = serial.Serial(opt.port, BAUD, bytesize=8, parity="N", stopbits=1, timeout=0.05, write_timeout=2)
    except serial.SerialException as exc:
        print(f"cannot open {opt.port}: {exc}\nClose PuTTY and any other program that uses the port.", file=sys.stderr)
        return 2
    status, original = 0, None
    with ser, open(out / "session.log", "a", encoding="utf-8") as log:
        mon = Monitor(ser, log)
        try:
            mon.wait_for_monitor(opt.wait)
            mon.identify()
            print("monitor answers; running the ROM sound start-up (G 075B, about 3 s) ...", flush=True)
            mon.rom_init()
            original = mon.install_routine()
            if opt.ra is not None:
                print(f"writing RamNumber bit 0 = {opt.ra} to E800..E81E ...", flush=True)
                mon.set_ra(opt.ra)
            if opt.compare:
                same_as_dump(mon, Path(opt.compare), base)
            result = probe(mon, base=base)
            result["ra"] = opt.ra
            (out / "probe.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
            if opt.command == "dump":
                if result["verdict"] != "DIFFERENT" and not opt.force:
                    print("not dumping: the probe verdict is not DIFFERENT (use --force to dump anyway)", file=sys.stderr)
                    status = 1
                else:
                    tag.write_text(str(opt.ra))
                    dump(mon, out, first=base, count=count)
                    banks = assemble(out)
                    print("dump done" if banks else "incomplete: rerun with the same --out to resume")
                    if banks:
                        check(banks)
        except KeyboardInterrupt:
            print("stopped by the user (rerun dump with the same --out to resume)")
            status = 1
        except MonitorError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            status = 1
        finally:
            if original is not None:
                try:
                    mon.restore_scratch(original)
                except (MonitorError, OSError):
                    print("could not restore the scratch page 0x7B00 (power-cycle the unit)", file=sys.stderr)
    print(f"output: {out}")
    return status


if __name__ == "__main__":
    sys.exit(main())
