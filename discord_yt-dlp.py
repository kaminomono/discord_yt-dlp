import discord
import json
import re
import os
import sys
import time
import asyncio
import signal
import logging
import shutil
import uuid
import codecs
import datetime
import unicodedata
import urllib.request

# 主控台遇到無法顯示的字元時用 ? 取代，避免 print 拋出 UnicodeEncodeError 讓下載任務中斷
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 本程式產生的設定檔、紀錄檔、log 統一放在 <程式資料夾>\discord_yt-dlp
DATA_DIR = os.path.join(BASE_DIR, "discord_yt-dlp")

# ================= 設定檔 (discord_yt-dlp.json) =================
CONFIG_FILE = os.path.join(DATA_DIR, "discord_yt-dlp.json")

_EXE = ".exe" if os.name == 'nt' else ""

DEFAULT_CONFIG = {
    "DISCORD_TOKEN": "YOUR_DISCORD_TOKEN_HERE",
    "LISTEN_CHANNEL_ID": 0,
    # 出錯時要 tag 的使用者 ID（可填單一數字或陣列）；留空 [] 則 tag 貼連結的人
    "ERROR_MENTION_USER_IDS": [],
    # 外部程式路徑：相對路徑以本程式所在資料夾為基準，也可填絕對路徑
    "TOOL_PATHS": {"yt-dlp": f"yt-dlp{_EXE}", "ffmpeg": f"ffmpeg{_EXE}",
                   "ffprobe": f"ffprobe{_EXE}", "deno": f"deno{_EXE}"},
    # yt-dlp 每天自動檢查更新（有下載進行中時，新任務先等待，目前的下載全部結束後才更新）
    "YTDLP_AUTO_UPDATE": True,
    "YTDLP_UPDATE_TIME": "05:00",
    # 各平台的 cookies 檔（相對路徑以本程式所在資料夾為基準）
    "COOKIE_FILES": {"youtube": "cookies.txt", "bilibili": "bilibili_cookies.txt",
                     "twitcasting": "twitcasting_cookies.txt"},
    # 各平台的 cookies 容錯順序，由左至右依序嘗試。
    # "cookies.txt" 代表該平台在 COOKIE_FILES 指定的檔案；"none" 代表不帶 cookies；其他字串視為瀏覽器名稱（可新增，例如 "brave"）。
    # 也可用 yt-dlp 語法指定設定檔，例如 "firefox:default-release"、"chrome:Profile 1"
    # 沒有寫 "none" 時，會自動在最後補上 "none" 當最後備援（公開影片仍可下載）
    "COOKIE_SOURCE_ORDER": {"youtube": ["firefox", "cookies.txt", "chrome", "edge"],
                            "bilibili": ["cookies.txt", "firefox"],
                            "twitcasting": ["cookies.txt", "firefox"]},
    # 各平台是否使用 cookies（啟用時套用上面該平台的 COOKIE_SOURCE_ORDER）
    "PLATFORM_COOKIES": {"youtube": True, "bilibili": False, "twitcasting": False},
    # 同時下載數上限，超過的任務會排隊
    "MAX_CONCURRENT_DOWNLOADS": 3,
    # 下載 log 保留天數，每天 00:00 清理
    "LOG_RETENTION_DAYS": 7,
    # post_live（剛結束、處理中的直播）下載後的複查設定
    "POST_LIVE_CHECK_INTERVAL_HOURS": 3,
    "POST_LIVE_MAX_TRACK_HOURS": 72,
    # 長度誤差容許：超過「YouTube 長度 × 百分比」或超過「秒數」，任一條件成立就重新下載
    "POST_LIVE_TOLERANCE_PERCENT": 1,
    "POST_LIVE_TOLERANCE_SECONDS": 5,
    # TwitCasting 直播剛結束「錄影正在編碼中」時，自動重試的間隔與最長等待時間
    "TWITCASTING_ENCODING_RETRY_MINUTES": 20,
    "TWITCASTING_ENCODING_MAX_HOURS": 12,
}

PLATFORMS = ("youtube", "bilibili", "twitcasting")
PLATFORM_NAMES = {"youtube": "YouTube", "bilibili": "Bilibili", "twitcasting": "TwitCasting"}

# yt-dlp --cookies-from-browser 支援的瀏覽器
SUPPORTED_BROWSERS = {"brave", "chrome", "chromium", "edge", "firefox",
                      "opera", "safari", "vivaldi", "whale"}


# ================= 設定檔中文註解（JSONC：允許 // 與 /* */ 註解）=================
CONFIG_HEADER = [
    "discord_yt-dlp 設定檔（可使用 // 中文註解，程式讀取時會自動忽略）",
    "修改後需重新啟動機器人；也可以執行 discord_yt-dlp_設定精靈.py 修改",
]

CONFIG_COMMENTS = {
    "DISCORD_TOKEN": ["Discord 機器人 Token（Developer Portal → Bot → Reset Token 取得）",
                      "含有登入權限，請勿分享或上傳到公開位置"],
    "LISTEN_CHANNEL_ID": ["監聽的頻道 ID（Discord 開啟開發者模式後，對頻道按右鍵 → 複製頻道 ID）"],
    "ERROR_MENTION_USER_IDS": ["出錯時要 tag 的使用者 ID，可填多個，例如 [1234, 5678]",
                               "留空 [] 則 tag 貼連結的人"],
    "TOOL_PATHS": ["外部程式路徑：相對路徑以程式所在資料夾為基準，也可填絕對路徑",
                   "指定的位置找不到時，會改用系統 PATH 中的程式"],
    "YTDLP_AUTO_UPDATE": ["yt-dlp 是否每天自動檢查更新（true / false）",
                          "有下載進行中時，新任務先等待，目前的下載全部結束後才更新"],
    "YTDLP_UPDATE_TIME": ["每天自動更新的時間（24 小時制 HH:MM）"],
    "COOKIE_FILES": ["各平台的 cookies 檔（Netscape 格式），相對路徑以程式所在資料夾為基準",
                     "程式只會複製使用，不會改寫原檔；檔案不存在時該來源會自動略過"],
    "COOKIE_SOURCE_ORDER": ["各平台的 cookies 嘗試順序，由左至右",
                            "\"cookies.txt\" = 該平台在 COOKIE_FILES 指定的檔案，\"none\" = 不帶 cookies",
                            "其他為瀏覽器名稱：brave、chrome、chromium、edge、firefox、opera、safari、vivaldi、whale",
                            "可指定瀏覽器設定檔，例如 \"firefox:default-release\"、\"chrome:Profile 1\"",
                            "沒寫 \"none\" 時，會自動在最後補上 \"none\" 當最後備援"],
    "PLATFORM_COOKIES": ["各平台是否使用 cookies（true / false），啟用時套用上面該平台的嘗試順序"],
    "MAX_CONCURRENT_DOWNLOADS": ["同時下載數上限（1~20），超過的任務會排隊"],
    "LOG_RETENTION_DAYS": ["下載 log 保留天數，每天 00:00 清理（log 位於 discord_yt-dlp\\logs）"],
    "POST_LIVE_CHECK_INTERVAL_HOURS": ["post_live（剛結束、處理中的直播）下載後，每隔幾小時複查一次"],
    "POST_LIVE_MAX_TRACK_HOURS": ["post_live 最長追蹤時數，超過仍未轉為 was_live 就停止並通知"],
    "POST_LIVE_TOLERANCE_PERCENT": ["post_live 長度誤差：與 YouTube 長度相差超過幾 %，就重新下載",
                                    "與下方秒數任一條件超過就重抓"],
    "POST_LIVE_TOLERANCE_SECONDS": ["post_live 長度誤差：與 YouTube 長度相差超過幾秒，就重新下載"],
    "TWITCASTING_ENCODING_RETRY_MINUTES": ["TwitCasting 直播剛結束「錄影正在編碼中」時，每隔幾分鐘重試"],
    "TWITCASTING_ENCODING_MAX_HOURS": ["TwitCasting 錄影編碼中最長等待時數，超過就放棄並通知"],
}

CONFIG_SUB_COMMENTS = {
    "TOOL_PATHS": {"yt-dlp": "下載核心（必要）", "ffmpeg": "合併影音（必要）",
                   "ffprobe": "post_live 長度比對用", "deno": "YouTube JS 挑戰用"},
    "COOKIE_FILES": {"youtube": "YouTube", "bilibili": "Bilibili", "twitcasting": "TwitCasting"},
    "COOKIE_SOURCE_ORDER": {"youtube": "YouTube", "bilibili": "Bilibili", "twitcasting": "TwitCasting"},
    "PLATFORM_COOKIES": {"youtube": "YouTube", "bilibili": "Bilibili", "twitcasting": "TwitCasting"},
}


def strip_json_comments(text):
    """移除 // 與 /* */ 註解（字串內的內容不受影響，例如網址的 //）。"""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def load_jsonc(path):
    # utf-8-sig 可相容記事本存檔時加入的 BOM
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.loads(strip_json_comments(f.read()))


def dump_config_jsonc(cfg):
    """把設定輸出成含中文註解的 JSONC 文字；未知欄位保留在最後（沒有註解）。"""
    def js(v):
        return json.dumps(v, ensure_ascii=False)

    keys = [k for k in DEFAULT_CONFIG if k in cfg] + [k for k in cfg if k not in DEFAULT_CONFIG]
    lines = [f"// {c}" for c in CONFIG_HEADER] + ["{"]
    for idx, key in enumerate(keys):
        comma = "" if idx == len(keys) - 1 else ","
        if idx:
            lines.append("")
        lines.extend(f"    // {c}" for c in CONFIG_COMMENTS.get(key, []))
        value = cfg[key]
        if isinstance(value, dict) and value:
            lines.append(f"    {js(key)}: {{")
            items = list(value.items())
            for j, (sub_key, sub_val) in enumerate(items):
                tail = "" if j == len(items) - 1 else ","
                line = f"        {js(sub_key)}: {js(sub_val)}{tail}"
                note = CONFIG_SUB_COMMENTS.get(key, {}).get(sub_key)
                lines.append(f"{line}  // {note}" if note else line)
            lines.append(f"    }}{comma}")
        else:
            lines.append(f"    {js(key)}: {js(value)}{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def ts():
    return time.strftime('%H:%M:%S')


def _normalize_user_ids(value):
    """接受單一數字 / 字串 / 陣列，統一轉成 int 清單。"""
    if value in (None, "", 0):
        return []
    if not isinstance(value, (list, tuple)):
        value = [value]
    ids = []
    for item in value:
        try:
            n = int(str(item).strip())
            if n > 0 and n not in ids:
                ids.append(n)
        except (TypeError, ValueError):
            print(f"[{ts()}] [設定] ERROR_MENTION_USER_IDS 含有無效的 ID，已略過: {item!r}")
    return ids


def _normalize_cookie_orders(value):
    """COOKIE_SOURCE_ORDER 改為各平台分開；舊版的單一清單視為 YouTube 的順序。"""
    defaults = DEFAULT_CONFIG["COOKIE_SOURCE_ORDER"]
    if isinstance(value, (list, tuple, str)):
        value = {"youtube": value}
    if not isinstance(value, dict):
        print(f"[{ts()}] [設定] COOKIE_SOURCE_ORDER 格式錯誤，使用預設值。")
        value = {}
    return {p: _normalize_cookie_order(value.get(p, defaults[p]), p) for p in PLATFORMS}


def _normalize_str_map(key, value):
    """TOOL_PATHS / COOKIE_FILES：缺少的項目用預設值。"""
    result = dict(DEFAULT_CONFIG[key])
    if not isinstance(value, dict):
        print(f"[{ts()}] [設定] {key} 必須是物件，使用預設值。")
        return result
    for k in result:
        v = value.get(k)
        if isinstance(v, str) and v.strip():
            result[k] = v.strip()
    return result


def _normalize_bool(key, value):
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("true", "1", "yes", "on"):
        return True
    if s in ("false", "0", "no", "off"):
        return False
    print(f"[{ts()}] [設定] {key} 必須是 true/false，使用預設值。")
    return DEFAULT_CONFIG[key]


def _normalize_time(key, value):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(value).strip())
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return int(m.group(1)), int(m.group(2))
    print(f"[{ts()}] [設定] {key} 必須是 HH:MM 格式，使用預設值 {DEFAULT_CONFIG[key]}。")
    h, mi = DEFAULT_CONFIG[key].split(":")
    return int(h), int(mi)


