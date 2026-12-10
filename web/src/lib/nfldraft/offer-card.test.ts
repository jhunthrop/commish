// The offer card as it renders (Lane 323): a computer club's offer for the member's pick names the
// club and the pick it wants, what each side sends, its reason sentence, and Accept and Decline.
// Built by hand with the field Lane 322 adds (need_position), over the recorded session. Run with
// `npm test`.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Component } from 'svelte';
import { render } from 'svelte/server';
import { recorded } from '#lib/testing/nfl-draft-recorded.ts';
import { compiled } from '#lib/testing/svelte-ssr.ts';
import { DRAFT } from './words.ts';
import type { DraftSession, PendingOffer } from './types.ts';

interface CardProps {
	pending: PendingOffer;
	session: DraftSession;
	playerName: (id: string) => string;
	busy: boolean;
	onanswer: (offerId: string, accept: boolean) => void;
	compact?: boolean;
}

const REASON = 'Chicago needs an edge rusher and wants No. 1 for Trent Abernathy.';

const pending: PendingOffer = {
	offer_id: 'offer-1',
	need_position: 'EDGE',
	offer: {
		from_team: 'TEN',
		with_team: 'CHI',
		give: [{ kind: 'pick', season: 2027, round: 1, original_team: 'TEN', comp_seq: 0 }],
		get: [
			{ kind: 'pick', season: 2027, round: 1, original_team: 'CHI', comp_seq: 0 },
			{ kind: 'pick', season: 2028, round: 2, original_team: 'CHI', comp_seq: 0 }
		]
	},
	reasons: [{ code: 'frame_gain', text: REASON, team: 'CHI', amount: 4.2 }]
};

async function card(props: Partial<CardProps> = {}): Promise<string> {
	const mod = (await import(compiled(new URL('./OfferCard.svelte', import.meta.url)))) as {
		default: Component<CardProps>;
	};
	return render(mod.default, {
		props: {
			pending,
			session: recorded.session('session-create.json'),
			playerName: (id) => id,
			busy: false,
			onanswer: () => {
				throw new Error('a render answered the offer');
			},
			...props
		}
	}).body;
}

void test('the card names the club, the pick it wants, both sides and the reason', async () => {
	const html = await card();
	assert.ok(html.includes(DRAFT.offerFrom('CHI', 1)), 'Chicago wants No. 1');
	assert.ok(html.includes('No. 1'), 'what the member sends');
	assert.ok(html.includes('No. 6 and 2028 round 2'), 'what Chicago sends');
	assert.ok(html.includes(REASON), 'the reason sentence names the player and the need');
	assert.ok(html.includes(`>${DRAFT.takeIt}<`) && html.includes(`>${DRAFT.noThanks}<`));
	assert.doesNotMatch(html, /disabled/u);
});

void test('a busy room holds both answers', async () => {
	const html = await card({ busy: true });
	assert.equal(html.match(/disabled/gu)?.length, 2);
});

void test('the trade screen draws the offer in one row: the club, what the member gets, both answers', async () => {
	const html = await card({ compact: true });
	assert.ok(html.includes(DRAFT.offerFrom('CHI', 1)));
	assert.ok(html.includes(`${DRAFT.youGet}: No. 6 and 2028 round 2`));
	assert.ok(html.includes(`>${DRAFT.takeIt}<`) && html.includes(`>${DRAFT.noThanks}<`));
	assert.ok(!html.includes(DRAFT.offerOpen), 'the room says how long it stays open, not the row');
});
