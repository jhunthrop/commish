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
export type TeamGrade = Schemas['NFLDraftTeamGrade'];
export type Speed = SessionCreate['speed'];
export type SessionPick = Schemas['NFLDraftSessionPick'];
export type TeamSheet = Schemas['NFLDraftTeamSheet'];
export type RosterPlayer = Schemas['NFLDraftRosterPlayer'];
export type SeasonCap = Schemas['NFLDraftSeasonCap'];
