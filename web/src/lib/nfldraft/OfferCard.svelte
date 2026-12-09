<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import { orderPickOf } from './model.ts';
	import { DRAFT, assetList, assetWords } from './words.ts';
	import type { DraftOrder, Reason } from './types.ts';
	import type { components } from '#lib/api/types.ts';

	type PendingOffer = components['schemas']['NFLDraftPendingOffer'];

	interface Props {
		pending: PendingOffer;
		order: DraftOrder;
		playerName: (id: string) => string;
		busy: boolean;
		onanswer: (offerId: string, accept: boolean) => void;
	}

	let { pending, order, playerName, busy, onanswer }: Props = $props();

	// The computer club offers: what it gives is what the member gets, and what it gets the member sends.
	const { offer } = $derived(pending);
	const send = $derived(
		assetList(offer.get.map((asset) => assetWords(asset, order, offer.with_team, playerName)))
	);
	const receive = $derived(
		assetList(offer.give.map((asset) => assetWords(asset, order, offer.from_team, playerName)))
	);
	const upTo = $derived(
		offer.get
			.map((asset) => orderPickOf(asset, order)?.overall)
			.filter((overall): overall is number => overall !== undefined)
			.sort((a, b) => a - b)[0] ?? null
	);
	const reasons = $derived(pending.reasons.map((reason: Reason) => reason.text));
</script>

<Panel padding="sm" edge="accent" as="section" label={DRAFT.offerFrom(offer.from_team, upTo)}>
	<PanelHead title={DRAFT.offerFrom(offer.from_team, upTo)} aside={DRAFT.offerOpen} />
	<dl class="sides">
		<div>
			<dt>{DRAFT.youSend}</dt>
			<dd>{send}</dd>
		</div>
		<div>
			<dt>{DRAFT.youGet}</dt>
			<dd>{receive}</dd>
		</div>
	</dl>
	{#each reasons as text (text)}<p class="reason">{text}</p>{/each}
	<div class="acts">
		<Quiet size="sm" disabled={busy} onclick={() => onanswer(pending.offer_id, true)}
			>{DRAFT.takeIt}</Quiet
		>
		<Quiet size="sm" disabled={busy} onclick={() => onanswer(pending.offer_id, false)}
			>{DRAFT.noThanks}</Quiet
		>
	</div>
</Panel>

<style>
	.sides {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: var(--s-3);
		margin: 0 0 var(--s-2);
	}

	dt {
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--ink-3);
	}

	dd {
		margin: 2px 0 0;
	}

	.reason {
		margin: 0 0 var(--s-1);
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	.acts {
		display: flex;
		gap: var(--s-2);
		margin-top: var(--s-2);
	}
</style>
