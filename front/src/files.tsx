import { outlines } from "./outline";
import { Link } from "react-router-dom";
import { anchors, compose } from "./outline";
import { OutlineFile } from "./OutlineFile";
import React, {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { CloudUpload, FileText, X, CircleCheck } from "lucide-react";
import type { Block } from "./doc.worker";
type Doc = {
  id: number;
  project: string;
  name: string;
  file?: File;
  status: string;
  error?: string;
  blocks?: Block[];
};
let list: Doc[] = [],
  id = 0,
  cancel: (() => void) | undefined;
const listeners = new Set<() => void>();
function update(next: Doc[]) {
  list = next;
  listeners.forEach((fn) => fn());
}
function start() {
  if (cancel) return;
  const doc = list.find((d) => d.file);
  if (!doc) return;
  doc.status = "解析中";
  const worker = new Worker(new URL("./doc.worker.ts", import.meta.url), {
    type: "module",
  });
  const timer = setTimeout(() => finish({ error: "解析超时" }), 20000);
  function finish(data: Partial<Doc>) {
    if (cancel !== stop) return;
    clearTimeout(timer);
    worker.terminate();
    cancel = undefined;
    Object.assign(doc!, data, { file: undefined });
    update([...list]);
    start();
  }
  const stop = () => finish({});
  cancel = stop;
  worker.onmessage = (e) => finish(e.data);
  worker.onerror = () => finish({ error: "解析失败，请重试" });
  worker.postMessage(doc.file);
  update([...list]);
}
function add(files: FileList, project: string) {
  update(
    list.concat(
      Array.from(files, (file) => {
        const error = !/\.docx$/i.test(file.name)
          ? "仅支持 .docx"
          : file.size > 20 * 1024 * 1024
            ? "超过 20 MB"
            : undefined;
        return {
          project,
          id: ++id,
          name: file.name,
          file: error ? undefined : file,
          status: "排队中",
          error,
        };
      }),
    ),
  );
  start();
}
function Picture({ blob }: { blob: Blob }) {
  const [src, set] = useState("");
  useEffect(() => {
    const url = URL.createObjectURL(blob);
    set(url);
    return () => URL.revokeObjectURL(url);
  }, [blob]);
  return src ? <img src={src} alt="文档插图" /> : null;
}
function render(blocks: Block[]): React.ReactNode {
  return blocks.map(({ tag, text, image, children }, i) => {
    const content = children && render(children);
    switch (tag) {
      case "image":
        return image ? (
          <Picture key={i} blob={image} />
        ) : (
          <span key={i}>[图片无法显示]</span>
        );
      case "heading":
        return <h2 key={i}>{content}</h2>;
      case "tbl":
        return (
          <div className="scroll" key={i}>
            <table>
              <tbody>{content}</tbody>
            </table>
          </div>
        );
      case "tr":
        return <tr key={i}>{content}</tr>;
      case "tc":
        return <td key={i}>{content}</td>;
      case "p":
        return <p key={i}>{content}</p>;
      default:
        return text;
    }
  });
}
function extract(blocks: Block[]): string {
  return blocks
    .map(
      ({ tag, text, children }) =>
        (text ?? (children ? extract(children) : "")) +
        (tag === "p" || tag === "heading" ? "\n" : tag === "tc" ? "\t" : ""),
    )
    .join("");
}

function Materials({ docs, project, preview }: {
  docs: Doc[];
  project: string;
  preview: (doc: Doc) => void;
}) {
  const [result, show] = useState<ReturnType<typeof compose>>();
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const current = useRef<AbortController | null>(null);
  const ready = docs.filter((d) => d.blocks);
  const version = docs.some((d) => d.file)
    ? "pending"
    : ready.map((d) => d.id).join(",");
  async function generate() {
    outlines.delete(project);
    current.current?.abort();
    const controller = new AbortController();
    current.current = controller;
    show(undefined);
    fail("");
    setBusy(true);
    try {
      const rows = anchors(
        ready.map((d) => ({ name: d.name, text: extract(d.blocks!) })),
      );
      if (!rows.length) throw Error("未提取到文字，请上传包含正文的材料。");
      const response = await fetch("/v1/outline", {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ quotes: rows.map((row) => row.quote) }),
      });
      if (response.status === 413) throw Error("材料过长，请分批上传或精简内容。");
      if (response.status === 404) throw Error("未找到大纲接口，请重启项目的 Python 网关。");
      if (response.status === 502) throw Error("模型没有返回有效结果，请检查 Ollama 和 qwen2.5:7b-instruct。");
      if (!response.ok) throw Error(`大纲请求失败（${response.status}），请检查 Python 网关是否运行。`);
      const data = await response.json();
      if (!data.message?.content) throw Error("模型没有返回大纲，请重试。");
      if (!controller.signal.aborted) {
        if (data.done_reason === "length")
          throw Error("输出达到长度限制，请缩小提问范围。");
        const doc = compose(
          data.message.content,
          rows,
          ready.map((d) => d.name),
        );
        outlines.set(project, { doc, version });
        show(doc);
      }
    } catch (e) {
      if (!controller.signal.aborted)
        fail(e instanceof Error ? e.message : "生成失败，请重试。");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  useEffect(() => {
    const cached = outlines.get(project);
    if (cached && cached.version === version) {
      show(cached.doc);
      return () => current.current?.abort();
    }
    outlines.delete(project);
    show(undefined);
    fail("");
    setBusy(false);
    return () => current.current?.abort();
  }, [version]);
  return (
    <>
      <div aria-live="polite">
        {docs
          .map((d) => (
            <div className="row file" key={d.id}>
              <FileText />
              {d.blocks ? (
                <button onClick={() => preview(d)}>{d.name}</button>
              ) : (
                <span>{d.name}</span>
              )}
              <small className={d.error ? "error" : "green"}>
                {d.blocks && <CircleCheck size={16} />}
                {d.error || d.status}
              </small>
              {d.blocks && <button onClick={() => preview(d)}>预览</button>}
              {d === ready.at(-1) && (
                <button
                  className="primary"
                  disabled={busy || version === "pending"}
                  onClick={generate}
                  title={ready.length > 1 ? "合并全部可预览材料生成提问大纲" : undefined}
                >
                  {busy ? "正在生成…" : "生成提问大纲"}
                </button>
              )}
              <button
                aria-label="移除"
                onClick={() => {
                  update(list.filter((x) => x !== d));
                  if (d.status === "解析中" && d.file) cancel?.();
                }}
              >
                <X size={17} />
              </button>
            </div>
          ))}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {result && (
        <article aria-label="提问大纲">
          <OutlineFile doc={result} />
          <footer>
            <Link
              className="primary"
              to={`/projects/${project}/live?outline=1`}
            >
              按此大纲开始访谈
            </Link>
          </footer>
        </article>
      )}
    </>
  );
}

export function Files({ project }: { project: string }) {
  const docs = useSyncExternalStore(
    (fn) => {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
    () => list,
  );
  const input = useRef<HTMLInputElement>(null),
    dialog = useRef<HTMLDialogElement>(null);
  const [selected, set] = useState<Doc>(),
    [drag, hover] = useState(false);
  function preview(doc: Doc) {
    set(doc);
    dialog.current?.showModal();
  }
  return (
    <>
      <input
        hidden
        ref={input}
        type="file"
        multiple
        accept=".docx"
        onChange={(e) => {
          add(e.target.files!, project);
          e.target.value = "";
        }}
      />
      <button
        className={"drop " + (drag ? "active" : "")}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          hover(true);
        }}
        onDragLeave={() => hover(false)}
        onDrop={(e) => {
          e.preventDefault();
          hover(false);
          add(e.dataTransfer.files, project);
        }}
      >
        <CloudUpload size={40} />
        <strong>点击或拖入项目材料</strong>
        <small>仅支持 .docx</small>
      </button>
      <Materials
        preview={preview}
        project={project}
        key={project}
        docs={docs.filter((d) => d.project === project)}
      />
      <dialog ref={dialog} onClose={() => set(undefined)}>
        <header>
          <strong>{selected?.name}</strong>
          <button aria-label="关闭" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </header>
        {render(selected?.blocks || [])}
      </dialog>
    </>
  );
}
