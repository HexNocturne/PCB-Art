# PCB Art

本仓库的 Codex 专用 Agent 位于 `.codex/agents/pcb-art.toml`，工作流入口为 [.agents/skills/pcb-art/SKILL.md](.agents/skills/pcb-art/SKILL.md)。按需加载，普通代码维护无需启动 EDA。

- 修改工具时把通用几何、设备配置和单张画稿的局部修正分开。不要写入个人目录、会话 ID、客户工程、私有图像或访问凭据。
- 运行 `python -m unittest discover -s tests -v`。涉及几何、图层、导出或镜像时，在独立目录跑 README 中的非对称样例。只有实际运行原生 CLI 才报告原生验证。
- 只关闭本次新建的无界面会话。保持测试输出在忽略目录中。新增公开示例使用可分发的原创素材。
