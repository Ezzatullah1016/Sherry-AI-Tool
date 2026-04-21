import { useState, useCallback, useEffect, useRef } from "react";

const listeners = new Set();

export function toast(message, type = "info", duration = 4000) {
  const id = Date.now() + Math.random();
  listeners.forEach(fn => fn({ id, message, type, duration }));
}
toast.success = (msg, dur) => toast(msg, "success", dur);
toast.error   = (msg, dur) => toast(msg, "error", dur || 6000);
toast.info    = (msg, dur) => toast(msg, "info", dur);

const TYPE_CLS = {
  success: "bg-emerald-600 text-white",
  error:   "bg-red-600 text-white",
  info:    "bg-gray-800 text-white",
};

const TYPE_ICON = { success: "✓", error: "✕", info: "ℹ" };

function ToastItem({ id, message, type, onRemove }) {
  return (
    <div className={`flex items-start gap-3 px-4 py-3 rounded-xl shadow-lg text-sm font-medium max-w-sm animate-[toast-in_0.25s_ease] ${TYPE_CLS[type] || TYPE_CLS.info}`}>
      <span className="shrink-0 w-5 h-5 rounded-full bg-white/20 flex items-center justify-center text-xs font-bold">{TYPE_ICON[type]}</span>
      <span className="flex-1 leading-snug">{message}</span>
      <button onClick={() => onRemove(id)} className="shrink-0 opacity-70 hover:opacity-100 transition-opacity text-base leading-none">×</button>
      <style>{`@keyframes toast-in { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }`}</style>
    </div>
  );
}

export function ToastContainer() {
  const [toasts, setToasts] = useState([]);
  const timers = useRef({});

  const remove = useCallback((id) => {
    setToasts(p => p.filter(t => t.id !== id));
    clearTimeout(timers.current[id]);
    delete timers.current[id];
  }, []);

  useEffect(() => {
    const handler = (t) => {
      setToasts(p => [...p, t]);
      timers.current[t.id] = setTimeout(() => remove(t.id), t.duration);
    };
    listeners.add(handler);
    return () => listeners.delete(handler);
  }, [remove]);

  return (
    <div className="fixed bottom-6 right-6 flex flex-col gap-2 z-50">
      {toasts.map(t => <ToastItem key={t.id} {...t} onRemove={remove} />)}
    </div>
  );
}
