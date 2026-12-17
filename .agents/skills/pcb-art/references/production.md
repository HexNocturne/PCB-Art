# 执行与验收

## 环境与输入

脚本路径相对于技能目录。Python 3.11、Node.js 24 和嘉立创 EDA 专业版 4.1.128 是本次验证组合。先在单独虚拟环境中运行 `python -m pip install -r requirements.txt` 和 `npm ci`。CLI 从 `--cli`、环境变量 `LCEDA_CLI` 或 PATH 中的 lceda-pro、easyeda-pro 选择。其他版本应先运行非对称样例验证导出格式。

```sh
node scripts/demo.cjs "$INPUT"
python scripts/pcb_art.py prepare "$INPUT" "$PROJECT" --width 85.60 --height 53.98 --radius 4 --copper 0.31 --edge 0.48 --gap 0.009 --scale 3 --tiles 5
python scripts/pcb_art.py export "$PROJECT" --cli "$LCEDA_CLI"
python scripts/pcb_art.py verify "$PROJECT"
```

第一条只用于生成测试素材。实际任务按[输入契约](artwork.md)使用自己的素材。项目目录必须是新路径，末段用英文字母或数字开头，仅含字母、数字、下划线、连字符，最多 63 个字符。

| 选项 | 用途 |
|---|---|
| width、height、radius | 单位 mm。底图铺满板框，四角裁圆。纵横比误差超过或等于 0.5% 时拒绝生成 |
| copper、edge | 铜面内收和开窗内收，均从板边计算。满足 0 < copper < edge < radius |
| gap | 彩印额外避让量，单位 mm，会有栅格取整。过大会露出白边 |
| scale | 将每个源像素复制为 k × k 采样格，保持 RGB，取值 1 至 6 |
| tiles | 每面水平分条数量，默认 5。条带大于工具设置的约 2 MB 阈值时增大数量 |

数值为本项目起点，不能视为工厂允收值。板厚、铜厚、阻焊颜色、双面彩印、沉金和加标要求在投产时另选。检查密集区的开窗宽度、阻焊桥、板边间隙和套准风险，必要时向工厂确认。

## 方向和图层

| 数据 | 正面 | 背面 |
|---|---|---|
| 铜面 FILL | 1 | 2 |
| 彩色 OBJ | 3，正图，mirror=false | 4，PNG 水平翻转，mirror=true |
| 开窗 FILL | 5，X=x | 6，X=板宽−x |
| Gerber | GTL、GTS、FCTS | GBL、GBS、FCBS |

板框在 11 层。两面使用 Y=板高−y，脚本把 mm 除以 0.0254 转成 mil。底图和黑白输入始终正读。每个条带按原图像素起止行计算高度，即使行数不能整除也不独立取整物理位置。

背面彩印与金线错位时，用不对称文字核对原图、翻转后的 Print、OBJ 的 mirror、GBS 的 X 反变换四处。先看单独开窗版，再看彩印透明区。若只见丝印，检查阻焊开窗和连续铜是否同时存在，再区分软件显示模式和生产数据。未获授权不切换用户的图形界面。

## 校验范围

1. prepare 写入独立目录，记录 SHA-256，检查透明区和裁切面积。检查 Preview 的 Plan 图后再导出。路径变化或修改文件后用新目录准备。
2. export 创建文件夹工程，按数据文件写入复杂多边形，使用独立无界面会话。保存后重开，检查格式、原生 DRC 与飞线，再输出 epro2 和 Gerber。命令超时或失败时保留目录检查，不向半成品重复追加。
3. verify 校验计划指纹、保存时的原生报告、跨文档 ID、工程与归档中的图元和嵌入图像、条带位置和方向。它不重新运行 DRC。只对本工具生成的受信项目运行。它会刷新 CAM 预览和报告，纯查看时先复制完整目录并保留目录名。
4. 解析本版正极性、公制 4.5 格式的 GTS/GBS，回读区域并与计划对比。检查板框、圆角、铜面和开窗包含关系，验证两面 RGB 及不透明像素对开窗的覆盖。FCTS、FCBS、FCBO 检查存在和非空，FCBM 对照板框。普通 Gerber 查看器可能不渲染专用彩印。
5. 成功标志为命令退出码 0、PASS 和新生成的 audit.json。遇到不支持的 Gerber 格式直接停止，先核实输出语义。合成范围为实际开窗与工程彩印。未解码的专有文件、原生 3D 和实物反光应单独标注。不要把 DRC 通过当作工艺保证。
