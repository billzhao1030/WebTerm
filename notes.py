"""白板：随手记东西的地方。每条一个 JSON 文件，放在 state/notes/ 里。

页面边写边存，好几台设备可能同时开着，所以每条带一个 rev：存的时候要说自己是照着哪一版改的，对不上就不收，不会互相盖掉。
"""
import json
import os
import re
import secrets
import sys
import time

KEEP = 30 * 86400  # 删掉的留这么久
TEXT_MAX = 512 * 1024


class Stale(Exception):
    """别的设备先改过了。"""


class Notes:
    def __init__(self, folder):
        self.folder = folder
        self.notes = None  # id → {"id", "text", "folder", "pinned", "deleted", "created", "updated", "rev"}
        self.start, self.changes = secrets.token_hex(4), 0

    @property
    def mark(self):
        """变了就说明有东西改过；没变，页面就不用再拿一遍。"""
        return f"{self.start}-{self.changes}"

    def _load(self):
        if self.notes is not None:
            return
        self.notes = {}
        for path in self.folder.glob("*.json"):
            try:
                note = json.loads(path.read_bytes())
                self.notes[path.stem] = {**self._clean(note), **{key: note[key] for key in ("created", "updated", "rev")}, "id": path.stem, "deleted": note["deleted"]}
            except (OSError, ValueError, KeyError, TypeError) as e:
                print(f"白板 {path.name} 读不出来，先放着：{e!r}", file=sys.stderr, flush=True)

    @staticmethod
    def _clean(body):
        text, folder, pinned = body["text"], body["folder"], body["pinned"]
        if not (isinstance(text, str) and isinstance(folder, str) and isinstance(pinned, bool)) or len(text.encode()) > TEXT_MAX:
            raise ValueError
        folder.encode()
        return {"text": text, "folder": " ".join(folder.split())[:60], "pinned": pinned}

    def list(self):
        self._load()
        for note in [n for n in self.notes.values() if n["deleted"] and time.time() - n["deleted"] > KEEP]:
            self.remove(note["id"])
        return list(self.notes.values())

    def put(self, key, body):
        self._load()
        if not re.fullmatch(r"[0-9a-f]{16}", key):
            raise ValueError
        now, before, clean = time.time(), self.notes.get(key), self._clean(body)
        if not isinstance(body["deleted"], bool) or not isinstance(body["rev"], int):
            raise ValueError
        if (before["rev"] if before else 0) != body["rev"]:
            if before and {key: before[key] for key in clean} == clean and bool(before["deleted"]) == body["deleted"]:
                return before  # 上次其实存上了，只是回话丢了
            raise Stale
        note = {**clean, "id": key, "rev": body["rev"] + 1, "created": before["created"] if before else now,
                "updated": before["updated"] if before and before["text"] == clean["text"] else now,
                "deleted": (before and before["deleted"] or now) if body["deleted"] else None}
        self.folder.mkdir(mode=0o700, exist_ok=True)
        tmp = self.folder / f"{key}.tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
            json.dump(note, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        tmp.replace(self.folder / f"{key}.json")
        self.notes[key] = note
        self.changes += 1
        return note

    def remove(self, key):
        """彻底删掉。只收已经在「最近删除」里的。"""
        self._load()
        note = self.notes.get(key)
        if note and not note["deleted"]:
            raise ValueError
        if note:
            (self.folder / f"{key}.json").unlink(missing_ok=True)
            del self.notes[key]
            self.changes += 1
