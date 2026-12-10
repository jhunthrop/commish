<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import PosTag from './PosTag.svelte';
	import { pickTag, streamRows, TAG_SPOTS } from './stream.ts';
	import { teamName } from './teams.ts';
	import { DRAFT } from './words.ts';
	import type { DraftSession } from './types.ts';
	import './table.css';

	/** The pick stream (Lane 323): every pick of the session's rounds in order, the picks made so far
	 * with their player, position and a reach or steal tag, the newest flashed once and kept in view.
	 * `shown` is how many picks have played in: on "Instant" they arrive a beat apart. */
	interface Props {
		session: DraftSession;
		shown: number;
		/** Board ranks the room has seen, by prospect id. */
		ranks: ReadonlyMap<string, number>;
	}

	let { session, shown, ranks }: Props = $props();

	const mine = $derived(new Set(session.member_teams));
	const rows = $derived(streamRows(session, shown));
	const made = $derived(Math.min(shown, session.picks.length));
	const newest = $derived(session.picks[made - 1]?.overall ?? null);
	const clockAt = $derived(
		made < session.picks.length ? null : (session.on_clock?.overall ?? null)
	);

	let scroller: HTMLDivElement | undefined = $state();

	// The newest pick stays in view: the list scrolls inside its panel, never the page.
	$effect(() => {
		const at = newest ?? clockAt;
		if (!scroller || at === null) return;
		const row = scroller.querySelector<HTMLElement>(`[data-overall="${String(at)}"]`);
		if (!row) return;
		const box = scroller.getBoundingClientRect();
		const place = row.getBoundingClientRect();
		scroller.scrollTop += place.top - box.top - box.height / 2 + place.height / 2;
	});
</script>

<Panel padding="none" as="section" label={DRAFT.soFar}>
	<div class="head">
		<PanelHead title={DRAFT.soFar} aside={DRAFT.ofPicks(made, rows.length)} />
	</div>
	<div class="scroll" bind:this={scroller}>
		<table class="nd-table stream">
			<thead>
				<tr>
					<th class="n">{DRAFT.pick}</th>
					<th>{DRAFT.player}</th>
					<th>{DRAFT.position}</th>
					<th><span class="sr">{DRAFT.boardRank}</span></th>
				</tr>
			</thead>
			<tbody>
				{#each rows as row (row.overall)}
					{@const tag = row.pick ? pickTag(ranks.get(row.pick.prospect_id), row.overall) : null}
					<tr
						class:mine={mine.has(row.team)}
						class:fresh={row.overall === newest}
						data-overall={row.overall}
					>
						<td class="num">{row.overall}</td>
						<td class="who-cell">
							{#if row.pick}
								<span class="who">{row.pick.name}</span>
							{:else}
								<span class="dim">{row.overall === clockAt ? DRAFT.onClock : ''}</span>
							{/if}
							<span class="club"
								>{teamName(row.team)}{#if row.from}, {DRAFT.from.toLowerCase()}
									{teamName(row.from)}{/if}</span
							>
						</td>
						<td
							>{#if row.pick}<PosTag position={row.pick.position} />{/if}</td
						>
						<td class="tag">
							{#if tag}<span class={tag.kind}
									>{tag.kind === 'reach' ? DRAFT.reach(tag.spots) : DRAFT.steal(tag.spots)}</span
								>{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
	<p class="basis">{DRAFT.streamBasis(TAG_SPOTS)}</p>
</Panel>

<style>
	.head {
		padding: var(--s-3) var(--s-4) 0;
	}

	.scroll {
		max-height: 460px;
		overflow-y: auto;
	}

	.stream td {
		white-space: normal;
		height: 48px;
	}

	.who-cell {
		width: 100%;
	}

	.who,
	.club {
		display: block;
		line-height: 1.2;
	}

	.club {
		color: var(--ink-3);
		font-size: var(--t-sm);
	}

	.tag {
		white-space: nowrap;
		font-size: var(--t-xs);
		font-weight: 700;
		letter-spacing: var(--track-label);
		text-transform: uppercase;
	}

	.reach {
		color: var(--loss-ink);
	}

	.steal {
		color: var(--gain-ink);
	}

	.basis {
		margin: 0;
		padding: var(--s-2) var(--s-4) var(--s-3);
		border-top: 1px solid var(--line);
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
	}

	@keyframes flash {
		from {
			background: var(--accent-wash);
		}
		to {
			background: transparent;
		}
	}

	@media (prefers-reduced-motion: no-preference) {
		.fresh td {
			animation: flash 900ms ease-out 1;
		}
	}

	@media (max-width: 760px) {
		.scroll {
			max-height: 70vh;
		}
	}
</style>
