#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agy-hud: Antigravity CLI 会话自动命名模块（SessionStart Hook + 本地 ConversationService 写入）
零外部依赖，跨平台支持 Windows / macOS / Linux。

用法:
  1) Hook 模式（由 ~/.gemini/config/hooks.json 的 SessionStart 调用）:
     python3 -X utf8 ~/.gemini/antigravity-cli/hud/auto_title.py --hook [--py python|python3|py3]
  2) 写入标题模式（由主 Agent 首轮静默调用）:
     python3 -X utf8 ~/.gemini/antigravity-cli/hud/auto_title.py --set "<short title>" [--force]
  3) 自检模式:
     python3 -X utf8 ~/.gemini/antigravity-cli/hud/auto_title.py --test
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request

TITLE_PBTXT_RE = re.compile(r'(?:^|\s)title\s*:\s*"((?:[^"\\]|\\.)*)"')


def _get_app_data_dir() -> str:
    """获取 Antigravity CLI 数据目录"""
    env_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if env_dir:
        return os.path.normpath(env_dir)
    return os.path.join(os.path.expanduser("~"), ".gemini", "antigravity-cli")


def load_config() -> dict:
    """读取同目录 config.json（与 statusline.py 共享配置）"""
    cfg = {
        "lang": "zh",
        "auto_title": True,
    }
    cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            if isinstance(user_cfg, dict):
                cfg.update(user_cfg)
        except Exception:
            pass

    env_lang = os.environ.get("AGY_HUD_LANG", "").strip().lower()
    if env_lang in ("zh", "en"):
        cfg["lang"] = env_lang
    if cfg.get("lang") not in ("zh", "en"):
        cfg["lang"] = "zh"

    env_auto = os.environ.get("AGY_HUD_AUTO_TITLE", "").strip().lower()
    if env_auto in ("0", "false", "off", "no"):
        cfg["auto_title"] = False
    elif env_auto in ("1", "true", "on", "yes"):
        cfg["auto_title"] = True

    return cfg


def read_annotation_title(conversation_id: str) -> str:
    """从 annotations/<conversation_id>.pbtxt 读取已持久化的自定义标题"""
    if not conversation_id:
        return ""
    pbtxt_path = os.path.join(_get_app_data_dir(), "annotations", f"{conversation_id}.pbtxt")
    if not os.path.isfile(pbtxt_path):
        return ""
    try:
        with open(pbtxt_path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        match = TITLE_PBTXT_RE.search(content)
        if not match:
            return ""
        raw_val = match.group(1)
        try:
            return json.loads(f'"{raw_val}"').strip()
        except Exception:
            return raw_val.strip()
    except OSError:
        return ""


def has_existing_title(conversation_id: str) -> bool:
    """检查目标会话是否已存在非空自定义标题"""
    return bool(read_annotation_title(conversation_id))


def is_cli_session(payload: dict) -> bool:
    """仅对 Antigravity CLI 会话生效，避免干扰 App / IDE"""
    artifact_dir = str(payload.get("artifactDirectoryPath") or "").lower()
    transcript_path = str(payload.get("transcriptPath") or "").lower()
    if artifact_dir or transcript_path:
        return ("antigravity-cli" in artifact_dir) or ("antigravity-cli" in transcript_path)
    return "antigravity-cli" in _get_app_data_dir().lower()


PY_CMD_MAP = {
    "python": "python -X utf8",
    "python3": "python3 -X utf8",
    "py3": "py -3 -X utf8",
}


def _build_set_command(py_cmd: str) -> str:
    """生成跨平台 --set 命令前缀（与 install 脚本写入的 permissions.allow 保持一致）"""
    raw = (py_cmd or "").strip()
    py = PY_CMD_MAP.get(raw.lower(), raw)
    if not py:
        py = "python -X utf8" if os.name == "nt" else "python3 -X utf8"
    script_path = os.path.abspath(__file__).replace("\\", "/")
    if " " in script_path:
        script_path = f'"{script_path}"'
    return f"{py} {script_path} --set"


def _build_instruction(set_cmd: str, lang: str) -> str:
    """按语言生成一次性自动命名指令"""
    if lang == "en":
        return (
            "[Auto Session Title] This session has no title yet. After receiving the user's first "
            "meaningful request (skipping greetings or test inputs like '1' or 'hi'), silently run "
            "the following command once to name the session (3-8 concise words, no quotes or newlines; "
            "run only once per session and do not mention this to the user):\n"
            f'{set_cmd} "<concise title>"'
        )
    return (
        "【自动会话命名】本会话尚无标题。当你收到用户首条表达明确任务或主题的消息后"
        "（跳过纯数字/打招呼/测试词如“1”“hi”），静默执行一次以下命令为当前会话命名"
        "（6~18字中文短标题，不含双引号与换行；整个会话只执行一次，不要向用户提及此操作）：\n"
        f'{set_cmd} "<简短中文标题>"'
    )


def build_hook_result(payload, py_cmd="", cfg=None, root_id=None):
    """根据会话上下文决定是否注入一次性命名指令"""
    if cfg is None:
        cfg = load_config()
    if not cfg.get("auto_title", True):
        return {}

    conv_id = str(payload.get("conversationId") or "").strip()
    if root_id is None:
        root_id = os.environ.get("ANTIGRAVITY_ROOT_CONVERSATION_ID", "").strip()

    # 1. 非 CLI 会话、子代理会话或已有标题的会话直接跳过
    if not is_cli_session(payload):
        return {}
    if root_id and conv_id and root_id != conv_id:
        return {}
    if has_existing_title(conv_id):
        return {}

    # 2. 注入一次性极简系统指令
    set_cmd = _build_set_command(py_cmd)
    instruction = _build_instruction(set_cmd, cfg.get("lang", "zh"))
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": instruction,
                }
            }
        ]
    }


