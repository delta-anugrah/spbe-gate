"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormPanel } from "@/components/form-panel";
import { TextInput } from "@/components/inputs";
import { Notice } from "@/components/notice";
import { edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { useSubmit } from "@/lib/use-submit";

const PIN_MIN = 4; // the edge's rule too (server/sign-in.ts)
const HOME = "/gate"; // a role without Gate is sent on to its first page by the proxy

/** Where to go once signed in: the page asked for, when it is one of this site's. */
function nextPage(): string {
  const next = new URLSearchParams(window.location.search).get("next") ?? "";
  return /^\/(?![/\\])/.test(next) ? next : HOME;
}

/** Masuk: the staff's code and PIN; a session lasts one shift (8 hours). */
export default function LoginPage() {
  const t = useTranslations("login");
  const shell = useTranslations("shell");
  const { errorText } = useReasonText();
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const { saving, submit } = useSubmit((e) => setNotice(errorText(e)));
  const signIn = () =>
    submit(async () => {
      await edge.login(code, pin);
      window.location.assign(nextPage());
    });
  return (
    <main className="view login">
      <h1 className="login-brand">
        <span>{shell("maker")}</span> {shell("app")}
      </h1>
      <Notice text={notice} />
      <FormPanel title={t("title")} hint={t("hint")} saving={saving} onSubmit={() => void signIn()}>
        <TextInput
          name="code"
          placeholder={t("codePlaceholder")}
          aria-label={t("code")}
          value={code}
          onValue={setCode}
          required
        />
        <input
          type="password"
          name="pin"
          inputMode="numeric"
          autoComplete="off"
          placeholder={t("pin")}
          aria-label={t("pin")}
          value={pin}
          onChange={(e) => setPin(e.target.value)}
          required
        />
        <button type="submit" className="primary" disabled={!code.trim() || pin.length < PIN_MIN}>
          {saving ? t("signingIn") : t("signIn")}
        </button>
      </FormPanel>
    </main>
  );
}
