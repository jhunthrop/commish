<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PosTag from './PosTag.svelte';
	import { holds, type Side } from './model.ts';
	import { bestValue, pointsFigure, sideTotal, splitPicks, valueOf, type Values } from './trade.ts';
	import { DASH, DRAFT, assetNote, assetWords, millions, money } from './words.ts';
	import type {
		Asset,
		DraftSession,
		Offer,
		RosterPlayer,
		SessionTeam,
		TeamSheet
	} from './types.ts';
	import './table.css';

	/** The seasons drawn on a phone; the rest show from the desk width up. */
	const PHONE_SEASONS = 2;

	interface Props {
		side: Side;
		team: SessionTeam;
		/** The club's sheet, null while it is read or when the read failed. */
		sheet: TeamSheet | null;
		sheetError: string | null;
		session: DraftSession;
		offer: Offer;
		/** Every asset's points, from the preview (Lane 325); empty until it is read. */
		values: Values;
		playerName: (id: string) => string;
		ontoggle: (side: Side, asset: Asset) => void;
	}

	let { side, team, sheet, sheetError, session, offer, values, playerName, ontoggle }: Props =
		$props();

	const figure = (value: number | null): string => (value === null ? DASH : pointsFigure(value));
	const rowPoints = (asset: Asset): string => figure(valueOf(values, team.team, asset));
	const total = $derived(pointsFigure(sideTotal(values, offer, side)));
	/** A collapsed list's count and its best item's points. */
	const bestOf = (assets: readonly Asset[], words: (value: string) => string): string => {
		const best = bestValue(values, team.team, assets);
		return best === null ? '' : words(pointsFigure(best));
	};

	const playerAsset = (player: RosterPlayer): Asset => ({
		kind: 'player',
		player_id: player.player_id
	});
	const playerMeta = (player: RosterPlayer): string =>
		player.drafted_in_session || player.age === null ? DRAFT.draftedHere : DRAFT.age(player.age);
	const picks = $derived(splitPicks(team.picks, session));
	const rosterAssets = $derived((sheet?.roster ?? []).map(playerAsset));
	/** A list holding a ticked asset opens, so a counter that names one shows it. */
	const laterHeld = $derived(picks.later.some((asset) => holds(offer, side, asset)));
	const playerHeld = $derived(offer[side].some((asset) => asset.kind === 'player'));
	let laterOpen = $state(false);
	let playersOpen = $state(false);
	// A held asset opens its list; closing stays the member's own.
	$effect(() => {
		if (laterHeld) laterOpen = true;
	});
	$effect(() => {
		if (playerHeld) playersOpen = true;
	});

	/** A tap anywhere on a row ticks its box; a tap on the box itself is the box's own. */
	function rowTap(event: MouseEvent, asset: Asset): void {
		if (event.target instanceof HTMLInputElement) return;
		ontoggle(side, asset);
	}
</script>

