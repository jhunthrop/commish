<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import Shell from '#lib/ui/Shell.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import { type BoardFilter, filterBoard } from '#lib/nfldraft/board.ts';
	import ClockBug from '#lib/nfldraft/ClockBug.svelte';
	import DraftBoard from '#lib/nfldraft/DraftBoard.svelte';
	import { actingTeam, clockLeft, clockWords, memberNext, roundOf } from '#lib/nfldraft/model.ts';
	import OfferCard from '#lib/nfldraft/OfferCard.svelte';
	import { namer, playerNames, teamsNamingPlayers } from '#lib/nfldraft/players.ts';
	import {
		isDraftKey,
		PACE_MS,
		PACE_PARAM,
		paceOf,
		PICK_SECONDS,
		TICK_MS
	} from '#lib/nfldraft/room.ts';
	import SoFar from '#lib/nfldraft/SoFar.svelte';
	import TeamCard from '#lib/nfldraft/TeamCard.svelte';
	import TeamContracts from '#lib/nfldraft/TeamContracts.svelte';
	import { teamName } from '#lib/nfldraft/teams.ts';
	import TradeSheet from '#lib/nfldraft/TradeSheet.svelte';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftSession, TeamSheet } from '#lib/nfldraft/types.ts';

	const id = $derived(page.params.id ?? '');
	const pace = $derived(paceOf(page.url.searchParams.get(PACE_PARAM)));

	let session = $state<DraftSession | null>(null);
	/** The sheets of the clubs whose open offers name players, read for the players' names. */
	let offerSheets = $state<readonly TeamSheet[]>([]);
	let error = $state<unknown>(null);
	let busy = $state(false);
	let filter = $state<BoardFilter>('all');
	let tradeOpen = $state(false);
	let clockOn = $state(true);
	let clockStart = $state(0);
	let now = $state(0);
	let said = $state('');

	const onClock = $derived(session?.on_clock ?? null);
	const memberTurn = $derived(onClock?.is_member === true);
	const acting = $derived(session ? actingTeam(session) : null);
	const actingRow = $derived(session?.teams.find((team) => team.team === acting));
	const next = $derived(session ? memberNext(session) : null);
	const shown = $derived(session ? filterBoard(session.board, actingRow, filter) : []);
	const secondsLeft = $derived(clockLeft(clockStart, now, PICK_SECONDS));

	const playerName = $derived(namer(playerNames(session?.picks ?? [], offerSheets)));

	/** The acting club's sheet for its contracts panel, read again when its picks or roster move. */
	let actingSheet = $state<TeamSheet | null>(null);
	let actingSheetError = $state<string | null>(null);
	const sheetKey = $derived(
		session && acting
			? `${acting}|${String(session.picks.length)}|${JSON.stringify(actingRow?.picks ?? [])}`
			: ''
	);
	$effect(() => {
		const key = sheetKey;
		const team = acting;
		if (key === '' || team === null) return;
		let live = true;
		nflDraft.teamSheet(id, team).then(
			(sheet) => {
				if (!live) return;
				actingSheet = sheet;
				actingSheetError = null;
			},
			() => {
				if (live) actingSheetError = DRAFT.contractsFailed(team);
			}
		);
		return () => {
			live = false;
		};
	});

	/** Reads the sheets an open offer's players need; a sheet that fails leaves the plain words. */
	async function readOfferSheets(next: DraftSession): Promise<void> {
		const have = new Set(offerSheets.map((sheet) => sheet.team));
		const teams = teamsNamingPlayers(next.pending_offers.map((pending) => pending.offer));
		const missing = teams.filter((team) => !have.has(team));
		if (missing.length === 0) return;
		const read = await Promise.allSettled(missing.map((team) => nflDraft.teamSheet(id, team)));
		const sheets = read.flatMap((result) => (result.status === 'fulfilled' ? [result.value] : []));
		offerSheets = [...offerSheets, ...sheets];
	}

	function apply(next: DraftSession): void {
		const wasMember = session?.on_clock?.is_member === true;
		const overall = session?.on_clock?.overall;
		session = next;
		void readOfferSheets(next);
		if (next.on_clock?.is_member && (!wasMember || next.on_clock.overall !== overall)) {
			clockStart = Date.now();
			now = clockStart;
		}
	}

	async function finish(): Promise<void> {
		await goto(resolve('/nfl-draft/[id]/results', { id }));
	}

	/** The computer picks until the member is on the clock or the draft is done: all at once, or one
	 * at a time with a pause between, never a pause once the member is up. */
	async function drive(): Promise<void> {
		const computerUp = (): boolean =>
			session !== null && !session.done && session.on_clock?.is_member !== true;
		while (computerUp()) {
			const step = await nflDraft.advance(id, pace === 'paced' ? 'next' : 'member');
			apply(step.session);
			if (pace === 'paced' && computerUp()) {
				await new Promise((done) => setTimeout(done, PACE_MS));
			}
		}
		if (session?.done) await finish();
	}

	async function act(run: () => Promise<void>): Promise<void> {
		if (busy) return;
		busy = true;
		error = null;
		try {
			await run();
		} catch (e) {
			error = e;
		} finally {
			busy = false;
		}
	}

	function draft(prospectId: string): void {
		const name =
			session?.board.find((prospect) => prospect.prospect_id === prospectId)?.name ?? DRAFT.unnamed;
		void act(async () => {
			const step = await nflDraft.pick(id, prospectId);
			said = `${name}, ${DRAFT.pick.toLowerCase()} ${String(onClock?.overall ?? '')}`;
			apply(step.session);
			await drive();
		});
	}

	function answer(offerId: string, accept: boolean): void {
		void act(async () => {
			const { session: after } = await nflDraft.answerOffer(id, offerId, accept);
			apply(after);
			await drive();
		});
	}

	function traded(after: DraftSession): void {
		apply(after);
		tradeOpen = false;
		void act(drive);
	}

	function onkeydown(event: KeyboardEvent): void {
		const target = event.target;
		const typing =
			target instanceof HTMLInputElement ||
			target instanceof HTMLTextAreaElement ||
			target instanceof HTMLButtonElement;
		if (!isDraftKey(event, typing) || !memberTurn || busy || tradeOpen) return;
		const top = shown[0];
		if (!top) return;
		event.preventDefault();
		draft(top.prospect_id);
	}

	// The member's clock: at zero the best prospect left on the board is drafted for them.
	$effect(() => {
		if (!memberTurn || !clockOn) return;
		const timer = setInterval(() => (now = Date.now()), TICK_MS);
		return () => clearInterval(timer);
	});
	$effect(() => {
		if (memberTurn && clockOn && !busy && !tradeOpen && now > 0 && secondsLeft === 0) {
			const top = session?.board[0];
			if (top) draft(top.prospect_id);
		}
	});

	onMount(() => {
		void act(async () => {
			apply(await nflDraft.session(id));
			await drive();
		});
	});
