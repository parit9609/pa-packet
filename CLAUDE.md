# Chartproof (pa-packet)

Project rules: `.cursor/rules/pa-packet.mdc`. Read them first.

## Security: always use the security-audit skill

Before writing or changing any code (Python, JS, HTML, SQL, Dockerfile, compose, CI or deployment config), invoke
the `security-audit` skill in guidance mode: name the trust boundaries the change touches and check it against the
skill's attack classes and the matching companion file. It is Cloudflare's skill; the local copy in
`.claude/skills/security-audit/` is gitignored. A full audit runs only when asked and writes to `.security-audit/`
(also gitignored).

## Frontend: always use the apple-design skill

Any change to `web/` (HTML, CSS, JS) or to HTML the server renders (`ERROR_PAGE` in `pa_packet/web.py`) follows
`.claude/skills/apple-design/SKILL.md`. Invoke the `apple-design` skill before writing or reviewing UI code.

## Brand

- Palette: Soft Sage Mint `#E2F0CC`, Apple Green `#8BC53D`, Dark Forest Green `#012F13`, Near-Black Green `#011207`.
  Components use the tokens in `web/static/style.css` (`--accent`, `--link`, `--ink`, `--muted`, ...), not raw hex.
- Apple Green never carries white text (2:1). Put Near-Black Green text on it (9:1).
- Every colour token is a `light-dark()` pair. Dark brand regions (sidebar, hero, footer, sign-in panel) carry the
  `.on-dark` class; a light island inside one (the hero's sample packet) carries `.on-light`.
- Logo: `web/static/logo.svg`, also the favicon. Reference it with `<img class="brand-mark" src="/static/logo.svg" alt="">`;
  never inline a copy. The wordmark is `Chart<span class="brand-proof">proof</span>`.
- System font only. The Content-Security-Policy allows no web fonts, no `data:` images and no inline styles.
- Text meets WCAG AA (4.5:1) on the surface it sits on, in both themes; field borders and focus rings 3:1.
