/** For tests only: a stand-in for the NFL mock draft API (contracts §3) driven by the shared fixture
 * pack (shared/fixtures/nfl-draft/pack-small.json), so the unit tests and the room's Playwright run
 * need no live API. It answers every route in the contract's shapes with simple rules of its own:
 * the computer takes the best-ranked prospect at a high need among the next five, a partner takes a
 * trade that gains it a point in the even read, a declined offer gets a counter that adds the
 * member's next asset, and the grades are fixed figures. Recorded answers from Lane 313 stage B
 * replace it once they land (shared/fixtures/nfl-draft/api/). Never imported by a page. */
import { readFileSync } from 'node:fs';
import type {
	Asset,
	DraftOrder,
	DraftSession,
	DraftStep,
	Grades,
	NeedLevel,
	Offer,
	Position,
	Reason,
	SessionCreate,
	SessionTeam,
	TradeAnswer,
	TradePreview
} from '#lib/nfldraft/types.ts';

/** The pack's fields the stand-in reads. */
export interface FixturePack {
	version: string;
	draft_year: number;
	fallbacks: DraftOrder['fallbacks'];
	order: { final: boolean; picks: DraftOrder['picks'] };
	future_picks: {
		season: number;
		round: number;
		original_team: string;
		owner_team: string;
		surplus_by_season: number[];
	}[];
	slot_value: { overall: number; surplus_by_season: number[] }[];
	teams: {
		team: string;
		need: Partial<Record<Position, number>>;
		cap: { season: number; space: number }[];
	}[];
	prospects: {
		prospect_id: string;
		name: string;
		position: Position;
		school: string;
		board_rank: number;
	}[];
}

export const FIXTURE_PACK_URL = new URL(
	'../../../../shared/fixtures/nfl-draft/pack-small.json',
	import.meta.url
);

export function readFixturePack(): FixturePack {
	return JSON.parse(readFileSync(FIXTURE_PACK_URL, 'utf8')) as FixturePack;
}

export const FAKE_SESSION_ID = '00000000-0000-4000-8000-000000000314';
const FAKE_OFFER_ID = 'offer-1';
/** A need multiplier at or over this is high, at or over the medium line medium, under 1 low. */
const HIGH_NEED = 1.3;
const MEDIUM_NEED = 1.1;
/** How far down the board a computer club looks for a high need. */
const LOOK_DOWN = 5;
/** The seasons a pick's value counts in the even read. */
const VALUE_SEASONS = 3;
/** The even read a partner needs before it says yes. */
const PARTNER_MARGIN = 1;
/** A later pick with no value in the pack. */
const UNPRICED = 2;

/** An answer the stand-in refuses, with the status the API would send. */
export class FakeRefusal extends Error {
	readonly status: number;
	readonly code: string;

	constructor(status: number, code: string, message: string) {
		super(message);
		this.status = status;
		this.code = code;
	}
}

const CONFLICT = 409;
const NOT_FOUND = 404;

function levelOf(multiplier: number): NeedLevel | null {
	if (multiplier >= HIGH_NEED) return 'high';
	if (multiplier >= MEDIUM_NEED) return 'medium';
	if (multiplier < 1) return 'low';
	return null;
}

const keyOf = (asset: Asset): string =>
	asset.kind === 'player'
		? `player:${asset.player_id ?? ''}`
		: `${String(asset.season)}:${String(asset.round)}:${asset.original_team ?? ''}:${String(asset.comp_seq ?? 0)}`;

const sum = (values: readonly number[]): number => values.reduce((a, b) => a + b, 0);

export class FakeNflDraft {
	private readonly pack: FixturePack;
	private session: DraftSession | null = null;
	private offered = false;
	private readonly counters = new Set<string>();
	private readonly trades: Offer[] = [];

	constructor(pack: FixturePack = readFixturePack()) {
		this.pack = pack;
	}

	order(): DraftOrder {
		return {
			version: this.pack.version,
			draft_year: this.pack.draft_year,
			final: this.pack.order.final,
			fallbacks: this.pack.fallbacks,
			picks: this.pack.order.picks
		};
	}

