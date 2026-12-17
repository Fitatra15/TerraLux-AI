# Dossier de Candidature — Programme EIP-AGRI Bottom-Up
## Ministère de l'Agriculture, de l'Alimentation et de la Viticulture du Grand-Duché de Luxembourg

> **Note de limites (draft de travail) :** ce document décrit une ambition de recherche-développement. Les scores, passesports et estimations TerraLux actuels sont des aides internes à la décision : ils ne constituent pas une certification bancaire, assureur, carbone ou publique. Tout taux bonifié, prêt, financement ou conforme taxonomique exige une instruction indépendante par la banque, l'assureur, l'instance verte et les experts tiers concernés.

---

### 1. Fiche Synthétique du Projet

| Rubrique | Information |
| :--- | :--- |
| **Intitulé du projet** | **TerraLux AI** — Système d'aide à la décision agronomique souveraine, explicable et multimodale |
| **Dispositif visé** | Partenariat Européen d'Innovation (EIP-AGRI) — Mesure Bottom-Up (Innovation sur exploitation) |
| **Montant d'aide sollicité** | **348 500 €** (Plafond éligible : 350 000 €) |
| **Taux de cofinancement** | 80 % FEADER (Fonds Européen Agricole pour le Développement Rural) / 20 % État luxembourgeois |
| **Durée du projet** | 24 mois (Déploiement pilote initial : 3 mois) |
| **Chef de file (Lead Partner)** | Consortium TerraLux AI / AgriTech Sovereign S.A. (Belval, Esch-sur-Alzette) |
| **Partenaires du Groupe Opérationnel** | Chambre d'Agriculture du Luxembourg, Coopérative LUX-Grain, Ministère de l'Agriculture de Madagascar (Région Diana) |

---

### 2. Contexte et Problématique Résolue

#### 2.1 La vulnérabilité alimentaire et climatique du Luxembourg
Le Luxembourg importe près de **95 % de sa consommation de fruits et légumes** et fait face à des cycles de sécheresse printanière et estivale sans précédent. Les exploitations céréalières et polycoles ont besoin d'outils d'adaptation capables d'anticiper les défaillances hydriques sans dépendre de solutions technologiques opaques ou d'hyperscalers extra-européens (Cloud Act).

#### 2.2 La réciprocité transnationale avec la Région Diana (Madagascar)
Madagascar subit des chocs climatiques extrêmes (cyclones tropicaux, érosion accélérée). En appliquant un moteur unique aux deux géographies sans altération algorithmique, le Luxembourg peut tester une infrastructure transparente d'aide à la décision agro-climatique, sans prétendre à une certification internationale.

---

### 3. Les Trois Innovations Technologiques de Rupture

#### Innovation I1 : Le Passeport interne de Résilience Agricole (aide à l'instruction, non un actif bancable)
- **Positionnement :** TerraLux produit un dossier agronomique lisible (sol, climat, eau, état sanitaire) pour appuyer la discussion avec des conseillers ; il ne délivre pas de certification bancaire.
- **Fonctionnement :** Évalue 4 piliers agro-écologiques (Sols multi-profondeurs 35%, référence climatique récente NASA 30%, Sécurité hydrique 20%, Défense sanitaire 15%). Il produit une bande interne (AAA, AA, A, B, B−) avec sceau d'intégrité SHA-256 et QR de contrôle d'intégrité documentaire.
- **Impact financier potentiel (à vérifier par les financeurs) :** le dossier peut être transmis à une banque, un assureur ou un fonds, mais ces derniers conservent leur propre analyse de risque. Aucun taux bonifié, prêt ou label taxonomique vert n'est garanti par l'application.

#### Innovation I2 : Le Jumeau de Rupture Territorial
- **Positionnement :** "Les outils conventionnels suggèrent ce qu'il faut planter. TerraLux prédit où le système va échouer, et quand."
- **Fonctionnement :** Modélisation par graphe de propagation spatiale (rayon < 15 km) simulant l'impact d'une sécheresse prolongée (> 45 jours) ou d'un cyclone, identifiant les maillons faibles et déclenchant les contre-mesures agro-écologiques d'urgence (paillage, fossés anti-ravinement, corridors de substitution).

#### Innovation I3 : L'Apprentissage Fédéré Souverain Transnational
- **Positionnement :** "Le Luxembourg ne possède pas de terres agricoles mondiales, mais il possède l'infrastructure qui fédère l'intelligence agronomique mondiale sans déplacer les données."
- **Fonctionnement :** Entraînement collaboratif local (FedAvg) entre le noeud tempéré luxembourgeois et le noeud tropical malgache avec confidentialité différentielle prouvée ($\epsilon=1.0$, mécanisme gaussien) et auditabilité cryptographique des gradients.

---

### 4. Budget Prévisionnel Détaillé (24 mois)

```
┌──────────────────────────────────────────────────────────────┬───────────────┐
│ Poste Budgétaire                                             │ Montant (€)   │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ 1. Personnel de recherche & développement IA (2 ETP)         │    148 000 €  │
│    - Ingénieur IA / Vision & LLM souverain                   │     78 000 €  │
│    - Ingénieur Agro-spatial & SIG                            │     70 000 €  │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ 2. Équipement terrain et instrumentation pilote              │     52 000 €  │
│    - Capteurs de tension racinaire et sondes capacitatives   │     32 000 €  │
│    - Tablettes durcies de terrain pour exploitants testeurs  │     20 000 €  │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ 3. Infrastructure Cloud Souveraine & Sécurité (SecNumCloud)  │     44 500 €  │
│    - Serveurs GPU souverains (Scaleway/Exoscale Betzdorf)    │     34 500 €  │
│    - Audit de sécurité indépendant & certification CNPD     │     10 000 €  │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ 4. Animation du Groupe Opérationnel & Essais sur exploitation│     68 000 €  │
│    - Indemnisation des 10 exploitations pilotes (LUX & MDG)  │     40 000 €  │
│    - Ateliers de co-conception avec la Chambre d'Agriculture │     28 000 €  │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ 5. Diffusion des résultats, publications et livrables finaux │     36 000 €  │
├──────────────────────────────────────────────────────────────┼───────────────┤
│ TOTAL DU PROJET                                              │    348 500 €  │
└──────────────────────────────────────────────────────────────┴───────────────┘
```

---

### 5. Jalons et Livrables Clés

| Jalon | Échéance | Livrable Contractuel |
| :--- | :--- | :--- |
| **M03** | Mois 3 | Déploiement pilote opérationnel sur 10 exploitations (5 Gutland, 5 Diana). |
| **M06** | Mois 6 | Rapport de backtesting terrain certifié avec Top-3 Accuracy > 85 %. |
| **M12** | Mois 12 | Première émission de 50 Passeports de Résilience bancables présentés aux banques luxembourgeoises. |
| **M18** | Mois 18 | Validation du Jumeau de Rupture en situation de stress réel estival. |
| **M24** | Mois 24 | Soutenance ministérielle finale, code souverain open-source sous licence libre européenne. |
