#!/usr/bin/env node
/**
 * Fail-closed image pre-uploader using the WeChatSync browser extension bridge.
 *
 * Why this exists: `@wechatsync/cli`'s built-in `processLocalImages()` swallows
 * per-image upload failures and leaves relative local paths (e.g. `assets/fig1.png`)
 * inside the article pushed to the platform — causing broken images in drafts.
 *
 * This helper connects to the extension over 127.0.0.1:9527 (or forwards to an
 * existing PRIMARY HTTP API on 127.0.0.1:9528), uploads the exact reviewed
 * image bytes supplied by the Python bridge, verifies the returned CDN URL, and
 * exits non-zero if ANY image fails.
 *
 * Internal batch transport only. The Python bridge reads the current reviewed
 * bytes and invokes this file with `--internal-batch-stdin` while holding the
 * exclusive formal batch scope; the helper independently checks that live scope
 * attestation and every byte digest before touching the token, the bridge or
 * any network endpoint. Standalone CLI commands and library imports are refused.
 * Images are attempted in order, at most once each; the batch stops at the
 * first failure and an ambiguous outcome is reported, never retried.
 */
"use strict";

const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const path = require("path");

const WS_PORT = parseInt(process.env.SYNC_WS_PORT || "9527", 10);
const HTTP_PORT = WS_PORT + 1;
const LOOPBACK = "127.0.0.1";
const INTERNAL_ARG = "--internal-batch-stdin";
const PAYLOAD_SCHEMA = "contentops.wcs-upload-batch/v1";
const SCOPE_SCHEMA = "contentops.formal-draft-scope/v1";
const SCOPE_ATTESTATION = "active-scope.json";
const MIME_BY_EXT = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".bmp": "image/bmp",
};

const cliNodeModules = path.resolve(__dirname, "..", ".runtime", "multichannel-tools", "node_modules");
let WebSocketServer;
const SUPPORTED_UPLOAD_ADAPTERS = new Set(["zhihu", "csdn", "toutiao", "weibo", "weixin"]);
const SCOPE_PLATFORM = { weixin: "wechat_article" };

function tokensEqual(a, b) {
  const ba = Buffer.from(String(a || ""));
  const bb = Buffer.from(String(b || ""));
  if (ba.length !== bb.length) return false;
  return crypto.timingSafeEqual(ba, bb);
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function httpPostRequest(token, method, params, timeoutMs) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify({ method, params });
    const req = http.request(
      {
        host: LOOPBACK,
        port: HTTP_PORT,
        path: "/request",
        method: "POST",
        timeout: timeoutMs,
        headers: {
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(payload),
          "x-wechatsync-token": token,
        },
      },
      (res) => {
        let body = "";
        res.on("data", (c) => (body += c));
        res.on("end", () => {
          try {
            const parsed = JSON.parse(body);
            if (res.statusCode >= 200 && res.statusCode < 300 && !parsed.error) {
              resolve(parsed.result);
            } else {
              reject(new Error(parsed.error || `HTTP_${res.statusCode}`));
            }
          } catch (e) {
            reject(new Error(`BAD_HTTP_RESPONSE_${res.statusCode}`));
          }
        });
      }
    );
    req.on("error", reject);
    req.on("timeout", () => req.destroy(new Error("HTTP_TIMEOUT")));
    req.write(payload);
    req.end();
  });
}

function startWsBridge(expectedToken, timeoutMs) {
  return new Promise((resolve, reject) => {
    let client = null;
    let seq = 1;
    const pending = new Map();
    const waiters = [];
    const wss = new WebSocketServer({ host: LOOPBACK, port: WS_PORT });

    wss.on("error", (err) => reject(err));
    wss.on("listening", () => {
      resolve({
        async waitConnected() {
          if (client && client.readyState === 1) return;
          await new Promise((res, rej) => {
            const timer = setTimeout(() => rej(new Error("EXTENSION_OFFLINE")), timeoutMs);
            waiters.push({ res: () => { clearTimeout(timer); res(); }, rej });
          });
        },
        request(method, params) {
          return new Promise((res, rej) => {
            if (!client || client.readyState !== 1) return rej(new Error("EXTENSION_OFFLINE"));
            const id = String(seq++);
            const timer = setTimeout(() => {
              pending.delete(id);
              rej(new Error(`UPLOAD_TIMEOUT_${method}`));
            }, timeoutMs);
            pending.set(id, { res, rej, timer });
            client.send(JSON.stringify({ id, method, token: expectedToken, params }));
          });
        },
        close() {
          for (const [, p] of pending) clearTimeout(p.timer);
          pending.clear();
          try { if (client) client.close(); } catch {}
          try { wss.close(); } catch {}
        },
      });
    });

    wss.on("connection", (ws, req) => {
      const origin = req.headers.origin || "";
      const isLegacyExt = origin.startsWith("chrome-extension://");
      let authed = false;
      let legacyTimer = null;

      const accept = () => {
        if (authed) return;
        authed = true;
        if (legacyTimer) clearTimeout(legacyTimer);
        client = ws;
        while (waiters.length) waiters.shift().res();
      };

      if (!expectedToken && isLegacyExt) accept();
      else if (expectedToken && isLegacyExt) {
        legacyTimer = setTimeout(() => { if (!authed && ws.readyState === 1) accept(); }, 300);
      }

      ws.on("message", (buf) => {
        let msg;
        try { msg = JSON.parse(buf.toString()); } catch { return; }
        if (!authed) {
          if (msg && msg.method === "auth") {
            if (!expectedToken || tokensEqual(msg.token, expectedToken)) {
              accept();
              ws.send(JSON.stringify({ id: msg.id, result: { ok: true } }));
            } else {
              ws.close(1008, "Invalid token");
            }
          }
          return;
        }
        const entry = msg && msg.id != null ? pending.get(String(msg.id)) : null;
        if (!entry) return;
        pending.delete(String(msg.id));
        clearTimeout(entry.timer);
        if (msg.error) entry.rej(new Error(typeof msg.error === "string" ? msg.error : JSON.stringify(msg.error)));
        else entry.res(msg.result);
      });

      ws.on("close", () => {
        if (legacyTimer) clearTimeout(legacyTimer);
        if (client === ws) client = null;
      });
    });
  });
}

