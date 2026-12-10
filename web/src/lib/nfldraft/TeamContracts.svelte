<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import PosTag from './PosTag.svelte';
	import { capRows, endingContracts, freeAgentsToBe, type ContractRow } from './contracts.ts';
	import { DRAFT, fallbackWords, millions, percent, RESIGN_PIECE } from './words.ts';
	import type { TeamSheet } from './types.ts';
	import './table.css';

	interface Props {
		/** The club's sheet, null while it is read or when the read failed. */
		sheet: TeamSheet | null;
		sheetError: string | null;
		/** The club the panel reads, named in its title. */
		team: string;
	}

	let { sheet, sheetError, team }: Props = $props();

	/** A column head kept whole: its hyphens never break the word across lines. */
	const head = (words: string): string => words.replaceAll('-', '\u2011');

	const caps = $derived(sheet ? capRows(sheet) : []);
	const ending = $derived(sheet ? endingContracts(sheet) : []);
	const pending = $derived(sheet ? freeAgentsToBe(sheet) : []);
	const fallback = $derived(
		sheet?.resign_fallback === undefined
			? null
			: fallbackWords({ piece: RESIGN_PIECE, label: sheet.resign_fallback })
	);
</script>

{#snippet players(title: string, rows: ContractRow[])}
	<table class="nd-table">
		<thead>
			<tr>
				<th>{title}</th>
				<th class="n">{head(DRAFT.chanceToResign)}</th>
				<th class="n">{DRAFT.newSalary}</th>
			</tr>
		</thead>
		<tbody>
			{#each rows as row (row.id)}
				<tr>
					<td class="player">
						<PosTag position={row.position} />
						<span class="who">{row.name}</span>
						<span class="note">{row.note}</span>
					</td>
					<td class="n">{percent(row.chance)}</td>
					<td class="n">{millions(row.apy)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/snippet}

<Panel padding="none" as="section" label={DRAFT.contracts(team)}>
	<div class="pad">
		<PanelHead title={DRAFT.contracts(team)} aside={DRAFT.inMillions} />
	</div>
	{#if sheet}
		{#if caps.length > 0}
			<table class="nd-table">
				<thead>
					<tr>
						<th>{DRAFT.season}</th>
						<th class="n">{DRAFT.space}</th>
						<th class="n">{head(DRAFT.resigns)}</th>
						<th class="n">{head(DRAFT.roomAfter)}</th>
					</tr>
				</thead>
				<tbody>
					{#each caps as cap (cap.season)}
						<tr>
							<td>{cap.season}</td>
							<td class="n" class:loss={cap.space < 0}>{millions(cap.space)}</td>
							<td class="n">{millions(cap.resigns)}</td>
							<td class="n" class:loss={cap.room < 0}>{millions(cap.room)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}
		{#if ending.length > 0}{@render players(DRAFT.contractsEnding, ending)}{/if}
		{#if pending.length > 0}{@render players(DRAFT.freeAgentsToBe, pending)}{/if}
		<p class="basis">
			{DRAFT.contractsBasis}
			{#if fallback}{fallback}{/if}
		</p>
	{:else}
		<p class="basis">{sheetError ?? DRAFT.contractsLoading}</p>
	{/if}
</Panel>

<style>
	.pad {
		padding: var(--s-3) var(--s-4) 0;
	}

	.nd-table + .nd-table {
		border-top: 1px solid var(--line-strong);
	}

	.nd-table th {
		white-space: normal;
		line-height: 1.2;
	}

	.player {
		white-space: normal;
		line-height: 1.2;
		padding-top: 6px;
		padding-bottom: 6px;
	}

	.note {
		display: block;
		color: var(--ink-3);
		font-size: var(--t-sm);
	}

	.basis {
		margin: 0;
		padding: var(--s-3) var(--s-4);
		border-top: 1px solid var(--line);
		color: var(--ink-2);
		font-size: var(--t-sm);
	}
</style>
