import axios from "axios";

export const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

/**
 * Upload predefined DOCX file
 */
export const uploadDocx = (file) => {
  const formData = new FormData();
  formData.append("file", file);

  return axios.post(`${API_BASE}/v1/upload-docx`, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
};

/**
 * Start image generation. overwrite=true forces all pages to regenerate.
 * model: "gemini" (default) or "gpt"
 */
export const generateImages = (bookId, overwrite = false, model = "gemini") => {
  return axios.post(
    `${API_BASE}/v1/books/${bookId}/generate-images-gemini?overwrite=${overwrite}&model=${model}`
  );
};

/**
 * Fetch book status (extracted pages + generated scenes)
 */
export const getBookStatus = (bookId) => {
  return axios.get(`${API_BASE}/v1/books/${bookId}`);
};

/**
 * Generate/Regenerate scene for a specific page
 */
export const generatePageScene = (bookId, pageNumber) => {
  return axios.post(`${API_BASE}/v1/books/${bookId}/pages/${pageNumber}/generate`);
};

/* Update a single page's scene fields */
export const updatePageScene = (bookId, pageNumber, fields) => {
  return axios.patch(
    `${API_BASE}/v1/books/${bookId}/pages/${pageNumber}/scene`,
    fields,
    { headers: { "Content-Type": "application/json" } }
  );
};

/*  Update scenes.json */
export const updateScenesJson = (bookId, payload) => {
  return axios.post(
    `${API_BASE}/v1/books/${bookId}/scenes`,
    payload,
    { headers: { "Content-Type": "application/json" } }
  );
};

/**
 * Poll image generation progress (for progress bar)
 * Backend must return: total_images, completed_images
 */
export const getImageGenerationStatus = (bookId) => {
  return axios.get(
    `${API_BASE}/v1/books/${bookId}/images/status`
  );
};
/**
 * Fetch system usage stats (API credits/requests)
 */
export const getSystemUsage = () => {
  return axios.get(`${API_BASE}/v1/system/usage`);
};

/** List all books from DB history */
export const listBooks = () => {
  return axios.get(`${API_BASE}/v1/books`);
};

/** Get which pages need regeneration for a book */
export const getRegenStatus = (bookId) => {
  return axios.get(`${API_BASE}/v1/books/${bookId}/regen-status`);
};

/** Delete a book — removes files and DB record */
export const deleteBook = (bookId) => {
  return axios.delete(`${API_BASE}/v1/books/${bookId}`);
};

/** Download all generated pages as a digital PDF */
export const exportPdf = (bookId) => {
  return axios.get(`${API_BASE}/v1/books/${bookId}/export-pdf`, { responseType: "blob" });
};

/** Download print-ready PDF with 3mm bleed + 5mm safe zone (4166×2118 px @ 300 DPI) */
export const exportPdfPrint = (bookId) => {
  return axios.get(`${API_BASE}/v1/books/${bookId}/export-pdf-print`, { responseType: "blob" });
};

// ── Per-book Reference Images ─────────────────────────────────────────────────

/** Upload one or more reference images for a book */
export const uploadBookReferences = (bookId, files) => {
  const fd = new FormData();
  for (const f of files) fd.append("files", f);
  return axios.post(`${API_BASE}/v1/books/${bookId}/references`, fd, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

/** List uploaded reference images for a book */
export const getBookReferences = (bookId) =>
  axios.get(`${API_BASE}/v1/books/${bookId}/references`);

/** Delete a single reference image */
export const deleteBookReference = (bookId, filename) =>
  axios.delete(`${API_BASE}/v1/books/${bookId}/references/${encodeURIComponent(filename)}`);

// ── Brand Character References ────────────────────────────────────────────────

/** List all brand characters with reference image status */
export const listBrandRefs = () =>
  axios.get(`${API_BASE}/v1/brand/references`);

/** Trigger reference sheet generation for one brand character */
export const generateBrandRef = (name) =>
  axios.post(`${API_BASE}/v1/brand/references/${encodeURIComponent(name)}/generate`);

/** Poll status of a brand character reference */
export const getBrandRefStatus = (name) =>
  axios.get(`${API_BASE}/v1/brand/references/${encodeURIComponent(name)}/status`);

// ── Character World ───────────────────────────────────────────────────────────

/** Analyze book text and return proposed character list */
export const analyzeBookCharacters = (bookId) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/analyze-characters`);

/** Save approved character list (replaces existing) */
export const saveCharacterList = (bookId, characters) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/characters`, characters, {
    headers: { "Content-Type": "application/json" },
  });

/** Get all characters for a book */
export const getBookCharacters = (bookId) =>
  axios.get(`${API_BASE}/v1/books/${bookId}/characters`);

/** Trigger kawaii/chibi pose generation for one character */
export const generateCharacterPoses = (bookId, charId) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/characters/${charId}/generate-poses`);

/** Get pose generation progress for all book characters */
export const getCharacterPosesStatus = (bookId) =>
  axios.get(`${API_BASE}/v1/books/${bookId}/characters/poses-status`);

/** Delete a character and its pose images */
export const deleteCharacter = (bookId, charId) =>
  axios.delete(`${API_BASE}/v1/books/${bookId}/characters/${charId}`);

/** Add a single new character without replacing the full list */
export const addCharacterSingle = (bookId, character) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/characters/single`, character, {
    headers: { "Content-Type": "application/json" },
  });

/** Update individual fields on a character (name, description, keywords, char_type, tags, active) */
export const updateCharacter = (bookId, charId, fields) =>
  axios.patch(`${API_BASE}/v1/books/${bookId}/characters/${charId}`, fields, {
    headers: { "Content-Type": "application/json" },
  });

// ── Consistency / Identity Locking ───────────────────────────────────────────

/** Validate a single generated page image against character spec (~3s) */
export const validatePageImage = (bookId, pageNumber) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/images/${pageNumber}/validate`);

/** Get full per-page consistency report for a book */
export const getConsistencyReport = (bookId) =>
  axios.get(`${API_BASE}/v1/books/${bookId}/consistency-report`);

/** Manually set a generated page image as the canonical frame for a character */
export const setCanonicalImage = (bookId, charId, pageNumber) =>
  axios.post(
    `${API_BASE}/v1/books/${bookId}/characters/${charId}/set-canonical`,
    { page_number: pageNumber },
    { headers: { "Content-Type": "application/json" } }
  );

/** Background: validate all generated pages that have no score yet */
export const validateAllPages = (bookId) =>
  axios.post(`${API_BASE}/v1/books/${bookId}/validate-all`);

/** Background: regenerate all pages with score below threshold */
export const fixFailingPages = (bookId, threshold = 75, model = "gemini") =>
  axios.post(`${API_BASE}/v1/books/${bookId}/fix-failing?threshold=${threshold}&model=${model}`);

/** Generate 3-image identity pack for a brand character */
export const generateIdentityPack = (name) =>
  axios.post(`${API_BASE}/v1/brand/references/${encodeURIComponent(name)}/generate-identity-pack`);

/** Check identity pack status for a brand character */
export const getIdentityPackStatus = (name) =>
  axios.get(`${API_BASE}/v1/brand/references/${encodeURIComponent(name)}/identity-pack-status`);
