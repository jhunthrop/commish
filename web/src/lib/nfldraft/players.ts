/** The players an offer, a counter or a grade names, by name: the session's own picks (an offer
 * names one drafted in the session as prospect:<prospect_id>) and the rosters of the team sheets
 * read (contracts §3). Pure, so the room, the trade sheet and the results share one reading. */
import { DRAFT } from './words.ts';
import type { Asset, Offer, SessionPick, TeamSheet } from './types.ts';

/** The prefix an offer puts before a prospect drafted in the session. */
export const PROSPECT_PLAYER = 'prospect:';

/** Every name the session's picks and the sheets know, by the id an offer names the player by. */
export function playerNames(
	picks: readonly SessionPick[],
	sheets: readonly TeamSheet[]
): ReadonlyMap<string, string> {
	const drafted = picks.map((pick) => [PROSPECT_PLAYER + pick.prospect_id, pick.name] as const);
	const rostered = sheets.flatMap((sheet) =>
		sheet.roster.map((player) => [player.player_id, player.name] as const)
	);
	return new Map([...drafted, ...rostered]);
}

/** A name for every player id, the plain words for one no sheet read names. */
export function namer(names: ReadonlyMap<string, string>): (id: string) => string {
	return (id) => names.get(id) ?? DRAFT.unnamed;
}

function namesPlayer(assets: readonly Asset[]): boolean {
	return assets.some((asset) => asset.kind === 'player');
}

/** The clubs whose sheets name the players in these offers: both clubs of each offer naming one. */
export function teamsNamingPlayers(offers: readonly Offer[]): string[] {
	const teams = offers
		.filter((offer) => namesPlayer(offer.give) || namesPlayer(offer.get))
		.flatMap((offer) => [offer.from_team, offer.with_team]);
	return [...new Set(teams)];
}
