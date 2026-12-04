"""Report suspected secret locations in Git-visible text without echoing values."""

import re
import subprocess
from pathlib import Path

PATTERNS = (
    re.compile(rb"AIza[0-9A-Za-z_-]{35}"),
    re.compile(rb"(?:AKIA|ASIA)[A-Z0-9]{16}"),
    re.compile(rb"(?:github_pat_|gh[pousr]_)[0-9A-Za-z_]{30,}"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
)


def main():
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root,
        stderr=subprocess.DEVNULL,
    ).decode("utf-8").split("\0")
    found = False
    for name in sorted(set(files) - {""}):
        path = root / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000:
            continue
        if (path.name == ".env" or path.name.startswith(".env.")) and not path.name.endswith(".example"):
            print(f"Sensitive environment file should be ignored: {name}")
            found = True
        data = path.read_bytes()
        if b"\0" in data[:4096]:
            continue
        for number, line in enumerate(data.splitlines(), 1):
            if any(pattern.search(line) for pattern in PATTERNS):
                print(f"Potential credential: {name}:{number}")
                found = True
    if not found:
        print("No candidate credentials found in Git-visible text.")
    return int(found)


if __name__ == "__main__":
    raise SystemExit(main())
