#!/usr/bin/env python3
"""Owner-interactive credential repair. Never logs the credential."""
import getpass
import os
import re
import subprocess
import sys
import warnings

SECURITY = "/usr/bin/security"
CLIENT = "/opt/homebrew/bin/tunnel-client"
SERVICE = "com.dvir.local-terminal.control-plane"
TUNNEL = "tunnel_6b060700ce0c8191a16f94e40d7c122b"
ACCOUNT = subprocess.check_output(["/usr/bin/id", "-un"], text=True).strip()

def check_metadata(key):
    env = os.environ.copy()
    env.pop("OPENAI_ADMIN_KEY", None)
    env.pop("OPENAI_API_KEY", None)
    env["CONTROL_PLANE_API_KEY"] = key
    try:
        result = subprocess.run([CLIENT, "admin", "tunnels", "get", TUNNEL],
                                env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=25)
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        return False

def saved_key():
    result = subprocess.run([SECURITY, "find-generic-password", "-a", ACCOUNT,
                             "-s", SERVICE, "-w"], capture_output=True,
                            text=True, timeout=25)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None

def main():
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Run locally in your own interactive Terminal.")
        return 1
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", ACCOUNT):
        print("Unexpected account format; no changes made.")
        return 1
    warnings.simplefilter("error", getpass.GetPassWarning)
    key = getpass.getpass("Paste the working API key (hidden; one time): ")
    if not re.fullmatch(r"sk-[A-Za-z0-9_-]{20,2000}", key):
        print("Invalid key format. Existing Keychain and connection unchanged.")
        return 1
    if not check_metadata(key):
        print("INPUT AUTHENTICATION FAILED. Existing Keychain and connection unchanged.")
        return 1
    print("INPUT AUTHENTICATION: PASS")
    # Pipe an explicit value through security's local stdin, not argv or its
    # 128-character getpass() prompt. Validated character set prevents quoting issues.
    command = f'add-generic-password -U -a "{ACCOUNT}" -s "{SERVICE}" -w "{key}"\n'
    result = subprocess.run([SECURITY, "-q", "-i"], input=command,
                            text=True, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=30)
    if result.returncode != 0 or saved_key() != key:
        print("KEYCHAIN ROUNDTRIP FAILED. Foreground connection unchanged.")
        return 1
    print("KEYCHAIN ROUNDTRIP: PASS")
    if not check_metadata(saved_key()):
        print("KEYCHAIN AUTHENTICATION FAILED. Foreground connection unchanged.")
        return 1
    print("KEYCHAIN AUTHENTICATION: PASS")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning, subprocess.TimeoutExpired):
        print("\nCancelled or timed out. Foreground connection unchanged.")
        sys.exit(1)
    except Exception:
        print("Local credential operation failed. No secret printed; foreground connection unchanged.")
        sys.exit(1)
