<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import ProblemLine from '#lib/ui/ProblemLine.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import DraftShell from '#lib/nfldraft/DraftShell.svelte';
	import { nflDraft } from '#lib/nfldraft/api.ts';
	import { type BoardFilter, filterBoard } from '#lib/nfldraft/board.ts';
	import ClockBug from '#lib/nfldraft/ClockBug.svelte';
	import DraftBoard from '#lib/nfldraft/DraftBoard.svelte';
	import { actingTeam, clockLeft, clockWords, memberNext, roundOf } from '#lib/nfldraft/model.ts';
	import OfferCard from '#lib/nfldraft/OfferCard.svelte';
	import { namer, playerNames, teamsNamingPlayers } from '#lib/nfldraft/players.ts';
	import ProspectShelf from '#lib/nfldraft/ProspectShelf.svelte';
	import {
		isDraftKey,
		PACE_MS,
		PACE_PARAM,
		paceOf,
		PICK_SECONDS,
		TICK_MS
	} from '#lib/nfldraft/room.ts';
	import SoFar from '#lib/nfldraft/SoFar.svelte';
	import {
		rememberRanks,
		ranksKey,
		ranksText,
		readRanks,
		STREAM_STEP_MS,
		streamClock,
		topNeeds
	} from '#lib/nfldraft/stream.ts';
	import TeamCard from '#lib/nfldraft/TeamCard.svelte';
	import TeamContracts from '#lib/nfldraft/TeamContracts.svelte';
	import { teamName } from '#lib/nfldraft/teams.ts';
	import { dealSides } from '#lib/nfldraft/trade.ts';
	import TradeSheet from '#lib/nfldraft/TradeSheet.svelte';
	import { DRAFT, problemWords } from '#lib/nfldraft/words.ts';
	import type { DraftSession, Offer, Prospect, TeamSheet } from '#lib/nfldraft/types.ts';

	/** The phone's views of the room: one at a time, the board first (Lane 323). */
	type View = 'board' | 'stream' | 'team';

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
	/** The picks played into the stream so far: on "Instant" they arrive a beat apart. */
	let shown = $state(0);
	let ranks = $state<ReadonlyMap<string, number>>(new Map());
	let view = $state<View>('board');
	let opened = $state<Prospect | null>(null);
	/** The one line a done trade leaves over the board. */
	let done = $state('');

	const playing = $derived(session !== null && shown < session.picks.length);
	const onClock = $derived(session?.on_clock ?? null);
	const memberTurn = $derived(onClock?.is_member === true);
	const canDraft = $derived(memberTurn && !playing);
	const acting = $derived(session ? actingTeam(session) : null);
	const actingRow = $derived(session?.teams.find((team) => team.team === acting));
	const next = $derived(session ? memberNext(session) : null);
	const shownBoard = $derived(session ? filterBoard(session.board, actingRow, filter) : []);
	const secondsLeft = $derived(clockLeft(clockStart, now, PICK_SECONDS));
	const bugAt = $derived(session ? streamClock(session, shown) : null);
	const needs = $derived(topNeeds(actingRow));
	const offers = $derived(canDraft ? (session?.pending_offers ?? []) : []);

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

	// The stream plays in: one pick a beat until it has caught up, then the member's clock starts.
	$effect(() => {
		const at = shown;
		if (!session || at >= session.picks.length) return;
		const timer = setTimeout(() => {
			shown += 1;
			if (session && shown >= session.picks.length) startClock();
		}, STREAM_STEP_MS);
		return () => clearTimeout(timer);
	});

	function startClock(): void {
		clockStart = Date.now();
		now = clockStart;
	}

	/** Lands every pick still playing in. */
	function skip(): void {
		if (!session) return;
		shown = session.picks.length;
		startClock();
	}

	/** Keeps the board ranks seen, for the stream's tags and the results (stream.ts). */
	function keepRanks(next: DraftSession): void {
		const kept = rememberRanks(ranks, next.board);
		if (kept === ranks) return;
		ranks = kept;
		try {
			localStorage.setItem(ranksKey(next.id), ranksText(kept));
		} catch {
			// Storage full or off: the ranks still serve this page, the results show a dash.
		}
	}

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

	/** A new state of the draft. On "Instant" the computer's new picks play into the stream; one at
	 * a time they are shown as they come. */
	function apply(next: DraftSession, stream: boolean): void {
		const wasMember = session?.on_clock?.is_member === true;
		const overall = session?.on_clock?.overall;
		const before = session?.picks.length ?? next.picks.length;
		keepRanks(next);
		session = next;
		shown = stream ? Math.min(shown, before) : next.picks.length;
		void readOfferSheets(next);
		if (next.on_clock?.is_member && (!wasMember || next.on_clock.overall !== overall)) {
			startClock();
		}
	}

	async function finish(): Promise<void> {
		await goto(resolve('/nfl-draft/[id]/results', { id }));
	}

	/** The computer picks until the member is on the clock or the draft is done: all at once with
	 * the picks playing into the stream, or one at a time with a pause between. */
	async function drive(): Promise<void> {
		const computerUp = (): boolean =>
			session !== null && !session.done && session.on_clock?.is_member !== true;
		while (computerUp()) {
			const step = await nflDraft.advance(id, pace === 'paced' ? 'next' : 'member');
			apply(step.session, pace === 'instant');
			if (pace === 'paced' && computerUp()) {
				await new Promise((rest) => setTimeout(rest, PACE_MS));
			}
		}
		if (session?.done) {
			while (playing) await new Promise((rest) => setTimeout(rest, STREAM_STEP_MS));
			await finish();
		}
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
		opened = null;
		done = '';
		void act(async () => {
			const step = await nflDraft.pick(id, prospectId);
			said = `${name}, ${DRAFT.pick.toLowerCase()} ${String(onClock?.overall ?? '')}`;
			apply(step.session, false);
			await drive();
		});
	}

	/** A done trade: one line over the board, the board back at the top. */
	function settle(taken: Offer, after: DraftSession): void {
		const { got, gave } = dealSides(taken, after, playerName);
		done = DRAFT.tradeDone(got, gave);
		said = done;
		window.scrollTo({ top: 0 });
	}

	function answer(offerId: string, accept: boolean): void {
		const pending = session?.pending_offers.find((p) => p.offer_id === offerId);
		void act(async () => {
			const { session: after } = await nflDraft.answerOffer(id, offerId, accept);
			apply(after, false);
			if (accept && pending) {
				tradeOpen = false;
				settle(pending.offer, after);
			}
			await drive();
		});
	}

	function traded(after: DraftSession, taken: Offer): void {
		apply(after, false);
		tradeOpen = false;
		settle(taken, after);
		void act(drive);
	}

	function onkeydown(event: KeyboardEvent): void {
		const target = event.target;
		const typing =
			target instanceof HTMLInputElement ||
			target instanceof HTMLTextAreaElement ||
			target instanceof HTMLButtonElement;
		if (!isDraftKey(event, typing) || !canDraft || busy || tradeOpen || opened) return;
		const top = shownBoard[0];
		if (!top) return;
		event.preventDefault();
		draft(top.prospect_id);
	}

	// The member's clock: at zero the best prospect left on the board is drafted for them.
	$effect(() => {
		if (!canDraft || !clockOn) return;
		const timer = setInterval(() => (now = Date.now()), TICK_MS);
		return () => clearInterval(timer);
	});
	$effect(() => {
		if (canDraft && clockOn && !busy && !tradeOpen && now > 0 && secondsLeft === 0) {
			const top = session?.board[0];
			if (top) draft(top.prospect_id);
		}
	});

	onMount(() => {
		ranks = readRanks(localStorage.getItem(ranksKey(id)));
		void act(async () => {
			apply(await nflDraft.session(id), false);
			await drive();
		});
	});
