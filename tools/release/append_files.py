"""Appends every file under a directory to an existing pack zip, DEFLATE level 9.

Used by squash-release.yml for files kept out of PackSquash (the generated PlaneChase canvas
models and item definitions). Entry names are the paths relative to the directory, with forward
slashes, in sorted order with a fixed timestamp so the same input gives the same zip. Fails if an
entry already exists in the zip, so a set-aside file can never shadow one PackSquash wrote.

Usage: python3 append_files.py <pack.zip> <root dir>
"""

import sys
import zipfile
from pathlib import Path

FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def main(zip_path, root_dir):
    root = Path(root_dir)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        sys.exit(f"no files under {root}")
    with zipfile.ZipFile(zip_path, "a", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        existing = set(archive.namelist())
        for path in files:
            name = path.relative_to(root).as_posix()
            if name in existing:
                sys.exit(f"{name} is already in {zip_path}")
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes(), compresslevel=9)
    print(f"Added {len(files)} files to {zip_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
