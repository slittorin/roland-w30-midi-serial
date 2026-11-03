import serial, sys, time
# usage: python -I docs/tx.py COM3 [channel 1-16 | all] [note 0-127]
# Sends a MIDI note-on (velocity 100), waits 1 s, then note-off. Plug B must be in the W-30 MIDI IN.
port = sys.argv[1]
chan = sys.argv[2] if len(sys.argv) > 2 else "1"
note = int(sys.argv[3]) if len(sys.argv) > 3 else 60
chans = range(16) if chan == "all" else [int(chan) - 1]
p = serial.Serial(port, 31250)
for c in chans:
    print("channel", c + 1, "note", note, flush=True)
    p.write(bytes([0x90 | c, note, 100]))
    time.sleep(1)
    p.write(bytes([0x80 | c, note, 0]))
    time.sleep(0.3)
