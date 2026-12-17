const mm = (x) => x / 0.0254;
if ((await eda.pcb_PrimitiveObject.getAll()).length)
  throw Error("Already populated");
for (const side of [0, 1]) {
  const h = cfg.pixels[side ? "Back" : "Front"][1] * cfg.scale;
  for (let i = 0; i < cfg.tiles; i++) {
    const name = (side ? "Back-Board" : "Front") + i + ".png";
    const file = await eda.sys_FileSystem.readFileFromFileSystem(
      root + "Print/" + name,
    );
    const reader = new FileReader();
    const uri = await new Promise((ok, fail) => {
      reader.onload = () => ok(reader.result);
      reader.onerror = fail;
      reader.readAsDataURL(file);
    });
    if (!uri.includes("base64,")) throw Error(name);
    const start = Math.floor((h * i) / cfg.tiles),
      end = Math.floor((h * (i + 1)) / cfg.tiles);
    const png = "data:image/png;base64," + uri.split(",")[1];
    const obj = await eda.pcb_PrimitiveObject.create(
      3 + side,
      0,
      mm(cfg.height * (1 - start / h)),
      png,
      mm(cfg.width),
      mm((cfg.height * (end - start)) / h),
      0,
      !!side,
      name,
      true,
    );
    if (!obj) throw Error(name);
  }
}
if (!(await eda.pcb_Document.save())) throw Error("Save failed");
return (await eda.pcb_PrimitiveObject.getAll()).length;
