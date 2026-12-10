<script lang="ts">
	import Field from '#lib/ui/Field.svelte';
	import { findPartners, type LeadClub, type Partner } from './trade.ts';
	import { DRAFT } from './words.ts';

	interface Props {
		/** The clubs worth a call first, each with the line that says why. */
		lead: readonly LeadClub[];
		/** Their heading: the clubs that want the pick, or the clubs picking next. */
		title: string;
		/** Every other club, for the search. */
		all: readonly Partner[];
		chosen: string;
		onchoose: (team: string) => void;
	}

	let { lead, title, all, chosen, onchoose }: Props = $props();

	let query = $state('');
	const found = $derived(query.trim() === '' ? [] : findPartners(all, query));
	/** A club picked from the search that is not among the lead shows as the lead's last card. */
	const extra = $derived(
		lead.some((club) => club.team === chosen)
			? null
			: (all.find((club) => club.team.team === chosen) ?? null)
	);

	function choose(team: string): void {
		query = '';
		onchoose(team);
	}
</script>

<section class="partner" aria-label={title}>
	<div class="top">
		<p class="k">{title}</p>
		<div class="find">
			<Field label={DRAFT.findTeam} hideLabel placeholder={DRAFT.anotherTeam} bind:value={query} />
			{#if query.trim() !== ''}
				<ul class="hits">
					{#each found as club (club.team.team)}
						<li>
							<button type="button" onclick={() => choose(club.team.team)}
								>{DRAFT.partnerPick(club.team.team, club.next)}</button
							>
						</li>
					{:else}
						<li class="none">{DRAFT.noTeamFound}</li>
					{/each}
				</ul>
			{/if}
		</div>
	</div>
	<div class="lead">
		{#each lead as club (club.team)}
			<button
				type="button"
				class="club"
				class:on={club.team === chosen}
				aria-pressed={club.team === chosen}
				onclick={() => choose(club.team)}
			>
				<b>{DRAFT.partnerPick(club.team, club.pick)}</b>
				<small>{club.why}</small>
			</button>
		{/each}
		{#if extra}
			<button type="button" class="club on" aria-pressed="true">
				<b>{DRAFT.partnerPick(extra.team.team, extra.next)}</b>
				<small>{DRAFT.anotherTeam}</small>
			</button>
		{/if}
	</div>
</section>

<style>
	.partner {
		margin-bottom: var(--s-3);
	}

	.top {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--s-3);
		margin-bottom: 6px;
	}

	.k {
		margin: 0;
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--ink-3);
	}

	.lead {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
		gap: 6px;
	}

	.club {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 2px;
		min-height: 44px;
		padding: 6px 10px;
		text-align: left;
		font: inherit;
		color: var(--ink);
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		cursor: pointer;
	}

	.club.on {
		border-color: var(--accent);
		background: var(--accent-wash);
	}

	.club b {
		font-weight: 600;
	}

	.club small {
		color: var(--ink-2);
		font-size: var(--t-xs);
		line-height: 1.3;
	}

	.find {
		position: relative;
		width: 260px;
	}

	.hits {
		position: absolute;
		z-index: 3;
		left: 0;
		right: 0;
		margin: 4px 0 0;
		padding: 4px 0;
		list-style: none;
		max-height: 280px;
		overflow-y: auto;
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		box-shadow: 0 8px 24px rgb(0 0 0 / 0.18);
	}

	.hits button {
		display: block;
		width: 100%;
		min-height: 40px;
		padding: 0 12px;
		text-align: left;
		font: inherit;
		color: var(--ink);
		background: none;
		border: 0;
		cursor: pointer;
	}

	.hits button:hover,
	.hits button:focus-visible {
		background: var(--accent-wash);
	}

	.none {
		padding: 8px 12px;
		color: var(--ink-3);
	}

	/* On a phone the clubs run in one strip across, so the sides stay near the top. */
	@media (max-width: 760px) {
		.top {
			flex-wrap: wrap;
		}

		.find {
			width: 100%;
		}

		.lead {
			grid-auto-flow: column;
			grid-template-columns: none;
			grid-auto-columns: 78%;
			overflow-x: auto;
			scroll-snap-type: x mandatory;
		}

		.club {
			scroll-snap-align: start;
		}
	}
</style>
