/* MathSolve: клієнтська логіка сторінок. Без зовнішніх CDN. */
(function () {
  "use strict";

  const OPERATIONS = {
    symbolic: [
      ["solve", "Розв’язати рівняння"],
      ["differentiate", "Похідна"],
      ["integrate", "Інтеграл"],
      ["simplify", "Спростити"],
      ["factor", "Розкласти на множники"],
      ["expand", "Розкрити дужки"],
    ],
    numeric: [
      ["ode", "Задача Коші (ОДУ, метод Рунге–Кутти 4)"],
      ["root", "Корінь рівняння (метод Ньютона)"],
      ["simplex", "Лінійне програмування (симплекс-метод)"],
    ],
  };
  const MAX_LEN = 512;

  function csrfToken() {
    const m = document.cookie.match(/(?:^|; )csrf_access_token=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }

  async function apiFetch(method, url, body) {
    const headers = { "Accept": "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET") headers["X-CSRF-TOKEN"] = csrfToken();
    const resp = await fetch(url, {
      method: method,
      headers: headers,
      credentials: "same-origin",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    let data = null;
    if (resp.status !== 204) {
      try { data = await resp.json(); } catch (e) { data = null; }
    }
    return { ok: resp.ok, status: resp.status, data: data, retryAfter: resp.headers.get("Retry-After") };
  }

  function errorMessage(res) {
    if (res.status === 503 && res.retryAfter) {
      return "Сервер зайнятий, спробуйте через " + res.retryAfter + " с";
    }
    if (res.data && res.data.error) return res.data.error.message;
    return "Сталася помилка (HTTP " + res.status + ")";
  }

  function typeset(el) {
    if (window.MathJax && window.MathJax.typesetPromise) {
      window.MathJax.typesetPromise([el]).catch(function () {});
    }
  }

  function renderPlot(container, plot) {
    if (!plot || !window.Plotly) return;
    container.classList.remove("d-none");
    // Формат графіка: одна крива {x, y} або кілька {traces: [...]} (прямі обмежень задачі ЛП)
    const traces = plot.traces ? plot.traces.map(function (t) {
      const trace = { x: t.x, y: t.y, mode: t.mode || "lines", name: t.name };
      // Plotly не приймає властивість зі значенням undefined, тому marker додається лише для точок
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

  // ---------- загальне: вихід ----------
  function bindLogout() {
    const btn = document.getElementById("logout-btn");
    if (!btn) return;
    btn.addEventListener("click", async function () {
      await apiFetch("POST", "/api/v1/auth/logout", undefined);
      window.location.href = "/";
    });
  }

  // ---------- сторінка входу / реєстрації ----------
  function initAuth(form) {
    const mode = form.dataset.mode;
    const email = form.querySelector("#email");
    const password = form.querySelector("#password");
    const confirm = form.querySelector("#password_confirm");
    const submit = form.querySelector("#submit-btn");
    const errorBox = form.querySelector("#form-error");
    const emailError = form.querySelector("#email-error");
    const confirmError = form.querySelector("#confirm-error");

    function clientValid() {
      let ok = email.value.trim().length > 0 && password.value.length > 0;
      if (mode === "register") {
        const terms = form.querySelector("#terms");
        const pwdOk = password.value.length >= 8;
        const match = confirm.value === password.value && confirm.value.length > 0;
        const emailOk = /^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email.value.trim());
        password.classList.toggle("is-invalid", password.value.length > 0 && !pwdOk);
        confirm.classList.toggle("is-invalid", confirm.value.length > 0 && !match);
        email.classList.toggle("is-invalid", email.value.length > 0 && !emailOk);
        if (emailError) emailError.textContent = "Некоректний формат електронної пошти";
        ok = emailOk && pwdOk && match && terms.checked;
      }
      submit.disabled = !ok;
      return ok;
    }

    form.addEventListener("input", clientValid);
    form.addEventListener("change", clientValid);
    clientValid();

    form.addEventListener("submit", async function (ev) {
      ev.preventDefault();
      errorBox.classList.add("d-none");
      if (!clientValid()) return;
      const payload = { email: email.value.trim(), password: password.value };
      let res;
      if (mode === "register") {
        payload.password_confirm = confirm.value;
        res = await apiFetch("POST", "/api/v1/auth/register", payload);
        if (res.ok) { window.location.href = "/login"; return; }
      } else {
        res = await apiFetch("POST", "/api/v1/auth/login", payload);
        if (res.ok) { window.location.href = "/solve"; return; }
      }
      errorBox.textContent = errorMessage(res);
      errorBox.classList.remove("d-none");
    });
  }

  // ---------- сторінка розв’язання ----------
  function initSolve() {
    const type = document.getElementById("task-type");
    const op = document.getElementById("task-op");
    const expr = document.getElementById("expression");
    const status = document.getElementById("syntax-status");
    const highlight = document.getElementById("error-highlight");
    const interpreted = document.getElementById("interpreted");
    const recBox = document.getElementById("recommendation");
    const recText = document.getElementById("recommendation-text");
    const recApply = document.getElementById("apply-recommendation");
    const solveBtn = document.getElementById("solve-btn");
    const clearBtn = document.getElementById("clear-btn");
    const errorBox = document.getElementById("solve-error");
    const numOpts = document.getElementById("numeric-options");
    const label = document.getElementById("expression-label");
    const resultCard = document.getElementById("result-card");
    const stepsBtn = document.getElementById("steps-btn");
    const plotBtn = document.getElementById("plot-btn");
    const saveBtn = document.getElementById("save-btn");
    const stepsList = document.getElementById("steps-list");
    const plotBox = document.getElementById("plot-box");
    const info = document.getElementById("result-info");
    const previewCard = document.getElementById("preview-card");
    const preview = document.getElementById("preview");
    const LABELS = {
      ode: "Права частина ОДУ y′ = f(t, y)",
      root: "Функція f(x) для рівняння f(x) = 0",
      simplex: "Задача ЛП: max|min цільова функція; обмеження через «;»",
    };
    let last = null;          // результат останнього обчислення
    let recommendation = null;
    let validTimer = null;
    let validSeq = 0;         // захист від застарілих відповідей валідації
    let syntaxOk = false;

    function setOperation(kind, operation) {
      type.value = kind;
      fillOps();
      if (operation) op.value = operation;
      updateLabels();
    }

    function fillOps() {
      const current = op.value;
      op.innerHTML = "";
      OPERATIONS[type.value].forEach(function (pair) {
        const o = document.createElement("option");
        o.value = pair[0];
        o.textContent = pair[1];
        op.appendChild(o);
      });
      if (OPERATIONS[type.value].some(function (p) { return p[0] === current; })) op.value = current;
      updateLabels();
    }

    function updateLabels() {
      const numeric = type.value === "numeric";
      numOpts.classList.toggle("d-none", !numeric || op.value === "simplex");
      numOpts.querySelectorAll("[data-for]").forEach(function (el) {
        el.classList.toggle("d-none", el.dataset.for !== op.value);
      });
      label.textContent = numeric ? LABELS[op.value] : "Вираз або рівняння (синтаксис Python/SymPy або LaTeX)";
    }

    function updateButton() {
      const text = expr.value.trim();
      solveBtn.disabled = !(text.length > 0 && text.length <= MAX_LEN && syntaxOk);
    }

    function showHighlight(text, position) {
      // Підсвічування помилкової частини виразу (ТЗ, F2): символ у позиції position
      if (!position || position > text.length + 1) { highlight.classList.add("d-none"); return; }
      const i = position - 1;
      highlight.innerHTML = "";
      highlight.appendChild(document.createTextNode(text.slice(0, i)));
      const mark = document.createElement("mark");
      mark.className = "expr-error";
      mark.textContent = text.slice(i, i + 1) || " ";
      highlight.appendChild(mark);
      highlight.appendChild(document.createTextNode(text.slice(i + 1)));
      highlight.classList.remove("d-none");
    }

    function showRecommendation(rec) {
      recommendation = rec;
      const differs = rec && rec.type && (rec.type !== type.value || (rec.operation && rec.operation !== op.value));
      if (!differs) { recBox.classList.add("d-none"); return; }
      const typeName = rec.type === "numeric" ? "Числове" : "Символьне";
      const opPair = (OPERATIONS[rec.type] || []).find(function (p) { return p[0] === rec.operation; });
      recText.textContent = "Рекомендовано: " + typeName + (opPair ? " · " + opPair[1] : "") +
        (rec.reason ? " — " + rec.reason : "");
      recBox.classList.remove("d-none");
    }

    async function checkSyntax() {
      const text = expr.value.trim();
      highlight.classList.add("d-none");
      interpreted.classList.add("d-none");
      if (!text) { status.textContent = ""; syntaxOk = false; showRecommendation(null); updateButton(); return; }
      if (text.length > MAX_LEN) {
        status.textContent = "Вираз довший за 512 символів";
        status.className = "small mt-1 text-danger";
        syntaxOk = false; updateButton(); return;
      }
      const seq = ++validSeq;
      const res = await apiFetch("POST", "/api/v1/validate", { expression: text });
      if (seq !== validSeq) return;   // за цей час користувач змінив вираз
      syntaxOk = res.ok;
      expr.classList.toggle("is-invalid", !res.ok);
      status.textContent = res.ok ? "Синтаксис коректний" : errorMessage(res);
      status.className = "small mt-1 " + (res.ok ? "text-success" : "text-danger");
      if (!res.ok && res.data && res.data.error) showHighlight(text, res.data.error.position);
      if (res.ok && res.data.latex) {
        preview.textContent = "\\[" + res.data.latex + "\\]";
        previewCard.classList.remove("d-none");
        typeset(preview);
      } else {
        previewCard.classList.add("d-none");
      }
      if (res.ok && res.data.interpreted_as) {
        interpreted.textContent = "Розпізнано як: " + res.data.interpreted_as;
        interpreted.classList.remove("d-none");
      }
      showRecommendation(res.ok ? res.data.recommendation : null);
      updateButton();
    }

    function numberOption(id) {
      const value = parseFloat(document.getElementById(id).value.replace(",", "."));
      return Number.isFinite(value) ? value : undefined;
    }

    type.addEventListener("change", function () { fillOps(); showRecommendation(recommendation); });
    op.addEventListener("change", function () { updateLabels(); showRecommendation(recommendation); });
    recApply.addEventListener("click", function () {
      if (!recommendation) return;
      setOperation(recommendation.type, recommendation.operation);
      recBox.classList.add("d-none");
    });
    expr.addEventListener("input", function () {
      syntaxOk = false;
      updateButton();
      clearTimeout(validTimer);
      validTimer = setTimeout(checkSyntax, 300);
    });
    clearBtn.addEventListener("click", function () {
      expr.value = ""; status.textContent = ""; errorBox.classList.add("d-none");
      highlight.classList.add("d-none"); interpreted.classList.add("d-none"); recBox.classList.add("d-none");
      previewCard.classList.add("d-none");
      expr.classList.remove("is-invalid");
      resultCard.classList.add("d-none"); syntaxOk = false; updateButton();
    });

    solveBtn.addEventListener("click", async function () {
      errorBox.classList.add("d-none");
      solveBtn.disabled = true;
      solveBtn.textContent = "Обчислюється…";
      const options = {};
      if (op.value === "ode") {
        options.t0 = numberOption("opt-t0");
        options.t1 = numberOption("opt-t1");
        options.y0 = numberOption("opt-y0");
        options.n = numberOption("opt-n");
      } else if (op.value === "root") {
        options.x0 = numberOption("opt-x0");
      }
      const text = expr.value.trim();
      const res = await apiFetch("POST", "/api/v1/solve", {
        expression: text, type: type.value, operation: op.value, options: options,
      });
      solveBtn.textContent = "Розв’язати";
      updateButton();
      if (!res.ok) {
        errorBox.textContent = errorMessage(res);
        errorBox.classList.remove("d-none");
        if (res.data && res.data.error) showHighlight(text, res.data.error.position);
        return;
      }
      last = { expression: text, type: type.value, operation: res.data.operation || op.value, result: res.data };
      const latexBox = document.getElementById("result-latex");
      if (res.data.result_latex) {
        latexBox.textContent = "\\(" + res.data.result_latex + "\\)";
        typeset(latexBox);
      } else {
        latexBox.textContent = res.data.result;
      }
      document.getElementById("result-meta").textContent =
        "Час обчислення: " + (res.data.computation_time_ms / 1000).toFixed(3) + " с · Статус: " +
        (res.data.status === "success" ? "успішно" : "розв’язку немає");
      resultCard.classList.remove("d-none");
      stepsList.classList.add("d-none"); stepsList.innerHTML = "";
      plotBox.classList.add("d-none"); plotBox.innerHTML = "";
      info.classList.add("d-none");
      // Явний виклик у виразі (integrate(...), diff(...)) має пріоритет над списком:
      // синхронізуємо список з операцією, яку фактично виконав сервер.
      if (res.data.operation && res.data.operation !== op.value) {
        op.value = res.data.operation;
        updateLabels();
        info.textContent = "Операцію визначено з виразу: " + op.options[op.selectedIndex].textContent;
        info.classList.remove("d-none");
      }
      showRecommendation(recommendation);   // після синхронізації рекомендація може стати неактуальною
    });

    stepsBtn.addEventListener("click", function () {
      if (!last) return;
      const steps = last.result.steps || [];
      stepsList.innerHTML = "";
      steps.forEach(function (s) {
        const li = document.createElement("li"); li.textContent = s; stepsList.appendChild(li);
      });
      if (!steps.length) {
        info.textContent = "Покроковий розв’язок для цього типу задачі недоступний";
        info.classList.remove("d-none");
      }
      stepsList.classList.toggle("d-none", steps.length === 0);
    });

    plotBtn.addEventListener("click", function () {
      if (!last) return;
      if (!last.result.plot) {
        info.textContent = "Графік для даного виразу недоступний";
        info.classList.remove("d-none");
        return;
      }
      plotBox.innerHTML = "";
      renderPlot(plotBox, last.result.plot);
    });

    saveBtn.addEventListener("click", async function () {
      if (!last) return;
      const res = await apiFetch("POST", "/api/v1/history", {
        expression: last.expression, type: last.type, operation: last.operation, result: last.result,
      });
      info.textContent = res.ok ? "Збережено в історії" : errorMessage(res);
      info.classList.remove("d-none");
    });

    fillOps();
  }

  // ---------- історія ----------
  function initHistory() {
    document.querySelectorAll(".js-delete").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const row = btn.closest("tr");
        const res = await apiFetch("DELETE", "/api/v1/history/" + row.dataset.id);
        if (res.ok) row.remove();
      });
    });
  }

  function initHistoryDetail() {
    const del = document.getElementById("delete-one");
    if (del) {
      del.addEventListener("click", async function () {
        const res = await apiFetch("DELETE", "/api/v1/history/" + del.dataset.id);
        if (res.ok) window.location.href = "/history";
      });
    }
    const plotBox = document.getElementById("plot-box");
    if (plotBox) {
      const plot = JSON.parse(plotBox.dataset.plot);
      renderPlot(plotBox, plot);
    }
    typeset(document.body);
  }

  document.addEventListener("DOMContentLoaded", function () {
    bindLogout();
    const page = document.body.dataset.page;
    const authForm = document.getElementById("auth-form");
    if (authForm) initAuth(authForm);
    if (page === "solve") initSolve();
    if (page === "history") initHistory();
    if (page === "history" && document.getElementById("delete-one")) initHistoryDetail();
  });
})();
