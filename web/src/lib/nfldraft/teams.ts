/** The NFL's 32 clubs by nflverse's current codes (the draft pack's and the API's), named by place in
 * plain text: no logo, no mark (spec 2026-12-09 §3). The two clubs that share a place carry their
 * nickname so the names stay distinct. */
export const TEAM_NAMES: Readonly<Record<string, string>> = {
	ARI: 'Arizona',
	ATL: 'Atlanta',
	BAL: 'Baltimore',
	BUF: 'Buffalo',
	CAR: 'Carolina',
	CHI: 'Chicago',
	CIN: 'Cincinnati',
	CLE: 'Cleveland',
	DAL: 'Dallas',
	DEN: 'Denver',
	DET: 'Detroit',
	GB: 'Green Bay',
	HOU: 'Houston',
	IND: 'Indianapolis',
	JAX: 'Jacksonville',
	KC: 'Kansas City',
	LA: 'Los Angeles Rams',
	LAC: 'Los Angeles Chargers',
	LV: 'Las Vegas',
	MIA: 'Miami',
	MIN: 'Minnesota',
	NE: 'New England',
	NO: 'New Orleans',
	NYG: 'New York Giants',
	NYJ: 'New York Jets',
	PHI: 'Philadelphia',
	PIT: 'Pittsburgh',
	SEA: 'Seattle',
	SF: 'San Francisco',
	TB: 'Tampa Bay',
	TEN: 'Tennessee',
	WAS: 'Washington'
};

/** A club's name in words; a code the table does not hold prints as itself, never blank. */
export function teamName(code: string): string {
	return TEAM_NAMES[code] ?? code;
}
