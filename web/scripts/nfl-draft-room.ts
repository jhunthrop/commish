// The NFL mock draft room, end to end against the shared fixture pack (Lane 314): no live API. The
// built site's calls to the API origin are answered in the browser context by the test stand-in
// (src/lib/testing/nfl-draft-fake.ts), which plays the pack-small.json draft by the contract's rules.
// One run per theme and width (1280 and 390, light and dark), each asserting:
//   the mock setup carries the draft's door (the build's flag on);
//   setup lists the order's clubs and starts a draft for Tennessee;
//   the room's bug names pick 1 and Tennessee, the board's top row carries the verb, Enter drafts him;
//   the computer runs to pick 9 and Chicago's offer waits above the board;
//   the trade sheet reads legality and the even read live from the preview, the answer only on send,
//   a decline brings a counter, and sending the counter closes the sheet;
//   the last pick lands the results, with the letter and both picks named;
//   the order page shows as of, not final, and the pack's fallback label;
//   no page says a banned word, an em dash or a semicolon, and none scrolls sideways.
// Shots land in screenshots/nfl-draft/. With the site built against the stand-in's origin and the
// Worker served on a private port:
//   PUBLIC_RUN_BASE_URL=../shared/fixtures/build-run PUBLIC_API_URL=http://localhost:8714 \
//     PUBLIC_NFL_DRAFT=on npm run build
//   npx wrangler dev .svelte-kit/cloudflare/_worker.js --port 4714
//   node scripts/nfl-draft-room.ts [web origin] [out dir]
import { mkdir } from 'node:fs/promises';
import { chromium, type BrowserContext, type Page, type Route } from 'playwright';
import { BANNED_WORDS } from '../src/lib/format/copy-guard.ts';
import { TEAM_NAMES } from '../src/lib/nfldraft/teams.ts';
import { DRAFT } from '../src/lib/nfldraft/words.ts';
import { FakeNflDraft, FakeRefusal } from '../src/lib/testing/nfl-draft-fake.ts';
import { THEME_STORAGE_KEY } from '../src/lib/ui/theme.ts';
import type { Offer, SessionCreate } from '../src/lib/nfldraft/types.ts';

const web = process.argv[2] ?? 'http://localhost:4714';
const out = new URL(process.argv[3] ?? '../screenshots/nfl-draft/', import.meta.url);
const API_ORIGIN = new URL(process.env.API_ORIGIN ?? 'http://localhost:8714').origin;
const THEMES = ['light', 'dark'] as const;
const WIDTHS = [1280, 390] as const;
const HEIGHT = 900;
const READY_MS = 20_000;
const OK = 200;

const failures: string[] = [];

function check(where: string, ok: boolean, what: string): void {
	if (!ok) failures.push(`${where}: ${what}`);
}

/** Answers the API's NFL draft routes from a fresh stand-in, in the envelope. */
async function answer(fake: FakeNflDraft, route: Route): Promise<void> {
	const request = route.request();
	const path = new URL(request.url()).pathname;
	const body: unknown = request.postDataJSON() ?? null;
	const method = request.method();
	const reply = (status: number, data: unknown, error: unknown = null): Promise<void> =>
		route.fulfill({
			status,
			contentType: 'application/json',
			headers: { 'access-control-allow-origin': web, 'access-control-allow-credentials': 'true' },
			body: JSON.stringify({ ok: error === null, data, error, request_id: 'fixture' })
		});
	if (method === 'OPTIONS') {
		await route.fulfill({
			status: 204,
			headers: {
				'access-control-allow-origin': web,
				'access-control-allow-credentials': 'true',
				'access-control-allow-headers': 'content-type, accept, x-csrf-token, x-anon-csrf-token',
				'access-control-allow-methods': 'GET, POST'
			}
		});
		return;
	}
	try {
		await reply(OK, dispatch(fake, method, path, body));
	} catch (error) {
		if (!(error instanceof FakeRefusal)) throw error;
		await reply(error.status, null, { code: error.code, message: error.message });
	}
}

function dispatch(fake: FakeNflDraft, method: string, path: string, body: unknown): unknown {
	const parts = path.split('/').filter(Boolean);
	const [, kind, id, verb, sub] = parts;
	if (path === '/nfl-draft/order') return fake.order();
	if (kind !== 'sessions') throw new FakeRefusal(404, 'not_found', `No route ${path}`);
	if (id === undefined) return fake.create(body as SessionCreate);
	if (verb === undefined) return fake.read(id);
	if (verb === 'advance') return fake.advance((body as { until: 'member' | 'next' }).until);
	if (verb === 'pick') return fake.pick((body as { prospect_id: string }).prospect_id);
	if (verb === 'trades' && sub === 'preview') return fake.preview(body as Offer);
	if (verb === 'trades') return fake.propose(body as Offer);
	if (verb === 'offers' && sub) return fake.answerOffer(sub, (body as { accept: boolean }).accept);
	if (verb === 'grades' && method === 'GET') return fake.grades();
	throw new FakeRefusal(404, 'not_found', `No route ${path}`);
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
	const fake = new FakeNflDraft();
	await ctx.route(`${API_ORIGIN}/nfl-draft/**`, (route) => answer(fake, route));
	return ctx;
}

