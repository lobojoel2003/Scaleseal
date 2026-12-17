# Versioning and releases

Scaleseal uses [Semantic Versioning](https://semver.org). The version lives in
[`VERSION`](../VERSION); both Python packages, the web app's pin on the
pipeline and [`CHANGELOG.md`](../CHANGELOG.md) must agree with it, which CI
checks on every push (`python scripts/version.py check`).

- **MAJOR**: breaking changes to the canonical format, the `/api/v1` contract,
  the CLI, or a schema change that needs manual steps.
- **MINOR**: new adapters, features, endpoints or columns.
- **PATCH**: fixes.

## Build numbers

Every image and deployment knows exactly what it is:

| | Example |
|---|---|
| Version | `1.0.0` (from `VERSION`) |
| Build number | `57` (the GitHub Actions run number of the workflow that built it) |
| Commit | `abc1234` |
| SemVer with build metadata | `1.0.0+build.57.abc1234` (the `X-Scaleseal-Version` header) |

They are baked into the images as build arguments, shown in the site footer,
and returned by `/healthz` and `/api/v1/meta`. Release images are also tagged
`<version>-build.<N>`; images from `main` are tagged `edge` and
`edge-build.<N>`.

## Cutting a release

```bash
python scripts/version.py bump minor        # or major, patch, or 1.4.0
# edit CHANGELOG.md: move items from [Unreleased] into the new section
git commit -am "Release v1.4.0"
git push origin main                        # wait for CI to pass
git tag -a v1.4.0 -m "Scaleseal v1.4.0"
git push origin v1.4.0
```

The [release workflow](../.github/workflows/release.yml) then:

1. checks that the tag matches `VERSION`, both packages and the changelog;
2. runs the full test suite against PostGIS;
3. builds sdists and wheels for `scaleseal-pipeline` and `scaleseal-web`, plus
   the canonical template, the fictional demo dataset and `SHA256SUMS.txt`;
4. builds and pushes multi-arch (amd64, arm64) images to GHCR;
5. publishes the GitHub release with that version's changelog section.

Without a terminal, publish a release from GitHub's web UI instead (Releases →
Draft a new release → tag `v1.4.0` on `main` → Publish); the workflow runs on
the `release: published` event and fills in the notes, assets and images.

To re-publish an existing tag, run the workflow manually with the tag as input.
