import socket, sys, time
from pathlib import Path

assert sys.argv[1] in ("check", "run")
with socket.socket(socket.AF_UNIX) as s:
    s.settimeout(2700)
    for i in range(60):
        try:
            s.connect(str(Path(__file__).resolve().parent / "session.sock"))
            break
        except (FileNotFoundError, ConnectionRefusedError):
            if i == 59:
                raise
            time.sleep(1)
    s.sendall(sys.argv[1].encode())
    ret = s.recv(64)
    print(ret.decode())
    sys.exit(0 if ret == b"OK" else 1)