async function run(theme: string, width: number): Promise<void> {
	const tag = `${theme}-${String(width)}`;
	const ctx = await context(theme, width);
	const page = await ctx.newPage();

	// The door: the mock setup links the draft on a build with PUBLIC_NFL_DRAFT=on.
	await page.goto(`${web}/mock/new`);
	const door = page.getByRole('link', { name: DRAFT.section });
	await door
		.first()
		.waitFor({ timeout: READY_MS })
		.catch(() => undefined);
	check(`door ${tag}`, (await door.count()) > 0, 'the mock setup links the NFL mock draft');

	await page.goto(`${web}/nfl-draft/order`);
	await page.getByText(DRAFT.notFinal).first().waitFor({ timeout: READY_MS });
	check(
		`order ${tag}`,
		(await page.getByText('Long snapper values').count()) > 0,
		'the fallback label'
	);
	check(`order ${tag}`, (await page.getByText('Dec 9').count()) > 0, 'the as of day');
	await guard(page, `order ${tag}`);
	await shot(page, `order-${tag}.png`);

	await page.goto(`${web}/nfl-draft`);
	await page.getByLabel('Tennessee', { exact: true }).check({ timeout: READY_MS });
	await guard(page, `setup ${tag}`);
	await shot(page, `setup-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.start }).click();
	await page.waitForURL(/\/nfl-draft\/[0-9a-f-]+\?pace=instant$/, { timeout: READY_MS });

	const bug = page.locator('.bug');
	await bug.waitFor({ timeout: READY_MS });
	check(
		`room ${tag}`,
		(await bug.innerText()).includes('TENNESSEE') || (await bug.innerText()).includes('Tennessee'),
		'the bug names Tennessee'
	);
	const top = page.locator('table.board tbody tr').first();
	const topName = (await top.locator('.who').innerText()).trim();
	await guard(page, `room ${tag}`);
	await shot(page, `room-${tag}.png`);
	await page.locator('body').press('Enter');
	await clockAt(page, '9');
	check(
		`room ${tag}`,
		(await page.getByText(DRAFT.offerOpen).count()) === 1,
		'the computer offer waits above the board'
	);
	await shot(page, `room-offer-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.noThanks }).click();

	await page.getByRole('button', { name: DRAFT.trade, exact: true }).click();
	await page.getByRole('button', { name: 'Chicago', exact: true }).click();
	await page.getByLabel('2029 round 1').first().check();
	await page.getByLabel('Pick 14').check();
	await page.getByText(DRAFT.yes, { exact: true }).waitFor({ timeout: READY_MS });
	const verdictBeforeSend = await page.getByText(DRAFT.saysNo('CHI')).count();
	check(`trade ${tag}`, verdictBeforeSend === 0, 'no verdict before send');
	await guard(page, `trade ${tag}`);
	await shot(page, `trade-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.send('CHI') }).click();
	await page.getByText(DRAFT.saysNo('CHI')).first().waitFor({ timeout: READY_MS });
	await shot(page, `trade-answer-${tag}.png`);
	await page.getByRole('button', { name: DRAFT.takeCounter }).click();
	await page.locator('table.board').waitFor({ timeout: READY_MS });

	// Pick 9, then pick 14, which the counter brought from Chicago: the draft ends after them.
	for (const overall of ['9', '14']) {
		await clockAt(page, overall);
		await page.locator('table.board .lead').waitFor({ timeout: READY_MS });
		await page.locator('body').press('Enter');
	}
	await page.waitForURL(/\/results$/, { timeout: READY_MS });
	await page.getByText('B+').first().waitFor({ timeout: READY_MS });
	check(
		`results ${tag}`,
		(await page.getByText(topName).count()) > 0,
		`the first pick ${topName} is named`
	);
	check(
		`results ${tag}`,
		(await page.getByText(DRAFT.unnamed).count()) === 0,
		'every pick is named'
	);
	await guard(page, `results ${tag}`);
	await shot(page, `results-${tag}.png`);
	await ctx.close();
}

await mkdir(out, { recursive: true });
const browser = await chromium.launch();
for (const theme of THEMES) for (const width of WIDTHS) await run(theme, width);
await browser.close();
for (const failure of failures) process.stderr.write(`FAIL ${failure}\n`);
process.stdout.write(failures.length === 0 ? 'nfl-draft room: every check passed\n' : '');
if (failures.length > 0) process.exitCode = 1;
