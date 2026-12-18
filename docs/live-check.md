# Live check

Flight Check reads your code. The live check adds a look at what your deployed site actually serves, because some problems exist only there: a server setting, a file uploaded by mistake, a debug page left on.

## How to run it

- Just ask: "check my live site", "is my website set up right?", or "check example.com" (Claude asks for the address if you don't give one). Or type `/flight-check:live https://your-site.example`.
- During an audit: `/flight-check:audit --live https://your-site.example`. The results become evidence for the release decision, and production readiness is reassessed with them.

## What happens

1. Flight Check lists the requests in advance (`live plan`). Nothing is sent yet.
2. Claude asks you to confirm that you run the site or have permission to test it. Only then does it run one `curl` command, which you approve at the prompt.
3. Flight Check reads the saved answers offline (`live analyze`) and writes `live-check.md` and `live-check.json` under `.flight-check/evidence/live/`.

The requests are all GET requests to the one site you named, with no sign-in, cookies, or data: the homepage, the same address over plain HTTP, a page that does not exist, a few addresses that should never be public (`/.env`, `/.git/HEAD`, `/phpinfo.php`, `/server-status`, `/actuator/env`, `/debug`, `/admin`), and the usual privacy and terms addresses. They can appear in your server logs or trip a firewall alert.

## What it checks

| Check | Area |
|---|---|
| The site answers over HTTPS, and plain HTTP redirects to HTTPS | Production readiness |
| Browsers are told to always use HTTPS (HSTS) | Production readiness |
| Content-Security-Policy, X-Content-Type-Options, clickjacking protection | Application security |
| Server headers do not advertise software versions | Production readiness |
| Sign-in cookies set by the homepage are Secure, HttpOnly, and SameSite | Authentication |
| Error pages show no stack traces or debug details | Application security |
| `.env` and `.git` are not downloadable | Application security |
| Debug and diagnostics pages are not public; the admin area asks for sign-in | Production readiness, authorization |
| A privacy policy and terms of service are published | Privacy, legal/business |
| The homepage has a language, a title, a mobile viewport, and image text | Accessibility |

If `.env` is exposed, Flight Check reports how many settings it holds, deletes its copy without reading the values, and tells you to replace every secret in it.

## Limits

It sees only what these requests return at that moment. It does not sign in, crawl other pages, send forms, or try attacks, so it is not a penetration test, and a passed item means only that this response looked right. It is not a certification or legal advice.
