// Candidate separations only. Keep a human-editable SVG before creating a production plate.
const fs = require("node:fs"),
  sharp = require("sharp"),
  assert = require("node:assert/strict");
function skeleton(a, w, h) {
  const W = w + 2,
    n = W * (h + 2),
    m = Buffer.alloc(n);
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) m[x + 1 + (y + 1) * W] = a[x + y * w] ? 1 : 0;
  const ns = [-W, -W + 1, 1, W + 1, W, W - 1, -1, -1 - W];
  for (let iter = 0; iter < 50; iter++) {
    let changed = 0;
    for (let dir = 0; dir < 2; dir++) {
      let del = [];
      for (let i = W; i < n - W; i++)
        if (m[i]) {
          let b = 0,
            c = 0;
          for (let j = 0; j < 8; j++)
            if (m[i + ns[j]]) {
              b++;
              if (!m[i + ns[(j + 1) % 8]]) c++;
            }
          if (c !== 1 || b < 2 || b > 6) continue;
          let p = m[i - W],
            q = m[i + 1],
            r = m[i + W],
            t = m[i - 1];
          if (dir ? p * q * t || p * r * t : p * q * r || q * r * t) continue;
          del.push(i);
        }
      for (let i of del) m[i] = 0;
      changed += del.length;
    }
    if (!changed) break;
  }
  let paths = [],
    seen = new Set(),
    key = (a, b) => (a < b ? a * n + b : b * n + a),
    xy = (k) => [(k % W) - 0.5, Math.floor(k / W) - 0.5];
  function next(i) {
    return ns
      .filter(
        (v, j) =>
          m[i + v] &&
          (!(j % 2) || (!m[i + ns[j - 1]] && !m[i + ns[(j + 1) % 8]])),
      )
      .map((v) => i + v);
  }
  for (let pass = 0; pass < 2; pass++)
    for (let i = W; i < n - W; i++)
      if (m[i]) {
        let adj = next(i);
        if (!pass && adj.length === 2) continue;

        for (let j of adj) {
          if (seen.has(key(i, j))) continue;
          let p = [xy(i)],
            k = i;
          while (!seen.has(key(k, j))) {
            seen.add(key(k, j));
            p.push(xy(j));
            let a = next(j);
            if (a.length !== 2) break;
            let t = a[0] === k ? a[1] : a[0];
            k = j;
            j = t;
          }
          paths.push(p);
        }
      }

  return paths;
}
function smooth(path) {
  if (path.length < 5) return path;
  return path.map(([x, y], i) => {
    if (i === 0 || i === path.length - 1) return [x, y];
    const prev = path[i - 1],
      next = path[i + 1];
    return [(2 * x + prev[0] + next[0]) / 4, (2 * y + prev[1] + next[1]) / 4];
  });
}
async function main() {
  const [input, prefix, mode, line = "2.2", ...roi] = process.argv.slice(2);
  assert(
    input && prefix && ["ink", "gold", "white", "black"].includes(mode),
    "node trace.cjs input.png path/prefix ink|gold|white|black [width_px] [x y w h]",
  );
  const {
    data,
    info: { width: w, height: h },
  } = await sharp(input)
    .removeAlpha()
    .toColourspace("srgb")
    .raw()
    .toBuffer({ resolveWithObject: true });
  const [x, y, width, height] = roi.length ? roi.map(Number) : [0, 0, w, h];
  assert(
    [x, y, width, height].every(Number.isInteger) &&
      width > 0 &&
      height > 0 &&
      x >= 0 &&
      y >= 0 &&
      x + width <= w &&
      y + height <= h &&
      Number(line) > 0 &&
      Number(line) <= 100,
  );
  const a = Buffer.alloc(w * h);
  const lum = (i) =>
    0.29 * data[3 * i] + 0.51 * data[3 * i + 1] + 0.2 * data[3 * i + 2];
  for (let v = y; v < y + height; v++)
    for (let u = x; u < x + width; u++) {
      const i = v * w + u,
        r = data[i * 3],
        g = data[i * 3 + 1],
        b = data[i * 3 + 2];
      if (mode === "gold")
        a[i] =
          r > 124 &&
          g > 84 &&
          r - b > 74 &&
          g - b - 0.21 * (r - g) > 32 &&
          r - g >= -23 &&
          r < g * 1.94;
      if (mode === "white") a[i] = Math.min(r, g, b) > 152;
      if (mode === "black") a[i] = lum(i) < 116;
      if (
        mode === "ink" &&
        v > 6 &&
        u > 6 &&
        v < h - 7 &&
        u < w - 7 &&
        lum(i) < 152
      ) {
        const contrast = Math.max(
          ...[
            2,
            2 * w,
            w + 1,
            w - 1,
            4,
            4 * w,
            3 * w + 3,
            3 * w - 3,
            7,
            7 * w,
            5 * w - 5,
            5 * w + 5,
          ].map((t) => Math.min(lum(i + t), lum(i - t)) - lum(i)),
        );
        a[i] = contrast > 31 || (lum(i) < 32 && contrast > 12);
      }
    }
  assert(a.includes(1), "No candidate marks in region");
  let svg;
  if (mode === "ink" || mode === "gold") {
    const strokes = skeleton(a, w, h)
      .filter((p) => p.length >= 4)
      .map((p) => smooth(smooth(p)));
    assert(strokes.length, "No strokes found");
    const d = strokes
      .map(
        (p) =>
          "M" + p.map(([x, y]) => x.toFixed(2) + "," + y.toFixed(2)).join("L"),
      )
      .join("");
    svg =
      '<svg xmlns="http://www.w3.org/2000/svg" width="' +
      w +
      '" height="' +
      h +
      '"><rect width="100%" height="100%" fill="white"/><path d="' +
      d +
      '" fill="none" stroke="black" stroke-linejoin="round" stroke-linecap="round" stroke-width="' +
      Number(line) +
      '"/></svg>';
    fs.writeFileSync(prefix + ".svg", svg, { flag: "wx" });
  }
  const result = svg
    ? sharp(Buffer.from(svg)).removeAlpha()
    : sharp(
        a.map((i) => (i ? 0 : 255)),
        { raw: { width: w, height: h, channels: 1 } },
      );
  fs.writeFileSync(prefix + ".png", await result.png().toBuffer(), {
    flag: "wx",
  });
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
