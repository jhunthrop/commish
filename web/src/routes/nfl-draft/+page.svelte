<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { onMount } from 'svelte';
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import FactStrip from '#lib/ui/FactStrip.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import DraftShell from '#lib/nfldraft/DraftShell.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import { PACE_PARAM, readSetup, SETUP_KEY } from '#lib/nfldraft/room.ts';
	import { orderFacts } from '#lib/nfldraft/order-facts.ts';
	import { MIN_ROUNDS, orderRounds, orderTeams, SPEEDS } from '#lib/nfldraft/model.ts';
	import { teamName } from '#lib/nfldraft/teams.ts';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftOrder, Speed } from '#lib/nfldraft/types.ts';
	import '#lib/nfldraft/table.css';

	const SPEED_WORDS: Readonly<Record<Speed, string>> = {
		instant: DRAFT.speedInstant,
		paced: DRAFT.speedPaced
	};

	let order = $state<DraftOrder | null>(null);
	let error = $state<unknown>(null);
	let pickedTeams = $state<readonly string[]>([]);
	const picked = $derived(new Set(pickedTeams));
	let rounds = $state(MIN_ROUNDS);
	let speed = $state<Speed>('instant');
	let busy = $state(false);

	const maxRounds = $derived(order ? orderRounds(order) : MIN_ROUNDS);
	const teams = $derived(order ? orderTeams(order, rounds) : []);
	const everyTeam = $derived(teams.length > 0 && teams.every(({ team }) => picked.has(team)));
	const roundChoices = $derived(Array.from({ length: maxRounds }, (_, i) => i + MIN_ROUNDS));

	function toggle(team: string): void {
		pickedTeams = picked.has(team)
			? pickedTeams.filter((held) => held !== team)
			: [...pickedTeams, team];
	}

	/** A tap anywhere on a team's row picks it; a tap on the box itself is the box's own. */
	function rowTap(event: MouseEvent, team: string): void {
		if (event.target instanceof HTMLInputElement) return;
		toggle(team);
	}

	function toggleAll(): void {
		pickedTeams = everyTeam ? [] : teams.map(({ team }) => team);
	}

	/** The member's last rounds and speed, kept for the next draft. */
	function remember(): void {
		try {
			localStorage.setItem(SETUP_KEY, JSON.stringify({ rounds, speed }));
		} catch {
			// Storage full or off: the next setup opens on the defaults.
		}
	}

	async function start(): Promise<void> {
		if (busy || picked.size === 0) return;
		busy = true;
		error = null;
		remember();
		try {
			const session = await nflDraft.create({
				teams: everyTeam ? 'all' : [...pickedTeams],
				rounds,
				speed
			});
			// eslint-disable-next-line svelte/no-navigation-without-resolve -- the room's address from resolve(), with its pace.
			await goto(`${resolve('/nfl-draft/[id]', { id: session.id })}?${PACE_PARAM}=${speed}`);
		} catch (e) {
			error = e;
			busy = false;
		}
	}

	onMount(async () => {
		try {
			order = await nflDraft.order();
			const last = readSetup(localStorage.getItem(SETUP_KEY), orderRounds(order));
			rounds = last.rounds;
			speed = last.speed;
		} catch (e) {
			error = e;
		}
	});
</script>

<svelte:head>
	<title>{DRAFT.section} · Commish</title>
</svelte:head>

