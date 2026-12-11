/* MathSolve (GitHub Pages): Web Worker з Python-ядром у Pyodide.
 * Завантажує Pyodide, SymPy, NumPy і модулі compute/ без змін; відповідає на запити
 * {id, kind, body} повідомленням {id, status, data}. Окремий потік не блокує інтерфейс,
 * а примусове завершення воркера головним потоком реалізує ліміт часу обчислення. */
"use strict";

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.3/full/";
const MODULES = ["__init__.py", "errors.py", "latex_input.py", "safe_parser.py",
                 "numeric.py", "recommend.py", "engine.py"];

importScripts(PYODIDE + "pyodide.js");

const ready = (async function () {
  const py = await loadPyodide({ indexURL: PYODIDE });
  await py.loadPackage(["sympy", "numpy"]);
  py.FS.mkdirTree("/app/compute");
  const files = await Promise.all(MODULES.map(async function (name) {
    const resp = await fetch("py/compute/" + name);
    if (!resp.ok) throw new Error("Не вдалося завантажити " + name);
    return [name, await resp.text()];
  }));
  files.forEach(function (f) { py.FS.writeFile("/app/compute/" + f[0], f[1]); });
  const bridge = await (await fetch("py/bridge.py")).text();
  py.FS.writeFile("/app/bridge.py", bridge);
  py.runPython("import sys; sys.path.insert(0, '/app'); import bridge");
  // Прогрів: перший виклик lambdify і SymPy-розв’язувача займає найбільше часу
  py.runPython("bridge.handle('solve', '{\"expression\": \"x**2 - 1 = 0\", \"type\": \"symbolic\", \"operation\": \"solve\"}')");
  return py.globals.get("bridge").handle;
})();

ready.then(function () { postMessage({ ready: true }); },
           function (err) { postMessage({ ready: false, error: String(err) }); });

onmessage = async function (event) {
  const msg = event.data;
  try {
    const handle = await ready;
    const out = JSON.parse(handle(msg.kind, JSON.stringify(msg.body || {})));
    postMessage({ id: msg.id, status: out.status, data: out.data });
  } catch (err) {
    postMessage({ id: msg.id, status: 500,
                  data: { error: { code: "COMPUTE_FAILED", message: "Внутрішня помилка обчислювача" } } });
  }
};
