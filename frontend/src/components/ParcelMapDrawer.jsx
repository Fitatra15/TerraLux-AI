import React, { useState, useEffect, useRef } from 'react';
import { MapContainer, TileLayer, Marker, Polygon, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import { MapPin, Navigation, Compass, Layers, RotateCcw, Check, Sparkles, Upload, Undo2 } from 'lucide-react';
import { ESRI_WORLD_IMAGERY_URL, ESRI_WORLD_IMAGERY_ATTRIBUTION } from '../utils/nasaGibs';
import { apiClient } from '../api/client';

// Custom Map Marker Icon
const fieldPinIcon = new L.DivIcon({
  className: 'custom-field-pin',
  html: `<div style="width: 18px; height: 18px; border-radius: 50%; background: #10b981; border: 3px solid #ffffff; box-shadow: 0 0 15px rgba(16, 185, 129, 0.85);"></div>`,
  iconSize: [18, 18],
  iconAnchor: [9, 9]
});

// Client-side preview: geodesic area on sphere (authoritative WGS84 ellipsoidal math runs on backend)
export function calculatePolygonAreaHa(coords) {
  if (!coords || coords.length < 3) return 0;
  const R = 6371007.181; // WGS84 authalic mean radius (m)
  let area = 0;
  for (let i = 0; i < coords.length; i++) {
    const p1 = coords[i];
    const p2 = coords[(i + 1) % coords.length];
    const lat1 = (p1[0] * Math.PI) / 180;
    const lat2 = (p2[0] * Math.PI) / 180;
    const lon1 = (p1[1] * Math.PI) / 180;
    const lon2 = (p2[1] * Math.PI) / 180;
    area += (lon2 - lon1) * (2 + Math.sin(lat1) + Math.sin(lat2));
  }
  area = Math.abs((area * R * R) / 2.0);
  return parseFloat((area / 10000.0).toFixed(2));
}

// Client-side preview: Haversine perimeter (authoritative Vincenty inverse runs on backend)
export function calculatePolygonPerimeterM(coords) {
  if (!coords || coords.length < 2) return 0;
  const R = 6371007.181;
  let total = 0;
  const count = coords.length >= 3 ? coords.length : coords.length - 1;
  for (let i = 0; i < count; i++) {
    const p1 = coords[i];
    const p2 = coords[(i + 1) % coords.length];
    const dLat = ((p2[0] - p1[0]) * Math.PI) / 180;
    const dLon = ((p2[1] - p1[1]) * Math.PI) / 180;
    const lat1 = (p1[0] * Math.PI) / 180;
    const lat2 = (p2[0] * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
    total += 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
  }
  return parseFloat(total.toFixed(1));
}

// Convert Leaflet [lat, lng] vertices to an RFC 7946 GeoJSON Polygon ([lon, lat], closed ring)
export function latLngsToGeoJsonPolygon(coords) {
  if (!coords || coords.length < 3) return null;
  const ring = coords.map(([lat, lng]) => [
    parseFloat(lng.toFixed(7)),
    parseFloat(lat.toFixed(7))
  ]);
  const first = ring[0];
  const last = ring[ring.length - 1];
  if (first[0] !== last[0] || first[1] !== last[1]) {
    ring.push([first[0], first[1]]);
  }
  return {
    type: 'Polygon',
    coordinates: [ring]
  };
}

// Convert GeoJSON Polygon / MultiPolygon to Leaflet polygon positions array
export function geoJsonToLeafletPolygons(geojson) {
  if (!geojson || !geojson.type || !geojson.coordinates) return [];
  if (geojson.type === 'Polygon') {
    return [
      geojson.coordinates.map((ring) => ring.map(([lon, lat]) => [lat, lon]))
    ];
  }
  if (geojson.type === 'MultiPolygon') {
    return geojson.coordinates.map((poly) =>
      poly.map((ring) => ring.map(([lon, lat]) => [lat, lon]))
    );
  }
  return [];
}

// Unwrap a GeoJSON Polygon/MultiPolygon, Feature, or single-feature FeatureCollection
function unwrapGeoJsonGeometry(parsed) {
  if (!parsed || typeof parsed !== 'object') {
    throw new Error('File does not contain a valid GeoJSON object.');
  }
  if (parsed.type === 'Feature') {
    return unwrapGeoJsonGeometry(parsed.geometry);
  }
  if (parsed.type === 'FeatureCollection') {
    if (!Array.isArray(parsed.features) || parsed.features.length !== 1) {
      throw new Error('FeatureCollection must contain exactly one parcel feature.');
    }
    return unwrapGeoJsonGeometry(parsed.features[0]);
  }
  if (parsed.type === 'Polygon' || parsed.type === 'MultiPolygon') {
    return parsed;
  }
  throw new Error(`Unsupported GeoJSON type "${parsed.type || 'unknown'}". Expected Polygon or MultiPolygon.`);
}

// Compute simple centroid for Leaflet map centering
function getRingCentroid(coords) {
  if (!coords || coords.length === 0) return null;
  const sum = coords.reduce((acc, p) => [acc[0] + p[0], acc[1] + p[1]], [0, 0]);
  return [
    parseFloat((sum[0] / coords.length).toFixed(6)),
    parseFloat((sum[1] / coords.length).toFixed(6))
  ];
}

// Controller to pan/zoom map programmatically or fit an existing polygon
function MapController({ center, zoom, fitPositions }) {
  const map = useMap();
  const hasFittedRef = useRef(false);

  useEffect(() => {
    if (fitPositions && fitPositions.length > 0 && !hasFittedRef.current) {
      const bounds = L.latLngBounds(fitPositions.flat(2));
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [24, 24], maxZoom: 17 });
        hasFittedRef.current = true;
        return;
      }
    }
    if (center && Number.isFinite(center[0]) && Number.isFinite(center[1])) {
      map.flyTo(center, zoom || 14, { duration: 0.9 });
    }
  }, [center, zoom, fitPositions, map]);

  return null;
}