<DraftShell>
	{#snippet tail()}
		<Quiet href={resolve('/nfl-draft/order')}>{DRAFT.orderLink}</Quiet>
	{/snippet}
	<div class="page">
		<div class="head">
			<DisplayTitle size="page">{DRAFT.setupTitle}</DisplayTitle>
			{#if order}
				<FactStrip label={DRAFT.orderTitle} cells={orderFacts(order)} />
			{/if}
		</div>
		<p class="lead">{DRAFT.setupLead}</p>
		{#if order && !order.final}<p class="basis">{DRAFT.notFinalWhy}</p>{/if}

		{#if order}
			<Panel padding="none">
				<table class="nd-table">
					<thead>
						<tr>
							<th><span class="sr">{DRAFT.team}</span></th>
							<th>{DRAFT.team}</th>
							<th class="n">{DRAFT.firstPick}</th>
							<th class="wide">{DRAFT.picks}</th>
						</tr>
					</thead>
					<tbody>
						{#each teams as { team, picks } (team)}
							<!-- The box is the keyboard's way in; the row widens the pointer's target (Lane 323). -->
							<tr
								class="hit"
								class:mine={picked.has(team)}
								onclick={(event) => rowTap(event, team)}
							>
								<td class="tick">
									<input
										type="checkbox"
										checked={picked.has(team)}
										aria-label={teamName(team)}
										onchange={() => toggle(team)}
									/>
								</td>
								<td><span class="who">{teamName(team)}</span></td>
								<td class="num">{picks[0]}</td>
								<td class="wide">{picks.join(', ')}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</Panel>
			<p class="basis">{DRAFT.setupBasis}</p>

			<div class="dock">
				<div class="choice">
					<span class="k">{DRAFT.rounds}</span>
					<ChipGroup label={DRAFT.rounds} variant="loose">
						{#each roundChoices as n (n)}
							<Chip pressed={rounds === n} onclick={() => (rounds = n)}>{n}</Chip>
						{/each}
					</ChipGroup>
				</div>
				<div class="choice">
					<span class="k">{DRAFT.speed}</span>
					<ChipGroup label={DRAFT.speed} variant="loose">
						{#each SPEEDS as s (s)}
							<Chip pressed={speed === s} onclick={() => (speed = s)}>{SPEED_WORDS[s]}</Chip>
						{/each}
					</ChipGroup>
				</div>
				<Quiet size="sm" onclick={toggleAll}>{everyTeam ? DRAFT.clearAll : DRAFT.selectAll}</Quiet>
				<span class="go">
					<span class="count">{DRAFT.teamsPicked(picked.size)}</span>
					<Verb disabled={busy || picked.size === 0} onclick={start}
						>{busy ? DRAFT.starting : DRAFT.start}</Verb
					>
				</span>
				{#if picked.size === 0}<p class="none">{DRAFT.pickNone}</p>{/if}
				{#if error}<div class="none"><ProblemLine>{problemWords(error)}</ProblemLine></div>{/if}
			</div>
		{:else if error}
			<ProblemLine>{problemWords(error)}</ProblemLine>
		{/if}
	</div>
</DraftShell>

<style>
	.page {
		padding: var(--s-5);
		max-width: 1100px;
	}

	.head {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-5);
		align-items: flex-end;
		margin-bottom: var(--s-3);
	}

	.lead {
		margin: 0 0 var(--s-2);
		font-size: var(--t-lg);
		font-weight: 600;
		max-width: 70ch;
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

	/* The choices and the start stay in view over the 32 rows (Lane 323). */
	.dock {
		position: sticky;
		bottom: 0;
		z-index: 2;
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-3) var(--s-5);
		align-items: flex-end;
		margin-top: var(--s-4);
		padding: var(--s-3) var(--s-4);
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		box-shadow: 0 -6px 18px rgb(0 0 0 / 0.08);
	}

	.choice {
		display: flex;
		flex-direction: column;
		gap: var(--s-1);
	}

	.k {
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--ink-3);
	}

	.go {
		margin-left: auto;
		display: flex;
		align-items: center;
		gap: var(--s-3);
	}

	.count {
		font-weight: 600;
		white-space: nowrap;
	}

	.none {
		flex-basis: 100%;
		margin: 0;
		color: var(--ink-2);
		font-size: var(--t-sm);
	}

	.basis {
		color: var(--ink-2);
		font-size: var(--t-sm);
		margin: var(--s-2) 0 var(--s-3);
		max-width: 90ch;
	}

	.sr {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
	}

	@media (max-width: 760px) {
		.page {
			padding: var(--s-3);
		}

		.lead {
			font-size: var(--t-md);
		}

		.dock {
			bottom: calc(var(--tab-bar-h) + env(safe-area-inset-bottom, 0px));
			padding: var(--s-2) var(--s-3);
			gap: var(--s-2) var(--s-4);
		}
	}
</style>
