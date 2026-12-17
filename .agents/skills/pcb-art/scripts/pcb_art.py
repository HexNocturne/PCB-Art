"""Prepare an offline proof, then explicitly build in a fresh headless session."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from audit import verify
from geometry import SIDES, prepare_mask, require
from native import export

HERE = Path(__file__).resolve().parent


def raster(mode, dst, src=""):
    subprocess.run(
        ["node", str(HERE / "print.cjs"), mode, str(dst), str(src)], check=True
    )


def fingerprint(dst):
    files = [
        dst / "board.json",
        *(dst / "Print").glob("*.png"),
        *(dst / "Artwork").glob("*.png"),
    ]
    for name in SIDES:
        files.append(dst / (name + ".json"))
        files.append(dst / "Preview" / (name + "-Plan.png"))
    return {
        str(p.relative_to(dst)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files
    }


def prepare(src, dst, cfg):
    require(
        re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,62}", dst.name),
        "Use a new ASCII project name",
    )
    require(
        0
        < cfg["copper"]
        < cfg["edge"]
        < cfg["radius"]
        < min(cfg["width"], cfg["height"]) / 2,
        "Invalid inset or radius",
    )
    require(
        0 <= cfg["gap"] < 1 and cfg["tiles"] >= 1 and 1 <= cfg["scale"] <= 6,
        "Invalid print settings",
    )
    dst.mkdir(parents=True, exist_ok=False)
    for sub in ["Artwork", "Preview", "Print"]:
        (dst / sub).mkdir()
    (dst / "board.json").write_text(json.dumps(cfg, allow_nan=False))
    raster("inputs", dst, src)
    cfg = json.loads((dst / "board.json").read_text())
    summary = {side: prepare_mask(src, dst, side, cfg) for side in SIDES}
    raster("plan", dst)
    print(json.dumps(summary, indent=2))
    (dst / "plan.json").write_text(
        json.dumps(dict(summary=summary, files=fingerprint(dst)), indent=2)
    )


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("prepare", help="New, offline colour separations")
    plan.add_argument("source", type=Path)
    for key, value in dict(
        width=85.60,
        height=53.98,
        radius=4.0,
        copper=0.31,
        edge=0.48,
        gap=0.009,
        tiles=5,
        scale=3,
    ).items():
        plan.add_argument(
            "--" + key, type=type(value), default=value, help="default %(default)s"
        )
    run = commands.add_parser(
        "export", help="Write a fresh EPRJ3 project with LCEDA-Pro"
    )
    run.add_argument(
        "--cli",
        default=os.getenv("LCEDA_CLI")
        or shutil.which("lceda-pro")
        or shutil.which("easyeda-pro"),
    )
    check = commands.add_parser(
        "verify", help="Audit existing project against its plan"
    )
    for cmd in [plan, run, check]:
        cmd.add_argument("folder", type=Path)
    args = vars(parser.parse_args())
    dst = args.pop("folder").resolve()
    mode = args.pop("command")
    if mode == "prepare":
        src = args.pop("source").resolve()
        return prepare(src, dst, dict(args, pixels={}))
    if mode == "verify" and (dst / "plan.json").is_file():
        (dst / "audit.json").unlink(missing_ok=True)
    require(
        fingerprint(dst) == json.loads((dst / "plan.json").read_text())["files"],
        "Plan changed, rebuild in a new directory",
    )
    cfg = json.loads((dst / "board.json").read_text())
    if mode == "export":
        require(args["cli"], "Set LCEDA_CLI or use --cli")
        require(
            not any(
                (dst / x).exists()
                for x in [
                    "pcb",
                    dst.name + ".eprj3",
                    dst.name + ".epro2",
                    dst.name + "-Gerber.zip",
                    ".invoke.js",
                ]
            ),
            "Choose a fresh project",
        )
        export(dst, cfg, args["cli"])
    summary = verify(dst, cfg)
    raster("verify", dst)
    (dst / "audit.json").write_text(
        json.dumps(dict(masks=summary, rgb_mismatches=0, overlap_samples=0), indent=2)
    )
    print("PASS", dst)


if __name__ == "__main__":
    main()
