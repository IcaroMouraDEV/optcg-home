"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Copy,
  Layers,
  Loader2,
  RefreshCw,
  Save,
  ShieldCheck,
} from "lucide-react";

import { CardThumbnail } from "@/components/CardThumbnail";
import { ColorBadge } from "@/components/ColorBadge";
import { LegalityBanner } from "@/components/LegalityBanner";
import { PrintingAllocator } from "@/components/PrintingAllocator";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  ApiError,
  createDeck,
  exportDeckVersion,
  getFormats,
  parseDecklist,
} from "@/lib/api";
import type {
  DeckDetailDTO,
  FormatItemDTO,
  ParseDecklistResponse,
  ParsedCardDTO,
  PrintingAllocationsByCard,
  PrintingPreferenceInput,
} from "@/types/deck";

const FALLBACK_FORMATS: FormatItemDTO[] = [
  {
    code: "standard",
    name: "Standard Regulation",
    description: "Official rotating format using active Block Icons.",
    active_ruleset: null,
  },
  {
    code: "extra",
    name: "Extra Regulation",
    description: "Non-rotating format where all Block Icons are legal.",
    active_ruleset: null,
  },
];

/**
 * Clamp and prune local printing allocations against the latest parsed card quantities
 * so stale/over-allocated selections never trigger HTTP 422 on save.
 * Preserves explicit non-default (alt-art) allocations first when quantities shrink.
 */
function clampAllocationsToParsedCards(
  prev: PrintingAllocationsByCard,
  parsedCards: ParsedCardDTO[],
): PrintingAllocationsByCard {
  const next: PrintingAllocationsByCard = {};

  for (const card of parsedCards) {
    const existing = prev[card.card_id];
    if (!existing) {
      continue;
    }

    const availableById = new Map(
      card.available_printings.map((p) => [p.id, p]),
    );
    const validEntries = Object.entries(existing).filter(
      ([printingId, qty]) => qty > 0 && availableById.has(printingId),
    );
    if (validEntries.length === 0) {
      continue;
    }

    // Preserve explicit non-default (alt-art) copies first, matching backend §4C projection.
    validEntries.sort(([idA], [idB]) => {
      const aIsDefault = idA === card.default_printing_id ? 1 : 0;
      const bIsDefault = idB === card.default_printing_id ? 1 : 0;
      if (aIsDefault !== bIsDefault) {
        return aIsDefault - bIsDefault;
      }
      return idA.localeCompare(idB);
    });

    let remaining = card.quantity;
    const clampedCard: Record<string, number> = {};
    for (const [printingId, qty] of validEntries) {
      if (remaining <= 0) {
        break;
      }
      const take = Math.min(qty, remaining);
      if (take > 0) {
        clampedCard[printingId] = take;
        remaining -= take;
      }
    }

    if (Object.keys(clampedCard).length > 0) {
      next[card.card_id] = clampedCard;
    }
  }

  return next;
}

function resolveCardPreviewUrl(
  card: ParsedCardDTO,
  allocations: Record<string, number> | undefined,
  previewId: string | undefined,
): { url: string | null; activePrintingId: string | null } {
  const byId = new Map(card.available_printings.map((p) => [p.id, p]));

  if (previewId && byId.has(previewId)) {
    const p = byId.get(previewId)!;
    return { url: p.image_url, activePrintingId: p.id };
  }

  if (allocations) {
    const firstAllocatedId = Object.entries(allocations).find(
      ([id, qty]) => qty > 0 && byId.has(id),
    )?.[0];
    if (firstAllocatedId) {
      const p = byId.get(firstAllocatedId)!;
      return { url: p.image_url, activePrintingId: p.id };
    }
  }

  if (card.default_printing_id && byId.has(card.default_printing_id)) {
    const p = byId.get(card.default_printing_id)!;
    return { url: p.image_url, activePrintingId: p.id };
  }

  const first = card.available_printings[0];
  return {
    url: first?.image_url ?? null,
    activePrintingId: first?.id ?? null,
  };
}

