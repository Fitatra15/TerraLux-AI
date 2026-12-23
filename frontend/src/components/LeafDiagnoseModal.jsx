import React, { useState } from 'react';
import { X, Upload, Camera, AlertTriangle, CheckCircle2, ShieldCheck, Cpu, Info, Eye } from 'lucide-react';
import { apiClient } from '../api/client';

const STATUS_META = {
  predicted: {
    badge: 'Model Prediction (Verify in Field)',
    badgeClass: 'text-emerald-800 bg-emerald-100',
    panelClass: 'bg-emerald-50/60 border-emerald-200',
    Icon: CheckCircle2,
    iconClass: 'text-emerald-600',
  },
  uncertain: {
    badge: 'Uncertain Hypothesis',
    badgeClass: 'text-amber-800 bg-amber-100',
    panelClass: 'bg-amber-50/60 border-amber-200',
    Icon: AlertTriangle,
    iconClass: 'text-amber-600',
  },
  insufficient_evidence: {
    badge: 'Insufficient Evidence',
    badgeClass: 'text-amber-800 bg-amber-100',
    panelClass: 'bg-amber-50/60 border-amber-200',
    Icon: AlertTriangle,
    iconClass: 'text-amber-600',
  },
  poor_quality: {
    badge: 'Poor Image Quality',
    badgeClass: 'text-red-800 bg-red-100',
    panelClass: 'bg-red-50/60 border-red-200',
    Icon: AlertTriangle,
    iconClass: 'text-red-600',
  },
  unsupported_subject: {
    badge: 'No Foliage Detected',
    badgeClass: 'text-amber-800 bg-amber-100',
    panelClass: 'bg-amber-50/60 border-amber-200',
    Icon: Eye,
    iconClass: 'text-amber-600',
  },
  model_unavailable: {
    badge: 'Quality Screened — Model Pending',
    badgeClass: 'text-slate-800 bg-slate-200',
    panelClass: 'bg-slate-50 border-slate-200',
    Icon: Info,
    iconClass: 'text-slate-600',
  },
  no_image: {
    badge: 'No Image Provided',
    badgeClass: 'text-slate-700 bg-slate-200',
    panelClass: 'bg-slate-50 border-slate-200',
    Icon: Info,
    iconClass: 'text-slate-500',
  },
};

