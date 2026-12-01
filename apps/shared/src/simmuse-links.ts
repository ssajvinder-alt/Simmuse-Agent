/**
 * simmuse-links.ts — every support, docs, community and release destination the
 * app shows to people. Single authority: change an address here, not at the call
 * site.
 *
 * These point at the product site (sajurai.com); the docs, community and source
 * paths are PLACEHOLDERS until those pages exist. TODO(owner): replace each with a real, owner-controlled address
 * before any public build (see SIMMUSE-LAUNCH-INSTRUCTIONS.md, "Owner decisions").
 *
 * Not listed here on purpose: Nous Portal sign-in/billing and the upstream skills
 * hub / plugin catalog. Those are working services the app depends on today, not
 * branding.
 */
export const SIMMUSE_LINKS = {
  docs: 'https://sajurai.com/docs',
  docsDesktop: 'https://sajurai.com/docs/desktop',
  docsUpdating: 'https://sajurai.com/docs/updating',
  docsRecovery: 'https://sajurai.com/docs/recovery',
  docsTlsTrust: 'https://sajurai.com/docs/security#tls-certificate-trust',
  docsLocalModels: 'https://sajurai.com/docs/local-models',
  docsBringYourOwnEndpoint: 'https://sajurai.com/docs/bring-your-own-endpoint',
  docsSharedMetrics: 'https://sajurai.com/docs/shared-metrics',
  community: 'https://sajurai.com/community',
  issues: 'mailto:sajuraiteam@gmail.com?subject=Saju Rai%20support',
  releases: 'https://drive.google.com/drive/folders/153E0Gg4sFwf5Q3Kekv2vLGPEMp-ofQAk',
  download: 'https://drive.google.com/drive/folders/153E0Gg4sFwf5Q3Kekv2vLGPEMp-ofQAk',
  commitBase: 'https://sajurai.com/source/commit'
} as const
