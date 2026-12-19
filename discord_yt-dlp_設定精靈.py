"""
discord_yt-dlp 設定精靈
放在 discord_yt-dlp.py 同一個資料夾執行，用選單修改 discord_yt-dlp.json。
存檔前會把舊檔備份成 discord_yt-dlp.json.bak；存檔時會自動加上中文註解（// 註解）。
修改後需重新啟動機器人才會生效。
"""
import json
import os
import re
import sys
import getpass
import shutil
import time

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 設定檔與紀錄檔統一放在 <程式資料夾>\discord_yt-dlp（與 discord_yt-dlp.py 一致）
DATA_DIR = os.path.join(BASE_DIR, "discord_yt-dlp")
CONFIG_FILE = os.path.join(DATA_DIR, "discord_yt-dlp.json")

_EXE = ".exe" if os.name == "nt" else ""

# 與 discord_yt-dlp.py 的 DEFAULT_CONFIG 保持一致
DEFAULT_CONFIG = {
    "DISCORD_TOKEN": "YOUR_DISCORD_TOKEN_HERE",
    "LISTEN_CHANNEL_ID": 0,
    "ERROR_MENTION_USER_IDS": [],
    "TOOL_PATHS": {"yt-dlp": f"yt-dlp{_EXE}", "ffmpeg": f"ffmpeg{_EXE}",
                   "ffprobe": f"ffprobe{_EXE}", "deno": f"deno{_EXE}"},
    "YTDLP_AUTO_UPDATE": True,
    "YTDLP_UPDATE_TIME": "05:00",
    "COOKIE_FILES": {"youtube": "cookies.txt", "bilibili": "bilibili_cookies.txt",
                     "twitcasting": "twitcasting_cookies.txt"},
    "COOKIE_SOURCE_ORDER": {"youtube": ["firefox", "cookies.txt", "chrome", "edge"],
                            "bilibili": ["cookies.txt", "firefox"],
                            "twitcasting": ["cookies.txt", "firefox"]},
    "PLATFORM_COOKIES": {"youtube": True, "bilibili": False, "twitcasting": False},
    "MAX_CONCURRENT_DOWNLOADS": 3,
    "LOG_RETENTION_DAYS": 7,
    "POST_LIVE_CHECK_INTERVAL_HOURS": 3,
    "POST_LIVE_MAX_TRACK_HOURS": 72,
    "POST_LIVE_TOLERANCE_PERCENT": 1,
    "POST_LIVE_TOLERANCE_SECONDS": 5,
    "TWITCASTING_ENCODING_RETRY_MINUTES": 20,
    "TWITCASTING_ENCODING_MAX_HOURS": 12,
}
PLATFORMS = ("youtube", "bilibili", "twitcasting")
PLATFORM_NAMES = {"youtube": "YouTube", "bilibili": "Bilibili", "twitcasting": "TwitCasting"}
SUPPORTED_BROWSERS = {"brave", "chrome", "chromium", "edge", "firefox",
                      "opera", "safari", "vivaldi", "whale"}
TOOLS = ("yt-dlp", "ffmpeg", "ffprobe", "deno")
TOOL_DESC = {"yt-dlp": "下載核心（必要）", "ffmpeg": "合併影音（必要）",
             "ffprobe": "post_live 長度比對", "deno": "YouTube JS 挑戰"}


def abs_path(path):
    path = os.path.expandvars(os.path.expanduser(path))
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)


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


