import serial, sys, time
p = serial.Serial(sys.argv[1], 31250, timeout=0.2)     # e.g. COM5
print("opened", p.port, p.baudrate, "- play keys on the W-30 (60 s, Ctrl+C to stop)", flush=True)
t = time.time()
n = 0
while time.time() - t < 60:
    d = p.read(max(1, p.in_waiting))     # returns as soon as a byte arrives
    if d:
        n += len(d)
        print(d.hex(" "), flush=True)
print("done,", n, "bytes received", flush=True)
