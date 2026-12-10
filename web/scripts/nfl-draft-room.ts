// The NFL mock draft room, end to end against the engine's recorded answers (Lane 313,
// shared/fixtures/nfl-draft/api/): no live API. The built site's calls to the API origin are answered
// in the browser context by a Replay of the recording (src/lib/testing/nfl-draft-recorded.ts), so
// the run drafts the recorded session: Tennessee and Chicago, two rounds, one pick at a time.
// One run per theme and width (1280 and 390, light and dark), each asserting:
//   the mock setup carries the draft's door (the build's flag on);
//   the order page shows as of, not final, and the pack's fallback label;
//   setup starts a draft for Tennessee and Chicago;
//   the room's bug names Tennessee, and New York's offer waits above the board;
//   no thanks, Enter drafts the top prospect, the computer runs to pick 6 and Chicago;
//   the draft so far names the picks from the session's own picks;
//   the trade sheet draws both rosters with cap hits under the session's seasons and the bonus
//   that turns dead, reads legality and the even read live, the answer only on send, a decline
//   brings a counter, and sending the counter closes the sheet;
//   picks 6, 9, 14 and 15 land the results, with every pick named and the trade in words;
//   no page says a banned word, an em dash, a semicolon or an underscore (a raw code), and none
//   scrolls sideways.
// Shots land in screenshots/nfl-draft/. With the site built against the replay's origin and the
// Worker served on a private port:
//   PUBLIC_RUN_BASE_URL=../shared/fixtures/build-run PUBLIC_API_URL=http://localhost:8714 \
//     PUBLIC_NFL_DRAFT=on npm run build
//   npx wrangler dev .svelte-kit/cloudflare/_worker.js --port 4714
//   node scripts/nfl-draft-room.ts [web origin] [out dir]
import { mkdir } from 'node:fs/promises';
import { chromium, type BrowserContext, type Page, type Route } from 'playwright';
import { BANNED_WORDS } from '../src/lib/format/copy-guard.ts';
import { TEAM_NAMES } from '../src/lib/nfldraft/teams.ts';
import { DRAFT, millions, tiebreakWords } from '../src/lib/nfldraft/words.ts';
import { Replay, readRecorded } from '../src/lib/testing/nfl-draft-recorded.ts';
import { THEME_STORAGE_KEY } from '../src/lib/ui/theme.ts';

const web = process.argv[2] ?? 'http://localhost:4714';
const out = new URL(process.argv[3] ?? '../screenshots/nfl-draft/', import.meta.url);
const API_ORIGIN = new URL(process.env.API_ORIGIN ?? 'http://localhost:8714').origin;
const THEMES = ['light', 'dark'] as const;
const WIDTHS = [1280, 390] as const;
const PHONE = 390;
const HEIGHT = 900;
const READY_MS = 20_000;
const NO_CONTENT = 204;
const RECORDED = readRecorded();
/** The member's turns in the recorded draft after the trade: Chicago, Tennessee, Chicago twice. */
const MEMBER_TURNS = ['6', '9', '14', '15'] as const;
/** Rafael Ashdown's signing bonus still to count, the dead money if Chicago moves him. */
const ASHDOWN_BONUS = 18_000_000;

const failures: string[] = [];

function check(where: string, ok: boolean, what: string): void {
	if (!ok) failures.push(`${where}: ${what}`);
}

const CORS = { 'access-control-allow-origin': web, 'access-control-allow-credentials': 'true' };

/** Answers the API's NFL draft routes from the replay, in the recorded envelope. */
async function answer(replay: Replay, route: Route): Promise<void> {
	const request = route.request();
	if (request.method() === 'OPTIONS') {
		await route.fulfill({
			status: NO_CONTENT,
			headers: {
				...CORS,
				'access-control-allow-headers': 'content-type, accept, x-csrf-token, x-anon-csrf-token',
				'access-control-allow-methods': 'GET, POST'
			}
		});
		return;
	}
	const path = new URL(request.url()).pathname;
	const body: unknown = request.postDataJSON() ?? null;
	const { status, envelope } = replay.answer(request.method(), path, body);
	await route.fulfill({
		status,
		contentType: 'application/json',
		headers: CORS,
		body: JSON.stringify(envelope)
	});
}

/** The page's words: no banned word, no em dash, no semicolon; and no sideways scroll. */
async function guard(page: Page, where: string): Promise<void> {
	// Club names are plain text the draft must print (Las Vegas holds a betting word): read around them.
	const text = Object.values(TEAM_NAMES).reduce(
		(words, name) => words.replaceAll(name, ''),
		await page.locator('div.main').first().innerText()
	);
	check(
		where,
		!BANNED_WORDS.test(text),
		`a banned word in "${BANNED_WORDS.exec(text)?.[0] ?? ''}"`
	);
	check(where, !/—|;/u.test(text), 'an em dash or a semicolon');
	check(
		where,
		!text.includes('_'),
		`a raw code with an underscore in "${/\S*_\S*/u.exec(text)?.[0] ?? ''}"`
	);
	const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
	check(where, over <= 0, `scrolls sideways by ${String(over)} px`);
}

