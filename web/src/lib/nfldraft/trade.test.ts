// The trade screen's reads (Lane 325): the clubs it leads with, every asset's points and each side's
// total, the meter's words, the outlook in words, and the replay's previews by offer, against the
// engine's recorded answers (shared/fixtures/nfl-draft/api/). Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Replay, readRecorded, recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { assetKey } from './model.ts';
import {
	bestValue,
	defaultPartner,
	findPartners,
	LEAD_CLUBS,
	leadClubs,
	meterWords,
	partners,
	pointsFigure,
	sideTotal,
	valueMap,
	valueOf
} from './trade.ts';
import { DRAFT, OUTLOOK_WORDS } from './words.ts';
import type { Offer, TradePreview } from './types.ts';

const opened = (): TradePreview => recorded.preview('trade-preview-open.json');
const session = () => recorded.session('session.json');

const short: Offer = {
	from_team: 'CHI',
	with_team: 'DAL',
	give: [{ kind: 'pick', season: 2028, round: 2, original_team: 'CHI', comp_seq: 0 }],
	get: [{ kind: 'pick', season: 2028, round: 1, original_team: 'DAL', comp_seq: 0 }]
};

void test('the sheet leads with the clubs that want the pick, each once, with why', () => {
	const read = opened();
	const lead = leadClubs(read.suitors ?? [], session(), 'CHI');
	assert.ok(lead.length > 0 && lead.length <= LEAD_CLUBS, 'a few clubs, not a wall');
	assert.equal(new Set(lead.map((club) => club.team)).size, lead.length, 'each club once');
	const [first] = lead;
	assert.ok(first);
	assert.equal(first.team, 'DAL');
	assert.equal(first.pick, 7);
	assert.equal(first.why, 'Needs a defensive tackle, Cole Easterly is on the board');
	assert.equal(defaultPartner(session(), 'CHI', lead), 'DAL');
});

void test('with no club wanting the pick, the sheet leads with the next clubs and their needs', () => {
	const lead = leadClubs([], session(), 'CHI');
	assert.ok(lead.length > 0 && lead.length <= LEAD_CLUBS);
	assert.ok(lead.every((club) => club.team !== 'CHI' && (club.pick ?? 0) > 6));
	assert.match(lead[0]?.why ?? '', /^Needs a|^No top need$/u);
});

void test('the search finds a club by name or code', () => {
	const all = partners(session(), 'CHI');
	assert.deepEqual(
		findPartners(all, 'dallas').map((club) => club.team.team),
		['DAL']
	);
	assert.deepEqual(
		findPartners(all, 'NYJ').map((club) => club.team.team),
		['NYJ']
	);
	assert.equal(findPartners(all, '').length, all.length);
	assert.equal(findPartners(all, 'nobody').length, 0);
});

void test("every asset carries its points, and the sides' totals give the balance", () => {
	const values = valueMap(opened().values ?? []);
	const chi = session().teams.find((team) => team.team === 'CHI');
	for (const asset of chi?.picks ?? []) {
		assert.notEqual(valueOf(values, 'CHI', asset), null, assetKey(asset));
	}
	const read = recorded.preview('trade-preview.json');
	const balance = sideTotal(values, short, 'get') - sideTotal(values, short, 'give');
	assert.ok(Math.abs(balance - read.neutral_balance) < 0.11, String(balance));
	const [chicagoPick] = short.give;
	assert.ok(chicagoPick);
	assert.equal(valueOf(values, 'DAL', chicagoPick), null, 'held by Chicago');
	assert.ok((bestValue(values, 'CHI', chi?.picks ?? []) ?? 0) > 0);
	assert.equal(bestValue(values, 'CHI', []), null);
});

void test('the meter speaks from the member side, never a sign', () => {
	assert.equal(meterWords(81.9), 'You gain 81.9');
	assert.equal(meterWords(-12.34), 'You give up 12.3');
	assert.equal(meterWords(0.02), DRAFT.even);
	assert.equal(pointsFigure(-0.01), '0.0');
	assert.equal(pointsFigure(13.25), '13.3');
});

void test('the outlook reads in words, and fill is the least the club takes', () => {
	assert.equal(
		OUTLOOK_WORDS[recorded.preview('trade-preview.json').outlook ?? 'close'],
		'Unlikely'
	);
	const filled = recorded.preview('trade-preview-fill.json').fill;
	assert.ok(filled);
	assert.deepEqual(filled.get, short.get);
	assert.ok(filled.give.length > short.give.length);
	assert.equal(recorded.preview('trade-preview-filled.json').outlook, 'likely_yes');
	assert.equal(recorded.preview('trade-preview-open.json').outlook, undefined);
});

void test('the replay answers a preview for its own offer, again and again, never another', () => {
	const replay = new Replay(readRecorded());
	const path = '/nfl-draft/sessions/6e000000-0000-4000-8000-000000000001/trades/preview';
	const data = (body: unknown, at = path): TradePreview =>
		replay.answer('POST', at, body).envelope.data as TradePreview;
	assert.equal(data(short).neutral_balance, 10.8);
	assert.equal(data(short).neutral_balance, 10.8, 'a read answers as often as it is asked');
	assert.ok(data(short, `${path}?fill=true`).fill);
	const halfway: Offer = { ...short, get: [] };
	assert.equal(data(halfway).neutral_balance, 10.8, 'an offer never recorded: the last read');
});
