/** Every word the NFL mock draft prints, and the figures it prints in words: one file the copy guard
 * reads (words.test.ts), so no screen says a banned word, an em dash or a semicolon. Team names come
 * from teams.ts. Points are the pack's unit: 1 point is $1M of on-field value (contracts, units). */
import { overallOf } from './model.ts';
import { teamName } from './teams.ts';
import type { Asset, DraftSession, NeedLevel } from './types.ts';

const MILLION = 1_000_000;
const ONE_DECIMAL = 1;

export const DRAFT = {
	section: 'NFL mock draft',
	setupTitle: 'Pick your teams',
	orderLink: 'The order',
	orderTitle: 'The draft order',
	start: 'Start the draft',
	starting: 'Starting',
	rounds: 'Rounds',
	speed: 'The other teams pick',
	speedInstant: 'At once',
	speedPaced: 'One at a time',
	allTeams: (count: number) => `All ${String(count)}`,
	teamsCount: 'Teams',
	asOf: 'Order as of',
	orderState: 'Order',
	final: 'Final',
	notFinal: 'Not final',
	pickNone: 'Pick at least one team.',
	setupBasis:
		"The order is this season's standings with the league's tiebreaks, and every traded pick.",
	onClock: 'On the clock',
	pick: 'Pick',
	round: 'Round',
	yourNext: 'Your next',
	clock: 'Clock',
	clockOff: 'Clock off',
	clockOn: 'Clock on',
	trade: 'Trade',
	board: 'Board',
	left: (count: number) => `${String(count)} left`,
	all: 'All',
	yourNeeds: 'Your needs',
	rank: 'Rank',
	prospect: 'Prospect',
	position: 'Pos',
	school: 'School',
	need: 'Need',
	draft: 'Draft',
	boardBasis: (team: string) =>
		`Rank is the consensus board of public big boards. Need is ${teamName(team)}'s, from its roster over the next three seasons.`,
	capSpace: (season: number) => `Cap space, ${String(season)}`,
	picks: 'Picks',
	needs: 'Needs',
	soFar: 'The draft so far',
	ofPicks: (made: number, total: number) => `${String(made)} of ${String(total)}`,
	theirTurn: 'The other teams are picking',
	offerFrom: (team: string, overall: number | null) =>
		overall === null
			? `${teamName(team)} wants to trade`
			: `${teamName(team)} wants to move up to ${String(overall)}`,
	offerOpen: 'An offer, open until you pick',
	youSend: 'You send',
	youGet: 'You get',
	takeIt: 'Take it',
	noThanks: 'No thanks',
	tradeWith: (team: string) => `${teamName(team)} and`,
	sends: (team: string) => `${teamName(team)} sends`,
	asset: 'Asset',
	legal: 'Legal',
	yes: 'Yes',
	no: 'No',
	evenRead: (team: string) => `Even read, to ${teamName(team)}`,
	pickBothSides: 'Tick something on each side to read the trade.',
	send: (team: string) => `Send to ${teamName(team)}`,
	backToBoard: 'Back to the board',
	tradeBasis: (team: string, other: string) =>
		`The even read is the points ${teamName(team)} gains with no team's needs or timeline, 1 point for $1M of on-field value. ${teamName(other)} answers in its own read only when you send.`,
	saysYes: (team: string) => `${teamName(team)} says yes`,
	saysNo: (team: string) => `${teamName(team)} says no`,
	counterLead: (team: string) => `${teamName(team)} would take this instead.`,
	takeCounter: 'Send their terms',
	players: 'Players, $M',
	deadIfTraded: 'Dead if traded',
	age: (years: number) => `age ${String(Math.floor(years))}`,
	draftedHere: 'Drafted in this mock',
	rosterLoading: 'Reading the roster',
	rosterFailed: (team: string) =>
		`${teamName(team)}'s roster did not load. Its picks can still move.`,
	rosterBasis: (draftYear: number) =>
		`Cap hits by season in $M, top 51. Dead if traded is the signing bonus still to count, and it lands on the sending club's ${String(draftYear)} cap the moment he moves.`,
	results: 'Results',
	copyLink: 'Copy the link',
	copied: 'Copied',
	betterThan: 'Better than, of 200 drafts',
	rosterValue: 'Roster value',
	partPicks: 'Picks',
	partTrades: 'Trades',
	partCap: 'Cap',
	capSpaceChange: 'Cap space',
	gradeBasis: (team: string) =>
		`The letter is where this draft sits among 200 drafts the computer ran for ${teamName(team)} from the same order. Values are points over three seasons, 1 point for $1M of on-field value.`,
	vsSlot: 'Vs slot',
	grade: 'Grade',
	trades: 'Trades',
	with: 'With',
	sent: 'Sent',
	got: 'Got',
	ownRead: 'Own read',
	neutral: 'Neutral',
	noTrades: 'No trades.',
	gradesWaiting: 'The grades are being worked out.',
	finishing: 'The other teams are finishing the draft',
	team: 'Team',
	from: 'From',
	tiebreak: 'Tiebreak',
	comp: 'Comp',
	fallbacks: 'Running on a fallback',
	startOne: 'Start a draft',
	unnamed: 'A player',
	previewFailed: 'We could not read this trade. Tick a box again to retry.',
	wentWrong: 'Something went wrong. Try again.',
	firstPick: 'First pick',
	retry: 'Try again',
	loading: 'Loading the draft'
} as const;