// Map event listener for clicking & drawing
function MapClickHandler({ isDrawing, onAddPoint, onSetMarker }) {
  useMapEvents({
    click(e) {
      const { lat, lng } = e.latlng;
      if (isDrawing) {
        onAddPoint([parseFloat(lat.toFixed(6)), parseFloat(lng.toFixed(6))]);
      } else {
        onSetMarker(parseFloat(lat.toFixed(6)), parseFloat(lng.toFixed(6)));
      }
    }
  });
  return null;
}

export default function ParcelMapDrawer({
  latitude,
  longitude,
  areaHa,
  onChange,
  country,
  initialGeometry = null,
  hideLocationControls = false
}) {
  const [locations, setLocations] = useState([]);
  const [selectedLocId, setSelectedLocId] = useState('');
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsError, setGpsError] = useState(null);
  const [geomError, setGeomError] = useState(null);
  const [isDrawing, setIsDrawing] = useState(false);
  const [polygonCoords, setPolygonCoords] = useState([]);
  const [importedGeoJson, setImportedGeoJson] = useState(null);
  const [geometrySource, setGeometrySource] = useState(null);
  const fileInputRef = useRef(null);

  // Sync existing persisted geometry when editing an existing parcel
  useEffect(() => {
    if (!initialGeometry) {
      setImportedGeoJson(null);
      setPolygonCoords([]);
      setGeometrySource(null);
      return;
    }
    setImportedGeoJson(initialGeometry);
    setGeometrySource('imported_geojson');
    if (initialGeometry.type === 'Polygon' && Array.isArray(initialGeometry.coordinates?.[0])) {
      const ext = initialGeometry.coordinates[0];
      const openRing = ext.length > 1 && ext[0][0] === ext[ext.length - 1][0] && ext[0][1] === ext[ext.length - 1][1]
        ? ext.slice(0, -1)
        : ext;
      setPolygonCoords(openRing.map(([lon, lat]) => [lat, lon]));
    } else {
      setPolygonCoords([]);
    }
  }, [initialGeometry]);

  // Fetch geographic hierarchy for dropdown
  useEffect(() => {
    if (hideLocationControls) return;
    let mounted = true;
    apiClient.get('/locations')
      .then((res) => {
        if (mounted && res.data && res.data.locations) {
          setLocations(res.data.locations);
        }
      })
      .catch((err) => {
        console.warn('Could not fetch locations hierarchy:', err);
      });
    return () => { mounted = false; };
  }, [hideLocationControls]);

  const emitPolygonUpdate = (updatedCoords) => {
    if (updatedCoords.length >= 3) {
      const geojson = latLngsToGeoJsonPolygon(updatedCoords);
      const calcArea = calculatePolygonAreaHa(updatedCoords);
      const calcPerim = calculatePolygonPerimeterM(updatedCoords);
      const centroid = getRingCentroid(updatedCoords);
      setImportedGeoJson(null);
      setGeometrySource('user_drawn');
      setGeomError(null);
      onChange({
        boundary_geojson: geojson,
        geometry_source: 'user_drawn',
        area_ha: calcArea > 0 ? calcArea : areaHa,
        perimeter_m: calcPerim,
        latitude: centroid ? centroid[0] : updatedCoords[0][0],
        longitude: centroid ? centroid[1] : updatedCoords[0][1]
      });
    } else {
      onChange({
        boundary_geojson: null,
        geometry_source: null,
        perimeter_m: null
      });
    }
  };

  // Handle location dropdown select
  const handleLocationSelect = (locId) => {
    setSelectedLocId(locId);
    const loc = locations.find((l) => l.id === locId);
    if (loc && loc.latitude && loc.longitude) {
      setPolygonCoords([]);
      setImportedGeoJson(null);
      setGeometrySource(null);
      setGeomError(null);
      onChange({
        latitude: loc.latitude,
        longitude: loc.longitude,
        country: loc.country || country,
        nameHint: loc.name,
        boundary_geojson: null,
        geometry_source: null,
        perimeter_m: null
      });
    }
  };

  // HTML5 Geolocation API: Use current GPS location
  const handleUseCurrentGPS = () => {
    if (!navigator.geolocation) {
      setGpsError('Geolocation is not supported by your browser.');
      return;
    }
    setGpsLoading(true);
    setGpsError(null);

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = parseFloat(pos.coords.latitude.toFixed(6));
        const lon = parseFloat(pos.coords.longitude.toFixed(6));
        setGpsLoading(false);
        const inferredCountry = lat > 45 ? 'LUX' : 'MDG';
        onChange({
          latitude: lat,
          longitude: lon,
          country: inferredCountry
        });
      },
      (err) => {
        setGpsLoading(false);
        setGpsError('Unable to acquire GPS position (permission denied or signal unavailable).');
        console.warn('GPS error:', err);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  // Add a point to the field polygon
  const handleAddPolygonPoint = (pt) => {
    const updated = [...polygonCoords, pt];
    setPolygonCoords(updated);
    emitPolygonUpdate(updated);
  };

  // Undo last placed vertex
  const handleUndoPoint = () => {
    if (polygonCoords.length === 0) return;
    const updated = polygonCoords.slice(0, -1);
    setPolygonCoords(updated);
    emitPolygonUpdate(updated);
  };

  // Clear polygon drawing
  const handleResetPolygon = () => {
    setPolygonCoords([]);
    setImportedGeoJson(null);
    setGeometrySource(null);
    setGeomError(null);
    setIsDrawing(false);
    onChange({
      boundary_geojson: null,
      geometry_source: null,
      perimeter_m: null
    });
  };

  // Import a local .geojson / .json boundary file
  const handleImportGeoJson = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setGeomError(null);
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result || ''));
        const geometry = unwrapGeoJsonGeometry(parsed);
        const leafletPolys = geoJsonToLeafletPolygons(geometry);
        if (leafletPolys.length === 0 || !leafletPolys[0][0] || leafletPolys[0][0].length < 4) {
          throw new Error('GeoJSON polygon ring must contain at least 4 closed positions.');
        }
        const extRing = leafletPolys[0][0];
        const openRing = extRing[0][0] === extRing[extRing.length - 1][0] && extRing[0][1] === extRing[extRing.length - 1][1]
          ? extRing.slice(0, -1)
          : extRing;
        setImportedGeoJson(geometry);
        setPolygonCoords(geometry.type === 'Polygon' ? openRing : []);
        setGeometrySource('imported_geojson');
        setIsDrawing(false);

        const centroid = getRingCentroid(openRing);
        const previewArea = calculatePolygonAreaHa(openRing);
        const previewPerim = calculatePolygonPerimeterM(openRing);
        onChange({
          boundary_geojson: geometry,
          geometry_source: 'imported_geojson',
          area_ha: previewArea > 0 ? previewArea : areaHa,
          perimeter_m: previewPerim,
          latitude: centroid ? centroid[0] : latitude,
          longitude: centroid ? centroid[1] : longitude
        });
      } catch (err) {
        setGeomError(err.message || 'Unable to parse GeoJSON file.');
      } finally {
        e.target.value = '';
      }
    };
    reader.onerror = () => {
      setGeomError('Unable to read the selected file.');
      e.target.value = '';
    };
    reader.readAsText(file);
  };

  const centerCoords = [latitude || 49.6116, longitude || 6.1319];
  const activePolygons = importedGeoJson
    ? geoJsonToLeafletPolygons(importedGeoJson)
    : polygonCoords.length >= 3
      ? [[polygonCoords]]
      : [];
  const previewArea = polygonCoords.length >= 3 ? calculatePolygonAreaHa(polygonCoords) : null;
  const previewPerim = polygonCoords.length >= 3 ? calculatePolygonPerimeterM(polygonCoords) : null;

  return (
    <div className="space-y-4">
      {/* Top Bar: Dropdown Location Selector + GPS Button */}
      {!hideLocationControls && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-[11px] font-mono text-slate-300 mb-1 flex items-center gap-1.5">
              <Compass className="w-3.5 h-3.5 text-emerald-400" />
              <span>Administrative Selection (Luxembourg & Madagascar)</span>
            </label>
            <select
              value={selectedLocId}
              onChange={(e) => handleLocationSelect(e.target.value)}
              className="w-full bg-[#0a1d15] border border-white/20 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-emerald-400 font-sans"
            >
              <option value="">-- Choose a commune or city --</option>
              {locations.map((loc) => (
                <option key={loc.id} value={loc.id}>
                  {loc.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-mono text-slate-300 mb-1 flex items-center gap-1.5">
              <Navigation className="w-3.5 h-3.5 text-cyan-400" />
              <span>Real-time Positioning</span>
            </label>
            <button
              type="button"
              onClick={handleUseCurrentGPS}
              disabled={gpsLoading}
              className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 rounded-xl text-xs font-mono transition-all"
            >
              <Navigation className={`w-3.5 h-3.5 ${gpsLoading ? 'animate-spin' : ''}`} />
              <span>{gpsLoading ? 'Acquiring GPS position...' : 'Use My Current GPS Position'}</span>
            </button>
          </div>
        </div>
      )}

      {gpsError && (
        <p className="text-[11px] text-amber-400 font-mono bg-amber-950/40 border border-amber-800/40 p-2 rounded-lg">
          {gpsError}
        </p>
      )}

      {geomError && (
        <p className="text-[11px] text-red-300 font-mono bg-red-950/50 border border-red-700/40 p-2 rounded-lg">
          {geomError}
        </p>
      )}

      {/* Polygon Drawing & GeoJSON Import Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-white/5 border border-white/10 text-xs font-mono">
        <div className="flex flex-wrap items-center gap-2">
          <Layers className="w-4 h-4 text-emerald-400" />
          <span className="text-slate-300 font-semibold">Boundary Tool:</span>
          {importedGeoJson?.type === 'MultiPolygon' ? (
            <span className="text-emerald-300 bg-emerald-950/50 px-2 py-0.5 rounded border border-emerald-500/30 font-bold">
              MultiPolygon loaded ({importedGeoJson.coordinates.length} parts)
            </span>
          ) : polygonCoords.length > 0 ? (
            <span className="text-emerald-400 bg-emerald-950/50 px-2 py-0.5 rounded border border-emerald-500/30 font-bold">
              {polygonCoords.length} vertices
              {previewArea !== null ? ` • ~${previewArea} ha` : ''}
              {previewPerim !== null ? ` • ~${previewPerim} m` : ''}
              {geometrySource === 'imported_geojson' ? ' • GeoJSON' : ''}
            </span>
          ) : (
            <span className="text-slate-400 text-[11px]">No boundary yet</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".geojson,.json,application/geo+json,application/json"
            onChange={handleImportGeoJson}
            className="hidden"
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="px-2.5 py-1 bg-white/10 hover:bg-white/20 text-slate-200 rounded-lg text-[11px] flex items-center gap-1 border border-white/15"
            title="Import a GeoJSON Polygon or MultiPolygon file"
          >
            <Upload className="w-3 h-3" />
            <span>Import GeoJSON</span>
          </button>

          {!isDrawing ? (
            <button
              type="button"
              onClick={() => {
                if (importedGeoJson) {
                  setImportedGeoJson(null);
                  setPolygonCoords([]);
                  setGeometrySource('user_drawn');
                }
                setGeomError(null);
                setIsDrawing(true);
              }}
              className="px-3 py-1 bg-emerald-400 hover:bg-emerald-300 text-black font-semibold rounded-lg text-[11px] transition-all flex items-center gap-1"
            >
              <Sparkles className="w-3 h-3" />
              <span>{polygonCoords.length > 0 ? 'Continue drawing' : 'Draw boundary'}</span>
            </button>
          ) : (
            <>
              <span className="text-[11px] text-amber-300 animate-pulse">
                Click map to place vertices
              </span>
              <button
                type="button"
                onClick={() => setIsDrawing(false)}
                className="px-2.5 py-1 bg-emerald-500 text-black font-bold rounded-lg text-[11px] flex items-center gap-1"
              >
                <Check className="w-3 h-3" />
                <span>Finish</span>
              </button>
            </>
          )}

          {polygonCoords.length > 0 && !importedGeoJson && (
            <button
              type="button"
              onClick={handleUndoPoint}
              className="p-1 text-slate-300 hover:text-white rounded-lg hover:bg-white/10"
              title="Undo last vertex"
            >
              <Undo2 className="w-3.5 h-3.5" />
            </button>
          )}

          {(polygonCoords.length > 0 || importedGeoJson) && (
            <button
              type="button"
              onClick={handleResetPolygon}
              className="p-1 text-slate-400 hover:text-white rounded-lg hover:bg-white/10"
              title="Clear boundary"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* Interactive Map */}
      <div className="relative w-full h-64 sm:h-72 rounded-2xl overflow-hidden border border-white/20 shadow-2xl">
        <MapContainer
          center={centerCoords}
          zoom={14}
          style={{ height: '100%', width: '100%', background: '#071610' }}
          attributionControl={false}
        >
          <TileLayer
            url={ESRI_WORLD_IMAGERY_URL}
            maxZoom={19}
            attribution={ESRI_WORLD_IMAGERY_ATTRIBUTION}
          />

          <MapController
            center={centerCoords}
            zoom={isDrawing ? 16 : 14}
            fitPositions={activePolygons.length > 0 ? activePolygons : null}
          />

          <MapClickHandler
            isDrawing={isDrawing}
            onAddPoint={handleAddPolygonPoint}
            onSetMarker={(lat, lon) => onChange({ latitude: lat, longitude: lon })}
          />

          {latitude && longitude && (
            <Marker position={[latitude, longitude]} icon={fieldPinIcon} />
          )}

          {activePolygons.map((rings, idx) => (
            <Polygon
              key={idx}
              positions={rings}
              pathOptions={{
                color: '#10b981',
                weight: 3,
                fillColor: '#10b981',
                fillOpacity: 0.28,
                dashArray: isDrawing ? '4, 4' : null
              }}
            />
          ))}
        </MapContainer>

        {/* Legend Badge */}
        <div className="absolute bottom-2 left-2 z-[400] bg-black/75 backdrop-blur-md px-2.5 py-1 rounded-lg border border-white/10 text-[10px] font-mono text-emerald-300 flex items-center gap-1.5">
          <MapPin className="w-3 h-3 text-emerald-400" />
          <span>Esri World Imagery • Lat: {latitude?.toFixed(4)}, Lon: {longitude?.toFixed(4)}</span>
        </div>
      </div>
      <p className="text-[10px] font-mono text-slate-400">
        Preview area and perimeter are approximate. Authoritative WGS84 ellipsoidal area (ha) and Vincenty perimeter (m) are validated and saved by the server.
      </p>
    </div>
  );
}
