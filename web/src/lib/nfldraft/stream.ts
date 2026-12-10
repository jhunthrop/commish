/** The pick stream (Lane 323): the computer's picks playing into the draft so far on every speed,
 * each tagged a reach or a steal by its board rank against the pick, and the board ranks the room
 * has seen kept for the picks the board no longer holds. Pure, so the room, the results and the
 * tests read one rule. */
import { upcoming } from './model.ts';
import type { DraftSession, Prospect, SessionPick, SessionTeam } from './types.ts';

/** The pause between picks as they play in on "Instant": fast, but each one seen. */
export const STREAM_STEP_MS = 100;

/** The spots a pick must sit from its board rank before the stream calls it a reach or a steal. */
export const TAG_SPOTS = 5;

/** The top needs the clock bar and the team card name. */
export const TOP_NEEDS = 3;

export type PickTagKind = 'reach' | 'steal';

export interface PickTag {
	kind: PickTagKind;
	/** The spots between the board rank and the pick. */
	spots: number;
}

/** A pick against its board rank: a reach when taken TAG_SPOTS or more before his rank, a steal
 * when taken that far after it, nothing in between or with no rank known. */
export function pickTag(boardRank: number | undefined, overall: number): PickTag | null {
	if (boardRank === undefined) return null;
	const spots = boardRank - overall;
	if (spots >= TAG_SPOTS) return { kind: 'reach', spots };
	if (-spots >= TAG_SPOTS) return { kind: 'steal', spots: -spots };
	return null;
}

/** The board ranks seen so far with a board's added: a drafted prospect leaves the board, so the
 * room keeps every rank it has read. */
export function rememberRanks(
	known: ReadonlyMap<string, number>,
	board: readonly Prospect[]
): ReadonlyMap<string, number> {
	const unseen = board.filter((prospect) => !known.has(prospect.prospect_id));
	if (unseen.length === 0) return known;
	return new Map([
		...known,
		...unseen.map((prospect) => [prospect.prospect_id, prospect.board_rank] as const)
	]);
}

/** The storage key the room keeps a session's ranks under, read again by its results. */
export function ranksKey(sessionId: string): string {
	return `nfl-draft-ranks:${sessionId}`;
}

/** Ranks as stored text, and back; text that is not a list of [id, rank] pairs reads as none. */
export function ranksText(ranks: ReadonlyMap<string, number>): string {
	return JSON.stringify([...ranks]);
}

export function readRanks(text: string | null): ReadonlyMap<string, number> {
	if (text === null) return new Map();
	try {
		const parsed: unknown = JSON.parse(text);
		if (!Array.isArray(parsed)) return new Map();
		const pairs = parsed.filter(
			(pair): pair is [string, number] =>
				Array.isArray(pair) && typeof pair[0] === 'string' && typeof pair[1] === 'number'
		);
		return new Map(pairs);
	} catch {
		return new Map();
	}
}

/** The picks shown while the stream plays in: the first `shown`, all of them once it lands. */
export function shownPicks(picks: readonly SessionPick[], shown: number): readonly SessionPick[] {
	return shown >= picks.length ? picks : picks.slice(0, Math.max(0, shown));
}

/** The pick the clock bar names while the stream plays: the next pick not yet shown, else the one
 * on the clock. */
export function streamClock(
	session: DraftSession,
	shown: number
): { overall: number; team: string } | null {
	const next = session.picks[shown];
	if (next) return { overall: next.overall, team: next.team };
	return session.on_clock
		? { overall: session.on_clock.overall, team: session.on_clock.team }
		: null;
}

/** One row of the draft so far: a pick shown with its player, or a pick still to come (or still
 * playing in) with the club that makes it. */
export interface StreamRow {
	overall: number;
	team: string;
	/** The club the pick came from when it changed hands, for a pick still to come. */
	from: string | null;
	pick: SessionPick | null;
}

/** The draft so far as the stream shows it: the first `shown` picks with their players, every
 * other pick of the session's rounds still to come, in order. */
export function streamRows(session: DraftSession, shown: number): StreamRow[] {
	const visible = shownPicks(session.picks, shown);
	const made = visible.map((pick) => ({
		overall: pick.overall,
		team: pick.team,
		from: null,
		pick
	}));
	const playing = session.picks
		.slice(visible.length)
		.map((pick) => ({ overall: pick.overall, team: pick.team, from: null, pick: null }));
	const coming = upcoming(session).map((pick) => ({
		overall: pick.overall,
		team: pick.team,
		from: pick.from,
		pick: null
	}));
	return [...made, ...playing, ...coming];
}

/** A club's top needs: its high needs, highest first, at most TOP_NEEDS. */
export function topNeeds(team: SessionTeam | undefined, count: number = TOP_NEEDS): string[] {
	return (team?.needs ?? [])
		.filter((need) => need.level === 'high')
		.slice(0, count)
		.map((need) => need.position);
}