	create(body: SessionCreate): DraftSession {
		const members = body.teams === 'all' ? this.pack.teams.map((t) => t.team) : body.teams;
		const teams: SessionTeam[] = this.pack.teams.map((team) => ({
			team: team.team,
			cap_space: team.cap[0]?.space ?? 0,
			needs: Object.entries(team.need).flatMap(([position, multiplier]) => {
				const level = levelOf(multiplier);
				return level ? [{ position: position as Position, level }] : [];
			}),
			picks: this.picksOf(team.team, body.rounds)
		}));
		this.session = {
			id: FAKE_SESSION_ID,
			pack_version: this.pack.version,
			draft_year: this.pack.draft_year,
			member_teams: members,
			rounds: body.rounds,
			on_clock: null,
			picks: [],
			pending_offers: [],
			teams,
			board: [...this.pack.prospects].sort((a, b) => a.board_rank - b.board_rank),
			done: false
		};
		this.settleClock();
		return this.current();
	}

	read(id: string): DraftSession {
		if (id !== FAKE_SESSION_ID) throw new FakeRefusal(NOT_FOUND, 'not_found', 'No such draft.');
		return this.current();
	}

	advance(until: 'member' | 'next'): DraftStep {
		const events: DraftStep['events'] = [];
		const session = this.live();
		while (session.on_clock && !session.on_clock.is_member) {
			const team = session.on_clock.team;
			const prospect = this.computerChoice(team);
			events.push({ kind: 'pick', overall: session.on_clock.overall, team, prospect_id: prospect });
			this.take(prospect, 'pick');
			if (until === 'next') break;
		}
		if (session.on_clock?.is_member && !this.offered) this.offerUp(events);
		return { events, session: this.current() };
	}

	pick(prospectId: string): DraftStep {
		const session = this.live();
		if (!session.on_clock?.is_member) {
			throw new FakeRefusal(CONFLICT, 'conflict', 'It is not your pick.');
		}
		if (!session.board.some((p) => p.prospect_id === prospectId)) {
			throw new FakeRefusal(CONFLICT, 'conflict', 'That prospect is taken.');
		}
		const overall = session.on_clock.overall;
		const team = session.on_clock.team;
		this.take(prospectId, 'pick');
		session.pending_offers = [];
		return {
			events: [{ kind: 'pick', overall, team, prospect_id: prospectId }],
			session: this.current()
		};
	}

	preview(offer: Offer): TradePreview {
		const problems = this.ownership(offer);
		return {
			legal: problems.length === 0,
			problems,
			neutral_balance: this.balance(offer)
		};
	}

	propose(offer: Offer): TradeAnswer {
		const problems = this.ownership(offer);
		if (problems.length > 0) {
			return { accepted: false, reasons: problems, counter: null, session: this.current() };
		}
		const partnerGain = -this.balance(offer);
		if (this.counters.has(this.canonical(offer)) || partnerGain >= PARTNER_MARGIN) {
			this.swap(offer);
			return {
				accepted: true,
				reasons: [
					{
						code: 'frame_gain',
						text: 'The deal comes out ahead in its own read.',
						team: offer.with_team,
						amount: partnerGain
					}
				],
				counter: null,
				session: this.current()
			};
		}
		const counter = this.counterTo(offer);
		if (counter) this.counters.add(this.canonical(counter));
		return {
			accepted: false,
			reasons: [
				{
					code: 'value_short',
					text: 'It values what it gives more than this package in its own read.',
					team: offer.with_team,
					amount: partnerGain
				}
			],
			counter,
			session: this.current()
		};
	}

	answerOffer(offerId: string, accept: boolean): { session: DraftSession } {
		const session = this.live();
		const pending = session.pending_offers.find((p) => p.offer_id === offerId);
		if (!pending) throw new FakeRefusal(NOT_FOUND, 'not_found', 'That offer is gone.');
		session.pending_offers = session.pending_offers.filter((p) => p.offer_id !== offerId);
		if (accept) this.swap(pending.offer);
		return { session: this.current() };
	}

