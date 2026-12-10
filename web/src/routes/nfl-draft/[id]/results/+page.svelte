<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import DraftShell from '#lib/nfldraft/DraftShell.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import AllPicks from '#lib/nfldraft/AllPicks.svelte';
	import GradePanel from '#lib/nfldraft/GradePanel.svelte';
	import { ranksKey, readRanks } from '#lib/nfldraft/stream.ts';
	import { namer, playerNames, teamsNamingPlayers } from '#lib/nfldraft/players.ts';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftSession, Grades, PickGrade, TeamSheet } from '#lib/nfldraft/types.ts';

	const id = $derived(page.params.id ?? '');
	let grades = $state<Grades | null>(null);
	let session = $state<DraftSession | null>(null);
	/** The sheets of the clubs in trades naming players, read for the players' names. */
	let sheets = $state<readonly TeamSheet[]>([]);
	let error = $state<unknown>(null);
	let copied = $state(false);
	/** The board ranks the room kept for this draft, with each grade's own where it carries one. */
	let seen = $state<ReadonlyMap<string, number>>(new Map());
	const ranks = $derived(
		new Map([
			...seen,
			...(grades?.teams ?? []).flatMap((grade) =>
				grade.picks.flatMap((pick: PickGrade) =>
					typeof pick.board_rank === 'number' ? [[pick.prospect_id, pick.board_rank] as const] : []
				)
			)
		])
	);

	async function copy(): Promise<void> {
		await navigator.clipboard.writeText(page.url.href);
		copied = true;
	}

	onMount(async () => {
		seen = readRanks(localStorage.getItem(ranksKey(id)));
		try {
			[grades, session] = await Promise.all([nflDraft.grades(id), nflDraft.session(id)]);
		} catch (e) {
			error = e;
			return;
		}
		const offers = grades.teams.flatMap((grade) => grade.trades.map((trade) => trade.offer));
		const read = await Promise.allSettled(
			teamsNamingPlayers(offers).map((team) => nflDraft.teamSheet(id, team))
		);
		sheets = read.flatMap((result) => (result.status === 'fulfilled' ? [result.value] : []));
	});

	const playerName = $derived(namer(playerNames(session?.picks ?? [], sheets)));
</script>

<svelte:head>
	<title>{DRAFT.results} · {DRAFT.section} · Commish</title>
</svelte:head>

<DraftShell>
	{#snippet tail()}
		<Quiet href={resolve('/nfl-draft')}>{DRAFT.startOne}</Quiet>
		<Verb onclick={copy}>{copied ? DRAFT.copied : DRAFT.copyLink}</Verb>
	{/snippet}
	<LiveRegion words={copied ? DRAFT.copied : ''} />
	<div class="page">
		{#if grades && session}
			{#each grades.teams as grade (grade.team)}
				<GradePanel {grade} {session} {playerName} {ranks} />
			{/each}
			<AllPicks {session} {ranks} />
		{:else if error}
			<ProblemLine>{problemWords(error)}</ProblemLine>
		{:else}
			<p class="wait">{DRAFT.gradesWaiting}</p>
		{/if}
	</div>
</DraftShell>

<style>
	.page {
		padding: var(--s-5);
		max-width: 1100px;
	}

	.wait {
		color: var(--ink-3);
	}

	@media (max-width: 760px) {
		.page {
			padding: var(--s-3);
		}
	}
</style>
