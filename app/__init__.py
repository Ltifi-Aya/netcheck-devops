"""NetCheck : petit service de supervision de disponibilité réseau."""
import os
import time

from flask import Flask, jsonify, render_template

from .checks import parse_targets, tcp_check
from .incidents import slo_report, track
from .storage import make_store

DEFAULT_TARGETS = "dns-google=8.8.8.8:53,github=github.com:443,redis=redis:6379"


def create_app(store=None, targets=None, clock=time.time):
    app = Flask(__name__)
    app.config["TARGETS"] = parse_targets(targets or os.getenv("TARGETS", DEFAULT_TARGETS))
    app.config["TIMEOUT"] = float(os.getenv("CHECK_TIMEOUT", "2"))
    app.config["SLO_TARGET"] = float(os.getenv("SLO_TARGET", "99.9"))
    app.store = store or make_store(os.getenv("REDIS_URL"))

    def run_checks():
        results = []
        for t in app.config["TARGETS"]:
            r = tcp_check(t["host"], t["port"], timeout=app.config["TIMEOUT"])
            r["name"] = t["name"]
            r["timestamp"] = int(clock())
            app.store.record(r)
            track(app.store, r, clock())
            results.append(r)
        return results

    def slo_all():
        now = clock()
        incidents = app.store.incidents()
        return [
            slo_report(incidents, t["name"], app.store.first_seen(t["name"], now), now,
                       app.config["SLO_TARGET"])
            for t in app.config["TARGETS"]
        ]

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/checks")
    def api_checks():
        return jsonify(run_checks())

    @app.get("/api/history/<name>")
    def api_history(name):
        return jsonify(app.store.history(name))

    @app.get("/api/incidents")
    def api_incidents():
        return jsonify(app.store.incidents())

    @app.get("/api/slo")
    def api_slo():
        return jsonify(slo_all())

    @app.get("/metrics")
    def metrics():
        lines = [
            "# HELP netcheck_target_up 1 si la cible répond, 0 sinon",
            "# TYPE netcheck_target_up gauge",
        ]
        for r in run_checks():
            lines.append(f'netcheck_target_up{{target="{r["name"]}"}} {1 if r["up"] else 0}')
            if r["latency_ms"] is not None:
                lines.append(f'netcheck_latency_ms{{target="{r["name"]}"}} {r["latency_ms"]}')
        lines += [
            "# HELP netcheck_availability_percent Disponibilité mesurée sur la fenêtre",
            "# TYPE netcheck_availability_percent gauge",
        ]
        for rep in slo_all():
            for window, w in rep["windows"].items():
                lines.append(
                    f'netcheck_availability_percent{{target="{rep["name"]}",window="{window}"}} '
                    f'{w["availability"]}'
                )
        return "\n".join(lines) + "\n", 200, {"Content-Type": "text/plain; version=0.0.4"}

    @app.get("/")
    def index():
        return render_template("index.html", results=run_checks())

    return app