/** Waits until the bug's lit cell, the pick on the clock, reads `overall`. */
async function clockAt(page: Page, overall: string): Promise<void> {
	await page
		.locator('.bug .lit .v')
		.filter({ hasText: new RegExp(`^${overall}$`) })
		.waitFor({ timeout: READY_MS });
}

async function shot(page: Page, name: string): Promise<void> {
	await page.evaluate(() => document.fonts.ready);
	await page.screenshot({ path: new URL(name, out).pathname, fullPage: true });
}

async function context(theme: string, width: number): Promise<BrowserContext> {
	const ctx = await browser.newContext({
		viewport: { width, height: HEIGHT },
		colorScheme: 'light'
	});
	await ctx.addInitScript(
		([key, mode]) => {
			localStorage.setItem(key, mode);
		},
		[THEME_STORAGE_KEY, theme] as const
	);
	const replay = new Replay(RECORDED);
	await ctx.route(`${API_ORIGIN}/nfl-draft/**`, (route) => answer(replay, route));
	return ctx;
}

async function door(page: Page, tag: string): Promise<void> {
	await page.goto(`${web}/mock/new`);
	const link = page.getByRole('link', { name: DRAFT.section });
	await link
		.first()
		.waitFor({ timeout: READY_MS })
		.catch(() => undefined);
	check(`door ${tag}`, (await link.count()) > 0, 'the mock setup links the NFL mock draft');
}

async function orderPage(page: Page, tag: string): Promise<void> {
	await page.goto(`${web}/nfl-draft/order`);
	await page.getByText(DRAFT.notFinal).first().waitFor({ timeout: READY_MS });
	check(
		`order ${tag}`,
		(await page.getByText('Long snapper values').count()) > 0,
		'the fallback label'
	);
	check(`order ${tag}`, (await page.getByText('Dec 9').count()) > 0, 'the as of day');
	check(
		`order ${tag}`,
		(await page.getByText(tiebreakWords('strength_of_schedule')).count()) > 0,
		'a round one tiebreak in words'
	);
	await guard(page, `order ${tag}`);
	await shot(page, `order-${tag}.png`);
}

async function setup(page: Page, tag: string): Promise<void> {
	await page.goto(`${web}/nfl-draft`);
	await page.getByLabel('Tennessee', { exact: true }).check({ timeout: READY_MS });
	await page.getByLabel('Chicago', { exact: true }).check();
	await page.getByRole('button', { name: DRAFT.speedPaced }).click();
	await guard(page, `setup ${tag}`);
	await shot(page, `setup-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.start }).click();
	await page.waitForURL(/\/nfl-draft\/[0-9a-f-]+\?pace=paced$/, { timeout: READY_MS });
}

async function opening(page: Page, tag: string, width: number): Promise<void> {
	const bug = page.locator('.bug');
	await bug.waitFor({ timeout: READY_MS });
	check(`room ${tag}`, /tennessee/iu.test(await bug.innerText()), 'the bug names Tennessee');
	await page.getByText(DRAFT.offerOpen).waitFor({ timeout: READY_MS });
	check(
		`room ${tag}`,
		(await page.getByText(DRAFT.offerFrom('NYG', 1)).count()) > 0,
		"New York's offer to move up to 1"
	);
	await guard(page, `room ${tag}`);
	await shot(page, `room-${tag}.png`);
	check(
		`room ${tag}`,
		(await page.getByRole('button', { name: DRAFT.clockOff }).count()) > 0,
		'the clock control says what it does'
	);
	check(`room ${tag}`, (await page.getByText('PPR').count()) === 0, 'no fantasy scoring switch');
	await page.getByRole('button', { name: DRAFT.noThanks }).click();
	await page.getByText(DRAFT.offerOpen).waitFor({ state: 'detached', timeout: READY_MS });
	await page.locator('table.board .name').first().click();
	await page.getByRole('dialog').waitFor({ timeout: READY_MS });
	check(
		`room ${tag}`,
		(await page.getByRole('dialog').getByText(DRAFT.consensus).count()) > 0,
		'a prospect tap opens his shelf'
	);
	await shot(page, `room-shelf-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.close }).click();
	await page.locator('body').press('Enter');
	await clockAt(page, '6');
	if (width === PHONE) await page.getByRole('button', { name: DRAFT.soFar }).click();
	check(
		`room ${tag}`,
		await page.locator('.stream').getByText('Trent Abernathy').isVisible(),
		"the draft so far names pick 1 from the session's picks"
	);
	await shot(page, `room-stream-${tag}.png`);
	if (width === PHONE) await page.getByRole('button', { name: DRAFT.board, exact: true }).click();
}

