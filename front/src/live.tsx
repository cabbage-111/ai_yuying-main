import { outlines } from "./outline";
import { useSearchParams } from "react-router-dom";
import { result } from "./data";
import { Voice } from "./voice";
import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import type { Project } from "./data";

type RecordData = {
  created_at: string;
  ended_at: string | null;
  main_count: number | null;
  questions: (string | null)[];
  answers: { text: string; at: string }[];
};
const keyName = (project: string) => "echo.sessions." + project;
function keys(project: string): string[] {
  return JSON.parse(localStorage.getItem(keyName(project)) || "[]");
}
async function request(
  project: string,
  key: string,
  body?: object,
): Promise<RecordData> {
  const response = await fetch("/v1/interviews/" + project, {
    method: body ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + key,
      "X-Trace-Id": crypto.randomUUID(),
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(135000),
  });
  if (response.status === 409) throw Error("记录已更新，请刷新页面核对回答。");
  if (response.status === 404) throw Error("未找到访谈记录。");
  if (!response.ok) throw Error("网关请求失败（" + response.status + "）。");
  return response.json();
}
export function Entry({ p }: { p: Project }) {
  return (
    <Link className="primary" to={"/projects/" + p.id + "/live"}>
      {keys(p.id).length ? "继续访谈或查看记录" : "开始访谈"}
    </Link>
  );
}
export function Live({ p }: { p: Project }) {
  const [query, changeQuery] = useSearchParams();
  const doc = outlines.get(p.id)?.doc;
  const log = React.useRef<HTMLDivElement>(null);
  const [speaking, lock] = useState(false);
  const [sessions, setSessions] = useState(() => keys(p.id));
  const [key, select] = useState(query.has("outline") ? "" : sessions[0] || "");
  const [record, set] = useState<RecordData>();
  const [retry, retryNeeded] = useState(false);
  const [busy, wait] = useState(false),
    [draft, write] = useState("");
  async function run(action?: string) {
    retryNeeded(false);
    wait(true);
    try {
      const token =
        key ||
        crypto.randomUUID().replaceAll("-", "") +
          crypto.randomUUID().replaceAll("-", "");
      const data = await request(
        p.id,
        token,
        action
          ? {
              action,
              index: record?.answers.length,
              text: draft,
              outline:
                action === "start"
                  ? doc?.questions.map(({ question }) => ({
                      question,
                    }))
                  : undefined,
            }
          : undefined,
      );
      if (!key) {
        const list = [token, ...keys(p.id)];
        localStorage.setItem(keyName(p.id), JSON.stringify(list));
        setSessions(list);
        select(token);
      }
      if (query.has("outline")) changeQuery({}, { replace: true });
      set(data);
      if (action === "answer") write("");
    } catch {
      if (action === "answer") retryNeeded(true);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (key && !busy) void run();
  }, [key]);
  const index = record?.answers.length || 0;
  const finished = !!record?.ended_at;
  useEffect(() => {
    const node = log.current;
    if (node && !finished) node.scrollTop = node.scrollHeight;
  }, [index, record, finished]);
  const label = (n: number) =>
    record?.main_count
      ? `主问题 ${Math.floor(n / 3) + 1} / ${record.main_count}${n % 3 ? ` · 追问 ${n % 3} / 2` : ""}`
      : `问题 ${n + 1} / ${record?.questions.length}`;
  function switchTo(token: string) {
    set(undefined);
    select(token);
  }
  return (
    <main>
      <Link className="back" to={"/projects/" + p.id + "/materials"}>
        ‹ 返回访谈准备
      </Link>
      <section className="sheet inner">
        <header>
          <h1>
            {p.name} · {finished ? "访谈记录" : "访谈"}
          </h1>
          {sessions.length > 0 && (
            <select
              aria-label="历史访谈"
              disabled={speaking || busy || !!draft}
              value={key || ""}
              onChange={(e) => switchTo(e.target.value)}
            >
              <option value="">新访谈</option>
              {sessions.map((s, i) => (
                <option key={s} value={s}>
                  第 {sessions.length - i} 次访谈
                </option>
              ))}
            </select>
          )}
        </header>
        {!record && !key && !doc && (
          <p>请先在访谈准备页生成提问大纲，再开始访谈。</p>
        )}
        {!record && (key || doc) && (
          <>
            {!key && doc && (
              <p>
                {doc.filename} · {doc.questions.length} 道主问题，每题追问 2
                次，共 {doc.questions.length * 3} 轮。
              </p>
            )}
            <footer>
              <button
                className="primary"
                disabled={speaking || busy}
                onClick={() => run(key ? undefined : "start")}
              >
                {busy ? "连接中…" : key ? "恢复访谈" : "确认开始"}
              </button>
            </footer>
          </>
        )}
        {record && (
          <>
            <small>
              {new Date(record.created_at).toLocaleString()} 开始 · 已保存{" "}
              {index} 条回答{finished ? " · 已结束" : ""}
            </small>
            <article className="voice conversation">
              <header>
                AI 访谈主持人
                <small>
                  {index} / {record.questions.length} 轮
                </small>
              </header>
              <div
                className="dialogue"
                role="log"
                aria-label="访谈对话"
                tabIndex={0}
                ref={log}
              >
                {record.answers.map((a, i) => (
                  <section key={i}>
                    <small>{label(i)}</small>
                    <strong>{record.questions[i]}</strong>
                    <div className="reply">
                      {a.text}
                      <small>{new Date(a.at).toLocaleTimeString()}</small>
                    </div>
                  </section>
                ))}
                {!finished && index < record.questions.length && (
                  <section>
                    <small>{label(index)}</small>
                    <h2>{record.questions[index]}</h2>
                  </section>
                )}
                {!finished && index === record.questions.length && (
                  <strong>所有问题已回答，可以结束访谈。</strong>
                )}
              </div>
              {!finished && index < record.questions.length && (
                <>
                  {speaking ? (
                    <p className="caption" aria-live="polite">
                      {draft || "请开始说话，字幕将显示在这里…"}
                    </p>
                  ) : (
                    <textarea
                      aria-label="回答"
                      placeholder="点击声波球说话，或直接输入回答…"
                      rows={3}
                      value={draft}
                      disabled={busy}
                      maxLength={4000}
                      onChange={(e) => write(e.target.value)}
                    />
                  )}
                  <Voice
                    token={key}
                    lock={lock}
                    disabled={busy}
                    initial={draft}
                    done={write}
                  />
                  {draft.length > 4000 && (
                    <small>请将文字缩短至 4000 字以内</small>
                  )}
                  <footer>
                    <button
                      className="primary"
                      disabled={
                        speaking || busy || !draft.trim() || draft.length > 4000
                      }
                      onClick={() => run("answer")}
                    >
                      {busy
                        ? record.main_count && index % 3 !== 2
                          ? "正在思考追问…"
                          : "正在提交…"
                        : retry
                          ? "重新提交"
                          : "提交回答"}
                    </button>
                  </footer>
                </>
              )}
            </article>
            <footer>
              {finished ? (
                <>
                  <Link to="/">返回项目首页</Link>
                  <button onClick={() => switchTo("")}>新访谈</button>
                  <Link className="primary" to={result(p)}>
                    查看访谈结果
                  </Link>
                </>
              ) : (
                index > 0 && (
                  <button
                    className="end"
                    disabled={speaking || busy || !!draft}
                    onClick={() => run("finish")}
                  >
                    结束并查看记录
                  </button>
                )
              )}
            </footer>
          </>
        )}
      </section>
    </main>
  );
}
