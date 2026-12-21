import React, { useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import rehypeHighlight from 'rehype-highlight';
import 'katex/dist/katex.min.css';
import { Check, Copy } from 'lucide-react';
import { cn } from '../../lib/utils';

const INLINE_SOURCE_TAG_RE =
  /\s*(?:\(\s*Sources?\s+\d+(?:\s*[,;&-]\s*(?:Sources?\s+)?\d+)*\s*\)|\[\s*Sources?\s+\d+(?:\s*[,;&-]\s*(?:Sources?\s+)?\d+)*\s*\])/gi;

/**
 * Cleans legacy/unwanted AI Tutor output artifacts without altering fenced or inline code:
 * - Strips inline `(Source 1)`, `(Source 2, Source 3)`, `[Source 1]` markers
 * - Fixes bold-wrapped or space-missing Markdown headings (e.g. `**## Title**`, `##Title`)
 */
export function normalizeTutorMarkdown(raw: string): string {
  if (!raw) return '';
  const blocks = raw.split(/(```[\s\S]*?```)/g);
  return blocks
    .map((block, idx) => {
      if (idx % 2 === 1) return block;
      const parts = block.split(/(`[^`\n]+`)/g);
      return parts
        .map((part, pIdx) => {
          if (pIdx % 2 === 1) return part;
          return part
            .replace(INLINE_SOURCE_TAG_RE, '')
            .replace(/^(\s*)\*\*\s*(#{1,6})\s*([^\n*]+?)\s*\*\*\s*$/gm, '$1$2 $3')
            .replace(/^(\s*)(#{2,6})([^\s#\n])/gm, '$1$2 $3')
            .replace(/[ \t]+([.,;:!?])/g, '$1');
        })
        .join('');
    })
    .join('');
}

const CodeBlock: React.FC<{
  className?: string;
  children?: React.ReactNode;
}> = ({ className, children }) => {
  const [copied, setCopied] = useState(false);
  const match = /language-([\w+-]+)/.exec(className || '');
  const lang = match?.[1] || 'code';

  const extractText = (node: React.ReactNode): string => {
    if (typeof node === 'string' || typeof node === 'number') return String(node);
    if (Array.isArray(node)) return node.map(extractText).join('');
    if (React.isValidElement(node) && node.props?.children) {
      return extractText(node.props.children);
    }
    return '';
  };

  const handleCopy = async () => {
    const raw = extractText(children).replace(/\n$/, '');
    try {
      await navigator.clipboard.writeText(raw);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API unavailable in restricted contexts
    }
  };

  return (
    <div className="my-3 rounded-xl border border-border bg-canvas/90 overflow-hidden shadow-sm">
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-border/80 bg-surface-muted/50 text-[11px] font-mono text-ink-muted">
        <span className="uppercase tracking-wider">{lang}</span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label={`Copy ${lang} code`}
          className="flex items-center gap-1 px-2 py-0.5 rounded-md hover:bg-surface hover:text-ink transition-colors"
        >
          {copied ? (
            <>
              <Check size={12} className="text-good" />
              <span className="text-good">Copied</span>
            </>
          ) : (
            <>
              <Copy size={12} />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <div className="overflow-x-auto p-3.5 text-[12.5px] leading-relaxed font-mono">
        <pre className="m-0 bg-transparent p-0 whitespace-pre">
          <code className={cn('block min-w-max whitespace-pre', className)}>{children}</code>
        </pre>
      </div>
    </div>
  );
};

/**
 * Safe GFM Markdown renderer with syntax highlighting, responsive tables, and copyable code blocks.
 * Raw HTML is intentionally disabled (no rehype-raw) to prevent XSS from untrusted model output.
 */
export const MarkdownContent: React.FC<{
  content: string;
  className?: string;
}> = ({ content, className }) => {
  const normalized = useMemo(() => normalizeTutorMarkdown(content), [content]);
  return (
    <div
      className={cn(
        'markdown-content text-sm leading-relaxed text-ink break-words space-y-2.5',
        className
      )}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[
          [rehypeKatex, { strict: false, throwOnError: false }],
          [rehypeHighlight, { detect: true, ignoreMissing: true }],
        ]}
        components={{
          h1: ({ children }) => (
            <h1 className="font-heading font-bold text-xl text-ink mt-4 mb-2 tracking-tight border-b border-border/60 pb-1.5">
              {children}
            </h1>
          ),
          h2: ({ children }) => (
            <h2 className="font-heading font-bold text-lg text-ink mt-4 mb-1.5 tracking-tight">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="font-heading font-semibold text-base text-ink mt-3 mb-1">
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4 className="font-heading font-semibold text-sm text-ink mt-2.5 mb-1">
              {children}
            </h4>
          ),
          p: ({ children }) => <p className="text-ink/95 leading-relaxed">{children}</p>,
          ul: ({ children }) => (
            <ul className="list-disc pl-5 space-y-1 text-ink/95">{children}</ul>
          ),
          ol: ({ children }) => (
            <ol className="list-decimal pl-5 space-y-1 text-ink/95">{children}</ol>
          ),
          li: ({ children }) => <li className="leading-relaxed">{children}</li>,
          strong: ({ children }) => (
            <strong className="font-semibold text-ink">{children}</strong>
          ),
          em: ({ children }) => <em className="italic text-ink/90">{children}</em>,
          hr: () => <hr className="my-4 border-border/70" />,
          blockquote: ({ children }) => (
            <blockquote className="border-l-2 border-focus/60 bg-focus/5 pl-3.5 pr-3 py-2 rounded-r-xl text-ink-muted italic my-2.5">
              {children}
            </blockquote>
          ),
          a: ({ href, children }) => {
            const safeHref =
              href && /^(https?:|mailto:|\/|#)/i.test(href.trim()) ? href.trim() : '#';
            const isExternal = /^https?:/i.test(safeHref);
            return (
              <a
                href={safeHref}
                target={isExternal ? '_blank' : undefined}
                rel={isExternal ? 'noopener noreferrer' : undefined}
                className="text-focus hover:underline font-medium break-all"
              >
                {children}
              </a>
            );
          },
          table: ({ children }) => (
            <div className="my-3 w-full overflow-x-auto rounded-xl border border-border glass-surface">
              <table className="w-full text-xs text-left border-collapse min-w-[420px]">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-surface-muted/60 text-ink font-heading font-semibold border-b border-border">
              {children}
            </thead>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 text-[11px] font-mono uppercase tracking-wider whitespace-nowrap">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 border-t border-border/60 text-ink/90 align-top">
              {children}
            </td>
          ),
          pre: ({ children }) => <>{children}</>,
          code: ({ className: codeClass, children, ...props }) => {
            const isBlock = Boolean(codeClass && /language-|hljs/.test(codeClass)) ||
              (typeof children === 'string' && children.includes('\n'));
            if (isBlock) {
              return <CodeBlock className={codeClass}>{children}</CodeBlock>;
            }
            return (
              <code
                className="px-1.5 py-0.5 rounded-md bg-surface-muted/80 border border-border/60 font-mono text-[12px] text-focus"
                {...props}
              >
                {children}
              </code>
            );
          },
        }}
      >
        {normalized}
      </ReactMarkdown>
    </div>
  );
};
