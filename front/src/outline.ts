type Source = { name: string; text: string };
type Anchor = { location: string; quote: string };
export function anchors(files: Source[]) {
  const rows: Anchor[] = [];
  for (const [i, file] of files.entries()) {
    let time = "";
    const prefix = files.length > 1 ? `材料 ${i + 1}（${file.name}） · ` : "";
    for (const [n, line] of file.text.split(/\r?\n/).entries()) {
      // Transcript headers may be a bare time, or a speaker followed by a time.
      const stamp = line.match(
        /^\s*(?:(?:发言人|说话人|讲话人|Speaker)\s*\d+\s*|[^\s，。！？]{1,20}\s+)?[【[(（]?((?:\d{1,2}[:：])?\d{1,3}[:：][0-5]\d)(?:[.,]\d+)?[】\])）]?\s*(?:--?>\s*\d{1,2}:\d\d(?::\d\d)?(?:[.,]\d+)?)?\s*[:：]?\s*/u,
      );
      if (stamp) time = stamp[1];
      const body = line.slice(stamp?.[0].length || 0).trim();
      for (const part of body.match(/[^。！？!?]+[。！？!?]*[”」』）]*/gu) ||
        []) {
        const quote = part.trim();
        if (quote)
          rows.push({ quote, location: prefix + (time || `第 ${n + 1} 段`) });
      }
    }
  }
  return rows;
}
export const schema = {
  type: "object",
  required: ["questions"],
  properties: {
    questions: {
      type: "array",
      minItems: 1,

      items: {
        type: "object",
        required: ["section", "question", "source", "follow"],
        properties: {
          section: { type: "string" },
          question: { type: "string" },
          source: { type: "integer", minimum: 1 },
          follow: {
            type: "array",
            minItems: 2,
            maxItems: 2,
            items: { type: "string" },
          },
        },
      },
    },
  },
};
export function compose(raw: string, rows: Anchor[], names: string[]) {
  const parsed = JSON.parse(raw);
  if (!Array.isArray(parsed?.questions) || !parsed.questions.length)
    throw Error("未生成有效问题，请重新生成。");
  const clean = (v: unknown) =>
    typeof v === "string" ? v.replace(/\s+/g, " ").trim() : "";
  const items = parsed.questions.map((q: any) => {
    const anchor = Number.isInteger(q?.source) ? rows[q.source - 1] : undefined;
    if (!anchor || !clean(q.question))
      throw Error("部分问题未能匹配文稿，请重新生成。");
    const follow = Array.isArray(q.follow) ? q.follow.map(clean) : [];
    if (
      follow.length !== 2 ||
      follow.some((v: string) => !v) ||
      new Set([clean(q.question), ...follow]).size !== 3
    )
      throw Error("每道主问题需要两个不同的追问，请重新生成。");
    return {
      ...anchor,
      question: clean(q.question),
      section: clean(q.section) || "情境访谈",
      follow,
    };
  }) as (Anchor & { section: string; question: string; follow: string[] })[];
  const topic = names.map((n) => n.replace(/\.docx$/i, "")).join("、");
  const title = "提问大纲（" + topic + " · 带定位版）";
  const basis = names
    .map((n, i) => (names.length > 1 ? `材料 ${i + 1}：${n}` : n))
    .join("、");
  const lines = [
    "# " + title,
    "> 依据：" + basis,
    "【提问大纲】访谈主题：" + topic,
  ];
  let prev = "",
    layer = 0;
  const questions = items.map((q, i) => {
    const heading =
      prev === q.section
        ? ""
        : `第${"一二三四五六七八九十".split("")[layer++] || layer}层：${q.section}`;
    prev = q.section;
    lines.push("---");
    if (heading) lines.push("## " + heading);
    lines.push(
      `**问题 ${i + 1}：** ${q.question}`,
      `📍 定位：**${q.location}** —— 「${q.quote}」`,
    );
    q.follow.forEach((text, j) => lines.push(`- 追问 ${j + 1}：${text}`));
    return { ...q, heading };
  });
  return {
    title,
    basis,
    questions,
    filename: "提问大纲-" + (names.length === 1 ? topic : "合并材料") + ".md",
    markdown: lines.join("\n\n") + "\n",
  };
}

// Keep the same document across preparation and interview navigation.
export const outlines = new Map<
  string,
  { version: string; doc: ReturnType<typeof compose>; prompt: string }
>();
