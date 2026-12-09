<script lang="ts">
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import NeedBadge from './NeedBadge.svelte';
	import PosTag from './PosTag.svelte';
	import type { KnownProspect } from './names.ts';
	import { teamName } from './teams.ts';
	import { DRAFT, assetList, assetWords, money, points, tone } from './words.ts';
	import type { DraftOrder, TeamGrade } from './types.ts';
	import './table.css';

	interface Props {
		grade: TeamGrade;
		order: DraftOrder;
		known: Readonly<Record<string, KnownProspect>>;
	}

	let { grade, order, known }: Props = $props();

	const facts = $derived([
		{ label: DRAFT.betterThan, value: `${String(Math.round(grade.percentile))}%`, tone: null },
		{
			label: DRAFT.rosterValue,
			value: points(grade.roster_value_change),
			tone: tone(grade.roster_value_change)
		},
		{ label: DRAFT.partPicks, value: points(grade.parts.picks), tone: tone(grade.parts.picks) },
		{ label: DRAFT.partTrades, value: points(grade.parts.trades), tone: tone(grade.parts.trades) },
		{ label: DRAFT.partCap, value: points(grade.parts.cap), tone: tone(grade.parts.cap) },
		{ label: DRAFT.capSpaceChange, value: money(grade.cap_change), tone: tone(grade.cap_change) }
	]);
	const name = (id: string): string => known[id.replace(/^prospect:/, '')]?.name ?? DRAFT.unnamed;
</script>

<section class="team" aria-label={teamName(grade.team)}>
	<Panel>
		<div class="grade">
			<div class="letter">{grade.letter}</div>
			<div>
				<DisplayTitle size="panel">{teamName(grade.team)}</DisplayTitle>
				<dl class="facts">
					{#each facts as fact (fact.label)}
						<div>
							<dt>{fact.label}</dt>
							<dd class={fact.tone ?? ''}>{fact.value}</dd>
						</div>
					{/each}
				</dl>
			</div>
		</div>
	</Panel>
	<p class="basis">{DRAFT.gradeBasis(grade.team)}</p>

	<DisplayTitle size="section" note={String(grade.picks.length)}>{DRAFT.picks}</DisplayTitle>
	<Panel padding="none">
		<table class="nd-table">
			<thead>
				<tr>
					<th class="n">{DRAFT.pick}</th><th>{DRAFT.prospect}</th><th>{DRAFT.position}</th>
					<th class="n">{DRAFT.vsSlot}</th><th>{DRAFT.need}</th><th class="n">{DRAFT.grade}</th>
				</tr>
			</thead>
			<tbody>
				{#each grade.picks as pick (pick.overall)}
					{@const who = known[pick.prospect_id]}
					<tr>
						<td class="num">{pick.overall}</td>
						<td
							><span class="who">{who?.name ?? DRAFT.unnamed}</span>
							<span class="meta">{who?.school ?? ''}</span></td
						>
						<td
							>{#if who}<PosTag position={who.position} />{/if}</td
						>
						<td class="num {tone(pick.value_vs_slot) ?? ''}">{points(pick.value_vs_slot)}</td>
						<td><NeedBadge level={pick.need_fit} /></td>
						<td class="num">{pick.letter}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</Panel>

	<DisplayTitle size="section" note={String(grade.trades.length)}>{DRAFT.trades}</DisplayTitle>
	{#if grade.trades.length === 0}
		<p class="basis">{DRAFT.noTrades}</p>
	{:else}
		<Panel padding="none">
			<table class="nd-table">
				<thead>
					<tr>
						<th>{DRAFT.with}</th><th>{DRAFT.sent}</th><th>{DRAFT.got}</th>
						<th class="n">{DRAFT.ownRead}</th><th class="n wide">{DRAFT.neutral}</th><th class="n"
							>{DRAFT.grade}</th
						>
					</tr>
				</thead>
				<tbody>
					{#each grade.trades as trade, i (i)}
						{@const other =
							trade.offer.from_team === grade.team ? trade.offer.with_team : trade.offer.from_team}
						{@const sent =
							trade.offer.from_team === grade.team ? trade.offer.give : trade.offer.get}
						{@const got = trade.offer.from_team === grade.team ? trade.offer.get : trade.offer.give}
						<tr>
							<td>{teamName(other)}</td>
							<td>{assetList(sent.map((a) => assetWords(a, order, grade.team, name)))}</td>
							<td>{assetList(got.map((a) => assetWords(a, order, other, name)))}</td>
							<td class="num {tone(trade.frame_gain) ?? ''}">{points(trade.frame_gain)}</td>
							<td class="num wide {tone(trade.neutral_gain) ?? ''}">{points(trade.neutral_gain)}</td
							>
							<td class="num">{trade.letter}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</Panel>
	{/if}
</section>

<style>
	.team + :global(.team) {
		margin-top: var(--s-7);
	}

	.grade {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: var(--s-5);
		align-items: center;
	}

	.letter {
		font-family: var(--font-num);
		font-weight: 800;
		font-size: var(--t-3xl);
		line-height: 0.9;
		color: var(--accent-text);
	}

	.facts {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-3) var(--s-5);
		margin: var(--s-2) 0 0;
	}

	dt {
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--ink-3);
	}

	dd {
		margin: 0;
		font-family: var(--font-num);
		font-weight: 700;
		font-size: var(--t-xl);
		line-height: 1.05;
	}

	.gain {
		color: var(--gain-ink);
	}

	.loss {
		color: var(--loss-ink);
	}

	.basis {
		color: var(--ink-2);
		font-size: var(--t-sm);
		margin: var(--s-2) 0 var(--s-4);
		max-width: 90ch;
	}

	@media (max-width: 760px) {
		.letter {
			font-size: 64px;
		}
	}
</style>