</script>

<svelte:window {onkeydown} />

<svelte:head>
	<title>{DRAFT.section} · Commish</title>
</svelte:head>

<Shell title={DRAFT.section} active="mock">
	{#snippet tail()}
		{#if session && !session.done}
			{#if !tradeOpen}<Quiet onclick={() => (tradeOpen = true)}>{DRAFT.trade}</Quiet>{/if}
			<Quiet onclick={() => (clockOn = !clockOn)}>{clockOn ? DRAFT.clockOff : DRAFT.clockOn}</Quiet>
		{/if}
	{/snippet}
	<LiveRegion words={said} />
	<div class="page">
		{#if session && onClock}
			<ClockBug
				overall={onClock.overall}
				team={onClock.team}
				round={roundOf(onClock.overall, session)}
				yourNext={next?.overall ?? null}
				clock={memberTurn && clockOn ? clockWords(secondsLeft) : null}
			/>
		{/if}
		{#if error}<div class="problem"><ProblemLine>{problemWords(error)}</ProblemLine></div>{/if}

		{#if session && acting}
			{#if tradeOpen}
				<TradeSheet
					{session}
					from={acting}
					onsession={traded}
					onclose={() => (tradeOpen = false)}
				/>
			{:else}
				<div class="room">
					<section class="board-side" aria-label={DRAFT.board}>
						{#each session.pending_offers as pending (pending.offer_id)}
							<div class="offer">
								<OfferCard {pending} {session} {playerName} {busy} onanswer={answer} />
							</div>
						{/each}
						{#if !memberTurn && !session.done}<p class="wait">{DRAFT.theirTurn}</p>{/if}
						<DraftBoard
							board={session.board}
							team={actingRow}
							canDraft={memberTurn}
							{busy}
							{filter}
							onfilter={(f: BoardFilter) => (filter = f)}
							ondraft={draft}
						/>
						<p class="basis">{DRAFT.boardBasis(acting)}</p>
					</section>
					<aside class="side" aria-label={teamName(acting)}>
						{#each session.teams.filter( (t) => session?.member_teams.includes(t.team) ) as team (team.team)}
							<TeamCard {team} {session} />
						{/each}
						<TeamContracts
							sheet={actingSheet?.team === acting ? actingSheet : null}
							sheetError={actingSheetError}
							team={acting}
						/>
						<SoFar {session} />
					</aside>
				</div>
			{/if}
		{:else if !error}
			<p class="wait">{DRAFT.loading}</p>
		{/if}
	</div>
</Shell>

<style>
	.page {
		padding: var(--s-5);
	}

	.room {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 340px;
		gap: var(--s-5);
	}

	.side {
		display: flex;
		flex-direction: column;
		gap: var(--s-4);
	}

	.offer {
		margin-bottom: var(--s-4);
	}

	.wait {
		color: var(--ink-3);
		margin: 0 0 var(--s-3);
	}

	.problem {
		margin-bottom: var(--s-3);
	}

	.basis {
		color: var(--ink-2);
		font-size: var(--t-sm);
		margin: var(--s-2) 0 0;
		max-width: 90ch;
	}

	@media (max-width: 760px) {
		.page {
			padding: var(--s-3);
		}

		.room {
			grid-template-columns: 1fr;
		}
	}
</style>
