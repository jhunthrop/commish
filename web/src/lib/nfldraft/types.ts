/** The NFL mock draft's shapes, every one the type generated from api/openapi.yaml (contracts §3). */
import type { components } from '#lib/api/types.ts';

type Schemas = components['schemas'];
export type DraftSession = Schemas['NFLDraftSession'];
export type DraftOrder = Schemas['NFLDraftOrder'];
export type OrderPick = Schemas['NFLDraftOrderPick'];
export type Asset = Schemas['NFLDraftAsset'];
export type Offer = Schemas['NFLDraftOffer'];
export type Reason = Schemas['NFLDraftReason'];
export type DraftEvent = Schemas['NFLDraftEvent'];
export type SessionCreate = Schemas['NFLDraftSessionCreate'];
export type SessionTeam = Schemas['NFLDraftSessionTeam'];
export type Prospect = Schemas['NFLDraftProspect'];
export type Position = Schemas['NFLDraftPosition'];
export type NeedLevel = Schemas['NFLDraftNeedLevel'];
export type DraftStep = Schemas['NFLDraftStep'];
export type TradePreview = Schemas['NFLDraftTradePreview'];
export type TradeAnswer = Schemas['NFLDraftTradeAnswer'];
export type Grades = Schemas['NFLDraftGrades'];
/** Lane 322 adds these fields as optional in the schema; until its types land on main they are
 * typed here, each optional, and every reader renders nothing when one is absent (Lane 323). */
interface PickGradeAdds {
	board_rank?: number | null;
	reason?: string;
}
interface TradeGradeAdds {
	reason?: string;
}
export type PickGrade = Schemas['NFLDraftPickGrade'] & PickGradeAdds;
export type TradeGrade = Schemas['NFLDraftTradeGrade'] & TradeGradeAdds;
export type TeamGrade = Omit<Schemas['NFLDraftTeamGrade'], 'picks' | 'trades'> & {
	picks: PickGrade[];
	trades: TradeGrade[];
	space_after?: number;
};
export type PendingOffer = Schemas['NFLDraftPendingOffer'] & {
	need_position?: Position;
};
export type Speed = SessionCreate['speed'];
export type SessionPick = Schemas['NFLDraftSessionPick'];
export type TeamSheet = Schemas['NFLDraftTeamSheet'];
export type RosterPlayer = Schemas['NFLDraftRosterPlayer'];
export type SeasonCap = Schemas['NFLDraftSeasonCap'];
