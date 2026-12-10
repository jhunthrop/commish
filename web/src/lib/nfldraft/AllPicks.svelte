<script lang="ts">
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import PosTag from './PosTag.svelte';
	import { roundOf } from './model.ts';
	import { teamName } from './teams.ts';
	import { DASH, DRAFT } from './words.ts';
	import type { DraftSession } from './types.ts';
	import './table.css';

	/** Every pick of the draft (Lane 323): the whole draft to share, with a filter by round, each
	 * pick's club, player, position and board rank, the member's clubs marked. */
	interface Props {
		session: DraftSession;
		/** Board ranks the room saw, by prospect id; a pick with none shows a dash. */
		ranks: ReadonlyMap<string, number>;
	}

	let { session, ranks }: Props = $props();

	let round = $state<number | null>(null);
	const mine = $derived(new Set(session.member_teams));
	const rounds = $derived(Array.from({ length: session.rounds }, (_, i) => i + 1));
	const rows = $derived(
		session.picks.filter((pick) => round === null || roundOf(pick.overall, session) === round)
	);
</script>

<section class="all" aria-label={DRAFT.allPicks}>
	<DisplayTitle size="section" note={String(session.picks.length)}>{DRAFT.allPicks}</DisplayTitle>
	{#if session.rounds > 1}
		<div class="filters">
			<ChipGroup label={DRAFT.round} variant="loose">
				<Chip pressed={round === null} onclick={() => (round = null)}>{DRAFT.allRounds}</Chip>
				{#each rounds as n (n)}
					<Chip pressed={round === n} onclick={() => (round = n)}>{DRAFT.roundN(n)}</Chip>
				{/each}
			</ChipGroup>
		</div>
	{/if}
	<Panel padding="none">
		<table class="nd-table">
			<thead>
				<tr>
					<th class="n">{DRAFT.pick}</th><th>{DRAFT.team}</th><th>{DRAFT.player}</th>
					<th>{DRAFT.position}</th><th class="n">{DRAFT.boardRank}</th>
				</tr>
			</thead>
			<tbody>
				{#each rows as pick (pick.overall)}
					<tr class:mine={mine.has(pick.team)}>
						<td class="num">{pick.overall}</td>
						<td class="text">{teamName(pick.team)}</td>
						<td class="text"><span class="who">{pick.name}</span></td>
						<td><PosTag position={pick.position} /></td>
						<td class="num">{ranks.get(pick.prospect_id) ?? DASH}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</Panel>
</section>

<style>
	.all {
		margin-top: var(--s-7);
	}

	.filters {
		margin: var(--s-2) 0;
	}

	.text {
		white-space: normal;
	}
</style>
