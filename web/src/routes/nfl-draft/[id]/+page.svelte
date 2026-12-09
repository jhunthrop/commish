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
	import { type KnownProspect, readKnown, remember } from '#lib/nfldraft/names.ts';
	import OfferCard from '#lib/nfldraft/OfferCard.svelte';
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
	import { teamName } from '#lib/nfldraft/teams.ts';
	import TradeSheet from '#lib/nfldraft/TradeSheet.svelte';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftOrder, DraftSession } from '#lib/nfldraft/types.ts';

	const id = $derived(page.params.id ?? '');
	const pace = $derived(paceOf(page.url.searchParams.get(PACE_PARAM)));

	let session = $state<DraftSession | null>(null);
	let order = $state<DraftOrder | null>(null);
	let known = $state<Readonly<Record<string, KnownProspect>>>({});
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
	const next = $derived(session && order ? memberNext(session, order) : null);
	const shown = $derived(session ? filterBoard(session.board, actingRow, filter) : []);
	const secondsLeft = $derived(clockLeft(clockStart, now, PICK_SECONDS));

	const playerName = (playerId: string): string =>
		known[playerId.replace(/^prospect:/, '')]?.name ?? playerId;

	function apply(next: DraftSession): void {
		const wasMember = session?.on_clock?.is_member === true;
		const overall = session?.on_clock?.overall;
		session = next;
		known = remember(localStorage, id, next.board);
		if (next.on_clock?.is_member && (!wasMember || next.on_clock.overall !== overall)) {
			clockStart = Date.now();
			now = clockStart;
		}
	}

	async function finish(): Promise<void> {
		await goto(resolve('/nfl-draft/[id]/results', { id }));
	}

	/** The computer picks until the member is on the clock or the draft is done: all at once, or one
	 * at a time with a pause between. */
	async function drive(): Promise<void> {
		while (session && !session.done && session.on_clock?.is_member !== true) {
			const step = await nflDraft.advance(id, pace === 'paced' ? 'next' : 'member');
			apply(step.session);
			if (pace === 'paced') await new Promise((done) => setTimeout(done, PACE_MS));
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
		const name = known[prospectId]?.name ?? DRAFT.unnamed;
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
		known = readKnown(localStorage, id);
		void act(async () => {
			const [read, readOrder] = await Promise.all([nflDraft.session(id), nflDraft.order()]);
			order = readOrder;
			apply(read);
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
		{#if session && order && onClock}
			<ClockBug
				overall={onClock.overall}
				team={onClock.team}
				round={roundOf(onClock.overall, order)}
				yourNext={next?.overall ?? null}
				clock={memberTurn && clockOn ? clockWords(secondsLeft) : null}
			/>
		{/if}
		{#if error}<div class="problem"><ProblemLine>{problemWords(error)}</ProblemLine></div>{/if}

		{#if session && order && acting}
			{#if tradeOpen}
				<TradeSheet
					sessionId={id}
					{session}
					{order}
					from={acting}
					{playerName}
					onsession={traded}
					onclose={() => (tradeOpen = false)}
				/>
			{:else}
				<div class="room">
					<section class="board-side" aria-label={DRAFT.board}>
						{#each session.pending_offers as pending (pending.offer_id)}
							<div class="offer">
								<OfferCard {pending} {order} {playerName} {busy} onanswer={answer} />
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
						{#each order.fallbacks as fallback (fallback.piece)}
							<p class="basis">{fallback.label}</p>
						{/each}
					</section>
					<aside class="side" aria-label={teamName(acting)}>
						{#each session.teams.filter( (t) => session?.member_teams.includes(t.team) ) as team (team.team)}
							<TeamCard {team} {order} />
						{/each}
						<SoFar {session} {order} {known} />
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
