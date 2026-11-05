import { notFound } from "next/navigation";
import { TEST_CANARY } from "@/platform/test-switches";
import { testRoutesEnabled } from "@/platform/test-only";
import { ThrowInBrowser } from "./throw-in-browser";

// The props are typed here, not with Next's generated PageProps, so lint passes before the first build.
type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** Test-only: throws the canary on the server, or in the browser with `?in=browser`; 404 unless APP_ENV=test. */
export default async function ThrowPage({ searchParams }: { searchParams: SearchParams }) {
  if (!testRoutesEnabled()) notFound();
  const { in: where } = await searchParams;
  if (where === "browser") return <ThrowInBrowser />;
  throw new Error(TEST_CANARY);
}
