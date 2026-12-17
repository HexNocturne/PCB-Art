"""Checks specific to the two-solid-copper LCEDA-Pro export profile."""

import base64
import json
import re
from zipfile import ZipFile

from geometry import (
    SIDES,
    board,
    decode,
    encode,
    gerber,
    polygons,
    require,
    verify_frame,
)


def records(data):
    result = {}
    for line in data.decode("utf-8-sig").splitlines():
        if not line.startswith("{"):
            continue
        h, b = line.removesuffix("|").split("||", 1)
        header = json.loads(h)
        key = header["type"], header.get("id")
        if b:
            result[key] = json.loads(b)
        else:
            result.pop(key, None)
    return result


def only(archive, ext):
    matches = [n for n in archive.namelist() if n.lower().endswith("." + ext.lower())]
    require(len(matches) == 1, "Expected one " + ext)
    data = archive.read(matches[0])
    require(data, "Empty " + ext)
    return data


def layers(folder, cfg):
    name = folder.name
    pr = json.loads((folder / (name + ".eprj3")).read_text())
    pcb = pr["default_sheet"]
    local = records((folder / "pcb" / (name + ".epcb2")).read_bytes())
    require(local["DOCHEAD", None]["uuid"] == pcb, "PCB ID")
    board_id = pr["profile"]["pcbs"][pcb]["board"]
    require(
        board_id in pr["profile"]["boards"]
        and local["META", "META"]["board"] == board_id,
        "Board ID",
    )
    with ZipFile(folder / (name + ".epro2")) as z:
        archive = records(only(z, "epru"))

    def drawable(rows):
        return {
            k: v
            for k, v in rows.items()
            if k[0] in {"FILL", "OBJ", "BLOB", "POLY", "SILK_OPTS"}
        }

    require(drawable(local) == drawable(archive), "Project/archive mismatch")
    counts = {}
    files = set()
    for (kind, key), obj in local.items():
        require(
            kind not in {"VIA", "PAD", "COMPONENT", "LINE", "HOLE"},
            "Unexpected electrical primitive",
        )
        if kind in {"POLY", "OBJ", "FILL"}:
            layer = obj["layerId"]
            counts[kind, layer] = counts.get((kind, layer), 0) + 1
        if kind != "OBJ":
            continue
        back = layer == 4
        prefix = "Back-Board" if back else "Front"
        filename = obj["fileName"]
        match = re.fullmatch(prefix + r"([0-9]+)\.png", filename)
        require(
            match and obj["mirror"] == back and obj["angle"] == 0, "Image orientation"
        )
        i = int(match[1])
        n = cfg["tiles"]
        require(i < n and filename not in files, "Duplicate or unexpected image")
        files.add(filename)
        h = cfg["pixels"][SIDES[int(back)]][1] * cfg["scale"]
        start, end = h * i // n, h * (i + 1) // n
        for field, target in dict(
            startX=0,
            startY=cfg["height"] * (1 - start / h),
            width=cfg["width"],
            height=cfg["height"] * (end - start) / h,
        ).items():
            require(abs(obj[field] * 0.0254 - target) < 0.00001, filename + " " + field)
        blob = local["BLOB", obj["path"].removeprefix("blob:")]
        content = base64.b64decode(blob["content"].split(",")[1], validate=True)
        require(
            blob["filename"] == filename
            and content == (folder / "Print" / filename).read_bytes(),
            "Embedded PNG",
        )
    expected = {
        ("POLY", 11): 1,
        ("FILL", 1): 1,
        ("FILL", 2): 1,
        ("OBJ", 3): cfg["tiles"],
        ("OBJ", 4): cfg["tiles"],
    }
    for i, side in enumerate(SIDES):
        expected["FILL", 5 + i] = len(
            json.loads((folder / (side + ".json")).read_text())
        )
    require(counts == expected, "Primitive count " + str(counts))


def verify(folder, cfg):
    report = json.loads((folder / "native.json").read_text())
    require(
        report["saved"]
        and report["rats"] == 0
        and report["drc"] == []
        and not report["format"]["error"],
        "DRC or save error",
    )
    layers(folder, cfg)
    summary = {}
    with ZipFile(folder / (folder.name + "-Gerber.zip")) as z:
        require(z.testzip() is None, "Corrupt archive")
        for ext in ("FCTS", "FCBS", "FCBO"):
            only(z, ext)

        def read(ext):
            lines = only(z, ext).decode().splitlines()
            require("%FSLAX45Y45*%" in lines and "%MOMM*%" in lines, "Format " + ext)
            return lines

        outline = read("GKO")
        verify_frame(outline, cfg, 0)

        def moves(lines):
            return [l for l in lines if re.match("G0[123]X", l)]

        require(moves(outline) == moves(read("FCBM"))[:9], "Print board outline")
        for ext in ("GTL", "GBL"):
            copper = read(ext)
            require(
                copper.count("G36*") == copper.count("G37*") == 1
                and not any(l.startswith("%LPC") for l in copper),
                "Expected solid copper",
            )
            verify_frame(copper, cfg, cfg["copper"])
        for i, side in enumerate(SIDES):
            actual, count = gerber(read(("GTS", "GBS")[i]), cfg, bool(i))
            ref = decode(json.loads((folder / (side + ".json")).read_text()))
            diff = ref.symmetric_difference(actual)
            require(
                actual.is_valid
                and actual.area > 0
                and board(cfg, cfg["copper"]).covers(actual),
                "Opening outside copper",
            )
            require(
                diff.area < 0.001 * ref.area
                and diff.area < 0.0002 * ref.length
                and ref.buffer(0.001).covers(actual)
                and actual.buffer(0.001).covers(ref),
                side + " registration",
            )
            summary[side] = dict(
                regions=count,
                area_mm2=actual.area,
                error_mm2=diff.area,
                margin_mm=actual.distance(board(cfg, cfg["copper"]).boundary),
            )
            (folder / (side + ".cam.json")).write_text(
                json.dumps(encode(polygons(actual)))
            )
    print(json.dumps(summary, indent=2))
    return summary