</script>

<svelte:window {onkeydown} />

<svelte:head>
	<title>{DRAFT.section} · Commish</title>
</svelte:head>

<DraftShell>
	{#snippet tail()}
		{#if session && !session.done}
			{#if !tradeOpen && !playing}<Quiet onclick={() => (tradeOpen = true)}>{DRAFT.trade}</Quiet
				>{/if}
			<Quiet onclick={() => (clockOn = !clockOn)}>{clockOn ? DRAFT.clockOff : DRAFT.clockOn}</Quiet>
		{/if}
	{/snippet}
	<LiveRegion words={said} />
	<div class="page">
		{#if session && bugAt}
			<ClockBug
				overall={bugAt.overall}
				team={bugAt.team}
				round={roundOf(bugAt.overall, session)}
				yourNext={next?.overall ?? null}
				clock={canDraft && clockOn ? clockWords(secondsLeft) : null}
				needs={acting && needs.length > 0 ? DRAFT.teamNeeds(acting, needs.join(', ')) : null}
			/>
		{/if}
		{#if error}<div class="problem"><ProblemLine>{problemWords(error)}</ProblemLine></div>{/if}
		{#if done !== ''}<p class="done">{done}</p>{/if}

		{#if session && acting}
			{#if tradeOpen}
				<TradeSheet
					{session}
					from={acting}
					{offers}
					{busy}
					onanswer={answer}
					onsession={traded}
					onclose={() => (tradeOpen = false)}
				/>
			{:else}
				<div class="views">
					<ChipGroup label={DRAFT.tabs} variant="loose">
						<Chip pressed={view === 'board'} onclick={() => (view = 'board')}>{DRAFT.board}</Chip>
						<Chip pressed={view === 'stream'} onclick={() => (view = 'stream')}>{DRAFT.soFar}</Chip>
						<Chip pressed={view === 'team'} onclick={() => (view = 'team')}>{DRAFT.yourTeam}</Chip>
					</ChipGroup>
				</div>
				<div class="room" data-view={view}>
					<section class="board-side" aria-label={DRAFT.board}>
						{#if playing}
							<p class="wait">
								{DRAFT.playing(shown, session.picks.length)}
								<Quiet size="sm" onclick={skip}>{DRAFT.skip}</Quiet>
							</p>
						{:else if !memberTurn && !session.done}
							<p class="wait">{DRAFT.theirTurn}</p>
						{/if}
						{#if offers.length > 0}
							<section class="offers" aria-label={DRAFT.offersLead}>
								{#each offers as pending (pending.offer_id)}
									<OfferCard {pending} {session} {playerName} {busy} onanswer={answer} />
								{/each}
							</section>
						{/if}
						<DraftBoard
							board={session.board}
							team={actingRow}
							{canDraft}
							{busy}
							{filter}
							taken={session.picks.length}
							onfilter={(f: BoardFilter) => (filter = f)}
							ondraft={draft}
							onopen={(prospect: Prospect) => (opened = prospect)}
						/>
						<p class="basis">{DRAFT.boardBasis(acting)}</p>
					</section>
					<aside class="side" aria-label={teamName(acting)}>
						<div class="team-side">
							{#each session.teams.filter( (t) => session?.member_teams.includes(t.team) ) as team (team.team)}
								<TeamCard {team} {session} />
							{/each}
							<TeamContracts
								sheet={actingSheet?.team === acting ? actingSheet : null}
								sheetError={actingSheetError}
								team={acting}
							/>
						</div>
						<div class="stream-side">
							<SoFar {session} {shown} {ranks} />
						</div>
					</aside>
				</div>
			{/if}
			{#if opened}
				<ProspectShelf
					prospect={opened}
					team={actingRow}
					{canDraft}
					{busy}
					ondraft={draft}
					onclose={() => (opened = null)}
				/>
			{/if}
		{:else if !error}
			<p class="wait">{DRAFT.loading}</p>
		{/if}
	</div>
</DraftShell>

<style>
	.page {
		padding: var(--s-5);
	}

	.room {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 380px;
		gap: var(--s-5);
	}

	.side,
	.team-side {
		display: flex;
		flex-direction: column;
		gap: var(--s-4);
	}

	/* The stream leads the side column, where the newest pick is in view without a scroll. */
	.stream-side {
		order: -1;
	}

	.views {
		display: none;
	}

	.offers {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
		gap: var(--s-3);
		margin-bottom: var(--s-4);
	}

	.wait {
		display: flex;
		align-items: center;
		gap: var(--s-3);
		color: var(--ink-3);
		margin: 0 0 var(--s-3);
	}

	.done {
		margin: 0 0 var(--s-3);
		padding: var(--s-2) var(--s-3);
		border-left: 3px solid var(--accent);
		background: var(--accent-wash);
		font-weight: 600;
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

		.views {
			display: block;
			margin-bottom: var(--s-3);
		}

		.room {
			grid-template-columns: 1fr;
		}

		.room[data-view='board'] .side,
		.room[data-view='stream'] .board-side,
		.room[data-view='stream'] .team-side,
		.room[data-view='team'] .board-side,
		.room[data-view='team'] .stream-side {
			display: none;
		}
	}
</style>
