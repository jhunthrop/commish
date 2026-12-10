<script lang="ts">
	import { tick } from 'svelte';
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from './api.ts';
	import { emptyOffer, offerReady, toggleAsset, type Side } from './model.ts';
	import OfferCard from './OfferCard.svelte';
	import { namer, playerNames } from './players.ts';
	import { topNeeds } from './stream.ts';
	import { balanceShare, defaultPartner, partners, PREVIEW_WAIT_MS } from './trade.ts';
	import TradeSide from './TradeSide.svelte';
	import { DRAFT, assetWords, capFigure, points, problemWords, tone } from './words.ts';
	import type {
		Asset,
		DraftSession,
		Offer,
		PendingOffer,
		Reason,
		TeamSheet,
		TradeAnswer,
		TradePreview
	} from './types.ts';

	interface Props {
		session: DraftSession;
		/** The member's club the offer is from. */
		from: string;
		/** The computer's open offers for the member's pick: the trade down shortcut. */
		offers: readonly PendingOffer[];
		busy: boolean;
		onanswer: (offerId: string, accept: boolean) => void;
		/** The session after a trade the other club took, with the offer it took. */
		onsession: (session: DraftSession, taken: Offer) => void;
		onclose: () => void;
	}

	let { session, from, offers, busy, onanswer, onsession, onclose }: Props = $props();

	const clubs = $derived(partners(session, from));
	let partner = $state<string | null>(null);
	const withTeam = $derived(partner ?? defaultPartner(session, from) ?? from);
	let offer = $state<Offer>(emptyOffer('', ''));
	let preview = $state<TradePreview | null>(null);
	let previewFailed = $state(false);
	let answer = $state<TradeAnswer | null>(null);
	let sending = $state(false);
	let failed = $state<string | null>(null);
	let sheets = $state<Readonly<Record<string, TeamSheet>>>({});
	let unread = $state<readonly string[]>([]);
	let answerBox = $state<HTMLDivElement | undefined>();
	let previewSeq = 0;

	const onClock = $derived(session.on_clock?.is_member ? session.on_clock.overall : null);
	const playerName = $derived(namer(playerNames(session.picks, Object.values(sheets))));
	const sides = $derived(
		[
			{ side: 'give' as const, team: session.teams.find((team) => team.team === from) },
			{ side: 'get' as const, team: session.teams.find((team) => team.team === withTeam) }
		].flatMap(({ side, team }) => (team ? [{ side, team }] : []))
	);

	// A new pair of clubs starts a new offer.
	$effect(() => {
		offer = emptyOffer(from, withTeam);
		answer = null;
	});

	/** Reads both clubs' sheets (rosters with cap hits by season) for this state of the session. A
	 * sheet already read stays drawn until the new one lands. */
	function readSheets(current: DraftSession, teams: readonly string[]): () => void {
		let live = true;
		for (const team of teams) {
			nflDraft.teamSheet(current.id, team).then(
				(sheet) => {
					if (!live) return;
					sheets = { ...sheets, [team]: sheet };
					unread = unread.filter((code) => code !== team);
				},
				() => {
					if (live && !unread.includes(team)) unread = [...unread, team];
				}
			);
		}
		return () => {
			live = false;
		};
	}

	$effect(() => readSheets(session, [from, withTeam]));

	// The live read: legality and the value to everyone, never the other club's verdict (spec §10).
	$effect(() => {
		const current = offer;
		preview = null;
		previewFailed = false;
		if (!offerReady(current)) return;
		const seq = ++previewSeq;
		const timer = setTimeout(() => {
			nflDraft.preview(session.id, current).then(
				(read) => {
					if (seq === previewSeq) preview = read;
				},
				() => {
					if (seq === previewSeq) previewFailed = true;
				}
			);
		}, PREVIEW_WAIT_MS);
		return () => clearTimeout(timer);
	});

	function toggle(side: Side, asset: Asset): void {
		offer = toggleAsset(offer, side, asset);
		answer = null;
	}

	/** The answer scrolls into view the moment it lands (Lane 323): it sat below the fold. */
	async function showAnswer(): Promise<void> {
		await tick();
		const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
		answerBox?.scrollIntoView({ block: 'center', behavior: still ? 'auto' : 'smooth' });
	}

	async function send(sent: Offer): Promise<void> {
		if (sending) return;
		sending = true;
		failed = null;
		try {
			const reply = await nflDraft.propose(session.id, sent);
			answer = reply;
			if (reply.accepted) onsession(reply.session, sent);
			else await showAnswer();
		} catch (error) {
			failed = problemWords(error);
		} finally {
			sending = false;
		}
	}

	/** A reason's figure is coloured only when it is the member's own: good or bad for the member,
	 * never for the other club (Lane 323). */
	const reasonTone = (reason: Reason): string =>
		reason.team === from && reason.amount !== null ? (tone(reason.amount) ?? '') : '';

	const balance = $derived(preview?.neutral_balance ?? null);
	const share = $derived(balance === null ? 0 : balanceShare(balance));
	const counterWords = $derived(
		answer?.counter
			? `${DRAFT.youSend}: ${answer.counter.give.map((a) => assetWords(a, session, from, playerName)).join(', ')}. ${DRAFT.youGet}: ${answer.counter.get.map((a) => assetWords(a, session, withTeam, playerName)).join(', ')}.`
			: ''
	);
	const said = $derived(
		answer ? (answer.accepted ? DRAFT.saysYes(withTeam) : DRAFT.saysNo(withTeam)) : ''
	);