	grades(): Grades {
		const session = this.current();
		return {
			teams: session.member_teams.map((team) => ({
				team,
				letter: 'B+',
				percentile: 78,
				picks: session.picks
					.filter((pick) => pick.team === team)
					.map((pick) => ({
						overall: pick.overall,
						prospect_id: pick.prospect_id,
						value_vs_slot: 4.1,
						need_fit: 'high',
						letter: 'A'
					})),
				trades: this.trades
					.filter((offer) => offer.from_team === team || offer.with_team === team)
					.map((offer) => ({ offer, frame_gain: 5.1, neutral_gain: 1.8, letter: 'A-' })),
				roster_value_change: 14.2,
				cap_change: -5_600_000,
				parts: { picks: 9.8, trades: 5.1, cap: -0.7 }
			}))
		};
	}

	/** The session itself, for the stand-in's own changes. */
	private live(): DraftSession {
		if (!this.session) throw new FakeRefusal(NOT_FOUND, 'not_found', 'No such draft.');
		return this.session;
	}

	/** A copy of the session, for an answer: what a caller does with it never reaches the stand-in. */
	private current(): DraftSession {
		return structuredClone(this.live());
	}

	private picksOf(team: string, rounds: number): Asset[] {
		const year = this.pack.draft_year;
		const now = this.pack.order.picks
			.filter((p) => p.owner_team === team && p.round <= rounds)
			.map((p) => ({
				kind: 'pick' as const,
				season: year,
				round: p.round,
				original_team: p.original_team,
				comp_seq: 0
			}));
		const later = this.pack.future_picks
			.filter((p) => p.owner_team === team)
			.map((p) => ({
				kind: 'pick' as const,
				season: p.season,
				round: p.round,
				original_team: p.original_team,
				comp_seq: 0
			}));
		return [...now, ...later];
	}

	private holderOf(overall: number): string | null {
		const session = this.session;
		const pick = this.pack.order.picks.find((p) => p.overall === overall);
		if (!session || !pick) return null;
		const owner = session.teams.find((team) =>
			team.picks.some(
				(a) =>
					a.season === this.pack.draft_year &&
					a.round === pick.round &&
					a.original_team === pick.original_team
			)
		);
		return owner?.team ?? null;
	}

	private settleClock(): void {
		const session = this.session;
		if (!session) return;
		const made = new Set(session.picks.map((p) => p.overall));
		const next = this.pack.order.picks.find(
			(p) => p.round <= session.rounds && !made.has(p.overall)
		);
		if (!next) {
			session.on_clock = null;
			session.done = true;
			return;
		}
		const team = this.holderOf(next.overall) ?? next.owner_team;
		session.on_clock = {
			overall: next.overall,
			team,
			is_member: session.member_teams.includes(team)
		};
	}

	private computerChoice(team: string): string {
		const session = this.current();
		const needs = session.teams.find((t) => t.team === team)?.needs ?? [];
		const high = new Set(needs.filter((n) => n.level === 'high').map((n) => n.position));
		const top = session.board.slice(0, LOOK_DOWN);
		const choice = top.find((p) => high.has(p.position)) ?? top[0];
		if (!choice) throw new Error('The board is empty.');
		return choice.prospect_id;
	}

	private take(prospectId: string, via: 'pick' | 'trade'): void {
		const session = this.session;
		if (!session?.on_clock) return;
		const { overall, team } = session.on_clock;
		const pick = this.pack.order.picks.find((p) => p.overall === overall);
		session.picks.push({ overall, team, prospect_id: prospectId, via });
		session.board = session.board.filter((p) => p.prospect_id !== prospectId);
		session.teams = session.teams.map((t) =>
			t.team === team
				? {
						...t,
						picks: t.picks.filter(
							(a) =>
								!(
									a.season === this.pack.draft_year &&
									a.round === pick?.round &&
									a.original_team === pick?.original_team
								)
						)
					}
				: t
		);
		this.settleClock();
	}

