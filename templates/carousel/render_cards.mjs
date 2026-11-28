#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";

const require = createRequire(import.meta.url);

function findPlaywrightModule() {
  const candidates = [];
  if (process.env.CONTENTOPS_PLAYWRIGHT_JS) {
    candidates.push(process.env.CONTENTOPS_PLAYWRIGHT_JS);
  }
  if (process.env.NODE_PATH) {
    for (const seg of process.env.NODE_PATH.split(path.delimiter)) {
      if (seg) candidates.push(path.join(seg, "playwright"));
    }
  }
  try {
    return require("playwright");
  } catch {
    // Fall back to explicit env/NODE_PATH or dynamically resolved global npm root.
  }
  for (const cand of candidates) {
    if (fs.existsSync(cand)) {
      return require(cand);
    }
  }
  const globalRoots = [];
  for (const prefixEnv of [process.env.NPM_CONFIG_PREFIX, process.env.npm_config_prefix]) {
    if (prefixEnv) {
      globalRoots.push(path.join(prefixEnv, "node_modules"), prefixEnv);
    }
  }
  if (process.env.APPDATA) {
    globalRoots.push(path.join(process.env.APPDATA, "npm", "node_modules"));
  }
  try {
    const out = process.platform === "win32"
      ? execFileSync("cmd.exe", ["/c", "npm", "root", "-g"], { encoding: "utf-8", timeout: 5000 })
      : execFileSync("npm", ["root", "-g"], { encoding: "utf-8", timeout: 5000 });
    const detected = (out || "").trim().split(/\r?\n/).filter(Boolean).pop();
    if (detected) globalRoots.unshift(detected);
  } catch {
    // Ignore global npm probe failure and let require fail clearly below.
  }
  for (const globalRoot of globalRoots) {
    for (const rel of [
      path.join(globalRoot, "playwright"),
      path.join(globalRoot, "playwright-cli", "node_modules", "playwright"),
    ]) {
      if (fs.existsSync(rel)) {
        return require(rel);
      }
    }
  }
  return require("playwright");
}

function findCachedChromium() {
  const explicit = process.env.CONTENTOPS_CHROMIUM_PATH;
  if (explicit && fs.existsSync(explicit)) return explicit;
  const localAppData = process.env.LOCALAPPDATA || "";
  if (localAppData) {
    const pwRoot = path.join(localAppData, "ms-playwright");
    if (fs.existsSync(pwRoot)) {
      const dirs = fs.readdirSync(pwRoot).filter((d) => d.startsWith("chromium-")).sort().reverse();
      for (const d of dirs) {
        const winExe = path.join(pwRoot, d, "chrome-win64", "chrome.exe");
        if (fs.existsSync(winExe)) return winExe;
        const linExe = path.join(pwRoot, d, "chrome-linux", "chrome");
        if (fs.existsSync(linExe)) return linExe;
      }
    }
  }
  return undefined;
}

function parseArgs(argv) {
  const opts = {};
  for (let i = 2; i < argv.length; i++) {
    const key = argv[i];
    if (!key.startsWith("--")) continue;
    const name = key.slice(2);
    const val = argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[++i] : "true";
    opts[name] = val;
  }
  return opts;
}

