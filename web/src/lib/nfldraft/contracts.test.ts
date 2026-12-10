// The team sheet's contracts against the engine's recorded answers: the cap rows carry the room after
// re-signs, the deals ending inside the horizon are listed soonest first, the free agents to be
// likeliest first, and an answer without the figures draws nothing new. Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { capRows, endingContracts, freeAgentsToBe } from './contracts.ts';
import type { TeamSheet } from './types.ts';
import { DRAFT, fallbackWords, percent, RESIGN_PIECE } from './words.ts';

const TEN = (): TeamSheet => recorded.sheet('team-TEN.json');

void test('each cap season shows the room after expected re-signs', () => {
	const rows = capRows(TEN());
	assert.equal(rows.length, TEN().cap.length);
	for (const row of rows) assert.equal(row.room, row.space - row.resigns);
	assert.equal(rows[0]?.resigns, 5_510_000);
});

void test('contracts ending list every veteran with a chance to re-sign, soonest first', () => {
	const sheet = TEN();
	const rows = endingContracts(sheet);
	const withChance = sheet.roster.filter((player) => player.resign_probability !== undefined);
	assert.equal(rows.length, withChance.length);
	assert.ok(rows.length > 0);
	const ends = rows.map((row) => row.ends ?? 0);
	for (const row of rows) assert.equal(row.note, DRAFT.ends(row.ends ?? 0));
	assert.deepEqual(
		ends,
		ends.toSorted((a, b) => a - b)
	);
});

void test('free agents to be come from the sheet, likeliest first', () => {
	const rows = freeAgentsToBe(TEN());
	assert.deepEqual(
		rows.map((row) => [row.name, percent(row.chance)]),
		[['Corwin Halvorsen', '58%']]
	);
});

void test('an answer without re-sign figures draws nothing new', () => {
	const sheet = TEN();
	const bare: TeamSheet = {
		...sheet,
		free_agents_to_be: undefined,
		cap: sheet.cap.map((cap) => ({
			season: cap.season,
			committed_top51: cap.committed_top51,
			dead: cap.dead,
			space: cap.space
		})),
		roster: sheet.roster.map((player) => ({
			player_id: player.player_id,
			name: player.name,
			position: player.position,
			age: player.age,
			worth_now: player.worth_now,
			cap_by_season: player.cap_by_season,
			prorated_bonus_remaining: player.prorated_bonus_remaining,
			drafted_in_session: player.drafted_in_session
		}))
	};
	assert.deepEqual(capRows(bare), []);
	assert.deepEqual(endingContracts(bare), []);
	assert.deepEqual(freeAgentsToBe(bare), []);
});

void test('the re-sign fallback reads in our words, never the word the site does not print', () => {
	const words = fallbackWords({
		piece: RESIGN_PIECE,
		label: 'Re-signing odds use past rates by position, starting role and play'
	});
	assert.doesNotMatch(words, /odds/iu);
	assert.equal(fallbackWords({ piece: 'value:LS', label: 'Long snapper' }), 'Long snapper');
	assert.equal(percent(0.614), '61%');
});
