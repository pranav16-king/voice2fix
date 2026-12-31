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

  // Store original English source per Text node so switching back or between languages stays accurate.
  const ORIGINAL_TEXT_MAP = new WeakMap();

  function isSafeText(node, lang) {
    if (!node || !node.nodeValue) return false;

    const parent = node.parentElement;
    if (!parent) return false;

    if (lang === "en" && parent.closest("select[name='language']")) return false;

    const sourceText = ORIGINAL_TEXT_MAP.get(node) ?? node.nodeValue;
    const text = sourceText.trim();

    if (text.length < 2 || text.length > MAX_CHARS_PER_NODE) return false;
    if (/^[0-9₹$€£.,\s:-]+$/.test(text)) return false;
    if (/[{};@]|function|=>/.test(text)) return false;

    for (const cls of IGNORE_CLASSES) {
      if (parent.classList.contains(cls) || parent.closest("." + cls)) return false;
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

  // Track whether we ever mutated any DOM text node so English boot avoids forced style reflows.
  let hasTranslatedNodes = false;

  async function translateDomTree(explicitLang) {
    let lang = explicitLang;
    if (!lang) {
      lang = window.localStorage.getItem("v2f_lang") || "";
      if (!lang) {
        try {
          const res = await fetch("/get-language");
          const data = await res.json();
          lang = data.lang || "en";
        } catch (e) {
          lang = "en";
        }
      }
    }

    // Fast path: skip TreeWalker + getComputedStyle completely when staying in English.
    if (lang === "en" && !hasTranslatedNodes) return;

    const allNodes = collectTextNodes(document.body, lang);
    if (!allNodes.length) return;

    if (lang === "en") {
      for (const node of allNodes) {
        const orig = ORIGINAL_TEXT_MAP.get(node);
        if (orig !== undefined && node.nodeValue !== orig) {
          node.nodeValue = orig;
        }
      }
      hasTranslatedNodes = false;
      return;
    }

    let startIndex = 0;
    while (startIndex < allNodes.length) {
      const remaining = allNodes.length - startIndex;
      const batchSize = Math.max(1, Math.floor(remaining * SAFE_BATCH_RATIO));
      const batchNodes = allNodes.slice(startIndex, startIndex + batchSize);
      const texts = batchNodes.map((n) => {
        if (!ORIGINAL_TEXT_MAP.has(n)) {
          ORIGINAL_TEXT_MAP.set(n, n.nodeValue);
        }
        return ORIGINAL_TEXT_MAP.get(n);
      });

      try {
        const res = await fetch("/translate", {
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

          const original = ORIGINAL_TEXT_MAP.get(node) ?? node.nodeValue;
          const leading = original.match(/^\s*/)?.[0] || "";
          const trailing = original.match(/\s*$/)?.[0] || "";
          node.nodeValue = leading + String(translated).trim() + trailing;
          hasTranslatedNodes = true;
        });
      } catch (err) {
        console.warn("Batch translation failed, continuing:", err);
      }

      startIndex += batchSize;
    }
  }

  window.__v2fRunDomTranslation = translateDomTree;

  document.addEventListener("DOMContentLoaded", async () => {
    await translateDomTree();
  });
})();
