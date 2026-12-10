// The pick stream, the trade sheet's partners and done line, the setup's remembered choice and the
// new words (Lane 323), against the engine's recorded answers (shared/fixtures/nfl-draft/api/).
// Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { readSetup } from './room.ts';
import {
	pickTag,
	ranksText,
	readRanks,
	rememberRanks,
	shownPicks,
	streamClock,
	streamRows,
	TAG_SPOTS,
	topNeeds
} from './stream.ts';
import { dealSides, defaultPartner, partners, splitPicks } from './trade.ts';
import {
	DASH,
	capFigure,
	needFillWords,
	ordinal,
	picksByYear,
	positionLegend,
	possessive
} from './words.ts';
import type { DraftSession, Offer } from './types.ts';

const created = (): DraftSession => recorded.session('session-create.json');
const atSix = (): DraftSession => recorded.step('advance-to-member.json').session;

void test('a pick is a reach or a steal only at TAG_SPOTS spots or more from its board rank', () => {
	assert.deepEqual(pickTag(11, 3), { kind: 'reach', spots: 8 });
	assert.deepEqual(pickTag(6, 34), { kind: 'steal', spots: 28 });
	assert.equal(pickTag(3 + TAG_SPOTS - 1, 3), null);
	assert.deepEqual(pickTag(3 + TAG_SPOTS, 3), { kind: 'reach', spots: TAG_SPOTS });
	assert.equal(pickTag(undefined, 3), null, 'no rank known, no tag');
});

void test('the room keeps every board rank it has seen, and they survive storage', () => {
	const board = created().board;
	const kept = rememberRanks(new Map(), board);
	assert.equal(kept.size, board.length);
	assert.equal(rememberRanks(kept, board), kept, 'nothing new keeps the same map');
	const back = readRanks(ranksText(kept));
	assert.deepEqual([...back], [...kept]);
	assert.equal(readRanks(null).size, 0);
	assert.equal(readRanks('not json').size, 0);
	assert.equal(readRanks('{"a":1}').size, 0);
	assert.equal(readRanks('[["a",1],["b","x"]]').size, 1);
});

void test('the stream shows the picks played in so far, then the rest of the order to come', () => {
	const session = atSix();
	const made = session.picks.length;
	assert.ok(made >= 2);
	const rows = streamRows(session, 1);
	assert.equal(rows[0]?.pick?.overall, session.picks[0]?.overall);
	assert.equal(rows[1]?.pick, null, 'the second pick is still playing in');
	assert.equal(rows.at(1)?.team, session.picks.at(1)?.team);
	const all = streamRows(session, made);
	assert.equal(all.filter((row) => row.pick !== null).length, made);
	const overalls = all.map((row) => row.overall);
	assert.deepEqual(
		overalls,
		[...overalls].sort((a, b) => a - b),
		'in order'
	);
	assert.equal(shownPicks(session.picks, 99).length, made);
	assert.equal(shownPicks(session.picks, -1).length, 0);
});

void test('while the stream plays the bug names the next pick to land, then the clock', () => {
	const session = atSix();
	assert.deepEqual(streamClock(session, 0), {
		overall: session.picks[0]?.overall,
		team: session.picks[0]?.team
	});
	assert.equal(streamClock(session, session.picks.length)?.overall, session.on_clock?.overall);
});

void test('top needs are the high needs, at most three', () => {
	const ten = created().teams.find((team) => team.team === 'TEN');
	const needs = topNeeds(ten);
	assert.ok(needs.length > 0 && needs.length <= 3);
	assert.ok(needs.every((p) => ten?.needs.find((n) => n.position === p)?.level === 'high'));
	assert.deepEqual(topNeeds(undefined), []);
});

void test('partners run by their next pick, and the sheet opens on the nearest club behind', () => {
	const session = created();
	const list = partners(session, 'TEN');
	assert.ok(list.every((p) => p.team.team !== 'TEN'));
	const nexts = list.map((p) => p.next ?? Infinity);
	assert.deepEqual(
		nexts,
		[...nexts].sort((a, b) => a - b)
	);
	const behind = defaultPartner(session, 'TEN');
	assert.equal(behind, list[0]?.team.team, 'the club picking right after No. 1');
	assert.notEqual(behind, 'TEN');
});

void test("a club's picks split into this draft's and the later years'", () => {
	const session = created();
	const ten = session.teams.find((team) => team.team === 'TEN');
	const { now, later } = splitPicks(ten?.picks ?? [], session);
	assert.ok(now.length > 0);
	assert.ok(now.every((asset) => asset.season === session.draft_year));
	assert.ok(later.every((asset) => (asset.season ?? 0) > session.draft_year));
	assert.equal(now.length + later.length, ten?.picks.length);
});

void test('a done deal reads from the member side: what it now has and what it gave up', () => {
	const session = created();
	const offer: Offer = {
		from_team: 'TEN',
		with_team: 'CHI',
		give: [{ kind: 'pick', season: 2027, round: 1, original_team: 'TEN', comp_seq: 0 }],
		get: [
			{ kind: 'pick', season: 2027, round: 1, original_team: 'CHI', comp_seq: 0 },
			{ kind: 'pick', season: 2028, round: 2, original_team: 'CHI', comp_seq: 0 },
			{ kind: 'player', player_id: 'p1' }
		]
	};
	const sides = dealSides(offer, session, (id) => (id === 'p1' ? 'Rafael Ashdown' : id));
	assert.equal(sides.gave, 'No. 1');
	assert.equal(sides.got, 'No. 6, a 2028 round 2 pick and Rafael Ashdown');
});

void test('picks group by year: this draft by overall, later years by round with their source', () => {
	const session = created();
	const chi = session.teams.find((team) => team.team === 'CHI');
	const lines = picksByYear(chi?.picks ?? [], session, 'CHI');
	assert.match(lines[0] ?? '', /^2027: 6, /u);
	assert.ok(lines.slice(1).every((line) => /^20\d\d: rounds? /u.test(line)));
});

void test('the setup remembers rounds and speed, one round instant by default, within the order', () => {
	assert.deepEqual(readSetup(null, 7), { rounds: 1, speed: 'instant' });
	assert.deepEqual(readSetup('{"rounds":3,"speed":"paced"}', 7), { rounds: 3, speed: 'paced' });
	assert.deepEqual(readSetup('{"rounds":7,"speed":"paced"}', 2), { rounds: 2, speed: 'paced' });
	assert.deepEqual(readSetup('{"rounds":0,"speed":"warp"}', 7), { rounds: 1, speed: 'instant' });
	assert.deepEqual(readSetup('nope', 7), { rounds: 1, speed: 'instant' });
});

void test('the words: places, possessives, positions, need fills and cap figures', () => {
	assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22, 103].map(ordinal), [
		'1st',
		'2nd',
		'3rd',
		'4th',
		'11th',
		'12th',
		'13th',
		'21st',
		'22nd',
		'103rd'
	]);
	assert.equal(possessive('Los Angeles Chargers'), "Los Angeles Chargers'");
	assert.equal(possessive('Miami'), "Miami's");
	assert.equal(positionLegend(['EDGE', 'IOL']), 'EDGE edge rusher, IOL interior offensive line');
	assert.equal(needFillWords('high', 'LB'), 'Fills a high need at linebacker');
	assert.equal(needFillWords(null, 'K'), 'No need named at kicker');
	assert.equal(capFigure(0), DASH);
	assert.equal(capFigure(20_000), DASH, 'under $0.05M reads as none');
	assert.equal(capFigure(-34_200_000), '-$34.2M');
	assert.equal(capFigure(47_600_000), '$47.6M');
});
