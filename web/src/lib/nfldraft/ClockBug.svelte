<script lang="ts">
	import { teamName } from './teams.ts';
	import { DRAFT } from './words.ts';

	interface Props {
		overall: number;
		team: string;
		round: number | null;
		/** The member's next pick after this one, or null with none left. */
		yourNext: number | null;
		/** The member's clock as m:ss, or null when it is off or not the member's turn. */
		clock: string | null;
	}

	let { overall, team, round, yourNext, clock }: Props = $props();
</script>

<div class="bug" role="status">
	<div class="cell lit"><span class="k">{DRAFT.pick}</span><span class="v">{overall}</span></div>
	<div class="cell team">
		<span class="k">{DRAFT.onClock}</span><span class="v">{teamName(team)}</span>
	</div>
	{#if round !== null}<div class="cell">
			<span class="k">{DRAFT.round}</span><span class="v">{round}</span>
		</div>{/if}
	{#if yourNext !== null}<div class="cell wide">
			<span class="k">{DRAFT.yourNext}</span><span class="v">{yourNext}</span>
		</div>{/if}
	{#if clock !== null}<div class="cell">
			<span class="k">{DRAFT.clock}</span><span class="v">{clock}</span>
		</div>{/if}
</div>

<style>
	.bug {
		display: flex;
		align-items: stretch;
		background: var(--scoreboard);
		color: var(--scoreboard-ink);
		border-radius: var(--r-md);
		overflow: hidden;
		margin-bottom: var(--s-4);
	}

	.cell {
		display: flex;
		flex-direction: column;
		padding: 10px 16px;
		border-right: 1px solid var(--scoreboard-line);
	}

	.cell:last-child {
		border-right: 0;
	}

	.k {
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--scoreboard-ink-2);
	}

	.v {
		font-family: var(--font-num);
		font-weight: 800;
		font-size: 28px;
		line-height: 1.05;
	}

	.lit {
		background: var(--scoreboard-num);
		color: var(--scoreboard-num-ink);
	}

	.lit .k {
		color: var(--scoreboard-num-ink);
	}

	.team {
		flex: 1;
		min-width: 0;
	}

	.team .v {
		text-transform: uppercase;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	@media (max-width: 760px) {
		.cell {
			padding: 8px 10px;
		}

		.v {
			font-size: 22px;
		}

		.wide {
			display: none;
		}
	}
</style>
