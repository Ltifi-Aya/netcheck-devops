"""Vérifications de disponibilité réseau."""
import socket
import time


def parse_targets(raw):
    """Transforme "nom=hôte:port,nom2=hôte2:port2" en liste de dictionnaires."""
    targets = []
    for item in filter(None, (p.strip() for p in raw.split(","))):
        name, _, address = item.partition("=")
        host, _, port = address.rpartition(":")
        if not name or not host or not port.isdigit():
            raise ValueError(f"Cible invalide : {item!r} (format attendu nom=hôte:port)")
        port = int(port)
        if not 0 < port < 65536:
            raise ValueError(f"Port hors limites : {port}")
        targets.append({"name": name, "host": host, "port": port})
    return targets


def tcp_check(host, port, timeout=2.0):
    """Tente une connexion TCP et mesure la latence d'établissement."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            latency = round((time.perf_counter() - start) * 1000, 2)
            return {"host": host, "port": port, "up": True, "latency_ms": latency, "error": None}
    except OSError as exc:
        return {"host": host, "port": port, "up": False, "latency_ms": None, "error": str(exc)}
