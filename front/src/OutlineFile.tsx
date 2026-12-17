import { useRef } from "react";
import { FileText, Download, X } from "lucide-react";
import type { compose } from "./outline";
export function OutlineFile({ doc }: { doc: ReturnType<typeof compose> }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const download = (
    <a
      className="green"
      download={doc.filename}
      href={
        "data:text/markdown;charset=utf-8," + encodeURIComponent(doc.markdown)
      }
    >
      <Download size={17} />
      下载
    </a>
  );
  return (
    <>
      <div className="outlineFile">
        <FileText className="green" />
        <button onClick={() => dialog.current?.showModal()}>
          <bdi>{doc.filename}</bdi>
          <small>{doc.questions.length} 个问题 · 点击预览</small>
        </button>
        {download}
      </div>
      <dialog ref={dialog} aria-label="提问大纲预览" className="outlinePreview">
        <header>
          <strong>提问大纲</strong>
          {download}
          <button aria-label="关闭预览" onClick={() => dialog.current?.close()}>
            <X />
          </button>
        </header>
        <h1>{doc.title}</h1>
        <small>依据：{doc.basis}</small>
        {doc.questions.map((q, i) => (
          <section key={i}>
            {q.heading && <h2>{q.heading}</h2>}
            <h3>
              问题 {i + 1}：{q.question}
            </h3>
            <p>
              📍 定位：<strong>{q.location}</strong> —— 「{q.quote}」
            </p>
            {q.follow.map((text, j) => (
              <p key={j}>
                追问 {j + 1}：{text}
              </p>
            ))}
          </section>
        ))}
      </dialog>
    </>
  );
}
