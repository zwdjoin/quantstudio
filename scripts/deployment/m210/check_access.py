"""Run as the target UID after approved deployment. Never opens key contents."""
import argparse
import json
import os

parser = argparse.ArgumentParser()
parser.add_argument("--uid", type=int, required=True)
parser.add_argument("--path", required=True)
parser.add_argument("--access", choices=["read", "write", "execute"], required=True)
parser.add_argument("--expect", choices=["allow", "deny"], required=True)
args = parser.parse_args()
if os.geteuid() != args.uid:
    raise SystemExit("UID_MISMATCH")
try:
    os.stat(args.path)
except PermissionError:
    print(json.dumps({"uid": os.geteuid(), "access": args.access, "allowed": False,
                      "pass": args.expect == "deny"}))
    raise SystemExit(0 if args.expect == "deny" else 1)
except FileNotFoundError:
    raise SystemExit("PATH_MISSING")
mode = {"read": os.R_OK, "write": os.W_OK, "execute": os.X_OK}[args.access]
allowed = os.access(args.path, mode, effective_ids=True)
passed = allowed == (args.expect == "allow")
print(json.dumps({"uid": os.geteuid(), "access": args.access, "allowed": allowed, "pass": passed}))
raise SystemExit(0 if passed else 1)
