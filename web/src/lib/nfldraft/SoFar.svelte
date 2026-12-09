<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import type { KnownProspect } from './names.ts';
	import { upcoming } from './model.ts';
	import { teamName } from './teams.ts';
	import { DRAFT } from './words.ts';
	import type { DraftOrder, DraftSession } from './types.ts';
	import './table.css';

	interface Props {
		session: DraftSession;
		order: DraftOrder;
		known: Readonly<Record<string, KnownProspect>>;
	}

	let { session, order, known }: Props = $props();

	const mine = $derived(new Set(session.member_teams));
	const next = $derived(upcoming(session, order));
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
					{@const who = known[pick.prospect_id]}
					<tr class:mine={mine.has(pick.team)}>
						<td class="num">{pick.overall}</td>
						<td>{teamName(pick.team)}</td>
						<td>
							<span class="who">{who?.name ?? DRAFT.unnamed}</span>
							{#if who}<span class="meta">{who.position}</span>{/if}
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
