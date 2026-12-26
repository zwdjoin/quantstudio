"""Read-only host preflight apart from a disposable private temporary ACL probe."""
import ctypes
import json
import os
import platform
import plistlib
import socket
import subprocess
import tempfile
from pathlib import Path


def command(args):
    try:
        return subprocess.run(args, capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def probe():
    result = dict(os=platform.system(), version=platform.mac_ver()[0],
                  architecture=platform.machine(), uid=os.getuid(), gid=os.getgid())
    result["unix_socket"] = False
    result["peer_identity"] = False
    if platform.system() == "Darwin":
        result["getpeereid"] = hasattr(ctypes.CDLL(None), "getpeereid")
        from pfrt.datasets.witness_service import peer_uid
        a, b = socket.socketpair()
        try:
            result["unix_socket"] = True
            result["peer_identity"] = peer_uid(a) == os.getuid()
        finally:
            a.close()
            b.close()
        info = command(["diskutil", "info", "-plist", "/"])
        if info and info.returncode == 0:
            data = plistlib.loads(info.stdout)
            result["filesystem"] = data.get("FilesystemType", "unknown")
        launch = command(["launchctl", "version"])
        result["launchd_available"] = bool(launch and launch.returncode == 0)
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "acl-probe"
            file.touch(mode=0o600)
            acl = command(["chmod", "+a", "everyone allow read", str(file)])
            result["temporary_acl_supported"] = bool(acl and acl.returncode == 0)
    openssl = command(["openssl", "version"])
    result["openssl"] = openssl.stdout.decode().strip() if openssl and not openssl.returncode else "unavailable"
    ts = command(["openssl", "ts", "-help"])
    help_text = (ts.stdout + ts.stderr) if ts else b""
    result["ts_crl_options"] = all(flag in help_text for flag in (b"-crl_check_all", b"-CAstore", b"-queryfile"))
    sudo = command(["sudo", "-n", "-l"]) if platform.system() == "Darwin" else None
    result["noninteractive_sudo"] = bool(sudo and sudo.returncode == 0)
    result["cross_uid_verified"] = False
    result["production_tsa_verified"] = False
    return result


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2, sort_keys=True))
