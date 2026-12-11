"""Список використаних джерел (ДСТУ 8302:2015). Нумерація – у порядку першого посилання."""

SOURCES = {
    "metod": "Методичні вказівки до курсової роботи з дисципліни «Компоненти програмної інженерії» / "
             "НТУУ «КПІ ім. Ігоря Сікорського», каф. ІПІ. Київ, 2025. 41 с.",
    "sommerville": "Sommerville I. Software Engineering. 10th ed. Boston : Pearson, 2016. 810 p.",
    "sympy": "Meurer A., Smith C. P., Paprocki M. et al. SymPy: symbolic computing in Python. "
             "PeerJ Computer Science. 2017. Vol. 3. Article e103. DOI: 10.7717/peerj-cs.103.",
    "burden": "Burden R. L., Faires J. D., Burden A. M. Numerical Analysis. 10th ed. Boston : "
              "Cengage Learning, 2016. 896 p.",
    "c4": "Brown S. The C4 model for visualising software architecture. URL: https://c4model.com "
          "(дата звернення: 20.11.2026).",
    "wolfram": "Wolfram|Alpha: Computational Intelligence. URL: https://www.wolframalpha.com "
               "(дата звернення: 05.10.2026).",
    "symbolab": "Symbolab – Math Solver. URL: https://www.symbolab.com (дата звернення: 05.10.2026).",
    "matlab": "MATLAB Online. The MathWorks, Inc. URL: https://www.mathworks.com/products/matlab-online.html "
              "(дата звернення: 05.10.2026).",
    "msmath": "Microsoft Math Solver. URL: https://math.microsoft.com (дата звернення: 05.10.2026).",
    "geogebra": "GeoGebra Calculator Suite. URL: https://www.geogebra.org (дата звернення: 05.10.2026).",
    "butcher": "Butcher J. C. Numerical Methods for Ordinary Differential Equations. 3rd ed. "
               "Chichester : Wiley, 2016. 513 p.",
    "hairer": "Hairer E., Nørsett S. P., Wanner G. Solving Ordinary Differential Equations I: Nonstiff "
              "Problems. 2nd ed. Berlin : Springer, 1993. 528 p.",
    "scipy": "Virtanen P., Gommers R., Oliphant T. E. et al. SciPy 1.0: fundamental algorithms for "
             "scientific computing in Python. Nature Methods. 2020. Vol. 17. P. 261–272. "
             "DOI: 10.1038/s41592-019-0686-2.",
    "dantzig": "Dantzig G. B., Thapa M. N. Linear Programming 1: Introduction. New York : Springer, "
               "1997. 435 p.",
    "bland": "Bland R. G. New finite pivoting rules for the simplex method. Mathematics of Operations "
             "Research. 1977. Vol. 2, No. 2. P. 103–107.",
    "pyast": "ast – Abstract Syntax Trees. Python 3.11 documentation. URL: "
             "https://docs.python.org/3.11/library/ast.html (дата звернення: 12.10.2026).",
    "bpmn": "Business Process Model and Notation (BPMN). Version 2.0.2. Object Management Group, 2013. "
            "URL: https://www.omg.org/spec/BPMN/2.0.2 (дата звернення: 08.10.2026).",
    "uml": "OMG Unified Modeling Language (OMG UML). Version 2.5.1. Object Management Group, 2017. "
           "URL: https://www.omg.org/spec/UML/2.5.1 (дата звернення: 18.10.2026).",
    "iso25010": "ISO/IEC 25010:2011. Systems and software engineering – Systems and software Quality "
                "Requirements and Evaluation (SQuaRE) – System and software quality models. Geneva : "
                "ISO, 2011. 34 p.",
    "flask": "Flask Documentation (3.1.x). Pallets Projects. URL: https://flask.palletsprojects.com "
             "(дата звернення: 25.10.2026).",
    "sqlalchemy": "SQLAlchemy 2.0 Documentation. URL: https://docs.sqlalchemy.org/en/20/ "
                  "(дата звернення: 25.10.2026).",
    "postgres": "PostgreSQL 15 Documentation. The PostgreSQL Global Development Group. URL: "
                "https://www.postgresql.org/docs/15/ (дата звернення: 25.10.2026).",
    "docker": "Docker Docs: Docker Compose. Docker Inc. URL: https://docs.docker.com/compose/ "
              "(дата звернення: 01.11.2026).",
    "nginx": "NGINX Documentation: Module ngx_http_upstream_module. URL: "
             "https://nginx.org/en/docs/http/ngx_http_upstream_module.html (дата звернення: 01.11.2026).",
    "jwt": "Jones M., Bradley J., Sakimura N. JSON Web Token (JWT) : RFC 7519. IETF, 2015. URL: "
           "https://www.rfc-editor.org/rfc/rfc7519 (дата звернення: 28.10.2026).",
    "bcrypt": "Provos N., Mazières D. A Future-Adaptable Password Scheme. Proceedings of the USENIX "
              "Annual Technical Conference. Monterey, 1999. P. 81–91.",
    "owasp": "OWASP Top Ten 2021. OWASP Foundation. URL: https://owasp.org/Top10/ "
             "(дата звернення: 28.10.2026).",
    "mathjax": "MathJax 3.2 Documentation. URL: https://docs.mathjax.org/en/v3.2-latest/ "
               "(дата звернення: 03.11.2026).",
    "plotly": "Plotly JavaScript Open Source Graphing Library. URL: https://plotly.com/javascript/ "
              "(дата звернення: 03.11.2026).",
    "bootstrap": "Bootstrap 5.3 Documentation. URL: https://getbootstrap.com/docs/5.3/ "
                 "(дата звернення: 03.11.2026).",
    "pytest": "pytest Documentation. URL: https://docs.pytest.org (дата звернення: 20.11.2026).",
    "radon": "Radon Documentation: Introduction to Code Metrics. URL: "
             "https://radon.readthedocs.io/en/latest/intro.html (дата звернення: 20.11.2026).",
    "mccabe": "McCabe T. J. A Complexity Measure. IEEE Transactions on Software Engineering. 1976. "
              "Vol. SE-2, No. 4. P. 308–320.",
    "little": "Little J. D. C. A Proof for the Queuing Formula: L = λW. Operations Research. 1961. "
              "Vol. 9, No. 3. P. 383–387.",
    "fowler": "Fowler M. Patterns of Enterprise Application Architecture. Boston : Addison-Wesley, "
              "2002. 533 p.",
    "newman": "Newman S. Building Microservices: Designing Fine-Grained Systems. 2nd ed. Sebastopol : "
              "O’Reilly Media, 2021. 612 p.",
    "dstu8302": "ДСТУ 8302:2015. Інформація та документація. Бібліографічне посилання. Загальні "
                "положення та правила складання. [Чинний від 2016-07-01]. Київ : ДП «УкрНДНЦ», 2016. 16 с.",
    "playwright": "Playwright for Python. Microsoft. URL: https://playwright.dev/python/ "
                  "(дата звернення: 25.11.2026).",
}


class Refs:
    def __init__(self):
        self.order: list[str] = []

    def num(self, key: str) -> int:
        if key not in SOURCES:
            raise KeyError(key)
        if key not in self.order:
            self.order.append(key)
        return self.order.index(key) + 1

    def cite(self, *keys: str) -> str:
        return "[" + ", ".join(str(self.num(k)) for k in keys) + "]"

    def items(self) -> list[str]:
        return [SOURCES[k] for k in self.order]
