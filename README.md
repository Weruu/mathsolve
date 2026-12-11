# MathSolve — веб-сервіс для розв’язання математичних задач

**Спробувати онлайн:** https://weruu.github.io/mathsolve/ — браузерна версія на GitHub Pages: те саме Python-ядро обчислень
(SymPy, NumPy) виконується у вашому браузері через Pyodide, історія зберігається локально.

Репозиторій: https://github.com/Weruu/mathsolve · Про проєкт: https://weruu.github.io/mathsolve/about.html · Документи курсової роботи: [`docs/kr/`](docs/kr/)

Курсова робота з дисципліни «Компоненти програмної інженерії», КПІ ім. Ігоря Сікорського,
ІП-41. Шифри: КПІ.ІП-41.045440.01.91 (ТЗ), 02.81 (ПЗ), 03.12 (текст програми).

MathSolve розв’язує:

- символьні задачі (SymPy): рівняння та системи, похідні, невизначені інтеграли (з кроками
  інтегрування), спрощення, розкладання на множники, розкриття дужок;
- числові задачі власними реалізаціями методів: задача Коші — класичний метод Рунге–Кутти
  4-го порядку з оцінкою похибки за правилом Рунге; корінь рівняння — метод Ньютона з аналітичною
  похідною; лінійне програмування — двофазний симплекс-метод із правилом Бленда в точній арифметиці.

Вираз вводиться в синтаксисі Python/SymPy або LaTeX, перевіряється під час введення (з позицією
помилки та попереднім переглядом формули), сервіс рекомендує тип і метод. Результат — у LaTeX,
з покроковим розв’язанням та інтерактивним графіком (Plotly.js); результати зберігаються в історії.

## Архітектура

```
Браузер ── HTTPS ──► nginx :443 (TLS, HSTS, CSP) ──► web (Flask, Jinja2, REST API, JWT)
                                                        │            └──► db (PostgreSQL 15, мережа data_net)
                                                        └── HTTP ──► nginx :8081 (least_conn, max_conns=3)
                                                                         └──► compute × N реплік (SymPy, NumPy)
```

| Шлях | Зміст |
|---|---|
| `compute/` | Обчислювальний мікросервіс: безпечний парсер (`safe_parser.py`), LaTeX-введення (`latex_input.py`), рекомендації (`recommend.py`), числові методи (`numeric.py`), ядро (`engine.py`), ізольовані процеси з лімітами (`worker.py`), HTTP (`app.py`) |
| `web/app/` | Веб-застосунок: фабрика (`__init__.py`), моделі (`models.py`), REST API (`api.py`), сторінки (`views.py`), менеджер задач (`task_manager.py`), безпека (`security.py`), шаблони та JavaScript |
| `nginx/nginx.conf` | TLS-проксі, заголовки безпеки, балансувальник обчислювального сервісу з контролем допуску |
| `docker-compose.yml` | Розгортання всіх сервісів однією командою |
| `tests/` | 142 тести pytest |
| `pages/` | Браузерна версія для GitHub Pages (Pyodide); збирання: `python pages/build_pages.py` → `docs/` |
| `loadtest/load_test.py`, `loadtest/smoke_check.py` | Навантажувальне тестування; наскрізна перевірка розгорнутого стеку (46 перевірок) |
| `docs/` | Діаграми, знімки екрана, результати вимірювань, генератори документів КР (`docs/build`) |

## Швидкий старт (Docker)

1. Створіть файл `.env` на основі `.env.example` і задайте випадкові секрети.
2. Покладіть сертифікат у `nginx/certs/server.crt` і `nginx/certs/server.key` або згенеруйте
   самопідписаний для локального тесту:
   ```
   openssl req -x509 -nodes -newkey rsa:2048 -days 365 -subj "/CN=localhost" -keyout nginx/certs/server.key -out nginx/certs/server.crt
   ```
3. Запустіть систему: `docker compose up -d --build`
4. Відкрийте `https://localhost/` (браузер попередить про самопідписаний сертифікат).

### Масштабування обчислювального сервісу

```
docker compose up -d --scale compute=4 --no-recreate
docker compose exec nginx nginx -s reload
```

Друга команда потрібна, щоб Nginx додав нові репліки до пулу. Кожна репліка приймає до трьох
одночасних задач; якщо всі зайняті, клієнт одразу отримує HTTP 503 з `Retry-After: 5`.

## Розробка і тести

```
pip install -r compute/requirements.txt -r web/requirements.txt -r requirements-dev.txt
python -m pytest -q
python -m pytest --cov=compute --cov=web/app --cov-report=term-missing
```

Тести веб-застосунку використовують SQLite і заглушку обчислювального сервісу, тому Docker для них
не потрібен.

Наскрізна перевірка і навантажувальний тест (стек має бути запущено):

```
python loadtest/smoke_check.py --base-url https://localhost
```


```
python loadtest/load_test.py --base-url https://localhost --users 100 --requests 10 --think 10 --out result.json
```

## Безпека

- Вираз ніколи не передається в `eval`, `exec`, `sympify` чи `parse_expr`: рядок розбирається модулем
  `ast`, дерево перевіряється за білим списком, а потім перетворюється на об’єкти SymPy власним обходом.
  Обмеження: 512 символів, глибина AST 40, 200 вузлів, модуль показника степеня ≤ 1000.
- Кожна задача виконується в окремому процесі: таймаут 5 с (символьні) і 10 с (числові),
  `RLIMIT_AS` = поточний розмір процесу + 512 МіБ, `RLIMIT_CPU`.
- Паролі — bcrypt (work factor 12); JWT (HS256, 60 хв) у HttpOnly cookie з CSRF-захистом; вихід
  анулює токен; не більше 5 спроб входу за хвилину для пари «IP + email».
- HTTPS (TLS 1.2/1.3), HSTS, CSP `default-src 'self'`, внутрішня мережа БД без виходу назовні.

## Ліцензії сторонніх бібліотек

Bootstrap 5.3.3 (MIT), MathJax 3.2.2 (Apache 2.0), plotly.js 4.1.1 (MIT) — розміщені локально в
`web/app/static/vendor/`.
