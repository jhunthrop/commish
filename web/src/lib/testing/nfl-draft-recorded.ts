/** The NFL mock draft's recorded API answers (shared/fixtures/nfl-draft/api/, written by the Go
 * engine's recording test, Lane 313): the unit tests read single answers, and the room's Playwright
 * run replays them through a Replay. Never imported by a page. */
import { readFileSync } from 'node:fs';
import type {
	DraftOrder,
	DraftSession,
	DraftStep,
	TeamSheet,
	TradePreview
} from '#lib/nfldraft/types.ts';

export const RECORDED_DIR = new URL('../../../../shared/fixtures/nfl-draft/api/', import.meta.url);

/** One recorded call, as index.json lists them, in the order they were made. */
export interface RecordedCall {
	file: string;
	method: string;
	path: string;
	body?: unknown;
	signed_in: boolean;
	status: number;
}

/** A recorded answer's envelope. */
export interface Envelope {
	ok: boolean;
	data: unknown;
	error: unknown;
	request_id: string;
}

/** A recorded call with the answer it got. */
export interface RecordedAnswer extends RecordedCall {
	envelope: Envelope;
}

const OK_FLOOR = 200;
const OK_CEILING = 300;
const NOT_FOUND = 404;

function readJson(file: string): unknown {
	return JSON.parse(readFileSync(new URL(file, RECORDED_DIR), 'utf8'));
}

/** Every recorded call with its answer, in index.json's order. */
export function readRecorded(): RecordedAnswer[] {
	const index = readJson('index.json') as RecordedCall[];
	return index.map((call) => ({ ...call, envelope: readJson(call.file) as Envelope }));
}

function dataOf(file: string): unknown {
	return (readJson(file) as Envelope).data;
}

/** A recorded answer's data, each the generated type the recording test checked it against. */
export const recorded = {
	session: (file: string) => dataOf(file) as DraftSession,
	step: (file: string) => dataOf(file) as DraftStep,
	order: (file: string) => dataOf(file) as DraftOrder,
	sheet: (file: string) => dataOf(file) as TeamSheet,
	preview: (file: string) => dataOf(file) as TradePreview
};

/** The session a recorded answer carries: a session itself, or a step or answer holding one. */
export function sessionIn(data: unknown): DraftSession | null {
	if (typeof data !== 'object' || data === null) return null;
	if ('order' in data && 'board' in data) return data as DraftSession;
	if ('session' in data) return sessionIn(data.session);
	return null;
}

/** A value with every object's keys sorted, so two bodies compare by content, not key order. */
function canonical(value: unknown): unknown {
	if (Array.isArray(value)) return value.map(canonical);
	if (typeof value !== 'object' || value === null) return value;
	return Object.fromEntries(
		Object.entries(value)
			.sort(([a], [b]) => a.localeCompare(b))
			.map(([key, inner]) => [key, canonical(inner)])
	);
}

function sameJson(a: unknown, b: unknown): boolean {
	return JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
}

/** The routes a call matches by its body alone (Lane 325): the trade preview, with or without fill.
 * Another offer's recorded read would be a wrong answer, so an offer never recorded answers the last
 * read served there. */
const READS_BY_BODY = /\/trades\/preview(\?|$)/u;

const isOk = (call: RecordedCall): boolean => call.status >= OK_FLOOR && call.status < OK_CEILING;

/** What the replay answers a call with. */
export interface Replayed {
	status: number;
	envelope: Envelope;
}

/** Plays the recorded draft back to a browser. A preview takes the success recorded for its offer
 * (READS_BY_BODY). Any other call takes the first unserved success recorded for its method, path and
 * body; failing that, the next unserved success for its method and path (the
 * room sends its own picks and advances, which need not match the recording's bodies); failing
 * that, the last one served there again. A read of the session answers the latest session served,
 * so a reload lands where the draft is. A route never recorded as a success answers its recorded
 * failure, or a 404. */
export class Replay {
	private readonly calls: readonly RecordedAnswer[];
	private readonly served = new Set<number>();
	private readonly lastAt = new Map<string, number>();
	private latest: DraftSession | null = null;

	constructor(calls: readonly RecordedAnswer[] = readRecorded()) {
		this.calls = calls;
	}

	answer(method: string, path: string, body: unknown): Replayed {
		const route = `${method} ${path}`;
		const isSessionRead = method === 'GET' && /^\/nfl-draft\/sessions\/[^/]+$/.test(path);
		if (isSessionRead && this.latest) return this.ok(this.latest);
		const at = this.pick(method, path, body) ?? this.lastAt.get(route);
		if (at === undefined) return this.failure(method, path);
		const call = this.calls[at];
		if (call === undefined) return this.failure(method, path);
		this.served.add(at);
		this.lastAt.set(route, at);
		this.latest = sessionIn(call.envelope.data) ?? this.latest;
		return { status: call.status, envelope: call.envelope };
	}

	private pick(method: string, path: string, body: unknown): number | undefined {
		if (READS_BY_BODY.test(path)) {
			// A preview is a read: the recording's answer for this very offer, as often as it is asked.
			const at = this.calls.findIndex(
				(call) =>
					isOk(call) &&
					call.method === method &&
					call.path === path &&
					sameJson(call.body ?? null, body)
			);
			return at < 0 ? undefined : at;
		}
		const open = this.calls
			.map((call, at) => ({ call, at }))
			.filter(
				({ call, at }) =>
					!this.served.has(at) && isOk(call) && call.method === method && call.path === path
			);
		const exact = open.find(({ call }) => sameJson(call.body ?? null, body));
		return (exact ?? open[0])?.at;
	}

	private ok(data: unknown): Replayed {
		return { status: OK_FLOOR, envelope: { ok: true, data, error: null, request_id: 'replay' } };
	}

	private failure(method: string, path: string): Replayed {
		const recorded = this.calls.find((call) => call.method === method && call.path === path);
		if (recorded) return { status: recorded.status, envelope: recorded.envelope };
		const error = { code: 'not_found', message: `Nothing recorded for ${method} ${path}` };
		return {
			status: NOT_FOUND,
			envelope: { ok: false, data: null, error, request_id: 'replay' }
		};
	}
}
