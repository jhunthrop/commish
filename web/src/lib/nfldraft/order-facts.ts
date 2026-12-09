/** The order's facts every draft page leads with: the day it is as of, and whether it is final. */
import type { FactCell } from '#lib/ui/facts.ts';
import { versionInstant } from './model.ts';
import { DRAFT } from './words.ts';
import type { DraftOrder } from './types.ts';

const AS_OF = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });

/** The day the pack was built, "Dec 9", or the version itself when it carries no instant. */
export function asOfWords(version: string): string {
	const instant = versionInstant(version);
	return instant ? AS_OF.format(instant) : version;
}

export function orderFacts(order: DraftOrder): FactCell[] {
	return [
		{ label: DRAFT.asOf, value: asOfWords(order.version), word: true },
		{ label: DRAFT.orderState, value: order.final ? DRAFT.final : DRAFT.notFinal, word: true }
	];
}
