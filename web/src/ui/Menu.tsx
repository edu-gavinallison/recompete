import { type ReactNode, useEffect, useId, useRef, useState } from "react";

/** A button that opens a small panel. Closes on Escape or a click elsewhere. */
export function Menu(props: {
  label: ReactNode;
  className?: string;
  align?: "start" | "end";
  title: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();

  useEffect(() => {
    if (!open) return;
    const click = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", click);
    document.addEventListener("keydown", key, true);
    return () => {
      document.removeEventListener("pointerdown", click);
      document.removeEventListener("keydown", key, true);
    };
  }, [open]);

  return (
    <div className="menu" ref={root}>
      <button
        ref={button}
        type="button"
        className={props.className ?? "control"}
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        {props.label}
      </button>
      {open && (
        <div id={id} className={`panel ${props.align ?? "start"}`} role="group" aria-label={props.title}>
          {props.children}
        </div>
      )}
    </div>
  );
}
