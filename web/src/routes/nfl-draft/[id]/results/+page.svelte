<script lang="ts">
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import Shell from '#lib/ui/Shell.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import GradePanel from '#lib/nfldraft/GradePanel.svelte';
	import { namer, playerNames, teamsNamingPlayers } from '#lib/nfldraft/players.ts';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftSession, Grades, TeamSheet } from '#lib/nfldraft/types.ts';

	const id = $derived(page.params.id ?? '');
	let grades = $state<Grades | null>(null);
	let session = $state<DraftSession | null>(null);
	/** The sheets of the clubs in trades naming players, read for the players' names. */
	let sheets = $state<readonly TeamSheet[]>([]);
	let error = $state<unknown>(null);
	let copied = $state(false);

	async function copy(): Promise<void> {
		await navigator.clipboard.writeText(page.url.href);
		copied = true;
	}

	onMount(async () => {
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

<Shell title={DRAFT.section} active="mock">
	{#snippet tail()}
		<Quiet href={resolve('/nfl-draft')}>{DRAFT.startOne}</Quiet>
		<Verb onclick={copy}>{copied ? DRAFT.copied : DRAFT.copyLink}</Verb>
	{/snippet}
	<LiveRegion words={copied ? DRAFT.copied : ''} />
	<div class="page">
		{#if grades && session}
			{#each grades.teams as grade (grade.team)}
				<GradePanel {grade} {session} {playerName} />
			{/each}
		{:else if error}
			<ProblemLine>{problemWords(error)}</ProblemLine>
		{:else}
			<p class="wait">{DRAFT.gradesWaiting}</p>
		{/if}
	</div>
</Shell>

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