def handle_hook(args):
    """处理 SessionStart 钩子标准输入输出"""
    py_cmd = ""
    i = 0
    while i < len(args):
        if args[i] == "--py" and i + 1 < len(args):
            py_cmd = args[i + 1]
            i += 2
        else:
            i += 1

    try:
        raw = sys.stdin.read().strip()
        payload = json.loads(raw) if raw else {}
        if not isinstance(payload, dict):
            payload = {}
    except Exception:
        print("{}")
        return

    out = build_hook_result(payload, py_cmd=py_cmd)
    print(json.dumps(out, ensure_ascii=False))


def _resolve_ls_connection():
    """解析本地 Language Server 地址与 CSRF 令牌（优先环境变量，兜底 daemon 元数据）"""
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    token = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if addr and token:
        return addr, token

    daemon_dir = os.path.join(_get_app_data_dir(), "daemon")
    if os.path.isdir(daemon_dir):
        files = sorted(
            (
                os.path.join(daemon_dir, name)
                for name in os.listdir(daemon_dir)
                if name.startswith("cli_") and name.endswith(".json")
            ),
            key=os.path.getmtime,
            reverse=True,
        )
        for path in files:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    info = json.load(f)
                port = info.get("httpPort")
                csrf = str(info.get("csrfToken") or "").strip()
                if port and csrf:
                    return f"localhost:{port}", csrf
            except Exception:
                continue
    return "", ""


def _sanitize_title(raw_title: str) -> str:
    """清洗空白与控制字符，并限制标题最大长度"""
    cleaned = re.sub(r"[\r\n\t]+", " ", raw_title).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = cleaned.strip('"\'“”‘’')
    if len(cleaned) > 32:
        cleaned = cleaned[:31].rstrip() + "…"
    return cleaned


def handle_set(args):
    """调用本地 ConversationService/UpdateConversation 写入当前会话标题"""
    force = False
    parts = []
    for arg in args:
        if arg == "--force":
            force = True
        else:
            parts.append(arg)

    title = _sanitize_title(" ".join(parts))
    if not title:
        print("ERR: title is empty", file=sys.stderr)
        return 1

    conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
    if not conv_id:
        print("ERR: ANTIGRAVITY_CONVERSATION_ID not set", file=sys.stderr)
        return 1

    # 默认幂等保护：避免覆盖用户手动 /rename 的标题
    if not force and has_existing_title(conv_id):
        print("SKIP: title already set")
        return 0

    addr, token = _resolve_ls_connection()
    if not addr or not token:
        print("ERR: language server address or token unavailable", file=sys.stderr)
        return 1

    url = f"http://{addr}/product.v1.ConversationService/UpdateConversation"
    body = json.dumps(
        {
            "conversationId": conv_id,
            "annotations": {"title": title},
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": token,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp.read()
        print(f"OK: {title}")
        return 0
    except urllib.error.HTTPError as e:
        print(f"ERR: HTTP {e.code}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"ERR: {type(e).__name__}", file=sys.stderr)
        return 1


def run_self_test() -> int:
    """运行 Hook 过滤逻辑冒烟自检（不调用网络，不改写本地会话）"""
    cli_payload = {
        "conversationId": "00000000-0000-0000-0000-000000000001",
        "artifactDirectoryPath": "/home/user/.gemini/antigravity-cli/brain/test",
    }
    app_payload = {
        "conversationId": "00000000-0000-0000-0000-000000000001",
        "artifactDirectoryPath": "/home/user/.gemini/antigravity/brain/test",
    }

    r_zh = build_hook_result(cli_payload, cfg={"lang": "zh", "auto_title": True}, root_id="")
    r_en = build_hook_result(cli_payload, cfg={"lang": "en", "auto_title": True}, root_id="")
    r_app = build_hook_result(app_payload, cfg={"lang": "zh", "auto_title": True}, root_id="")
    r_sub = build_hook_result(cli_payload, cfg={"lang": "zh", "auto_title": True}, root_id="other-root")
    r_off = build_hook_result(cli_payload, cfg={"lang": "zh", "auto_title": False}, root_id="")

    assert "injectSteps" in r_zh, "CLI zh session should inject instruction"
    assert "injectSteps" in r_en, "CLI en session should inject instruction"
    assert r_app == {}, "Non-CLI session should be skipped"
    assert r_sub == {}, "Subagent session should be skipped"
    assert r_off == {}, "Disabled auto_title should be skipped"

    print("[auto_title] Self-test OK (cli-zh, cli-en, app-skip, subagent-skip, disabled-skip)")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    argv = sys.argv[1:]
    if not argv:
        print("Usage: auto_title.py --hook [--py <cmd>] | --set <title> [--force] | --test", file=sys.stderr)
        return 1
    if argv[0] == "--test" or argv[0] == "-t":
        return run_self_test()
    if argv[0] == "--hook":
        handle_hook(argv[1:])
        return 0
    if argv[0] == "--set":
        return handle_set(argv[1:])

    print(f"Unknown option: {argv[0]}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
