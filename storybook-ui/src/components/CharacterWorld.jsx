import { useState, useEffect, useRef } from "react";
import {
  analyzeBookCharacters, saveCharacterList, getBookCharacters,
  generateCharacterPoses, getCharacterPosesStatus, deleteCharacter,
  updateCharacter, addCharacterSingle, API_BASE,
  setCanonicalImage, getConsistencyReport,
} from "../api/backend";
import { toast } from "./ui/Toast";

const CHAR_TYPES = ["character", "creature", "prop", "object", "location"];

const TYPE_BADGE = {
  character: "badge-purple",
  creature:  "badge-red",
  prop:      "badge-yellow",
  object:    "badge-blue",
  location:  "badge-green",
};

const EMPTY = { name: "", description: "", char_type: "character", keywords: "", tags: "", active: 1, profile: "{}" };

// Profile field definitions per type
const PROFILE_FIELDS = {
  character: [
    { key: "gender",         label: "Gender",               placeholder: "Girl / Boy" },
    { key: "age_appearance", label: "Age Appearance",       placeholder: "~9 years (child, not toddler)" },
    { key: "height",         label: "Height",               placeholder: "slightly taller than Beau" },
    { key: "build",          label: "Build",                placeholder: "slim child proportions, natural posture" },
    { key: "face",           label: "Face & Expression",    placeholder: "soft, rounded. Eyes: large, warm, curious." },
    { key: "skin",           label: "Skin",                 placeholder: "light with warmth, soft rosy cheeks" },
    { key: "hair_color",     label: "Hair Color",           placeholder: "light brown" },
    { key: "hair_style",     label: "Hair Style",           placeholder: "EXACTLY two small buns, one on each side" },
    { key: "hair_signature", label: "Signature Hair Detail",placeholder: "ONE loose ringlet curl on LEFT side only" },
    { key: "clothing",       label: "Clothing",             placeholder: "Purple sweatshirt #764F84, yellow leggings #F0C75E" },
  ],
  creature: [
    { key: "species",   label: "Species / Type",          placeholder: "e.g. golden retriever puppy" },
    { key: "size",      label: "Size",                    placeholder: "fits in a child's arms" },
    { key: "fur_color", label: "Fur / Skin Color",        placeholder: "golden yellow with white chest" },
    { key: "face",      label: "Face & Expression",       placeholder: "big round eyes, floppy ears, friendly" },
    { key: "markings",  label: "Distinctive Markings",    placeholder: "white spot on forehead" },
    { key: "clothing",  label: "Accessories",             placeholder: "red collar with a small bell" },
  ],
  object: [
    { key: "color",     label: "Color",        placeholder: "pastel blue body, yellow wings" },
    { key: "shape",     label: "Shape & Size", placeholder: "small, rounded — fits in a child's palm" },
    { key: "material",  label: "Material",     placeholder: "smooth plastic, slightly glossy" },
    { key: "details",   label: "Details",      placeholder: "propeller at front, two small wheels" },
    { key: "condition", label: "Condition",    placeholder: "slightly worn, well-loved" },
  ],
  prop: [
    { key: "color",     label: "Color",        placeholder: "warm brown, soft fabric" },
    { key: "shape",     label: "Shape & Size", placeholder: "small bear, fits in a child's arms" },
    { key: "material",  label: "Material",     placeholder: "soft plush fabric" },
    { key: "details",   label: "Details",      placeholder: "button eyes, stitched nose, worn patches" },
    { key: "condition", label: "Condition",    placeholder: "well-loved, slightly worn" },
  ],
  location: [
    { key: "atmosphere",       label: "Atmosphere / Mood",  placeholder: "snowy, cold, magical, peaceful" },
    { key: "colors",           label: "Color Palette",      placeholder: "white snow, deep blue sky, warm yellow windows" },
    { key: "key_features",     label: "Key Features",       placeholder: "snow-capped mountains, steaming hot springs" },
    { key: "notable_elements", label: "Notable Elements",   placeholder: "aurora borealis, traditional wooden houses" },
    { key: "lighting",         label: "Lighting",           placeholder: "soft dusk light, green aurora glow" },
  ],
};

function parseProfile(raw) {
  try { return typeof raw === "string" ? JSON.parse(raw || "{}") : (raw || {}); }
  catch { return {}; }
}

