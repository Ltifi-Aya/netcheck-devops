"""Suivi des incidents et calcul de la disponibilité face à un objectif (SLO)."""

DAY = 24 * 3600
WINDOWS = {"24h": DAY, "7j": 7 * DAY}


def track(store, result, now):
    """Ouvre un incident quand une cible tombe, le ferme quand elle revient.

    Renvoie "started", "ended" ou None, pour que l'appelant puisse réagir (alerte, journal...).
    """
    name = result["name"]
    store.first_seen(name, now)
    current = store.open_incident(name)
    if not result["up"] and current is None:
        store.start_incident({
            "name": name,
            "start": now,
            "end": None,
            "duration_s": None,
            "step": result.get("failed_step"),
            "cause": result.get("error"),
        })
        return "started"
    if result["up"] and current is not None:
        current["end"] = now
        current["duration_s"] = round(now - current["start"], 1)
        store.end_incident(current)
        return "ended"
    return None


def downtime(incidents, name, start, end):
    """Secondes d'indisponibilité de `name` entre `start` et `end`."""
    total = 0.0
    for inc in incidents:
        if inc["name"] != name:
            continue
        inc_end = inc["end"] if inc["end"] is not None else end
        overlap = min(inc_end, end) - max(inc["start"], start)
        if overlap > 0:
            total += overlap
    return total


def slo_report(incidents, name, first_seen, now, target=99.9):
    """Disponibilité sur 24 h et 7 jours, et budget d'erreur restant sur 7 jours.

    La fenêtre ne remonte jamais avant le début de la surveillance : un service surveillé
    depuis une heure est jugé sur cette heure, pas sur 7 jours.
    """
    report = {"name": name, "target": target, "windows": {}}
    for label, length in WINDOWS.items():
        start = max(now - length, first_seen)
        observed = now - start
        down = downtime(incidents, name, start, now)
        availability = 100.0 if observed <= 0 else 100.0 * (1 - down / observed)
        allowed = (1 - target / 100) * observed
        report["windows"][label] = {
            "observed_s": round(observed, 1),
            "downtime_s": round(down, 1),
            "availability": round(availability, 3),
            "budget_s": round(allowed, 1),
            "budget_left_s": round(allowed - down, 1),
            "meets_target": availability >= target,
        }
    return report