/** The prospects a draft has shown, kept in the browser by session. The session's board lists only
 * the prospects still on it, so a name the room saw before his pick is kept here for the draft so
 * far and the results, across a reload. The store is passed in, so a test hands it a map. */
import type { Prospect } from './types.ts';

/** The browser's storage, or anything with its two calls. */
export interface NameStore {
	getItem(key: string): string | null;
	setItem(key: string, value: string): void;
}

/** A prospect as the draft so far and the results draw him. */
export type KnownProspect = Pick<Prospect, 'name' | 'position' | 'school' | 'board_rank'>;

const PREFIX = 'commish.nfl-draft.prospects.';

function isKnown(value: unknown): value is Record<string, KnownProspect> {
	return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** The prospects kept for a session, empty when none are (or what is kept does not parse). */
export function readKnown(store: NameStore, sessionId: string): Record<string, KnownProspect> {
	const raw = store.getItem(PREFIX + sessionId);
	if (raw === null) return {};
	try {
		const parsed: unknown = JSON.parse(raw);
		return isKnown(parsed) ? parsed : {};
	} catch {
		return {};
	}
}

/** The kept prospects with a board's added, written back; the merged set is returned. */
export function remember(
	store: NameStore,
	sessionId: string,
	board: readonly Prospect[]
): Record<string, KnownProspect> {
	const known = readKnown(store, sessionId);
	const merged: Record<string, KnownProspect> = { ...known };
	for (const { prospect_id, name, position, school, board_rank } of board) {
		merged[prospect_id] = { name, position, school, board_rank };
	}
	try {
		store.setItem(PREFIX + sessionId, JSON.stringify(merged));
	} catch {
		// A full or refused store keeps the names for this visit only: the page still draws them.
	}
	return merged;
}
