import { useState, useEffect, useRef, useCallback } from "react";
import { generateImages, getImageGenerationStatus, exportPdf, exportPdfPrint, API_BASE, getConsistencyReport, validatePageImage } from "../api/backend";
import { toast } from "./ui/Toast";

const scoreBadgeClass = (score) => {
  if (score === null || score === undefined) return "bg-gray-100 text-gray-500 border-gray-200";
  if (score >= 85) return "bg-green-100 text-green-700 border-green-200";
  if (score >= 75) return "bg-yellow-100 text-yellow-700 border-yellow-300";
  return "bg-red-100 text-red-700 border-red-300";
};

export default function ImageGeneration({ bookId }) {
  const [loading, setLoading]         = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [exportingPrint, setExportingPrint] = useState(false);
  const [confirmRegen, setConfirmRegen] = useState(false);
  const [images, setImages]           = useState([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [statusError, setStatusError] = useState(null);
  const [progress, setProgress]       = useState(0);
  const [counts, setCounts]           = useState({ generated: 0, total: 0 });
  const [model, setModel]             = useState("gemini");
  const [consistencyMap, setConsistencyMap] = useState({}); // page_number → {score, issues, passed}
  const pollInterval = useRef(null);

  const loadConsistency = useCallback(async () => {
    try {
      const res = await getConsistencyReport(bookId);
      const map = {};
      for (const p of res.data.pages || []) {
        map[p.page_number] = { score: p.score, issues: p.issues || [], passed: p.passed };
      }
      setConsistencyMap(map);
    } catch {}
  }, [bookId]);

  useEffect(() => { loadConsistency(); }, [loadConsistency]);

  useEffect(() => {
    getImageGenerationStatus(bookId).then(r => {
      const { generated_pages, images_folder, generated_count, total_pages, page_timestamps } = r.data;
      if (generated_pages?.length && images_folder) {
        const base = `${API_BASE}/media/` + images_folder.replace(/^data[\\/]/, "").replaceAll("\\", "/");
        setImages(generated_pages.map(p => ({ page: p, url: `${base}/page_${String(p).padStart(3,"0")}.png?t=${page_timestamps?.[String(p)]??0}` })));
        setCounts({ generated: generated_count, total: total_pages });
        if (total_pages > 0) setProgress(Math.round(generated_count / total_pages * 100));
      }
    }).catch(() => {});
  }, [bookId]);

  useEffect(() => () => { if (pollInterval.current) clearInterval(pollInterval.current); }, []);

  const handleKey = useCallback(e => {
    if (!images.length) return;
    if (e.key === "ArrowRight") setCurrentIndex(p => Math.min(p + 1, images.length - 1));
    if (e.key === "ArrowLeft")  setCurrentIndex(p => Math.max(p - 1, 0));
  }, [images.length]);

  useEffect(() => { window.addEventListener("keydown", handleKey); return () => window.removeEventListener("keydown", handleKey); }, [handleKey]);

  const startPolling = () => {
    if (pollInterval.current) clearInterval(pollInterval.current);
    pollInterval.current = setInterval(async () => {
      try {
        const r = await getImageGenerationStatus(bookId);
        const { generated_count, total_pages, generated_pages, images_folder, page_timestamps } = r.data;
        setCounts({ generated: generated_count, total: total_pages });
        if (total_pages > 0) setProgress(Math.round(generated_count / total_pages * 100));
        const base = `${API_BASE}/media/` + images_folder.replace(/^data[\\/]/, "").replaceAll("\\", "/");
        if (generated_pages?.length) setImages(generated_pages.map(p => ({ page: p, url: `${base}/page_${String(p).padStart(3,"0")}.png?t=${page_timestamps?.[String(p)]??0}` })));
        if (generated_count >= total_pages && total_pages > 0) { clearInterval(pollInterval.current); setLoading(false); toast.success("All illustrations generated!"); }
      } catch {}
    }, 2000);
  };

  const handleGenerate = async (overwrite = false) => {
    if (overwrite && images.length && !confirmRegen) { setConfirmRegen(true); return; }
    setConfirmRegen(false);
    setStatusError(null); setLoading(true); setCurrentIndex(0); setProgress(0); setCounts({ generated: 0, total: 0 });
    try {
      await generateImages(bookId, overwrite, model);
      startPolling();
    } catch (err) {
      const msg = err?.response?.data?.detail || err?.message || "Unknown error";
      setStatusError(`Failed to start: ${msg}`);
      toast.error("Image generation failed to start.");
      setLoading(false);
    }
  };

  const downloadImage = async (img) => {
    const r = await fetch(img.url);
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `page_${String(img.page).padStart(3,"0")}.png`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const downloadAll = async () => {
    for (const img of images) { try { await downloadImage(img); await new Promise(r => setTimeout(r, 300)); } catch {} }
  };

  const handleExportPrint = async () => {
    setExportingPrint(true);
    try {
      const r = await exportPdfPrint(bookId);
      const url = URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url; a.download = `storybook-${bookId}-print.pdf`;
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast.success("Print PDF downloaded (3mm bleed + 5mm safe zone).");
    } catch {
      toast.error("Print PDF export failed.");
    } finally {
      setExportingPrint(false);
    }
  };

  const handleExportPdf = async () => {
    setExportingPdf(true);
    try {
      const r = await exportPdf(bookId);
      const url = URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url; a.download = `storybook-${bookId}.pdf`;
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      URL.revokeObjectURL(url);
      toast.success("PDF downloaded.");
    } catch {
      toast.error("PDF export failed.");
    } finally {
      setExportingPdf(false);
    }
  };

  const cur = images[currentIndex];

  return (
    <div className="flex flex-col h-full gap-3">
      {/* Error */}
      {statusError && (
        <div className="bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 rounded-lg">{statusError}</div>
      )}

      {/* Action bar */}
      <div className="flex flex-wrap gap-2 items-center">
        {/* Model toggle */}
        <div className="flex rounded-full border border-gray-200 bg-gray-50 p-0.5 gap-0.5 shrink-0">
          {["gemini", "gpt"].map(m => (
            <button
              key={m}
              onClick={() => setModel(m)}
              disabled={loading}
              className={`px-3 py-1 rounded-full text-xs font-semibold transition-colors disabled:opacity-50 ${
                model === m ? "bg-violet-600 text-white shadow-sm" : "text-gray-500 hover:text-gray-700"
              }`}
            >
              {m === "gemini" ? "Gemini" : "GPT-4o"}
            </button>
          ))}
        </div>

        <button onClick={() => handleGenerate(false)} disabled={loading} className="btn-primary btn-sm">
          {loading ? <><span className="spinner-sm" /> Generating…</> : images.length > 0 ? "Continue Missing" : "Generate Illustrations"}
        </button>

        {images.length > 0 && !confirmRegen && (
          <button onClick={() => handleGenerate(true)} disabled={loading} className="btn-secondary btn-sm">Force Regen All</button>
        )}

        {confirmRegen && (
          <>
            <span className="text-xs text-red-600 font-medium">Regenerate all?</span>
            <button onClick={() => handleGenerate(true)} className="btn-danger btn-sm">Yes, Regen All</button>
            <button onClick={() => setConfirmRegen(false)} className="btn-secondary btn-sm">Cancel</button>
          </>
        )}

        {images.length > 0 && !loading && (
          <>
            <button onClick={downloadAll} className="btn-secondary btn-sm">⬇ All</button>
            <button onClick={handleExportPdf} disabled={exportingPdf} className="btn-secondary btn-sm">
              {exportingPdf ? <><span className="spinner-sm" /> Exporting…</> : "PDF Export"}
            </button>
            <button onClick={handleExportPrint} disabled={exportingPrint || loading} className="btn-secondary btn-sm">
              {exportingPrint ? <><span className="spinner-sm" /> Exporting…</> : "PDF (Print)"}
            </button>
          </>
        )}
      </div>

      {/* Progress bar */}
      {loading && (
        <div>
          <div className="flex justify-between text-xs text-gray-400 mb-1">
            <span>Generating illustrations…</span>
            <span>{counts.generated} / {counts.total}</span>
          </div>
          <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
            <div className="h-full bg-violet-500 rounded-full transition-all duration-500" style={{ width: `${progress}%` }} />
          </div>
        </div>
      )}

      {/* Image viewer */}
      {images.length > 0 && (
        <div className="flex-1 flex flex-col min-h-0">
          <div className="flex items-center gap-2 flex-1 min-h-0">
            {/* Prev */}
            <button
              onClick={() => setCurrentIndex(p => Math.max(p - 1, 0))}
              disabled={currentIndex === 0}
              className="shrink-0 w-8 h-8 rounded-full bg-white border border-gray-200 shadow-sm flex items-center justify-center text-gray-500 hover:bg-gray-50 disabled:opacity-30 transition text-lg"
            >
              ‹
            </button>

            {/* Image */}
            <div className="flex-1 relative bg-gray-50 rounded-xl overflow-hidden min-h-0" style={{ aspectRatio: "1" }}>
              <img
                src={cur?.url}
                alt={`Page ${cur?.page}`}
                className={`w-full h-full object-contain transition-opacity ${loading ? "opacity-70" : "opacity-100"}`}
              />
              <button
                onClick={() => downloadImage(cur)}
                className="absolute top-2 right-2 w-7 h-7 bg-white/90 hover:bg-white rounded-full border border-gray-200 shadow-sm flex items-center justify-center text-gray-500 text-sm transition"
                title="Download"
              >
                ⬇
              </button>
              <div className="absolute bottom-2 left-1/2 -translate-x-1/2 bg-black/50 text-white text-xs px-2.5 py-1 rounded-full">
                Page {cur?.page}
              </div>
              {/* Consistency score badge */}
              {cur && consistencyMap[cur.page] !== undefined && (
                <div className="absolute top-2 left-2">
                  <span className={`px-2 py-0.5 rounded-full text-xs font-bold border ${scoreBadgeClass(consistencyMap[cur.page]?.score)}`}>
                    {consistencyMap[cur.page]?.score !== null ? consistencyMap[cur.page]?.score : "?"}
                  </span>
                </div>
              )}
            </div>

            {/* Next */}
            <button
              onClick={() => setCurrentIndex(p => Math.min(p + 1, images.length - 1))}
              disabled={currentIndex >= images.length - 1}
              className="shrink-0 w-8 h-8 rounded-full bg-white border border-gray-200 shadow-sm flex items-center justify-center text-gray-500 hover:bg-gray-50 disabled:opacity-30 transition text-lg"
            >
              ›
            </button>
          </div>

          {/* Consistency issues panel for current image */}
          {cur && consistencyMap[cur.page] && !consistencyMap[cur.page].passed && consistencyMap[cur.page].issues?.length > 0 && (
            <div className="bg-red-50 border border-red-200 rounded-xl p-3 mt-2">
              <div className="flex items-center justify-between mb-1.5">
                <p className="text-xs font-bold text-red-600">Consistency Issues — Page {cur.page}</p>
                <span className={`px-2 py-0.5 rounded-full text-xs font-bold border ${scoreBadgeClass(consistencyMap[cur.page].score)}`}>
                  Score: {consistencyMap[cur.page].score}
                </span>
              </div>
              <ul className="text-xs text-red-500 space-y-0.5 mb-2">
                {consistencyMap[cur.page].issues.map((issue, i) => (
                  <li key={i} className="flex items-start gap-1"><span>✗</span><span>{issue}</span></li>
                ))}
              </ul>
            </div>
          )}

          {/* Validate current page if unvalidated */}
          {cur && consistencyMap[cur.page] === undefined && (
            <button
              onClick={async () => {
                try {
                  await validatePageImage(bookId, cur.page);
                  await loadConsistency();
                  toast.success(`Page ${cur.page} validated`);
                } catch { toast.error("Validation failed"); }
              }}
              className="btn-secondary btn-sm mt-2 text-xs"
            >
              Validate Page {cur?.page}
            </button>
          )}

          {/* Thumbnail strip */}
          <div className="flex gap-1.5 mt-2 overflow-x-auto pb-1">
            {images.map((img, i) => {
              const cs = consistencyMap[img.page];
              const borderColor = cs === undefined
                ? (i === currentIndex ? "border-violet-500" : "border-transparent")
                : cs.passed
                ? (i === currentIndex ? "border-green-500" : "border-green-300")
                : (i === currentIndex ? "border-red-500" : "border-red-300");
              return (
                <button
                  key={img.page}
                  onClick={() => setCurrentIndex(i)}
                  className={`shrink-0 w-10 h-10 rounded-lg overflow-hidden border-2 transition-all relative ${borderColor} ${i !== currentIndex ? "opacity-70 hover:opacity-100" : "shadow-sm"}`}
                >
                  <img src={img.url} alt="" className="w-full h-full object-cover" />
                  {cs && (
                    <div className={`absolute bottom-0 left-0 right-0 text-center text-xs font-bold leading-none py-0.5 ${cs.passed ? "bg-green-500/70 text-white" : "bg-red-500/70 text-white"}`}>
                      {cs.score}
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {images.length > 1 && (
            <p className="text-center text-xs text-gray-400 mt-1">← → arrow keys to navigate</p>
          )}
        </div>
      )}

      {images.length === 0 && !loading && (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center text-gray-400">
            <div className="text-4xl mb-3">🖼️</div>
            <p className="text-sm font-medium text-gray-500">No illustrations yet</p>
            <p className="text-xs mt-1">Generate scenes first, then click Generate Illustrations</p>
          </div>
        </div>
      )}
    </div>
  );
}
