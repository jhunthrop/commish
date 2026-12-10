/** Every word the NFL mock draft prints, and the figures it prints in words: one file the copy guard
 * reads (words.test.ts), so no screen says a banned word, an em dash or a semicolon. Team names come
 * from teams.ts. Points are the pack's unit: 1 point is $1M of on-field value (contracts, units). */
import { overallOf } from './model.ts';
import { teamName } from './teams.ts';
import type { Asset, DraftSession, NeedLevel, Outlook, Position } from './types.ts';

const MILLION = 1_000_000;
const ONE_DECIMAL = 1;
const PERCENT = 100;

export const DRAFT = {
	section: 'NFL mock draft',
	setupTitle: 'Pick your teams',
	orderLink: 'The order',
	orderTitle: 'The draft order',
	start: 'Start the draft',
	starting: 'Starting',
	setupLead: "Pick the team you run. You make its picks, the computer makes everyone else's.",
	rounds: 'How many rounds',
	speed: 'Speed',
	speedInstant: 'Instant',
	speedPaced: 'Watch each pick',
	selectAll: 'Select all teams',
	clearAll: 'Clear all teams',
	teamsPicked: (count: number) => `${String(count)} ${count === 1 ? 'team' : 'teams'}`,
	teamsCount: 'Teams',
	asOf: 'Order as of',
	orderState: 'Order',
	final: 'Final',
	notFinal: 'Not final',
	pickNone: 'Pick at least one team.',
	notFinalWhy:
		'Not final means games are still to be played, so the order can still change before the draft.',
	setupBasis:
		"The order is this season's standings with the league's tiebreaks, and every traded pick.",
	onClock: 'On the clock',
	pick: 'Pick',
	round: 'Round',
	yourNext: 'Your next',
	yourNextPick: (overall: number) => `Your next pick: ${String(overall)}`,
	teamNeeds: (team: string, positions: string) => `${teamName(team)} need: ${positions}`,
	clock: 'Clock',
	clockOff: 'Turn clock off',
	clockOn: 'Turn clock on',
	trade: 'Trade',
	board: 'Board',
	left: (count: number) => `${String(count)} left`,
	all: 'All',
	yourNeeds: 'Top needs',
	rank: 'Rank',
	prospect: 'Prospect',
	position: 'Pos',
	school: 'School',
	need: 'Need',
	draft: 'Draft',
	boardBasis: (team: string) =>
		`Rank is the consensus board of public big boards. Need is ${possessive(teamName(team))}, from its roster over the next three seasons.`,
	capSpace: (season: number) => `Cap space, ${String(season)}`,
	capSpaceMeans: 'What the team can still spend this season',
	roomAfterResigns: (season: number) => `Room after re-signs, ${String(season)}`,
	contracts: (team: string) => `${teamName(team)} contracts`,
	inMillions: '$M',
	season: 'Season',
	space: 'Space',
	resigns: 'Re-signs',
	roomAfter: 'Room after re-signs',
	contractsEnding: 'Contracts ending',
	freeAgentsToBe: 'Free agents to be',
	chanceToResign: 'Chance to re-sign',
	newSalary: 'New salary, $M',
	ends: (season: number) => `ends ${String(season)}`,
	contractsBasis:
		'Re-signs is each chance to re-sign times the new salary a year. Room after re-signs is the space left once they are paid.',
	contractsLoading: 'Reading the contracts',
	contractsFailed: (team: string) => `${possessive(teamName(team))} contracts did not load.`,
	picks: 'Picks',
	needs: 'Needs',
	soFar: 'The draft so far',
	ofPicks: (made: number, total: number) => `${String(made)} of ${String(total)}`,
	theirTurn: 'The other teams are picking',
	playing: (shown: number, total: number) =>
		`The other teams are picking: ${String(shown)} of ${String(total)} in`,
	skip: 'Skip',
	reach: (spots: number) => `Reach ${String(spots)}`,
	steal: (spots: number) => `Steal ${String(spots)}`,
	streamBasis: (spots: number) =>
		`Reach or steal is the board rank against the pick, shown at ${String(spots)} spots or more.`,
	player: 'Player',
	offerFrom: (team: string, overall: number | null) =>
		overall === null
			? `${teamName(team)} wants to trade`
			: `${teamName(team)} wants No. ${String(overall)}`,
	offerOpen: 'Open until you pick',
	offersLead: 'Offers for your pick',
	youSend: 'You send',
	youGet: 'You get',
	takeIt: 'Accept',
	noThanks: 'Decline',
	tradeWith: (team: string) => `${teamName(team)} trades`,
	tradeFrom: (overall: number) => `Trade from No. ${String(overall)}`,
	tradeDown: 'Trade down',
	offersFor: (count: number, overall: number | null) =>
		`${String(count)} ${count === 1 ? 'offer' : 'offers'}${overall === null ? '' : ` for No. ${String(overall)}`}`,
	partnerPick: (team: string, overall: number | null) =>
		overall === null ? teamName(team) : `${teamName(team)}, No. ${String(overall)}`,
	wantPick: (overall: number) => `Teams that want No. ${String(overall)}`,
	pickingNext: 'Teams picking next',
	suitorWhy: (position: Position, name: string) =>
		`Needs ${POSITION_ARTICLE[position]}, ${name} is on the board`,
	needsWhy: (needs: string) => (needs === '' ? 'No top need' : `Needs ${needs}`),
	noPicksLeft: 'No picks left in this draft',
	anotherTeam: 'Another team',
	findTeam: 'Find a team',
	noTeamFound: 'No team by that name',
	futurePicks: (count: number) => `Future picks (${String(count)})`,
	playersOf: (count: number) => `Players (${String(count)})`,
	topPick: (value: string) => `top pick ${value}`,
	topPlayer: (value: string) => `top player ${value}`,
	pointsHead: 'Points',
	tradeDone: (got: string, gave: string) => `Done. You now have ${got}. You gave up ${gave}.`,
	sends: (team: string) => `${teamName(team)} sends`,
	asset: 'Asset',
	pickBothSides: 'Tick something on each side to read the trade.',
	youGain: (value: string) => `You gain ${value}`,
	youGiveUp: (value: string) => `You give up ${value}`,
	even: 'Even',
	outlookOf: (team: string) => `${possessive(teamName(team))} answer`,
	makeItWork: 'Make it work',
	filling: 'Finding it',
	cannotFill: (team: string) => `Nothing from your side gets ${teamName(team)} to yes.`,
	filled: (team: string) => `Added the least ${teamName(team)} would take. Check it, then send.`,
	send: (team: string) => `Send to ${teamName(team)}`,
	backToBoard: 'Back to the board',
	tradeBasis: 'Points are on-field value, 1 point for $1M. Each team also weighs its own needs.',
	saysYes: (team: string) => `${teamName(team)} says yes`,
	saysNo: (team: string) => `${teamName(team)} says no`,
	counterLead: (team: string) => `${teamName(team)} would take this instead.`,
	takeCounter: 'Send their terms',
	players: 'Players, $M',
	deadIfTraded: 'Dead if traded',
	deadMeans: "bonus left, lands on the sender's cap",
	age: (years: number) => `age ${String(Math.floor(years))}`,
	draftedHere: 'Drafted in this mock',
	rosterLoading: 'Reading the roster',
	rosterFailed: (team: string) =>
		`${possessive(teamName(team))} roster did not load. Its picks can still move.`,
	rosterBasis: (draftYear: number) =>
		`Cap hits by season in $M, top 51. Dead if traded is the signing bonus still to count, and it lands on the sending club's ${String(draftYear)} cap the moment he moves.`,
	results: 'Results',
	copyLink: 'Copy the link',
	copied: 'Copied',
	betterThan: 'Better than',
	ofDrafts: (percentile: number, drafts: number) =>
		`${String(Math.round(percentile))}% of ${String(drafts)} drafts`,
	rosterValue: 'Roster value',
	partPicks: 'Picks',
	partTrades: 'Trades',
	partCap: 'Cap room gained',
	capAfter: 'Cap space after the draft',
	capSpaceChange: 'Change in cap space',
	gradeBasis: (team: string) =>
		`The letter measures each pick's value against its slot and the need it fills, with the trades and the cap room, against 200 drafts the computer ran for ${teamName(team)} from the same order. Values are points over three seasons, 1 point for $1M of on-field value.`,
	boardRank: 'Board rank',
	allPicks: 'All picks',
	allRounds: 'All rounds',
	roundN: (round: number) => `Round ${String(round)}`,
	vsSlot: 'Vs slot',
	grade: 'Grade',
	trades: 'Trades',
	with: 'With',
	sent: 'Sent',
	got: 'Got',
	ownRead: 'Value to your team',
	neutral: 'Value to everyone',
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
	loading: 'Loading the draft',
	shelfPosition: 'Position',
	consensus: 'Consensus board',
	forTeam: (team: string) => `For ${teamName(team)}`,
	draftHim: (name: string) => `Draft ${name}`,
	close: 'Close',
	tabs: 'The room',
	yourTeam: 'Your team',
	shown: (count: number, taken: number) => `${String(count)} shown, ${String(taken)} taken`
} as const;

