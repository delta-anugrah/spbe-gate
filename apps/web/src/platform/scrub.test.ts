// managed by project-template: change it upstream
import { describe, expect, it } from "vitest";
import { EMAIL_PATTERN, oneLine, scrubLine, scrubText } from "./scrub";

describe("scrubText", () => {
  it("scrubs emails and long digit runs", () => {
    const text = "ana.b+tag@mail.example.test paid 4111111111111111, call 081234567890 at :12:345";
    expect(scrubText(text)).toBe("[email] paid [number], call [number] at :12:345");
  });

  it("keeps short numbers such as line and column positions", () => {
    expect(scrubText("at fn (app.js:1:2345678)")).toBe("at fn (app.js:1:2345678)");
  });

  it("cuts text to the limit", () => {
    expect(scrubText("abcdef", 3)).toBe("abc");
  });

  it("leaves stack frames alone: fn@url, fn@path:line:col and pkg@1.2.3 paths", () => {
    const frames = [
      "run@http://web.test/_next/static/chunks/abc.js:1:100",
      "run@apps/web/src/app/page.tsx:42:7",
      "at run (node_modules/.pnpm/next@16.4.3_react@19.3.1/node_modules/next/dist/x.js:1:2)",
      "at render (node_modules/react-dom@19.3.1/index.js:3:4)",
    ].join("\n");
    expect(scrubText(frames)).toBe(frames);
  });

  it("keeps script names with a line, version suffixes and all-digit last labels", () => {
    const text =
      "fn@bar.js:1:2 and pkg@1.2.3-beta and pkg@1.2.34 and node_modules/x@1.2.3_y@2.0.0/z.js";
    expect(scrubText(text)).toBe(text);
  });

  it("scrubs Unicode and internationalized domains", () => {
    expect(scrubText("me@пример.рф, ana@例え.テスト, o@münchen.de")).toBe(
      "[email], [email], [email]",
    );
  });

  it("scrubs a top-level domain with combining marks whole", () => {
    expect(scrubText("me@x.भारत")).toBe("[email]");
    expect(scrubText("me@x.இந்தியா now")).toBe("[email] now");
  });

  it("scrubs a punycode domain whole", () => {
    expect(scrubText("me@x.xn--p1ai")).toBe("[email]");
    expect(scrubText("me@xn--e1afmkfd.xn--p1ai now")).toBe("[email] now");
  });

  it("scrubs local parts with special characters whole", () => {
    expect(scrubText("o'brien@x.com")).toBe("[email]");
    expect(scrubText("a!b@x.com a#b$c%d&e*f=g?h^i{j}k|l~m@x.com")).toBe("[email] [email]");
    expect(scrubText("ana.o'brien+tag@mail.example.co.id")).toBe("[email]");
  });

  it("scrubs two emails separated by a comma or semicolon", () => {
    expect(scrubText("a@x.test,b@y.test;c@z.test")).toBe("[email],[email];[email]");
  });

  it("still scrubs real emails, also inside a sentence", () => {
    expect(scrubText("write to me@x.test, or Ana.B+tag@mail.example.co.id.")).toBe(
      "write to [email], or [email].",
    );
  });

  it("scrubs an email or a digit run that crosses the cut", () => {
    const email = scrubText(`${"x".repeat(10)} ana@mail.example.test`, 15);
    expect(email).not.toContain("ana");
    const digits = scrubText(`${"x".repeat(10)} 1234567890123456`, 15);
    expect(digits).not.toMatch(/\d{3}/);
  });

  it("has no unbounded repeat after a group or a class in the email pattern", () => {
    expect(EMAIL_PATTERN.source).not.toMatch(/[\])][*+]/);
  });

  it("handles pathological input of the largest size", () => {
    const size = 16_384;
    for (const unit of [
      "a",
      "a.",
      "a@",
      "a@a.",
      "1",
      "@",
      ".a@",
      "я@я.",
      "a@a.a-",
      "!@!.",
      "a@" + "b.".repeat(9),
    ]) {
      const text = unit.repeat(Math.ceil(size / unit.length)).slice(0, size);
      expect(scrubText(text).length).toBeLessThanOrEqual(size);
    }
  });
});

describe("scrubLine", () => {
  it("bounds, escapes and scrubs one field", () => {
    expect(scrubLine("me@x.test\nline two", 12)).toBe("[email]\\nlin");
  });
});

describe("oneLine", () => {
  it("escapes newlines and drops other control characters", () => {
    expect(oneLine("a\nb\r\nc\rd\u0000e\u001bf")).toBe("a\\nb\\nc\\ndef");
  });
});
