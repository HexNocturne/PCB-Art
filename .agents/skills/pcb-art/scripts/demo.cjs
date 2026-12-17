// Asymmetry and a nested opening make mirroring and lost counters visible.
const sharp = require("sharp"),
  fs = require("node:fs"),
  path = require("node:path");
const dir = process.argv[2];
fs.mkdirSync(dir, { recursive: false });
async function demo() {
  for (const back of [false, true]) {
    const side = back ? "Back" : "Front",
      x = back ? 1220 : 365;
    const plate =
      '<circle cx="' +
      x +
      '" cy="447" r="181" stroke-width="10"/><path d="M' +
      x +
      ' 447l65 -72h92m-157 72l-61 90h-84" stroke-width="8"/><path d="M135 829H520L610 739H1375L1490 624" stroke-width="6"/><path d="M810 220v132m0 -132h96v64h-96' +
      (back ? "m0 0h106v68H810" : "") +
      '" stroke-width="12"/>';
    for (const mask of [false, true]) {
      const sky = mask ? "white" : back ? "#153249" : "#12284b";
      const scene = mask
        ? ""
        : '<path fill="#426981" d="M0 694L630 478L850 640L1350 421L1586 616V1000H0Z"/><path fill="#202f50" d="M0 758L802 583L1586 761V1000H0Z"/><circle cx="' +
          x +
          '" cy="447" r="150" fill="#e87357"/>';
      const svg =
        '<svg xmlns="http://www.w3.org/2000/svg" width="1586" height="1000"><rect width="100%" height="100%" fill="' +
        sky +
        '"/>' +
        scene +
        '<g fill="none" stroke="' +
        (mask ? "black" : "#141a33") +
        '">' +
        plate +
        "</g></svg>";
      await sharp(Buffer.from(svg))
        .removeAlpha()
        .png()
        .toFile(path.join(dir, side + (mask ? "-ENIG" : "") + ".png"));
    }
  }
}
demo().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
