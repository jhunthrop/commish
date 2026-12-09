// The stand-in NFL mock draft API keeps the contract's rules the room leans on: the member picks only
// on the clock, a short trade gets a counter that is taken when sent, a computer offer moves the pick.
// Run with `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { FakeNflDraft, FakeRefusal } from './nfl-draft-fake.ts';

void test('the member picks on the clock and the computer runs to the next turn', () => {
	const fake = new FakeNflDraft();
	const session = fake.create({ teams: ['TEN'], rounds: 2, speed: 'instant' });
	assert.equal(session.on_clock?.is_member, true);
	const top = session.board[0]?.prospect_id ?? '';
	const after = fake.pick(top).session;
	assert.equal(after.on_clock?.is_member, false);
	assert.throws(() => fake.pick(after.board[0]?.prospect_id ?? ''), FakeRefusal);
	const step = fake.advance('member');
	assert.equal(step.session.on_clock?.overall, 9);
	assert.equal(step.events.filter((e) => e.kind === 'pick').length, 7);
	fake.pick(step.session.board[0]?.prospect_id ?? '');
	const done = fake.advance('member').session;
	assert.equal(done.done, true);
	assert.equal(fake.grades().teams[0]?.picks.length, 2);
});

void test('a short offer is declined with a counter, and the counter is taken when sent', () => {
	const fake = new FakeNflDraft();
	const session = fake.create({ teams: ['TEN'], rounds: 2, speed: 'instant' });
	const ten = session.teams.find((t) => t.team === 'TEN');
	const chi = session.teams.find((t) => t.team === 'CHI');
	const pick6 = chi?.picks[0];
	const later = ten?.picks.find((a) => a.season === 2029 && a.round === 1);
	assert.ok(pick6 && later);
	const offer = { from_team: 'TEN', with_team: 'CHI', give: [later], get: [pick6] };
	assert.equal(fake.preview(offer).legal, true);
	const answer = fake.propose(offer);
	assert.equal(answer.accepted, false);
	assert.ok(answer.counter);
	const taken = fake.propose(answer.counter);
	assert.equal(taken.accepted, true);
	assert.ok(
		taken.session.teams.find((t) => t.team === 'TEN')?.picks.some((a) => a.original_team === 'CHI')
	);
});

void test('a pick the club does not hold is refused in the preview', () => {
	const fake = new FakeNflDraft();
	fake.create({ teams: ['TEN'], rounds: 2, speed: 'instant' });
	const stray = { kind: 'pick' as const, season: 2027, round: 1, original_team: 'KC', comp_seq: 0 };
	const preview = fake.preview({ from_team: 'TEN', with_team: 'CHI', give: [stray], get: [stray] });
	assert.equal(preview.legal, false);
	assert.equal(preview.problems[0]?.code, 'not_owned');
});

void test('a computer offer waits on the clock and taking it moves the pick', () => {
	const fake = new FakeNflDraft();
	fake.create({ teams: ['CLE'], rounds: 2, speed: 'instant' });
	const step = fake.advance('member');
	const pending = step.session.pending_offers[0];
	assert.ok(pending);
	assert.equal(step.events.at(-1)?.kind, 'offer');
	const after = fake.answerOffer(pending.offer_id, true).session;
	assert.equal(after.pending_offers.length, 0);
	assert.equal(after.on_clock?.team, pending.offer.from_team);
});
