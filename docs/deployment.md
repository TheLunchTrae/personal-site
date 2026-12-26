# Deployment

GitHub Pages serves the site at [meet.traejks.dev](https://meet.traejks.dev).

- `.github/workflows/quality.yml` runs `mise run standards:check` on every pull
  request and on every push to `main`.
- `.github/workflows/pages.yml` builds the site and deploys `out/` on every
  push to `main`. Both workflows can also be run by hand from the Actions tab.

## Repository settings

In Settings → Pages:

- **Source** is **GitHub Actions**.
- **Custom domain** is `meet.traejks.dev`. Deployments from Actions ignore a
  `CNAME` file, so the domain lives only in this setting.
- **Enforce HTTPS** is on. GitHub offers it once the certificate is issued.

At the DNS provider, Porkbun, a `CNAME` record points `meet` at
`thelunchtrae.github.io`. The apex, `traejks.dev`, belongs to my
[professional site](https://github.com/TheLunchTrae/professional-site).

## Base path

The site is served from the domain root, so `next.config.ts` sets no
`basePath`. Without the custom domain, GitHub serves it from
`thelunchtrae.github.io/personal-site/`, where its scripts and styles don't
load.
