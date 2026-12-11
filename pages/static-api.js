/* MathSolve (GitHub Pages): заміна серверного REST API /api/v1 у браузері.
 * Клієнтський код app.js використовується без змін: запити fetch("/api/v1/...") перехоплюються
 * тут. Валідація й обчислення виконуються Python-ядром у Web Worker (pyworker.js), історія
 * зберігається в localStorage цього браузера. Ліміт часу – як у мікросервісі: 5 с для
 * символьних і 10 с для числових задач; після перевищення воркер перезапускається. */
(function () {
  "use strict";

  const TIMEOUTS = { symbolic: 5000, numeric: 10000, validate: 5000 };
  const HISTORY_KEY = "mathsolve.history.v1";
  const MAX_RESULT_BYTES = 1000000;
  let worker = null;
  let readyPromise = null;
  let seq = 0;
  const pending = new Map();

  function statusBox() { return document.getElementById("engine-status"); }

  function setStatus(state, text) {
    const box = statusBox();
    if (!box) return;
    box.className = "alert small py-2 " + (state === "ready" ? "alert-success" :
      state === "error" ? "alert-danger" : "alert-warning");
    box.textContent = text;
    box.classList.toggle("d-none", false);
    if (state === "ready") setTimeout(function () { box.classList.add("d-none"); }, 2500);
  }

  function startWorker() {
    worker = new Worker("app/pyworker.js");
    setStatus("loading", "Завантаження обчислювального ядра (Python, SymPy, NumPy у браузері)… " +
      "Перший запуск триває 10–30 секунд.");
    readyPromise = new Promise(function (resolve, reject) {
      worker.onmessage = function (event) {
        const msg = event.data;
        if ("ready" in msg) {
          if (msg.ready) { setStatus("ready", "Обчислювальне ядро готове"); resolve(); }
          else { setStatus("error", "Не вдалося завантажити обчислювальне ядро: " + msg.error); reject(); }
          return;
        }
        const p = pending.get(msg.id);
        if (p) { pending.delete(msg.id); clearTimeout(p.timer); p.resolve(msg); }
      };
      worker.onerror = function () { setStatus("error", "Помилка обчислювального ядра"); reject(); };
    });
  }

  function restartWorker() {
    if (worker) worker.terminate();
    pending.forEach(function (p) { clearTimeout(p.timer); });
    pending.clear();
    startWorker();
  }

  async function callEngine(kind, body, timeoutMs) {
    try { await readyPromise; } catch (e) {
      return { status: 503, data: { error: { code: "COMPUTE_UNAVAILABLE",
        message: "Обчислювальне ядро недоступне. Перевірте з’єднання з інтернетом і оновіть сторінку" } } };
    }
    const id = ++seq;
    const started = performance.now();
    return new Promise(function (resolve) {
      const timer = setTimeout(function () {
        pending.delete(id);
        restartWorker();
        resolve({ status: 504, data: { error: { code: "COMPUTATION_TIMEOUT", message: "Перевищено час обчислення" } } });
      }, timeoutMs);
      pending.set(id, { resolve: function (msg) {
        if (msg.status === 200 && kind === "solve") {
          msg.data.computation_time_ms = Math.round(performance.now() - started);
        }
        resolve(msg);
      }, timer: timer });
      worker.postMessage({ id: id, kind: kind, body: body });
    });
  }

  // ---------- історія в localStorage ----------
  function loadHistory() {
    try { return JSON.parse(localStorage.getItem(HISTORY_KEY)) || []; } catch (e) { return []; }
  }
  function storeHistory(items) { localStorage.setItem(HISTORY_KEY, JSON.stringify(items)); }
  function uuid() {
    return (crypto.randomUUID && crypto.randomUUID()) ||
      String(Date.now()) + "-" + Math.random().toString(16).slice(2);
  }

  function historySave(body) {
    if (!body || typeof body.expression !== "string" || !body.result || !("status" in body.result)) {
      return { status: 400, data: { error: { code: "INVALID_REQUEST", message: "Поле result обов’язкове" } } };
    }
    if (JSON.stringify(body.result).length > MAX_RESULT_BYTES) {
      return { status: 400, data: { error: { code: "RESULT_TOO_LARGE", message: "Результат занадто великий для збереження" } } };
    }
    const items = loadHistory();
    const duplicate = items.some(function (i) {
      return i.expression === body.expression && i.type === body.type && i.operation === body.operation;
    });
    if (duplicate) return { status: 409, data: { error: { code: "ALREADY_SAVED", message: "Це обчислення вже збережено" } } };
    const item = { id: uuid(), created_at: new Date().toISOString(), expression: body.expression,
                   type: body.type, operation: body.operation, result: body.result };
    items.unshift(item);
    try { storeHistory(items); } catch (e) {
      return { status: 400, data: { error: { code: "RESULT_TOO_LARGE", message: "Недостатньо місця в сховищі браузера" } } };
    }
    return { status: 201, data: { id: item.id } };
  }

  function historyDelete(id) {
    const items = loadHistory();
    const rest = items.filter(function (i) { return i.id !== id; });
    if (rest.length === items.length) return { status: 404, data: { error: { code: "NOT_FOUND", message: "Запис не знайдено" } } };
    storeHistory(rest);
    return { status: 204, data: null };
  }

  window.MathSolveHistory = { list: loadHistory, remove: historyDelete };

  // ---------- перехоплення fetch ----------
  const realFetch = window.fetch.bind(window);
  window.fetch = async function (url, init) {
    const path = typeof url === "string" ? url : url.url;
    const m = /\/api\/v1\/(.+)$/.exec(path);
    if (!m) return realFetch(url, init);
    const method = ((init && init.method) || "GET").toUpperCase();
    const body = init && init.body ? JSON.parse(init.body) : undefined;
    const route = m[1];
    let res;
    if (route === "validate" && method === "POST") {
      res = await callEngine("validate", body, TIMEOUTS.validate);
    } else if (route === "solve" && method === "POST") {
      res = await callEngine("solve", body, TIMEOUTS[body && body.type] || TIMEOUTS.numeric);
    } else if (route === "history" && method === "POST") {
      res = historySave(body);
    } else if (route === "history" && method === "GET") {
      res = { status: 200, data: loadHistory() };
    } else if (route.indexOf("history/") === 0 && method === "DELETE") {
      res = historyDelete(decodeURIComponent(route.slice(8)));
    } else if (route === "auth/logout") {
      res = { status: 204, data: null };
    } else {
      res = { status: 404, data: { error: { code: "NOT_FOUND", message: "Сторінку не знайдено" } } };
    }
    return new Response(res.status === 204 ? null : JSON.stringify(res.data),
      { status: res.status, headers: { "Content-Type": "application/json" } });
  };

  if (document.body && document.body.dataset.engine === "on") startWorker();
  else document.addEventListener("DOMContentLoaded", function () {
    if (document.body.dataset.engine === "on") startWorker();
  });
})();
