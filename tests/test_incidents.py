import pytest

from app.incidents import DAY, downtime, slo_report, track
from app.storage import MemoryStore


def result(up, name="api", error=None, step=None):
    return {"name": name, "up": up, "error": error, "failed_step": step}


def test_un_incident_s_ouvre_puis_se_ferme():
    store = MemoryStore()
    assert track(store, result(True), now=0) is None
    assert track(store, result(False, error="TCP : port fermé", step="tcp"), now=100) == "started"
    assert track(store, result(False), now=105) is None  # toujours en panne : pas de nouvel incident
    assert track(store, result(True), now=160) == "ended"

    [incident] = store.incidents()
    assert incident["start"] == 100 and incident["end"] == 160
    assert incident["duration_s"] == 60
    assert incident["step"] == "tcp" and "port fermé" in incident["cause"]


def test_incident_en_cours_liste_en_premier():
    store = MemoryStore()
    track(store, result(False, name="a"), now=10)
    track(store, result(True, name="a"), now=20)
    track(store, result(False, name="b"), now=30)
    incidents = store.incidents()
    assert incidents[0]["name"] == "b" and incidents[0]["end"] is None
    assert incidents[1]["name"] == "a"


def test_downtime_compte_seulement_la_fenetre():
    incidents = [
        {"name": "api", "start": 50, "end": 150},
        {"name": "api", "start": 900, "end": None},  # toujours en cours
        {"name": "autre", "start": 0, "end": 1000},
    ]
    # fenêtre 100 -> 1000 : 50 s du premier incident + 100 s du second
    assert downtime(incidents, "api", 100, 1000) == 150


def test_slo_sur_une_journee():
    now = 10 * DAY
    incidents = [{"name": "api", "start": now - 3600, "end": now - 3600 + 60}]  # 1 min de panne
    report = slo_report(incidents, "api", first_seen=0, now=now, target=99.9)
    day = report["windows"]["24h"]
    assert day["downtime_s"] == 60
    assert day["availability"] == pytest.approx(100 * (1 - 60 / DAY), abs=1e-3)
    assert day["meets_target"] is True  # 99,93 % >= 99,9 %
    assert day["budget_left_s"] == pytest.approx(0.001 * DAY - 60, abs=0.1)


def test_slo_ne_remonte_pas_avant_le_debut_de_la_surveillance():
    # surveillé depuis 100 s, en panne pendant 50 s : 50 % de disponibilité, pas 99,9 %
    incidents = [{"name": "api", "start": 50, "end": 100}]
    report = slo_report(incidents, "api", first_seen=0, now=100)
    assert report["windows"]["7j"]["availability"] == 50.0
    assert report["windows"]["7j"]["meets_target"] is False