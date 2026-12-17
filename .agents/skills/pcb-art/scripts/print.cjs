// Deterministic colour separation. Never quantize the approved print or guess which yellows are metal.
const sharp = require("sharp"),
  fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const [mode, folder, source] = process.argv.slice(2),
  file = (...names) => path.join(folder, ...names);
const cfg = JSON.parse(fs.readFileSync(file("board.json")));
const { width: W, height: H, radius: R, scale: k, tiles } = cfg;
const save = () =>
  fs.writeFileSync(file("board.json"), JSON.stringify(cfg, null, 2));

async function read(name) {
  const image = sharp(name);
  const info = await image.metadata();
  assert(
    info.format === "png" &&
      info.depth === "uchar" &&
      !info.hasAlpha &&
      !info.hasProfile &&
      ["srgb", "b-w"].includes(info.space),
    "Use opaque, unprofiled 8-bit RGB or grayscale PNG: " + name,
  );
  return image
    .toColourspace("srgb")
    .raw()
    .toBuffer({ resolveWithObject: true });
}
async function inputs(side) {
  const src = path.join(source, side + ".png");
  const {
    info: { width: w, height: h },
  } = await read(src);
  assert(
    Math.abs((w * H) / h / W - 1) < 0.005,
    side + " aspect ratio differs by >=0.5%",
  );
  assert(
    w * k * h * k <= 40000000 &&
      w * k <= 16000 &&
      h * k <= 16000 &&
      tiles <= h * k,
    "Reduce scale or tile count",
  );
  cfg.pixels[side] = [w, h];
  fs.copyFileSync(src, file("Artwork", side + ".png"));
  const mask = path.join(source, side + "-ENIG.png");
  assert(
    fs.existsSync(mask) !== fs.existsSync(path.join(source, side + ".json")),
    "Give exactly one plate per side",
  );
  if (fs.existsSync(mask)) {
    const { data, info } = await read(mask);
    assert(info.width === w && info.height === h, "Unregistered mask");
    const gray = Buffer.alloc(w * h);
    for (let i = 0; i < w * h; i++) {
      assert(
        data[i * 3] === data[i * 3 + 1] && data[i * 3] === data[i * 3 + 2],
        "Mask must be monochrome",
      );
      gray[i] = data[3 * i];
    }
    fs.writeFileSync(file(side + ".gray"), gray);
  }
}
async function proof(side) {
  const back = side === "Back",
    verify = mode === "verify",
    name = back ? "Back-Board" : "Front";
  const [cols, rows] = cfg.pixels[side],
    w = k * cols,
    h = k * rows;
  const { data, info } = await read(file("Artwork", side + ".png"));
  assert(info.width === cols && info.height === rows);
  const paths = JSON.parse(
    fs.readFileSync(file(side + (verify ? ".cam" : "") + ".json")),
  );
  const d = paths
    .flat()
    .map((r) => "M" + r.map((p) => p.join(",")).join("L") + "Z")
    .join("");
  const svg = (body) =>
    Buffer.from(
      '<svg xmlns="http://www.w3.org/2000/svg" width="' +
        w +
        '" height="' +
        h +
        '" viewBox="0 0 ' +
        W +
        " " +
        H +
        '" preserveAspectRatio="none">' +
        body +
        "</svg>",
    );
  const shape = (c, gap) =>
    '<path fill-rule="evenodd" fill="' +
    c +
    '" stroke="' +
    c +
    '" stroke-width="' +
    gap * 2 +
    '" stroke-linejoin="round" d="' +
    d +
    '"/>';
  const alpha = await sharp(svg(shape("white", verify ? 0 : cfg.gap)))
    .extractChannel("alpha")
    .raw()
    .toBuffer();
  const rgba = Buffer.alloc(w * h * 4);
  let overlaps = 0,
    visible = 0;
  for (let i = 0; i < tiles; i++) {
    const start = Math.floor((h * i) / tiles),
      end = Math.floor((h * (i + 1)) / tiles);
    const part = file("Print", name + i + ".png");
    const block = rgba.subarray(start * w * 4, end * w * 4);
    if (verify) {
      const image = await sharp(part)
        .flop(back)
        .ensureAlpha()
        .raw()
        .toBuffer({ resolveWithObject: true });
      assert(
        image.info.width === w && image.info.height === end - start,
        "Incorrect tile size",
      );
      image.data.copy(block);
    }
    for (let y = start; y < end; y++)
      for (let x = 0; x < w; x++) {
        const j = y * w + x,
          src = (Math.floor(y / k) * cols + Math.floor(x / k)) * 3;
        for (let ch = 0; ch < 3; ch++) {
          if (verify)
            assert(rgba[j * 4 + ch] === data[src + ch], side + " RGB mismatch");
          else rgba[j * 4 + ch] = data[src + ch];
        }
        if (!verify) rgba[j * 4 + 3] = alpha[j] >= 112 ? 0 : 255;
        if (rgba[j * 4 + 3] === 255) {
          visible++;
          if (alpha[j] >= 128) overlaps++;
        }
      }
    if (!verify) {
      const bytes = await sharp(block, {
        raw: { width: w, height: end - start, channels: 4 },
      })
        .flop(back)
        .png({ adaptiveFiltering: true, compressionLevel: 9 })
        .toBuffer();
      assert(bytes.length < 1999000, "Increase --tiles for large images");
      fs.writeFileSync(part, bytes);
    }
  }
  assert(
    visible > 0 && visible < w * h && overlaps === 0,
    side + " knockout error: " + overlaps,
  );
  const edge =
    '<rect width="' + W + '" height="' + H + '" rx="' + R + '" fill="white"/>';
  const out = file("Preview", side + (verify ? "-CAM" : "-Plan"));
  await sharp(svg(shape("#121a35", 0)))
    .flatten({ background: "white" })
    .png()
    .toFile(out + "-ENIG.png");
  await sharp(rgba, { raw: { width: w, height: h, channels: 4 } })
    .flatten({ background: "white" })
    .composite([
      { input: svg(shape("#dfa941", 0)) },
      { input: svg(edge), blend: "dest-in" },
    ])
    .png()
    .toFile(out + ".png");
  console.log(side, mode, { visible, overlaps });
}
async function main() {
  for (const side of ["Front", "Back"])
    await (mode === "inputs" ? inputs(side) : proof(side));
  if (mode === "inputs") save();
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
