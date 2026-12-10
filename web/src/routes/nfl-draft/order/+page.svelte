<script lang="ts">
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import FactStrip from '#lib/ui/FactStrip.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Shell from '#lib/ui/Shell.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import { orderFacts, showsTiebreaks, tiebreakOf } from '#lib/nfldraft/order-facts.ts';
	import { teamName } from '#lib/nfldraft/teams.ts';
	import { DRAFT, fallbackWords, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftOrder } from '#lib/nfldraft/types.ts';
	import '#lib/nfldraft/table.css';

	let order = $state<DraftOrder | null>(null);
	let error = $state<unknown>(null);
	const tiebreaks = $derived(order ? showsTiebreaks(order) : false);

	onMount(async () => {
		try {
			order = await nflDraft.order();
		} catch (e) {
			error = e;
		}
	});
</script>

<svelte:head>
	<title>{DRAFT.orderTitle} · Commish</title>
</svelte:head>

<Shell title={DRAFT.section} active="mock">
	{#snippet tail()}
		<Verb href={resolve('/nfl-draft')}>{DRAFT.startOne}</Verb>
	{/snippet}
	<div class="page">
		<div class="head">
			<DisplayTitle size="page">{DRAFT.orderTitle}</DisplayTitle>
			{#if order}<FactStrip label={DRAFT.orderTitle} cells={orderFacts(order)} />{/if}
		</div>
		{#if order}
			{#if order.fallbacks.length > 0}
				<Panel padding="sm" edge="quiet" as="section" label={DRAFT.fallbacks}>
					<ul class="fallbacks">
						{#each order.fallbacks as fallback (fallback.piece)}<li>
								{fallbackWords(fallback)}
							</li>{/each}
					</ul>
				</Panel>
			{/if}
			<Panel padding="none">
				<table class="nd-table">
					<thead>
						<tr>
							<th class="n">{DRAFT.pick}</th>
							<th class="n">{DRAFT.round}</th>
							<th>{DRAFT.team}</th>
							<th>{DRAFT.from}</th>
							{#if tiebreaks}<th class="wide">{DRAFT.tiebreak}</th>{/if}
						</tr>
					</thead>
					<tbody>
						{#each order.picks as pick (pick.overall)}
							<tr>
								<td class="num">{pick.overall}</td>
								<td class="n">{pick.round}.{pick.pick_in_round}</td>
								<td>
									<span class="who">{teamName(pick.owner_team)}</span>
									{#if pick.comp}<span class="meta">{DRAFT.comp}</span>{/if}
								</td>
								<td class="dim">
									{pick.original_team === pick.owner_team ? '' : teamName(pick.original_team)}
								</td>
								{#if tiebreaks}<td class="wide dim">{tiebreakOf(pick)}</td>{/if}
							</tr>
						{/each}
					</tbody>
				</table>
			</Panel>
		{/if}
		{#if error}<ProblemLine>{problemWords(error)}</ProblemLine>{/if}
	</div>
</Shell>

<style>
	.page {
		padding: var(--s-5);
		max-width: 900px;
		display: grid;
		gap: var(--s-4);
	}

	.head {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-5);
		align-items: flex-end;
	}

	.fallbacks {
		margin: 0;
		padding-left: var(--s-4);
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	@media (max-width: 760px) {
		.page {
			padding: var(--s-3);
		}
	}
</style>
