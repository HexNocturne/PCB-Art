# PCB Art

把双面插画分为无损彩印与露铜开窗，用嘉立创 EDA 专业版无界面 CLI 生成 PCB 工程。适用于无元件、无孔的两层圆角矩形艺术板。

![左为正面，右为背面。两面的圆环位置和字孔用于检查镜像与套准。](tests/example.png)

示例图由实际导出的 Gerber 开窗与工程彩印合成。两面各有一片连续铜，白色阻焊覆盖非金属区。生产时选择沉金，开窗内的铜才形成金属图案。

## 在 Codex 中使用

- [PCB Art Agent](.codex/agents/pcb-art.toml) 负责区分画稿确认、分层、建板和工程复核。
- [PCB Art Skill](.agents/skills/pcb-art/SKILL.md) 提供描线、分版、建板、校验脚本和操作说明。
- [AGENTS.md](AGENTS.md) 约定仓库维护和验证方式。

克隆仓库并在 Codex 中打开项目。Agent 和 Skill 分别采用 [Codex 项目级 Agent 配置](https://developers.openai.com/codex/subagents/) 和 [Skill 目录](https://developers.openai.com/codex/skills/)。可以直接发出以下任务。

> 使用 $pcb-art，把我确认的正反面画稿分成彩色丝印和沉金开窗。保留原画纹理，先给我看两面叠合图和纯开窗版，暂时不要建板。

> 请调用 pcb-art Agent，按已确认的分层图用嘉立创 CLI 生成工程，回读背面方向、字孔和开窗，给出实际检验结果。不要操作鼠标。

## 运行原创样例

离线操作需要 Python 3.11 和 Node.js 24。原生导出另需本机的嘉立创 EDA 专业版 CLI。下面使用 POSIX shell，已有本地仓库时从仓库根目录跳过前两行。

```sh
git clone git@github.com:HexNocturne/PCB-Art.git
cd PCB-Art
python3.11 -m venv .venv
. .venv/bin/activate
TOOL="$PWD/.agents/skills/pcb-art"
python -m pip install -r "$TOOL/requirements.txt"
npm ci --prefix "$TOOL"

mkdir -p work
INPUT="$PWD/work/input"
PROJECT="$PWD/work/Art01"
node "$TOOL/scripts/demo.cjs" "$INPUT"
python "$TOOL/scripts/pcb_art.py" prepare "$INPUT" "$PROJECT"
```

检查 `work/Art01/Preview` 中的两面 Plan 图与黑白开窗版。若要换图，请换一个新目录，跳过 demo，按[画稿与描线](.agents/skills/pcb-art/references/artwork.md)准备底图和开窗版。工具支持黑白 PNG 或毫米多边形 JSON。候选描线需要人工核稿，工具无法从颜色自动判断所有笔画的意图。

```sh
# 如 CLI 不在 PATH 中，将 LCEDA_CLI 指向实际可执行文件
# export LCEDA_CLI='/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro'
python "$TOOL/scripts/pcb_art.py" export "$PROJECT"
python "$TOOL/scripts/pcb_art.py" verify "$PROJECT"
```

默认板框为 85.60 × 53.98 mm，圆角半径 4 mm，可通过参数调整。详见[执行与验收](.agents/skills/pcb-art/references/production.md)。

| 输出 | 用途 |
|---|---|
| `Artwork/`、`Print/` | 保留底图和分条彩印，底面已经按板坐标处理 |
| `Preview/*-Plan*.png`、`Preview/*-CAM*.png` | 分层计划和导出后的回读校样，背面均正读 |
| `*.eprj3` 与 `pcb/` | 文件夹工程，保留整个目录 |
| `*.epro2`、`*-Gerber.zip` | 原生工程归档和含双面彩印数据的导出包 |
| `plan.json`、`native.json`、`audit.json` | 输入指纹、原生检查与回读数据 |

## 测试与边界

在仓库根目录运行 `python -m unittest discover -s tests -v`。离线测试覆盖字孔、复杂多边形拆分、背面变换、工程 ID、图片篡改和重复写入保护。原生样例使用 LCEDA-Pro 4.1.128 验证。

工具只创建新工程，不自动下单。彩色丝印专用文件仅核对导出情况。叠合图不能证明实物套印、金属反光或客户端 3D 的显示结果。生产前应核对板厂允许的最小开窗、阻焊桥及套准偏差。