export function DeckWorkspace() {
  const [formats, setFormats] = useState<FormatItemDTO[]>(FALLBACK_FORMATS);
  const [formatCode, setFormatCode] = useState<string>("standard");
  const [deckName, setDeckName] = useState<string>("");
  const [rawText, setRawText] = useState<string>("");

  const [parseResult, setParseResult] = useState<ParseDecklistResponse | null>(
    null,
  );
  const [isParsing, setIsParsing] = useState<boolean>(false);
  const [parseApiError, setParseApiError] = useState<string | null>(null);

  const [printingAllocations, setPrintingAllocations] =
    useState<PrintingAllocationsByCard>({});
  const [previewPrintingByCard, setPreviewPrintingByCard] = useState<
    Record<string, string>
  >({});

  const [isSaving, setIsSaving] = useState<boolean>(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedDeck, setSavedDeck] = useState<DeckDetailDTO | null>(null);

  const [isExporting, setIsExporting] = useState<boolean>(false);
  const [exportStatus, setExportStatus] = useState<string | null>(null);

  const parseAbortRef = useRef<AbortController | null>(null);
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Load regulation formats on mount.
  useEffect(() => {
    const controller = new AbortController();
    getFormats(controller.signal)
      .then((res) => {
        if (res.items.length > 0) {
          setFormats(res.items);
          setFormatCode((current) =>
            res.items.some((f) => f.code === current)
              ? current
              : res.items[0].code,
          );
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        // Keep fallback format options; parse request will display backend connectivity error if unreachable.
      });

    return () => controller.abort();
  }, []);

  const executeParse = useCallback(
    async (textToParse: string, targetFormat: string) => {
      if (parseAbortRef.current) {
        parseAbortRef.current.abort();
      }

      if (!textToParse.trim()) {
        setParseResult(null);
        setParseApiError(null);
        setIsParsing(false);
        setPrintingAllocations({});
        return;
      }

      const controller = new AbortController();
      parseAbortRef.current = controller;
      setIsParsing(true);
      setParseApiError(null);

      try {
        const result = await parseDecklist(
          textToParse,
          targetFormat,
          controller.signal,
        );
        if (controller.signal.aborted) {
          return;
        }
        setParseResult(result);
        setPrintingAllocations((prev) =>
          clampAllocationsToParsedCards(prev, result.parsed_cards),
        );
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (err instanceof ApiError) {
          setParseApiError(`${err.errorCode}: ${err.message}`);
        } else {
          setParseApiError(
            "Unable to reach the optcg-home backend API. Ensure uvicorn is running on localhost:8000.",
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsParsing(false);
        }
      }
    },
    [],
  );

  // Debounced parse on rawText edits (300 ms).
  const handleRawTextChange = (nextText: string) => {
    setRawText(nextText);
    setSavedDeck(null);
    setSaveError(null);
    setExportStatus(null);

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }

    if (!nextText.trim()) {
      if (parseAbortRef.current) {
        parseAbortRef.current.abort();
      }
      setParseResult(null);
      setParseApiError(null);
      setIsParsing(false);
      setPrintingAllocations({});
      return;
    }

    debounceTimerRef.current = setTimeout(() => {
      void executeParse(nextText, formatCode);
    }, 300);
  };

  // Immediate re-parse on format change (cancelling pending debounce/in-flight request).
  const handleFormatChange = (nextFormat: string) => {
    setFormatCode(nextFormat);
    setSavedDeck(null);
    setSaveError(null);
    setExportStatus(null);

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    if (rawText.trim()) {
      void executeParse(rawText, nextFormat);
    }
  };

  // Explicit Parse button trigger.
  const handleManualParse = () => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    void executeParse(rawText, formatCode);
  };

  // Clean up debounce timer and abort controller on unmount.
  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
      }
      if (parseAbortRef.current) {
        parseAbortRef.current.abort();
      }
    };
  }, []);

  const handleChangeAllocation = (
    cardId: string,
    printingId: string,
    nextQuantity: number,
  ) => {
    setSavedDeck(null);
    setSaveError(null);
    setExportStatus(null);

    setPrintingAllocations((prev) => {
      const cardAllocs = { ...(prev[cardId] ?? {}) };
      if (nextQuantity <= 0) {
        delete cardAllocs[printingId];
      } else {
        cardAllocs[printingId] = nextQuantity;
      }

      const next = { ...prev };
      if (Object.keys(cardAllocs).length === 0) {
        delete next[cardId];
      } else {
        next[cardId] = cardAllocs;
      }
      return next;
    });
  };

  const handleResetCardAllocations = (cardId: string) => {
    setSavedDeck(null);
    setSaveError(null);
    setExportStatus(null);

    setPrintingAllocations((prev) => {
      if (!(cardId in prev)) {
        return prev;
      }
      const next = { ...prev };
      delete next[cardId];
      return next;
    });
  };

  const flattenedPreferences = useMemo<PrintingPreferenceInput[]>(() => {
    const items: PrintingPreferenceInput[] = [];
    for (const cardAllocs of Object.values(printingAllocations)) {
      for (const [printingId, quantity] of Object.entries(cardAllocs)) {
        if (quantity > 0) {
          items.push({ printing_id: printingId, quantity });
        }
      }
    }
    return items;
  }, [printingAllocations]);

  const canSave =
    Boolean(rawText.trim()) &&
    !isParsing &&
    !isSaving &&
    parseResult !== null &&
    !parseResult.catalog_empty &&
    parseResult.parse_errors.length === 0 &&
    parseResult.parsed_cards.length > 0;

  const canExport =
    !isParsing &&
    !isExporting &&
    (savedDeck !== null || Boolean(parseResult?.canonical_text));

  const handleSaveDeck = async () => {
    if (!canSave) {
      return;
    }

    setIsSaving(true);
    setSaveError(null);
    setExportStatus(null);

    try {
      const created = await createDeck({
        name: deckName.trim() ? deckName.trim() : null,
        format_code: formatCode,
        raw_text: rawText,
        printing_preferences:
          flattenedPreferences.length > 0 ? flattenedPreferences : undefined,
      });
      setSavedDeck(created);
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setSaveError(`${err.errorCode}: ${err.message}`);
      } else {
        setSaveError("Failed to save deck. Check backend connectivity.");
      }
    } finally {
      setIsSaving(false);
    }
  };

  const handleExportCopy = async () => {
    if (!canExport) {
      return;
    }

    setIsExporting(true);
    setExportStatus(null);

    try {
      const text =
        savedDeck !== null
          ? await exportDeckVersion(savedDeck.id, savedDeck.version.version_number)
          : (parseResult?.canonical_text ?? "");

      if (!text) {
        return;
      }

      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        setExportStatus(
          savedDeck !== null
            ? "Copied saved v1 canonical decklist"
            : "Copied canonical decklist",
        );
      } else {
        setExportStatus("Canonical decklist ready (clipboard unavailable)");
      }
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setExportStatus(`Export failed (${err.errorCode})`);
      } else {
        setExportStatus("Export failed");
      }
    } finally {
      setIsExporting(false);
    }
  };

  const leaderCards = useMemo(
    () =>
      (parseResult?.parsed_cards ?? []).filter(
        (card) => card.category.toLowerCase() === "leader",
      ),
    [parseResult],
  );

  const mainDeckCards = useMemo(
    () =>
      (parseResult?.parsed_cards ?? []).filter(
        (card) => card.category.toLowerCase() !== "leader",
      ),
    [parseResult],
  );

  const selectedFormatObj = formats.find((f) => f.code === formatCode);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-20 border-b border-border bg-background/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-border bg-surface-elevated">
              <Layers className="h-4 w-4 text-foreground" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-foreground">
                optcg-home
              </h1>
              <p className="text-xs text-muted-foreground">
                Stage 0 Deck Workbench · Parse, Validate, Allocate Printings &amp;
                Export
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            <span>
              {selectedFormatObj?.name ?? formatCode}
              {selectedFormatObj?.active_ruleset
                ? ` (${selectedFormatObj.active_ruleset.version_label})`
                : ""}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl gap-5 px-4 py-5 sm:px-6 lg:grid-cols-[380px_1fr]">
        {/* Left column: Input & Actions */}
        <section aria-label="Decklist input" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Decklist Import</CardTitle>
              <CardDescription>
                Paste OPTCGSim or Egman format. Blank deck names default to
                &ldquo;Untitled Deck&rdquo;.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3.5">
              <div className="space-y-1.5">
                <label
                  htmlFor="deck-name-input"
                  className="text-xs font-medium text-muted-foreground"
                >
                  Deck Name (optional)
                </label>
                <Input
                  id="deck-name-input"
                  value={deckName}
                  onChange={(e) => setDeckName(e.target.value)}
                  placeholder="Untitled Deck"
                  maxLength={255}
                />
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="format-select"
                  className="text-xs font-medium text-muted-foreground"
                >
                  Regulation Format
                </label>
                <Select value={formatCode} onValueChange={handleFormatChange}>
                  <SelectTrigger id="format-select">
                    <SelectValue placeholder="Select format" />
                  </SelectTrigger>
                  <SelectContent>
                    {formats.map((fmt) => (
                      <SelectItem key={fmt.code} value={fmt.code}>
                        {fmt.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor="decklist-textarea"
                    className="text-xs font-medium text-muted-foreground"
                  >
                    Decklist Text
                  </label>
                  {isParsing && (
                    <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground">
                      <Loader2 className="h-3 w-3 animate-spin" />
                      Parsing…
                    </span>
                  )}
                </div>
                <Textarea
                  id="decklist-textarea"
                  value={rawText}
                  onChange={(e) => handleRawTextChange(e.target.value)}
                  placeholder={"1xOP01-001\n4xOP01-016\n4xOP05-067\n..."}
                  className="min-h-[280px] font-mono text-xs leading-relaxed"
                  spellCheck={false}
                />
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Button
                  type="button"
                  variant="outline"
                  onClick={handleManualParse}
                  disabled={!rawText.trim() || isParsing}
                >
                  <RefreshCw
                    className={isParsing ? "animate-spin" : undefined}
                  />
                  Parse
                </Button>

                <Button
                  type="button"
                  onClick={handleSaveDeck}
                  disabled={!canSave}
                  className="flex-1"
                >
                  {isSaving ? (
                    <Loader2 className="animate-spin" />
                  ) : (
                    <Save />
                  )}
                  Save Deck
                </Button>

                <Button
                  type="button"
                  variant="secondary"
                  onClick={handleExportCopy}
                  disabled={!canExport}
                >
                  {exportStatus?.startsWith("Copied") ? (
                    <Check className="text-emerald-400" />
                  ) : (
                    <Copy />
                  )}
                  Export
                </Button>
              </div>

              {exportStatus && (
                <p
                  role="status"
                  className="text-xs text-muted-foreground"
                >
                  {exportStatus}
                </p>
              )}

              {saveError && (
                <div
                  role="alert"
                  className="rounded-md border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200"
                >
                  {saveError}
                </div>
              )}

              {savedDeck && (
                <div
                  role="status"
                  className="space-y-1 rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2.5 text-xs text-emerald-200"
                >
                  <p className="font-semibold text-emerald-100">
                    Saved &ldquo;{savedDeck.name}&rdquo; (v
                    {savedDeck.version.version_number})
                  </p>
                  <p className="font-mono text-[11px] text-emerald-300/90 break-all">
                    ID: {savedDeck.id}
                  </p>
                  <p className="text-[11px] text-emerald-200/80">
                    Legality:{" "}
                    {savedDeck.validation.is_legal ? "Legal" : "Not Legal"} ·
                    Export now fetches persisted v1 canonical text.
                  </p>
                </div>
              )}
            </CardContent>
          </Card>

          {parseResult?.canonical_text && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Canonical Export Preview</CardTitle>
                <CardDescription>
                  Deterministic OPTCGSim output (Leader first, sorted by card
                  ID).
                </CardDescription>
              </CardHeader>
              <CardContent>
                <pre className="max-h-48 overflow-auto rounded-md border border-border bg-background p-2.5 font-mono text-[11px] leading-relaxed text-muted-foreground">
                  {parseResult.canonical_text}
                </pre>
              </CardContent>
            </Card>
          )}
        </section>

        {/* Right column: Legality Banner & Parsed Card List */}
        <section aria-label="Validation and parsed cards" className="space-y-4">
          <LegalityBanner
            catalogEmpty={parseResult?.catalog_empty ?? false}
            parseErrors={parseResult?.parse_errors ?? []}
            validation={parseResult?.validation ?? null}
            apiErrorMessage={parseApiError}
          />

          {/* Leader Section */}
          {leaderCards.length > 0 && (
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">Leader</CardTitle>
                  <Badge variant="secondary" className="tabular-nums">
                    {leaderCards.reduce((sum, c) => sum + c.quantity, 0)}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {leaderCards.map((card) => {
                  const cardAllocs = printingAllocations[card.card_id] ?? {};
                  const { url, activePrintingId } = resolveCardPreviewUrl(
                    card,
                    cardAllocs,
                    previewPrintingByCard[card.card_id],
                  );
                  return (
                    <ParsedCardRow
                      key={card.card_id}
                      card={card}
                      previewUrl={url}
                      activePrintingId={activePrintingId}
                      allocations={cardAllocs}
                      onSelectPreview={(printingId) =>
                        setPreviewPrintingByCard((prev) => ({
                          ...prev,
                          [card.card_id]: printingId,
                        }))
                      }
                      onChangeAllocation={(printingId, qty) =>
                        handleChangeAllocation(card.card_id, printingId, qty)
                      }
                      onResetCard={() => handleResetCardAllocations(card.card_id)}
                    />
                  );
                })}
              </CardContent>
            </Card>
          )}

          {/* Main Deck Section */}
          {mainDeckCards.length > 0 && (
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">Main Deck</CardTitle>
                  <Badge variant="secondary" className="tabular-nums">
                    {mainDeckCards.reduce((sum, c) => sum + c.quantity, 0)}{" "}
                    cards · {mainDeckCards.length} unique
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="grid gap-3 md:grid-cols-2">
                {mainDeckCards.map((card) => {
                  const cardAllocs = printingAllocations[card.card_id] ?? {};
                  const { url, activePrintingId } = resolveCardPreviewUrl(
                    card,
                    cardAllocs,
                    previewPrintingByCard[card.card_id],
                  );
                  return (
                    <ParsedCardRow
                      key={card.card_id}
                      card={card}
                      previewUrl={url}
                      activePrintingId={activePrintingId}
                      allocations={cardAllocs}
                      onSelectPreview={(printingId) =>
                        setPreviewPrintingByCard((prev) => ({
                          ...prev,
                          [card.card_id]: printingId,
                        }))
                      }
                      onChangeAllocation={(printingId, qty) =>
                        handleChangeAllocation(card.card_id, printingId, qty)
                      }
                      onResetCard={() => handleResetCardAllocations(card.card_id)}
                    />
                  );
                })}
              </CardContent>
            </Card>
          )}
        </section>
      </main>
    </div>
  );
}

interface ParsedCardRowProps {
  card: ParsedCardDTO;
  previewUrl: string | null;
  activePrintingId: string | null;
  allocations: Record<string, number>;
  onSelectPreview: (printingId: string) => void;
  onChangeAllocation: (printingId: string, nextQty: number) => void;
  onResetCard: () => void;
}

function ParsedCardRow({
  card,
  previewUrl,
  activePrintingId,
  allocations,
  onSelectPreview,
  onChangeAllocation,
  onResetCard,
}: ParsedCardRowProps) {
  return (
    <div className="flex gap-3 rounded-lg border border-border bg-background/60 p-2.5">
      <div className="w-[72px] shrink-0">
        <CardThumbnail card={card} imageUrl={previewUrl} />
      </div>

      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-mono text-xs font-semibold text-muted-foreground">
                {card.card_id}
              </span>
              <ColorBadge colors={card.colors} />
            </div>
            <h3 className="mt-1 truncate text-sm font-semibold text-foreground">
              {card.name}
            </h3>
          </div>

          <Badge
            variant="secondary"
            className="shrink-0 font-mono text-xs tabular-nums"
          >
            {card.quantity}x
          </Badge>
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] tabular-nums text-muted-foreground">
          <span>{card.category}</span>
          {card.category.toLowerCase() === "leader" ? (
            <span>Life {card.life ?? "-"}</span>
          ) : (
            <span>Cost {card.cost ?? "-"}</span>
          )}
          {card.power !== null && <span>{card.power} PWR</span>}
          {card.counter !== null && <span>+{card.counter} CTR</span>}
          {card.block_icons.length > 0 && (
            <span>Blk {card.block_icons.join("/")}</span>
          )}
        </div>

        <PrintingAllocator
          card={card}
          allocations={allocations}
          selectedPreviewId={activePrintingId}
          onSelectPreview={onSelectPreview}
          onChangeAllocation={onChangeAllocation}
          onResetCard={onResetCard}
        />
      </div>
    </div>
  );
}
