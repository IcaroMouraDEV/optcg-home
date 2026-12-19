import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { ParseErrorDTO, ValidationReportDTO } from "@/types/deck";

interface LegalityBannerProps {
  catalogEmpty: boolean;
  parseErrors: ParseErrorDTO[];
  validation: ValidationReportDTO | null;
  apiErrorMessage: string | null;
}

export function LegalityBanner({
  catalogEmpty,
  parseErrors,
  validation,
  apiErrorMessage,
}: LegalityBannerProps) {
  if (apiErrorMessage) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200"
      >
        <div className="flex items-start gap-2.5">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div className="space-y-1">
            <p className="font-semibold text-rose-100">Request failed</p>
            <p className="text-xs text-rose-200/90">{apiErrorMessage}</p>
          </div>
        </div>
      </div>
    );
  }

  if (catalogEmpty) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3.5 text-sm text-amber-200"
      >
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <p className="font-semibold text-amber-100">Card catalog is empty</p>
              <Badge variant="warning" className="font-mono text-[10px]">
                CATALOG_EMPTY
              </Badge>
            </div>
            <p className="text-xs text-amber-200/90">
              Sync the local card database before parsing or saving decks:{" "}
              <code className="rounded bg-black/30 px-1.5 py-0.5 font-mono text-[11px] text-amber-100">
                cd backend &amp;&amp; uv run optcg-home sync-cards &amp;&amp; uv run optcg-home sync-formats
              </code>
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (parseErrors.length > 0) {
    return (
      <div
        role="alert"
        className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200"
      >
        <div className="flex items-start gap-2.5">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-semibold text-rose-100">
                Cannot parse decklist ({parseErrors.length}{" "}
                {parseErrors.length === 1 ? "error" : "errors"})
              </p>
              <Badge variant="destructive" className="font-mono text-[10px]">
                PARSE_FAILED
              </Badge>
            </div>
            <ul className="space-y-1 text-xs">
              {parseErrors.map((err, idx) => (
                <li
                  key={`${err.code}-${err.line_number ?? "global"}-${idx}`}
                  className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 rounded bg-black/25 px-2 py-1"
                >
                  {err.line_number !== null && (
                    <span className="font-mono font-semibold tabular-nums text-rose-300">
                      Line {err.line_number}
                    </span>
                  )}
                  <span className="font-mono text-[11px] text-rose-300/90">
                    [{err.code}]
                  </span>
                  {err.raw_line && (
                    <code className="font-mono text-[11px] text-rose-100">
                      {err.raw_line}
                    </code>
                  )}
                  <span className="text-rose-200/90">{err.message}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    );
  }

  if (!validation) {
    return (
      <div className="rounded-lg border border-border bg-surface p-3.5 text-xs text-muted-foreground">
        <div className="flex items-center gap-2">
          <Info className="h-4 w-4 shrink-0 text-muted-foreground" />
          <p>
            Paste an OPTCGSim / Egman decklist (for example{" "}
            <code className="font-mono text-foreground">1xOP01-001</code> and{" "}
            <code className="font-mono text-foreground">4xOP01-016</code>) to
            inspect legality, split printings, save, and export.
          </p>
        </div>
      </div>
    );
  }

  const isLegal = validation.is_legal;

  return (
    <div
      className={
        isLegal
          ? "rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3.5 text-sm"
          : "rounded-lg border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm"
      }
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {isLegal ? (
            <Badge variant="success" className="gap-1.5 px-2.5 py-0.5 text-xs">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Legal
            </Badge>
          ) : (
            <Badge variant="destructive" className="gap-1.5 px-2.5 py-0.5 text-xs">
              <XCircle className="h-3.5 w-3.5" />
              Not Legal
            </Badge>
          )}

          <span className="text-xs font-medium tabular-nums text-foreground">
            Leader {validation.leader_count}/1
          </span>
          <span className="text-xs text-muted-foreground">·</span>
          <span className="text-xs font-medium tabular-nums text-foreground">
            Main Deck {validation.main_deck_count}/50
          </span>
          {validation.ruleset_version_label ? (
            <>
              <span className="text-xs text-muted-foreground">·</span>
              <span className="font-mono text-xs text-muted-foreground">
                Ruleset {validation.ruleset_version_label}
              </span>
            </>
          ) : (
            <>
              <span className="text-xs text-muted-foreground">·</span>
              <Badge variant="warning" className="text-[10px]">
                No active ruleset
              </Badge>
            </>
          )}
        </div>

        <div className="flex items-center gap-2 text-xs">
          {!isLegal && (
            <span className="text-rose-200/80">
              Draft can still be saved &amp; exported
            </span>
          )}
          <Badge
            variant={validation.is_analysis_ready ? "secondary" : "warning"}
            className="text-[10px]"
          >
            {validation.is_analysis_ready
              ? "Analysis Ready"
              : "Incomplete Structure"}
          </Badge>
        </div>
      </div>

      {validation.violations.length > 0 && (
        <ul className="mt-3 space-y-1.5 border-t border-rose-500/25 pt-2.5 text-xs">
          {validation.violations.map((violation, idx) => (
            <li
              key={`${violation.code}-${idx}`}
              className="flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded bg-black/25 px-2.5 py-1.5"
            >
              <Badge
                variant={
                  violation.tier === "STRUCTURAL" ? "warning" : "destructive"
                }
                className="font-mono text-[10px]"
              >
                {violation.code}
              </Badge>
              <span className="text-rose-100">{violation.message}</span>
              {violation.card_ids.length > 0 && (
                <span className="font-mono text-[11px] text-rose-300">
                  ({violation.card_ids.join(", ")})
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
