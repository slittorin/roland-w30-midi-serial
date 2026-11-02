import serial, sys, time
p = serial.Serial(sys.argv[1], 31250, timeout=0.2)     # e.g. COM5
t = time.time()
while time.time() - t < 20:
    d = p.read(64)
    if d:
        print(d.hex(" "))