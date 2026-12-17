const data = await eda.sys_FileSystem.readFileFromFileSystem(root + file);
const parts = JSON.parse(await data.text());
const mm = (x) => x / 0.0254;
const layer = 5 + side;
const count = async () =>
  (await eda.pcb_PrimitiveFill.getAll()).filter(
    (o) => o.getState_Layer() === layer,
  ).length;
if (await count()) throw Error("New project expected");
for (const rings of parts) {
  const paths = rings.map((ring) => {
    const pts = ring.map(([x, y]) => [
      mm(side ? cfg.width - x : x),
      mm(cfg.height - y),
    ]);
    return [...pts[0], "L", ...pts.slice(1).flat()];
  });
  const geo = eda.pcb_MathPolygon;
  const poly =
    paths.length === 1
      ? geo.createPolygon(paths[0])
      : geo.createComplexPolygon(paths);
  if (!(await eda.pcb_PrimitiveFill.create(layer, poly, "", 0, 0.2, true)))
    throw Error("Mask fill failed");
}
if (!(await eda.pcb_Document.save())) throw Error("Save failed");
return await count();
