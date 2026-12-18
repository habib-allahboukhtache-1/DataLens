"use client";

import * as React from "react";

/**
 * Small, safe Markdown renderer: builds React nodes (never raw HTML), so model
 * output cannot inject markup. Supports headings, paragraphs, lists, tables,
 * blockquotes, fenced code blocks, inline code, bold, italic and http(s) or
 * in-app links. Unknown syntax is rendered as plain text.
 */

export interface CleaningRecommendationPayload {
  issue?: string;
  columns?: string[];
  evidence?: string;
  operations?: { type: string; columns?: string[]; config?: Record<string, unknown> }[];
  expected_impact?: string;
  risks?: string;
}

interface MarkdownProps {
  text: string;
  /** Custom renderer for ```cleaning_recommendation blocks. */
  renderRecommendation?: (payload: CleaningRecommendationPayload, raw: string) => React.ReactNode;
  className?: string;
}

const LINK_PATTERN = /(\[[^\]]+\]\([^)]+\))/;
const SAFE_URL = /^(https?:\/\/|\/)/i;

function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\n]+\*)|(\[[^\]]+\]\([^)]+\))/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let index = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    const key = `${keyPrefix}-${index++}`;
    if (token.startsWith("`")) {
      nodes.push(
        <code key={key} className="rounded-sm bg-muted px-1 py-0.5 font-mono text-[0.85em] text-foreground">
          {token.slice(1, -1)}
        </code>,
      );
    } else if (token.startsWith("**")) {
      nodes.push(
        <strong key={key} className="font-semibold text-foreground">
          {renderInline(token.slice(2, -2), key)}
        </strong>,
      );
    } else if (token.startsWith("*")) {
      nodes.push(
        <em key={key}>{renderInline(token.slice(1, -1), key)}</em>,
      );
    } else {
      const linkMatch = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(token);
      if (linkMatch && SAFE_URL.test(linkMatch[2].trim())) {
        const href = linkMatch[2].trim();
        const isExternal = /^https?:\/\//i.test(href);
        nodes.push(
          <a
            key={key}
            href={href}
            className="font-medium text-primary underline-offset-2 hover:underline"
            {...(isExternal ? { target: "_blank", rel: "noreferrer noopener" } : {})}
          >
            {linkMatch[1]}
          </a>,
        );
      } else {
        nodes.push(token);
      }
    }
    lastIndex = pattern.lastIndex;
  }
  if (lastIndex < text.length) nodes.push(text.slice(lastIndex));
  return nodes;
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

function isTableSeparator(line: string): boolean {
  return /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(line) && line.includes("-");
}

