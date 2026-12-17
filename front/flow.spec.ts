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
test("保存、恢复并结束真实文字访谈", async ({ page }) => {
  test.skip(
    !process.env.ECHO_TEST_OLLAMA,
    "Requires the running interview model",
  );
  test.setTimeout(720000);
  await page.goto("/projects/ve-bo/materials");
  const z = new ZipWriter(new Uint8ArrayWriter());
  await z.add(
    "word/document.xml",
    new TextReader(
      "<document><body><p><r><t>00:18 需求来自业务。</t></r></p></body></document>",
    ),
  );
  const questions = [1, 2].map((i) => ({
    section: "需求",
    question: "问题" + i,
    source: 1,
  }));
  await page.route("**/api/chat", (route) =>
    route.fulfill({
      json: { message: { content: JSON.stringify({ questions }) } },
    }),
  );
  await page.locator("input").setInputFiles({
    name: "大纲.docx",
    mimeType: "application/octet-stream",
    buffer: Buffer.from(await z.close()),
  });
  await page.getByText("按此大纲开始访谈").click();
  await page.getByText("确认开始").click();
  await page.getByRole("textbox").fill("先核对原始需求");
  await page.getByText("提交回答").click();
  await expect(page.getByText("先核对原始需求")).toBeVisible({
    timeout: 135000,
  });
  await page.reload();
  await expect(page.getByText("先核对原始需求")).toBeVisible({
    timeout: 135000,
  });
  for (const [i, text] of [
    "判断标准",
    "具体案例",
    "问题2",
    "实际效果",
    "后续变化",
  ].entries()) {
    const heading = page.locator(".dialogue h2");
    if (i === 2) await expect(heading).toHaveText("问题2");
    else await expect(heading).toHaveText(/[?？]$/);
    await page.getByRole("textbox").fill("回答" + text);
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
