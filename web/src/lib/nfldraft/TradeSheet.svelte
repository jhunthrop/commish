<script lang="ts">
	import { tick } from 'svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import { nflDraft } from './api.ts';
	import { emptyOffer, offerReady, toggleAsset, type Side } from './model.ts';
	import OfferCard from './OfferCard.svelte';
	import PartnerPick from './PartnerPick.svelte';
	import { namer, playerNames } from './players.ts';
	import TradeDock from './TradeDock.svelte';
	import { defaultPartner, leadClubs, partners, PREVIEW_WAIT_MS, valueMap } from './trade.ts';
	import TradeSide from './TradeSide.svelte';
	import { DRAFT, assetWords, points, problemWords, tone } from './words.ts';
	import type {
		Asset,
		DraftSession,
		Offer,
		PendingOffer,
		Reason,
		Suitor,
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

	/** The club the member chose; until then the sheet follows the first club that wants the pick. */
	let partner = $state<string | null>(null);
	let suitors = $state<readonly Suitor[]>([]);
	const clubs = $derived(partners(session, from));
	const lead = $derived(leadClubs(suitors, session, from));
	const withTeam = $derived(partner ?? defaultPartner(session, from, lead) ?? from);
	let offer = $state<Offer>(emptyOffer('', ''));
	let preview = $state<TradePreview | null>(null);
	/** Every asset's points, kept across reads so the rows never blank while one is asked. */
	let values = $state(valueMap([]));
	let previewFailed = $state(false);
	let answer = $state<TradeAnswer | null>(null);
	let sending = $state(false);
	let filling = $state(false);
	let note = $state('');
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
	const ticked = $derived(offer.give.length + offer.get.length > 0);

	// A new pair of clubs starts a new offer.
	$effect(() => {
		offer = emptyOffer(from, withTeam);
		answer = null;
		note = '';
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

	/** A preview's answer: the read, the points of every asset, the clubs that want the pick. */
	function land(read: TradePreview): void {
		preview = read;
		if (read.values) values = valueMap(read.values);
		if (read.suitors) suitors = read.suitors;
	}

	// The live read: legality, the value to everyone and the other club's answer as a band (Lane
	// 325). An empty offer is read at once, for the points and the clubs that want the pick.
	$effect(() => {
		const current = offer;
		if (current.from_team === '') return;
		preview = null;
		previewFailed = false;
		const seq = ++previewSeq;
		const empty = current.give.length + current.get.length === 0;
		const timer = setTimeout(
			() => {
				nflDraft.preview(session.id, current).then(
					(read) => {
						if (seq === previewSeq) land(read);
					},
					() => {
						if (seq === previewSeq) previewFailed = true;
					}
				);
			},
			empty ? 0 : PREVIEW_WAIT_MS
		);
		return () => clearTimeout(timer);
	});

	function toggle(side: Side, asset: Asset): void {
		partner = withTeam;
		offer = toggleAsset(offer, side, asset);
		answer = null;
		note = '';
	}

	function choose(team: string): void {
		partner = team;
	}

	/** Make it work: the least from the member's side the other club takes, filled in to review. */
	async function fill(): Promise<void> {
		if (filling) return;
		filling = true;
		failed = null;
		partner = withTeam;
		try {
			const read = await nflDraft.preview(session.id, offer, true);
			if (read.fill) {
				offer = read.fill;
				answer = null;
				note = DRAFT.filled(withTeam);
			} else {
				note = DRAFT.cannotFill(withTeam);
			}
		} catch (error) {
			failed = problemWords(error);
		} finally {
			filling = false;
		}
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
		note = '';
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

	const read = $derived(ticked ? preview : null);
	const counterWords = $derived(
		answer?.counter
			? `${DRAFT.youSend}: ${answer.counter.give.map((a) => assetWords(a, session, from, playerName)).join(', ')}. ${DRAFT.youGet}: ${answer.counter.get.map((a) => assetWords(a, session, withTeam, playerName)).join(', ')}.`
			: ''
	);
	const said = $derived(
		answer ? (answer.accepted ? DRAFT.saysYes(withTeam) : DRAFT.saysNo(withTeam)) : ''
	);
	const dockNote = $derived(failed ?? (previewFailed ? DRAFT.previewFailed : note));
</script>

<LiveRegion words={said || note} />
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
				<OfferCard {pending} {session} {playerName} {busy} {onanswer} compact />
			{/each}
		</div>
	</section>
{/if}

<PartnerPick
	{lead}
	title={suitors.length > 0 && onClock !== null ? DRAFT.wantPick(onClock) : DRAFT.pickingNext}
	all={clubs}
	chosen={withTeam}
	onchoose={choose}
/>

<div class="sheet">
	{#each sides as column (column.side)}
		<TradeSide
			side={column.side}
			team={column.team}
			sheet={sheets[column.team.team] ?? null}
			sheetError={unread.includes(column.team.team) ? DRAFT.rosterFailed(column.team.team) : null}
			{session}
			{offer}
			{values}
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

<TradeDock
	{withTeam}
	balance={read?.neutral_balance ?? null}
	outlook={read?.outlook ?? null}
	problems={read?.problems ?? []}
	note={dockNote}
	ready={offerReady(offer)}
	canFill={offer.get.length > 0 && read?.outlook !== undefined && read.outlook !== 'likely_yes'}
	{filling}
	{sending}
	onfill={fill}
	onsend={() => send(offer)}
/>

<style>
	.head {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--s-4);
		margin-bottom: var(--s-3);
	}

	.end {
		margin-left: auto;
	}

	.down {
		margin-bottom: var(--s-3);
	}

	.offers {
		display: grid;
		gap: 6px;
		margin-top: var(--s-2);
	}

	.sheet {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: var(--s-4);
		align-items: start;
	}

	.answer {
		margin-top: var(--s-3);
	}

	.basis {
		color: var(--ink-3);
		font-size: var(--t-xs);
		margin: var(--s-2) 0 0;
		max-width: 110ch;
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

	.gain {
		color: var(--gain-ink);
	}

	.loss {
		color: var(--loss-ink);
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
	}
</style>
