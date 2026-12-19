export type OptcgColor =
  | "Red"
  | "Green"
  | "Blue"
  | "Purple"
  | "Black"
  | "Yellow";

export interface ParseErrorDTO {
  line_number: number | null;
  raw_line: string;
  code: string;
  message: string;
}

export interface ApiErrorEnvelope {
  error_code: string;
  message: string;
  parse_errors: ParseErrorDTO[];
  details: Record<string, unknown>;
}

export interface ActiveRulesetSummaryDTO {
  id: string;
  version_label: string;
  effective_from: string;
}

export interface FormatItemDTO {
  code: string;
  name: string;
  description: string | null;
  active_ruleset: ActiveRulesetSummaryDTO | null;
}

export interface FormatListResponse {
  items: FormatItemDTO[];
}

export interface PrintingDTO {
  id: string;
  card_id: string;
  set_code: string;
  raw_card_id: string;
  pack_id: string;
  rarity: string | null;
  block_icon: number | null;
  image_url: string | null;
  is_active: boolean;
}

export interface DisplayPrintingAllocationDTO {
  printing: PrintingDTO | null;
  quantity: number;
}

export interface ParsedCardDTO {
  card_id: string;
  name: string;
  category: string;
  colors: string[];
  cost: number | null;
  power: number | null;
  counter: number | null;
  life: number | null;
  attributes: string[];
  types: string[];
  trigger_text: string | null;
  has_trigger: boolean;
  effect_text: string | null;
  block_icons: number[];
  quantity: number;
  default_printing_id: string | null;
  available_printings: PrintingDTO[];
}

export interface DeckVersionCardDTO extends ParsedCardDTO {
  display_printings: DisplayPrintingAllocationDTO[];
}

export interface ValidationViolationDTO {
  code: string;
  tier: string;
  message: string;
  card_ids: string[];
  details: Record<string, unknown>;
}

export interface ValidationReportDTO {
  format_code: string;
  ruleset_id: string | null;
  ruleset_version_label: string | null;
  is_analysis_ready: boolean;
  is_legal: boolean;
  leader_count: number;
  main_deck_count: number;
  violations: ValidationViolationDTO[];
}

export interface ParseDecklistResponse {
  catalog_empty: boolean;
  parse_errors: ParseErrorDTO[];
  canonical_text: string | null;
  parsed_cards: ParsedCardDTO[];
  validation: ValidationReportDTO | null;
}

export interface PrintingPreferenceInput {
  printing_id: string;
  quantity: number;
}

export interface CreateDeckRequest {
  name?: string | null;
  format_code: string;
  raw_text: string;
  notes?: string | null;
  printing_preferences?: PrintingPreferenceInput[];
}

export interface DeckVersionInfoDTO {
  id: string;
  version_number: number;
  notes: string | null;
  created_at: string;
}

export interface DeckDetailDTO {
  id: string;
  name: string;
  format_code: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
  version: DeckVersionInfoDTO;
  cards: DeckVersionCardDTO[];
  canonical_text: string;
  validation: ValidationReportDTO;
}

/** Local allocation state keyed by card_id -> (printing_id -> explicit copy count). */
export type PrintingAllocationsByCard = Record<string, Record<string, number>>;