def _normalize_cookie_order(value, platform):
    """清理單一平台的 cookies 順序：統一小寫、去重、略過不支援的瀏覽器。"""
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return list(DEFAULT_CONFIG["COOKIE_SOURCE_ORDER"][platform])

    order = []
    for item in value:
        name = str(item).strip()
        if not name:
            continue
        if name.lower() in ("cookies.txt", "none"):
            key = name.lower()
        else:
            browser = re.split(r"[+:]", name, maxsplit=1)[0].lower()
            if browser not in SUPPORTED_BROWSERS:
                print(f"[{ts()}] [設定] COOKIE_SOURCE_ORDER.{platform} 含有不支援的瀏覽器，已略過: {name!r} "
                      f"(支援: {', '.join(sorted(SUPPORTED_BROWSERS))})")
                continue
            key = browser + name[len(browser):]
        if key not in order:
            order.append(key)
    return order


def _normalize_platform_cookies(value):
    result = dict(DEFAULT_CONFIG["PLATFORM_COOKIES"])
    if not isinstance(value, dict):
        print(f"[{ts()}] [設定] PLATFORM_COOKIES 必須是物件，使用預設值。")
        return result
    for platform in PLATFORMS:
        if platform not in value:
            continue
        v = value[platform]
        if isinstance(v, bool):
            result[platform] = v
        elif str(v).strip().lower() in ("true", "1", "yes", "on"):
            result[platform] = True
        elif str(v).strip().lower() in ("false", "0", "no", "off"):
            result[platform] = False
        else:
            print(f"[{ts()}] [設定] PLATFORM_COOKIES.{platform} 必須是 true/false，使用預設值。")
    return result


def _normalize_number(key, value, minimum, maximum, cast=int):
    try:
        n = cast(str(value).strip())
        if n < minimum or n > maximum:
            raise ValueError
        return n
    except (TypeError, ValueError):
        print(f"[{ts()}] [設定] {key} 必須介於 {minimum}~{maximum}，使用預設值 {DEFAULT_CONFIG[key]}。")
        return DEFAULT_CONFIG[key]


def load_config():
    """讀取 discord_yt-dlp.json；檔案不存在時建立範本後結束，缺少的欄位使用預設值。"""
    if not os.path.isfile(CONFIG_FILE):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            f.write(dump_config_jsonc(DEFAULT_CONFIG))
        print(f"[{ts()}] [設定] 找不到 {os.path.basename(CONFIG_FILE)}，已建立範本。")
        print(f"[{ts()}] [設定] 請執行 discord_yt-dlp_設定精靈.py，或手動填入 DISCORD_TOKEN 與 LISTEN_CHANNEL_ID 後重新啟動。")
        sys.exit(1)

    try:
        # 支援 // 註解；utf-8-sig 可相容記事本存檔時加入的 BOM
        user_cfg = load_jsonc(CONFIG_FILE)
        if not isinstance(user_cfg, dict):
            raise ValueError("最外層必須是 JSON 物件 { ... }")
    except Exception as e:
        print(f"[{ts()}] [設定] 無法讀取 {os.path.basename(CONFIG_FILE)}: {e}")
        sys.exit(1)

    cfg = dict(DEFAULT_CONFIG)
    missing = []
    for key in DEFAULT_CONFIG:
        if key in user_cfg:
            cfg[key] = user_cfg[key]
        else:
            missing.append(key)
    if missing:
        print(f"[{ts()}] [設定] 缺少欄位 {', '.join(missing)}，使用預設值（可執行設定精靈補上）。")

    token = str(cfg["DISCORD_TOKEN"]).strip()
    if not token or token == DEFAULT_CONFIG["DISCORD_TOKEN"]:
        print(f"[{ts()}] [設定] 請在 {os.path.basename(CONFIG_FILE)} 填入有效的 DISCORD_TOKEN。")
        sys.exit(1)

    try:
        channel_id = int(str(cfg["LISTEN_CHANNEL_ID"]).strip())
        if channel_id <= 0:
            raise ValueError
    except (TypeError, ValueError):
        print(f"[{ts()}] [設定] LISTEN_CHANNEL_ID 必須是頻道的數字 ID。")
        sys.exit(1)

    return {
        "DISCORD_TOKEN": token,
        "LISTEN_CHANNEL_ID": channel_id,
        "ERROR_MENTION_USER_IDS": _normalize_user_ids(cfg["ERROR_MENTION_USER_IDS"]),
        "TOOL_PATHS": _normalize_str_map("TOOL_PATHS", cfg["TOOL_PATHS"]),
        "YTDLP_AUTO_UPDATE": _normalize_bool("YTDLP_AUTO_UPDATE", cfg["YTDLP_AUTO_UPDATE"]),
        "YTDLP_UPDATE_TIME": _normalize_time("YTDLP_UPDATE_TIME", cfg["YTDLP_UPDATE_TIME"]),
        "COOKIE_FILES": _normalize_str_map("COOKIE_FILES", cfg["COOKIE_FILES"]),
        "COOKIE_SOURCE_ORDER": _normalize_cookie_orders(cfg["COOKIE_SOURCE_ORDER"]),
        "PLATFORM_COOKIES": _normalize_platform_cookies(cfg["PLATFORM_COOKIES"]),
        "MAX_CONCURRENT_DOWNLOADS": _normalize_number(
            "MAX_CONCURRENT_DOWNLOADS", cfg["MAX_CONCURRENT_DOWNLOADS"], 1, 20),
        "LOG_RETENTION_DAYS": _normalize_number("LOG_RETENTION_DAYS", cfg["LOG_RETENTION_DAYS"], 1, 3650),
        "POST_LIVE_CHECK_INTERVAL_HOURS": _normalize_number(
            "POST_LIVE_CHECK_INTERVAL_HOURS", cfg["POST_LIVE_CHECK_INTERVAL_HOURS"], 0.5, 168, float),
        "POST_LIVE_MAX_TRACK_HOURS": _normalize_number(
            "POST_LIVE_MAX_TRACK_HOURS", cfg["POST_LIVE_MAX_TRACK_HOURS"], 1, 720, float),
        "POST_LIVE_TOLERANCE_PERCENT": _normalize_number(
            "POST_LIVE_TOLERANCE_PERCENT", cfg["POST_LIVE_TOLERANCE_PERCENT"], 0, 50, float),
        "POST_LIVE_TOLERANCE_SECONDS": _normalize_number(
            "POST_LIVE_TOLERANCE_SECONDS", cfg["POST_LIVE_TOLERANCE_SECONDS"], 0, 3600, float),
        "TWITCASTING_ENCODING_RETRY_MINUTES": _normalize_number(
            "TWITCASTING_ENCODING_RETRY_MINUTES", cfg["TWITCASTING_ENCODING_RETRY_MINUTES"], 1, 1440, float),
        "TWITCASTING_ENCODING_MAX_HOURS": _normalize_number(
            "TWITCASTING_ENCODING_MAX_HOURS", cfg["TWITCASTING_ENCODING_MAX_HOURS"], 0.5, 168, float),
    }