# ================= 讀寫 =================
def load():
    if not os.path.isfile(CONFIG_FILE):
        print("找不到 discord_yt-dlp.json，將從預設值開始建立。")
        return json.loads(json.dumps(DEFAULT_CONFIG)), True
    try:
        data = load_jsonc(CONFIG_FILE)
        if not isinstance(data, dict):
            raise ValueError("最外層必須是 JSON 物件")
    except Exception as e:
        print(f"⚠ 無法讀取 discord_yt-dlp.json：{e}")
        if ask_yes_no("要改用預設值重新建立嗎？（舊檔會備份成 .bak）", False):
            return json.loads(json.dumps(DEFAULT_CONFIG)), True
        sys.exit(1)
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    cfg.update(data)                    # 保留未知欄位
    for key in ("PLATFORM_COOKIES", "TOOL_PATHS", "COOKIE_FILES"):
        merged = dict(DEFAULT_CONFIG[key])
        if isinstance(data.get(key), dict):
            merged.update(data[key])
        cfg[key] = merged
    # 舊版 COOKIE_SOURCE_ORDER 是單一清單，轉成各平台分開（原清單給 YouTube）
    changed = False
    order = data.get("COOKIE_SOURCE_ORDER", DEFAULT_CONFIG["COOKIE_SOURCE_ORDER"])
    if isinstance(order, list):
        print("舊版 COOKIE_SOURCE_ORDER 已轉為各平台分開（原清單套用到 YouTube）。")
        order = {"youtube": order}
        changed = True
    merged = json.loads(json.dumps(DEFAULT_CONFIG["COOKIE_SOURCE_ORDER"]))
    if isinstance(order, dict):
        merged.update({k: v for k, v in order.items() if isinstance(v, list)})
    cfg["COOKIE_SOURCE_ORDER"] = merged
    missing = [k for k in DEFAULT_CONFIG if k not in data]
    if missing:
        print(f"補上缺少的欄位（預設值）：{', '.join(missing)}")
    return cfg, bool(missing) or changed


def save(cfg):
    if os.path.isfile(CONFIG_FILE):
        bak = CONFIG_FILE + ".bak"
        try:
            with open(CONFIG_FILE, "rb") as src, open(bak, "wb") as dst:
                dst.write(src.read())
        except Exception as e:
            print(f"⚠ 無法備份舊檔：{e}")
            if not ask_yes_no("仍要繼續存檔嗎？", False):
                return False
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(dump_config_jsonc(cfg))
    os.replace(tmp, CONFIG_FILE)
    print("✅ 已儲存。請重新啟動 discord_yt-dlp.py 讓設定生效。")
    return True


# ================= 輸入工具 =================
def ask(prompt, default=None):
    hint = f" [{default}]" if default not in (None, "") else ""
    try:
        text = input(f"{prompt}{hint}：").strip()
    except EOFError:
        text = ""
    return text if text else ("" if default is None else str(default))


def ask_yes_no(prompt, default=True):
    d = "Y/n" if default else "y/N"
    while True:
        t = ask(f"{prompt} ({d})").lower()
        if not t:
            return default
        if t in ("y", "yes", "是"):
            return True
        if t in ("n", "no", "否"):
            return False


def ask_number(prompt, current, minimum, maximum, cast=int):
    while True:
        t = ask(f"{prompt}（{minimum}~{maximum}，直接 Enter 保留）", current)
        try:
            n = cast(t)
            if minimum <= n <= maximum:
                return int(n) if float(n).is_integer() else n
        except ValueError:
            pass
        print(f"  ⚠ 請輸入 {minimum}~{maximum} 之間的數字。")


def mask_token(token):
    token = str(token or "")
    if not token or token == DEFAULT_CONFIG["DISCORD_TOKEN"]:
        return "（未設定）"
    return f"已設定（結尾 …{token[-4:]}）"


def valid_cookie_source(name):
    n = name.strip()
    if n.lower() in ("cookies.txt", "none"):
        return n.lower()
    browser = re.split(r"[+:]", n, maxsplit=1)[0].lower()
    if browser in SUPPORTED_BROWSERS:
        return browser + n[len(browser):]
    return None


# ================= 各項編輯 =================
def edit_token(cfg):
    print("\nDiscord Developer Portal → Bot → Reset Token 取得。輸入時畫面不會顯示文字。")
    t = getpass.getpass("新的 DISCORD_TOKEN（直接 Enter 保留）：").strip()
    if t:
        if len(t) < 50 or t.count(".") < 2:
            if not ask_yes_no("這看起來不像 Discord Token，仍要使用嗎？", False):
                return
        cfg["DISCORD_TOKEN"] = t
        print("  已更新 Token。")


def edit_channel(cfg):
    print("\nDiscord 開啟開發者模式後，對頻道按右鍵 → 複製頻道 ID。")
    while True:
        t = ask("LISTEN_CHANNEL_ID", cfg.get("LISTEN_CHANNEL_ID") or "")
        if t.isdigit() and int(t) > 0:
            cfg["LISTEN_CHANNEL_ID"] = int(t)
            return
        print("  ⚠ 頻道 ID 必須是正整數。")


