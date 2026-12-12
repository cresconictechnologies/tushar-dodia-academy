/**
 * Dodia Academy — Global Trilingual Engine (English / हिंदी / मराठी)
 * Default: English ('en'). Persists user choice in localStorage ('dodia_lang').
 * Lossless DOM text + attribute translation under strict OWASP CSP ('self').
 */
(function () {
  "use strict";

  var STORAGE_KEY = "dodia_lang";
  var VALID_LANGS = ["en", "hi", "mr"];
  var origTextMap = new WeakMap();
  var origAttrMap = new WeakMap();
  var siteDict = null;
  var siteDictPromise = null;
  var qbDict = null;
  var qbDictPromise = null;
  var bfDict = null;
  var bfDictPromise = null;
  var applySeq = 0;

  function getSavedLang() {
    try {
      var v = (localStorage.getItem(STORAGE_KEY) || "en").toLowerCase().trim();
      return VALID_LANGS.indexOf(v) > -1 ? v : "en";
    } catch (_) {
      return "en";
    }
  }

  function saveLang(lang) {
    try {
      localStorage.setItem(STORAGE_KEY, lang);
      document.cookie = STORAGE_KEY + "=" + encodeURIComponent(lang) + "; path=/; max-age=31536000; SameSite=Lax";
    } catch (_) {}
  }

  function loadJsonOnce(url, assignCb) {
    return fetch(url)
      .then(function (r) { return r.ok ? r.json() : {}; })
      .then(function (data) { assignCb(data || {}); return data || {}; })
      .catch(function () { return {}; });
  }

  function ensureSiteDict() {
    if (siteDict) return Promise.resolve(siteDict);
    if (!siteDictPromise) {
      siteDictPromise = loadJsonOnce("/static/i18n/site_i18n.json?v=20261211a", function (d) { siteDict = d; });
    }
    return siteDictPromise;
  }

  function ensureQbDict() {
    if (qbDict) return Promise.resolve(qbDict);
    if (!qbDictPromise) {
      qbDictPromise = loadJsonOnce("/static/i18n/qb_i18n.json?v=20261211a", function (d) { qbDict = d; });
    }
    return qbDictPromise;
  }

  function ensureBfDict() {
    if (bfDict) return Promise.resolve(bfDict);
    if (!bfDictPromise) {
      bfDictPromise = loadJsonOnce("/static/i18n/bf_i18n.json?v=20261212a", function (d) { bfDict = d; });
    }
    return bfDictPromise;
  }

  function translateString(raw, dict) {
    if (!raw || !dict) return raw;
    var norm = raw.replace(/\s+/g, " ").trim();
    if (!norm) return raw;
    var hit = dict[norm];
    if (!hit) return raw;
    var lead = (raw.match(/^\s*/) || [""])[0];
    var trail = (raw.match(/\s*$/) || [""])[0];
    return lead + hit + trail;
  }

  function isSkippedNode(el) {
    if (!el || el.nodeType !== 1) return true;
    var tag = el.tagName;
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "NOSCRIPT" || tag === "CODE" || tag === "PRE" || tag === "SVG") return true;
    if (el.closest && el.closest("[data-no-i18n], .lang-switcher-group, #bfQuizContainer, #bfResultsView, #cmsViewSection, #studentsViewSection, #submissionsViewSection, #bizReportsViewSection")) return true;
    return false;
  }

  function applyDomLanguage(lang) {
    var curSeq = ++applySeq;
    document.documentElement.setAttribute("lang", lang);

    var dictPromise = lang === "en" ? Promise.resolve({}) : ensureSiteDict().then(function (d) { return (d && d[lang]) || {}; });

    return dictPromise.then(function (dict) {
      if (curSeq !== applySeq) return;
      var root = document.body;
      if (!root) return;

      var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
        acceptNode: function (node) {
          if (!node.parentElement || isSkippedNode(node.parentElement)) return NodeFilter.FILTER_REJECT;
          if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        }
      });

      var textNodes = [];
      var n;
      while ((n = walker.nextNode())) textNodes.push(n);

      textNodes.forEach(function (node) {
        if (!origTextMap.has(node)) {
          origTextMap.set(node, node.nodeValue);
        }
        var baseText = origTextMap.get(node);
        node.nodeValue = lang === "en" ? baseText : translateString(baseText, dict);
      });

      root.querySelectorAll("input[placeholder], textarea[placeholder], [title]").forEach(function (el) {
        if (isSkippedNode(el)) return;
        if (!origAttrMap.has(el)) {
          origAttrMap.set(el, {
            placeholder: el.getAttribute("placeholder"),
            title: el.getAttribute("title")
          });
        }
        var baseAttrs = origAttrMap.get(el);
        if (baseAttrs.placeholder != null) {
          el.setAttribute("placeholder", lang === "en" ? baseAttrs.placeholder : translateString(baseAttrs.placeholder, dict));
        }
        if (baseAttrs.title != null) {
          el.setAttribute("title", lang === "en" ? baseAttrs.title : translateString(baseAttrs.title, dict));
        }
      });
    });
  }

  function syncSwitcherButtons(lang) {
    document.querySelectorAll(".lang-switch-btn[data-lang]").forEach(function (btn) {
      var active = btn.getAttribute("data-lang") === lang;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    var mobCycleBtn = document.getElementById("mobileLangCycleBtn");
    if (mobCycleBtn) {
      var labels = { en: "EN", hi: "हिं", mr: "मरा" };
      mobCycleBtn.querySelector(".mob-lang-code").textContent = labels[lang] || "EN";
    }
  }

  function setLang(nextLang) {
    var lang = VALID_LANGS.indexOf(nextLang) > -1 ? nextLang : "en";
    saveLang(lang);
    syncSwitcherButtons(lang);

    var loaders = [applyDomLanguage(lang)];
    if (lang !== "en" && document.getElementById("quizSimulator")) {
      loaders.push(ensureQbDict());
    }
    if (document.getElementById("bfQuizContainer") || document.getElementById("bfResultsView")) {
      loaders.push(ensureBfDict());
    }

    return Promise.all(loaders).then(function () {
      window.dispatchEvent(new CustomEvent("dodia:langchange", { detail: { lang: lang } }));
      return lang;
    });
  }

  window.DodiaI18n = {
    getLang: getSavedLang,
    setLang: setLang,
    ensureSiteDict: ensureSiteDict,
    ensureQbDict: ensureQbDict,
    ensureBfDict: ensureBfDict,
    t: function (enStr) {
      var lang = getSavedLang();
      if (lang === "en" || !enStr) return enStr;
      var dict = siteDict && siteDict[lang];
      return (dict && dict[String(enStr).trim()]) || enStr;
    },
    tq: function (enStr) {
      var lang = getSavedLang();
      if (lang === "en" || !enStr) return enStr;
      var k = String(enStr).trim();
      var qd = qbDict && qbDict[lang];
      if (qd && qd[k]) return qd[k];
      var sd = siteDict && siteDict[lang];
      return (sd && sd[k]) || enStr;
    },
    tbf: function (hiStr) {
      var lang = getSavedLang();
      if (lang === "hi" || !hiStr) return hiStr;
      var k = String(hiStr).trim();
      var bd = bfDict && bfDict[lang];
      return (bd && bd[k]) || hiStr;
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".lang-switch-btn[data-lang]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        setLang(btn.getAttribute("data-lang"));
      });
    });

    var mobCycleBtn = document.getElementById("mobileLangCycleBtn");
    if (mobCycleBtn) {
      mobCycleBtn.addEventListener("click", function () {
        var cur = getSavedLang();
        var next = VALID_LANGS[(VALID_LANGS.indexOf(cur) + 1) % VALID_LANGS.length];
        setLang(next);
      });
    }

    var initLang = getSavedLang();
    syncSwitcherButtons(initLang);
    if (initLang !== "en") {
      setLang(initLang);
    }
  });
})();
