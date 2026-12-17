"""Millimetres, origin at the upper left of the face being viewed."""

import json
import re

import contourpy
import numpy as np
import shapely as g

SIDES = ("Front", "Back")


def require(test, message):
    if not test:
        raise ValueError(message)


def board(cfg, inset):
    w, h, r = cfg["width"], cfg["height"], cfg["radius"]
    return g.box(r, r, w - r, h - r).buffer(r - inset, quad_segs=96)


def contours(data, cfg):
    # Padded pixel centres give closed contours even for marks touching the trim.
    rows, cols = data.shape
    grid = contourpy.contour_generator(
        x=(np.arange(cols + 2) - 0.5) * cfg["width"] / cols,
        y=(np.arange(rows + 2) - 0.5) * cfg["height"] / rows,
        z=np.pad(255 - data, 1),
        fill_type="OuterOffset",
    )
    polygons = []
    for points, offsets in zip(*grid.filled(127.5, 256)):
        rings = [points[a:b] for a, b in zip(offsets, offsets[1:])]
        polygons.append(g.Polygon(rings[0], rings[1:]))
    return g.union_all(polygons).buffer(0).simplify(0.004)


def polygons(shape):
    if shape.is_empty:
        return
    if shape.geom_type == "Polygon":
        yield shape
    elif hasattr(shape, "geoms"):
        for piece in shape.geoms:
            yield from polygons(piece)


def split(shape):
    """Bound each native complex polygon, retaining interior rings."""
    for p in polygons(shape):
        if g.get_num_coordinates(p) <= 1450 and len(p.interiors) <= 25:
            yield p
            continue
        x, y, u, v = p.bounds
        if u - x > v - y:
            mid = round((x + u) / 2, 4)
            boxes = (g.box(x - 1, y - 1, mid, v + 1), g.box(mid, y - 1, u + 1, v + 1))
        else:
            mid = round((y + v) / 2, 4)
            boxes = (g.box(x - 1, y - 1, u + 1, mid), g.box(x - 1, mid, u + 1, v + 1))
        for box in boxes:
            yield from split(p.intersection(box))


def encode(items):
    return [
        [np.asarray(r.coords).round(5).tolist() for r in (p.exterior, *p.interiors)]
        for p in items
    ]


def decode(items):
    shapes = [g.Polygon(row[0], row[1:]) for row in items]
    require(all(p.is_valid for p in shapes), "Invalid polygon or hole")
    return g.union_all(shapes)


def prepare_mask(src, dst, side, cfg):
    raw = dst / (side + ".gray")
    if raw.exists():
        cols, rows = cfg["pixels"][side]
        mark = contours(np.fromfile(raw, dtype=np.uint8).reshape(rows, cols), cfg)
        raw.unlink()
    else:
        mark = decode(json.loads((src / (side + ".json")).read_text()))
    require(not mark.is_empty and mark.area > 0, "Empty ENIG " + side)
    clipped = mark.intersection(board(cfg, cfg["edge"]))
    require(clipped.area > 0, "All artwork falls outside the board")
    clean = g.set_precision(clipped, 0.0001)
    parts = encode(split(clean))
    actual = decode(parts)
    require(
        actual.symmetric_difference(clipped).area < 0.001 * clipped.area,
        "Geometry loss during splitting",
    )
    (dst / (side + ".json")).write_text(json.dumps(parts, separators=(",", ":")))
    return {
        "regions": len(parts),
        "area_mm2": actual.area,
        "trimmed_mm2": max(0.0, mark.area - clipped.area),
    }


def outline(cfg, inset):
    w, h, r = cfg["width"], cfg["height"], cfg["radius"]
    return [
        (r, h - inset),
        (w - r, h - inset),
        (w - inset, h - r, 0, inset - r),
        (w - inset, r),
        (w - r, inset, inset - r, 0),
        (r, inset),
        (inset, r, 0, r - inset),
        (inset, h - r),
        (r, h - inset, r - inset, 0),
    ]


def verify_frame(lines, cfg, inset):
    moves = [x for x in lines if re.match(r"G0[123]X", x)]
    expected = outline(cfg, inset)
    require(len(moves) == 9, "Unexpected board or copper contour")
    for i, (line, point) in enumerate(zip(moves, expected)):
        code = "G02" if len(point) == 4 else "G01"
        require(
            line.startswith(code + "X") and line.endswith("D02*" if i == 0 else "D01*"),
            line,
        )
        coords = [int(v) / 1e5 for v in re.findall(r"[XYIJ](-?\d+)", line)]
        require(
            len(coords) == len(point)
            and np.allclose(coords, point, atol=0.00003, rtol=0),
            line,
        )


def gerber(lines, cfg, back):
    # LCEDA-Pro 4.1.128 region-only, positive 4.5 mm profile. Reject other dialects.
    paths = []
    path = None
    for l in lines:
        if (
            not l
            or l.startswith(("G04 ", "%ADD"))
            or l in {"%FSLAX45Y45*%", "%MOMM*%", "G75*", "M02*", "G54D10*"}
        ):
            continue
        if l == "G36*":
            require(path is None, "Nested region")
            path = []
        elif l == "G37*":
            require(path and len(path) > 2, "Empty region")
            paths.append(g.Polygon(path).buffer(0))
            path = None
        else:
            m = re.fullmatch(r"G01X(-?\d+)Y(-?\d+)D0([12])\*", l)
            require(m and path is not None, "Unsupported Gerber command " + l)
            x, y, move = map(int, m.groups())
            require(move == (1 if path else 2), "Unexpected region move")
            path.append(
                (cfg["width"] - x / 1e5 if back else x / 1e5, cfg["height"] - y / 1e5)
            )
    require(path is None and paths and "M02*" in lines, "Incomplete mask")
    return g.union_all(paths, grid_size=0.00001), len(paths)
