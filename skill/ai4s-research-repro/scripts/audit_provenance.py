"""Register SHA-256, byte size and row counts for every data file in a directory."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import pandas as pd


def sha256(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def row_count(path: Path) -> int | None:
    if path.suffix.lower() in {".csv", ".tsv"}:
        try:
            return len(pd.read_csv(path, sep=None, engine="python"))
        except Exception:
            return None
    return None


def audit(root: Path, out: Path) -> pd.DataFrame:
    rows = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rows.append({"path": str(p.relative_to(root)).replace("\\", "/"),
                     "bytes": p.stat().st_size,
                     "rows": row_count(p),
                     "sha256": sha256(p)})
    df = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    table = audit(args.root, args.out)
    print(f"registered {len(table)} files -> {args.out}")
