#!/usr/bin/env python3
"""Prints the file name that points Sloth Remote at your server.

    python3 make-filename.py support.example.com 'PUBLIC_KEY='

PUBLIC_KEY is the content of id_ed25519.pub, never id_ed25519. "-qs-" starts the
app in quick support mode, which asks for administrator permission when it opens.
"""
import base64, json, sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
host, key = sys.argv[1:]
if len(base64.b64decode(key, validate=True)) != 32:
    sys.exit("That is not a public key: it should be 32 bytes. Use id_ed25519.pub.")
config = json.dumps({"key": key, "host": host, "api": "", "relay": ""}, separators=(",", ":"))
code = base64.urlsafe_b64encode(config.encode()).decode().rstrip("=")[::-1]
print(f"sloth-remote-qs-licensed-{code}.exe")
