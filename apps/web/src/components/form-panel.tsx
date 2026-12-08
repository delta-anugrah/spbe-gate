import type { ReactNode } from "react";

interface FormPanelProps {
  title: string;
  hint: string;
  saving: boolean;
  onSubmit: (form: HTMLFormElement) => void;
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
      {/* post: a form sent before the page's script runs keeps a PIN out of the URL */}
      <form
        method="post"
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit(e.currentTarget);
        }}
      >
        <fieldset disabled={saving}>{children}</fieldset>
      </form>
    </section>
  );
}
