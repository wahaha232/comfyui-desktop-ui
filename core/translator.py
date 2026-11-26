import html
import re
import threading

import requests

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


class Translator:
    def __init__(self):
        self.cache = {}
        self.lock = threading.Lock()

    def needed(self, text):
        return bool(CJK_RE.search(text or ""))

    def translate(self, text, limit=100):
        text = (text or "").strip()
        if not text:
            return ""
        chunks = self._split(text, limit)
        out = []
        for chunk in chunks:
            translated = self._translate_chunk(chunk)
            if not translated:
                return None
            out.append(translated.strip())
        return " ".join(out).strip()

    def _split(self, text, limit):
        parts = re.split(r"\s+|(?<=[。！？；])", text)
        chunks = []
        cur = ""
        for part in parts:
            part = part.strip()
            if not part:
                continue
            if len(cur) + len(part) + 1 <= limit:
                cur = (cur + " " + part).strip()
            else:
                if cur:
                    chunks.append(cur)
                while len(part) > limit:
                    chunks.append(part[:limit])
                    part = part[limit:]
                cur = part
        if cur:
            chunks.append(cur)
        return chunks

    def _translate_chunk(self, text):
        with self.lock:
            if text in self.cache:
                return self.cache[text]
        result = self._mymemory(text) or self._google(text)
        if result:
            with self.lock:
                self.cache[text] = result
        return result

    def _mymemory(self, text):
        try:
            r = requests.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text, "langpair": "zh-TW|en"},
                timeout=20,
            )
            data = r.json()
            translated = (data.get("responseData") or {}).get("translatedText") or ""
            translated = html.unescape(translated).strip()
            if translated and translated.lower() != text.lower():
                return translated
        except Exception:
            pass
        return None

    def _google(self, text):
        try:
            r = requests.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": "auto", "tl": "en", "dt": "t", "q": text},
                timeout=20,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            data = r.json()
            translated = "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
            if translated:
                return translated
        except Exception:
            pass
        return None