function emitFailure(platform, error) {
  console.log(JSON.stringify({ ok: false, platform: String(platform || ""), error: String(error || ""), uploads: {} }));
}

function refuse(platform, code) {
  // Refusal happens before token access, bridge setup, or any network call.
  emitFailure(platform, code);
  process.exitCode = 2;
}

function readFormalScope() {
  const root = path.resolve(__dirname, "..");
  const runtime = path.join(root, ".runtime");
  const lock = path.join(runtime, "graphic-batch-execution.lock");
  try {
    const runtimeStat = fs.lstatSync(runtime);
    if (runtimeStat.isSymbolicLink() || !runtimeStat.isDirectory()) return null;
    const lockStat = fs.lstatSync(lock);
    if (lockStat.isSymbolicLink() || !lockStat.isDirectory()) return null;
    const scopePath = path.join(lock, SCOPE_ATTESTATION);
    const scopeStat = fs.lstatSync(scopePath);
    if (scopeStat.isSymbolicLink() || !scopeStat.isFile()) return null;
    const doc = JSON.parse(fs.readFileSync(scopePath, "utf8"));
    if (!doc || typeof doc !== "object" || Array.isArray(doc)
        || doc.schema !== SCOPE_SCHEMA
        || typeof doc.platform !== "string" || !doc.platform
        || typeof doc.project !== "string" || !doc.project
        || !Number.isInteger(doc.pid) || doc.pid <= 0 || doc.pid !== process.ppid
        || typeof doc.nonce_sha256 !== "string" || !/^[0-9a-f]{64}$/.test(doc.nonce_sha256)
        || !doc.visual_sha256 || typeof doc.visual_sha256 !== "object" || Array.isArray(doc.visual_sha256)) {
      return null;
    }
    return doc;
  } catch (_) {
    return null;
  }
}

function cleanRef(ref) {
  if (typeof ref !== "string" || !ref || ref.includes("\\") || ref.includes("\0")) return false;
  if (path.posix.isAbsolute(ref) || path.win32.isAbsolute(ref)) return false;
  return ref.split("/").every((part) => part && part !== "." && part !== "..");
}

function validatePayload(doc, scope) {
  const invalid = (code, platform = "") => ({ error: code, platform });
  if (!doc || typeof doc !== "object" || Array.isArray(doc) || doc.schema !== PAYLOAD_SCHEMA) {
    return invalid("BRIDGE_INTERNAL_ARGUMENTS_INVALID");
  }
  const platform = String(doc.platform || "").trim().toLowerCase();
  if (!SUPPORTED_UPLOAD_ADAPTERS.has(platform)) {
    return invalid("BRIDGE_EXPLICIT_SUPPORTED_PLATFORM_REQUIRED", platform);
  }
  const expectedScope = SCOPE_PLATFORM[platform] || platform;
  if (doc.scope_platform !== expectedScope || scope.platform !== expectedScope || doc.project !== scope.project) {
    return invalid("FORMAL_DRAFT_AUTHORITY_REQUIRED", platform);
  }
  if (typeof doc.scope_nonce !== "string" || !/^[0-9a-f]{64}$/.test(doc.scope_nonce)
      || crypto.createHash("sha256").update(doc.scope_nonce).digest("hex") !== scope.nonce_sha256) {
    return invalid("FORMAL_DRAFT_AUTHORITY_REQUIRED", platform);
  }
  if (!Array.isArray(doc.images) || !doc.images.length) {
    return invalid("BRIDGE_INTERNAL_ARGUMENTS_INVALID", platform);
  }
  const images = [];
  const seen = new Set();
  for (const item of doc.images) {
    if (!item || typeof item !== "object" || Array.isArray(item)) {
      return invalid("BRIDGE_INTERNAL_ARGUMENTS_INVALID", platform);
    }
    const ref = item.ref;
    if (!cleanRef(ref) || seen.has(ref)
        || !Object.prototype.hasOwnProperty.call(scope.visual_sha256, ref)) {
      return invalid("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT", platform);
    }
    const approved = scope.visual_sha256[ref];
    if (typeof approved !== "string" || !/^[0-9a-f]{64}$/.test(approved) || item.sha256 !== approved) {
      return invalid("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT", platform);
    }
    if (typeof item.data !== "string" || !/^[A-Za-z0-9+/]*={0,2}$/.test(item.data) || item.data.length % 4 !== 0) {
      return invalid("BRIDGE_INTERNAL_ARGUMENTS_INVALID", platform);
    }
    const bytes = Buffer.from(item.data, "base64");
    if (bytes.toString("base64") !== item.data) {
      return invalid("BRIDGE_INTERNAL_ARGUMENTS_INVALID", platform);
    }
    const digest = crypto.createHash("sha256").update(bytes).digest("hex");
    if (digest !== approved) {
      return invalid("FORMAL_DRAFT_FILE_NOT_CURRENT_REVIEWED_ARTIFACT", platform);
    }
    const ext = path.posix.extname(ref).toLowerCase();
    const mimeType = MIME_BY_EXT[ext];
    if (!mimeType) return invalid(`UNSUPPORTED_EXT_${ext}`, platform);
    seen.add(ref);
    images.push({ ref, bytes, mimeType });
  }
  return { platform, images, error: "" };
}

