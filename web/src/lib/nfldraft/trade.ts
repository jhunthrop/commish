/** The trade sheet's live read: how long it waits after a tick before asking, how far the value
 * bar runs, the clubs it offers as partners, and the words a done deal leaves on the board. */
import { overallOf, upcoming } from './model.ts';
import { assetList } from './words.ts';
import type { Asset, DraftSession, Offer, SessionTeam } from './types.ts';

/** The wait after the last tick before the sheet asks for a preview, so a run of ticks asks once. */
export const PREVIEW_WAIT_MS = 250;

/** The points at which the bar runs its full half: a deal this far from even fills it. */
export const FULL_BAR_POINTS = 10;

/** The value to everyone as a share of the bar's half, -1 to 1: negative when the member's club
 * gives more. */
export function balanceShare(balance: number): number {
	return Math.max(-1, Math.min(1, balance / FULL_BAR_POINTS));
}

/** A club the member can trade with, by the next pick it makes in this draft. */
export interface Partner {
	team: SessionTeam;
	/** Its next pick still to be made, null with none left in the session's rounds. */
	next: number | null;
}

/** Every other club, by its next pick: the clubs picking soonest first, those with none left last. */
export function partners(session: DraftSession, from: string): Partner[] {
	const coming = upcoming(session);
	return session.teams
		.filter((team) => team.team !== from)
		.map((team) => ({
			team,
			next: coming.find((pick) => pick.team === team.team)?.overall ?? null
		}))
		.sort((a, b) => (a.next ?? Infinity) - (b.next ?? Infinity));
}

/** The club the sheet opens on: the nearest club picking after the pick on the clock, the one most
 * likely to move up; the first partner when none picks after it. */
export function defaultPartner(session: DraftSession, from: string): string | null {
	const at = session.on_clock?.overall ?? 0;
	const behind = upcoming(session).find((pick) => pick.overall > at && pick.team !== from);
	return behind?.team ?? partners(session, from)[0]?.team.team ?? null;
}

/** A club's picks split into this draft's and the later years'. */
export function splitPicks(
	picks: readonly Asset[],
	session: DraftSession
): { now: Asset[]; later: Asset[] } {
	return {
		now: picks.filter((asset) => overallOf(asset, session) !== null),
		later: picks.filter((asset) => overallOf(asset, session) === null)
	};
}

/** An asset as the done line says it: "No. 7" for a pick of this draft, "a 2028 round 1 pick"
 * for a later one, a player by name. */
function dealAsset(
	asset: Asset,
	session: DraftSession,
	playerName: (id: string) => string
): string {
	if (asset.kind === 'player') return playerName(asset.player_id ?? '');
	const overall = overallOf(asset, session);
	if (overall !== null) return `No. ${String(overall)}`;
	return `a ${String(asset.season)} round ${String(asset.round)} pick`;
}

/** What the member's club got and gave in a done deal, from its side of the offer. */
export function dealSides(
	offer: Offer,
	session: DraftSession,
	playerName: (id: string) => string
): { got: string; gave: string } {
	const words = (assets: readonly Asset[]): string =>
		assetList(assets.map((asset) => dealAsset(asset, session, playerName)));
	return { got: words(offer.get), gave: words(offer.give) };
}
