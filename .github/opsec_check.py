#!/usr/bin/env python3
"""Fail if tracked files would leak personal machine details.

Checks every file git tracks (or the paths given):
  - absolute user paths: /Users/<name>, /home/<name>, X:\\Users, X:/Users
  - any drive-letter path other than C:\\Program Files (cloud-drive mirrors, USB drives)
  - cloud-sync folders: "Other computers", OneDrive, Dropbox, Google Drive
  - generated Windows host names: DESKTOP-XXXXXXX, LAPTOP-XXXXXXX  (opsec: ignore)
  - e-mail addresses other than the public contact and GitHub noreply addresses
  - JPEG/PNG/WebP images that carry EXIF
  - PDFs with an Author field
Third-party CAD models (.step/.stp/.wrl) are skipped: paths inside them belong to their vendors.
A line containing "opsec: ignore" is skipped.
Usage: python3 .github/opsec_check.py [paths...]
Runs in CI (.github/workflows/opsec.yml) and before every push (.githooks/pre-push,
after `git config core.hooksPath .githooks`).
"""
import re, subprocess, sys, pathlib

ALLOWED_EMAILS = {
    "kchweymen@gmail.com",
    "92670627+weymenkoo@users.noreply.github.com",
    "noreply@github.com",
}
ALLOWED_EMAIL_DOMAINS = ("example.com", "example.org", "example.invalid")
SKIP_EXT = {".step", ".stp", ".wrl", ".STEP", ".STP"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
TEXT_RULES = [
    ("user path", re.compile(r"(?<!drive_c)/Users/(?!Shared/)[A-Za-z0-9._-]+|/home/(?!runner/)[a-z][A-Za-z0-9._-]*")),
    ("user path", re.compile(r"drive_c/users/(?!crossover/|Public/)[A-Za-z0-9._-]+", re.I)),
    ("user path", re.compile(r"\b[A-Za-z]:[\\/]+Users[\\/]+(?!Public\b)[A-Za-z0-9._ -]+", re.I)),
    ("drive path", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]+(?!Program Files|Windows\b|ProgramData|Users[\\/]+Public\b)[A-Za-z0-9 ._-]+[\\/]")),
    ("cloud folder", re.compile(r"(?:Other computers|OneDrive[^\\/\n]*|Dropbox|Google Drive|My Drive)[\\/]", re.I)),  # opsec: ignore
    ("host name", re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{5,}\b")),
]
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def tracked():
    out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


def image_has_exif(data, ext):
    if ext in (".jpg", ".jpeg"):
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
            if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
                return True
            if marker == 0xDA:
                break
            i += 2 + length
        return False
    if ext == ".png":
        return b"eXIf" in data
    if ext == ".webp":
        return b"EXIF" in data[:4096]
    return False


def main(paths):
    problems = []
    for p in paths:
        path = pathlib.Path(p)
        if not path.is_file() or path.suffix in SKIP_EXT:
            continue
        data = path.read_bytes()
        ext = path.suffix.lower()
        if ext in IMAGE_EXT:
            if image_has_exif(data, ext):
                problems.append(f"{p}: image carries EXIF")
            continue
        if ext == ".pdf":
            m = re.search(rb"/Author\s*\(([^)]*)\)", data)
            if m and m.group(1).strip():
                problems.append(f"{p}: PDF has an Author field")
            continue
        if b"\0" in data[:8000]:
            continue
        text = data.decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            if "opsec: ignore" in line:
                continue
            for name, rx in TEXT_RULES:
                m = rx.search(line)
                if m:
                    problems.append(f"{p}:{n}: {name}: {m.group(0)[:60]}")
            for m in EMAIL.finditer(line):
                e = m.group(0).lower()
                if e in ALLOWED_EMAILS or e.endswith(ALLOWED_EMAIL_DOMAINS):
                    continue
                problems.append(f"{p}:{n}: e-mail address: {m.group(0)}")
    for line in problems:
        print("✗", line)
    print(f"opsec: {'OK' if not problems else str(len(problems)) + ' problem(s)'} ({len(paths)} files)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or tracked()))
