# 🛰️ NetCheck – supervision réseau conteneurisée

![CI](https://github.com/Ltifi-Aya/netcheck-devops/actions/workflows/ci.yml/badge.svg)

**NetCheck** est un petit service de supervision qui vérifie la disponibilité TCP de services réseau (DNS, web, bases de données…), mesure leur latence et expose les résultats sous forme de **tableau de bord web**, d'**API JSON** et de **métriques Prometheus**.

Le projet sert surtout de terrain d'entraînement **DevOps** : conteneurisation, orchestration multi-services, reverse proxy, segmentation réseau entre conteneurs et intégration continue.

## 🏗️ Architecture

```mermaid
flowchart LR
    U[Utilisateur] -->|:8080| N[nginx<br/>reverse proxy]
    subgraph frontend[réseau frontend]
      N --> A[NetCheck<br/>Flask + Gunicorn]
    end
    subgraph backend[réseau backend]
      A --> R[(Redis<br/>historique)]
    end
    A -.->|tests TCP| T[Cibles surveillées<br/>DNS, GitHub, ...]
```

- **nginx** est le seul service exposé à l'extérieur (port 8080).
- **Redis** n'est accessible que sur le réseau `backend` : il n'est pas joignable depuis nginx ni depuis l'hôte.
- L'application tourne avec un **utilisateur non privilégié** et dispose d'un **healthcheck** Docker.

## ⚙️ Pipeline CI/CD (GitHub Actions)

À chaque push ou pull request :
1. **Analyse statique** du code avec `ruff`
2. **Tests unitaires** avec `pytest` (parsing des cibles, tests TCP réels sur un port local, API, métriques)
3. **Construction de l'image Docker**, puis **test du conteneur** (attente du `/health`)
4. Sur `main` : **publication de l'image** sur GitHub Container Registry

## 🚀 Lancer le projet

Prérequis : Docker et Docker Compose.

```bash
git clone https://github.com/Ltifi-Aya/netcheck-devops.git
cd netcheck-devops
docker compose up -d --build
```

Puis ouvrir http://localhost:8080.

| Endpoint | Rôle |
|---|---|
| `/` | Tableau de bord (rafraîchi toutes les 30 s) |
| `/api/checks` | Lance les vérifications et renvoie le résultat en JSON |
| `/api/history/<nom>` | Historique des 50 dernières vérifications d'une cible |
| `/metrics` | Métriques au format Prometheus (`netcheck_target_up`, `netcheck_latency_ms`) |
| `/health` | Sonde de vie utilisée par Docker et la CI |

### Choisir les cibles surveillées
Variable d'environnement `TARGETS`, au format `nom=hôte:port`, séparés par des virgules :

```yaml
TARGETS: "dns-google=8.8.8.8:53,intranet=10.0.0.10:443,ssh-serveur=192.168.1.20:22"
```

## 🧪 Développement local (sans Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
pytest -v
flask --app "app:create_app()" run
```

Sans `REDIS_URL`, l'historique est conservé en mémoire.

## 🗂️ Structure

```
app/
├── __init__.py      # application Flask et routes
├── checks.py        # parsing des cibles et test de connexion TCP
├── storage.py       # historique (Redis ou mémoire)
└── templates/index.html
tests/               # tests unitaires pytest
nginx/nginx.conf     # reverse proxy et en-têtes de sécurité
Dockerfile           # image Python slim, utilisateur non root, healthcheck
docker-compose.yml   # app + Redis + nginx, réseaux frontend / backend
.github/workflows/ci.yml
```

## 🔭 Pistes d'évolution
- Ajouter **Prometheus + Grafana** dans le `docker-compose` pour visualiser les métriques
- Déployer l'application sur **Kubernetes** (Deployment, Service, ConfigMap pour `TARGETS`)
- Ajouter des vérifications **ICMP** et **HTTP** (code de retour, certificat TLS)

## 👩‍💻 Autrice
**Aya Ltifi**, élève ingénieure Systèmes, Réseaux & Télécommunications à UPSSITECH (Toulouse) · [LinkedIn](https://www.linkedin.com/in/ltifi-aya-b290762b5/)
