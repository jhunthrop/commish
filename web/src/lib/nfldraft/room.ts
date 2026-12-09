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
