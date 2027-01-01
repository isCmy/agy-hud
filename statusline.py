#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
agy-hud: Gemini & Antigravity 风格自定义 HUD 状态栏与终端标签页标题脚本（零外部依赖，跨平台）
双模式排版：
- "full"（完整模式，默认 4 行）：
  L1: ✦ 4 Neon High [1M] │ Pro │ 自动 │ ◈ workspace │ ⎇ master* │ ◷ 1分13秒 │ ⠼ 思考中... ✶
  L2: 日额度 ███████████░ 91% (↻ 4时33分) │ 周额度 ███▓░░░░░░░░ 30% (↻ 1天19时)
  L3: 上下文 ███████░░░░░ 58% (237k) │ 令牌: 1.2M (输入 2.2k · 输出 889 · 缓存 234k)
  L4: ✓ Bash ×56 │ ✓ Write ×32 │ ✓ Edit ×26 │ ✓ Read ×15 │ ✓ Web ×4
- "compact"（简洁模式，3 行）：
  复用完整模式前 3 行，仅隐藏第 4 行工具调用统计。
"""

from datetime import datetime, timezone
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import unicodedata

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

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# 调色板 (R, G, B)
C_SEP = (86, 95, 118)
C_LABEL = (158, 170, 194)
C_TEXT = (214, 222, 240)
C_MUTED = (128, 140, 165)

C_SLOT_FG = (54, 66, 78)
C_TRACK_DIM = (52, 60, 76)

C_GEM_BLUE = (66, 133, 244)     # Gemini 蓝
C_GEM_CYAN = (78, 198, 224)     # Antigravity 青
C_GEM_SPARK = (220, 244, 255)   # 冰白高光
C_GEM_PURPLE = (168, 127, 251)  # Gemini 紫

C_TIER = (125, 207, 255)
C_CTX_TAG = (130, 176, 214)     # [1M] 标签暗青灰蓝
C_MODE_AUTO = (255, 158, 100)
C_MODE_PLAN = (42, 195, 222)
C_MODE_EDIT = (224, 175, 104)
C_DIR = (224, 175, 104)
C_GIT = (192, 132, 252)
C_DIRTY = (245, 186, 76)        # Git 脏状态 * 琥珀色

C_IDLE = (122, 224, 116)
C_WARN = (245, 186, 76)
C_DANGER = (247, 108, 134)

SPINNERS = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
STARS = ["✦", "✧", "✶", "✷"]

TOOL_NAME_MAP = {
    "run_command": "Bash",
    "edit_file": "Edit",
    "write_file": "Write",
    "read_file": "Read",
    "search_web": "Web",
    "invoke_subagent": "Agent",
}

IGNORED_TOOLS = {
    "update_steps",
    "ask_question",
    "exit_plan_mode",
    "enter_plan_mode",
}

GIT_CACHE_FILE = os.path.join(tempfile.gettempdir(), "agy_hud_git_cache.json")
TRANSCRIPT_CACHE_FILE = os.path.join(tempfile.gettempdir(), "agy_hud_transcript_cache.json")
GIT_CACHE_TTL = 5.0
CACHE_SCHEMA_VER = 2

I18N = {
    "zh": {
        "context": "上下文",
        "quota_short": "日额度",
        "quota_weekly": "周额度",
        "tokens": "令牌",
        "tok_in": "输入",
        "tok_out": "输出",
        "tok_cache": "缓存",
        "idle": "空闲",
        "error": "出错",
        "confirm": "待确认",
        "states": {
            "working": "思考中",
            "tool_use": "执行工具",
            "reviewing": "审查中",
            "initializing": "启动中",
            "authenticating": "认证中",
        },
        "modes": {
            "auto": "自动",
            "plan": "规划",
            "accept-edits": "自动改文件",
        },
        "unit_d": "天",
        "unit_h": "时",
        "unit_m": "分",
        "unit_s": "秒",
        "lt1m": "<1分",
        "lt1s": "<1秒",
    },
    "en": {
        "context": "Context",
        "quota_short": "Daily",
        "quota_weekly": "Weekly",
        "tokens": "Tokens",
        "tok_in": "In",
        "tok_out": "Out",
        "tok_cache": "Cache",
        "idle": "Idle",
        "error": "Error",
        "confirm": "Confirm",
        "states": {
            "working": "Working",
            "tool_use": "Tool Use",
            "reviewing": "Reviewing",
            "initializing": "Starting",
            "authenticating": "Auth",
        },
        "modes": {
            "auto": "Auto",
            "plan": "Plan",
            "accept-edits": "Edits",
        },
        "unit_d": "d ",
        "unit_h": "h ",
        "unit_m": "m",
        "unit_s": "s",
        "lt1m": "<1m",
        "lt1s": "<1s",
    },
}


def normalize_layout(raw_layout):
    val = str(raw_layout or "full").strip().lower()
    if val in ("compact", "simple", "minimal", "3line", "3lines", "b", "简洁"):
        return "compact"
    return "full"


def load_config():
    cfg = {
        "lang": "zh",
        "layout": "full",
        "glow_bar": True,
        "glow_style": "aurora",
        "glow_speed": 0.20,
        "glow_waves": 1.0,
        "glow_breath": 0.18,
        "duration_icon": "◷",
        "show_git_dirty": True,
        "show_duration": True,
        "show_tools": True,
        "show_tokens": True,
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
    if env_lang in I18N:
        cfg["lang"] = env_lang
    if cfg.get("lang") not in I18N:
        cfg["lang"] = "zh"
    env_layout = os.environ.get("AGY_HUD_LAYOUT", "").strip().lower()
    if env_layout:
        cfg["layout"] = env_layout
    cfg["layout"] = normalize_layout(cfg.get("layout"))
    return cfg


def fg(rgb):
    return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def lerp_rgb(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def sample_ramp(stops, value):
    if value <= stops[0][0]:
        return stops[0][1]
    if value >= stops[-1][0]:
        return stops[-1][1]
    for i in range(len(stops) - 1):
        p1, c1 = stops[i]
        p2, c2 = stops[i + 1]
        if p1 <= value <= p2:
            t = (value - p1) / max(1e-9, p2 - p1)
            return lerp_rgb(c1, c2, t)
    return stops[-1][1]


def display_width(text):
    plain = ANSI_RE.sub("", text)
    w = 0
    for ch in plain:
        if unicodedata.combining(ch):
            continue
        eaw = unicodedata.east_asian_width(ch)
        w += 2 if eaw in ("W", "F") else 1
    return w


def gradient_text(text, c_start, c_end, bold=False):
    n = len(text)
    if n == 0:
        return ""
    prefix = BOLD if bold else ""
    out = []
    for i, ch in enumerate(text):
        t = i / max(1, n - 1)
        out.append(f"{prefix}{fg(lerp_rgb(c_start, c_end, t))}{ch}")
    out.append(RESET)
    return "".join(out)


def shimmer_text(text, phase, c_base1=C_GEM_CYAN, c_base2=C_GEM_PURPLE, c_peak=C_GEM_SPARK):
    n = len(text)
    if n == 0:
        return ""
    pos = phase % (n + 4) - 1.5
    out = []
    for i, ch in enumerate(text):
        base = lerp_rgb(c_base1, c_base2, i / max(1, n - 1))
        dist = abs(i - pos)
        glow = max(0.0, 1.0 - dist / 2.2) ** 2
        col = lerp_rgb(base, c_peak, glow)
        out.append(f"{BOLD}{fg(col)}{ch}")
    out.append(RESET)
    return "".join(out)


def render_glow_bar(width, state, confirm, now_ts, cfg):
    w = max(20, int(width))
    if confirm:
        pulse = 0.65 + 0.35 * (0.5 + 0.5 * math.sin(now_ts * 2.2))
        col = lerp_rgb(C_TRACK_DIM, C_WARN, pulse)
        return f"{fg(col)}{'━' * w}{RESET}"

    if state == "error":
        return f"{fg(C_DANGER)}{'━' * w}{RESET}"

    if state == "idle":
        return f"{fg(C_TRACK_DIM)}{'─' * w}{RESET}"

    style = str(cfg.get("glow_style", "aurora")).lower()
    speed = float(cfg.get("glow_speed", 0.20))

    if style == "beam":
        center = (0.5 - 0.42 * math.cos(now_ts * speed * math.pi)) * (w - 1)
        sigma = max(10.0, w * 0.20)
        c_core = (138, 208, 255)
        c_mid = C_GEM_BLUE

        out = []
        for i in range(w):
            dist = abs(i - center)
            intensity = math.exp(-((dist / sigma) ** 2))
            if intensity > 0.60:
                t = (intensity - 0.60) / 0.40
                col = lerp_rgb(c_mid, c_core, t * t)
            else:
                t = intensity / 0.60
                col = lerp_rgb(C_TRACK_DIM, c_mid, t)
            out.append(f"{fg(col)}━")
        out.append(RESET)
        return "".join(out)

    # aurora 柔和三色呼吸彩带（余弦缓动消除色相硬边）
    waves = max(0.3, float(cfg.get("glow_waves", 1.0)))
    breath_amp = max(0.0, min(0.5, float(cfg.get("glow_breath", 0.18))))
    palette = [C_GEM_BLUE, C_GEM_CYAN, C_GEM_PURPLE, C_GEM_BLUE]
    phase = (now_ts * speed) % 1.0
    breath = (1.0 - breath_amp) + breath_amp * (0.5 + 0.5 * math.sin(now_ts * 1.4))

    out = []
    for i in range(w):
        pos = ((i / max(1, w)) * waves - phase) % 1.0
        scaled = pos * 3.0
        idx = int(scaled) % 3
        frac = scaled - int(scaled)
        smooth_t = 0.5 - 0.5 * math.cos(frac * math.pi)
        col = lerp_rgb(palette[idx], palette[idx + 1], smooth_t)
        col = lerp_rgb(C_TRACK_DIM, col, breath)
        out.append(f"{fg(col)}━")
    out.append(RESET)
    return "".join(out)


def render_bar(fraction, width, fill_rgb):
    f = max(0.0, min(1.0, float(fraction)))
    half_steps = int(round(f * width * 2))
    full_cells = half_steps // 2
    has_half = (half_steps % 2) == 1
    empty_cells = width - full_cells - (1 if has_half else 0)

    parts = []
    if full_cells > 0:
        parts.append(f"{fg(fill_rgb)}{'█' * full_cells}")
    if has_half:
        parts.append(f"{fg(fill_rgb)}▓")
    if empty_cells > 0:
        parts.append(f"{fg(C_SLOT_FG)}{'░' * empty_cells}")
    parts.append(RESET)
    return "".join(parts)


def pick_context_color(used_pct):
    stops = [
        (0.0,  (92, 224, 152)),
        (20.0, (148, 226, 108)),
        (36.0, (218, 214, 82)),
        (55.0, (248, 180, 72)),
        (75.0, (255, 136, 82)),
        (90.0, (247, 102, 132)),
    ]
    return sample_ramp(stops, used_pct)


def pick_quota_color(rem_frac):
    pct = rem_frac * 100.0
    stops = [
        (0.0,   (247, 102, 132)),
        (20.0,  (255, 142, 82)),
        (45.0,  (246, 196, 76)),
        (70.0,  (168, 224, 98)),
        (100.0, (104, 226, 132)),
    ]
    return sample_ramp(stops, pct)


def shorten_model(model_obj):
    if not isinstance(model_obj, dict):
        return "No Model"
    name = model_obj.get("display_name") or model_obj.get("id") or "Unknown"
    s = re.sub(r"^Gemini\s+", "", name, flags=re.IGNORECASE)
    s = re.sub(r"\(([^)]+)\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def format_ctx_window_tag(ctx_size):
    try:
        size = int(ctx_size or 0)
    except Exception:
        return ""
    if size <= 0:
        return ""
    if size >= 1_000_000:
        val = size / 1_048_576.0 if size % 1_048_576 == 0 else size / 1_000_000.0
        num = f"{int(val)}" if abs(val - round(val)) < 0.05 else f"{val:.1f}"
        return f"[{num}M]"
    if size >= 1_000:
        val = size / 1024.0 if size % 1024 == 0 else size / 1000.0
        num = f"{int(round(val))}"
        return f"[{num}k]"
    return f"[{size}]"


def format_tokens(n):
    try:
        val = float(n or 0)
    except Exception:
        return "0"
    if val >= 1_000_000:
        s = f"{val / 1_000_000.0:.1f}"
        return s.rstrip("0").rstrip(".") + "M"
    if val >= 10_000:
        return f"{int(round(val / 1_000.0))}k"
    if val >= 1_000:
        s = f"{val / 1_000.0:.1f}"
        return s.rstrip("0").rstrip(".") + "k"
    return f"{int(round(val))}"


def shorten_tier(tier):
    if not tier:
        return ""
    return re.sub(r"^Google\s+AI\s+", "", str(tier).strip(), flags=re.IGNORECASE)


def parse_iso_timestamp(ts_str):
    if not isinstance(ts_str, str) or not ts_str.strip():
        return None
    try:
        iso = ts_str.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def parse_reset_seconds(val, now_ts):
    sec = val.get("reset_in_seconds")
    if sec is not None:
        try:
            return max(0.0, float(sec))
        except Exception:
            pass
    ts = parse_iso_timestamp(val.get("reset_time"))
    if ts is not None:
        return max(0.0, ts - now_ts)
    return None


def format_duration(seconds, tr):
    if seconds is None:
        return ""
    try:
        sec = int(max(0, float(seconds)))
    except Exception:
        return ""
    if sec < 60:
        return tr["lt1m"]
    days = sec // 86400
    hours = (sec % 86400) // 3600
    mins = (sec % 3600) // 60
    if days > 0:
        return f"{days}{tr['unit_d']}{hours}{tr['unit_h']}".strip()
    if hours > 0:
        return f"{hours}{tr['unit_h']}{mins}{tr['unit_m']}".strip()
    return f"{mins}{tr['unit_m']}".strip()


def format_turn_duration(seconds, tr):
    """格式化单轮对话耗时（秒级精度，例：14秒 / 1分13秒；英文 14s / 1m13s）"""
    if seconds is None:
        return ""
    try:
        sec = int(round(max(0.0, float(seconds))))
    except Exception:
        return ""
    if sec < 1:
        return tr["lt1s"]
    if sec < 60:
        return f"{sec}{tr['unit_s']}"
    mins = sec // 60
    rem_s = sec % 60
    if mins < 60:
        if tr["unit_s"] == "s":
            return f"{mins}m{rem_s:02d}s"
        return f"{mins}{tr['unit_m']}{rem_s:02d}{tr['unit_s']}"
    hours = mins // 60
    rem_m = mins % 60
    return f"{hours}{tr['unit_h']}{rem_m}{tr['unit_m']}".strip()


def _load_json_cache(path):
    try:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_json_cache(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass


def check_git_dirty(repo_dir, now_ts):
    if not repo_dir:
        return False
    cache = _load_json_cache(GIT_CACHE_FILE)
    entry = cache.get(repo_dir)
    if isinstance(entry, dict):
        ts = float(entry.get("ts") or 0.0)
        if now_ts - ts < GIT_CACHE_TTL:
            return bool(entry.get("dirty"))

    dirty = False
    try:
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["git", "-C", repo_dir, "status", "--porcelain", "--untracked-files=no"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=0.25,
            check=False,
            **kw,
        )
        if res.returncode == 0 and res.stdout.strip():
            dirty = True
    except Exception:
        dirty = False

    if len(cache) > 16:
        cache = {}
    cache[repo_dir] = {"ts": now_ts, "dirty": dirty}
    _save_json_cache(GIT_CACHE_FILE, cache)
    return dirty


def detect_git_info(start_dir, check_dirty=False, now_ts=None):
    if not start_dir:
        return "", False
    cur = os.path.abspath(start_dir)
    for _ in range(12):
        git_path = os.path.join(cur, ".git")
        if os.path.isdir(git_path):
            head_file = os.path.join(git_path, "HEAD")
        elif os.path.isfile(git_path):
            try:
                with open(git_path, "r", encoding="utf-8", errors="ignore") as f:
                    line = f.readline().strip()
                if line.startswith("gitdir:"):
                    gd = line.split(":", 1)[1].strip()
                    if not os.path.isabs(gd):
                        gd = os.path.normpath(os.path.join(cur, gd))
                    head_file = os.path.join(gd, "HEAD")
                else:
                    head_file = ""
            except Exception:
                head_file = ""
        else:
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
            continue

        if head_file and os.path.isfile(head_file):
            try:
                with open(head_file, "r", encoding="utf-8", errors="ignore") as f:
                    ref = f.readline().strip()
                if ref.startswith("ref: refs/heads/"):
                    branch = ref[len("ref: refs/heads/"):]
                elif ref.startswith("ref: "):
                    branch = ref.split("/")[-1]
                else:
                    branch = ref[:7]
                dirty = check_git_dirty(cur, now_ts or time.time()) if (check_dirty and branch) else False
                return branch, dirty
            except Exception:
                return "", False
        break
    return "", False


def resolve_transcript_path(raw_path):
    """兼容 Windows 下 agy 可能上报为 .gemini/antigravity/brain 而实际落盘在 antigravity-cli/brain 的情况"""
    if not raw_path or not isinstance(raw_path, str):
        return ""
    if os.path.isfile(raw_path):
        return raw_path
    candidates = [
        raw_path.replace("\\antigravity\\brain\\", "\\antigravity-cli\\brain\\"),
        raw_path.replace("/antigravity/brain/", "/antigravity-cli/brain/"),
    ]
    for c in candidates:
        if c != raw_path and os.path.isfile(c):
            return c
    return ""


def _accumulate_transcript_line(line, state):
    line = line.strip()
    if not line:
        return
    try:
        obj = json.loads(line)
    except Exception:
        return
    if not isinstance(obj, dict):
        return
    t = obj.get("type")
    ts = parse_iso_timestamp(obj.get("created_at"))
    if t == "USER_INPUT" and ts is not None:
        state["last_user_ts"] = ts
        state["last_resp_ts"] = None
    elif t == "PLANNER_RESPONSE":
        if ts is not None:
            state["last_resp_ts"] = ts
            lu = state.get("last_user_ts")
            if lu is not None and ts >= lu:
                state["last_turn_sec"] = ts - lu
        tool_counts = state["tool_counts"]
        for tc in obj.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            name = tc.get("name") or ""
            if not name or name in IGNORED_TOOLS:
                continue
            mapped = TOOL_NAME_MAP.get(name, name)
            tool_counts[mapped] = int(tool_counts.get(mapped) or 0) + 1


def _finalize_turn_sec(state, st_mtime):
    """单步纯文本回复时 USER_INPUT 与 PLANNER_RESPONSE 时间戳可能在同一秒，用文件 mtime 兜底"""
    last_turn_sec = state.get("last_turn_sec")
    lu = state.get("last_user_ts")
    lr = state.get("last_resp_ts")
    if lu is not None and lr is not None and (last_turn_sec is None or last_turn_sec < 1.0):
        delta = st_mtime - lu
        if 0.0 <= delta < 3600.0:
            last_turn_sec = delta
    return last_turn_sec


def read_transcript_stats(raw_path):
    """字节偏移增量缓存读取 transcript.jsonl，返回 (last_user_ts, last_turn_sec, tool_counts)"""
    path = resolve_transcript_path(raw_path)
    if not path:
        return None, None, {}
    try:
        st = os.stat(path)
        file_size = int(st.st_size)
        st_mtime = float(st.st_mtime)
    except Exception:
        return None, None, {}

    cache = _load_json_cache(TRANSCRIPT_CACHE_FILE)
    if cache.get("ver") == CACHE_SCHEMA_VER and cache.get("path") == path:
        cached_size = int(cache.get("file_size") or 0)
        if cached_size == file_size:
            return (
                cache.get("last_user_ts"),
                _finalize_turn_sec(cache, st_mtime),
                cache.get("tool_counts") or {},
            )
        if 0 < cached_size < file_size:
            state = {
                "last_user_ts": cache.get("last_user_ts"),
                "last_resp_ts": cache.get("last_resp_ts"),
                "last_turn_sec": cache.get("last_turn_sec"),
                "tool_counts": dict(cache.get("tool_counts") or {}),
            }
            try:
                with open(path, "rb") as f:
                    f.seek(cached_size)
                    chunk = f.read()
                for raw_line in chunk.decode("utf-8", errors="replace").splitlines():
                    _accumulate_transcript_line(raw_line, state)
                _save_json_cache(
                    TRANSCRIPT_CACHE_FILE,
                    {
                        "ver": CACHE_SCHEMA_VER,
                        "path": path,
                        "file_size": file_size,
                        **state,
                    },
                )
                return state["last_user_ts"], _finalize_turn_sec(state, st_mtime), state["tool_counts"]
            except Exception:
                pass

    state = {
        "last_user_ts": None,
        "last_resp_ts": None,
        "last_turn_sec": None,
        "tool_counts": {},
    }
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                _accumulate_transcript_line(line, state)
        _save_json_cache(
            TRANSCRIPT_CACHE_FILE,
            {
                "ver": CACHE_SCHEMA_VER,
                "path": path,
                "file_size": file_size,
                **state,
            },
        )
    except Exception:
        return None, None, {}
    return state["last_user_ts"], _finalize_turn_sec(state, st_mtime), state["tool_counts"]


def format_status(data, now_ts, tr):
    state = (data.get("agent_state") or "idle").lower()
    confirm = bool(data.get("tool_confirmation_pending"))
    tick = int(now_ts * 3.5)
    phase = now_ts * 4.0

    if confirm:
        icon = "◆" if (tick % 2 == 0) else "◇"
        return f"{BOLD}{fg(C_WARN)}{icon} {tr['confirm']}{RESET}"

    if state == "idle":
        return f"{fg(C_IDLE)}● {tr['idle']}{RESET}"

    if state == "error":
        return f"{BOLD}{fg(C_DANGER)}✖ {tr['error']}{RESET}"

    label = tr["states"].get(state, state.capitalize())
    spin = SPINNERS[tick % len(SPINNERS)]
    star = STARS[tick % len(STARS)]
    dots = "." * ((tick % 3) + 1)
    word = shimmer_text(f"{label}{dots}", phase, C_GEM_CYAN, C_GEM_PURPLE, C_GEM_SPARK)
    return f"{fg(C_GEM_CYAN)}{spin}{RESET} {word} {fg(C_GEM_PURPLE)}{star}{RESET}"


def extract_model_quotas(quota_obj, model_obj, now_ts):
    if not isinstance(quota_obj, dict) or not quota_obj:
        return []

    model_name = ""
    if isinstance(model_obj, dict):
        model_name = f"{model_obj.get('id', '')} {model_obj.get('display_name', '')}".lower()

    if any(k in model_name for k in ("claude", "sonnet", "opus", "gpt", "o1", "o3", "3p")):
        preferred_prefix = "3p-"
    else:
        preferred_prefix = "gemini-"

    matched = {k: v for k, v in quota_obj.items() if str(k).lower().startswith(preferred_prefix)}
    source = matched if matched else quota_obj

    buckets = []
    for key, val in source.items():
        if not isinstance(val, dict) or val.get("disabled"):
            continue
        frac = val.get("remaining_fraction")
        if frac is None:
            continue
        try:
            frac = max(0.0, min(1.0, float(frac)))
        except Exception:
            continue
        reset_sec = parse_reset_seconds(val, now_ts)
        k_low = str(key).lower()
        is_weekly = ("week" in k_low) or ("7d" in k_low) or (reset_sec is not None and reset_sec > 86400)
        order = 1 if is_weekly else 0
        buckets.append((order, reset_sec if reset_sec is not None else 1e12, key, is_weekly, frac, reset_sec))

    buckets.sort(key=lambda x: (x[0], x[1]))
    return buckets[:2]


TITLE_PBTXT_RE = re.compile(r'(?:^|\s)title\s*:\s*"((?:[^"\\]|\\.)*)"')


def read_annotation_title(conversation_id):
    """兜底读取 annotations/<conversation_id>.pbtxt 中的自定义会话标题，确保自动命名后标签页即时生效"""
    if not conversation_id or not isinstance(conversation_id, str):
        return ""
    app_dir = os.environ.get("ANTIGRAVITY_APP_DATA_DIR", "").strip()
    if app_dir:
        app_dir = os.path.normpath(app_dir)
    else:
        app_dir = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity-cli")
    pbtxt_path = os.path.join(app_dir, "annotations", f"{conversation_id}.pbtxt")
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


def build_title(data):
    """输出单行纯文本终端标签页标题（严禁含 ANSI 转义码）"""
    state = (data.get("agent_state") or "idle").lower()
    confirm = bool(data.get("tool_confirmation_pending"))

    if confirm:
        prefix = "◆"
    elif state == "error":
        prefix = "✖"
    elif state in ("working", "tool_use", "reviewing", "initializing", "authenticating"):
        prefix = "◐"
    else:
        prefix = "✦"

    title = (data.get("conversation_title") or "").strip()
    if not title:
        conv_id = (data.get("conversation_id") or data.get("session_id") or "").strip()
        title = read_annotation_title(conv_id)
    if not title:
        ws = data.get("workspace") or {}
        cur_dir = ws.get("current_dir") or data.get("cwd") or ""
        title = os.path.basename(cur_dir.rstrip("\\/")) or "agy"

    title = re.sub(r"[\r\n\t]+", " ", title)
    title = ANSI_RE.sub("", title).strip()
    if len(title) > 36:
        title = title[:35].rstrip() + "…"
    return f"{prefix} {title}"


def extract_token_breakdown(ctx_obj):
    if not isinstance(ctx_obj, dict):
        return None
    cur = ctx_obj.get("current_usage")
    in_tok = out_tok = cache_tok = 0
    if isinstance(cur, dict):
        in_tok = int(cur.get("input_tokens") or 0)
        out_tok = int(cur.get("output_tokens") or 0)
        cache_tok = int(cur.get("cache_read_input_tokens") or 0) + int(cur.get("cache_creation_input_tokens") or 0)
    ctx_total = in_tok + out_tok + cache_tok
    sess_in = int(ctx_obj.get("total_input_tokens") or 0)
    sess_out = int(ctx_obj.get("total_output_tokens") or 0)
    session_total = sess_in + sess_out
    if ctx_total <= 0 and session_total > 0:
        in_tok, out_tok, cache_tok = sess_in, sess_out, 0
    if session_total < ctx_total:
        session_total = ctx_total
    if ctx_total <= 0 and session_total <= 0:
        return None
    return ctx_total, session_total, in_tok, out_tok, cache_tok


def _format_quota_parts(data, model_obj, now_ts, bar_w, show_reset, max_quotas, tr):
    parts = []
    quotas = extract_model_quotas(data.get("quota"), model_obj, now_ts)[:max_quotas]
    for _, _, _, is_weekly, frac, reset_sec in quotas:
        q_label = tr["quota_weekly"] if is_weekly else tr["quota_short"]
        q_bar = render_bar(frac, bar_w, pick_quota_color(frac))
        pct_str = f"{int(round(frac * 100))}%"
        dur = format_duration(reset_sec, tr) if show_reset else ""
        reset_part = f" {fg(C_MUTED)}(↻ {dur}){RESET}" if dur else ""
        parts.append(f"{fg(C_LABEL)}{q_label}{RESET} {q_bar} {fg(C_TEXT)}{pct_str}{RESET}{reset_part}")
    return parts


def build_hud(data, now_ts=None, cfg=None, override_stats=None):
    if now_ts is None:
        now_ts = time.time()
    if cfg is None:
        cfg = load_config()

    tr = I18N[cfg["lang"]]
    layout = normalize_layout(cfg.get("layout"))
    term_w = int(data.get("terminal_width") or 100)
    state = (data.get("agent_state") or "idle").lower()
    confirm = bool(data.get("tool_confirmation_pending"))
    sep = f" {fg(C_SEP)}│{RESET} "
    dot_sep = f" {fg(C_SEP)}·{RESET} "

    ctx = data.get("context_window") or {}
    ws = data.get("workspace") or {}
    cur_dir = ws.get("current_dir") or data.get("cwd") or ""
    dir_name = os.path.basename(cur_dir.rstrip("\\/")) or cur_dir
    model_str = shorten_model(data.get("model"))
    tier_str = shorten_tier(data.get("plan_tier"))
    mode = (data.get("cycle_mode") or "").lower()
    mode_col_map = {
        "auto": C_MODE_AUTO,
        "plan": C_MODE_PLAN,
        "accept-edits": C_MODE_EDIT,
    }

    used_pct = ctx.get("used_percentage")
    try:
        used_pct = max(0.0, min(100.0, float(used_pct if used_pct is not None else 0.0)))
    except Exception:
        used_pct = 0.0

    # 统一 3-4 行骨架：compact 复用完整模式前 3 行，仅隐藏第 4 行工具调用统计
    show_tools_row = (layout == "full") and bool(cfg.get("show_tools", True))
    tok = extract_token_breakdown(ctx)
    need_transcript = bool(cfg.get("show_duration", True) or show_tools_row)
    if override_stats is not None:
        last_user_ts, last_turn_sec, tool_counts = override_stats
    elif need_transcript:
        last_user_ts, last_turn_sec, tool_counts = read_transcript_stats(data.get("transcript_path"))
    else:
        last_user_ts, last_turn_sec, tool_counts = None, None, {}

    # 第 1 行：✦ 4 Neon High [1M] │ Pro │ 自动 │ ◈ workspace │ ⎇ master* │ ◷ 1分13秒 │ ⠼ 思考中... ✶
    ctx_tag = format_ctx_window_tag(ctx.get("context_window_size")) if term_w >= 68 else ""
    model_part = f"{fg(C_GEM_BLUE)}✦{RESET} {gradient_text(model_str, C_GEM_BLUE, C_GEM_PURPLE, bold=True)}"
    if ctx_tag:
        model_part += f" {fg(C_CTX_TAG)}{ctx_tag}{RESET}"
    row1 = [model_part]

    if tier_str and term_w >= 64:
        row1.append(f"{fg(C_TIER)}{tier_str}{RESET}")
    if mode:
        row1.append(f"{fg(mode_col_map.get(mode, C_MODE_EDIT))}{tr['modes'].get(mode, mode.capitalize())}{RESET}")
    if dir_name and term_w >= 58:
        row1.append(f"{fg(C_DIR)}◈ {dir_name}{RESET}")
    if term_w >= 72 and cur_dir:
        branch, dirty = detect_git_info(cur_dir, check_dirty=bool(cfg.get("show_git_dirty", True)), now_ts=now_ts)
        if branch:
            dirty_mark = f"{fg(C_DIRTY)}*{RESET}" if dirty else ""
            row1.append(f"{fg(C_GIT)}⎇ {branch}{RESET}{dirty_mark}")

    if cfg.get("show_duration", True) and term_w >= 62:
        active_states = ("working", "tool_use", "reviewing", "initializing", "authenticating")
        if state in active_states and last_user_ts is not None:
            dur_val = max(0.0, now_ts - float(last_user_ts))
        else:
            dur_val = last_turn_sec
        if dur_val is not None:
            dur_str = format_turn_duration(dur_val, tr)
            if dur_str:
                icon = str(cfg.get("duration_icon", "◷")).strip()
                dur_label = f"{icon} {dur_str}" if icon else dur_str
                row1.append(f"{fg(C_MUTED)}{dur_label}{RESET}")

    row1.append(format_status(data, now_ts, tr))

    subagents = data.get("subagents") or []
    running_subs = sum(1 for s in subagents if isinstance(s, dict) and s.get("status") == "running")
    tasks = int(data.get("task_count") or 0)
    if running_subs > 0:
        row1.append(f"{fg(C_GEM_CYAN)}⚡{running_subs}{RESET}")
    if tasks > 0:
        row1.append(f"{fg(C_WARN)}⚙ {tasks}{RESET}")

    # 宽度分级：决定进度条长度与是否显示上下文/倒计时明细
    if term_w >= 96:
        bar_w, show_ctx_detail, show_reset, max_quotas = 12, True, True, 2
    elif term_w >= 76:
        bar_w, show_ctx_detail, show_reset, max_quotas = 8, False, True, 2
    else:
        bar_w, show_ctx_detail, show_reset, max_quotas = 6, False, False, 1

    content_lines = [sep.join(row1)]

    # 第 2 行：日额度 ███████████░ 91% (↻ 4时33分) │ 周额度 ███▓░░░░░░░░ 30% (↻ 1天19时)
    quota_parts = _format_quota_parts(data, data.get("model"), now_ts, bar_w, show_reset, max_quotas, tr)
    if quota_parts:
        content_lines.append(sep.join(quota_parts))

    # 第 3 行：上下文 ███████░░░░░ 58% (237k) │ 令牌: 1.2M (输入 2.2k · 输出 889 · 缓存 234k)
    ctx_detail = ""
    if show_ctx_detail and tok is not None and tok[0] > 0:
        ctx_detail = f" {fg(C_MUTED)}({format_tokens(tok[0])}){RESET}"

    ctx_bar = render_bar(used_pct / 100.0, bar_w, pick_context_color(used_pct))
    row_ctx = [f"{fg(C_LABEL)}{tr['context']}{RESET} {ctx_bar} {fg(C_TEXT)}{int(round(used_pct))}%{RESET}{ctx_detail}"]

    if cfg.get("show_tokens", True) and tok is not None:
        _, session_total, in_tok, out_tok, cache_tok = tok
        if term_w >= 92 and (in_tok + out_tok + cache_tok) > 0:
            tok_seg = (
                f"{fg(C_LABEL)}{tr['tokens']}:{RESET} {fg(C_TEXT)}{format_tokens(session_total)}{RESET} "
                f"{fg(C_MUTED)}({tr['tok_in']} {format_tokens(in_tok)}{RESET}{dot_sep}"
                f"{fg(C_MUTED)}{tr['tok_out']} {format_tokens(out_tok)}{RESET}{dot_sep}"
                f"{fg(C_MUTED)}{tr['tok_cache']} {format_tokens(cache_tok)}){RESET}"
            )
        else:
            tok_seg = f"{fg(C_LABEL)}{tr['tokens']}:{RESET} {fg(C_TEXT)}{format_tokens(session_total)}{RESET}"
        row_ctx.append(tok_seg)

    content_lines.append(sep.join(row_ctx))

    # 第 4 行（仅 full 模式）：✓ Bash ×56 │ ✓ Write ×32 │ ✓ Edit ×26 │ ✓ Read ×15 │ ✓ Web ×4
    if show_tools_row and tool_counts:
        top_n = 5 if term_w >= 88 else 3
        sorted_tools = sorted(tool_counts.items(), key=lambda kv: (-int(kv[1]), kv[0]))[:top_n]
        tool_parts = [
            f"{fg(C_IDLE)}✓{RESET} {fg(C_TEXT)}{name}{RESET} {fg(C_MUTED)}×{count}{RESET}"
            for name, count in sorted_tools
        ]
        if tool_parts:
            content_lines.append(sep.join(tool_parts))

    lines = []
    if cfg.get("glow_bar", True):
        hud_w = max(display_width(ln) for ln in content_lines)
        bar_len = min(hud_w, max(20, term_w - 2))
        lines.append(render_glow_bar(bar_len, state, confirm, now_ts, cfg))

    lines.extend(content_lines)
    return "\n".join(lines)


def run_self_test():
    now = time.time()
    sample = {
        "cwd": os.getcwd(),
        "conversation_title": "Organize All Session Outputs",
        "model": {"id": "Gemini 4 Neon (High)", "display_name": "Gemini 4 Neon (High)", "effort": "high"},
        "plan_tier": "Google AI Pro",
        "cycle_mode": "auto",
        "agent_state": "idle",
        "terminal_width": 120,
        "context_window": {
            "total_input_tokens": 1120000,
            "total_output_tokens": 85000,
            "context_window_size": 1048576,
            "used_percentage": 58.0,
            "current_usage": {
                "input_tokens": 2200,
                "output_tokens": 889,
                "cache_read_input_tokens": 234000,
                "cache_creation_input_tokens": 0,
            },
        },
        "quota": {
            "gemini-5h": {"remaining_fraction": 0.91, "reset_in_seconds": 4 * 3600 + 33 * 60},
            "gemini-weekly": {"remaining_fraction": 0.30, "reset_in_seconds": 86400 + 19 * 3600},
            "3p-weekly": {"remaining_fraction": 0.99, "reset_in_seconds": 50000},
        },
    }
    mock_stats = (now - 14.0, 73.0, {"Bash": 56, "Write": 32, "Edit": 26, "Read": 15, "Web": 4})
    cfg_full = dict(load_config(), lang="zh", layout="full", glow_bar=True)
    cfg_compact = dict(load_config(), lang="zh", layout="compact", glow_bar=True)
    cfg_en = dict(load_config(), lang="en", layout="full", glow_bar=True)

    print("[0] Title (--title):")
    print("  idle   :", build_title(sample))
    print("  working:", build_title(dict(sample, agent_state="working")))

    print("\n[1] 完整模式 - full (120 cols, Idle -> 上次耗时 1分13秒):")
    print(build_hud(sample, now_ts=now, cfg=cfg_full, override_stats=mock_stats))
    print("\n[2] 完整模式 - full (120 cols, Working -> 实时读秒 14秒):")
    print(build_hud(dict(sample, agent_state="working"), now_ts=now, cfg=cfg_full, override_stats=mock_stats))
    print("\n[3] 简洁模式 - compact (120 cols, 完整版前 3 行):")
    print(build_hud(sample, now_ts=now, cfg=cfg_compact, override_stats=mock_stats))
    print("\n[4] 英文模式 - en / full (120 cols):")
    print(build_hud(dict(sample, agent_state="working"), now_ts=now, cfg=cfg_en, override_stats=mock_stats))
    print("\n[5] 完整模式 - Narrow Split (76 cols):")
    print(build_hud(dict(sample, agent_state="tool_use", terminal_width=76), now_ts=now, cfg=cfg_full, override_stats=mock_stats))


def main():
    args = set(sys.argv[1:])
    if "--test" in args or "-t" in args:
        run_self_test()
        return

    raw = sys.stdin.read().strip()
    if not raw:
        return
    try:
        data = json.loads(raw)
    except Exception:
        return

    if "--title" in args:
        print(build_title(data))
        return

    print(build_hud(data))


if __name__ == "__main__":
    main()