def edit_mentions(cfg):
    ids = cfg.get("ERROR_MENTION_USER_IDS") or []
    if not isinstance(ids, list):
        ids = [ids]
    while True:
        print("\n出錯時要 tag 的使用者（空白 = tag 貼連結的人）")
        for i, uid in enumerate(ids, 1):
            print(f"  {i}. {uid}")
        print("  A. 新增  D. 刪除  C. 全部清空  B. 返回")
        c = ask("選擇").lower()
        if c == "a":
            t = ask("使用者 ID")
            if t.isdigit() and int(t) > 0:
                if int(t) not in ids:
                    ids.append(int(t))
            else:
                print("  ⚠ 使用者 ID 必須是正整數。")
        elif c == "d" and ids:
            t = ask("要刪除第幾個")
            if t.isdigit() and 1 <= int(t) <= len(ids):
                ids.pop(int(t) - 1)
        elif c == "c":
            ids = []
        elif c == "b":
            cfg["ERROR_MENTION_USER_IDS"] = ids
            return


def edit_tools(cfg):
    tp = cfg["TOOL_PATHS"]
    while True:
        print("\n外部程式路徑（相對路徑以程式資料夾為基準，也可填絕對路徑）")
        for i, t in enumerate(TOOLS, 1):
            ok = "✔" if os.path.isfile(abs_path(tp[t])) else "✘ 找不到"
            print(f"  {i}. {t:<8} {tp[t]}  [{ok}]  {TOOL_DESC[t]}")
        print("  輸入編號修改，R. 全部恢復預設，B. 返回")
        c = ask("選擇").lower()
        if c.isdigit() and 1 <= int(c) <= len(TOOLS):
            t = TOOLS[int(c) - 1]
            v = ask(f"{t} 的路徑", tp[t]).strip().strip('"')
            if v:
                if not os.path.isfile(abs_path(v)):
                    print(f"  ⚠ 目前找不到 {abs_path(v)}（仍會儲存，啟動時找不到會改查系統 PATH）")
                tp[t] = v
        elif c == "r":
            cfg["TOOL_PATHS"] = tp = dict(DEFAULT_CONFIG["TOOL_PATHS"])
        elif c == "b":
            return


def edit_update(cfg):
    print("\nyt-dlp 每天自動檢查更新。到時間若有下載進行中，新任務會先等待，目前的下載全部結束後才更新。")
    cfg["YTDLP_AUTO_UPDATE"] = ask_yes_no("啟用自動更新", bool(cfg.get("YTDLP_AUTO_UPDATE", True)))
    if cfg["YTDLP_AUTO_UPDATE"]:
        while True:
            t = ask("每天更新時間（HH:MM）", cfg.get("YTDLP_UPDATE_TIME", "05:00"))
            m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
            if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
                cfg["YTDLP_UPDATE_TIME"] = f"{int(m.group(1)):02d}:{m.group(2)}"
                return
            print("  ⚠ 格式為 HH:MM，例如 05:00。")


def edit_cookies(cfg):
    while True:
        pc, files, orders = cfg["PLATFORM_COOKIES"], cfg["COOKIE_FILES"], cfg["COOKIE_SOURCE_ORDER"]
        print("\n各平台 cookies 設定")
        for i, p in enumerate(PLATFORMS, 1):
            exists = "✔" if os.path.isfile(abs_path(files[p])) else "✘ 找不到"
            print(f"  {i}. {PLATFORM_NAMES[p]:<12} {'啟用' if pc.get(p) else '不使用'}｜檔案 {files[p]} [{exists}]"
                  f"｜順序 {' -> '.join(orders.get(p) or []) or '（無）'}")
        print("  輸入編號進入該平台設定，B. 返回")
        c = ask("選擇").lower()
        if c.isdigit() and 1 <= int(c) <= len(PLATFORMS):
            edit_platform_cookie(cfg, PLATFORMS[int(c) - 1])
        elif c == "b":
            return


