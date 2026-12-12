import { useState } from "react";
import { RefreshCw, Search } from "lucide-react";

export interface CommandItem {
  id: string;
  label: string;
  hint: string;
  action: () => void;
}

interface Props {
  open: boolean;
  onClose: () => void;
  commands: CommandItem[];
}

export function CommandPalette({ open, onClose, commands }: Props) {
  const [query, setQuery] = useState("");

  if (!open) return null;

  const filtered = commands.filter(
    (c) =>
      c.label.toLowerCase().includes(query.toLowerCase()) ||
      c.hint.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label="Command Palette">
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", padding: "0.85rem 1rem", borderBottom: "1px solid var(--border)" }}>
          <Search size={16} style={{ color: "var(--text-muted)" }} />
          <input
            autoFocus
            style={{
              flex: 1,
              background: "transparent",
              border: "none",
              color: "var(--text)",
              fontSize: "0.95rem",
              outline: "none",
            }}
            placeholder="Jump to view or run an action..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              if (e.key === "Enter" && filtered[0]) {
                filtered[0].action();
                onClose();
              }
            }}
          />
          <span className="kbd">ESC</span>
        </div>
        <div style={{ padding: "0.5rem", maxHeight: "340px", overflowY: "auto" }}>
          {filtered.length === 0 ? (
            <div style={{ padding: "1.25rem", textAlign: "center", color: "var(--text-muted)", fontSize: "0.88rem" }}>
              No matching commands
            </div>
          ) : (
            filtered.map((cmd) => (
              <button
                key={cmd.id}
                className="nav-btn"
                onClick={() => {
                  cmd.action();
                  onClose();
                }}
              >
                <span className="nav-btn-inner">
                  {cmd.id === "sync" && <RefreshCw size={14} />}
                  {cmd.label}
                </span>
                <span className="mono" style={{ color: "var(--text-muted)" }}>{cmd.hint}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
