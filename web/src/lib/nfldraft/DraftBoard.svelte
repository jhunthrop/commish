<script lang="ts">
	import { MediaQuery } from 'svelte/reactivity';
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import NeedBadge from './NeedBadge.svelte';
	import PosTag from './PosTag.svelte';
	import { type BoardFilter, filterBoard, LEGEND_POSITIONS, POSITIONS } from './board.ts';
	import { needAt } from './model.ts';
	import { DRAFT, positionLegend } from './words.ts';
	import type { Prospect, SessionTeam } from './types.ts';
	import './table.css';

	interface Props {
		board: readonly Prospect[];
		/** The club on the clock when it is the member's, else the member's first: its needs badge each row. */
		team: SessionTeam | undefined;
		/** The member is on the clock: each row carries Draft, the top row the verb. */
		canDraft: boolean;
		busy: boolean;
		filter: BoardFilter;
		onfilter: (filter: BoardFilter) => void;
		ondraft: (prospectId: string) => void;
		/** A tap on a prospect's name: his shelf. */
		onopen: (prospect: Prospect) => void;
		/** The picks made so far, for the count beside the title. */
		taken: number;
	}

	let { board, team, canDraft, busy, filter, onfilter, ondraft, onopen, taken }: Props = $props();

	const shown = $derived(filterBoard(board, team, filter));
	/** A desk, where the room's Enter drafts: the phone's verb carries no key it has no keyboard for. */
	const desk = new MediaQuery('min-width: 761px');
	const onBoard = $derived(
		POSITIONS.filter((p) => board.some((prospect) => prospect.position === p))
	);
</script>

<DisplayTitle size="section" note={DRAFT.shown(board.length, taken)}>{DRAFT.board}</DisplayTitle>
<p class="legend">{positionLegend(LEGEND_POSITIONS.filter((p) => onBoard.includes(p)))}</p>
<div class="filters">
	<ChipGroup label={DRAFT.position} variant="loose">
		<Chip pressed={filter === 'all'} onclick={() => onfilter('all')}>{DRAFT.all}</Chip>
		<Chip pressed={filter === 'needs'} onclick={() => onfilter('needs')}>{DRAFT.yourNeeds}</Chip>
		{#each onBoard as position (position)}
			<Chip pressed={filter === position} onclick={() => onfilter(position)}>{position}</Chip>
		{/each}
	</ChipGroup>
</div>
<Panel padding="none">
	<table class="nd-table board">
		<thead>
			<tr>
				<th class="n">{DRAFT.rank}</th>
				<th>{DRAFT.prospect}</th>
				<th>{DRAFT.position}</th>
				<th class="wide">{DRAFT.school}</th>
				<th>{DRAFT.need}</th>
				<th><span class="sr">{DRAFT.draft}</span></th>
			</tr>
		</thead>
		<tbody>
			{#each shown as prospect, i (prospect.prospect_id)}
				{@const lead = canDraft && i === 0}
				<tr class:lead data-prospect={prospect.prospect_id}>
					<td class="num">{prospect.board_rank}</td>
					<td>
						<button type="button" class="name" onclick={() => onopen(prospect)}
							><span class="who">{prospect.name}</span></button
						>
						<span class="under">{prospect.school}</span>
					</td>
					<td><PosTag position={prospect.position} /></td>
					<td class="wide">{prospect.school}</td>
					<td><NeedBadge level={needAt(team, prospect.position)} /></td>
					<td class="n">
						{#if lead}
							<Verb
								size="sm"
								key={desk.current ? 'Enter' : undefined}
								disabled={busy}
								onclick={() => ondraft(prospect.prospect_id)}>{DRAFT.draft}</Verb
							>
						{:else if canDraft}
							<Quiet size="sm" disabled={busy} onclick={() => ondraft(prospect.prospect_id)}
								>{DRAFT.draft}</Quiet
							>
						{/if}
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
</Panel>

<style>
	.legend {
		margin: var(--s-1) 0 var(--s-2);
		color: var(--ink-3);
		font-size: var(--t-sm);
	}

	.name {
		all: unset;
		cursor: pointer;
		text-decoration: underline;
		text-decoration-color: var(--line-strong);
		text-underline-offset: 3px;
	}

	.name:focus-visible {
		outline: 2px solid var(--accent);
		outline-offset: 2px;
	}

	.under {
		display: none;
		color: var(--ink-3);
		font-size: var(--t-sm);
	}

	.filters {
		margin-bottom: var(--s-2);
	}

	.lead td {
		background: var(--accent-wash);
		height: 56px;
	}

	.lead .who {
		font-family: var(--font-num);
		font-weight: 800;
		font-size: 26px;
		text-transform: uppercase;
	}

	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
	}

	@media (max-width: 760px) {
		.lead .who {
			font-size: 19px;
		}

		.under {
			display: block;
		}
	}
</style>
