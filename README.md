# agy-hud

**Gemini & Antigravity 风格自定义终端 HUD 状态栏、自动会话命名与动态标签页标题**（零外部依赖 · 纯 Python 3 · 跨平台支持 Windows / macOS / Linux，免装 Nerd Font 零方框乱码）。

![agy-hud preview](assets/preview-hero.png)

---

## 效果预览

### 排版模式与光带风格对比（完整 4 行 / 简洁 3 行 / `aurora` & `beam`）

![agy-hud modes and glow styles](assets/preview-modes.png)

### 英文模式与窄屏分屏自适应

![agy-hud english and narrow split](assets/preview-en.png)

---

## 核心特性

- **自动会话命名 + 终端标签页实时联动（`auto_title.py` + `--title`）**：
  - 通过 `~/.gemini/config/hooks.json` 的 `SessionStart` Hook 仅在 CLI 顶层未命名新会话注入一次性轻量指令（自动跳过 App / IDE、子代理与已有标题会话）；
  - 收到首条明确任务后，主 Agent 免审批静默调用本地 `ConversationService/UpdateConversation` 写入简短标题（默认幂等不覆盖手动 `/rename`）；
  - `statusline.py --title` 同步读取 `conversation_title` 并以 `annotations/<conversation_id>.pbtxt` 兜底，确保终端标签页标题实时跟随新会话名与运行状态切换（纯文本无 ANSI 码）。
- **顶部等宽流光动效带**：宽度按下方所有可见行的最大等宽列数精确对齐；空闲为沉静暗细线（锁定高度不抖屏），工作时切换为柔和的 **Gemini 蓝-青-紫呼吸彩带（`aurora`）** 或 **纯净蓝光往复扫描（`beam`）**。
- **双排版模式（`layout`）**：
  - `"full"`（完整模式，默认 4 行）：身份/耗时/状态 + 日/周双额度 + 上下文与令牌 + 工具调用统计。
  - `"compact"`（简洁模式，3 行）：复用完整模式前 3 行，仅隐藏第 4 行工具调用统计。
- **完整模式各行说明**：
  - **第 1 行**：`✦ 4 Neon High [1M] │ Pro │ 自动 │ ◈ workspace │ ⎇ master* │ ◷ 1分13秒 │ ⠼ 思考中... ✶`（空闲显示上一轮对话耗时，工作中实时读秒，使用单色几何图标 `◷` 替代 Emoji）。
  - **第 2 行**：`日额度 ███████████░ 91% (↻ 4时33分) │ 周额度 ███▓░░░░░░░░ 30% (↻ 1天19时)`（按当前模型精准匹配 `gemini-*` / `3p-*` 配额桶）。
  - **第 3 行**：`上下文 ███████░░░░░ 58% (237k) │ 令牌: 1.2M (输入 2.2k · 输出 889 · 缓存 234k)`。
  - **第 4 行**：`✓ Bash ×56 │ ✓ Write ×32 │ ✓ Edit ×26 │ ✓ Read ×15 │ ✓ Web ×4`（增量缓存读取 `transcript.jsonl`，无调用或关闭时自动隐藏）。
- **宽屏 / 窄屏分屏自适应**：自动依据终端列数调整进度条长度与显示项，防止窄窗口折行错位。
- **中英文切换**：默认中文，随时在 `config.json` 切换 `"en"` / `"zh"`。

---

## 一键安装

支持远程一行命令直接安装（免克隆），也支持克隆仓库后本地安装：

### Windows (PowerShell)
```powershell
# 远程一键安装
irm https://raw.githubusercontent.com/isCmy/agy-hud/main/install.ps1 | iex

# 或克隆后本地安装
git clone https://github.com/isCmy/agy-hud.git
cd agy-hud
.\install.ps1
```

### macOS / Linux (Bash)
```bash
# 远程一键安装
curl -fsSL https://raw.githubusercontent.com/isCmy/agy-hud/main/install.sh | bash

# 或克隆后本地安装
git clone https://github.com/isCmy/agy-hud.git
cd agy-hud
chmod +x install.sh && ./install.sh
```

