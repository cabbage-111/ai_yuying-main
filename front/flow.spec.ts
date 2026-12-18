import { test, expect } from "@playwright/test";
import {
  ZipWriter,
  Uint8ArrayWriter,
  TextReader,
  Uint8ArrayReader,
} from "@zip.js/zip.js";
test("项目与材料", async ({ page: p }) => {
  await p.goto("/");
  const click = (s: string) => p.getByText(s).first().click();
  await click("VE-BO");
  const z = new ZipWriter(new Uint8ArrayWriter());
  await z.add(
    "word/document.xml",
    new TextReader(
      '<w:document xmlns:w="w" xmlns:r="r"><w:body><w:p><w:r><w:t>开头</w:t><w:blip r:embed="a"/><w:t>中间</w:t><w:blip r:embed="a"/></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>表格</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>',
    ),
  );
  await z.add(
    "word/_rels/document.xml.rels",
    new TextReader(
      '<Relationships><Relationship Id="a" Target="media/a.png"/></Relationships>',
    ),
  );
  await z.add(
    "word/media/a.png",
    new Uint8ArrayReader(
      Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
        "base64",
      ),
    ),
  );
  await p.locator("input").setInputFiles([
    {
      name: "test.docx",
      mimeType: "application/octet-stream",
      buffer: Buffer.from(await z.close()),
    },
    {
      name: "bad.docx",
      mimeType: "application/octet-stream",
      buffer: Buffer.from("bad"),
    },
  ]);
  await expect(p.getByText("可预览", { exact: true })).toBeVisible();
  await click("test.docx");
  await expect(p.locator("img")).toHaveCount(2);
  await expect(p.locator("td")).toHaveText("表格");
  await p.keyboard.press("Escape");
  await click("预览访谈");
  await click("收起材料");
  await p.getByLabel("下一题").click();
  await expect(p.locator("aside")).toBeVisible();
  await click("结束并查看示例");
  await expect(p.getByText("32:18")).toBeVisible();
  await click("完整记录");
  await click("待补充");
  await click("返回项目首页");
  await click("AD 领导力");
  await expect(p.locator("h1")).toContainText("AD");
  await p.goto("/projects/ad/results/ve-bo-01");
  await expect(p.locator("h1")).toContainText("未找到");
});
async function generateOutline(page: import("@playwright/test").Page) {
  await page.goto("/projects/ve-bo/materials");
  const z = new ZipWriter(new Uint8ArrayWriter());
  await z.add(
    "word/document.xml",
    new TextReader(
      "<document><body><p><r><t>00:18 需求来自业务。</t></r></p><p><r><t>06:08 评估项目效果。</t></r></p></body></document>",
    ),
  );
  const questions = [1, 2].map((i) => ({
    section: "需求",
    question: i === 1 ? "如何确认业务需求？" : "如何评估项目效果？",
    source: i,
  }));
  await page.route("**/v1/outline", (route) =>
    route.fulfill({
      json: { message: { content: JSON.stringify({ questions }) } },
    }),
  );
  await page.locator("input").setInputFiles({
    name: "大纲.docx",
    mimeType: "application/octet-stream",
    buffer: Buffer.from(await z.close()),
  });
  await expect(page.locator("textarea")).toHaveCount(0);
  const output = page.getByRole("article", { name: "提问大纲" });
  await expect(output).toHaveCount(0);
  const generate = page.locator(".file button", { hasText: "生成提问大纲" });
  await expect(generate).toBeVisible();
  const preview = await page
    .getByRole("button", { name: "预览", exact: true })
    .boundingBox();
  const button = await generate.boundingBox();
  expect(button!.x).toBeGreaterThan(preview!.x);
  expect(Math.abs(button!.y - preview!.y)).toBeLessThan(10);
  await generate.click();
  await expect(output).toBeVisible();
  await expect(page.getByText("按此大纲开始访谈")).toBeVisible();
}

test("手动生成访谈大纲", async ({ page }) => {
  await generateOutline(page);
});

