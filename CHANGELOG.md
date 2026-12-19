# 更新紀錄

## 2026-11-18
- 新增「腳本監控器心跳檔」`monitor_heartbeat.json`，每 30 秒寫入一次，可供外部監控程式偵測機器人卡死。
- 程式產生的設定檔、紀錄檔、log 統一移到 `discord_yt-dlp\` 資料夾，舊位置的檔案啟動時自動搬移。
- 設定精靈同步更新。

## 2026-11-14
- TwitCasting 影片密碼在 log 中自動遮蔽為 `******`。

## 2026-11-13
- 設定檔改為 JSONC 格式，自動加上中文註解（`//`），讀取時忽略註解。
- 新增 TwitCasting「錄影正在編碼中」自動重試（可設定間隔與最長等待時間）。
- 錯誤訊息整理：查詢失敗時用較易懂的中文說明原因。

## 2026-11-08（大幅改寫）
- 新增下載排程：同時下載上限、排隊（⏳）、排隊中可取消。
- 新增 post_live 自動複查：用 ffprobe 比對長度，誤差過大自動重新下載。
- 新增 Bilibili 分P選擇（`1`、`1~3`、`1/3/5`、`all`）與 b23.tv 短網址。
- 新增 yt-dlp 每日自動更新（有下載進行中時延後）。
- 每個任務獨立的 log 檔，並自動清理舊 log。
- 下載改在獨立工作資料夾進行，成功才搬到 `downloads`。
- 新增設定精靈 `discord_yt-dlp_設定精靈.py`。
- 各平台可分別設定 cookies 開關、cookies 檔與嘗試順序；外部程式路徑可設定。

## 2026-10-11
- Token 與頻道 ID 改由獨立設定檔 `discord_yt-dlp.json` 讀取，不再寫在程式裡。
- 出錯時可指定要 tag 的使用者。
- cookies 改為每個任務各自複製一份使用，避免 yt-dlp 改寫原始 cookies 檔。

## 2026-09-24
- 修正按下 ⏹️ 取消後仍會繼續嘗試其他 cookies 來源的問題。

## 2026-09-13
- 新增 cookies 自動容錯：cookies.txt 失效時依序改用瀏覽器的 cookies。

## 2026-09-11
- 修正 YouTube 403 / SABR 問題（指定 player_client 與 `player_js_version=actual`）。

## 2026-07-16
- 第一版：監聽 Discord 頻道，自動下載 YouTube、Bilibili、TwitCasting 影片。