async function upload({ platform, images, timeoutMs }) {
  ({ WebSocketServer } = require(path.join(cliNodeModules, "ws")));
  const token = (process.env.WECHATSYNC_TOKEN || "").trim();

  let mode = "primary";
  let bridge = null;
  try {
    bridge = await startWsBridge(token, timeoutMs);
    await bridge.waitConnected();
  } catch (err) {
    if (err && err.code === "EADDRINUSE") {
      mode = "secondary";
    } else {
      if (bridge) bridge.close();
      emitFailure(platform, String((err && err.message) || err));
      process.exitCode = 1;
      return;
    }
  }

  const uploads = {};
  const failed = [];
  const callUpload = async (imageData, mimeType) => {
    if (mode === "secondary") {
      return httpPostRequest(token, "uploadImage", { imageData, mimeType, platform }, timeoutMs);
    }
    return bridge.request("uploadImage", { imageData, mimeType, platform });
  };

  try {
    for (let i = 0; i < images.length; i++) {
      if (i > 0) await sleep(400);
      const image = images[i];
      let lastErr = "";
      let uploadedUrl = "";
      // Exactly one attempt per attempted image. Any failure stops the batch;
      // an ambiguous timeout is reported for reconciliation, never retried.
      try {
        const res = await callUpload(image.bytes.toString("base64"), image.mimeType);
        const url = res && typeof res.url === "string" ? res.url.trim() : "";
        if (/^https?:\/\//i.test(url)) {
          uploadedUrl = url;
        } else {
          lastErr = `INVALID_URL:${JSON.stringify(res).slice(0, 120)}`;
        }
      } catch (err) {
        lastErr = String((err && err.message) || err);
        if (/^UPLOAD_TIMEOUT_|^HTTP_TIMEOUT$/.test(lastErr)) {
          lastErr = `UPLOAD_OUTCOME_UNKNOWN:${lastErr}`;
        }
      }
      if (uploadedUrl) {
        uploads[image.ref] = uploadedUrl;
      } else {
        failed.push({ ref: image.ref, error: lastErr || "UPLOAD_FAILED" });
        break;
      }
    }
  } finally {
    if (bridge) bridge.close();
  }

  const ok = failed.length === 0 && Object.keys(uploads).length === images.length;
  console.log(JSON.stringify({ ok, mode, platform, uploads, failed }, null, 2));
  process.exit(ok ? 0 : 1);
}

function runInternalBatch() {
  const scope = readFormalScope();
  if (!scope) {
    refuse("", "FORMAL_DRAFT_AUTHORITY_REQUIRED");
    return;
  }
  let doc;
  try {
    doc = JSON.parse(fs.readFileSync(0, "utf8"));
  } catch (_) {
    refuse("", "BRIDGE_INTERNAL_ARGUMENTS_INVALID");
    return;
  }
  const checked = validatePayload(doc, scope);
  if (checked.error) {
    refuse(checked.platform || "", checked.error);
    return;
  }
  const timeoutMs = Math.max(5000, parseInt(doc.timeout_ms, 10) || 45000);
  upload({ platform: checked.platform, images: checked.images, timeoutMs }).catch((err) => {
    emitFailure(checked.platform, String((err && err.message) || err));
    process.exitCode = 1;
  });
}

// The module intentionally exports no upload helper. A normal CLI invocation
// must carry `--internal-batch-stdin` and match the live formal scope
// attestation written by the Python gate inside the exclusive batch lock.
module.exports = Object.freeze({});

if (require.main === module) {
  const args = process.argv.slice(2);
  if (args.length === 1 && args[0] === INTERNAL_ARG) {
    runInternalBatch();
  } else {
    refuse("", "FORMAL_DRAFT_AUTHORITY_REQUIRED");
  }
}
