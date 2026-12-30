# FeverCoach migration dashboard: agent guide

This repository is **public** and is served on GitHub Pages. What it does and how to run it are in [README.md](README.md).

`CLAUDE.md` and `GEMINI.md` are symlinks to this file. Edit this file only.

## Because this repository is public

- Do not write internal email addresses, intern personal details, customer or investor information, or company-internal rules here.
- Do not copy text from the private website repository, from Discord, or from internal documents into this repository. Link to it instead.
- Never commit keys, tokens, source data, or database contents.

## Where this fits

This dashboard is one part of the FeverCoach website migration (Wix to Next.js and Payload).

- Website and CMS code, plan, issues: `modocai/fevercoach-website` (private)
- Work status of record: GitHub Project #11 and its linked issues. This dashboard is a static snapshot of them. Always read its numbers together with the fetch time shown on the page.

Agents working from the maintainer's machine will find the shared project guide in the website repository's `AGENTS.md`.

## Working here

- Create worktrees inside this repository under `.worktrees/<short-name>/`, not under `/private/tmp`.
- Do not push to `main` directly. Open a pull request.
- The author of an intern pull request asks one other intern to review and approve it, not the maintainer.
- Keep decisions in files and issues, not in a single agent's private memory.
