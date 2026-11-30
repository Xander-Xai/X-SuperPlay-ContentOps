(function () {
  var doc = __CARDS_JSON__;
  var root = document.getElementById("deck");
  var dims = doc.dimensions || { width: 1080, height: 1440 };
  var aspect = doc.aspect || "3:4";
  document.documentElement.style.setProperty("--card-w", dims.width + "px");
  document.documentElement.style.setProperty("--card-h", dims.height + "px");

  var NUM_TOKEN_RE = /([+-]?\d+(?:\.\d+)?(?:\s*[–—\-~±]\s*[+-]?\d+(?:\.\d+)?)?\s*(?:ms|LUFS|dB|Hz|kHz|FPS|fps|s|%|倍|x|字\/秒|条|步)?|BT\.\d+|bt709\/tv|<=?\s*\d+(?:\.\d+)?|>=?\s*\d+(?:\.\d+)?)/g;

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatRichText(text, highlightNums) {
    var raw = String(text == null ? "" : text);
    var out = "";
    var last = 0;
    NUM_TOKEN_RE.lastIndex = 0;
    var m;
    while ((m = NUM_TOKEN_RE.exec(raw)) !== null) {
      if (m.index > last) {
        out += escHtml(raw.slice(last, m.index));
      }
      var cls = highlightNums ? "num-hl" : "atomic-token";
      out += '<span class="' + cls + '">' + escHtml(m[0]) + "</span>";
      last = m.index + m[0].length;
    }
    if (last < raw.length) {
      out += escHtml(raw.slice(last));
    }
    return out;
  }

  function extractRealAnchors(pages) {
    var anchors = [];
    var seen = {};
    (pages || []).forEach(function (p) {
      var pool = [];
      if (p.type === "flow") {
        (p.steps || []).forEach(function (s, idx) {
          pool.push({ kicker: s.badge || ("STEP 0" + (idx + 1)), label: s.title || "", text: s.desc || "" });
        });
      } else if (p.type === "checklist") {
        (p.items || []).forEach(function (it) {
          pool.push({ kicker: it.pitfall ? "避坑阈值" : "硬指标", label: it.title || "", text: (it.title || "") + " " + (it.body || "") });
        });
      } else if (p.type === "compare") {
        (p.right_points || []).forEach(function (t) { pool.push({ kicker: "治理后实测", label: t, text: t }); });
        (p.left_points || []).forEach(function (t) { pool.push({ kicker: "治理前痛点", label: t, text: t }); });
      } else if (p.type === "points") {
        (p.points || []).forEach(function (t) { pool.push({ kicker: p.tag || "要点", label: t, text: t }); });
      }
      pool.forEach(function (item) {
        if (anchors.length >= 3) return;
        NUM_TOKEN_RE.lastIndex = 0;
        var m = NUM_TOKEN_RE.exec(String(item.text || ""));
        if (m && m[0].length >= 2 && !seen[m[0]]) {
          seen[m[0]] = true;
          var cleanDesc = String(item.label || item.text || "")
            .replace(m[0], "")
            .replace(/^[：:、,\s+]+|[：:、,\s+]+$/g, "")
            .replace(/\s+[+]\s*$/, "");
          if (!cleanDesc) cleanDesc = String(item.text || "");
          if (cleanDesc.length > 20) {
            var parts = cleanDesc.split(/[，,、；;+]/).map(function (s) { return s.trim(); }).filter(Boolean);
            cleanDesc = (parts[0] && parts[0].length <= 20) ? parts[0] : cleanDesc.slice(0, 18);
          }
          anchors.push({
            kicker: String(item.kicker || "实测指标").slice(0, 12),
            metric: m[0],
            caption: cleanDesc,
          });
        }
      });
    });
    if (anchors.length === 0) {
      (pages || []).slice(1, 4).forEach(function (p, i) {
        anchors.push({
          kicker: p.tag || ("核心卡片 0" + (i + 2)),
          metric: "0" + (i + 2),
          caption: String(p.title || p.quote || p.conflict || "").slice(0, 20),
        });
      });
    }
    return anchors.slice(0, 3);
  }

  var pages = Array.isArray(doc.pages) ? doc.pages : [];
  var total = pages.length;
  var realAnchors = extractRealAnchors(pages);

  function renderDots(activeIdx) {
    var dots = [];
    for (var i = 0; i < total; i++) {
      dots.push('<span class="f-dot' + (i === activeIdx ? " is-active" : "") + '"></span>');
    }
    return '<div class="footer-dots">' + dots.join("") + "</div>";
  }

  function renderBody(page) {
    var t = page.type || "points";
    if (t === "cover") {
      var anchorsHtml = realAnchors.length
        ? '<div class="cover-anchors">' +
          realAnchors
            .map(function (a) {
              return (
                '<div class="anchor-tile">' +
                '<div class="anchor-kicker">' + escHtml(a.kicker) + "</div>" +
                '<div class="anchor-metric">' + escHtml(a.metric) + "</div>" +
                '<div class="anchor-caption">' + escHtml(a.caption) + "</div>" +
                "</div>"
              );
            })
            .join("") +
          "</div>"
        : "";
      var takeawayText = page.conflict || page.formula || "";
      var takeawayHtml = takeawayText
        ? '<div class="cover-takeaway">' +
          '<span class="takeaway-badge">核心结论</span>' +
          '<div class="takeaway-text">' + formatRichText(takeawayText, true) + "</div>" +
          "</div>"
        : "";
      return (
        '<div class="cover-hero">' +
        '<h1 class="cover-title">' + formatRichText(page.title || "", true) + "</h1>" +
        '<div class="cover-accent-rule"></div>' +
        (page.subtitle
          ? '<div class="cover-lead-card"><p class="lead-text">' + formatRichText(page.subtitle, false) + "</p></div>"
          : "") +
        "</div>" +
        anchorsHtml +
        takeawayHtml
      );
    }

    if (t === "hook") {
      return (
        '<div class="surface-panel hook-panel">' +
        '<div class="hook-conflict">' + formatRichText(page.conflict || "", true) + "</div>" +
        '<p class="lead-text">' + formatRichText(page.statement || "", false) + "</p>" +
        (page.callout
          ? '<div class="cover-takeaway"><span class="takeaway-badge">判断</span><div class="takeaway-text">' +
            formatRichText(page.callout, true) +
            "</div></div>"
          : "") +
        "</div>"
      );
    }

    if (t === "compare") {
      var leftIsProblem = (page.left_tone || "problem") === "problem";
      var leftCls = leftIsProblem ? "is-problem" : "is-pass";
      var leftIcon = leftIsProblem ? "✕" : "✓";
      return (
        '<h2 class="section-title">' + formatRichText(page.title || "", true) + "</h2>" +
        '<div class="compare-grid">' +
        '<div class="compare-col ' + leftCls + '">' +
        '<div class="compare-col-head"><span class="col-badge">' + leftIcon + " " + escHtml(page.left_title || "对比 A") + "</span></div>" +
        '<div class="compare-rows">' +
        (page.left_points || [])
          .map(function (pt) {
            return (
              '<div class="compare-item">' +
              '<span class="cmp-icon">' + leftIcon + "</span>" +
              '<div class="point-b">' + formatRichText(pt, false) + "</div>" +
              "</div>"
            );
          })
          .join("") +
        "</div>" +
        "</div>" +
        '<div class="compare-col is-pass">' +
        '<div class="compare-col-head"><span class="col-badge">✓ ' + escHtml(page.right_title || "对比 B") + "</span></div>" +
        '<div class="compare-rows">' +
        (page.right_points || [])
          .map(function (pt) {
            return (
              '<div class="compare-item">' +
              '<span class="cmp-icon">✓</span>' +
              '<div class="point-b">' + formatRichText(pt, true) + "</div>" +
              "</div>"
            );
          })
          .join("") +
        "</div>" +
        "</div>" +
        "</div>"
      );
    }

    if (t === "flow") {
      return (
        '<div><h2 class="section-title">' + formatRichText(page.title || "", true) + "</h2>" +
        (page.summary ? '<p class="section-sub" style="margin-top:8px;">' + formatRichText(page.summary, false) + "</p>" : "") +
        "</div>" +
        '<div class="flow-list">' +
        (page.steps || [])
          .map(function (st, idx) {
            var numStr = "0" + (idx + 1);
            var badgeStr = st.badge || ("STEP " + numStr);
            return (
              '<div class="flow-card">' +
              '<div class="flow-step-col">' +
              '<span class="flow-num">' + escHtml(numStr) + "</span>" +
              '<span class="flow-badge">' + escHtml(badgeStr) + "</span>" +
              "</div>" +
              "<div>" +
              '<div class="flow-title">' + formatRichText(st.title || "", true) + "</div>" +
              '<div class="flow-desc">' + formatRichText(st.desc || "", true) + "</div>" +
              "</div>" +
              "</div>"
            );
          })
          .join("") +
        "</div>"
      );
    }

    if (t === "checklist") {
      return (
        '<div><h2 class="section-title">' + formatRichText(page.title || "", true) + "</h2>" +
        (page.summary ? '<p class="section-sub" style="margin-top:8px;">' + formatRichText(page.summary, false) + "</p>" : "") +
        "</div>" +
        '<div class="check-list">' +
        (page.items || [])
          .map(function (it) {
            var pit = Boolean(it.pitfall);
            return (
              '<div class="check-card ' + (pit ? "is-pitfall" : "is-ok") + '">' +
              '<span class="check-marker">' + (pit ? "✕ 避坑" : "✓ 必查") + "</span>" +
              "<div>" +
              '<div class="check-title">' + formatRichText(it.title || "", true) + "</div>" +
              '<div class="check-text">' + formatRichText(it.body || "", true) + "</div>" +
              "</div>" +
              "</div>"
            );
          })
          .join("") +
        "</div>"
      );
    }

    if (t === "screenshot") {
      return (
        '<h2 class="section-title">' + formatRichText(page.title || "", true) + "</h2>" +
        '<div class="shot-frame">' +
        '<div class="shot-chrome">' +
        '<span class="shot-dot" style="background:#EF4444"></span>' +
        '<span class="shot-dot" style="background:#F59E0B"></span>' +
        '<span class="shot-dot" style="background:#10B981"></span>' +
        "</div>" +
        '<div class="shot-img-wrap"><img src="' + escHtml(page.image_path || "") + '" alt="' + escHtml(page.title || "evidence") + '" /></div>' +
        "</div>" +
        (page.caption ? '<div class="surface-panel"><p class="lead-text">' + formatRichText(page.caption, true) + "</p></div>" : "")
      );
    }

    if (t === "ending") {
      return (
        '<div class="ending-quote-card">' +
        '<div class="quote-glyph">“</div>' +
        '<div class="quote-text">' + formatRichText(page.quote || "", true) + "</div>" +
        '<div class="quote-meta-line"><span>' + escHtml(doc.kicker || "") + "</span><span>·</span><span>" + escHtml(page.tag || "复盘总结") + "</span></div>" +
        "</div>" +
        (page.summary
          ? '<div class="surface-panel"><p class="lead-text">' + formatRichText(page.summary, true) + "</p></div>"
          : "") +
        (page.interaction_prompt || page.cta
          ? '<div class="ending-cta"><span class="cta-label">互动</span><div class="point-body">' +
            formatRichText(page.interaction_prompt || page.cta, false) +
            "</div></div>"
          : "")
      );
    }

    return (
      '<h2 class="section-title">' + formatRichText(page.title || "", true) + "</h2>" +
      (page.summary ? '<p class="section-sub">' + formatRichText(page.summary, false) + "</p>" : "") +
      '<div class="check-list">' +
      (page.points || [])
        .map(function (pt, idx) {
          return (
            '<div class="check-card is-ok">' +
            '<span class="check-marker">0' + (idx + 1) + "</span>" +
            '<div class="point-body">' + formatRichText(pt, true) + "</div>" +
            "</div>"
          );
        })
        .join("") +
      "</div>"
    );
  }

  root.innerHTML = pages
    .map(function (page, idx) {
      var pageNum = String(idx + 1).padStart(2, "0") + " / " + String(total).padStart(2, "0");
      var tagHtml = page.tag ? '<span class="tag-pill">' + escHtml(page.tag) + "</span>" : "";
      var footerLeft = page.footer_note || doc.footer_note || doc.kicker || "";
      return (
        '<section class="card" data-aspect="' + escHtml(aspect) + '" data-page-type="' + escHtml(page.type || "points") + '">' +
        '<header class="card-header">' +
        '<div class="header-left"><span class="kicker">' + escHtml(doc.kicker || "") + "</span>" + tagHtml + "</div>" +
        '<span class="page-index">' + pageNum + "</span>" +
        "</header>" +
        '<main class="card-body">' +
        renderBody(page) +
        "</main>" +
        '<footer class="card-footer">' +
        "<span>" + escHtml(footerLeft) + "</span>" +
        renderDots(idx) +
        "</footer>" +
        "</section>"
      );
    })
    .join("\n");
})();
