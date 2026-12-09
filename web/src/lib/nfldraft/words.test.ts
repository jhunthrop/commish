// The NFL mock draft's copy: every source it is drawn from says no banned word (the betting and
// trading registers, "host"), no em dash and no semicolon in a string, and names clubs in words.
// Run with `npm test`.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { BANNED_WORDS } from '#lib/format/copy-guard.ts';
import { FakeNflDraft } from '#lib/testing/nfl-draft-fake.ts';
import { parseNflDraftFlag } from './flag.ts';
import { readKnown, remember } from './names.ts';
import { TEAM_NAMES, teamName } from './teams.ts';
import {
	DRAFT,
	NEED_WORDS,
	assetList,
	assetNote,
	assetWords,
	money,
	points,
	tone
} from './words.ts';

const SRC = fileURLToPath(new URL('../../', import.meta.url));
const ROOTS = ['lib/nfldraft', 'routes/nfl-draft'];

function filesUnder(path: string): string[] {
	return readdirSync(join(SRC, path), { withFileTypes: true }).flatMap((entry) =>
		entry.isDirectory() ? filesUnder(join(path, entry.name)) : [join(path, entry.name)]
	);
}

/** Every word the draft prints: the table's strings, and each function's words for a sample club. */
function printed(): string[] {
	return Object.values(DRAFT).flatMap((value) =>
		typeof value === 'string' ? [value] : [(value as (...a: unknown[]) => string)('TEN', 'CHI')]
	);
}

void test('the draft says no banned word, no em dash and no semicolon', () => {
	const words = [...printed(), ...Object.values(NEED_WORDS)];
	for (const line of words) {
		assert.doesNotMatch(line, BANNED_WORDS, line);
		assert.doesNotMatch(line, /\u2014|;/u, line);
	}
});

void test("the draft's sources hold no em dash", () => {
	const sources = ROOTS.flatMap(filesUnder).filter((file) => /\.(svelte|ts)$/.test(file));
	assert.ok(sources.length > 10, `read ${String(sources.length)} files`);
	for (const file of sources.filter((f) => !f.endsWith('.test.ts'))) {
		const text = readFileSync(join(SRC, file), 'utf8');
		assert.doesNotMatch(text, /\u2014/u, file);
	}
});

void test('the stand-in API speaks the same rules, so a test never passes on banned words', () => {
	const fake = new FakeNflDraft();
	const session = fake.create({ teams: ['TEN'], rounds: 2, speed: 'instant' });
	const ten = session.teams.find((t) => t.team === 'TEN');
	const chi = session.teams.find((t) => t.team === 'CHI');
	const give = ten?.picks[0];
	const get = chi?.picks[0];
	assert.ok(give && get);
	const answer = fake.propose({ from_team: 'TEN', with_team: 'CHI', give: [get], get: [give] });
	for (const reason of answer.reasons) assert.doesNotMatch(reason.text, BANNED_WORDS);
});

void test('every club of the 32 is named in words, and an unknown code prints as itself', () => {
	assert.equal(Object.keys(TEAM_NAMES).length, 32);
	assert.equal(teamName('KC'), 'Kansas City');
	assert.equal(teamName('XYZ'), 'XYZ');
});

void test('figures read with their sign and unit', () => {
	assert.equal(money(81_000_000), '$81.0M');
	assert.equal(money(-3_000_000), '-$3.0M');
	assert.equal(points(1.84), '+1.8');
	assert.equal(points(-2.1), '-2.1');
	assert.equal(points(0.01), '0.0');
	assert.equal(tone(0), null);
	assert.equal(tone(-1), 'loss');
});

void test('an asset reads as its overall pick this year, its draft and round later', () => {
	const order = new FakeNflDraft().order();
	const name = (id: string): string => `player ${id}`;
	const fromDallas = {
		kind: 'pick' as const,
		season: 2027,
		round: 2,
		original_team: 'DAL',
		comp_seq: 0
	};
	assert.equal(assetWords(fromDallas, order, 'CHI', name), 'Pick 15');
	assert.equal(assetNote(fromDallas, order, 'CHI'), '2027 round 2, from Dallas');
	const later = {
		kind: 'pick' as const,
		season: 2028,
		round: 2,
		original_team: 'TEN',
		comp_seq: 0
	};
	assert.equal(assetWords(later, order, 'TEN', name), '2028 round 2');
	assert.equal(assetWords(later, order, 'CHI', name), '2028 round 2, from Tennessee');
	assert.equal(assetWords({ kind: 'player', player_id: 'x' }, order, 'TEN', name), 'player x');
	assert.equal(
		assetList(['Pick 6', 'Pick 14', '2028 round 2']),
		'Pick 6, Pick 14 and 2028 round 2'
	);
});

void test('the names a room saw are kept by session and survive a store that refuses', () => {
	const kept = new Map<string, string>();
	const store = {
		getItem: (key: string) => kept.get(key) ?? null,
		setItem: (key: string, value: string) => void kept.set(key, value)
	};
	const board = new FakeNflDraft().create({ teams: ['TEN'], rounds: 1, speed: 'instant' }).board;
	remember(store, 's1', board.slice(0, 2));
	const merged = remember(store, 's1', board.slice(2, 3));
	assert.equal(Object.keys(merged).length, 3);
	assert.equal(Object.keys(readKnown(store, 's1')).length, 3);
	assert.deepEqual(readKnown(store, 's2'), {});
	kept.set('commish.nfl-draft.prospects.bad', '{not json');
	assert.deepEqual(readKnown(store, 'bad'), {});
	const refusing = {
		getItem: () => null,
		setItem: () => {
			throw new Error('full');
		}
	};
	assert.equal(Object.keys(remember(refusing, 's3', board.slice(0, 1))).length, 1);
});

void test('the flag turns on with "on" alone', () => {
	assert.equal(parseNflDraftFlag('on'), true);
	assert.equal(parseNflDraftFlag(' ON '), true);
	assert.equal(parseNflDraftFlag(undefined), false);
	assert.equal(parseNflDraftFlag('off'), false);
	assert.equal(parseNflDraftFlag('true'), false);
});
