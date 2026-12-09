<script lang="ts">
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import PosTag from './PosTag.svelte';
	import { holds, type Side } from './model.ts';
	import { DRAFT, assetNote, assetWords, millions, money } from './words.ts';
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
		playerName: (id: string) => string;
		ontoggle: (side: Side, asset: Asset) => void;
	}

	let { side, team, sheet, sheetError, session, offer, playerName, ontoggle }: Props = $props();

	const playerAsset = (player: RosterPlayer): Asset => ({
		kind: 'player',
		player_id: player.player_id
	});
	const playerMeta = (player: RosterPlayer): string =>
		player.drafted_in_session || player.age === null ? DRAFT.draftedHere : DRAFT.age(player.age);
</script>

<Panel padding="none" as="section" label={DRAFT.sends(team.team)}>
	<div class="pad">
		<PanelHead
			title={DRAFT.sends(team.team)}
			aside={`${DRAFT.capSpace(session.draft_year)} ${money(team.cap_space)}`}
		/>
	</div>
	<table class="nd-table">
		<thead><tr><th></th><th>{DRAFT.picks}</th></tr></thead>
		<tbody>
			{#each team.picks as asset, i (`${side}-pick-${String(i)}`)}
				{@const on = holds(offer, side, asset)}
				{@const words = assetWords(asset, session, team.team, playerName)}
				<tr class:mine={on}>
					<td class="tick">
						<input
							type="checkbox"
							checked={on}
							aria-label={words}
							onchange={() => ontoggle(side, asset)}
						/>
					</td>
					<td>
						<span class="who">{words}</span>
						<span class="meta">{assetNote(asset, session, team.team)}</span>
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
	{#if sheet}
		<div class="across">
			<table class="nd-table">
				<thead>
					<tr>
						<th></th><th>{DRAFT.players}</th>
						{#each session.seasons as season, i (season)}
							<th class="n" class:wide={i >= PHONE_SEASONS}>{season}</th>
						{/each}
						<th class="n dead">{DRAFT.deadIfTraded}</th>
					</tr>
				</thead>
				<tbody>
					{#each sheet.roster as player (player.player_id)}
						{@const asset = playerAsset(player)}
						{@const on = holds(offer, side, asset)}
						<tr class:mine={on}>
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
	{:else}
		<p class="note">{sheetError ?? DRAFT.rosterLoading}</p>
	{/if}
</Panel>

<style>
	.pad {
		padding: var(--s-3) var(--s-4) 0;
	}

	.tick {
		width: 28px;
	}

	.tick input {
		accent-color: var(--accent);
		width: 16px;
		height: 16px;
	}

	.across {
		overflow-x: auto;
		border-top: 1px solid var(--line-strong);
	}

	.player {
		white-space: normal;
		min-width: 140px;
	}

	.dead {
		white-space: normal;
		width: 64px;
		line-height: 1.2;
	}

	.note {
		margin: 0;
		padding: var(--s-3) var(--s-4);
		border-top: 1px solid var(--line);
		color: var(--ink-3);
		font-size: var(--t-sm);
	}
</style>
