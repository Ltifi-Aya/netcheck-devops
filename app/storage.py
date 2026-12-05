"""Stockage de l'historique et des incidents (Redis, ou mémoire en local / en test)."""
import json
from collections import defaultdict, deque

HISTORY_SIZE = 50
INCIDENTS_SIZE = 200


class MemoryStore:
    def __init__(self):
        self._data = defaultdict(lambda: deque(maxlen=HISTORY_SIZE))
        self._open = {}
        self._closed = deque(maxlen=INCIDENTS_SIZE)
        self._first_seen = {}

    def record(self, result):
        self._data[result["name"]].appendleft(result)

    def history(self, name):
        return list(self._data.get(name, []))

    # --- incidents ---
    def open_incident(self, name):
        return self._open.get(name)

    def start_incident(self, incident):
        self._open[incident["name"]] = incident

    def end_incident(self, incident):
        self._open.pop(incident["name"], None)
        self._closed.appendleft(incident)

    def incidents(self):
        """Incidents en cours puis terminés, du plus récent au plus ancien."""
        ongoing = sorted(self._open.values(), key=lambda i: i["start"], reverse=True)
        return ongoing + list(self._closed)

    def first_seen(self, name, now):
        return self._first_seen.setdefault(name, now)


class RedisStore:
    def __init__(self, url):
        import redis

        self._r = redis.Redis.from_url(url, decode_responses=True)

    def record(self, result):
        key = f"netcheck:{result['name']}"
        self._r.lpush(key, json.dumps(result))
        self._r.ltrim(key, 0, HISTORY_SIZE - 1)

    def history(self, name):
        return [json.loads(x) for x in self._r.lrange(f"netcheck:{name}", 0, -1)]

    # --- incidents ---
    def open_incident(self, name):
        raw = self._r.hget("netcheck:incidents:open", name)
        return json.loads(raw) if raw else None

    def start_incident(self, incident):
        self._r.hset("netcheck:incidents:open", incident["name"], json.dumps(incident))

    def end_incident(self, incident):
        pipe = self._r.pipeline()
        pipe.hdel("netcheck:incidents:open", incident["name"])
        pipe.lpush("netcheck:incidents:closed", json.dumps(incident))
        pipe.ltrim("netcheck:incidents:closed", 0, INCIDENTS_SIZE - 1)
        pipe.execute()

    def incidents(self):
        ongoing = [json.loads(x) for x in self._r.hvals("netcheck:incidents:open")]
        ongoing.sort(key=lambda i: i["start"], reverse=True)
        closed = [json.loads(x) for x in self._r.lrange("netcheck:incidents:closed", 0, -1)]
        return ongoing + closed

    def first_seen(self, name, now):
        self._r.hsetnx("netcheck:first_seen", name, now)
        return float(self._r.hget("netcheck:first_seen", name))


def make_store(redis_url=None):
    return RedisStore(redis_url) if redis_url else MemoryStore()