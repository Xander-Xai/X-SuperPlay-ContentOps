#!/usr/bin/env node
/**
 * Fail-closed image pre-uploader using the WeChatSync browser extension bridge.
 *
 * Why this exists: `@wechatsync/cli`'s built-in `processLocalImages()` swallows
 * per-image upload failures and leaves relative local paths (e.g. `assets/fig1.png`)
 * inside the article pushed to the platform — causing broken images in drafts.
 *
 * This helper connects to the extension over 127.0.0.1:9527 (or forwards to an
 * existing PRIMARY HTTP API on 127.0.0.1:9528), uploads each local image
 * sequentially with retries, verifies the returned CDN URL, and exits non-zero
 * if ANY image fails.
 *
 * Internal library transport only. Independent CLI invocation is refused
 * before transport. The authoritative formal batch boundary is enforced in
 * Python (`DraftExecutionScope` inside `delivery_gate.py`) before this helper
 * is spawned. In addition this helper requires a per-invocation upload
 * manifest envelope (`contentops.wcs-upload-manifest/v1`, passed in
 * `WCS_UPLOAD_MANIFEST`) that binds the platform, the exact resolved file
 * paths, the SHA-256 of each file's bytes and a short expiry.
 *
 * Trust boundary: that envelope is a structural binding, NOT a cryptographic
 * proof. It closes accidental or unintended direct calls; a same-UID caller
 * who controls this Node process, its environment or its source can edit or
 * re-mint the envelope. Do not describe it as unforgeable.
 */
"use strict";

const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const path = require("path");

const WS_PORT = parseInt(process.env.SYNC_WS_PORT || "9527", 10);
const HTTP_PORT = WS_PORT + 1;
const LOOPBACK = "127.0.0.1";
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

function parseArgs(argv) {
  let platform = "csdn";
  let retries = 3;
  let timeoutMs = 45000;
  const files = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--platform") platform = argv[++i];
    else if (a === "--retries") retries = Math.max(1, parseInt(argv[++i], 10) || 3);
    else if (a === "--timeout") timeoutMs = Math.max(5000, parseInt(argv[++i], 10) || 45000);
    else if (a.startsWith("-")) continue;
    else files.push(a);
  }
  return { platform, retries, timeoutMs, files };
}

function tokensEqual(a, b) {
  const ba = Buffer.from(String(a || ""));
  const bb = Buffer.from(String(b || ""));
  if (ba.length !== bb.length) return false;
  return crypto.timingSafeEqual(ba, bb);
}

const MANIFEST_SCHEMA = "contentops.wcs-upload-manifest/v1";
const MANIFEST_ENV = "WCS_UPLOAD_MANIFEST";
const MANIFEST_MAX_TTL_SECONDS = 3600;
const SHA256_RE = /^[0-9a-f]{64}$/;

// Structural envelope issued per invocation by wcs_bridge.preupload_images.
// A token and stdin JSON alone authorize no upload: the envelope must be
// well-formed, unexpired, for this platform, and name the exact requested
// absolute paths with their expected bytes. Checked before any transport
// dependency is loaded or any network call is made.
//
// This is NOT a cryptographic capability. The authoritative boundary is the
// Python formal batch scope check; a same-UID caller can mint the same
// envelope, so it only closes accidental/unintended direct invocations.
function requireUploadManifest(platform, files) {
  const raw = String(process.env[MANIFEST_ENV] || "").trim();
  if (!raw) throw new Error("FORMAL_DRAFT_AUTHORITY_REQUIRED");
  let manifest;
  try {
    manifest = JSON.parse(raw);
  } catch {
    throw new Error("UPLOAD_MANIFEST_INVALID");
  }
  if (!manifest || typeof manifest !== "object" || Array.isArray(manifest)) {
    throw new Error("UPLOAD_MANIFEST_INVALID");
  }
  if (manifest.schema !== MANIFEST_SCHEMA) throw new Error("UPLOAD_MANIFEST_INVALID");
  const manifestPlatform = typeof manifest.platform === "string" ? manifest.platform : "";
  if (manifestPlatform !== platform) throw new Error("UPLOAD_MANIFEST_PLATFORM_MISMATCH");
  const issuedAt = Number(manifest.issued_at);
  const expiresAt = Number(manifest.expires_at);
  const nowSeconds = Math.floor(Date.now() / 1000);
  if (!Number.isInteger(issuedAt) || !Number.isInteger(expiresAt) || expiresAt <= issuedAt
      || expiresAt - issuedAt > MANIFEST_MAX_TTL_SECONDS || issuedAt > nowSeconds + 60) {
    throw new Error("UPLOAD_MANIFEST_INVALID");
  }
  if (nowSeconds > expiresAt) throw new Error("UPLOAD_MANIFEST_EXPIRED");
  if (!Array.isArray(manifest.files) || manifest.files.length === 0) {
    throw new Error("UPLOAD_MANIFEST_INVALID");
  }
  const entries = [];
  for (const entry of manifest.files) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
      throw new Error("UPLOAD_MANIFEST_INVALID");
    }
    const entryPath = typeof entry.path === "string" ? entry.path : "";
    const entrySha = typeof entry.sha256 === "string" ? entry.sha256 : "";
    if (!entryPath || !path.isAbsolute(entryPath) || path.resolve(entryPath) !== entryPath
        || !SHA256_RE.test(entrySha)) {
      throw new Error("UPLOAD_MANIFEST_INVALID");
    }
    entries.push({ path: entryPath, sha256: entrySha });
  }
  const requested = files.map((file) => path.resolve(file));
  if (requested.length !== entries.length) throw new Error("UPLOAD_MANIFEST_MISMATCH");
  for (let i = 0; i < requested.length; i++) {
    if (requested[i] !== entries[i].path) throw new Error("UPLOAD_MANIFEST_MISMATCH");
  }
  return entries;
}

