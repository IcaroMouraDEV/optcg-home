"use client";

import { Minus, Plus, RotateCcw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { ParsedCardDTO, PrintingDTO } from "@/types/deck";

interface PrintingAllocatorProps {
  card: ParsedCardDTO;
  allocations: Record<string, number>;
  selectedPreviewId: string | null;
  onSelectPreview: (printingId: string) => void;
  onChangeAllocation: (printingId: string, nextQuantity: number) => void;
  onResetCard: () => void;
}

function formatPrintingLabel(printing: PrintingDTO): string {
  const rarityLabel = printing.rarity ?? "Base";
  return `${printing.set_code} · ${rarityLabel} (${printing.raw_card_id})`;
}

export function PrintingAllocator({
  card,
  allocations,
  selectedPreviewId,
  onSelectPreview,
  onChangeAllocation,
  onResetCard,
}: PrintingAllocatorProps) {
  const printings = card.available_printings;

  if (printings.length === 0) {
    return (
      <p className="text-xs text-muted-foreground">No active printings</p>
    );
  }

  if (printings.length === 1) {
    const only = printings[0];
    return (
      <p className="text-xs text-muted-foreground">
        {only.set_code} · {only.rarity ?? "Base"}
      </p>
    );
  }

  const totalAllocated = Object.values(allocations).reduce(
    (sum, qty) => sum + qty,
    0,
  );
  const unallocated = Math.max(0, card.quantity - totalAllocated);

  return (
    <div className="mt-2 space-y-1.5 border-t border-border/70 pt-2">
      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span className="tabular-nums">
          Printings:{" "}
          <strong className="font-medium text-foreground">
            {totalAllocated}/{card.quantity}
          </strong>{" "}
          allocated
          {unallocated > 0 && ` (${unallocated} default)`}
        </span>
        {totalAllocated > 0 && (
          <button
            type="button"
            onClick={onResetCard}
            className="inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-muted-foreground transition-colors hover:bg-surface-elevated hover:text-foreground"
            title="Reset printing allocations to default"
          >
            <RotateCcw className="h-3 w-3" />
            Reset
          </button>
        )}
      </div>

      <div className="space-y-1">
        {printings.map((printing) => {
          const explicitQty = allocations[printing.id] ?? 0;
          const isDefault = printing.id === card.default_printing_id;
          const effectiveQty = explicitQty + (isDefault ? unallocated : 0);
          const canIncrement = totalAllocated < card.quantity;
          const canDecrement = explicitQty > 0;
          const isPreviewed = selectedPreviewId === printing.id;

          return (
            <div
              key={printing.id}
              className={cn(
                "flex items-center justify-between gap-2 rounded border px-2 py-1 text-xs transition-colors",
                isPreviewed
                  ? "border-zinc-500 bg-surface-elevated"
                  : "border-border/70 bg-background/60",
              )}
            >
              <button
                type="button"
                onClick={() => onSelectPreview(printing.id)}
                className="min-w-0 flex-1 cursor-pointer truncate text-left hover:text-foreground"
                title={`Preview ${formatPrintingLabel(printing)}`}
              >
                <span className="font-mono text-[11px] text-foreground">
                  {formatPrintingLabel(printing)}
                </span>
                {isDefault && (
                  <span className="ml-1.5 rounded bg-surface-elevated px-1 py-0.5 text-[10px] text-muted-foreground">
                    default
                  </span>
                )}
              </button>

              <div className="flex shrink-0 items-center gap-1">
                <span
                  className={cn(
                    "min-w-[3.5rem] text-right font-mono text-[11px] tabular-nums",
                    explicitQty > 0
                      ? "font-semibold text-foreground"
                      : "text-muted-foreground",
                  )}
                  title={
                    isDefault && unallocated > 0
                      ? `${explicitQty} explicit + ${unallocated} default`
                      : `${explicitQty} explicit`
                  }
                >
                  {effectiveQty}x
                  {isDefault && unallocated > 0 && explicitQty === 0
                    ? " def"
                    : ""}
                </span>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="h-6 w-6"
                  disabled={!canDecrement}
                  onClick={() =>
                    onChangeAllocation(printing.id, Math.max(0, explicitQty - 1))
                  }
                  aria-label={`Decrease ${formatPrintingLabel(printing)} copies`}
                >
                  <Minus className="h-3 w-3" />
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="h-6 w-6"
                  disabled={!canIncrement}
                  onClick={() => {
                    onChangeAllocation(printing.id, explicitQty + 1);
                    onSelectPreview(printing.id);
                  }}
                  aria-label={`Increase ${formatPrintingLabel(printing)} copies`}
                >
                  <Plus className="h-3 w-3" />
                </Button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
