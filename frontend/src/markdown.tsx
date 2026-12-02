import { useMemo } from "react";
import { marked } from "marked";
import DOMPurify from "dompurify";
import Prism from "prismjs";
import "prismjs/components/prism-python";
import "prismjs/components/prism-sql";
export function Markdown({ text }: { text: string }) {
  const html = useMemo(() => {
    const template = document.createElement("template");
    template.innerHTML = DOMPurify.sanitize(
      marked.parse(text, { async: false }) as string,
      {
        ALLOWED_TAGS: [
          "p",
          "br",
          "strong",
          "em",
          "del",
          "code",
          "pre",
          "blockquote",
          "ul",
          "ol",
          "li",
          "a",
          "h1",
          "h2",
          "h3",
          "h4",
          "table",
          "thead",
          "tbody",
          "tr",
          "td",
          "th",
          "hr",
        ],
        ALLOWED_ATTR: ["href", "class"],
      },
    );
    template.content.querySelectorAll("a").forEach((a) => {
      if (!/^https?:\/\//i.test(a.href)) a.removeAttribute("href");
      a.rel = "noreferrer noopener";
      a.target = "_blank";
    });
    template.content.querySelectorAll("pre code").forEach((c) => {
      const lang = c.className.replace("language-", "");
      if (Object.hasOwn(Prism.languages, lang))
        c.innerHTML = Prism.highlight(
          c.textContent || "",
          Prism.languages[lang],
          lang,
        );
    });
    return template.innerHTML;
  }, [text]);
  return (
    <div className="markdown" dangerouslySetInnerHTML={{ __html: html }} />
  );
}
