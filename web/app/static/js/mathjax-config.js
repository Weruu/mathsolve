// Конфігурація MathJax винесена в окремий файл, щоб політика CSP не дозволяла вбудовані скрипти.
window.MathJax = {
  tex: { inlineMath: [["\\(", "\\)"]], displayMath: [["\\[", "\\]"]] },
  svg: { fontCache: "global" },
  startup: { typeset: false },
};
