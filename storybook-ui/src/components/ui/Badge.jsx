const COLORS = {
  green:  { background: "#d1fae5", color: "#065f46", border: "1px solid #a7f3d0" },
  yellow: { background: "#fef3c7", color: "#92400e", border: "1px solid #fde68a" },
  red:    { background: "#fee2e2", color: "#b91c1c", border: "1px solid #fca5a5" },
  blue:   { background: "#dbeafe", color: "#1e40af", border: "1px solid #bfdbfe" },
  purple: { background: "#ede9fe", color: "#6d28d9", border: "1px solid #ddd6fe" },
  gray:   { background: "#f3f4f6", color: "#374151", border: "1px solid #e5e7eb" },
};

export default function Badge({ color = "gray", children, style = {} }) {
  const c = COLORS[color] || COLORS.gray;
  return (
    <span style={{
      padding: "2px 8px",
      borderRadius: "999px",
      fontSize: "11px",
      fontWeight: 600,
      display: "inline-flex",
      alignItems: "center",
      gap: "4px",
      ...c,
      ...style,
    }}>
      {children}
    </span>
  );
}
