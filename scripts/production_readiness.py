"""Read-only local readiness probe. Never prints credentials or market payloads."""
import argparse
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=os.environ.get("PFRT_ROOT") or os.environ.get("PFRT_DATA_ROOT"))
    parser.add_argument("--on", help="Security master effective date, YYYY-MM-DD")
    parser.add_argument("--search", default="")
    args = parser.parse_args()
    token = os.environ.get("PFRT_NATIVE_TOKEN", "")
    enrollment = os.environ.get("PFRT_WEB_ENROLLMENT", "")
    root = Path(args.root).expanduser() if args.root else None
    print("Native credential:", "configured" if len(token) >= 32 else "missing or invalid")
    print("Web enrollment:", "configured" if len(enrollment) >= 32 else "missing or invalid")
    print("Runtime root:", "directory exists; authorization and contents unverified" if root and root.is_dir() else "missing or unavailable")
    with socket.socket() as sock:
        sock.settimeout(1)
        listening = sock.connect_ex(("127.0.0.1", 8785)) == 0
    print("Local service:", "listening" if listening else "not listening")
    if not listening or len(token) < 32:
        print("Production integration: PENDING")
        return 2
    def get(path):
        req = urllib.request.Request("http://127.0.0.1:8785" + path, headers={
            "Authorization": "Bearer " + token, "Origin": "tauri://localhost"
        })
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            print("Read-only request failed: HTTP", exc.code)
        except (OSError, ValueError):
            print("Read-only request failed")
        return None
    versions = get("/api/v1/versions?limit=100")
    if not versions:
        return 2
    rows = versions.get("versions", [])
    print("Version count:", len(rows))
    if not rows:
        print("Production integration: PENDING, no versions")
        return 2
    if any(v.get("synthetic") is not False for v in rows):
        print("Synthetic or unclassified versions present; production provenance requires independent verification")
        return 2
    if not args.on:
        print("Provide --on and --search for a read-only master query")
        return 2
    query = urllib.parse.urlencode({"on": args.on, "search": args.search})
    master = get("/api/v1/master?" + query)
    if master is None:
        return 2
    print("Master returned count:", len(master.get("rows", [])))
    print("Read-only probe completed; data licensing and browser acceptance require separate verification")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