</script>

<LiveRegion words={said} />
<div class="head">
	<DisplayTitle size="page"
		>{onClock === null ? DRAFT.tradeWith(from) : DRAFT.tradeFrom(onClock)}</DisplayTitle
	>
	<span class="end"><Quiet onclick={onclose}>{DRAFT.backToBoard}</Quiet></span>
</div>

{#if offers.length > 0}
	<section class="down" aria-label={DRAFT.tradeDown}>
		<DisplayTitle size="section" note={DRAFT.offersFor(offers.length, onClock)}
			>{DRAFT.tradeDown}</DisplayTitle
		>
		<div class="offers">
			{#each offers as pending (pending.offer_id)}
				<OfferCard {pending} {session} {playerName} {busy} {onanswer} />
			{/each}
		</div>
	</section>
{/if}

<div class="partners">
	<ChipGroup label={DRAFT.with} variant="loose">
		{#each clubs as club (club.team.team)}
			<Chip pressed={club.team.team === withTeam} onclick={() => (partner = club.team.team)}
				><span class="club"
					><span>{DRAFT.partnerPick(club.team.team, club.next)}</span><small
						>{DRAFT.partnerFacts(
							capFigure(club.team.cap_space),
							topNeeds(club.team).join(' ')
						)}</small
					></span
				></Chip
			>
		{/each}
	</ChipGroup>
</div>

<div class="sheet">
	{#each sides as column (column.side)}
		<TradeSide
			side={column.side}
			team={column.team}
			sheet={sheets[column.team.team] ?? null}
			sheetError={unread.includes(column.team.team) ? DRAFT.rosterFailed(column.team.team) : null}
			{session}
			{offer}
			{playerName}
			ontoggle={toggle}
		/>
	{/each}
</div>
<p class="basis">{DRAFT.rosterBasis(session.draft_year)}</p>

{#if answer}
	<div class="answer" bind:this={answerBox}>
		<Panel padding="sm" edge={answer.accepted ? 'accent' : 'loss'} as="section" label={said}>
			<PanelHead title={said} />
			<ul class="reasons">
				{#each answer.reasons as reason (reason.code + reason.text)}
					<li>
						<span>{reason.text}</span>
						{#if reason.amount !== null && reason.code !== 'over_cap'}
							<span class={reasonTone(reason)}>{points(reason.amount)}</span>
						{/if}
					</li>
				{/each}
			</ul>
			{#if !answer.accepted && answer.counter}
				{@const counter = answer.counter}
				<div class="counter">
					<span>{DRAFT.counterLead(withTeam)} {counterWords}</span>
					<Quiet size="sm" disabled={sending} onclick={() => send(counter)}
						>{DRAFT.takeCounter}</Quiet
					>
				</div>
			{/if}
		</Panel>
	</div>
{/if}

<p class="basis phone-why">{DRAFT.tradeBasis(from, withTeam)}</p>
<div class="dock">
	<div class="read">
		{#if !offerReady(offer)}
			<p class="quiet">{DRAFT.pickBothSides}</p>
		{:else}
			<div class="fact">
				<span class="k">{DRAFT.legal}</span>
				<span class="v word {preview ? (preview.legal ? 'gain' : 'loss') : ''}"
					>{preview ? (preview.legal ? DRAFT.yes : DRAFT.no) : '...'}</span
				>
			</div>
			<div class="fact">
				<span class="k">{DRAFT.evenRead(from)}</span>
				<span class="v {balance === null ? '' : (tone(balance) ?? '')}"
					>{balance === null ? '...' : points(balance)}</span
				>
			</div>
			<div class="bar" aria-hidden="true">
				<i class={share < 0 ? 'neg' : ''} style="--share: {Math.abs(share)}"></i>
			</div>
		{/if}
		<Verb
			disabled={!offerReady(offer) || sending || preview?.legal === false}
			onclick={() => send(offer)}>{DRAFT.send(withTeam)}</Verb
		>
	</div>
	{#if preview && preview.problems.length > 0}
		<ul class="problems">
			{#each preview.problems as problem (problem.code + problem.team)}<li>
					{problem.text}
				</li>{/each}
		</ul>
	{/if}
	{#if previewFailed || failed}<p class="problems">{failed ?? DRAFT.previewFailed}</p>{/if}
	<p class="why">{DRAFT.tradeBasis(from, withTeam)}</p>
</div>

<style>
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--s-4);
		margin-bottom: var(--s-4);
	}

	.end {
		margin-left: auto;
	}

	.down {
		margin-bottom: var(--s-5);
	}

	.offers {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
		gap: var(--s-3);
		margin-top: var(--s-2);
	}

	.partners {
		margin-bottom: var(--s-4);
	}

	.club {
		display: inline-flex;
		flex-direction: column;
		align-items: flex-start;
		line-height: 1.2;
		padding-block: 2px;
	}

	.club small {
		font-size: var(--t-xs);
		opacity: 0.75;
	}

	.sheet {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: var(--s-4);
		align-items: start;
	}

	.answer {
		margin-bottom: var(--s-4);
	}

	/* The legality, the value and Send stay in view while the lists scroll (Lane 323). */
	.dock {
		position: sticky;
		bottom: 0;
		z-index: 2;
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		padding: var(--s-3) var(--s-4);
		box-shadow: 0 -6px 18px rgb(0 0 0 / 0.08);
	}

	.read {
		display: grid;
		grid-template-columns: auto auto 1fr auto;
		gap: var(--s-5);
		align-items: center;
	}

	.read .quiet {
		grid-column: 1 / 4;
		margin: 0;
		color: var(--ink-3);
	}

	.fact {
		display: flex;
		flex-direction: column;
	}

	.k {
		font-size: var(--t-xs);
		letter-spacing: var(--track-label);
		text-transform: uppercase;
		color: var(--ink-3);
	}

	.v {
		font-family: var(--font-num);
		font-weight: 700;
		font-size: var(--t-xl);
		line-height: 1.05;
	}

	.v.word {
		font-family: var(--font-ui);
		font-size: var(--t-md);
		font-weight: 600;
		line-height: 1.6;
	}

	.gain {
		color: var(--gain-ink);
	}

	.loss {
		color: var(--loss-ink);
	}

	.bar {
		height: 8px;
		background: var(--surface-2);
		border-radius: 4px;
		position: relative;
	}

	.bar::after {
		content: '';
		position: absolute;
		left: 50%;
		top: -4px;
		bottom: -4px;
		width: 1px;
		background: var(--ink-3);
	}

	.bar i {
		position: absolute;
		top: 0;
		bottom: 0;
		left: 50%;
		width: calc(var(--share) * 50%);
		background: var(--gain-ink);
		border-radius: 4px;
	}

	.bar i.neg {
		left: auto;
		right: 50%;
		background: var(--loss-ink);
	}

	.problems {
		margin: var(--s-2) 0 0;
		padding-left: var(--s-4);
		color: var(--loss-ink);
		font-size: var(--t-sm);
	}

	.why {
		margin: var(--s-2) 0 0;
		color: var(--ink-2);
		font-size: var(--t-sm);
		max-width: 110ch;
	}

	.phone-why {
		display: none;
	}

	.basis {
		color: var(--ink-2);
		font-size: var(--t-sm);
		margin: var(--s-2) 0 var(--s-4);
		max-width: 90ch;
	}

	.reasons {
		list-style: none;
		margin: 0;
		padding: 0;
	}

	.reasons li {
		display: flex;
		justify-content: space-between;
		gap: var(--s-3);
		padding: 8px 0;
		border-top: 1px solid var(--line);
		font-size: var(--t-sm);
	}

	.counter {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--s-3);
		margin-top: var(--s-2);
	}

	@media (max-width: 760px) {
		.sheet {
			grid-template-columns: 1fr;
		}

		.dock {
			bottom: calc(var(--tab-bar-h) + env(safe-area-inset-bottom, 0px));
			padding: var(--s-2) var(--s-3);
		}

		.read {
			grid-template-columns: 1fr 1fr;
			gap: var(--s-2) var(--s-4);
		}

		.read .bar,
		.read .quiet {
			grid-column: 1 / -1;
		}

		.why {
			display: none;
		}

		.phone-why {
			display: block;
		}
	}
</style>
