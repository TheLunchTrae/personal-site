# Development

The site is a Next.js (App Router) project exported as static files and hosted
on GitHub Pages. See [deployment.md](deployment.md) for how it ships.

## Stack

- Next.js 16 with `output: "export"`, React 19, and TypeScript in strict mode
- Tailwind CSS 4
- Bun 1.5, which installs packages, runs the scripts and tests, and lints,
  formats, and type-checks the code
- Knip for unused code and dependencies
- Blender, Playwright, and glTF Transform for the 3D scenes; see [3d.md](3d.md)

[mise](https://mise.jdx.dev/) installs the tools and runs the tasks. The setup
follows the TypeScript profile of
[KrishRVH/standards](https://github.com/KrishRVH/standards), adapted to a static
Next.js site. [AGENTS.md](../AGENTS.md) holds the working rules for people and
agents.

## Local development

Install [mise](https://mise.jdx.dev/getting-started.html), then:

```sh
mise install
mise run ts:install
mise exec -- bun run dev   # http://localhost:3000
```

On Windows, run these from Git Bash, with the mise setting from
[AGENTS.md](../AGENTS.md#platform).

| Task                       | What it does                                                                  |
| -------------------------- | ----------------------------------------------------------------------------- |
| `mise run standards`       | Applies lint autofixes and formats the tree                                   |
| `mise run standards:check` | The CI gate: secrets, hygiene, lint, types, format, audit, knip, tests, build |
| `mise run ts:build`        | Exports the site to `out/`                                                    |
| `mise run ts:lock`         | Refreshes `bun.lock` after a dependency change                                |
| `mise run screenshot`      | Captures a page or a 3D scene; see [3d.md](3d.md#screenshots)                 |
| `mise run art:bake`        | Bakes a 3D scene in Blender; see [3d.md](3d.md#the-blender-pipeline)          |

`mise tasks` lists the rest. To take updates within the declared ranges, run
`mise exec -- bun update` or `mise upgrade <tool>` and commit the lockfile.

## Cloud sessions

`scripts/cloud-setup.sh` is the setup script of the Claude Code cloud
environment for this repository. It installs mise, and Blender as a Python
module that runs as `blender-python`. The environment keeps its own copy of
the script, so paste a change into the environment's settings too. The
environment also has these settings:

- Network access is Limited, with package managers allowed.
- `PLAYWRIGHT_MCP_EXECUTABLE_PATH` is `/usr/bin/google-chrome`, so the
  Playwright MCP server finds Chrome.

Cloud machines have no GPU. Blender renders on the CPU, and Chrome draws WebGL
in software. To set up the Blender tasks on another Linux machine, run the
script as root; it needs `npm` and `uv`.

## My own writing

The words on the site that are mine live in Markdown under `content/`, which
agents change only with my explicit permission;
[AGENTS.md](../AGENTS.md#traes-own-writing) has the rule. Each tool enforces
what it can:

- Claude Code: an `ask` rule in `.claude/settings.json` prompts before Claude's
  file tools change a file there, in every permission mode, auto and bypass
  included; `dontAsk` mode denies instead. Claude Code reads the file only
  when it starts at the repository root, and cloud threads in a Claude
  project don't apply a repository's permission rules.
- opencode: an `ask` pattern in `opencode.jsonc` prompts before `edit`, `write`,
  or `apply_patch` changes a file there. Answer "once": "always" approves
  every edit for the rest of the session. `--auto` approves these prompts, an
  agent's own `edit` permission in your opencode config overrides them, and a
  patch that moves a file into the folder doesn't prompt.
- Codex: Codex has no per-path prompt, so the `PreToolUse` hook in
  `.codex/hooks.json` denies an `apply_patch` call that touches the folder,
  and blocks the call when the script fails. Codex runs project hooks only in
  a trusted project, after you approve the hook in `/hooks`. The hook needs
  `node` and `git` on `PATH`; without them it can't run, and Codex lets the
  edit through.

None of these reliably stops a shell command or a script from writing, moving,
or deleting a file there. The rule in AGENTS.md covers those cases.

## Static export limits

There is no server at runtime, so features that need one are unavailable:
Server Actions, route handlers that read the request, cookies, rewrites,
redirects, headers, ISR, and the default `next/image` optimizer. Dynamic
routes need `generateStaticParams`. See the
[Next.js static export guide](https://nextjs.org/docs/app/guides/static-exports).
