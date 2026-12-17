"""Offline tests. These never call EDA or access private artwork."""

import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import numpy as np
import shapely as g

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/pcb-art/scripts"
sys.path.insert(0, str(SCRIPTS))
from geometry import contours, decode, encode, gerber, split
from native import seed
from pcb_art import prepare, raster

BOARD = dict(
    width=85.6,
    height=53.98,
    radius=4,
    copper=0.31,
    edge=0.48,
    gap=0.009,
    scale=2,
    tiles=3,
    pixels={},
)


class TestArt(unittest.TestCase):
    def test_agent(self):
        with (ROOT / ".codex/agents/pcb-art.toml").open("rb") as f:
            agent = tomllib.load(f)
        self.assertTrue(
            {"description", "developer_instructions", "name"} <= agent.keys()
        )
        self.assertTrue((SCRIPTS.parents[1] / agent["name"] / "SKILL.md").is_file())

    def test_counter(self):
        m = np.full((100, 160), 255, dtype="u1")
        m[20:80, 20:140] = 0
        m[30:70, 30:130] = 255
        shape = contours(m, BOARD)
        self.assertEqual(len(shape.interiors), 1)
        self.assertFalse(shape.contains(g.Point(42, 27)))

    def test_split(self):
        shape = g.box(0, 0, 25, 25).difference(
            g.union_all(
                [
                    g.box(x, y, x + 1, y + 1)
                    for x in range(2, 23, 3)
                    for y in range(2, 23, 3)
                ]
            )
        )
        pieces = encode(split(shape))
        self.assertGreater(len(pieces), 1)
        self.assertTrue(shape.equals(decode(pieces)))

    def test_mirror(self):
        example = [
            "G36*",
            "G01X100000Y200000D02*",
            "G01X300000Y200000D01*",
            "G01X200000Y300000D01*",
            "G01X100000Y200000D01*",
            "G37*",
            "M02*",
        ]
        for side, x in [(False, 2), (True, 83.6)]:
            shape, count = gerber(example, BOARD, side)
            self.assertEqual(count, 1)
            self.assertAlmostEqual(shape.centroid.x, x)
            self.assertAlmostEqual(shape.bounds[3], 51.98)
        for invalid in [["%LPC*%"] + example, example[:-1], ["G36*"] + example]:
            with self.assertRaises(ValueError):
                gerber(invalid, BOARD, False)

    def test_seed_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            ids = set()
            for name in ("alpha", "beta"):
                dst = Path(tmp) / name
                dst.mkdir()
                manifest, pcb = seed(dst, BOARD)
                obj = json.loads(manifest.read_text())
                self.assertIn(
                    obj["profile"]["pcbs"][pcb]["board"], obj["profile"]["boards"]
                )
                ids.add(pcb)
            self.assertEqual(len(ids), 2)

    def test_offline_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input"
            dst = Path(tmp) / "Test"
            subprocess.run(["node", SCRIPTS / "demo.cjs", src], check=True)
            prepare(src, dst, BOARD.copy())
            cfg = json.loads((dst / "board.json").read_text())
            for side in ("Front", "Back"):
                (dst / (side + ".cam.json")).write_bytes(
                    (dst / (side + ".json")).read_bytes()
                )
            raster("verify", dst)
            # A valid-looking, but flipped back image must not pass the pixel check.
            p = dst / "Print/Back-Board0.png"
            subprocess.run(
                [
                    "node",
                    "-e",
                    "const fs=require('fs'),p=process.argv[1];require('sharp')(p).flop().png().toBuffer().then(b=>fs.writeFileSync(p,b))",
                    p,
                ],
                check=True,
                cwd=SCRIPTS,
            )
            run = subprocess.run(
                ["node", SCRIPTS / "print.cjs", "verify", dst],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("RGB mismatch", run.stderr)
            result = subprocess.run(
                [
                    sys.executable,
                    SCRIPTS / "pcb_art.py",
                    "export",
                    dst,
                    "--cli",
                    "invalid",
                ],
                capture_output=True,
                text=True,
            )
            self.assertIn("Plan changed", result.stderr)
            self.assertFalse((dst / "pcb").exists())
            self.assertEqual(cfg["tiles"], 3)
            with self.assertRaises(FileExistsError):
                prepare(src, dst, BOARD.copy())
