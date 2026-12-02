import re
import subprocess
import sys
import time

ADB = r"C:\Users\Gozno\AppData\Local\Android\Sdk\platform-tools\adb.exe"


def sh(*args):
    return subprocess.run([ADB, "shell", *args], capture_output=True, text=True, timeout=30).stdout


def sample(n=6):
    vals = []
    for _ in range(n):
        out = sh("top", "-b", "-n", "1", "-o", "PID,%CPU,ARGS")
        for line in out.splitlines():
            if "net.hydra.assistant" in line:
                m = re.match(r"\s*(\d+)\s+([\d.]+)\s", line)
                if m:
                    vals.append(float(m.group(2)))
                break
        time.sleep(1.2)
    return vals


def report(label, vals):
    if not vals:
        print(label, "no samples")
        return
    print(f"{label}: samples={','.join(f'{v:g}' for v in vals)} avg={sum(vals)/len(vals):.1f}% max={max(vals):g}%")


sh("input", "tap", "230", "2170")  # Hub
time.sleep(4)
report("HUB", sample())

sh("input", "tap", "404", "2170")  # Czat
time.sleep(3)
report("CZAT", sample())

sh("input", "tap", "230", "2170")  # back to Hub
time.sleep(2)
