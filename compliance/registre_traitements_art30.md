# Registre des Activités de Traitement (Article 30 RGPD)
## Système TerraLux AI — Fiche d'Enregistrement Officielle

> **Implementation status banner (consolidation audit):** this register distinguishes the **target sovereign architecture** (managed PostgreSQL with at-rest encryption, private S3 volume, EU-only inference) from the **current demo deployment** (Render free plan, ephemeral SQLite file, local disk, optional external LLM keys). Claims below marked **target** are not yet enforced in production until the vendor and infrastructure audit in `docs/AVIS_JURIDIQUE_ET_CONFORMITE.md` §6–7 is completed.

**Organisme responsable du traitement :** Consortium TerraLux AI (Luxembourg & Madagascar)  
**Adresse légale :** 2, Avenue de l'Université, L-4365 Esch-sur-Alzette, Luxembourg  
**Contact DPO :** `dpo@terralux.lu`  
**Dernière mise à jour :** 24 December 2026 (consolidation corrections)

---

### Fiche n° 1 : Recommandation de Cultures et Passeport de Résilience
- **Finalité du traitement :** Calcul scientifique des cultures les plus résilientes, évaluation des points de rupture agronomique et émission du Passeport de Résilience **interne**. Le sceau SHA-256 prouve l'intégrité du document ; il ne certifie pas la valeur agronomique et ne vaut acceptation par une banque ou une assurance qu'après audit externe (`docs/AVIS_JURIDIQUE_ET_CONFORMITE.md` §1).
- **Base légale :** Exécution d'un contrat de service agronomique (Art. 6.1.b RGPD) et intérêt légitime pour la transition écologique (Art. 6.1.f RGPD).
- **Catégories de personnes concernées :** Exploitants agricoles, coopératives céréalières et cacaoyères, agronomes régionaux.
- **Catégories de données personnelles :**
  - Nom, prénom, adresse électronique de l'exploitant
  - Identifiant unique de parcelle et coordonnées GPS (centroïde)
  - Caractéristiques chimiques du sol (pH, SOC, azote)
  - Historique des assolements sur 3 ans
- **Destinataires des données :**
  - L'exploitant titulaire de la parcelle (isolation vérifiée par tests d'isolation multi-tenant)
  - Organismes financiers ou assureurs : uniquement sur présentation du document signé par l'exploitant ; aucun envoi automatisé vers un tiers
  - Ministères de tutelle : données agrégées anonymes si un partenariat est signé
- **Transferts hors Espace Économique Européen (target architecture) :** aucun transfert de données brutes vers des serveurs hors UE n'est prévu. La démo actuelle doit être auditée ; si une clé Groq/OpenAI est configurée, les prompts envoyés au fournisseur constituent un transfert documenté et refusé par défaut en production souveraine.
- **Délais d'effacement :** Durée d'exploitation active de la parcelle + 3 ans d'archivage comptable et réglementaire (à appliquer sur la base durable ; la démo SQLite éphémère ne conserve rien entre redéploiements).
- **Mesures de sécurité techniques (target) :** chiffrement PostgreSQL au repos (AES-256 au niveau du fournisseur managé), HTTPS TLS 1.2 minimum / TLS 1.3 lorsque le fournisseur le fournit, sceau SHA-256 des passeports. **État actuel démo :** fichier SQLite local sans chiffrement au repos ; à remplacer par PostgreSQL managé (Mission 0.4).

---

### Fiche n° 2 : Diagnostic Foliaire par Imagerie Multimodale
- **Finalité du traitement :** Détection précoce des maladies foliaires (mildiou, rouille, pyriculariose) par modèle de vision et fusion de contexte sol/météo.
- **Base légale :** Consentement explicite de l'utilisateur (Art. 6.1.a RGPD).
- **Catégories de données traitées :**
  - Clichés photographiques de feuilles de cultures
  - Horodatage et identifiant de parcelle rattachée
- **Délais d'effacement :** Rétention de 24 mois maximum. Droit d'effacement immédiat disponible via l'API `DELETE /parcels/{id}/photos`.
- **Mesures de sécurité :** suppression automatique des métadonnées EXIF après ré-encodage, validation Pillow (signature, dimensions, plafond 10 Mo), isolation par propriétaire via les contrôles de route ; stockage objet privé (S3/MinIO) à activer en Mission 0.4.

---

### Fiche n° 3 : Dialogue Conversationnel Factuel (Chatbot Agronomique)
- **Finalité du traitement :** Assistance technique interactive, justification explicable des choix de culture et alertes agro-climatiques.
- **Base légale :** Consentement de l'utilisateur (Art. 6.1.a RGPD).
- **Catégories de données traitées :**
  - Historique textuel des échanges (10 derniers messages en mémoire de session)
  - Empreinte cryptographique SHA-256 de chaque prompt et réponse (table `llm_audit`)
- **Délais d'effacement :** Purge des sessions inactives après 90 jours.
- **Mesures de sécurité :** repli local `rule-engine-local` sans appel réseau ; si une clé Groq/OpenAI est fournie, les prompts transitent par ce fournisseur et doivent être considérés comme un transfert documenté (aucune donnée sanitaire sensible n'est injectée dans le prompt ; les champs personnels restent minimaux). Aucune intégration OpenAI/Anthropic/Google externe n'est active par défaut.

---

### Fiche n° 4 : Apprentissage Fédéré Transnational (Innovation I3)
- **Finalité du traitement :** Entraînement collaboratif des modèles agro-écologiques entre le Luxembourg et Madagascar sans transfert de données brutes.
- **Base légale :** Intérêt légitime et recherche scientifique (Art. 6.1.f et Art. 89 RGPD).
- **Catégories de données traitées :** démonstrateur : gradients simulés (bruit gaussien, paramètre `epsilon=1.0` affiché à des fins pédagogiques) ; aucun modèle réel n'est entraîné et aucun nœud distant n'est connecté à ce jour.
- **Garantie de non-réversibilité :** l'affichage du paramètre epsilon ne constitue pas une preuve mathématique de confidentialité différentielle sur un entraînement réel ; cette fiche sera mise à jour lorsque le démonstrateur remplacera les gradients synthétiques par un modèle et des nœuds réels (Mission 1.6).
