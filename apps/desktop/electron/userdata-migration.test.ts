import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'

import { afterEach, beforeEach, test } from 'vitest'

import { LEGACY_USER_DATA_DIRNAME, migrateLegacyUserData } from './userdata-migration'

let appData: string
let legacy: string
let userData: string

beforeEach((): void => {
  appData = fs.mkdtempSync(path.join(os.tmpdir(), 'userdata-migration-'))
  legacy = path.join(appData, LEGACY_USER_DATA_DIRNAME)
  userData = path.join(appData, 'Saju Rai')
})

afterEach((): void => {
  fs.rmSync(appData, { recursive: true, force: true })
})

function seedLegacy(): void {
  fs.mkdirSync(path.join(legacy, 'nested'), { recursive: true })
  fs.writeFileSync(path.join(legacy, 'connection.json'), '{"mode":"local"}')
  fs.writeFileSync(path.join(legacy, 'nested', 'window-state.json'), '{"w":1}')
}

test('moves legacy Simmuse state into the Saju Rai folder', (): void => {
  seedLegacy()

  assert.equal(migrateLegacyUserData(userData), 'migrated')
  assert.equal(fs.readFileSync(path.join(userData, 'connection.json'), 'utf8'), '{"mode":"local"}')
  assert.equal(fs.readFileSync(path.join(userData, 'nested', 'window-state.json'), 'utf8'), '{"w":1}')
  assert.equal(fs.existsSync(legacy), false)
})

test('replaces an empty target that Chromium pre-created', (): void => {
  seedLegacy()
  fs.mkdirSync(userData)

  assert.equal(migrateLegacyUserData(userData), 'migrated')
  assert.ok(fs.existsSync(path.join(userData, 'connection.json')))
})

test('never overwrites a populated Saju Rai folder and keeps the legacy one', (): void => {
  seedLegacy()
  fs.mkdirSync(userData)
  fs.writeFileSync(path.join(userData, 'connection.json'), '{"mode":"remote"}')

  assert.equal(migrateLegacyUserData(userData), 'skipped-target-populated')
  assert.equal(fs.readFileSync(path.join(userData, 'connection.json'), 'utf8'), '{"mode":"remote"}')
  assert.ok(fs.existsSync(path.join(legacy, 'connection.json')))
})

test('is a no-op without legacy state and runs only once', (): void => {
  assert.equal(migrateLegacyUserData(userData), 'skipped-no-legacy')
  assert.equal(fs.existsSync(userData), false)

  seedLegacy()
  assert.equal(migrateLegacyUserData(userData), 'migrated')
  assert.equal(migrateLegacyUserData(userData), 'skipped-no-legacy')
})