/** What went wrong, in the API's own sentence when it sent one. */
export function problemWords(error: unknown): string {
	return error instanceof Error && error.message !== '' ? error.message : DRAFT.wentWrong;
}

/** A need level as a word. */
export const NEED_WORDS: Readonly<Record<NeedLevel, string>> = {
	high: 'High',
	medium: 'Medium',
	low: 'Low'
};

/** Dollars as millions with one decimal: $81.0M, -$3.0M. */
export function money(dollars: number): string {
	return `${dollars < 0 ? '-' : ''}$${millions(Math.abs(dollars))}M`;
}

/** Dollars as a bare count of millions with one decimal, for a column headed in $M: 15.0. */
export function millions(dollars: number): string {
	return (dollars / MILLION).toFixed(ONE_DECIMAL);
}

/** Points with their sign and one decimal: +1.8, -2.1, 0.0. */
export function points(value: number): string {
	const fixed = Math.abs(value).toFixed(ONE_DECIMAL);
	if (fixed === (0).toFixed(ONE_DECIMAL)) return fixed;
	return `${value < 0 ? '-' : '+'}${fixed}`;
}

/** Whether a figure reads as a gain, a loss or neither, for its colour. */
export function tone(value: number): 'gain' | 'loss' | null {
	if (value > 0) return 'gain';
	if (value < 0) return 'loss';
	return null;
}

/** An asset in words: "Pick 6" for one of this draft with its place known, "2028 round 2" for a
 * later one (with the club it came from when that is not the holder), a player by name. */
export function assetWords(
	asset: Asset,
	session: DraftSession,
	holder: string,
	playerName: (id: string) => string
): string {
	if (asset.kind === 'player') return playerName(asset.player_id ?? '');
	const overall = overallOf(asset, session);
	if (overall !== null) return `Pick ${String(overall)}`;
	const via =
		asset.original_team && asset.original_team !== holder
			? `, from ${teamName(asset.original_team)}`
			: '';
	return `${String(asset.season)} round ${String(asset.round)}${via}`;
}

/** What an asset is under its name: "2027 round 1, from Dallas" for this draft's picks. */
export function assetNote(asset: Asset, session: DraftSession, holder: string): string {
	if (overallOf(asset, session) === null) return '';
	const via =
		asset.original_team && asset.original_team !== holder
			? `, from ${teamName(asset.original_team)}`
			: '';
	const comp = (asset.comp_seq ?? 0) > 0 ? ', compensatory' : '';
	return `${String(asset.season)} round ${String(asset.round)}${comp}${via}`;
}

/** A list of assets in words, joined with commas and a final "and". */
export function assetList(words: readonly string[]): string {
	if (words.length <= 1) return words.join('');
	return `${words.slice(0, -1).join(', ')} and ${words.at(-1) ?? ''}`;
}
