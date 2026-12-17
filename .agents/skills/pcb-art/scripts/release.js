const drc = await eda.pcb_Drc.check(true, false, true);
const rats = (await eda.pcb_Document.getRatlines()).total;
if (!Array.isArray(drc) || drc.length || rats !== 0)
  return { drc, rats, saved: false };
const name = root.split("/").at(-2);
const archive = await eda.sys_FileManager.getProjectFile(
  name,
  undefined,
  "epro2",
);
const gerber = await eda.pcb_ManufactureData.getGerberFile(name, true, "mm", {
  integerNumber: 4,
  decimalNumber: 5,
});
const save = (suffix, data) =>
  eda.sys_FileSystem.saveFileToFileSystem(root + name + suffix, data);
return {
  drc,
  rats,
  saved: (await save(".epro2", archive)) && (await save("-Gerber.zip", gerber)),
};
