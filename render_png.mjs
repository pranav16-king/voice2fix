import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { openBrowser } = require(path.resolve("D:/hackfusion 4/swag-explainer/node_modules/@remotion/renderer"));

const htmlUrl = process.argv[2] || "file:///C:/Users/Prana/.gemini/antigravity/brain/71be84e6-4561-466f-945d-2d7d22cf2dd3/scratch/preview_drawio.html";
const outPng = process.argv[3] || "D:/hackfusion 4/master-end-to-end-flow.png";
const width = Number(process.argv[4] || 4080);
const height = Number(process.argv[5] || 1920);
const transparent = process.argv[6] !== "opaque";

const browser = await openBrowser("chrome-headless-shell", {
  enableMultiProcessOnLinux: false,
  browserExecutable: "D:/hackfusion 4/swag-explainer/node_modules/.remotion/chrome-headless-shell/win64/chrome-headless-shell-win64/chrome-headless-shell.exe",
});
try {
  const page = await browser.newPage({ logLevel: "warn", indent: false, pageIndex: 0 });
  const cdp = page._client();
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: false,
  });
  if (transparent) {
    await cdp.send("Emulation.setDefaultBackgroundColorOverride", {
      color: { r: 0, g: 0, b: 0, a: 0 },
    });
  }
  await page.goto({ url: htmlUrl, waitUntil: "load" });
  const res = await cdp.send("Page.captureScreenshot", { format: "png" });
  const b64 = (res.value && res.value.data) || res.data;
  fs.writeFileSync(outPng, Buffer.from(b64, "base64"));
  console.log("Captured", outPng, fs.statSync(outPng).size, "bytes", transparent ? "(transparent)" : "(opaque)");
} finally {
  await browser.close({ silent: true });
}
