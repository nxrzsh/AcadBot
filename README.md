# AcadBot

A self-hosted chatbot for academic institutions. Students ask the bot instead of bothering teachers; each institute runs its own copy on its own server and domain.

**Status: being rebuilt.** The first release is under construction (PostgreSQL API, roles, setup, AI provider choice are in; student import, attendance, chat and the pixel frontend are next). The earlier prototype is in the git history. Full documentation arrives with the release.

## Run it

1. `cp .env.example .env` and fill in `POSTGRES_PASSWORD`, `SETUP_TOKEN`, `JWT_SECRET` and `SECRETS_KEY` (the file shows how to generate each).
2. `docker compose up -d --build`
3. Open http://localhost:8000. With no institute configured, call `POST /api/setup` with the `X-Setup-Token` header (see `/api/docs`) to create the institute and its first admin.

The interactive API documentation is at `/api/docs`. Set `FRONTEND_ENABLED=false` to run the API only and connect your own site.

## Develop and test

Needs Python 3.11 and a PostgreSQL for the tests.

```
python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
docker run -d --name acadbot-test-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=acadbot_test -p 5433:5432 postgres:16
.venv/bin/pytest -q
```

Tests read `TEST_DATABASE_URL` (default `postgresql+asyncpg://postgres:postgres@localhost:5433/acadbot_test`).

## Roles

1. **Admin:** sets up the institute, accounts, AI provider and structure.
2. **Staff:** any academic title (teacher, professor, assistant professor, HOD and so on); all titles have the same power.
3. **Student:** chats and sees their own records only.

## License

MIT. See `LICENSE`.
