"""用既有 Telegram Bot 推播文字通知（只讀設定，不修改 telegram_bot）。

用法：
  .venv\\Scripts\\python.exe tools\\tg_notify.py "訊息內容"
  .venv\\Scripts\\python.exe tools\\tg_notify.py --check
  .venv\\Scripts\\python.exe tools\\tg_notify.py --chat 123456 "訊息內容"

token 讀 G:\\ComfyUI\\telegram_bot\\config.json；
chat_id 預設讀 G:\\ComfyUI\\telegram_bot\\state.json 內最後互動的聊天室。
"""

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BOT_DIR = Path(r"G:\ComfyUI\telegram_bot")


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def api(token, method, params=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data if params else None)
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if not body.get("ok"):
        raise RuntimeError(body.get("description") or "Telegram API 錯誤")
    return body.get("result")


def default_chat_id():
    state = load_json(BOT_DIR / "state.json")
    chats = list(state.get("chats") or {})
    if chats:
        return chats[0]
    last = list(state.get("last") or {})
    if last:
        return last[0]
    raise SystemExit("找不到 chat_id，請用 --chat 指定")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("message", nargs="?", default="")
    parser.add_argument("--chat", default="")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    token = load_json(BOT_DIR / "config.json").get("token", "").strip()
    if not token:
        raise SystemExit("config.json 沒有 token")

    if args.check:
        me = api(token, "getMe", None)
        print(f"OK @{me.get('username')}")
        return

    if not args.message:
        raise SystemExit("沒有訊息內容")

    chat_id = args.chat or default_chat_id()
    api(token, "sendMessage", {"chat_id": chat_id, "text": args.message, "disable_web_page_preview": "true"})
    print(f"sent to {chat_id}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
