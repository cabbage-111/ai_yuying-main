import React, { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { Download } from "lucide-react";
import { keys, request } from "./live";
import type { Project } from "./data";

type RecordData = Awaited<ReturnType<typeof request>>;

function transcript(data: RecordData) {
  // Only the current question can be unanswered. Later main questions are still planned.
  return data.questions
    .slice(0, data.answers.length + 1)
    .flatMap((question, i) => {
      if (!question) return [];
      const main = data.main_count ? Math.floor(i / 3) + 1 : i + 1;
      const label =
        data.main_count && i % 3 ? `AI 追问 ${i % 3}` : `AI 主问题 ${main}`;
      return [{ label, question, answer: data.answers[i]?.text }];
    });
}

export function Transcript({ p }: { p: Project }) {
  const sessions = keys(p.id);
  const number = useLocation().state?.interviewNumber ?? sessions.length;
  const token = sessions[sessions.length - number];
  const [data, set] = useState<RecordData>();
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    let valid = true;
    set(undefined);
    fail("");
    if (token)
      request(p.id, token)
        .then((record) => {
          if (valid) set(record);
        })
        .catch((e) => {
          if (valid) fail(e.message);
        });
    return () => {
      valid = false;
    };
  }, [p.id, token]);

  if (!token) return <p>暂无访谈记录</p>;
  if (!data) return <p>{error || "正在读取访谈记录…"}</p>;
  const turns = transcript(data);
  const title = `${p.name} 第 ${number} 次访谈 · 完整记录`;
  const date = new Date(data.created_at).toLocaleString();
  async function download() {
    wait(true);
    fail("");
    try {
      const { saveWord } = await import("./word");
      await saveWord(title, date, turns);
    } catch {
      fail("Word 导出失败，请重试。");
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <header>
        <small>
          第 {number} 次访谈 · {date}
        </small>
        <button className="primary" onClick={download} disabled={busy}>
          <Download size={16} />
          {busy ? "正在导出…" : "下载 Word"}
        </button>
      </header>
      {error && <p role="alert">{error}</p>}
      {turns.map(({ label, question, answer }, i) => (
        <article
          key={i}
          style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
        >
          <strong className="green">{label}</strong>
          <p>{question}</p>
          <strong>专家回答</strong>
          <p>{answer ?? "未回答"}</p>
        </article>
      ))}
    </>
  );
}
