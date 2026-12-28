import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { MapContainer, TileLayer, Marker, Polygon, Popup, useMap } from 'react-leaflet';
import L from 'leaflet';
import {
  Sprout, Droplets, Thermometer, ShieldAlert, Award,
  ChevronDown, ChevronUp, Camera, RefreshCw, Calendar,
  ArrowLeft, FileText, CheckCircle2, AlertTriangle, Layers,
  TrendingUp, DollarSign, ShieldCheck, Scale, AlertCircle, CloudSun, Pencil, X
} from 'lucide-react';

import { cachedGet, apiClient, downloadAuthenticatedFile } from '../api/client';
import ChatWidget from '../components/ChatWidget';
import LeafDiagnoseModal from '../components/LeafDiagnoseModal';
import AuthenticatedImage from '../components/AuthenticatedImage';
import ProvenanceBadge from '../components/ProvenanceBadge';
import EarthObservationPanel from '../components/EarthObservationPanel';
import ClimatePanel from '../components/ClimatePanel';
import DigitalTwinPanel from '../components/DigitalTwinPanel';
import CropTwin3DPanel from '../three/CropTwin3DPanel';
import EnvironmentalPanel from '../components/EnvironmentalPanel';
import ParcelMapDrawer, { geoJsonToLeafletPolygons } from '../components/ParcelMapDrawer';
import { 
  getNasaGibsTileUrl, 
  NASA_GIBS_ATTRIBUTION,
  ESRI_WORLD_IMAGERY_URL,
  ESRI_WORLD_IMAGERY_ATTRIBUTION 
} from '../utils/nasaGibs';

const customIcon = new L.Icon({
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
  iconSize: [25, 41],
  iconAnchor: [12, 41],
  popupAnchor: [1, -34],
  shadowSize: [41, 41]
});

function FitGeometryBounds({ polygons }) {
  const map = useMap();
  useEffect(() => {
    if (!polygons || polygons.length === 0) return;
    const bounds = L.latLngBounds(polygons.flat(2));
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [18, 18], maxZoom: 17 });
    }
  }, [polygons, map]);
  return null;
}

