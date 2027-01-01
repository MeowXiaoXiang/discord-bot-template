# Discord Bot Template

![Python 3.14](https://img.shields.io/badge/Python-3.14-blue?logo=python)
![discord.py 2.7.1](https://img.shields.io/badge/discord.py-2.7.1-5865F2?logo=discord&logoColor=white)
![License MIT](https://img.shields.io/badge/License-MIT-green)

以 [`discord.py`](https://github.com/Rapptz/discord.py) 建立的 Discord Bot 基礎模板，內含 Cog 載入、前綴與斜線指令、管理指令、錯誤回報及日誌輪替。

> **停止維護，僅供參考。** 本專案完成最後一輪問題修正後不再主動更新依賴或擴充功能。GitHub repository 的封存狀態另由擁有者設定；本說明不代表已執行遠端封存。重新使用前，請自行確認依賴、Discord API 與部署環境。

## 收尾範圍與已知限制

- 任一 Cog 載入失敗會中止啟動，不以不完整的指令清單同步 Discord。
- Loguru 的兩個輸出均關閉變數診斷；前綴指令錯誤提供回覆，局部錯誤處理器優先。斜線指令沿用鎖定版本的框架判斷方法以辨識局部處理器，升級 discord.py 時須重驗。
- Help 分頁遵守欄位與整體長度限制；單行過長的簡短說明會截斷。維護者回報預留其他欄位的字數後截斷例外描述。
- 啟動及模組操作仍同步全域指令，沒有區分測試／正式環境；請使用獨立測試 application。
- 保留熱重載與程式自我重啟範例；加入背景工作或外部資源後，須自行補齊卸載與關閉流程。
- 保留前綴／hybrid 範例，因此需要 Message Content Intent；純斜線指令專案可移除。
- 維護者 DM 仍可能包含原始訊息或指令參數，沒有去敏或通知節流。discord.py 的標準 logging 尚未整合至 Loguru 檔案，DEBUG 只控制模板本身的主控台日誌。
- 本機離線驗證環境與結果見下方「驗證」。未以真實 Discord 登入、發送或同步指令驗證。
- CI 僅保留 `workflow_dispatch` 手動驗證，不因 push／pull request 自動執行；已移除 Dependabot 定期版本更新設定。GitHub 設定頁的安全性掃描／警示屬於獨立設定，本次未變更。

## 功能

- 使用 Cog 拆分功能模組，啟動時自動載入 `cogs/` 下的模組。
- 提供前綴指令、斜線指令與 hybrid command 範例。
- 自動同步 application commands。
- 提供限機器人擁有者使用的模組管理，以及限伺服器管理員使用的狀態指令。
- 提供限 application owner 使用的重啟指令與確認按鈕。
- 將未預期錯誤寫入日誌並回報給維護者。
- 使用 Loguru 輪替、保留及壓縮日誌。

## 環境需求

- Python 3.14
- discord.py 2.7.1

discord.py 官方目前要求 Python 3.8 以上；本專案以 Python 3.14 作為開發與 Docker 的驗證版本。

## Discord 應用程式設定

1. 到 [Discord Developer Portal](https://discord.com/developers/applications) 建立 application 與 Bot。
2. 在 Bot 頁面啟用 `Message Content Intent`，供前綴與 hybrid command 讀取訊息內容。
3. 使用 OAuth2 URL Generator 邀請 Bot，勾選以下 scopes：
   - `bot`
   - `applications.commands`
4. 至少授予以下 Bot permissions：
   - View Channels
   - Send Messages
   - Embed Links
   - Read Message History

模板預設不啟用 `Server Members Intent`。如果新增的 Cog 需要完整成員快取或成員事件，再於 Developer Portal 與程式中一併開啟。

## 安裝

### Windows PowerShell

```powershell
py -V:3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.template .env
```

### Linux / macOS

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.template .env
```

編輯 `.env`：

```env
DISCORD_BOT_TOKEN=your_token_here
DEBUG=false
MAINTAINER_ID=
```

| 變數 | 必填 | 說明 |
|------|------|------|
| `DISCORD_BOT_TOKEN` | 是 | Discord Bot Token |
| `DEBUG` | 否 | 設為 `true` 時輸出 DEBUG 等級的終端日誌 |
| `MAINTAINER_ID` | 否 | 接收錯誤回報的使用者 ID；未設定時使用 application owner |

## 執行

```bash
python main.py
```

VS Code 使用者也可以按 `F5`，選擇 `Discord Bot (Debug)` 啟動除錯設定。

## 範例指令

| 指令 | 說明 |
|------|------|
| `!ping` | 前綴指令範例 |
| `/ping_slash` | 斜線指令範例 |
| `!ping_hybrid`、`/ping_hybrid` | Hybrid command 範例 |
| `/載入模組` | 載入 Cog；限機器人擁有者 |
| `/卸載模組` | 卸載 Cog；限機器人擁有者 |
| `/重新載入模組` | 重新載入 Cog；限機器人擁有者 |
| `/機器人狀態` | 顯示延遲與模組狀態；限伺服器管理員 |
| `/重啟機器人` | 重新啟動程式；限 application owner |

`management` 是核心管理模組，無法透過指令卸載。

模組管理會影響所有伺服器，操作完成後會同步全域斜線指令。若同步失敗，回覆會明確指出模組狀態已變更；請檢查日誌並於排除問題後重新啟動。
模組管理與重啟指令預設僅對伺服器管理員開放；擁有者仍須具備該伺服器的指令使用權限。

## 專案結構

```text
discord-bot-template/
├── cogs/
│   ├── basic.py           # 指令範例
│   └── management.py      # 管理與重啟指令
├── module/                # 可選的共用模組
├── tests/                 # 模板設定與權限測試
├── .dockerignore          # Docker build context 排除規則
├── .env.template          # 環境變數範本
├── Dockerfile
├── main.py                # Bot 啟動、Cog 載入與錯誤處理
└── requirements.txt
```

新增 Cog 時，在 `cogs/` 建立 Python 模組並提供非同步 `setup()`：

```python
from discord.ext import commands


class Example(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Example(bot))
```

## Docker

```bash
docker build -t discord-bot-template .
docker run -d \
  --name discord-bot-template \
  --restart unless-stopped \
  --env-file .env \
  discord-bot-template
```

日誌預設寫入容器內的 `/app/logs/system.log`。需要保留日誌時，可額外掛載 volume。

## 驗證

最後本機驗證：2027-01-02，Windows、Python 3.15.3、discord.py 2.7.1、Loguru 0.8.0、python-dotenv 1.2.5；隔離環境安裝本專案 requirements.txt，21 項離線 unittest 與 pip check 通過。原 `.venv` 的 Python 3.14 路徑已失效，因此本輪未重驗 Python 3.14、Docker 或遠端 CI；Docker／CI 的 Python 3.14 設定維持原樣。測試不會登入 Discord。

```bash
python -m unittest discover -s tests -v
python -m compileall main.py cogs module tests
python -m pip check
```

## 授權

本專案採用 [MIT License](LICENSE)。
