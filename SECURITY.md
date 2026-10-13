# Security

Flex stores body photos, so security reports are welcome and handled first.

## Reporting a vulnerability

Please report privately, not in a public issue: use **Report a vulnerability** in the repository's Security tab (GitHub private vulnerability reporting).

Include what you can:
- the affected version (`/api/health` shows it) and component (server, web app, Android app);
- the steps to reproduce, and what an attacker gains;
- whether it needs an account, and which kind.

You get an answer within a week. Once fixed, the release notes credit you if you wish.

## Supported versions

Only the latest release gets security fixes. Upgrading is `docker compose pull && docker compose up -d`.

## Scope

In scope: the server and its API, the web app, the Android app, the Docker images and the deployment files of this repository.

Out of scope:
- your own deployment choices: exposing Flex over plain HTTP, a weak `SECRET_KEY`, an open registration on a public server;
- the limits the README already states: minimal login rate limiting (put a reverse proxy in front), and face blur, which is not anonymity;
- denial of service by a signed-in user on their own instance (exports and imports are heavy by nature).

## How Flex protects data

The README's **Principles** and **Deployment and security** sections describe it: photos only on your server and served only to their owner, no third-party calls at runtime, metadata stripped from uploads, models run locally, a strict Content Security Policy, non-root containers.