	/** The first time the member is on the clock, the next club after them offers to move up. */
	private offerUp(events: DraftStep['events']): void {
		const session = this.session;
		const clock = session?.on_clock;
		if (!session || !clock) return;
		const member = session.teams.find((t) => t.team === clock.team);
		const after = this.pack.order.picks.find(
			(p) =>
				p.overall > clock.overall && !session.member_teams.includes(this.holderOf(p.overall) ?? '')
		);
		const partner = after
			? session.teams.find((t) => t.team === this.holderOf(after.overall))
			: undefined;
		const onClock = member?.picks[0];
		if (!partner || !onClock) return;
		const offer: Offer = {
			from_team: partner.team,
			with_team: clock.team,
			give: partner.picks.filter((a) => a.season === this.pack.draft_year),
			get: [onClock]
		};
		this.offered = true;
		session.pending_offers = [
			{
				offer_id: FAKE_OFFER_ID,
				offer,
				reasons: [
					{
						code: 'frame_gain',
						text: 'Its top prospect is likely gone before its own pick.',
						team: partner.team,
						amount: null
					}
				]
			}
		];
		events.push({ kind: 'offer', team: partner.team, offer_id: FAKE_OFFER_ID });
	}

	private ownership(offer: Offer): Reason[] {
		const session = this.current();
		const holds = (team: string, asset: Asset): boolean =>
			session.teams.find((t) => t.team === team)?.picks.some((a) => keyOf(a) === keyOf(asset)) ??
			false;
		const problems: Reason[] = [];
		for (const asset of offer.give) {
			if (!holds(offer.from_team, asset)) {
				problems.push({
					code: 'not_owned',
					text: 'One of these is not yours to send.',
					team: offer.from_team,
					amount: null
				});
			}
		}
		for (const asset of offer.get) {
			if (!holds(offer.with_team, asset)) {
				problems.push({
					code: 'not_owned',
					text: 'One of these is not theirs to send.',
					team: offer.with_team,
					amount: null
				});
			}
		}
		return problems;
	}

	private valueOf(asset: Asset): number {
		if (asset.kind !== 'pick') return UNPRICED;
		if (asset.season === this.pack.draft_year) {
			const pick = this.pack.order.picks.find(
				(p) => p.round === asset.round && p.original_team === asset.original_team
			);
			const slot = this.pack.slot_value.find((s) => s.overall === pick?.overall);
			return slot ? sum(slot.surplus_by_season.slice(0, VALUE_SEASONS)) : UNPRICED;
		}
		const later = this.pack.future_picks.find(
			(p) =>
				p.season === asset.season &&
				p.round === asset.round &&
				p.original_team === asset.original_team
		);
		return later ? sum(later.surplus_by_season.slice(0, VALUE_SEASONS + 1)) : UNPRICED;
	}

	/** The points the member's club gains in the even read. */
	private balance(offer: Offer): number {
		const value = (assets: readonly Asset[]): number => sum(assets.map((a) => this.valueOf(a)));
		return Math.round((value(offer.get) - value(offer.give)) * 10) / 10;
	}

	private canonical(offer: Offer): string {
		const side = (assets: readonly Asset[]): string => assets.map(keyOf).sort().join(',');
		return `${offer.from_team}>${offer.with_team}|${side(offer.give)}|${side(offer.get)}`;
	}

	private counterTo(offer: Offer): Offer | null {
		const session = this.current();
		const sent = new Set(offer.give.map(keyOf));
		const more = session.teams
			.find((t) => t.team === offer.from_team)
			?.picks.find((a) => !sent.has(keyOf(a)) && a.season !== this.pack.draft_year);
		return more ? { ...offer, give: [...offer.give, more] } : null;
	}

	private swap(offer: Offer): void {
		const session = this.session;
		if (!session) return;
		const give = new Set(offer.give.map(keyOf));
		const get = new Set(offer.get.map(keyOf));
		session.teams = session.teams.map((t) => {
			if (t.team === offer.from_team) {
				return { ...t, picks: [...t.picks.filter((a) => !give.has(keyOf(a))), ...offer.get] };
			}
			if (t.team === offer.with_team) {
				return { ...t, picks: [...t.picks.filter((a) => !get.has(keyOf(a))), ...offer.give] };
			}
			return t;
		});
		this.trades.push(offer);
		this.settleClock();
	}
}
