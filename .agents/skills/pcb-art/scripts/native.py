"""Fresh LCEDA-Pro folder project, isolated CLI sessions and checked exports."""

import json
import secrets
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from geometry import SIDES, outline, require

HERE = Path(__file__).resolve().parent


def uid():
    return secrets.token_hex(8)


def dump(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def seed(folder, cfg):
    name = folder.name
    board, pcb = uid(), uid()
    stamp = int(time.time() * 1000)
    clock = dict(version=str(stamp), updateTime=stamp)
    meta = dict(uuid=pcb, title=name, board=board, parent_uuid="", source="", **clock)
    profile = dict(
        boards={board: dict(uuid=board, title=name, zIndex=1)},
        schematics={},
        sheets={},
        pcbs={pcb: meta},
        panels={},
        blockSymbols={},
        owner={},
        simSchematics={},
        simulations={},
    )
    manifest = dict(
        name=name,
        uuid=uid(),
        format="folder",
        boards=[],
        config=dict(defaultSheet=pcb, settings={}),
        default_sheet=pcb,
        profile=profile,
    )
    lines = []

    def add(kind, props, **extra):
        lines.append(
            dump(dict(type=kind, ticket=len(lines) + 1, **extra))
            + "||"
            + dump(props)
            + "|"
        )

    add(
        "DOCHEAD",
        dict(
            docType="PCB",
            client=uid(),
            uuid=pcb,
            editVersion="4.1.128",
            user={},
            **clock,
        ),
    )
    add(
        "META", dict(title=name, board=board, source="", parent="", zIndex=1), id="META"
    )
    for header, body in json.loads((HERE.parent / "assets/display.json").read_text()):
        add(header["type"], body, id=header["id"])

    def contour(offset):
        path = []
        for pt in outline(cfg, offset):
            if path:
                path += ["ARC", -90] if len(pt) == 4 else ["L"]
            path.extend(round(x / 0.0254, 4) for x in pt[:2])
        return path

    base = dict(
        partitionId="", groupId=0, netName="", locked=True, zIndex=-1, specialColor=None
    )
    add(
        "POLY",
        dict(**base, layerId=11, width=3.937, path=contour(0), polyType="NORMAL"),
        id=uid(),
    )
    for layer in (1, 2):
        add(
            "FILL",
            dict(
                **base,
                layerId=layer,
                width=0.2,
                fillStyle="SOLID",
                path=[contour(cfg["copper"])],
                isBridgingCopper=False,
                networkList=[],
                preNet="",
                refs=[None],
            ),
            id=uid(),
        )
    (folder / "pcb").mkdir()
    (folder / "pcb" / (name + ".epcb2")).write_text("\n".join(lines) + "\n")
    target = folder / (name + ".eprj3")
    target.write_text(dump(manifest))
    return target, pcb


def export(folder, cfg, exe):
    target, pcb = seed(folder, cfg)

    def cli(*args):
        result = subprocess.run(
            [exe, *args], capture_output=True, text=True, timeout=180
        )
        if result.returncode:
            raise RuntimeError((result.stdout + result.stderr)[-1200:])
        obj = json.loads(result.stdout)
        require(obj["ok"], str(obj.get("error")))
        return obj["value"]

    @contextmanager
    def session():
        info = cli("open", "--headless", "--path", str(target))
        require(
            info.get("headless") is True and Path(info["path"]).resolve() == target,
            "Unexpected session",
        )
        session_id = info["sessionId"]

        def invoke(code):
            script = folder / ".invoke.js"
            preamble = (
                "const pcb="
                + dump(pcb)
                + ",cfg="
                + dump(cfg)
                + ",root="
                + dump(folder.as_posix() + "/")
                + ";\n"
            )
            preamble += """
const doc = eda.dmt_EditorControl;
let tab;
for (let retry=0; retry<24 && !tab; retry++) {
    tab = await doc.openDocument(pcb);
    if (!tab) await new Promise(resolve => setTimeout(resolve, 250));
}
if (!tab) throw Error("PCB open timeout");
await doc.waitForDocumentReady(tab);
"""
            script.write_text(preamble + code)
            try:
                return cli(
                    "invoke", "--session", session_id, "--code-file", str(script)
                )
            finally:
                script.unlink(missing_ok=True)

        try:
            time.sleep(1)
            yield invoke
        finally:
            cli("session", "close", "--destroy", "--session", session_id)

    with session() as invoke:
        for side, name in enumerate(SIDES):
            # Transfer paths as data files, not source code (CLI code-file limit).
            code = "const side=" + str(side) + ",file=" + dump(name + ".json") + ";\n"
            done = invoke(code + (HERE / "windows.js").read_text())
            require(
                done == len(json.loads((folder / (name + ".json")).read_text())),
                name + " count",
            )
        require(
            invoke((HERE / "colour.js").read_text()) == cfg["tiles"] * 2,
            "Incomplete silk",
        )
    validation = cli(
        "format",
        "validate",
        "--file",
        str(folder / "pcb" / (folder.name + ".epcb2")),
        "--max-problems",
        "10",
    )
    require(
        validation["ok"] and not validation["summary"]["error"], "Format check failed"
    )
    with session() as invoke:
        report = invoke((HERE / "release.js").read_text())
    report["format"] = validation["summary"]
    (folder / "native.json").write_text(json.dumps(report, indent=2))
    require(
        not report["drc"] and report["rats"] == 0 and report["saved"], "See native.json"
    )
