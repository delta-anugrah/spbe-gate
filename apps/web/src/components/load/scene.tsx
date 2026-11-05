import { useId } from "react";

/** An id prefix for one picture's gradients, safe inside url(#…). */
export function usePictureId(): string {
  return `p${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
}