{#snippet pickRows(assets: readonly Asset[], kind: string)}
	<table class="nd-table">
		<tbody>
			{#each assets as asset, i (`${side}-${kind}-${String(i)}`)}
				{@const on = holds(offer, side, asset)}
				{@const words = assetWords(asset, session, team.team, playerName)}
				<!-- The box is the keyboard's way in; the row widens the pointer's target (Lane 323). -->
				<tr class="hit" class:mine={on} onclick={(event) => rowTap(event, asset)}>
					<td class="tick">
						<input
							type="checkbox"
							checked={on}
							aria-label={words}
							onchange={() => ontoggle(side, asset)}
						/>
					</td>
					<td class="what">
						<span class="who">{words}</span>
						<span class="meta">{assetNote(asset, session, team.team)}</span>
					</td>
					<td class="n pts">{rowPoints(asset)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
{/snippet}

<Panel padding="none" as="section" label={DRAFT.sends(team.team)}>
	<h3 class="head">
		<span class="title">{DRAFT.sends(team.team)}</span>
		<span class="cap">{DRAFT.capSpace(session.draft_year)} {money(team.cap_space)}</span>
		<span class="total" class:none={offer[side].length === 0}>{total}</span>
	</h3>
	{@render pickRows(picks.now, 'now')}
	{#if picks.later.length > 0}
		<details bind:open={laterOpen}>
			<summary
				><span>{DRAFT.futurePicks(picks.later.length)}</span><span class="best"
					>{bestOf(picks.later, DRAFT.topPick)}</span
				></summary
			>
			{@render pickRows(picks.later, 'later')}
		</details>
	{/if}
	{#if sheet}
		<details bind:open={playersOpen}>
			<summary
				><span>{DRAFT.playersOf(sheet.roster.length)}</span><span class="best"
					>{bestOf(rosterAssets, DRAFT.topPlayer)}</span
				></summary
			>
			<div class="across">
				<table class="nd-table">
					<thead>
						<tr>
							<th></th><th>{DRAFT.players}</th><th class="n">{DRAFT.pointsHead}</th>
							{#each session.seasons as season, i (season)}
								<th class="n" class:wide={i >= PHONE_SEASONS}>{season}</th>
							{/each}
							<th class="n dead"
								>{DRAFT.deadIfTraded}<span class="means">{DRAFT.deadMeans}</span></th
							>
						</tr>
					</thead>
					<tbody>
						{#each sheet.roster as player (player.player_id)}
							{@const asset = playerAsset(player)}
							{@const on = holds(offer, side, asset)}
							<tr class="hit" class:mine={on} onclick={(event) => rowTap(event, asset)}>
								<td class="tick">
									<input
										type="checkbox"
										checked={on}
										aria-label={player.name}
										onchange={() => ontoggle(side, asset)}
									/>
								</td>
								<td class="player">
									<PosTag position={player.position} />
									<span class="who">{player.name}</span>
									<span class="meta">{playerMeta(player)}</span>
								</td>
								<td class="n pts">{rowPoints(asset)}</td>
								{#each player.cap_by_season as hit, i (i)}
									<td class="n" class:wide={i >= PHONE_SEASONS} class:dim={hit === 0}
										>{millions(hit)}</td
									>
								{/each}
								<td class="n" class:dim={player.prorated_bonus_remaining === 0}
									>{millions(player.prorated_bonus_remaining)}</td
								>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</details>
	{:else}
		<p class="note">{sheetError ?? DRAFT.rosterLoading}</p>
	{/if}
</Panel>

<style>
	.head {
		display: flex;
		align-items: baseline;
		flex-wrap: wrap;
		gap: 4px var(--s-3);
		margin: 0;
		padding: var(--s-3) var(--s-4);
		border-bottom: 1px solid var(--line-strong);
		font-size: var(--t-md);
	}

	.cap {
		color: var(--ink-3);
		font-size: var(--t-xs);
		font-weight: 500;
	}

	.total {
		margin-left: auto;
		font-family: var(--font-num);
		font-size: var(--t-xl);
		font-weight: 700;
		font-variant-numeric: tabular-nums;
		line-height: 1;
	}

	.total.none {
		color: var(--ink-3);
	}

	/* Rows at the room's density: the number and its round on one line, points at the right edge. */
	.nd-table td {
		height: 38px;
	}

	.what .meta {
		margin-left: 6px;
	}

	.pts {
		width: 64px;
		font-weight: 600;
	}

	@media (max-width: 760px) {
		.what .meta {
			display: inline;
		}
	}

	.hit {
		cursor: pointer;
	}

	.tick {
		width: 36px;
	}

	.tick input {
		accent-color: var(--accent);
		width: 20px;
		height: 20px;
	}

	details {
		border-top: 1px solid var(--line-strong);
	}

	summary {
		cursor: pointer;
		padding: 10px var(--s-4);
		font-weight: 600;
	}

	.best {
		float: right;
		color: var(--ink-3);
		font-weight: 500;
		font-variant-numeric: tabular-nums;
	}

	.across {
		overflow-x: auto;
	}

	.player {
		white-space: normal;
		min-width: 140px;
	}

	.dead {
		white-space: normal;
		width: 124px;
		line-height: 1.2;
	}

	.means {
		display: block;
		text-transform: none;
		letter-spacing: 0;
		font-size: 11px;
	}

	.note {
		margin: 0;
		padding: var(--s-3) var(--s-4);
		border-top: 1px solid var(--line);
		color: var(--ink-3);
		font-size: var(--t-sm);
	}
</style>
