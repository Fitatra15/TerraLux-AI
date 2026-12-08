# TerraLux AI — Revue juridique et conformité (brouillon interne Phase 4)

> Document de travail. Faire relire par un avocat spécialisé (droit numérique, agriculture, environnement) avant toute communication externe, financement ou assurance.

## 1. Statut du produit

TerraLux AI est un **outil d'aide à la décision agronomique**, et non :
- un organisme certificateur agricole, forestier ou carbone ;
- un établissement de crédit, une assurance ou un conseiller financier réglementé ;
- un service de santé humaine ou vétérinaire ;
- un distributeur de produits phytosanitaires.

Les termes « bancable », « certifié », « garanti », « crédit carbone vérifié » ne doivent apparaître dans aucune interface tant qu'aucun tiers accrédité n'a délivré la certification correspondante.

## 2. Données personnelles et géolocalisation

- Les photos de parcelles peuvent contenir des coordonnées GPS et, accessoirement, des éléments identifiants (bâtiments, personnes). Appliquer le principe de minimisation : pas de photo de visage, pas de document d'identité dans les images.
- Conservation : durée limitée aux besoins du suivi cultural ; suppression sur demande du propriétaire.
- Droits des personnes : accès, rectification, suppression, limitation (références RGPD UE et loi malgache sur les données à adapter avec le conseiller local).
- Le registre de traitement existe dans `compliance/registre_traitements_art30.md` et la DPIA simplifiée dans `compliance/DPIA_simplifie.md` ; à mettre à jour après chaque nouveau module (photos, tourisme, météo).
- Transmissions à des modèles externes (Groq, OpenAI) : aucune donnée personnelle identifiante ne doit être envoyée ; privilégier les requêtes agronomiques anonymisées.

## 3. Règles sectorielles

### Luxembourg
- Conseil phytosanitaire : orientation vers l'**ASTA** (Administration des services techniques de l'agriculture) et les bonnes pratiques agricoles ; l'application ne calcule ni ne recommande de dose de pesticide.
- Données agricoles et statistiques : croiser les publications officielles (Statec, ministère de l'Agriculture, de la Viticulture et du Développement rural).

### Madagascar (région Diana)
- Orientation vers la **DRAE** (Direction Régionale de l'Agriculture et de l'Élevage) et les services locaux pour les conseils culturaux et phytosanitaires.
- Respect des réglementations foncières locales (titres, concessions, zones protégées) : l'outil ne délivre aucun droit d'occupation du sol.
- Espèces protégées : vérifier la liste CITES et les aires protégées avant tout projet d'introduction d'essence ; le catalogue proposé est une liste de réflexion, pas une autorisation de plantation.

## 4. Carbone, forêt et environnement

- Les bilans de biomasse sont des **estimations internes** ; aucun crédit carbone n'est émis, vendu ou garanti.
- Tout projet de compensation nécessite : standard reconnu, ligne de base mesurée, additionnalité, permanence, fuites, vérification indépendante et registre reconnu.
- Les espèces exotiques potentiellement envahissantes doivent être évaluées avant plantation (analyse de risque environnemental).

## 5. Responsabilité et limites de l'IA

- L'assistante refuse les questions médicales/vétérinaires et les dosages de pesticides.
- Les prévisions météo au-delà de 16 jours ne sont pas affichées comme certaines ; seuls des scénarios de stade sont fournis.
- Les rendements, marges et scores sont des fourchettes de travail ; les décisions réelles engagent l'exploitant et son conseiller.
- Journal d'audit des appels LLM (`llm_audit`) conservé à des fins de traçabilité, avec modèle utilisé et horodatage.

## 6. Propriété intellectuelle et licences

- Code applicatif : définir une licence explicite dans `LICENSE` avant publication publique (la référence privée GitHub ne dispense pas de choix de licence).
- Données tierces : respecter les conditions des sources (Open-Meteo CC BY 4.0, SoilGrids CC BY 4.0, NASA/NOAA domaine public, FAO ECOCROP conditions FAO).
- Images de l'interface et icônes : vérifier les licences des paquets npm et des illustrations.

## 7. Déploiement et sécurité

- Variables sensibles (`GROQ_API_KEY`, `JWT_SECRET`, `SECRET_KEY`) : stockées dans les secrets Render, jamais dans le dépôt ni le code.
- Base SQLite sur plan gratuit Render : **volatile** (disque éphémère) ; pour la production réelle, migrer vers une base managée (Postgres) avec sauvegarde automatisée.
- `CORS_ORIGINS=["*"]` en développement : restreindre aux domaines de production.
- Uploads : plafond de taille, types de fichiers contrôlés, antivirus/scan à ajouter avant production publique.
- Vérification d'identité/passeport : le sceau SHA-256 garantit l'intégrité du document, pas l'authenticité légale du titre ; ne pas le présenter comme une vérification officielle.

## 8. Points à faire valider par un professionnel

1. DPO/avocat : registre de traitement et base légale des données GPS/photos.
2. Avocat agricole : statut des conseils et clauses de non-garantie dans les conditions d'utilisation (`/terms`).
3. Spécialiste environnemental : liste d'espèces et règle carbone avant toute communication climatique.
4. Expert cybersécurité : durcissement Render, gestion des secrets et durées de rétention.
