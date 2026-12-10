<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import { overallOf } from './model.ts';
	import { DRAFT, assetList, assetWords } from './words.ts';
	import type { DraftSession, PendingOffer, Reason } from './types.ts';

	interface Props {
		pending: PendingOffer;
		session: DraftSession;
		playerName: (id: string) => string;
		busy: boolean;
		onanswer: (offerId: string, accept: boolean) => void;
		/** One row, for the trade screen where the sides need the height (Lane 325). */
		compact?: boolean;
	}

	let { pending, session, playerName, busy, onanswer, compact = false }: Props = $props();

	// The offer is the member's side of the trade, as the engine records it: from_team is the member's
	// club and gives, with_team is the computer club that proposed it and moves up to the best pick
	// the member gives.
	const { offer } = $derived(pending);
	const send = $derived(
		assetList(offer.give.map((asset) => assetWords(asset, session, offer.from_team, playerName)))
	);
	const receive = $derived(
		assetList(offer.get.map((asset) => assetWords(asset, session, offer.with_team, playerName)))
	);
	const upTo = $derived(
		offer.give
			.map((asset) => overallOf(asset, session))
			.filter((overall): overall is number => overall !== null)
			.sort((a, b) => a - b)[0] ?? null
	);
	const title = $derived(DRAFT.offerFrom(offer.with_team, upTo));
	const reasons = $derived(pending.reasons.map((reason: Reason) => reason.text));
</script>

{#snippet acts()}
	<Quiet size="sm" disabled={busy} onclick={() => onanswer(pending.offer_id, true)}
		>{DRAFT.takeIt}</Quiet
	>
	<Quiet size="sm" disabled={busy} onclick={() => onanswer(pending.offer_id, false)}
		>{DRAFT.noThanks}</Quiet
	>
{/snippet}

{#if compact}
	<section class="row" aria-label={title}>
		<span class="what"
			><b>{title}</b>
			<span class="terms">{DRAFT.youGet}: {receive}</span>
			{#if reasons[0]}<small>{reasons[0]}</small>{/if}</span
		>
		<span class="row-acts">{@render acts()}</span>
	</section>
{:else}
	<Panel padding="sm" edge="accent" as="section" label={title}>
		<PanelHead {title} />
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
			{@render acts()}
			<span class="open">{DRAFT.offerOpen}</span>
		</div>
	</Panel>
{/if}

<style>
	.row {
		display: flex;
		align-items: center;
		gap: var(--s-3);
		padding: 8px 12px;
		border: 1px solid var(--line-strong);
		border-left: 3px solid var(--accent);
		border-radius: var(--r-md);
		background: var(--surface);
	}

	.what {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 2px var(--s-3);
		min-width: 0;
	}

	.what small {
		flex-basis: 100%;
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	.what b {
		white-space: nowrap;
	}

	.terms {
		font-weight: 600;
	}

	@media (max-width: 760px) {
		.row {
			flex-wrap: wrap;
		}

		.row-acts {
			margin-left: 0;
		}
	}

	.row-acts {
		display: flex;
		gap: var(--s-2);
		margin-left: auto;
	}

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
		font-weight: 600;
	}

	.reason {
		margin: 0 0 var(--s-1);
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	.acts {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--s-2);
		margin-top: var(--s-2);
	}

	.open {
		color: var(--ink-3);
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
	}
</style>
