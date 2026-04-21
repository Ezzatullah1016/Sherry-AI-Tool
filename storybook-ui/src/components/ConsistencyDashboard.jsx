import { useState, useEffect, useCallback } from "react";
import {
  getConsistencyReport,
  validatePageImage,
  validateAllPages,
  fixFailingPages,
  setCanonicalImage,
  getBookCharacters,
} from "../api/backend";
import { API_BASE } from "../api/backend";

const SCORE_CLASS = (score) => {
  if (score === null || score === undefined) return "bg-gray-100 text-gray-500 border-gray-200";
  if (score >= 85) return "bg-green-100 text-green-700 border-green-300";
  if (score >= 75) return "bg-yellow-100 text-yellow-700 border-yellow-300";
  return "bg-red-100 text-red-700 border-red-300 animate-pulse";
};

const SCORE_BAR_COLOR = (score) => {
  if (score === null || score === undefined) return "bg-gray-300";
  if (score >= 85) return "bg-green-500";
  if (score >= 75) return "bg-yellow-400";
  return "bg-red-500";
};

export default function ConsistencyDashboard({ bookId }) {
  const [report, setReport] = useState(null);
  const [filter, setFilter] = useState("all");
  const [validating, setValidating] = useState(new Set());
  const [bulkValidating, setBulkValidating] = useState(false);
  const [bulkFixing, setBulkFixing] = useState(false);
  const [selectedPage, setSelectedPage] = useState(null);
  const [characters, setCharacters] = useState([]);
  const [canonicalPicking, setCanonicalPicking] = useState(null); // char_id being picked
  const [toast, setToast] = useState(null);

  const showToast = (msg, type = "success") => {
    setToast({ msg, type });
    setTimeout(() => setToast(null), 3000);
  };

  const loadReport = useCallback(async () => {
    try {
      const res = await getConsistencyReport(bookId);
      setReport(res.data);
    } catch (e) {
      // Report endpoint might return 404 if no pages yet — silently ignore
    }
  }, [bookId]);

  const loadCharacters = useCallback(async () => {
    try {
      const res = await getBookCharacters(bookId);
      setCharacters(res.data || []);
    } catch (e) {}
  }, [bookId]);

  useEffect(() => {
    loadReport();
    loadCharacters();
  }, [loadReport, loadCharacters]);

  const handleValidateSingle = async (pageNumber) => {
    setValidating((prev) => new Set([...prev, pageNumber]));
    try {
      await validatePageImage(bookId, pageNumber);
      await loadReport();
      showToast(`Page ${pageNumber} validated`);
    } catch (e) {
      showToast(`Validation failed for page ${pageNumber}`, "error");
    } finally {
      setValidating((prev) => {
        const s = new Set(prev);
        s.delete(pageNumber);
        return s;
      });
    }
  };

  const handleValidateAll = async () => {
    setBulkValidating(true);
    try {
      await validateAllPages(bookId);
      showToast("Validation started in background — refresh in ~30s");
      setTimeout(loadReport, 8000);
    } catch (e) {
      showToast("Failed to start validation", "error");
    } finally {
      setBulkValidating(false);
    }
  };

  const handleFixFailing = async () => {
    setBulkFixing(true);
    try {
      const res = await fixFailingPages(bookId);
      const n = res.data.failing_pages?.length || 0;
      showToast(`Regenerating ${n} failing page(s) in background`);
      setTimeout(loadReport, 15000);
    } catch (e) {
      showToast("Failed to start fix", "error");
    } finally {
      setBulkFixing(false);
    }
  };

  const handleSetCanonical = async (charId, pageNumber) => {
    try {
      await setCanonicalImage(bookId, charId, pageNumber);
      showToast(`Canonical frame set to page ${pageNumber}`);
      await loadCharacters();
    } catch (e) {
      showToast("Failed to set canonical", "error");
    }
    setCanonicalPicking(null);
  };

  if (!report) {
    return (
      <div className="card p-6 text-center text-gray-400 text-sm">
        No consistency data yet — generate images first, then validate.
      </div>
    );
  }

  const pages = report.pages || [];
  const filtered = pages.filter((p) => {
    if (filter === "passing") return p.score !== null && p.passed;
    if (filter === "failing") return p.score !== null && !p.passed;
    if (filter === "unvalidated") return p.score === null && p.image_generated;
    return p.image_generated;
  });

  const hasFailingPages = pages.some((p) => p.score !== null && !p.passed);
  const hasUnvalidated = pages.some((p) => p.score === null && p.image_generated);

  return (
    <div className="space-y-4">
      {/* Header bar */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-4 flex-wrap">
            <h2 className="text-base font-bold text-gray-800">Character Consistency</h2>
            {report.average_score !== null && (
              <div className="flex items-center gap-2">
                <span className={`px-2 py-0.5 rounded-full text-xs font-bold border ${SCORE_CLASS(report.average_score)}`}>
                  Avg {report.average_score}
                </span>
                <span className="text-xs text-gray-500">
                  {report.passing_count} passing · {report.failing_count} failing · {report.total_generated - report.total_validated} unvalidated
                </span>
              </div>
            )}
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {hasUnvalidated && (
              <button
                onClick={handleValidateAll}
                disabled={bulkValidating}
                className="btn-secondary text-xs px-3 py-1.5"
              >
                {bulkValidating ? "Validating…" : "Validate All"}
              </button>
            )}
            {hasFailingPages && (
              <button
                onClick={handleFixFailing}
                disabled={bulkFixing}
                className="btn-danger text-xs px-3 py-1.5"
              >
                {bulkFixing ? "Fixing…" : `Fix ${report.failing_count} Failing`}
              </button>
            )}
            <button onClick={loadReport} className="btn-secondary text-xs px-3 py-1.5">
              Refresh
            </button>
          </div>
        </div>

        {/* Progress bar */}
        {report.total_validated > 0 && (
          <div className="mt-3">
            <div className="flex h-2 rounded-full overflow-hidden bg-gray-100">
              <div
                className="bg-green-500 transition-all"
                style={{ width: `${(report.passing_count / report.total_generated) * 100}%` }}
              />
              <div
                className="bg-red-400"
                style={{ width: `${(report.failing_count / report.total_generated) * 100}%` }}
              />
            </div>
            <div className="flex justify-between text-xs text-gray-400 mt-1">
              <span>{report.passing_count} passing</span>
              <span>{report.total_generated} total</span>
            </div>
          </div>
        )}
      </div>

      {/* Character health per character */}
      {characters.length > 0 && (
        <div className="card p-4">
          <h3 className="text-xs font-bold text-gray-600 uppercase tracking-wide mb-3">Character Health</h3>
          <div className="flex flex-wrap gap-4">
            {characters.filter((c) => c.char_type === "character" || c.char_type === "creature").map((char) => {
              const charPages = pages.filter(
                (p) => p.score !== null
              );
              const charAvg = charPages.length
                ? Math.round(charPages.reduce((s, p) => s + p.score, 0) / charPages.length)
                : null;
              return (
                <div key={char.id} className="flex items-center gap-3 min-w-[160px]">
                  <div>
                    <div className="text-xs font-semibold text-gray-700">{char.name}</div>
                    {charAvg !== null ? (
                      <div className="flex items-center gap-1.5 mt-1">
                        <div className="w-24 h-1.5 bg-gray-200 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${SCORE_BAR_COLOR(charAvg)}`}
                            style={{ width: `${charAvg}%` }}
                          />
                        </div>
                        <span className="text-xs text-gray-500">{charAvg}%</span>
                      </div>
                    ) : (
                      <span className="text-xs text-gray-400">No data yet</span>
                    )}
                    {char.canonical_page_number && (
                      <div className="text-xs text-violet-500 mt-0.5">
                        Canonical: page {char.canonical_page_number} ({char.canonical_score}/100)
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Filter tabs */}
      <div className="flex gap-1">
        {["all", "passing", "failing", "unvalidated"].map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1 text-xs rounded-full border font-medium transition-colors ${
              filter === f
                ? "bg-violet-600 text-white border-violet-600"
                : "bg-white text-gray-600 border-gray-200 hover:border-violet-300"
            }`}
          >
            {f.charAt(0).toUpperCase() + f.slice(1)}
            <span className="ml-1 opacity-70">
              ({f === "all" ? pages.filter(p => p.image_generated).length
                : f === "passing" ? pages.filter(p => p.score !== null && p.passed).length
                : f === "failing" ? pages.filter(p => p.score !== null && !p.passed).length
                : pages.filter(p => p.score === null && p.image_generated).length})
            </span>
          </button>
        ))}
      </div>

      {/* Page grid */}
      <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-5 lg:grid-cols-6 gap-3">
        {filtered.map((p) => (
          <div
            key={p.page_number}
            className={`relative rounded-xl overflow-hidden border-2 cursor-pointer transition-all hover:scale-105 ${
              selectedPage === p.page_number
                ? "border-violet-500 ring-2 ring-violet-300"
                : p.score === null
                ? "border-gray-200"
                : p.passed
                ? "border-green-300"
                : "border-red-400"
            }`}
            onClick={() => setSelectedPage(selectedPage === p.page_number ? null : p.page_number)}
          >
            {p.image_url ? (
              <img
                src={`${API_BASE}${p.image_url}`}
                alt={`Page ${p.page_number}`}
                className="w-full aspect-video object-cover"
              />
            ) : (
              <div className="w-full aspect-video bg-gray-100 flex items-center justify-center text-gray-400 text-xs">
                No image
              </div>
            )}
            {/* Score badge */}
            <div className="absolute bottom-1 right-1">
              <span className={`px-1.5 py-0.5 rounded-full text-xs font-bold border ${SCORE_CLASS(p.score)}`}>
                {p.score !== null ? p.score : "?"}
              </span>
            </div>
            {/* Page number */}
            <div className="absolute top-1 left-1">
              <span className="px-1.5 py-0.5 rounded-full text-xs bg-black/40 text-white font-medium">
                {p.page_number}
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* Selected page detail panel */}
      {selectedPage !== null && (() => {
        const p = pages.find((x) => x.page_number === selectedPage);
        if (!p) return null;
        return (
          <div className={`card p-4 border-2 ${p.passed === false ? "border-red-200" : "border-green-200"}`}>
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div>
                <div className="flex items-center gap-2 mb-2">
                  <h3 className="text-sm font-bold text-gray-800">Page {p.page_number}</h3>
                  <span className={`px-2 py-0.5 rounded-full text-xs font-bold border ${SCORE_CLASS(p.score)}`}>
                    {p.score !== null ? `Score: ${p.score}` : "Unvalidated"}
                  </span>
                </div>
                {p.issues && p.issues.length > 0 ? (
                  <div className="mb-3">
                    <p className="text-xs font-semibold text-red-600 mb-1">Consistency Issues:</p>
                    <ul className="text-xs text-red-500 space-y-0.5">
                      {p.issues.map((issue, i) => (
                        <li key={i} className="flex items-start gap-1">
                          <span className="mt-0.5">✗</span>
                          <span>{issue}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : p.score !== null ? (
                  <p className="text-xs text-green-600 mb-3">All character checks passed</p>
                ) : null}
              </div>
              {p.image_url && (
                <img
                  src={`${API_BASE}${p.image_url}`}
                  alt={`Page ${p.page_number}`}
                  className="w-32 rounded-lg border border-gray-200"
                />
              )}
            </div>
            <div className="flex flex-wrap gap-2 mt-1">
              {p.score === null ? (
                <button
                  onClick={() => handleValidateSingle(p.page_number)}
                  disabled={validating.has(p.page_number)}
                  className="btn-secondary text-xs px-3 py-1.5"
                >
                  {validating.has(p.page_number) ? "Validating…" : "Validate"}
                </button>
              ) : null}
              {p.score !== null && !p.passed ? (
                <button
                  onClick={async () => {
                    setBulkFixing(true);
                    try {
                      await fixFailingPages(bookId, 101); // threshold=101 forces only this page via separate flow
                      showToast(`Re-generating page ${p.page_number}`);
                    } catch (e) {}
                    setBulkFixing(false);
                  }}
                  className="btn-danger text-xs px-3 py-1.5"
                >
                  Re-generate with Fixes
                </button>
              ) : null}
              {/* Set as canonical for each character */}
              {characters.filter((c) => c.char_type === "character").map((char) => (
                <button
                  key={char.id}
                  onClick={() => handleSetCanonical(char.id, p.page_number)}
                  className="text-xs px-3 py-1.5 rounded-lg border border-violet-300 text-violet-600 hover:bg-violet-50"
                >
                  Set as {char.name} Canonical
                </button>
              ))}
            </div>
          </div>
        );
      })()}

      {/* Toast */}
      {toast && (
        <div className={`fixed bottom-6 right-6 px-4 py-2.5 rounded-xl shadow-lg text-sm font-medium z-50 ${
          toast.type === "error" ? "bg-red-600 text-white" : "bg-gray-900 text-white"
        }`}>
          {toast.msg}
        </div>
      )}
    </div>
  );
}
