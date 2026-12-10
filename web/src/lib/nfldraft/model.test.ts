// The NFL mock draft's reads of the API's answers, against the engine's recorded answers
// (shared/fixtures/nfl-draft/api/, through lib/testing/nfl-draft-recorded.ts). Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { filterBoard } from './board.ts';
import {
	actingTeam,
	assetKey,
	clockLeft,
	clockWords,
	emptyOffer,
	holders,
	memberNext,
	needAt,
	offerReady,
	orderRounds,
	orderTeams,
	overallOf,
	roundOf,
	toggleAsset,
	upcoming,
	versionInstant
} from './model.ts';
import { balanceShare } from './trade.ts';
import type { Asset, DraftSession } from './types.ts';

const pick = (season: number, round: number, team: string, compSeq = 0): Asset => ({
	kind: 'pick',
	season,
	round,
	original_team: team,
	comp_seq: compSeq
});

const created = (): DraftSession => recorded.session('session-create.json');
const atSix = (): DraftSession => recorded.step('advance-to-member.json').session;

void test("an asset of the session's draft names its overall from the pinned order, a later one none", () => {
	const session = created();
	assert.equal(overallOf(pick(2027, 1, 'CHI'), session), 6);
	assert.equal(overallOf(pick(2027, 2, 'DAL'), session), 15);
	assert.equal(overallOf({ ...pick(2027, 2, 'DAL'), overall: 99 }, session), 99, 'an answer says');
	assert.equal(overallOf(pick(2027, 2, 'DAL', 1), session), null, 'no such compensatory pick');
	assert.equal(overallOf(pick(2028, 1, 'CHI'), session), null);
	assert.equal(overallOf({ kind: 'player', player_id: 'x' }, session), null);
});

void test('holders follow the session, so a pick traded before the draft sits with its new club', () => {
	const held = holders(created());
	assert.equal(held.get(15), 'CHI');
	assert.equal(held.get(1), 'TEN');
});

void test("the member's next pick comes after the clock, and upcoming names the club it came from", () => {
	const session = created();
	assert.equal(session.on_clock?.overall, 1);
	assert.equal(memberNext(session)?.overall, 6);
	const fromDallas = upcoming(session).find((p) => p.overall === 15);
	assert.deepEqual(fromDallas && { team: fromDallas.team, from: fromDallas.from }, {
		team: 'CHI',
		from: 'DAL'
	});
	assert.equal(roundOf(9, session), 2);
	assert.equal(roundOf(99, session), null);
	const later = atSix();
	assert.equal(upcoming(later)[0]?.overall, 6, 'the picks made drop off');
	assert.equal(memberNext(later)?.overall, 9);
});

void test('the acting team is the one on the clock when it is the member, else the first', () => {
	assert.equal(actingTeam(created()), 'TEN');
	assert.equal(actingTeam(atSix()), 'CHI');
	const computer = recorded.step('pick-first.json').session;
	assert.equal(computer.on_clock?.is_member, false);
	assert.equal(actingTeam(computer), 'TEN');
});

void test('an offer toggles an asset on and off without touching the other side', () => {
	const base = emptyOffer('TEN', 'CHI');
	const one = toggleAsset(base, 'give', pick(2027, 1, 'TEN'));
	assert.equal(one.give.length, 1);
	assert.equal(base.give.length, 0, 'the offer is never changed in place');
	assert.equal(offerReady(one), false);
	const both = toggleAsset(one, 'get', { kind: 'player', player_id: '00-0099018' });
	assert.equal(offerReady(both), true);
	assert.equal(toggleAsset(both, 'give', pick(2027, 1, 'TEN')).give.length, 0);
	assert.notEqual(assetKey(pick(2027, 1, 'TEN')), assetKey(pick(2028, 1, 'TEN')));
});

void test('the board filters by the needs the team names high or medium, and by position', () => {
	const session = created();
	const ten = session.teams.find((t) => t.team === 'TEN');
	const needs = filterBoard(session.board, ten, 'needs');
	assert.ok(needs.length > 0);
	const named = new Set((ten?.needs ?? []).filter((n) => n.level !== 'low').map((n) => n.position));
	assert.ok(needs.every((p) => named.has(p.position)));
	assert.ok(!named.has('WR'));
	assert.ok(filterBoard(session.board, ten, 'QB').every((p) => p.position === 'QB'));
	assert.equal(needAt(ten, 'QB'), 'high');
	assert.equal(needAt(ten, 'WR'), 'low');
	assert.equal(needAt(ten, 'K'), 'medium');
	assert.equal(ten?.needs.length, 14);
});

void test('the order lists each club by its first pick, and its rounds stop at seven', () => {
	const order = recorded.order('order.json');
	const teams = orderTeams(order);
	assert.equal(teams[0]?.team, 'TEN');
	assert.deepEqual(teams.find((t) => t.team === 'CHI')?.picks, [6, 14, 15]);
	assert.deepEqual(orderTeams(order, 1).find((t) => t.team === 'CHI')?.picks, [6]);
	assert.equal(orderRounds(order), 2);
});

void test('a pack version reads as its instant, and the clock counts down to zero, never under', () => {
	assert.equal(versionInstant('2027-20261209T0500Z')?.toISOString(), '2026-12-09T05:00:00.000Z');
	assert.equal(versionInstant('nonsense'), null);
	const start = Date.UTC(2027, 3, 24, 0, 0, 0);
	assert.equal(clockLeft(start, start, 180), 180);
	assert.equal(clockLeft(start, start + 61_500, 180), 119);
	assert.equal(clockLeft(start, start + 999_000, 180), 0);
	assert.equal(clockWords(119), '1:59');
	assert.equal(clockWords(5), '0:05');
});

void test('the even read bar runs to its ends and no further', () => {
	assert.equal(balanceShare(0), 0);
	assert.equal(balanceShare(5), 0.5);
	assert.equal(balanceShare(-40), -1);
});