/** A place in words: 1st, 2nd, 3rd, 11th, 22nd. */
export function ordinal(n: number): string {
	const tens = n % 100;
	const suffix =
		tens >= 11 && tens <= 13 ? 'th' : (({ 1: 'st', 2: 'nd', 3: 'rd' } as const)[n % 10] ?? 'th');
	return `${String(n)}${suffix}`;
}

/** What a prospect fills for a club: "Fills a high need at linebacker". */
export function needFillWords(level: NeedLevel | null, position: Position): string {
	return level === null
		? `No need named at ${POSITION_WORDS[position]}`
		: `Fills a ${NEED_WORDS[level].toLowerCase()} need at ${POSITION_WORDS[position]}`;
}

/** A name with its possessive: "Miami's", "Los Angeles Chargers'". */
export function possessive(name: string): string {
	return name.endsWith('s') ? `${name}'` : `${name}'s`;
}

/** Each position spelled out, lower case, for the shelf and the legend. */
export const POSITION_WORDS: Readonly<Record<Position, string>> = {
	QB: 'quarterback',
	RB: 'running back',
	WR: 'wide receiver',
	TE: 'tight end',
	OT: 'tackle',
	IOL: 'interior offensive line',
	EDGE: 'edge rusher',
	IDL: 'interior defensive line',
	LB: 'linebacker',
	CB: 'cornerback',
	S: 'safety',
	K: 'kicker',
	P: 'punter',
	LS: 'long snapper'
};

