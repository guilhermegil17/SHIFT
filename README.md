# 🕐 Turno (Python) — Gestão Simples de Turnos

Reescrita completa do repositório [`guilhermegil17/turno-gpk`](https://github.com/guilhermegil17/turno-gpk) utilizando **Python** como linguagem base (**FastAPI + Uvicorn + SQLite + HTML renderizado no servidor**).

Toda a lógica de autenticação, persistência, calendário, notificações, trocas de turno, faltas/atrasos e relatórios foi portada para Python — sem depender de JavaScript no cliente nem de `localStorage`.

---

## 📂 Estrutura do Projeto

```text
turno-gpk-python/
├── main.py                  # Ponto de entrada FastAPI/Uvicorn
├── requirements.txt         # Dependências Python
├── static/
│   └── style.css            # Estilos completos da aplicação
├── turno/
│   ├── __init__.py
│   ├── config.py            # Caminhos, base de dados e chave secreta
│   ├── database.py          # Esquema SQLite + seed de demonstração
│   ├── auth.py              # Hash scrypt e cookies assinados (HMAC-SHA256)
│   ├── models.py            # Schemas Pydantic para a API REST
│   ├── utils.py             # Datas, semanas, cálculo de horas e atrasos
│   ├── services.py          # Lógica completa (api.js + faltas-atrasos.js)
│   ├── views.py             # Páginas HTML renderizadas em Python (com html.escape)
│   ├── routes_pages.py      # Rotas HTML e formulários (gerente/funcionário)
│   └── routes_api.py        # API REST JSON (/api/*)
└── tests/
    └── test_turno.py        # Testes unitários e de integração HTTP
```

---

## 🗄️ Equivalência com o Repositório Original

| Original (`turno-gpk`) | Versão Python (`turno-gpk-python`) |
|---|---|
| `index.html` + `js/login.js` | `GET /`, `POST /login` + `render_login_page()` |
| `js/auth.js` (`localStorage`, texto simples) | `turno/auth.py` (hash `scrypt` + cookie `HttpOnly` assinado) |
| `js/api.js` (`tables/*`) | `turno/services.py` + `turno/database.py` (SQLite) + `turno/routes_api.py` (`/api/*`) |
| `js/notifications.js` | `services.py` + modal server-side em `views.py` (`/notificacoes/*`) |
| `js/calendar.js` | Calendário semanal em `views.py` + modal de detalhes do dia |
| `js/faltas-atrasos.js` | `marcar_falta`, `marcar_atraso`, `registrar_horas`, relatórios em `services.py` e no modal do dia |
| `dashboard-gerente.html` + `js/dashboard-gerente.js` | `GET /gerente` + `POST /gerente/*` |
| `dashboard-funcionario.html` + `js/dashboard-funcionario.js` | `GET /funcionario` + `POST /funcionario/*` |
| `css/style.css` | `static/style.css` |

---

## 🔐 Credenciais de Demonstração

A base SQLite (`data/turno.db`) é criada automaticamente na primeira execução com as contas originais:

- **Gerente**: `gerente@turno.com` / `gerente123`
- **Funcionários**:
  - `joao@turno.com` / `func123`
  - `ana@turno.com` / `func123`
  - `pedro@turno.com` / `func123`

---

## 🚀 Como Executar

```bash
cd turno-gpk-python
pip install -r requirements.txt
python3 main.py
```

Depois abre: `http://localhost:8000` (ou `/docs` para a documentação OpenAPI/Swagger da API REST).

### Variáveis de ambiente opcionais
- `TURNO_DB_PATH`: caminho personalizado para o ficheiro SQLite (por omissão `data/turno.db`).
- `TURNO_SECRET_KEY`: chave secreta para assinatura de cookies de sessão.

---

## ✅ Testes

```bash
python3 -m unittest discover -s tests -v
```

---

## 🛠️ Melhorias de Segurança e Correções Incluídas

- Senhas guardadas com **`scrypt`** em vez de texto simples.
- Sessão via **cookie `HttpOnly` assinado** (`HMAC-SHA256`) em vez de `localStorage`.
- Escape automático de HTML (`html.escape`) contra XSS em todas as tabelas/notificações.
- Correção do cálculo de segunda-feira aos domingos (`get_monday` / `get_week_dates`).
- Suporte a turnos que atravessam a meia-noite no cálculo de horas.
- Correção da listagem de trocas aprovadas do funcionário (agora mostra sempre o turno original em vez de `N/A`).
- Ações de `faltas-atrasos.js` integradas diretamente no modal de detalhes do dia do calendário do gerente.
