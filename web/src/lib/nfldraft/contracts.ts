/** The team sheet's contracts (Lane 319): the cap by season with the room after the club's expected
 * re-signings, the deals that end inside the horizon, and the players whose deal already ended, each
 * with the chance the club re-signs him. Every figure is optional in the API, so a sheet from an
 * older answer draws as before. */
import type { Position, SeasonCap, TeamSheet } from './types.ts';
import { DRAFT } from './words.ts';

/** One player row of the contracts panel. */
export interface ContractRow {
	id: string;
	name: string;
	position: Position;
	/** Under the name: when the deal ends, or the free agent's age. */
	note: string;
	/** The last season of his deal, for a contract ending; absent for a free agent to be. */
	ends?: number;
	chance: number;
	apy: number;
}

/** A cap season with its re-sign figures, both present. */
export interface CapRow {
	season: number;
	space: number;
	resigns: number;
	room: number;
}

const byChance = (a: ContractRow, b: ContractRow): number => b.chance - a.chance;

/** The seasons whose expected re-signs the API sent; none from an answer without them. */
export function capRows(sheet: TeamSheet): CapRow[] {
	return sheet.cap.flatMap((cap: SeasonCap) =>
		cap.expected_resigns === undefined || cap.room_after_resigns === undefined
			? []
			: [
					{
						season: cap.season,
						space: cap.space,
						resigns: cap.expected_resigns,
						room: cap.room_after_resigns
					}
				]
	);
}

/** The players whose deal ends inside the horizon, soonest first, likeliest to stay first within a
 * season. */
export function endingContracts(sheet: TeamSheet): ContractRow[] {
	const rows = sheet.roster.flatMap((player) =>
		player.contract_ends === undefined ||
		player.resign_probability === undefined ||
		player.resign_expected_apy === undefined
			? []
			: [
					{
						id: player.player_id,
						name: player.name,
						position: player.position,
						note: DRAFT.ends(player.contract_ends),
						chance: player.resign_probability,
						apy: player.resign_expected_apy,
						ends: player.contract_ends
					}
				]
	);
	return rows.toSorted((a, b) => a.ends - b.ends || byChance(a, b));
}

/** The players whose deal ended before the draft, likeliest to stay first. */
export function freeAgentsToBe(sheet: TeamSheet): ContractRow[] {
	return (sheet.free_agents_to_be ?? [])
		.map((player) => ({
			id: player.player_id,
			name: player.name,
			position: player.position,
			note: DRAFT.age(player.age),
			chance: player.resign_probability,
			apy: player.resign_expected_apy
		}))
		.toSorted(byChance);
}
