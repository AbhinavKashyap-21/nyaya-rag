import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";

interface SheetProps {
  open: boolean;
  title: string;
  variant: "drawer" | "palette";
  onClose: () => void;
  children: ReactNode;
}

/** Native modal dialog: a bottom sheet on phones, a side drawer or palette on wide screens. */
export function Sheet({ open, title, variant, onClose, children }: SheetProps) {
  const ref = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog === null) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={`sheet sheet--${variant}`}
      aria-label={title}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {open && (
        <div className="sheet-panel">
          {variant === "drawer" && (
            <div className="sheet-head">
              <h2>{title}</h2>
              <button type="button" className="icon-btn" onClick={onClose} aria-label="Close">
                <X size={18} aria-hidden="true" />
              </button>
            </div>
          )}
          {children}
        </div>
      )}
    </dialog>
  );
}
