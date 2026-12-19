# discord_yt-dlp

在 Discord 頻道貼上影片網址，機器人就會自動用 [yt-dlp](https://github.com/yt-dlp/yt-dlp) 下載到電腦裡。
支援 **YouTube**、**Bilibili**、**TwitCasting**，包含直播從頭錄、會員限定影片（cookies）、聊天室紀錄、分P選擇等功能。

![在 Discord 貼上網址後的下載流程](docs/images/01_download_flow.png)

---

## 功能特色

### 支援平台與網址格式

| 平台 | 支援的網址 |
| --- | --- |
| YouTube | `youtube.com/watch?v=`、`youtu.be/`、`youtube.com/live/`、`youtube.com/shorts/`、`youtube.com/embed/` |
| Bilibili | `bilibili.com/video/BV...`（含 `?p=` 分P）、短網址 `b23.tv`、`bili2233.cn` |
| TwitCasting | `twitcasting.tv/<使用者>/movie/<ID>`，網址後面空一格加上密碼可下載有密碼的影片 |

一則訊息只會處理第一個支援的網址。

### 下載

- **最高畫質**：最高解析度優先，同解析度比 fps，編碼 AV1 > VP9 > H.264；音訊優先 AAC，統一封裝為 MP4（不重新編碼）。
- **直播從頭錄**：直播中的網址會自動使用 `--live-from-start`。
- **聊天室紀錄**：YouTube 影片有聊天室（live_chat）時會一併下載。
- **檔名格式**：`上傳日期-標題-影片ID.mp4`，例如 `2026-11-18-影片標題-xxxxxxxxxxx.mp4`。
- **安全的工作資料夾**：每個下載先在 `downloads\_w\` 的獨立資料夾進行，成功後才移到 `downloads`；失敗或取消直接整個刪除，不會留下殘檔。
- **同時下載上限**：超過上限的任務自動排隊（⏳），排隊中也可以取消。
- **重複下載確認**：已下載過的影片會先詢問是否要再下載一次（✅ / ❌），重新下載成功後才刪除舊檔。

### Discord 互動

| 反應 | 意義 |
| --- | --- |
| ⏹️ | 機器人加在你的訊息上；**你按下 ⏹️ 即可取消**該下載 |
| ⏳ | 排隊中，等待下載名額 |
| ⬇️ | 開始下載 |
| ✅ | 下載完成 |
| ❌ | 下載失敗（會 tag 相關人員並附上原因） |
| 🛑 | 已被使用者取消 |

### Bilibili 分P

- 網址含 `?p=` 時只下載該分P。
- 多P影片會列出各分P標題，回覆 `1`、`1~3`、`1/3/5`、`all` 等格式選擇要下載的分P（也接受全形字元）。

![Bilibili 分P選擇](docs/images/04_bilibili_parts.png)

### Cookies 容錯（會員限定／需要登入的影片）

- 各平台可分別設定是否使用 cookies，以及嘗試順序，例如 `firefox → cookies.txt → chrome → edge`，最後自動以「不帶 cookies」備援。
- 遇到登入／驗證類錯誤才會換下一個來源；網址錯誤等其他錯誤不會浪費時間逐一嘗試。
- cookies 檔只會**複製一份給每個任務使用**，不會讓 yt-dlp 改寫原檔，避免 cookies 提早失效或被寫壞。

### post_live 自動複查（YouTube）

直播剛結束、YouTube 仍在處理（`post_live`）時下載的檔案常常長度不完整。機器人會：

1. 每隔一段時間（預設 3 小時）複查影片狀態；
2. 轉為 `was_live` 後用 ffprobe 比對檔案長度與 YouTube 上的長度；
3. 誤差超過設定值（預設 1% 或 5 秒）就自動重新下載，新檔比較接近才取代舊檔；
4. 超過最長追蹤時間（預設 72 小時）或影片變成私人影片時通知。

### TwitCasting 錄影編碼中自動重試

直播剛結束出現「錄影正在編碼中」時，會每隔一段時間（預設 20 分鐘）自動重試，最長等待 12 小時。
TwitCasting 影片密碼會在 log 中自動遮蔽為 `******`。

### 維護功能

- **yt-dlp 每日自動更新**（預設 05:00）：有下載進行中時會等目前的下載全部結束才更新，失敗會在 Discord 通知。
- **每個任務一個 log 檔**，存放於 `discord_yt-dlp\logs`，每天 00:00 自動清除超過保留天數的 log。
- **心跳檔** `monitor_heartbeat.json`：每 30 秒寫入一次，可搭配外部監控程式偵測機器人是否卡死。

---

## 需求

- Windows 10 / 11（Linux、macOS 理論上可執行，但未測試）
- [Python](https://www.python.org/) 3.10 以上
- [discord.py](https://github.com/Rapptz/discord.py) 2.x
- 外部程式（放在程式同一個資料夾，或加入系統 PATH）：

| 程式 | 用途 | 必要 |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp/releases) | 下載核心 | ✅ |
| [FFmpeg](https://ffmpeg.org/download.html)（ffmpeg） | 合併影音、TwitCasting 下載 | ✅ |
| FFmpeg（ffprobe） | post_live 長度比對 | 建議 |
| [Deno](https://github.com/denoland/deno/releases) | 解 YouTube 的 JS 挑戰 | 建議 |

## 安裝

1. 下載本專案（右上角 **Code → Download ZIP**，或 `git clone`）。
2. 安裝 Python 套件：

   ```powershell
   pip install -r requirements.txt
   ```

3. 把 `yt-dlp.exe`、`ffmpeg.exe`、`ffprobe.exe`、`deno.exe` 放到與 `discord_yt-dlp.py` 相同的資料夾（或在設定檔的 `TOOL_PATHS` 指定路徑）。

## 建立 Discord 機器人

1. 到 [Discord Developer Portal](https://discord.com/developers/applications) → **New Application**。
2. 左側 **Bot** → **Reset Token**，複製 Token（只會顯示一次，**請勿外流**）。
3. 同一頁往下，開啟 **MESSAGE CONTENT INTENT**（必須，否則讀不到網址）。

   ![開啟 Message Content Intent](docs/images/02_message_content_intent.png)

4. 左側 **OAuth2 → URL Generator**：Scopes 勾選 `bot`，Bot Permissions 勾選
   `View Channels`、`Send Messages`、`Read Message History`、`Add Reactions`，用產生的網址把機器人邀請到你的伺服器。
5. Discord 設定 → 進階 → 開啟 **開發者模式**，對要監聽的頻道按右鍵 → **複製頻道 ID**。

## 設定

執行 `discord_yt-dlp_設定精靈.bat`，第一次會要求輸入 Token 與頻道 ID，之後可用選單修改各項設定：

![設定精靈](docs/images/03_setup_wizard.png)

設定會存在 `discord_yt-dlp\discord_yt-dlp.json`（含中文註解的 JSONC 格式），也可以直接用文字編輯器修改。
所有設定項目與說明請參考 [`discord_yt-dlp.example.json`](discord_yt-dlp.example.json)。

> ⚠️ `discord_yt-dlp.json` 內含 Discord Token，請勿分享或上傳。

## 使用

1. 執行 `discord_yt-dlp.bat` 啟動機器人，看到「已上線」即可。

   ![主控台畫面](docs/images/05_console.png)

2. 在監聽的頻道貼上影片網址。
3. 下載完成的檔案位於程式資料夾的 `downloads\`。

## 資料夾結構

```
<程式資料夾>\
├─ discord_yt-dlp.py            主程式
├─ discord_yt-dlp.bat           啟動機器人
├─ discord_yt-dlp_設定精靈.py   設定精靈
├─ discord_yt-dlp_設定精靈.bat  啟動設定精靈
├─ yt-dlp.exe / ffmpeg.exe / ffprobe.exe / deno.exe   （自行下載）
├─ cookies.txt                  （選用，YouTube cookies）
├─ downloads\                   下載完成的影片
│   └─ _w\                      下載中的暫存工作資料夾
├─ _cookie_tmp\                 每個任務的 cookies 暫存複本
└─ discord_yt-dlp\              程式產生的資料（請勿上傳）
    ├─ discord_yt-dlp.json          設定檔
    ├─ processed_ids_dlp.txt        已下載影片紀錄
    ├─ discord_yt-dlp_post_live.json  post_live 追蹤清單
    ├─ discord_yt-dlp_state.json    程式狀態
    ├─ monitor_heartbeat.json       心跳檔
    └─ logs\                        每個任務的下載 log
```

## 常見問題

- **YouTube 出現 `Sign in to confirm you're not a bot` / HTTP 403**
  開啟 YouTube 的 cookies，並確認瀏覽器有登入 YouTube；Chrome / Edge 在 Windows 上有時需要先關閉瀏覽器才能讀取 cookies，建議優先使用 Firefox 或匯出的 `cookies.txt`。
- **主控台出現「找不到 yt-dlp / ffmpeg」**
  確認執行檔與 `discord_yt-dlp.py` 放在同一資料夾，或在設定精靈的「外部程式路徑」指定。
- **機器人上線了但貼網址沒反應**
  確認已開啟 MESSAGE CONTENT INTENT，以及 `LISTEN_CHANNEL_ID` 是正確的頻道。

更新紀錄請見 [CHANGELOG.md](CHANGELOG.md)。

---

## 授權與聲明

本專案以 [MIT License](LICENSE) 授權。

本專案只包含自行撰寫的程式碼，**不附帶**任何第三方執行檔。執行時使用的第三方軟體各有其授權：

| 軟體 | 授權 |
| --- | --- |
| [discord.py](https://github.com/Rapptz/discord.py) | MIT License |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | The Unlicense |
| [FFmpeg](https://ffmpeg.org/legal.html) | LGPL 2.1+ / GPL 2+（依編譯版本而定） |
| [Deno](https://github.com/denoland/deno) | MIT License |

**免責聲明**：本工具僅供下載你有權保存的內容（例如自己的影片、或供個人備份觀看的公開內容）。
使用者須自行遵守 YouTube、Bilibili、TwitCasting 等平台的服務條款以及當地著作權法規；
因使用本工具造成的任何後果，由使用者自行負責。本專案與上述平台及 Discord 均無任何關聯。
