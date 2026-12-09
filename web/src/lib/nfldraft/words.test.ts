// The NFL mock draft's copy: every source it is drawn from says no banned word (the betting and
// trading registers, "host"), no em dash and no semicolon in a string, and names clubs in words.
// The engine's recorded answers (shared/fixtures/nfl-draft/api/) stand in for the API. Run with
// `npm test`.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { BANNED_WORDS } from '#lib/format/copy-guard.ts';
import { Replay, readRecorded, recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { parseNflDraftFlag } from './flag.ts';
import { PROSPECT_PLAYER, namer, playerNames, teamsNamingPlayers } from './players.ts';
import { TEAM_NAMES, teamName } from './teams.ts';
import type { DraftSession, DraftStep } from './types.ts';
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

/** Text with the clubs' names taken out: Las Vegas holds a betting word the draft must print. */
function withoutClubs(text: string): string {
	return Object.values(TEAM_NAMES).reduce((words, name) => words.replaceAll(name, ''), text);
}

void test('the draft says no banned word, no em dash and no semicolon', () => {
	const words = [...printed(), ...Object.values(NEED_WORDS)];
	for (const line of words) {
		assert.doesNotMatch(line, BANNED_WORDS, line);
		assert.doesNotMatch(line, /—|;/u, line);
	}
});

void test("the draft's sources hold no em dash", () => {
	const sources = ROOTS.flatMap(filesUnder).filter((file) => /\.(svelte|ts)$/.test(file));
	assert.ok(sources.length > 10, `read ${String(sources.length)} files`);
	for (const file of sources.filter((f) => !f.endsWith('.test.ts'))) {
		const text = readFileSync(join(SRC, file), 'utf8');
		assert.doesNotMatch(text, /—/u, file);
	}
});

void test("the engine's recorded reasons and problems, which the room prints, say no banned word", () => {
	const lines = readRecorded().flatMap(
		({ envelope }) => JSON.stringify(envelope.data ?? null).match(/"text":"[^"]*"/gu) ?? []
	);
	assert.ok(lines.length > 5, `read ${String(lines.length)} lines`);
	for (const line of lines) assert.doesNotMatch(withoutClubs(line), BANNED_WORDS, line);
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
	assert.equal(DRAFT.age(30.6), 'age 30');
});

void test('an asset reads as its overall pick this draft, its draft and round later', () => {
	const session = recorded.session('session-create.json');
	const name = (id: string): string => `player ${id}`;
	const fromDallas = {
		kind: 'pick' as const,
		season: 2027,
		round: 2,
		original_team: 'DAL',
		comp_seq: 0
	};
	assert.equal(assetWords(fromDallas, session, 'CHI', name), 'Pick 15');
	assert.equal(assetNote(fromDallas, session, 'CHI'), '2027 round 2, from Dallas');
	const later = {
		kind: 'pick' as const,
		season: 2028,
		round: 2,
		original_team: 'TEN',
		comp_seq: 0
	};
	assert.equal(assetWords(later, session, 'TEN', name), '2028 round 2');
	assert.equal(assetWords(later, session, 'CHI', name), '2028 round 2, from Tennessee');
	assert.equal(assetNote(later, session, 'CHI'), '');
	assert.equal(assetWords({ kind: 'player', player_id: 'x' }, session, 'TEN', name), 'player x');
	assert.equal(
		assetList(['Pick 6', 'Pick 14', '2028 round 2']),
		'Pick 6, Pick 14 and 2028 round 2'
	);
});

void test("players are named from the session's picks and the sheets read, never left as an id", () => {
	const { session } = recorded.step('advance-to-member.json');
	const chicago = recorded.sheet('team-CHI.json');
	const name = namer(playerNames(session.picks, [chicago]));
	assert.equal(name(`${PROSPECT_PLAYER}cfbd:9900001`), 'Trent Abernathy');
	assert.equal(name('00-0099018'), 'Nolan Grisby');
	assert.equal(name('00-0000000'), DRAFT.unnamed);
	const withPlayers = {
		from_team: 'CHI',
		with_team: 'NYG',
		give: [{ kind: 'player' as const, player_id: '00-0099018' }],
		get: []
	};
	const picksOnly = { from_team: 'TEN', with_team: 'DAL', give: [], get: [] };
	assert.deepEqual(teamsNamingPlayers([withPlayers, picksOnly]), ['CHI', 'NYG']);
});

void test("a team sheet's cap hits run one per season the session names", () => {
	const { seasons } = recorded.session('session-create.json');
	for (const team of ['TEN', 'CHI', 'DAL']) {
		const sheet = recorded.sheet(`team-${team}.json`);
		assert.deepEqual(
			sheet.cap.map((cap) => cap.season),
			seasons
		);
		for (const player of sheet.roster) assert.equal(player.cap_by_season.length, seasons.length);
	}
});

void test('the replay answers in the recorded order, by body first, and reads the latest session', () => {
	const replay = new Replay();
	const base = '/nfl-draft/sessions/6e000000-0000-4000-8000-000000000001';
	const create = replay.answer('POST', '/nfl-draft/sessions', {
		teams: ['TEN', 'CHI'],
		speed: 'paced',
		rounds: 2
	});
	assert.equal(create.status, 201);
	const first = replay.answer('POST', `${base}/advance`, { until: 'next' });
	assert.equal(first.status, 200, 'the 409 recorded first is skipped for a success');
	const second = replay.answer('POST', `${base}/advance`, { until: 'next' });
	const clock = (data: unknown): number | undefined =>
		(data as DraftStep).session.on_clock?.overall;
	assert.equal(clock(first.envelope.data), 3);
	assert.equal(clock(second.envelope.data), 6);
	const read = replay.answer('GET', base, null);
	assert.equal((read.envelope.data as DraftSession).on_clock?.overall, 6);
	assert.equal(replay.answer('GET', `${base}/teams/SEA`, null).status, 404);
	assert.equal(replay.answer('GET', '/nowhere', null).status, 404);
});

void test('the flag turns on with "on" alone', () => {
	assert.equal(parseNflDraftFlag('on'), true);
	assert.equal(parseNflDraftFlag(' ON '), true);
	assert.equal(parseNflDraftFlag(undefined), false);
	assert.equal(parseNflDraftFlag('off'), false);
	assert.equal(parseNflDraftFlag('true'), false);
});
