(function () {
  const MAX_CHARS_PER_NODE = 250;
  const SAFE_BATCH_RATIO = 0.85;

  const IGNORE_CLASSES = [
    "no-translate",
    "skip-translate",
    "code",
    "math",
    "notranslate"
  ];

  const IGNORE_TAGS = [
    "script", "style", "noscript", "code", "pre",
    "svg", "img", "canvas", "video"
  ];

  function resolveApiOrigin() {
    if (window.location.port === "8000") return "";
    const host = window.location.hostname || "127.0.0.1";
    const proto = window.location.protocol === "https:" ? "https:" : "http:";
    return `${proto}//${host}:8000`;
  }

  function isSafeText(node, lang) {
    if (!node || !node.nodeValue) return false;

    const parent = node.parentElement;
    if (!parent) return false;

    if (lang === "en" && parent.closest("select[name='language']")) return false;

    const text = node.nodeValue.trim();
    if (text.length < 2 || text.length > MAX_CHARS_PER_NODE) return false;
    if (/^[0-9₹$€£.,\s:-]+$/.test(text)) return false;
    if (/[{};@]|function|=>/.test(text)) return false;

    for (const cls of IGNORE_CLASSES) {
      if (parent.classList.contains(cls)) return false;
    }

    const style = window.getComputedStyle(parent);
    if (style.display === "none" || style.visibility === "hidden") return false;

    const tag = parent.tagName.toLowerCase();
    if (IGNORE_TAGS.includes(tag)) return false;

    return true;
  }

  function collectTextNodes(root, lang) {
    if (!root) return [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    let current;
    while ((current = walker.nextNode())) {
      if (isSafeText(current, lang)) nodes.push(current);
    }
    return nodes;
  }

  document.addEventListener("DOMContentLoaded", async () => {
    const apiBase = resolveApiOrigin();
    let lang = "en";

    try {
      const res = await fetch(`${apiBase}/get-language`);
      const data = await res.json();
      lang = data.lang || "en";
    } catch (e) {
      console.warn("Language fetch failed:", e);
    }

    if (lang === "en") return;

    const allNodes = collectTextNodes(document.body, lang);
    if (!allNodes.length) return;

    let startIndex = 0;
    while (startIndex < allNodes.length) {
      const remaining = allNodes.length - startIndex;
      const batchSize = Math.max(1, Math.floor(remaining * SAFE_BATCH_RATIO));
      const batchNodes = allNodes.slice(startIndex, startIndex + batchSize);
      const texts = batchNodes.map((n) => n.nodeValue);

      try {
        const res = await fetch(`${apiBase}/translate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ texts, lang })
        });
        if (!res.ok) throw new Error("Translation API failed");

        const data = await res.json();
        const out = Array.isArray(data.translated) ? data.translated : data.translations;
        if (!Array.isArray(out)) throw new Error("Invalid translation response");

        batchNodes.forEach((node, i) => {
          const translated = out[i];
          if (!translated) return;

          const original = node.nodeValue;
          const leading = original.match(/^\s*/)?.[0] || "";
          const trailing = original.match(/\s*$/)?.[0] || "";
          node.nodeValue = leading + String(translated).trim() + trailing;
        });
      } catch (err) {
        console.warn("Batch translation failed, continuing:", err);
      }

      startIndex += batchSize;
    }
  });
})();