export default function ParcelDetail() {
  const { id } = useParams();

  const [parcel, setParcel] = useState(null);
  const [geometryInfo, setGeometryInfo] = useState(null);
  const [showBoundaryModal, setShowBoundaryModal] = useState(false);
  const [draftBoundary, setDraftBoundary] = useState(null);
  const [draftSource, setDraftSource] = useState('user_drawn');
  const [savingBoundary, setSavingBoundary] = useState(false);
  const [boundaryError, setBoundaryError] = useState(null);
  const [recommendations, setRecommendations] = useState(null);
  const [economics, setEconomics] = useState(null);
  const [soil, setSoil] = useState(null);
  const [events, setEvents] = useState([]);
  const [diseases, setDiseases] = useState([]);
  const [weather, setWeather] = useState(null);
  const [reference, setReference] = useState(null);
  const [brief, setBrief] = useState(null);
  const [stage, setStage] = useState('flowering');
  const [photos, setPhotos] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Accordion state for "Pourquoi ?"
  const [expandedCrop, setExpandedCrop] = useState(0); // first expanded by default
  const [showDiagnoseModal, setShowDiagnoseModal] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Parcel details (never substitute a fake fallback parcel)
      const pData = await cachedGet(`/parcels/${id}`);
      setParcel(pData);

      // 1b. Persisted GeoJSON parcel boundary (Mission 1.1-A)
      try {
        const gRes = await apiClient.get(`/parcels/${id}/geometry`);
        setGeometryInfo(gRes.data);
      } catch {
        setGeometryInfo(null);
      }

      // 2. Recommendations (attach the rule-engine provenance envelope to the list)
      const recData = await cachedGet(`/parcels/${id}/recommendation`);
      const recList = Array.isArray(recData?.top3) ? recData.top3 : [];
      recList.provenance = recData?.provenance || null;
      setRecommendations(recList);

      // 3. Economics & Market Risk
      try {
        const ecoData = await cachedGet(`/parcels/${id}/economics`);
        setEconomics(ecoData);
      } catch (e) {
        console.warn("Economics currently unavailable", e);
      }

      // 4. Soil Profile
      const soilData = await cachedGet(`/parcels/${id}/soil`);
      setSoil(soilData);

      // 5. Events
      const eventData = await cachedGet(`/parcels/${id}/events`);
      setEvents(Array.isArray(eventData) ? eventData : []);

      // 6. Diseases
      const disData = await cachedGet(`/parcels/${id}/diseases`);
      setDiseases(Array.isArray(disData) ? disData : []);

      // 7. Phase 1 — météo temps réel, référence 12 mois, galerie photos
      try {
        const w = await cachedGet('/weather/current', { lat: pData.latitude, lng: pData.longitude });
        setWeather(w);
      } catch { /* service dégradé */ }
      try {
        const r = await cachedGet('/weather/reference', { parcel_id: id });
        setReference(r);
      } catch { /* référence indisponible */ }
      try {
        const ph = await apiClient.get(`/parcels/${id}/photos`);
        setPhotos(Array.isArray(ph.data) ? ph.data : []);
      } catch { setPhotos([]); }

    } catch (err) {
      console.error(err);
      setError("Unable to load parcel agronomic diagnostic data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [id]);

  useEffect(() => {
    if (!id) return;
    cachedGet('/weather/stage-brief', { parcel_id: id, stage })
      .then(setBrief)
      .catch(() => {});
  }, [id, stage]);

  const refreshPhotos = async () => {
    try {
      const ph = await apiClient.get(`/parcels/${id}/photos`);
      setPhotos(Array.isArray(ph.data) ? ph.data : []);
    } catch { /* ignore */ }
  };

  const handlePhotoUpload = async (e, type) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    const fd = new FormData();
    fd.append('file', file);
    fd.append('photo_type', type);
    fd.append('caption', e.target.dataset.caption || '');
    try {
      await apiClient.post(`/parcels/${id}/photo`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      await refreshPhotos();
    } catch (err) {
      console.warn('Photo upload failed', err);
      const detail = err?.response?.data?.detail;
      alert(detail || 'Unable to upload photo (max 10 MB; JPEG, PNG, or WEBP only).');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-12 space-y-6 animate-pulse">
        <div className="h-24 bg-gray-200 rounded-3xl" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="h-64 bg-gray-200 rounded-2xl" />
          <div className="h-64 bg-gray-200 rounded-2xl" />
          <div className="h-64 bg-gray-200 rounded-2xl" />
        </div>
      </div>
    );
  }

  if (error && !parcel) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center space-y-4">
        <AlertTriangle className="w-12 h-12 text-accent mx-auto" />
        <h2 className="text-xl font-bold text-gray-800">Loading Error</h2>
        <p className="text-sm text-gray-600">{error}</p>
        <button
          onClick={fetchData}
          className="px-5 py-2.5 bg-forest text-sand rounded-xl font-semibold text-xs inline-flex items-center gap-2"
        >
          <RefreshCw className="w-4 h-4" /> Retry
        </button>
      </div>
    );
  }

  const openBoundaryEditor = () => {
    setDraftBoundary(geometryInfo?.has_geometry ? geometryInfo.geometry : null);
    setDraftSource(geometryInfo?.geometry_source === 'imported_geojson' ? 'imported_geojson' : 'user_drawn');
    setBoundaryError(null);
    setShowBoundaryModal(true);
  };

  const handleSaveBoundary = async () => {
    if (!draftBoundary) {
      setBoundaryError('Draw a polygon with at least 3 vertices or import a GeoJSON file before saving.');
      return;
    }
    setSavingBoundary(true);
    setBoundaryError(null);
    try {
      const res = await apiClient.put(`/parcels/${id}/geometry`, {
        geometry: draftBoundary,
        source: draftSource || 'user_drawn'
      });
      setGeometryInfo(res.data);
      setParcel((prev) => prev ? {
        ...prev,
        area_ha: res.data.area_ha ?? prev.area_ha,
        perimeter_m: res.data.perimeter_m ?? prev.perimeter_m,
        latitude: res.data.centroid?.latitude ?? prev.latitude,
        longitude: res.data.centroid?.longitude ?? prev.longitude,
        boundary_geojson: res.data.geometry,
        geometry_source: res.data.geometry_source,
        has_geometry: true
      } : prev);
      setShowBoundaryModal(false);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setBoundaryError(detail || 'Unable to save parcel boundary. Please check polygon validity.');
    } finally {
      setSavingBoundary(false);
    }
  };

  const lat = parcel?.latitude ?? -12.2794;
  const lng = parcel?.longitude ?? 49.2914;
  const savedPolygons = geometryInfo?.has_geometry && geometryInfo?.geometry
    ? geoJsonToLeafletPolygons(geometryInfo.geometry)
    : [];

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">

      {/* Top Bar : Back + Parcel Header + Photo Diagnosis Action */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-white p-6 rounded-3xl border border-gray-200 shadow-sm">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <Link to="/" className="text-xs text-forest hover:underline flex items-center gap-1 font-semibold">
              <ArrowLeft className="w-3.5 h-3.5" /> Back to Map
            </Link>
            <span className="text-gray-300">•</span>
            <span className="text-[11px] font-mono uppercase bg-sand text-forest-dark px-2 py-0.5 rounded font-bold">
              {parcel?.country || 'MDG'} - {parcel?.region || 'Diana'}
            </span>
          </div>
          <h1 className="text-2xl font-black text-forest tracking-tight">
            {parcel?.name || 'Parcel Agronomic Diagnostic'}
          </h1>
          <p className="text-xs text-gray-500 font-mono">
            GPS: [{lat.toFixed(4)}, {lng.toFixed(4)}] • Area: {parcel?.area_ha ?? '—'} ha
            {geometryInfo?.perimeter_m ? ` • Perimeter: ${Number(geometryInfo.perimeter_m).toFixed(1)} m` : ''}
          </p>
        </div>

        {/* Diagnosis Trigger Button & PDF Export */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => downloadAuthenticatedFile(`/parcels/${id}/report.pdf`, `terralux_report_${String(id).slice(0, 8)}.pdf`).catch(() => alert('Unable to download PDF report.'))}
            className="px-4 py-3 bg-forest-light hover:bg-forest text-sand rounded-2xl font-bold text-xs flex items-center justify-center gap-1.5 shadow-sm border border-forest transition-colors"
          >
            <FileText className="w-4 h-4 text-accent" />
            <span>PDF Report</span>
          </button>

          <button
            onClick={() => setShowDiagnoseModal(true)}
            className="px-5 py-3 bg-accent hover:bg-accent-dark text-white rounded-2xl font-bold text-xs flex items-center justify-center gap-2 shadow-md transition-transform hover:scale-102"
          >
            <Camera className="w-4 h-4" />
            <span>Upload Leaf Photo</span>
          </button>
        </div>
      </div>

      {/* Two Column Layout: Main Diagnostics + Side Map & Events */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">

        {/* LEFT COLUMN (2 Cols): Richesse Sol & Top 3 Recommandations */}
        <div className="lg:col-span-2 space-y-8">

          {/* 1. Bloc Richesse du sol (Prompt 4) */}
          {soil && (
            <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm space-y-5">
              <div className="flex items-center justify-between border-b border-gray-100 pb-4">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-xl bg-forest/10 flex items-center justify-center text-forest">
                    <Layers className="w-5 h-5" />
                  </div>
                  <div>
                    <h2 className="text-base font-bold text-forest">Soil Profile & Health Index</h2>
                    <p className="text-xs text-gray-500">WRB Classification & Multi-depth Indices (SoilGrids v2.0)</p>
                  </div>
                </div>

                <div className="text-right flex flex-col items-end gap-1.5">
                  <ProvenanceBadge
                    provenance={soil.provenance}
                    status={soil.provenance?.status || 'ESTIMATED'}
                    theme="light"
                  />
                  <div className="flex items-baseline gap-1 justify-end">
                    <span className="text-3xl font-black text-forest font-mono">
                      {soil.richness_index}
                    </span>
                    <span className="text-xs text-gray-400 font-semibold">/100</span>
                  </div>
                  <span className="text-[11px] font-semibold text-accent uppercase">
                    Index: {soil.richness_label}
                  </span>
                </div>
              </div>

              {/* WRB Class Badge & Properties */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="bg-gray-50 p-3 rounded-2xl border border-gray-100">
                  <span className="text-[10px] text-gray-500 font-medium block">Soil Type (WRB)</span>
                  <span className="text-xs font-bold text-gray-800 block mt-0.5 truncate" title={soil.wrb_class}>
                    {soil.wrb_class}
                  </span>
                </div>
                <div className="bg-gray-50 p-3 rounded-2xl border border-gray-100">
                  <span className="text-[10px] text-gray-500 font-medium block">pH H2O (0-5cm)</span>
                  <span className="text-xs font-bold text-gray-800 block mt-0.5">
                    {soil.properties?.ph?.value} ({soil.properties?.ph?.status})
                  </span>
                </div>
                <div className="bg-gray-50 p-3 rounded-2xl border border-gray-100">
                  <span className="text-[10px] text-gray-500 font-medium block">SOC Carbon</span>
                  <span className="text-xs font-bold text-gray-800 block mt-0.5">
                    {soil.properties?.soc?.value} g/kg
                  </span>
                </div>
                <div className="bg-gray-50 p-3 rounded-2xl border border-gray-100">
                  <span className="text-[10px] text-gray-500 font-medium block">Total Nitrogen</span>
                  <span className="text-xs font-bold text-gray-800 block mt-0.5">
                    {soil.properties?.nitrogen?.value} g/kg
                  </span>
                </div>
              </div>

              {/* Deficiencies */}
              {soil.deficiencies && soil.deficiencies.length > 0 && (
                <div className="p-3 bg-amber-50/70 border border-amber-200/80 rounded-2xl flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="text-xs font-bold text-amber-800">Identified deficiencies & vigilance points:</span>
                    <ul className="text-xs text-amber-700 list-disc list-inside mt-0.5 space-y-0.5">
                      {soil.deficiencies.map((d, idx) => (
                        <li key={idx}>{d}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              {/* Agronomic Interpretation */}
              <div className="p-4 bg-sand/30 border border-sand-dark/20 rounded-2xl text-xs text-forest leading-relaxed">
                📖 <strong>Agronomic interpretation:</strong> {soil.interpretation}
              </div>
            </div>
          )}

          {/* 1.5. Bloc Estimation Économique & Risque Marché (Prompt : Rendement, Revenu & Inflation) */}
          {economics && economics.crops_economics && economics.crops_economics.length > 0 && (
            <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-sm space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-gray-100 pb-4">
                <div>
                  <h2 className="text-lg font-bold text-forest flex items-center gap-2">
                    <TrendingUp className="w-5 h-5 text-accent" />
                    <span>Economic Estimation & Market Risk</span>
                  </h2>
                  <p className="text-xs text-gray-500">
                    2025-2026 Techno-economic model: Expected Yield (t), Gross Revenue (€), Margin & Input Volatility
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold px-3 py-1 bg-sand/60 text-forest rounded-xl border border-sand-dark/20">
                    Surface Area: {economics.area_ha} ha
                  </span>
                  <ProvenanceBadge
                    provenance={economics.provenance}
                    status={economics.provenance?.status || 'ESTIMATED'}
                    theme="light"
                  />
                </div>
              </div>

              {/* Contexte Macro-économique & Inflation */}
              {economics.inflation_context && (
                <div className="p-3.5 bg-amber-50/70 border border-amber-200/80 rounded-2xl flex items-start gap-2.5 text-xs text-amber-900 leading-relaxed">
                  <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <strong>Macroeconomic context:</strong> {economics.inflation_context}
                  </div>
                </div>
              )}

              {/* Cards par culture */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {economics.crops_economics.slice(0, 3).map((item, idx) => {
                  const isHighRisk = item.market_risk === "Élevé" || item.market_risk === "High";
                  const isLowRisk = item.market_risk === "Faible" || item.market_risk === "Low";
                  const riskLabel = isLowRisk ? "Low" : isHighRisk ? "High" : "Medium";
                  const badgeColor = isLowRisk
                    ? "bg-emerald-100 text-emerald-800 border-emerald-300"
                    : isHighRisk
                    ? "bg-rose-100 text-rose-800 border-rose-300"
                    : "bg-amber-100 text-amber-800 border-amber-300";

                  return (
                    <div key={idx} className="bg-gray-50/80 border border-gray-200 rounded-2xl p-4 flex flex-col justify-between space-y-3">
                      <div>
                        <div className="flex items-center justify-between gap-1 mb-1">
                          <span className="font-bold text-sm text-gray-900">{item.crop_name}</span>
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${badgeColor}`}>
                            Risk: {riskLabel}
                          </span>
                        </div>
                        <span className="text-[11px] text-gray-400 block mb-2">{item.scientific_name}</span>
                        
                        <div className="space-y-1.5 text-xs text-gray-700">
                          <div className="flex justify-between">
                            <span className="text-gray-500">Expected Yield:</span>
                            <span className="font-semibold text-gray-900">{item.yield_t_ha} t/ha ({item.expected_yield_t} t)</span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-gray-500">Estimated Gross Revenue:</span>
                            <span className="font-bold text-forest">
                              {economics.currency === "EUR" ? `${item.gross_revenue_eur.toLocaleString()} €` : `${item.gross_revenue_mga?.toLocaleString()} Ar`}
                            </span>
                          </div>
                          <div className="flex justify-between">
                            <span className="text-gray-500">Input Costs:</span>
                            <span className="font-medium text-gray-600">{item.input_cost_total_eur.toLocaleString()} €</span>
                          </div>
                          <div className="flex justify-between items-center">
                            <span className="text-gray-500">Price signal:</span>
                            <span className="font-medium text-gray-600 flex items-center gap-1.5">
                              {item.market_quote?.live_quote
                                ? `${item.market_quote.live_quote.price} ${item.market_quote.live_quote.currency}/t`
                                : `${item.price_eur_t} €/t band`}
                              <ProvenanceBadge
                                provenance={item.provenance || economics.provenance}
                                status={item.market_quote?.live_quote ? 'REAL' : 'ESTIMATED'}
                                theme="light"
                              />
                            </span>
                          </div>
                          <div className="flex justify-between border-t border-gray-200/80 pt-1">
                            <span className="font-medium text-gray-700">Estimated Net Margin:</span>
                            <span className={`font-bold ${item.net_margin_eur >= 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                              {item.net_margin_eur.toLocaleString()} €
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="pt-2 border-t border-gray-200/60 text-[11px] text-gray-600 leading-snug">
                        💡 {item.market_risk_justification}
                        {item.safer_alternative && (
                          <div className="mt-1 text-emerald-800 font-medium">
                            ➔ Safer alternative: {item.safer_alternative}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* 2. Bloc Top 3 cultures & Explicabilité radicale (Prompt 3) */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-forest flex items-center gap-2">
                  <Sprout className="w-5 h-5 text-accent" />
                  <span>Top 3 Recommended Crops</span>
                </h2>
                <p className="text-xs text-gray-500">Agro-climatic Scoring & Radical Explainability (FAO ECOCROP)</p>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <ProvenanceBadge
                  provenance={recommendations?.provenance}
                  status={recommendations?.provenance?.status || 'ESTIMATED'}
                  theme="light"
                />
                {recommendations?.provenance?.model_or_method_version && (
                  <span className="text-[11px] font-mono text-gray-400">
                    {recommendations.provenance.model_or_method_version}
                  </span>
                )}
              </div>
            </div>

            <div className="space-y-4">
              {recommendations && recommendations.map((crop, idx) => {
                const isHigh = crop.market_risk === 'Élevé' || crop.market_risk === 'High';
                const isLow = crop.market_risk === 'Faible' || crop.market_risk === 'Low';
                const cropRisk = isLow ? 'Low' : isHigh ? 'High' : 'Medium';
                const riskBadge = isLow ? 'bg-emerald-100 text-emerald-800' : isHigh ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800';

                return (
                  <div
                    key={idx}
                    className={`bg-white rounded-3xl p-6 border transition-all shadow-sm ${
                      idx === 0 ? 'border-forest/40 ring-1 ring-forest/10' : 'border-gray-200'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        <div className="w-10 h-10 rounded-2xl bg-forest/5 flex items-center justify-center font-bold font-mono text-forest">
                          #{idx + 1}
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <h3 className="font-bold text-base text-gray-900">{crop.name}</h3>
                            {idx === 0 && (
                              <span className="text-[10px] bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded font-bold uppercase">
                                Optimal Choice
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-gray-500 italic">{crop.scientific_name}</p>
                          {crop.expected_yield_t && (
                            <div className="flex items-center gap-2 mt-1.5 text-[11px] text-gray-600 font-mono flex-wrap">
                              <span>🌾 {crop.yield_t_ha} t/ha ({crop.expected_yield_t} t)</span>
                              <span>•</span>
                              <span className="font-semibold text-forest">💰 {crop.gross_revenue_eur?.toLocaleString()} €</span>
                              <span>•</span>
                              <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${riskBadge}`}>
                                Risk: {cropRisk}
                              </span>
                            </div>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-4">
                        <div className="text-right">
                          <span className="text-2xl font-black text-forest font-mono">{crop.score}</span>
                          <span className="text-xs text-gray-400">/100</span>
                        </div>
                        
                        <button
                          onClick={() => setExpandedCrop(expandedCrop === idx ? -1 : idx)}
                          className="px-3.5 py-1.5 bg-gray-100 hover:bg-forest hover:text-sand text-gray-700 rounded-xl text-xs font-semibold flex items-center gap-1 transition-colors"
                        >
                          <span>Why?</span>
                          {expandedCrop === idx ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                        </button>
                      </div>
                    </div>

                    {/* Accordion Content : Scientifically cited reasons */}
                    {expandedCrop === idx && (
                      <div className="mt-5 pt-4 border-t border-gray-100 space-y-3 animate-in fade-in duration-150">
                        
                        {/* Positive reasons */}
                        <div className="space-y-1">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-700 flex items-center gap-1">
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            <span>Favorable Factors (Verified Soil & Climate):</span>
                          </span>
                          <ul className="text-xs text-gray-700 space-y-1 pl-4 list-disc">
                            {crop.reasons?.positive?.map((pos, pIdx) => (
                              <li key={pIdx} className="leading-relaxed">{pos}</li>
                            ))}
                          </ul>
                        </div>

                        {/* Negative reasons */}
                        {crop.reasons?.negative?.length > 0 && (
                          <div className="space-y-1 pt-1">
                            <span className="text-[11px] font-bold uppercase tracking-wider text-amber-700 flex items-center gap-1">
                              <AlertTriangle className="w-3.5 h-3.5" />
                              <span>Constraints & Limitations:</span>
                            </span>
                            <ul className="text-xs text-gray-700 space-y-1 pl-4 list-disc">
                              {crop.reasons?.negative?.map((neg, nIdx) => (
                                <li key={nIdx} className="leading-relaxed">{neg}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* Rotation explanation */}
                        {crop.reasons?.rotation && (
                          <div className="pt-2 text-xs bg-gray-50 p-3 rounded-xl border border-gray-200/60 text-gray-600">
                            🔄 <strong>Crop Rotation:</strong> {crop.reasons.rotation}
                          </div>
                        )}

                      </div>
                    )}

                  </div>
                );
              })}
            </div>
          </div>

        </div>

        {/* RIGHT COLUMN (1 Col): Map, Historical Events, Disease Risks */}
        <div className="space-y-6">

          {/* Mini Leaflet Map with persisted GeoJSON boundary */}
          <div className="bg-white rounded-3xl p-4 border border-gray-200 shadow-sm space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold text-forest">Satellite Location & Boundary</span>
              <button
                type="button"
                onClick={openBoundaryEditor}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 transition-colors"
              >
                <Pencil className="w-3 h-3" />
                <span>{geometryInfo?.has_geometry ? 'Edit Boundary' : 'Draw Boundary'}</span>
              </button>
            </div>
            <div className="h-[230px] rounded-2xl overflow-hidden shadow-inner">
              <MapContainer
                center={[lat, lng]}
                zoom={savedPolygons.length > 0 ? 15 : 11}
                scrollWheelZoom={false}
                style={{ height: '100%', width: '100%' }}
              >
                <TileLayer
                  attribution={ESRI_WORLD_IMAGERY_ATTRIBUTION}
                  url={ESRI_WORLD_IMAGERY_URL}
                  maxZoom={19}
                />
                {savedPolygons.length > 0 && <FitGeometryBounds polygons={savedPolygons} />}
                {savedPolygons.map((rings, idx) => (
                  <Polygon
                    key={idx}
                    positions={rings}
                    pathOptions={{
                      color: '#10b981',
                      weight: 3,
                      fillColor: '#10b981',
                      fillOpacity: 0.25
                    }}
                  />
                ))}
                <Marker position={[lat, lng]} icon={customIcon}>
                  <Popup>{parcel?.name}</Popup>
                </Marker>
              </MapContainer>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] pt-1 border-t border-gray-100">
              {geometryInfo?.has_geometry ? (
                <div className="text-gray-700 font-mono">
                  <span className="font-semibold text-emerald-800">Boundary saved</span>
                  {' • '}
                  {Number(geometryInfo.area_ha).toFixed(2)} ha
                  {geometryInfo.perimeter_m != null ? ` • ${Number(geometryInfo.perimeter_m).toFixed(1)} m` : ''}
                  {' • '}
                  {geometryInfo.vertex_count} pts
                </div>
              ) : (
                <div className="text-amber-700 font-medium">
                  Centroid only — no boundary saved yet.
                </div>
              )}
              <ProvenanceBadge
                provenance={geometryInfo?.provenance}
                status={geometryInfo?.has_geometry ? 'REAL' : 'UNAVAILABLE'}
                theme="light"
              />
            </div>
          </div>

          {/* Phase 1 — Météo temps réel, référence 12 mois, brief de stade */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
                <CloudSun className="w-4 h-4 text-accent" /> Live Weather & Climate Reference
              </h3>
              <ProvenanceBadge
                provenance={weather?.provenance}
                status={weather?.data_mode === 'live' ? 'REAL' : 'UNAVAILABLE'}
                theme="light"
              />
            </div>

            {weather && weather.data_mode !== 'live' && !weather.current && (
              <p className="text-[11px] leading-relaxed text-slate-600 bg-slate-50 border border-dashed border-slate-200 rounded-xl p-2.5">
                Live weather feed is currently unavailable{weather.fetched_at ? ` (checked ${weather.fetched_at})` : ''};
                no temperature, rainfall, humidity or wind values were assumed or filled from memory.
                {weather.source ? ` Source reported upstream: ${weather.source}.` : ''}
                The NASA POWER climatology reference below remains the available historical baseline.
              </p>
            )}

            {weather?.current && (
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2 rounded-xl bg-gray-50"><div className="text-[10px] text-gray-500">Temperature</div><div className="font-bold text-gray-800">{weather.current.temperature_c ?? '—'} °C</div></div>
                <div className="p-2 rounded-xl bg-gray-50"><div className="text-[10px] text-gray-500">Humidity</div><div className="font-bold text-gray-800">{weather.current.relative_humidity_pct ?? '—'} %</div></div>
                <div className="p-2 rounded-xl bg-gray-50"><div className="text-[10px] text-gray-500">Rain now</div><div className="font-bold text-gray-800">{weather.current.precipitation_mm ?? 0} mm</div></div>
                <div className="p-2 rounded-xl bg-gray-50"><div className="text-[10px] text-gray-500">Wind</div><div className="font-bold text-gray-800">{weather.current.wind_speed_kmh ?? '—'} km/h</div></div>
              </div>
            )}

            {Array.isArray(weather?.forecast_days) && weather.forecast_days.length > 0 && (
              <div>
                <div className="text-[10px] font-bold text-gray-500 uppercase mb-1">Next {Math.min(weather.forecast_days.length, 7)} days</div>
                <div className="space-y-1">
                  {weather.forecast_days.slice(0, 5).map((d, i) => (
                    <div key={i} className="flex items-center justify-between text-[11px] bg-gray-50 rounded-lg px-2 py-1">
                      <span className="font-mono text-gray-600">{d.date}</span>
                      <span>{d.temp_min_c ?? '—'}° / <b>{d.temp_max_c ?? '—'}°</b></span>
                      <span className="text-cyan-700">{d.rain_mm ?? 0} mm</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {Array.isArray(weather?.short_term_alerts) && weather.short_term_alerts.length > 0 && (
              <div className="space-y-1">
                {weather.short_term_alerts.slice(0, 3).map((a, i) => (
                  <div key={i} className="text-[11px] text-amber-800 bg-amber-50 border border-amber-100 rounded-lg px-2 py-1">{a.message}</div>
                ))}
              </div>
            )}

            {reference && (
              <div className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-100 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-[10px] font-bold text-emerald-800 uppercase flex items-center gap-1"><Layers className="w-3 h-3" /> Reference — last 12 months (NASA POWER, D-4)</div>
                  <ProvenanceBadge
                    provenance={reference?.provenance}
                    status={reference?.data_mode === 'live' ? 'REAL' : 'UNAVAILABLE'}
                    theme="light"
                  />
                </div>
                <div className="grid grid-cols-2 gap-1 text-[11px] text-gray-700">
                  <span>Rainfall: <b>{reference.total_rain_mm ?? '—'} mm</b></span>
                  <span>Mean T: <b>{reference.mean_temperature_c ?? '—'} °C</b></span>
                  <span>Mean RH: <b>{reference.mean_relative_humidity_pct ?? '—'} %</b></span>
                  <span>Dry days &lt;1 mm: <b>{reference.dry_days_lt_1mm ?? '—'}</b></span>
                </div>
                <div className="text-[10px] text-gray-500">{reference.interpretation}</div>
              </div>
            )}

            {brief && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-bold text-gray-700">Crop stage: {brief.stage}</span>
                  <select value={stage} onChange={(e) => setStage(e.target.value)} className="text-[11px] border rounded-lg px-2 py-1 bg-white">
                    <option value="semis">Seedling / planting</option>
                    <option value="vegetative">Vegetative growth</option>
                    <option value="flowering">Flowering</option>
                    <option value="production">Production / filling</option>
                    <option value="harvest">Harvest</option>
                  </select>
                </div>
                <div className="text-[11px] text-gray-600 bg-gray-50 rounded-lg px-2 py-1">
                  Window: {brief.agronomic_window?.temperature_c?.min}–{brief.agronomic_window?.temperature_c?.max} °C • {brief.agronomic_window?.rainfall_mm_per_month?.min}–{brief.agronomic_window?.rainfall_mm_per_month?.max} mm/month
                </div>
                <p className="text-[11px] text-gray-700">{brief.stage_focus}</p>
                <ul className="text-[11px] text-gray-600 list-disc pl-4 space-y-0.5">
                  {(brief.known_risks || []).slice(0, 3).map((r, i) => <li key={i}>{r}</li>)}
                </ul>
                <p className="text-[10px] text-gray-500 italic">{brief.forecast_limit_note}</p>
              </div>
            )}
          </div>

          {/* 3. Bloc Risques Maladies (Prompt 2.3 & 7) */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-accent" />
                <span>Sanitary & Pathogen Risks</span>
              </h3>
              {diseases.length > 0 && (
                <ProvenanceBadge
                  provenance={diseases[0]?.provenance}
                  status={diseases[0]?.provenance?.status || 'ESTIMATED'}
                  theme="light"
                />
              )}
            </div>

            <div className="space-y-2">
              {diseases.map((d, idx) => (
                <div key={idx} className="p-3 bg-gray-50 rounded-2xl border border-gray-100 flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-gray-800 block">{d.disease}</span>
                    <span className="text-[10px] text-gray-500">Confidence: {Math.round(d.confidence * 100)}%{d.source ? ` • ${d.source}` : ''}</span>
                    {d.reason && <span className="text-[10px] text-gray-600 block mt-0.5 max-w-xs">{d.reason}</span>}
                  </div>
                  <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
                    d.risk_level === 'high' ? 'bg-red-100 text-red-700' :
                    d.risk_level === 'medium' ? 'bg-amber-100 text-amber-700' :
                    'bg-emerald-100 text-emerald-700'
                  }`}>
                    {d.risk_level === 'high' ? 'High' : d.risk_level === 'medium' ? 'Medium' : 'Low'}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* 4. Bloc Événements Passés (Timeline Sécheresses & Cyclones) */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-3">
            <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
              <Calendar className="w-4 h-4 text-accent" />
              <span>Extreme Climate History</span>
            </h3>

            <div className="space-y-3 relative pl-4 before:absolute before:left-1.5 before:top-2 before:bottom-2 before:w-0.5 before:bg-gray-200">
              {events.map((ev, idx) => (
                <div key={idx} className="relative space-y-0.5">
                  <span className="absolute -left-4 top-1 w-2.5 h-2.5 rounded-full bg-accent border-2 border-white"></span>
                  <div className="text-xs font-bold text-gray-800">{ev.type}</div>
                  <div className="text-[10px] text-gray-500">
                    {ev.start} {ev.end ? `to ${ev.end}` : ''} • Source: {ev.source}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Phase 1 — Galerie feuille / sol */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-sm space-y-3">
            <h3 className="text-sm font-bold text-forest uppercase tracking-wider flex items-center gap-2">
              <Camera className="w-4 h-4 text-accent" />
              <span>Leaf & Soil Photos</span>
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <label className="p-2 rounded-xl bg-gray-50 border border-gray-200 cursor-pointer hover:bg-gray-100">
                <span className="font-bold block text-[11px] text-gray-700">Leaf photo</span>
                <span className="text-[10px] text-gray-500">Symptoms, spots, chlorosis</span>
                <input type="file" accept="image/*" className="hidden" disabled={uploading}
                  onChange={(e) => handlePhotoUpload(e, 'leaf')} />
              </label>
              <label className="p-2 rounded-xl bg-gray-50 border border-gray-200 cursor-pointer hover:bg-gray-100">
                <span className="font-bold block text-[11px] text-gray-700">Soil photo</span>
                <span className="text-[10px] text-gray-500">Colour, texture, stones, moisture</span>
                <input type="file" accept="image/*" className="hidden" disabled={uploading}
                  onChange={(e) => handlePhotoUpload(e, 'soil')} />
              </label>
            </div>
            {photos.length === 0 && (
              <p className="text-[11px] text-gray-500">No photo yet. A leaf or soil photo refines the diagnosis and recommendation.</p>
            )}
            <div className="grid grid-cols-3 gap-2">
              {photos.map((p) => (
                <div key={p.id || p.photo_id} className="space-y-1">
                  <AuthenticatedImage url={p.url} alt={p.caption || p.photo_type} className="w-full h-20 object-cover rounded-lg border border-gray-200" />
                  <span className={`text-[9px] font-mono uppercase px-1.5 py-0.5 rounded ${p.photo_type === 'soil' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>{p.photo_type}</span>
                  {p.caption && <p className="text-[10px] text-gray-500 truncate">{p.caption}</p>}
                </div>
              ))}
            </div>
          </div>

        </div>

      </div>

      {/* Mission 1.1-C — Real Sentinel-2 L2A Earth Observation Panel */}
      <ClimatePanel parcelId={id} />

      {/* Mission 1.7 — Digital Twin scenario simulations (SIMULATED) */}
      <DigitalTwinPanel parcelId={id} />

      {/* Axis 4 — Interactive 3D crop growth digital twin (SIMULATED visual model) */}
      <CropTwin3DPanel parcelId={id} />

      {/* Mission 1.8 — Environmental monitoring dossier */}
      <EnvironmentalPanel parcelId={id} />

      <EarthObservationPanel parcelId={id} hasGeometry={Boolean(geometryInfo?.has_geometry)} />

      {/* Floating Chatbot Widget (Prompt 7) */}
      <ChatWidget parcelId={id} />

      {/* Modal Leaf Diagnosis (Prompt 5 & 6) */}
      {showDiagnoseModal && (
        <LeafDiagnoseModal
          parcelId={id}
          onClose={() => setShowDiagnoseModal(false)}
        />
      )}

      {/* Modal Edit Parcel Boundary (Mission 1.1-A) */}
      {showBoundaryModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md overflow-y-auto">
          <div className="relative w-full max-w-2xl rounded-3xl bg-[#071610] text-slate-100 p-6 sm:p-7 space-y-4 border border-white/20 my-8 shadow-2xl">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-xl font-bold text-white">Parcel Boundary Geometry</h2>
                <p className="text-xs text-slate-400">
                  Draw your parcel boundary or import a GeoJSON Polygon/MultiPolygon. Changes persist to the server with WGS84 geodesic area and perimeter.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowBoundaryModal(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10"
                aria-label="Close boundary editor"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {boundaryError && (
              <div className="p-3 rounded-xl bg-red-950/60 border border-red-700/50 text-red-200 text-xs font-mono">
                {boundaryError}
              </div>
            )}

            <ParcelMapDrawer
              latitude={lat}
              longitude={lng}
              areaHa={parcel?.area_ha}
              country={parcel?.country}
              initialGeometry={geometryInfo?.has_geometry ? geometryInfo.geometry : null}
              hideLocationControls={true}
              onChange={(updates) => {
                if (Object.prototype.hasOwnProperty.call(updates, 'boundary_geojson')) {
                  setDraftBoundary(updates.boundary_geojson);
                  if (updates.geometry_source) {
                    setDraftSource(updates.geometry_source);
                  }
                  setBoundaryError(null);
                }
              }}
            />

            <div className="flex items-center justify-end gap-3 pt-2 border-t border-white/10">
              <button
                type="button"
                onClick={() => setShowBoundaryModal(false)}
                className="px-4 py-2 rounded-xl text-xs font-mono text-slate-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveBoundary}
                disabled={savingBoundary}
                className="px-5 py-2 rounded-xl bg-emerald-400 hover:bg-emerald-300 disabled:opacity-50 text-black font-semibold text-xs font-mono transition-colors"
              >
                {savingBoundary ? 'Validating & Saving...' : 'Save Boundary'}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
