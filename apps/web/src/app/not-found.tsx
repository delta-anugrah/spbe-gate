import { useTranslations } from "next-intl";
import Link from "next/link";
import { ButtonIcon } from "@/components/button-icon";
import { buttonVariants } from "@/components/ui/button";

export default function NotFound() {
  const t = useTranslations("notFound");
  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col items-center justify-center gap-4 p-6 text-center">
      <h1 className="text-2xl font-semibold">{t("title")}</h1>
      <p className="text-muted-foreground">{t("description")}</p>
      <Link href="/" className={buttonVariants({ variant: "outline" })}>
        <ButtonIcon name="back" />
        {t("home")}
      </Link>
    </main>
  );
}