export default function LeafDiagnoseModal({ parcelId, onClose }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      if (preview) {
        URL.revokeObjectURL(preview);
      }
      setSelectedFile(file);
      setPreview(URL.createObjectURL(file));
      setResult(null);
      setError(null);
    }
  };

  const handleDiagnose = async () => {
    setLoading(true);
    setError(null);

    const formData = new FormData();
    if (selectedFile) {
      formData.append('file', selectedFile);
    }

    try {
      const res = await apiClient.post(`/parcels/${parcelId}/diagnose`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setResult(res.data);
    } catch (err) {
      const detail = err?.response?.data?.detail;
      setError(detail || 'Failed to run foliar image screening. Please check your image file.');
    } finally {
      setLoading(false);
    }
  };

  const meta = result ? (STATUS_META[result.status] || STATUS_META.model_unavailable) : null;
  const StatusIcon = meta?.Icon || Info;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-white rounded-2xl max-w-lg w-full overflow-hidden shadow-2xl border border-gray-200 my-8">

        {/* Header */}
        <div className="bg-forest text-white p-5 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-forest-light flex items-center justify-center text-accent">
              <Camera className="w-4 h-4" />
            </div>
            <div>
              <h3 className="font-bold text-base text-sand">Foliar Image Analysis</h3>
              <p className="text-xs text-sand/80">Image Quality Screening &amp; Pluggable Vision Pipeline</p>
            </div>
          </div>
          <button onClick={onClose} className="p-1 rounded-lg text-white/70 hover:text-white hover:bg-white/10">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 space-y-5 max-h-[80vh] overflow-y-auto">

          {/* Upload Area */}
          <div className="border-2 border-dashed border-gray-300 hover:border-forest rounded-xl p-4 text-center cursor-pointer relative bg-gray-50/50 transition-colors">
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleFileChange}
              className="absolute inset-0 opacity-0 cursor-pointer w-full h-full"
            />
            {preview ? (
              <div className="flex flex-col items-center gap-2">
                <img src={preview} alt="Leaf Preview" className="h-44 w-auto rounded-lg object-cover shadow-sm border border-gray-200" />
                <p className="text-xs text-gray-500">Click to replace photo</p>
              </div>
            ) : (
              <div className="py-6 flex flex-col items-center gap-2 text-gray-500">
                <Upload className="w-10 h-10 text-forest/60 mb-1" />
                <p className="text-sm font-semibold text-gray-700">Select a clear photo of a plant leaf</p>
                <p className="text-xs text-gray-400">Accepted formats: JPEG, PNG, WEBP (max 10 MB)</p>
              </div>
            )}
          </div>

          {/* Submit action */}
          <div className="flex justify-end gap-3">
            <button
              onClick={onClose}
              className="px-4 py-2 border border-gray-300 rounded-xl text-xs font-semibold text-gray-700 hover:bg-gray-50"
            >
              Close
            </button>
            <button
              onClick={handleDiagnose}
              disabled={loading}
              className="px-5 py-2 bg-accent hover:bg-accent-dark disabled:opacity-50 text-white rounded-xl text-xs font-semibold flex items-center gap-2 shadow-sm"
            >
              {loading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  <span>Analyzing image...</span>
                </>
              ) : (
                <>
                  <Cpu className="w-4 h-4" />
                  <span>Run Analysis</span>
                </>
              )}
            </button>
          </div>

          {error && (
            <div className="p-3 bg-red-50 text-red-700 text-xs rounded-xl flex items-center gap-2 border border-red-200">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Result Block */}
          {result && (
            <div className={`p-4 border rounded-xl space-y-4 ${meta.panelClass}`}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded ${meta.badgeClass}`}>
                    {meta.badge}
                  </span>
                  <h4 className="font-bold text-gray-900 text-sm mt-1.5">
                    {result.final_diagnosis}
                  </h4>
                </div>
                <StatusIcon className={`w-6 h-6 shrink-0 ${meta.iconClass}`} />
              </div>

              {/* Real ML confidence bars (rendered ONLY when non-null) */}
              {(result.image_confidence !== null && result.image_confidence !== undefined) && (
                <div className="grid grid-cols-2 gap-3 pt-1">
                  <div className="bg-white p-3 rounded-lg border border-gray-200 shadow-xs">
                    <span className="text-[11px] text-gray-500 font-medium block">Model Confidence</span>
                    <div className="flex items-baseline gap-1 mt-0.5">
                      <span className="text-xl font-bold text-gray-800 font-mono">
                        {Math.round(result.image_confidence * 100)}%
                      </span>
                      <span className="text-[10px] text-gray-400">
                        {result.model_info?.name || 'Vision Model'}
                      </span>
                    </div>
                    <div className="w-full bg-gray-100 h-1.5 rounded-full mt-2 overflow-hidden">
                      <div
                        className="bg-accent h-full rounded-full"
                        style={{ width: `${Math.round(result.image_confidence * 100)}%` }}
                      />
                    </div>
                  </div>

                  {result.contextual_confidence !== null && result.contextual_confidence !== undefined && (
                    <div className="bg-white p-3 rounded-lg border border-emerald-200 shadow-xs">
                      <span className="text-[11px] text-emerald-800 font-semibold flex items-center gap-1">
                        <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                        <span>Contextual Score</span>
                      </span>
                      <div className="flex items-baseline gap-1 mt-0.5">
                        <span className="text-xl font-bold text-emerald-700 font-mono">
                          {Math.round(result.contextual_confidence * 100)}%
                        </span>
                        <span className="text-[10px] text-emerald-600 font-medium">Available Context</span>
                      </div>
                      <div className="w-full bg-gray-100 h-1.5 rounded-full mt-2 overflow-hidden">
                        <div
                          className="bg-emerald-600 h-full rounded-full"
                          style={{ width: `${Math.round(result.contextual_confidence * 100)}%` }}
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Top predictions from a real model */}
              {Array.isArray(result.top_3_image) && result.top_3_image.length > 0 && (
                <div className="bg-white p-3 rounded-lg border border-gray-200 space-y-1.5">
                  <span className="text-[10px] font-bold uppercase text-gray-500">Top Model Predictions</span>
                  {result.top_3_image.map((pred, idx) => (
                    <div key={idx} className="flex justify-between text-xs text-gray-700">
                      <span>{pred.label}</span>
                      <span className="font-mono font-semibold">{Math.round((pred.confidence || 0) * 100)}%</span>
                    </div>
                  ))}
                </div>
              )}

              {/* Real image quality metrics */}
              {result.image_quality && (
                <div className="bg-white p-3 rounded-lg border border-gray-200 space-y-2">
                  <span className="text-[10px] font-bold uppercase text-gray-500">Image Quality Screening (Measured)</span>
                  <div className="grid grid-cols-2 gap-2 text-[11px] text-gray-700">
                    <span>Resolution: <strong>{result.image_quality.width}×{result.image_quality.height}</strong></span>
                    <span>Sharpness: <strong>{result.image_quality.sharpness_laplacian_var}</strong></span>
                    <span>Brightness: <strong>{result.image_quality.mean_brightness}/255</strong></span>
                    <span>Foliage Area: <strong>{Math.round((result.image_quality.foliage_total_ratio || 0) * 100)}%</strong></span>
                  </div>
                </div>
              )}

              {/* Visual heuristics (explicitly NOT a diagnosis) */}
              {result.symptom_indicators && result.image_quality?.foliage_detected && (
                <div className="bg-white p-3 rounded-lg border border-gray-200 space-y-1.5">
                  <span className="text-[10px] font-bold uppercase text-amber-700">
                    Color-Tissue Ratios (Visual Heuristic Only — Not a Diagnosis)
                  </span>
                  <div className="grid grid-cols-3 gap-2 text-[11px] text-gray-700">
                    <span>Green: <strong>{result.symptom_indicators.healthy_green_pct}%</strong></span>
                    <span>Yellow: <strong>{result.symptom_indicators.yellow_chlorosis_pct}%</strong></span>
                    <span>Brown: <strong>{result.symptom_indicators.brown_necrosis_pct}%</strong></span>
                  </div>
                </div>
              )}

              {/* Explanation */}
              <p className="text-xs text-gray-700 leading-relaxed bg-white p-3 rounded-lg border border-gray-200">
                <strong>Summary:</strong> {result.explanation}
              </p>

              {/* Warning */}
              {result.warning && (
                <div className="p-2.5 bg-amber-50 text-amber-800 text-xs rounded-lg flex items-start gap-2 border border-amber-200">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 mt-0.5" />
                  <span>{result.warning}</span>
                </div>
              )}

              {/* Limitations & Next steps */}
              {Array.isArray(result.next_steps) && result.next_steps.length > 0 && (
                <div className="bg-white p-3 rounded-lg border border-gray-200 text-xs text-gray-700">
                  <span className="font-bold text-gray-800 block mb-1">Recommended Next Steps</span>
                  <ul className="list-disc list-inside space-y-0.5">
                    {result.next_steps.map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Model traceability */}
              {result.model_info && (
                <div className="text-[10px] text-gray-500 font-mono bg-white/80 p-2 rounded border border-gray-200">
                  Model status: {result.model_info.status}
                  {result.model_info.name ? ` • ${result.model_info.name} (${result.model_info.version})` : ''}
                  {result.model_info.pipeline_version ? ` • pipeline ${result.model_info.pipeline_version}` : ''}
                </div>
              )}
            </div>
          )}

        </div>
      </div>
    </div>
  );
}
