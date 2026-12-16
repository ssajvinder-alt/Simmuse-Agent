// The desktop product identity — THE single source for every name-shaped
// value a variant owns. HERMES_DESKTOP_VARIANT=light builds "Saju Rai
// Light", the remote-only client; everything else is full "Saju Rai".
//
// Consumed at build time by electron-builder.config.cjs (packaging
// identity). electron/product-identity.ts is the typed runtime accessor.
// @ts-check
/// <reference types="node" />
'use strict'

// The kit's brand: python -m scripts.simmuse env turns simmuse.yaml into
// SIMMUSE_BRAND_JSON. Unset, the defaults below are today's Saju Rai names,
// so an ordinary build is unchanged. Patterns match scripts/simmuse/config.py.
const BRAND_DEFAULTS = Object.freeze({
  display: 'Saju Rai',
  kebab: 'saju-rai',
  pascal: 'SajuRai',
  idPrefix: 'com.sajurai',
  cli: 'sajurai'
})
const BRAND_PATTERNS = {
  display: /^[A-Za-z][A-Za-z0-9]*( [A-Za-z0-9]+){0,3}$/,
  kebab: /^[a-z0-9]+(-[a-z0-9]+){0,3}$/,
  pascal: /^[A-Z][A-Za-z0-9]{0,39}$/,
  idPrefix: /^[a-z][a-z0-9]*(\.[a-z][a-z0-9]*){1,3}$/,
  cli: /^[a-z][a-z0-9]{1,23}$/
}

/** @param {string | undefined} raw */
function brandFrom(raw) {
  if (raw === undefined || raw === '') return BRAND_DEFAULTS
  let parsed
  try {
    parsed = JSON.parse(raw)
  } catch {
    throw new Error('SIMMUSE_BRAND_JSON is not JSON; make it with `python -m scripts.simmuse env`')
  }
  /** @type {Record<string, string>} */
  const brand = {}
  for (const [key, pattern] of Object.entries(BRAND_PATTERNS)) {
    const value = parsed?.[key]
    if (typeof value !== 'string' || !pattern.test(value)) {
      throw new Error(`SIMMUSE_BRAND_JSON.${key} is missing or invalid; check simmuse.yaml`)
    }
    brand[key] = value
  }
  return Object.freeze(brand)
}

const brand = brandFrom(process.env.SIMMUSE_BRAND_JSON)

const variants = {
  '': { display: brand.display, kebab: brand.kebab, pascal: brand.pascal },
  light: {
    display: `${brand.display} Light`,
    kebab: `${brand.kebab}-light`,
    pascal: `${brand.pascal}Light`
  },
  bundled: {
    display: `${brand.display} Agent`,
    kebab: `${brand.kebab}-bundled`,
    pascal: `${brand.pascal}Bundled`
  }
}

const variant = process.env.HERMES_DESKTOP_VARIANT || ''
if (!['', 'light', 'bundled', 'store'].includes(variant)) {
  throw new Error(`Unknown HERMES_DESKTOP_VARIANT ${variant}. expected one of (empty), light, bundled, store`)
}

// 'store' is a Store-submission packaging identity layered on the bundled
// variant: same Electron app (displayName/appId/appNamePascal -> shared
// userData + single-instance lock with the out-of-store install), different
// MSIX package identity. The Store re-signs on submission.
const store = variant === 'store'
const light = variant === 'light'
const name = variants[store ? 'bundled' : (variant || '')]

// The electron-updater feed channel this build PUBLISHES to. A canary
// tag (vX.Y.Z+canary.YYYYMMDDTHHMMSSZ) writes canary.yml / light-canary.yml;
// stable tags write latest.yml / light.yml. Keyed on the payload tag so
// the one release workflow serves both channels — a canary build can
// never overwrite the stable feed file, and vice versa.
const canary = /\+canary\.20\d{6}T\d{6}Z$/.test(process.env.HERMES_PAYLOAD_TAG || '')

// Nonstable installs own their package family and local desktop state. The
// seven-character commit suffix also names the CLI and fits MSIX's name cap.
const buildCommitEnv = process.env.HERMES_BUILD_COMMIT || ''
const buildCommit = /^[a-f0-9]{40}$/.test(buildCommitEnv) ? buildCommitEnv.slice(0, 7) : null
const displayName = buildCommit
  ? `${name.display} ${buildCommit}`
  : canary
    ? `${name.display} Canary`
    : name.display

const kebabSuffix = buildCommit ? `-${buildCommit}` : canary ? '-canary' : ''
const pascalSuffix = buildCommit ? `Commit${buildCommit}` : canary ? 'Canary' : ''
const cliName = `${light ? `${brand.cli}-light` : brand.cli}${kebabSuffix}`
if (store && (canary || buildCommit)) {
  throw new Error('Store packaging is only eligible for stable releases')
}

/** @typedef {import("./product-identity.d.cts")} ProductIdentity */

/** @type {ProductIdentity} */
const identity = {
  store,
  light,
  displayName,
  appId: `${brand.idPrefix}.${name.kebab}${kebabSuffix}`,
  // Store and commit builds do not publish a release feed.
  channel: store || buildCommit ? null : light ? (canary ? 'light-canary' : 'light') : (canary ? 'canary' : 'latest'),
  appNamePascal: `${name.pascal}${pascalSuffix}`,
  artifactNamePascal: name.pascal,
  // The visible program file (Task Manager, shortcuts). Suffixed builds need a name of their own so
  // installs stay side by side; it is Saju Rai-branded, while `cliName` keeps the internal command name.
  windowsExecutableName: kebabSuffix ? `${light ? `${brand.kebab}-light` : brand.kebab}${kebabSuffix}` : displayName,
  cliName,
  msixAppIdWithOrg: `${brand.pascal}.${name.pascal}${pascalSuffix}`,
  ...(store
    ? {
        storeMsix: {
          // Partner Center publisher identity (the account's publisher ID) —
          // validated + re-signed by the Store on submission.
          identityName: 'NousResearchInc.HermesAgent',
          publisher: 'CN=EE6D86E4-606F-4E38-B940-AD7248C9D519',
          publisherDisplayName: 'Nous Research Inc.'
        }
      }
    : {})
}

const { channelBuildRequest } = require('../../scripts/msix-shared.mjs')
const request = channelBuildRequest()

// A channel created with --branding stable copies stable's identity, so it IS
// the regular app. It must also run like one: a token would make the runtime
// pin a userData dir and single-instance lock that installed stable doesn't use.
// The updater reads the token from the stamped request, not from this export.
const officialChannel =
  request !== null &&
  ['appId', 'displayName', 'appNamePascal', 'artifactNamePascal', 'windowsExecutableName', 'cliName', 'msixAppIdWithOrg'].every(
    key => request.identity[key] === identity[key]
  )

module.exports = !request
  ? identity
  : Object.freeze(
      officialChannel
        ? { ...identity, channel: request.channel }
        : { ...request.identity, store: false, light: false, channel: request.channel }
    )
