const VARIANTS = {
  primary: {
    background: "linear-gradient(135deg, #6d28d9, #7c3aed)",
    color: "#fff",
    border: "none",
    boxShadow: "0 2px 6px rgba(109,40,217,0.3)",
  },
  secondary: {
    background: "#f1f5f9",
    color: "#374151",
    border: "1px solid #e2e8f0",
    boxShadow: "none",
  },
  danger: {
    background: "#fee2e2",
    color: "#b91c1c",
    border: "1px solid #fca5a5",
    boxShadow: "none",
  },
  ghost: {
    background: "transparent",
    color: "#6b7280",
    border: "none",
    boxShadow: "none",
  },
  success: {
    background: "#059669",
    color: "#fff",
    border: "none",
    boxShadow: "0 2px 6px rgba(5,150,105,0.3)",
  },
};

export default function Button({
  variant = "secondary",
  loading = false,
  disabled = false,
  onClick,
  children,
  style = {},
  size = "md",
}) {
  const v = VARIANTS[variant] || VARIANTS.secondary;
  const padding = size === "sm" ? "5px 10px" : "8px 16px";
  const fontSize = size === "sm" ? "12px" : "13px";

  return (
    <button
      onClick={onClick}
      disabled={disabled || loading}
      style={{
        padding,
        fontSize,
        fontWeight: 600,
        borderRadius: "8px",
        cursor: disabled || loading ? "not-allowed" : "pointer",
        opacity: disabled || loading ? 0.6 : 1,
        display: "inline-flex",
        alignItems: "center",
        gap: "6px",
        whiteSpace: "nowrap",
        transition: "opacity 0.15s, transform 0.1s",
        ...v,
        ...style,
      }}
    >
      {loading && (
        <span style={{
          width: "12px", height: "12px",
          border: "2px solid currentColor",
          borderTopColor: "transparent",
          borderRadius: "50%",
          display: "inline-block",
          animation: "btn-spin 0.7s linear infinite",
        }} />
      )}
      {children}
      <style>{`@keyframes btn-spin { to { transform: rotate(360deg); } }`}</style>
    </button>
  );
}
