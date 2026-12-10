<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import NeedBadge from './NeedBadge.svelte';
	import { teamName } from './teams.ts';
	import { DRAFT, money, picksByYear } from './words.ts';
	import type { DraftSession, SessionTeam } from './types.ts';

	interface Props {
		team: SessionTeam;
		session: DraftSession;
	}

	let { team, session }: Props = $props();

	const picks = $derived(picksByYear(team.picks, session, team.team));
	/** The full need profile, every position high to low (the API sends all 14). */
	const needs = $derived(team.needs);
</script>

<Panel padding="sm" as="section" label={teamName(team.team)}>
	<PanelHead title={teamName(team.team)} />
	<dl class="lines">
		<div>
			<dt>
				{DRAFT.capSpace(session.draft_year)}
				<span class="means">{DRAFT.capSpaceMeans}</span>
			</dt>
			<dd class:loss={team.cap_space < 0}>{money(team.cap_space)}</dd>
		</div>
		{#if team.room_after_resigns !== undefined}
			<div>
				<dt>{DRAFT.roomAfterResigns(session.draft_year)}</dt>
				<dd class:loss={team.room_after_resigns < 0}>{money(team.room_after_resigns)}</dd>
			</div>
		{/if}
		<div>
			<dt>{DRAFT.picks}</dt>
			<dd>
				{#each picks as line (line)}<span class="year">{line}</span>{/each}
			</dd>
		</div>
		{#if needs.length > 0}
			<div>
				<dt>{DRAFT.needs}</dt>
				<dd class="needs">
					{#each needs as need (need.position)}<NeedBadge
							level={need.level}
							text={need.position}
						/>{/each}
				</dd>
			</div>
		{/if}
	</dl>
</Panel>

<style>
	.lines {
		margin: 0;
	}

	.lines div {
		display: flex;
		justify-content: space-between;
		gap: var(--s-3);
		padding: 8px 0;
		border-top: 1px solid var(--line);
		font-size: var(--t-sm);
	}

	dd {
		margin: 0;
		text-align: right;
		font-variant-numeric: tabular-nums;
		color: var(--ink-2);
	}

	.means {
		display: block;
		color: var(--ink-3);
		font-size: var(--t-xs);
	}

	.year {
		display: block;
	}

	.needs {
		display: flex;
		flex-wrap: wrap;
		justify-content: flex-end;
		gap: 4px;
	}

	.loss {
		color: var(--loss-ink);
	}
</style>
