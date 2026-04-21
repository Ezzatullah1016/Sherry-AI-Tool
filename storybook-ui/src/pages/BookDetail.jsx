import { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import BookSummary from "../components/BookSummary";
import ImageGeneration from "../components/ImageGeneration";
import BookReferences from "../components/BookReferences";
import ConsistencyDashboard from "../components/ConsistencyDashboard";
import { getBookStatus, deleteBook, getConsistencyReport } from "../api/backend";
import { toast } from "../components/ui/Toast";

const STEPS = [
  { id: 1, label: "Scenes",     anchor: "scenes" },
  { id: 2, label: "References", anchor: "references" },
];

export default function BookDetail() {
  const { bookId } = useParams();
  const navigate   = useNavigate();
  const [book, setBook]           = useState(null);
  const [error, setError]         = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting]   = useState(false);
  const [healthStats, setHealthStats] = useState(null);
  const [rightTab, setRightTab]   = useState("illustrations"); // "illustrations" | "consistency"

  useEffect(() => {
    if (!bookId) return;
    getConsistencyReport(bookId)
      .then(r => setHealthStats(r.data))
      .catch(() => {});
  }, [bookId]);

  useEffect(() => {
    if (!bookId) return;
    getBookStatus(bookId)
      .then(r => { setBook(r.data); localStorage.setItem("lastBookId", bookId); })
      .catch(() => { setError("Book not found."); localStorage.removeItem("lastBookId"); });
  }, [bookId]);

  const handleDelete = async () => {
    setDeleting(true);
    try {
      await deleteBook(bookId);
      localStorage.removeItem("lastBookId");
      toast.success("Book deleted.");
      navigate("/");
    } catch (err) {
      toast.error("Delete failed: " + (err?.response?.data?.detail || err.message));
      setDeleting(false);
      setConfirmDelete(false);
    }
  };

  const scrollTo = (id) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });

  if (error) return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center">
      <div className="text-center">
        <p className="text-red-600 mb-4 text-sm">{error}</p>
        <button className="btn-secondary" onClick={() => { localStorage.removeItem("lastBookId"); navigate("/"); }}>
          ← Back to Books
        </button>
      </div>
    </div>
  );

  if (!book) return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center">
      <div className="flex items-center gap-3 text-gray-400">
        <span className="spinner border-gray-300" /> Loading book…
      </div>
    </div>
  );

  const cleanTitle = book.book_title?.replace(/^Title:\s*/i, "") || "Untitled Book";

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Top bar */}
      <header className="bg-white border-b border-gray-100 shadow-sm sticky top-0 z-30">
        <div className="max-w-[1400px] mx-auto px-4 py-3 flex items-center gap-3">
          <button
            onClick={() => { localStorage.removeItem("lastBookId"); navigate("/"); }}
            className="btn-ghost btn-sm shrink-0"
          >
            ← Back
          </button>

          <h1 className="flex-1 text-center font-bold text-gray-900 text-sm truncate px-2">{cleanTitle}</h1>

          {/* Step strip */}
          <div className="hidden sm:flex items-center gap-1 shrink-0">
            {STEPS.map((s, i) => (
              <div key={s.id} className="flex items-center">
                <button
                  onClick={() => scrollTo(s.anchor)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-gray-100 text-gray-500 hover:bg-violet-100 hover:text-violet-700 transition-colors"
                >
                  <span className="w-4 h-4 rounded-full bg-gray-200 text-gray-500 flex items-center justify-center text-[10px] font-bold">{s.id}</span>
                  {s.label}
                </button>
                {i < STEPS.length - 1 && <span className="text-gray-200 mx-0.5">›</span>}
              </div>
            ))}
          </div>

          {/* Delete */}
          {confirmDelete ? (
            <div className="flex items-center gap-2 shrink-0">
              <span className="text-xs text-red-600 font-medium hidden sm:block">Delete book?</span>
              <button onClick={handleDelete} disabled={deleting} className="btn-danger btn-sm">
                {deleting ? <><span className="spinner-sm" /> Deleting…</> : "Yes, Delete"}
              </button>
              <button onClick={() => setConfirmDelete(false)} className="btn-secondary btn-sm">Cancel</button>
            </div>
          ) : (
            <button
              onClick={() => setConfirmDelete(true)}
              className="btn-ghost btn-sm text-red-400 hover:text-red-600 hover:bg-red-50 shrink-0"
            >
              Delete
            </button>
          )}
        </div>
      </header>

      {/* Character health bar — shown below header when data available */}
      {healthStats && healthStats.total_validated > 0 && (
        <div className="bg-white border-b border-gray-100 px-4 py-2">
          <div className="max-w-[1400px] mx-auto flex items-center gap-4 flex-wrap">
            <span className="text-xs font-semibold text-gray-500">Character Health:</span>
            <div className="flex items-center gap-1.5">
              <div className="w-32 h-2 bg-gray-100 rounded-full overflow-hidden flex">
                <div
                  className="bg-green-500 h-full"
                  style={{ width: `${(healthStats.passing_count / healthStats.total_generated) * 100}%` }}
                />
                <div
                  className="bg-red-400 h-full"
                  style={{ width: `${(healthStats.failing_count / healthStats.total_generated) * 100}%` }}
                />
              </div>
              <span className={`text-xs font-bold ${
                healthStats.average_score >= 85 ? "text-green-600"
                : healthStats.average_score >= 75 ? "text-yellow-600"
                : "text-red-600"
              }`}>
                {healthStats.average_score}/100
              </span>
            </div>
            <span className="text-xs text-gray-400">
              {healthStats.passing_count}/{healthStats.total_generated} pages passing
            </span>
            {healthStats.failing_count > 0 && (
              <button
                onClick={() => setRightTab("consistency")}
                className="text-xs text-red-500 underline hover:text-red-700"
              >
                {healthStats.failing_count} failing — fix →
              </button>
            )}
          </div>
        </div>
      )}

      {/* 2-column layout — left scrolls, right panel sticks */}
      <div className="flex h-[calc(100vh-var(--header-h,56px))] overflow-hidden max-w-400 mx-auto">

        {/* LEFT — scrollable workflow column */}
        <div className="flex-1 min-w-0 overflow-y-auto px-5 py-5 space-y-6">

          <section id="scenes">
            <p className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2">Step 1 — Scene Generation</p>
            <BookSummary data={book} />
          </section>

          <section id="references">
            <p className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2">Step 2 — Reference Images</p>
            <BookReferences bookId={bookId} />
          </section>

        </div>

        {/* RIGHT — sticky panel with tabs */}
        <div className="w-[52%] shrink-0 border-l border-gray-100 bg-white flex flex-col overflow-hidden">

          {/* Tab bar */}
          <div className="flex border-b border-gray-100 shrink-0">
            {[
              { key: "illustrations", label: "Illustrations", step: "3" },
              { key: "consistency",   label: "Consistency",   step: "4" },
            ].map(t => (
              <button
                key={t.key}
                onClick={() => setRightTab(t.key)}
                className={`flex items-center gap-2 px-5 py-3 text-xs font-semibold border-b-2 transition-colors ${
                  rightTab === t.key
                    ? "border-violet-500 text-violet-700 bg-violet-50/50"
                    : "border-transparent text-gray-400 hover:text-gray-600 hover:bg-gray-50"
                }`}
              >
                <span className={`w-4 h-4 rounded-full flex items-center justify-center text-[9px] font-bold ${
                  rightTab === t.key ? "bg-violet-500 text-white" : "bg-gray-200 text-gray-500"
                }`}>{t.step}</span>
                {t.label}
                {t.key === "consistency" && healthStats?.failing_count > 0 && (
                  <span className="ml-1 px-1.5 py-0.5 rounded-full bg-red-500 text-white text-[9px] font-bold leading-none">
                    {healthStats.failing_count}
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Tab content — scrollable */}
          <div className="flex-1 overflow-y-auto">
            {rightTab === "illustrations" && (
              <div className="p-4">
                <ImageGeneration bookId={bookId} />
              </div>
            )}
            {rightTab === "consistency" && (
              <div className="p-4">
                <ConsistencyDashboard bookId={bookId} />
              </div>
            )}
          </div>

        </div>
      </div>
    </div>
  );
}
