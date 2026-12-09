<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import { upcoming } from './model.ts';
	import { teamName } from './teams.ts';
	import { DRAFT } from './words.ts';
	import type { DraftSession } from './types.ts';
	import './table.css';

	interface Props {
		session: DraftSession;
	}

	let { session }: Props = $props();

	const mine = $derived(new Set(session.member_teams));
	const next = $derived(upcoming(session));
	const total = $derived(session.picks.length + next.length);
	const clockAt = $derived(session.on_clock?.overall ?? null);
</script>

<Panel padding="none" as="section" label={DRAFT.soFar}>
	<div class="head">
		<PanelHead title={DRAFT.soFar} aside={DRAFT.ofPicks(session.picks.length, total)} />
	</div>
	<div class="scroll">
		<table class="nd-table">
			<thead>
				<tr><th class="n">{DRAFT.pick}</th><th>{DRAFT.team}</th><th>{DRAFT.prospect}</th></tr>
			</thead>
			<tbody>
				{#each session.picks as pick (pick.overall)}
					<tr class:mine={mine.has(pick.team)}>
						<td class="num">{pick.overall}</td>
						<td>{teamName(pick.team)}</td>
						<td>
							<span class="who">{pick.name}</span>
							<span class="meta">{pick.position}</span>
						</td>
					</tr>
				{/each}
				{#each next as pick (pick.overall)}
					<tr class:mine={mine.has(pick.team)}>
						<td class="num">{pick.overall}</td>
						<td>
							{teamName(pick.team)}
							{#if pick.from}<span class="meta"
									>{DRAFT.from.toLowerCase()} {teamName(pick.from)}</span
								>{/if}
						</td>
						<td class="dim">{pick.overall === clockAt ? DRAFT.onClock : ''}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
</Panel>

<style>
	.head {
		padding: var(--s-3) var(--s-4) 0;
	}

	.scroll {
		max-height: 460px;
		overflow-y: auto;
	}
</style>
