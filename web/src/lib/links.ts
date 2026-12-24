import type { MouseEvent } from "react";
import { navigate } from "./url";

/** Props for a link that changes screen without reloading the page. */
export const link = (to: string) => ({
  href: to,
  onClick: (e: MouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    navigate(to);
  },
});
