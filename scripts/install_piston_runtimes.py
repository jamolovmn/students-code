#!/usr/bin/env python3
"""Run after Piston is healthy to install required language runtimes."""
import http.client
import json
import sys

PISTON_HOST = "piston"
PISTON_PORT = 2000
# "gcc" installs c, c++, d, fortran in one package
LANGUAGES = ["python", "gcc", "java"]


def install_runtime(language: str) -> bool:
    try:
        conn = http.client.HTTPConnection(PISTON_HOST, PISTON_PORT, timeout=60)
        body = json.dumps({"language": language, "version": "*"})
        conn.request("POST", "/api/v2/packages", body, {"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = resp.read().decode()
        conn.close()
        print(f"  [{resp.status}] {language}: {data[:120]}")
        # 200/201 = installed; 500 + "Already installed" = already present (volume persisted)
        return resp.status in (200, 201) or "Already installed" in data
    except Exception as exc:
        print(f"  ERROR installing {language}: {exc}", file=sys.stderr)
        return False


if __name__ == "__main__":
    print("Installing Piston language runtimes...")
    failures = []
    for lang in LANGUAGES:
        print(f"Installing {lang}...")
        if not install_runtime(lang):
            failures.append(lang)

    if failures:
        print(f"\nWARNING: failed to install: {failures}", file=sys.stderr)
        sys.exit(1)
    else:
        print("\nAll runtimes installed successfully.")
