import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import UploadDocx from "../components/UploadDocx";
import { listBooks, deleteBook } from "../api/backend";
import { toast } from "../components/ui/Toast";

const STATUS = {
  images_done: { label: "Complete",      cls: "badge-green" },
  scenes_ready: { label: "Scenes Ready", cls: "badge-yellow" },
  uploaded:     { label: "Uploaded",     cls: "badge-gray" },
};

function SkeletonCard() {
  return (
    <div className="h-14 rounded-xl bg-gradient-to-r from-gray-100 via-gray-200 to-gray-100 bg-[length:200%_100%] animate-pulse" />
  );
}

export default function Home() {
  const navigate = useNavigate();
  const [books, setBooks]           = useState([]);
  const [loading, setLoading]       = useState(true);
  const [confirmId, setConfirmId]   = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  useEffect(() => {
    const lastId = localStorage.getItem("lastBookId");
    if (lastId) { navigate(`/book/${lastId}`, { replace: true }); return; }
    listBooks()
      .then(r => setBooks(r.data || []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const handleDelete = async (id) => {
    setDeletingId(id);
    try {
      await deleteBook(id);
      if (localStorage.getItem("lastBookId") === id) localStorage.removeItem("lastBookId");
      setBooks(prev => prev.filter(b => b.id !== id));
      toast.success("Book deleted.");
    } catch (err) {
      toast.error("Delete failed: " + (err?.response?.data?.detail || err.message));
    } finally {
      setDeletingId(null);
      setConfirmId(null);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Top nav */}
      <nav className="bg-white border-b border-gray-100 shadow-sm">
        <div className="max-w-3xl mx-auto px-4 py-4 flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-violet-600 flex items-center justify-center text-white font-bold text-sm">B</div>
          <span className="font-bold text-gray-900 text-lg">Baily &amp; Co</span>
          <span className="text-gray-300 text-sm ml-1">Storybook Engine</span>
        </div>
      </nav>

      <div className="max-w-3xl mx-auto px-4 py-10">
        {/* Hero */}
        <div className="text-center mb-10">
          <h1 className="text-3xl font-bold text-gray-900 mb-2">Your Storybooks</h1>
          <p className="text-gray-500 text-sm">Upload a DOCX to generate scenes, characters, and illustrations.</p>
        </div>

        {/* Skeletons */}
        {loading && (
          <div className="space-y-3 mb-8">
            <SkeletonCard /><SkeletonCard /><SkeletonCard />
          </div>
        )}

        {/* Book list */}
        {!loading && books.length > 0 && (
          <div className="mb-8">
            <p className="text-xs font-bold text-gray-400 uppercase tracking-widest mb-3">Recent Books</p>
            <div className="space-y-2">
              {books.map(b => {
                const st = STATUS[b.status] || { label: b.status, cls: "badge-gray" };
                const isConfirm  = confirmId  === b.id;
                const isDeleting = deletingId === b.id;
                return (
                  <div key={b.id} className="flex items-center gap-2 group">
                    <button
                      onClick={() => navigate(`/book/${b.id}`)}
                      className="flex-1 flex items-center justify-between px-4 py-3.5 bg-white rounded-xl border border-gray-100 shadow-sm hover:border-violet-300 hover:shadow-md transition-all text-left"
                    >
                      <span className="font-semibold text-gray-800 text-sm truncate mr-3">{b.title}</span>
                      <span className={st.cls}>{st.label}</span>
                    </button>

                    {isConfirm ? (
                      <div className="flex gap-1.5 items-center shrink-0">
                        <button
                          onClick={() => handleDelete(b.id)}
                          disabled={isDeleting}
                          className="btn-danger btn-sm"
                        >
                          {isDeleting ? <span className="spinner-sm" /> : null}
                          {isDeleting ? "Deleting…" : "Delete"}
                        </button>
                        <button onClick={() => setConfirmId(null)} className="btn-secondary btn-sm">Cancel</button>
                      </div>
                    ) : (
                      <button
                        onClick={() => setConfirmId(b.id)}
                        className="btn-ghost btn-sm opacity-0 group-hover:opacity-100 text-red-400 hover:text-red-600 hover:bg-red-50"
                        title="Delete"
                      >
                        ✕
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Empty state */}
        {!loading && books.length === 0 && (
          <div className="text-center py-12 mb-8">
            <div className="text-5xl mb-4">📚</div>
            <h2 className="text-xl font-bold text-gray-800 mb-2">No storybooks yet</h2>
            <p className="text-gray-400 text-sm max-w-sm mx-auto">
              Upload your first DOCX below to get started.
            </p>
          </div>
        )}

        <UploadDocx onSuccess={b => navigate(`/book/${b.book_id}`)} />
      </div>
    </div>
  );
}