async function main() {
  const args = parseArgs(process.argv);
  const htmlPath = path.resolve(args.html || "");
  const outDir = path.resolve(args["out-dir"] || "");
  const width = Number(args.width || 1080);
  const height = Number(args.height || 1440);
  const prefix = String(args.prefix || "card");

  if (!fs.existsSync(htmlPath)) {
    console.error(JSON.stringify({ ok: false, error: `HTML not found: ${htmlPath}` }));
    process.exit(4);
  }
  fs.mkdirSync(outDir, { recursive: true });

  const { chromium } = findPlaywrightModule();
  const executablePath = findCachedChromium();
  const browser = await chromium.launch({
    ...(executablePath ? { executablePath } : {}),
    headless: true,
    args: ["--no-sandbox", "--disable-gpu"],
  });

  try {
    const page = await browser.newPage({
      viewport: { width, height },
      deviceScaleFactor: 1,
    });
    await page.goto(pathToFileURL(htmlPath).href, { waitUntil: "load", timeout: 60000 });
    await page.evaluate(async () => {
      if (document.fonts && document.fonts.ready) {
        await document.fonts.ready;
      }
      const imgs = Array.from(document.querySelectorAll("img"));
      await Promise.all(
        imgs.map((img) =>
          img.complete
            ? Promise.resolve()
            : new Promise((res) => {
                img.onload = res;
                img.onerror = res;
              })
        )
      );
    });

    const checks = await page.evaluate(() => {
      const rawData = document.getElementById("cards-data")?.textContent?.trim() || "{}";
      let doc = {};
      try { doc = JSON.parse(rawData); } catch { doc = {}; }
      const overflowCfg = (doc.design_tokens && doc.design_tokens.overflow) || {};
      const fontSteps = Array.isArray(overflowCfg.font_scale_steps) && overflowCfg.font_scale_steps.length
        ? overflowCfg.font_scale_steps : [1.0, 0.94, 0.88, 0.82];
      const lhSteps = Array.isArray(overflowCfg.line_height_steps) && overflowCfg.line_height_steps.length
        ? overflowCfg.line_height_steps : [1.0, 0.95, 0.90];
      const minBodyFontPx = Number(overflowCfg.min_body_font_px || 22);

      function measureCard(card, idx) {
        const cardRect = card.getBoundingClientRect();
        const overflowH = card.scrollHeight > card.clientHeight + 1;
        const overflowW = card.scrollWidth > card.clientWidth + 1;
        const clippedChildren = [];
        let maxOverflowPx = Math.max(
          0,
          card.scrollHeight - card.clientHeight,
          card.scrollWidth - card.clientWidth
        );

        const bodyEl = card.querySelector(".card-body");
        let bodyFontTooSmall = false;
        const bodySample = card.querySelector(".lead-text, .lead, .point-body, .point-b, .check-text, .flow-desc");
        if (bodySample) {
          const fsPx = parseFloat(window.getComputedStyle(bodySample).fontSize || "24");
          if (fsPx < minBodyFontPx - 0.5) {
            bodyFontTooSmall = true;
          }
        }

        if (bodyEl && bodyEl.scrollHeight > bodyEl.clientHeight + 2) {
          const diff = Math.round(bodyEl.scrollHeight - bodyEl.clientHeight);
          maxOverflowPx = Math.max(maxOverflowPx, diff);
          clippedChildren.push({
            tag: bodyEl.tagName,
            className: bodyEl.className,
            reason: "body_scroll_overflow",
            overflowPx: diff,
          });
        }

        const textNodes = card.querySelectorAll("h1,h2,h3,p,li,div,span");
        for (const el of textNodes) {
          const cs = window.getComputedStyle(el);
          const clippedContainer = cs.overflowY !== "visible"
            || el.classList.contains("card-body")
            || el.classList.contains("points-list")
            || el.classList.contains("points-grid")
            || el.classList.contains("checklist-list")
            || el.classList.contains("flow-steps");
          if (clippedContainer && el.scrollHeight > el.clientHeight + 2 && el.clientHeight > 0) {
            const diff = Math.round(el.scrollHeight - el.clientHeight);
            maxOverflowPx = Math.max(maxOverflowPx, diff);
            clippedChildren.push({
              tag: el.tagName,
              className: el.className,
              scrollHeight: el.scrollHeight,
              clientHeight: el.clientHeight,
              overflowPx: diff,
              text: (el.textContent || "").trim().slice(0, 48),
            });
          }
          const r = el.getBoundingClientRect();
          if (r.height > 0 && r.bottom > cardRect.bottom - 4) {
            const diff = Math.round(r.bottom - (cardRect.bottom - 4));
            maxOverflowPx = Math.max(maxOverflowPx, diff);
            clippedChildren.push({
              tag: el.tagName,
              className: el.className,
              reason: "exceeds_card_bottom",
              bottomDiffPx: diff,
              text: (el.textContent || "").trim().slice(0, 48),
            });
          }
        }

        const cardText = (bodyEl ? bodyEl.textContent : card.textContent) || "";
        const charCount = cardText.replace(/\s+/g, "").length;
        const passed = !overflowW && !overflowH && clippedChildren.length === 0 && !bodyFontTooSmall;
        const suggestedTrimChars = passed
          ? 0
          : Math.max(10, Math.ceil((maxOverflowPx / Math.max(400, card.clientHeight)) * Math.max(40, charCount) * 1.35));
        return {
          page_index: idx,
          card_number: idx + 1,
          type: card.getAttribute("data-page-type") || "",
          scrollWidth: card.scrollWidth,
          clientWidth: card.clientWidth,
          scrollHeight: card.scrollHeight,
          clientHeight: card.clientHeight,
          overflowW,
          overflowH,
          overflow_px: Math.round(maxOverflowPx),
          suggested_char_reduction: suggestedTrimChars,
          clippedChildren,
          passed,
        };
      }

      const cards = Array.from(document.querySelectorAll(".card"));
      return cards.map((card, idx) => {
        let res = measureCard(card, idx);
        let autoFit = { applied: false, step: 0, font_scale: 1.0, line_height_scale: 1.0 };
        if (!res.passed) {
          const maxSteps = Math.max(fontSteps.length, lhSteps.length);
          for (let step = 1; step < maxSteps; step++) {
            const fsScale = Number(fontSteps[Math.min(step, fontSteps.length - 1)] || 0.85);
            const lhScale = Number(lhSteps[Math.min(step, lhSteps.length - 1)] || 0.92);
            card.style.setProperty("--card-font-scale", String(fsScale));
            card.style.setProperty("--card-lh-scale", String(lhScale));
            void card.offsetHeight;
            const probe = measureCard(card, idx);
            if (probe.passed) {
              res = probe;
              autoFit = { applied: true, step, font_scale: fsScale, line_height_scale: lhScale };
              break;
            }
            res = probe;
          }
        }
        return {
          ...res,
          auto_fit: autoFit,
          message: res.passed
            ? null
            : `第${idx + 1}张卡(${res.type})超出 ${res.overflow_px}px（已降级至可读下限），建议精简约 ${res.suggested_char_reduction} 字`,
        };
      });
    });

    const failed = checks.filter((c) => !c.passed);
    if (checks.length === 0) {
      console.error(JSON.stringify({ ok: false, state: "NO_CARDS_FOUND", checks }));
      process.exit(4);
    }
    if (failed.length > 0) {
      console.error(JSON.stringify({
        ok: false,
        state: "DOM_OVERFLOW_DETECTED",
        summary: failed.map((f) => f.message).join("；"),
        failed,
        checks,
      }, null, 2));
      process.exit(4);
    }

    const rendered = [];
    const locators = page.locator(".card");
    for (let i = 0; i < checks.length; i++) {
      const filename = `${prefix}-${String(i + 1).padStart(2, "0")}.png`;
      const target = path.join(outDir, filename);
      await locators.nth(i).screenshot({ path: target });
      rendered.push({
        page_index: i,
        type: checks[i].type,
        path: target,
        width,
        height,
        overflow_check: checks[i],
      });
    }

    console.log(JSON.stringify({
      ok: true,
      executablePath: executablePath || "default",
      width,
      height,
      card_count: rendered.length,
      overflow_checks: checks,
      cards: rendered,
    }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch((err) => {
  console.error(JSON.stringify({ ok: false, state: "PLAYWRIGHT_ERROR", detail: String(err) }));
  process.exit(4);
});
