<script lang="ts">
	import Chip from '#lib/ui/Chip.svelte';
	import ChipGroup from '#lib/ui/ChipGroup.svelte';
	import DisplayTitle from '#lib/ui/DisplayTitle.svelte';
	import LiveRegion from '#lib/ui/LiveRegion.svelte';
	import Panel from '#lib/ui/Panel.svelte';
	import PanelHead from '#lib/ui/PanelHead.svelte';
	import Quiet from '#lib/ui/Quiet.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { nflDraft } from './api.ts';
	import { balanceShare, PREVIEW_WAIT_MS } from './trade.ts';
	import { emptyOffer, holds, offerReady, toggleAsset, type Side } from './model.ts';
	import { teamName } from './teams.ts';
	import { DRAFT, assetNote, assetWords, money, points, problemWords, tone } from './words.ts';
	import type {
		DraftOrder,
		DraftSession,
		Offer,
		SessionTeam,
		TradeAnswer,
		TradePreview
	} from './types.ts';
	import './table.css';

	interface Props {
		sessionId: string;
		session: DraftSession;
		order: DraftOrder;
		/** The member's club the offer is from. */
		from: string;
		playerName: (id: string) => string;
		/** The session after a trade the other club took. */
		onsession: (session: DraftSession) => void;
		onclose: () => void;
	}

	let { sessionId, session, order, from, playerName, onsession, onclose }: Props = $props();

	const others = $derived(session.teams.filter((team) => team.team !== from));
	let partner = $state<string | null>(null);
	const withTeam = $derived(partner ?? others[0]?.team ?? from);
	let offer = $state<Offer>(emptyOffer('', ''));
	let preview = $state<TradePreview | null>(null);
	let previewFailed = $state(false);
	let answer = $state<TradeAnswer | null>(null);
	let sending = $state(false);
	let failed = $state<string | null>(null);
	let previewSeq = 0;

	const fromTeam = $derived(session.teams.find((team) => team.team === from));
	const withTeamRow = $derived(session.teams.find((team) => team.team === withTeam));

	// A new pair of clubs starts a new offer.
	$effect(() => {
		offer = emptyOffer(from, withTeam);
		answer = null;
	});

	// The live read: legality and the even read, never the other club's verdict (spec §10).
	$effect(() => {
		const current = offer;
		preview = null;
		previewFailed = false;
		if (!offerReady(current)) return;
		const seq = ++previewSeq;
		const timer = setTimeout(() => {
			nflDraft.preview(sessionId, current).then(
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

	function toggle(side: Side, team: SessionTeam, index: number): void {
		const asset = team.picks[index];
		if (asset === undefined) return;
		offer = toggleAsset(offer, side, asset);
		answer = null;
	}

	async function send(sent: Offer): Promise<void> {
		if (sending) return;
		sending = true;
		failed = null;
		try {
			const reply = await nflDraft.propose(sessionId, sent);
			answer = reply;
			if (reply.accepted) onsession(reply.session);
		} catch (error) {
			failed = problemWords(error);
		} finally {
			sending = false;
		}
	}

	const balance = $derived(preview?.neutral_balance ?? null);
	const share = $derived(balance === null ? 0 : balanceShare(balance));
	const counterWords = $derived(
		answer?.counter
			? `${DRAFT.youSend}: ${answer.counter.give.map((a) => assetWords(a, order, from, playerName)).join(', ')}. ${DRAFT.youGet}: ${answer.counter.get.map((a) => assetWords(a, order, withTeam, playerName)).join(', ')}.`
			: ''
	);
	const said = $derived(
		answer ? (answer.accepted ? DRAFT.saysYes(withTeam) : DRAFT.saysNo(withTeam)) : ''
	);
</script>

<LiveRegion words={said} />
<div class="head">
	<DisplayTitle size="page">{DRAFT.tradeWith(from)}</DisplayTitle>
	<ChipGroup label={DRAFT.with} variant="loose">
		{#each others as team (team.team)}
			<Chip pressed={team.team === withTeam} onclick={() => (partner = team.team)}
				>{teamName(team.team)}</Chip
			>
		{/each}
	</ChipGroup>
	<span class="end"><Quiet onclick={onclose}>{DRAFT.backToBoard}</Quiet></span>
</div>

<div class="sheet">
	{#each [{ side: 'give' as const, team: fromTeam }, { side: 'get' as const, team: withTeamRow }] as column (column.side)}
		{#if column.team}
			{@const team = column.team}
			<Panel padding="none" as="section" label={DRAFT.sends(team.team)}>
				<div class="pad">
					<PanelHead
						title={DRAFT.sends(team.team)}
						aside={`${DRAFT.capSpace(order.draft_year)} ${money(team.cap_space)}`}
					/>
				</div>
				<table class="nd-table">
					<thead><tr><th></th><th>{DRAFT.asset}</th></tr></thead>
					<tbody>
						{#each team.picks as asset, i (`${column.side}-${String(i)}`)}
							{@const on = holds(offer, column.side, asset)}
							{@const words = assetWords(asset, order, team.team, playerName)}
							<tr class:mine={on}>
								<td class="tick">
									<input
										type="checkbox"
										checked={on}
										aria-label={words}
										onchange={() => toggle(column.side, team, i)}
									/>
								</td>
								<td>
									<span class="who">{words}</span>
									<span class="meta">{assetNote(asset, order, team.team)}</span>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</Panel>
		{/if}
	{/each}
</div>
<p class="basis">{DRAFT.noPlayers}</p>

<Panel padding="sm" as="section" label={DRAFT.legal}>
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
</Panel>
<p class="basis">{DRAFT.tradeBasis(from, withTeam)}</p>

{#if answer}
	<Panel padding="sm" edge={answer.accepted ? 'accent' : 'loss'} as="section" label={said}>
		<PanelHead title={said} />
		<ul class="reasons">
			{#each answer.reasons as reason (reason.code + reason.text)}
				<li>
					<span>{reason.text}</span>
					{#if reason.amount !== null && reason.code !== 'over_cap'}
						<span class={tone(reason.amount) ?? ''}>{points(reason.amount)}</span>
					{/if}
				</li>
			{/each}
		</ul>
		{#if !answer.accepted && answer.counter}
			{@const counter = answer.counter}
			<div class="counter">
				<span>{DRAFT.counterLead(withTeam)} {counterWords}</span>
				<Quiet size="sm" disabled={sending} onclick={() => send(counter)}>{DRAFT.takeCounter}</Quiet
				>
			</div>
		{/if}
	</Panel>
{/if}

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

	.sheet {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: var(--s-4);
	}

	.pad {
		padding: var(--s-3) var(--s-4) 0;
	}

	.tick {
		width: 28px;
	}

	.tick input {
		accent-color: var(--accent);
		width: 16px;
		height: 16px;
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

		.read {
			grid-template-columns: 1fr 1fr;
		}

		.read .bar,
		.read .quiet {
			grid-column: 1 / -1;
		}
	}
</style>
