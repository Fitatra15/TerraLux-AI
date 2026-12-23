# TerraLux AI — Legal and Compliance Review (Internal Draft, Phase 4)

> Working document. Must be reviewed by specialized legal counsel (digital law, agriculture, environment) before any external communication, financing, or insurance use.

## 1. Product Status

TerraLux AI is an **agronomic decision-support tool**, and is **not**:
- an agricultural, forestry, or carbon certification body;
- a credit institution, insurer, or regulated financial advisor;
- a human or veterinary healthcare service;
- a distributor of phytosanitary products.

Terms such as "bankable", "certified", "guaranteed", or "verified carbon credit" must not appear in any user interface unless an accredited third party has issued the corresponding certification.

## 2. Personal Data and Geolocation

- Parcel photos may contain GPS coordinates and, incidentally, identifying elements (buildings, people). Apply data minimization: no faces and no identity documents in uploaded images. EXIF metadata is stripped during server-side re-encoding.
- Retention: limited to crop-monitoring needs; deletion upon owner request.
- Data subject rights: access, rectification, erasure, restriction (EU GDPR references and local Madagascar data-protection rules to be adapted with local counsel).
- Processing register maintained in `compliance/registre_traitements_art30.md` and simplified DPIA in `compliance/DPIA_simplifie.md`; update after each new module (photos, tourism, weather).
- Transmissions to external LLM providers (Groq, OpenAI): do not send personally identifiable information; prefer anonymized agronomic queries.

## 3. Sector-Specific Rules

### Luxembourg
- Phytosanitary advice: refer to **ASTA** (Administration des services techniques de l'agriculture) and good agricultural practices; the application neither calculates nor recommends pesticide dosages.
- Agricultural data and statistics: cross-check official publications (Statec, Ministry of Agriculture, Viticulture and Rural Development).

### Madagascar (Diana Region)
- Refer to **DRAE** (Direction Régionale de l'Agriculture et de l'Élevage) and local extension services for crop and phytosanitary guidance.
- Respect local land-tenure regulations (titles, concessions, protected areas): the tool grants no land-occupancy rights.
- Protected species: verify the CITES list and protected-area boundaries before introducing any species; the proposed catalog is a planning list, not a planting permit.

## 4. Carbon, Forestry, and Environment

- Biomass balances are **internal estimates**; no carbon credit is issued, sold, or guaranteed.
- Any carbon offset project requires: a recognized standard, measured baseline, additionality, permanence, leakage accounting, independent verification, and an accredited registry.
- Potentially invasive exotic species must be assessed before planting (environmental risk review).

## 5. Liability and AI Limitations

- The assistant refuses medical/veterinary questions and synthetic pesticide dosage requests.
- Weather forecasts beyond 16 days are never presented as certain; only crop-stage scenarios are provided.
- Yields, margins, and scores are working ranges; real-world decisions remain the responsibility of the operator and their advisor.
- LLM call audit log (`llm_audit`) is kept for traceability with model identifier and timestamp.

## 6. Intellectual Property and Licenses

- Application code: define an explicit license in `LICENSE` before any public release (a private GitHub repository does not waive license selection).
- Third-party data: comply with source terms (Open-Meteo CC BY 4.0, SoilGrids CC BY 4.0, NASA/NOAA public domain, FAO ECOCROP terms).
- UI images and icons: verify licenses for npm packages and illustrations.

## 7. Deployment and Security

- Sensitive variables (`GROQ_API_KEY`, `JWT_SECRET`, `SECRET_KEY`): store exclusively in deployment secrets (e.g. Render), never in the repository or source code.
- SQLite database on Render free tier: **volatile** (ephemeral disk); for real production, migrate to a managed PostgreSQL database with automated backups and durable object storage (S3/MinIO).
- `CORS_ORIGINS`: wildcard `*` with credentials is rejected in production; restrict strictly to approved production domains.
- Uploads: size cap (10 MB), MIME/extension and Pillow integrity validation, server-generated filenames, EXIF stripping, path containment checks; add antivirus scanning before public production.
- Passport integrity hash: the SHA-256 seal proves document integrity only, not legal title authenticity; do not present it as an official verification.

## 8. Items Requiring Professional Sign-Off

1. DPO/legal counsel: processing register and lawful basis for GPS/photo data.
2. Agricultural lawyer: advisory status and non-warranty clauses in Terms of Service (`/terms`).
3. Environmental specialist: species catalog and carbon disclaimer prior to any climate communication.
4. Cybersecurity expert: deployment hardening, secret rotation, and retention periods.
