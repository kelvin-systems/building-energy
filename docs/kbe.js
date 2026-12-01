/* Kelvin Building Energy Index v2 - multifamily + universities, policies and incentives.
 * Squarespace code block:
 *   <div class="kbe" data-kbe-view="overview|city" data-kbe-data="https://USER.github.io/REPO/data"
 *        data-kbe-city-page="/building-energy/city" data-kbe-overview-page="/building-energy"
 *        data-kbe-cta-url="..."></div>
 * The city view reads ?city=<slug>.
 */
(function () {
  "use strict";

  // ---------- helpers ----------
  var esc = function (s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var safeUrl = function (u) { return /^https?:\/\//i.test(u || "") || /^\//.test(u || "") ? u : "#"; };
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
  var gradeOf = function (s) { return s == null ? "none" : s >= 85 ? "A" : s >= 70 ? "B" : s >= 55 ? "C" : "D"; };
  var pill = function (score) {
    var g = gradeOf(score);
    return '<span class="kbe-pill g-' + g + '" title="ENERGY STAR score ' + (score == null ? "n/a" : Math.round(score)) + '">' + (g === "none" ? "–" : g) + "</span>";
  };
  var scoreCell = function (score) {
    return '<span class="kbe-score">' + pill(score) + '<span class="n">' + (score == null ? "—" : fmt(score)) + "</span></span>";
  };
  var date = function (iso) {
    if (!iso) return "";
    try { return new Date(iso.length === 10 ? iso + "T12:00:00Z" : iso).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" }); }
    catch (e) { return iso; }
  };
  var cityHref = function (cfg, slug) {
    var base = cfg.cityPage || "";
    return base + (base.indexOf("?") === -1 ? "?" : "&") + "city=" + encodeURIComponent(slug);
  };
  var KIND = { beps: "Performance standard", benchmarking: "Benchmarking only", none: "No local law" };
  var kindBadge = function (k) { return '<span class="kbe-kind k-' + esc(k) + '">' + esc(KIND[k] || k) + "</span>"; };
  var STATUS = { open: "Open", limited: "Limited funding", closed: "Closed to new projects", check: "Check status" };
  var STATES = {AL:"Alabama",AK:"Alaska",AZ:"Arizona",AR:"Arkansas",CA:"California",CO:"Colorado",CT:"Connecticut",DE:"Delaware",DC:"District of Columbia",FL:"Florida",GA:"Georgia",HI:"Hawaii",ID:"Idaho",IL:"Illinois",IN:"Indiana",IA:"Iowa",KS:"Kansas",KY:"Kentucky",LA:"Louisiana",ME:"Maine",MD:"Maryland",MA:"Massachusetts",MI:"Michigan",MN:"Minnesota",MS:"Mississippi",MO:"Missouri",MT:"Montana",NE:"Nebraska",NV:"Nevada",NH:"New Hampshire",NJ:"New Jersey",NM:"New Mexico",NY:"New York",NC:"North Carolina",ND:"North Dakota",OH:"Ohio",OK:"Oklahoma",OR:"Oregon",PA:"Pennsylvania",RI:"Rhode Island",SC:"South Carolina",SD:"South Dakota",TN:"Tennessee",TX:"Texas",UT:"Utah",VT:"Vermont",VA:"Virginia",WA:"Washington",WV:"West Virginia",WI:"Wisconsin",WY:"Wyoming"};
  var SEG = { multifamily: "Multifamily", university: "Universities" };

  function kpis(items) {
    return '<div class="kbe-kpis">' + items.map(function (k) {
      return '<div class="kbe-kpi"><div class="v">' + k[0] + '</div><div class="l">' + esc(k[1]) + "</div></div>";
    }).join("") + "</div>";
  }

  function gradeBlock(grades) {
    var total = 0, k;
    for (k in grades) total += grades[k] || 0;
    if (!total) return '<p class="kbe-lede">No buildings in this group.</p>';
    var order = [["A", "85–100"], ["B", "70–84"], ["C", "55–69"], ["D", "1–54"], ["none", ""]];
    return '<div class="kbe-gradebar" role="img" aria-label="Grade distribution">' + order.map(function (o) {
      var n = grades[o[0]] || 0;
      return n ? '<span style="width:' + (100 * n / total).toFixed(2) + "%;background:var(--kbe-" + o[0] + ')"></span>' : "";
    }).join("") + '</div><div class="kbe-legend">' + order.map(function (o) {
      var n = grades[o[0]] || 0;
      return '<span><i style="background:var(--kbe-' + o[0] + ')"></i><b>' + (o[0] === "none" ? "No score" : "Grade " + o[0]) + "</b> " + fmt(n) +
        "<small>" + (o[1] ? o[1] + " · " : "") + Math.round(100 * n / total) + "%</small></span>";
    }).join("") + "</div>";
  }

  function bars(rows, opts) {
    opts = opts || {};
    var max = Math.max.apply(null, rows.map(function (r) { return r.value || 0; })) || 1;
    return '<div class="kbe-bars">' + rows.map(function (r) {
      var lab = r.href ? '<a href="' + esc(r.href) + '">' + esc(r.label) + "</a>" : "<span>" + esc(r.label) + "</span>";
      return '<div class="kbe-bar">' + lab + '<div class="track"><div class="fill" style="width:' + (100 * (r.value || 0) / max).toFixed(1) + "%" +
        (opts.color ? ";background:" + opts.color : "") + '"></div></div><div class="val">' + (r.value == null ? "—" : fmt(r.value, opts.digits)) + "</div></div>";
    }).join("") + "</div>";
  }

  function buildingTable(rows, opts) {
    opts = opts || {};
    if (!rows || !rows.length) return '<p class="kbe-lede">No qualifying buildings in this year’s data.</p>';
    return '<div class="kbe-tablewrap"><table><thead><tr><th>#</th><th>Building</th>' + (opts.city ? "<th>City</th>" : "") +
      '<th>Type</th><th class="ctr">Grade</th><th class="num">Site EUI</th><th class="num">Emissions (t CO₂e)</th><th class="num">Floor area (ft²)</th></tr></thead><tbody>' +
      rows.map(function (b, i) {
        return "<tr><td>" + (i + 1) + '</td><td class="wrap">' + esc(b.name) + (b.address ? '<span class="sub">' + esc(b.address) + "</span>" : "") + "</td>" +
          (opts.city ? "<td>" + esc(b.city) + "</td>" : "") + "<td>" + esc(b.type) + '</td><td class="ctr">' + scoreCell(b.score) +
          '</td><td class="num">' + fmt(b.eui, 1) + '</td><td class="num">' + fmt(b.ghg) + '</td><td class="num">' + fmt(b.gfa) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function tabs(id, items) {
    return '<div class="kbe-tabs" role="tablist" data-tabs="' + id + '">' + items.map(function (t, i) {
      return '<button role="tab" aria-selected="' + (i === 0) + '" data-tab="' + t[0] + '">' + esc(t[1]) + "</button>";
    }).join("") + "</div>" + items.map(function (t, i) {
      return '<div data-panel-of="' + id + '" data-panel="' + t[0] + '"' + (i ? " hidden" : "") + ">" + t[2] + "</div>";
    }).join("");
  }

  function wireTabs(el) {
    el.querySelectorAll("[data-tabs]").forEach(function (bar) {
      var id = bar.getAttribute("data-tabs");
      bar.querySelectorAll("button").forEach(function (b) {
        b.addEventListener("click", function () {
          bar.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-selected", x === b ? "true" : "false"); });
          el.querySelectorAll('[data-panel-of="' + id + '"]').forEach(function (p) { p.hidden = p.getAttribute("data-panel") !== b.getAttribute("data-tab"); });
        });
      });
    });
  }

  function cta(cfg) {
    if (!cfg.ctaUrl) return "";
    return '<div class="kbe-cta"><div><h2>' + esc(cfg.ctaTitle || "How does your building compare?") + "</h2><p>" +
      esc(cfg.ctaText || "Kelvin can benchmark your property and show you where the savings are.") +
      '</p></div><a href="' + esc(safeUrl(cfg.ctaUrl)) + '">' + esc(cfg.ctaButton || "Book a Consultation") + "</a></div>";
  }

  function footer(extra, refreshed, verified) {
    return '<div class="kbe-foot"><div><strong>About this data.</strong> Building statistics cover <b>multifamily</b> (ENERGY STAR “Multifamily Housing” and similar) and <b>university</b> (“College/University” and “Residence Hall/Dormitory”) properties only, taken from each jurisdiction’s official benchmarking disclosures and shown for the most recent complete reporting year. Grades use the ENERGY STAR score: A 85–100, B 70–84, C 55–69, D 1–54. Site EUI is energy use per square foot (kBtu/ft²); emissions are as reported, in metric tons of CO₂e. Values outside plausible ranges are excluded. Building data refreshes automatically each week' +
      (refreshed ? " (last refreshed " + esc(date(refreshed)) + ")" : "") + ". Policy and incentive details were checked against official sources on " + esc(date(verified)) +
      "; programs change often, so confirm with the program before applying. This is general information, not legal or tax advice.</div>" + (extra || "") + "</div>";
  }

  // ---------- overview ----------
  function renderOverview(el, cfg, d) {
    var c = d.counts, rows = d.jurisdictions.slice();
    var state = { filter: "all", q: "", key: null, dir: -1 };
    var dataRows = rows.filter(function (r) { return r.has_data; });

    var rowHtml = function (list) {
      if (!list.length) return '<tr><td colspan="8" class="kbe-empty">No jurisdictions match.</td></tr>';
      return list.map(function (r) {
        var href = cityHref(cfg, r.slug);
        return '<tr class="kbe-link" data-href="' + esc(href) + '"><td class="wrap"><a href="' + esc(href) + '">' + esc(r.name) + '</a><span class="sub">' + esc(r.law) +
          "</span></td><td>" + esc(r.state) + "</td><td>" + kindBadge(r.kind) + '</td><td class="num">' + (r.has_data ? fmt(r.mf_buildings) : "—") +
          '</td><td class="ctr">' + (r.has_data ? scoreCell(r.mf_avg_score) : "—") + '</td><td class="num">' + (r.has_data ? fmt(r.univ_buildings) : "—") +
          '</td><td class="num">' + fmt(r.incentives) + '</td><td class="num kbe-arrow" aria-hidden="true">→</td></tr>';
      }).join("");
    };
    var visible = function () {
      var q = state.q.toLowerCase();
      var list = rows.filter(function (r) {
        if (state.filter === "beps" && r.kind !== "beps") return false;
        if (state.filter === "benchmarking" && r.kind !== "benchmarking") return false;
        if (state.filter === "data" && !r.has_data) return false;
        return !q || (r.name + " " + r.state + " " + (STATES[r.state] || "") + " " + r.law).toLowerCase().indexOf(q) !== -1;
      });
      if (state.key) list.sort(function (a, b) {
        var x = a[state.key], y = b[state.key];
        if (x == null) return 1; if (y == null) return -1;
        return (typeof x === "string" ? x.localeCompare(y) : x - y) * state.dir;
      });
      return list;
    };
    var byScore = dataRows.filter(function (r) { return r.mf_avg_score != null; }).sort(function (a, b) { return b.mf_avg_score - a.mf_avg_score; });
    var byEui = dataRows.filter(function (r) { return r.mf_median_eui != null; }).sort(function (a, b) { return b.mf_median_eui - a.mf_median_eui; });

    el.innerHTML =
      '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(cfg.title || "Kelvin Building Energy Index") + "</div>" +
      "<h1>Building performance laws, incentives and results for apartments and campuses</h1>" +
      '<p class="kbe-sub">Kelvin tracks ' + c.jurisdictions + " cities, counties and states with building energy laws: what each requires of multifamily and university buildings, the incentives available, and how those buildings perform where the data is public.</p>" +
      '<div class="kbe-meta"><span class="kbe-dot"></span>Building data refreshed ' + esc(date(d.refreshed_at)) + " · Policies and incentives verified " + esc(date(d.policy_verified)) + "</div></header>" +
      kpis([
        [fmt(c.jurisdictions), "Jurisdictions tracked"],
        [fmt(c.beps), "With performance standards"],
        [compact(c.mf_buildings), "Multifamily buildings analyzed"],
        [compact(c.univ_buildings), "University buildings analyzed"],
        [fmt(c.programs), "Incentive programs listed"]
      ]) +

      '<section class="kbe-section"><h2>Explore by jurisdiction</h2><p class="kbe-lede">Select a jurisdiction for its requirements, incentives and building results. Building statistics are available for ' + c.with_data + " jurisdictions that publish downloadable data.</p>" +
      '<div class="kbe-filters"><div class="kbe-tabs" data-filter role="group" aria-label="Filter">' +
      [["all", "All"], ["beps", "Performance standards"], ["benchmarking", "Benchmarking only"], ["data", "With building data"]].map(function (f, i) {
        return '<button aria-pressed="' + (i === 0) + '" data-f="' + f[0] + '">' + f[1] + "</button>";
      }).join("") + '</div><input type="search" class="kbe-search" placeholder="Search city or state" aria-label="Search jurisdictions"></div>' +
      '<div class="kbe-tablewrap"><table class="kbe-cities"><thead><tr>' +
      '<th data-key="name" data-type="text" aria-sort="none"><button>Jurisdiction</button></th>' +
      '<th data-key="state" data-type="text" aria-sort="none"><button>State</button></th>' +
      '<th data-key="kind" data-type="text" aria-sort="none"><button>Law</button></th>' +
      '<th class="num" data-key="mf_buildings" aria-sort="none"><button>Multifamily bldgs</button></th>' +
      '<th class="ctr" data-key="mf_avg_score" aria-sort="none"><button>MF avg score</button></th>' +
      '<th class="num" data-key="univ_buildings" aria-sort="none"><button>University bldgs</button></th>' +
      '<th class="num" data-key="incentives" aria-sort="none"><button>Incentives</button></th><th></th>' +
      "</tr></thead><tbody>" + rowHtml(visible()) + "</tbody></table></div></section>" +

      '<section class="kbe-section kbe-grid2"><div class="kbe-card"><h3>Multifamily report card</h3><p class="kbe-note">ENERGY STAR grades across ' + dataRows.length + " jurisdictions with data</p>" + gradeBlock(d.segments.multifamily.grades) +
      '</div><div class="kbe-card"><h3>University report card</h3><p class="kbe-note">College, university and residence-hall buildings</p>' + gradeBlock(d.segments.university.grades) + "</div></section>" +

      '<section class="kbe-section kbe-grid2"><div class="kbe-card"><h3>Most efficient apartment stock</h3><p class="kbe-note">Average ENERGY STAR score, multifamily (higher is better)</p>' +
      bars(byScore.map(function (r) { return { label: r.name, value: r.mf_avg_score, href: cityHref(cfg, r.slug) }; }), { color: "var(--kbe-green)" }) +
      '</div><div class="kbe-card"><h3>Energy intensity</h3><p class="kbe-note">Median site EUI, multifamily, kBtu/ft² (lower is better)</p>' +
      bars(byEui.map(function (r) { return { label: r.name, value: r.mf_median_eui, href: cityHref(cfg, r.slug) }; }), { digits: 1, color: "var(--kbe-coral)" }) +
      "</div></section>" +

      (d.top_emitters && d.top_emitters.length ? '<section class="kbe-section"><h2>Largest reported emitters</h2><p class="kbe-lede">Multifamily and university properties with the highest reported annual emissions.</p>' +
        buildingTable(d.top_emitters, { city: true }) + "</section>" : "") +
      cta(cfg) + footer("", d.refreshed_at, d.policy_verified);

    var table = el.querySelector("table.kbe-cities"), tbody = table.querySelector("tbody");
    var redraw = function () { tbody.innerHTML = rowHtml(visible()); };
    el.querySelectorAll("[data-filter] button").forEach(function (b) {
      b.addEventListener("click", function () {
        state.filter = b.getAttribute("data-f");
        el.querySelectorAll("[data-filter] button").forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
        redraw();
      });
    });
    el.querySelector(".kbe-search").addEventListener("input", function (e) { state.q = e.target.value; redraw(); });
    table.querySelectorAll("th[data-key] button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var th = btn.parentNode, key = th.getAttribute("data-key");
        state.dir = state.key === key ? -state.dir : (th.getAttribute("data-type") === "text" ? 1 : -1);
        state.key = key;
        table.querySelectorAll("th[data-key]").forEach(function (h) { h.setAttribute("aria-sort", "none"); });
        th.setAttribute("aria-sort", state.dir === 1 ? "ascending" : "descending");
        redraw();
      });
    });
    tbody.addEventListener("click", function (e) {
      if (e.target.closest("a")) return;
      var tr = e.target.closest("tr.kbe-link");
      if (tr) window.location.href = tr.getAttribute("data-href");
    });
  }

  // ---------- city ----------
  function policyCard(p, verified) {
    var row = function (k, v) { return v ? '<div class="kbe-prow"><dt>' + esc(k) + "</dt><dd>" + esc(v) + "</dd></div>" : ""; };
    return '<div class="kbe-policy"><div class="kbe-policy-head">' + kindBadge(p.kind) + "<h3>" + esc(p.law) + "</h3></div><dl>" +
      row("Who’s covered", p.covers) + row("Key dates", p.schedule) + row("Penalties", p.penalties) + "</dl>" +
      '<p class="kbe-src">' + (p.url ? '<a href="' + esc(safeUrl(p.url)) + '" target="_blank" rel="noopener">Official source</a> · checked ' + esc(date(verified)) :
        "Summarized from Kelvin research (" + esc(date(verified)) + "); confirm details with the city.") + "</p></div>";
  }

  function incentiveSection(list, verified) {
    if (!list || !list.length) return "";
    var groups = [["local", "Local and utility programs"], ["state", "State programs"], ["federal", "Federal"]];
    return '<section class="kbe-section"><h2>Incentives</h2><p class="kbe-lede">Programs that can help pay for upgrades in multifamily and university buildings here. Details checked ' + esc(date(verified)) +
      "; funding and rules change often, so confirm with the program before applying.</p>" +
      groups.map(function (g) {
        var items = list.filter(function (p) { return p.level === g[0]; });
        if (!items.length) return "";
        return '<h3 class="kbe-group">' + g[1] + '</h3><div class="kbe-inc-grid">' + items.map(function (p) {
          return '<article class="kbe-inc"><div class="kbe-inc-top"><span class="kbe-status s-' + esc(p.status) + '">' + esc(STATUS[p.status] || p.status) + "</span>" +
            (p.segments || []).map(function (s) { return '<span class="kbe-tag">' + esc(SEG[s] || s) + "</span>"; }).join("") + "</div>" +
            "<h4>" + esc(p.name) + '</h4><p class="kbe-admin">' + esc(p.admin) + "</p><p>" + esc(p.summary) + "</p>" +
            '<p class="kbe-inc-foot"><a href="' + esc(safeUrl(p.url)) + '" target="_blank" rel="noopener">Program details</a>' +
            (p.verified ? "" : ' · <span class="kbe-muted">Amounts not listed; see program</span>') + "</p></article>";
        }).join("") + "</div>";
      }).join("") + "</section>";
  }

  function segmentPanel(seg, d) {
    var s = d.segments[seg];
    if (!s || !s.buildings) return '<p class="kbe-lede">No ' + (seg === "university" ? "university" : "multifamily") + " buildings in the published data.</p>";
    return kpis([
      [fmt(s.buildings), seg === "university" ? "University buildings" : "Multifamily buildings"],
      [fmt(s.avg_score), "Avg ENERGY STAR score (" + fmt(s.scored) + " scored)"],
      [fmt(s.median_eui, 1), "Median site EUI (kBtu/ft²)"],
      [compact(s.emissions_t) + " t", "Reported CO₂e emissions"],
      [compact(s.floor_area_sqft) + " ft²", "Floor area"]
    ]) + '<div class="kbe-section-sm"><h3>Report card</h3>' + gradeBlock(s.grades) + "</div>";
  }

  function renderCity(el, cfg, c, all) {
    var d = c.data;
    document.title = c.name + " building performance and incentives | " + (cfg.title || "Kelvin Building Energy Index");
    var others = (all && all.jurisdictions || []).filter(function (x) { return x.slug !== c.slug && (x.state === c.state || x.region === c.region); });

    var dataHtml;
    if (d && d.segments) {
      var maxN = Math.max.apply(null, d.trend.map(function (t) { return (t.multifamily || 0) + (t.university || 0); })) || 1;
      dataHtml = '<section class="kbe-section"><h2>Building results</h2><p class="kbe-lede">Multifamily and university buildings in ' + esc(c.name) +
        "’s " + esc(d.report_year) + " disclosures." + (d.stale ? " (This week’s refresh failed, so this is the most recent successful download.)" : "") + "</p>" +
        (d.partial_year ? '<div class="kbe-banner">' + esc(d.partial_year) + " filings are still coming in, so this shows " + esc(d.report_year) + ", the latest complete year.</div>" : "") +
        tabs("seg", [["mf", "Multifamily", segmentPanel("multifamily", d)], ["un", "Universities", segmentPanel("university", d)]]) + "</section>" +
        '<section class="kbe-section"><h2>Building rankings</h2><p class="kbe-lede">Rankings include buildings of 25,000 ft² and up with an ENERGY STAR score, leaving out the most extreme 2% of energy-use values at each end as likely reporting errors.</p>' +
        tabs("rank", [["best", "Most efficient apartments", buildingTable(d.most_efficient_mf)], ["worst", "Least efficient apartments", buildingTable(d.least_efficient_mf)],
          ["univ", "Largest university buildings", buildingTable(d.universities)], ["emit", "Biggest emitters", buildingTable(d.top_emitters)]]) + "</section>" +
        (d.trend.length > 1 ? '<section class="kbe-section kbe-grid2"><div class="kbe-card"><h3>Buildings reporting by year</h3><p class="kbe-note">Multifamily and university disclosures</p><div class="kbe-trend">' +
          d.trend.map(function (t) {
            var n = (t.multifamily || 0) + (t.university || 0);
            return '<div class="col"><span>' + compact(n) + '</span><div class="b" style="height:' + (100 * n / maxN).toFixed(1) + '%"></div><span class="t">' + t.year + "</span></div>";
          }).join("") + '</div></div><div class="kbe-card"><h3>Multifamily year over year</h3><div class="kbe-tablewrap"><table><thead><tr><th>Year</th><th class="num">Buildings</th><th class="ctr">Avg score</th><th class="num">Median EUI</th></tr></thead><tbody>' +
          d.trend.slice().reverse().map(function (t) {
            return "<tr><td>" + t.year + '</td><td class="num">' + fmt(t.multifamily) + '</td><td class="ctr">' + scoreCell(t.mf_avg_score) + '</td><td class="num">' + fmt(t.mf_median_eui, 1) + "</td></tr>";
          }).join("") + "</tbody></table></div></div></section>" : "") +
        (d.areas && d.areas.length ? '<section class="kbe-section kbe-card"><h3>Multifamily by ' + esc((d.area_label || "area").toLowerCase()) + '</h3><p class="kbe-note">Average ENERGY STAR score (number of buildings)</p>' +
          bars(d.areas.map(function (a) { return { label: a.area + " (" + fmt(a.buildings) + ")", value: a.avg_score }; }), { color: "var(--kbe-green)" }) + "</section>" : "");
    } else {
      dataHtml = '<section class="kbe-section kbe-nodata"><h2>Building results</h2><p>' +
        esc(c.data_note || (c.name + " does not publish building-level benchmarking results in a downloadable format, so Kelvin can’t calculate building statistics here yet.")) + "</p>" +
        (c.data_link ? '<p><a href="' + esc(safeUrl(c.data_link)) + '" target="_blank" rel="noopener">View the official data or map</a></p>' : "") + "</section>";
    }

    el.innerHTML =
      (cfg.overviewPage ? '<a class="kbe-back" href="' + esc(cfg.overviewPage) + '">← All jurisdictions</a>' : "") +
      '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(c.region || "") + (c.state ? " · " + esc(c.state) : "") + "</div><h1>" + esc(c.name) + "</h1>" +
      '<p class="kbe-sub">' + esc(KIND[c.policy.kind]) + ": " + esc(c.policy.law) + ". " + (c.incentives.length ? c.incentives.length + " incentive programs listed." : "") + "</p>" +
      '<div class="kbe-meta"><span class="kbe-dot"></span>' + (d && d.report_year ? "Building data: " + esc(d.report_year) + " · refreshed " + esc(date(d.refreshed_at)) + " · " : "") +
      "Policy verified " + esc(date(c.policy_verified)) + "</div></header>" +
      '<section class="kbe-section"><h2>What the law requires</h2>' + policyCard(c.policy, c.policy_verified) + "</section>" +
      dataHtml + incentiveSection(c.incentives, c.incentives_verified) +
      (others.length ? '<section class="kbe-section"><h2>Nearby jurisdictions</h2><p class="kbe-lede">' +
        others.map(function (o) { return '<a class="kbe-chip" href="' + esc(cityHref(cfg, o.slug)) + '">' + esc(o.name) + "</a>"; }).join(" ") + "</p></section>" : "") +
      cta(cfg) + footer(d && d.source_url ? '<div>Building data source: <a href="' + esc(safeUrl(d.source_url)) + '" target="_blank" rel="noopener">' + esc(c.name) + " open data</a></div>" : "",
        d && d.refreshed_at, c.policy_verified);
    wireTabs(el);
  }

  function renderPicker(el, cfg, all) {
    el.innerHTML = '<header class="kbe-hero"><div class="kbe-eyebrow">' + esc(cfg.title || "Kelvin Building Energy Index") + "</div><h1>Choose a jurisdiction</h1></header>" +
      '<section class="kbe-section"><p class="kbe-lede">' + all.jurisdictions.map(function (o) {
        return '<a class="kbe-chip" href="' + esc(cityHref(cfg, o.slug)) + '">' + esc(o.name) + "</a>";
      }).join(" ") + "</p></section>";
  }

  // ---------- boot ----------
  function getJSON(url) {
    return fetch(url, { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }

  function boot(el) {
    if (el.getAttribute("data-kbe-ready")) return;
    el.setAttribute("data-kbe-ready", "1");
    var a = function (n) { return el.getAttribute("data-kbe-" + n); };
    var cfg = { view: a("view") || "overview", data: (a("data") || "").replace(/\/$/, ""), cityPage: a("city-page") || "", overviewPage: a("overview-page") || "",
      ctaUrl: a("cta-url") || "", ctaTitle: a("cta-title"), ctaText: a("cta-text"), ctaButton: a("cta-button"), title: a("title") };
    el.innerHTML = '<div class="kbe-loading">Loading building data…</div>';
    var fail = function (m) { el.innerHTML = '<div class="kbe-error">' + esc(m) + "</div>"; };
    var indexP = getJSON(cfg.data + "/index.json");
    if (cfg.view === "city") {
      var slug = new URLSearchParams(window.location.search).get("city");
      if (!slug || !/^[a-z0-9-]+$/.test(slug)) {
        indexP.then(function (all) { renderPicker(el, cfg, all); }).catch(function () { fail("Building data is unavailable right now. Please try again later."); });
        return;
      }
      Promise.all([getJSON(cfg.data + "/cities/" + slug + ".json"), indexP.catch(function () { return null; })])
        .then(function (r) { renderCity(el, cfg, r[0], r[1]); })
        .catch(function () { indexP.then(function (all) { renderPicker(el, cfg, all); }).catch(function () { fail("We couldn’t find that jurisdiction."); }); });
    } else {
      indexP.then(function (d) { renderOverview(el, cfg, d); }).catch(function () { fail("Building data is unavailable right now. Please try again later."); });
    }
  }

  function init() { document.querySelectorAll(".kbe[data-kbe-view]").forEach(boot); }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
  window.addEventListener("mercury:load", init);
})();
