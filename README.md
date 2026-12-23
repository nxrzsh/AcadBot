# AcadBot

A self-hosted chatbot for schools, colleges and training institutes. Students ask the bot about their classes, teachers and attendance instead of bothering staff. Each institute runs its own copy, on its own server and domain, with its own AI provider key. Nothing is shared between institutes.

What it does today:

1. **Institute setup.** Name, logo, type (school, university or training institute), what you call a class group (class, semester, batch), and a free-text note the bot can share with students (timings, fees, rules).
2. **People.** The administrator creates staff accounts with any academic title (Teacher, Professor, Assistant Professor, HOD, Account Maintainer and so on; every title has the same power) and imports students from a CSV list. Classes and sections that do not exist yet are created by the import.
3. **Attendance.** Teachers upload attendance as CSV, Excel or PDF. The server works out percentages and how many classes a student can still miss. The AI never does the arithmetic.
4. **Documents.** Teachers and the administrator upload PDF, Word, Markdown or text files (rules, syllabi, circulars), for the whole institute or for one section. The bot answers from the passages that match the question, only from documents the student is allowed to see, shows which documents it used, and says so when it cannot answer. The files are read by a small search model that runs inside the container, so the text of your documents is never sent to anyone except your AI provider, in the few passages that match a question.
5. **Unanswered questions.** What the bot could not answer is listed for the staff of that section (and the administrator), counted and without any name, so they can add the missing document or answer.
6. **Student chat.** A student sees their own class, teachers and attendance, and asks questions in plain language. The bot is only ever given that student's own data, never their name or login ID.
7. **Web frontend with two looks.** A retro pixel style (the default for students) and an easy-to-read plain style (the default for teachers and administrators); the administrator chooses the look for each side. Plain HTML, CSS and JavaScript, served by the same container. No build step. You can turn it off and connect your own site to the API instead.
8. **Your choice of AI provider.** OpenAI, Google Gemini, Anthropic Claude, DeepSeek or Groq, set from the admin console.

Not built yet: grades and fees, languages other than English. See [what it does not do yet](docs/limitations.md).

## Run it

You need Docker with Compose, and a server or computer to run it on.

1. `cp .env.example .env`, then fill in `POSTGRES_PASSWORD`, `SETUP_TOKEN`, `JWT_SECRET` and `SECRETS_KEY`. The file shows the command that generates each one.
2. `docker compose up -d --build`
3. Open http://localhost:8000. The first screen is the setup wizard. Enter your `SETUP_TOKEN`, your institute's details and the first administrator.
4. Sign in as that administrator, open **AI assistant**, choose a provider, paste its key and press **Test the connection**.

Then follow the [guide](docs/guide.md) to add structure, staff and students. To put it on a real domain with HTTPS, see [deployment](docs/deployment.md).

## How well does the document search work?

Measured on an invented school: 10 documents, 40 questions that have an answer and 20 that should get none (not covered, off topic, or about another section), with the real search model. Numbers are for comparing settings, not a promise about your documents.

1. **Finding the right document.** A document holding the answer was the first passage for 97.5% of questions, among the first three for 100%, and the average reciprocal rank was 0.99.
2. **Meaning versus keywords.** Meaning-only search was a little better on this small set (100% first). Keyword-only was worst (92.5%; 80% on questions about form numbers and rule codes). Hybrid is kept because exact codes matter in large collections; on 10 documents it did not show an advantage, and larger sets have not been tried.
3. **Saying nothing when there is nothing.** Passages below a similarity of 0.6 are dropped (`RAG_MIN_SIMILARITY`). That keeps the right passage for 95% of answerable questions and removes every off-topic passage. It cannot separate "not covered" from "covered": a question about the canteen menu scores like a real answer about heaters. That is left to the AI, which is told to start its reply with a marker when the passages do not answer; whether a given provider obeys is **not verified for you until you run `python -m evaluation.provider_check`** (see [Deployment](docs/deployment.md)).
4. **Section privacy.** No passage from a document the asker may not see came back at any setting. The scope is applied inside the database query before anything is ranked.
5. **Suggested questions.** Each document gets up to 4 questions with answers, written by your provider and checked against the search; students see them as buttons and a matching question skips the provider call. Similarity cannot tell a reworded question from a look-alike that needs a different answer (a reworded question scored 0.68 to 0.93, "bus leave" against "bus return" 0.94), so reuse is limited to the same question by default (`SUGGESTION_REUSE_MIN_SIMILARITY=0.95`). The measurement used 19 rewordings and 15 look-alikes, a small set.

Run it yourself: `python -m evaluation.run` (stand-in model, any machine) or `python -m evaluation.run --real` (the real model; the full table is in `evaluation/results_real_model.txt`). It needs a scratch database whose name ends in `_test` or `_eval`.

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

The test database must be the `pgvector/pgvector` image, not plain PostgreSQL: the migrations create the `vector` extension.

The Python tests use a model-free stand-in for the search model, so they run offline. They read `TEST_DATABASE_URL` (default `postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test`) and refuse to run against any database whose name does not end in `_test`. The JavaScript tests cover the frontend's logic; the screens themselves are checked in a real browser.

## License

MIT. See `LICENSE`.
