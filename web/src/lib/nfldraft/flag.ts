/** Whether the site links the NFL mock draft (Lane 314): the build's PUBLIC_NFL_DRAFT, which web.yml
 * fills from the repository variable NFL_DRAFT. Only "on" turns it on, so an unset variable, a typo
 * or "off" leaves every link out while the API's draft routes are not live. The routes themselves
 * build either way: the flag hides the doors, never the pages. */
export const NFL_DRAFT_ON = 'on';

export function parseNflDraftFlag(value: string | undefined): boolean {
	return value?.trim().toLowerCase() === NFL_DRAFT_ON;
}
