# NetCheck

[![CI](https://github.com/Ltifi-Aya/netcheck-devops/actions/workflows/ci.yml/badge.svg)](https://github.com/Ltifi-Aya/netcheck-devops/actions/workflows/ci.yml)

Quand un service ne répond plus, la première question est toujours la même : où est-ce que ça casse ? Le nom ne se résout pas ? Le port est fermé ? Le certificat a expiré ? Le serveur répond mais plante ?

NetCheck répond à cette question tout seul, toutes les 5 secondes. Pour chaque service surveillé, il refait le chemin d'une connexion étape par étape et indique celle qui a échoué, avec une explication en clair.

![Démo de NetCheck](docs/netcheck-demo.gif)

*Démo avec des services de test : Redis est coupé pendant l'enregistrement et son tracé devient plat ; api-web renvoie volontairement une erreur 503. Le certificat de github.com est signalé car il expire dans moins de 30 jours.*

## Ce que fait NetCheck

Pour chaque cible, NetCheck enchaîne jusqu'à quatre étapes et s'arrête à la première qui échoue :

| Étape | Ce qui est testé | Exemple de panne détectée |
|---|---|---|
| **DNS** | Le nom se traduit-il en adresse IP ? | `nom introuvable` : le domaine n'existe plus |
| **TCP** | Le port s'ouvre-t-il ? | `port 5432 fermé, rien n'écoute` : le service est arrêté |
| **TLS** | Le certificat est-il valide, et pour combien de temps ? | `certificat refusé (certificate has expired)` |
| **HTTP** | Le serveur répond-il correctement ? | `le serveur répond mais est en erreur (HTTP 503)` |

TLS et HTTP ne sont testés que pour les services web (ports 443, 8443, 80, 8000, 8080). Pour Redis, une base de données ou un serveur DNS, NetCheck s'arrête au TCP.

Un code 404 ou 401 compte comme « en ligne » : le serveur répond, c'est l'application qui refuse la page. Seuls les codes 500 et plus comptent comme une panne.

Les certificats qui expirent dans moins de 30 jours sont signalés en orange, avant qu'ils ne cassent quoi que ce soit.

## Incidents et objectif de disponibilité

NetCheck garde une trace de chaque panne : quand elle a commencé, quand le service est revenu, combien de temps elle a duré, à quelle étape et pour quelle raison. Les incidents sont stockés dans Redis, comme l'historique.

À partir de ces incidents, il calcule la disponibilité de chaque service sur 24 heures et sur 7 jours, et la compare à un objectif (SLO) de 99,9 % par défaut, réglable avec la variable `SLO_TARGET`. Sur 7 jours, 99,9 % autorise environ 10 minutes de panne : c'est le « budget d'erreur ». Le tableau de bord indique pour chaque service si l'objectif est tenu et combien de marge il reste.

Un service n'est jugé que sur la période où il a été surveillé : un service ajouté il y a une heure est évalué sur cette heure, pas sur 7 jours.

## L'interface

Chaque service a son tracé, comme un électrocardiogramme. Le tracé bat tant que le service répond, et la hauteur du pic suit sa latence. Il devient plat dès qu'une étape échoue. Sous chaque tracé, la chaîne DNS → TCP → TLS → HTTP montre l'étape en panne, avec une phrase qui explique ce que ça veut probablement dire et depuis quand (« Depuis 3 min. La machine répond, mais rien n'écoute sur ce port : le service est sans doute arrêté. »).

En haut de la page, une phrase résume la situation (« Tout respire normalement. » ou « redis ne répond plus. »), à côté d'un bilan calculé sur l'historique : services en ligne, disponibilité, latence médiane, changements d'état, certificat le plus proche de l'expiration et nombre de pannes par couche. Pour chaque service, une barre montre les 30 dernières vérifications.

Un journal note chaque changement d'état (« redis est revenu après 2 min d'absence »), et un bouton permet d'activer un signal sonore quand un service tombe.

![Tableau de bord NetCheck](docs/dashboard-v2.png)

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
    A -.->|DNS, TCP, TLS, HTTP| T[Cibles surveillées]
```

- **nginx** sert de reverse proxy. C'est le seul conteneur accessible depuis l'extérieur.
- **NetCheck** est l'application Python qui fait les vérifications.
- **Redis** garde l'historique des 50 dernières vérifications de chaque cible.

Redis n'est que sur le réseau `backend` : ni nginx ni l'extérieur ne peuvent le joindre. C'est le même principe qu'une segmentation en VLAN. L'application tourne avec un utilisateur non privilégié, et Docker vérifie régulièrement qu'elle répond grâce à un healthcheck.

## Lancer le projet avec Docker

Il faut Docker et Docker Compose.

```bash
git clone https://github.com/Ltifi-Aya/netcheck-devops.git
cd netcheck-devops
docker compose up -d --build
```

Ensuite, ouvrir http://localhost:8080. Pour voir le tracé s'aplatir en direct : `docker compose stop redis`, puis `docker compose start redis`.

Pour tout arrêter : `docker compose down`.

## Lancer le projet sur Kubernetes

Les fichiers du dossier `k8s/` déploient NetCheck sur un cluster Kubernetes (testé avec le cluster intégré à Docker Desktop). L'image utilisée est celle publiée par la CI sur GitHub Container Registry.

```bash
kubectl apply -f k8s/redis.yaml
kubectl apply -f k8s/netcheck.yaml
kubectl get pods
kubectl port-forward service/netcheck 9090:80
```

Puis ouvrir http://localhost:9090.

Ce que contient le déploiement :

- 2 réplicas de NetCheck derrière un Service, et la configuration des cibles dans une ConfigMap ;
- une **readiness probe** : Kubernetes n'envoie du trafic à un pod que lorsqu'il répond sur `/health` ;
- une **liveness probe** : un pod qui ne répond plus est redémarré automatiquement ;
- des **requêtes et limites de ressources** (CPU et mémoire) pour qu'un pod ne puisse pas monopoliser le nœud ;
- des mises à jour progressives (rolling updates), sans coupure.

## Les adresses disponibles

| Adresse | Rôle |
|---|---|
| `/` | Tableau de bord, mis à jour toutes les 5 secondes |
| `/api/checks` | Lance les vérifications et renvoie le détail de chaque étape en JSON |
| `/api/history/<nom>` | Historique d'une cible |
| `/api/incidents` | Incidents en cours puis terminés : début, fin, durée, étape, cause |
| `/api/slo` | Disponibilité sur 24 h et 7 jours, objectif et budget d'erreur restant |
| `/metrics` | Métriques Prometheus : `netcheck_target_up`, `netcheck_latency_ms` et `netcheck_availability_percent` |
| `/health` | Vérifie que l'application tourne (utilisé par Docker, Kubernetes et la CI) |

Exemple de réponse de `/api/checks` pour une cible en panne :

```json
{
  "name": "base-sql",
  "up": false,
  "failed_step": "tcp",
  "error": "TCP : port 5432 fermé, rien n'écoute (connexion refusée)",
  "steps": [
    {"step": "dns", "ok": true, "ms": 0.4, "detail": "10.0.0.12"},
    {"step": "tcp", "ok": false, "ms": null, "detail": "port 5432 fermé, rien n'écoute (connexion refusée)"}
  ]
}
```

## Choisir les cibles

Les cibles se règlent avec la variable `TARGETS` (dans `docker-compose.yml`, ou dans la ConfigMap pour Kubernetes), au format `nom=hôte:port` :

```yaml
TARGETS: "dns-google=8.8.8.8:53,intranet=intranet.local:443,ssh-serveur=192.168.1.20:22"
```

## Intégration continue

À chaque push, GitHub Actions :

1. vérifie le code avec `ruff` ;
2. lance les 26 tests avec `pytest` ;
3. vérifie que le `docker-compose.yml` est valide ;
4. construit l'image Docker ;
5. démarre le conteneur et vérifie qu'il répond sur `/health` ;
6. publie l'image sur GitHub Container Registry, avec un tag par commit et le tag `latest` (uniquement sur `main`).

Les tests ne dépendent pas d'Internet : ils démarrent eux-mêmes de faux services (un serveur HTTP qui répond 200, un autre qui renvoie une erreur 500, un port fermé, un nom de domaine qui n'existe pas) pour vérifier que chaque type de panne est bien reconnu.

## Ce que j'ai appris en construisant le projet

- **Le nom de l'image était refusé par Docker.** Docker n'accepte que des minuscules dans les noms d'images, et mon nom d'utilisateur GitHub en contient. J'ai converti le nom en minuscules directement dans le workflow.
- **La publication de l'image était refusée.** GitHub ne savait pas à quel dépôt rattacher l'image. J'ai ajouté le label `org.opencontainers.image.source` dans le Dockerfile.
- **NetCheck se surveillait à travers lui-même.** J'avais ajouté nginx dans les cibles. Mais nginx renvoie chaque requête vers NetCheck, qui relance alors toutes les vérifications, dont celle de nginx… NetCheck finissait par s'attendre lui-même jusqu'au délai maximal. J'ai retiré cette cible : surveiller un service à travers lui-même n'a pas de sens.
- **Un espace de trop casse tout en YAML.** Une mauvaise indentation dans `docker-compose.yml` empêchait le projet de démarrer, et la CI ne le voyait pas. J'ai ajouté une étape `docker compose config` dans la CI pour que ce type d'erreur soit bloqué avant d'arriver sur `main`.
- **Kubernetes ne voit pas les images construites en local.** Le cluster de Docker Desktop ne partage pas les images de mon poste. Je déploie donc l'image publiée par la CI, ce qui garantit que le cluster tourne exactement sur la version testée.

## Lancer les tests sans Docker

```bash
python -m venv .venv
source .venv/bin/activate      # sous Windows (Git Bash) : source .venv/Scripts/activate
pip install -r requirements.txt -r requirements-dev.txt
ruff check .
pytest -v
```

Sans Redis, l'historique est simplement gardé en mémoire.

## Organisation du code

```
app/
  __init__.py        application Flask et routes
  checks.py          diagnostic étape par étape : DNS, TCP, TLS, HTTP
  incidents.py       suivi des incidents et calcul de la disponibilité (SLO)
  storage.py         historique et incidents (Redis ou mémoire)
  templates/         tableau de bord
tests/
  test_app.py        routes de l'application
  test_checks.py     lecture des cibles
  test_diagnose.py   étapes DNS et TCP
  test_web.py        étapes TLS et HTTP, avec de faux serveurs
  test_incidents.py  incidents, disponibilité et budget d'erreur
  test_api_incidents.py  API des incidents et du SLO, avec une fausse horloge
k8s/                 déploiement Kubernetes (Deployment, Service, ConfigMap)
nginx/nginx.conf     configuration du reverse proxy
Dockerfile           construction de l'image
docker-compose.yml   lancement des trois conteneurs
.github/workflows/ci.yml   intégration continue
```

## Prochaines étapes

- Envoyer une alerte sur Discord quand un service tombe, après trois échecs de suite pour éviter les fausses alertes.
- Installer Prometheus et Grafana sur le cluster avec Helm, et exposer NetCheck avec un Ingress.
- Exposer le diagnostic comme un outil MCP, pour qu'un assistant IA puisse demander « pourquoi ce service ne répond plus ? ».
- Déployer l'ensemble sur AWS avec Terraform.

## Auteure

Aya Ltifi, élève ingénieure en Systèmes, Réseaux et Télécommunications (UPSSITECH, Toulouse).
[LinkedIn](https://www.linkedin.com/in/ltifi-aya-b290762b5/)
