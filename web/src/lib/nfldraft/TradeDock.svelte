<script lang="ts">
	import Quiet from '#lib/ui/Quiet.svelte';
	import ToneChip from '#lib/ui/ToneChip.svelte';
	import Verb from '#lib/ui/Verb.svelte';
	import { balanceShare, meterWords } from './trade.ts';
	import { DRAFT, OUTLOOK_WORDS, tone } from './words.ts';
	import type { Outlook, Reason } from './types.ts';

	interface Props {
		/** The other club in the trade. */
		withTeam: string;
		/** The member's neutral gain, null before the read lands or with nothing ticked. */
		balance: number | null;
		outlook: Outlook | null;
		problems: readonly Reason[];
		/** A line under the read: a failed read or send, or what Make it work did. */
		note: string;
		/** Whether the offer has something on both sides. */
		ready: boolean;
		/** Whether Make it work can be asked: something asked for and the answer not yet yes. */
		canFill: boolean;
		filling: boolean;
		sending: boolean;
		onfill: () => void;
		onsend: () => void;
	}

	let {
		withTeam,
		balance,
		outlook,
		problems,
		note,
		ready,
		canFill,
		filling,
		sending,
		onfill,
		onsend
	}: Props = $props();

	const OUTLOOK_TONE: Readonly<Record<Outlook, 'gain' | 'even' | 'loss'>> = {
		likely_yes: 'gain',
		close: 'even',
		unlikely: 'loss'
	};

	const share = $derived(balance === null ? 0 : balanceShare(balance));
	const illegal = $derived(problems.length > 0);
</script>

<!-- The read, the other club's answer as a band and Send stay in view while the lists scroll. -->
<div class="dock">
	<div class="read">
		<div class="meter">
			{#if balance === null}
				<span class="say quiet">{ready ? '...' : DRAFT.pickBothSides}</span>
			{:else}
				<span class="say {tone(balance) ?? ''}">{meterWords(balance)}</span>
			{/if}
			<span class="track" aria-hidden="true"
				><i class:neg={share < 0} style="--share: {Math.abs(share)}"></i></span
			>
		</div>
		{#if outlook && !illegal}
			<span class="outlook" aria-label={`${DRAFT.outlookOf(withTeam)}: ${OUTLOOK_WORDS[outlook]}`}
				><ToneChip tone={OUTLOOK_TONE[outlook]} size="md">{OUTLOOK_WORDS[outlook]}</ToneChip></span
			>
		{/if}
		{#if canFill && !illegal}
			<Quiet size="sm" disabled={filling || sending} onclick={onfill}
				>{filling ? DRAFT.filling : DRAFT.makeItWork}</Quiet
			>
		{/if}
		<span class="send"
			><Verb disabled={!ready || sending || illegal} onclick={onsend}>{DRAFT.send(withTeam)}</Verb
			></span
		>
	</div>
	{#if illegal}
		<ul class="problems">
			{#each problems as problem (problem.code + problem.team + problem.text)}<li>
					{problem.text}
				</li>{/each}
		</ul>
	{/if}
	{#if note}<p class="note">{note}</p>{/if}
	<p class="why">{DRAFT.tradeBasis}</p>
</div>

<style>
	.dock {
		position: sticky;
		bottom: 0;
		z-index: 2;
		margin-top: var(--s-3);
		background: var(--surface);
		border: 1px solid var(--line-strong);
		border-radius: var(--r-md);
		padding: var(--s-2) var(--s-4);
		box-shadow: 0 -6px 18px rgb(0 0 0 / 0.08);
	}

	.read {
		display: grid;
		grid-template-columns: minmax(0, 1fr) auto auto auto;
		gap: var(--s-4);
		align-items: center;
	}

	.meter {
		display: grid;
		gap: 4px;
	}

	.say {
		font-weight: 700;
		font-size: var(--t-lg);
		font-variant-numeric: tabular-nums;
	}

	.say.quiet {
		font-weight: 500;
		font-size: var(--t-sm);
		color: var(--ink-3);
	}

	.gain {
		color: var(--gain-ink);
	}

	.loss {
		color: var(--loss-ink);
	}

	.track {
		height: 8px;
		background: var(--surface-2);
		border-radius: 4px;
		position: relative;
	}

	/* Even is the middle: the fill runs right for a gain, left for a loss. */
	.track::after {
		content: '';
		position: absolute;
		left: 50%;
		top: -3px;
		bottom: -3px;
		width: 1px;
		background: var(--ink-3);
	}

	.track i {
		position: absolute;
		top: 0;
		bottom: 0;
		left: 50%;
		width: calc(var(--share) * 50%);
		background: var(--gain-ink);
		border-radius: 4px;
	}

	.track i.neg {
		left: auto;
		right: 50%;
		background: var(--loss-ink);
	}

	.outlook {
		display: inline-flex;
	}

	.problems,
	.note {
		margin: var(--s-2) 0 0;
		font-size: var(--t-sm);
	}

	.problems {
		padding-left: var(--s-4);
		color: var(--loss-ink);
	}

	.note {
		color: var(--ink-2);
	}

	.why {
		margin: 6px 0 0;
		color: var(--ink-3);
		font-size: var(--t-xs);
	}

	@media (max-width: 760px) {
		.dock {
			bottom: calc(var(--tab-bar-h) + env(safe-area-inset-bottom, 0px));
			padding: var(--s-2) var(--s-3);
		}

		.read {
			grid-template-columns: auto auto 1fr;
			gap: var(--s-2) var(--s-3);
		}

		.meter {
			grid-column: 1 / -1;
		}

		.send {
			grid-column: -2;
			justify-self: end;
		}
	}
</style>
