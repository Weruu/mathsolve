/* MathSolve (GitHub Pages): сторінка історії. Список і перегляд запису (?id=...) з localStorage. */
(function () {
  "use strict";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function fmtDate(iso) {
    const d = new Date(iso);
    const p = function (n) { return String(n).padStart(2, "0"); };
    return p(d.getDate()) + "." + p(d.getMonth() + 1) + "." + d.getFullYear() + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function renderPlot(container, plot) {
    if (!plot || !window.Plotly) return;
    const traces = plot.traces ? plot.traces.map(function (t) {
      const trace = { x: t.x, y: t.y, mode: t.mode || "lines", name: t.name };
      if (trace.mode === "markers") trace.marker = { size: 11 };
      return trace;
    }) : [{ x: plot.x, y: plot.y, mode: "lines", line: { width: 2 }, name: plot.y_label }];
    window.Plotly.newPlot(container, traces, {
      margin: { t: 20, r: 10, b: 40, l: 50 },
      showlegend: Boolean(plot.traces),
      legend: { orientation: "h", y: -0.25 },
      xaxis: { title: { text: plot.x_label }, zeroline: true, range: plot.x_range },
      yaxis: { title: { text: plot.y_label }, zeroline: true, range: plot.y_range },
    }, { responsive: true, displaylogo: false });
  }

  function showList() {
    const items = window.MathSolveHistory.list();
    const body = document.getElementById("history-body");
    body.innerHTML = "";
    items.forEach(function (item) {
      const tr = el("tr");
      tr.appendChild(el("td", "small", fmtDate(item.created_at)));
      const expr = el("td"); expr.appendChild(el("code", null, item.expression)); tr.appendChild(expr);
      tr.appendChild(el("td", "small", item.type === "symbolic" ? "Символьне" : "Числове"));
      tr.appendChild(el("td", "small text-break", (item.result && item.result.result) || ""));
      const actions = el("td", "text-nowrap");
      const open = el("a", "btn btn-outline-primary btn-sm me-1", "Відкрити");
      open.href = "history.html?id=" + encodeURIComponent(item.id);
      const del = el("button", "btn btn-outline-danger btn-sm", "Видалити");
      del.type = "button";
      del.addEventListener("click", function () { window.MathSolveHistory.remove(item.id); showList(); });
      actions.appendChild(open); actions.appendChild(del); tr.appendChild(actions);
      body.appendChild(tr);
    });
    document.getElementById("history-table").classList.toggle("d-none", items.length === 0);
    document.getElementById("history-empty").classList.toggle("d-none", items.length !== 0);
  }

  function showDetail(id) {
    const item = window.MathSolveHistory.list().find(function (i) { return i.id === id; });
    document.getElementById("history-list").classList.add("d-none");
    if (!item) { document.getElementById("history-404").classList.remove("d-none"); return; }
    document.getElementById("history-detail").classList.remove("d-none");
    const r = item.result || {};
    document.getElementById("d-expr").textContent = item.expression;
    document.getElementById("detail-latex").textContent = "\\(" + (r.result_latex || "") + "\\)";
    document.getElementById("d-text").textContent = r.result || "";
    const steps = r.steps || [];
    const list = document.getElementById("d-steps");
    steps.forEach(function (s) { list.appendChild(el("li", null, s)); });
    document.getElementById("d-steps-box").classList.toggle("d-none", steps.length === 0);
    renderPlot(document.getElementById("plot-box"), r.plot);
    document.getElementById("delete-one").addEventListener("click", function () {
      window.MathSolveHistory.remove(item.id);
      window.location.href = "history.html";
    });
    if (window.MathJax && window.MathJax.typesetPromise) window.MathJax.typesetPromise([document.body]).catch(function () {});
  }

  document.addEventListener("DOMContentLoaded", function () {
    const id = new URLSearchParams(window.location.search).get("id");
    if (id) showDetail(id); else showList();
  });
})();