export function Markdown({ text, renderRecommendation, className }: MarkdownProps) {
  const blocks = React.useMemo(() => {
    const nodes: React.ReactNode[] = [];
    const lines = (text ?? "").replace(/\r\n/g, "\n").split("\n");
    let index = 0;
    let key = 0;

    const nextKey = () => `md-${key++}`;

    while (index < lines.length) {
      const line = lines[index];

      // Fenced code block
      const fence = /^```(\S*)\s*$/.exec(line);
      if (fence) {
        const info = fence[1];
        const codeLines: string[] = [];
        index += 1;
        while (index < lines.length && !/^```\s*$/.test(lines[index])) {
          codeLines.push(lines[index]);
          index += 1;
        }
        index += 1; // closing fence (or EOF)
        const raw = codeLines.join("\n");
        if (info.startsWith("cleaning_recommendation") && renderRecommendation) {
          let payload: CleaningRecommendationPayload | null = null;
          try {
            payload = JSON.parse(raw) as CleaningRecommendationPayload;
          } catch {
            payload = null;
          }
          if (payload && typeof payload === "object") {
            nodes.push(
              <React.Fragment key={nextKey()}>
                {renderRecommendation(payload, raw)}
              </React.Fragment>,
            );
            continue;
          }
        }
        nodes.push(
          <pre
            key={nextKey()}
            className="my-2 overflow-x-auto rounded-md border border-border bg-muted/40 p-3 text-xs leading-relaxed"
          >
            <code className="font-mono text-foreground">{raw}</code>
          </pre>,
        );
        continue;
      }

      // Table
      if (
        line.includes("|") &&
        index + 1 < lines.length &&
        isTableSeparator(lines[index + 1])
      ) {
        const header = splitTableRow(line);
        index += 2;
        const rows: string[][] = [];
        while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
          rows.push(splitTableRow(lines[index]));
          index += 1;
        }
        nodes.push(
          <div key={nextKey()} className="my-2 overflow-x-auto rounded-md border border-border">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-muted/50 text-[10px] uppercase tracking-wide text-muted-foreground">
                <tr>
                  {header.map((cell, cellIndex) => (
                    <th key={cellIndex} scope="col" className="px-2.5 py-1.5 font-medium">
                      {renderInline(cell, `th-${cellIndex}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border/70">
                {rows.map((row, rowIndex) => (
                  <tr key={rowIndex}>
                    {header.map((_, cellIndex) => (
                      <td key={cellIndex} className="px-2.5 py-1.5 align-top text-foreground">
                        {renderInline(row[cellIndex] ?? "", `td-${rowIndex}-${cellIndex}`)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>,
        );
        continue;
      }

      // Heading
      const heading = /^(#{1,4})\s+(.*)$/.exec(line);
      if (heading) {
        const level = heading[1].length;
        const content = renderInline(heading[2], `h-${level}-${index}`);
        const classes: Record<number, string> = {
          1: "text-base font-semibold",
          2: "text-sm font-semibold",
          3: "text-sm font-medium",
          4: "text-xs font-semibold uppercase tracking-wide text-muted-foreground",
        };
        nodes.push(
          <p key={nextKey()} className={`mt-3 mb-1 first:mt-0 ${classes[level]}`}>
            {content}
          </p>,
        );
        index += 1;
        continue;
      }

      // Unordered list
      if (/^\s*[-*]\s+/.test(line)) {
        const items: string[] = [];
        while (index < lines.length && /^\s*[-*]\s+/.test(lines[index])) {
          items.push(lines[index].replace(/^\s*[-*]\s+/, ""));
          index += 1;
        }
        nodes.push(
          <ul key={nextKey()} className="my-1.5 list-disc space-y-1 pl-5">
            {items.map((item, itemIndex) => (
              <li key={itemIndex}>{renderInline(item, `ul-${itemIndex}`)}</li>
            ))}
          </ul>,
        );
        continue;
      }

      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        const items: string[] = [];
        while (index < lines.length && /^\s*\d+\.\s+/.test(lines[index])) {
          items.push(lines[index].replace(/^\s*\d+\.\s+/, ""));
          index += 1;
        }
        nodes.push(
          <ol key={nextKey()} className="my-1.5 list-decimal space-y-1 pl-5">
            {items.map((item, itemIndex) => (
              <li key={itemIndex}>{renderInline(item, `ol-${itemIndex}`)}</li>
            ))}
          </ol>,
        );
        continue;
      }

      // Blockquote
      if (/^>\s?/.test(line)) {
        const quoteLines: string[] = [];
        while (index < lines.length && /^>\s?/.test(lines[index])) {
          quoteLines.push(lines[index].replace(/^>\s?/, ""));
          index += 1;
        }
        nodes.push(
          <blockquote
            key={nextKey()}
            className="my-2 border-l-2 border-primary/40 pl-3 text-muted-foreground"
          >
            {renderInline(quoteLines.join(" "), `bq-${index}`)}
          </blockquote>,
        );
        continue;
      }

      // Horizontal rule
      if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) {
        nodes.push(<hr key={nextKey()} className="my-3 border-border" />);
        index += 1;
        continue;
      }

      // Blank line
      if (!line.trim()) {
        index += 1;
        continue;
      }

      // Paragraph: consecutive plain lines
      const paragraphLines: string[] = [line];
      index += 1;
      while (
        index < lines.length &&
        lines[index].trim() &&
        !/^(#{1,4}\s|```|>\s?|\s*[-*]\s|\s*\d+\.\s)/.test(lines[index]) &&
        !(lines[index].includes("|") && index + 1 < lines.length && isTableSeparator(lines[index + 1]))
      ) {
        paragraphLines.push(lines[index]);
        index += 1;
      }
      nodes.push(
        <p key={nextKey()} className="my-1.5 first:mt-0 last:mb-0 leading-relaxed">
          {renderInline(paragraphLines.join(" "), `p-${index}`)}
        </p>,
      );
    }
    return nodes;
  }, [text, renderRecommendation]);

  return <div className={className}>{blocks}</div>;
}

export { LINK_PATTERN };
