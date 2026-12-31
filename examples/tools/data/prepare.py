"""Shared, explicit first-run model preparation. No fetching inside Tools."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def checked(folder, spec):
    files = spec["members"]
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"Invalid model folder: {folder}")
    seen = set()
    for path in folder.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        key = path.relative_to(folder).as_posix()
        if path.is_dir() and any(n.startswith(key+"/") for n in files):
            continue
        if (key not in files or not path.is_file() or path.stat().st_size != files[key]["size"]
                or sha256(path.read_bytes()).hexdigest() != files[key]["sha"]):
            raise ValueError(f"Unexpected or corrupt member: {path}")
        seen.add(key)
    if seen != files.keys():
        raise ValueError(f"Missing model members: {files.keys()-seen}")
    return folder/spec["entry"]


def model(name):
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--download", action="store_true", help="Use a verified cache only. No download endpoint in 0.7.0.")
    group.add_argument("--offline", action="store_true")
    group.add_argument("--model-dir", type=Path)
    parser.add_argument("--cache", type=Path, default=Path.home()/".cache/frameviz-models")
    args = parser.parse_args()
    spec = json.loads(Path(__file__).with_name("models.json").read_text())[name]
    dest = args.model_dir or args.cache/(name+"-"+spec["sha"])
    if not dest.exists() and not dest.is_symlink():
        why = "No download source configured." if args.download else f"No local model at {dest}."
        parser.error(f"{why} Run python3 data/import_model.py {name} REPO_ROOT "
                     "or pass --model-dir DIR for a prepared model. See examples/tools/README.md.")
    try:
        return checked(dest, spec)
    except (OSError, ValueError) as exc:
        parser.error(f"{exc}. Use --model-dir DIR or import into a fresh --cache DIR.")


def recording(path):
    """Read the two lessons' unquoted CSV without rewriting joint names."""
    import math
    import sys
    import re
    import numpy as np

    decimal = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
    names, rows = [], []
    with path.open(encoding="utf-8", newline="\n") as stream:
        for line, row in enumerate(stream, 1):
            fields = row.removesuffix("\r\n").removesuffix("\n").split(",")
            for col, field in enumerate(fields, 1):
                if "\r" in field:
                    raise ValueError(f"{path.name}: Bare CR at row {line}, column {col}")
                if not field.strip(" \t") or "#" in field:
                    raise ValueError(f"{path.name}: Empty field or comment at row {line}, column {col}")
            if line == 1:
                names = fields
                if names[0] != "time_s" or len(set(names)) != len(names):
                    raise ValueError(f"Invalid or duplicate column in {path.name}")
                continue
            if len(fields) != len(names):
                raise ValueError(f"{path.name}: Wrong CSV width at row {line}, column {min(len(fields),len(names))+1}")
            values = []
            for col, field in enumerate(fields, 1):
                token = field.strip(" \t")
                mantissa = token.lower().partition("e")[0]
                if (not decimal.fullmatch(token) or not math.isfinite(value := float(token))
                        or 0 < abs(value) < sys.float_info.min
                        or (value == 0 and any(c in "123456789" for c in mantissa))):
                    raise ValueError(f"{path.name}: Invalid CSV number at row {line}, column {col} (expected normal double or zero)")
                values.append(value)
            rows.append(tuple(values))
    if not rows or len(names) < 2:
        raise ValueError("Empty recording")
    return np.array(rows, dtype=[(name, float) for name in names])
