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
	import { type KnownProspect, readKnown } from '#lib/nfldraft/names.ts';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftOrder, Grades } from '#lib/nfldraft/types.ts';

	const id = $derived(page.params.id ?? '');
	let grades = $state<Grades | null>(null);
	let order = $state<DraftOrder | null>(null);
	let known = $state<Readonly<Record<string, KnownProspect>>>({});
	let error = $state<unknown>(null);
	let copied = $state(false);

	async function copy(): Promise<void> {
		await navigator.clipboard.writeText(page.url.href);
		copied = true;
	}

	onMount(async () => {
		known = readKnown(localStorage, id);
		try {
			[grades, order] = await Promise.all([nflDraft.grades(id), nflDraft.order()]);
		} catch (e) {
			error = e;
		}
	});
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
		{#if grades && order}
			{#each grades.teams as grade (grade.team)}
				<GradePanel {grade} {order} {known} />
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
