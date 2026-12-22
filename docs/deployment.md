# Deployment

AcadBot is two containers: the app and a PostgreSQL database. Everything your institute stores lives in one Docker volume called `pgdata`.

## What you need

1. A computer or server with Docker and Docker Compose. 1 GB of memory and a few GB of disk are plenty for a school-sized institute.
2. For students to reach it from home: a domain name pointing at that server, and ports 80 and 443 open.
3. An API key from an AI provider (OpenAI, Google Gemini, Anthropic, DeepSeek or Groq). The institute owns and pays for this key.

## Settings (`.env`)

Copy `.env.example` to `.env`. Never commit or share `.env`.

Required:

1. `POSTGRES_PASSWORD`: password for the bundled database.
2. `SETUP_TOKEN`: 16 or more characters. Typed once into the setup wizard to prove you own the server. Anyone who can reach the site before setup finishes could otherwise claim it.
3. `JWT_SECRET`: 32 or more characters. Signs sign-in tokens. The app refuses to start with a placeholder. Changing it signs everybody out.
4. `SECRETS_KEY`: encrypts the AI provider key stored in the database. **Back this up.** If you lose it, the saved provider key cannot be read and you must paste it again. Changing it has the same effect.

Optional:

1. `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`: an AI provider for first start. Whatever the administrator saves in the console wins from then on.
2. `JWT_EXPIRE_MINUTES` (default 480): how long a sign-in lasts.
3. `CHAT_MAX_PER_MINUTE` (default 10): questions per student per minute. `0` turns the limit off. This limit and the one-question-at-a-time rule are kept in memory per app process, so they reset when the app restarts.
4. `LOGIN_WINDOW_SECONDS`, `LOGIN_MAX_FAILS_PER_USER`, `LOGIN_MAX_FAILS_PER_IP`: failed-sign-in throttling.
5. `MAX_REQUEST_BYTES` (default 5 MB): largest request the API accepts. Individual upload endpoints enforce 2 MB for student lists and attendance files and 1 MB for logos.
6. `FRONTEND_ENABLED` (default `true`): set `false` to run the API only and connect your own site.
7. `CORS_ORIGINS`: comma-separated web addresses allowed to call the API from a browser. Only needed when your own site is on a different address.
8. `APP_PORT` (default 8000): the port the app is published on.

## Start, stop, update

1. Start: `docker compose up -d --build`. The database structure is brought up to date automatically on every start.
2. Stop: `docker compose down`. Your data stays in the volume.
3. Update: `git pull`, then `docker compose up -d --build`. Back up first (below).
4. Look at the logs: `docker compose logs -f app`.
5. Health check for monitoring: `GET /api/health`.

`docker compose down -v` deletes the volume and therefore all your data. Do not use `-v` unless you mean it.

## HTTPS on your own domain

Students sign in with passwords, so use HTTPS on anything reachable from the internet.

1. Point your domain's DNS at the server.
2. In `.env`, set `DOMAIN=chat.your-institute.example`, `APP_BIND=127.0.0.1` and `FORWARDED_ALLOW_IPS=*`, and set `CORS_ORIGINS=https://chat.your-institute.example`.
3. `docker compose --profile https up -d --build`

Caddy fetches and renews the certificate by itself. `APP_BIND=127.0.0.1` makes the app unreachable except through Caddy, which is what makes `FORWARDED_ALLOW_IPS=*` safe: the app then trusts the real visitor address Caddy passes on, so sign-in throttling counts each visitor separately. Never set `FORWARDED_ALLOW_IPS=*` while the app is directly reachable from the internet.

If you already run your own proxy or load balancer instead, leave the `https` profile off, point the proxy at the app port, and set `FORWARDED_ALLOW_IPS` to your proxy's address.

## Backups

The database holds everything: accounts, structure, attendance, chat history, the encrypted provider key and the logo.

Back up (a file you can copy anywhere safe):

```
docker compose exec -T postgres pg_dump -U acadbot -d acadbot -Fc > acadbot-$(date +%F).dump
```

Restore into a fresh install (start the stack once so the database exists, then):

```
docker compose exec -T postgres pg_restore -U acadbot -d acadbot --clean --if-exists < acadbot-2026-01-15.dump
```

Keep your `.env` (especially `SECRETS_KEY`) with the backup. Test a restore on a spare machine before you rely on it. Backups contain student data, so store them as carefully as the live system.

## API only

Set `FRONTEND_ENABLED=false` and the app serves only `/api`. Put your own website in front of it, add its address to `CORS_ORIGINS`, and see the [API guide](api.md).

## Running without Docker

Needs Python 3.11 and your own PostgreSQL 16. Set `DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname` in `.env`, install `requirements.txt`, run `alembic upgrade head`, then `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