/** Each position with its article, as a need reads: "a quarterback", "an edge rusher" (the
 * engine's words, api/internal/nfldraft/words.go). */
export const POSITION_ARTICLE: Readonly<Record<Position, string>> = {
	QB: 'a quarterback',
	RB: 'a running back',
	WR: 'a wide receiver',
	TE: 'a tight end',
	OT: 'an offensive tackle',
	IOL: 'an interior lineman',
	EDGE: 'an edge rusher',
	IDL: 'a defensive tackle',
	LB: 'a linebacker',
	CB: 'a cornerback',
	S: 'a safety',
	K: 'a kicker',
	P: 'a punter',
	LS: 'a long snapper'
};

/** The positions a list shows, each code with its words, in one line: "EDGE edge rusher, IOL
 * interior offensive line". Codes that are a word already (QB) still read out. */
export function positionLegend(positions: readonly Position[]): string {
	return positions.map((position) => `${position} ${POSITION_WORDS[position]}`).join(', ');
}

/** Dollars of cap space for a tile: signed, a dash for none at all rather than $0.0M. */
export function capFigure(dollars: number): string {
	return Math.round(dollars / (MILLION / 10)) === 0 ? DASH : money(dollars);
}

/** The mark for a figure that is not there: a dash, never 0.0. */
export const DASH = '–';

/** What went wrong, in the API's own sentence when it sent one. */
export function problemWords(error: unknown): string {
	return error instanceof Error && error.message !== '' ? error.message : DRAFT.wentWrong;
}

/** The outlook bands the preview answers (contracts §3, Lane 325), in words. */
export const OUTLOOK_WORDS: Readonly<Record<Outlook, string>> = {
	likely_yes: 'Likely yes',
	close: 'Close',
	unlikely: 'Unlikely'
};

/** A need level as a word. */
export const NEED_WORDS: Readonly<Record<NeedLevel, string>> = {
	high: 'High',
	medium: 'Medium',
	low: 'Low'
};

/** The fallback piece the re-sign chances run on (contracts §1, Lane 318). */
export const RESIGN_PIECE = 'resign';

