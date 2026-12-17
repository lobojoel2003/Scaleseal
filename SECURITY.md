# Security policy

## Supported versions

Security fixes go into the latest minor release. Run the newest `vX.Y.Z` image
or package.

## Reporting a vulnerability

Please report security problems privately through
[GitHub security advisories](https://github.com/lobojoel2003/Scaleseal/security/advisories/new),
not in public issues. Include the version (site footer or `/healthz`), what an
attacker can do, and steps to reproduce. You can expect an acknowledgement
within a week.

## Design notes

- The web app stores nothing that people type into the complaint or
  records-request forms; letters are composed per request and returned.
- Pages ship with a strict Content Security Policy (`script-src 'self'`), no
  inline scripts and no third-party scripts. Map tiles are the only external
  resource and can be turned off with `SCALESEAL_TILE_URL=`.
- All SQL uses bound parameters; CSV downloads stream with `COPY`.
- The containers run as an unprivileged user.
