# AcadBot

A self-hosted chatbot for schools, colleges and training institutes. Students ask the bot about their classes, teachers and attendance instead of bothering staff. Each institute runs its own copy, on its own server and domain, with its own AI provider key. Nothing is shared between institutes.

What it does today:

1. **Institute setup.** Name, logo, type (school, university or training institute), what you call a class group (class, semester, batch), and a free-text note the bot can share with students (timings, fees, rules).
2. **People.** The administrator creates staff accounts with any academic title (Teacher, Professor, Assistant Professor, HOD, Account Maintainer and so on; every title has the same power) and imports students from a CSV list. Classes and sections that do not exist yet are created by the import.
3. **Attendance.** Teachers upload attendance as CSV, Excel or PDF. The server works out percentages and how many classes a student can still miss. The AI never does the arithmetic.
4. **Student chat.** A student sees their own class, teachers and attendance, and asks questions in plain language. The bot is only ever given that student's own data, never their name or login ID.
5. **Web frontend with two looks.** A retro pixel style (the default for students) and an easy-to-read plain style (the default for teachers and administrators); the administrator chooses the look for each side. Plain HTML, CSS and JavaScript, served by the same container. No build step. You can turn it off and connect your own site to the API instead.
6. **Your choice of AI provider.** OpenAI, Google Gemini, Anthropic Claude, DeepSeek or Groq, set from the admin console.

Not built yet: answering from uploaded documents (syllabus, circulars), and the queue of unanswered questions for teachers. See [what it does not do yet](docs/limitations.md).

## Run it

You need Docker with Compose, and a server or computer to run it on.

1. `cp .env.example .env`, then fill in `POSTGRES_PASSWORD`, `SETUP_TOKEN`, `JWT_SECRET` and `SECRETS_KEY`. The file shows the command that generates each one.
2. `docker compose up -d --build`
3. Open http://localhost:8000. The first screen is the setup wizard. Enter your `SETUP_TOKEN`, your institute's details and the first administrator.
4. Sign in as that administrator, open **AI assistant**, choose a provider, paste its key and press **Test the connection**.

Then follow the [guide](docs/guide.md) to add structure, staff and students. To put it on a real domain with HTTPS, see [deployment](docs/deployment.md).

## More documentation

1. [Guide](docs/guide.md): what the administrator, teachers and students do, and the exact file formats.
2. [Deployment](docs/deployment.md): every setting, HTTPS, backups, upgrades, API-only mode.
3. [API](docs/api.md): signing in and the main endpoints, for connecting your own website.
4. [Limitations](docs/limitations.md): what it does not do yet, and what you should know about privacy before turning on the AI.

Interactive API documentation is served at `/api/docs` while the app runs.

## Develop and test

Needs Python 3.11, Node 22 and a PostgreSQL for the tests.

```
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
docker run -d --name acadbot-test-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=acadbot_test -p 5433:5432 pgvector/pgvector:pg16
.venv/bin/pytest -q
node --test tests/js/*.test.mjs
```

The Python tests read `TEST_DATABASE_URL` (default `postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test`) and refuse to run against any database whose name does not end in `_test`. The JavaScript tests cover the frontend's logic; the screens themselves are checked in a real browser.

## License

MIT. See `LICENSE`.
