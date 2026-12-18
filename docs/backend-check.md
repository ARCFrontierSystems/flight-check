# Backend check

Flight Check reads your repository, and the [live check](live-check.md) reads your public site. Neither can see settings changed by hand in your backend's dashboard. In apps built quickly, that happens often: someone turns off row-level security on a table, or makes a storage bucket public, and the migration files still look fine. The backend check compares the hosted backend's real settings with what the repository says.

Supabase is supported today. The design allows other providers (for example AWS S3 public access and bucket policies) to be added later.

## How to run it

- Just ask: "check my Supabase", "is row-level security on?", "are my storage buckets public?", or "does my live database match my migrations?". Or type `/flight-check:backend`.
- During an audit: `/flight-check:audit --backend`. The results become evidence for the release decision, and data access and authorization are reassessed with them.

You need the Supabase CLI logged in (`supabase login`) and this folder linked to the project (`supabase link`). If a Supabase MCP server is connected instead, Claude can run the same read-only query through it; the auth settings comparison then shows as not checked.

## What happens

1. Flight Check writes the read-only query and the one command that runs it (`backend plan`). Nothing is sent yet.
2. Claude asks you to confirm the hosted project is yours or that you may check it. Only then does it run the command, which you approve at the prompt.
3. Flight Check compares the saved answers with your migrations and config file offline (`backend analyze`) and writes `backend-check.md` and `backend-check.json` under `.flight-check/evidence/backend/` (not committed).

The command runs two read-only things through your own CLI login:
- `supabase db query --remote --read-only` with one `SELECT` over Postgres's catalog: which tables have row-level security, the access policies, which storage buckets are public. It never selects from your own tables, so no row data comes back. Flight Check also checks that the query is a single read before writing it.
- `supabase config diff`, which compares hosted settings with your config file. It is read-only and never compares secret values.

Flight Check never asks for keys, passwords, or connection strings, and never saves them. The results keep settings and metadata only.

## What it checks

| Check | What it means |
|---|---|
| Row-level security off | A table the API exposes (`public` and any schemas in `[api] schemas`) has row-level security turned off, so anyone with the public key can read and change it. If the migrations turn it on, it was turned off by hand. |
| No policies | A table has row-level security but no policies, so the API cannot reach it. Fine if only the server uses it. Shown as worth a look. |
| Open policies | A policy for `anon` or `public` with the condition `true` lets anyone read or change data. |
| Policy drift | A policy exists live but in no migration (added by hand), or is in the migrations but not live (removed or never applied). |
| Public buckets | A storage bucket is public live but private or undefined in the repository. Buckets the repository makes public are shown as worth a look. |
| Auth settings | An auth setting differs from your config file, for example email confirmation turned off in the dashboard. |

Every problem cites both sides: the file and line in your repository, and the hosted project's saved answer.

If something cannot be read (the CLI is not logged in, the project is not linked, or a command failed), that check shows as not checked, and the control it supports stays unverified. It never counts as passed.

## Limits

It compares what Flight Check can parse from your SQL migrations and config file with a few catalog answers at that moment. Policies created in unusual ways (for example inside functions) may show as drift. It does not test the policies' logic beyond spotting ones that allow anyone, and it is not a certification or legal advice.