/** The re-sign fallback in the draft's own words: the pack's label says "odds", a word the site
 * never prints, so this piece reads in ours wherever a fallback is shown. */
const RESIGN_FALLBACK_WORDS =
	'Chances to re-sign use past rates by position, starting role and play this week.';

/** A fallback's words: the pack's label, or ours for a piece whose label we replace. */
export function fallbackWords(fallback: { piece: string; label: string }): string {
	return fallback.piece === RESIGN_PIECE ? RESIGN_FALLBACK_WORDS : fallback.label;
}

/** A chance from 0 to 1 as a whole percent: 0.61 reads 61%. */
export function percent(chance: number): string {
	return `${String(Math.round(chance * PERCENT))}%`;
}

/** Each tiebreak the order can name (research/draftsim/draft_order.py), in words. */
export const TIEBREAK_WORDS: Readonly<Record<string, string>> = {
	strength_of_schedule: 'Strength of schedule',
	head_to_head: 'Head to head',
	division_record: 'Division record',
	common_games: 'Common games',
	conference_record: 'Conference record',
	strength_of_victory: 'Strength of victory',
	coin: 'Coin toss'
};

/** A tiebreak in words: the table's, or a code it does not hold with its underscores read as spaces
 * and the first letter raised, so no code ever prints. */
export function tiebreakWords(code: string): string {
	const key = code
		.trim()
		.toLowerCase()
		.replaceAll(/[\s_]+/gu, '_');
	const known = TIEBREAK_WORDS[key];
	if (known) return known;
	const plain = key.replaceAll('_', ' ');
	return plain.charAt(0).toUpperCase() + plain.slice(1);
}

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

/** An asset in words: "No. 6" for one of this draft with its place known, "2028 round 2" for a
 * later one (with the club it came from when that is not the holder), a player by name. */
export function assetWords(
	asset: Asset,
	session: DraftSession,
	holder: string,
	playerName: (id: string) => string
): string {
	if (asset.kind === 'player') return playerName(asset.player_id ?? '');
	const overall = overallOf(asset, session);
	if (overall !== null) return `No. ${String(overall)}`;
	const via =
		asset.original_team && asset.original_team !== holder
			? `, from ${teamName(asset.original_team)}`
			: '';
	return `${String(asset.season)} round ${String(asset.round)}${via}`;
}

/** What a pick of this draft is beside its number: "round 2, from Dallas", the club named once and
 * only when the pick came from it. Empty for a later year's pick or a player. */
export function assetNote(asset: Asset, session: DraftSession, holder: string): string {
	if (overallOf(asset, session) === null) return '';
	const via =
		asset.original_team && asset.original_team !== holder
			? `, from ${teamName(asset.original_team)}`
			: '';
	const comp = (asset.comp_seq ?? 0) > 0 ? ', compensatory' : '';
	return `round ${String(asset.round)}${comp}${via}`;
}

/** A club's picks grouped by year, one line each: "2027: 4, 34, 65" for this draft by overall,
 * "2028: rounds 1, 2, 3 from Dallas" for a later year by round, the club named where it came from. */
export function picksByYear(
	picks: readonly Asset[],
	session: DraftSession,
	holder: string
): string[] {
	const seasons = [...new Set(picks.map((asset) => asset.season ?? session.draft_year))].sort();
	return seasons.map((season) => {
		const items = picks
			.filter((asset) => (asset.season ?? session.draft_year) === season)
			.map((asset) => {
				const overall = overallOf(asset, session);
				if (overall !== null) return { at: overall, words: String(overall) };
				const via =
					asset.original_team && asset.original_team !== holder
						? ` from ${teamName(asset.original_team)}`
						: '';
				return { at: asset.round ?? 0, words: `${String(asset.round ?? '')}${via}` };
			})
			.sort((a, b) => a.at - b.at)
			.map((item) => item.words);
		const lead = season === session.draft_year ? '' : items.length === 1 ? 'round ' : 'rounds ';
		return `${String(season)}: ${lead}${items.join(', ')}`;
	});
}

/** A list of assets in words, joined with commas and a final "and". */
export function assetList(words: readonly string[]): string {
	if (words.length <= 1) return words.join('');
	return `${words.slice(0, -1).join(', ')} and ${words.at(-1) ?? ''}`;
}
