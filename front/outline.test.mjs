import { test } from "node:test";
import assert from "node:assert/strict";
import { anchors, compose } from "./src/outline.ts";
const files = [
  {
    name: "会议.docx",
    text: "说话人 1 00:18\n第一句。真实完整句子！\n【06:08】合并两个案例。\n00:12:03 结论。",
  },
];
const rows = anchors(files);
const generate = (source) =>
  compose(
    JSON.stringify({
      questions: [
        {
          section: "案例取舍",
          question: "为什么？",
          source,
          follow: ["如何判断？", "结果如何？"],
          quote: "虚构",
          time: "12:34",
        },
      ],
    }),
    rows,
    ["会议.docx"],
  );
test("按原句定位，忽略模型自行生成的引文和时间", () => {
  assert.deepEqual(
    rows.map((r) => r.location),
    ["00:18", "00:18", "06:08", "00:12:03"],
  );
  const doc = generate(2);
  assert.ok(doc.markdown.includes("📍 定位：**00:18** —— 「真实完整句子！」"));
  assert.ok(!doc.markdown.includes("虚构"));
  assert.ok(doc.filename.endsWith(".md"));
});
test("多份材料重置时间并标出段落", () => {
  const all = anchors([...files, { name: "设计.docx", text: "设计思路。" }]);
  assert.equal(all.at(-1).location, "材料 2（设计.docx） · 第 1 段");
});
test("拒绝不存在的定位", () => assert.throws(() => generate(100)));

test("预览和下载只保留主问题及定位", () => {
  const doc = generate(1);
  assert.equal(doc.questions[0].question, "为什么？");
  assert.ok(!("follow" in doc.questions[0]));
  assert.doesNotMatch(doc.markdown, /追问|如何判断|结果如何/);
});
