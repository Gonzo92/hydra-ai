#!/usr/bin/env python3
"""Generate VAPID keys into .env once. Never prints the private key."""
import base64, os, sys
from pathlib import Path

try:
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization
except Exception as exc:
    sys.exit(f"cryptography missing: {exc}")

env = Path("/opt/hydra/.env")
text = env.read_text()
if "VAPID_PRIVATE_KEY=" in text:
    print("vapid keys already present")
    sys.exit(0)

key = ec.generate_private_key(ec.SECP256R1())
priv = key.private_numbers().private_value.to_bytes(32, "big")
pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
b64 = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
with env.open("a") as f:
    f.write(f"\nVAPID_PRIVATE_KEY={b64(priv)}\nVAPID_PUBLIC_KEY={b64(pub)}\nVAPID_SUBJECT=mailto:admin@hydra.local\n")
print("vapid keys generated (private key not printed)")