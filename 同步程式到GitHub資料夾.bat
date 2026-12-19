@echo off
chcp 65001 >nul
rem 把上層資料夾中正在使用的程式複製到這個 GitHub 資料夾（只複製程式，不複製設定、cookies、log）
cd /d "%~dp0"
for %%F in ("discord_yt-dlp.py" "discord_yt-dlp_設定精靈.py" "discord_yt-dlp.bat" "discord_yt-dlp_設定精靈.bat") do (
    copy /Y "..\%%~F" ".\%%~F" >nul && echo 已同步 %%~F
)
echo.
echo 完成。請用 git 或 GitHub Desktop 檢查變更後再 commit / push。
pause
