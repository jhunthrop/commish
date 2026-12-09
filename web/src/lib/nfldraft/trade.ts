/** The trade sheet's live read: how long it waits after a tick before asking, and how far the even
 * read's bar runs. */

/** The wait after the last tick before the sheet asks for a preview, so a run of ticks asks once. */
export const PREVIEW_WAIT_MS = 250;

/** The points at which the bar runs its full half: a deal this far from even fills it. */
export const FULL_BAR_POINTS = 10;

/** The even read as a share of the bar's half, -1 to 1: negative when the member's club gives more. */
export function balanceShare(balance: number): number {
	return Math.max(-1, Math.min(1, balance / FULL_BAR_POINTS));
}
