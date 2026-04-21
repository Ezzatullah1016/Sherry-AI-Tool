import { useState, useEffect } from "react";
import { getBookStatus, generatePageScene, updateScenesJson, updatePageScene, getSystemUsage } from "../api/backend";
import { toast } from "./ui/Toast";

export default function BookSummary({ data }) {
  const [bookId] = useState(data.book_id);
  const [pages, setPages]     = useState(data.extracted_pages || []);
  const [scenes, setScenes]   = useState([]);
  const [loading, setLoading] = useState({});
  const [editing, setEditing] = useState({});
  const [saving, setSaving]   = useState({});
  const [errors, setErrors]   = useState({});
  const [expanded, setExpanded] = useState({});
  const [filter, setFilter]   = useState("");
  const [jsonMode, setJsonMode] = useState(false);
  const [jsonText, setJsonText] = useState("");
  const [usage, setUsage]     = useState({ llm_requests: 0, image_requests: 0 });

  useEffect(() => { if (bookId) { refresh(); refreshUsage(); } }, [bookId]);

  const refresh = async () => {
    const r = await getBookStatus(bookId);
    setPages(r.data.extracted_pages);
    setScenes(r.data.generated_scenes);
    setJsonText(JSON.stringify({ book_title: r.data.book_title, pages: r.data.generated_scenes }, null, 2));
  };

  const refreshUsage = async () => {
    try { const r = await getSystemUsage(); setUsage(r.data); } catch {}
  };

  const handleGenerate = async (num, regen = false) => {
    setLoading(p => ({ ...p, [num]: true }));
    setErrors(p => { const n = { ...p }; delete n[num]; return n; });
    setExpanded(p => ({ ...p, [num]: true }));
    try {
      await generatePageScene(bookId, num);
      await refresh(); refreshUsage();
      toast.success(`Page ${num} scene generated.`);
    } catch (err) {
      const msg = err?.response?.data?.detail || err.message || "Generation failed";
      setErrors(p => ({ ...p, [num]: msg }));
      toast.error(`Page ${num} failed: ${msg}`);
    } finally {
      setLoading(p => ({ ...p, [num]: false }));
    }
  };

  const handleGenerateAll = async () => {
    for (const p of pages) await handleGenerate(p.page_number);
  };

  const handleSavePage = async (num) => {
    setSaving(p => ({ ...p, [num]: true }));
    try {
      const edits = editing[num] || {};
      const payload = { ...edits };
      await updatePageScene(bookId, num, payload);
      setEditing(p => { const n = { ...p }; delete n[num]; return n; });
      await refresh();
      toast.success(`Page ${num} saved.`);
    } catch {
      toast.error(`Failed to save page ${num}.`);
    } finally {
      setSaving(p => ({ ...p, [num]: false }));
    }
  };

  const handleSaveJson = async () => {
    try {
      await updateScenesJson(bookId, JSON.parse(jsonText));
      toast.success("scenes.json updated.");
      setJsonMode(false);
      refresh();
    } catch {
      toast.error("Invalid JSON — check formatting.");
    }
  };

  const filtered = pages.filter(p => !filter || String(p.page_number).includes(filter));
  const generatingCount = Object.values(loading).filter(Boolean).length;

  return (
    <div className="space-y-3">
      {/* Toolbar */}
      <div className="card">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-3 flex-1">
            <span className="text-xs text-gray-400 font-medium">{pages.length} pages</span>
            <div className="flex items-center gap-1.5 text-xs text-gray-400 bg-gray-50 rounded-lg px-2.5 py-1 border border-gray-100">
              <span>📝 <strong className="text-gray-700">{usage.llm_requests}</strong></span>
              <span className="text-gray-200">|</span>
              <span>🖼 <strong className="text-gray-700">{usage.image_requests}</strong></span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {/* Jump to page */}
            <input
              type="number" min="1" max={pages.length}
              placeholder="Jump to page…"
              value={filter}
              onChange={e => setFilter(e.target.value)}
              className="input w-32 text-xs"
            />
            {filter && <button onClick={() => setFilter("")} className="btn-ghost btn-xs">Clear</button>}
            <button
              onClick={handleGenerateAll}
              disabled={generatingCount > 0}
              className="btn-primary btn-sm"
            >
              {generatingCount > 0
                ? <><span className="spinner-sm" /> Generating {generatingCount}…</>
                : "Generate All Scenes"}
            </button>
          </div>
        </div>
      </div>

      {/* Page list */}
      <div className="space-y-2">
        {filtered.map(page => {
          const scene     = scenes.find(s => s.page_number === page.page_number);
          const isLoading = loading[page.page_number];
          const isExpanded = !!expanded[page.page_number];
          const isEditing = !!editing[page.page_number];
          const isSaving  = !!saving[page.page_number];
          const edits     = editing[page.page_number] || {};
          const pageError = errors[page.page_number];
          const preview   = page.page_text?.slice(0, 90) + (page.page_text?.length > 90 ? "…" : "");

          return (
            <div key={page.page_number} className="card p-0 overflow-hidden">
              {/* Header row */}
              <div
                className={`flex items-center gap-3 px-4 py-3 cursor-pointer select-none hover:bg-gray-50/60 transition-colors ${isEditing ? "pointer-events-none" : ""}`}
                onClick={() => !isEditing && setExpanded(p => ({ ...p, [page.page_number]: !p[page.page_number] }))}
              >
                <span className="text-xs font-bold text-gray-500 shrink-0 w-14">Page {page.page_number}</span>

                {!isExpanded && (
                  <span className="flex-1 text-xs text-gray-400 truncate">{preview}</span>
                )}
                {isExpanded && <span className="flex-1" />}

                <div className="flex items-center gap-2 shrink-0">
                  {isLoading && <span className="flex items-center gap-1 text-xs text-gray-400"><span className="spinner-sm border-gray-400" />{scene ? "Regenerating…" : "Generating…"}</span>}
                  {pageError && <span className="badge-red" title={pageError}>Failed</span>}
                  {scene
                    ? <span className="badge-green">Scene ✓</span>
                    : <span className="badge-gray">Pending</span>
                  }
                  <span className="text-gray-300 text-sm">{isExpanded ? "▲" : "▼"}</span>
                </div>
              </div>

              {/* Expanded */}
              {isExpanded && (
                <div className="border-t border-gray-50 px-4 py-3 space-y-3">
                  {/* Source text */}
                  <div>
                    <p className="label mb-1">Document Text</p>
                    <p className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3 leading-relaxed whitespace-pre-wrap">{page.page_text}</p>
                  </div>

                  {/* Scene details */}
                  {scene && (
                    <div className="bg-violet-50 rounded-xl p-3 space-y-2">
                      {isEditing ? (
                        <>
                          <div className="grid grid-cols-2 gap-2">
                            <div>
                              <label className="label">Setting</label>
                              <textarea className="input resize-none text-xs" rows={2} value={edits.setting}
                                onChange={e => setEditing(p => ({ ...p, [page.page_number]: { ...p[page.page_number], setting: e.target.value } }))} />
                            </div>
                            <div>
                              <label className="label">Time of Day</label>
                              <input className="input text-xs" value={edits.time_of_day}
                                onChange={e => setEditing(p => ({ ...p, [page.page_number]: { ...p[page.page_number], time_of_day: e.target.value } }))} />
                              <label className="label mt-2">Mood</label>
                              <input className="input text-xs" value={edits.mood}
                                onChange={e => setEditing(p => ({ ...p, [page.page_number]: { ...p[page.page_number], mood: e.target.value } }))} />
                            </div>
                          </div>
                          <div>
                            <label className="label">Composition Notes</label>
                            <textarea className="input resize-none text-xs" rows={2} value={edits.composition_notes}
                              onChange={e => setEditing(p => ({ ...p, [page.page_number]: { ...p[page.page_number], composition_notes: e.target.value } }))} />
                          </div>

                          {/* AI-determined character positions (read-only — set by scene AI) */}
                          {scene.characters && scene.characters.length > 0 && (
                            <div>
                              <label className="label">Character Positions <span className="text-[9px] font-normal text-violet-400 ml-1">✦ AI-determined per scene</span></label>
                              <div className="flex flex-col gap-1.5 mt-1">
                                {scene.characters.map((ch, ci) => {
                                  const p = (ch.placement || "").toLowerCase();
                                  const zone = p.includes("right") ? "right" : p.includes("center") ? "center" : "left";
                                  const zoneColors = { left: "bg-blue-500", center: "bg-violet-500", right: "bg-emerald-500" };
                                  return (
                                    <div key={ci} className="flex items-center gap-2 text-xs">
                                      <span className="w-16 font-medium text-gray-700 truncate">{ch.name}</span>
                                      <div className="flex-1 flex rounded-lg overflow-hidden border border-gray-200 h-5 text-[9px] font-bold">
                                        {["left","center","right"].map(z => (
                                          <div key={z} className={`flex-1 flex items-center justify-center ${zone === z ? zoneColors[z] + " text-white" : "bg-gray-50 text-gray-300"}`}>
                                            {z.charAt(0).toUpperCase() + z.slice(1)}
                                          </div>
                                        ))}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                              <p className="text-[9px] text-gray-400 mt-1">Regenerate the scene to get a new AI-chosen layout.</p>
                            </div>
                          )}

                          <div className="flex gap-2 pt-1">
                            <button onClick={() => handleSavePage(page.page_number)} disabled={isSaving} className="btn-primary btn-sm">
                              {isSaving ? <><span className="spinner-sm" /> Saving…</> : "Save"}
                            </button>
                            <button onClick={() => setEditing(p => { const n = { ...p }; delete n[page.page_number]; return n; })} disabled={isSaving} className="btn-secondary btn-sm">Cancel</button>
                          </div>
                        </>
                      ) : (
                        <>
                          <div className="grid grid-cols-2 gap-3 text-xs">
                            <div>
                              <span className="label">Setting</span>
                              <p className="text-gray-700">{scene.setting} — {scene.time_of_day}</p>
                            </div>
                            <div>
                              <span className="label">Mood</span>
                              <p className="text-gray-700">{scene.mood}</p>
                            </div>
                          </div>
                          <div className="text-xs">
                            <span className="label">Composition</span>
                            <p className="text-gray-700">{scene.composition_notes}</p>
                          </div>

                          {/* Spatial placement visualiser */}
                          {scene.characters && scene.characters.length > 0 && (
                            <div className="text-xs">
                              <span className="label">Character Positions</span>
                              <div className="mt-1 flex flex-col gap-1.5">
                                {scene.characters.map((ch, ci) => {
                                  const p = (ch.placement || "").toLowerCase();
                                  const zone = p.includes("right") ? "right" : p.includes("center") ? "center" : "left";
                                  const zoneColors = { left: "bg-blue-500", center: "bg-violet-500", right: "bg-emerald-500" };
                                  return (
                                    <div key={ci} className="flex items-center gap-2">
                                      <span className="w-16 font-medium text-gray-700 truncate">{ch.name}</span>
                                      <div className="flex-1 flex rounded-lg overflow-hidden border border-gray-200 h-5 text-[9px] font-bold">
                                        {["left","center","right"].map(z => (
                                          <div
                                            key={z}
                                            className={`flex-1 flex items-center justify-center transition-colors ${zone === z ? zoneColors[z] + " text-white" : "bg-gray-50 text-gray-300"}`}
                                          >
                                            {z.charAt(0).toUpperCase() + z.slice(1)}
                                          </div>
                                        ))}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          )}

                          <button
                            className="btn-secondary btn-xs"
                            onClick={() => setEditing(p => ({ ...p, [page.page_number]: { setting: scene.setting || "", time_of_day: scene.time_of_day || "", mood: scene.mood || "", composition_notes: scene.composition_notes || "" } }))}
                          >
                            Edit Scene
                          </button>
                        </>
                      )}
                    </div>
                  )}

                  {/* Generate / regen */}
                  <div>
                    {pageError && <p className="text-xs text-red-600 mb-2">{pageError}</p>}
                    {isLoading ? (
                      <div className="flex items-center gap-2 text-xs text-gray-400">
                        <span className="spinner-sm border-gray-400" />
                        {scene ? "Regenerating scene…" : "Generating scene…"}
                      </div>
                    ) : (
                      <button
                        className={scene ? "btn-secondary btn-sm" : "btn-primary btn-sm"}
                        onClick={() => handleGenerate(page.page_number, !!scene)}
                        disabled={isEditing}
                      >
                        {scene ? "✨ Regenerate Scene" : "🚀 Generate Scene"}
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Advanced JSON */}
      <div className="card">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-bold text-gray-400 uppercase tracking-wide">Advanced — scenes.json</span>
          <div className="flex gap-2">
            <button onClick={() => setJsonMode(!jsonMode)} className="btn-secondary btn-xs">
              {jsonMode ? "Cancel" : "Edit JSON"}
            </button>
            {jsonMode && <button onClick={handleSaveJson} className="btn-primary btn-xs">Save</button>}
          </div>
        </div>
        {jsonMode
          ? <textarea className="input font-mono text-xs resize-none h-64" value={jsonText} onChange={e => setJsonText(e.target.value)} />
          : <pre className="text-xs text-gray-500 bg-gray-50 rounded-lg p-3 overflow-auto max-h-48 leading-relaxed">{jsonText}</pre>
        }
      </div>
    </div>
  );
}