def migrate_legacy_files():
    """舊版把設定檔與紀錄檔放在程式資料夾；新位置沒有、舊位置有時，自動搬到 DATA_DIR。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    moves = [(os.path.join(BASE_DIR, name), os.path.join(DATA_DIR, name)) for name in (
        "discord_yt-dlp.json", "discord_yt-dlp.json.bak", "discord_yt-dlp_post_live.json",
        "discord_yt-dlp_state.json", "processed_ids_dlp.txt")]
    old_log_dir = os.path.join(BASE_DIR, "logs", "discord_yt-dlp")
    new_log_dir = os.path.join(DATA_DIR, "logs")
    if os.path.isdir(old_log_dir):
        moves += [(os.path.join(old_log_dir, n), os.path.join(new_log_dir, n)) for n in os.listdir(old_log_dir)]
    moved = 0
    for src, dst in moves:
        if not os.path.isfile(src):
            continue
        if os.path.exists(dst):
            print(f"[{time.strftime('%H:%M:%S')}] [搬移] 新位置已有 {os.path.basename(dst)}，舊檔保留不動: {src}")
            continue
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            moved += 1
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] [搬移] 無法搬移 {src}: {e}")
    try:
        os.rmdir(old_log_dir)   # 只在已清空時才會成功
    except OSError:
        pass
    if moved:
        print(f"[{time.strftime('%H:%M:%S')}] [搬移] 已將 {moved} 個設定／紀錄檔案搬到 {DATA_DIR}")


migrate_legacy_files()
CONFIG = load_config()
DISCORD_TOKEN = CONFIG["DISCORD_TOKEN"]
LISTEN_CHANNEL_ID = CONFIG["LISTEN_CHANNEL_ID"]
ERROR_MENTION_USER_IDS = CONFIG["ERROR_MENTION_USER_IDS"]
COOKIE_SOURCE_ORDER = CONFIG["COOKIE_SOURCE_ORDER"]   # {平台: [來源, ...]}
PLATFORM_COOKIES = CONFIG["PLATFORM_COOKIES"]
YTDLP_AUTO_UPDATE = CONFIG["YTDLP_AUTO_UPDATE"]
YTDLP_UPDATE_TIME = CONFIG["YTDLP_UPDATE_TIME"]       # (時, 分)
MAX_CONCURRENT_DOWNLOADS = CONFIG["MAX_CONCURRENT_DOWNLOADS"]
LOG_RETENTION_DAYS = CONFIG["LOG_RETENTION_DAYS"]
POST_LIVE_CHECK_INTERVAL_HOURS = CONFIG["POST_LIVE_CHECK_INTERVAL_HOURS"]
POST_LIVE_MAX_TRACK_HOURS = CONFIG["POST_LIVE_MAX_TRACK_HOURS"]
POST_LIVE_TOLERANCE_PERCENT = CONFIG["POST_LIVE_TOLERANCE_PERCENT"]
POST_LIVE_TOLERANCE_SECONDS = CONFIG["POST_LIVE_TOLERANCE_SECONDS"]
TWITCASTING_ENCODING_RETRY_MINUTES = CONFIG["TWITCASTING_ENCODING_RETRY_MINUTES"]
TWITCASTING_ENCODING_MAX_HOURS = CONFIG["TWITCASTING_ENCODING_MAX_HOURS"]


# ================= 路徑與常數 =================
def _abs_path(path):
    """相對路徑以本程式所在資料夾為基準。"""
    path = os.path.expandvars(os.path.expanduser(path))
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)


def resolve_tool(name):
    """依 TOOL_PATHS 設定尋找執行檔；設定的位置找不到時才查系統 PATH。回傳絕對路徑或 None。
    （Windows 的 CreateProcess 不會依 cwd 尋找執行檔，所以一律用絕對路徑啟動）"""
    configured = _abs_path(CONFIG["TOOL_PATHS"][name])
    if os.path.isfile(configured):
        return configured
    found = shutil.which(name)
    if found:
        print(f"[{ts()}] [設定] TOOL_PATHS.{name} 指定的 {configured} 不存在，改用系統 PATH 的 {found}")
    return found


YTDLP_EXE = resolve_tool("yt-dlp")
FFMPEG_PATH = resolve_tool("ffmpeg")
FFPROBE_PATH = resolve_tool("ffprobe")
DENO_PATH = resolve_tool("deno")

if not YTDLP_EXE:
    print(f"[{ts()}] [嚴重錯誤] 找不到 yt-dlp，請確認 TOOL_PATHS.yt-dlp 的設定。")
    sys.exit(1)
if not FFMPEG_PATH:
    print(f"[{ts()}] [嚴重錯誤] 找不到 ffmpeg，請確認 TOOL_PATHS.ffmpeg 的設定。")
    sys.exit(1)

# 明確指定 deno 位置，不依賴工作目錄或 PATH
JS_RUNTIME_ARGS = ["--js-runtimes", f"deno:{DENO_PATH}"] if DENO_PATH else []

# 各平台的 cookies 檔是與其他程式共用的「母片」，本程式只會複製它，絕不讓 yt-dlp 直接讀寫它。
# （yt-dlp 的 --cookies 會在結束時把 cookie jar 寫回同一個檔案，可能讓 cookies 提早劣化或被寫壞）
COOKIE_FILES = {p: _abs_path(v) for p, v in CONFIG["COOKIE_FILES"].items()}

# 每個下載任務各自擁有一份獨立複本，統一放在這個資料夾，任務結束後自動刪除
COOKIE_TMP_DIR = os.path.join(BASE_DIR, "_cookie_tmp")

DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
# 每個下載先在 downloads\_w\隨機碼\ 進行，成功後才移到 downloads；失敗或取消直接刪掉整個工作資料夾
WORK_DIR = os.path.join(DOWNLOAD_DIR, "_w")
CACHE_FILE = os.path.join(DATA_DIR, "processed_ids_dlp.txt")
POST_LIVE_FILE = os.path.join(DATA_DIR, "discord_yt-dlp_post_live.json")
# 程式狀態（目前只記錄 yt-dlp 最後自動更新的日期）
STATE_FILE = os.path.join(DATA_DIR, "discord_yt-dlp_state.json")
# 下載 log 放在 DATA_DIR\logs，本程式只管理這個資料夾
LOG_DIR = os.path.join(DATA_DIR, "logs")

# ===== 腳本監控器心跳檔 =====
MONITOR_HEARTBEAT_FILE = os.path.join(DATA_DIR, "monitor_heartbeat.json")
_monitor_hb_task = None

INFO_TIMEOUT = 45            # 資訊查詢逾時秒數
PROGRESS_PRINT_INTERVAL = 60  # 主控台顯示下載進度的間隔秒數
PROGRESS_LOG_INTERVAL = 10    # log 檔記錄進度行的最短間隔秒數

# ================= 網址偵測規則 =================
YT_REGEX = r'(?:youtube\.com/(?:watch\?(?:[^\s#]*?&)?v=|live/|shorts/|embed/)|youtu\.be/)([\w-]{11})'
BILI_REGEX = r'bilibili\.com/video/(BV[a-zA-Z0-9]+)\S*'
BILI_SHORT_REGEX = r'(?:https?://)?(?:b23\.tv|bili2233\.cn)/[\w-]+'
TWIT_REGEX = r'twitcasting\.tv/([\w-]+)/movie/(\d+)'
TWIT_PWD_REGEX = r'twitcasting\.tv/[\w-]+/movie/\d+\s+([^\s]+)'

YOUTUBE_EXTRACTOR_ARGS = [
    "--extractor-args", "youtube:player_client=default,web_safari;player_js_version=actual"
]

# 畫質：最高解析度優先 → 同解析度比 fps → 編碼 AV1 > VP9 > H.264（yt-dlp 預設編碼排序）
# 音訊優先 m4a(AAC)；全部封裝成 MP4（VP9/AV1 都可直接封裝，不重新編碼）
FORMAT_ARGS = ["-f", "bv*+ba[ext=m4a]/bv*+ba/b", "-S", "res,fps,vcodec"]

_AUTH_ERROR_KEYWORDS = [
    "sign in to confirm", "confirm you're not a bot", "confirm you are not a bot",
    "members-only", "members only", "join this channel",
    "private video", "requires authentication", "http error 403",
]
STOP_EMOJIS = ("⏹️", "⏹")


def _is_auth_error(text: str) -> bool:
    lower = (text or "").lower()
    return any(kw in lower for kw in _AUTH_ERROR_KEYWORDS)


def ytdlp_base():
    """所有 yt-dlp 指令的共同開頭：強制 UTF-8 輸出（避免繁中 Windows 的 cp950 亂碼）、指定 deno。"""
    return [YTDLP_EXE, "--encoding", "utf-8"] + JS_RUNTIME_ARGS


def fmt_duration(sec):
    if sec is None:
        return "未知"
    sec = int(round(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


# ================= Cookies 管理（每個任務一份獨立複本）=================
def init_cookie_tmp_dir():
    """啟動時建立 _cookie_tmp，並清掉上次異常結束遺留的複本。"""
    os.makedirs(COOKIE_TMP_DIR, exist_ok=True)
    removed = 0
    for name in os.listdir(COOKIE_TMP_DIR):
        path = os.path.join(COOKIE_TMP_DIR, name)
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed += 1
        except Exception:
            pass
    if removed:
        print(f"[{ts()}] 已清除 {removed} 個上次遺留的 cookies 暫存複本。")


def make_task_cookie_path(video_id):
    """替一個下載任務產生專屬的 cookies 複本路徑（檔案在實際使用前才建立）。"""
    safe_id = re.sub(r"[^\w-]", "_", str(video_id))[:40]
    return os.path.join(COOKIE_TMP_DIR, f"cookies_{safe_id}_{uuid.uuid4().hex[:8]}.txt")


def refresh_cookie_copy(temp_path, platform):
    """用該平台的 cookies 母片覆蓋任務專屬的複本，讓每次呼叫 yt-dlp 前都是乾淨狀態。"""
    try:
        os.makedirs(COOKIE_TMP_DIR, exist_ok=True)
        shutil.copyfile(COOKIE_FILES[platform], temp_path)
        return True
    except Exception as e:
        print(f"[{ts()}] 無法建立 cookies 暫存複本（{os.path.basename(COOKIE_FILES[platform])}）: {e}")
        return False


def cleanup_cookie_copy(temp_path):
    if not temp_path:
        return
    try:
        if os.path.isfile(temp_path):
            os.remove(temp_path)
    except Exception as e:
        print(f"[{ts()}] 無法刪除 cookies 暫存複本 {os.path.basename(temp_path)}: {e}")


def get_candidate_labels(platform):
    """
    依平台決定 cookies 嘗試順序：
    - PLATFORM_COOKIES 關閉的平台：不使用任何 cookies
    - 啟用的平台：依該平台的 COOKIE_SOURCE_ORDER（cookies 檔不存在時自動略過），最後補上 none 當備援
    標籤格式：none / file:平台 / browser:瀏覽器
    """
    if not PLATFORM_COOKIES.get(platform, False):
        return ["none"]

    labels = []
    for item in COOKIE_SOURCE_ORDER[platform]:
        if item == "cookies.txt":
            if os.path.isfile(COOKIE_FILES[platform]):
                labels.append(f"file:{platform}")
        elif item == "none":
            labels.append("none")
        else:
            labels.append(f"browser:{item}")
    if "none" not in labels:
        labels.append("none")
    return labels


def describe_label(label):
    if label == "none":
        return "不使用 cookies"
    if label.startswith("file:"):
        return f"{os.path.basename(COOKIE_FILES[label[5:]])}（任務專屬複本）"
    if label.startswith("browser:"):
        return f"瀏覽器 {label.split(':', 1)[1]} 的登入資訊"
    return label


def cookie_args_for(label, temp_path):
    """把標籤轉成 yt-dlp 參數；cookies 檔會先重新複製乾淨複本。失敗回傳 None。"""
    if label == "none":
        return []
    if label.startswith("file:"):
        return ["--cookies", temp_path] if refresh_cookie_copy(temp_path, label[5:]) else None
    if label.startswith("browser:"):
        return ["--cookies-from-browser", label.split(":", 1)[1]]
    return []


def log_cookie_usage(platform, label, stderr_text, is_first_choice):
    """在主控台明確印出這個任務使用的 cookies 來源與載入狀態。"""
    fallback = "" if is_first_choice else "（優先來源失效或不可用，已改用此來源）"
    if platform != "youtube" or label == "none":
        print(f"[{ts()}] Cookies: {describe_label(label)}{fallback}")
        return

    loaded = "Found YouTube account cookies" in stderr_text
    premium = "Detected YouTube Premium subscription" in stderr_text
    state = "已載入 YouTube 帳號 cookies" if loaded else "未偵測到 YouTube 帳號 cookies（可能已失效或未登入）"
    extra = "，並偵測到 Premium 登入" if premium else ""
    print(f"[{ts()}] Cookies: {describe_label(label)} -> {state}{extra}{fallback}")


# ================= 快取與狀態管理 =================
def load_processed_ids():
    if not os.path.exists(CACHE_FILE):
        return set()
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())


def save_processed_id(video_id):
    with open(CACHE_FILE, "a", encoding="utf-8") as f:
        f.write(video_id + "\n")


def load_post_live_watch():
    if not os.path.isfile(POST_LIVE_FILE):
        return {}
    try:
        with open(POST_LIVE_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"[{ts()}] 無法讀取 {os.path.basename(POST_LIVE_FILE)}，post_live 追蹤清單將重新開始: {e}")
        return {}


def save_post_live_watch():
    tmp = POST_LIVE_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(post_live_watch, f, ensure_ascii=False, indent=2)
        os.replace(tmp, POST_LIVE_FILE)
    except Exception as e:
        print(f"[{ts()}] 無法儲存 post_live 追蹤清單: {e}")


processed_video_ids = load_processed_ids()
post_live_watch = load_post_live_watch()
active_downloads = set()      # 處理中（含排隊）的影片 key，用來擋重複提交
jobs_by_message = {}          # Discord 訊息 ID -> Job，用來處理 ⏹️
running_jobs = set()          # 保留 asyncio.Task 參考，避免被垃圾回收
active_log_paths = set()      # 使用中的 log 檔，清理時跳過
download_slots = None         # asyncio.Semaphore，on_ready 時建立
ytdlp_gate = None             # asyncio.Event：set 時可以使用 yt-dlp；更新等待／進行中會 clear
ytdlp_idle = None             # asyncio.Event：set 時沒有任何任務在使用 yt-dlp
ytdlp_users = 0
_background_started = False

os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
init_cookie_tmp_dir()

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)


# ================= 下載紀錄 log（每個任務一個檔案）=================
class TaskLog:
    def __init__(self, key, suffix="", secrets=()):
        # secrets：要在 log 中隱藏的字串（例如 TwitCasting 密碼），寫入前一律換成 ******
        self.secrets = [s for s in secrets if s]
        os.makedirs(LOG_DIR, exist_ok=True)
        safe = re.sub(r"[^\w-]", "_", str(key))[:60]
        self.path = os.path.join(LOG_DIR, f"{time.strftime('%Y%m%d-%H%M%S')}_{safe}{suffix}.log")
        active_log_paths.add(self.path)
        try:
            self._f = open(self.path, "a", encoding="utf-8", errors="replace", buffering=1)
        except Exception as e:
            print(f"[{ts()}] 無法建立 log 檔 {self.path}: {e}")
            self._f = None

    def write(self, line):
        if self._f:
            for secret in self.secrets:
                line = str(line).replace(secret, "******")
            try:
                self._f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {line}\n")
            except Exception:
                pass

    def section(self, title):
        self.write(f"========== {title} ==========")

    def close(self):
        if self._f:
            try:
                self._f.close()
            except Exception:
                pass
            self._f = None
        active_log_paths.discard(self.path)


def cleanup_old_logs():
    cutoff = time.time() - LOG_RETENTION_DAYS * 86400
    removed = 0
    try:
        names = os.listdir(LOG_DIR)
    except Exception:
        return
    for name in names:
        path = os.path.join(LOG_DIR, name)
        if path in active_log_paths or not name.endswith(".log"):
            continue
        try:
            if os.path.isfile(path) and os.path.getmtime(path) < cutoff:
                os.remove(path)
                removed += 1
        except Exception:
            pass
    if removed:
        print(f"[{ts()}] 已清理 {removed} 個超過 {LOG_RETENTION_DAYS} 天的下載 log。")


# ================= 下載任務資料結構 =================
class InfoResult:
    def __init__(self, ok=False, title="未知標題", status="", has_chat=False,
                 duration=None, label=None, error=""):
        self.ok = ok
        self.title = title
        self.status = status
        self.has_chat = has_chat
        self.duration = duration
        self.label = label
        self.error = error


class Item:
    """一個實際的下載單位（一支影片或一個分P）。"""
    def __init__(self, key, url, label=""):
        self.key = key
        self.url = url
        self.label = label          # 顯示用，例如 "P2"
        self.info = None
        self.cookie_path = make_task_cookie_path(key)
        self.final_video = None
        self.fail_reason = ""


class Job:
    """一則訊息 = 一個任務（Bilibili 多選分P 時，同一任務內依序下載）。"""
    def __init__(self, platform, items, message, password=None, origin="user"):
        self.platform = platform
        self.items = items
        self.message = message
        self.author_id = message.author.id if message is not None else None
        self.password = password
        self.origin = origin            # "user" / "recheck"
        self.replace = set()            # 成功後要取代舊檔的 key
        self.cancelled = False
        self.cancel_event = asyncio.Event()
        self.process = None
        self.state = "checking"         # checking / encoding_wait / queued / running
        self.in_session = False         # 是否持有 yt-dlp 使用權（自動更新會等它釋放）
        self.last_error = ""            # 下載時 yt-dlp 最後一行 ERROR，用於失敗通知
        self.progress = ""
        self.current = None
        self.log = None
        self.recheck_entry = None
        self.recheck_old_duration = None
        self.recheck_new_duration = None

    def keys(self):
        return [i.key for i in self.items]

    def name(self):
        item = self.current or self.items[0]
        title = item.info.title if item.info and item.info.ok else item.key
        return f"{title}{' ' + item.label if item.label else ''}"


def mention_for(job, error=True):
    """出錯時要 tag 的對象：設定檔有填 ID 就 tag 那些人，否則 tag 貼連結的人。"""
    if error and ERROR_MENTION_USER_IDS:
        return " ".join(f"<@{uid}>" for uid in ERROR_MENTION_USER_IDS)
    if job.author_id:
        return f"<@{job.author_id}>"
    return ""


async def get_listen_channel():
    ch = client.get_channel(LISTEN_CHANNEL_ID)
    if ch is None:
        try:
            ch = await client.fetch_channel(LISTEN_CHANNEL_ID)
        except Exception:
            ch = None
    return ch


async def notify(job, text):
    ch = job.message.channel if job.message is not None else await get_listen_channel()
    if ch is None:
        print(f"[{ts()}] 無法取得頻道，通知未送出: {text}")
        return
    try:
        await ch.send(text)
    except Exception as e:
        print(f"[{ts()}] 通知發送失敗: {e}")


async def add_reaction(msg, emoji):
    if msg is None:
        return
    try:
        await msg.add_reaction(emoji)
    except Exception:
        pass


async def remove_reaction(msg, emoji):
    if msg is None:
        return
    try:
        await msg.remove_reaction(emoji, client.user)
    except Exception:
        pass


# ================= 子行程控制（輸出交給本程式接管，不另開視窗）=================
def _proc_kwargs():
    # Windows：與主控台共用，主控台按 Ctrl+C 或關閉時下載會一起結束
    # 其他系統：獨立行程群組，取消時可整組終止
    return {} if os.name == 'nt' else {"start_new_session": True}


async def kill_process_tree(proc):
    if proc is None or proc.returncode is not None:
        return
    try:
        if os.name == 'nt':
            killer = await asyncio.create_subprocess_exec(
                "taskkill", "/F", "/T", "/PID", str(proc.pid),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            await killer.wait()
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


async def run_capture(job, cmd, timeout):
    """執行查詢類指令並擷取輸出；job 不為 None 時可被 ⏹️ 中斷。"""
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd=BASE_DIR, **_proc_kwargs())
    if job is not None:
        job.process = proc
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        await kill_process_tree(proc)
        try:
            await proc.wait()
        except Exception:
            pass
        raise
    finally:
        if job is not None and job.process is proc:
            job.process = None
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


async def run_ytdlp_stream(job, cmd):
    """
    執行下載指令：輸出全部寫入任務 log，主控台只顯示錯誤與定期進度。
    回傳 (returncode, flags)；flags 可能含 "auth"（登入相關錯誤）、"cookie"（cookies 來源讀取失敗）。
    """
    flags = set()
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        cwd=BASE_DIR, **_proc_kwargs())
    job.process = proc
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    buf = ""
    last_progress_log = 0.0

    def handle(line):
        nonlocal last_progress_log
        s = line.strip()
        if not s:
            return
        is_progress = (s.startswith("[download]") and "%" in s) or s.startswith(("frame=", "size="))
        if is_progress:
            job.progress = s
            now = time.monotonic()
            if now - last_progress_log >= PROGRESS_LOG_INTERVAL:
                job.log.write(s)
                last_progress_log = now
            return
        job.log.write(s)
        if _is_auth_error(s):
            flags.add("auth")
        if s.startswith("ERROR"):
            if "cookie" in s.lower():
                flags.add("cookie")
            job.last_error = s
            print(f"[{ts()}] [{job.current.key if job.current else '?'}] {s[:300]}")

    try:
        while True:
            chunk = await proc.stdout.read(65536)
            if not chunk:
                break
            buf += decoder.decode(chunk)
            # ffmpeg 進度用 \r 更新，一併當成換行處理
            parts = re.split(r"[\r\n]+", buf)
            buf = parts.pop()
            for p in parts:
                handle(p)
        buf += decoder.decode(b"", final=True)
        if buf.strip():
            handle(buf)
        rc = await proc.wait()
        if job.progress:
            job.log.write(job.progress)
    finally:
        if job.process is proc:
            job.process = None
    job.log.write(f"yt-dlp 結束，代碼 {rc}")
    return rc, flags


async def ffprobe_duration(path):
    if not FFPROBE_PATH or not path or not os.path.isfile(path):
        return None
    try:
        rc, out, _ = await run_capture(None, [
            FFPROBE_PATH, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path], 60)
        return float(out.strip().splitlines()[0]) if rc == 0 and out.strip() else None
    except Exception:
        return None


def within_tolerance(actual, expected):
    """誤差同時在百分比與秒數以內才算相符；任一條件超過就要重新下載。"""
    diff = abs(actual - expected)
    return diff <= expected * POST_LIVE_TOLERANCE_PERCENT / 100.0 and diff <= POST_LIVE_TOLERANCE_SECONDS


# ================= 錯誤訊息整理 =================
def short_error(text, limit=200):
    """取最後一行 ERROR，去掉 "ERROR: " 前綴，供主控台與 Discord 顯示。"""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    errs = [l for l in lines if l.startswith("ERROR")] or lines[-1:]
    if not errs:
        return ""
    msg = re.sub(r"^ERROR:\s*", "", errs[-1])
    return msg if len(msg) <= limit else msg[:limit] + "…"


def is_twitcasting_encoding(text):
    """TwitCasting 密碼正確但頁面還沒有影片來源（直播剛結束、錄影編碼中）時，yt-dlp 會回報這個錯誤。"""
    return "failed to get m3u8 playlist" in (text or "").lower()


def explain_info_error(platform, error, password):
    """依 yt-dlp 的錯誤內容判斷原因（不再只要有密碼就說是密碼錯誤）。"""
    low = (error or "").lower()
    if "仍在編碼中" in (error or ""):
        return f"等待超過 {TWITCASTING_ENCODING_MAX_HOURS:g} 小時，錄影仍在編碼中"
    if "protected by a password" in low:
        return "密碼錯誤" if password else "需要密碼（請在網址後空一格接密碼）"
    if platform == "twitcasting" and is_twitcasting_encoding(low):
        return "錄影可能還在編碼中"
    if "join this channel" in low or "members-only" in low or "members only" in low:
        return "需要會員資格，或 cookies 已失效"
    if "private video" in low:
        return "私人影片"
    if "sign in to confirm" in low or "not a bot" in low:
        return "YouTube 要求登入驗證（cookies 失效或 IP 被風控）"
    if "http error 403" in low:
        return "HTTP 403 被拒絕（可能需要登入或 yt-dlp 需要更新）"
    if "video unavailable" in low or "has been removed" in low or "http error 404" in low:
        return "影片不存在或已被刪除"
    if "逾時" in (error or ""):
        return "資訊查詢逾時"
    if platform != "youtube" and not PLATFORM_COOKIES.get(platform):
        return "原因不明（此平台目前不使用 cookies）"
    return "原因不明，可能是私人影片、需要會員或 cookies 已全部失效"


# ================= 資訊查詢 =================
async def query_info(job, item, platform, password, log=None):
    """
    一次 -J 取得標題、直播狀態、聊天室、長度，並依序嘗試各 cookies 來源。
    （舊版分成 --print 與 --list-subs 兩次解析，現在合併成一次，減少對 YouTube 的請求）
    """
    log = log or (job.log if job else None)
    labels = get_candidate_labels(platform)
    last_error = ""

    for idx, label in enumerate(labels):
        if job is not None and job.cancelled:
            break
        cookie_args = cookie_args_for(label, item.cookie_path)
        if cookie_args is None:
            continue

        cmd = ytdlp_base() + ["-J", "--no-playlist", "--ignore-no-formats-error", "--no-warnings"]
        if platform == "youtube":
            # -v 只影響 stderr，用來確認 yt-dlp 是否真的載入了帳號 cookies
            cmd.append("-v")
            cmd.extend(YOUTUBE_EXTRACTOR_ARGS)
        if password:
            cmd.extend(["--video-password", password])
        cmd.extend(cookie_args)
        cmd.append(item.url)

        if log:
            log.section(f"資訊查詢 {item.key}（{describe_label(label)}）")
        try:
            rc, out, err = await run_capture(job, cmd, INFO_TIMEOUT)
        except asyncio.TimeoutError:
            print(f"[{ts()}] 資訊查詢逾時 ({describe_label(label)})")
            last_error = "資訊查詢逾時"
            if log:
                log.write(last_error)
            continue
        except Exception as e:
            print(f"[{ts()}] 資訊檢查發生異常 ({label}): {e}")
            last_error = str(e)
            continue

        if log:
            for line in err.splitlines():
                log.write(line)

        data = None
        try:
            data = json.loads(out) if out.strip() else None
        except ValueError:
            data = None

        if isinstance(data, dict) and (data.get("fulltitle") or data.get("title")):
            status = data.get("live_status") or "not_live"
            subs = data.get("subtitles") or {}
            has_chat = platform == "youtube" and status != "is_upcoming" and "live_chat" in subs
            log_cookie_usage(platform, label, err, idx == 0)
            return InfoResult(ok=True, title=(data.get("fulltitle") or data.get("title")).strip(),
                              status=status, has_chat=has_chat,
                              duration=data.get("duration"), label=label)

        error_lines = [l for l in err.splitlines() if l.startswith("ERROR")]
        last_error = "\n".join(error_lines) or err[-500:]
        low = last_error.lower()
        print(f"[{ts()}] 資訊查詢失敗 ({describe_label(label)}): {short_error(last_error) or '（無錯誤訊息）'}")
        # 與登入無關的錯誤（影片不存在等），換 cookies 也沒用，直接結束
        if not _is_auth_error(low) and ("video unavailable" in low or "incomplete youtube id" in low):
            break

    return InfoResult(ok=False, error=last_error)


# ================= 下載 =================
def _build_download_cmd(platform, url, output_template, status, password, has_chat, cookie_args):
    cmd = ytdlp_base() + FORMAT_ARGS + [
        "--merge-output-format", "mp4",
        "-o", output_template,
        "--newline", "--no-playlist",
        "--no-part", "--fixup", "warn",
        "--ffmpeg-location", FFMPEG_PATH,
        "--retries", "10",
        "--fragment-retries", "10",
        "--retry-sleep", "3",
    ]

    # 只有 TwitCasting 需要 ffmpeg 下載器（解決 Initialization fragment 問題）
    if platform == "twitcasting":
        cmd.extend(["--downloader", "ffmpeg",
                    "--downloader-args", "ffmpeg:-err_detect ignore_err"])

    if platform == "youtube":
        cmd.extend(YOUTUBE_EXTRACTOR_ARGS)

    if has_chat:
        cmd.extend(["--write-subs", "--sub-langs", "live_chat"])

    if status == "is_live":
        cmd.extend(["--live-from-start", "--hls-use-mpegts",
                    "--retries", "20", "--fragment-retries", "20",
                    "--retry-sleep", "fragment:10"])

    if password:
        cmd.extend(["--video-password", password])

    cmd.extend(cookie_args)
    cmd.append(url)
    return cmd


async def remove_dir_retry(path):
    """刪除工作資料夾；被強制終止的行程可能還沒釋放檔案，失敗時稍等重試。"""
    for _ in range(5):
        if not os.path.exists(path):
            return
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path):
            return
        await asyncio.sleep(2)
    print(f"[{ts()}] 無法完全刪除暫存資料夾，請手動處理: {path}")


def _pick_video_file(work, files):
    """工作資料夾中最大的非聊天室檔案即為影片。"""
    candidates = [f for f in files if ".live_chat." not in f and not f.endswith(".json")]
    if not candidates:
        return None
    return max(candidates, key=lambda f: os.path.getsize(os.path.join(work, f)))


async def finalize_item(job, item, work):
    """下載成功：把工作資料夾的檔案移到 downloads。重新下載時，成功後才刪除同 ID 的舊檔。"""
    files = [f for f in os.listdir(work) if os.path.isfile(os.path.join(work, f))]
    video = _pick_video_file(work, files)

    if job.origin == "recheck":
        expected = item.info.duration
        new_d = await ffprobe_duration(os.path.join(work, video)) if video else None
        old_d = job.recheck_old_duration
        job.recheck_new_duration = new_d
        better = (new_d is not None and expected is not None and (
            within_tolerance(new_d, expected) or old_d is None
            or abs(new_d - expected) < abs(old_d - expected)))
        if not better:
            job.log.write(f"新檔長度 {fmt_duration(new_d)} 未比原檔更接近 {fmt_duration(expected)}，保留原檔")
            return "kept_old"

    if item.key in job.replace:
        marker = f"-{item.key}."
        for name in os.listdir(DOWNLOAD_DIR):
            path = os.path.join(DOWNLOAD_DIR, name)
            if marker in name and os.path.isfile(path):
                try:
                    os.remove(path)
                    job.log.write(f"已刪除舊檔: {name}")
                except Exception as e:
                    print(f"[{ts()}] 無法刪除舊檔 {name}: {e}")

    for name in files:
        os.replace(os.path.join(work, name), os.path.join(DOWNLOAD_DIR, name))
        job.log.write(f"完成檔案: {name}")
    item.final_video = os.path.join(DOWNLOAD_DIR, video) if video else None
    return "ok"


async def download_item(job, item):
    """
    依序嘗試 cookies 來源下載：先用查詢成功的來源。
    只有「登入相關錯誤」或「cookies 來源讀取失敗」才換下一個來源；網路等其他錯誤直接判定失敗，
    避免直播錄了幾小時後失敗又從頭重錄。使用者按 ⏹️ 後立刻停止。
    回傳 "ok" / "fail" / "cancel" / "kept_old"。
    """
    labels = get_candidate_labels(job.platform)
    if item.info.label in labels:
        labels.remove(item.info.label)
        labels.insert(0, item.info.label)

    work = os.path.join(WORK_DIR, uuid.uuid4().hex[:8])
    output_template = os.path.join(work, "%(upload_date>%Y-%m-%d)s-%(title)s-%(id)s.%(ext)s")
    job.current = item
    job.progress = ""
    kind = "直播中影片" if item.info.status == "is_live" else "影片"
    print(f"[{ts()}] 開始下載{kind}: {job.name()}")

    result = "fail"
    keep_work = False
    try:
        for idx, label in enumerate(labels):
            if job.cancelled:
                result = "cancel"
                break
            cookie_args = cookie_args_for(label, item.cookie_path)
            if cookie_args is None:
                continue

            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work, exist_ok=True)
            cmd = _build_download_cmd(job.platform, item.url, output_template, item.info.status,
                                      job.password, item.info.has_chat, cookie_args)
            print(f"[{ts()}] 下載使用 Cookies: {describe_label(label)}")
            job.log.section(f"下載 {item.key}（{describe_label(label)}）")
            job.log.write("指令: " + " ".join(cmd))
            try:
                rc, flags = await run_ytdlp_stream(job, cmd)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[{ts()}] yt-dlp 啟動失敗 ({label}): {e}")
                job.log.write(f"yt-dlp 啟動失敗: {e}")
                rc, flags = 1, set()

            if job.cancelled:
                print(f"[{ts()}] 下載已依使用者指示取消: {item.key}")
                result = "cancel"
                break
            if rc == 0:
                result = await finalize_item(job, item, work)
                break

            retry = bool(flags & {"auth", "cookie"}) and idx < len(labels) - 1
            if retry:
                more = "屬於登入或 cookies 問題，嘗試下一個 cookies 來源..."
            elif idx < len(labels) - 1:
                more = "非登入問題，不再更換 cookies 來源。"
            else:
                more = "已無其他來源可嘗試。"
            print(f"[{ts()}] 使用 {describe_label(label)} 下載失敗 (代碼 {rc})，{more}")
            if not retry:
                break
        return result
    except asyncio.CancelledError:
        # 程式關閉（Ctrl+C）時保留工作資料夾，避免直播錄影成果被刪
        keep_work = True
        raise
    finally:
        job.current = item if keep_work else None
        if not keep_work:
            await remove_dir_retry(work)


# ================= 任務排程 =================
async def acquire_slot(job):
    """取得下載名額；名額已滿時排隊（加 ⏳），排隊中按 ⏹️ 可直接移出。回傳 (成功?, 是否有排隊)。"""
    if not download_slots.locked():
        await download_slots.acquire()
        return True, False

    job.state = "queued"
    queued = sum(1 for t in running_jobs if getattr(t, "job", None) and t.job.state == "queued")
    print(f"[{ts()}] 下載名額已滿（{MAX_CONCURRENT_DOWNLOADS}），排隊中（第 {queued} 位）: {job.name()}")
    job.log.write(f"排隊等待下載名額（第 {queued} 位）")
    await add_reaction(job.message, "⏳")

    acq = asyncio.create_task(download_slots.acquire())
    cw = asyncio.create_task(job.cancel_event.wait())
    try:
        await asyncio.wait({acq, cw}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        cw.cancel()
        if not acq.done():
            acq.cancel()
            try:
                await acq
            except asyncio.CancelledError:
                pass
        await remove_reaction(job.message, "⏳")

    got = acq.done() and not acq.cancelled()
    if got and job.cancelled:
        download_slots.release()
        return False, True
    return got, True


async def wait_twitcasting_encoding(job, item):
    """
    TwitCasting 錄影編碼中：每隔一段時間重試資訊查詢，直到取得影片或超過上限。
    等待期間不佔下載名額，也會先釋放 yt-dlp 使用權（不擋自動更新）；按 ⏹️ 可取消。
    回傳最後一次查詢結果（取消時回傳 None）。
    """
    interval = TWITCASTING_ENCODING_RETRY_MINUTES * 60
    deadline = time.time() + TWITCASTING_ENCODING_MAX_HOURS * 3600
    job.state = "encoding_wait"
    await add_reaction(job.message, '🔄')
    await notify(job, f"🔄 {mention_for(job, error=False)} TwitCasting 錄影正在編碼中，"
                      f"將每 {TWITCASTING_ENCODING_RETRY_MINUTES:g} 分鐘自動重試，最多等待 "
                      f"{TWITCASTING_ENCODING_MAX_HOURS:g} 小時。按 ⏹️ 可取消。\n網址：{item.url}")
    print(f"[{ts()}] TwitCasting 錄影編碼中，{TWITCASTING_ENCODING_RETRY_MINUTES:g} 分鐘後重試: {item.key}")
    job.log.write("錄影編碼中，開始定時重試")
    info = None
    attempt = 0
    try:
        while True:
            if job.in_session:
                leave_ytdlp_session()
                job.in_session = False
            try:
                await asyncio.wait_for(job.cancel_event.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass
            if job.cancelled:
                return None
            if not await enter_ytdlp_session(job):
                return None
            job.in_session = True
            attempt += 1
            print(f"[{ts()}] TwitCasting 編碼中重試（第 {attempt} 次）: {item.key}")
            info = await query_info(job, item, job.platform, job.password)
            if job.cancelled:
                return None
            if info.ok or not is_twitcasting_encoding(info.error):
                return info
            if time.time() + interval > deadline:
                info.error = f"ERROR: 等待超過 {TWITCASTING_ENCODING_MAX_HOURS:g} 小時仍在編碼中"
                return info
    finally:
        job.state = "checking"
        await remove_reaction(job.message, '🔄')


async def check_single_item(job, item, allow_encoding_wait=True):
    """單一影片的資訊查詢與狀態判斷；回傳是否繼續下載。"""
    info = await query_info(job, item, job.platform, job.password)
    if (not info.ok and allow_encoding_wait and job.platform == "twitcasting"
            and not job.cancelled and is_twitcasting_encoding(info.error)):
        info = await wait_twitcasting_encoding(job, item) or info
    item.info = info
    if job.cancelled:
        return False
    if not info.ok:
        reason = explain_info_error(job.platform, info.error, job.password)
        detail = short_error(info.error)
        print(f"[{ts()}] 無法取得影片資訊（{reason}）: {item.key}")
        await notify(job, f"⚠️ {mention_for(job)} 無法取得影片資訊：{reason}。\n"
                          + (f"錯誤：`{detail}`\n" if detail else "")
                          + f"網址：{item.url}")
        return False
    if info.status == "is_upcoming":
        await notify(job, f"⏳ {mention_for(job, error=False)} 影片 **「{info.title}」** 目前是待機台，"
                          f"已自動跳過。請等開播後再貼一次！")
        return False
    if info.has_chat:
        await add_reaction(job.message, '💬')
    return True


def start_job(job):
    task = asyncio.create_task(run_job(job))
    task.job = job
    running_jobs.add(task)
    task.add_done_callback(running_jobs.discard)
    if job.message is not None:
        jobs_by_message[job.message.id] = job
    return task


# ================= yt-dlp 使用權（自動更新時暫停新任務）=================
async def enter_ytdlp_session(job=None):
    """取得 yt-dlp 使用權。更新進行或等待中時先等待；等待中按 ⏹️ 會回傳 False。"""
    global ytdlp_users
    if not ytdlp_gate.is_set():
        if job is not None:
            print(f"[{ts()}] yt-dlp 即將更新或更新中，任務稍後開始: {job.name()}")
            job.log.write("等待 yt-dlp 更新完成")
            await add_reaction(job.message, "⏳")
        while not ytdlp_gate.is_set():
            waiters = [asyncio.create_task(ytdlp_gate.wait())]
            if job is not None:
                waiters.append(asyncio.create_task(job.cancel_event.wait()))
            try:
                await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for w in waiters:
                    w.cancel()
            if job is not None and job.cancelled:
                await remove_reaction(job.message, "⏳")
                return False
        if job is not None:
            await remove_reaction(job.message, "⏳")
    ytdlp_users += 1
    ytdlp_idle.clear()
    return True


def leave_ytdlp_session():
    global ytdlp_users
    ytdlp_users = max(0, ytdlp_users - 1)
    if ytdlp_users == 0:
        ytdlp_idle.set()


async def _on_early_cancel(job):
    """開始下載前就被取消（查詢中或排隊中）。"""
    if job.origin == "recheck":
        await report_recheck(job, [])
    else:
        await add_reaction(job.message, '🛑')


async def run_job(job):
    msg = job.message
    slot = False
    results = []
    first = job.items[0]
    log_key = first.key if len(job.items) == 1 else f"{first.key.split('_p')[0]}_{len(job.items)}P"
    job.log = TaskLog(log_key, "_recheck" if job.origin == "recheck" else "",
                      secrets=[job.password] if job.password else ())
    job.log.write(f"平台: {PLATFORM_NAMES[job.platform]}，來源: {job.origin}，項目: {', '.join(job.keys())}")
    try:
        await add_reaction(msg, '⏹️')

        if not await enter_ytdlp_session(job):
            await _on_early_cancel(job)
            return
        job.in_session = True

        # 單一影片先查資訊：待機台或查不到可以立刻回覆，不佔下載名額
        if len(job.items) == 1 and first.info is None:
            if not await check_single_item(job, first):
                if job.cancelled:
                    await _on_early_cancel(job)
                return

        if job.cancelled:
            await _on_early_cancel(job)
            return

        slot, waited = await acquire_slot(job)
        if not slot:
            print(f"[{ts()}] 已從佇列移除: {job.name()}")
            await _on_early_cancel(job)
            return
        job.state = "running"

        # 排隊後狀態可能改變（例如直播已結束），重新查詢
        if waited and len(job.items) == 1:
            # 已佔用下載名額，不在這裡進入編碼等待，避免長時間卡住名額
            if not await check_single_item(job, first, allow_encoding_wait=False):
                if job.cancelled:
                    await _on_early_cancel(job)
                return

        await add_reaction(msg, '⬇️')
        for item in job.items:
            if job.cancelled:
                break
            if item.info is None or (waited and len(job.items) > 1):
                job.current = item
                item.info = await query_info(job, item, job.platform, job.password)
                if job.cancelled:
                    break
                if not item.info.ok:
                    item.fail_reason = f"無法取得影片資訊（{explain_info_error(job.platform, item.info.error, job.password)}）"
                    results.append((item, "fail"))
                    continue
            r = await download_item(job, item)
            if r == "fail" and not item.fail_reason:
                item.fail_reason = "下載失敗"
            results.append((item, r))
            if r == "ok":
                print(f"[{ts()}] 下載成功: {item.info.title} {item.label}".rstrip())
                if item.key not in processed_video_ids:
                    processed_video_ids.add(item.key)
                    save_processed_id(item.key)
                if (job.origin == "user" and job.platform == "youtube"
                        and item.info.status == "post_live" and item.final_video):
                    add_post_live_entry(job, item)

        await remove_reaction(msg, '⬇️')
        if job.origin == "recheck":
            await report_recheck(job, results)
        else:
            await report_results(job, results)

    finally:
        if slot:
            download_slots.release()
        if job.in_session:
            leave_ytdlp_session()
            job.in_session = False
        await remove_reaction(msg, '⬇️')
        await remove_reaction(msg, '⏹️')
        for item in job.items:
            cleanup_cookie_copy(item.cookie_path)
        for k in job.keys():
            active_downloads.discard(k)
        if msg is not None and jobs_by_message.get(msg.id) is job:
            jobs_by_message.pop(msg.id, None)
        job.log.close()


async def report_results(job, results):
    msg = job.message
    oks = [i for i, r in results if r == "ok"]
    fails = [i for i, r in results if r == "fail"]
    no_cookie = get_candidate_labels(job.platform) == ["none"]
    hint = "已清空暫存檔，請稍後重試。" if no_cookie else "已嘗試可用的 cookies 來源，已清空暫存檔，請確認 cookies 或稍後重試。"

    if job.cancelled:
        print(f"[{ts()}] 下載已被使用者取消: {job.name()}")
        await add_reaction(msg, '🛑')
        if len(job.items) > 1 and oks:
            await notify(job, f"🛑 已取消，取消前已完成：{'、'.join(i.label for i in oks)}")
        return

    if len(job.items) == 1:
        item = job.items[0]
        if oks:
            await add_reaction(msg, '✅')
        else:
            print(f"[{ts()}] 下載中斷或失敗: {job.name()}")
            await add_reaction(msg, '❌')
            title = item.info.title if item.info and item.info.ok else item.key
            detail = short_error(job.last_error)
            await notify(job, f"⚠️ {mention_for(job)} **「{title}」** 下載失敗。{hint}\n"
                              + (f"錯誤：`{detail}`\n" if detail else "")
                              + f"網址：{item.url}")
        return

    # 多個分P
    if not fails:
        await add_reaction(msg, '✅')
        return
    await add_reaction(msg, '⚠️' if oks else '❌')
    lines = [f"- {i.label}：{i.fail_reason}" for i in fails]
    done = f"\n成功：{'、'.join(i.label for i in oks)}" if oks else ""
    await notify(job, f"⚠️ {mention_for(job)} 部分分P下載失敗（{len(fails)}/{len(job.items)}）。{hint}\n"
                      + "\n".join(lines) + done + f"\n網址：{job.items[0].url.split('?')[0]}")


# ================= post_live 複查 =================
def add_post_live_entry(job, item):
    now = time.time()
    post_live_watch[item.key] = {
        "key": item.key,
        "url": item.url,
        "title": item.info.title,
        "file": item.final_video,
        "message_id": job.message.id if job.message is not None else None,
        "author_id": job.author_id,
        "added": now,
        "last_check": now,
    }
    save_post_live_watch()
    print(f"[{ts()}] 「{item.info.title}」為 post_live，已加入複查清單（每 {POST_LIVE_CHECK_INTERVAL_HOURS:g} 小時檢查）。")
    asyncio.create_task(add_reaction(job.message, '🔍'))


async def _fetch_entry_message(entry):
    if not entry.get("message_id"):
        return None
    ch = await get_listen_channel()
    if ch is None:
        return None
    try:
        return await ch.fetch_message(entry["message_id"])
    except Exception:
        return None


async def finish_post_live_entry(entry, text=None, mention=True):
    """結束追蹤：移出清單、移除 🔍，必要時發送通知。"""
    post_live_watch.pop(entry["key"], None)
    save_post_live_watch()
    msg = await _fetch_entry_message(entry)
    await remove_reaction(msg, '🔍')
    if text:
        ch = await get_listen_channel()
        if ch is not None:
            who = ""
            if mention:
                who = (" ".join(f"<@{u}>" for u in ERROR_MENTION_USER_IDS)
                       or (f"<@{entry['author_id']}>" if entry.get("author_id") else ""))
            try:
                await ch.send(f"{text.replace('{who}', who)}\n網址：{entry['url']}")
            except Exception as e:
                print(f"[{ts()}] 通知發送失敗: {e}")


async def recheck_entry(entry):
    key = entry["key"]
    title = entry.get("title", key)
    age_h = (time.time() - entry.get("added", time.time())) / 3600
    item = Item(key, entry["url"])
    log = TaskLog(key, "_recheck")
    await enter_ytdlp_session()
    try:
        log.write(f"post_live 複查：{title}（已追蹤 {age_h:.1f} 小時）")
        try:
            info = await query_info(None, item, "youtube", None, log=log)
        finally:
            leave_ytdlp_session()
        entry["last_check"] = time.time()
        save_post_live_watch()

        if not info.ok:
            low = info.error.lower()
            if "private video" in low or "video unavailable" in low:
                log.write("影片已變成私人或無法觀看，停止追蹤")
                await finish_post_live_entry(
                    entry, f"⚠️ {{who}} **「{title}」** 已變成 Private video 或 Video unavailable，"
                           f"停止 post_live 複查（保留目前的檔案）。")
            elif age_h >= POST_LIVE_MAX_TRACK_HOURS:
                await finish_post_live_entry(
                    entry, f"⚠️ {{who}} **「{title}」** 追蹤超過 {POST_LIVE_MAX_TRACK_HOURS:g} 小時仍無法查詢，停止複查。")
            else:
                print(f"[{ts()}] post_live 複查查詢失敗，下次再試: {title}")
            return

        if info.status in ("post_live", "is_live"):
            if age_h >= POST_LIVE_MAX_TRACK_HOURS:
                await finish_post_live_entry(
                    entry, f"⚠️ {{who}} **「{title}」** 超過 {POST_LIVE_MAX_TRACK_HOURS:g} 小時仍未轉為 was_live，停止複查。")
            else:
                print(f"[{ts()}] post_live 複查：「{title}」仍是 {info.status}，{POST_LIVE_CHECK_INTERVAL_HOURS:g} 小時後再檢查。")
            return

        local = entry.get("file")
        if not local or not os.path.isfile(local):
            await finish_post_live_entry(
                entry, f"⚠️ {{who}} **「{title}」** 已轉為 {info.status}，但找不到原檔（可能已搬移），停止複查。")
            return
        if not FFPROBE_PATH:
            await finish_post_live_entry(
                entry, f"⚠️ {{who}} 找不到 ffprobe，無法比對 **「{title}」** 的長度，停止複查。")
            return

        expected = info.duration
        actual = await ffprobe_duration(local)
        log.write(f"長度比對：本機 {fmt_duration(actual)} / YouTube {fmt_duration(expected)}")
        if expected is None or actual is None:
            if age_h >= POST_LIVE_MAX_TRACK_HOURS:
                await finish_post_live_entry(
                    entry, f"⚠️ {{who}} **「{title}」** 無法取得長度資訊，停止複查。")
            return

        if within_tolerance(actual, expected):
            print(f"[{ts()}] post_live 複查完成：「{title}」長度相符（{fmt_duration(actual)}），停止追蹤。")
            await finish_post_live_entry(entry)
            return

        # 長度不符：重新下載，新檔成功才取代舊檔
        if key in active_downloads:
            return
        print(f"[{ts()}] post_live 複查：「{title}」長度不符（本機 {fmt_duration(actual)} / "
              f"YouTube {fmt_duration(expected)}），開始重新下載。")
        msg = await _fetch_entry_message(entry)
        new_item = Item(key, entry["url"])
        new_item.info = info
        job = Job("youtube", [new_item], msg, origin="recheck")
        job.author_id = entry.get("author_id")
        job.replace = {key}
        job.recheck_entry = entry
        job.recheck_old_duration = actual
        active_downloads.add(key)
        await notify(job, f"🔍 {mention_for(job)} **「{title}」** 已轉為 {info.status}，但長度不符"
                          f"（本機 {fmt_duration(actual)} / YouTube {fmt_duration(expected)}），開始重新下載。")
        start_job(job)
    finally:
        cleanup_cookie_copy(item.cookie_path)
        log.close()


async def report_recheck(job, results):
    entry = job.recheck_entry
    item = job.items[0]
    title = item.info.title
    r = results[0][1] if results else ("cancel" if job.cancelled else "fail")
    exp = fmt_duration(item.info.duration)
    if r == "ok":
        text = (f"✅ {{who}} **「{title}」** 已重新下載並取代舊檔"
                f"（原檔 {fmt_duration(job.recheck_old_duration)} → 新檔 {fmt_duration(job.recheck_new_duration)}，YouTube {exp}）。")
    elif r == "kept_old":
        text = (f"⚠️ {{who}} **「{title}」** 重新下載後長度仍不符（新檔 {fmt_duration(job.recheck_new_duration)}，"
                f"YouTube {exp}），且沒有比原檔更接近，已保留原檔。")
    elif r == "cancel" or job.cancelled:
        text = f"🛑 {{who}} 已取消 **「{title}」** 的重新下載，保留原檔。"
    else:
        text = f"❌ {{who}} **「{title}」** 重新下載失敗，已保留原檔。"
    print(f"[{ts()}] post_live 重新下載結果（{r}）: {title}")
    await finish_post_live_entry(entry, text)


# ================= 背景工作 =================
async def post_live_loop():
    await client.wait_until_ready()
    while True:
        try:
            now = time.time()
            for entry in list(post_live_watch.values()):
                if entry.get("key") in active_downloads:
                    continue
                if now - entry.get("last_check", 0) >= POST_LIVE_CHECK_INTERVAL_HOURS * 3600:
                    await recheck_entry(entry)
        except Exception as e:
            print(f"[{ts()}] post_live 複查發生錯誤: {e}")
        await asyncio.sleep(600)


async def log_cleanup_loop():
    """啟動時清一次，之後每天 00:00（日期改變時）清理超過保留天數的 log。
    用日期判斷而非長時間 sleep，電腦睡眠喚醒後也會補做。"""
    await asyncio.to_thread(cleanup_old_logs)
    last_date = datetime.date.today()
    while True:
        await asyncio.sleep(60)
        today = datetime.date.today()
        if today != last_date:
            last_date = today
            await asyncio.to_thread(cleanup_old_logs)


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        print(f"[{ts()}] 無法儲存程式狀態: {e}")


async def get_ytdlp_version():
    try:
        rc, out, _ = await run_capture(None, [YTDLP_EXE, "--version"], 30)
        return out.strip() if rc == 0 and out.strip() else None
    except Exception:
        return None


async def run_ytdlp_update():
    """暫停新任務 → 等目前使用 yt-dlp 的任務全部結束 → yt-dlp -U → 恢復。版本有變或失敗才通知 Discord。"""
    ytdlp_gate.clear()
    log = None
    try:
        if ytdlp_users:
            print(f"[{ts()}] 到了 yt-dlp 更新時間，等待 {ytdlp_users} 個進行中的任務結束（新任務會先等待）...")
        await ytdlp_idle.wait()
        log = TaskLog("yt-dlp", "_update")
        old = await get_ytdlp_version()
        print(f"[{ts()}] 檢查 yt-dlp 更新（目前版本 {old or '未知'}）...")
        log.write(f"目前版本: {old}")
        error = ""
        try:
            rc, out, err = await run_capture(None, [YTDLP_EXE, "-U"], 300)
            for line in (out + "\n" + err).splitlines():
                if line.strip():
                    log.write(line)
            if rc != 0:
                error = (err.strip() or out.strip())[-300:] or f"代碼 {rc}"
        except asyncio.TimeoutError:
            error = "更新逾時"
        except Exception as e:
            error = str(e)
        new = await get_ytdlp_version()
        log.write(f"更新後版本: {new}")

        ch = await get_listen_channel()
        mention = " ".join(f"<@{u}>" for u in ERROR_MENTION_USER_IDS)
        if error or new is None:
            print(f"[{ts()}] yt-dlp 更新失敗: {error or '無法取得版本'}")
            text = f"⚠️ {mention} yt-dlp 自動更新失敗：{error or '更新後無法取得版本'}".replace("  ", " ")
        elif new != old:
            print(f"[{ts()}] yt-dlp 已更新: {old} → {new}")
            text = f"🔄 yt-dlp 已自動更新：{old} → {new}"
        else:
            print(f"[{ts()}] yt-dlp 已是最新版本（{new}）。")
            text = None
        if text and ch is not None:
            try:
                await ch.send(text)
            except Exception as e:
                print(f"[{ts()}] 通知發送失敗: {e}")
    finally:
        if log:
            log.close()
        ytdlp_gate.set()


async def ytdlp_update_loop():
    """每天指定時間檢查一次；電腦在那個時間關機或睡眠時，開機／喚醒後當天補做一次。"""
    await client.wait_until_ready()
    state = load_state()
    while True:
        now = datetime.datetime.now()
        due = now.replace(hour=YTDLP_UPDATE_TIME[0], minute=YTDLP_UPDATE_TIME[1], second=0, microsecond=0)
        today = now.date().isoformat()
        if now >= due and state.get("last_ytdlp_update") != today:
            state["last_ytdlp_update"] = today
            save_state(state)
            try:
                await run_ytdlp_update()
            except Exception as e:
                print(f"[{ts()}] yt-dlp 自動更新發生錯誤: {e}")
        await asyncio.sleep(30)


async def progress_loop():
    while True:
        await asyncio.sleep(PROGRESS_PRINT_INTERVAL)
        for task in list(running_jobs):
            job = getattr(task, "job", None)
            if job and job.state == "running" and job.progress and job.current:
                print(f"[{ts()}] 進度 {job.current.key}{(' ' + job.current.label) if job.current.label else ''}: "
                      f"{job.progress[:150]}")


# ================= 輔助功能 =================
def get_video_url(platform, url_path):
    if platform == "youtube":
        return f"https://www.youtube.com/watch?v={url_path}"
    elif platform == "bilibili":
        return f"https://www.bilibili.com/video/{url_path}"
    elif platform == "twitcasting":
        return f"https://twitcasting.tv/{url_path}"
    return ""


def parse_message_url(content):
    """找出訊息中「第一個」支援的網址（一則訊息只處理一個下載）。"""
    candidates = []
    m = re.search(YT_REGEX, content)
    if m:
        candidates.append((m.start(), {"platform": "youtube", "id": m.group(1)}))
    m = re.search(BILI_REGEX, content)
    if m:
        p = re.search(r'[?&]p=(\d+)', m.group(0))
        candidates.append((m.start(), {"platform": "bilibili", "id": m.group(1),
                                       "p": int(p.group(1)) if p else None}))
    m = re.search(BILI_SHORT_REGEX, content)
    if m:
        url = m.group(0) if m.group(0).startswith("http") else "https://" + m.group(0)
        candidates.append((m.start(), {"platform": "bilibili", "short": url}))
    m = re.search(TWIT_REGEX, content)
    if m:
        pwd = re.search(TWIT_PWD_REGEX, content)
        candidates.append((m.start(), {"platform": "twitcasting", "id": m.group(2),
                                       "path": f"{m.group(1)}/movie/{m.group(2)}",
                                       "password": pwd.group(1) if pwd else None}))
    if not candidates:
        return None
    return min(candidates, key=lambda c: c[0])[1]


def _resolve_short_url(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.geturl()


def parse_part_selection(text, count):
    """
    解析分P選擇：1、1~3、1/2/3、all（不分大小寫），也接受全形字元與 1~3/5 的組合。
    回傳 (分P清單, 錯誤訊息)；不是選擇格式時回傳 (None, None)。
    """
    t = unicodedata.normalize("NFKC", text).strip().lower().replace(" ", "")
    if t == "all":
        return list(range(1, count + 1)), None
    t = t.replace("～", "~").replace("-", "~").replace(",", "/").replace("、", "/")
    if not re.fullmatch(r"\d+(~\d+)?(/\d+(~\d+)?)*", t):
        return None, None
    result = set()
    for seg in t.split("/"):
        if "~" in seg:
            a, b = map(int, seg.split("~"))
            if a > b:
                a, b = b, a
            nums = range(a, b + 1)
        else:
            nums = [int(seg)]
        for n in nums:
            if n < 1 or n > count:
                return None, f"分P {n} 不存在（共 {count}P）"
            result.add(n)
    return sorted(result), None


async def query_bilibili_parts(bv):
    """回傳 (分P數, 各分P標題)；查詢失敗回傳 (None, [])。"""
    url = f"https://www.bilibili.com/video/{bv}"
    item = Item(bv, url)
    data = None
    await enter_ytdlp_session()
    try:
        for label in get_candidate_labels("bilibili"):
            cookie_args = cookie_args_for(label, item.cookie_path)
            if cookie_args is None:
                continue
            cmd = ytdlp_base() + ["-J", "--flat-playlist", "--no-warnings"] + cookie_args + [url]
            try:
                rc, out, _ = await run_capture(None, cmd, INFO_TIMEOUT)
                data = json.loads(out) if out.strip() else None
            except Exception as e:
                print(f"[{ts()}] Bilibili 分P查詢失敗 ({describe_label(label)}): {e}")
                data = None
            if isinstance(data, dict):
                break
    finally:
        leave_ytdlp_session()
        cleanup_cookie_copy(item.cookie_path)
    if not isinstance(data, dict):
        return None, []
    if data.get("_type") == "playlist":
        entries = [e for e in (data.get("entries") or []) if e]
        return len(entries), [e.get("title") or "" for e in entries]
    return 1, [data.get("title") or ""]


async def build_bilibili_items(message, parsed):
    if parsed.get("short"):
        try:
            final = await asyncio.to_thread(_resolve_short_url, parsed["short"])
        except Exception as e:
            await message.channel.send(f"⚠️ {message.author.mention} 無法解析短網址：{e}")
            return None
        m = re.search(BILI_REGEX, final)
        if not m:
            await message.channel.send(f"⚠️ {message.author.mention} 短網址不是 Bilibili 影片：{final}")
            return None
        p = re.search(r'[?&]p=(\d+)', m.group(0))
        parsed = {"platform": "bilibili", "id": m.group(1), "p": int(p.group(1)) if p else None}

    bv, p = parsed["id"], parsed.get("p")
    base = f"https://www.bilibili.com/video/{bv}"
    count, titles = await query_bilibili_parts(bv)

    if count is None:
        # 查不到分P資訊時照網址處理，交給後續的資訊查詢判斷
        if p and p > 1:
            return [Item(f"{bv}_p{p}", f"{base}?p={p}", f"P{p}")]
        return [Item(bv, base)]
    if count <= 1:
        return [Item(bv, base)]
    if p:
        if p > count:
            await message.channel.send(f"⚠️ {message.author.mention} 這部影片只有 {count}P，沒有 P{p}。")
            return None
        return [Item(f"{bv}_p{p}", f"{base}?p={p}", f"P{p}")]

    # 多P且網址沒指定：詢問要下載哪些
    lines = []
    for i, t in enumerate(titles[:25], 1):
        lines.append(f"`P{i}` {t[:40]}")
    if count > 25:
        lines.append(f"…共 {count}P")
    ask = await message.channel.send(
        f"📑 {message.author.mention} 這部影片有 **{count}P**，請在 **120 秒內** 回覆要下載的分P：\n"
        f"單一 `1`、範圍 `1~3`、多選 `1/2/3`、全部 `all`，輸入 `0` 取消。\n" + "\n".join(lines))

    deadline = time.monotonic() + 120

    def check(m):
        return m.author == message.author and m.channel == message.channel

    while True:
        remain = deadline - time.monotonic()
        if remain <= 0:
            await ask.edit(content="🕒 操作逾時，已取消下載。")
            return None
        try:
            reply = await client.wait_for('message', timeout=remain, check=check)
        except asyncio.TimeoutError:
            await ask.edit(content="🕒 操作逾時，已取消下載。")
            return None
        text = reply.content.strip()
        if text in ("0", "取消", "cancel"):
            await ask.edit(content="🛑 已取消下載。")
            return None
        nums, err = parse_part_selection(text, count)
        if nums:
            await ask.edit(content=f"▶️ 已選擇 {len(nums)}P：{'、'.join(f'P{n}' for n in nums)}")
            return [Item(f"{bv}_p{n}", f"{base}?p={n}", f"P{n}") for n in nums]
        await message.channel.send(f"⚠️ {err or '格式不正確'}，請重新輸入（例如 `1`、`1~3`、`1/2/3`、`all`）。")


async def confirm_redownload(message, items):
    """已下載過的影片先詢問；回傳 (要下載的項目, 需要取代舊檔的 key)，取消時回傳 (None, None)。"""
    done = [i for i in items if i.key in processed_video_ids]
    if not done:
        return items, set()

    if len(items) == 1:
        text = (f"🔄 {message.author.mention} 這部影片過去已經成功下載過。確定要再下載一次嗎？\n"
                f"請在 **60秒內** 點擊 ✅ 確定，或 ❌ 取消。")
    else:
        skip = "取消" if len(done) == len(items) else "略過已下載的分P"
        text = (f"🔄 {message.author.mention} {'、'.join(i.label for i in done)} 過去已經成功下載過。\n"
                f"請在 **60秒內** 點擊 ✅ 全部重新下載，或 ❌ {skip}。")
    ask_msg = await message.channel.send(text)
    await ask_msg.add_reaction('✅')
    await ask_msg.add_reaction('❌')

    def check(payload):
        return (payload.message_id == ask_msg.id and payload.user_id == message.author.id
                and str(payload.emoji) in ('✅', '❌'))

    try:
        payload = await client.wait_for('raw_reaction_add', timeout=60.0, check=check)
    except asyncio.TimeoutError:
        await ask_msg.edit(content="🕒 操作逾時，取消重新下載。")
        return None, None

    if str(payload.emoji) == '❌':
        rest = [i for i in items if i.key not in processed_video_ids]
        if not rest:
            await ask_msg.edit(content="🛑 已取消重新下載。")
            return None, None
        await ask_msg.edit(content=f"▶️ 略過已下載的分P，下載：{'、'.join(i.label for i in rest)}")
        return rest, set()
    await ask_msg.edit(content="▶️ 已確認！正在為你分析影片...")
    return items, {i.key for i in done}


async def request_cancel(job):
    if job.cancelled:
        return
    job.cancelled = True
    job.cancel_event.set()
    print(f"[{ts()}] 收到取消指令！正在終止: {job.name()}")
    if job.log:
        job.log.write("使用者按下 ⏹️ 取消")
    await kill_process_tree(job.process)


# ================= 腳本監控器心跳檔 =================
async def _monitor_heartbeat_loop():
    """每 30 秒寫一次心跳檔。必須跑在 Discord Bot 的事件迴圈裡：事件迴圈卡住時心跳會停，監控器才能偵測到卡死。"""
    while True:
        try:
            data = {"ts": time.time(), "pid": os.getpid(),
                    "discord_connected": bool(client.is_ready() and not client.is_closed())}
            os.makedirs(os.path.dirname(MONITOR_HEARTBEAT_FILE), exist_ok=True)
            tmp = MONITOR_HEARTBEAT_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, MONITOR_HEARTBEAT_FILE)
        except Exception:
            pass
        await asyncio.sleep(30)


def start_monitor_heartbeat():
    """在 on_ready 呼叫；只啟動一次，task 已結束時才重新建立。"""
    global _monitor_hb_task
    if _monitor_hb_task is None or _monitor_hb_task.done():
        _monitor_hb_task = asyncio.get_running_loop().create_task(_monitor_heartbeat_loop())


# ================= Discord 事件 =================
@client.event
async def on_ready():
    global download_slots, ytdlp_gate, ytdlp_idle, _background_started
    start_monitor_heartbeat()
    print('=========================================')
    print('=== Discord yt-dlp 自動下載機器人已上線 ===')
    print('=========================================')
    print(f'已載入 {len(processed_video_ids)} 筆歷史下載紀錄。')
    print(f'設定檔: {os.path.basename(CONFIG_FILE)}')
    print(f'yt-dlp: {YTDLP_EXE}')
    print(f'ffmpeg: {FFMPEG_PATH}')
    print(f'ffprobe: {FFPROBE_PATH or "未找到（post_live 長度比對無法使用）"}')
    print(f'deno: {DENO_PATH or "未找到（YouTube JS 挑戰可能失敗）"}')
    for p in PLATFORMS:
        if PLATFORM_COOKIES[p]:
            f = COOKIE_FILES[p]
            print(f'{PLATFORM_NAMES[p]} cookies: {" -> ".join(COOKIE_SOURCE_ORDER[p]) or "（無）"}（最後自動備援 none）；'
                  f'cookies 檔 {os.path.basename(f)} {"已偵測到" if os.path.isfile(f) else "未找到"}')
        else:
            print(f'{PLATFORM_NAMES[p]} cookies: 不使用')
    if YTDLP_AUTO_UPDATE:
        print(f'yt-dlp 自動更新: 每天 {YTDLP_UPDATE_TIME[0]:02d}:{YTDLP_UPDATE_TIME[1]:02d}')
    else:
        print('yt-dlp 自動更新: 關閉')
    print(f'同時下載上限: {MAX_CONCURRENT_DOWNLOADS}')
    print(f'下載 log: {LOG_DIR}（保留 {LOG_RETENTION_DAYS} 天）')
    print(f'post_live 複查: 每 {POST_LIVE_CHECK_INTERVAL_HOURS:g} 小時，最長 {POST_LIVE_MAX_TRACK_HOURS:g} 小時，'
          f'誤差超過 {POST_LIVE_TOLERANCE_PERCENT:g}% 或 {POST_LIVE_TOLERANCE_SECONDS:g} 秒即重新下載；目前追蹤 {len(post_live_watch)} 部')
    print(f'TwitCasting 編碼中: 每 {TWITCASTING_ENCODING_RETRY_MINUTES:g} 分鐘重試，最多 {TWITCASTING_ENCODING_MAX_HOURS:g} 小時')
    mention_desc = ", ".join(str(i) for i in ERROR_MENTION_USER_IDS) or "貼連結的人"
    print(f'出錯時 tag: {mention_desc}')
    leftovers = [d for d in os.listdir(WORK_DIR) if os.path.isdir(os.path.join(WORK_DIR, d))]
    if leftovers:
        print(f'⚠ 發現 {len(leftovers)} 個上次未完成的下載工作資料夾，位於 {WORK_DIR}，請確認後自行刪除。')
    print(f'正在監聽頻道 ID: {LISTEN_CHANNEL_ID}\n')

    if not _background_started:
        _background_started = True
        download_slots = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)
        ytdlp_gate = asyncio.Event()
        ytdlp_gate.set()
        ytdlp_idle = asyncio.Event()
        ytdlp_idle.set()
        loops = [post_live_loop(), log_cleanup_loop(), progress_loop()]
        if YTDLP_AUTO_UPDATE:
            loops.append(ytdlp_update_loop())
        for coro in loops:
            t = asyncio.create_task(coro)
            running_jobs.add(t)
            t.add_done_callback(running_jobs.discard)


@client.event
async def on_raw_reaction_add(payload):
    if client.user and payload.user_id == client.user.id:
        return
    if str(payload.emoji) not in STOP_EMOJIS:
        return
    job = jobs_by_message.get(payload.message_id)
    if job is not None:
        await request_cancel(job)


@client.event
async def on_message(message):
    if message.author == client.user:
        return
    if message.channel.id != LISTEN_CHANNEL_ID:
        return
    if download_slots is None:
        return

    parsed = parse_message_url(message.content)
    if not parsed:
        return
    platform = parsed["platform"]
    reserved = []

    try:
        password = None
        if platform == "youtube":
            items = [Item(parsed["id"], get_video_url("youtube", parsed["id"]))]
        elif platform == "twitcasting":
            items = [Item(parsed["id"], get_video_url("twitcasting", parsed["path"]))]
            password = parsed["password"]
        else:
            items = await build_bilibili_items(message, parsed)
            if not items:
                return

        if any(i.key in active_downloads for i in items):
            await message.channel.send("⏳ 該影片正在處理或下載中，請勿重複提交...")
            return
        reserved = [i.key for i in items]
        active_downloads.update(reserved)

        items, replace = await confirm_redownload(message, items)
        if not items:
            return

        pwd_msg = " (偵測到密碼)" if password else ""
        desc = items[0].key if len(items) == 1 else f"{items[0].key.split('_p')[0]}（{len(items)}P）"
        print(f"\n[{ts()}] 收到新網址 ({PLATFORM_NAMES[platform]}): {desc}{pwd_msg}，準備處理...")

        job = Job(platform, items, message, password)
        job.replace = replace
        # 略過的分P要釋放
        for k in set(reserved) - set(job.keys()):
            active_downloads.discard(k)
        reserved = []       # 之後由 run_job 負責釋放
        start_job(job)

    except Exception as e:
        print(f"[{ts()}] 處理過程發生錯誤: {e}")
    finally:
        for k in reserved:
            active_downloads.discard(k)


if __name__ == "__main__":
    try:
        client.run(DISCORD_TOKEN, log_level=logging.WARNING)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"[{ts()}] [嚴重錯誤] 機器人無法啟動: {e}")
