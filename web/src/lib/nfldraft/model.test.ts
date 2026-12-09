// The NFL mock draft's reads of the API's answers, against the shared fixture pack through the test
// stand-in (lib/testing/nfl-draft-fake.ts). Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { FAKE_SESSION_ID, FakeNflDraft } from '#lib/testing/nfl-draft-fake.ts';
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
	orderPickOf,
	orderRounds,
	orderTeams,
	roundOf,
	toggleAsset,
	upcoming,
	versionInstant
} from './model.ts';
import { balanceShare } from './trade.ts';
import type { Asset } from './types.ts';

const pick = (season: number, round: number, team: string): Asset => ({
	kind: 'pick',
	season,
	round,
	original_team: team,
	comp_seq: 0
});

function started(teams: string[] = ['TEN']): FakeNflDraft {
	const fake = new FakeNflDraft();
	fake.create({ teams, rounds: 2, speed: 'instant' });
	return fake;
}

void test('an asset of the draft year names its overall pick, a later one none', () => {
	const order = new FakeNflDraft().order();
	assert.equal(orderPickOf(pick(2027, 1, 'CHI'), order)?.overall, 6);
	assert.equal(orderPickOf(pick(2027, 2, 'DAL'), order)?.overall, 15);
	assert.equal(orderPickOf(pick(2028, 1, 'CHI'), order), null);
	assert.equal(orderPickOf({ kind: 'player', player_id: 'x' }, order), null);
});

void test('holders follow the session, so a pick traded before the draft sits with its new club', () => {
	const fake = started();
	const order = fake.order();
	const held = holders(fake.read(FAKE_SESSION_ID), order);
	assert.equal(held.get(15), 'CHI');
	assert.equal(held.get(1), 'TEN');
});

void test("the member's next pick is the one after the clock, and upcoming names the club it came from", () => {
	const fake = started();
	const session = fake.read(FAKE_SESSION_ID);
	const order = fake.order();
	assert.equal(session.on_clock?.overall, 1);
	assert.equal(memberNext(session, order)?.overall, 9);
	const fromDallas = upcoming(session, order).find((p) => p.overall === 15);
	assert.deepEqual(fromDallas && { team: fromDallas.team, from: fromDallas.from }, {
		team: 'CHI',
		from: 'DAL'
	});
	assert.equal(roundOf(9, order), 2);
});

void test('the acting team is the one on the clock when it is the member, else the first', () => {
	const fake = started(['CLE', 'TEN']);
	const session = fake.read(FAKE_SESSION_ID);
	assert.equal(actingTeam(session), 'TEN');
	fake.pick(session.board[0]?.prospect_id ?? '');
	assert.equal(actingTeam(fake.read(FAKE_SESSION_ID)), 'CLE');
});

void test('an offer toggles an asset on and off without touching the other side', () => {
	const base = emptyOffer('TEN', 'CHI');
	const one = toggleAsset(base, 'give', pick(2027, 1, 'TEN'));
	assert.equal(one.give.length, 1);
	assert.equal(base.give.length, 0, 'the offer is never changed in place');
	assert.equal(offerReady(one), false);
	const both = toggleAsset(one, 'get', pick(2027, 1, 'CHI'));
	assert.equal(offerReady(both), true);
	assert.equal(toggleAsset(both, 'give', pick(2027, 1, 'TEN')).give.length, 0);
	assert.notEqual(assetKey(pick(2027, 1, 'TEN')), assetKey(pick(2028, 1, 'TEN')));
});

void test('the board filters by the needs the team names high or medium, and by position', () => {
	const fake = started();
	const session = fake.read(FAKE_SESSION_ID);
	const ten = session.teams.find((t) => t.team === 'TEN');
	const needs = filterBoard(session.board, ten, 'needs');
	assert.ok(needs.length > 0);
	assert.ok(needs.every((p) => ['QB', 'OT', 'CB'].includes(p.position)));
	assert.ok(filterBoard(session.board, ten, 'QB').every((p) => p.position === 'QB'));
	assert.equal(needAt(ten, 'QB'), 'high');
	assert.equal(needAt(ten, 'WR'), 'low');
	assert.equal(needAt(ten, 'K'), null);
});

void test('the order lists each club by its first pick, and its rounds stop at seven', () => {
	const order = new FakeNflDraft().order();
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