def edit_platform_cookie(cfg, platform):
    name = PLATFORM_NAMES[platform]
    while True:
        print(f"\n{name} cookies")
        print(f"  1. 啟用／停用（目前：{'啟用' if cfg['PLATFORM_COOKIES'].get(platform) else '不使用'}）")
        print(f"  2. cookies 檔名（目前：{cfg['COOKIE_FILES'][platform]}）")
        print(f"  3. 嘗試順序（目前：{' -> '.join(cfg['COOKIE_SOURCE_ORDER'][platform]) or '（無）'}）")
        print("  B. 返回")
        c = ask("選擇").lower()
        if c == "1":
            cfg["PLATFORM_COOKIES"][platform] = not bool(cfg["PLATFORM_COOKIES"].get(platform))
        elif c == "2":
            v = ask("cookies 檔名或路徑", cfg["COOKIE_FILES"][platform]).strip().strip('"')
            if v:
                if not os.path.isfile(abs_path(v)):
                    print(f"  ⚠ 目前找不到 {abs_path(v)}（仍會儲存，找不到時該來源會自動略過）")
                cfg["COOKIE_FILES"][platform] = v
        elif c == "3":
            edit_cookie_order(cfg, platform)
        elif c == "b":
            return


def edit_cookie_order(cfg, platform):
    order = list(cfg["COOKIE_SOURCE_ORDER"].get(platform) or [])
    while True:
        print(f"\n{PLATFORM_NAMES[platform]} cookies 嘗試順序（由上到下）。"
              f"cookies.txt = 此平台的 cookies 檔（{cfg['COOKIE_FILES'][platform]}），none = 不帶 cookies，")
        print(f"其餘為瀏覽器：{', '.join(sorted(SUPPORTED_BROWSERS))}（可寫 firefox:設定檔名稱）")
        print("沒有 none 時，程式會自動在最後補上 none。")
        for i, s in enumerate(order, 1):
            print(f"  {i}. {s}")
        print("  A. 新增  D. 刪除  U. 上移  N. 下移  R. 恢復預設  B. 返回")
        c = ask("選擇").lower()
        if c == "a":
            v = valid_cookie_source(ask("來源名稱"))
            if not v:
                print("  ⚠ 不支援的來源。")
            elif v in order:
                print("  ⚠ 已經在清單中。")
            else:
                pos = ask(f"插入位置 1~{len(order) + 1}", len(order) + 1)
                p = int(pos) if pos.isdigit() else len(order) + 1
                order.insert(max(0, min(len(order), p - 1)), v)
        elif c in ("d", "u", "n") and order:
            t = ask("第幾個")
            if not (t.isdigit() and 1 <= int(t) <= len(order)):
                continue
            i = int(t) - 1
            if c == "d":
                order.pop(i)
            elif c == "u" and i > 0:
                order[i - 1], order[i] = order[i], order[i - 1]
            elif c == "n" and i < len(order) - 1:
                order[i + 1], order[i] = order[i], order[i + 1]
        elif c == "r":
            order = list(DEFAULT_CONFIG["COOKIE_SOURCE_ORDER"][platform])
        elif c == "b":
            cfg["COOKIE_SOURCE_ORDER"][platform] = order
            return


def edit_post_live(cfg):
    print("\npost_live（剛結束、處理中的直播）下載後的複查設定")
    cfg["POST_LIVE_CHECK_INTERVAL_HOURS"] = ask_number(
        "檢查間隔（小時）", cfg["POST_LIVE_CHECK_INTERVAL_HOURS"], 0.5, 168, float)
    cfg["POST_LIVE_MAX_TRACK_HOURS"] = ask_number(
        "最長追蹤時間（小時）", cfg["POST_LIVE_MAX_TRACK_HOURS"], 1, 720, float)
    print("長度誤差：超過「YouTube 長度 × 百分比」或超過「秒數」，任一條件成立就重新下載。")
    cfg["POST_LIVE_TOLERANCE_PERCENT"] = ask_number(
        "誤差百分比（%）", cfg["POST_LIVE_TOLERANCE_PERCENT"], 0, 50, float)
    cfg["POST_LIVE_TOLERANCE_SECONDS"] = ask_number(
        "誤差秒數", cfg["POST_LIVE_TOLERANCE_SECONDS"], 0, 3600, float)


def edit_twitcasting_encoding(cfg):
    print("\nTwitCasting 直播剛結束「錄影正在編碼中」時，自動重試的設定（等待期間不佔下載名額）")
    cfg["TWITCASTING_ENCODING_RETRY_MINUTES"] = ask_number(
        "重試間隔（分鐘）", cfg["TWITCASTING_ENCODING_RETRY_MINUTES"], 1, 1440, float)
    cfg["TWITCASTING_ENCODING_MAX_HOURS"] = ask_number(
        "最長等待（小時）", cfg["TWITCASTING_ENCODING_MAX_HOURS"], 0.5, 168, float)


