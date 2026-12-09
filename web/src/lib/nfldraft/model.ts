/** The NFL mock draft's reads of the API's answers: which overall pick an asset is, who holds each
 * pick still to come, the member's next turn, an offer built one asset at a time. Pure functions of
 * the answers, so the room, the trade sheet and the results draw from one place and the tests read
 * them without a browser. */
import type {
	Asset,
	DraftOrder,
	DraftSession,
	NeedLevel,
	Offer,
	Position,
	SessionTeam
} from './types.ts';

/** The rounds a draft can run (contracts §3: rounds 1..7). */
export const MIN_ROUNDS = 1;
export const MAX_ROUNDS = 7;
/** How the computer's picks arrive: all at once up to the member's turn, or one at a time. */
export const SPEEDS = ['instant', 'paced'] as const;

/** One key per asset, the same for the same pick or player wherever it appears. */
export function assetKey(asset: Asset): string {
	if (asset.kind === 'player') return `player:${asset.player_id ?? ''}`;
	return `pick:${String(asset.season)}:${String(asset.round)}:${asset.original_team ?? ''}:${String(asset.comp_seq ?? 0)}`;
}

/** The overall pick an asset of the session's draft names, or null for a later year's pick or a
 * player. An answer's asset carries its overall; an asset without one (an offer's, a counter's) is
 * found in the session's pinned order: the club's picks in the round by overall, its regular pick
 * first and its compensatory picks after, in the order the comp_seq counts them. */
export function overallOf(asset: Asset, session: DraftSession): number | null {
	if (asset.kind !== 'pick' || asset.season !== session.draft_year) return null;
	if (asset.overall !== undefined) return asset.overall;
	const sameRound = session.order
		.filter((pick) => pick.round === asset.round && pick.original_team === asset.original_team)
		.map((pick) => pick.overall)
		.sort((a, b) => a - b);
	return sameRound[asset.comp_seq ?? 0] ?? null;
}

/** Who holds each overall pick of the session's draft now: the session's teams, whose picks the
 * trades in the session have already moved. */
export function holders(session: DraftSession): ReadonlyMap<number, string> {
	const held = new Map<number, string>();
	for (const team of session.teams) {
		for (const asset of team.picks) {
			const overall = overallOf(asset, session);
			if (overall !== null) held.set(overall, team.team);
		}
	}
	return held;
}

/** A pick still to be made: its place, and the club holding it now. */
export interface UpcomingPick {
	overall: number;
	round: number;
	team: string;
	/** The club it came from, when it changed hands (in the order or in this session). */
	from: string | null;
}

/** The picks not yet made, in the session's pinned order, each with its holder. */
export function upcoming(session: DraftSession): UpcomingPick[] {
	const made = new Set(session.picks.map((pick) => pick.overall));
	const held = holders(session);
	return session.order
		.filter((pick) => pick.round <= session.rounds && !made.has(pick.overall))
		.map((pick) => {
			const team = held.get(pick.overall) ?? pick.owner_team;
			return {
				overall: pick.overall,
				round: pick.round,
				team,
				from: team === pick.original_team ? null : pick.original_team
			};
		});
}

/** The member's next pick after the one on the clock, or null with none left. */
export function memberNext(session: DraftSession): UpcomingPick | null {
	const now = session.on_clock?.overall ?? 0;
	const mine = new Set(session.member_teams);
	return upcoming(session).find((pick) => pick.overall > now && mine.has(pick.team)) ?? null;
}

/** The round of an overall pick in the session's pinned order. */
export function roundOf(overall: number, session: DraftSession): number | null {
	return session.order.find((pick) => pick.overall === overall)?.round ?? null;
}

/** A club's need at a position, or null where the club names none (a need of 1.0, absent). */
export function needAt(team: SessionTeam | undefined, position: Position): NeedLevel | null {
	return team?.needs.find((need) => need.position === position)?.level ?? null;
}

/** The team the member acts for now: the one on the clock when it is theirs, else their first. */
export function actingTeam(session: DraftSession): string {
	const clock = session.on_clock;
	if (clock?.is_member) return clock.team;
	const [first] = session.member_teams;
	if (first === undefined) throw new Error('A draft session runs no team for the member.');
	return first;
}

/** The two sides of an offer the sheet builds: what the member's team sends and what it gets. */
export type Side = 'give' | 'get';

/** An empty offer between the member's team and another. */
export function emptyOffer(fromTeam: string, withTeam: string): Offer {
	return { from_team: fromTeam, with_team: withTeam, give: [], get: [] };
}

/** The offer with an asset added to a side, or taken off it when it is already there. */
export function toggleAsset(offer: Offer, side: Side, asset: Asset): Offer {
	const key = assetKey(asset);
	const current = offer[side];
	const next = current.some((held) => assetKey(held) === key)
		? current.filter((held) => assetKey(held) !== key)
		: [...current, asset];
	return { ...offer, [side]: next };
}

/** Whether an offer has something on both sides, the least a trade is. */
export function offerReady(offer: Offer): boolean {
	return offer.give.length > 0 && offer.get.length > 0;
}

/** Whether the offer holds an asset on a side. */
export function holds(offer: Offer, side: Side, asset: Asset): boolean {
	const key = assetKey(asset);
	return offer[side].some((held) => assetKey(held) === key);
}

/** A pack version, <draft_year>-<YYYYMMDDTHHMMZ>, as the instant it was built, or null when the
 * version does not carry one. */
export function versionInstant(version: string): Date | null {
	const match = /^\d{4}-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})Z$/.exec(version);
	if (!match) return null;
	const [, year, month, day, hour, minute] = match;
	return new Date(`${year ?? ''}-${month ?? ''}-${day ?? ''}T${hour ?? ''}:${minute ?? ''}:00Z`);
}

/** The seconds left on the member's clock, never below zero: the clock started at `startedAt`. */
export function clockLeft(startedAt: number, now: number, seconds: number): number {
	return Math.max(0, seconds - Math.floor((now - startedAt) / 1000));
}

/** A club in the order and the picks it holds there, in order. */
export interface OrderTeam {
	team: string;
	picks: number[];
}

/** Every club holding a pick in the first `rounds` rounds, by its first pick. */
export function orderTeams(order: DraftOrder, rounds: number = MAX_ROUNDS): OrderTeam[] {
	const byTeam = new Map<string, number[]>();
	for (const pick of order.picks) {
		if (pick.round > rounds) continue;
		byTeam.set(pick.owner_team, [...(byTeam.get(pick.owner_team) ?? []), pick.overall]);
	}
	return [...byTeam].map(([team, picks]) => ({ team, picks }));
}

/** The most rounds the order runs, never past the draft's seven. */
export function orderRounds(order: DraftOrder): number {
	return Math.min(MAX_ROUNDS, Math.max(MIN_ROUNDS, ...order.picks.map((pick) => pick.round)));
}

/** The member's clock as m:ss. */
export function clockWords(seconds: number): string {
	const minutes = Math.floor(seconds / 60);
	return `${String(minutes)}:${String(seconds % 60).padStart(2, '0')}`;
}