async function trade(page: Page, tag: string, width: number): Promise<void> {
	await page.getByRole('button', { name: DRAFT.trade, exact: true }).click();
	await page.getByRole('button', { name: /^Dallas, No\. / }).click();
	const chicago = page.getByRole('region', { name: DRAFT.sends('CHI') });
	const dallas = page.getByRole('region', { name: DRAFT.sends('DAL') });
	// Picks only by default: the later years and the players open on a tap (Lane 323).
	await chicago.getByText(/^Players \(/u).click({ timeout: READY_MS });
	await chicago.getByText('Rafael Ashdown').waitFor({ timeout: READY_MS });
	await dallas.getByText(/^Players \(/u).waitFor({ timeout: READY_MS });
	await chicago.getByText(/^Future picks \(/u).click();
	await dallas.getByText(/^Future picks \(/u).click();
	check(
		`trade ${tag}`,
		(await chicago.getByText(DRAFT.deadMeans).count()) === 1,
		'the dead if traded column says what it means in its header'
	);
	check(
		`trade ${tag}`,
		(await chicago.getByText(millions(ASHDOWN_BONUS), { exact: true }).count()) > 0,
		"Ashdown's bonus that would turn dead"
	);
	const lastSeason = chicago.getByRole('columnheader', { name: '2031', exact: true });
	check(
		`trade ${tag}`,
		width === PHONE ? !(await lastSeason.isVisible()) : await lastSeason.isVisible(),
		"the session's last season labels a column from the desk width up"
	);
	await chicago.getByLabel('2028 round 2', { exact: true }).check();
	await dallas.getByLabel('2028 round 1', { exact: true }).check();
	await page.getByText(DRAFT.yes, { exact: true }).waitFor({ timeout: READY_MS });
	check(`trade ${tag}`, (await page.getByText('+10.8').count()) > 0, 'the value to everyone, live');
	check(
		`trade ${tag}`,
		await page.getByRole('button', { name: DRAFT.send('DAL') }).isVisible(),
		'Send is pinned in view'
	);
	check(
		`trade ${tag}`,
		(await page.getByText(DRAFT.saysNo('DAL')).count()) === 0,
		'no verdict before send'
	);
	await guard(page, `trade ${tag}`);
	await shot(page, `trade-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.send('DAL') }).click();
	await page.getByText(DRAFT.saysNo('DAL')).first().waitFor({ timeout: READY_MS });
	check(
		`trade ${tag}`,
		(await page.getByText('Dallas wants 13.3 more points of value').count()) > 0,
		'the reasons come with the answer'
	);
	await guard(page, `trade answer ${tag}`);
	await shot(page, `trade-answer-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.takeCounter }).click();
	await page.locator('table.board').waitFor({ timeout: READY_MS });
	await page
		.locator('p.done')
		.getByText(/^Done\. You now have /u)
		.waitFor({ timeout: READY_MS });
	await shot(page, `room-after-trade-${tag}.png`);
}

async function finish(page: Page, tag: string): Promise<void> {
	for (const overall of MEMBER_TURNS) {
		await clockAt(page, overall);
		await page
			.locator('table.board .lead button:not([disabled])')
			.first()
			.waitFor({ timeout: READY_MS });
		await page.locator('body').press('Enter');
	}
	await page.waitForURL(/\/results$/, { timeout: READY_MS });
	// Tennessee's first pick in the recorded grades (Lane 313's realistic baseline re-recorded them).
	await page.getByText('Trent Abernathy').first().waitFor({ timeout: READY_MS });
	check(
		`results ${tag}`,
		(await page.getByText(DRAFT.unnamed).count()) === 0,
		'every pick is named'
	);
	check(
		`results ${tag}`,
		(await page.getByText('2028 round 2 and 2029 round 2').count()) > 0,
		"Chicago's trade in words"
	);
	check(
		`results ${tag}`,
		(await page.getByRole('region', { name: DRAFT.allPicks }).locator('tbody tr').count()) > 0,
		'the whole draft, every pick'
	);
	check(
		`results ${tag}`,
		(await page.getByText(/^\d+% of 200 drafts$/u).count()) > 0,
		'better than reads in order'
	);
	await guard(page, `results ${tag}`);
	await shot(page, `results-${tag}.png`);
}

async function run(theme: string, width: number): Promise<void> {
	const tag = `${theme}-${String(width)}`;
	const ctx = await context(theme, width);
	const page = await ctx.newPage();
	await door(page, tag);
	await orderPage(page, tag);
	await setup(page, tag);
	await opening(page, tag, width);
	await trade(page, tag, width);
	await finish(page, tag);
	await ctx.close();
}

await mkdir(out, { recursive: true });
const browser = await chromium.launch();
for (const theme of THEMES) for (const width of WIDTHS) await run(theme, width);
await browser.close();
for (const failure of failures) process.stderr.write(`FAIL ${failure}\n`);
process.stdout.write(failures.length === 0 ? 'nfl-draft room: every check passed\n' : '');
if (failures.length > 0) process.exitCode = 1;