test("保存、恢复并结束真实文字访谈", async ({ page }) => {
  test.skip(
    !process.env.ECHO_TEST_OLLAMA,
    "Requires the running interview model",
  );
  test.setTimeout(720000);
  await generateOutline(page);
  await page.getByText("按此大纲开始访谈").click();
  await page.getByText("确认开始").click();
  const active = page.locator(".sourceList [aria-current]");
  await expect(active).toContainText("00:18");
  await page.getByRole("textbox").fill("先核对原始需求");
  await page.getByText("提交回答").click();
  await expect(
    page.locator(".reply").filter({ hasText: "先核对原始需求" }),
  ).toBeVisible({
    timeout: 135000,
  });
  await page.reload();
  await expect(
    page.locator(".reply").filter({ hasText: "先核对原始需求" }),
  ).toBeVisible({
    timeout: 135000,
  });
  for (const [i, text] of [
    "我先找业务经理确认目标岗位的典型场景。",
    "上次就发现新人不会判断客户预算。",
    "我们对比了培训前后三个月的新人成单率。",
    "成单率提高了五个百分点，但同期也有促销。",
    "后来我们增加了未参加培训的对照组。",
  ].entries()) {
    await expect(active).toContainText(i < 2 ? "00:18" : "06:08");
    const heading = page.locator(".dialogue h2");
    if (i === 2) await expect(heading).toHaveText("如何评估项目效果？");
    else await expect(heading).toHaveText(/[?？]$/);
    await page.getByRole("textbox").fill(text);
    await page.getByText("提交回答").click();
    await expect(page.locator(".reply")).toHaveCount(i + 2, {
      timeout: 135000,
    });
  }
  await expect(page.locator(".reply")).toHaveCount(6);
  await page.getByText("结束并查看记录").click();
  await expect(page.getByText(/已结束/)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/已结束/)).toBeVisible();
  await page.getByRole("link", { name: "查看访谈结果" }).click();
  await expect(page).toHaveURL(/projects\/ve-bo\/results\/ve-bo-01$/);
  await expect(page.locator("h1")).toHaveText("VE-BO 专家访谈");
  await expect(page.getByText("访谈结果页面 · 示例")).toBeVisible();
});

test("大纲请求经过 Python 网关校验", async ({ request }) => {
  const response = await request.post("/v1/outline", { data: { quotes: [] } });
  expect(response.status()).toBe(400);
  expect(await response.text()).toContain("non-empty quotes required");
});

test("长大纲恢复时滚动到当前主问题", async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem("echo.sessions.ve-bo", '["test"]'),
  );
  const sources = Array.from({ length: 15 }, (_, i) => ({
    section: "设计方案",
    location: "第 " + (i + 1) + " 段",
    quote: "原文" + i,
  }));
  await page.route("**/v1/interviews/ve-bo", (route) =>
    route.fulfill({
      json: {
        sources,
        main_count: sources.length,
        questions: sources.flatMap((_, i) => ["主问" + i, "追问一", "追问二"]),
        answers: Array.from({ length: 30 }, () => ({
          text: "回答",
          at: new Date().toISOString(),
        })),
      },
    }),
  );
  await page.goto("/projects/ve-bo/live");
  await expect(page.locator(".dialogue h2")).toHaveText("主问10");
  const card = page.locator(".sourceList [aria-current]");
  await expect(card).toContainText("第 11 段");
  await expect(card).toContainText("原文10");
  await expect(page.locator(".sourceList")).not.toContainText("主问10");
  await expect(card).toBeInViewport();
  expect(
    await page.locator(".sourceList").evaluate((el) => el.scrollTop),
  ).toBeGreaterThan(0);
});

test("历史访谈对应完整记录，直接进入结果页读取最近一次", async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem("echo.sessions.ad", JSON.stringify(["new", "old"])),
  );
  await page.route("**/v1/interviews/ad", (route) => {
    const latest = route.request().headers().authorization === "Bearer new";
    const created_at = new Date().toISOString();
    return route.fulfill({
      json: {
        created_at,
        ended_at: created_at,
        main_count: 2,
        questions: [
          "如何决策？",
          "依据是什么？",
          "结果如何？",
          "第二题？",
          null,
          null,
        ],
        answers: [
          latest ? "最近回答" : "历史回答",
          "依据 A & B",
          "结果良好",
          "第二题回答",
        ].map((text) => ({ text, at: created_at })),
      },
    });
  });
  await page.goto("/projects/ad/live");
  await page.getByLabel("历史访谈").selectOption("old");
  await expect(page.getByText(/历史回答/)).toBeVisible();
  await page.getByText("查看访谈结果").click();
  await page.getByText("完整记录").click();
  await expect(page.getByText("历史回答")).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByText("下载 Word").click();
  const file = await downloading;
  expect(file.suggestedFilename()).toMatch(/\.docx$/);
  const { readFile } = await import("node:fs/promises");
  const { ZipReader, TextWriter } = await import("@zip.js/zip.js");
  const reader = new ZipReader(
    new Uint8ArrayReader(await readFile(await file.path())),
  );
  const entry = (await reader.getEntries()).find(
    (e) => e.filename === "word/document.xml",
  )!;
  if (entry.directory) throw Error("missing document");
  const xml = await entry.getData(new TextWriter());
  expect(xml).toMatch(
    /AI 主问题 1.*历史回答.*AI 追问 1.*依据是什么？.*依据 A &amp; B.*AI 追问 2.*结果良好.*AI 主问题 2.*第二题回答/s,
  );
  await reader.close();
  await page.goto("/");
  await page.getByText("AD 领导力项目经验萃取").click();
  await page.getByText("完整记录").click();
  await expect(page.getByText("最近回答")).toBeVisible();
});
