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
	import Shell from '#lib/ui/Shell.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import { PACE_PARAM } from '#lib/nfldraft/room.ts';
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

	function toggleAll(): void {
		pickedTeams = everyTeam ? [] : teams.map(({ team }) => team);
	}

	async function start(): Promise<void> {
		if (busy || picked.size === 0) return;
		busy = true;
		error = null;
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
			rounds = orderRounds(order);
		} catch (e) {
			error = e;
		}
	});
</script>

<svelte:head>
	<title>{DRAFT.section} · Commish</title>
</svelte:head>

<Shell title={DRAFT.section} active="mock">
	{#snippet tail()}
		<Quiet href={resolve('/nfl-draft/order')}>{DRAFT.orderLink}</Quiet>
	{/snippet}
	<div class="page">
		<div class="head">
			<DisplayTitle size="page">{DRAFT.setupTitle}</DisplayTitle>
			{#if order}
				<FactStrip
					label={DRAFT.orderTitle}
					cells={[...orderFacts(order), { label: DRAFT.teamsCount, value: String(picked.size) }]}
				/>
			{/if}
		</div>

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
							<tr class:mine={picked.has(team)}>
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

			<div class="choices">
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
				<div class="choice">
					<span class="k">{DRAFT.teamsCount}</span>
					<ChipGroup label={DRAFT.teamsCount} variant="loose">
						<Chip pressed={everyTeam} onclick={toggleAll}>{DRAFT.allTeams(teams.length)}</Chip>
					</ChipGroup>
				</div>
				<span class="go">
					<Verb disabled={busy || picked.size === 0} onclick={start}
						>{busy ? DRAFT.starting : DRAFT.start}</Verb
					>
				</span>
			</div>
			{#if picked.size === 0}<p class="basis">{DRAFT.pickNone}</p>{/if}
			<p class="basis">{DRAFT.setupBasis}</p>
		{/if}
		{#if error}<ProblemLine>{problemWords(error)}</ProblemLine>{/if}
	</div>
</Shell>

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
		margin-bottom: var(--s-4);
	}

	.tick {
		width: 28px;
	}

	.tick input {
		accent-color: var(--accent);
		width: 16px;
		height: 16px;
	}

	.choices {
		display: flex;
		flex-wrap: wrap;
		gap: var(--s-5);
		align-items: flex-end;
		margin-top: var(--s-5);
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
	}

	.basis {
		color: var(--ink-2);
		font-size: var(--t-sm);
		margin: var(--s-2) 0 0;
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
	}
</style>
