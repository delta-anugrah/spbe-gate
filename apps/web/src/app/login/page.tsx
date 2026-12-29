"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { ConnectionNotice } from "@/components/connection-notice";
import { FormPanel } from "@/components/form-panel";
import { Notice, type NoticeText } from "@/components/notice";
import { PinInput } from "@/components/pin-input";
import { edge } from "@/lib/api";
import { offered } from "@/lib/learn/progress";
import { useReasonText } from "@/lib/reasons";
import { useSubmit } from "@/lib/use-submit";
import { forgetFlow } from "@/app/daftar-baru/_parts/saved-flow";

const PIN_RULE = "[0-9]{4,8}"; // the edge's rule too (server/sign-in.ts)
const HOME = "/mulai"; // the proxy sends it on to the gate the staff may open (server/access.ts startPage)

/** Where to go once signed in: the page asked for, when it is one of this site's. */
function nextPage(): string {
  const next = new URLSearchParams(window.location.search).get("next") ?? "";
  return /^\/(?![/\\])/.test(next) ? next : HOME;
}

/** A gate keeper's first sign-in on this tablet opens Belajar once, in place of the start page; a page asked for still wins. */
function firstPage(staff: { id: string; role: string }): string {
  const next = nextPage();
  if (next !== HOME || staff.role !== "GATE_KEEPER" || offered(localStorage, staff.id)) return next;
  return "/belajar";
}

/** A field as the form holds it, not the state: Chrome's autofill shows a value before the page sees it. */
function field(form: HTMLFormElement, name: string): string {
  const value = new FormData(form).get(name);
  return typeof value === "string" ? value : "";
}

/** The code, the PIN and Masuk; read from the form at submit. */
function LoginFields({ busy }: { busy: boolean }) {
  const t = useTranslations("login");
  return (
    <>
      <input
        type="text"
        name="code"
        autoComplete="off"
        placeholder={t("codePlaceholder")}
        aria-label={t("code")}
        required
      />
      <PinInput
        name="pin"
        autoComplete="off"
        placeholder={t("pin")}
        aria-label={t("pin")}
        pattern={PIN_RULE}
        title={t("hint")}
        required
      />
      <button type="submit" className="primary">
        <ButtonIcon name="login" />
        {busy ? t("signingIn") : t("signIn")}
      </button>
    </>
  );
}

/** Masuk: the staff's code and PIN; a session lasts one shift (8 hours). */
export default function LoginPage() {
  const t = useTranslations("login");
  const shell = useTranslations("shell");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const { saving, submit } = useSubmit((e) => setNotice(errorNotice(e)));
  const [leaving, setLeaving] = useState(false); // signed in: the button stays off while the next page loads
  const signIn = (form: HTMLFormElement) =>
    submit(async () => {
      const staff = await edge.login(field(form, "code"), field(form, "pin"));
      setLeaving(true);
      forgetFlow(sessionStorage); // another staff may take over this tablet
      window.location.assign(firstPage(staff));
    });
  const busy = saving || leaving;
  return (
    <main className="view login">
      <h1 className="login-brand">
        <span>{shell("maker")}</span> {shell("app")}
      </h1>
      <Notice text={notice} />
      <FormPanel
        title={t("title")}
        hint={t("hint")}
        saving={busy}
        onSubmit={(form) => void signIn(form)}
      >
        <LoginFields busy={busy} />
      </FormPanel>
      <ConnectionNotice />
    </main>
  );
}