function ProfileForm({ charType, profile, onChange }) {
  const fields = PROFILE_FIELDS[charType] || PROFILE_FIELDS.object;
  return (
    <div className="mt-3 pt-3 border-t border-violet-200">
      <p className="text-xs font-bold text-violet-600 uppercase tracking-wide mb-2">
        Identity Profile <span className="text-violet-400 font-normal normal-case">(used to lock character appearance in all illustrations)</span>
      </p>
      <div className="grid grid-cols-2 gap-2">
        {fields.map(f => (
          <div key={f.key} className={f.key === "clothing" || f.key === "face" || f.key === "details" || f.key === "key_features" || f.key === "notable_elements" ? "col-span-2" : ""}>
            <label className="label">{f.label}</label>
            <input
              className="input text-xs"
              value={profile[f.key] || ""}
              onChange={e => onChange({ ...profile, [f.key]: e.target.value })}
              placeholder={f.placeholder}
            />
          </div>
        ))}
      </div>
    </div>
  );
}

function Pills({ value, className = "bg-gray-100 text-gray-500" }) {
  const items = (value || "").split(",").map(t => t.trim()).filter(Boolean);
  if (!items.length) return <span className="text-gray-300 text-xs">—</span>;
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((t, i) => (
        <span key={i} className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${className}`}>{t}</span>
      ))}
    </div>
  );
}

function CharForm({ initial = EMPTY, title, saving, onSave, onCancel }) {
  const [f, setF] = useState(initial);
  const [profileObj, setProfileObj] = useState(() => parseProfile(initial.profile));
  const set = (k, v) => setF(p => ({ ...p, [k]: v }));

  // Reset profile when char_type changes
  const setType = (v) => { setF(p => ({ ...p, char_type: v })); setProfileObj({}); };

  const handleSave = () => {
    if (!f.name.trim()) { toast.error("Name is required."); return; }
    onSave({ ...f, profile: JSON.stringify(profileObj) });
  };

  return (
    <div className="bg-violet-50 border border-violet-200 rounded-xl p-4 mb-3">
      <p className="text-xs font-bold text-violet-700 uppercase tracking-wide mb-3">{title}</p>
      <div className="grid grid-cols-2 gap-3 mb-3">
        <div>
          <label className="label">Name *</label>
          <input className="input" value={f.name} onChange={e => set("name", e.target.value)} placeholder="e.g. Bailey the Dog" />
        </div>
        <div>
          <label className="label">Type</label>
          <select className="input bg-white" value={f.char_type} onChange={e => setType(e.target.value)}>
            {CHAR_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
      </div>
      <div className="mb-3">
        <label className="label">Visual Description</label>
        <textarea className="input resize-none" rows={2} value={f.description} onChange={e => set("description", e.target.value)} placeholder="Describe appearance, colours, features…" />
      </div>
      <div className="grid grid-cols-2 gap-3 mb-3">
        <div>
          <label className="label">Keywords <span className="text-gray-400 font-normal">(image matching)</span></label>
          <input className="input" value={f.keywords} onChange={e => set("keywords", e.target.value)} placeholder="bailey, dog, puppy" />
        </div>
        <div>
          <label className="label">Tags <span className="text-gray-400 font-normal">(labels / SEO)</span></label>
          <input className="input" value={f.tags} onChange={e => set("tags", e.target.value)} placeholder="hero, friendly, main" />
        </div>
      </div>

      <ProfileForm charType={f.char_type} profile={profileObj} onChange={setProfileObj} />

      <div className="flex items-center gap-3 mt-4">
        <button onClick={handleSave} disabled={saving} className="btn-primary btn-sm">
          {saving ? <><span className="spinner-sm" /> Saving…</> : "Save"}
        </button>
        <button onClick={onCancel} disabled={saving} className="btn-secondary btn-sm">Cancel</button>
        <label className="ml-auto flex items-center gap-2 text-xs text-gray-500 cursor-pointer select-none">
          <input type="checkbox" checked={f.active === 1} onChange={e => set("active", e.target.checked ? 1 : 0)} className="accent-violet-600" />
          Active in illustrations
        </label>
      </div>
    </div>
  );
}

export default function CharacterWorld({ bookId }) {
  const [open, setOpen]           = useState(false);
  const [phase, setPhase]         = useState("idle");
  const [proposed, setProposed]   = useState([]);
  const [saved, setSaved]         = useState([]);
  const [poses, setPoses]         = useState({ total: 0, completed: 0, pending: 0 });
  const [error, setError]         = useState(null);
  const pollRef = useRef(null);

  const [adding, setAdding]         = useState(false);
  const [savingAdd, setSavingAdd]   = useState(false);
  const [editId, setEditId]         = useState(null);
  const [savingEdit, setSavingEdit] = useState(false);
  const [confirmDel, setConfirmDel] = useState(null);
  const [generatingIds, setGeneratingIds] = useState(new Set());

  useEffect(() => {
    if (!bookId) return;
    getBookCharacters(bookId).then(r => {
      const chars = r.data?.characters || [];
      setSaved(chars);
      if (chars.length > 0) setPhase("manage");
      setPoses({ total: chars.length, completed: chars.filter(c => c.poses_generated).length, pending: chars.filter(c => !c.poses_generated).length });
    }).catch(() => {});
  }, [bookId]);

  const stopPoll = () => { if (pollRef.current) clearInterval(pollRef.current); };

  const startPolling = () => {
    stopPoll();
    pollRef.current = setInterval(async () => {
      try {
        const r = await getCharacterPosesStatus(bookId);
        const { total, completed, pending, characters } = r.data;
        setPoses({ total, completed, pending });
        setSaved(characters || []);
        if (pending === 0 && total > 0) { stopPoll(); setGeneratingIds(new Set()); toast.success("All references generated."); }
      } catch {}
    }, 3000);
  };

  useEffect(() => () => stopPoll(), []);

  const refresh = async () => {
    const r = await getBookCharacters(bookId);
    const chars = r.data?.characters || [];
    setSaved(chars);
    setPoses({ total: chars.length, completed: chars.filter(c => c.poses_generated).length, pending: chars.filter(c => !c.poses_generated).length });
    return chars;
  };

  // ── AI flow ──────────────────────────────────────────────────────────────────
  const handleAnalyze = async () => {
    setPhase("analyzing"); setError(null);
    try {
      const r = await analyzeBookCharacters(bookId);
      setProposed((r.data?.proposed_characters || []).map(c => ({ ...c, _keep: true, tags: "" })));
      setPhase("review");
    } catch (err) {
      setError("Analysis failed: " + (err?.response?.data?.detail || err.message));
      setPhase(saved.length > 0 ? "manage" : "idle");
    }
  };

  const handleSaveProposed = async () => {
    const toSave = proposed.filter(c => c._keep).map(({ _keep, ...r }) => r);
    if (!toSave.length) { setError("No characters selected."); return; }
    setPhase("saving"); setError(null);
    try {
      await saveCharacterList(bookId, toSave);
      await refresh();
      setProposed([]); setPhase("manage");
      toast.success(`${toSave.length} character(s) saved.`);
    } catch (err) {
      setError("Save failed: " + (err?.response?.data?.detail || err.message));
      setPhase("review");
    }
  };

  // ── CRUD ─────────────────────────────────────────────────────────────────────
  const handleAdd = async (form) => {
    setSavingAdd(true);
    try { await addCharacterSingle(bookId, form); await refresh(); setAdding(false); toast.success(`${form.name} added.`); }
    catch (err) { toast.error("Add failed: " + (err?.response?.data?.detail || err.message)); }
    finally { setSavingAdd(false); }
  };

  const handleEdit = async (id, form) => {
    setSavingEdit(true);
    try { await updateCharacter(bookId, id, form); await refresh(); setEditId(null); toast.success("Updated."); }
    catch (err) { toast.error("Update failed: " + (err?.response?.data?.detail || err.message)); }
    finally { setSavingEdit(false); }
  };

  const handleDelete = async (id) => {
    try { await deleteCharacter(bookId, id); const chars = await refresh(); if (!chars.length) setPhase("idle"); toast.success("Removed."); }
    catch { toast.error("Delete failed."); }
    finally { setConfirmDel(null); }
  };

  const handleToggle = async (char) => {
    const v = char.active === 1 ? 0 : 1;
    try { await updateCharacter(bookId, char.id, { active: v }); setSaved(prev => prev.map(c => c.id === char.id ? { ...c, active: v } : c)); }
    catch { toast.error("Could not update."); }
  };

  const handleGenPoses = async (char) => {
    setGeneratingIds(prev => new Set([...prev, char.id]));
    try { await generateCharacterPoses(bookId, char.id); startPolling(); }
    catch { setGeneratingIds(prev => { const s = new Set(prev); s.delete(char.id); return s; }); toast.error("Failed to start."); }
  };

  const handleGenAll = async () => {
    for (const c of saved.filter(c => !c.poses_generated)) {
      setGeneratingIds(prev => new Set([...prev, c.id]));
      try { await generateCharacterPoses(bookId, c.id); } catch {}
    }
    startPolling();
  };

  const handleRegenAll = async () => {
    for (const c of saved) {
      setGeneratingIds(prev => new Set([...prev, c.id]));
      try { await generateCharacterPoses(bookId, c.id); } catch {}
    }
    startPolling();
  };

  // Show reference_grid.png (all angles) in card; fall back to pose_01 for legacy chars
  const poseUrl = (c) => `${API_BASE}/media/books/${c.book_id}/characters/${c.id}/reference_grid.png`;
  const activeCount = saved.filter(c => c.active !== 0).length;

  return (
    <div className={`rounded-xl border transition-all ${open ? "border-violet-200 shadow-sm" : "border-gray-100"} bg-white`}>
      {/* Header */}
      <button
        className="w-full flex items-center justify-between px-4 py-3 text-left rounded-xl"
        onClick={() => setOpen(o => !o)}
      >
        <div className="flex items-center gap-3">
          <div className="w-7 h-7 rounded-lg bg-violet-100 flex items-center justify-center">
            <span className="text-sm">🎭</span>
          </div>
          <div>
            <span className="font-bold text-sm text-gray-900">Character World</span>
            <span className="ml-2 text-xs text-gray-400">
              {saved.length > 0
                ? `${saved.length} characters · ${poses.completed} refs · ${activeCount} active`
                : "Analyze book to build references"}
            </span>
          </div>
        </div>
        <span className="text-gray-400 text-sm">{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="px-4 pb-4 border-t border-gray-50">
          {error && (
            <div className="flex items-start justify-between gap-2 bg-red-50 border border-red-200 text-red-700 text-xs px-3 py-2 rounded-lg mt-3 mb-3">
              <span>{error}</span>
              <button onClick={() => setError(null)} className="shrink-0 text-red-400 hover:text-red-600">✕</button>
            </div>
          )}

          {/* Analyzing */}
          {phase === "analyzing" && (
            <div className="flex items-center gap-2 py-4 text-sm text-gray-500">
              <span className="spinner border-violet-400" /> Analyzing book content…
            </div>
          )}

          {/* Review proposed */}
          {phase === "review" && (
            <div className="pt-3">
              <p className="text-xs text-gray-500 mb-3">Review the AI suggestions. Uncheck any you don't need.</p>
              <div className="space-y-2 mb-3 max-h-[36rem] overflow-y-auto pr-1">
                {proposed.map((c, i) => {
                  const profile = parseProfile(c.profile);
                  const updateProposed = (patch) => setProposed(prev => prev.map((x, j) => j === i ? { ...x, ...patch } : x));
                  return (
                    <div key={i} className={`rounded-lg border transition-all ${c._keep ? "bg-violet-50 border-violet-200" : "bg-gray-50 border-gray-200 opacity-50"}`}>
                      <div className="flex gap-3 items-start p-3">
                        <input type="checkbox" checked={c._keep} onChange={e => updateProposed({ _keep: e.target.checked })} className="mt-0.5 accent-violet-600" />
                        <div className="flex-1 grid grid-cols-2 gap-2">
                          <input value={c.name} onChange={e => updateProposed({ name: e.target.value })}
                            className="input text-xs" placeholder="Name" />
                          <select value={c.char_type} onChange={e => updateProposed({ char_type: e.target.value, profile: "{}" })}
                            className="input text-xs bg-white">
                            {CHAR_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
                          </select>
                          <input value={c.description} onChange={e => updateProposed({ description: e.target.value })}
                            className="input text-xs col-span-2" placeholder="Visual description" />
                          <input value={c.keywords} onChange={e => updateProposed({ keywords: e.target.value })}
                            className="input text-xs col-span-2" placeholder="Keywords (comma-separated)" />
                        </div>
                      </div>
                      {c._keep && (
                        <div className="px-3 pb-3">
                          <ProfileForm
                            charType={c.char_type}
                            profile={profile}
                            onChange={p => updateProposed({ profile: JSON.stringify(p) })}
                          />
                        </div>
                      )}
                    </div>
                  );
                })}
                {proposed.length === 0 && <p className="text-xs text-gray-400 py-3">No elements found in this book.</p>}
              </div>
              <div className="flex gap-2">
                <button onClick={handleSaveProposed} className="btn-primary btn-sm">
                  Save {proposed.filter(c => c._keep).length} Selected
                </button>
                <button onClick={() => { setPhase(saved.length > 0 ? "manage" : "idle"); setProposed([]); }} className="btn-secondary btn-sm">Cancel</button>
              </div>
            </div>
          )}

          {/* Saving */}
          {phase === "saving" && (
            <div className="flex items-center gap-2 py-4 text-sm text-gray-500">
              <span className="spinner border-violet-400" /> Saving characters…
            </div>
          )}

          {/* Management */}
          {(phase === "idle" || phase === "manage") && (
            <div className="pt-3">
              {/* Toolbar */}
              <div className="flex flex-wrap gap-2 mb-4 items-center">
                <button onClick={() => { setAdding(true); setEditId(null); }} disabled={adding} className="btn-primary btn-sm">
                  + Add Character
                </button>
                <button onClick={handleAnalyze} className="btn-secondary btn-sm">
                  {saved.length > 0 ? "Re-analyze with AI" : "Analyze Book with AI and generated scenes to create characters"}
                </button>
                {poses.pending > 0 && (
                  <button onClick={handleGenAll} className="btn-success btn-sm">
                    Generate {poses.pending} Missing Ref{poses.pending !== 1 ? "s" : ""}
                  </button>
                )}
                {saved.length > 0 && (
                  <button onClick={handleRegenAll} className="btn-secondary btn-sm" title="Regenerate all reference images with the latest style settings">
                    Regen All Refs
                  </button>
                )}
                {generatingIds.size > 0 && (
                  <div className="flex items-center gap-1.5 text-xs text-violet-600 ml-1">
                    <span className="spinner-sm border-violet-400" />
                    Generating {generatingIds.size} reference{generatingIds.size !== 1 ? "s" : ""}…
                  </div>
                )}
              </div>

              {/* Add form */}
              {adding && <CharForm title="New Character" saving={savingAdd} onSave={handleAdd} onCancel={() => setAdding(false)} />}

              {/* Empty */}
              {!saved.length && !adding && (
                <p className="text-sm text-gray-400 text-center py-6">No characters yet. Add one manually or use AI analysis.</p>
              )}

              {/* Character cards */}
              {saved.length > 0 && (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                    {saved.map(char => {
                      const isEdit   = editId === char.id;
                      const isDel    = confirmDel === char.id;
                      const isGen    = generatingIds.has(char.id);
                      const inactive = char.active === 0;

                      return (
                        <div
                          key={char.id}
                          className={`rounded-xl border flex flex-col overflow-hidden shadow-sm transition-all ${inactive ? "opacity-60" : ""} ${isEdit ? "ring-2 ring-violet-400 border-violet-300" : "border-gray-200"}`}
                        >
                          {/* Thumbnail */}
                          <div className="relative aspect-square bg-gray-100">
                            {char.poses_generated ? (
                              <img
                                src={`${poseUrl(char)}?t=${char.id}`}
                                alt={char.name}
                                className="w-full h-full object-cover"
                                onError={e => { e.target.style.display = "none"; }}
                              />
                            ) : (
                              <div className="flex flex-col items-center justify-center h-full gap-1">
                                <span className="text-3xl">{isGen ? "⏳" : "🎨"}</span>
                                {isGen && <span className="text-[10px] text-violet-500">Generating…</span>}
                              </div>
                            )}

                            {/* Status overlay badges */}
                            <div className="absolute top-1.5 left-1.5 flex flex-col gap-1">
                              <span className={`${TYPE_BADGE[char.char_type] || "badge-gray"} text-[9px] px-1.5 py-0.5`}>
                                {char.char_type}
                              </span>
                              {inactive && <span className="badge-gray text-[9px] px-1.5 py-0.5">off</span>}
                            </div>

                            {/* Active toggle pill */}
                            <button
                              onClick={() => handleToggle(char)}
                              className={`absolute top-1.5 right-1.5 text-[9px] font-semibold px-1.5 py-0.5 rounded-full border transition-colors ${
                                char.active !== 0
                                  ? "bg-emerald-100/90 text-emerald-700 border-emerald-300"
                                  : "bg-gray-100/90 text-gray-400 border-gray-300"
                              }`}
                            >
                              {char.active !== 0 ? "✓" : "—"}
                            </button>
                          </div>

                          {/* Info */}
                          <div className="px-2 pt-2 pb-1 flex-1">
                            <p className="font-semibold text-xs text-gray-900 truncate leading-tight mb-1">{char.name}</p>
                            {char.keywords && (
                              <Pills value={char.keywords} className="bg-violet-50 text-violet-600" />
                            )}
                            {/* Canonical frame indicator */}
                            {char.canonical_page_number && (
                              <div className="mt-1.5 flex items-center gap-1.5">
                                <span className="text-[9px] font-semibold text-violet-500 bg-violet-50 border border-violet-200 px-1.5 py-0.5 rounded-full">
                                  Canon p{char.canonical_page_number}
                                </span>
                                {char.canonical_score > 0 && (
                                  <span className="text-[9px] font-bold text-green-600">{char.canonical_score}/100</span>
                                )}
                              </div>
                            )}
                          </div>

                          {/* Action bar */}
                          <div className="border-t border-gray-100 px-2 py-1.5 flex items-center gap-1 flex-wrap">
                            {/* Edit */}
                            <button
                              onClick={() => { setEditId(isEdit ? null : char.id); setAdding(false); setConfirmDel(null); }}
                              className={`btn-xs flex-1 ${isEdit ? "bg-violet-100 text-violet-700" : "btn-ghost"}`}
                            >
                              {isEdit ? "Close" : "Edit"}
                            </button>

                            {/* Gen ref */}
                            {!isGen ? (
                              <button
                                onClick={() => handleGenPoses(char)}
                                className="btn-xs bg-violet-50 text-violet-700 border border-violet-200 hover:bg-violet-100"
                                title={char.poses_generated ? "Regenerate reference images" : "Generate reference images"}
                              >
                                {char.poses_generated ? "Regen" : "Gen"}
                              </button>
                            ) : (
                              <span className="btn-xs text-violet-500 flex items-center gap-1">
                                <span className="spinner-sm border-violet-400" />
                              </span>
                            )}

                            {/* Delete */}
                            {isDel ? (
                              <>
                                <button onClick={() => handleDelete(char.id)} className="btn-xs bg-red-600 text-white hover:bg-red-700">Del</button>
                                <button onClick={() => setConfirmDel(null)} className="btn-xs btn-ghost">✕</button>
                              </>
                            ) : (
                              <button
                                onClick={() => { setConfirmDel(char.id); setEditId(null); }}
                                className="btn-ghost btn-xs text-gray-300 hover:text-red-400"
                              >×</button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Edit form — shown below grid when a card is being edited */}
                  {editId && (() => {
                    const char = saved.find(c => c.id === editId);
                    if (!char) return null;
                    return (
                      <div className="mt-3">
                        <CharForm
                          title={`Edit: ${char.name}`}
                          initial={{ name: char.name, description: char.description || "", char_type: char.char_type, keywords: char.keywords || "", tags: char.tags || "", active: char.active ?? 1, profile: char.profile || "{}" }}
                          saving={savingEdit}
                          onSave={(f) => handleEdit(char.id, f)}
                          onCancel={() => setEditId(null)}
                        />
                      </div>
                    );
                  })()}
                </>
              )}

              {/* Progress bar */}
              {generatingIds.size > 0 && poses.total > 0 && (
                <div className="mt-4">
                  <div className="flex justify-between text-xs text-gray-400 mb-1">
                    <span>Generating references…</span>
                    <span>{poses.completed}/{poses.total}</span>
                  </div>
                  <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
                    <div className="h-full bg-violet-500 rounded-full transition-all duration-500" style={{ width: `${poses.total > 0 ? (poses.completed / poses.total) * 100 : 0}%` }} />
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
