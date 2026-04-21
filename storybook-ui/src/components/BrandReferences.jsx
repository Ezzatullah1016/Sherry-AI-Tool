import { useState, useEffect, useRef } from "react";
import { listBrandRefs, generateBrandRef, getBrandRefStatus, generateIdentityPack, getIdentityPackStatus, API_BASE } from "../api/backend";

const TYPE_LABEL = { character: "Character", creature: "Creature", object: "Object", prop: "Prop", location: "Location" };
const TYPE_COLOR = { character: "#764F84", creature: "#4a7c4e", object: "#b07030", prop: "#b07030", location: "#2a6099" };

export default function BrandReferences() {
  const [refs, setRefs]         = useState([]);
  const [generating, setGenerating] = useState(new Set());
  const [generatingPack, setGeneratingPack] = useState(new Set());
  const [packStatus, setPackStatus] = useState({}); // name → {canonical,face_hair,clothing}
  const [expanded, setExpanded] = useState(true);
  const pollTimers = useRef({});

  const load = () =>
    listBrandRefs().then(r => setRefs(r.data)).catch(() => {});

  const loadPackStatus = (name) =>
    getIdentityPackStatus(name)
      .then(r => setPackStatus(prev => ({ ...prev, [name]: r.data.status })))
      .catch(() => {});

  useEffect(() => {
    load();
    return () => Object.values(pollTimers.current).forEach(clearInterval);
  }, []);

  const handleGeneratePack = async (name) => {
    setGeneratingPack(prev => new Set([...prev, name]));
    try {
      await generateIdentityPack(name);
      // Poll until all 3 images appear
      const timer = setInterval(async () => {
        const r = await getIdentityPackStatus(name);
        const s = r.data.status;
        const allDone = s && Object.values(s).every(v => v.exists);
        setPackStatus(prev => ({ ...prev, [name]: s }));
        if (allDone) {
          clearInterval(timer);
          setGeneratingPack(prev => { const ns = new Set(prev); ns.delete(name); return ns; });
        }
      }, 4000);
    } catch {
      setGeneratingPack(prev => { const ns = new Set(prev); ns.delete(name); return ns; });
      alert(`Failed to start identity pack generation for ${name}`);
    }
  };

  const startPolling = (name) => {
    if (pollTimers.current[name]) return;
    pollTimers.current[name] = setInterval(async () => {
      try {
        const r = await getBrandRefStatus(name);
        const { has_ref, generating: isGen } = r.data;
        if (has_ref || !isGen) {
          clearInterval(pollTimers.current[name]);
          delete pollTimers.current[name];
          setGenerating(prev => { const s = new Set(prev); s.delete(name); return s; });
          load();
        }
      } catch {}
    }, 3000);
  };

  const handleGenerate = async (name) => {
    try {
      await generateBrandRef(name);
      setGenerating(prev => new Set([...prev, name]));
      startPolling(name);
    } catch (e) {
      alert(`Failed to start generation for ${name}`);
    }
  };

  const characterRefs = refs.filter(r => ["character", "creature"].includes(r.char_type));
  const objectRefs    = refs.filter(r => !["character", "creature"].includes(r.char_type));

  const RefCard = ({ item }) => {
    const isGen = generating.has(item.name);
    const isPackGen = generatingPack.has(item.name);
    const label = item.name.replace(/_/g, " ");
    const typeColor = TYPE_COLOR[item.char_type] || "#666";
    const isCharacter = ["character", "creature"].includes(item.char_type);
    const pack = packStatus[item.name];
    const packComplete = pack && Object.values(pack).every(v => v?.exists);
    const packPartial = pack && Object.values(pack).some(v => v?.exists);

    // Load pack status on first render for characters
    useEffect(() => {
      if (isCharacter && !pack) loadPackStatus(item.name);
    }, [item.name, isCharacter]); // eslint-disable-line

    return (
      <div style={{
        border: "1px solid #e2e8f0",
        borderRadius: 10,
        overflow: "hidden",
        background: "#fff",
        display: "flex",
        flexDirection: "column",
        minWidth: 130,
        maxWidth: 160,
        flex: "0 0 auto",
      }}>
        {/* Thumbnail */}
        <div style={{ width: "100%", aspectRatio: "1/1", background: "#f7f5fb", position: "relative", overflow: "hidden" }}>
          {item.has_ref ? (
            <img
              src={`${API_BASE}${item.ref_url}?t=${Date.now()}`}
              alt={label}
              style={{ width: "100%", height: "100%", objectFit: "cover" }}
            />
          ) : (
            <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", color: "#bbb", fontSize: 28 }}>
              {["character","creature"].includes(item.char_type) ? "🧸" : "📦"}
            </div>
          )}
          {isGen && (
            <div style={{ position: "absolute", inset: 0, background: "rgba(118,79,132,0.7)", display: "flex", alignItems: "center", justifyContent: "center" }}>
              <span style={{ color: "#fff", fontSize: 12, fontWeight: 600 }}>Generating…</span>
            </div>
          )}
        </div>

        {/* Info */}
        <div style={{ padding: "8px 10px 10px" }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "#2d1f3d", marginBottom: 2, lineHeight: 1.2 }}>{label}</div>
          <div style={{ fontSize: 10, color: typeColor, fontWeight: 600, marginBottom: 6 }}>
            {TYPE_LABEL[item.char_type] || item.char_type}
          </div>
          <button
            onClick={() => handleGenerate(item.name)}
            disabled={isGen}
            style={{
              width: "100%",
              padding: "5px 0",
              borderRadius: 6,
              border: "none",
              background: item.has_ref ? "#f0e8f8" : "#764F84",
              color: item.has_ref ? "#764F84" : "#fff",
              fontSize: 11,
              fontWeight: 600,
              cursor: isGen ? "not-allowed" : "pointer",
              opacity: isGen ? 0.6 : 1,
              marginBottom: isCharacter ? 6 : 0,
            }}
          >
            {isGen ? "Generating…" : item.has_ref ? "Re-generate" : "Generate"}
          </button>

          {/* Identity Pack — characters only */}
          {isCharacter && (
            <div>
              <div style={{ fontSize: 10, fontWeight: 700, color: "#888", textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 4 }}>
                Identity Pack
              </div>
              {/* Mini thumbnails for the 3 pack images */}
              {pack && (
                <div style={{ display: "flex", gap: 3, marginBottom: 5 }}>
                  {["canonical","face_hair","clothing"].map(key => (
                    <div key={key} style={{ flex: 1, aspectRatio: "1/1", borderRadius: 4, overflow: "hidden", background: "#f5f0fa", border: "1px solid #e2d9f3" }}>
                      {pack[key]?.exists ? (
                        <img
                          src={`${API_BASE}${pack[key].url}?t=${Date.now()}`}
                          alt={key}
                          style={{ width: "100%", height: "100%", objectFit: "cover" }}
                          title={key.replace("_", " ")}
                        />
                      ) : (
                        <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, color: "#ccc" }}>
                          {key === "canonical" ? "🧍" : key === "face_hair" ? "💇" : "👕"}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
              <button
                onClick={() => handleGeneratePack(item.name)}
                disabled={isPackGen}
                style={{
                  width: "100%",
                  padding: "4px 0",
                  borderRadius: 6,
                  border: "1px solid #764F84",
                  background: packComplete ? "#e8f5e9" : "transparent",
                  color: packComplete ? "#2e7d32" : "#764F84",
                  fontSize: 10,
                  fontWeight: 600,
                  cursor: isPackGen ? "not-allowed" : "pointer",
                  opacity: isPackGen ? 0.6 : 1,
                }}
              >
                {isPackGen ? "Generating…" : packComplete ? "✓ Pack Ready" : packPartial ? "Regenerate Pack" : "Generate Pack"}
              </button>
            </div>
          )}
        </div>
      </div>
    );
  };

  const allDone   = refs.length > 0 && refs.every(r => r.has_ref);
  const doneCount = refs.filter(r => r.has_ref).length;

  return (
    <div style={{ background: "#fff", borderRadius: 12, border: "1px solid #e2e8f0", marginBottom: 18, overflow: "hidden" }}>
      {/* Header */}
      <button
        onClick={() => setExpanded(e => !e)}
        style={{
          width: "100%", display: "flex", alignItems: "center", justifyContent: "space-between",
          padding: "14px 18px", background: "none", border: "none", cursor: "pointer",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ fontSize: 16, fontWeight: 700, color: "#2d1f3d" }}>Brand Character References</span>
          <span style={{
            fontSize: 11, fontWeight: 600, padding: "2px 8px", borderRadius: 20,
            background: allDone ? "#e8f5e9" : "#fef3cd",
            color: allDone ? "#2e7d32" : "#856404",
          }}>
            {doneCount}/{refs.length} ready
          </span>
        </div>
        <span style={{ color: "#764F84", fontSize: 18 }}>{expanded ? "▲" : "▼"}</span>
      </button>

      {expanded && (
        <div style={{ padding: "0 18px 18px" }}>
          <p style={{ fontSize: 12, color: "#666", marginBottom: 14, marginTop: 0 }}>
            Reference sheets for all brand characters. Generated sheets are injected into every page illustration for consistency.
          </p>

          {characterRefs.length > 0 && (
            <>
              <div style={{ fontSize: 11, fontWeight: 700, color: "#764F84", marginBottom: 8, textTransform: "uppercase", letterSpacing: 1 }}>
                Characters & Creatures
              </div>
              <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 16 }}>
                {characterRefs.map(item => <RefCard key={item.name} item={item} />)}
              </div>
            </>
          )}

          {objectRefs.length > 0 && (
            <>
              <div style={{ fontSize: 11, fontWeight: 700, color: "#b07030", marginBottom: 8, textTransform: "uppercase", letterSpacing: 1 }}>
                Objects, Props & Locations
              </div>
              <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                {objectRefs.map(item => <RefCard key={item.name} item={item} />)}
              </div>
            </>
          )}

          {refs.length === 0 && (
            <div style={{ color: "#aaa", fontSize: 13, textAlign: "center", padding: 20 }}>
              Loading characters…
            </div>
          )}
        </div>
      )}
    </div>
  );
}
