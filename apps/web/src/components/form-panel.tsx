import type { ReactNode } from "react";

interface FormPanelProps {
  title: string;
  hint: string;
  saving: boolean;
  onSubmit: () => void;
  children: ReactNode;
}

/** A panel holding one form: its title and hint, the fields locked while it saves. */
export function FormPanel({ title, hint, saving, onSubmit, children }: FormPanelProps) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{title}</h2>
      </div>
      <p className="hint">{hint}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <fieldset disabled={saving}>{children}</fieldset>
      </form>
    </section>
  );
}
