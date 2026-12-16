import Link from "next/link";

/** An empty dropdown's way out: what is missing and a link to the page that makes it (T-67). */
export function EmptyHint({ text, href, link }: { text: string; href: string; link: string }) {
  return (
    <span className="empty-hint">
      {text}
      <Link href={href}>{link}</Link>
    </span>
  );
}
