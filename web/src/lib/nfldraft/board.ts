/** The board's filters: every prospect, the member's needs, or one position. */
import type { Position, Prospect, SessionTeam } from './types.ts';

/** The positions in the one order every list uses (contracts, positions). */
export const POSITIONS: readonly Position[] = [
	'QB',
	'RB',
	'WR',
	'TE',
	'OT',
	'IOL',
	'EDGE',
	'IDL',
	'LB',
	'CB',
	'S',
	'K',
	'P',
	'LS'
];

/** The positions the board's legend spells out: the codes a TV viewer does not read at a glance
 * (QB, RB, WR, TE, K and P they do). */
export const LEGEND_POSITIONS: readonly Position[] = [
	'OT',
	'IOL',
	'EDGE',
	'IDL',
	'LB',
	'CB',
	'S',
	'LS'
];

export type BoardFilter = 'all' | 'needs' | Position;

/** The board under a filter, best rank first as the API sends it. "Top needs" keeps the positions
 * the team names a high need (Lane 323: a medium need read as "my needs" to no one). */
export function filterBoard(
	board: readonly Prospect[],
	team: SessionTeam | undefined,
	filter: BoardFilter
): readonly Prospect[] {
	if (filter === 'all') return board;
	if (filter === 'needs') {
		const wanted = new Set(
			(team?.needs ?? []).filter((need) => need.level === 'high').map((need) => need.position)
		);
		return board.filter((prospect) => wanted.has(prospect.position));
	}
	return board.filter((prospect) => prospect.position === filter);
}
