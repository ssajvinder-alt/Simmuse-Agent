// userdata-migration.ts — one-time carry-over of the pre-rebrand Electron userData.
//
// The app was called "Simmuse" and kept window state, connections, settings and the
// like in <appData>/Simmuse. Electron derives that folder from the product name, so
// the "Saju Rai" build looks in <appData>/Saju Rai and would start empty. The first
// launch moves the legacy folder across; later launches see a populated target and
// do nothing, so the migration can never overwrite newer state.

import fs from 'node:fs'
import path from 'node:path'

export const LEGACY_USER_DATA_DIRNAME = 'Simmuse'

export type UserDataMigrationResult = 'migrated' | 'skipped-no-legacy' | 'skipped-target-populated' | 'failed'

function isDir(dir: string): boolean {
  try {
    return fs.statSync(dir).isDirectory()
  } catch {
    return false
  }
}

function isPopulatedDir(dir: string): boolean {
  return isDir(dir) && fs.readdirSync(dir).length > 0
}

export function defaultLegacyPath(userData: string): string {
  return path.join(path.dirname(userData), LEGACY_USER_DATA_DIRNAME)
}

/** Move `<appData>/Simmuse` to `userData` unless `userData` already holds state. A rename
 * is atomic and leaves no stale copy; a copy then removal covers renames the OS refuses
 * across volumes or while a file is held open. */
export function migrateLegacyUserData(
  userData: string,
  legacy: string = defaultLegacyPath(userData)
): UserDataMigrationResult {
  if (path.resolve(legacy) === path.resolve(userData) || !isDir(legacy)) {
    return 'skipped-no-legacy'
  }

  if (isPopulatedDir(userData)) {
    return 'skipped-target-populated'
  }

  try {
    // An empty target (Chromium may pre-create it) would make rename fail on Windows.
    fs.rmSync(userData, { recursive: true, force: true })

    try {
      fs.renameSync(legacy, userData)
    } catch {
      fs.cpSync(legacy, userData, { recursive: true, errorOnExist: true })
      fs.rmSync(legacy, { recursive: true, force: true })
    }

    return 'migrated'
  } catch (error) {
    // A half-copied target would read as populated next launch and strand the intact legacy folder.
    fs.rmSync(userData, { recursive: true, force: true })
    console.error('[hermes] could not migrate the legacy Simmuse userData folder:', error)

    return 'failed'
  }
}
