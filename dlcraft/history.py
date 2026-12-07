"""Download history: every finished download is remembered (even after it is removed from the list),
with search and statistics."""
import json
import os
import threading
import time

from . import util


class History:
    MAX = 20000

    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "history.json") if data_dir else None
        self.items = []
        self.lock = threading.Lock()
        self._load()

    def _load(self):
        if not self.path or not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = json.load(f).get("items", [])
        except (OSError, ValueError):
            self.items = []

    def save(self):
        if not self.path:
            return
        with self.lock:
            data = {"items": self.items[-self.MAX:]}
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def record(self, t):
        """Called when a download finishes."""
        end = t.completed_at or time.time()
        secs = max(0.001, t.active_seconds or (end - (t.last_try or end)))
        size = max(0, t.size)
        item = {"id": t.id + "-" + str(int(end)), "name": t.filename, "url": t.url, "path": t.path,
                "size": size, "category": t.category, "kind": t.kind, "finished": end, "seconds": round(secs, 2),
                "speed": int(size / secs) if size else 0, "description": t.description,
                "scan": t.scan_result, "checksum": t.checksum_result,
                "host": util.host_of(t.url)}
        with self.lock:
            self.items.append(item)
            if len(self.items) > self.MAX:
                del self.items[:len(self.items) - self.MAX]
        self.save()
        return item

    def remove(self, ids):
        ids = set(ids)
        with self.lock:
            self.items = [i for i in self.items if i["id"] not in ids]
        self.save()

    def clear(self):
        with self.lock:
            self.items = []
        self.save()

    def search(self, text="", days=None, category=None):
        q = (text or "").lower().strip()
        since = time.time() - days * 86400 if days else 0
        with self.lock:
            items = list(self.items)
        out = []
        for i in reversed(items):
            if i["finished"] < since:
                continue
            if category and i["category"] != category:
                continue
            if q and q not in (i["name"] + " " + i["url"] + " " + i.get("description", "")).lower():
                continue
            out.append(i)
        return out

    def stats(self, items=None, now=None):
        items = self.search() if items is None else items
        now = now or time.time()
        day0 = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))

        def total(since):
            sel = [i for i in items if i["finished"] >= since]
            return len(sel), sum(i["size"] for i in sel)
        per_day = []
        for d in range(13, -1, -1):
            a = day0 - d * 86400
            b = a + 86400
            sel = [i for i in items if a <= i["finished"] < b]
            per_day.append((time.strftime("%a %d", time.localtime(a)), sum(i["size"] for i in sel), len(sel)))
        cats = {}
        for i in items:
            c = cats.setdefault(i["category"], [0, 0])
            c[0] += 1
            c[1] += i["size"]
        hosts = {}
        for i in items:
            h = hosts.setdefault(i.get("host", ""), [0, 0])
            h[0] += 1
            h[1] += i["size"]
        timed = [i for i in items if i["size"] > 1024 * 1024 and i["seconds"] > 0.5]
        return {
            "today": total(day0), "week": total(day0 - 6 * 86400), "month": total(day0 - 29 * 86400),
            "all": (len(items), sum(i["size"] for i in items)),
            "avg_speed": (sum(i["size"] for i in timed) / sum(i["seconds"] for i in timed)) if timed else 0,
            "fastest": max(timed, key=lambda i: i["speed"]) if timed else None,
            "largest": max(items, key=lambda i: i["size"]) if items else None,
            "per_day": per_day,
            "categories": sorted(cats.items(), key=lambda kv: -kv[1][1]),
            "hosts": sorted(((h, v) for h, v in hosts.items() if h), key=lambda kv: -kv[1][1])[:5],
        }
