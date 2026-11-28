# NetCheck

[![CI](https://github.com/Ltifi-Aya/netcheck-devops/actions/workflows/ci.yml/badge.svg)](https://github.com/Ltifi-Aya/netcheck-devops/actions/workflows/ci.yml)

NetCheck vérifie régulièrement que des services réseau répondent (un serveur DNS, un site web, une base de données...), mesure le temps qu'ils mettent à répondre, et affiche le résultat sur une page web, dans une API et sous forme de métriques Prometheus.

J'ai construit ce projet pour pratiquer ce que je veux faire en stage : relier mes bases en réseau au monde DevOps. Il tourne dans trois conteneurs Docker et chaque modification passe automatiquement par une chaîne d'intégration continue.

![Tableau de bord NetCheck](docs/dashboard-v1.png)

## Ce que fait le projet

- Il ouvre une connexion TCP vers chaque cible et mesure la latence.
- Il garde l'historique des 50 dernières vérifications de chaque cible dans Redis.
- Il expose les résultats de trois façons : une page web, une API JSON et un endpoint `/metrics` au format Prometheus.

Sur la capture, on voit bien la différence entre les services locaux (Redis et nginx, environ 2 ms, car ils sont dans le même réseau Docker) et les services sur Internet (DNS de Google et GitHub, entre 25 et 35 ms).

## Architecture

```mermaid
flowchart LR
    U[Navigateur] -->|port 8080| N[nginx]
    subgraph frontend[réseau frontend]
      N --> A[NetCheck - Flask + Gunicorn]
    end
    subgraph backend[réseau backend]
      A --> R[(Redis)]
    end
    A -.->|tests TCP| T[Cibles surveillées]
```

- **nginx** sert de reverse proxy. C'est le seul conteneur accessible depuis l'extérieur.
- **NetCheck** est l'application Python qui fait les vérifications.
- **Redis** stocke l'historique.

Les conteneurs sont répartis sur deux réseaux. Redis n'est que sur le réseau `backend` : ni nginx ni l'extérieur ne peuvent le joindre. C'est le même principe qu'une segmentation en VLAN.

Côté sécurité, l'application tourne avec un utilisateur non privilégié (pas en root), Docker vérifie régulièrement qu'elle répond grâce à un healthcheck, et nginx ajoute quelques en-têtes de sécurité.

## Lancer le projet

Il faut Docker et Docker Compose.

```bash
git clone https://github.com/Ltifi-Aya/netcheck-devops.git
cd netcheck-devops
docker compose up -d --build
```

Ensuite, ouvrir http://localhost:8080.

Pour tout arrêter :

```bash
docker compose down
```

### Les adresses disponibles

| Adresse | Rôle |
|---|---|
| `/` | Tableau de bord, rafraîchi toutes les 30 secondes |
| `/api/checks` | Lance les vérifications et renvoie le résultat en JSON |
| `/api/history/<nom>` | Historique d'une cible |
| `/metrics` | Métriques Prometheus : `netcheck_target_up` et `netcheck_latency_ms` |
| `/health` | Vérifie que l'application tourne (utilisé par Docker et par la CI) |

### Choisir les cibles

Les cibles se règlent dans `docker-compose.yml`, avec la variable `TARGETS`, au format `nom=hôte:port` :

```yaml
TARGETS: "dns-google=8.8.8.8:53,intranet=10.0.0.10:443,ssh-serveur=192.168.1.20:22"
```

## Intégration continue

À chaque push, GitHub Actions :

1. vérifie le code avec `ruff` ;
2. lance les 11 tests avec `pytest` ;
3. construit l'image Docker ;
4. démarre le conteneur et vérifie qu'il répond sur `/health` ;
5. publie l'image sur GitHub Container Registry (uniquement sur `main`).

## Ce que j'ai appris en le mettant en ligne

La première version de la CI ne passait pas, et c'est ce qui m'a le plus appris :

- **Le nom de l'image était refusé.** Docker n'accepte que des minuscules dans les noms d'images, et mon nom d'utilisateur GitHub en contient. J'ai converti le nom en minuscules directement dans le workflow.
- **La publication de l'image était refusée.** GitHub ne savait pas à quel dépôt rattacher l'image. J'ai ajouté le label `org.opencontainers.image.source` dans le Dockerfile et donné à l'image le même nom que le dépôt.
- **Faire tourner Docker sous Windows** demande WSL. Je l'ai installé et configuré pour ce projet.

## Lancer les tests sans Docker

```bash
python -m venv .venv
source .venv/bin/activate      # sous Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
ruff check .
pytest -v
```

Sans Redis, l'historique est simplement gardé en mémoire.

## Organisation du code

```
app/
  __init__.py      application Flask et routes
  checks.py        lecture des cibles et test de connexion TCP
  storage.py       historique (Redis ou mémoire)
  templates/       page web
tests/             tests automatiques
nginx/nginx.conf   configuration du reverse proxy
Dockerfile         construction de l'image
docker-compose.yml lancement des trois conteneurs
.github/workflows/ci.yml   intégration continue
```

## Prochaines étapes

- Un tableau de bord plus complet : graphique de latence dans le temps et ajout de cibles depuis la page.
- Prometheus et Grafana dans le docker-compose, pour collecter et afficher les métriques.
- Des alertes quand une cible tombe.
- Un déploiement sur AWS, avec Terraform.

## Auteure

Aya Ltifi, élève ingénieure en Systèmes, Réseaux et Télécommunications (UPSSITECH, Toulouse).
[LinkedIn](https://www.linkedin.com/in/ltifi-aya-b290762b5/)
