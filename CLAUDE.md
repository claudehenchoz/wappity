# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`rps-games` (package `rps_games/`) scrapes Rock Paper Shotgun's weekly *"What are we all playing this weekend?"* comment threads, uses DeepSeek to extract game mentions, normalizes titles via IGDB, and publishes a generated markdown library under `library/`. A GitHub Action (`.github/workflows/weekly.yml`) runs `rps-games weekly` every Thursday and commits `library/`, `data/aliases.json` and `README.md` as `github-actions[bot]`.

## Commands

Python 3.13+, managed with uv. There is no test suite, linter or formatter configured.

```sh
uv sync
uv run rps-games render                      # rebuild library/*.md, SVG charts, last-3-months.html and README block from library/data/ (no network, no API) — the safe way to check rendering changes
uv run rps-games thread <URL> --parse-only   # fetch + parse only, writes data/thread-<id>/comments.json (no LLM/IGDB)
uv run rps-games thread <URL> [--save]       # full pipeline for one thread; --save adds it to the library
uv run rps-games weekly [--backfill-weeks N] [--force]
```

Full runs need `DEEPSEEK_API_KEY`; `TWITCH_CLIENT_ID`/`TWITCH_CLIENT_SECRET` are optional (without them `resolve.py` falls back to fuzzy clustering of titles, no release years). The CLI uses relative paths (`library/`, `README.md`, `data/`), so run it from the repo root.

## Architecture

Pipeline (`pipeline.process_thread`): `fetch` → `parse` → `extract` → `resolve` → aggregate → `WeekResult`.

- **discover.py** finds thread URLs from RPS monthly archive pages (`/archive/YYYY/MM`); **fetch.py** reads the article for its publish date and the comment thread id (alphanumeric hashid), then downloads `/community/thread/<id>`. Raw HTML is cached in `data/raw/`. RPS requests go through `curl_cffi` impersonating desktop Chrome (`fetch.client`), because RPS returns 403 to plain `httpx`; its `raise_for_status()` returns `None`, so don't chain it. DeepSeek and IGDB calls still use `httpx`.
- **extract.py** batches comments by character count (`--batch-chars`) and calls DeepSeek via **llm.py** (`llm.parse_json`: plain `httpx` POST to the chat-completions API in JSON mode, the Pydantic model's JSON schema appended to the system prompt, reply validated with Pydantic, retried on bad JSON/429/5xx), 4 threads in parallel. Results are cached in `data/thread-<id>/extractions.json` keyed by **model** then comment id; failed batches/skipped ids get up to two more rounds in the same run (Actions keeps no cache between runs). `process_thread` raises if any comment is still unextracted, so a partial or empty week is never saved to the library.
- **resolve.py** maps each normalized title (`norm()`) to a `Game` key (`igdb:<id>` or `title:<norm>`). Clear fuzzy IGDB matches are accepted directly; ambiguous ones go to the LLM for a pick. Every result is persisted to `data/aliases.json`, which is shared across threads, committed, and **only ever added to — existing entries are never overwritten** (that's how manual fixes stick).
- **pipeline.py** aggregates per game, counting each commenter once: `players` = relations in `PLAYED` (`playing`/`finished`/`dropped`), `mentioners` = any relation. Ranking: players, mentioners, likes, name. Writes `games.csv`/`mentions.csv` to `data/thread-<id>/` (gitignored).
- **library.py**: `library/data/<date>-<number>.json` (serialized `WeekResult`) is the source of truth. `render()` regenerates every week page, `last-3-months.md` (91-day window), `index.md`, the light/dark heatmap SVGs (**chart.py**, top 20 games), `last-3-months.html` (**interactive.py**: self-contained vanilla-JS heatmap of every game in the window, with search/sort/detail panel; reuses `chart.BINS`/`chart.THEMES`), and the README block. `window_stats()` is the shared per-game aggregation for the 3-month views. Rendering is deterministic and `_write` skips unchanged files, so a re-render with no new data should produce no diff.

## Things to be careful about

- Never hand-edit anything under `library/` except `library/data/*.json`; it's all regenerated.
- The README block between the `library:start` / `library:end` HTML comment markers is rewritten on every run (only the first pair is replaced). Don't write the literal marker strings anywhere else in `README.md`, e.g. in documentation — that previously caused the block to be duplicated/clobbered.
- Changing `WeekResult`/`GameRow`/`MentionRow` fields breaks `from_json` on the existing committed JSON files; migrate them or keep fields backward compatible.
- `library.save` deletes any existing `*-<number>.json` before writing, since a thread's publish date (part of the filename) can change.
- `weekly` exits non-zero only if every selected thread failed; partial failures are retried on the next run because missing weeks aren't in `library/data/`.
- Default model is `deepseek-flash` (DeepSeek-V4.1-Flash), defined once as `llm.DEFAULT_MODEL`. DeepSeek effort levels are `low`/`high`/`max` (no `medium`). Check `GET https://api.deepseek.com/models` for current model ids.
- Without Twitch credentials, `resolve.py` writes `cluster` entries into `data/aliases.json` that are never overwritten. To test a full run locally without IGDB, point `--data` at a scratch directory holding a copy of `aliases.json`.
- `library/last-3-months.html` is published to GitHub Pages (`library.SITE_URL`) as `index.html` by `.github/workflows/pages.yml`. `weekly.yml` calls it as a second job, because pushes made with `GITHUB_TOKEN` don't trigger other workflows; it also runs on manual pushes that change the HTML. Pages must be set to *Source: GitHub Actions* once in the repo settings. Links back to the repo use absolute `library.REPO_URL` URLs.
- The workflow guard skips a scheduled trigger only on Thursday before 16:00 Zurich time, so a trigger GitHub delays into Friday still runs.
