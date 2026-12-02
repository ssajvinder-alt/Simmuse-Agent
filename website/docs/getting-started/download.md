---
sidebar_position: 1
title: Download
description: Download the Saju Rai desktop installers for macOS, Windows and Linux, and open them past the unsigned-build warnings.
---

# Download

Saju Rai builds are published as drafts, then released, on the
[GitHub Releases page](https://github.com/ssajvinder-alt/Simmuse-Agent/releases).
Pre-releases are not marked "Latest", so open the newest entry by hand.

| Platform | File | Notes |
|---|---|---|
| macOS (Apple silicon and Intel) | `SajuRaiBundled-<version>-mac-<arch>.dmg` or `.zip` | Unsigned unless the maintainer added Apple secrets: see below |
| Linux (x64) | `SajuRaiBundled-<version>-linux-x64.AppImage` | `chmod +x` it, then run it |
| Windows (x64) | `SajuRaiBundled-<version>-win-x64.msix` | Needs a trusted signing certificate; otherwise use the command-line installer |

Check a download against `SHA256SUMS.txt` on the same release page. The same files are
attached to each run of the **Saju Rai Installers** workflow as `installers-<os>` artifacts.

## Opening an unsigned build

- **macOS:** open the DMG, drag Saju Rai to Applications, then right-click the app and choose **Open** the first time.
- **Linux:** `chmod +x SajuRai*.AppImage && ./SajuRai*.AppImage`
- **Windows:** an unsigned MSIX will not install. Use the PowerShell installer from the [installation guide](./installation). If SmartScreen warns, choose **More info**, then **Run anyway**.

## Upgrading from Simmuse

The first launch of Saju Rai moves your existing desktop settings and window state from
the old `Simmuse` application-data folder to the `Saju Rai` one. Your agent data under
`HERMES_HOME` is not touched.

## Maintainers: building and signing releases

Push a tag such as `v0.1.0`, or run **Saju Rai Installers** from the Actions tab. Every build
succeeds without secrets and produces unsigned files; the release is created as a draft for you
to review and publish. To sign, add these repository secrets (Settings, Secrets and variables, Actions):

| Secret | Used for |
|---|---|
| `CSC_LINK` | base64 of the Apple Developer ID Application `.p12` certificate |
| `CSC_KEY_PASSWORD` | password of that `.p12` |
| `APPLE_API_KEY_P8` | contents of the App Store Connect API key (`.p8`) used to notarize |
| `APPLE_API_KEY_ID` | key id of that API key |
| `APPLE_API_ISSUER` | issuer id of that API key |

macOS builds are signed and notarized only when all five exist. Windows signing (Azure Trusted
Signing) and Microsoft Store publication belong to the full `desktop-bundled-release.yml`
pipeline, which additionally needs the `AZURE_*` repository variables and the `MS_STORE_*` and
`CLOUDFLARE_R2_*` secrets named in that file.

## Providing a model key

Saju Rai sends requests to the AI provider you choose. Use a spend-capped test key
and never paste it into an issue or screenshot.

## Reporting problems

Open a GitHub issue with the **Bug report** template and include `hermes logs`
output with keys and personal data removed. Security problems follow `SECURITY.md`,
not a public issue.
