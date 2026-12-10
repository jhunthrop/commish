<script lang="ts">
	import Shelf from '#lib/ui/Shelf.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { needAt } from './model.ts';
	import { DRAFT, POSITION_WORDS, needFillWords, ordinal } from './words.ts';
	import type { Prospect, SessionTeam } from './types.ts';

	/** A prospect's shelf (Lane 323, a player tap is a shelf): his school, his position spelled out,
	 * his place on the consensus board and the need he fills for the club acting now, with Draft at
	 * the foot while that club is on the clock. */
	interface Props {
		prospect: Prospect;
		/** The club the member acts for now. */
		team: SessionTeam | undefined;
		canDraft: boolean;
		busy: boolean;
		ondraft: (prospectId: string) => void;
		onclose: () => void;
	}

	let { prospect, team, canDraft, busy, ondraft, onclose }: Props = $props();

	const facts = $derived([
		{ k: DRAFT.shelfPosition, v: POSITION_WORDS[prospect.position] },
		{ k: DRAFT.school, v: prospect.school },
		{ k: DRAFT.consensus, v: ordinal(prospect.board_rank) },
		...(team
			? [
					{
						k: DRAFT.forTeam(team.team),
						v: needFillWords(needAt(team, prospect.position), prospect.position)
					}
				]
			: [])
	]);
</script>

<Shelf label={prospect.name} closeLabel={DRAFT.close} {onclose}>
	<h2 class="name">{prospect.name}</h2>
	<dl class="lines">
		{#each facts as fact (fact.k)}
			<div>
				<dt>{fact.k}</dt>
				<dd>{fact.v}</dd>
			</div>
		{/each}
	</dl>
	{#snippet foot()}
		{#if canDraft}
			<Verb disabled={busy} onclick={() => ondraft(prospect.prospect_id)}
				>{DRAFT.draftHim(prospect.name)}</Verb
			>
		{/if}
	{/snippet}
</Shelf>

<style>
	.name {
		margin: 0 0 var(--s-3);
		font-family: var(--font-num);
		font-weight: 800;
		font-size: var(--t-xl);
		text-transform: uppercase;
	}

	.lines {
		margin: 0;
	}

	.lines div {
		display: flex;
		justify-content: space-between;
		gap: var(--s-3);
		padding: 10px 0;
		border-top: 1px solid var(--line);
	}

	dt {
		color: var(--ink-3);
	}

	dd {
		margin: 0;
		text-align: right;
		font-weight: 600;
	}
</style>
