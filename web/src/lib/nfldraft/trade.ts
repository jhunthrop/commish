/** The trade sheet's live read: how long it waits after a tick before asking, how far the meter
 * runs, the clubs it leads with, every asset's points and each side's total, and the words a done
 * deal leaves on the board. Pure functions of the API's answers, tested without a browser. */
import { assetKey, overallOf, upcoming, type Side } from './model.ts';
import { DRAFT, POSITION_ARTICLE, assetList } from './words.ts';
import type { Asset, AssetValue, DraftSession, Offer, SessionTeam, Suitor } from './types.ts';

/** The wait after the last tick before the sheet asks for a preview, so a run of ticks asks once. */
export const PREVIEW_WAIT_MS = 250;

/** The points at which the meter runs its full half: a deal this far from even fills it. */
export const FULL_BAR_POINTS = 40;

/** The most clubs the sheet leads with: the few that make sense, the rest behind the search. */
export const LEAD_CLUBS = 4;

/** Points round to a tenth. */
const TENTHS = 10;

/** The top needs a lead club's line names. */
const WHY_NEEDS = 2;

/** The member's gain as a share of the meter's half, -1 to 1: negative when the member gives more. */
export function balanceShare(balance: number): number {
	return Math.max(-1, Math.min(1, balance / FULL_BAR_POINTS));
}

/** The meter's words from the member's side: "You gain 13.2", "You give up 2.1", "Even". */
export function meterWords(balance: number): string {
	const figure = pointsFigure(Math.abs(balance));
	if (figure === pointsFigure(0)) return DRAFT.even;
	return balance > 0 ? DRAFT.youGain(figure) : DRAFT.youGiveUp(figure);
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

/** A club the sheet leads with, the line that says why, and the pick it would move from. */
export interface LeadClub {
	team: string;
	pick: number | null;
	why: string;
}

/** The clubs worth a call first. With the member on the clock, the clubs that want a prospect still
 * on the board there (the computer's own suitors, Lane 322), each once, its first want named. With
 * none, the next clubs to pick behind the member's turn, each with its top needs. */
export function leadClubs(
	suitors: readonly Suitor[],
	session: DraftSession,
	from: string
): LeadClub[] {
	if (suitors.length > 0) {
		const seen = new Set<string>();
		const wanting = suitors.flatMap((suitor) => {
			if (seen.has(suitor.team) || suitor.team === from) return [];
			seen.add(suitor.team);
			return [
				{
					team: suitor.team,
					pick: suitor.pick,
					why: DRAFT.suitorWhy(suitor.position, suitor.name)
				}
			];
		});
		return wanting.slice(0, LEAD_CLUBS);
	}
	const at = session.on_clock?.overall ?? 0;
	return partners(session, from)
		.filter((club) => club.next !== null && club.next > at)
		.slice(0, LEAD_CLUBS)
		.map((club) => ({
			team: club.team.team,
			pick: club.next,
			why: DRAFT.needsWhy(highNeeds(club.team))
		}));
}

/** A club's top high needs as a need reads: "a quarterback and an offensive tackle". */
function highNeeds(team: SessionTeam): string {
	return assetList(
		team.needs
			.filter((need) => need.level === 'high')
			.slice(0, WHY_NEEDS)
			.map((need) => POSITION_ARTICLE[need.position])
	);
}

/** The club the sheet opens on: the first club leading, else the nearest club picking after the
 * pick on the clock, else the first partner. */
export function defaultPartner(
	session: DraftSession,
	from: string,
	lead: readonly LeadClub[] = []
): string | null {
	const [first] = lead;
	if (first) return first.team;
	const at = session.on_clock?.overall ?? 0;
	const behind = upcoming(session).find((pick) => pick.overall > at && pick.team !== from);
	return behind?.team ?? partners(session, from)[0]?.team.team ?? null;
}

/** The clubs a search finds, by name or code, nearest pick first. */
export function findPartners(list: readonly Partner[], query: string): Partner[] {
	const words = query.trim().toLowerCase();
	if (words === '') return [...list];
	return list.filter(
		(club) =>
			club.team.team.toLowerCase().includes(words) ||
			DRAFT.partnerPick(club.team.team, null).toLowerCase().includes(words)
	);
}

/** Every asset's points, keyed by the club holding it and the asset. */
export type Values = ReadonlyMap<string, number>;

const valueKey = (team: string, asset: Asset): string => `${team}|${assetKey(asset)}`;

/** The preview's values as a map. */
export function valueMap(values: readonly AssetValue[]): Values {
	return new Map(values.map((value) => [valueKey(value.team, value.asset), value.points]));
}

/** An asset's points for the club holding it, null before the preview has read it. */
export function valueOf(values: Values, team: string, asset: Asset): number | null {
	return values.get(valueKey(team, asset)) ?? null;
}

/** The points a side of the offer carries: the member's give side or the other club's get side. */
export function sideTotal(values: Values, offer: Offer, side: Side): number {
	const team = side === 'give' ? offer.from_team : offer.with_team;
	return offer[side].reduce((sum, asset) => sum + (valueOf(values, team, asset) ?? 0), 0);
}

/** The most points any of a list's assets carries, null when none is read. */
export function bestValue(values: Values, team: string, assets: readonly Asset[]): number | null {
	const read = assets
		.map((asset) => valueOf(values, team, asset))
		.filter((value): value is number => value !== null);
	return read.length === 0 ? null : Math.max(...read);
}

/** Points with one decimal and no plus sign, for a row or a side's total: 13.2, -2.1, 0.0. */
export function pointsFigure(value: number): string {
	return (Math.round(value * TENTHS) / TENTHS || 0).toFixed(1);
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
