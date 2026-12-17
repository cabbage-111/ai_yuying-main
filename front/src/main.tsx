import { result } from "./data";
import { Voice } from "./voice";
import { Entry, Live } from "./live";
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  useParams,
} from "react-router-dom";
import {
  AudioLines,
  Layers,
  Users,
  BookOpen,
  ChevronRight,
  ChevronLeft,
  ArrowLeft,
  ArrowRight,
  CircleCheck,
  Clock3,
  Mic,
  Pause,
  MessageCircle,
  Paperclip,
  History,
  Link2,
  Copy,
  PanelRight,
  Sparkles,
  Check,
  Play,
  FileText,
} from "lucide-react";
import { projects, pad, time, type Project } from "./data";
import { Files } from "./files";
import "./style.css";
const unavailable = "演示版暂不可用";
const home = (
  <Link className="back" to="/">
    <ArrowLeft size={17} />
    返回项目首页
  </Link>
);
const base = (p: Project) => "/projects/" + p.id;

function Metrics({ values }: { values: [string, string][] }) {
  return (
    <div className="metrics">
      {values.map(([label, value]) => (
        <div key={label}>
          {label}
          <b>{value}</b>
        </div>
      ))}
    </div>
  );
}
function Tabs({
  names,
  index = 0,
  change,
}: {
  names: string[];
  index?: number;
  change?: (i: number) => void;
}) {
  return (
    <nav>
      {names.map((n, i) => (
        <button
          key={n}
          aria-pressed={index === i}
          disabled={!change && i !== 0}
          title={!change && i ? unavailable : undefined}
          onClick={() => change?.(i)}
        >
          {n}
        </button>
      ))}
    </nav>
  );
}
function Home() {
  const done = projects.filter((p) => p.done).length;
  return (
    <main>
      <section className="hero">
        <svg viewBox="0 0 500 140" aria-hidden="true">
          {Array.from({ length: 36 }, (_, i) => (
            <path
              key={i}
              d={`M0 80 C145 ${138 - i * 3} 154 ${-94 + i * 7} 280 76 S415 ${135 - i * 5} 520 ${35 + i * 2}`}
            />
          ))}
        </svg>
        <h1>专家经验萃取工作台</h1>
        <Metrics
          values={[
            ["访谈项目", pad(projects.length)],
            ["已完成访谈", pad(done)],
            ["待访谈", pad(projects.length - done)],
          ]}
        />
      </section>
      <h2>
        我的项目 <small>· 示例数据</small>
      </h2>
      <section className="sheet">
        {projects.map((p, i) => {
          const Icon = [Layers, Users, BookOpen][i];
          const Status = p.done ? CircleCheck : Clock3;
          return (
            <Link
              className="project row"
              key={p.id}
              to={p.done ? result(p) : base(p) + "/materials"}
            >
              <i>
                <Icon />
              </i>
              <div>
                <strong>{p.title}</strong>
                <small>{p.topic}</small>
              </div>
              <span className={"badge " + (p.done ? "" : "wait")}>
                <Status size={15} />
                {p.done ? "已完成" : "待访谈"}
              </span>
              <ChevronRight size={19} />
            </Link>
          );
        })}
      </section>
    </main>
  );
}
function Materials({ p }: { p: Project }) {
  return (
    <main>
      {home}
      <section className="sheet inner">
        <h1>{p.name} · 访谈准备</h1>
        <Tabs names={["材料分析", "访谈计划", "缺口检测"]} />
        <Files project={p.id} />
        <article>
          <strong>
            <Sparkles size={18} />
            核心访谈方向 · 示例
          </strong>
          <div className="tags">
            {p.tags.map((t) => (
              <span key={t}>{t}</span>
            ))}
          </div>
        </article>
        <footer>
          <Entry p={p} />
          <Link to={base(p) + "/interview"}>
            预览访谈 <ArrowRight size={18} />
          </Link>
        </footer>
      </section>
    </main>
  );
}
function Interview({ p }: { p: Project }) {
  const [speaking, lock] = useState(false);
  const [answers, write] = useState<Record<number, string>>({});
  const [token] = useState(() => crypto.randomUUID());
  const [step, set] = useState(0),
    [open, show] = useState(true);
  const item = p.items[step % p.items.length];
  const ve = p.id === "ve-bo";
  const topics = ve ? ["案例归并与判断标准", "方案取舍", "设计原则"] : p.tags;
  const question = ve
    ? [
        "在方案设计沟通会上，您把四个故事合并成三个案例。为什么故事二和故事四可以合并？",
        "在初版方案里，您为什么选择先讲业务案例，再引入能力模型？",
        "回顾整个项目，您最希望新同事记住哪条设计原则？",
      ][step]
    : "结合项目材料，您能谈谈「" + topics[step] + "」的具体做法吗？";
  function move(n: number) {
    set(n);
    show(!ve || n !== 2);
  }
  return (
    <main className="wide">
      <Link className="back" to={base(p) + "/materials"}>
        <ArrowLeft size={17} />
        返回访谈准备
      </Link>
      <section className="sheet inner">
        <header>
          <h1>{p.name} 项目复盘</h1>
          <span className="badge">
            <AudioLines size={16} />
            访谈中 · 示例
          </span>
        </header>
        <header className="topic">
          当前主题 · {topics[step]}
          <span>
            {step + 1} / {topics.length}
          </span>
        </header>
        <progress value={step + 1} max={topics.length} />
        <div className="split">
          <section className="voice">
            <header>
              AI 访谈主持人
              <button aria-expanded={open} onClick={() => show(!open)}>
                <PanelRight size={17} />
                {open ? "收起材料" : "展开材料"}
              </button>
            </header>
            <h2>{question}</h2>
            <p className="caption" aria-live="polite">
              {answers[step] ||
                (speaking
                  ? "请开始说话，字幕将显示在这里…"
                  : "点击声波球开始转写。")}
            </p>
            <Voice
              key={step}
              token={token}
              lock={lock}
              disabled={false}
              initial={answers[step] || ""}
              done={(text) => write((prev) => ({ ...prev, [step]: text }))}
            />
          </section>
          {open && (
            <aside data-block-id={p.id + "-demo-" + step}>
              <h2>
                <History />
                情境回溯 <small>· 示例</small>
              </h2>
              {ve && step === 2 ? (
                <p>当前问题未关联材料</p>
              ) : (
                <>
                  <span className="badge">
                    {step === 1 ? "方案草稿" : "会议原话"}
                  </span>
                  <p>
                    {p.name} {step === 1 ? "初版方案" : "方案设计沟通会"}
                  </p>
                  <small>
                    {step === 1
                      ? "第 2 页 · 设计思路"
                      : (ve ? "06:08" : time(item[2])) + " · 专家发言"}
                  </small>
                  <blockquote>
                    {ve
                      ? step === 0
                        ? "“把故事二和故事四合在一起，因为这两个故事有一定的共通性。”"
                        : "从业务方提供的典型案例切入，在讨论解决路径时引入能力模型。"
                      : item[4]}
                  </blockquote>
                  {step !== 1 && (
                    <button disabled title={unavailable}>
                      <Play size={16} />
                      播放片段
                    </button>
                  )}
                </>
              )}
            </aside>
          )}
        </div>
        <div className="controls">
          {[Pause, MessageCircle, Paperclip].map((Icon, i) => (
            <button
              key={i}
              disabled
              title={unavailable}
              aria-label={["暂停", "消息", "附件"][i]}
            >
              <Icon size={19} />
            </button>
          ))}
          {!speaking && (
            <Link className="end" to={result(p)}>
              结束并查看示例
            </Link>
          )}
        </div>
        <header>
          <small>切换访谈情境 · 示例</small>
          <div className="row">
            <button
              disabled={speaking || !step}
              aria-label="上一题"
              onClick={() => move(step - 1)}
            >
              <ChevronLeft />
            </button>
            <button
              disabled={speaking || step === topics.length - 1}
              aria-label="下一题"
              onClick={() => move(step + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        </header>
      </section>
    </main>
  );
}
function Results({ p }: { p: Project }) {
  const [tab, set] = useState(0);
  const items = p.items.filter(
    (x) =>
      x[2] >= 0 && x[2] <= x[3] && (p.duration === null || x[3] <= p.duration),
  );
  return (
    <main>
      {home}
      <section className="sheet inner">
        <div className="row">
          <i>
            <Check />
          </i>
          <div>
            <h1>{p.name} 专家访谈</h1>
            <small>访谈结果页面 · 示例</small>
          </div>
        </div>
        <Metrics
          values={[
            ["访谈时长", time(p.duration)],
            ["关键经验线索", pad(new Set(p.items.flatMap((x) => x[5])).size)],
            ["待补充材料", pad(p.tasks.length)],
          ]}
        />
        <Tabs
          names={["经验摘要", "完整记录", "待补充"]}
          index={tab}
          change={set}
        />
        {tab === 1 && <small>仅展示示例片段</small>}
        {tab === 2
          ? p.tasks.length
            ? p.tasks.map(([name, purpose]) => (
                <article key={name}>
                  <header>
                    <strong>
                      <FileText size={18} />
                      {name}
                    </strong>
                    <span className="badge wait">待补充</span>
                  </header>
                  <p>{purpose}</p>
                </article>
              ))
            : "暂无待补充材料"
          : items.length
            ? items.map(([title, body, a, b, quote]) => (
                <article key={title}>
                  <strong>{tab ? "专家" : title}</strong>
                  <p>{tab ? quote : body}</p>
                  <small className="green">
                    <Link2 size={16} />
                    {tab ? "" : "访谈证据 "}
                    {time(a)} – {time(b)}
                  </small>
                </article>
              ))
            : tab
              ? "暂无访谈记录"
              : "暂无经验摘要"}
        {!tab && (
          <button disabled className="copy" title={unavailable}>
            <Copy size={16} />
            复制示例摘要
          </button>
        )}
      </section>
    </main>
  );
}
function Page({ view: View }: { view: typeof Materials }) {
  const { projectId, interviewId } = useParams();
  const p = projects.find((x) => x.id === projectId);
  return p && (!interviewId || interviewId === p.id + "-01") ? (
    <View key={p.id} p={p} />
  ) : (
    <main>
      <h1>未找到该项目或访谈</h1>
      {home}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(
  <BrowserRouter>
    <div className="bar">
      <Link to="/">
        <AudioLines />
        Expert Echo
      </Link>
    </div>
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/projects/:projectId/live" element={<Page view={Live} />} />
      <Route
        path="/projects/:projectId/materials"
        element={<Page view={Materials} />}
      />
      <Route
        path="/projects/:projectId/interview"
        element={<Page view={Interview} />}
      />
      <Route
        path="/projects/:projectId/results/:interviewId"
        element={<Page view={Results} />}
      />
      <Route path="*" element={<Page view={Materials} />} />
    </Routes>
  </BrowserRouter>,
);
