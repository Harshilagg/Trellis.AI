# Getting started

Everything runs on your own computer. You need about 2 GB of free disk space. It is tested on macOS and
Linux.

## Install

**Without Docker.** You need [Python 3.11 or newer with uv](https://docs.astral.sh/uv/) and
[Node.js 20.9 or newer](https://nodejs.org).

```bash
git clone https://github.com/Harshilagg/Trellis.AI trellis
cd trellis
uv sync --extra app
npm --prefix frontend ci
uv run trellis app start
```

**To compare models, or to use the AI grader,** add a free key of your own. Copy `.env.example` to `.env`, fill in
the key, and start with that file. Git ignores `.env`.

```bash
cp -n .env.example .env
uv run --env-file .env trellis app start
```

**With Docker.** You need Docker only.

```bash
git clone https://github.com/Harshilagg/Trellis.AI trellis
cd trellis
cp -n .env.example .env
```

Set two values in `.env`, then run `docker compose up --build`:

- `TRELLIS_SECRET_KEY` encrypts your systems' keys. Make one with `openssl rand -hex 32`, and keep it: without it,
  you have to enter the keys again.
- `TRELLIS_ACCESS_PASSWORD`, at least 12 characters. The browser asks for it; the name beside it can be anything.

A system that runs on your own computer has the address `http://host.docker.internal:PORT` from inside
Docker, not `localhost`.

Either way, open `http://127.0.0.1:3000`. It answers only on this computer.

## Let others reach it

There is no account and no sign-in, so the app listens only to your own computer. To open it to your network, set
an access password first:

```bash
TRELLIS_ACCESS_PASSWORD='at least 12 characters' uv run trellis app start --host 0.0.0.0
```

- **Without the password it refuses to start** on any address that others could reach.
- **With it, every page and every API call asks for it.** Scripts use an API token from Settings instead.
- **Put HTTPS in front.** Otherwise others on the same network can read the password and your data.
- Everyone who knows the password sees and changes the same data.

## Your first score

1. **Open the app** at `http://127.0.0.1:3000/evals`. There is no account to create.
2. **Connect a system.** Give its address, and a key if it needs one, then test the connection. See
   [Connect a system](connect-a-system.md).
3. **Ask it one question** in the playground, to see that all is well.
4. **Start a run** with the public sample dataset, limited to 5 cases. This needs no AI grader, because code
   checks every sample case.
5. **Read the result.** Five cases give a very wide likely range. That is expected; see
   [Read a score](reading-a-score.md).

Then write 15 to 30 cases about your own product. See [Write test cases](client-case-format.md).

## Stop, update, remove

- **Stop** with Ctrl+C. A run in progress goes on the next time you start.
- **Update** with `git pull`, then the install steps again. Your data isn't touched.
- **Remove your data** in Settings with "Delete all data", or delete the folder `~/.trellis/app`. With
  Docker, run `docker compose down --volumes`.
