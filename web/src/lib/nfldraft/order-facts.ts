/** The order's facts every draft page leads with: the day it is as of, and whether it is final. */
import type { FactCell } from '#lib/ui/facts.ts';
import { versionInstant } from './model.ts';
import { DRAFT, tiebreakWords } from './words.ts';
import type { DraftOrder, OrderPick } from './types.ts';

const AS_OF = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });

/** The day the pack was built, "Dec 9", or the version itself when it carries no instant. */
export function asOfWords(version: string): string {
	const instant = versionInstant(version);
	return instant ? AS_OF.format(instant) : version;
}

/** The round whose order the tiebreaks decide: later rounds turn the tied clubs one place each. */
const DECIDING_ROUND = 1;

/** A pick's tiebreak in words, only where one decided the slot: a round one pick the API marks as
 * set by a tiebreak. Later rounds rotate the same clubs, so naming the rule again is noise. */
export function tiebreakOf(pick: OrderPick): string {
	return pick.round === DECIDING_ROUND && pick.tie_broken_by
		? tiebreakWords(pick.tie_broken_by)
		: '';
}

/** Whether the order's tiebreak column says anything at all. */
export function showsTiebreaks(order: DraftOrder): boolean {
	return order.picks.some((pick) => tiebreakOf(pick) !== '');
}

export function orderFacts(order: DraftOrder): FactCell[] {
	return [
		{ label: DRAFT.asOf, value: asOfWords(order.version), word: true },
		{ label: DRAFT.orderState, value: order.final ? DRAFT.final : DRAFT.notFinal, word: true }
	];
}
