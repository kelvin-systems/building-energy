/* Kelvin Building Energy Index - renderer for Squarespace code blocks.
 *
 * Put a container like this in a code block:
 *   <div class="kbe" data-kbe-view="overview"
 *        data-kbe-data="https://YOUR-USER.github.io/YOUR-REPO/data"
 *        data-kbe-city-page="/building-energy/city"
 *        data-kbe-cta-url="/contact"></div>
 * data-kbe-view is "overview" or "city". The city page reads ?city=<slug>.
 */
(function () {
  "use strict";

  // ---------- formatting ----------
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var fmt = function (n, d) {
    if (n == null || isNaN(n)) return "—";
    return Number(n).toLocaleString("en-US", { maximumFractionDigits: d == null ? 0 : d, minimumFractionDigits: d || 0 });
  };
  var compact = function (n) {
    if (n == null || isNaN(n)) return "—";
    var a = Math.abs(n);
    if (a >= 1e9) return (n / 1e9).toFixed(1) + "B";
    if (a >= 1e6) return (n / 1e6).toFixed(1) + "M";
    if (a >= 1e4) return Math.round(n / 1e3) + "K";
    return fmt(n);
  };
  var gradeOf = function (s) {
    if (s == null) return "none";
    return s >= 85 ? "A" : s >= 70 ? "B" : s >= 55 ? "C" : "D";
  };
  var pill = function (score) {
    var g = gradeOf(score);
    return '<span class="kbe-pill g-' + g + '" title="ENERGY STAR score ' + esc(score == null ? "n/a" : Math.round(score)) + '">' + (g === "none" ? "–" : g) + "</span>";
  };
  // Grade pill + score in a fixed-width block so every row lines up when centred.
  var scoreCell = function (score) {
    return '<span class="kbe-score">' + pill(score) + '<span class="n">' + (score == null ? "—" : fmt(score)) + "</span></span>";
  };
  var date = function (iso) {
    try { return new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" }); }
    catch (e) { return iso; }
  };
  var cityHref = function (cfg, slug) {
    var base = cfg.cityPage || "";
    return base + (base.indexOf("?") === -1 ? "?" : "&") + "city=" + encodeURIComponent(slug);
  };

  // ---------- shared blocks ----------
  function kpis(items) {
    return '<div class="kbe-kpis">' + items.map(function (k) {
      return '<div class="kbe-kpi"><div class="v">' + k[0] + '</div><div class="l">' + esc(k[1]) + "</div></div>";
    }).join("") + "</div>";
  }

  function gradeBlock(grades, total) {
    var order = [["A", "85–100"], ["B", "70–84"], ["C", "55–69"], ["D", "1–54"], ["none", "No score"]];
    var bar = order.map(function (o) {
      var n = grades[o[0]] || 0;
      return n ? '<span style="width:' + (100 * n / total).toFixed(2) + "%;background:var(--kbe-" + o[0] + ')" title="' + o[0] + ": " + fmt(n) + '"></span>' : "";
    }).join("");
    var legend = order.map(function (o) {
      var n = grades[o[0]] || 0;
      return '<span><i style="background:var(--kbe-' + o[0] + ')"></i><b>' + (o[0] === "none" ? "No score" : "Grade " + o[0]) +
        "</b> " + fmt(n) + "<small>" + (o[0] === "none" ? "" : o[1] + " · ") + (total ? Math.round(100 * n / total) : 0) + "%</small></span>";
    }).join("");
    return '<div class="kbe-gradebar" role="img" aria-label="Grade distribution">' + bar + '</div><div class="kbe-legend">' + legend + "</div>";
  }

  function bars(rows, opts) {
    var max = Math.max.apply(null, rows.map(function (r) { return r.value || 0; })) || 1;
    return '<div class="kbe-bars">' + rows.map(function (r) {
      var lab = r.href ? '<a href="' + esc(r.href) + '">' + esc(r.label) + "</a>" : "<span>" + esc(r.label) + "</span>";
      return '<div class="kbe-bar">' + lab + '<div class="track"><div class="fill" style="width:' +
        (100 * (r.value || 0) / max).toFixed(1) + "%" + (opts && opts.color ? ";background:" + opts.color : "") +
        '"></div></div><div class="val">' + (r.value == null ? "—" : fmt(r.value, opts && opts.digits)) + "</div></div>";
    }).join("") + "</div>";
  }

  function buildingTable(rows, withCity) {
    if (!rows || !rows.length) return '<p class="kbe-lede">No qualifying buildings in this year’s data.</p>';
    return '<div class="kbe-tablewrap"><table><thead><tr><th>#</th><th>Building</th>' + (withCity ? "<th>City</th>" : "") +
      '<th>Type</th><th class="ctr">Grade</th><th class="num">Site EUI</th><th class="num">Emissions (t CO₂e)</th><th class="num">Floor area (ft²)</th></tr></thead><tbody>' +
      rows.map(function (b, i) {
        return "<tr><td>" + (i + 1) + '</td><td class="wrap">' + esc(b.name) + (b.address ? '<span class="sub">' + esc(b.address) + "</span>" : "") + "</td>" +
          (withCity ? "<td>" + esc(b.city) + "</td>" : "") + "<td>" + esc(b.type) + '</td><td class="ctr">' + scoreCell(b.score) + '</td><td class="num">' + fmt(b.eui, 1) + '</td><td class="num">' + fmt(b.ghg) +
          '</td><td class="num">' + fmt(b.gfa) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function typeTable(rows) {
    return '<div class="kbe-tablewrap"><table><thead><tr><th>Property type</th><th class="num">Buildings</th><th class="num">Share</th><th class="ctr">Avg score</th><th class="num">Median EUI</th></tr></thead><tbody>' +
      rows.map(function (t) {
        return "<tr><td>" + esc(t.type) + '</td><td class="num">' + fmt(t.buildings) + '</td><td class="num">' + fmt(t.share, 1) +
          '%</td><td class="ctr">' + scoreCell(t.avg_score) + '</td><td class="num">' + fmt(t.median_eui, 1) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function cta(cfg) {
    if (!cfg.ctaUrl) return "";
    return '<div class="kbe-cta"><div><h2>' + esc(cfg.ctaTitle || "How does your building compare?") + "</h2><p>" +
      esc(cfg.ctaText || "Kelvin can benchmark your property and show you where the savings are.") +
      '</p></div><a href="' + esc(cfg.ctaUrl) + '">' + esc(cfg.ctaButton || "Talk to Kelvin") + "</a></div>";
  }

  function footer(sources, refreshed) {
    return '<div class="kbe-foot"><div><strong>About this data.</strong> Kelvin compiles these figures from each city’s official building energy benchmarking disclosures, published on municipal open-data portals. Each city is shown for its most recent complete reporting year. Grades use the ENERGY STAR score in bands of A (85–100), B (70–84), C (55–69) and D (1–54). Site EUI is energy use per square foot (kBtu/ft²); emissions are self-reported metric tons of CO₂e. Values outside plausible ranges are excluded. Refreshed automatically each week' +
      (refreshed ? "; last refreshed " + esc(date(refreshed)) : "") + ".</div><div>Sources: " +
      sources.map(function (s) { return '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + " (" + esc(s.law) + ")</a>"; }).join(" · ") +
      "</div></div>";
  }

  // ---------- sortable table ----------
  function makeSortable(table, rows, renderRows) {
    var state = { key: null, dir: -1 };
    table.querySelectorAll("th[data-key] button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var th = btn.parentNode, key = th.getAttribute("data-key");
        state.dir = state.key === key ? -state.dir : (th.getAttribute("data-type") === "text" ? 1 : -1);
        state.key = key;
        table.querySelectorAll("th[data-key]").forEach(function (h) { h.setAttribute("aria-sort", "none"); });
        th.setAttribute("aria-sort", state.dir === 1 ? "ascending" : "descending");
        rows.sort(function (a, b) {
          var x = a[key], y = b[key];
          if (x == null) return 1; if (y == null) return -1;
          return (typeof x === "string" ? x.localeCompare(y) : x - y) * state.dir;
        });
        table.querySelector("tbody").innerHTML = renderRows(rows);
      });
    });
  }

  // ---------- overview ----------
  function renderOverview(el, cfg, d) {
    var s = d.stats;
    var cities = d.cities.slice();
    var cityRows = function (list) {
      return list.map(function (c) {
        var href = cityHref(cfg, c.slug);
        return '<tr class="kbe-link" data-href="' + esc(href) + '"><td><a href="' + esc(href) + '">' + esc(c.name) + '</a><span class="sub">' + esc(c.law) +
          '</span></td><td class="num">' + esc(c.report_year) + '</td><td class="num">' + fmt(c.buildings) + '</td><td class="ctr">' + scoreCell(c.avg_score) + '</td><td class="num">' + fmt(c.median_eui, 1) + '</td><td class="num">' +
          compact(c.emissions_t) + '</td><td class="num">' + fmt(c.multifamily_share, 0) + '%</td><td class="num kbe-arrow" aria-hidden="true">→</td></tr>';
      }).join("");
    };
    var byScore = cities.filter(function (c) { return c.avg_score != null; }).sort(function (a, b) { return b.avg_score - a.avg_score; });
    var byEui = cities.filter(function (c) { return c.median_eui != null; }).sort(function (a, b) { return b.median_eui - a.median_eui; });
    var mf = d.multifamily || {};

    el.innerHTML =
      '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(cfg.title || "Kelvin Building Energy Index") + "</div>" +
      "<h1>How America’s large buildings really use energy</h1>" +
      '<p class="kbe-sub">Kelvin’s read of ' + fmt(s.buildings) + " buildings’ official energy disclosures across " + d.city_count +
      " benchmarking cities: how efficient they are, how much they emit, and where the biggest opportunities sit.</p>" +
      '<div class="kbe-meta"><span class="kbe-dot"></span>Updated automatically · last refreshed ' + esc(date(d.refreshed_at)) + "</div></header>" +
      kpis([
        [compact(s.buildings), "Buildings analysed"],
        [compact(s.floor_area_sqft) + " ft²", "Floor area"],
        [compact(s.emissions_t) + " t", "Reported CO₂e emissions"],
        [fmt(s.median_eui, 1), "Median site EUI (kBtu/ft²)"],
        [fmt(s.avg_score), "Average ENERGY STAR score"]
      ]) +

      '<section class="kbe-section"><h2>Explore by city</h2><p class="kbe-lede">Select a city for its full breakdown. Select a column heading to sort.</p>' +
      '<div class="kbe-tablewrap"><table class="kbe-cities"><thead><tr>' +
      '<th data-key="name" data-type="text" aria-sort="none"><button>City</button></th>' +
      '<th class="num" data-key="report_year" aria-sort="none"><button>Year</button></th>' +
      '<th class="num" data-key="buildings" aria-sort="descending"><button>Buildings</button></th>' +
      '<th class="ctr" data-key="avg_score" aria-sort="none"><button>Avg score</button></th>' +
      '<th class="num" data-key="median_eui" aria-sort="none"><button>Median EUI</button></th>' +
      '<th class="num" data-key="emissions_t" aria-sort="none"><button>Emissions (t)</button></th>' +
      '<th class="num" data-key="multifamily_share" aria-sort="none"><button>Multifamily</button></th><th></th>' +
      "</tr></thead><tbody>" + cityRows(cities) + "</tbody></table></div></section>" +

      '<section class="kbe-section"><h2>Report card</h2><p class="kbe-lede">How the ' + fmt(s.buildings) + " buildings grade out on ENERGY STAR score.</p>" + gradeBlock(s.grades, s.buildings) + "</section>" +

      '<section class="kbe-section kbe-grid2"><div class="kbe-card"><h3>Most efficient cities</h3><p class="kbe-note">Average ENERGY STAR score (higher is better)</p>' +
      bars(byScore.map(function (c) { return { label: c.name, value: c.avg_score, href: cityHref(cfg, c.slug) }; }), { color: "var(--kbe-green)" }) +
      '</div><div class="kbe-card"><h3>Energy intensity</h3><p class="kbe-note">Median site EUI, kBtu/ft² (lower is better)</p>' +
      bars(byEui.map(function (c) { return { label: c.name, value: c.median_eui, href: cityHref(cfg, c.slug) }; }), { digits: 1, color: "var(--kbe-coral)" }) +
      "</div></section>" +

      '<section class="kbe-section kbe-spot"><div><div class="kbe-eyebrow">Multifamily spotlight</div><h2>How apartment buildings perform</h2>' +
      "<p>Multifamily housing is a large share of every city’s disclosed buildings, so it is where efficiency upgrades add up fastest.</p></div>" +
      '<div class="kbe-mini"><div><div class="v">' + compact(mf.buildings) + '</div><div class="l">Multifamily buildings</div></div>' +
      '<div><div class="v">' + (s.buildings ? Math.round(100 * mf.buildings / s.buildings) : 0) + '%</div><div class="l">Share of all buildings</div></div>' +
      '<div><div class="v">' + fmt(mf.avg_score) + '</div><div class="l">Average ENERGY STAR score</div></div>' +
      '<div><div class="v">' + fmt(mf.median_eui, 1) + '</div><div class="l">Median site EUI</div></div></div></section>' +

      '<section class="kbe-section"><h2>Largest reported emitters</h2><p class="kbe-lede">Single properties with the highest reported annual emissions across all cities.</p>' +
      buildingTable(d.top_emitters, true) + "</section>" +

      '<section class="kbe-section"><h2>What gets benchmarked</h2><p class="kbe-lede">The most common property types across every city.</p>' + typeTable(d.property_types) + "</section>" +
      cta(cfg) + footer(d.sources || [], d.refreshed_at);

    var table = el.querySelector("table.kbe-cities");
    makeSortable(table, cities, cityRows);
    table.addEventListener("click", function (e) {
      if (e.target.closest("a")) return;
      var tr = e.target.closest("tr.kbe-link");
      if (tr) window.location.href = tr.getAttribute("data-href");
    });
  }

  // ---------- city ----------
  function renderCity(el, cfg, c, all) {
    var s = c.stats, mf = c.multifamily || {};
    var maxEm = Math.max.apply(null, c.trend.map(function (t) { return t.buildings || 0; })) || 1;
    var others = (all && all.cities) ? all.cities.filter(function (x) { return x.slug !== c.slug; }) : [];
    var avg = all && all.stats;

    var compare = "";
    if (avg && s.avg_score != null && avg.avg_score != null) {
      var diff = Math.round(s.avg_score - avg.avg_score);
      compare = c.name + "’s average ENERGY STAR score of " + fmt(s.avg_score) + " is " +
        (diff === 0 ? "level with" : Math.abs(diff) + (diff > 0 ? " points above" : " points below")) +
        " the average across all " + all.city_count + " cities we track (" + fmt(avg.avg_score) + ").";
    }

    document.title = c.name + " building energy performance | " + (cfg.title || "Kelvin Building Energy Index");

    el.innerHTML =
      (cfg.overviewPage ? '<a class="kbe-back" href="' + esc(cfg.overviewPage) + '">← All cities</a>' : "") +
      '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(c.law) + "</div><h1>" + esc(c.name) + " building energy performance</h1>" +
      '<p class="kbe-sub">' + fmt(s.buildings) + " buildings disclosed energy use for " + esc(c.report_year) + ". " + esc(compare) + "</p>" +
      '<div class="kbe-meta"><span class="kbe-dot"></span>Report year ' + esc(c.report_year) + " · last refreshed " + esc(date(c.refreshed_at)) + "</div>" +
      (c.partial_year ? '<div class="kbe-banner">' + esc(c.partial_year) + " filings are still coming in, so this page shows " + esc(c.report_year) + ", the latest complete year.</div>" : "") +
      "</header>" +
      kpis([
        [fmt(s.buildings), "Buildings"],
        [fmt(s.avg_score), "Avg ENERGY STAR score (" + fmt(s.scored) + " scored)"],
        [fmt(s.median_eui, 1), "Median site EUI (kBtu/ft²)"],
        [compact(s.emissions_t) + " t", "Reported CO₂e emissions"],
        [compact(s.floor_area_sqft) + " ft²", "Floor area"]
      ]) +

      '<section class="kbe-section"><h2>Report card</h2><p class="kbe-lede">ENERGY STAR grade distribution for ' + esc(c.report_year) + ".</p>" + gradeBlock(s.grades, s.buildings) + "</section>" +

      '<section class="kbe-section kbe-spot"><div><div class="kbe-eyebrow">Multifamily spotlight</div><h2>Apartment buildings in ' + esc(c.name) + "</h2>" +
      "<p>How the city’s multifamily housing stock performs compared with everything else.</p></div>" +
      '<div class="kbe-mini"><div><div class="v">' + fmt(mf.buildings) + '</div><div class="l">Multifamily buildings</div></div>' +
      '<div><div class="v">' + fmt(mf.share, 0) + '%</div><div class="l">Share of disclosed buildings</div></div>' +
      '<div><div class="v">' + fmt(mf.avg_score) + '</div><div class="l">Avg ENERGY STAR score</div></div>' +
      '<div><div class="v">' + (mf.emissions_share == null ? "—" : fmt(mf.emissions_share, 0) + "%") + '</div><div class="l">Share of emissions</div></div></div></section>' +

      '<section class="kbe-section"><h2>Building rankings</h2><p class="kbe-lede">Large buildings (50,000 ft² and up) with an ENERGY STAR score, plus the biggest emitters of any size.</p>' +
      '<div class="kbe-tabs" role="tablist">' +
      '<button role="tab" aria-selected="true" data-tab="best">Most efficient</button>' +
      '<button role="tab" aria-selected="false" data-tab="worst">Least efficient</button>' +
      '<button role="tab" aria-selected="false" data-tab="emit">Biggest emitters</button></div>' +
      '<div data-panel="best">' + buildingTable(c.most_efficient) + "</div>" +
      '<div data-panel="worst" hidden>' + buildingTable(c.least_efficient) + "</div>" +
      '<div data-panel="emit" hidden>' + buildingTable(c.top_emitters) + "</div></section>" +

      (c.trend.length > 1 ? '<section class="kbe-section kbe-grid2"><div class="kbe-card"><h3>Buildings reporting by year</h3><p class="kbe-note">Number of disclosures in each reporting year</p><div class="kbe-trend">' +
        c.trend.map(function (t) {
          return '<div class="col"><span>' + compact(t.buildings) + '</span><div class="b" style="height:' + (100 * t.buildings / maxEm).toFixed(1) + '%"></div><span class="t">' + t.year + "</span></div>";
        }).join("") + '</div></div><div class="kbe-card"><h3>Year over year</h3><p class="kbe-note">Average score and median EUI by reporting year</p>' +
        '<div class="kbe-tablewrap"><table><thead><tr><th>Year</th><th class="ctr">Avg score</th><th class="num">Median EUI</th><th class="num">Emissions (t)</th></tr></thead><tbody>' +
        c.trend.slice().reverse().map(function (t) {
          return "<tr><td>" + t.year + '</td><td class="ctr">' + scoreCell(t.avg_score) + '</td><td class="num">' + fmt(t.median_eui, 1) + '</td><td class="num">' + compact(t.emissions_t) + "</td></tr>";
        }).join("") + "</tbody></table></div></div></section>" : "") +

      '<section class="kbe-section"><h2>Property types</h2><p class="kbe-lede">The most common building types in ' + esc(c.name) + "’s disclosures.</p>" + typeTable(c.property_types) + "</section>" +

      (c.areas && c.areas.length ? '<section class="kbe-section kbe-card"><h3>By ' + esc((c.area_label || "area").toLowerCase()) + '</h3><p class="kbe-note">Average ENERGY STAR score</p>' +
        bars(c.areas.map(function (a) { return { label: a.area + " (" + fmt(a.buildings) + ")", value: a.avg_score }; })) + "</section>" : "") +

      (others.length ? '<section class="kbe-section"><h2>Other cities</h2><p class="kbe-lede">' +
        others.map(function (o) { return '<a href="' + esc(cityHref(cfg, o.slug)) + '">' + esc(o.name) + "</a>"; }).join(" · ") + "</p></section>" : "") +

      cta(cfg) + footer([{ name: c.name, law: c.law, url: c.source_url }], c.refreshed_at);

    el.querySelectorAll(".kbe-tabs button").forEach(function (b) {
      b.addEventListener("click", function () {
        el.querySelectorAll(".kbe-tabs button").forEach(function (x) { x.setAttribute("aria-selected", x === b ? "true" : "false"); });
        el.querySelectorAll("[data-panel]").forEach(function (p) { p.hidden = p.getAttribute("data-panel") !== b.getAttribute("data-tab"); });
      });
    });
  }

  function renderCityPicker(el, cfg, all) {
    el.innerHTML = '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(cfg.title || "Kelvin Building Energy Index") +
      "</div><h1>Choose a city</h1></header>" + '<section class="kbe-section kbe-card"><p class="kbe-note">Buildings disclosed, by city</p>' +
      bars(all.cities.map(function (c) { return { label: c.name, value: c.buildings, href: cityHref(cfg, c.slug) }; })) + "</section>";
  }

  // ---------- boot ----------
  function getJSON(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) {
      if (!r.ok) throw new Error(r.status + " " + url);
      return r.json();
    });
  }

  function boot(el) {
    if (el.getAttribute("data-kbe-ready")) return;
    el.setAttribute("data-kbe-ready", "1");
    var cfg = {
      view: el.getAttribute("data-kbe-view") || "overview",
      data: (el.getAttribute("data-kbe-data") || "").replace(/\/$/, ""),
      cityPage: el.getAttribute("data-kbe-city-page") || "",
      overviewPage: el.getAttribute("data-kbe-overview-page") || "",
      ctaUrl: el.getAttribute("data-kbe-cta-url") || "",
      ctaTitle: el.getAttribute("data-kbe-cta-title"),
      ctaText: el.getAttribute("data-kbe-cta-text"),
      ctaButton: el.getAttribute("data-kbe-cta-button"),
      title: el.getAttribute("data-kbe-title")
    };
    el.innerHTML = '<div class="kbe-loading">Loading building data…</div>';
    var fail = function (msg) {
      el.innerHTML = '<div class="kbe-error">' + esc(msg) + "</div>";
    };
    var indexP = getJSON(cfg.data + "/index.json");

    if (cfg.view === "city") {
      var slug = new URLSearchParams(window.location.search).get("city");
      if (!slug || !/^[a-z0-9-]+$/.test(slug)) {
        indexP.then(function (all) { renderCityPicker(el, cfg, all); }).catch(function () { fail("Building data is unavailable right now. Please try again later."); });
        return;
      }
      Promise.all([getJSON(cfg.data + "/cities/" + slug + ".json"), indexP.catch(function () { return null; })])
        .then(function (res) { renderCity(el, cfg, res[0], res[1]); })
        .catch(function () {
          indexP.then(function (all) { renderCityPicker(el, cfg, all); }).catch(function () { fail("We couldn’t find that city."); });
        });
    } else {
      indexP.then(function (d) { renderOverview(el, cfg, d); }).catch(function () { fail("Building data is unavailable right now. Please try again later."); });
    }
  }

  function init() { document.querySelectorAll(".kbe[data-kbe-view]").forEach(boot); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
  window.addEventListener("mercury:load", init); // Squarespace AJAX page loads
})();
