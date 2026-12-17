import { test, expect } from "@playwright/test";
const wav = process.env.ECHO_TEST_WAV;
test.skip(!wav, "Provide a synthetic Chinese WAV with ECHO_TEST_WAV");
test.use({
  launchOptions: {
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      "--use-file-for-fake-audio-capture=" + wav,
    ],
  },
});
test("主持人面板停止前显示字幕", async ({ page }) => {
  test.setTimeout(100000);
  await page.goto("/projects/ve-bo/interview");
  await page.getByLabel("语音输入").click();
  await expect(page.locator(".caption")).toContainText(/你好|今天|项目|方案/, {
    timeout: 55000,
  });
  await page.getByLabel("停止录音").click();
  await expect(page.getByText("点击说话")).toBeVisible({ timeout: 35000 });
  await expect(page.locator(".caption")).toContainText(/你好|今天|项目|方案/);
});
