import { useState, useEffect, useRef } from "react";
import { getBookReferences, uploadBookReferences, deleteBookReference } from "../api/backend";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

const BRAND_DEFAULTS = [
  { filename: "bailey.png", url: "/media/brand/reference/bailey.png", label: "Bailey" },
  { filename: "beau.png",   url: "/media/brand/reference/beau.png",   label: "Beau"   },
];

export default function BookReferences({ bookId }) {
  const [refs, setRefs] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState(new Set());
  const fileInputRef = useRef(null);

  const fetchRefs = async () => {
    try {
      const res = await getBookReferences(bookId);
      setRefs(res.data.references || []);
    } catch {
      // silently ignore
    }
  };

  useEffect(() => {
    fetchRefs();
  }, [bookId]);

  const handleUpload = async (e) => {
    const files = Array.from(e.target.files);
    if (!files.length) return;
    setUploading(true);
    try {
      await uploadBookReferences(bookId, files);
      await fetchRefs();
    } catch (err) {
      console.error("Upload failed", err);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleDelete = async (filename) => {
    setDeleting((prev) => new Set(prev).add(filename));
    try {
      await deleteBookReference(bookId, filename);
      await fetchRefs();
    } catch (err) {
      console.error("Delete failed", err);
    } finally {
      setDeleting((prev) => {
        const next = new Set(prev);
        next.delete(filename);
        return next;
      });
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-sm font-bold text-gray-800">Reference Images</h2>
          <p className="text-xs text-gray-400 mt-0.5">
            Uploaded with every page — characters, style guides, locations
          </p>
        </div>
        <button
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
          className="flex items-center gap-1.5 px-3 py-1.5 bg-violet-600 hover:bg-violet-700 disabled:opacity-50 text-white text-xs font-semibold rounded-lg transition-colors"
        >
          {uploading ? (
            <>
              <svg className="animate-spin w-3.5 h-3.5" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
              </svg>
              Uploading…
            </>
          ) : (
            <>
              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12" />
              </svg>
              Upload Images
            </>
          )}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          multiple
          className="hidden"
          onChange={handleUpload}
        />
      </div>

      {/* Grid — always shows Bailey & Beau first (locked), then user uploads */}
      <div className="grid grid-cols-3 gap-3">

        {/* Locked brand defaults */}
        {BRAND_DEFAULTS.map((def) => (
          <div key={def.filename} className="relative rounded-lg overflow-hidden border-2 border-violet-200 bg-violet-50 aspect-square">
            <img
              src={`${API_BASE}${def.url}`}
              alt={def.label}
              className="w-full h-full object-cover"
            />
            {/* Lock badge */}
            <div className="absolute top-1.5 right-1.5 bg-violet-600 text-white text-[9px] font-bold px-1.5 py-0.5 rounded-full leading-tight">
              DEFAULT
            </div>
            <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/60 to-transparent px-2 py-1">
              <p className="text-white text-[10px] font-semibold truncate">{def.label}</p>
            </div>
          </div>
        ))}

        {/* User uploaded refs */}
        {refs.map((ref) => (
          <div key={ref.filename} className="relative group rounded-lg overflow-hidden border border-gray-100 bg-gray-50 aspect-square">
            <img
              src={`${API_BASE}${ref.url}`}
              alt={ref.filename}
              className="w-full h-full object-cover"
            />
            <div className="absolute inset-0 bg-black/0 group-hover:bg-black/40 transition-colors flex items-center justify-center">
              <button
                onClick={() => handleDelete(ref.filename)}
                disabled={deleting.has(ref.filename)}
                className="opacity-0 group-hover:opacity-100 transition-opacity bg-red-500 hover:bg-red-600 text-white rounded-full w-7 h-7 flex items-center justify-center text-xs font-bold disabled:opacity-50"
                title="Delete"
              >
                {deleting.has(ref.filename) ? (
                  <svg className="animate-spin w-3.5 h-3.5" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
                  </svg>
                ) : "×"}
              </button>
            </div>
            <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/60 to-transparent px-2 py-1">
              <p className="text-white text-[10px] truncate">{ref.filename}</p>
            </div>
          </div>
        ))}

        {/* Add more tile */}
        <div
          onClick={() => fileInputRef.current?.click()}
          className="border-2 border-dashed border-gray-200 rounded-lg aspect-square flex flex-col items-center justify-center cursor-pointer hover:border-violet-300 hover:bg-violet-50/30 transition-colors"
        >
          <span className="text-gray-300 text-2xl">+</span>
          <span className="text-gray-300 text-[10px] mt-1">Add more</span>
        </div>
      </div>

      <p className="text-xs text-gray-400 mt-3">
        {2 + refs.length} reference{2 + refs.length !== 1 ? "s" : ""} — injected into every illustration
        {refs.length === 0 && <span className="text-gray-300"> (Bailey &amp; Beau always included)</span>}
      </p>
    </div>
  );
}