安装脚本会自动完成：
1. 复制 `statusline.py`、`auto_title.py` 和默认 `config.json` 到 `~/.gemini/antigravity-cli/hud/`（重复安装升级时自动保留你已修改的 `config.json`；传 `-ForceConfig` 或 `AGY_HUD_FORCE_CONFIG=1` 可强制覆盖）；
2. 自动备份并无损合并 `~/.gemini/antigravity-cli/settings.json`（写入 `statusLine`、`title` 及 `auto_title.py --set` 放行权限）与 `~/.gemini/config/hooks.json`（注册 `SessionStart` 自动命名 Hook）；如仅需 HUD 与标签页同步、不想安装自动命名 Hook，可传 `-NoAutoTitle`（Windows）或 `AGY_HUD_NO_AUTO_TITLE=1` / `--no-auto-title`（macOS / Linux）；
3. 自动运行 `statusline.py --test` 与 `auto_title.py --test` 冒烟自检。

安装完成后，在 `agy` 中输入 `/statusline on` 和 `/title on`（或重启 `agy`）即可生效。
> Windows Terminal 提示：如标签页标题未随会话变化，请在 Windows Terminal 设置 → 配置文件 → 外观中确认未勾选“禁止应用更改标题（`suppressApplicationTitle`）”。

---

## 自定义配置（改完即时热生效）

配置文件路径：`~/.gemini/antigravity-cli/hud/config.json`

```json
{
  "lang": "zh",
  "layout": "full",
  "glow_bar": true,
  "glow_style": "aurora",
  "glow_speed": 0.20,
  "glow_waves": 1.0,
  "glow_breath": 0.18,
  "duration_icon": "◷",
  "show_git_dirty": true,
  "show_duration": true,
  "show_tools": true,
  "show_tokens": true,
  "auto_title": true
}
```

| 参数 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `lang` | `"zh"` | 界面语言：`"zh"`（中文）或 `"en"`（英文）；也支持环境变量 `AGY_HUD_LANG` |
| `layout` | `"full"` | 排版模式：`"full"`（完整 4 行，默认）或 `"compact"`（简洁 3 行，隐藏工具统计）；亦支持环境变量 `AGY_HUD_LAYOUT` |
| `glow_bar` | `true` | 是否显示顶部流光带（`false` 隐藏彩带） |
| `glow_style` | `"aurora"` | `"aurora"` 柔和蓝-青-紫彩带；`"beam"` 纯净蓝光束扫描 |
| `glow_speed` | `0.20` | 流动速度（`0` 为静态渐变；建议 `0.12-0.30`） |
| `glow_waves` | `1.0` | `aurora` 模式横向波数（`1.0` 刚好铺满一组完整渐变） |
| `glow_breath` | `0.18` | `aurora` 模式呼吸明暗幅度（`0.0-0.35`） |
| `duration_icon` | `"◷"` | 对话耗时前缀图标（纯单色几何字符，可改为 `⧗`、`◴` 或 `""`） |
| `show_git_dirty` | `true` | 完整模式下是否检测并显示 Git 脏状态标记 `*`（5s 缓存） |
| `show_duration` | `true` | 完整模式下是否显示上次对话耗时（工作中实时读秒） |
| `show_tools` | `true` | 完整模式下是否显示第 4 行工具调用统计 |
| `show_tokens` | `true` | 完整模式下是否在第 3 行显示令牌明细（输入 / 输出 / 缓存） |
| `auto_title` | `true` | 是否启用新会话自动命名 Hook（随时改 `false` 或设 `AGY_HUD_AUTO_TITLE=0` 热关闭） |

---

## 本地预览与卸载

- **预览标题、多状态与窄屏效果**：
  ```bash
  python ~/.gemini/antigravity-cli/hud/statusline.py --test
  ```
- **临时关闭 / 开启**：
  - 状态栏：`/statusline off` 或 `/statusline on`
  - 标签页标题：`/title off` 或 `/title on`
- **彻底卸载**：
  - Windows：运行 `.\uninstall.ps1`（会一并移除 `statusLine`、`title`、`auto_title` 权限规则与 `hooks.json` 中的 `agy-auto-title`）
  - macOS / Linux：运行 `./uninstall.sh`

## License

MIT
