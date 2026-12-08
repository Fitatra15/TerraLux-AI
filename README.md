---
title: TerraLux AI
emoji: 🌱
colorFrom: green
colorTo: emerald
sdk: docker
app_port: 7860
pinned: false
---

# TerraLux AI 🌍🌾
### Infrastructure de Décision Agronomique Souveraine, Explicable et Multimodale
**Grand-Duché de Luxembourg (Tempéré) & République de Madagascar — Région Diana (Tropical)**

[![Test Suite](https://img.shields.io/badge/pytest-53%20passed-brightgreen.svg)]()
[![Backtesting](https://img.shields.io/badge/Backtest%20Top--3-91.7%25%20(seuil%20%3E%2070%25)-success.svg)]()
[![Guardrails](https://img.shields.io/badge/Agronomic%20guardrails-rule%20based-blue.svg)]()
[![Hosting](https://img.shields.io/badge/EU%20hosting-target%20to%20verify-orange.svg)]()
[![License](https://img.shields.io/badge/license-EUPL--1.2-blue.svg)]()

---

## 💡 Vision et Pitch

> *"TerraLux AI n'est pas une énième application météo. C'est un socle d'aide à la décision qui valorise la donnée spatiale agricole : estimation de résilience des parcelles via un Passeport de Résilience interne, analyse des points de rupture des systèmes agricoles, et collaboration agronomique transnationale avec maîtrise des données. Les grades restent des estimations internes tant qu'un tiers (banque, assureur, registre carbone) ne les a pas auditées."*

Un **moteur de décision agronomique unique** sert simultanément le **Luxembourg** (sécurité d'approvisionnement, transition agro-écologique) et **Madagascar (Diana)** (résilience cyclonique, valorisation de rente), avec une stricte politique d'explicabilité radicale (zéro boîte noire).

---

## 🌟 Les Trois Innovations à Impact Mondial

| Innovation | Ce qu'elle change | Impact & Valeur |
| :--- | :--- | :--- |
| **I1 : Passeport de Résilience** | Synthèse de la donnée agricole en estimation de résilience utilisable en interne. | Analyse des 4 piliers (Sols, Climat, Eau, Santé). Grades internes (**AAA**, AA, A, B) avec **sceau SHA-256** et **QR Code** de vérification d'intégrité ; recevable par une banque ou une assurance uniquement après audit externe. |
| **I2 : Jumeau de Rupture** | Prédit **où et quand** le système agricole s'effondre en premier. | Simulation par graphe de propagation de stress (< 15 km) en cas de sécheresse (>45j) ou de cyclone. Déclenche des contre-mesures d'urgence et cartographie **GeoJSON** interactive. |
| **I3 : Chatbot Fédéré** | Apprentissage fédéré transnational **sans transfert de données brutes**. | Orchestration **FedAvg** entre le noeud Luxembourg et le noeud Diana. **Confidentialité différentielle prouvée ($\epsilon=1.0$)** avec hachage SHA-256 des gradients. |

---

## 📊 Validation Scientifique & Backtesting Empirique

Conformément à la spécification maître, le moteur agronomique a été soumis à un backtest sans fuite de données (data leakage) sur le jeu local de 24 parcelles de démonstration (12 au Luxembourg, 12 dans la région Diana) :

- **Top-1 Accuracy :** **20.8 %** (culture réelle en première position)
- **Top-3 Accuracy :** **91.7 %** (culture réelle dans le Top 3 — seuil de pilotage > 70 % atteint)
- **MRR (Mean Reciprocal Rank) :** **0.535**
- **Verdict :** éligible à un pilote de terrain à condition de récolter davantage de parcelles réelles annotées
- **Rapports :** générés dans `reports/backtest_report_*.html` et consultables via l'API `/backtest/*`

> Ces chiffres portent sur le jeu de démonstration local ; ils ne constituent pas une validation statistique sur l'exploitation réelle.

---

## 🤖 Chatbot V2 : Mémoire, Feedback & Guardrails Stricts

L'agent conversationnel (`chat_agent.py`) est grounded sur les outils réels (zero-hallucination) :
1. **Mémoire de session :** Rétention et continuité du contexte sur les 10 derniers échanges (`chat_sessions`, `chat_messages`).
2. **Système de Feedback :** Évaluation utilisateur persistée (`POST /chat/feedback`).
3. **Guardrails agronomiques :** refus des sujets hors périmètre :
   - **Pesticides chimiques :** Zéro dosage ; renvoi vers les autorités agréées (**ASTA** au Luxembourg, **DRAE** à Madagascar).
   - **Médecine / Vétérinaire :** Refus des questions de santé animale ou humaine.
   - **Rendements :** Formulation probabiliste (pas de fausse promesse quantitative).
4. **Benchmark (`eval_chatbot.py`) :** 30 questions de test étalonnées ; le score doit être publié après chaque exécution, sans valeur forfaitaire.

---

## 🔒 Souveraineté Européenne, RGPD & Auditabilité

- **Cible d'hébergement UE :** `docker-compose.eu.yml` préparé pour Scaleway / Exoscale (Bissen) / OVHcloud ; le fournisseur effectivement utilisé doit être vérifié sur le déploiement, et l'absence de transfert hors UE n'est certifiable qu'après audit du fournisseur et des appels API.
- **Droit à l'effacement (Art. 17 RGPD) :** Endpoint `DELETE /parcels/{id}/photos` purgeant physiquement les fichiers du disque et de la base.
- **Registre Art. 30 du RGPD :** Endpoint `GET /compliance/registre` exposant les 4 activités de traitement formelles.
- **Auditabilité des inférences LLM :** Chaque échange est tracé par empreinte SHA-256 dans `llm_audit` (`GET /audit/llm`).
- **Dossiers documentaires complets :**
  - [compliance/DPIA_simplifie.md](compliance/DPIA_simplifie.md) : Analyse d'impact relative à la protection des données.
  - [compliance/registre_traitements_art30.md](compliance/registre_traitements_art30.md) : Registre officiel des traitements.
  - [compliance/guide_souverainete_cloud.md](compliance/guide_souverainete_cloud.md) : Guide d'architecture anti-Cloud Act.

---

## 🚀 Démarrage Rapide

### 1. Avec Docker Compose Souverain Européen
```bash
# Cloner le dépôt
git clone https://github.com/terralux-consortium/terralux-ia.git
cd terralux-ia

# Démarrer l'infrastructure complète souveraine
docker compose -f docker-compose.eu.yml up -d --build

# Vérifier la santé du système
curl http://localhost:8000/health
```

### 2. En Développement Local (Python 3.10)
```bash
# Créer et activer l'environnement virtuel
python -m venv venv
.\venv\Scripts\activate      # Windows
# source venv/bin/activate   # Linux/macOS

# Installer les dépendances
pip install -r requirements.txt

# Initialiser et peupler la base avec les 6 points calibrés
python data_ingestion.py
python db_seed.py

# Lancer la suite complète (74 tests unitaires et d'intégration)
pytest -q

# Lancer l'API FastAPI et le serveur d'évaluation
uvicorn app.main:app --reload --port 8000
```

### Variables d'environnement (Render / `.env`)
| Variable | Rôle |
|---|---|
| `GROQ_API_KEY` | Active `llama-3.3-70b-versatile` (Groq, OpenAI-compatible). Sans clé : repli `rule-engine-local`. |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` | Fournisseur alternatif compatible OpenAI. |
| `TAVILY_API_KEY` | Recherche web agricole documentée pour les plans de restauration ; repli catalogue si absente. |
| `JWT_SECRET`, `SECRET_KEY` | Sceaux et sessions (valeurs générées par Render). |
| `DATABASE_URL` | `sqlite:///./terralux.db` en démo ; PostgreSQL managé en production. |
| `UPLOAD_DIR` | Dossier des photos feuille/sol (plafond 8 Mo par fichier). |

Aucun identifiant ne doit être commité ; les clés sont des secrets Render synchronisés (`sync: false` dans `render.yaml`).

---

## 📑 Endpoints API Clés (Documentation interactive : `http://localhost:8000/docs`)

### Core V1
- `GET /parcels` & `POST /parcels` : Gestion des parcelles avec géodétection automatique (LUX / MDG).
- `GET /parcels/{id}/recommendation` : Top 3 cultures avec justifications agronomiques complètes.
- `GET /parcels/{id}/soil` : Profil de richesse du sol 3D multi-profondeurs (0-5, 5-15, 15-30 cm).
- `POST /diagnosis/multimodal` : Fusion tardive ICC (60% image, 25% climat, 15% sol).
- `GET /parcels/{id}/report.pdf` : Export PDF du rapport agronomique de parcelle.

### V2 & Innovations
- `POST /backtest/run` : Exécution du protocole de backtesting certifié sur vérité terrain.
- `GET /backtest/report/{run_id}` : Visualisation du rapport HTML autonome d'audit.
- `POST /chat` & `POST /chat/feedback` : Chatbot V2 avec mémoire, guardrails et audit.
- `POST /passport/{parcel_id}` : Émission du Passeport de Résilience interne avec sceau SHA-256 (**I1**).
- `GET /passport/{parcel_id}/pdf` : Téléchargement du PDF officiel avec QR Code.
- `GET /passport/verify/{hash}` : Vérification publique d'authenticité par empreinte SHA-256.
- `POST /rupture/simulate` & `GET /rupture/geojson` : Jumeau de rupture et cartographie (< 15 km) (**I2**).
- `POST /federated/round` & `GET /federated/status` : Apprentissage fédéré DP $\epsilon=1.0$ (**I3**).
- `DELETE /parcels/{id}/photos` : Droit à l'effacement physique et en base (RGPD Art. 17).
- `GET /compliance/registre` : Registre formel des traitements (RGPD Art. 30).
- `GET /audit/llm` : Journal d'audit souverain des inférences de modèles.

### Phases 1–4 (fiabilité, météo, photos, assistant, reforestation)
- `GET /weather/current`, `/weather/reference`, `/weather/forecast?days=1..16`, `/weather/stage-brief` : temps réel, référence 12 mois glissants, prévision plafonnée à 16 jours, briefs de stade 3–38 mois.
- `GET /parcels/{id}/diseases` : risques maladie par règle climat × culture × stade (observation requise, pas de dose phytosanitaire).
- `POST /parcels/{id}/photo` (`photo_type=leaf|soil`, légende, GPS) et `GET /parcels/{id}/photos`.
- `GET /system/llm-status` : provider actif, modèle (`rule-engine-local` ou Groq/OpenAI), disponibilité externe.
- `GET /reforestation/species`, `/reforestation/plan`, `/tourism/attractions`, `/parcels/{id}/gps-check`.
- Méthodologie et limites : [`docs/METHODOLOGIE.md`](docs/METHODOLOGIE.md) ; conformité : [`docs/AVIS_JURIDIQUE_ET_CONFORMITE.md`](docs/AVIS_JURIDIQUE_ET_CONFORMITE.md).

---

## 📚 Documents de Candidature & Déploiement
- [dossier_financement_EIP_BottomUp.md](dossier_financement_EIP_BottomUp.md) : Dossier de subvention Ministère de l'Agriculture (348 500 €).
- [plan_pilote_3mois.md](plan_pilote_3mois.md) : Plan de déploiement opérationnel sur 10 exploitations (Luxembourg & Diana).
