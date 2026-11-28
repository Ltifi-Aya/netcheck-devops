"""Stockage de l'historique des vérifications (Redis, ou mémoire en local / en test)."""
import json
from collections import defaultdict, deque

HISTORY_SIZE = 50


class MemoryStore:
    def __init__(self):
        self._data = defaultdict(lambda: deque(maxlen=HISTORY_SIZE))

    def record(self, result):
        self._data[result["name"]].appendleft(result)

    def history(self, name):
        return list(self._data.get(name, []))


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


def make_store(redis_url=None):
    return RedisStore(redis_url) if redis_url else MemoryStore()
