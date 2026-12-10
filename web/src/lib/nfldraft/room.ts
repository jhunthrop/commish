/** The room's pace and clock: how the computer's picks arrive and how long the member's clock runs. */
import type { Speed } from './types.ts';

/** The member's clock for a pick, in seconds, while it is on. */
export const PICK_SECONDS = 180;
/** The pause between the computer's picks when they come one at a time. */
export const PACE_MS = 700;
/** How often the clock redraws. */
export const TICK_MS = 1000;
/** The room's search parameter for how the computer picks: ?pace=paced. */
export const PACE_PARAM = 'pace';

/** The speed a room URL names, instant unless it says paced. */
export function paceOf(value: string | null): Speed {
	return value === 'paced' ? 'paced' : 'instant';
}

/** Where the setup keeps the member's last rounds and speed. */
export const SETUP_KEY = 'nfl-draft-setup';

/** The setup's choices the member last made. */
export interface SetupChoice {
	rounds: number;
	speed: Speed;
}

/** The last choice as stored text, read back within the rounds this order runs: one round,
 * instant, when nothing usable is stored (Lane 323: a short first draft). */
export function readSetup(text: string | null, maxRounds: number): SetupChoice {
	const fallback: SetupChoice = { rounds: 1, speed: 'instant' };
	if (text === null) return fallback;
	try {
		const parsed: unknown = JSON.parse(text);
		if (typeof parsed !== 'object' || parsed === null) return fallback;
		const { rounds, speed } = parsed as Partial<Record<keyof SetupChoice, unknown>>;
		return {
			rounds:
				typeof rounds === 'number' && Number.isInteger(rounds) && rounds >= 1
					? Math.min(rounds, maxRounds)
					: fallback.rounds,
			speed: speed === 'paced' || speed === 'instant' ? speed : fallback.speed
		};
	} catch {
		return fallback;
	}
}

/** Whether a key press is the room's Enter: not typed into a field and not held with a modifier. */
export function isDraftKey(
	event: Pick<KeyboardEvent, 'key' | 'altKey' | 'ctrlKey' | 'metaKey' | 'shiftKey'>,
	typing: boolean
): boolean {
	return (
		event.key === 'Enter' &&
		!typing &&
		!event.altKey &&
		!event.ctrlKey &&
		!event.metaKey &&
		!event.shiftKey
	);
}
