import { useState, useRef } from "react";
import { uploadDocx } from "../api/backend";
import { toast } from "./ui/Toast";

export default function UploadDocx({ onSuccess }) {
  const [file, setFile]       = useState(null);
  const [loading, setLoading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef(null);

  const acceptFile = (f) => {
    if (!f) return;
    if (!f.name.endsWith(".docx")) { toast.error("Only .docx files are supported."); return; }
    setFile(f);
  };

  const handleUpload = async () => {
    if (!file) { toast.error("Please select a DOCX file."); return; }
    setLoading(true);
    try {
      const res = await uploadDocx(file);
      onSuccess(res.data);
    } catch (err) {
      toast.error("Upload failed: " + (err?.response?.data?.detail || err?.message || "Unknown error"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <h2 className="text-lg font-bold text-gray-900 mb-1">Upload Storybook</h2>
      <p className="text-sm text-gray-400 mb-5">Drop your DOCX file to extract pages, generate scenes and illustrations.</p>

      {/* Drop zone */}
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={e => { e.preventDefault(); setDragging(true); }}
        onDragLeave={e => { e.preventDefault(); setDragging(false); }}
        onDrop={e => { e.preventDefault(); setDragging(false); acceptFile(e.dataTransfer.files[0]); }}
        className={`
          relative flex flex-col items-center justify-center gap-2 p-8 mb-4
          rounded-xl border-2 border-dashed cursor-pointer transition-all select-none
          ${dragging  ? "border-violet-400 bg-violet-50" :
            file      ? "border-emerald-400 bg-emerald-50" :
                        "border-gray-200 bg-gray-50 hover:border-violet-300 hover:bg-violet-50/40"}
        `}
      >
        <span className="text-3xl">{file ? "📄" : "📂"}</span>
        {file ? (
          <div className="text-center">
            <p className="text-sm font-semibold text-emerald-700">{file.name}</p>
            <button
              onClick={e => { e.stopPropagation(); setFile(null); }}
              className="text-xs text-gray-400 hover:text-red-500 mt-1 transition-colors"
            >
              ✕ Remove
            </button>
          </div>
        ) : (
          <div className="text-center">
            <p className="text-sm font-semibold text-gray-600">{dragging ? "Drop it here!" : "Drag & drop your DOCX"}</p>
            <p className="text-xs text-gray-400 mt-0.5">or click to browse</p>
          </div>
        )}
        <input ref={inputRef} type="file" accept=".docx" className="hidden" onChange={e => acceptFile(e.target.files[0])} />
      </div>

      <button onClick={handleUpload} disabled={loading || !file} className="btn-primary w-full">
        {loading ? <><span className="spinner" /> Processing…</> : "Upload & Analyze"}
      </button>
    </div>
  );
}
