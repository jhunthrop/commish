// The order page's tiebreak column: every code the research order can send reads in words, no row
// ever prints an underscore, and only round one picks a tiebreak decided name it. Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { showsTiebreaks, tiebreakOf } from './order-facts.ts';
import type { DraftOrder, OrderPick } from './types.ts';
import { TIEBREAK_WORDS, tiebreakWords } from './words.ts';

/** Every tiebreak research/draftsim/draft_order.py names. */
const RESEARCH_CODES = [
	'strength_of_schedule',
	'head_to_head',
	'division_record',
	'common_games',
	'conference_record',
	'strength_of_victory',
	'coin'
] as const;

function pickOf(overall: number, round: number, tie: string | null): OrderPick {
	return {
		overall,
		round,
		pick_in_round: overall,
		original_team: 'TEN',
		owner_team: 'TEN',
		comp: false,
		tie_broken_by: tie
	};
}

function orderOf(picks: OrderPick[]): DraftOrder {
	return { ...recorded.order('order.json'), picks };
}

void test('every tiebreak the order can send reads in words', () => {
	for (const code of RESEARCH_CODES) {
		assert.equal(tiebreakWords(code), TIEBREAK_WORDS[code], code);
	}
	assert.equal(tiebreakWords('strength_of_schedule'), 'Strength of schedule');
	assert.equal(tiebreakWords('strength of schedule'), 'Strength of schedule');
	assert.equal(tiebreakWords('coin'), 'Coin toss');
	assert.equal(tiebreakWords('net_points'), 'Net points');
});

void test('no order row prints an underscore', () => {
	const codes = [...RESEARCH_CODES, 'some_new_rule', 'strength of schedule'];
	const picks = codes.map((code, i) => pickOf(i + 1, 1, code));
	for (const pick of [...picks, ...recorded.order('order.json').picks]) {
		assert.doesNotMatch(tiebreakOf(pick), /_/u, String(pick.tie_broken_by));
	}
});

void test('only round one picks a tiebreak decided name it', () => {
	assert.equal(tiebreakOf(pickOf(1, 1, 'strength_of_schedule')), 'Strength of schedule');
	assert.equal(tiebreakOf(pickOf(1, 1, null)), '');
	assert.equal(tiebreakOf(pickOf(40, 2, 'strength_of_schedule')), '');
});

void test('the column shows only when a row has a tiebreak to name', () => {
	assert.equal(showsTiebreaks(orderOf([pickOf(1, 1, null), pickOf(33, 2, 'coin')])), false);
	assert.equal(showsTiebreaks(orderOf([pickOf(1, 1, 'head_to_head'), pickOf(2, 1, null)])), true);
	assert.equal(showsTiebreaks(recorded.order('order.json')), true);
});
