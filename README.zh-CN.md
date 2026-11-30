# Git FlowKit

[English](README.md) · [ภาษาไทย](README.th.md) · **简体中文**

按照仓库现有规则命名分支、检查提交说明、起草拉取请求（PR），并在发布前查看建议的版本号。可以先用下方示例从 `1.4.2` 推演到 `1.5.0`。

![版本预览示例：在 1.4.2 上新增功能，建议的下一个版本为 1.5.0。](examples/version-preview.svg)

## 安装并试用

```bash
npx skills add whale-devx/git-flowkit-skills --skill git-flowkit
```

在安装器中选择智能体。添加 `-g` 可安装到用户范围。手动安装时，复制完整的 `skills/git-flowkit` 目录。更新项目中的副本前，先记下当前提交，便于回滚。[各宿主安装说明](skills/git-flowkit/references/compatibility.md#project-installation-by-host) · [升级和回滚](skills/git-flowkit/references/upgrading.md) · [Skills CLI](https://github.com/vercel-labs/skills)

可以直接向智能体提问：“读取本仓库的分支和提交规则，为这个改动准备分支名、Conventional Commit、PR 说明和发布预览。先给我看草稿。”

## 在仓库根目录运行示例

这些命令需要 Git 和 Python 3.11 或更新版本。

```bash
python skills/git-flowkit/scripts/flowkit.py doctor
python skills/git-flowkit/scripts/flowkit.py branch feat "Add team templates" --ticket DEV-42
python skills/git-flowkit/scripts/flowkit.py check-commit --message "feat(templates): add team templates"
python skills/git-flowkit/scripts/flowkit.py render pr --data examples/pr-data.json --template skills/git-flowkit/assets/templates/pr.md
python skills/git-flowkit/scripts/flowkit.py release-preview --current 1.4.2 --commits examples/commits.json
```

示例输出包括分支名 `feat/DEV-42-add-team-templates` 和建议版本 `1.5.0`。预览不会创建分支或发布版本，PR 示例中的验证状态仍为未执行。处理多行迁移说明时，使用 `check-commit --file MESSAGE.txt`。`check-commit` 和 `release-preview` 将完整的 `BREAKING CHANGE:` 注释保存在 `breaking_notes` 中，直到遇到下一条页脚。

## 在自己的仓库使用

把全局选项 `--repo` 放在子命令之前，并将占位路径替换为实际路径。第一条命令预览变更，第二条命令创建缺失的本地文件。

```text
python <installed-skill>/scripts/flowkit.py --repo <your-repo> init
python <installed-skill>/scripts/flowkit.py --repo <your-repo> init --apply
```

仓库原生模板优先。要使用生成的模板，在 `.git-flowkit.json` 中显式选择 `.git-flowkit/templates/*.md`。`init --global --apply` 用于设置个人默认值。GitHub PR 模板可以位于仓库根目录、`.github/` 或 `docs/`，也可以放在这些位置下的 `PULL_REQUEST_TEMPLATE/` 目录。当有多个模板时，用 `render pr --template` 指定相对路径。

## 配置与范围

```json
{
  "version": 1,
  "branch": { "pattern": "{type}/{ticket}{slug}" },
  "commit": { "require_scope": true, "max_subject_length": 72 },
  "templates": { "pr": ".git-flowkit/templates/pr.md" },
  "release": { "engine": "auto", "pre1_breaking": "minor" }
}
```

配置采用 JSON。可以设置分支命名、工单号、提交范围、模板和版本升级规则。已有发布引擎保留原有配置格式。单包版本预览支持 1.0 之前的策略和初始预发布版本。[完整配置参考](skills/git-flowkit/references/configuration.md)

| 阶段 | FlowKit 的作用 |
| --- | --- |
| 读取仓库 | 查找项目规则、PR/MR 模板和发布引擎，提示冲突 |
| 准备变更 | 检查提交说明，生成分支名、PR 草稿及合并消息 |
| 判断合并条件 | 根据提供的证据检查 HEAD、时效、审批、检查结果、分支保护和审查讨论 |
| 预览发布 | 从提交记录推演版本，保留项目现有发布引擎 |

## 从变更到发布

维护者授权合并后，由原生发布引擎接手。本仓库的 Release Please 需要维护者显式设置 `FLOWKIT_RELEASE_ENABLED=true` 并通过 CI。首个常规候选版本配置为 `0.1.0`。本项目没有 npm 或 PyPI 发布步骤。发布任务中断后，先核对标签指向的提交和 PR 标签，再决定是否重试。[启用发布](skills/git-flowkit/references/releases.md) · [中断恢复](skills/git-flowkit/references/releases.md#recover-a-release-after-an-interrupted-run)

## 验证与贡献

CLI 只在执行 `init --apply` 或 `release-setup --apply` 时写入缺失的本地文件。提交、推送、合并和打标签由使用者或获授权的仓库流程执行。模板按纯文本处理。[安全策略](SECURITY.md) · [证据要求](skills/git-flowkit/references/safety.md)

```bash
python -m unittest discover -s tests -v
python tools/validate_repo.py
```

CI 配置覆盖 Linux、macOS 和 Windows 的 Python 3.11 与 3.13。可在 PR 中查看各项实际结果。测试当前提交的项目内安装可运行 `python tools/install_smoke.py candidate`，测试公开主分支可使用 `python tools/install_smoke.py main`。两者都需要 npm 注册表、Node.js、npx、Python 和 Git；测试主分支还需访问 GitHub 并在本地保有相应提交。

当前版本属于初期实现。各宿主的实际验证情况见兼容性说明。欢迎提交可复现的宿主测试、翻译、原生引擎样例和回归测试。[兼容性](skills/git-flowkit/references/compatibility.md) · [贡献指南](CONTRIBUTING.md) · [路线图](ROADMAP.md) · [规范来源](skills/git-flowkit/references/sources.md) · [MIT 许可证](LICENSE)
