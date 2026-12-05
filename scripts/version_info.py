"""Generate a Windows version resource so the executables look like a real product.

Unsigned PyInstaller binaries are frequently flagged by heuristics; a complete
version resource (company, product, description, version) is one of the cheap
signals antivirus vendors use to avoid false positives.
"""

from __future__ import annotations

import sys
from pathlib import Path

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, 0),
    prodvers=({major}, {minor}, {patch}, 0),
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Hellsaiz'),
          StringStruct('FileDescription', 'Hellsaiz PC AI'),
          StringStruct('FileVersion', '{version}'),
          StringStruct('InternalName', '{name}'),
          StringStruct('LegalCopyright', 'Hellsaiz'),
          StringStruct('OriginalFilename', '{name}.exe'),
          StringStruct('ProductName', 'Hellsaiz PC AI'),
          StringStruct('ProductVersion', '{version}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main(argv: list[str]) -> int:
    version = argv[1] if len(argv) > 1 else "0.0.0"
    output = Path(argv[2]) if len(argv) > 2 else Path("build") / "version_info.txt"
    name = argv[3] if len(argv) > 3 else "HellsaizPC_AI"
    parts = [int(part) for part in version.split(".") if part.isdigit()][:3]
    while len(parts) < 3:
        parts.append(0)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        TEMPLATE.format(
            major=parts[0],
            minor=parts[1],
            patch=parts[2],
            version=version,
            name=name,
        ),
        encoding="utf-8",
    )
    print(f"version info written: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
