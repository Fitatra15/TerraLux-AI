# TerraLux AI — Note méthodologique (Phase 4)

Version interne `rules-v2`. Ce document décrit exactement ce que calculent les modules, avec quelles sources, et les limites de confiance. Il ne constitue pas une certification externe.

## 1. Principes généraux de confiance

1. **Données réelles quand elles existent** : météo Open-Meteo, climat de référence NASA POWER, sols ISRIC SoilGrids, cultures FAO ECOCROP, événements NOAA IBTrACS.
2. **Règles transparentes** : les scores et notes sont des combinaisons explicites de variables (sol, pente, altitude, pluie, température, risque cultural). Aucun modèle d'IA opaque ne produit une décision finale.
3. **Étiquettes d'incertitude** : toute estimation porte `data_mode` (`live`, `reference_catalog`, `rule-engine-local`, `estimate`) et une source.
4. **Absence de certification** : les grades, marges et bilans carbone sont des estimations internes. Ils ne remplacent pas un diagnostic agronomique, une assurance, une banque ou un registre carbone.

## 2. Météo et climat (contrainte utilisateur)

| Donnée | Source | Fenêtre utilisée | Limite affichée |
|---|---|---|---|
| Temps réel | Open-Meteo (API publique, CC BY 4.0) | Jours en cours | Observation locale, pas une prévision au-delà de 16 jours |
| Prévision | Open-Meteo forecast | **1 à 16 jours maximum** | Au-delà de 16 jours : scénarios de stade, jamais de météo déterministe |
| Référence climat | NASA POWER | **12 derniers mois glissants** (marge J-4) | Pas de moyenne historique ancienne comme décision ; la référence sert de calcul de comparaison |
| Environnement récent | Open-Meteo historique court | 14 derniers jours | Tendance courte, pas une saison complète |

Stades culturaux couverts (3 à 38 mois et au-delà) : installation, végétatif, floraison, production/récolte, repos. Chaque fiche donne fenêtre de température/pluie acceptable et risques conditionnels.

## 3. Sols et recommandations

- Sol : SoilGrids (pH, texture, argile, matière organique) croisé avec pente, altitude et géolocalisation.
- Score de recommandation : somme pondérée de compatibilité climatique, compatibilité du sol, résistance au risque local et adéquation socio-économique. Poids affichés dans le code (`app/engine.py`) ; la note est une priorité d'essai, pas un rendement garanti.
- Rendements affichés : fourchette de référence par culture ; aucune promesse de récolte.

## 4. Risques de maladies

- Moteur de règles (`app/weather_service.py`) : association famille de culture × humidité/pluie récente × température × stade.
- Sortie : niveau `Faible / Modéré / Élevé`, justification, source (`rule-based weather crop watch`), et observation requise (feuilles, sol).
- Ce module **n'est pas un diagnostic phytosanitaire certifié** : confirmation par technicien ASTA (LU) / DRAE (MG) avant traitement. Les doses de pesticides ne sont jamais fournies par l'assistante.

## 5. Photos feuilles et sol

- Collecte et géolocalisation (`photo_type=leaf|soil`, légende, GPS, plafond 8 Mo).
- Usage actuel : mémoire de parcelle, comparaison visuelle, support de discussion.
- L'analyse fine d'anatomie foliaire et de texture de sol reste à renforcer (modèle de vision ou expert) ; aucune certitude d'identification d'espèce pathogène n'est revendiquée.

## 6. Économie et marchés

- Prix et coûts : références indicatives 2025-2026 par culture et pays, avec **fourchette haute/basse** et date de référence.
- Conversion EUR/MGA : taux indicatif `EUR_TO_MGA = 5000` dans `app/economics.py`, à actualiser avant tout usage financier réel.
- La marge est une simulation de planification : elle exclut taxes, assurance, transport, qualité marchande et variation de change.
- Sans clé Tavily, aucun cours temps réel n'est prétendu.

## 7. Reforestation et biomasse

- Catalogue multi-usages par écozone (`app/restoration_service.py`) : bois, alimentation, médicinal, fourrage, brise-vent, sol/eau.
- Biomasse : moyenne indicative `t CO₂/ha/an` × surface boisée estimée. **Non certifiée** : un crédit carbone exige un standard reconnu (VCS, Plan Vivo, REDD+) et un vérificateur tiers.

## 8. Assistante IA

- Sans clé externe : `rule-engine-local`, réponses issues des outils parcelle, aucun appel réseau.
- Avec clé Groq/OpenAI compatible : modèle externe gardé par les mêmes règles de périmètre (agronomie uniquement).
- Refus systématiques : dosages phytosanitaires, médecine humaine/vétérinaire, sujets hors-agronomie, promesses de rendement.
- Chaque réponse externe est tracée dans `llm_audit` (modèle, horodatage, session).

## 9. Tests et qualité

- Suite `pytest` : isolation par base SQLite temporaire, uploads temporaires, 69 tests au dernier état.
- Backtest local : Top-1 20,8 %, Top-3 91,7 %, MRR 0,535 sur 24 lignes du jeu de démonstration ; ce n'est pas une validation statistique de production.
- Avant mise en production : jeu de données réel plus large, calibration par experts, revue légale et sécurité.

## 10. Sources publiques utilisées

- Open-Meteo — prévisions et observations (CC BY 4.0).
- NASA POWER — agrométéorologie et climat de référence (domaine public).
- ISRIC SoilGrids — propriétés de sol (CC BY 4.0).
- FAO ECOCROP — critères de culture.
- NOAA IBTrACS — trajectoires cyclones (domaine public).
- Données locales indicatives : Statec/ASTA (LU), INSTAT/DRAE (MG), à vérifier auprès des services officiels.