# ================= 主選單 =================
def show(cfg):
    pc = cfg.get("PLATFORM_COOKIES") or {}
    ids = cfg.get("ERROR_MENTION_USER_IDS") or []
    tp = cfg["TOOL_PATHS"]
    missing_tools = [t for t in TOOLS if not os.path.isfile(abs_path(tp[t]))]
    print("\n========== discord_yt-dlp 設定精靈 ==========")
    print(f" 1. Discord Token          {mask_token(cfg.get('DISCORD_TOKEN'))}")
    print(f" 2. 監聽頻道 ID            {cfg.get('LISTEN_CHANNEL_ID') or '（未設定）'}")
    print(f" 3. 出錯時 tag             {', '.join(map(str, ids)) if ids else '貼連結的人'}")
    print(" 4. 各平台 cookies         " + "、".join(
        f"{PLATFORM_NAMES[p]} {'啟用' if pc.get(p) else '不使用'}" for p in PLATFORMS))
    print(f" 5. 外部程式路徑           {'全部找到' if not missing_tools else '找不到：' + '、'.join(missing_tools)}")
    print(f" 6. 同時下載上限           {cfg.get('MAX_CONCURRENT_DOWNLOADS')}")
    print(f" 7. log 保留天數           {cfg.get('LOG_RETENTION_DAYS')} 天")
    print(f" 8. post_live 複查         每 {cfg.get('POST_LIVE_CHECK_INTERVAL_HOURS')} 小時，"
          f"最長 {cfg.get('POST_LIVE_MAX_TRACK_HOURS')} 小時，"
          f"誤差超過 {cfg.get('POST_LIVE_TOLERANCE_PERCENT')}% 或 {cfg.get('POST_LIVE_TOLERANCE_SECONDS')} 秒重抓")
    print(f" 9. yt-dlp 自動更新        "
          f"{'每天 ' + str(cfg.get('YTDLP_UPDATE_TIME')) if cfg.get('YTDLP_AUTO_UPDATE') else '關閉'}")
    print(f"10. TwitCasting 編碼中重試 每 {cfg.get('TWITCASTING_ENCODING_RETRY_MINUTES')} 分鐘，"
          f"最多 {cfg.get('TWITCASTING_ENCODING_MAX_HOURS')} 小時")
    print(" S. 儲存並離開   Q. 不儲存離開")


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


def main():
    migrate_legacy_files()
    cfg, dirty = load()
    first_run = not os.path.isfile(CONFIG_FILE)
    if first_run:
        print("\n首次設定：請先填入 Token 與監聽頻道。")
        edit_token(cfg)
        edit_channel(cfg)
        dirty = True

    while True:
        show(cfg)
        c = ask("選擇").lower()
        before = json.dumps(cfg, sort_keys=True)
        if c == "1":
            edit_token(cfg)
        elif c == "2":
            edit_channel(cfg)
        elif c == "3":
            edit_mentions(cfg)
        elif c == "4":
            edit_cookies(cfg)
        elif c == "5":
            edit_tools(cfg)
        elif c == "6":
            cfg["MAX_CONCURRENT_DOWNLOADS"] = ask_number("同時下載上限", cfg["MAX_CONCURRENT_DOWNLOADS"], 1, 20)
        elif c == "7":
            cfg["LOG_RETENTION_DAYS"] = ask_number("log 保留天數", cfg["LOG_RETENTION_DAYS"], 1, 3650)
        elif c == "8":
            edit_post_live(cfg)
        elif c == "9":
            edit_update(cfg)
        elif c == "10":
            edit_twitcasting_encoding(cfg)
        elif c == "s":
            token = str(cfg.get("DISCORD_TOKEN") or "")
            if not token or token == DEFAULT_CONFIG["DISCORD_TOKEN"]:
                print("  ⚠ 尚未設定 Token，機器人將無法啟動。")
            if not cfg.get("LISTEN_CHANNEL_ID"):
                print("  ⚠ 尚未設定監聽頻道 ID，機器人將無法啟動。")
            if save(cfg):
                break
        elif c == "q":
            if not dirty or ask_yes_no("有未儲存的變更，確定不儲存離開？", False):
                break
        if json.dumps(cfg, sort_keys=True) != before:
            dirty = True


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已中止，未儲存。")
    if os.name == "nt":
        input("\n按 Enter 關閉視窗...")
