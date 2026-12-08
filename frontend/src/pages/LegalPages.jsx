import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ShieldCheck, FileText } from 'lucide-react';

function LegalLayout({ icon: Icon, title, subtitle, children }) {
  return (
    <div className="min-h-screen bg-[#06120D] text-slate-100 py-10 px-4 sm:px-6 lg:px-12">
      <div className="max-w-3xl mx-auto space-y-8">
        <Link to="/" className="inline-flex items-center gap-2 text-xs font-mono text-slate-400 hover:text-emerald-300">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Home
        </Link>
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-mono">
            <Icon className="w-3.5 h-3.5" />
            <span>{subtitle}</span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-serif text-white">{title}</h1>
          <p className="text-xs font-mono text-slate-500">Version initiale — à relire avec le responsable légal avant exploitation commerciale.</p>
        </div>
        <div className="space-y-6 text-sm text-slate-300 leading-relaxed">{children}</div>
      </div>
    </div>
  );
}

function H({ children }) {
  return <h2 className="text-base font-serif font-bold text-emerald-300 pt-2">{children}</h2>;
}
function P({ children }) {
  return <p className="text-slate-300">{children}</p>;
}

export function PrivacyPage() {
  return (
    <LegalLayout icon={ShieldCheck} title="Privacy Policy / Politique de confidentialité" subtitle="GDPR Art. 13–14 • Données personnelles">
      <H>1. Data controller / Responsable du traitement</H>
      <P>
        The platform administrator (the account owner of this deployment) acts as data controller.
        Contact the administrator through the deployment owner channel to exercise your rights
        (access, rectification, deletion, export, restriction).
      </P>

      <H>2. Data collected / Données collectées</H>
      <ul className="list-disc pl-5 space-y-1">
        <li>Account data: email address and a salted-hashed password (plain-text passwords are never stored).</li>
        <li>Farm data: parcel names, GPS coordinates and boundaries, area, soil profiles and measurements.</li>
        <li>Uploaded files: leaf and soil photos used for diagnostic suggestions; they are kept in the configured upload storage.</li>
        <li>Assistant history: messages exchanged with the agronomic assistant, linked to your account or parcel.</li>
        <li>Audit records: passport hash seals and compliance ledger entries used for integrity checks.</li>
      </ul>

      <H>3. External data sources / Sources externes</H>
      <P>
        Agronomic references come from public sources: NASA POWER climate grids, ISRIC SoilGrids,
        Open-Meteo weather services, FAO ECOCROP crop descriptions and NOAA IBTrACS event history.
        If a Tavily or LLM provider key (e.g. Groq, OpenAI) is configured, the relevant request
        may contain parcel coordinates and the question text; no biometric or payment data is sent.
      </P>

      <H>4. Purpose / Finalité</H>
      <P>
        Soil and climate suitability analysis, crop recommendations, disease-risk hints, weather
        alerts and the internal resilience passport. No advertising profiling and no third-party
        commercial trackers are embedded in this build.
      </P>

      <H>5. Retention and rights / Durée et droits</H>
      <P>
        Data is kept while the account or parcel is active; users may request deletion of their
        account, photos and parcel records. Passport integrity hashes may remain as short attestations
        of prior scores. Under GDPR (EU users) and applicable local law (Madagascar), you may request
        access, correction, deletion or restriction of your personal data.
      </P>

      <H>6. Important limitation / Limitation importante</H>
      <P>
        Scores and grades displayed by TerraLux are internal advisory estimates. They are not
        certifications by a bank, insurer, carbon registry or public authority unless that third
        party has explicitly audited and accepted the method.
      </P>
    </LegalLayout>
  );
}

export function TermsPage() {
  return (
    <LegalLayout icon={FileText} title="Terms of Use / Conditions d'utilisation" subtitle="Advisory platform • No certification">
      <H>1. Purpose / Objet</H>
      <P>
        TerraLux AI is a decision-support tool for farmers, extension services and project designers
        in Luxembourg and the Diana region (Madagascar). It combines public climate and soil data
        with rule-based agronomic reasoning and optional generative-language assistance.
      </P>

      <H>2. Advisory nature / Carte consultatif</H>
      <P>
        Recommendations, economic estimates, disease-risk levels and passport grades are decision
        aids only. They do not replace a qualified agronomist, a credit committee, an insurance
        underwriter or an official environmental assessment. No figure here constitutes a binding
        financial, legal or certification commitment.
      </P>

      <H>3. User responsibilities / Responsabilités</H>
      <P>
        Users must supply accurate parcel boundaries and photos, keep credentials secure, and not
        upload documents belonging to third parties without consent. Uploaded images must not
        identify private individuals unnecessarily.
      </P>

      <H>4. Public third-party data / Données publiques tierces</H>
      <P>
        Weather, climate, soil and crop references are derived from NASA, ISRIC, Open-Meteo, FAO and
        NOAA public services; their reuse remains subject to the attribution terms of those services.
      </P>

      <H>5. Availability and liability / Disponibilité</H>
      <P>
        The service is provided “as is” with best-effort uptime. Forecasts beyond roughly 16 days are
        scenario or climatology-based, not deterministic predictions. The platform cannot be held
        liable for crop losses based on advisory outputs; local agronomic advice and field observation
        remain decisive.
      </P>

      <H>6. Changes / Évolutions</H>
      <P>
        These terms may be updated when new modules (photos diagnosis, reforestation plans, tourism
        layer) are activated; the version date on this page should be checked regularly.
      </P>
    </LegalLayout>
  );
}
