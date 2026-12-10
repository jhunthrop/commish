/** The NFL mock draft's calls to the Go API (contracts §3), each answer the generated type. */
import { PUBLIC_API_URL } from '$app/env/public';
import { apiClient, type RequestOptions } from '#lib/api/client.ts';
import type {
	DraftOrder,
	DraftSession,
	DraftStep,
	Grades,
	Offer,
	SessionCreate,
	TeamSheet,
	TradeAnswer,
	TradePreview
} from './types.ts';

const client = apiClient(PUBLIC_API_URL);

type Method = NonNullable<RequestOptions['method']>;

function call<T>(method: Method, path: string, body?: unknown): Promise<T> {
	return client.call<T>(path, { method, body });
}

const session = (id: string): string => `/nfl-draft/sessions/${encodeURIComponent(id)}`;

export const nflDraft = {
	order: () => call<DraftOrder>('GET', '/nfl-draft/order'),
	create: (body: SessionCreate) => call<DraftSession>('POST', '/nfl-draft/sessions', body),
	session: (id: string) => call<DraftSession>('GET', session(id)),
	advance: (id: string, until: 'member' | 'next') =>
		call<DraftStep>('POST', `${session(id)}/advance`, { until }),
	pick: (id: string, prospectId: string) =>
		call<DraftStep>('POST', `${session(id)}/pick`, { prospect_id: prospectId }),
	/** The offer's read (contracts §3): with fill, also the least the other club would take. */
	preview: (id: string, offer: Offer, fill = false) =>
		call<TradePreview>('POST', `${session(id)}/trades/preview${fill ? '?fill=true' : ''}`, offer),
	propose: (id: string, offer: Offer) => call<TradeAnswer>('POST', `${session(id)}/trades`, offer),
	answerOffer: (id: string, offerId: string, accept: boolean) =>
		call<{ session: DraftSession }>(
			'POST',
			`${session(id)}/offers/${encodeURIComponent(offerId)}`,
			{ accept }
		),
	teamSheet: (id: string, team: string) =>
		call<TeamSheet>('GET', `${session(id)}/teams/${encodeURIComponent(team)}`),
	grades: (id: string) => call<Grades>('GET', `${session(id)}/grades`)
};
