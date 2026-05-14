import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { cn } from "@/lib/utils";

type AssistantMarkdownMessageProps = {
  content: string;
};

// 使用场景：助手普通回复需要显示 Markdown 排版时，由聊天消息气泡调用。
// 实现效果：把后端返回的 Markdown 文本渲染成标题、列表、表格、引用、链接、行内代码和代码块。
// 为什么这样写：
// 1. 用户消息仍然保持纯文本，避免用户输入的 `#`、`*` 被意外当成 Markdown。
// 2. 不启用 rehype-raw，react-markdown 会按安全默认行为处理 HTML，不会把模型回复里的 HTML 当成真实 DOM 执行。
export function AssistantMarkdownMessage({
  content,
}: AssistantMarkdownMessageProps) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={markdownComponents}
    >
      {content}
    </ReactMarkdown>
  );
}

// 使用场景：ReactMarkdown 渲染不同 Markdown 节点时调用。
// 实现效果：用当前项目已有的 Tailwind 设计变量给 Markdown 元素补齐样式，不额外引入 typography 插件。
// 这里把样式集中写成 components 映射，是为了让消息列表组件保持简单，只关心“该渲染哪类内容”。
const markdownComponents: Components = {
  h1({ children }) {
    return (
      <h1 className="mb-2 mt-1 text-xl font-semibold leading-7">
        {children}
      </h1>
    );
  },
  h2({ children }) {
    return (
      <h2 className="mb-2 mt-1 text-lg font-semibold leading-7">
        {children}
      </h2>
    );
  },
  h3({ children }) {
    return (
      <h3 className="mb-2 mt-1 text-base font-semibold leading-6">
        {children}
      </h3>
    );
  },
  p({ children }) {
    return <p className="my-2 whitespace-pre-wrap break-words">{children}</p>;
  },
  ul({ children }) {
    return <ul className="my-2 list-disc space-y-1 pl-5">{children}</ul>;
  },
  ol({ children }) {
    return <ol className="my-2 list-decimal space-y-1 pl-5">{children}</ol>;
  },
  li({ children }) {
    return <li className="pl-1">{children}</li>;
  },
  blockquote({ children }) {
    return (
      <blockquote className="my-3 border-l-2 border-border pl-3 text-muted-foreground">
        {children}
      </blockquote>
    );
  },
  a({ children, href, title }) {
    return (
      <a
        href={href}
        title={title}
        target="_blank"
        rel="noreferrer"
        className="font-medium text-primary underline underline-offset-4"
      >
        {children}
      </a>
    );
  },
  code({ children, className }) {
    return (
      <code
        className={cn(
          "rounded bg-muted px-1 py-0.5 font-mono text-[0.85em]",
          className,
        )}
      >
        {children}
      </code>
    );
  },
  pre({ children }) {
    return (
      <pre className="my-3 max-w-full overflow-x-auto rounded-md border bg-muted p-3 text-xs leading-5">
        {children}
      </pre>
    );
  },
  table({ children }) {
    return (
      <div className="my-3 max-w-full overflow-x-auto">
        <table className="min-w-full border-collapse text-left text-xs">
          {children}
        </table>
      </div>
    );
  },
  th({ children }) {
    return (
      <th className="border bg-muted px-2 py-1 font-semibold">{children}</th>
    );
  },
  td({ children }) {
    return <td className="border px-2 py-1 align-top">{children}</td>;
  },
  hr() {
    return <hr className="my-4 border-border" />;
  },
};