// Read each manifest-bound file once, verify its SHA-256 against the manifest,
// and keep the verified buffer. The same Buffer is later base64-encoded, so the
// exact bytes that were hashed are the bytes uploaded (no second disk read).
function loadVerifiedPayloads(entries) {
  return entries.map((entry) => {
    let bytes;
    try {
      if (!fs.statSync(entry.path).isFile()) throw new Error("not a file");
      bytes = fs.readFileSync(entry.path);
    } catch {
      throw new Error("UPLOAD_MANIFEST_FILE_MISSING");
    }
    const sha = crypto.createHash("sha256").update(bytes).digest("hex");
    if (sha !== entry.sha256) throw new Error("UPLOAD_MANIFEST_SHA_MISMATCH");
    const ext = path.extname(entry.path).toLowerCase();
    return { path: entry.path, ext, bytes, mimeType: MIME_BY_EXT[ext] || "" };
  });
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

async function upload(parsed) {
  const platform = String(parsed.platform || "").trim().toLowerCase();
  const { retries, timeoutMs, files } = parsed;
  if (!SUPPORTED_UPLOAD_ADAPTERS.has(platform)) {
    console.log(JSON.stringify({ ok: false, platform, error: "BRIDGE_EXPLICIT_SUPPORTED_PLATFORM_REQUIRED", uploads: {} }));
    process.exit(2);
  }
  // Structural envelope + exact byte binding, checked before any transport
  // dependency is loaded, any socket opened or any token read.
  const manifest = requireUploadManifest(platform, files);
  const payloads = loadVerifiedPayloads(manifest);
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
      console.log(JSON.stringify({ ok: false, platform, error: String(err && err.message || err), uploads: {} }));
      process.exit(1);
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
    for (let i = 0; i < payloads.length; i++) {
      const filePath = payloads[i].path;
      const mimeType = payloads[i].mimeType;
      if (!mimeType) {
        failed.push({ file: filePath, error: `UNSUPPORTED_EXT_${payloads[i].ext}` });
        continue;
      }
      // Base64-encode the exact Buffer whose SHA-256 was just verified.
      const imageData = payloads[i].bytes.toString("base64");
      let lastErr = "";
      let uploadedUrl = "";
      for (let attempt = 1; attempt <= retries; attempt++) {
        if (i > 0 || attempt > 1) {
          await sleep(attempt === 1 ? 400 : attempt * 1000);
        }
        try {
          const res = await callUpload(imageData, mimeType);
          const url = res && typeof res.url === "string" ? res.url.trim() : "";
          if (/^https?:\/\//i.test(url)) {
            uploadedUrl = url;
            break;
          }
          lastErr = `INVALID_URL:${JSON.stringify(res).slice(0, 120)}`;
        } catch (err) {
          lastErr = String((err && err.message) || err);
        }
      }
      if (uploadedUrl) {
        uploads[filePath] = uploadedUrl;
      } else {
        failed.push({ file: filePath, error: lastErr || "UPLOAD_FAILED" });
      }
    }
  } finally {
    if (bridge) bridge.close();
  }

  const ok = failed.length === 0;
  console.log(JSON.stringify({ ok, mode, platform, uploads, failed }, null, 2));
  process.exit(ok ? 0 : 1);
}

function fail(err) {
  console.log(JSON.stringify({ ok: false, error: String((err && err.message) || err), uploads: {} }));
  process.exitCode = 1;
}

// Internal stdin channel invoked only by wcs_bridge.preupload_images after the
// Python formal scope check. It still requires the per-invocation upload
// manifest envelope; stdin JSON or a token alone grants no authority.
function _internalStdin() {
  try {
    const args = JSON.parse(fs.readFileSync(0, "utf8"));
    if (!Array.isArray(args) || !args.every((arg) => typeof arg === "string")) {
      throw new Error("BRIDGE_INTERNAL_ARGUMENTS_INVALID");
    }
    return upload(parseArgs(args)).catch(fail);
  } catch (err) {
    fail(err);
  }
}

// Intentionally no `module.exports`: the helper exposes no callable upload
// function, so `require('./scripts/wcs_upload_images.cjs')._uploadFromStdin`
// is undefined. The only supported entry is the internal stdin channel below.
if (require.main === module) {
  const argv = process.argv.slice(2);
  if (argv.length === 1 && argv[0] === "--internal-stdin") {
    _internalStdin();
  } else {
    // Any standalone invocation is refused before transport dependency, local
    // file read, token access or bridge connection.
    let platform = "";
    try { platform = String(parseArgs(argv).platform || "").trim().toLowerCase(); }
    catch (_) { /* malformed standalone commands are refused as well */ }
    console.log(JSON.stringify({ ok: false, platform, error: "FORMAL_DRAFT_AUTHORITY_REQUIRED", uploads: {} }));
    process.exitCode = 2;
  }
}
